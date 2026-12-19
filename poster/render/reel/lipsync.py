"""Frame-accurate mouth viseme lip-sync extractor for animated character Reels.

Supports:
1. Optional Rhubarb Lip Sync CLI (MIT, CPU-only) if installed on PATH or RHUBARB_PATH.
2. Fast, zero-dependency, 100% deterministic English phoneme-cluster + WAV amplitude
   viseme generator driven by Edge-TTS millisecond WordBoundary timestamps.

Outputs Preston Blair mouth shapes:
  X = rest / closed silence
  A = closed lips (M, B, P)
  B = slightly open / clenched teeth consonants (K, S, T, D, N, Z, C, G, J)
  C = medium open vowel (E, EH, AE, I)
  D = wide open vowel (A, AH, AA, AI)
  E = rounded vowel (O, OH, AW)
  F = upper teeth on lower lip (F, V)
  G = tongue behind teeth (L, TH)
  H = puckered / tight round (OO, U, W, R, Q)
"""

from __future__ import annotations

import json
import math
import os
import re
import shutil
import struct
import subprocess
import tempfile
import wave
from pathlib import Path
from typing import Any

VISEME_SHAPES = ("X", "A", "B", "C", "D", "E", "F", "G", "H")

# Ordered English grapheme/digraph -> Preston Blair viseme table.
_DIGRAPH_VISEMES: tuple[tuple[str, str], ...] = (
    ("oo", "H"),
    ("ou", "E"),
    ("ow", "E"),
    ("ee", "C"),
    ("ea", "C"),
    ("ai", "D"),
    ("ay", "C"),
    ("oi", "E"),
    ("oy", "E"),
    ("au", "E"),
    ("aw", "E"),
    ("th", "G"),
    ("ph", "F"),
    ("sh", "B"),
    ("ch", "B"),
    ("wh", "H"),
    ("qu", "H"),
    ("ng", "B"),
)

_CHAR_VISEMES: dict[str, str] = {
    "m": "A", "b": "A", "p": "A",
    "f": "F", "v": "F",
    "l": "G",
    "w": "H", "u": "H", "q": "H", "r": "H",
    "o": "E",
    "a": "D",
    "e": "C", "i": "C", "y": "C",
    "c": "B", "d": "B", "g": "B", "h": "C", "j": "B",
    "k": "B", "n": "B", "s": "B", "t": "B", "x": "B", "z": "B",
}

_DIGIT_WORDS: dict[str, str] = {
    "0": "zero", "1": "one", "2": "two", "3": "three", "4": "four",
    "5": "five", "6": "six", "7": "seven", "8": "eight", "9": "nine",
}


def find_rhubarb_binary() -> str | None:
    """Return path to optional Rhubarb Lip Sync binary if present."""
    override = os.getenv("RHUBARB_PATH", "").strip()
    if override and Path(override).is_file():
        return override
    return shutil.which("rhubarb")


def _word_to_viseme_sequence(word: str) -> list[str]:
    """Map an English word (or number) into a crisp sequence of Preston Blair mouth shapes."""
    raw = str(word or "").lower()
    raw = re.sub(r"\d", lambda m: " " + _DIGIT_WORDS.get(m.group(0), "") + " ", raw)
    letters = re.sub(r"[^a-z]", "", raw)
    if not letters:
        return ["B"]

    seq: list[str] = []
    i = 0
    n = len(letters)
    while i < n:
        matched = False
        if i + 1 < n:
            pair = letters[i : i + 2]
            for dg, vis in _DIGRAPH_VISEMES:
                if pair == dg:
                    seq.append(vis)
                    i += 2
                    matched = True
                    break
        if not matched:
            ch = letters[i]
            # Silent trailing 'e' on longer words avoids awkward open mouth at word end.
            if i == n - 1 and ch == "e" and n >= 4:
                i += 1
                continue
            seq.append(_CHAR_VISEMES.get(ch, "B"))
            i += 1

    # Collapse consecutive identical shapes and cap to keep natural, readable mouth pacing.
    dedup: list[str] = []
    for s in seq:
        if not dedup or dedup[-1] != s:
            dedup.append(s)
    if len(dedup) > 5:
        step = len(dedup) / 5.0
        dedup = [dedup[min(len(dedup) - 1, int(k * step))] for k in range(5)]
    return dedup or ["C"]


