"""Reel audio: neural voiceover (Edge/Gemini TTS), synthesized BGM/SFX and final mastering.
"""
from __future__ import annotations

import asyncio
import base64
import logging
import math
import os
import random
import re
import shutil
import subprocess
import time
import wave
from array import array
from pathlib import Path
from typing import Any

import requests

LOGGER = logging.getLogger(__name__)

SAMPLE_RATE = 48_000
GEMINI_TTS_URL = "https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash-preview-tts:generateContent"


EDGE_VOICES = {
    "energetic_male": "en-US-AndrewMultilingualNeural",
    "crisp_female": "en-US-AvaMultilingualNeural",
    "british_tech": "en-GB-RyanNeural",
    "hype_gaming": "en-US-BrianNeural",
}

# Standard non-multilingual Edge neural voices used automatically when a primary voice flakes.
EDGE_FALLBACK_VOICES = {
    "energetic_male": "en-US-GuyNeural",
    "crisp_female": "en-US-JennyNeural",
    "british_tech": "en-GB-SoniaNeural",
    "hype_gaming": "en-US-ChristopherNeural",
}


GEMINI_VOICES = {
    "energetic_male": "Puck",
    "crisp_female": "Aoede",
    "british_tech": "Charon",
    "hype_gaming": "Fenrir",
}


def find_ffmpeg_binary() -> str | None:
    """Locate system ffmpeg or fall back to imageio-ffmpeg's bundled binary."""
    override = os.getenv("FFMPEG_BIN", "").strip()
    if override and Path(override).is_file():
        return override
    sys_ff = shutil.which("ffmpeg")
    if sys_ff:
        return sys_ff
    try:
        import imageio_ffmpeg

        exe = imageio_ffmpeg.get_ffmpeg_exe()
        if exe and Path(exe).is_file():
            return exe
    except Exception:
        pass
    return None


def _wav_duration(path: Path) -> float:
    with wave.open(str(path), "rb") as wf:
        frames = wf.getnframes()
        rate = wf.getframerate() or SAMPLE_RATE
        return frames / float(rate)


