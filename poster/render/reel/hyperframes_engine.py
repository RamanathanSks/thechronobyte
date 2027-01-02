"""HyperFrames 3D Device Cinema Reel render engine (100% free, CPU-only, zero GPU).

Orchestrates:
1. Self-contained HyperFrames HTML + GSAP 3D MacBook/iPhone project (`build_hyperframes_project`).
2. Parallel deterministic 30 FPS 1080x1920 video rendering via local `hyperframes` Node CLI.
3. Meta-compliant FFmpeg muxing (`yuv420p(tv, bt709)` + `-movflags +faststart` + stereo 48 kHz AAC)
   combining the rendered animation with the mastered 4-act voice + BGM + UI SFX track.
4. Crisp 1080x1920 JPEG cover frame extraction at Beat 1 establishing peak.
"""

from __future__ import annotations

import logging
import os
import platform
import shutil
import subprocess
import time
from pathlib import Path
from typing import Any

from PIL import Image, ImageOps

from poster.render.browser import find_chromium_binary
from poster.render.reel.audio import SAMPLE_RATE, find_ffmpeg_binary, verify_mp4_audio_stream
from poster.render.reel.hyperframes_builder import (
    build_hyperframes_project,
    find_hyperframes_studio_dir,
)

LOGGER = logging.getLogger(__name__)

REEL_FPS = 30


def find_hyperframes_cli_entry(studio_dir: Path | None = None) -> Path | None:
    """Return path to `hyperframes_studio/node_modules/hyperframes/bin/hyperframes.mjs`."""
    studio = studio_dir or find_hyperframes_studio_dir()
    if studio is None:
        return None
    cli_mjs = studio / "node_modules" / "hyperframes" / "bin" / "hyperframes.mjs"
    if cli_mjs.is_file():
        return cli_mjs
    return None


def find_ffprobe_binary(studio_dir: Path | None = None) -> str | None:
    """Locate ffprobe via env override, PATH, or local `ffprobe-static` package."""
    override = os.getenv("HYPERFRAMES_FFPROBE_PATH", "").strip()
    if override and Path(override).is_file():
        return override
    sys_bin = shutil.which("ffprobe")
    if sys_bin:
        return sys_bin

    studio = studio_dir or find_hyperframes_studio_dir()
    if studio is None:
        return None
    ffprobe_root = studio / "node_modules" / "ffprobe-static" / "bin"
    if not ffprobe_root.is_dir():
        return None

    sys_name = platform.system().lower()
    os_dir = "win32" if sys_name.startswith("win") else ("darwin" if sys_name == "darwin" else "linux")
    mach = platform.machine().lower()
    arch_dir = "arm64" if ("arm" in mach or "aarch64" in mach) else ("ia32" if mach in {"i386", "i686", "x86"} else "x64")
    exe_name = "ffprobe.exe" if os_dir == "win32" else "ffprobe"

    direct = ffprobe_root / os_dir / arch_dir / exe_name
    if direct.is_file():
        return str(direct)

    for cand in ffprobe_root.rglob(exe_name):
        if cand.is_file():
            return str(cand)
    return None


def is_hyperframes_available(studio_dir: Path | None = None) -> bool:
    """Return True when Node, HyperFrames CLI, Chrome, FFmpeg, and FFprobe are all ready."""
    studio = studio_dir or find_hyperframes_studio_dir()
    if studio is None:
        return False
    return bool(
        shutil.which("node")
        and find_hyperframes_cli_entry(studio)
        and find_chromium_binary()
        and find_ffmpeg_binary()
        and find_ffprobe_binary(studio)
    )


def _save_beat_media_assets(
    unique_slots: list[dict | None],
    beat_count: int,
    project_dir: Path,
) -> list[str | None]:
    """Export unique per-beat source/AI images into `project_dir` as fast-decoding JPEGs."""
    filenames: list[str | None] = []
    for idx in range(beat_count):
        slot = unique_slots[idx] if idx < len(unique_slots) else None
        raw_img = slot.get("image") if isinstance(slot, dict) else None
        if not isinstance(raw_img, Image.Image):
            filenames.append(None)
            continue
        rgb = raw_img.convert("RGB")
        if max(rgb.size) > 1280:
            rgb = ImageOps.contain(rgb, (1280, 1280), method=Image.Resampling.LANCZOS)
        fname = f"beat_{idx:02d}.jpg"
        rgb.save(project_dir / fname, format="JPEG", quality=90, optimize=True)
        filenames.append(fname)
    return filenames


