# Translation Review (Phase 14) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Let a user correct a segment's Khmer translation text and mark it reviewed, from a new `/timeline/:videoId` page that also shows the segment's waveform — fulfilling ROADMAP.md Phase 14 ("Timeline editable") at the narrower scope recorded in `docs/superpowers/specs/2026-07-08-translation-review-design.md`.

**Architecture:** One new write endpoint (`PATCH /transcripts/translations/{id}`) follows the exact `ProjectUpdateRequest`/`update_project` partial-update pattern from Phase 5. Editing a translation's text deletes its stale `TtsOutput` row in the same transaction. The existing Electron IPC proxy layer gets one new channel for that endpoint (every backend endpoint needs one — there is no generic passthrough in this codebase). The frontend fills in the already-scaffolded-but-empty `/timeline` nav entry: it becomes a video list, drilling into a new `/timeline/:videoId` page built from two new components (an SVG `WaveformViewer` and an `EditableSegmentList`).

**Tech Stack:** FastAPI + SQLAlchemy + Pydantic (backend), Electron IPC (contextBridge/ipcMain), React + TanStack Query + Zod + React Router (frontend), pytest (backend tests), Vitest + React Testing Library (frontend tests).

## Global Constraints

- Backend quality gate before any commit: `uv run --extra dev python -m ruff check .` && `python -m mypy backend` && `python -m pytest -q`.
- Frontend quality gate before any commit: `npm test` && `tsc -b` (run from `frontend/`).
- Every backend endpoint change requires a matching IPC channel — this codebase's "renderer never calls the backend directly" rule (enforced by `frontend/src/services/api-client.ts` routing through `window.khmerdub` in Electron). Do not skip Task 3.
- Follow existing partial-update convention exactly: Pydantic `model_fields_set` to distinguish "field absent" from "field explicitly set", mirroring `ProjectUpdateRequest`/`update_project` in `backend/app/api/v1/projects.py` / `backend/app/application/commands/project.py`.
- No optimistic UI updates — every mutation hook in this frontend (`useCreateProject`, `useRenameProject`, `useImportVideos`, `useDeleteVideo`) invalidates on success only. Do not introduce `onMutate`/rollback.
- No `<canvas>` — this frontend test suite has no canvas-mocking dependency; render the waveform as SVG so it stays testable with React Testing Library like every other component.
- Validation errors (e.g. blank translated text) return `422` with error code `VALIDATION_ERROR` via a Pydantic `field_validator`, mirroring `ProjectCreateRequest.validate_name`. Do not invent a `400` path.

---

## Task 1: Repository — delete one translation's TTS output

**Files:**
- Modify: `backend/app/domain/repositories/translation.py`
- Modify: `backend/app/infrastructure/database/repositories/translation.py`
- Test: `backend/tests/integration/test_repositories.py`

**Interfaces:**
- Produces: `TranslationRepository.delete_tts_outputs_for_translation(translation_id: UUID) -> None` (abstract method + `SqliteTranslationRepository` implementation). Task 2 calls this from the application layer.

- [ ] **Step 1: Write the failing repository test**

Add this test to `backend/tests/integration/test_repositories.py`, directly after `test_translation_delete_for_transcript_removes_all_and_is_idempotent` (around line 394) and before `test_speaker_duplicate_label_rejected`:

```python
def test_translation_delete_tts_outputs_for_translation_removes_only_that_one() -> None:
    """delete_tts_outputs_for_translation clears one translation's audio only."""
    with session_scope() as session:
        project = SqliteProjectRepository(session).save(_project())
        video = SqliteVideoRepository(session).save(_video(project.id))
        transcripts = SqliteTranscriptRepository(session)
        transcript = transcripts.save(
            Transcript(
                video_id=video.id,
                provider="faster-whisper",
                language="en",
                raw_json="{}",
            )
        )
        segments = transcripts.add_segments(
            [
                TranscriptSegment(
                    transcript_id=transcript.id,
                    sequence=index,
                    start_ms=index * 1_000,
                    end_ms=index * 1_000 + 900,
                    text=f"segment {index}",
                )
                for index in range(2)
            ]
        )
        translations = SqliteTranslationRepository(session)
        saved = [
            translations.save(
                Translation(
                    transcript_id=transcript.id,
                    segment_id=segment.id,
                    source_text=segment.text,
                    translated_text="បកប្រែ",
                    provider="ollama",
                )
            )
            for segment in segments
        ]
        for translation in saved:
            translations.save_tts_output(
                TtsOutput(
                    translation_id=translation.id,
                    audio_path=f"/tmp/{translation.id}.wav",
                    duration_ms=1_000,
                    checksum="deadbeef",
                )
            )
        target_id, other_id = saved[0].id, saved[1].id

    with session_scope() as session:
        translations = SqliteTranslationRepository(session)
        assert len(translations.list_tts_outputs(target_id)) == 1
        assert len(translations.list_tts_outputs(other_id)) == 1
        translations.delete_tts_outputs_for_translation(target_id)
        assert translations.list_tts_outputs(target_id) == []
        assert len(translations.list_tts_outputs(other_id)) == 1

    with session_scope() as session:
        translations = SqliteTranslationRepository(session)
        translations.delete_tts_outputs_for_translation(target_id)  # no-op
        assert translations.list_tts_outputs(target_id) == []
```

- [ ] **Step 2: Run the test to verify it fails**

Run: `uv run python -m pytest backend/tests/integration/test_repositories.py::test_translation_delete_tts_outputs_for_translation_removes_only_that_one -v`
Expected: FAIL with `AttributeError: 'SqliteTranslationRepository' object has no attribute 'delete_tts_outputs_for_translation'`

- [ ] **Step 3: Add the abstract method**

In `backend/app/domain/repositories/translation.py`, add this method to `TranslationRepository` directly after `delete_tts_outputs_for_transcript` (after line 57):

```python
    @abstractmethod
    def delete_tts_outputs_for_translation(self, translation_id: UUID) -> None:
        """Delete a single translation's ``TtsOutput`` rows, if any.

        Narrower than :meth:`delete_tts_outputs_for_transcript`: used
        when one translation's text is edited (Phase 14 review
        workflow) and only that translation's stale synthesized audio
        must be invalidated — every other translation in the same
        transcript is untouched. A no-op when the translation has no
        TTS outputs.
        """
```

- [ ] **Step 4: Implement it in the SQLite repository**

In `backend/app/infrastructure/database/repositories/translation.py`, add this method to `SqliteTranslationRepository` directly after `delete_tts_outputs_for_transcript` (after line 128):

```python
    def delete_tts_outputs_for_translation(self, translation_id: UUID) -> None:
        """Delete a single translation's ``TtsOutput`` rows, if any.

        Narrower than ``delete_tts_outputs_for_transcript``: only the
        given translation's audio is removed, not its transcript
        siblings'. A no-op when the translation has no TTS outputs.
        """
        self._session.execute(
            delete(models.TtsOutput).where(
                models.TtsOutput.translation_id == translation_id
            )
        )
        self._session.flush()
```

- [ ] **Step 5: Run the test to verify it passes**

Run: `uv run python -m pytest backend/tests/integration/test_repositories.py::test_translation_delete_tts_outputs_for_translation_removes_only_that_one -v`
Expected: PASS

- [ ] **Step 6: Run the backend quality gate**

Run: `uv run --extra dev python -m ruff check backend/app/domain/repositories/translation.py backend/app/infrastructure/database/repositories/translation.py backend/tests/integration/test_repositories.py && uv run python -m mypy backend`
Expected: no errors

- [ ] **Step 7: Commit**

```bash
git add backend/app/domain/repositories/translation.py backend/app/infrastructure/database/repositories/translation.py backend/tests/integration/test_repositories.py
git commit -m "feat(backend): add delete_tts_outputs_for_translation repository method"
```

---

## Task 2: Backend — `PATCH /transcripts/translations/{id}` endpoint

**Files:**
- Modify: `backend/app/application/errors.py`
- Create: `backend/app/application/commands/translation.py`
- Modify: `backend/app/api/v1/transcripts.py`
- Test: `backend/tests/integration/test_transcripts_api.py`

**Interfaces:**
- Consumes: `TranslationRepository.delete_tts_outputs_for_translation` (Task 1), `SqliteTranslationRepository.get`/`save` (existing), `session_scope` (existing, `backend/app/infrastructure/database/session.py`).
- Produces: `translation_commands.TranslationUpdates` dataclass (`translated_text: str | None = None`, `reviewed: bool | None = None`), `translation_commands.update_translation(translation_id: UUID, updates: TranslationUpdates) -> Translation`, `TranslationNotFoundError`. The route `PATCH /api/v1/transcripts/translations/{translation_id}` returns `SuccessResponse[TranslationData]` (existing `TranslationData` model, unchanged). Task 3's IPC handler proxies this exact path.

- [ ] **Step 1: Write the failing API tests**

Add these tests to `backend/tests/integration/test_transcripts_api.py`, after the last TTS-outputs test (`test_get_transcript_tts_outputs_skips_missing_audio_file`, end of file) as a new section:

```python
# -- PATCH /transcripts/translations/{id} (Phase 14 review workflow) ------


def test_update_translation_text_persists_and_leaves_reviewed_intact(
    settings: Settings, tmp_path: Path
) -> None:
    """Editing translated_text persists and leaves reviewed untouched."""

    async def scenario() -> tuple[int, dict[str, Any]]:
        async with _client(settings) as client:
            video_id = _seed_video(tmp_path)
            transcript = _seed_transcript(video_id)
            segments = _seed_segments(transcript.id, count=1)
            translation = _seed_translation(
                transcript.id,
                segments[0].id,
                translated_text="ការបកប្រែ",
                reviewed=True,
            )
            response = await client.patch(
                f"/api/v1/transcripts/translations/{translation.id}",
                json={"translated_text": "ការបកប្រែថ្មី"},
            )
        return response.status_code, response.json()

    status_code, payload = asyncio.run(scenario())

    assert status_code == 200
    assert payload["success"] is True
    data = payload["data"]
    assert data["translated_text"] == "ការបកប្រែថ្មី"
    assert data["reviewed"] is True


def test_update_translation_reviewed_flag_only(
    settings: Settings, tmp_path: Path
) -> None:
    """Toggling reviewed alone leaves translated_text untouched."""

    async def scenario() -> tuple[int, dict[str, Any]]:
        async with _client(settings) as client:
            video_id = _seed_video(tmp_path)
            transcript = _seed_transcript(video_id)
            segments = _seed_segments(transcript.id, count=1)
            translation = _seed_translation(
                transcript.id, segments[0].id, translated_text="ដើម", reviewed=False
            )
            response = await client.patch(
                f"/api/v1/transcripts/translations/{translation.id}",
                json={"reviewed": True},
            )
        return response.status_code, response.json()

    status_code, payload = asyncio.run(scenario())

    assert status_code == 200
    data = payload["data"]
    assert data["translated_text"] == "ដើម"
    assert data["reviewed"] is True


def test_update_translation_text_deletes_existing_tts_output(
    settings: Settings, tmp_path: Path
) -> None:
    """Editing translated_text deletes that segment's stale TTS output."""

    async def scenario() -> tuple[int, dict[str, Any]]:
        async with _client(settings) as client:
            video_id = _seed_video(tmp_path)
            transcript = _seed_transcript(video_id)
            segments = _seed_segments(transcript.id, count=1)
            translation = _seed_translation(transcript.id, segments[0].id)
            _seed_tts_output(translation.id, tmp_path / "out.wav", b"RIFF....WAVEfake")
            patch_response = await client.patch(
                f"/api/v1/transcripts/translations/{translation.id}",
                json={"translated_text": "ការកែប្រែ"},
            )
            outputs_response = await client.get(
                f"/api/v1/transcripts/{transcript.id}/tts-outputs"
            )
        return patch_response.status_code, outputs_response.json()

    status_code, outputs_payload = asyncio.run(scenario())

    assert status_code == 200
    assert outputs_payload["data"] == []


def test_update_translation_reviewed_only_keeps_existing_tts_output(
    settings: Settings, tmp_path: Path
) -> None:
    """Toggling reviewed alone does not touch an existing TTS output."""

    async def scenario() -> dict[str, Any]:
        async with _client(settings) as client:
            video_id = _seed_video(tmp_path)
            transcript = _seed_transcript(video_id)
            segments = _seed_segments(transcript.id, count=1)
            translation = _seed_translation(transcript.id, segments[0].id)
            _seed_tts_output(translation.id, tmp_path / "out.wav", b"RIFF....WAVEfake")
            await client.patch(
                f"/api/v1/transcripts/translations/{translation.id}",
                json={"reviewed": True},
            )
            outputs_response = await client.get(
                f"/api/v1/transcripts/{transcript.id}/tts-outputs"
            )
        return outputs_response.json()

    outputs_payload = asyncio.run(scenario())

    assert len(outputs_payload["data"]) == 1


def test_update_translation_blank_text_returns_validation_error(
    settings: Settings, tmp_path: Path
) -> None:
    """A whitespace-only translated_text fails validation with 422."""

    async def scenario() -> tuple[int, dict[str, Any]]:
        async with _client(settings) as client:
            video_id = _seed_video(tmp_path)
            transcript = _seed_transcript(video_id)
            segments = _seed_segments(transcript.id, count=1)
            translation = _seed_translation(transcript.id, segments[0].id)
            response = await client.patch(
                f"/api/v1/transcripts/translations/{translation.id}",
                json={"translated_text": "   "},
            )
        return response.status_code, response.json()

    status_code, payload = asyncio.run(scenario())

    assert status_code == 422
    assert payload["error"]["code"] == "VALIDATION_ERROR"


def test_update_translation_unknown_id_returns_not_found(settings: Settings) -> None:
    """An unknown translation id returns 404 TRANSLATION_NOT_FOUND."""

    async def scenario() -> tuple[int, dict[str, Any]]:
        async with _client(settings) as client:
            response = await client.patch(
                f"/api/v1/transcripts/translations/{uuid4()}",
                json={"reviewed": True},
            )
        return response.status_code, response.json()

    status_code, payload = asyncio.run(scenario())

    assert status_code == 404
    assert payload == {
        "success": False,
        "error": {
            "code": "TRANSLATION_NOT_FOUND",
            "message": "The requested translation does not exist.",
            "recoverable": True,
        },
    }
```

- [ ] **Step 2: Run the tests to verify they fail**

