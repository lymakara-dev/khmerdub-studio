"""Subtitle builder tests (Phase 18, ADR-0018): pure SRT/VTT text generation.

Real Khmer strings round-trip through actual file writes/reads (the
UTF-8-without-BOM risk ADR-0018 calls out is only provable against real
bytes on disk), timestamp formatting covers the 0 ms and >1 h edges, and
the parse helper is exercised as the read-back validation aid the
``ExportWorker`` builds on.
"""

from pathlib import Path
from uuid import UUID, uuid4

import pytest

from backend.app.domain.entities.transcript import TranscriptSegment
from backend.app.infrastructure.subtitles import (
    VTT_HEADER,
    SubtitleCue,
    SubtitleFormat,
    SubtitleMode,
    build_cues,
    build_srt,
    build_vtt,
    format_timestamp,
    parse_cue_start_times_ms,
)

_KHMER_HELLO = "ជំរាបសួរ"  # "hello"
_KHMER_WORLD = "ពិភពលោក"  # "world"

_UTF8_BOM = b"\xef\xbb\xbf"


def _segment(
    sequence: int, start_ms: int, end_ms: int, text: str
) -> TranscriptSegment:
    """Build a detached segment (no DB) for the pure builders."""
    return TranscriptSegment(
        transcript_id=uuid4(),
        sequence=sequence,
        start_ms=start_ms,
        end_ms=end_ms,
        text=text,
    )


# -- timestamp formatting -----------------------------------------------------


@pytest.mark.parametrize(
    ("milliseconds", "expected_srt", "expected_vtt"),
    [
        (0, "00:00:00,000", "00:00:00.000"),
        (7, "00:00:00,007", "00:00:00.007"),
        (59_999, "00:00:59,999", "00:00:59.999"),
        (60_000, "00:01:00,000", "00:01:00.000"),
        (3_599_999, "00:59:59,999", "00:59:59.999"),
        # > 1 hour: 1h 1m 1s 4ms
        (3_661_004, "01:01:01,004", "01:01:01.004"),
        # > 99 hours: the hours field widens rather than wraps
        (360_000_000, "100:00:00,000", "100:00:00.000"),
    ],
)
def test_format_timestamp_srt_comma_vtt_period(
    milliseconds: int, expected_srt: str, expected_vtt: str
) -> None:
    """SRT uses ``HH:MM:SS,mmm``; VTT ``HH:MM:SS.mmm`` — same digits."""
    assert format_timestamp(milliseconds, SubtitleFormat.SRT) == expected_srt
    assert format_timestamp(milliseconds, SubtitleFormat.VTT) == expected_vtt


# -- build_cues: the three content modes --------------------------------------


def test_build_cues_original_mode_uses_segment_text_only() -> None:
    """Original mode carries the recognized text and ignores translations."""
    segments = [_segment(0, 0, 1_000, "hello"), _segment(1, 1_000, 2_500, "world")]
    translations = {segments[0].id: _KHMER_HELLO, segments[1].id: _KHMER_WORLD}

    cues, untranslated = build_cues(segments, translations, SubtitleMode.ORIGINAL)

    assert [cue.lines for cue in cues] == [("hello",), ("world",)]
    assert [(cue.start_ms, cue.end_ms) for cue in cues] == [(0, 1_000), (1_000, 2_500)]
    assert untranslated == []


def test_build_cues_khmer_mode_uses_translated_text() -> None:
    """Khmer mode carries each segment's translated text."""
    segments = [_segment(0, 0, 1_000, "hello"), _segment(1, 1_000, 2_500, "world")]
    translations = {segments[0].id: _KHMER_HELLO, segments[1].id: _KHMER_WORLD}

    cues, untranslated = build_cues(segments, translations, SubtitleMode.KHMER)

    assert [cue.lines for cue in cues] == [(_KHMER_HELLO,), (_KHMER_WORLD,)]
    assert untranslated == []


