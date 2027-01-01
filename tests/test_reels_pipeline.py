"""Offline unit & integration tests for the 45-second multi-template interactive AI Reels pipeline."""

from __future__ import annotations

import os
import subprocess
import tempfile
import unittest
import wave
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import MagicMock, patch

from PIL import Image

from poster import cli, config, pipeline
from poster.content import instagram as ig_copy
from poster.content import reel_script, reel_styles, storyboard
from poster.publish import instagram as ig_pub
from poster.publish import media_host, meta
from poster.render.reel import audio as reel_audio
from poster.render.reel import captions_kinetic, composer, device_mockups, hyperframes_builder, hyperframes_engine
from poster.render.reel import hud as reel_hud
from poster.render.reel import renderer as reel_renderer
from poster.utils import text as text_utils


def _make_sample_topic(*, is_rumor: bool = False) -> dict:
    return {
        "source": "TechCrunch",
        "text": "Google will let schools switch off AI in Search after $1B FTC settlement",
        "summary": (
            "Google agreed to pay $1 billion to settle claims by the U.S. Federal Trade Commission (FTC), "
            "marking the largest settlement to date under COPPA."
        ),
        "paragraphs": [
            "Announced price — United States, USD, 2026-12-16 (not a live retailer quote).",
            "Earlier today, we reported on another Google update. Please see our launch article for more details.",
            "Google agreed to pay $1 billion to settle claims by the U.S. Federal Trade Commission (FTC), marking the largest COPPA settlement ever.",
            "Previously, TikTok's $400 million settlement with the FTC had been the largest children's privacy penalty in federal history.",
            "Schools will now be able to toggle AI Overviews off directly inside Google Workspace for Education without losing core Search access.",
            "Administrators had pushed back hard after a November proposal threatened to block Search entirely for districts restricting AI features.",
            "Under the new terms, classrooms get standard web, images, video, and news tabs with zero generative summaries forced on students.",
            "Google still needs final federal court sign-off before the new school dashboard controls roll out worldwide next semester.",
        ],
        "content_blocks": [
            "Announced price — United States, USD, 2026-12-16 (not a live retailer quote).",
        ],
        "published": datetime(2026, 12, 16, 15, 17, tzinfo=timezone.utc),
        "source_url": "https://techcrunch.com/2026/12/16/google-schools-ai-search-settlement/",
        "topic_tag": "Google",
        "matched_trends": ["Google", "AI Search"],
        "is_rumor": is_rumor,
    }


