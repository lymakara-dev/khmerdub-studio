"""SRT/VTT subtitle text builders (Phase 18, ADR-0018).

Pure text generation — no I/O anywhere in this module. The
``ExportWorker`` feeds the video's ordered transcript segments and their
current translations through :func:`build_cues` (one call per content
mode: original / khmer / bilingual), then renders the cue list with
:func:`build_srt` / :func:`build_vtt` and writes the result itself.

Timestamps derive from segment ``start_ms``/``end_ms``: SRT uses
``HH:MM:SS,mmm`` and VTT ``HH:MM:SS.mmm`` (the comma/period separator is
the only formatting difference). SRT cues are numbered from 1 as its
format requires; VTT cues carry the same numeric identifiers (optional
per the WebVTT spec, and what keeps both formats trivially countable).
Content is NEVER truncated — long bilingual lines are the player's
problem, not clipped by us (ADR-0018, Risks).

Callers must encode the returned text as UTF-8 WITHOUT a BOM (broad
player compatibility for Khmer text — ADR-0018, Risks); Python's
``"utf-8"`` codec already never emits one.

:func:`parse_cue_start_times_ms` is the read-back half: it re-parses cue
start timestamps out of built subtitle text so the worker can validate
what actually landed on disk (cue count == segment count, monotonically
non-decreasing starts) instead of trusting what it meant to write.
"""

import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from enum import StrEnum
from uuid import UUID

from backend.app.domain.entities.transcript import TranscriptSegment

VTT_HEADER = "WEBVTT"


class SubtitleMode(StrEnum):
    """The three content modes every export-stage run materializes."""

    ORIGINAL = "original"
    KHMER = "khmer"
    BILINGUAL = "bilingual"


class SubtitleFormat(StrEnum):
    """The two subtitle file formats the export stage generates."""

    SRT = "srt"
    VTT = "vtt"


_TIMESTAMP_SEPARATOR: dict[SubtitleFormat, str] = {
    SubtitleFormat.SRT: ",",
    SubtitleFormat.VTT: ".",
}


@dataclass(frozen=True, slots=True)
class SubtitleCue:
    """One timed cue: a millisecond window and its text line(s)."""

    start_ms: int
    end_ms: int
    lines: tuple[str, ...]


def format_timestamp(milliseconds: int, subtitle_format: SubtitleFormat) -> str:
    """Format milliseconds as ``HH:MM:SS,mmm`` (SRT) or ``HH:MM:SS.mmm`` (VTT).

    Hours widen past two digits rather than wrap for content longer than
    99 hours (both formats permit it; wrapping would corrupt timing).
    """
    seconds, millis = divmod(milliseconds, 1000)
    minutes, secs = divmod(seconds, 60)
    hours, mins = divmod(minutes, 60)
    separator = _TIMESTAMP_SEPARATOR[subtitle_format]
    return f"{hours:02d}:{mins:02d}:{secs:02d}{separator}{millis:03d}"


def build_cues(
    segments: Sequence[TranscriptSegment],
    translated_text_by_segment: Mapping[UUID, str],
    mode: SubtitleMode,
) -> tuple[list[SubtitleCue], list[UUID]]:
    """Build one cue per segment for a content mode.

    Returns ``(cues, untranslated_segment_ids)``. A segment with no
    translation degrades gracefully in the khmer/bilingual modes: its cue
    carries the original text (a single line, even in bilingual mode —
    duplicating the same text on two lines helps nobody) and its id lands
    in the second list so the caller can log ONE warning per affected
    mode run (ADR-0018: subtitles remain useful). The original mode never
    reads translations, so its second list is always empty.
    """
    cues: list[SubtitleCue] = []
    untranslated_segment_ids: list[UUID] = []
    for segment in segments:
        if mode is SubtitleMode.ORIGINAL:
            lines: tuple[str, ...] = (segment.text,)
        else:
            translated_text = translated_text_by_segment.get(segment.id)
            if translated_text is None:
                untranslated_segment_ids.append(segment.id)
                lines = (segment.text,)
            elif mode is SubtitleMode.KHMER:
                lines = (translated_text,)
            else:  # SubtitleMode.BILINGUAL: original line + khmer line
                lines = (segment.text, translated_text)
        cues.append(
            SubtitleCue(
                start_ms=segment.start_ms, end_ms=segment.end_ms, lines=lines
            )
        )
    return cues, untranslated_segment_ids


def _cue_block(number: int, cue: SubtitleCue, subtitle_format: SubtitleFormat) -> str:
    """Render one numbered cue block (shared SRT/VTT shape)."""
    start = format_timestamp(cue.start_ms, subtitle_format)
    end = format_timestamp(cue.end_ms, subtitle_format)
    return "\n".join([str(number), f"{start} --> {end}", *cue.lines])


def build_srt(cues: Sequence[SubtitleCue]) -> str:
    """Render cues as an SRT document (cues numbered from 1)."""
    blocks = [
        _cue_block(number, cue, SubtitleFormat.SRT)
        for number, cue in enumerate(cues, start=1)
    ]
    if not blocks:
        return ""
    return "\n\n".join(blocks) + "\n"


def build_vtt(cues: Sequence[SubtitleCue]) -> str:
    """Render cues as a WebVTT document (``WEBVTT`` header, numbered cues)."""
    blocks = [
        _cue_block(number, cue, SubtitleFormat.VTT)
        for number, cue in enumerate(cues, start=1)
    ]
    return "\n\n".join([VTT_HEADER, *blocks]) + "\n"


def parse_cue_start_times_ms(
    content: str, subtitle_format: SubtitleFormat
) -> list[int]:
    """Parse cue start timestamps (ms) back out of built subtitle text.

    The read-back validation aid: the returned list's length is the cue
    count, and its ordering exposes any non-monotonic start times. Only
    the format's own timestamp separator matches — an SRT file that
    somehow got VTT punctuation (or vice versa) parses as zero cues and
    fails the caller's count check rather than passing quietly.
    """
    separator = re.escape(_TIMESTAMP_SEPARATOR[subtitle_format])
    pattern = re.compile(
        rf"^(\d{{2,}}):(\d{{2}}):(\d{{2}}){separator}(\d{{3}}) --> ",
        re.MULTILINE,
    )
    return [
        (int(hours) * 3600 + int(minutes) * 60 + int(seconds)) * 1000 + int(millis)
        for hours, minutes, seconds, millis in pattern.findall(content)
    ]