def test_build_cues_bilingual_mode_stacks_original_then_khmer_line() -> None:
    """Bilingual cues carry two lines: original first, khmer second."""
    segments = [_segment(0, 0, 1_000, "hello")]
    translations = {segments[0].id: _KHMER_HELLO}

    cues, _untranslated = build_cues(segments, translations, SubtitleMode.BILINGUAL)

    assert cues[0].lines == ("hello", _KHMER_HELLO)


def test_build_cues_untranslated_segment_degrades_to_original_text() -> None:
    """A translation-less segment keeps its original text and is reported."""
    segments = [_segment(0, 0, 1_000, "hello"), _segment(1, 1_000, 2_500, "world")]
    translations = {segments[0].id: _KHMER_HELLO}  # second segment untranslated

    khmer_cues, khmer_untranslated = build_cues(
        segments, translations, SubtitleMode.KHMER
    )
    bilingual_cues, bilingual_untranslated = build_cues(
        segments, translations, SubtitleMode.BILINGUAL
    )
    _original_cues, original_untranslated = build_cues(
        segments, translations, SubtitleMode.ORIGINAL
    )

    assert khmer_cues[1].lines == ("world",)
    # No duplicated identical lines: the degraded bilingual cue is the
    # single original line, not "world" twice.
    assert bilingual_cues[1].lines == ("world",)
    assert khmer_untranslated == [segments[1].id]
    assert bilingual_untranslated == [segments[1].id]
    assert original_untranslated == []


def test_build_cues_never_truncates_long_text() -> None:
    """Long lines pass through intact (the player's problem, ADR-0018)."""
    long_khmer = _KHMER_HELLO * 500
    segments = [_segment(0, 0, 1_000, "x" * 4_000)]
    translations = {segments[0].id: long_khmer}

    cues, _untranslated = build_cues(segments, translations, SubtitleMode.BILINGUAL)

    assert cues[0].lines == ("x" * 4_000, long_khmer)
    assert long_khmer in build_srt(cues)
    assert long_khmer in build_vtt(cues)


# -- build_srt / build_vtt document shape --------------------------------------


def _two_khmer_cues() -> list[SubtitleCue]:
    return [
        SubtitleCue(start_ms=0, end_ms=1_000, lines=(_KHMER_HELLO,)),
        SubtitleCue(start_ms=3_661_004, end_ms=3_662_000, lines=(_KHMER_WORLD,)),
    ]


def test_build_srt_numbers_cues_from_one_with_comma_timestamps() -> None:
    """The SRT document: numbered blocks, comma timestamps, blank-line gaps."""
    content = build_srt(_two_khmer_cues())

    assert content == (
        "1\n"
        f"00:00:00,000 --> 00:00:01,000\n{_KHMER_HELLO}\n"
        "\n"
        "2\n"
        f"01:01:01,004 --> 01:01:02,000\n{_KHMER_WORLD}\n"
    )


def test_build_vtt_starts_with_webvtt_header_and_period_timestamps() -> None:
    """The VTT document: ``WEBVTT`` header, then numbered period-timestamp cues."""
    content = build_vtt(_two_khmer_cues())

    assert content == (
        "WEBVTT\n"
        "\n"
        "1\n"
        f"00:00:00.000 --> 00:00:01.000\n{_KHMER_HELLO}\n"
        "\n"
        "2\n"
        f"01:01:01.004 --> 01:01:02.000\n{_KHMER_WORLD}\n"
    )
    assert content.startswith(f"{VTT_HEADER}\n")


def test_build_srt_bilingual_cue_is_two_lines_in_one_block() -> None:
    """A bilingual cue renders both lines inside a single numbered block."""
    cues = [SubtitleCue(start_ms=0, end_ms=500, lines=("hello", _KHMER_HELLO))]

    content = build_srt(cues)

    assert f"00:00:00,000 --> 00:00:00,500\nhello\n{_KHMER_HELLO}\n" in content
    assert parse_cue_start_times_ms(content, SubtitleFormat.SRT) == [0]


def test_builders_handle_zero_cues() -> None:
    """Zero cues: empty SRT, header-only VTT (the worker skips before this)."""
    assert build_srt([]) == ""
    assert build_vtt([]) == "WEBVTT\n"


