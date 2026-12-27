"""Offline tests verifying resilient Reel TTS fallback, silence detection, and 88s duration support."""
from __future__ import annotations

import math
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from poster.render.reel import audio


def _write_tone_wav(path: Path, duration: float = 2.0, amp: float = 0.25) -> float:
    n = int(duration * audio.SAMPLE_RATE)
    samples = [amp * math.sin(math.tau * 440.0 * (i / audio.SAMPLE_RATE)) for i in range(n)]
    audio._write_stereo_wav(path, samples, samples)
    return duration


def _write_silent_wav(path: Path, duration: float = 2.0) -> float:
    n = int(duration * audio.SAMPLE_RATE)
    zeros = [0.0] * n
    audio._write_stereo_wav(path, zeros, zeros)
    return duration


def _sample_script(n_beats: int = 6) -> dict:
    beats = [{"kind": "hook", "spoken": "Big breaking tech news just dropped right now for developers everywhere."}]
    for i in range(1, n_beats):
        beats.append({"kind": "deep_dive", "spoken": f"Beat {i} explains the architecture, benchmarks, and real-world impact clearly."})
    return {"voice_vibe": "energetic_male", "beats": beats}


class ReelAudioResilienceTests(unittest.TestCase):
    def test_edge_tts_retries_with_sentence_boundary_and_backup_voice(self):
        script = _sample_script(6)
        calls: list[tuple[str | None, str]] = []

        def fake_edge(text, vibe, out_mp3, rate_str="+0%", *, voice_override=None, boundary="WordBoundary"):
            calls.append((voice_override, boundary))
            if len(calls) < 3:
                raise RuntimeError("Transient Edge WS 403 / NoAudioReceived")
            out_mp3.write_bytes(b"fake-mp3" * 200)
            return []

        def fake_convert(ffmpeg_bin, src, dst):
            _write_tone_wav(dst, duration=0.5)
            return 18.5

        with (
            tempfile.TemporaryDirectory() as tmp,
            patch.object(audio, "_synthesize_edge_tts", side_effect=fake_edge),
            patch.object(audio, "_convert_to_wav48", side_effect=fake_convert),
            patch.object(audio.time, "sleep", return_value=None),
            patch.dict(os.environ, {"REEL_VOICE_PROVIDER": "edge", "GEMINI_API_KEY": ""}),
        ):
            info = audio.synthesize_voiceover_and_timings(script, Path(tmp), "ffmpeg", allow_network=True)

        self.assertEqual(len(calls), 3)
        self.assertEqual(calls[0], ("en-US-AndrewMultilingualNeural", "WordBoundary"))
        self.assertEqual(calls[1], ("en-US-AndrewMultilingualNeural", "SentenceBoundary"))
        self.assertEqual(calls[2], ("en-US-GuyNeural", "SentenceBoundary"))
        self.assertEqual(info["provider"], "edge-tts:en-US-GuyNeural")
        self.assertGreater(len(info["word_timings"]), 10)

    def test_edge_failure_or_silence_automatically_falls_back_to_gemini_tts(self):
        script = _sample_script(6)

        def fake_edge_silent(text, vibe, out_mp3, rate_str="+0%", *, voice_override=None, boundary="WordBoundary"):
            out_mp3.write_bytes(b"silent-mp3" * 200)
            return []

        def fake_gemini(text, vibe, api_key, out_wav):
            _write_tone_wav(out_wav, duration=0.5)
            return 22.0

        def fake_convert(ffmpeg_bin, src, dst):
            if "voice_edge" in src.name:
                _write_silent_wav(dst, duration=0.5)
                return 20.0
            _write_tone_wav(dst, duration=0.5)
            return 22.0

        with (
            tempfile.TemporaryDirectory() as tmp,
            patch.object(audio, "_synthesize_edge_tts", side_effect=fake_edge_silent),
            patch.object(audio, "_synthesize_gemini_tts", side_effect=fake_gemini),
            patch.object(audio, "_convert_to_wav48", side_effect=fake_convert),
            patch.object(audio.time, "sleep", return_value=None),
            patch.dict(os.environ, {"REEL_VOICE_PROVIDER": "edge", "GEMINI_API_KEY": "test-gem-key"}),
        ):
            info = audio.synthesize_voiceover_and_timings(script, Path(tmp), "ffmpeg", allow_network=True)
            self.assertEqual(info["provider"], "gemini-tts:Puck")
            self.assertAlmostEqual(info["voice_duration"], 22.0, places=1)
            self.assertTrue(audio._wav_has_audible_signal(info["voice_wav"]))

    def test_long_9beat_reel_duration_is_not_truncated_at_58s(self):
        script = _sample_script(9)

        def fake_edge(text, vibe, out_mp3, rate_str="+0%", *, voice_override=None, boundary="WordBoundary"):
            out_mp3.write_bytes(b"fake-mp3" * 200)
            return []

        def fake_convert(ffmpeg_bin, src, dst):
            _write_tone_wav(dst, duration=0.5)
            return 68.0

        with (
            tempfile.TemporaryDirectory() as tmp,
            patch.object(audio, "_synthesize_edge_tts", side_effect=fake_edge),
            patch.object(audio, "_convert_to_wav48", side_effect=fake_convert),
            patch.dict(os.environ, {"REEL_VOICE_PROVIDER": "edge", "GEMINI_API_KEY": ""}),
        ):
            info = audio.synthesize_voiceover_and_timings(script, Path(tmp), "ffmpeg", allow_network=True)

        self.assertGreater(info["total_duration"], 68.0)
        self.assertLessEqual(info["total_duration"], 88.0)
        self.assertEqual(len(info["beat_windows"]), 9)

    def test_verify_mp4_audio_stream_detects_present_and_missing_audio(self):
        with tempfile.TemporaryDirectory() as tmp:
            fake_mp4 = Path(tmp) / "out.mp4"
            fake_mp4.write_bytes(b"mp4-bytes")

            class _Res:
                def __init__(self, stderr: str):
                    self.stderr = stderr
                    self.stdout = ""

            with patch.object(
                audio.subprocess,
                "run",
                return_value=_Res("Stream #0:0(und): Video: h264\nStream #0:1(und): Audio: aac (LC), 48000 Hz, stereo"),
            ):
                self.assertTrue(audio.verify_mp4_audio_stream("ffmpeg", fake_mp4))

            with patch.object(
                audio.subprocess,
                "run",
                return_value=_Res("Stream #0:0(und): Video: h264"),
            ):
                self.assertFalse(audio.verify_mp4_audio_stream("ffmpeg", fake_mp4))


if __name__ == "__main__":
    unittest.main()