def _wav_rms_envelope(wav_path: Path | None, bin_sec: float = 0.05) -> list[float]:
    """Compute a normalized 0..1 RMS amplitude envelope in 50ms bins (empty if unavailable/silent)."""
    if wav_path is None or not wav_path.is_file():
        return []
    try:
        with wave.open(str(wav_path), "rb") as wf:
            rate = wf.getframerate() or 48_000
            channels = wf.getnchannels() or 1
            width = wf.getsampwidth()
            if width != 2:
                return []
            bin_frames = max(1, int(rate * bin_sec))
            energies: list[float] = []
            while True:
                chunk = wf.readframes(bin_frames)
                if not chunk:
                    break
                n_vals = len(chunk) // 2
                if n_vals == 0:
                    break
                samples = struct.unpack(f"<{n_vals}h", chunk)
                # Stride by channels * 4 for ultra-fast RMS estimate (~3ms for 45s stereo WAV).
                step = max(1, channels * 4)
                acc = 0.0
                cnt = 0
                for idx in range(0, n_vals, step):
                    v = samples[idx] / 32768.0
                    acc += v * v
                    cnt += 1
                energies.append(math.sqrt(acc / max(1, cnt)))
        peak = max(energies) if energies else 0.0
        if peak < 0.005:
            return []  # Silent offline test track: rely purely on word timings.
        return [min(1.0, e / peak) for e in energies]
    except Exception:
        return []


def _extract_via_rhubarb(rhubarb_bin: str, wav_path: Path, total_duration: float) -> list[dict[str, Any]]:
    with tempfile.TemporaryDirectory(prefix="chronobyte_rhubarb_") as tmp:
        out_json = Path(tmp) / "cues.json"
        res = subprocess.run(
            [rhubarb_bin, "-r", "phonetic", "-f", "json", "-o", str(out_json), str(wav_path)],
            capture_output=True,
            text=True,
            timeout=45,
        )
        if res.returncode != 0 or not out_json.is_file():
            raise RuntimeError(f"Rhubarb failed (rc={res.returncode})")
        data = json.loads(out_json.read_text(encoding="utf-8"))
        cues = data.get("mouthCues") or []
        out: list[dict[str, Any]] = []
        for c in cues:
            shape = str(c.get("value") or "X").upper()
            if shape not in VISEME_SHAPES:
                shape = "X"
            s = max(0.0, float(c.get("start") or 0.0))
            e = min(total_duration, float(c.get("end") or s))
            if e > s + 0.01:
                out.append({"start": round(s, 3), "end": round(e, 3), "shape": shape})
        return out


def extract_viseme_cues(
    word_timings: list[dict[str, Any]],
    total_duration: float,
    *,
    voice_wav: Path | None = None,
    use_rhubarb: bool = True,
) -> list[dict[str, Any]]:
    """Build smooth, gap-free mouth viseme cues covering [0.0, total_duration]."""
    total_dur = max(0.5, float(total_duration))

    if use_rhubarb and voice_wav and voice_wav.is_file():
        rhubarb_bin = find_rhubarb_binary()
        if rhubarb_bin:
            try:
                cues = _extract_via_rhubarb(rhubarb_bin, voice_wav, total_dur)
                if cues:
                    return cues
            except Exception:
                pass

    env = _wav_rms_envelope(voice_wav, bin_sec=0.05)
    raw_cues: list[dict[str, Any]] = []
    cursor = 0.0

    for item in word_timings:
        w_start = max(cursor, float(item.get("start") or 0.0))
        w_end = min(total_dur, max(w_start + 0.06, float(item.get("end") or (w_start + 0.18))))
        if w_start >= total_dur:
            break

        # Insert closed rest mouth 'X' during genuine pauses between words.
        if w_start - cursor >= 0.08:
            raw_cues.append({"start": cursor, "end": w_start, "shape": "X"})
        elif w_start > cursor and raw_cues:
            raw_cues[-1]["end"] = w_start

        shapes = _word_to_viseme_sequence(str(item.get("word") or ""))
        word_dur = max(0.06, w_end - w_start)
        # Keep each mouth shape >= 65ms so lip motion reads smoothly at 30 FPS (never frantic jitter).
        max_shapes = max(1, int(word_dur / 0.068))
        if len(shapes) > max_shapes:
            step = len(shapes) / float(max_shapes)
            shapes = [shapes[min(len(shapes) - 1, int(k * step))] for k in range(max_shapes)]

        seg_dur = word_dur / len(shapes)
        for idx, shape in enumerate(shapes):
            s = w_start + idx * seg_dur
            e = w_start + (idx + 1) * seg_dur
            if env:
                mid_bin = min(len(env) - 1, max(0, int(((s + e) * 0.5) / 0.05)))
                if env[mid_bin] < 0.045:
                    shape = "X"
            raw_cues.append({"start": s, "end": e, "shape": shape})
        cursor = w_end

    if cursor < total_dur:
        raw_cues.append({"start": cursor, "end": total_dur, "shape": "X"})
    if not raw_cues:
        return [{"start": 0.0, "end": round(total_dur, 3), "shape": "X"}]

    # Merge adjacent identical shapes and round to millisecond precision.
    merged: list[dict[str, Any]] = []
    for cue in raw_cues:
        s = round(max(0.0, cue["start"]), 3)
        e = round(min(total_dur, cue["end"]), 3)
        if e <= s:
            continue
        if merged and merged[-1]["shape"] == cue["shape"] and abs(merged[-1]["end"] - s) <= 0.02:
            merged[-1]["end"] = e
        else:
            merged.append({"start": s, "end": e, "shape": cue["shape"]})

    return merged or [{"start": 0.0, "end": round(total_dur, 3), "shape": "X"}]
