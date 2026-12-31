"""Offline unit tests for the 2026 Viral 100K Overhaul (Reels, Carousels, Threads, Ranking, AI Media)."""
from __future__ import annotations

import base64
import os
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import MagicMock, patch

from poster.ai import images as ai_images
from poster.ai import video as ai_video
from poster.content import instagram as ig_copy
from poster.content import reel_script, reel_styles, storyboard
from poster.content import threads as threads_copy
from poster.news import ranking
from poster.render.reel import captions_kinetic, composer


def _sample_topic(**overrides) -> dict:
    base = {
        "source": "The Verge",
        "source_url": "https://www.theverge.com/2026/12/30/openai-beats-rivals-free-tool",
        "allowed_host": "www.theverge.com",
        "text": "OpenAI launches free open-source coding agent that beats paid rivals by 3x",
        "summary": "OpenAI quietly released a free local agent achieving 3x faster benchmark completions.",
        "paragraphs": [
            "OpenAI quietly released a free open-source coding agent today that runs locally on consumer laptops.",
            "Independent benchmarks show 3x faster task completion while using 40% less RAM than previous tools.",
            "Developers can install it in one command without a paid API subscription.",
            "The catch is that offline mode currently supports Python and TypeScript only, with other languages planned later.",
        ],
        "published": datetime(2026, 12, 30, 12, 0, tzinfo=timezone.utc),
        "topic_tag": "OpenAI",
        "matched_trends": ["OpenAI"],
        "is_rumor": False,
    }
    base.update(overrides)
    return base


