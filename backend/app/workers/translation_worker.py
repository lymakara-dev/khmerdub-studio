"""Real ``translation`` stage worker (ADR-0013, ADR-0014, Phase 11 WP-2 /
Phase 12 WP-2).

Batch-translates the video's canonical transcript (Phase 9's "first is
canonical" posture, reused verbatim by ``SpeakerDetectionWorker``) into
Khmer through the injected ``TranslationProvider``, then runs a second,
in-stage refinement pass (ADR-0014: grammar correction, consistent
terminology, more natural phrasing, brand-name preservation) over the
translated text before persisting one ``Translation`` row per segment —
the first writes to the Phase 4 ``translations`` table. A video with no
transcript (silent video, Phase 9's own skip) or a transcript with zero
segments (VAD found no speech) both complete the stage normally with
nothing to translate, continuing the established skip chain.

Unlike ``SpeakerDetectionWorker``'s diarization-unavailable fallback,
translation itself draws no graceful-degrade line (ADR-0013): a
``TranslationUnavailableError`` from ``translate_batch`` maps to a real,
retryable stage failure (``PROVIDER_UNAVAILABLE``) with nothing
persisted from the run — an untranslated job cannot usefully proceed, so
the existing retry mechanism, not a same-run degrade, is how the user
recovers. Refinement never runs at all when translation itself fails.

Refinement, by contrast, degrades gracefully (ADR-0014, a deliberate
divergence from ADR-0013's own posture): when ``refine_batch`` raises
``TranslationUnavailableError``, the stage logs a warning and persists
the unrefined machine translation instead, still completing normally —
a refinement failure still leaves a usable translation on the table,
unlike a translation failure which leaves nothing. Only the final
(refined, or unrefined on degrade) text is ever persisted as
``Translation.translated_text``; the pre-refinement text is not
separately stored anywhere (ADR-0014).

A re-run deletes the transcript's existing ``Translation`` rows before
inserting the new set, in the same transaction — a simple
delete-then-insert, not the RESTRICT-ordering dance ADR-0012 needed for
speakers (nothing yet references ``translations.id`` except
``tts_outputs``, which has no writer until Phase 13). DB work is bridged
through ``asyncio.to_thread`` like the other real workers; the
provider's ``translate_batch``/``refine_batch`` are already async and
bridge their own I/O.

**Phrase cache (ADR-0020 WP-2).** Both the translate and the in-stage
refine pass are cache-aware, *per segment*: a segment whose text has
already been translated/refined by the same provider skips the LLM call
for that segment entirely, while any segment that misses still goes
through exactly one batched provider call (never one call per miss) —
preserving the provider docstring's "prefer one batched call for
efficiency" contract. Cache key: ``_cache_key`` sha256-hashes the
deterministic composite string ``f"{pass_name}:{provider_id}:{text}"``
(UTF-8 encoded), where ``pass_name`` is ``"translate"`` or ``"refine"``
— folded directly into the key rather than a new ``CacheEntry.cache_type``
value, so the two distinct LLM calls a segment goes through never
collide under the same key even though both persist with
``cache_type="translation"`` (``CACHE_TYPES`` stays the closed
four-member enum). Every stored entry gets ``_CACHE_TTL`` (30 days) from
``expires_at``; a lookup treats an entry whose ``expires_at`` has passed
exactly like a miss (the stale row is left in place, not deleted — the
next successful call for that key overwrites it via the repository's
existing upsert-by-key ``save()``).

Merge strategy — resolved once per pass via ``_resolve_cache_hits``,
which never calls the provider itself:

1. Derive every segment's cache key for the pass and look each one up
   (one ``session_scope()`` per pass, looping inside it — segment counts
   are modest, so this is not worth batching into a single query).
2. Segments that hit become a ``dict[int, str]`` keyed by their position
   in ``texts``; segments that miss collect their positions into an
   ordered ``list[int]``.
3. The miss positions' texts are submitted as a *single* batch call
   (``translate_batch``/``refine_batch``) — skipped entirely when there
   are zero misses, which is what lets an all-cache-hit run never touch
   the provider at all. Every fresh result is written back to the cache
   before the pass returns.
4. The final per-segment tuple is reassembled by position: cache hit
   first, then the freshly-fetched value, in original segment order.

The two passes still react differently to a batch-call failure, per
their existing, unchanged policies: a ``translate_batch`` failure for
the miss subset propagates straight into the existing hard-failure path
(ADR-0013 — caching never weakens this: if nothing needs fetching fresh,
no failure is possible at all, since the provider is never called). A
``refine_batch`` failure for the miss subset degrades *only those
missed segments* to their unrefined (post-translate) text — any
refine-pass cache hits are kept as already-refined text regardless,
since they never depended on the failed call (ADR-0014's graceful
degrade, sharpened to per-segment granularity to match the cache's own
granularity). The ``refined`` metadata flag stays ``True`` unless a
refine batch call was actually attempted and failed; it does not
distinguish "everything degraded" from "some segments degraded, some
stayed cache-refined" — callers that need that distinction should read
``cache_hits``/``cache_misses`` alongside it.

``metadata_json`` (mirroring ``SpeakerDetectionWorker``'s ``"fallback"``
flag convention) is
``{"translated_count": int, "refined": bool, "cache_hits": int, "cache_misses": int}``.
``cache_hits``/``cache_misses`` are per-*(segment, pass)* lookup counts
summed across both the translate and the refine pass — each segment
contributes up to two lookups, so a segment whose translate call hit the
cache but whose refine call missed contributes one hit and one miss, not
a single ambiguous per-segment verdict.
"""

