"""WAV file writing from raw PCM samples (ADR-0015, part 22).

The mirror image of ``waveform.py``'s stdlib ``wave`` *read*: writes a
mono 16-bit PCM WAV file from already-int16 samples using the same
``wave``/``array`` modules and no extra dependency. Pure I/O — this
module knows only its samples/sample rate/output path, never
``Settings`` or a video/segment id (mirroring ``waveform.py``'s
posture) — so it is independently testable and reusable by the WP-2 TTS
stage worker (not built by this package) once it has a
``SynthesizedAudio`` result to persist to
``<data_directory>/media/<video_id>/tts/<segment_id>.wav``.

Per ADR-0015's stage semantics, providers return raw samples and the
*stage worker* writes the final segment file — this helper is the
reusable low-level piece that WP-2 imports to do that writing, not
something ``MmsTtsProvider`` calls itself.
"""

import array
import wave
from pathlib import Path

#: ``MmsTtsProvider.synthesize`` always returns signed 16-bit PCM
#: (see ``SynthesizedAudio``'s docstring); this is the only sample
#: width this module supports, mirroring ``waveform.py``'s posture.
_SAMPLE_WIDTH_BYTES = 2
_SIGNED_16BIT_TYPECODE = "h"
_CHANNELS = 1


def write_wav(
    samples: tuple[int, ...], sample_rate: int, output_path: Path
) -> None:
    """Write ``samples`` (signed 16-bit PCM, mono) to ``output_path`` as a WAV file.

    ``output_path``'s parent directory must already exist; this function
    performs no path management (mirrors ``compute_waveform``'s pure-I/O
    posture) — the caller (the WP-2 stage worker) owns the per-video
    media directory's creation.
    """
    packed = array.array(_SIGNED_16BIT_TYPECODE, samples)
    with wave.open(str(output_path), "wb") as wav_file:
        wav_file.setnchannels(_CHANNELS)
        wav_file.setsampwidth(_SAMPLE_WIDTH_BYTES)
        wav_file.setframerate(sample_rate)
        wav_file.writeframes(packed.tobytes())