# -- Khmer round-trip through real files (UTF-8, no BOM) -----------------------


def test_khmer_text_round_trips_through_file_write_and_read(
    tmp_path: Path,
) -> None:
    """Real Khmer strings survive an actual disk write/read byte-for-byte."""
    cues = _two_khmer_cues()
    srt_path = tmp_path / "khmer.srt"
    vtt_path = tmp_path / "khmer.vtt"
    srt_path.write_text(build_srt(cues), encoding="utf-8", newline="\n")
    vtt_path.write_text(build_vtt(cues), encoding="utf-8", newline="\n")

    srt_read_back = srt_path.read_text(encoding="utf-8")
    vtt_read_back = vtt_path.read_text(encoding="utf-8")

    assert _KHMER_HELLO in srt_read_back
    assert _KHMER_WORLD in srt_read_back
    assert _KHMER_HELLO in vtt_read_back
    assert srt_read_back == build_srt(cues)
    assert vtt_read_back == build_vtt(cues)
    # timestamps parse back out of the on-disk bytes
    assert parse_cue_start_times_ms(srt_read_back, SubtitleFormat.SRT) == [
        0,
        3_661_004,
    ]
    assert parse_cue_start_times_ms(vtt_read_back, SubtitleFormat.VTT) == [
        0,
        3_661_004,
    ]


def test_written_subtitle_files_have_no_bom(tmp_path: Path) -> None:
    """The first bytes on disk are the content itself — never a UTF-8 BOM."""
    cues = _two_khmer_cues()
    srt_path = tmp_path / "khmer.srt"
    vtt_path = tmp_path / "khmer.vtt"
    srt_path.write_text(build_srt(cues), encoding="utf-8", newline="\n")
    vtt_path.write_text(build_vtt(cues), encoding="utf-8", newline="\n")

    srt_bytes = srt_path.read_bytes()
    vtt_bytes = vtt_path.read_bytes()

    assert not srt_bytes.startswith(_UTF8_BOM)
    assert not vtt_bytes.startswith(_UTF8_BOM)
    assert srt_bytes.startswith(b"1\n")
    assert vtt_bytes.startswith(b"WEBVTT\n")


# -- parse_cue_start_times_ms (the read-back validation aid) -------------------


def test_parse_cue_start_times_reports_document_order() -> None:
    """Start times come back in document order, exposing non-monotonic cues."""
    cues = [
        SubtitleCue(start_ms=5_000, end_ms=6_000, lines=("late",)),
        SubtitleCue(start_ms=1_000, end_ms=2_000, lines=("early",)),
    ]

    assert parse_cue_start_times_ms(build_srt(cues), SubtitleFormat.SRT) == [
        5_000,
        1_000,
    ]


def test_parse_cue_start_times_rejects_the_other_formats_separator() -> None:
    """SRT parsing never counts VTT timestamps, and vice versa."""
    cues = _two_khmer_cues()

    assert parse_cue_start_times_ms(build_vtt(cues), SubtitleFormat.SRT) == []
    assert parse_cue_start_times_ms(build_srt(cues), SubtitleFormat.VTT) == []


def test_parse_cue_start_times_ignores_cue_text_that_looks_like_numbers() -> None:
    """Cue text lines never parse as timestamps (only ``-->`` lines match)."""
    cues = [
        SubtitleCue(
            start_ms=0,
            end_ms=1_000,
            lines=("12:34:56,789 is a time of day, not a cue header",),
        )
    ]

    starts = parse_cue_start_times_ms(build_srt(cues), SubtitleFormat.SRT)

    assert starts == [0]


def test_build_cues_accepts_uuid_keyed_mapping() -> None:
    """The mapping is keyed by segment id (UUID), matching repository output."""
    segment = _segment(0, 0, 1_000, "hello")
    translations: dict[UUID, str] = {segment.id: _KHMER_HELLO}

    cues, untranslated = build_cues([segment], translations, SubtitleMode.KHMER)

    assert cues[0].lines == (_KHMER_HELLO,)
    assert untranslated == []