import asyncio
import hashlib
import json
import logging
import time
from datetime import UTC, datetime, timedelta
from uuid import UUID

from backend.app.domain.entities.cache import CacheEntry
from backend.app.domain.entities.transcript import TranscriptSegment
from backend.app.domain.entities.translation import Translation
from backend.app.domain.value_objects.stage import Stage
from backend.app.infrastructure.database.repositories import (
    SqliteCacheRepository,
    SqliteJobRepository,
    SqliteTranscriptRepository,
    SqliteTranslationRepository,
    SqliteVideoRepository,
)
from backend.app.infrastructure.database.session import session_scope
from backend.app.providers.exceptions import TranslationUnavailableError
from backend.app.providers.translation import TranslationProvider
from backend.app.workers.context import StageContext
from backend.app.workers.stage import StageOutcome, StageResult, StageWorker

LOGGER = logging.getLogger(__name__)

_INVALID_MEDIA = "INVALID_MEDIA"
_PROVIDER_UNAVAILABLE = "PROVIDER_UNAVAILABLE"
_CACHE_TYPE = "translation"

_CACHE_TTL = timedelta(days=30)
"""Default phrase-cache lifetime (ADR-0020 WP-2).

A cached (pass, provider, text) result never actually goes stale on its
own — the same input to the same provider produces the same output.
30 days is a conservative, finite bound chosen anyway (rather than no
expiry at all) so a provider/prompt change upstream eventually ages out
old cached phrasing by itself, without this phase needing to add any
explicit cache-invalidation mechanism.
"""


def _load_video_id(job_id: UUID) -> UUID | None:
    """Return the id of a job's video, if both records exist."""
    with session_scope() as session:
        job = SqliteJobRepository(session).get(job_id)
        if job is None:
            return None
        video = SqliteVideoRepository(session).get(job.video_id)
    return None if video is None else video.id


def _load_transcript_state(
    video_id: UUID,
) -> tuple[UUID, list[TranscriptSegment]] | None:
    """Return ``(transcript_id, segments)`` for the video's canonical transcript.

    ``None`` when the video has no transcript at all (silent video, the
    Phase 9 skip). "Canonical" is the first entry from ``list_for_video``,
    the same one-transcript-per-video posture ADR-0011 established and
    ADR-0012 already reused.
    """
    with session_scope() as session:
        repository = SqliteTranscriptRepository(session)
        transcripts = repository.list_for_video(video_id)
        if not transcripts:
            return None
        transcript = transcripts[0]
        segments = repository.list_segments(transcript.id)
    return transcript.id, segments


def _cache_key(pass_name: str, provider_id: str, text: str) -> str:
    """Derive a phrase-cache key for one segment's translate/refine call.

    sha256 hex digest over the deterministic composite string
    ``f"{pass_name}:{provider_id}:{text}"`` (UTF-8 encoded). See the
    module docstring's "Phrase cache" section for why ``pass_name`` is
    folded into the key instead of a new ``cache_type``. Including
    ``provider_id`` means switching providers is always a fresh miss,
    never a stale cross-provider hit; a changed segment text changes the
    digest, so an edited transcript segment is always a fresh miss too.
    """
    composite = f"{pass_name}:{provider_id}:{text}"
    return hashlib.sha256(composite.encode("utf-8")).hexdigest()