def _make_distinct_photo(seed_rgb: tuple[int, int, int], size: tuple[int, int] = (1200, 800)) -> Image.Image:
    img = Image.new("RGB", size, seed_rgb)
    w, h = size
    for x in range(0, w, 120):
        for y in range(0, h, 120):
            if ((x // 120) + (y // 120)) % 2 == 0:
                c = (
                    (seed_rgb[0] + 95) % 255,
                    (seed_rgb[1] + 55) % 255,
                    (seed_rgb[2] + 130) % 255,
                )
                for dx in range(min(60, w - x)):
                    for dy in range(min(60, h - y)):
                        img.putpixel((x + dx, y + dy), c)
    return img


class ReelsPipelineTests(unittest.TestCase):
    def setUp(self):
        self._env_backup = dict(os.environ)
        os.environ["ALLOW_REMOTE_FONTS"] = "false"
        os.environ["ENABLE_AI_IMAGES"] = "false"
        os.environ["ENABLE_REEL_TTS"] = "false"
        os.environ["IG_POST_FORMAT"] = "carousel"
        os.environ["REEL_ENGINE"] = "ffmpeg"
        self._net_guard = patch(
            "requests.sessions.Session.request",
            side_effect=AssertionError("Unexpected live network call in offline Reels tests"),
        )
        self._net_guard.start()

    def tearDown(self):
        self._net_guard.stop()
        os.environ.clear()
        os.environ.update(self._env_backup)

    @staticmethod
    def _mock_response(payload: dict, status: int = 200) -> MagicMock:
        resp = MagicMock()
        resp.status_code = status
        resp.json.return_value = payload
        resp.raise_for_status.return_value = None
        return resp

    def test_reel_director_45s_local_script_dynamic_templates_and_rumor_guard(self):
        topic = _make_sample_topic(is_rumor=False)
        script = reel_script.build_local_reel_script(topic)
        self.assertEqual(script["provider"], "local")
        self.assertIn(script["template"], reel_script.REEL_TEMPLATES)
        self.assertIn(script["audio_mood"], reel_script.AUDIO_MOODS)
        self.assertIn(script["voice_vibe"], reel_script.VOICE_VIBES)
        self.assertEqual(len(script["beats"]), 6)
        self.assertEqual(tuple(b["kind"] for b in script["beats"]), reel_script.BEAT_KINDS)

        # Calm ~45s depth (~90-125 words) with story-specific hook.
        total_words = sum(len(b["spoken"].split()) for b in script["beats"])
        self.assertGreaterEqual(total_words, 85)
        self.assertLessEqual(total_words, 140)
        self.assertIn("google", script["beats"][0]["spoken"].lower())

        # Highlight markup preserves word spaces cleanly ("==Gemini== Notebook", never "==Gemini ==Notebook").
        hl = storyboard.auto_highlight_headline("Gemini Notebook rolling out audio")
        self.assertIn("==Gemini== Notebook", hl)

        # Synthetic price metadata & self-link boilerplate must never leak into beats.
        joined_all = " ".join(str(b) for b in script["beats"]).lower()
        self.assertNotIn("not a live retailer quote", joined_all)
        self.assertNotIn("united states, usd", joined_all)
        self.assertNotIn("please see our launch article", joined_all)
        self.assertNotIn("earlier today, we reported", joined_all)
        self.assertEqual(script["beats"][3]["stat"], "$1 billion")

        # All 6 beats have distinct image prompts.
        prompts = [b["image_prompt"] for b in script["beats"]]
        self.assertEqual(len(set(prompts)), 6)

        # Rumor stories explicitly surface RUMOR in Beat 1 kicker, Beat 1 speech, & dark_tension mood.
        rumor_topic = _make_sample_topic(is_rumor=True)
        rumor_script = reel_script.build_local_reel_script(rumor_topic)
        self.assertEqual(rumor_script["audio_mood"], "dark_tension")
        self.assertIn("RUMOR", rumor_script["beats"][0]["kicker"].upper())
        self.assertIn("leak", rumor_script["beats"][0]["spoken"].lower())

        # Hardware & scale stats like 8 kHz / 250 million match cleanly.
        self.assertIsNotNone(text_utils.STAT_RE.search("Features an 8 kHz polling rate and 600 MHz MCU"))
        self.assertIsNotNone(text_utils.STAT_RE.search("Users made over 250 million audio generations"))

    def test_reel_director_gemini_6beat_template_validation_and_sanitization(self):
        topic = _make_sample_topic(is_rumor=True)
        os.environ["GEMINI_API_KEY"] = "secret-gem-test-key"
        fake_ai_json = {
            "template": "cyber_hud",
            "audio_mood": "cyber_pulse",
            "voice_vibe": "crisp_female",
            "beats": [
                {"kind": "hook", "kicker": "GOOGLE", "banner": "Google ==$1B== school AI deal", "spoken": "Hold on — Google just agreed to a massive one billion dollar classroom AI deal.", "image_prompt": "Classroom laptop glowing screen editorial photo"},
                {"kind": "setup", "kicker": "WHAT HAPPENED", "chip_label": "THE BREAKDOWN", "chip_text": "Schools can turn off AI Overviews without losing Google Search.", "spoken": "Here is what changed: districts can disable AI Overviews directly inside Workspace for Education.", "image_prompt": "Minimalist toggle switch UI glowing macro shot"},
                {"kind": "deep_dive", "kicker": "KEY DETAILS", "title": "HOW IT WORKS", "bullets": ["Admin toggle inside Workspace for Education", "Web, images, video, and news tabs stay active", "Zero forced generative summaries for students"], "spoken": "Digging into the details, school admins get a direct switch while keeping classic web and news tabs untouched.", "image_prompt": "Overhead minimalist studio laptop keyboard lighting"},
                {"kind": "numbers", "kicker": "BY THE NUMBERS", "stat": "$1B", "stat_label": "COPPA PENALTY", "sub_fact": "Surpasses TikTok's $400 million FTC privacy settlement.", "spoken": "Look at the scale: one billion dollars makes this the largest children's privacy settlement in FTC history.", "image_prompt": "Dramatic marble courthouse columns dusk light"},
                {"kind": "catch", "kicker": "REALITY CHECK", "left_label": "THE UPSIDE", "left_text": "Teachers and parents regain control over classroom Search.", "right_label": "THE CATCH", "right_text": "Final federal court approval is still pending before rollout.", "spoken": "Now here is the catch: final court sign-off is still required before the new toggle hits every district.", "image_prompt": "Split editorial glass studio still life"},
                {"kind": "interactive", "mode": "vote", "prompt_line": "SMART MOVE OR OVERDUE?", "option_a": "OVERDUE 🔥", "option_b": "TOO FAR 💀", "spoken": "Should every app include a one-click AI off switch? Drop your vote below.", "image_prompt": "Moody dark tech podium spotlight"},
            ],
            "ig_caption": "Google agreed to a $1B FTC settlement allowing schools to turn off AI in Search.\n\nShould every search engine offer a one-click AI off switch?",
        }
        with patch.object(reel_script, "call_gemini_json", return_value=(fake_ai_json, "gemini:test")):
            script = reel_script.direct_reel(topic, allow_ai=True)

        self.assertEqual(script["provider"], "gemini:test")
        self.assertEqual(script["template"], "cyber_hud")
        self.assertEqual(len(script["beats"]), 6)
        self.assertIn("RUMOR", script["beats"][0]["kicker"].upper())
        self.assertIn("rumor", script["beats"][0]["spoken"].lower())
        self.assertIn("rumor", script["beats"][4]["spoken"].lower())
        self.assertIn("rumor", (script["ig_caption"] or "").lower())
        self.assertEqual(script["beats"][5]["mode"], "vote")
        self.assertEqual(script["beats"][5]["option_a"], "OVERDUE 🔥")

    def test_reel_audio_45s_calm_offline_synthesis_and_mastering(self):
        ffmpeg_bin = reel_audio.find_ffmpeg_binary()
        self.assertIsNotNone(ffmpeg_bin, "FFmpeg (or imageio-ffmpeg) must be available")
        topic = _make_sample_topic()
        script = reel_script.build_local_reel_script(topic)

        with tempfile.TemporaryDirectory() as tmp:
            work_dir = Path(tmp)
            audio_info = reel_audio.synthesize_voiceover_and_timings(
                script, work_dir, ffmpeg_bin, allow_network=False
            )
            self.assertEqual(audio_info["provider"], "offline_silent")
            self.assertEqual(len(audio_info["beat_windows"]), 6)
            self.assertGreater(len(audio_info["word_timings"]), 80)
            total_dur = audio_info["total_duration"]
            # Normal conversational pacing (~2.55 wps) lands cleanly between 34s and 52s.
            self.assertGreaterEqual(total_dur, 34.0)
            self.assertLessEqual(total_dur, 52.0)
            self.assertAlmostEqual(audio_info["beat_windows"][0][0], 0.0, places=2)
            self.assertAlmostEqual(audio_info["beat_windows"][-1][1], total_dur, places=2)
            for s, e in audio_info["beat_windows"]:
                self.assertLess(s, e)

            for mood in reel_script.AUDIO_MOODS:
                bgm_p = reel_audio.synthesize_bgm_wav(work_dir / f"bgm_{mood}.wav", 1.5, mood=mood, seed=7)
                self.assertTrue(bgm_p.is_file())
                self.assertGreater(bgm_p.stat().st_size, 100_000)

            bgm_full = reel_audio.synthesize_bgm_wav(work_dir / "bgm.wav", total_dur, mood="cyber_pulse", seed=42)
            sfx_full = reel_audio.synthesize_sfx_wav(work_dir / "sfx.wav", total_dur, audio_info["beat_windows"], seed=42)
            master = reel_audio.master_reel_audio(
                ffmpeg_bin,
                audio_info["voice_wav"],
                bgm_full,
                sfx_full,
                work_dir / "master.wav",
                total_dur,
                has_voice=False,
            )
            self.assertTrue(master.is_file())
            with wave.open(str(master), "rb") as wf:
                self.assertEqual(wf.getnchannels(), 2)
                self.assertEqual(wf.getframerate(), reel_audio.SAMPLE_RATE)
                self.assertGreater(wf.getnframes(), int(total_dur * reel_audio.SAMPLE_RATE * 0.9))

    def test_reel_hud_html_covers_all_6_dynamic_templates_middle_stage_and_xss_escaping(self):
        topic = _make_sample_topic()
        topic["text"] = "<script>alert(1)</script> Breakthrough chip launch"
        base_script = reel_script.build_local_reel_script(topic)
        base_script["beats"][5] = {
            "kind": "interactive",
            "mode": "pause_specs",
            "pause_title": "⏸ PAUSE FOR FULL BRIEF",
            "specs": [
                {"k": "SOURCE", "v": "<b>TechCrunch</b>"},
                {"k": "STAT", "v": "$1B"},
                {"k": "CHANGE", "v": "AI toggle for schools"},
            ],
            "spoken": "Pause right now to read the full specs.",
            "image_prompt": "Studio desk",
        }
        pal = {"deep": (12, 14, 24), "accent": (245, 80, 120), "wash": (40, 120, 230)}

        # Verify ALL 6 templates render valid, escaped, middle-stage HTML documents!
        for tpl in reel_script.REEL_TEMPLATES:
            script = {**base_script, "template": tpl}
            docs = reel_hud.build_reel_hud_html_docs(
                topic,
                script,
                pal,
                handle="@<xss>",
                framed_flags=[True, True, False, False, False, False],
                allow_remote_fonts=False,
            )
            self.assertEqual(len(docs), 6)
            for doc in docs:
                self.assertNotIn("<script>", doc)
                self.assertNotIn("@<xss>", doc)
                self.assertIn("top: 225px;", doc)
                self.assertIn("background: transparent !important;", doc)
            self.assertIn("stage-below-media", docs[0])
            self.assertIn("stage-center", docs[2])
            self.assertIn("PAUSE FOR FULL BRIEF", docs[5])
            self.assertIn("&lt;b&gt;TechCrunch&lt;/b&gt;", docs[5])

        # Bottom CC position sits cleanly at the bottom (y >= 1340).
        self.assertGreaterEqual(reel_renderer.CAP_Y, 1340)

    def test_reel_renderer_6beat_offline_produces_meta_compliant_mp4(self):
        topic = _make_sample_topic()
        script = reel_script.build_local_reel_script(topic)
        script["template"] = "swiss_brutalist"
        for idx, b in enumerate(script["beats"]):
            b["spoken"] = f"Scene {idx + 1} quick test update."
        src_imgs = [
            {"image": _make_distinct_photo((30, 80, 160)), "credit": "TechCrunch"},
            {"image": _make_distinct_photo((180, 50, 40)), "credit": "FTC"},
        ]
        with tempfile.TemporaryDirectory() as tmp:
            out_mp4 = Path(tmp) / "test_reel.mp4"
            out_cov = Path(tmp) / "test_reel.cover.jpg"
            os.environ["CARD_RENDERER"] = "pillow"
            reel_meta = reel_renderer.render_news_reel(
                topic,
                out_mp4,
                cover_output_jpg=out_cov,
                source_images=src_imgs,
                reel_script=script,
                allow_ai_images=False,
                allow_network_tts=False,
                allow_remote_fonts=False,
            )
            self.assertTrue(out_mp4.is_file())
            self.assertTrue(out_cov.is_file())
            self.assertEqual(reel_meta["template"], "swiss_brutalist")
            self.assertEqual(len(reel_meta["beat_windows"]), 6)
            self.assertGreater(reel_meta["size_bytes"], 30_000)

            raw = out_mp4.read_bytes()
            moov = raw.find(b"moov")
            mdat = raw.find(b"mdat")
            self.assertGreaterEqual(moov, 0)
            self.assertGreater(mdat, moov)

            with Image.open(out_cov) as cov:
                self.assertEqual(cov.size, (1080, 1920))
                self.assertEqual(cov.mode, "RGB")

            ff = reel_audio.find_ffmpeg_binary()
            probe = subprocess.run([ff, "-i", str(out_mp4)], capture_output=True, text=True).stderr
            self.assertIn("h264", probe.lower())
            self.assertIn("yuv420p", probe.lower())
            self.assertIn("1080x1920", probe)
            self.assertIn("30 fps", probe)
            self.assertIn("aac", probe.lower())
            self.assertIn("48000 hz", probe.lower())
            self.assertIn("stereo", probe.lower())

    def test_ig_format_alternation_and_reel_caption(self):
        os.environ.pop("IG_POST_FORMAT", None)
        self.assertEqual(config.resolve_ig_post_format(), "reel")

        os.environ["IG_POST_FORMAT"] = "reel"
        self.assertEqual(config.resolve_ig_post_format(), "reel")

        os.environ["IG_POST_FORMAT"] = "alternate"
        morning = datetime(2026, 12, 16, 3, 17, tzinfo=timezone.utc)
        evening = datetime(2026, 12, 16, 15, 17, tzinfo=timezone.utc)
        self.assertEqual(config.resolve_ig_post_format(now=morning), "reel")
        self.assertEqual(config.resolve_ig_post_format(now=evening), "reel")

        os.environ["IG_POST_FORMAT"] = "carousel"
        self.assertEqual(config.resolve_ig_post_format(), "carousel")

        os.environ["IG_POST_FORMAT"] = "stories"
        with self.assertRaises(ValueError):
            config.resolve_ig_post_format()

        os.environ["STRICT_SOURCE_MODE"] = "true"
        topic = _make_sample_topic()
        cap = ig_copy.generate_instagram_reel_caption(topic)
        self.assertNotIn("swipe ↓", cap.lower())
        self.assertIn("#TheChronoByte", cap)

    def test_post_instagram_reel_meta_graph_api_payload_and_polling(self):
        os.environ["IG_USER_ID"] = "17841400009999"
        os.environ["IG_ACCESS_TOKEN"] = "ig-test-token"

        with (
            patch.object(
                ig_pub.requests,
                "post",
                side_effect=[
                    self._mock_response({"id": "reel-container-1"}),
                    self._mock_response({"id": "reel-published-42"}),
                ],
            ) as post_mock,
            patch.object(
                meta.requests,
                "get",
                side_effect=[
                    self._mock_response({"status_code": "IN_PROGRESS"}),
                    self._mock_response({"status_code": "FINISHED"}),
                ],
            ) as get_mock,
            patch.object(meta.time, "sleep") as sleep_mock,
        ):
            media_id = ig_pub.post_instagram_reel(
                "https://raw.githubusercontent.com/owner/repo/ig-media/cards/20261216-demo-reel.mp4",
                "Breaking tech update! #TechNews #TheChronoByte",
                cover_url="https://raw.githubusercontent.com/owner/repo/ig-media/cards/20261216-demo-reel-cover.jpg",
                share_to_feed=True,
            )

        self.assertEqual(media_id, "reel-published-42")
        self.assertEqual(post_mock.call_count, 2)
        create_data = post_mock.call_args_list[0].kwargs["data"]
        self.assertEqual(create_data["media_type"], "REELS")
        self.assertEqual(create_data["share_to_feed"], "true")
        self.assertTrue(create_data["video_url"].endswith(".mp4"))
        self.assertTrue(create_data["cover_url"].endswith(".jpg"))
        self.assertEqual(get_mock.call_count, 2)
        sleep_mock.assert_called_once_with(5.0)

        publish_url = post_mock.call_args_list[1].args[0]
        self.assertTrue(publish_url.endswith("/17841400009999/media_publish"))
        self.assertEqual(post_mock.call_args_list[1].kwargs["data"]["creation_id"], "reel-container-1")

    def test_prune_old_github_media_deletes_expired_mp4_and_jpg_only(self):
        now = datetime(2026, 12, 16, 12, 0, tzinfo=timezone.utc)
        listing = [
            {"name": "20261120-aaaa1111-reel.mp4", "path": "cards/20261120-aaaa1111-reel.mp4", "sha": "sha-old-mp4"},
            {"name": "20261120-aaaa1111-reel-cover.jpg", "path": "cards/20261120-aaaa1111-reel-cover.jpg", "sha": "sha-old-jpg"},
            {"name": "20261214-bbbb2222-reel.mp4", "path": "cards/20261214-bbbb2222-reel.mp4", "sha": "sha-fresh-mp4"},
            {"name": ".keep", "path": "cards/.keep", "sha": "sha-keep"},
        ]
        with (
            patch.object(media_host.requests, "get", return_value=self._mock_response(listing)),
            patch.object(media_host.requests, "delete", return_value=self._mock_response({}, status=200)) as del_mock,
        ):
            deleted = media_host.prune_old_github_media("RamanathanSks/thechronobyte", "gh-tok", keep_days=14, now=now)
        self.assertEqual(deleted, 2)
        deleted_urls = [c.args[0] for c in del_mock.call_args_list]
        self.assertTrue(any(u.endswith("20261120-aaaa1111-reel.mp4") for u in deleted_urls))
        self.assertTrue(any(u.endswith("20261120-aaaa1111-reel-cover.jpg") for u in deleted_urls))
        self.assertFalse(any("20261214-bbbb2222-reel.mp4" in u for u in deleted_urls))

    def test_main_save_reel_and_live_reel_dispatch(self):
        topic = _make_sample_topic()
        fake_meta = {
            "video_path": Path("fake.mp4"),
            "cover_path": Path("fake.cover.jpg"),
            "duration": 44.2,
            "size_bytes": 4_100_000,
            "template": "cyber_hud",
            "voice_provider": "offline_silent",
            "audio_mood": "cyber_pulse",
            "beat_windows": [(0.0, 6.0), (6.0, 14.0), (14.0, 22.0), (22.0, 30.0), (30.0, 38.0), (38.0, 44.2)],
            "word_count": 102,
        }
        with tempfile.TemporaryDirectory() as tmp:
            target_mp4 = Path(tmp) / "preview_reel.mp4"
            with (
                patch.object(pipeline, "get_topic_of_the_day", return_value=topic),
                patch.object(pipeline, "prepare_source_theme"),
                patch.object(pipeline, "prepare_source_images", return_value=[]),
                patch.object(pipeline, "render_news_reel", return_value=fake_meta) as render_mock,
            ):
                rc = cli.main(["--save-reel", str(target_mp4)])
            self.assertEqual(rc, 0)
            render_mock.assert_called_once()
            self.assertTrue(target_mp4.with_suffix(".caption.txt").is_file())

            summary_file = Path(tmp) / "summary.md"
            os.environ.update({
                "DRY_RUN": "false",
                "ENABLE_THREADS": "false",
                "ENABLE_INSTAGRAM": "true",
                "IG_POST_FORMAT": "reel",
                "GITHUB_STEP_SUMMARY": str(summary_file),
            })
            with (
                patch.object(pipeline, "get_topic_of_the_day", return_value=topic),
                patch.object(pipeline, "prepare_source_theme"),
                patch.object(pipeline, "prepare_source_images", return_value=[]),
                patch.object(pipeline, "publish_instagram_reel", return_value="ig-reel-999") as pub_reel,
                patch.object(pipeline, "publish_instagram_card") as pub_card,
            ):
                rc = cli.main([])
            self.assertEqual(rc, 0)
            pub_reel.assert_called_once()
            pub_card.assert_not_called()
            self.assertIn("Published 45s Reel (media ID `ig-reel-999`)", summary_file.read_text(encoding="utf-8"))

    def test_3d_device_mockups_and_dynamic_5_style_cinema_selection(self):
        mb = device_mockups.build_macbook_pro_html("<div>demo</div>")
        self.assertIn('id="device-rig"', mb)
        self.assertIn("mb-notch", mb)
        self.assertIn("mb-trackpad", mb)
        self.assertNotIn("\uf8ff", mb)  # No Windows-tofu Apple PUA glyph

        ip = device_mockups.build_iphone_pro_html("<div>demo</div>")
        self.assertIn("ios-island", ip)
        self.assertIn("ip-chassis", ip)

        # Default mode is always 'dynamic' (zero preset video template per style).
        mobile_t = {**_make_sample_topic(), "source": "MacRumors", "topic_tag": "Mobile Phones", "text": "Apple iPhone 18 Pro adds on-device AI chip", "summary": "New smartphone silicon."}
        self.assertEqual(hyperframes_builder.pick_cinema_style(mobile_t, {}), "dynamic")

        # Explicit cinema_style override always wins (including Motion-UI and all legacy worlds)
        for st in hyperframes_builder.CINEMA_STYLES:
            self.assertEqual(hyperframes_builder.pick_cinema_style(mobile_t, {"cinema_style": st}), st)

    def test_kinetic_figma_captions_split_on_pauses_beats_and_box_power_words(self):
        words = [
            {"word": "Google", "start": 0.15, "end": 0.55},
            {"word": "just", "start": 0.60, "end": 0.85},
            {"word": "paid", "start": 0.90, "end": 1.15},
            {"word": "$1B", "start": 1.20, "end": 1.65},
            # 0.45s vocal pause triggers a clean sentence split even without punctuation
            {"word": "Schools", "start": 2.10, "end": 2.55},
            {"word": "can", "start": 2.60, "end": 2.85},
            {"word": "switch", "start": 2.90, "end": 3.30},
            {"word": "off", "start": 3.35, "end": 3.60},
        ]
        phrases = captions_kinetic.group_kinetic_phrases(
            words, 5.0, beat_windows=[(0.0, 2.0), (2.0, 5.0)]
        )
        self.assertGreaterEqual(len(phrases), 3)
        # "$1B" must never merge with "Schools" across the pause/beat boundary
        for p in phrases:
            toks = [w["word"] for w in p["words"]]
            self.assertFalse("$1B" in toks and "Schools" in toks)
        # At least one phrase highlights a power word ("Google" or "$1B") in Figma box role
        roles = [w["role"] for p in phrases for w in p["words"]]
        self.assertIn("box", roles)
        self.assertIn("dim", roles)

    def test_reel_script_visual_scenes_bar_chart_and_ui_simulation(self):
        topic = _make_sample_topic(is_rumor=False)
        script = reel_script.build_local_reel_script(topic)
        for beat in script["beats"]:
            self.assertIn(beat.get("emotion"), reel_script.HOST_EMOTIONS)
            vs = beat.get("visual_scene")
            self.assertIsInstance(vs, dict)
            self.assertIn(vs.get("type"), reel_script.VISUAL_SCENE_TYPES)

        self.assertEqual(script["beats"][1]["visual_scene"]["type"], "ui_simulation")
        self.assertFalse(script["beats"][1]["visual_scene"]["toggle_on"])
        self.assertEqual(script["beats"][3]["visual_scene"]["type"], "animated_bar_chart")
        bars = script["beats"][3]["visual_scene"]["bars"]
        self.assertEqual(len(bars), 2)
        self.assertEqual({b["pct"] for b in bars}, {40, 100})
        self.assertEqual(bars[-1]["pct"], 100)
        self.assertTrue(bars[-1]["highlight"])

    def test_hyperframes_builder_all_5_cinema_styles_and_xss_safety(self):
        topic = _make_sample_topic()
        topic["text"] = "<script>alert(1)</script> Breakthrough chip launch"
        base_script = reel_script.build_local_reel_script(topic)
        pal = {"deep": (12, 14, 24), "accent": (56, 148, 255), "wash": (40, 120, 230)}
        windows = [(0.0, 5.0), (5.0, 10.0), (10.0, 15.0), (15.0, 20.0), (20.0, 25.0), (25.0, 30.0)]
        words = [
            {"word": "Google", "start": 0.2, "end": 0.6},
            {"word": "just", "start": 0.65, "end": 0.9},
            {"word": "shipped", "start": 0.95, "end": 1.4},
            {"word": "$1B", "start": 1.45, "end": 2.0},
        ]

        with tempfile.TemporaryDirectory() as tmp:
            for st in hyperframes_builder.CINEMA_STYLES:
                pdir = Path(tmp) / st
                idx_html = hyperframes_builder.build_hyperframes_project(
                    pdir,
                    topic=topic,
                    reel_script={**base_script, "cinema_style": st},
                    palette=pal,
                    beat_windows=windows,
                    word_timings=words,
                    total_duration=30.0,
                    beat_image_files=["beat_00.jpg", None, None, None, None, None],
                    handle="@<xss>",
                    allow_remote_fonts=False,
                )
                html_txt = idx_html.read_text(encoding="utf-8")
                self.assertIn('data-composition-id="root"', html_txt)
                self.assertIn('window.__timelines["root"] = tl;', html_txt)
                self.assertIn(f'"style": "{st}"', html_txt)
                self.assertNotIn("textContent:", html_txt)
                self.assertNotIn("<script>alert(1)</script>", html_txt)
                self.assertNotIn("@<xss>", html_txt)
                if st in {"motion_ui_dark", "motion_ui_editorial"}:
                    self.assertIn("mu-world", html_txt)
                    self.assertIn("fig-handle sq tl", html_txt)
                    self.assertIn("fig-handle sq br", html_txt)
                    self.assertIn("mu-cube-svg", html_txt)
                    self.assertIn("mu-b5-diff", html_txt)
                    self.assertIn("mu-f-done", html_txt)
                    if st == "motion_ui_editorial":
                        self.assertIn("mu-editorial", html_txt)
                        self.assertIn("figma_motion_editorial", html_txt)
                    else:
                        self.assertIn("mu-dark", html_txt)
                        self.assertIn("figma_motion_dark", html_txt)
                elif st in {"apple_keynote_3d", "kinetic_phone_glow"}:
                    self.assertIn("fig-handle", html_txt)
                elif st == "paper_docu_vox":
                    self.assertIn("px-world", html_txt)
                elif st == "neon_hud_hardware":
                    self.assertIn("nh-gauge-svg", html_txt)
                elif st == "cinema_trailer_3d":
                    self.assertIn("ct-diag-top", html_txt)

    def test_motion_ui_explicit_override_and_domain_variants(self):
        # Default routing is always zero-preset 'dynamic'; Motion-UI worlds remain selectable via explicit override.
        policy_topic = _make_sample_topic(is_rumor=False)
        self.assertEqual(hyperframes_builder.pick_cinema_style(policy_topic, {}), "dynamic")
        self.assertEqual(
            hyperframes_builder.pick_cinema_style(policy_topic, {"cinema_style": "motion_ui_editorial"}),
            "motion_ui_editorial",
        )

        ai_topic = {
            "source": "NVIDIA Newsroom",
            "text": "Open-source 550B coding model launches free for developers with 1M context window",
            "summary": "Runs 5x faster than prior open weights with full recipes and 225 shards.",
            "paragraphs": [
                "The new open-source coding model features 550 billion total parameters with 55 billion active per token.",
                "Developers get a 1 million token context window running 5x faster than previous 13 tok/s baselines.",
            ],
            "topic_tag": "AI",
            "source_url": "https://build.nvidia.com/models/nemotron",
            "published": datetime(2026, 12, 20, 12, 0, tzinfo=timezone.utc),
            "is_rumor": False,
        }
        mobile_topic = {
            "source": "9to5Mac",
            "text": "iOS 20 adds instant one-tap satellite messaging toggle on iPhone",
            "summary": "Apple updates iOS Control Center with a live toggle switch.",
            "topic_tag": "iPhone",
            "source_url": "https://9to5mac.com/2026/12/20/ios-20-toggle/",
            "published": datetime(2026, 12, 20, 12, 0, tzinfo=timezone.utc),
            "is_rumor": False,
        }

        pal = {"deep": (12, 14, 24), "accent": (56, 148, 255), "wash": (40, 120, 230)}
        windows = [(0.0, 6.0), (6.0, 13.0), (13.0, 21.0), (21.0, 29.0), (29.0, 37.0), (37.0, 44.0)]
        words = [
            {"word": "Open", "start": 0.2, "end": 0.6},
            {"word": "550B", "start": 0.65, "end": 1.1},
            {"word": "model", "start": 1.15, "end": 1.5},
            {"word": "free", "start": 1.55, "end": 1.9},
        ]
        with tempfile.TemporaryDirectory() as tmp:
            ai_script = {**reel_script.build_local_reel_script(ai_topic), "cinema_style": "motion_ui_dark"}
            ai_html = hyperframes_builder.build_hyperframes_project(
                Path(tmp) / "ai",
                topic=ai_topic,
                reel_script=ai_script,
                palette=pal,
                beat_windows=windows,
                word_timings=words,
                total_duration=44.0,
                beat_image_files=[None] * 6,
                allow_remote_fonts=False,
            ).read_text(encoding="utf-8")
            self.assertIn("mu-term-win", ai_html)
            self.assertIn("mu-dot-grid", ai_html)
            self.assertIn("build.nvidia.com", ai_html)

            mob_script = {**reel_script.build_local_reel_script(mobile_topic), "cinema_style": "motion_ui_dark"}
            mob_html = hyperframes_builder.build_hyperframes_project(
                Path(tmp) / "mob",
                topic=mobile_topic,
                reel_script=mob_script,
                palette=pal,
                beat_windows=windows,
                word_timings=words,
                total_duration=44.0,
                beat_image_files=[None] * 6,
                allow_remote_fonts=False,
            ).read_text(encoding="utf-8")
            self.assertIn("mu-os-win", mob_html)
            self.assertIn("mu-switch", mob_html)

    def test_hyperframes_engine_mocked_render_and_auto_fallback(self):
        topic = _make_sample_topic()
        script = reel_script.build_local_reel_script(topic)
        for idx, b in enumerate(script["beats"]):
            b["spoken"] = f"Scene {idx + 1} quick test."
        pal = {"deep": (12, 14, 24), "accent": (56, 148, 255), "wash": (40, 120, 230)}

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

            calls: list[tuple[list[str], dict | None]] = []

            def fake_run(cmd, **kwargs):
                calls.append((list(cmd), kwargs.get("env")))
                if "-o" in cmd:
                    Path(cmd[cmd.index("-o") + 1]).write_bytes(b"rawmp4")
                elif cmd[-1].endswith(".mp4"):
                    Path(cmd[-1]).write_bytes(b"finalmp4data" * 100)
                elif cmd[-1].endswith(".jpg"):
                    Path(cmd[-1]).write_bytes(b"\xff\xd8\xff\xd9")
                res = MagicMock()
                res.returncode = 0
                res.stdout = "ok"
                res.stderr = ""
                return res

            audio_info = {
                "voice_wav": None,
                "total_duration": 12.0,
                "beat_windows": [(0.0, 2.0), (2.0, 4.0), (4.0, 6.0), (6.0, 8.0), (8.0, 10.0), (10.0, 12.0)],
                "word_timings": [{"word": "Google", "start": 0.2, "end": 0.6}],
                "provider": "offline_silent",
            }
            with (
                patch.object(hyperframes_engine.shutil, "which", return_value="/usr/bin/node"),
                patch.object(hyperframes_engine, "find_chromium_binary", return_value="/usr/bin/chrome"),
                patch.object(hyperframes_engine, "find_ffprobe_binary", return_value=str(ffprobe_stub)),
                patch.object(hyperframes_engine.subprocess, "run", side_effect=fake_run),
                patch.object(hyperframes_engine, "verify_mp4_audio_stream", return_value=True),
            ):
                meta_out = hyperframes_engine.render_hyperframes_reel(
                    topic,
                    out_mp4,
                    out_cov,
                    script=script,
                    palette=pal,
                    unique_slots=[{"image": _make_distinct_photo((30, 80, 160))}],
                    audio_info=audio_info,
                    master_wav=master_wav,
                    ffmpeg_bin="/usr/bin/ffmpeg",
                    work_dir=tpath / "work",
                    studio_dir=studio,
                    allow_remote_fonts=False,
                )

            self.assertEqual(meta_out["engine"], "hyperframes")
            self.assertEqual(meta_out["cinema_style"], "dynamic")
            self.assertIn(meta_out["delivery_style"], reel_styles.DELIVERY_STYLES)
            self.assertEqual(len(calls), 3)
            self.assertIn("render", calls[0][0])
            self.assertEqual(calls[0][1]["HYPERFRAMES_FFMPEG_PATH"], "/usr/bin/ffmpeg")
            self.assertEqual(calls[0][1]["HYPERFRAMES_FFPROBE_PATH"], str(ffprobe_stub))
            self.assertEqual(calls[0][1]["CHROME_PATH"], "/usr/bin/chrome")

            os.environ["REEL_ENGINE"] = "auto"
            os.environ["CARD_RENDERER"] = "auto"
            fb_mp4 = tpath / "fallback.mp4"
            with (
                patch.object(reel_renderer, "is_hyperframes_available", return_value=True),
                patch.object(reel_renderer, "render_hyperframes_reel", side_effect=RuntimeError("boom")),
                patch.object(reel_renderer, "find_chromium_binary", return_value=None),
            ):
                fb_meta = reel_renderer.render_news_reel(
                    topic,
                    fb_mp4,
                    reel_script=script,
                    allow_ai_images=False,
                    allow_network_tts=False,
                    allow_remote_fonts=False,
                )
            self.assertEqual(fb_meta["engine"], "ffmpeg")
            self.assertTrue(fb_mp4.is_file())

    def test_daily_workflow_is_valid_and_failure_proof(self):
        wf_path = Path(__file__).resolve().parents[1] / ".github" / "workflows" / "daily_post.yml"
        raw = wf_path.read_text(encoding="utf-8")
        # First line must start cleanly with `name:` (prevents GitHub startup_failure typos).
        self.assertTrue(raw.lstrip().startswith("name:"))
        self.assertNotIn("\t", raw)
        self.assertIn("timeout-minutes: 20", raw)
        self.assertIn("continue-on-error: true", raw)
        self.assertIn("npm ci --prefix hyperframes_studio", raw)
        self.assertIn("|| npm install --prefix hyperframes_studio", raw)
        self.assertIn("REEL_ENGINE: 'ffmpeg'", raw)
        self.assertIn("REEL_ENGINE: 'auto'", raw)
        self.assertIn("--retries 5", raw)
        try:
            import yaml

            parsed = yaml.safe_load(raw)
            self.assertIsInstance(parsed, dict)
            self.assertIn("jobs", parsed)
            steps = parsed["jobs"]["daily-post"]["steps"]
            node_steps = [s for s in steps if "Node.js" in str(s.get("name")) or "HyperFrames" in str(s.get("name"))]
            self.assertEqual(len(node_steps), 2)
            for st in node_steps:
                self.assertTrue(st.get("continue-on-error"), f"Step {st.get('name')} must have continue-on-error: true")
        except ImportError:
            pass

    def test_reel_voice_rate_defaults_to_normal_speed_and_honors_override(self):
        os.environ.pop("REEL_VOICE_RATE", None)
        self.assertEqual(reel_audio.resolve_voice_rate(), "+0%")

        os.environ["REEL_VOICE_RATE"] = "0%"
        self.assertEqual(reel_audio.resolve_voice_rate(), "+0%")
        os.environ["REEL_VOICE_RATE"] = "+5%"
        self.assertEqual(reel_audio.resolve_voice_rate(), "+5%")
        os.environ["REEL_VOICE_RATE"] = "-5%"
        self.assertEqual(reel_audio.resolve_voice_rate(), "-5%")
        os.environ["REEL_VOICE_RATE"] = "superfast"
        self.assertEqual(reel_audio.resolve_voice_rate(), "+0%")
        os.environ.pop("REEL_VOICE_RATE", None)

        topic = _make_sample_topic()
        script = reel_script.build_local_reel_script(topic)
        with tempfile.TemporaryDirectory() as tmp:
            work_dir = Path(tmp)
            voice_wav = work_dir / "voice_48k.wav"

            def _fake_convert(_ffmpeg, _src, dst):
                reel_audio._write_stereo_wav(dst, [0.25] * 480, [0.25] * 480)
                return 39.5

            with (
                patch.object(
                    reel_audio,
                    "_synthesize_edge_tts",
                    return_value=[{"start": 0.0, "end": 0.4, "word": "Hello"}],
                ) as edge_mock,
                patch.object(reel_audio, "_convert_to_wav48", side_effect=_fake_convert),
            ):
                info = reel_audio.synthesize_voiceover_and_timings(
                    script, work_dir, "ffmpeg", allow_network=True
                )
            self.assertEqual(edge_mock.call_args.kwargs["rate_str"], "+0%")
            self.assertEqual(info["voice_wav"], voice_wav)
            self.assertTrue(info["provider"].startswith("edge-tts:"))

    def test_hyperframes_fallback_year_tag_is_dynamic(self):
        topic = _make_sample_topic()
        topic["published"] = datetime(2028, 3, 10, 12, 0, tzinfo=timezone.utc)
        topic["matched_trends"] = []
        facts = hyperframes_builder._extract_story_facts(topic, [], [])
        self.assertIn("2028", facts["tags"])
        self.assertNotIn("2026", facts["tags"])

    def test_10_delivery_styles_classification_and_zero_preset_unique_video_templates(self):
        self.assertEqual(len(reel_styles.DELIVERY_STYLES), 10)
        base = _make_sample_topic()
        cases = [
            ("sensitive_serious", {**base, "text": "Google settles $1B FTC children's privacy lawsuit", "summary": "FTC privacy settlement.", "is_rumor": False}),
            ("rumor_detective", {**base, "text": "Apple foldable iPhone leak surfaces in CAD renders", "summary": "Unconfirmed tipster leak.", "is_rumor": True}),
            ("funny_playful", {**base, "text": "AI smart toaster hilarious blunder backfires overnight", "summary": "Bizarre gadget flop.", "is_rumor": False}),
            ("versus_debate", {**base, "text": "Claude takes on OpenAI in head-to-head coding showdown", "summary": "Direct rivalry heats up.", "is_rumor": False}),
            ("future_moonshot", {**base, "source": "NASA", "topic_tag": "Space Programs", "text": "NASA Artemis lunar robot achieves autonomous milestone", "summary": "Moon exploration robotics.", "is_rumor": False}),
            ("builder_hacker", {**base, "source": "GitHub", "topic_tag": "Developer Tools", "text": "GitHub ships open-source CLI agent SDK for developers", "summary": "Apache 2.0 dev framework.", "is_rumor": False}),
            ("deep_lab_nerdy", {**base, "source": "Tom's Hardware", "topic_tag": "Computer Hardware", "text": "AMD Ryzen 2nm chip posts 45% GPU benchmark throughput jump", "summary": "Silicon efficiency gains.", "is_rumor": False}),
            ("breaking_hot_buzz", {**base, "source": "The Verge", "topic_tag": "Tech Industry", "text": "Breaking: record-breaking $50 billion tech shift shocks industry", "summary": "Viral sudden announcement.", "matched_trends": ["AI", "Tech"], "is_rumor": False}),
            ("hype_drop", {**base, "source": "PlayStation", "topic_tag": "Video Games", "text": "PlayStation unveils flagship console premiere trailer", "summary": "First look at next-gen games.", "matched_trends": [], "is_rumor": False}),
            ("casual_friend", {**base, "source": "Notion", "topic_tag": "Productivity", "text": "Notion refreshes everyday calendar notes with cleaner folders", "summary": "Small quality of life update.", "matched_trends": [], "is_rumor": False}),
        ]

        signatures: set[str] = set()
        hooks: set[str] = set()
        for expected_style, sample in cases:
            sample = {**sample, "source_url": f"https://example.com/news/{expected_style}"}
            detected = reel_styles.classify_delivery_style(sample)
            self.assertEqual(detected, expected_style)
            script = reel_script.build_local_reel_script(sample)
            self.assertEqual(script["delivery_style"], expected_style)
            self.assertTrue(script.get("interactive_hook"))
            hooks.add(script["beats"][0]["spoken"])
            facts = hyperframes_builder._extract_story_facts(sample, script["beats"], ["beat_00.jpg"] * 6)
            bp = composer.synthesize_video_blueprint(sample, script, facts)
            signatures.add(bp["signature"])

        # All 10 styles must produce unique, non-identical video templates and distinct hooks!
        self.assertEqual(len(signatures), 10)
        self.assertGreaterEqual(len(hooks), 9)

        # ZERO PRESET GUARANTEE: two DIFFERENT stories with the EXACT SAME delivery style must get DIFFERENT blueprints!
        story_a = {**base, "source_url": "https://theverge.com/2026/12/a", "text": "Breaking: massive viral AI assistant surge hits 500M users", "summary": "Record breaking growth.", "matched_trends": ["AI", "Viral"]}
        story_b = {**base, "source_url": "https://techcrunch.com/2026/12/b", "text": "Breaking: surprise $20 billion cloud alliance shocks enterprise market", "summary": "Blockbuster partnership.", "matched_trends": ["Cloud", "Enterprise"]}
        self.assertEqual(reel_styles.classify_delivery_style(story_a), "breaking_hot_buzz")
        self.assertEqual(reel_styles.classify_delivery_style(story_b), "breaking_hot_buzz")
        script_a = reel_script.build_local_reel_script(story_a)
        script_b = reel_script.build_local_reel_script(story_b)
        bp_a = composer.synthesize_video_blueprint(story_a, script_a, hyperframes_builder._extract_story_facts(story_a, script_a["beats"], ["beat_00.jpg"] * 6))
        bp_b = composer.synthesize_video_blueprint(story_b, script_b, hyperframes_builder._extract_story_facts(story_b, script_b["beats"], ["beat_00.jpg"] * 6))
        self.assertNotEqual(bp_a["signature"], bp_b["signature"])

        # Dynamic HyperFrames HTML output is XSS-safe and includes mid-reel interactive pill + blueprint metadata.
        pal = {"deep": (12, 14, 24), "accent": (56, 148, 255), "wash": (40, 120, 230)}
        windows = [(0.0, 5.0), (5.0, 10.0), (10.0, 15.0), (15.0, 20.0), (20.0, 25.0), (25.0, 30.0)]
        words = [{"word": "Breaking", "start": 0.2, "end": 0.6}, {"word": "news", "start": 0.7, "end": 1.0}]
        xss_story = {**story_a, "text": "<script>alert(1)</script> Breaking: viral $10B launch"}
        xss_script = reel_script.build_local_reel_script(xss_story)
        with tempfile.TemporaryDirectory() as tmp:
            idx = hyperframes_builder.build_hyperframes_project(
                Path(tmp) / "dyn",
                topic=xss_story,
                reel_script=xss_script,
                palette=pal,
                beat_windows=windows,
                word_timings=words,
                total_duration=30.0,
                beat_image_files=["beat_00.jpg", None, None, None, None, None],
                handle="@<xss>",
                allow_remote_fonts=False,
            )
            html_txt = idx.read_text(encoding="utf-8")
            self.assertIn('"style": "dynamic"', html_txt)
            self.assertIn("mid-interact-pill", html_txt)
            self.assertIn("data-blueprint=", html_txt)
            self.assertNotIn("<script>alert(1)</script>", html_txt)
            self.assertNotIn("@<xss>", html_txt)
            self.assertNotIn("textContent:", html_txt)


if __name__ == "__main__":
    unittest.main()