Run: `uv run python -m pytest backend/tests/integration/test_transcripts_api.py -k update_translation -v`
Expected: FAIL — `404 Not Found` for every case (the route doesn't exist yet), or collection errors.

- [ ] **Step 3: Add `TranslationNotFoundError`**

In `backend/app/application/errors.py`, add this class at the end of the file (after `TranscriptNotFoundError`):

```python


class TranslationNotFoundError(Exception):
    """Raised when a use case references a translation that does not exist."""

    def __init__(self, translation_id: UUID) -> None:
        super().__init__(f"Translation {translation_id} does not exist")
        self.translation_id = translation_id
```

- [ ] **Step 4: Create the application command module**

Create `backend/app/application/commands/translation.py`:

```python
"""Translation write use cases (Phase 14 review workflow).

Use cases own the unit of work: each one opens a ``session_scope`` and
orchestrates the translation repository inside it, so route handlers
never touch repositories or sessions (part 05, Application Layer).
"""

import logging
from dataclasses import dataclass, replace
from uuid import UUID

from backend.app.application.errors import TranslationNotFoundError
from backend.app.domain.entities.translation import Translation
from backend.app.infrastructure.database.repositories import (
    SqliteTranslationRepository,
)
from backend.app.infrastructure.database.session import session_scope

LOGGER = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class TranslationUpdates:
    """Requested field changes for an existing translation.

    Both fields are independently optional; ``None`` means "leave
    untouched" for each — unlike ``ProjectUpdates.description``,
    ``translated_text`` is never nullable, so there is no
    clear-vs-untouched ambiguity to resolve here.
    """

    translated_text: str | None = None
    reviewed: bool | None = None


def _apply_updates(
    translation: Translation, updates: TranslationUpdates
) -> Translation:
    """Return a copy of the translation with the requested changes applied."""
    return replace(
        translation,
        translated_text=(
            updates.translated_text
            if updates.translated_text is not None
            else translation.translated_text
        ),
        reviewed=(
            updates.reviewed if updates.reviewed is not None else translation.reviewed
        ),
    )


def update_translation(
    translation_id: UUID, updates: TranslationUpdates
) -> Translation:
    """Apply field updates to a stored translation.

    When ``translated_text`` changes, the translation's existing
    ``TtsOutput`` (if any) is deleted in the same transaction — edited
    text invalidates previously synthesized audio (Phase 14 design's
    "stale TTS handling" decision). Re-synthesizing is a ``tts`` queue
    stage re-run, not this use case's concern. Raises
    :class:`TranslationNotFoundError` if ``translation_id`` does not
    reference an existing translation.
    """
    with session_scope() as session:
        repository = SqliteTranslationRepository(session)
        existing = repository.get(translation_id)
        if existing is None:
            raise TranslationNotFoundError(translation_id)
        updated = repository.save(_apply_updates(existing, updates))
        if updates.translated_text is not None:
            repository.delete_tts_outputs_for_translation(translation_id)
    LOGGER.info("Translation updated: %s", translation_id)
    return updated
```

- [ ] **Step 5: Add the request model and route to `transcripts.py`**

First, replace the module docstring (lines 1–6) — it currently claims the router is entirely read-only, which stops being true in this step:

```python
"""Transcript endpoints (part 20 accepted extension; ADR-0011/ADR-0012).

Most routes are thin wrappers around
``backend.app.application.queries.transcript`` — transcripts, segments,
speakers, and TTS outputs are pipeline-produced and read-only here.
Phase 14 adds one write endpoint, ``PATCH /translations/{id}``, backed
by ``backend.app.application.commands.translation``: the review
workflow's only mutation, letting a user correct a segment's Khmer text
or mark it reviewed after the ``translation`` stage has produced it.
"""
```

Next, update the imports (lines 8–22) to add the new dependencies:

```python
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, HTTPException, Query, status
from pydantic import BaseModel, ConfigDict, Field, field_validator

from backend.app.api.schemas import ErrorResponse, SuccessResponse
from backend.app.application.commands import translation as translation_commands
from backend.app.application.errors import (
    TranscriptNotFoundError,
    TranslationNotFoundError,
    VideoNotFoundError,
)
from backend.app.application.queries import transcript as transcript_queries
from backend.app.domain.entities.transcript import (
    Speaker,
    Transcript,
    TranscriptSegment,
)
from backend.app.domain.entities.translation import Translation
```

Next, add a new request model directly after `TranslationData` (after line 93):

```python


class TranslationUpdateRequest(BaseModel):
    """Partial update for a translation (Phase 14 review workflow).

    Editing ``translated_text`` invalidates any existing synthesized
    audio for the segment — ``update_translation`` deletes it in the
    same transaction. The caller re-runs the ``tts`` queue stage to
    synthesize again. Unknown fields are rejected.
    """

    model_config = ConfigDict(extra="forbid")

    translated_text: str | None = Field(default=None, min_length=1)
    reviewed: bool | None = None

    @field_validator("translated_text")
    @classmethod
    def validate_translated_text(cls, value: str | None) -> str | None:
        """Reject blank translations."""
        if value is not None and not value.strip():
            raise ValueError("translated_text must not be blank")
        return value
```

Next, add a `_translation_not_found` helper directly after `_transcript_not_found` (after line 175):

```python


def _translation_not_found() -> HTTPException:
    """Build the structured 404 error for a missing translation."""
    return HTTPException(
        status_code=status.HTTP_404_NOT_FOUND,
        detail={
            "code": "TRANSLATION_NOT_FOUND",
            "message": "The requested translation does not exist.",
            "recoverable": True,
        },
    )
```

Finally, add the route at the end of the file (after `get_transcript_tts_outputs`):

```python


@router.patch(
    "/translations/{translation_id}",
    response_model=SuccessResponse[TranslationData],
    responses={status.HTTP_404_NOT_FOUND: {"model": ErrorResponse}},
    summary="Update a translation",
)
def update_translation(
    translation_id: UUID, payload: TranslationUpdateRequest
) -> SuccessResponse[TranslationData]:
    """Correct a segment's Khmer translation or mark it reviewed (Phase 14).

    Editing ``translated_text`` deletes the segment's existing TTS
    output, if any — the frontend then shows the segment as "not yet
    synthesized" until the ``tts`` stage re-runs.
    """
    updates = translation_commands.TranslationUpdates(
        translated_text=payload.translated_text,
        reviewed=payload.reviewed,
    )
    try:
        translation = translation_commands.update_translation(translation_id, updates)
    except TranslationNotFoundError as exc:
        raise _translation_not_found() from exc
    return SuccessResponse(data=_translation_to_data(translation))
```

- [ ] **Step 6: Run the tests to verify they pass**

Run: `uv run python -m pytest backend/tests/integration/test_transcripts_api.py -k update_translation -v`
Expected: PASS (7 tests)

- [ ] **Step 7: Run the full backend quality gate**

Run: `uv run --extra dev python -m ruff check . && uv run python -m mypy backend && uv run python -m pytest -q`
Expected: no errors, all tests pass (this catches any route ordering issue — FastAPI matches `/translations/{id}` before the more general `/{transcript_id}` route only because `translations` is a fixed segment, not a param; confirm no collision)

- [ ] **Step 8: Commit**

```bash
git add backend/app/application/errors.py backend/app/application/commands/translation.py backend/app/api/v1/transcripts.py backend/tests/integration/test_transcripts_api.py
git commit -m "feat(backend): PATCH /transcripts/translations/{id} for Phase 14 review workflow"
```

---

## Task 3: IPC plumbing for the new endpoint

**Files:**
- Modify: `frontend/electron/ipc/contract.ts`
- Modify: `frontend/electron/ipc/transcript-payloads.ts`
- Modify: `frontend/electron/ipc/handlers.ts`
- Modify: `frontend/electron/preload.ts`
- Modify: `frontend/src/services/ipc-client.ts`
- Test: `frontend/electron/ipc/handlers.test.ts`, `frontend/electron/preload.test.ts`, `frontend/src/services/ipc-client.test.ts`

**Interfaces:**
- Consumes: `PATCH /api/v1/transcripts/translations/{id}` (Task 2).
- Produces: `IPC_CHANNELS.transcriptUpdateTranslation = "transcript:update-translation"`, `KhmerDubApi.updateTranslation(translationId: string, updates: TranslationUpdatePayload): Promise<IpcResult<BackendHttpResponse>>`, `checkUpdateTranslationArgs` (transcript-payloads.ts), route table entry `"PATCH /transcripts/translations/:id"` in `frontend/src/services/ipc-client.ts` (consumed by Task 4's service function).

- [ ] **Step 1: Write the failing tests**

In `frontend/electron/ipc/handlers.test.ts`, find the `MALFORMED_ID_CASES` array (around line 512) — no change needed there (translation ids aren't validated via `checkTranscriptIdArgs`, see Step 3). Instead add three new `it` blocks directly after the `backend:update-project` test block (after line 501, before the `backend:delete-project` test):

```typescript
  it("transcript:update-translation patches the validated updates with the API timeout", async () => {
    register();
    const updates = { translated_text: "ការបកប្រែថ្មី", reviewed: true };

    const result = await invoke(
      IPC_CHANNELS.transcriptUpdateTranslation,
      trustedEvent(),
      TRANSLATION_ID,
      updates,
    );

    expect(mocks.clientPatch).toHaveBeenCalledExactlyOnceWith(
      `/transcripts/translations/${TRANSLATION_ID}`,
      updates,
      API_TIMEOUT_MS,
    );
    expect(result).toEqual(proxiedTranslation);
  });

  const MALFORMED_TRANSLATION_UPDATE_CASES = [
    ["not-a-uuid", { reviewed: true }],
    [TRANSLATION_ID, "not-an-object"],
    [TRANSLATION_ID, { translated_text: "" }],
    [TRANSLATION_ID, { translated_text: 7 }],
    [TRANSLATION_ID, { reviewed: "yes" }],
    [TRANSLATION_ID, { unexpected: true }],
  ] as const;

  it.each(MALFORMED_TRANSLATION_UPDATE_CASES)(
    "transcript:update-translation rejects %s / %j with IPC_INVALID_PAYLOAD",
    async (translationId, updates) => {
      register();
      const result = await invoke(
        IPC_CHANNELS.transcriptUpdateTranslation,
        trustedEvent(),
        translationId,
        updates,
      );
      expect(result).toMatchObject({
        ok: false,
        error: { code: "IPC_INVALID_PAYLOAD" },
      });
      expect(mocks.clientPatch).not.toHaveBeenCalled();
    },
  );
```

Add the two new constants near the top of the file, alongside the existing `PROJECT_ID` constant (find it with `grep -n "const PROJECT_ID" frontend/electron/ipc/handlers.test.ts` and add directly below it):

```typescript
const TRANSLATION_ID = "22222222-2222-2222-2222-222222222222";
const proxiedTranslation: IpcResult<BackendHttpResponse> = {
  ok: true,
  data: { status: 200, body: { success: true, data: { id: TRANSLATION_ID } } },
};
```

(If `IpcResult`/`BackendHttpResponse` aren't already imported in this file, they will already be — every other proxy test uses them.)

In `frontend/electron/preload.test.ts`, find the array of `[channel, args, invocation]` tuples (around line 152, the one containing `IPC_CHANNELS.backendUpdateProject`) and add one entry directly after the `backendDeleteProject` tuple:

```typescript
    [
      IPC_CHANNELS.transcriptUpdateTranslation,
      [TRANSLATION_ID, { reviewed: true }],
      () => api.updateTranslation(TRANSLATION_ID, { reviewed: true }),
    ],
```

This file declares its id constants (`PROJECT_ID`, `JOB_ID`, `VIDEO_ID`, `TRANSCRIPT_ID`, around lines 120–123) locally inside the `describe` block that contains the tuple array — add `const TRANSLATION_ID = "9d8c7b6a-5f4e-4d3c-8b2a-1f0e2d3c4b5a";` directly alongside them, in that same `describe` block. Also find the "whitelists only the contract methods" test (around line 58, the array of method names) and add `"updateTranslation"` to that array, directly after `"getTranscriptTtsOutputs"`.

In `frontend/src/services/ipc-client.test.ts`, add a test directly after the `"routes PATCH /projects/{id}..."` test (around line 192):

```typescript
  it("routes PATCH /transcripts/translations/{id} with id and body to transcript:update-translation", async () => {
    const api = createApi();
    const body = { translated_text: "ការបកប្រែថ្មី" };

    await ipcRequest(api, {
      method: "PATCH",
      path: "/transcripts/translations/translation-1",
      body,
    });

    expect(api.updateTranslation).toHaveBeenCalledExactlyOnceWith(
      "translation-1",
      body,
    );
  });
```

This file has no top-level id constants — every existing test inlines its path/id literals directly (e.g. `"/projects/proj-2"`), so the snippet above follows that same inline style rather than introducing a new constant.

- [ ] **Step 2: Run the tests to verify they fail**

Run: `cd frontend && npx vitest run electron/ipc/handlers.test.ts electron/preload.test.ts src/services/ipc-client.test.ts`
Expected: FAIL — `IPC_CHANNELS.transcriptUpdateTranslation` is `undefined`, `api.updateTranslation` is not a function.

- [ ] **Step 3: Add the payload validator**

In `frontend/electron/ipc/transcript-payloads.ts`, add these two additions. First, a `TranslationUpdatePayload` shape import — since this file currently has no dependency on `contract.ts` (unlike `project-payloads.ts`), add the import at the top:

```typescript
import type { TranslationUpdatePayload } from "./contract";
```

Then add the validators at the end of the file:

```typescript

/** Validated `transcript:update-translation` arguments. */
export interface UpdateTranslationArgs {
  readonly translationId: string;
  readonly updates: TranslationUpdatePayload;
}

function isPlainObject(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

/**
 * Validate `[translationId, updates]` for `transcript:update-translation`
 * (Phase 14 review workflow). Mirrors `project-payloads.ts`'s
 * `checkUpdateBody` shape: unknown fields rejected, blank text rejected,
 * `reviewed` must be boolean when present.
 */
export function checkUpdateTranslationArgs(
  args: readonly unknown[],
): PayloadCheck<UpdateTranslationArgs> {
  if (args.length !== 2) {
    return rejected("argument-count");
  }
  const id = checkTranscriptIdArgs(args.slice(0, 1));
  if (!id.ok) {
    return rejected("id-not-uuid");
  }
  const candidate = args[1];
  if (!isPlainObject(candidate)) {
    return rejected("payload-not-object");
  }
  const body: TranslationUpdatePayload = {};
  for (const [key, value] of Object.entries(candidate)) {
    switch (key) {
      case "translated_text":
        if (typeof value !== "string" || value.trim().length === 0) {
          return rejected("translated-text-invalid");
        }
        body.translated_text = value;
        break;
      case "reviewed":
        if (typeof value !== "boolean") {
          return rejected("reviewed-invalid");
        }
        body.reviewed = value;
        break;
      default:
        return rejected("unexpected-field");
    }
  }
  return { ok: true, value: { translationId: id.value, updates: body } };
}
```

- [ ] **Step 4: Add the channel constant, type, and interface method to `contract.ts`**

Add the payload interface directly after `ProjectUpdatePayload` (after line 77):

```typescript

/**
 * Partial update for `transcript:update-translation` (Phase 14 review
 * workflow; `PATCH /api/v1/transcripts/translations/{id}`). Editing
 * `translated_text` invalidates any existing synthesized audio for the
 * segment server-side.
 */
export interface TranslationUpdatePayload {
  readonly translated_text?: string;
  readonly reviewed?: boolean;
}
```

Add the channel constant directly after `transcriptGetTtsOutputs` (after line 296):

```typescript
  /**
   * Proxies `PATCH /api/v1/transcripts/translations/{id}` (Phase 14
   * review workflow). Editing `translated_text` deletes the segment's
   * existing TTS output server-side. 404 `TRANSLATION_NOT_FOUND` for an
   * unknown id.
   */
  transcriptUpdateTranslation: "transcript:update-translation",
```

Also update the comment block directly above `transcriptList` (lines 259–264) — it currently claims there is no write channel, which stops being true:

```typescript
  // Transcript data proxy channels (part 20, /transcripts; ADR-0011
  // "Transcript read API"; Phase 9 WP-4). Mostly read-only — transcripts,
  // segments, speakers, and TTS outputs are pipeline-produced — following
  // the same per-endpoint proxy pattern as the project/job/video data
  // proxies. Phase 14 adds one write channel,
  // `transcript:update-translation`, for the review workflow. Raw
  // envelopes forwarded unvalidated; Zod validation lives in the
  // renderer service layer.
```

Add the channel-literal type directly after `TranscriptGetTtsOutputsChannel` (after line 394):

```typescript
export type TranscriptUpdateTranslationChannel =
  typeof IPC_CHANNELS.transcriptUpdateTranslation;
```

Find the `KhmerDubApi` interface's transcript methods (search for `getTranscriptTtsOutputs(` inside the interface, distinct from the preload implementation found earlier — it's declared around where `transcriptGetTtsOutputs` is documented, further down in the file) and add directly after it:

```typescript
  /**
   * `transcript:update-translation`: proxy
   * `PATCH /api/v1/transcripts/translations/{id}` (Phase 14 review
   * workflow). 404 `TRANSLATION_NOT_FOUND` for an unknown id; 422
   * `VALIDATION_ERROR` for a blank `translated_text`.
   */
  updateTranslation(
    translationId: string,
    updates: TranslationUpdatePayload,
  ): Promise<IpcResult<BackendHttpResponse>>;
```

- [ ] **Step 5: Register the handler in `handlers.ts`**

Import `checkUpdateTranslationArgs` alongside the file's other payload-check imports (find the existing `import { ... } from "./transcript-payloads"` or add one if payload checks are imported per-module elsewhere — match whatever import style `checkTranscriptIdArgs` already uses in this file).

Add the handler registration directly after the `registerTranscriptIdHandler(config, IPC_CHANNELS.transcriptGetTtsOutputs, ...)` block (after line 537):

```typescript

  ipcMain.handle(
    IPC_CHANNELS.transcriptUpdateTranslation,
    (event, ...args: unknown[]): Promise<IpcResult<BackendHttpResponse>> => {
      if (!isTrustedSender(config, event)) {
        return Promise.resolve(untrustedSenderResult());
      }
      const check = checkUpdateTranslationArgs(args);
      if (!check.ok) {
        return Promise.resolve(
          malformedPayloadResult(
            IPC_CHANNELS.transcriptUpdateTranslation,
            check.reason,
          ),
        );
      }
      const { translationId, updates } = check.value;
      return client.patch(
        `/transcripts/translations/${translationId}`,
        updates,
        apiTimeoutMs,
      );
    },
  );
```

Add the corresponding cleanup line where the other transcript handlers are removed (search for `ipcMain.removeHandler(IPC_CHANNELS.backendGetJobStages)` or similar block covering transcript channels — add directly after the line removing `IPC_CHANNELS.transcriptGetTtsOutputs`):

```typescript
  ipcMain.removeHandler(IPC_CHANNELS.transcriptUpdateTranslation);
```

- [ ] **Step 6: Expose the method in `preload.ts`**

Add a channel constant near the top of the file, alongside `TRANSCRIPT_GET_TRANSLATIONS` (after line 121):

```typescript
const TRANSCRIPT_UPDATE_TRANSLATION: TranscriptUpdateTranslationChannel =
  IPC_CHANNELS.transcriptUpdateTranslation;
```

(Add `TranscriptUpdateTranslationChannel` and `TranslationUpdatePayload` to this file's existing type-only import from `./ipc/contract`.)

Add the method to the exposed API object directly after `getTranscriptTtsOutputs` (after line 384):

```typescript
  updateTranslation(
    translationId: string,
    updates: TranslationUpdatePayload,
  ): Promise<IpcResult<BackendHttpResponse>> {
    return ipcRenderer.invoke(
      TRANSCRIPT_UPDATE_TRANSLATION,
      translationId,
      updates,
    ) as Promise<IpcResult<BackendHttpResponse>>;
  },
```

- [ ] **Step 7: Add the route table entry in `ipc-client.ts`**

Add `TranslationUpdatePayload` to this file's existing type-only import from `"../../electron/ipc/contract"`.

Add the route directly after the transcript GET routes (after the `"GET /transcripts/:id/tts-outputs"` entry):

```typescript
  "PATCH /transcripts/translations/:id": (api, params, body) =>
    api.updateTranslation(params.id, body as TranslationUpdatePayload),
```

- [ ] **Step 8: Run the tests to verify they pass**

Run: `cd frontend && npx vitest run electron/ipc/handlers.test.ts electron/preload.test.ts src/services/ipc-client.test.ts`
Expected: PASS

- [ ] **Step 9: Run the full frontend quality gate**

Run: `cd frontend && npm test && tsc -b`
Expected: no errors, all tests pass

- [ ] **Step 10: Commit**

```bash
git add frontend/electron/ipc/contract.ts frontend/electron/ipc/transcript-payloads.ts frontend/electron/ipc/handlers.ts frontend/electron/preload.ts frontend/src/services/ipc-client.ts frontend/electron/ipc/handlers.test.ts frontend/electron/preload.test.ts frontend/src/services/ipc-client.test.ts
git commit -m "feat(frontend): IPC proxy for the translation update endpoint"
```

---

## Task 4: Frontend data layer — update-translation service and hook

**Files:**
- Modify: `frontend/src/services/transcript-service.ts`
- Modify: `frontend/src/hooks/use-transcripts.ts`
- Test: `frontend/src/hooks/use-transcripts.test.tsx`

**Interfaces:**
- Consumes: `apiPatch` (`frontend/src/services/api-client.ts`, existing), `translationSchema` (`frontend/src/types/transcript.ts`, existing), `transcriptTranslationsQueryKey`/`transcriptTtsOutputsQueryKey` (existing, same file).
- Produces: `updateTranslation(translationId: string, updates: { translatedText?: string; reviewed?: boolean }, signal?: AbortSignal): Promise<Translation>` (service function), `useUpdateTranslation(transcriptId: string)` mutation hook returning a TanStack Query `useMutation` result whose `mutate`/`mutateAsync` accepts `{ translationId: string; translatedText?: string; reviewed?: boolean }`. Task 7's `EditableSegmentList` calls this hook.

- [ ] **Step 1: Write the failing hook test**

Add this test suite to `frontend/src/hooks/use-transcripts.test.tsx`, at the end of the file:

```typescript

describe("useUpdateTranslation", () => {
  it("patches through the service and invalidates translations", async () => {
    updateTranslationMock.mockResolvedValue({
      ...translation,
      translatedText: "ការបកប្រែថ្មី",
    });
    const { wrapper, queryClient } = createWrapper();
    const invalidateSpy = vi.spyOn(queryClient, "invalidateQueries");

    const { result } = renderHook(() => useUpdateTranslation(transcript.id), {
      wrapper,
    });
    result.current.mutate({
      translationId: translation.id,
      translatedText: "ការបកប្រែថ្មី",
    });

    await waitFor(() => {
      expect(result.current.isSuccess).toBe(true);
    });
    expect(updateTranslationMock).toHaveBeenCalledExactlyOnceWith(
      translation.id,
      { translatedText: "ការបកប្រែថ្មី" },
    );
    expect(invalidateSpy).toHaveBeenCalledWith({
      queryKey: transcriptTranslationsQueryKey(transcript.id),
    });
    expect(invalidateSpy).toHaveBeenCalledWith({
      queryKey: transcriptTtsOutputsQueryKey(transcript.id),
    });
  });

  it("does not invalidate TTS outputs when only reviewed changes", async () => {
    updateTranslationMock.mockResolvedValue({ ...translation, reviewed: true });
    const { wrapper, queryClient } = createWrapper();
    const invalidateSpy = vi.spyOn(queryClient, "invalidateQueries");

    const { result } = renderHook(() => useUpdateTranslation(transcript.id), {
      wrapper,
    });
    result.current.mutate({ translationId: translation.id, reviewed: true });

    await waitFor(() => {
      expect(result.current.isSuccess).toBe(true);
    });
    expect(invalidateSpy).toHaveBeenCalledWith({
      queryKey: transcriptTranslationsQueryKey(transcript.id),
    });
    expect(invalidateSpy).not.toHaveBeenCalledWith({
      queryKey: transcriptTtsOutputsQueryKey(transcript.id),
    });
  });

  it("surfaces a service failure as the mutation's error state", async () => {
    updateTranslationMock.mockRejectedValue(
      new ApiError({
        code: "TRANSLATION_NOT_FOUND",
        message: "The requested translation does not exist.",
        recoverable: true,
      }),
    );
    const { wrapper } = createWrapper();

    const { result } = renderHook(() => useUpdateTranslation(transcript.id), {
      wrapper,
    });
    result.current.mutate({ translationId: translation.id, reviewed: true });

    await waitFor(() => {
      expect(result.current.isError).toBe(true);
    });
    expect(result.current.error).toBeInstanceOf(ApiError);
  });
});
```

This test needs additions to the file's existing setup. Add `updateTranslation` to the `vi.mock("@/services/transcript-service", ...)` factory (find it near the top of the file) and the corresponding `vi.mocked` line:

```typescript
vi.mock("@/services/transcript-service", () => ({
  getTranscriptSegments: vi.fn(),
  getTranscriptSpeakers: vi.fn(),
  getTranscriptTranslations: vi.fn(),
  getTranscriptTtsOutputs: vi.fn(),
  listTranscripts: vi.fn(),
  updateTranslation: vi.fn(),
}));
```

```typescript
const updateTranslationMock = vi.mocked(updateTranslation);
```

Add `updateTranslation` to the import from `@/services/transcript-service`, and `useUpdateTranslation` to the import from `@/hooks/use-transcripts`. Add a `translation: Translation` fixture near the file's existing `transcript`/`segment` fixtures if one doesn't already exist (check — `Translation` is already imported as a type; add a concrete fixture value):

```typescript
const translation: Translation = {
  id: "translation-1",
  segmentId: "segment-1",
  sourceText: "Hello there.",
  translatedText: "សួស្តី",
  provider: "ollama",
  reviewed: false,
  glossaryVersion: null,
};
```

Add a `QueryClient`/`Wrapper` helper matching `use-projects.test.tsx`'s `createWrapper()` (this file doesn't have one yet, since every existing hook here is a query, not a mutation) directly above the `describe("useUpdateTranslation"...)` block:

```typescript
function createWrapper(): {
  wrapper: ({ children }: { readonly children: ReactNode }) => ReactNode;
  queryClient: QueryClient;
} {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
  function Wrapper({ children }: { readonly children: ReactNode }) {
    return (
      <QueryClientProvider client={queryClient}>{children}</QueryClientProvider>
    );
  }
  return { wrapper: Wrapper, queryClient };
}
```

- [ ] **Step 2: Run the test to verify it fails**

Run: `cd frontend && npx vitest run src/hooks/use-transcripts.test.tsx`
Expected: FAIL — `updateTranslation`/`useUpdateTranslation` are not exported.

- [ ] **Step 3: Add `updateTranslation` to the service layer**

In `frontend/src/services/transcript-service.ts`, update the module docstring (it currently claims the module is entirely read-only):

```typescript
/**
 * Service functions for the transcript data plane (`/api/v1/transcripts`,
 * handbook part 20; ADR-0011 "Transcript read API"). Mirrors
 * `video-service.ts`: every function goes through the transport-agnostic
 * `apiGet`/`apiPatch` helpers, which route over IPC inside Electron (see
 * the `ipc-client.ts` route table) and fall back to direct HTTP in a
 * plain browser or test. Mostly read-only — the pipeline is the writer
 * for everything except translations — Phase 14 adds `updateTranslation`
 * for the review workflow's text-correction/mark-reviewed mutation.
 */
```

Update the import line to add `apiPatch`:

```typescript
import { apiGet, apiPatch } from "@/services/api-client";
```

Add the function at the end of the file:

```typescript

/**
 * Correct a segment's Khmer translation or mark it reviewed (Phase 14
 * review workflow). Editing `translatedText` deletes the segment's
 * existing TTS output server-side — the caller should also invalidate
 * TTS-outputs queries (see `useUpdateTranslation`). Throws
 * `TRANSLATION_NOT_FOUND` for an unknown id, `VALIDATION_ERROR` for a
 * blank `translatedText`.
 */
export function updateTranslation(
  translationId: string,
  updates: { translatedText?: string; reviewed?: boolean },
  signal?: AbortSignal,
): Promise<Translation> {
  return apiPatch(
    `/transcripts/translations/${translationId}`,
    {
      ...(updates.translatedText !== undefined
        ? { translated_text: updates.translatedText }
        : {}),
      ...(updates.reviewed !== undefined ? { reviewed: updates.reviewed } : {}),
    },
    translationSchema,
    { signal },
  );
}
```

- [ ] **Step 4: Add `useUpdateTranslation` to the hooks layer**

In `frontend/src/hooks/use-transcripts.ts`, update the import line:

```typescript
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import {
  getTranscriptSegments,
  getTranscriptSpeakers,
  getTranscriptTranslations,
  getTranscriptTtsOutputs,
  listTranscripts,
  updateTranslation,
} from "@/services/transcript-service";
```

Update the module docstring (it currently claims there are no mutations):

```typescript
/**
 * Transcript server state (handbook part 06, "State Management": server
 * state in TanStack Query; ADR-0011). Mostly read-only — the pipeline is
 * the writer for transcripts/segments/speakers/TTS-outputs — mirroring
 * `use-videos.ts`'s `useVideoAssets` query pattern (each row fetches its
 * own transcript data independently). Phase 14 adds `useUpdateTranslation`
 * for the review workflow, following this app's uniform mutation
 * convention (`useCreateProject`, `useRenameProject`,
 * `useImportVideos`): invalidate-on-success, no optimistic updates.
 */
```

Add the hook at the end of the file:

```typescript

interface UpdateTranslationInput {
  readonly translationId: string;
  readonly translatedText?: string;
  readonly reviewed?: boolean;
}

/**
 * Correct a segment's Khmer translation or mark it reviewed (Phase 14
 * review workflow). On success, invalidates the transcript's
 * translations query; additionally invalidates its TTS-outputs query
 * when `translatedText` was part of the request, since editing text
 * deletes the segment's existing synthesized audio server-side.
 */
export function useUpdateTranslation(transcriptId: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ translationId, translatedText, reviewed }: UpdateTranslationInput) =>
      updateTranslation(translationId, { translatedText, reviewed }),
    onSuccess: async (_data, variables) => {
      await queryClient.invalidateQueries({
        queryKey: transcriptTranslationsQueryKey(transcriptId),
      });
      if (variables.translatedText !== undefined) {
        await queryClient.invalidateQueries({
          queryKey: transcriptTtsOutputsQueryKey(transcriptId),
        });
      }
    },
  });
}
```

- [ ] **Step 5: Run the test to verify it passes**

Run: `cd frontend && npx vitest run src/hooks/use-transcripts.test.tsx`
Expected: PASS

- [ ] **Step 6: Run the frontend quality gate**

Run: `cd frontend && npm test && tsc -b`
Expected: no errors, all tests pass

- [ ] **Step 7: Commit**

```bash
git add frontend/src/services/transcript-service.ts frontend/src/hooks/use-transcripts.ts frontend/src/hooks/use-transcripts.test.tsx
git commit -m "feat(frontend): add useUpdateTranslation mutation hook"
```

---

## Task 5: Frontend data layer — waveform peaks type and hook

**Files:**
- Modify: `frontend/src/types/video.ts`
- Modify: `frontend/src/hooks/use-videos.ts`
- Test: `frontend/src/hooks/use-videos.test.tsx`

**Interfaces:**
- Consumes: `useVideoAssets(videoId: string)` (existing, same file), `VideoAsset` (existing, `types/video.ts`).
- Produces: `waveformPeaksSchema`/`WaveformPeaks` type (`types/video.ts`: `{ sampleRate: number; durationMs: number; peaks: [number, number][] }`), `useVideoWaveform(videoId: string)` hook returning `{ data: WaveformPeaks | undefined; isLoading: boolean; isError: boolean }`-shaped TanStack Query result (derived from `useVideoAssets`, no new network request). Task 6's `WaveformViewer` consumes `WaveformPeaks`; Task 8's `TimelineVideoPage` consumes `useVideoWaveform`.

- [ ] **Step 1: Write the failing hook test**

Add this test suite to `frontend/src/hooks/use-videos.test.tsx`, at the end of the file:

```typescript

describe("useVideoWaveform", () => {
  const waveformPeaks = { sampleRate: 16_000, durationMs: 2_000, peaks: [[-10, 10], [-5, 5]] };
  const waveformAsset: VideoAsset = {
    id: "asset-1",
    assetType: "waveform",
    contentBase64: btoa(JSON.stringify(waveformPeaks)),
  };
  const thumbnailAsset: VideoAsset = {
    id: "asset-2",
    assetType: "thumbnail",
    contentBase64: "irrelevant",
  };

  it("parses the waveform asset's base64 JSON payload", async () => {
    getVideoAssetsMock.mockResolvedValue([thumbnailAsset, waveformAsset]);
    const { wrapper } = createWrapper();
    const { result } = renderHook(() => useVideoWaveform("video-1"), { wrapper });

    await waitFor(() => {
      expect(result.current.isSuccess).toBe(true);
    });
    expect(result.current.data).toEqual(waveformPeaks);
  });

  it("resolves to undefined data when no waveform asset exists yet", async () => {
    getVideoAssetsMock.mockResolvedValue([thumbnailAsset]);
    const { wrapper } = createWrapper();
    const { result } = renderHook(() => useVideoWaveform("video-1"), { wrapper });

    await waitFor(() => {
      expect(result.current.isSuccess).toBe(true);
    });
    expect(result.current.data).toBeUndefined();
  });
});
```

This file already declares a `createWrapper()` helper (used by its existing `useVideoAssets` tests) returning `{ wrapper, queryClient }` from a `QueryClient`-backed `QueryClientProvider` — reuse it as shown above, no new helper needed. Add `VideoAsset` to the file's type import from `@/types/video` if not already present, and `useVideoWaveform` to the import from `@/hooks/use-videos`.

- [ ] **Step 2: Run the test to verify it fails**

Run: `cd frontend && npx vitest run src/hooks/use-videos.test.tsx`
Expected: FAIL — `useVideoWaveform` is not exported.

- [ ] **Step 3: Add the waveform schema/type**

In `frontend/src/types/video.ts`, add this at the end of the file:

```typescript

/**
 * ADR-0010's waveform asset payload: JSON peaks at a fixed bucket count
 * (1000), decoded from a `waveform`-type `VideoAsset.contentBase64`.
 * Chosen over a fixed-resolution image so it can redraw at arbitrary
 * zoom levels (Phase 14's `WaveformViewer`, an SVG renderer).
 */
export const waveformPeaksSchema = z.object({
  sampleRate: z.number(),
  durationMs: z.number(),
  peaks: z.array(z.tuple([z.number(), z.number()])),
});

export type WaveformPeaks = z.output<typeof waveformPeaksSchema>;
```

- [ ] **Step 4: Add the hook**

In `frontend/src/hooks/use-videos.ts`, add `WaveformPeaks`/`waveformPeaksSchema` to the import from `@/types/video`:

```typescript
import { waveformPeaksSchema, type WaveformPeaks } from "@/types/video";
```

Add the hook at the end of the file:

```typescript

/**
 * Derive a video's decoded waveform peaks from its already-fetched
 * asset list (ADR-0010). No separate network request — this composes
 * `useVideoAssets`'s query result rather than issuing a second fetch,
 * since a video's assets are already a single small list. `data` is
 * `undefined` until the `extract_audio` stage has produced a waveform
 * asset (a silent video never will — ADR-0010: "a video with no audio
 * track... skips extraction/waveform entirely").
 */
export function useVideoWaveform(videoId: string) {
  const assetsQuery = useVideoAssets(videoId);
  const waveformAsset = assetsQuery.data?.find(
    (asset) => asset.assetType === "waveform",
  );
  const data: WaveformPeaks | undefined =
    waveformAsset === undefined
      ? undefined
      : waveformPeaksSchema.parse(
          JSON.parse(atob(waveformAsset.contentBase64)) as unknown,
        );
  return { ...assetsQuery, data };
}
```

- [ ] **Step 5: Run the test to verify it passes**

Run: `cd frontend && npx vitest run src/hooks/use-videos.test.tsx`
Expected: PASS

- [ ] **Step 6: Run the frontend quality gate**

Run: `cd frontend && npm test && tsc -b`
Expected: no errors, all tests pass

- [ ] **Step 7: Commit**

```bash
git add frontend/src/types/video.ts frontend/src/hooks/use-videos.ts frontend/src/hooks/use-videos.test.tsx
git commit -m "feat(frontend): add useVideoWaveform hook decoding ADR-0010 peaks"
```

---

## Task 6: `WaveformViewer` component (SVG)

**Files:**
- Create: `frontend/src/components/timeline/waveform-viewer.tsx`
- Test: `frontend/src/components/timeline/waveform-viewer.test.tsx`

**Interfaces:**
- Consumes: `WaveformPeaks` (Task 5, `types/video.ts`), `TranscriptSegment`/`Speaker` (existing, `types/transcript.ts`).
- Produces: `WaveformViewer({ peaks, segments, speakers }: { peaks: WaveformPeaks; segments: readonly TranscriptSegment[]; speakers: readonly Speaker[] }): JSX.Element`. Task 8's `TimelineVideoPage` renders this.

- [ ] **Step 1: Write the failing component test**

Create `frontend/src/components/timeline/waveform-viewer.test.tsx`:

```typescript
/**
 * WaveformViewer component tests (ADR-0006: jsdom + React Testing
 * Library; Phase 14 design: SVG rendering, no canvas — this test suite
 * has no canvas-mocking dependency, so the component is queried the
 * same way as every other one here.
 */

import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";

import { WaveformViewer } from "@/components/timeline/waveform-viewer";
import type { Speaker, TranscriptSegment } from "@/types/transcript";
import type { WaveformPeaks } from "@/types/video";

afterEach(() => {
  cleanup();
});

const peaks: WaveformPeaks = {
  sampleRate: 16_000,
  durationMs: 4_000,
  peaks: Array.from({ length: 10 }, (_, index) => [-index - 1, index + 1] as [number, number]),
};

const speaker: Speaker = {
  id: "speaker-1",
  label: "SPEAKER_00",
  estimatedGender: "female",
  confidence: 0.8,
};

const segment: TranscriptSegment = {
  id: "segment-1",
  sequence: 0,
  startMs: 1_000,
  endMs: 2_000,
  text: "Hello there.",
  speakerId: "speaker-1",
  confidence: 0.9,
};

describe("WaveformViewer", () => {
  it("renders one bar per peak bucket", () => {
    render(<WaveformViewer peaks={peaks} segments={[]} speakers={[]} />);
    expect(screen.getAllByTestId("waveform-bucket")).toHaveLength(10);
  });

  it("renders a region overlay for each segment, labeled by its speaker", () => {
    render(<WaveformViewer peaks={peaks} segments={[segment]} speakers={[speaker]} />);
    const region = screen.getByTestId(`waveform-region-${segment.id}`);
    expect(region).toHaveAttribute("aria-label", expect.stringContaining("SPEAKER_00"));
  });

  it("renders no regions when there are no segments", () => {
    render(<WaveformViewer peaks={peaks} segments={[]} speakers={[]} />);
    expect(screen.queryAllByTestId(/waveform-region-/)).toHaveLength(0);
  });

  it("renders a segment region without a speaker label when unassigned", () => {
    const unassigned: TranscriptSegment = { ...segment, speakerId: null };
    render(<WaveformViewer peaks={peaks} segments={[unassigned]} speakers={[]} />);
    const region = screen.getByTestId(`waveform-region-${segment.id}`);
    expect(region).toHaveAttribute("aria-label", expect.stringContaining("1:00"));
  });
});
```

- [ ] **Step 2: Run the test to verify it fails**

Run: `cd frontend && npx vitest run src/components/timeline/waveform-viewer.test.tsx`
Expected: FAIL — module not found.

- [ ] **Step 3: Implement `WaveformViewer`**

Create `frontend/src/components/timeline/waveform-viewer.tsx`:

```typescript
import type { Speaker, TranscriptSegment } from "@/types/transcript";
import type { WaveformPeaks } from "@/types/video";

/**
 * Renders a video's ADR-0010 waveform peaks as an SVG (handbook part
 * 21 "WaveformViewer"; Phase 14 design: SVG, not `<canvas>` — this
 * frontend test suite has no canvas-mocking dependency, so SVG keeps
 * the component testable with React Testing Library like everything
 * else here). Purely a visual reference: each segment renders as a
 * colored region overlay positioned by `startMs`/`endMs` scaled against
 * `peaks.durationMs`, labeled by its speaker when one is assigned — no
 * click-to-seek or drag interaction this phase (Phase 14 design's
 * explicit scope decision).
 */

interface WaveformViewerProps {
  readonly peaks: WaveformPeaks;
  readonly segments: readonly TranscriptSegment[];
  readonly speakers: readonly Speaker[];
}

const VIEWBOX_HEIGHT = 100;
const VIEWBOX_WIDTH = 1000;

const SPEAKER_COLORS: readonly string[] = [
  "var(--color-primary)",
  "var(--color-info)",
  "var(--color-warning)",
  "var(--color-success)",
];

function speakerColor(speakerId: string | null, speakers: readonly Speaker[]): string {
  if (speakerId === null) {
    return "var(--color-muted-foreground)";
  }
  const index = speakers.findIndex((speaker) => speaker.id === speakerId);
  return SPEAKER_COLORS[index % SPEAKER_COLORS.length] ?? "var(--color-muted-foreground)";
}

function formatTimestamp(ms: number): string {
  const totalSeconds = Math.max(0, Math.round(ms / 1000));
  const minutes = Math.floor(totalSeconds / 60);
  const seconds = (totalSeconds % 60).toString().padStart(2, "0");
  return `${minutes}:${seconds}`;
}

export function WaveformViewer({ peaks, segments, speakers }: WaveformViewerProps) {
  const speakersById = new Map(speakers.map((speaker) => [speaker.id, speaker]));
  const bucketWidth = VIEWBOX_WIDTH / peaks.peaks.length;

  return (
    <svg
      role="img"
      aria-label="Audio waveform"
      viewBox={`0 0 ${VIEWBOX_WIDTH} ${VIEWBOX_HEIGHT}`}
      className="h-24 w-full rounded-md border bg-accent/20"
      preserveAspectRatio="none"
    >
      {peaks.peaks.map(([min, max], index) => {
        const scale = VIEWBOX_HEIGHT / 2 / 128;
        const top = VIEWBOX_HEIGHT / 2 - max * scale;
        const height = Math.max(1, (max - min) * scale);
        return (
          <rect
            key={index}
            data-testid="waveform-bucket"
            x={index * bucketWidth}
            y={top}
            width={Math.max(1, bucketWidth - 0.5)}
            height={height}
            fill="var(--color-foreground)"
            opacity={0.5}
          />
        );
      })}
      {segments.map((segment) => {
        const speaker =
          segment.speakerId === null ? undefined : speakersById.get(segment.speakerId);
        const x = (segment.startMs / peaks.durationMs) * VIEWBOX_WIDTH;
        const width = Math.max(
          1,
          ((segment.endMs - segment.startMs) / peaks.durationMs) * VIEWBOX_WIDTH,
        );
        const label =
          speaker !== undefined
            ? `${speaker.label}, ${formatTimestamp(segment.startMs)}`
            : formatTimestamp(segment.startMs);
        return (
          <rect
            key={segment.id}
            data-testid={`waveform-region-${segment.id}`}
            aria-label={label}
            x={x}
            y={0}
            width={width}
            height={VIEWBOX_HEIGHT}
            fill={speakerColor(segment.speakerId, speakers)}
            opacity={0.15}
            stroke={speakerColor(segment.speakerId, speakers)}
            strokeWidth={0.5}
          />
        );
      })}
    </svg>
  );
}
```

- [ ] **Step 4: Run the test to verify it passes**

Run: `cd frontend && npx vitest run src/components/timeline/waveform-viewer.test.tsx`
Expected: PASS

- [ ] **Step 5: Run the frontend quality gate**

Run: `cd frontend && npm test && tsc -b`
Expected: no errors, all tests pass

- [ ] **Step 6: Commit**

```bash
git add frontend/src/components/timeline/waveform-viewer.tsx frontend/src/components/timeline/waveform-viewer.test.tsx
git commit -m "feat(frontend): add SVG WaveformViewer component"
```

---

## Task 7: `EditableSegmentList` component

**Files:**
- Create: `frontend/src/components/timeline/editable-segment-list.tsx`
- Test: `frontend/src/components/timeline/editable-segment-list.test.tsx`

**Interfaces:**
- Consumes: `useUpdateTranslation` (Task 4, `hooks/use-transcripts.ts`), `TranscriptSegment`/`Speaker`/`Translation`/`TtsOutput` (existing, `types/transcript.ts`).
- Produces: `EditableSegmentList({ transcriptId, segments, speakers, translations, ttsOutputs, isLoading, isError }: EditableSegmentListProps): JSX.Element`. Task 8's `TimelineVideoPage` renders this.

- [ ] **Step 1: Write the failing component test**

Create `frontend/src/components/timeline/editable-segment-list.test.tsx`:

```typescript
/**
 * EditableSegmentList component tests (ADR-0006: jsdom + React Testing
 * Library; Phase 14 review workflow). The `useUpdateTranslation` mutation
 * hook runs for real against a real QueryClient; the transcript service
 * layer is mocked, matching every other component test in this codebase.
 */

import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import type { ReactNode } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { EditableSegmentList } from "@/components/timeline/editable-segment-list";
import { updateTranslation } from "@/services/transcript-service";
import type { Speaker, TranscriptSegment, Translation, TtsOutput } from "@/types/transcript";

vi.mock("@/services/transcript-service", () => ({
  updateTranslation: vi.fn(),
}));

const updateTranslationMock = vi.mocked(updateTranslation);

const segment: TranscriptSegment = {
  id: "segment-1",
  sequence: 0,
  startMs: 0,
  endMs: 1_500,
  text: "Hello there.",
  speakerId: "speaker-1",
  confidence: 0.9,
};

const speaker: Speaker = {
  id: "speaker-1",
  label: "SPEAKER_00",
  estimatedGender: "female",
  confidence: 0.8,
};

const translation: Translation = {
  id: "translation-1",
  segmentId: "segment-1",
  sourceText: "Hello there.",
  translatedText: "សួស្តី",
  provider: "ollama",
  reviewed: false,
  glossaryVersion: null,
};

const ttsOutput: TtsOutput = {
  id: "tts-1",
  segmentId: "segment-1",
  durationMs: 1_200,
  contentBase64: "ZmFrZQ==",
};

function renderWithClient(ui: React.ReactElement) {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
  return render(
    <QueryClientProvider client={queryClient}>{ui}</QueryClientProvider>,
  );
}

beforeEach(() => {
  vi.clearAllMocks();
});

afterEach(() => {
  cleanup();
});

describe("EditableSegmentList", () => {
  it("saves the edited translation on textarea blur", async () => {
    updateTranslationMock.mockResolvedValue({
      ...translation,
      translatedText: "អត្ថបទថ្មី",
    });
    renderWithClient(
      <EditableSegmentList
        transcriptId="transcript-1"
        segments={[segment]}
        speakers={[speaker]}
        translations={[translation]}
        ttsOutputs={[ttsOutput]}
        isLoading={false}
        isError={false}
      />,
    );

    const textarea = screen.getByRole("textbox", { name: /khmer translation/i });
    fireEvent.change(textarea, { target: { value: "អត្ថបទថ្មី" } });
    fireEvent.blur(textarea);

    await waitFor(() => {
      expect(updateTranslationMock).toHaveBeenCalledExactlyOnceWith(
        translation.id,
        { translatedText: "អត្ថបទថ្មី" },
      );
    });
  });

  it("does not save when the textarea is blurred unchanged", () => {
    renderWithClient(
      <EditableSegmentList
        transcriptId="transcript-1"
        segments={[segment]}
        speakers={[speaker]}
        translations={[translation]}
        ttsOutputs={[]}
        isLoading={false}
        isError={false}
      />,
    );

    const textarea = screen.getByRole("textbox", { name: /khmer translation/i });
    fireEvent.blur(textarea);

    expect(updateTranslationMock).not.toHaveBeenCalled();
  });

  it("saves the reviewed flag immediately on checkbox toggle", async () => {
    updateTranslationMock.mockResolvedValue({ ...translation, reviewed: true });
    renderWithClient(
      <EditableSegmentList
        transcriptId="transcript-1"
        segments={[segment]}
        speakers={[speaker]}
        translations={[translation]}
        ttsOutputs={[]}
        isLoading={false}
        isError={false}
      />,
    );

    fireEvent.click(screen.getByRole("checkbox", { name: /reviewed/i }));

    await waitFor(() => {
      expect(updateTranslationMock).toHaveBeenCalledExactlyOnceWith(
        translation.id,
        { reviewed: true },
      );
    });
  });

  it("shows the TTS audio player when an output exists", () => {
    renderWithClient(
      <EditableSegmentList
        transcriptId="transcript-1"
        segments={[segment]}
        speakers={[speaker]}
        translations={[translation]}
        ttsOutputs={[ttsOutput]}
        isLoading={false}
        isError={false}
      />,
    );

    expect(document.querySelector("audio")).not.toBeNull();
    expect(screen.queryByText(/not yet synthesized/i)).toBeNull();
  });

  it("shows 'not yet synthesized' when no TTS output exists", () => {
    renderWithClient(
      <EditableSegmentList
        transcriptId="transcript-1"
        segments={[segment]}
        speakers={[speaker]}
        translations={[translation]}
        ttsOutputs={[]}
        isLoading={false}
        isError={false}
      />,
    );

    expect(document.querySelector("audio")).toBeNull();
    expect(screen.getByText(/not yet synthesized/i)).not.toBeNull();
  });

  it("shows a save error inline without throwing", async () => {
    updateTranslationMock.mockRejectedValue(new Error("network down"));
    renderWithClient(
      <EditableSegmentList
        transcriptId="transcript-1"
        segments={[segment]}
        speakers={[speaker]}
        translations={[translation]}
        ttsOutputs={[]}
        isLoading={false}
        isError={false}
      />,
    );

    fireEvent.click(screen.getByRole("checkbox", { name: /reviewed/i }));

    await waitFor(() => {
      expect(screen.getByText(/failed to save/i)).not.toBeNull();
    });
  });

  it("shows an empty state when there are no segments", () => {
    renderWithClient(
      <EditableSegmentList
        transcriptId="transcript-1"
        segments={[]}
        speakers={[]}
        translations={[]}
        ttsOutputs={[]}
        isLoading={false}
        isError={false}
      />,
    );

    expect(screen.getByText(/no segments/i)).not.toBeNull();
  });
});
```

- [ ] **Step 2: Run the test to verify it fails**

Run: `cd frontend && npx vitest run src/components/timeline/editable-segment-list.test.tsx`
Expected: FAIL — module not found.

- [ ] **Step 3: Implement `EditableSegmentList`**

Create `frontend/src/components/timeline/editable-segment-list.tsx`:

```typescript
import { useState } from "react";

import { useUpdateTranslation } from "@/hooks/use-transcripts";
import type { Speaker, TranscriptSegment, Translation, TtsOutput } from "@/types/transcript";

/**
 * Editable segment list for the Phase 14 review workflow — an editable
 * evolution of `video-list-item.tsx`'s read-only `TranscriptSegmentList`
 * (ADR-0011/ADR-0012/ADR-0013/ADR-0015), now letting a user correct a
 * segment's Khmer translation and mark it reviewed. Source English text,
 * timestamps, speaker label, and confidence stay read-only this phase
 * (Phase 14 design's explicit scope decision) — only `translatedText`
 * and `reviewed` are editable.
 */

interface EditableSegmentListProps {
  readonly transcriptId: string;
  readonly segments: readonly TranscriptSegment[] | undefined;
  readonly speakers: readonly Speaker[] | undefined;
  readonly translations: readonly Translation[] | undefined;
  readonly ttsOutputs: readonly TtsOutput[] | undefined;
  readonly isLoading: boolean;
  readonly isError: boolean;
}

export function EditableSegmentList({
  transcriptId,
  segments,
  speakers,
  translations,
  ttsOutputs,
  isLoading,
  isError,
}: EditableSegmentListProps) {
  if (isLoading) {
    return <p className="text-sm text-muted-foreground">Loading transcript…</p>;
  }
  if (isError) {
    return (
      <p className="text-sm text-destructive">Failed to load the transcript.</p>
    );
  }
  if (segments === undefined || segments.length === 0) {
    return (
      <p className="text-sm text-muted-foreground">
        This transcript has no segments.
      </p>
    );
  }
  const speakersById = new Map((speakers ?? []).map((speaker) => [speaker.id, speaker]));
  const translationsBySegmentId = new Map(
    (translations ?? []).map((translation) => [translation.segmentId, translation]),
  );
  const ttsOutputsBySegmentId = new Map(
    (ttsOutputs ?? []).map((ttsOutput) => [ttsOutput.segmentId, ttsOutput]),
  );
  return (
    <ol className="flex flex-col gap-3">
      {segments.map((segment) => {
        const speaker =
          segment.speakerId === null ? undefined : speakersById.get(segment.speakerId);
        const translation = translationsBySegmentId.get(segment.id);
        const ttsOutput = ttsOutputsBySegmentId.get(segment.id);
        return (
          <li key={segment.id} className="flex flex-col gap-1 rounded-md border p-3 text-sm">
            <div className="flex items-center gap-2 text-muted-foreground">
              <span className="font-mono text-xs">
                {formatDuration(segment.startMs)}–{formatDuration(segment.endMs)}
              </span>
              {speaker !== undefined && <span className="text-xs">{speaker.label}</span>}
            </div>
            <p className="text-foreground">{segment.text}</p>
            {translation !== undefined && (
              <TranslationRow
                transcriptId={transcriptId}
                translation={translation}
                ttsOutput={ttsOutput}
              />
            )}
          </li>
        );
      })}
    </ol>
  );
}

interface TranslationRowProps {
  readonly transcriptId: string;
  readonly translation: Translation;
  readonly ttsOutput: TtsOutput | undefined;
}

function TranslationRow({ transcriptId, translation, ttsOutput }: TranslationRowProps) {
  const [text, setText] = useState(translation.translatedText);
  const mutation = useUpdateTranslation(transcriptId);

  function handleBlur() {
    if (text.trim().length === 0 || text === translation.translatedText) {
      return;
    }
    mutation.mutate({ translationId: translation.id, translatedText: text });
  }

  function handleReviewedChange(checked: boolean) {
    mutation.mutate({ translationId: translation.id, reviewed: checked });
  }

  return (
    <div className="flex flex-col gap-1">
      <label className="flex flex-col gap-1">
        <span className="sr-only">Khmer translation</span>
        <textarea
          className="w-full rounded-md border bg-transparent p-2 text-sm italic"
          value={text}
          onChange={(event) => setText(event.target.value)}
          onBlur={handleBlur}
          rows={2}
        />
      </label>
      <label className="flex w-fit items-center gap-2 text-xs text-muted-foreground">
        <input
          type="checkbox"
          checked={translation.reviewed}
          onChange={(event) => handleReviewedChange(event.target.checked)}
          aria-label="Reviewed"
        />
        Reviewed
      </label>
      {mutation.isError && (
        <p className="text-xs text-destructive">Failed to save. Try again.</p>
      )}
      {ttsOutput !== undefined ? (
        <audio
          controls
          className="h-8 w-full max-w-xs"
          src={`data:audio/wav;base64,${ttsOutput.contentBase64}`}
        >
          Your browser does not support the audio element.
        </audio>
      ) : (
        <p className="text-xs text-muted-foreground">Not yet synthesized.</p>
      )}
    </div>
  );
}

/** Format a millisecond duration as `h:mm:ss`/`m:ss`. */
function formatDuration(durationMs: number): string {
  const totalSeconds = Math.max(0, Math.round(durationMs / 1000));
  const hours = Math.floor(totalSeconds / 3600);
  const minutes = Math.floor((totalSeconds % 3600) / 60);
  const seconds = totalSeconds % 60;
  const paddedSeconds = seconds.toString().padStart(2, "0");
  if (hours > 0) {
    return `${hours}:${minutes.toString().padStart(2, "0")}:${paddedSeconds}`;
  }
  return `${minutes}:${paddedSeconds}`;
}
```

- [ ] **Step 4: Run the test to verify it passes**

Run: `cd frontend && npx vitest run src/components/timeline/editable-segment-list.test.tsx`
Expected: PASS

- [ ] **Step 5: Run the frontend quality gate**

Run: `cd frontend && npm test && tsc -b`
Expected: no errors, all tests pass

- [ ] **Step 6: Commit**

```bash
git add frontend/src/components/timeline/editable-segment-list.tsx frontend/src/components/timeline/editable-segment-list.test.tsx
git commit -m "feat(frontend): add EditableSegmentList component"
```

---

## Task 8: `TimelineVideoPage` and the nested route

**Files:**
- Create: `frontend/src/pages/timeline-video-page.tsx`
- Modify: `frontend/src/app/router.tsx`
- Test: `frontend/src/pages/timeline-video-page.test.tsx`

**Interfaces:**
- Consumes: `useTranscripts`/`useTranscriptSegments`/`useTranscriptSpeakers`/`useTranscriptTranslations`/`useTranscriptTtsOutputs` (existing, `hooks/use-transcripts.ts`), `useVideoWaveform` (Task 5), `WaveformViewer` (Task 6), `EditableSegmentList` (Task 7), `getVideoRecord` (existing, `frontend/src/services/video-service.ts:94` — confirmed present; no single-video hook wraps it yet, so this task adds one).
- Produces: `useVideo(videoId: string)` hook (`hooks/use-videos.ts`), `TimelineVideoPage()` component, registered at route path `timeline/:videoId` nested under the existing `AppLayout` route.

- [ ] **Step 1: Add the single-video fetch hook**

In `frontend/src/hooks/use-videos.ts`, add `getVideoRecord` to the existing import from `@/services/video-service`, then add at the end of the file:

```typescript

/** Query key for a single video record. */
export function videoQueryKey(videoId: string) {
  return [...VIDEOS_QUERY_KEY_PREFIX, videoId, "detail"] as const;
}

/** Query a single video by id, for pages that need one video's metadata directly. */
export function useVideo(videoId: string) {
  return useQuery({
    queryKey: videoQueryKey(videoId),
    queryFn: ({ signal }) => getVideoRecord(videoId, signal),
    enabled: Boolean(videoId),
  });
}
```

- [ ] **Step 2: Write the failing page test**

Create `frontend/src/pages/timeline-video-page.test.tsx`:

```typescript
/**
 * TimelineVideoPage tests (ADR-0006: jsdom + React Testing Library;
 * Phase 14 review workflow). The service layer is mocked; TanStack
 * Query hooks run for real, matching every other page test here.
 */

import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, render, screen, waitFor } from "@testing-library/react";
import type { ReactNode } from "react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { TimelineVideoPage } from "@/pages/timeline-video-page";
import { getVideoRecord, getVideoAssets } from "@/services/video-service";
import {
  getTranscriptSegments,
  getTranscriptSpeakers,
  getTranscriptTranslations,
  getTranscriptTtsOutputs,
  listTranscripts,
} from "@/services/transcript-service";
import type { Transcript, TranscriptSegment } from "@/types/transcript";
import type { Video } from "@/types/video";

vi.mock("@/services/video-service", () => ({
  getVideoRecord: vi.fn(),
  getVideoAssets: vi.fn(),
}));

vi.mock("@/services/transcript-service", () => ({
  getTranscriptSegments: vi.fn(),
  getTranscriptSpeakers: vi.fn(),
  getTranscriptTranslations: vi.fn(),
  getTranscriptTtsOutputs: vi.fn(),
  listTranscripts: vi.fn(),
}));

const getVideoRecordMock = vi.mocked(getVideoRecord);
const getVideoAssetsMock = vi.mocked(getVideoAssets);
const listTranscriptsMock = vi.mocked(listTranscripts);
const getTranscriptSegmentsMock = vi.mocked(getTranscriptSegments);
const getTranscriptSpeakersMock = vi.mocked(getTranscriptSpeakers);
const getTranscriptTranslationsMock = vi.mocked(getTranscriptTranslations);
const getTranscriptTtsOutputsMock = vi.mocked(getTranscriptTtsOutputs);

const video: Video = {
  id: "video-1",
  projectId: "project-1",
  filename: "episode.mp4",
  width: 1920,
  height: 1080,
  fps: 29.97,
  durationMs: 90_000,
  videoCodec: "h264",
  audioCodec: "aac",
  checksum: "abc123",
  jobId: null,
};

const transcript: Transcript = {
  id: "transcript-1",
  videoId: "video-1",
  provider: "faster-whisper",
  language: "en",
  confidence: 0.9,
};

const segment: TranscriptSegment = {
  id: "segment-1",
  sequence: 0,
  startMs: 0,
  endMs: 1_500,
  text: "Hello there.",
  speakerId: null,
  confidence: 0.9,
};

function renderPage(videoId: string) {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
  return render(
    <QueryClientProvider client={queryClient}>
      <MemoryRouter initialEntries={[`/timeline/${videoId}`]}>
        <Routes>
          <Route path="/timeline/:videoId" element={<TimelineVideoPage />} />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

beforeEach(() => {
  getVideoRecordMock.mockResolvedValue(video);
  getVideoAssetsMock.mockResolvedValue([]);
  listTranscriptsMock.mockResolvedValue([transcript]);
  getTranscriptSegmentsMock.mockResolvedValue([segment]);
  getTranscriptSpeakersMock.mockResolvedValue([]);
  getTranscriptTranslationsMock.mockResolvedValue([]);
  getTranscriptTtsOutputsMock.mockResolvedValue([]);
});

afterEach(() => {
  cleanup();
});

describe("TimelineVideoPage", () => {
  it("shows the video's filename as the page heading", async () => {
    renderPage("video-1");
    await waitFor(() => {
      expect(screen.getByRole("heading", { name: /episode\.mp4/i })).not.toBeNull();
    });
  });

  it("renders the segment list once loaded", async () => {
    renderPage("video-1");
    await waitFor(() => {
      expect(screen.getByText("Hello there.")).not.toBeNull();
    });
  });

  it("shows an empty state when the video has no transcript yet", async () => {
    listTranscriptsMock.mockResolvedValue([]);
    renderPage("video-1");
    await waitFor(() => {
      expect(screen.getByText(/no transcript/i)).not.toBeNull();
    });
  });
});
```

- [ ] **Step 3: Run the test to verify it fails**

Run: `cd frontend && npx vitest run src/pages/timeline-video-page.test.tsx`
Expected: FAIL — module not found.

- [ ] **Step 4: Implement `TimelineVideoPage`**

Create `frontend/src/pages/timeline-video-page.tsx`:

```typescript
import { useParams } from "react-router-dom";

import { EditableSegmentList } from "@/components/timeline/editable-segment-list";
import { WaveformViewer } from "@/components/timeline/waveform-viewer";
import {
  useTranscriptSegments,
  useTranscriptSpeakers,
  useTranscriptTranslations,
  useTranscriptTtsOutputs,
  useTranscripts,
} from "@/hooks/use-transcripts";
import { useVideo, useVideoWaveform } from "@/hooks/use-videos";

/**
 * Phase 14 review workflow: one video's waveform plus its editable
 * segment list. Route: `/timeline/:videoId`, reached from `TimelinePage`
 * (the video list) or `VideoListItem`'s "Review & Edit" link. A video
 * whose job hasn't reached the `translation` stage yet legitimately has
 * no transcript/translations — an empty state, not an error, mirroring
 * every read hook's own "stage hasn't run yet" posture.
 */
export function TimelineVideoPage() {
  const { videoId } = useParams<{ videoId: string }>();
  const id = videoId ?? "";

  const videoQuery = useVideo(id);
  const waveformQuery = useVideoWaveform(id);
  const transcriptsQuery = useTranscripts(id);
  const transcript = transcriptsQuery.data?.[0];

  const segmentsQuery = useTranscriptSegments(transcript?.id ?? null);
  const speakersQuery = useTranscriptSpeakers(transcript?.id ?? null);
  const translationsQuery = useTranscriptTranslations(transcript?.id ?? null);
  const ttsOutputsQuery = useTranscriptTtsOutputs(transcript?.id ?? null);

  return (
    <section className="flex flex-col gap-6">
      <header className="flex flex-col gap-2">
        <h1 className="text-2xl font-semibold tracking-tight">
          {videoQuery.data?.filename ?? "Review"}
        </h1>
        <p className="text-sm text-muted-foreground">
          Correct the Khmer translation and mark segments reviewed.
        </p>
      </header>
      {transcriptsQuery.isSuccess && transcript === undefined ? (
        <p className="text-sm text-muted-foreground">
          This video has no transcript yet — run it through the pipeline first.
        </p>
      ) : (
        <>
          {waveformQuery.data !== undefined && (
            <WaveformViewer
              peaks={waveformQuery.data}
              segments={segmentsQuery.data ?? []}
              speakers={speakersQuery.data ?? []}
            />
          )}
          <EditableSegmentList
            transcriptId={transcript?.id ?? ""}
            segments={segmentsQuery.data}
            speakers={speakersQuery.data}
            translations={translationsQuery.data}
            ttsOutputs={ttsOutputsQuery.data}
            isLoading={segmentsQuery.isLoading}
            isError={segmentsQuery.isError}
          />
        </>
      )}
    </section>
  );
}
```

- [ ] **Step 5: Add the nested route**

In `frontend/src/app/router.tsx`, replace the existing `timeline` route entry:

```typescript
      {
        path: "timeline",
        lazy: async () => ({
          Component: (await import("@/pages/timeline-page")).TimelinePage,
        }),
      },
```

with:

```typescript
      {
        path: "timeline",
        lazy: async () => ({
          Component: (await import("@/pages/timeline-page")).TimelinePage,
        }),
      },
      {
        path: "timeline/:videoId",
        lazy: async () => ({
          Component: (await import("@/pages/timeline-video-page")).TimelineVideoPage,
        }),
      },
```

- [ ] **Step 6: Run the test to verify it passes**

Run: `cd frontend && npx vitest run src/pages/timeline-video-page.test.tsx`
Expected: PASS

- [ ] **Step 7: Run the frontend quality gate**

Run: `cd frontend && npm test && tsc -b`
Expected: no errors, all tests pass

- [ ] **Step 8: Commit**

```bash
git add frontend/src/pages/timeline-video-page.tsx frontend/src/pages/timeline-video-page.test.tsx frontend/src/app/router.tsx frontend/src/hooks/use-videos.ts
git commit -m "feat(frontend): add TimelineVideoPage at /timeline/:videoId"
```

---

## Task 9: `TimelinePage` becomes a video list

**Files:**
- Modify: `frontend/src/pages/timeline-page.tsx`
- Test: `frontend/src/pages/timeline-page.test.tsx` (new)

**Interfaces:**
- Consumes: `useVideos` (existing, `hooks/use-videos.ts`), `useAppStore` (existing, `store/app-store.ts`, for `activeProjectId` — same gate `VideosPage` already uses).
- Produces: `TimelinePage()` component listing the active project's videos, each linking to `/timeline/:videoId` (Task 8's route).

- [ ] **Step 1: Write the failing page test**

Create `frontend/src/pages/timeline-page.test.tsx`:

```typescript
/**
 * TimelinePage tests (ADR-0006: jsdom + React Testing Library; Phase 14
 * review workflow). Mirrors `videos-page.test.tsx`'s no-active-project
 * gate and list-rendering pattern.
 */

import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { TimelinePage } from "@/pages/timeline-page";
import { listVideoRecords } from "@/services/video-service";
import { useAppStore } from "@/store/app-store";
import type { Video } from "@/types/video";

vi.mock("@/services/video-service", () => ({
  listVideoRecords: vi.fn(),
}));

const listVideoRecordsMock = vi.mocked(listVideoRecords);

const video: Video = {
  id: "video-1",
  projectId: "project-1",
  filename: "episode.mp4",
  width: 1920,
  height: 1080,
  fps: 29.97,
  durationMs: 90_000,
  videoCodec: "h264",
  audioCodec: "aac",
  checksum: "abc123",
  jobId: null,
};

function renderPage() {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return render(
    <QueryClientProvider client={queryClient}>
      <MemoryRouter>
        <TimelinePage />
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

beforeEach(() => {
  useAppStore.setState({ activeProjectId: null });
});

afterEach(() => {
  cleanup();
  vi.clearAllMocks();
});

describe("TimelinePage", () => {
  it("prompts to open a project when none is active", () => {
    renderPage();
    expect(screen.getByText(/open a project/i)).not.toBeNull();
    expect(listVideoRecordsMock).not.toHaveBeenCalled();
  });

  it("lists the active project's videos, each linking to its review page", async () => {
    useAppStore.setState({ activeProjectId: "project-1" });
    listVideoRecordsMock.mockResolvedValue([video]);
    renderPage();

    await waitFor(() => {
      expect(screen.getByText("episode.mp4")).not.toBeNull();
    });
    const link = screen.getByRole("link", { name: /episode\.mp4/i });
    expect(link.getAttribute("href")).toBe("/timeline/video-1");
  });

  it("shows an empty state when the project has no videos", async () => {
    useAppStore.setState({ activeProjectId: "project-1" });
    listVideoRecordsMock.mockResolvedValue([]);
    renderPage();

    await waitFor(() => {
      expect(screen.getByText(/no videos/i)).not.toBeNull();
    });
  });
});
```

- [ ] **Step 2: Run the test to verify it fails**

Run: `cd frontend && npx vitest run src/pages/timeline-page.test.tsx`
Expected: FAIL — the current placeholder renders none of this.

- [ ] **Step 3: Implement the new `TimelinePage`**

Replace the entire contents of `frontend/src/pages/timeline-page.tsx`:

```typescript
import { Clapperboard } from "lucide-react";
import { Link } from "react-router-dom";

import { useVideos } from "@/hooks/use-videos";
import { useAppStore } from "@/store/app-store";

/**
 * Timeline / review entry point (handbook parts 06/13/21; Phase 14).
 * Lists the active project's videos; each row links to
 * `/timeline/:videoId` (`TimelineVideoPage`) for that video's waveform
 * and editable segment list. Does not pre-filter to videos that already
 * have translations — `TimelineVideoPage` itself shows a "no transcript
 * yet" empty state, the same posture every read endpoint in this app
 * already takes for a pipeline stage that hasn't run yet, and avoids an
 * extra translations fetch per row just to decide whether to show a
 * link. Gated on the active project id exactly like `VideosPage`.
 */
export function TimelinePage() {
  const activeProjectId = useAppStore((state) => state.activeProjectId);

  if (activeProjectId === null) {
    return (
      <section className="flex flex-col gap-6">
        <PageHeader />
        <div className="flex flex-col items-start gap-3 rounded-lg border border-dashed p-8">
          <p className="text-sm font-medium">Open a project to review its videos</p>
          <p className="text-sm text-muted-foreground">
            Open or create a project from the Projects page first.
          </p>
        </div>
      </section>
    );
  }

  return <ProjectVideoList projectId={activeProjectId} />;
}

function PageHeader() {
  return (
    <header className="flex flex-col gap-2">
      <h1 className="text-2xl font-semibold tracking-tight">Timeline</h1>
      <p className="text-sm text-muted-foreground">
        Pick a video to review and correct its Khmer translation.
      </p>
    </header>
  );
}

interface ProjectVideoListProps {
  readonly projectId: string;
}

function ProjectVideoList({ projectId }: ProjectVideoListProps) {
  const videosQuery = useVideos(projectId);

  return (
    <section className="flex flex-col gap-6">
      <PageHeader />
      {videosQuery.isLoading && (
        <p className="text-sm text-muted-foreground">Loading videos…</p>
      )}
      {videosQuery.isError && (
        <p className="text-sm text-destructive">Failed to load videos.</p>
      )}
      {videosQuery.data !== undefined && videosQuery.data.length === 0 && (
        <p className="text-sm text-muted-foreground">
          No videos in this project yet.
        </p>
      )}
      {videosQuery.data !== undefined && videosQuery.data.length > 0 && (
        <ul className="flex flex-col gap-2">
          {videosQuery.data.map((video) => (
            <li key={video.id}>
              <Link
                to={`/timeline/${video.id}`}
                className="flex items-center gap-3 rounded-lg border bg-background p-4 hover:bg-accent/30"
              >
                <Clapperboard aria-hidden="true" className="size-5 text-muted-foreground" />
                <span className="text-sm font-medium">{video.filename}</span>
              </Link>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
```

- [ ] **Step 4: Run the test to verify it passes**

Run: `cd frontend && npx vitest run src/pages/timeline-page.test.tsx`
Expected: PASS

- [ ] **Step 5: Run the frontend quality gate**

Run: `cd frontend && npm test && tsc -b`
Expected: no errors, all tests pass

- [ ] **Step 6: Commit**

```bash
git add frontend/src/pages/timeline-page.tsx frontend/src/pages/timeline-page.test.tsx
git commit -m "feat(frontend): TimelinePage lists videos, links to /timeline/:videoId"
```

---

## Task 10: Link from the video library to the review page

**Files:**
- Modify: `frontend/src/components/videos/video-list-item.tsx`
- Modify: `frontend/src/components/videos/video-list-item.test.tsx`

**Interfaces:**
- Consumes: none new (uses existing `transcript`/`video` state already in this component).
- Produces: a "Review & Edit" link rendered inside the existing transcript disclosure, pointing to `/timeline/${video.id}`.

- [ ] **Step 1: Write the failing test**

Add this test to `frontend/src/components/videos/video-list-item.test.tsx`, inside the existing `describe("transcript disclosure (Phase 9 WP-4; ADR-0011)", ...)` block (after line 275), directly after the `"shows the detected language on the disclosure button once a transcript exists"` test (after line 294) — it uses the same `listTranscriptsMock`/`makeTranscript`/`makeVideo`/`renderItem` helpers already established by that test:

```typescript
  it("links to the Phase 14 review page once a transcript exists", async () => {
    listTranscriptsMock.mockResolvedValue([makeTranscript()]);

    renderItem(makeVideo({ id: "video-1" }));

    const link = await screen.findByRole("link", { name: /review & edit/i });
    expect(link.getAttribute("href")).toBe("/timeline/video-1");
  });
```

- [ ] **Step 2: Run the test to verify it fails**

Run: `cd frontend && npx vitest run src/components/videos/video-list-item.test.tsx`
Expected: FAIL — no such link exists yet.

- [ ] **Step 3: Add the link**

In `frontend/src/components/videos/video-list-item.tsx`, update the component doc comment (lines 25–43) to note the new link — append this sentence to the existing comment, replacing "a later-phase concern)":

```
 * an inline audio player when the `tts` stage has synthesized that
 * segment's Khmer speech (ADR-0015 "API/frontend") — still read-only.
 * A "Review & Edit" link into Phase 14's `/timeline/:videoId` page is
 * the only mutation entry point from this row; the row itself stays
 * presentational.
```

Add the link inside the transcript disclosure, directly after the toggle `<Button>` (after line 172, before the `{transcriptExpanded && (`  block):

```typescript
          <Link
            to={`/timeline/${video.id}`}
            className="w-fit text-xs font-medium text-primary hover:underline"
          >
            Review & Edit
          </Link>
```

`Link` is already imported from `react-router-dom` at the top of this file (used for "View in Queue").

- [ ] **Step 4: Run the test to verify it passes**

Run: `cd frontend && npx vitest run src/components/videos/video-list-item.test.tsx`
Expected: PASS

- [ ] **Step 5: Run the full frontend quality gate**

Run: `cd frontend && npm test && tsc -b`
Expected: no errors, all tests pass

- [ ] **Step 6: Commit**

```bash
git add frontend/src/components/videos/video-list-item.tsx frontend/src/components/videos/video-list-item.test.tsx
git commit -m "feat(frontend): link video library rows to the Phase 14 review page"
```

---

## Final verification

- [ ] **Run the full backend gate:** `uv run --extra dev python -m ruff check . && uv run python -m mypy backend && uv run python -m pytest -q`
- [ ] **Run the full frontend gate:** `cd frontend && npm test && tsc -b`
- [ ] **Electron/Vite build sanity check:** `cd frontend && npm run build` (runs `tsc -b && vite build` per `frontend/package.json`)
- [ ] **Live check:** follow this project's established CDP-driven technique (Phases 10–13): launch the dev Electron shell, and since the synthetic test video produces zero real segments, verify the direct-component path instead — call `update_translation()` against a real seeded translation with a real `TtsOutput`, confirm the row is deleted, and confirm `GET /transcripts/{id}/translations` reflects the edit end-to-end through `TestClient`.
- [ ] **Update `TASKS.md`/`ROADMAP.md`:** mark Phase 14 complete per this project's established closure pattern ("docs: close Phase 14, plan Phase 15" commit), recording the scope decisions from `docs/superpowers/specs/2026-07-08-translation-review-design.md` in the sprint notes.