class TestViralOverhaul(unittest.TestCase):
    def setUp(self) -> None:
        self._env_backup = dict(os.environ)
        os.environ["STRICT_SOURCE_MODE"] = "true"
        os.environ["ENABLE_AI_VIDEO_BROLL"] = "false"

    def tearDown(self) -> None:
        os.environ.clear()
        os.environ.update(self._env_backup)

    def test_ranking_boosts_viral_shareable_stories_over_dry_b2b(self) -> None:
        now = datetime(2026, 12, 30, 14, 0, tzinfo=timezone.utc)
        empty_signals = {"google_trends": [], "reddit_terms": {}, "hn_terms": {}, "cross_feed_counts": {}}
        viral_story = _sample_topic()
        dry_b2b = _sample_topic(
            text="Acme Cloud appoints new CFO and reports Q3 results for enterprise compliance",
            summary="Routine corporate quarterly update.",
        )
        viral_score = ranking.score_story_candidate(viral_story, signals=empty_signals, now=now)
        dry_score = ranking.score_story_candidate(dry_b2b, signals=empty_signals, now=now)
        self.assertGreater(viral_score["shareability_pts"], 5.0)
        self.assertLess(dry_score["shareability_pts"], 0.0)
        self.assertGreater(viral_score["score"], dry_score["score"])

    def test_all_delivery_styles_define_hook_badge_and_share_trigger(self) -> None:
        for style_id in reel_styles.DELIVERY_STYLES:
            prof = reel_styles.get_delivery_style_profile(style_id)
            self.assertTrue(prof.get("hook_badge"), f"{style_id} missing hook_badge")
            self.assertTrue(prof.get("share_trigger"), f"{style_id} missing share_trigger")
        # Sensitive news stays respectful without flippant emojis.
        sens = reel_styles.get_delivery_style_profile("sensitive_serious")
        self.assertNotIn("💀", sens["share_trigger"])
        self.assertNotIn("🔥", sens["share_trigger"])

    def test_local_reel_script_includes_viral_badges_and_pattern_interrupt_composer(self) -> None:
        topic = _sample_topic()
        script = reel_script.build_local_reel_script(topic)
        self.assertTrue(script.get("hook_badge"))
        self.assertTrue(script.get("share_trigger"))

        facts = {
            "source": topic["source"],
            "brand": "OpenAI",
            "monogram": "OA",
            "banner": "OpenAI Free Coding Agent Beats Rivals 3x",
            "setup_label": "WHAT CHANGED",
            "setup_text": topic["paragraphs"][0],
            "bullets": topic["paragraphs"][:3],
            "stat": "3x",
            "stat_label": "FASTER",
            "stat_sub": topic["paragraphs"][1],
            "cmp_a_lbl": "BEFORE",
            "cmp_a_val": "1x",
            "cmp_b_lbl": "NOW",
            "cmp_b_val": "3x",
            "upside_lbl": "THE HYPE",
            "upside_txt": topic["paragraphs"][0],
            "catch_lbl": "THE CATCH",
            "catch_txt": topic["paragraphs"][3],
            "prompt_q": "SHIPPING THIS OR SKIPPING?",
            "opt_a": "SHIPPING IT",
            "opt_b": "SKIPPING",
            "is_rumor": False,
            "imgs": [None] * 6,
        }
        bundle = composer.build_dynamic_world_bundle(topic, script, facts)
        self.assertIn("viral-flash-cut", bundle["html"])
        self.assertIn("s5-share", bundle["html"])
        self.assertIn("2.5-second retention pattern interrupt", bundle["js"])
        self.assertIn("liquid_glass_2026", composer.SURFACE_MATERIALS)
        self.assertIn("viral_split_feed", composer.SURFACE_MATERIALS)
        self.assertIn("tactile_zine_grain", composer.SURFACE_MATERIALS)
        self.assertIn("hero_viral_split", composer.HERO_LAYOUTS)
        self.assertIn("hero_kinetic_slam", composer.HERO_LAYOUTS)
        self.assertIn("punch_cut_zoom", composer.MOTION_GRAMMARS)
        self.assertIn("kinetic_glitch_snap", composer.MOTION_GRAMMARS)

        # Render EVERY hero layout and surface material to verify zero runtime/markup errors.
        for hero in composer.HERO_LAYOUTS:
            h_html = composer._render_hero_beat(hero, facts, "Dec 30", hook_badge="WAIT FOR THE CATCH")
            self.assertTrue(h_html.strip())
        for surf in composer.SURFACE_MATERIALS:
            s_html = composer._surface_background_html(surf, facts)
            self.assertTrue(s_html.strip())

    def test_new_viral_caption_modes_render_cleanly(self) -> None:
        phrases = captions_kinetic.group_kinetic_phrases(
            [
                {"word": "Wait", "start": 0.0, "end": 0.3},
                {"word": "OpenAI", "start": 0.32, "end": 0.7},
                {"word": "3x", "start": 0.72, "end": 1.0},
            ],
            total_duration=2.0,
        )
        for mode, expected_cls in (
            ("hormozi_pop", "cap-hormozi-hi"),
            ("liquid_glass_pill", "cap-liquid-hi"),
            ("zine_marker", "cap-zine-hi"),
        ):
            markup = captions_kinetic.render_captions_markup(phrases, mode)
            self.assertIn(f"cap-mode-{mode}", markup)
            self.assertIn(expected_cls, markup)

    def test_carousel_has_new_2026_styles_and_ig_threads_viral_hooks(self) -> None:
        self.assertIn("liquid_glass_2026", storyboard.VIRAL_STYLES)
        self.assertIn("zine_collage", storyboard.VIRAL_STYLES)

        topic = _sample_topic()
        caption = ig_copy.generate_instagram_caption(topic)
        self.assertLessEqual(len(caption.splitlines()[0]), 125)
        self.assertIn("@thechronobyte", caption)
        self.assertTrue("Send" in caption or "Share" in caption or "Save" in caption)
        tags = [tok for tok in caption.splitlines()[-1].split() if tok.startswith("#")]
        self.assertLessEqual(len(tags), 6)
        self.assertIn("#TheChronoByte", tags)

        posts = threads_copy.generate_thread(topic)
        self.assertTrue(posts)
        self.assertNotIn("Fresh from", posts[0])
        self.assertIn("▸", posts[0])
        for p in posts:
            self.assertLessEqual(len(p.encode("utf-8")), 500)

    def test_gemini_image_interactions_and_optional_omni_video_broll(self) -> None:
        self.assertIn("gemini-nano-banana-2.1", ai_images.DEFAULT_GEMINI_IMAGE_MODELS)
        b64 = ai_images._extract_interaction_image_b64({
            "steps": [{"type": "model_output", "content": [{"type": "image", "data": "QUJD"}]}]
        })
        self.assertEqual(b64, "QUJD")

        # Video B-roll is disabled by default ($0/month safe).
        topic = _sample_topic()
        self.assertFalse(ai_video.should_enable_ai_video_broll())
        with tempfile.TemporaryDirectory() as tmpdir:
            out_path = Path(tmpdir) / "broll.mp4"
            self.assertIsNone(ai_video.generate_ai_broll_clip(topic, out_path))

            os.environ["ENABLE_AI_VIDEO_BROLL"] = "true"
            os.environ["GEMINI_API_KEY"] = "test-key"
            self.assertTrue(ai_video.should_enable_ai_video_broll())

            fake_mp4 = b"\x00\x00\x00\x18ftypmp42" + b"\x00" * 2048
            mock_resp = MagicMock()
            mock_resp.status_code = 200
            mock_resp.raise_for_status.return_value = None
            mock_resp.json.return_value = {
                "steps": [
                    {
                        "type": "model_output",
                        "content": [{"type": "video", "data": base64.b64encode(fake_mp4).decode("ascii")}],
                    }
                ]
            }
            with patch.object(ai_video.requests, "post", return_value=mock_resp) as post_mock:
                result = ai_video.generate_ai_broll_clip(topic, out_path, duration_seconds=5)
            self.assertEqual(result, out_path)
            self.assertTrue(out_path.is_file())
            self.assertEqual(out_path.read_bytes(), fake_mp4)
            self.assertEqual(post_mock.call_args.kwargs["json"]["model"], "gemini-omni-1.2-flash")


if __name__ == "__main__":
    unittest.main()
