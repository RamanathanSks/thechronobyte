"""Offline unit & integration tests for the 1-minute interactive AI Reels explainer pipeline."""

from __future__ import annotations

from datetime import datetime, timezone
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import MagicMock, patch
import wave

from PIL import Image

import ai_director
import post_daily as bot
import reel_audio
import reel_director
import reel_renderer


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
            "Privacy advocates say the agreement sets a major benchmark for how big tech must handle youth data across AI-powered tools.",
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

    def test_reel_director_1min_local_script_clean_facts_and_rumor_guard(self):
        topic = _make_sample_topic(is_rumor=False)
        script = reel_director.build_local_reel_script(topic)
        self.assertEqual(script["provider"], "local")
        self.assertIn(script["audio_mood"], reel_director.AUDIO_MOODS)
        self.assertIn(script["voice_vibe"], reel_director.VOICE_VIBES)
        self.assertEqual(len(script["beats"]), 8)
        self.assertEqual(tuple(b["kind"] for b in script["beats"]), reel_director.BEAT_KINDS)

        # Full 1-minute depth: ~145+ spoken words with story-specific hook (never dry 30-word blurb).
        total_words = sum(len(b["spoken"].split()) for b in script["beats"])
        self.assertGreaterEqual(total_words, 130)
        self.assertIn("google", script["beats"][0]["spoken"].lower())

        # Synthetic price metadata & self-link boilerplate must never leak into beats.
        joined_all = " ".join(str(b) for b in script["beats"]).lower()
        self.assertNotIn("not a live retailer quote", joined_all)
        self.assertNotIn("united states, usd", joined_all)
        self.assertNotIn("please see our launch article", joined_all)
        self.assertNotIn("earlier today, we reported", joined_all)
        self.assertEqual(script["beats"][4]["stat"], "$1 billion")

        # All 8 beats have distinct image prompts.
        prompts = [b["image_prompt"] for b in script["beats"]]
        self.assertEqual(len(set(prompts)), 8)

        # Rumor stories explicitly surface RUMOR in Beat 1 kicker, Beat 1 speech, & dark_tension mood.
        rumor_topic = _make_sample_topic(is_rumor=True)
        rumor_script = reel_director.build_local_reel_script(rumor_topic)
        self.assertEqual(rumor_script["audio_mood"], "dark_tension")
        self.assertIn("RUMOR", rumor_script["beats"][0]["kicker"].upper())
        self.assertIn("leak", rumor_script["beats"][0]["spoken"].lower())

        # Hardware frequency stats like 8 kHz / 600 MHz also match cleanly.
        self.assertIsNotNone(ai_director._STAT_RE.search("Features an 8 kHz polling rate and 600 MHz MCU"))

    def test_reel_director_gemini_8beat_validation_and_sanitization(self):
        topic = _make_sample_topic(is_rumor=True)
        os.environ["GEMINI_API_KEY"] = "secret-gem-test-key"
        fake_ai_json = {
            "audio_mood": "cyber_pulse",
            "voice_vibe": "crisp_female",
            "beats": [
                {"kind": "hook", "kicker": "GOOGLE", "banner": "Google ==$1B== school AI deal", "spoken": "Hold on — Google just backed down on classroom AI after a massive one billion dollar FTC deal.", "image_prompt": "Classroom laptop glowing screen editorial photo"},
                {"kind": "setup", "kicker": "WHAT HAPPENED", "chip_label": "THE BREAKDOWN", "chip_text": "Schools can turn off AI Overviews without losing Google Search.", "spoken": "Here is what happened: districts can now disable AI Overviews directly inside Workspace for Education.", "image_prompt": "Minimalist toggle switch UI glowing macro shot"},
                {"kind": "context", "kicker": "THE BACKSTORY", "before_label": "BEFORE", "before_text": "November plan threatened to block Search if AI was disabled.", "now_label": "RIGHT NOW", "now_text": "Full standard Search stays live with AI cleanly switched off.", "spoken": "To understand why this matters, remember that earlier plans risked cutting off Search entirely for schools opting out.", "image_prompt": "Editorial dark glass timeline hardware concept"},
                {"kind": "deep_dive", "kicker": "KEY DETAILS", "title": "HOW IT WORKS", "bullets": ["Admin toggle inside Workspace for Education", "Web, images, video, and news tabs stay active", "Zero forced generative summaries for students"], "spoken": "Digging into the details, school admins get a direct switch while keeping classic web, image, and news tabs untouched.", "image_prompt": "Overhead minimalist studio laptop keyboard lighting"},
                {"kind": "numbers", "kicker": "BY THE NUMBERS", "stat": "$1B", "stat_label": "COPPA PENALTY", "sub_fact": "Surpasses TikTok's $400 million FTC privacy settlement.", "spoken": "Look at the scale: one billion dollars makes this the largest children's privacy settlement in FTC history.", "image_prompt": "Dramatic marble courthouse columns dusk light"},
                {"kind": "impact", "kicker": "WHY IT MATTERS", "impact_label": "WHAT CHANGES FOR YOU", "impact_text": "Sets a clear precedent for user control over forced AI features.", "spoken": "So why does this matter to you? It proves real pushback can force big tech to build clean AI off switches.", "image_prompt": "Warm documentary hands typing on dark laptop"},
                {"kind": "catch", "kicker": "REALITY CHECK", "left_label": "THE UPSIDE", "left_text": "Teachers and parents regain control over classroom Search.", "right_label": "THE CATCH", "right_text": "Final federal court approval is still pending before rollout.", "spoken": "Now here is the catch: final court sign-off is still required before the new toggle hits every district.", "image_prompt": "Split editorial glass studio still life"},
                {"kind": "interactive", "mode": "vote", "prompt_line": "SMART MOVE OR OVERDUE?", "option_a": "OVERDUE 🔥", "option_b": "TOO FAR 💀", "spoken": "Should every app include a one-click AI off switch? Drop your vote below and follow for more.", "image_prompt": "Moody dark tech podium spotlight"},
            ],
            "ig_caption": "Google agreed to a $1B FTC settlement allowing schools to turn off AI in Search.\n\nShould every search engine offer a one-click AI off switch?",
        }
        with patch.object(ai_director, "_call_gemini_json", return_value=(fake_ai_json, "gemini:test")):
            script = reel_director.direct_reel(topic, allow_ai=True)

        self.assertEqual(script["provider"], "gemini:test")
        self.assertEqual(len(script["beats"]), 8)
        # Rumor stories enforce RUMOR prefix on Beat 1 kicker, Beat 1 & Beat 7 speech, and ig_caption.
        self.assertIn("RUMOR", script["beats"][0]["kicker"].upper())
        self.assertIn("rumor", script["beats"][0]["spoken"].lower())
        self.assertIn("rumor", script["beats"][6]["spoken"].lower())
        self.assertIn("rumor", (script["ig_caption"] or "").lower())
        self.assertEqual(script["beats"][7]["mode"], "vote")
        self.assertEqual(script["beats"][7]["option_a"], "OVERDUE 🔥")

    def test_reel_audio_1min_offline_synthesis_and_mastering(self):
        ffmpeg_bin = reel_audio.find_ffmpeg_binary()
        self.assertIsNotNone(ffmpeg_bin, "FFmpeg (or imageio-ffmpeg) must be available")
        topic = _make_sample_topic()
        script = reel_director.build_local_reel_script(topic)

        with tempfile.TemporaryDirectory() as tmp:
            work_dir = Path(tmp)
            audio_info = reel_audio.synthesize_voiceover_and_timings(
                script, work_dir, ffmpeg_bin, allow_network=False
            )
            self.assertEqual(audio_info["provider"], "offline_silent")
            self.assertEqual(len(audio_info["beat_windows"]), 8)
            self.assertGreater(len(audio_info["word_timings"]), 120)
            total_dur = audio_info["total_duration"]
            # 1-minute script produces ~50-65s offline duration.
            self.assertGreaterEqual(total_dur, 45.0)
            self.assertLessEqual(total_dur, 72.0)
            self.assertAlmostEqual(audio_info["beat_windows"][0][0], 0.0, places=2)
            self.assertAlmostEqual(audio_info["beat_windows"][-1][1], total_dur, places=2)
            for s, e in audio_info["beat_windows"]:
                self.assertLess(s, e)

            # Verify fast 4-bar arranged BGM across all 5 moods + full 60s track + SFX + FFmpeg master.
            for mood in reel_director.AUDIO_MOODS:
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

    def test_reel_hud_html_covers_all_8_beats_safe_zones_and_xss_escaping(self):
        topic = _make_sample_topic()
        topic["text"] = "<script>alert(1)</script> Breakthrough chip launch"
        script = reel_director.build_local_reel_script(topic)
        script["beats"][7] = {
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
        palette = {"deep": (12, 14, 24), "accent": (245, 80, 120), "wash": (40, 120, 230)}
        docs = reel_renderer.build_reel_hud_html_docs(
            topic, script, palette, handle="@<xss>", allow_remote_fonts=False
        )
        self.assertEqual(len(docs), 8)
        for doc in docs:
            self.assertNotIn("<script>", doc)
            self.assertNotIn("@<xss>", doc)
            self.assertIn("top: 225px;", doc)
            self.assertIn("background: transparent !important;", doc)
        self.assertIn("timeline-stack", docs[2])
        self.assertIn("breakdown-card", docs[3])
        self.assertIn("impact-card", docs[5])
        self.assertIn("PAUSE FOR FULL BRIEF", docs[7])
        self.assertIn("&lt;b&gt;TechCrunch&lt;/b&gt;", docs[7])

    def test_reel_renderer_8beat_offline_produces_meta_compliant_mp4(self):
        topic = _make_sample_topic()
        # Use all 8 real beat kinds with concise test speech so offline CI finishes fast while testing all 8 scenes!
        script = reel_director.build_local_reel_script(topic)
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
            meta = reel_renderer.render_news_reel(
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
            self.assertEqual(len(meta["beat_windows"]), 8)
            self.assertGreater(meta["size_bytes"], 30_000)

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

    def test_post_daily_ig_format_alternation_and_reel_caption(self):
        os.environ.pop("IG_POST_FORMAT", None)
        self.assertEqual(bot._resolve_ig_post_format(), "carousel")

        os.environ["IG_POST_FORMAT"] = "reel"
        self.assertEqual(bot._resolve_ig_post_format(), "reel")

        os.environ["IG_POST_FORMAT"] = "alternate"
        morning = datetime(2026, 12, 16, 3, 17, tzinfo=timezone.utc)
        evening = datetime(2026, 12, 16, 15, 17, tzinfo=timezone.utc)
        self.assertEqual(bot._resolve_ig_post_format(now=morning), "carousel")
        self.assertEqual(bot._resolve_ig_post_format(now=evening), "reel")

        os.environ["IG_POST_FORMAT"] = "stories"
        with self.assertRaises(ValueError):
            bot._resolve_ig_post_format()

        os.environ["STRICT_SOURCE_MODE"] = "true"
        topic = _make_sample_topic()
        cap = bot.generate_instagram_reel_caption(topic)
        self.assertNotIn("swipe ↓", cap.lower())
        self.assertIn("#TheChronoByte", cap)

    def test_post_instagram_reel_meta_graph_api_payload_and_polling(self):
        os.environ["IG_USER_ID"] = "17841400009999"
        os.environ["IG_ACCESS_TOKEN"] = "ig-test-token"

        with (
            patch.object(
                bot.requests,
                "post",
                side_effect=[
                    self._mock_response({"id": "reel-container-1"}),
                    self._mock_response({"id": "reel-published-42"}),
                ],
            ) as post_mock,
            patch.object(
                bot.requests,
                "get",
                side_effect=[
                    self._mock_response({"status_code": "IN_PROGRESS"}),
                    self._mock_response({"status_code": "FINISHED"}),
                ],
            ) as get_mock,
            patch.object(bot.time, "sleep") as sleep_mock,
        ):
            media_id = bot.post_instagram_reel(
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
            patch.object(bot.requests, "get", return_value=self._mock_response(listing)),
            patch.object(bot.requests, "delete", return_value=self._mock_response({}, status=200)) as del_mock,
        ):
            deleted = bot._prune_old_github_media("RamanathanSks/thechronobyte", "gh-tok", keep_days=14, now=now)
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
            "duration": 58.4,
            "size_bytes": 7_400_000,
            "voice_provider": "offline_silent",
            "audio_mood": "cyber_pulse",
            "beat_windows": [(0.0, 6.0), (6.0, 14.0), (14.0, 22.0), (22.0, 31.0), (31.0, 39.0), (39.0, 46.0), (46.0, 52.0), (52.0, 58.4)],
            "word_count": 158,
        }
        with tempfile.TemporaryDirectory() as tmp:
            target_mp4 = Path(tmp) / "preview_reel.mp4"
            with (
                patch.object(bot, "get_topic_of_the_day", return_value=topic),
                patch.object(bot, "_prepare_source_theme"),
                patch.object(bot, "_prepare_source_images", return_value=[]),
                patch.object(reel_renderer, "render_news_reel", return_value=fake_meta) as render_mock,
            ):
                rc = bot.main(["--save-reel", str(target_mp4)])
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
                patch.object(bot, "get_topic_of_the_day", return_value=topic),
                patch.object(bot, "_prepare_source_theme"),
                patch.object(bot, "_prepare_source_images", return_value=[]),
                patch.object(bot, "publish_instagram_reel", return_value="ig-reel-999") as pub_reel,
                patch.object(bot, "publish_instagram_card") as pub_card,
            ):
                rc = bot.main([])
            self.assertEqual(rc, 0)
            pub_reel.assert_called_once()
            pub_card.assert_not_called()
            self.assertIn("Published 1-min Reel (media ID `ig-reel-999`)", summary_file.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