def _as_utc(value: datetime) -> datetime:
    """Attach UTC tzinfo to a naive datetime; leave an aware one untouched.

    SQLite drops offset information on round-trip even for a
    ``DateTime(timezone=True)`` column (confirmed directly: a stored
    aware UTC value reads back with ``tzinfo=None``) — every write in
    this codebase already uses ``datetime.now(UTC)``
    (``mixins.utc_now``, ``_cache_store`` below), so a naive value read
    back here is always UTC, never local time.
    """
    return value if value.tzinfo is not None else value.replace(tzinfo=UTC)


def _cache_lookup(keys: tuple[str, ...]) -> dict[str, str]:
    """Return the still-valid cached payload for every key that hits.

    An entry whose ``expires_at`` has passed is treated exactly like a
    miss: it is left in the table as-is (not deleted), so it can still
    be inspected/overwritten later — the next successful call for that
    key overwrites it via the repository's upsert-by-key ``save()``.
    """
    now = datetime.now(UTC)
    hits: dict[str, str] = {}
    with session_scope() as session:
        repository = SqliteCacheRepository(session)
        for key in keys:
            entry = repository.get_by_key(key)
            if entry is None or entry.payload is None:
                continue
            if entry.expires_at is not None and _as_utc(entry.expires_at) <= now:
                continue
            hits[key] = entry.payload
    return hits


def _cache_store(payload_by_key: dict[str, str], provider_id: str) -> None:
    """Upsert each fresh key/payload pair, stamped with the default TTL."""
    if not payload_by_key:
        return
    expires_at = datetime.now(UTC) + _CACHE_TTL
    with session_scope() as session:
        repository = SqliteCacheRepository(session)
        for key, payload in payload_by_key.items():
            repository.save(
                CacheEntry(
                    cache_key=key,
                    cache_type=_CACHE_TYPE,
                    provider=provider_id,
                    payload=payload,
                    expires_at=expires_at,
                )
            )


def _resolve_cache_hits(
    pass_name: str, provider_id: str, texts: tuple[str, ...]
) -> tuple[tuple[str, ...], dict[int, str], list[int]]:
    """Look up every text's cache entry for one pass, without calling the provider.

    Returns ``(keys, hit_by_index, miss_indices)``: ``keys[i]`` is
    ``texts[i]``'s cache key, ``hit_by_index`` maps a position to its
    cached payload, and ``miss_indices`` lists the still-missing
    positions in original order. The caller submits
    ``tuple(texts[i] for i in miss_indices)`` as a single batch call for
    the texts that missed.
    """
    keys = tuple(_cache_key(pass_name, provider_id, text) for text in texts)
    hits = _cache_lookup(keys)
    hit_by_index: dict[int, str] = {}
    miss_indices: list[int] = []
    for index, key in enumerate(keys):
        payload = hits.get(key)
        if payload is None:
            miss_indices.append(index)
        else:
            hit_by_index[index] = payload
    return keys, hit_by_index, miss_indices


def _replace_translations(
    transcript_id: UUID,
    segments: list[TranscriptSegment],
    translated_texts: tuple[str, ...],
    provider_id: str,
) -> int:
    """Atomically replace the transcript's translations with the new set.

    Prior-translation deletion and every new ``Translation`` insert share
    one ``session_scope()`` transaction (ADR-0013: a re-run must not leave
    a stale or partial translation set beside the new one). Returns the
    persisted translation count.
    """
    with session_scope() as session:
        repository = SqliteTranslationRepository(session)
        repository.delete_for_transcript(transcript_id)
        for segment, translated_text in zip(segments, translated_texts, strict=True):
            repository.save(
                Translation(
                    transcript_id=transcript_id,
                    segment_id=segment.id,
                    source_text=segment.text,
                    translated_text=translated_text,
                    provider=provider_id,
                    reviewed=False,
                )
            )
    return len(segments)