def _resolve_worker_count() -> int:
    raw = os.getenv("HYPERFRAMES_WORKERS", "").strip()
    if raw.isdigit() and int(raw) >= 1:
        return min(8, int(raw))
    if os.getenv("GITHUB_ACTIONS", "").lower() == "true" or os.getenv("CI", "").lower() == "true":
        return 2
    cpus = os.cpu_count() or 2
    return max(1, min(4, cpus // 2 if cpus >= 4 else cpus))


def render_hyperframes_reel(
    topic: dict,
    output_mp4: Path,
    cover_output_jpg: Path,
    *,
    script: dict[str, Any],
    palette: dict,
    unique_slots: list[dict | None],
    audio_info: dict[str, Any],
    master_wav: Path,
    ffmpeg_bin: str,
    work_dir: Path,
    handle: str = "@thechronobyte",
    allow_remote_fonts: bool = True,
    studio_dir: Path | None = None,
) -> dict[str, Any]:
    """Render a full 1080x1920 30 FPS 3D Device Cinema Reel via HyperFrames + FFmpeg mux."""
    started = time.monotonic()
    studio = studio_dir or find_hyperframes_studio_dir()
    hf_cli = find_hyperframes_cli_entry(studio)
    node_bin = shutil.which("node")
    chrome_bin = find_chromium_binary()
    ffprobe_bin = find_ffprobe_binary(studio)

    missing = [
        name
        for name, val in (
            ("node", node_bin),
            ("hyperframes_studio", hf_cli),
            ("chrome", chrome_bin),
            ("ffprobe", ffprobe_bin),
        )
        if not val
    ]
    if missing:
        raise RuntimeError(f"HyperFrames runtime incomplete (missing: {', '.join(missing)})")

    total_dur = float(audio_info["total_duration"])
    beat_windows = list(audio_info["beat_windows"])
    word_timings = list(audio_info["word_timings"])
    beats = list(script.get("beats") or [])[: len(beat_windows)]
    template = str(script.get("template") or "studio_glass").strip().lower()

    # 1) Build self-contained HyperFrames composition project directory (AI Creative Director primary).
    proj_dir = work_dir / "hf_project"
    proj_dir.mkdir(parents=True, exist_ok=True)
    beat_files = _save_beat_media_assets(unique_slots, len(beats), proj_dir)
    index_path = build_hyperframes_project(
        proj_dir,
        topic=topic,
        reel_script=script,
        palette=palette,
        beat_windows=beat_windows,
        word_timings=word_timings,
        total_duration=total_dur,
        beat_image_files=beat_files,
        studio_dir=studio,
        handle=handle,
        allow_remote_fonts=allow_remote_fonts,
    )
    is_ai_directed = '"aiDirected": true' in index_path.read_text(encoding="utf-8", errors="ignore")
    cinema_style = "ai_director" if is_ai_directed else "dynamic"

    # 2) Run HyperFrames headless deterministic frame renderer -> raw_video.mp4.
    raw_video_mp4 = work_dir / "hf_raw_video.mp4"
    workers = _resolve_worker_count()
    quality = os.getenv("HYPERFRAMES_QUALITY", "standard").strip().lower() or "standard"
    if quality not in {"draft", "standard", "high"}:
        quality = "standard"

    env = dict(os.environ)
    env["HYPERFRAMES_FFMPEG_PATH"] = str(ffmpeg_bin)
    env["HYPERFRAMES_FFPROBE_PATH"] = str(ffprobe_bin)
    env["CHROME_PATH"] = str(chrome_bin)
    env["PUPPETEER_EXECUTABLE_PATH"] = str(chrome_bin)
    env["HYPERFRAMES_TELEMETRY_DISABLED"] = "1"
    env["PRODUCER_EXPERIMENTAL_FAST_CAPTURE"] = "false"
    if "--max-old-space-size" not in env.get("NODE_OPTIONS", ""):
        prev_opts = env.get("NODE_OPTIONS", "").strip()
        env["NODE_OPTIONS"] = f"{prev_opts} --max-old-space-size=5120".strip()

    is_ci = os.getenv("GITHUB_ACTIONS", "").lower() == "true" or os.getenv("CI", "").lower() == "true"
    explicit_workers = os.getenv("HYPERFRAMES_WORKERS", "").strip().isdigit()
    hf_cmd = [
        str(node_bin),
        str(hf_cli),
        "render",
        str(proj_dir),
        "-o",
        str(raw_video_mp4),
        "--fps",
        str(REEL_FPS),
        "--quality",
        quality,
        "--no-browser-gpu",
        "--frames-cache-dir",
        "off",
    ]
    if is_ci and not explicit_workers:
        hf_cmd.append("--low-memory-mode")
    else:
        hf_cmd.extend(["--workers", str(workers)])

    LOGGER.info(
        "[4/6 Reel] Rendering %.1fs %s Reel via HyperFrames (workers=%s, quality=%s)...",
        total_dur,
        cinema_style,
        "low-memory" if (is_ci and not explicit_workers) else workers,
        quality,
    )
    hf_res = subprocess.run(hf_cmd, cwd=str(proj_dir), env=env, capture_output=True, text=True, timeout=360)
    if (hf_res.returncode != 0 or not raw_video_mp4.is_file()) and is_ai_directed:
        tail = (hf_res.stderr or hf_res.stdout or "")[-300:]
        LOGGER.warning(
            "[4/6 Reel] AI-directed HyperFrames render failed (rc=%s: %s); retrying once with procedural dynamic engine...",
            hf_res.returncode,
            tail.replace("\n", " "),
        )
        raw_video_mp4.unlink(missing_ok=True)
        build_hyperframes_project(
            proj_dir,
            topic=topic,
            reel_script=script,
            palette=palette,
            beat_windows=beat_windows,
            word_timings=word_timings,
            total_duration=total_dur,
            beat_image_files=beat_files,
            studio_dir=studio,
            handle=handle,
            allow_remote_fonts=allow_remote_fonts,
            force_procedural=True,
        )
        cinema_style = "dynamic"
        hf_res = subprocess.run(hf_cmd, cwd=str(proj_dir), env=env, capture_output=True, text=True, timeout=360)

    if hf_res.returncode != 0 or not raw_video_mp4.is_file():
        tail = (hf_res.stderr or hf_res.stdout or "")[-600:]
        raise RuntimeError(f"HyperFrames render failed (rc={hf_res.returncode}): {tail}")

    # 3) Mux HyperFrames MP4 + mastered 4-act stereo WAV into Meta-compliant Reel MP4.
    output_mp4.parent.mkdir(parents=True, exist_ok=True)
    mux_cmd = [
        ffmpeg_bin,
        "-y",
        "-i", str(raw_video_mp4),
        "-i", str(master_wav),
        "-map", "0:v:0",
        "-map", "1:a:0",
        "-vf", "scale=1080:1920:in_range=full:out_range=tv,format=yuv420p",
        "-c:v", "libx264",
        "-profile:v", "high",
        "-level", "4.0",
        "-preset", "faster",
        "-crf", "23",
        "-maxrate", "2400k",
        "-bufsize", "4800k",
        "-g", str(REEL_FPS * 2),
        "-r", str(REEL_FPS),
        "-pix_fmt", "yuv420p",
        "-color_range", "tv",
        "-colorspace", "bt709",
        "-color_primaries", "bt709",
        "-color_trc", "bt709",
        "-c:a", "aac",
        "-b:a", "128k",
        "-ar", str(SAMPLE_RATE),
        "-ac", "2",
        "-movflags", "+faststart",
        "-shortest",
        str(output_mp4),
    ]
    mux_res = subprocess.run(mux_cmd, capture_output=True, text=True, timeout=180)
    if mux_res.returncode != 0 or not output_mp4.is_file():
        raise RuntimeError(f"FFmpeg mux after HyperFrames failed (rc={mux_res.returncode}): {mux_res.stderr[-500:]}")
    if not verify_mp4_audio_stream(ffmpeg_bin, output_mp4):
        raise RuntimeError("FFmpeg mux produced an MP4 without an audio stream.")

    # 4) Extract crisp 1080x1920 JPEG cover thumbnail at Beat 1 visual peak.
    cover_output_jpg.parent.mkdir(parents=True, exist_ok=True)
    beat0_end = float(beat_windows[0][1]) if beat_windows else 2.0
    cover_ts = round(min(1.6, max(0.75, beat0_end * 0.35)), 2)
    cov_cmd = [
        ffmpeg_bin,
        "-y",
        "-ss", f"{cover_ts:.2f}",
        "-i", str(output_mp4),
        "-frames:v", "1",
        "-q:v", "2",
        str(cover_output_jpg),
    ]
    cov_res = subprocess.run(cov_cmd, capture_output=True, text=True, timeout=30)
    if cov_res.returncode != 0 or not cover_output_jpg.is_file():
        raise RuntimeError(f"Cover frame extraction failed (rc={cov_res.returncode}): {cov_res.stderr[-300:]}")

    size_mb = output_mp4.stat().st_size / (1024.0 * 1024.0)
    delivery_style = str(script.get("delivery_style") or "casual_friend")
    LOGGER.info(
        "[4/6 Reel] Rendered 1080x1920 30fps HyperFrames %s Reel %s "
        "(style=%s, %.2f MB, %.2fs, voice=%s, %.1fs total)",
        cinema_style,
        output_mp4.name,
        delivery_style,
        size_mb,
        total_dur,
        audio_info.get("provider"),
        time.monotonic() - started,
    )
    return {
        "video_path": output_mp4,
        "cover_path": cover_output_jpg,
        "duration": total_dur,
        "size_bytes": output_mp4.stat().st_size,
        "template": template,
        "cinema_style": cinema_style,
        "delivery_style": delivery_style,
        "engine": "hyperframes",
        "voice_provider": audio_info["provider"],
        "audio_mood": script.get("audio_mood"),
        "beat_windows": beat_windows,
        "word_count": len(word_timings),
    }