def _wav_peak_amplitude(path: Path) -> float:
    """Return normalized peak sample amplitude (0.0-1.0) of a 16-bit PCM WAV file."""
    if not path.is_file() or path.stat().st_size <= 44:
        return 0.0
    try:
        with wave.open(str(path), "rb") as wf:
            if wf.getsampwidth() != 2:
                return 1.0  # Non-16-bit PCM: skip silence check rather than false-failing.
            n_frames = wf.getnframes()
            if n_frames <= 0:
                return 0.0
            # Sample up to ~200k frames strided across the file so check is instantaneous (<5ms).
            raw = wf.readframes(n_frames)
        samples = array("h")
        samples.frombytes(raw)
        if not samples:
            return 0.0
        step = max(1, len(samples) // 120_000)
        peak = max(abs(samples[i]) for i in range(0, len(samples), step))
        return peak / 32768.0
    except Exception:
        return 0.0


def _wav_has_audible_signal(path: Path, min_peak: float = 0.008) -> bool:
    """Verify a synthesized WAV file actually contains audible audio (not empty or pure silence)."""
    return _wav_peak_amplitude(path) >= min_peak


def verify_mp4_audio_stream(ffmpeg_bin: str, mp4_path: Path) -> bool:
    """Verify the muxed MP4 file actually contains an audio track."""
    if not mp4_path.is_file() or mp4_path.stat().st_size == 0:
        return False
    try:
        res = subprocess.run(
            [ffmpeg_bin, "-hide_banner", "-i", str(mp4_path)],
            capture_output=True,
            text=True,
            timeout=15,
        )
        info = (res.stderr or "") + (res.stdout or "")
        return bool(re.search(r"Stream\s+#\d+:\d+.*Audio:", info))
    except Exception:
        return False


def _write_stereo_wav(path: Path, left: list[float], right: list[float], rate: int = SAMPLE_RATE) -> Path:
    n = min(len(left), len(right))
    interleaved = array("h", [0] * (n * 2))
    for i in range(n):
        lv = max(-0.98, min(0.98, left[i]))
        rv = max(-0.98, min(0.98, right[i]))
        interleaved[i * 2] = int(lv * 32767.0)
        interleaved[i * 2 + 1] = int(rv * 32767.0)
    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(rate)
        wf.writeframes(interleaved.tobytes())
    return path


def _estimate_word_timings(text: str, total_duration: float, start_offset: float = 0.08) -> list[dict[str, Any]]:
    """Estimate natural syllable-weighted word timestamps when a TTS provider omits WordBoundary events."""
    tokens = [w for w in text.split() if w.strip()]
    if not tokens:
        return []
    usable = max(0.5, total_duration - start_offset - 0.12)
    weights = [max(1.0, len(re.sub(r"[^A-Za-z0-9]", "", w)) * 0.45 + (1.2 if w[-1] in ".!?" else 0.0)) for w in tokens]
    total_w = sum(weights) or 1.0
    cursor = start_offset
    result: list[dict[str, Any]] = []
    for tok, wt in zip(tokens, weights, strict=True):
        dur = usable * (wt / total_w)
        result.append({"start": round(cursor, 3), "end": round(cursor + dur, 3), "word": tok})
        cursor += dur
    return result


DEFAULT_VOICE_RATE = "+0%"
_VOICE_RATE_RE = re.compile(r"^([+-]?)(\d{1,2})%$")


def resolve_voice_rate() -> str:
    """Resolve optional REEL_VOICE_RATE override (e.g. '+0%', '+5%'); defaults to normal speed ('+0%')."""
    raw = os.getenv("REEL_VOICE_RATE", "").strip()
    if not raw:
        return DEFAULT_VOICE_RATE
    match = _VOICE_RATE_RE.match(raw)
    if not match:
        LOGGER.warning("[Reel Audio] Ignoring invalid REEL_VOICE_RATE=%r; using %s.", raw, DEFAULT_VOICE_RATE)
        return DEFAULT_VOICE_RATE
    sign, digits = match.groups()
    return f"{sign or '+'}{int(digits)}%"


def _synthesize_edge_tts(
    text: str,
    voice_vibe: str,
    out_mp3: Path,
    rate_str: str = DEFAULT_VOICE_RATE,
    *,
    voice_override: str | None = None,
    boundary: str = "WordBoundary",
) -> list[dict[str, Any]]:
    import edge_tts

    voice = voice_override or EDGE_VOICES.get(voice_vibe, EDGE_VOICES["energetic_male"])

    async def _run() -> list[dict[str, Any]]:
        comm = edge_tts.Communicate(text, voice, rate=rate_str, boundary=boundary)
        words: list[dict[str, Any]] = []
        audio_bytes = 0
        with out_mp3.open("wb") as fh:
            async for chunk in comm.stream():
                ctype = chunk.get("type")
                if ctype == "audio":
                    data = chunk.get("data") or b""
                    if data:
                        fh.write(data)
                        audio_bytes += len(data)
                elif ctype == "WordBoundary":
                    start_s = float(chunk["offset"]) / 1e7
                    dur_s = max(0.05, float(chunk["duration"]) / 1e7)
                    w_txt = str(chunk.get("text") or "").strip()
                    if w_txt:
                        words.append({"start": round(start_s, 3), "end": round(start_s + dur_s, 3), "word": w_txt})
        if audio_bytes < 512:
            raise RuntimeError(f"Edge TTS returned empty/tiny audio ({audio_bytes} bytes) for voice={voice}")
        return words

    return asyncio.run(_run())


def _synthesize_gemini_tts(text: str, voice_vibe: str, api_key: str, out_wav: Path) -> float:
    voice = GEMINI_VOICES.get(voice_vibe, "Puck")
    resp = requests.post(
        GEMINI_TTS_URL,
        headers={
            "Content-Type": "application/json",
            "x-goog-api-key": api_key,
        },
        json={
            "contents": [{"parts": [{"text": f"Speak clearly, naturally, and at a normal conversational pace like an engaging tech explainer: {text}"}]}],
            "generationConfig": {
                "responseModalities": ["AUDIO"],
                "speechConfig": {"voiceConfig": {"prebuiltVoiceConfig": {"voiceName": voice}}},
            },
        },
        timeout=(10, 45),
    )
    resp.raise_for_status()
    candidates = resp.json().get("candidates") or []
    parts = ((candidates[0].get("content") or {}).get("parts") or []) if candidates else []
    for part in parts:
        inline = part.get("inlineData") or part.get("inline_data") if isinstance(part, dict) else None
        b64_data = inline.get("data") if isinstance(inline, dict) else None
        if isinstance(b64_data, str) and b64_data:
            pcm = base64.b64decode(b64_data)
            if len(pcm) < 2048:
                raise ValueError(f"Gemini TTS returned tiny PCM payload ({len(pcm)} bytes).")
            with wave.open(str(out_wav), "wb") as wf:
                wf.setnchannels(1)
                wf.setsampwidth(2)
                wf.setframerate(24_000)
                wf.writeframes(pcm)
            return _wav_duration(out_wav)
    raise ValueError("Gemini TTS response lacked audio inlineData.")


def _convert_to_wav48(ffmpeg_bin: str, src: Path, dst: Path) -> float:
    cmd = [
        ffmpeg_bin,
        "-y",
        "-i",
        str(src),
        "-ar",
        str(SAMPLE_RATE),
        "-ac",
        "2",
        "-c:a",
        "pcm_s16le",
        str(dst),
    ]
    res = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
    if res.returncode != 0 or not dst.is_file():
        raise RuntimeError(f"FFmpeg WAV conversion failed: {res.stderr[:200]}")
    return _wav_duration(dst)


def _compute_beat_windows(
    beats: list[dict[str, Any]],
    word_timings: list[dict[str, Any]],
    total_duration: float,
) -> list[tuple[float, float]]:
    """Align the visual scene cuts precisely onto the spoken beat boundaries."""
    n_beats = max(1, len(beats))
    beat_word_counts = [max(1, len(re.findall(r"[A-Za-z0-9']+", str(b.get("spoken") or "")))) for b in beats]
    total_expected = sum(beat_word_counts) or 1

    if word_timings and len(word_timings) >= n_beats:
        boundaries = [0.0]
        acc_words = 0
        for b_idx in range(n_beats - 1):
            acc_words += beat_word_counts[b_idx]
            mapped_idx = min(
                len(word_timings) - 1,
                max(b_idx, int(round(acc_words * len(word_timings) / total_expected)) - 1),
            )
            cut_t = float(word_timings[mapped_idx]["end"]) + 0.06
            # Enforce comfortable screen time per beat so every scene is easy to digest.
            min_beat = 2.6 if total_duration >= 30.0 else 1.5
            tail_min = 2.4 if total_duration >= 30.0 else 1.4
            min_t = boundaries[-1] + min_beat
            max_t = total_duration - (n_beats - 1 - b_idx) * tail_min
            boundaries.append(round(max(min_t, min(max_t, cut_t)), 3))
        boundaries.append(round(total_duration, 3))
        return [(boundaries[i], boundaries[i + 1]) for i in range(n_beats)]

    # Proportional fallback when no word timestamps exist.
    boundaries = [0.0]
    acc = 0.0
    for cnt in beat_word_counts[:-1]:
        acc += total_duration * (cnt / total_expected)
        boundaries.append(round(acc, 3))
    boundaries.append(round(total_duration, 3))
    return [(boundaries[i], boundaries[i + 1]) for i in range(n_beats)]


def _try_edge_tts_with_retries(
    full_text: str,
    voice_vibe: str,
    work_dir: Path,
    ffmpeg_bin: str,
    voice_wav: Path,
) -> tuple[float, list[dict[str, Any]], str] | None:
    """Attempt Edge TTS with 3 resilient fallbacks (WordBoundary -> SentenceBoundary -> standard neural voice)."""
    primary_voice = EDGE_VOICES.get(voice_vibe, EDGE_VOICES["energetic_male"])
    backup_voice = EDGE_FALLBACK_VOICES.get(voice_vibe, "en-US-GuyNeural")
    rate_str = resolve_voice_rate()
    attempts = (
        (primary_voice, "WordBoundary", 0.0),
        (primary_voice, "SentenceBoundary", 0.8),
        (backup_voice, "SentenceBoundary", 1.8),
    )
    for idx, (voice_name, boundary, delay_s) in enumerate(attempts, start=1):
        if delay_s > 0:
            time.sleep(delay_s)
        raw_mp3 = work_dir / f"voice_edge_{idx}.mp3"
        try:
            words = _synthesize_edge_tts(
                full_text,
                voice_vibe,
                raw_mp3,
                rate_str=rate_str,
                voice_override=voice_name,
                boundary=boundary,
            )
            dur = _convert_to_wav48(ffmpeg_bin, raw_mp3, voice_wav)
            if dur < 1.0 or not _wav_has_audible_signal(voice_wav):
                raise RuntimeError(f"Converted Edge WAV is silent or too short (dur={dur:.2f}s)")
            if not words:
                words = _estimate_word_timings(full_text, dur)
            return dur, words, f"edge-tts:{voice_name}"
        except Exception as error:
            if voice_wav.is_file():
                voice_wav.unlink(missing_ok=True)
            LOGGER.warning(
                "[Reel Audio] edge-tts attempt %d/3 failed (voice=%s, boundary=%s, %s: %s).",
                idx,
                voice_name,
                boundary,
                type(error).__name__,
                str(error)[:140],
            )
    return None


def _try_gemini_tts_with_retries(
    full_text: str,
    voice_vibe: str,
    gemini_key: str,
    work_dir: Path,
    ffmpeg_bin: str,
    voice_wav: Path,
) -> tuple[float, list[dict[str, Any]], str] | None:
    """Attempt Gemini neural TTS with 2 tries and audible-signal verification."""
    for attempt in range(1, 3):
        if attempt > 1:
            time.sleep(1.5)
        raw_gem = work_dir / f"voice_gemini_{attempt}.wav"
        try:
            raw_dur = _synthesize_gemini_tts(full_text, voice_vibe, gemini_key, raw_gem)
            dur = _convert_to_wav48(ffmpeg_bin, raw_gem, voice_wav)
            if dur < 1.0 or not _wav_has_audible_signal(voice_wav):
                raise RuntimeError(f"Converted Gemini WAV is silent or too short (dur={dur:.2f}s)")
            words = _estimate_word_timings(full_text, raw_dur)
            return dur, words, f"gemini-tts:{GEMINI_VOICES.get(voice_vibe, 'Puck')}"
        except Exception as error:
            if voice_wav.is_file():
                voice_wav.unlink(missing_ok=True)
            LOGGER.warning(
                "[Reel Audio] Gemini TTS attempt %d/2 failed (%s: %s).",
                attempt,
                type(error).__name__,
                str(error)[:140],
            )
    return None


def synthesize_voiceover_and_timings(
    reel_script: dict[str, Any],
    work_dir: Path,
    ffmpeg_bin: str,
    *,
    allow_network: bool = True,
) -> dict[str, Any]:
    """Synthesize neural voiceover with retry + automatic Edge <-> Gemini cross-fallback."""
    beats = reel_script.get("beats") or []
    full_text = " ".join(str(b.get("spoken") or "").strip() for b in beats if str(b.get("spoken") or "").strip())
    voice_vibe = str(reel_script.get("voice_vibe") or "energetic_male")
    voice_wav = work_dir / "voice_48k.wav"

    started = time.monotonic()
    word_timings: list[dict[str, Any]] = []
    provider_used = "offline_silent"
    duration = 14.5

    if allow_network and full_text:
        pref = os.getenv("REEL_VOICE_PROVIDER", "edge").strip().lower()
        gemini_key = os.getenv("GEMINI_API_KEY", "").strip()

        provider_order = ["gemini", "edge"] if (pref == "gemini" and gemini_key) else ["edge", "gemini"]
        for prov in provider_order:
            if prov == "gemini":
                if not gemini_key:
                    continue
                res = _try_gemini_tts_with_retries(full_text, voice_vibe, gemini_key, work_dir, ffmpeg_bin, voice_wav)
            else:
                res = _try_edge_tts_with_retries(full_text, voice_vibe, work_dir, ffmpeg_bin, voice_wav)
            if res is not None:
                duration, word_timings, provider_used = res
                break

        if provider_used == "offline_silent":
            LOGGER.warning("[Reel Audio] All neural TTS providers failed; falling back to timed silent bed.")

    if not voice_wav.is_file():
        # Offline/test fallback: normal conversational pacing (~2.55 words/sec) + deterministic word timings.
        w_cnt = len(full_text.split()) if full_text else 36
        duration = round(max(14.5, min(82.0, w_cnt / 2.55)), 2)
        n_samples = int(duration * SAMPLE_RATE)
        _write_stereo_wav(voice_wav, [0.0] * n_samples, [0.0] * n_samples)
        word_timings = _estimate_word_timings(full_text or "Tech update preview", duration - 0.6)

    # Add a calm 0.90s breath at the end so the interactive closer settles cleanly (up to 88s for 6-9 beat Reels).
    final_duration = round(max(12.0, min(88.0, duration + 0.90)), 3)
    beat_windows = _compute_beat_windows(beats, word_timings, final_duration)

    LOGGER.info(
        "[Reel Audio] Voice ready (%s) | duration=%.2fs (reel=%.2fs) | words=%d | cuts=%s | %.2fs",
        provider_used,
        duration,
        final_duration,
        len(word_timings),
        [round(w[0], 2) for w in beat_windows],
        time.monotonic() - started,
    )
    return {
        "voice_wav": voice_wav,
        "provider": provider_used,
        "voice_duration": duration,
        "total_duration": final_duration,
        "word_timings": word_timings,
        "beat_windows": beat_windows,
    }


def synthesize_bgm_wav(out_wav: Path, duration: float, mood: str = "clean_minimal", seed: int = 42) -> Path:
    """Synthesize a clean, royalty-free stereo modern synth score with dynamic multi-act arrangement."""
    n = max(1, int(duration * SAMPLE_RATE))
    rng = random.Random(seed + 17)

    # Musical presets: (bpm, bass_roots_hz, chord_ratios, pluck_pattern_freqs)
    presets: dict[str, tuple[float, tuple[float, ...], tuple[float, ...], tuple[float, ...]]] = {
        "cyber_pulse": (118.0, (73.42, 73.42, 87.31, 65.41), (1.0, 1.5, 2.0), (293.66, 349.23, 440.0, 523.25)),
        "dark_tension": (108.0, (65.41, 65.41, 61.74, 58.27), (1.0, 1.498, 1.782), (261.63, 311.13, 392.0, 311.13)),
        "arcade_drive": (124.0, (82.41, 98.00, 110.0, 98.00), (1.0, 1.5, 2.0), (329.63, 392.0, 493.88, 659.25)),
        "clean_minimal": (112.0, (87.31, 73.42, 98.00, 65.41), (1.0, 1.25, 1.5), (349.23, 440.0, 523.25, 659.25)),
        "orbital_ambient": (96.0, (55.00, 65.41, 73.42, 55.00), (1.0, 1.5, 2.25), (220.0, 329.63, 440.0, 493.88)),
    }
    bpm, bass_roots, chord_ratios, plucks = presets.get(mood, presets["clean_minimal"])
    beat_sec = 60.0 / bpm
    step_sec = beat_sec / 2.0  # 8th-note grid
    bar_sec = beat_sec * 4.0
    # Synthesize ONE seamless 4-bar dual-layer phrase (~8-10s), then arrange across the full 60s track!
    phrase_n = max(1, min(n, int(round(bar_sec * len(bass_roots) * SAMPLE_RATE))))
    base_l = [0.0] * phrase_n
    base_r = [0.0] * phrase_n
    drv_l = [0.0] * phrase_n
    drv_r = [0.0] * phrase_n

    for i in range(phrase_n):
        t = i / SAMPLE_RATE
        bar_idx = int(t // bar_sec) % len(bass_roots)
        root = bass_roots[bar_idx]
        beat_phase = (t % beat_sec) / beat_sec
        step_phase = (t % step_sec) / step_sec

        # Layer A: Warm stereo pad + gentle rhythmic sub-bass (always present).
        bass_env = math.exp(-beat_phase * (3.6 if mood != "orbital_ambient" else 1.8)) * min(1.0, beat_phase * 28.0)
        bass_sig = (math.sin(math.tau * root * t) * 0.28 + math.sin(math.tau * root * 2.0 * t) * 0.07) * bass_env
        pad_l = 0.0
        pad_r = 0.0
        for ratio in chord_ratios:
            f = root * 2.0 * ratio
            pad_l += math.sin(math.tau * (f * 0.9985) * t)
            pad_r += math.sin(math.tau * (f * 1.0015) * t)
        pad_amp = 0.055 if mood != "orbital_ambient" else 0.085
        base_l[i] = bass_sig + pad_l * pad_amp
        base_r[i] = bass_sig + pad_r * pad_amp

        # Layer B: Energetic groove layer (melodic plucks + muted kick + crisp hat) modulated per act!
        step_idx = int(t // step_sec)
        pluck_sig = 0.0
        if mood != "orbital_ambient" and (step_idx % 2 == 0 or step_idx % 8 == 5):
            pf = plucks[step_idx % len(plucks)]
            p_env = math.exp(-step_phase * 8.5) * min(1.0, step_phase * 60.0)
            pluck_sig = (math.sin(math.tau * pf * t) + 0.25 * math.sin(math.tau * pf * 2.0 * t)) * p_env * 0.12

        kick = 0.0
        if mood != "orbital_ambient" and (int(t // beat_sec) % 2 == 0) and beat_phase < 0.18:
            kt = beat_phase * beat_sec
            k_freq = 118.0 * math.exp(-kt * 24.0) + 42.0
            kick = math.sin(math.tau * k_freq * kt) * math.exp(-kt * 22.0) * 0.26

        hat = 0.0
        if mood in {"cyber_pulse", "dark_tension", "arcade_drive"} and (step_idx % 2 == 1) and step_phase < 0.09:
            hat = rng.uniform(-1.0, 1.0) * math.exp(-step_phase * 52.0) * 0.038

        drv_l[i] = pluck_sig * 0.85 + kick + hat * 0.8
        drv_r[i] = pluck_sig * 1.15 + kick + hat * 1.2

    # Arrange full duration with 4-act energy progression:
    # 0-10% Intro build -> 10-72% Full Groove -> 72-86% Atmospheric Breakdown (Reality Check) -> 86-100% Climax Closer
    left = [0.0] * n
    right = [0.0] * n
    fade_in_n = max(1, int(0.30 * SAMPLE_RATE))
    fade_out_n = max(1, int(0.65 * SAMPLE_RATE))
    for i in range(n):
        p = i % phrase_n
        frac = i / n
        if frac < 0.10:
            drv_gain = 0.35 + 6.5 * frac
        elif frac < 0.72:
            drv_gain = 1.0
        elif frac < 0.86:
            drv_gain = 0.28  # Reflective breakdown while explaining "The Catch"
        else:
            drv_gain = 1.05  # Punchy interactive finale
        env = 1.0
        if i < fade_in_n:
            env *= i / fade_in_n
        if i > n - fade_out_n:
            env *= max(0.0, (n - i) / fade_out_n)
        left[i] = math.tanh((base_l[p] + drv_l[p] * drv_gain) * env)
        right[i] = math.tanh((base_r[p] + drv_r[p] * drv_gain) * env)

    return _write_stereo_wav(out_wav, left, right)


def synthesize_sfx_wav(
    out_wav: Path,
    duration: float,
    beat_windows: list[tuple[float, float]],
    seed: int = 42,
) -> Path:
    """Synthesize beat-synced transition whooshes, impact shutter, stat bass drop, UI chime & loop riser."""
    n = int(duration * SAMPLE_RATE)
    left = [0.0] * n
    right = [0.0] * n
    rng = random.Random(seed + 99)

    def add_whoosh(center_s: float, span_s: float = 0.24, amp: float = 0.34, pan: float = 0.0) -> None:
        start_i = max(0, int((center_s - span_s * 0.55) * SAMPLE_RATE))
        end_i = min(n, int((center_s + span_s * 0.45) * SAMPLE_RATE))
        lp = 0.0
        for idx in range(start_i, end_i):
            u = (idx - start_i) / max(1, end_i - start_i)
            env = math.sin(math.pi * u) ** 1.6
            # Simple sweeping low-pass filter on white noise for crisp modern whoosh.
            alpha = 0.04 + 0.38 * math.sin(math.pi * u)
            lp += alpha * (rng.uniform(-1.0, 1.0) - lp)
            sig = lp * env * amp
            left[idx] += sig * (1.0 - max(0.0, pan))
            right[idx] += sig * (1.0 + min(0.0, pan))

    def add_sub_drop(start_s: float, dur_s: float = 0.30, amp: float = 0.52, f0: float = 105.0, f1: float = 36.0) -> None:
        start_i = max(0, int(start_s * SAMPLE_RATE))
        end_i = min(n, int((start_s + dur_s) * SAMPLE_RATE))
        phase = 0.0
        for idx in range(start_i, end_i):
            u = (idx - start_i) / max(1, end_i - start_i)
            freq = f1 + (f0 - f1) * math.exp(-u * 6.0)
            phase += math.tau * freq / SAMPLE_RATE
            env = math.exp(-u * 5.0) * min(1.0, u * 40.0)
            sig = math.sin(phase) * env * amp
            left[idx] += sig
            right[idx] += sig

    def add_chime(start_s: float, freqs: tuple[float, ...], amp: float = 0.22) -> None:
        for step, freq in enumerate(freqs):
            t0 = start_s + step * 0.075
            start_i = max(0, int(t0 * SAMPLE_RATE))
            end_i = min(n, int((t0 + 0.26) * SAMPLE_RATE))
            for idx in range(start_i, end_i):
                dt = (idx - start_i) / SAMPLE_RATE
                env = math.exp(-dt * 14.0) * min(1.0, dt * 120.0)
                sig = (math.sin(math.tau * freq * dt) + 0.22 * math.sin(math.tau * freq * 2.0 * dt)) * env * amp
                left[idx] += sig
                right[idx] += sig

    def add_ui_click(start_s: float, amp: float = 0.24) -> None:
        start_i = max(0, int(start_s * SAMPLE_RATE))
        end_i = min(n, int((start_s + 0.032) * SAMPLE_RATE))
        for idx in range(start_i, end_i):
            dt = (idx - start_i) / SAMPLE_RATE
            env = math.exp(-dt * 185.0)
            sig = (math.sin(math.tau * 1850.0 * dt) * 0.65 + math.sin(math.tau * 3400.0 * dt) * 0.35) * env * amp
            left[idx] += sig
            right[idx] += sig

    # 0.00s: Punchy opening shutter/impact hit.
    add_sub_drop(0.0, dur_s=0.22, amp=0.45, f0=130.0, f1=44.0)
    add_whoosh(0.05, span_s=0.14, amp=0.26)

    # Scene cut transitions + tactile UI click accents + sub-beat Motion-UI micro-SFX.
    num_beat_idx = 3 if len(beat_windows) == 6 else (4 if len(beat_windows) >= 7 else 2)
    if beat_windows:
        b0_s, b0_e = beat_windows[0]
        b0_dur = max(1.0, b0_e - b0_s)
        # Beat 1B hero impact slam (~58% through Beat 1)
        slam1_t = b0_s + b0_dur * 0.58
        if slam1_t < duration - 0.5:
            add_whoosh(slam1_t - 0.04, span_s=0.14, amp=0.18, pan=-0.15)
            add_sub_drop(slam1_t, dur_s=0.24, amp=0.38, f0=118.0, f1=40.0)

    for b_idx in range(1, len(beat_windows)):
        cut_t, cut_e = beat_windows[b_idx]
        b_dur = max(1.0, cut_e - cut_t)
        add_whoosh(cut_t, span_s=0.22, amp=0.28, pan=(-0.25 if b_idx % 2 else 0.25))
        add_ui_click(cut_t + 0.02, amp=0.20)
        if b_idx == 1:
            # Beat 2B staggered receipt card drop micro-clicks
            cards_t = cut_t + b_dur * 0.44
            for k in range(3):
                ct = cards_t + k * min(0.65, (b_dur * 0.45) / 3.0)
                if ct < duration - 0.3:
                    add_ui_click(ct, amp=0.14)
        elif b_idx == num_beat_idx:
            # Beat 4B colossal hero stat slam: deep sub-bass drop at 62% of Beat 4
            slam4_t = cut_t + b_dur * 0.62
            add_sub_drop(cut_t, dur_s=0.24, amp=0.32, f0=102.0, f1=38.0)
            if slam4_t < duration - 0.4:
                add_whoosh(slam4_t - 0.04, span_s=0.16, amp=0.22, pan=0.15)
                add_sub_drop(slam4_t, dur_s=0.34, amp=0.52, f0=112.0, f1=34.0)
        elif len(beat_windows) >= 6 and b_idx == len(beat_windows) - 2:
            # Reality Check / Catch beat: subtle single alert chime.
            add_chime(cut_t + 0.04, (523.25,), amp=0.16)
        elif b_idx == len(beat_windows) - 1:
            # Final Interactive Follow + Vote card: crisp double chime + simulated follow tap click.
            add_chime(cut_t + 0.04, (659.25, 987.77), amp=0.24)
            tap_t = cut_t + 1.06
            if tap_t < duration - 0.25:
                add_ui_click(tap_t, amp=0.22)

        # 2.5-second pattern-interrupt micro-click synced to mid-beat camera punch-zooms.
        if b_dur >= 3.6:
            t_off = 2.4
            while t_off < b_dur - 0.9:
                pop_t = cut_t + t_off
                if pop_t < duration - 0.35:
                    add_ui_click(pop_t, amp=0.12)
                t_off += 2.5

    # Final 0.55s: subtle loop riser into 0.0s.
    riser_start = max(0, int((duration - 0.55) * SAMPLE_RATE))
    lp = 0.0
    for idx in range(riser_start, n):
        u = (idx - riser_start) / max(1, n - riser_start)
        alpha = 0.03 + 0.30 * (u ** 2)
        lp += alpha * (rng.uniform(-1.0, 1.0) - lp)
        sig = lp * (u ** 2.2) * 0.22
        left[idx] += sig
        right[idx] += sig

    return _write_stereo_wav(out_wav, left, right)


def master_reel_audio(
    ffmpeg_bin: str,
    voice_wav: Path,
    bgm_wav: Path,
    sfx_wav: Path,
    out_wav: Path,
    duration: float,
    *,
    has_voice: bool = True,
) -> Path:
    """Mix voiceover, sidechain-ducked BGM, and beat SFX into a phone-ready mastered WAV."""
    if has_voice:
        filter_complex = (
            f"[0:a]apad=whole_dur={duration:.3f},atrim=0:{duration:.3f},"
            f"loudnorm=I=-15:TP=-1.5:LRA=9,asplit=2[v_mix][v_sc];"
            f"[1:a]atrim=0:{duration:.3f},volume=0.34[bgm_in];"
            f"[bgm_in][v_sc]sidechaincompress=threshold=0.02:ratio=6:attack=18:release=260[bgm_duck];"
            f"[2:a]atrim=0:{duration:.3f},volume=0.72[sfx_in];"
            f"[v_mix][bgm_duck][sfx_in]amix=inputs=3:duration=first:normalize=0,"
            f"alimiter=limit=0.95[outa]"
        )
    else:
        filter_complex = (
            f"[1:a]atrim=0:{duration:.3f},volume=0.45[bgm_in];"
            f"[2:a]atrim=0:{duration:.3f},volume=0.72[sfx_in];"
            f"[bgm_in][sfx_in]amix=inputs=2:duration=first:normalize=0,alimiter=limit=0.95[outa]"
        )

    cmd = [
        ffmpeg_bin,
        "-y",
        "-i",
        str(voice_wav),
        "-i",
        str(bgm_wav),
        "-i",
        str(sfx_wav),
        "-filter_complex",
        filter_complex,
        "-map",
        "[outa]",
        "-ar",
        str(SAMPLE_RATE),
        "-ac",
        "2",
        "-c:a",
        "pcm_s16le",
        str(out_wav),
    ]
    res = subprocess.run(cmd, capture_output=True, text=True, timeout=45)
    if res.returncode != 0 or not out_wav.is_file():
        raise RuntimeError(f"FFmpeg audio master failed: {res.stderr[:250]}")
    if not _wav_has_audible_signal(out_wav, min_peak=0.002):
        raise RuntimeError("FFmpeg audio master produced an empty or completely silent WAV.")
    return out_wav