class TranslationWorker(StageWorker):
    """Batch-translates a transcript's segments into Khmer and persists them."""

    stage = Stage.TRANSLATION

    def __init__(self, provider: TranslationProvider) -> None:
        self._provider = provider

    async def run(self, context: StageContext) -> StageResult:
        """Translate the canonical transcript's segments and persist them."""
        start = time.monotonic()
        context.report_progress(0.0)

        video_id = await asyncio.to_thread(_load_video_id, context.job_id)
        if video_id is None:
            LOGGER.warning(
                "Translation stage failed for job %s: job or video not found",
                context.job_id,
            )
            return StageResult(
                outcome=StageOutcome.FAILED,
                duration_ms=_elapsed_ms(start),
                error_code=_INVALID_MEDIA,
                error_message="job or video record not found",
            )

        transcript_state = await asyncio.to_thread(_load_transcript_state, video_id)
        if transcript_state is None:
            LOGGER.info(
                "Translation stage skipped for job %s: no transcript",
                context.job_id,
            )
            context.report_progress(1.0)
            return StageResult(
                outcome=StageOutcome.COMPLETED, duration_ms=_elapsed_ms(start)
            )
        transcript_id, segments = transcript_state

        if not segments:
            LOGGER.info(
                "Translation stage skipped for job %s: no segments",
                context.job_id,
            )
            context.report_progress(1.0)
            return StageResult(
                outcome=StageOutcome.COMPLETED, duration_ms=_elapsed_ms(start)
            )
        context.report_progress(0.2)

        texts = tuple(segment.text for segment in segments)
        provider_id = self._provider.id

        translate_keys, translate_hit_by_index, translate_miss_indices = (
            await asyncio.to_thread(
                _resolve_cache_hits, "translate", provider_id, texts
            )
        )
        translate_miss_texts = tuple(texts[index] for index in translate_miss_indices)
        fresh_translations: tuple[str, ...]
        try:
            if translate_miss_texts:
                fresh_translations = await self._provider.translate_batch(
                    translate_miss_texts
                )
            else:
                fresh_translations = ()
        except TranslationUnavailableError as exc:
            LOGGER.warning(
                "Translation stage failed for job %s: %s",
                context.job_id,
                exc.reason,
            )
            return StageResult(
                outcome=StageOutcome.FAILED,
                duration_ms=_elapsed_ms(start),
                error_code=_PROVIDER_UNAVAILABLE,
                error_message=exc.reason,
            )
        fresh_translate_by_index = dict(
            zip(translate_miss_indices, fresh_translations, strict=True)
        )
        if fresh_translate_by_index:
            await asyncio.to_thread(
                _cache_store,
                {
                    translate_keys[index]: value
                    for index, value in fresh_translate_by_index.items()
                },
                provider_id,
            )
        translated_texts = tuple(
            translate_hit_by_index.get(index, fresh_translate_by_index.get(index, ""))
            for index in range(len(texts))
        )
        context.report_progress(0.7)

        refine_keys, refine_hit_by_index, refine_miss_indices = (
            await asyncio.to_thread(
                _resolve_cache_hits, "refine", provider_id, translated_texts
            )
        )
        refine_miss_texts = tuple(
            translated_texts[index] for index in refine_miss_indices
        )
        refined = True
        fresh_refine_by_index: dict[int, str] = {}
        if refine_miss_texts:
            try:
                fresh_refined = await self._provider.refine_batch(refine_miss_texts)
            except TranslationUnavailableError as exc:
                LOGGER.warning(
                    "Translation stage refinement pass failed for job %s, "
                    "falling back to the unrefined translation for %d "
                    "segment(s): %s",
                    context.job_id,
                    len(refine_miss_indices),
                    exc.reason,
                )
                refined = False
            else:
                fresh_refine_by_index = dict(
                    zip(refine_miss_indices, fresh_refined, strict=True)
                )
                await asyncio.to_thread(
                    _cache_store,
                    {
                        refine_keys[index]: value
                        for index, value in fresh_refine_by_index.items()
                    },
                    provider_id,
                )
        final_texts = tuple(
            refine_hit_by_index.get(
                index, fresh_refine_by_index.get(index, translated_texts[index])
            )
            for index in range(len(translated_texts))
        )
        context.report_progress(0.9)

        translated_count = await asyncio.to_thread(
            _replace_translations,
            transcript_id,
            segments,
            final_texts,
            provider_id,
        )
        context.report_progress(1.0)
        cache_hits = len(translate_hit_by_index) + len(refine_hit_by_index)
        cache_misses = len(translate_miss_indices) + len(refine_miss_indices)
        LOGGER.info(
            "Translation stage completed for job %s: %d segments translated, "
            "refined=%s, cache_hits=%d, cache_misses=%d",
            context.job_id,
            translated_count,
            refined,
            cache_hits,
            cache_misses,
        )
        return StageResult(
            outcome=StageOutcome.COMPLETED,
            duration_ms=_elapsed_ms(start),
            provider=provider_id,
            metadata_json=json.dumps(
                {
                    "translated_count": translated_count,
                    "refined": refined,
                    "cache_hits": cache_hits,
                    "cache_misses": cache_misses,
                }
            ),
        )


def _elapsed_ms(start: float) -> int:
    """Milliseconds elapsed since ``start`` (a ``time.monotonic()`` reading)."""
    return int((time.monotonic() - start) * 1000)
