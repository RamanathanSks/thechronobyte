"""Unit tests for the AI HyperFrames Creative Director, story formats, and fallback safety."""

from __future__ import annotations

import os
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import MagicMock, patch

from poster.content import reel_script
from poster.render.reel import ai_director_hf, hyperframes_builder, hyperframes_engine


def _sample_topic(*, is_rumor: bool = False, sensitive: bool = False) -> dict:
    if sensitive:
        return {
            "source": "Reuters",
            "topic_tag": "Privacy",
            "text": "FTC settles $500M children's data privacy lawsuit against major social app",
            "summary": "FTC privacy settlement imposes a $500 million penalty citing unauthorized tracking of minors.",
            "paragraphs": [
                "Regulators imposed a $500 million settlement penalty following a two-year FTC privacy lawsuit.",
                "The company must disable behavioral tracking for teen accounts within 90 days.",
            ],
            "source_url": "https://reuters.com/tech/privacy-fine",
            "published": datetime(2026, 12, 28, 12, 0, tzinfo=timezone.utc),
            "is_rumor": False,
        }
    return {
        "source": "GitHub",
        "topic_tag": "Developer Tools",
        "text": "Open-source terminal AI agent hits 42K GitHub stars in 72 hours",
        "summary": "Developers built a local-first coding CLI that runs 4x faster than cloud editors.",
        "paragraphs": [
            "The open-source agent exploded to 42,000 stars in three days after releasing local tool execution.",
            "Benchmarks show 4x faster patch generation compared with 1x baseline cloud agents.",
            "Maintainers warn enterprise SSO and Windows sandboxing are still in beta.",
        ],
        "source_url": "https://github.com/example/fast-agent",
        "published": datetime(2026, 12, 28, 12, 0, tzinfo=timezone.utc),
        "is_rumor": is_rumor,
    }


def _valid_ai_payload(beat_count: int = 6) -> dict:
    scenes_html = "\n".join(
        f'<div id="scene-{i}" class="custom-scene"><h1>Scene {i}</h1>'
        f'<img src="./beat_{i:02d}.jpg" alt="scene {i}" />'
        f'<svg viewBox="0 0 100 20"><path d="M0 10 L100 10" stroke="var(--pop)" /></svg></div>'
        for i in range(beat_count)
    )
    css = (
        ".custom-scene { width: 1080px; height: 1920px; display: flex; flex-direction: column; "
        "justify-content: center; padding: 80px; font-family: 'Space Grotesk', sans-serif; }\n"
        ".custom-scene img { width: 920px; height: 640px; object-fit: cover; border-radius: 24px; }\n"
    )
    js = (
        "for (let i = 0; i < beatCount; i++) {\n"
        "  tl.from('#scene-' + i + ' h1', { y: 40, opacity: 0, duration: 0.45, ease: 'power3.out' }, b(i).start + 0.1);\n"
        "}\n"
    )
    return {
        "concept_name": "Live Hacker Terminal Blueprint",
        "visual_theme": "dark",
        "caption_mode": "hormozi_pop",
        "world_html": scenes_html,
        "custom_css": css,
        "gsap_js": js,
    }


class TestAIHyperFramesDirector(unittest.TestCase):
    def setUp(self) -> None:
        self._env_backup = dict(os.environ)

    def tearDown(self) -> None:
        os.environ.clear()
        os.environ.update(self._env_backup)

    def test_story_format_and_per_beat_visual_idea_with_sensitive_guard(self):
        dev_topic = _sample_topic()
        script = reel_script.build_local_reel_script(dev_topic)
        self.assertIn(script["story_format"], reel_script.STORY_FORMATS)
        for beat in script["beats"]:
            self.assertGreaterEqual(len(beat.get("visual_idea") or ""), 15)

        sens_topic = _sample_topic(sensitive=True)
        sens_fb = reel_script.build_local_reel_script(sens_topic)
        self.assertEqual(sens_fb["delivery_style"], "sensitive_serious")
        self.assertIn(sens_fb["story_format"], {"investigative_brief", "timeline_shift"})

        # AI attempting to force playful group_chat_drama on a sensitive story must be overridden
        validated = reel_script._validate_reel_script(
            {
                "delivery_style": "funny_playful",
                "story_format": "group_chat_drama",
                "beats": [
                    {
                        **b,
                        "visual_idea": "Clean editorial documentary newspaper highlight sweep over verified ruling.",
                    }
                    for b in sens_fb["beats"]
                ],
            },
            sens_topic,
            sens_fb,
        )
        self.assertEqual(validated["delivery_style"], "sensitive_serious")
        self.assertEqual(validated["story_format"], "investigative_brief")
        self.assertIn("documentary newspaper", validated["beats"][0]["visual_idea"])

    def test_validate_ai_hyperframes_bundle_accepts_valid_and_fixes_missing_images(self):
        raw = {
            **_valid_ai_payload(beat_count=6),
            "caption_mode": "studio_grid_flip",
            "scene_themes": ["dark", "light", "dark", "light", "dark", "light"],
        }
        bundle = ai_director_hf.validate_ai_hyperframes_bundle(
            raw,
            beat_count=6,
            available_images=["beat_00.jpg", None, "beat_02.jpg", None, None, None],
            check_js_syntax=True,
        )
        self.assertIsNotNone(bundle)
        assert bundle is not None
        self.assertTrue(bundle["is_ai_directed"])
        self.assertEqual(bundle["caption_mode"], "studio_grid_flip")
        self.assertEqual(bundle["scene_themes"], ["dark", "light", "dark", "light", "dark", "light"])
        self.assertEqual(bundle["concept_name"], "Live Hacker Terminal Blueprint")
        # Missing beat_01.jpg must be rewritten safely to existing beat_00.jpg
        self.assertNotIn("./beat_01.jpg", bundle["html"])
        self.assertIn("./beat_00.jpg", bundle["html"])
        self.assertIn("./beat_02.jpg", bundle["html"])
        # Hard deterministic scene visibility rails + dual-polarity caption flip rails + grid utilities
        self.assertIn("autoAlpha: 0", bundle["js"])
        self.assertIn("autoAlpha: 1", bundle["js"])
        self.assertIn("--cap-ink", bundle["js"])
        self.assertIn(".hf-grid-dark", bundle["css"])
        self.assertIn(".hf-grid-light", bundle["css"])
        self.assertIn(".hf-grid-ice", bundle["css"])

    def test_reference_caption_modes_and_github_repo_showcase_playbook(self):
        from poster.render.reel import captions_kinetic

        phrases = captions_kinetic.group_kinetic_phrases(
            [
                {"word": "Someone", "start": 0.1, "end": 0.4},
                {"word": "built", "start": 0.45, "end": 0.75},
                {"word": "FrameRust", "start": 0.8, "end": 1.3},
            ],
            2.0,
        )
        for mode, marker in (
            ("studio_grid_flip", "cap-studio-box"),
            ("glass_blue_flip", "cap-glass-blue-box"),
            ("amber_word_top", "cap-amber-hi"),
        ):
            markup = captions_kinetic.render_captions_markup(phrases, mode)
            self.assertIn(f"cap-mode-{mode}", markup)
            self.assertIn(marker, markup)

        repo_topic = {
            **_sample_topic(),
            "github_repo": {
                "full_name": "example/fast-agent",
                "stars_display": "42K",
                "forks": 1800,
                "stars_per_day": 14000,
                "language": "Rust",
                "license": "MIT",
                "architecture_dirs": ["src", "crates", "cli"],
                "entrypoint": "src/main.rs",
                "code_symbols": ["AgentRunner", "ToolSandbox"],
                "dependencies": ["tokio", "serde"],
            },
        }
        script = reel_script.build_local_reel_script(repo_topic)
        windows = [(i * 4.0, (i + 1) * 4.0) for i in range(len(script["beats"]))]
        tokens = {"pop": "#e8843c", "pop_rgb": "232, 132, 60", "on_pop": "#100a05", "wash_rgb": "80, 40, 20"}
        sys_p, usr_p = ai_director_hf._build_ai_hyperframes_prompts(
            topic=repo_topic,
            reel_script=script,
            beat_windows=windows,
            beat_image_files=["beat_00.jpg"] * len(windows),
            tokens=tokens,
            handle="@thechronobyte",
        )
        self.assertIn("SPECIALIZED GITHUB REPO / OPEN-SOURCE SHOWCASE PLAYBOOK", sys_p)
        self.assertIn("Shields.io", sys_p)
        self.assertIn("amber_word_top", sys_p)
        self.assertIn("IS_REPO_SHOWCASE: true", usr_p)
        self.assertIn("example/fast-agent", usr_p)
        self.assertIn("MIT", usr_p)

    def test_validate_ai_hyperframes_bundle_rejects_unsafe_and_nondeterministic_code(self):
        base = _valid_ai_payload(beat_count=6)
        bad_cases = [
            {**base, "world_html": base["world_html"] + "<script>alert(1)</script>"},
            {**base, "world_html": base["world_html"].replace('id="scene-0"', 'id="scene-0" onclick="x()"')},
            {**base, "world_html": base["world_html"] + '<img src="https://evil.test/x.png" />'},
            {**base, "custom_css": base["custom_css"] + "@import url('https://evil.test/a.css');"},
            {**base, "gsap_js": base["gsap_js"] + "\nsetTimeout(() => {}, 100);"},
            {**base, "gsap_js": base["gsap_js"] + "\nconst x = Math.random();"},
            {**base, "gsap_js": base["gsap_js"] + "\ntl.play();"},
            {**base, "gsap_js": base["gsap_js"] + "\nfetch('/secret');"},
            {**base, "world_html": base["world_html"].replace('id="scene-5"', 'id="missing-last"')},
            {**base, "gsap_js": base["gsap_js"] + "\nconst brokenSyntax = {{{; tl.to('#scene-0', { opacity: 1, duration: 0.3 }, 0);"},
        ]
        for idx, payload in enumerate(bad_cases):
            res = ai_director_hf.validate_ai_hyperframes_bundle(
                payload,
                beat_count=6,
                available_images=["beat_00.jpg"] * 6,
                check_js_syntax=True,
            )
            self.assertIsNone(res, f"Case {idx} should have been rejected")

    def test_direct_ai_hyperframes_world_calls_gemini_when_enabled(self):
        os.environ["STRICT_SOURCE_MODE"] = "false"
        os.environ["ENABLE_AI_HYPERFRAMES_DIRECTOR"] = "true"
        os.environ["GEMINI_API_KEY"] = "test-key"
        os.environ.pop("GROQ_API_KEY", None)

        topic = _sample_topic()
        script = reel_script.build_local_reel_script(topic)
        windows = [(i * 5.0, (i + 1) * 5.0) for i in range(len(script["beats"]))]
        tokens = {"pop": "#00f0ff", "pop_rgb": "0, 240, 255", "on_pop": "#001018", "wash_rgb": "0, 80, 120"}

        with patch.object(
            ai_director_hf,
            "call_gemini_json",
            return_value=(_valid_ai_payload(len(windows)), "gemini-2.5-flash"),
        ) as mock_gem:
            bundle = ai_director_hf.direct_ai_hyperframes_world(
                topic=topic,
                reel_script=script,
                beat_windows=windows,
                beat_image_files=["beat_00.jpg"] * len(windows),
                tokens=tokens,
            )
        self.assertIsNotNone(bundle)
        self.assertTrue(mock_gem.called)
        self.assertGreaterEqual(mock_gem.call_args.kwargs.get("max_output_tokens", 0), 10000)

        # Disabled in STRICT_SOURCE_MODE=true
        os.environ["STRICT_SOURCE_MODE"] = "true"
        self.assertFalse(ai_director_hf.should_use_ai_hyperframes_director())

    def test_hyperframes_engine_retries_with_procedural_fallback_when_ai_render_fails(self):
        topic = _sample_topic()
        script = reel_script.build_local_reel_script(topic)
        pal = {"deep": (12, 14, 24), "accent": (56, 148, 255), "wash": (40, 120, 230)}
        windows = [(i * 2.0, (i + 1) * 2.0) for i in range(len(script["beats"]))]
        ai_bundle = ai_director_hf.validate_ai_hyperframes_bundle(
            _valid_ai_payload(len(windows)),
            beat_count=len(windows),
            available_images=[None] * len(windows),
            check_js_syntax=True,
        )
        assert ai_bundle is not None

        with tempfile.TemporaryDirectory() as tmp:
            tpath = Path(tmp)
            studio = tpath / "studio"
            cli_mjs = studio / "node_modules" / "hyperframes" / "bin" / "hyperframes.mjs"
            cli_mjs.parent.mkdir(parents=True, exist_ok=True)
            cli_mjs.write_text("// stub", encoding="utf-8")
            gsap_js = studio / "node_modules" / "gsap" / "dist" / "gsap.min.js"
            gsap_js.parent.mkdir(parents=True, exist_ok=True)
            gsap_js.write_text("// gsap", encoding="utf-8")
            ffprobe_stub = studio / "node_modules" / "ffprobe-static" / "bin" / "linux" / "x64" / "ffprobe"
            ffprobe_stub.parent.mkdir(parents=True, exist_ok=True)
            ffprobe_stub.write_text("", encoding="utf-8")

            master_wav = tpath / "master.wav"
            master_wav.write_bytes(b"RIFF0000WAVE")
            out_mp4 = tpath / "out.mp4"
            out_cov = tpath / "out.cover.jpg"

            hf_attempts = {"count": 0}

            def fake_run(cmd, **kwargs):
                res = MagicMock()
                res.stdout = ""
                res.stderr = ""
                if "-o" in cmd:
                    hf_attempts["count"] += 1
                    if hf_attempts["count"] == 1:
                        # Simulate AI-authored composition failing inside HyperFrames
                        res.returncode = 1
                        res.stderr = "Simulated AI composition render error"
                        return res
                    # Second attempt (after procedural fallback rebuild) succeeds!
                    Path(cmd[cmd.index("-o") + 1]).write_bytes(b"rawmp4")
                    res.returncode = 0
                    return res
                if cmd[-1].endswith(".mp4"):
                    Path(cmd[-1]).write_bytes(b"finalmp4data" * 50)
                elif cmd[-1].endswith(".jpg"):
                    Path(cmd[-1]).write_bytes(b"\xff\xd8\xff\xd9")
                res.returncode = 0
                return res

            audio_info = {
                "voice_wav": None,
                "total_duration": float(len(windows) * 2),
                "beat_windows": windows,
                "word_timings": [{"word": "Open", "start": 0.2, "end": 0.6}],
                "provider": "offline_silent",
            }
            with (
                patch.object(hyperframes_builder, "direct_ai_hyperframes_world", return_value=ai_bundle),
                patch.object(hyperframes_engine.shutil, "which", return_value="/usr/bin/node"),
                patch.object(hyperframes_engine, "find_chromium_binary", return_value="/usr/bin/chrome"),
                patch.object(hyperframes_engine, "find_ffprobe_binary", return_value=str(ffprobe_stub)),
                patch.object(hyperframes_engine.subprocess, "run", side_effect=fake_run),
                patch.object(hyperframes_engine, "verify_mp4_audio_stream", return_value=True),
            ):
                meta = hyperframes_engine.render_hyperframes_reel(
                    topic,
                    out_mp4,
                    out_cov,
                    script=script,
                    palette=pal,
                    unique_slots=[None] * len(windows),
                    audio_info=audio_info,
                    master_wav=master_wav,
                    ffmpeg_bin="/usr/bin/ffmpeg",
                    work_dir=tpath / "work",
                    studio_dir=studio,
                    allow_remote_fonts=False,
                )
            self.assertEqual(hf_attempts["count"], 2)
            self.assertEqual(meta["cinema_style"], "dynamic")
            self.assertTrue(out_mp4.is_file())


if __name__ == "__main__":
    unittest.main()
