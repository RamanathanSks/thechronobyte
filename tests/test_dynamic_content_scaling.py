"""Offline tests verifying dynamic carousel slide scaling (up to 10),
dynamic Reel beat expansion (6-9 beats), and richer Instagram caption clarity.
"""
from __future__ import annotations

import os
import unittest
from datetime import datetime, timezone
from unittest.mock import patch

from poster.config import MAX_CAROUSEL_SLIDES, resolve_max_carousel_slides
from poster.content import instagram, reel_script, storyboard
from poster.render.reel import composer, hyperframes_builder


def _sample_topic(num_paragraphs: int) -> dict:
    paragraphs = [
        f"Technical breakdown point {i}: The new system introduces architecture stage {i} with "
        f"{(i + 1) * 12}% higher throughput and dedicated memory bandwidth improvements for developers."
        for i in range(1, num_paragraphs + 1)
    ]
    return {
        "source": "NVIDIA",
        "text": "NVIDIA Unveils Next-Gen Blackwell Ultra Architecture for Developers",
        "summary": paragraphs[0],
        "paragraphs": paragraphs,
        "published": datetime(2026, 12, 26, 10, 0, tzinfo=timezone.utc),
        "source_url": f"https://blogs.nvidia.com/blog/blackwell-ultra-{num_paragraphs}/",
        "topic_tag": "AI Hardware",
        "is_rumor": False,
        "matched_trends": ["NVIDIA", "Blackwell"],
    }


class DynamicContentScalingTests(unittest.TestCase):
    def test_max_carousel_slides_defaults_to_instagram_10_and_respects_env(self):
        self.assertEqual(MAX_CAROUSEL_SLIDES, 10)
        with patch.dict(os.environ, {}, clear=False):
            os.environ.pop("MAX_CAROUSEL_SLIDES", None)
            self.assertEqual(resolve_max_carousel_slides(), 10)
        with patch.dict(os.environ, {"MAX_CAROUSEL_SLIDES": "7"}):
            self.assertEqual(resolve_max_carousel_slides(), 7)
        with patch.dict(os.environ, {"MAX_CAROUSEL_SLIDES": "15"}):
            self.assertEqual(resolve_max_carousel_slides(), 10)

    def test_carousel_storyboard_scales_dynamically_with_information_density(self):
        short_topic = _sample_topic(2)
        rich_topic = _sample_topic(14)

        short_board = storyboard.build_local_storyboard(short_topic)
        rich_board = storyboard.build_local_storyboard(rich_topic)

        # Short story stays concise (1-2 inner slides -> 3-4 total).
        self.assertLessEqual(len(short_board["slides"]), 2)
        # Rich story dynamically adds slides up to 8 inner slides (10 total w/ cover + closer) without losing content.
        self.assertGreaterEqual(len(rich_board["slides"]), 5)
        self.assertLessEqual(len(rich_board["slides"]), 8)

        # AI Director validator also accepts up to 8 inner slides (10 total) with fuller body text.
        ai_raw = {
            "style": "cyber_bento",
            "cover": {"kicker": "AI HARDWARE", "headline": "NVIDIA Unveils ==Blackwell Ultra== Architecture"},
            "slides": [
                {
                    "layout": "bold_statement",
                    "kicker": f"PART {i}",
                    "headline": f"Clear explanation of stage {i}",
                    "body": (
                        f"This slide explains stage {i} in complete detail so readers understand how the "
                        f"architecture works, why it matters in production, and what developers should expect next."
                    ),
                }
                for i in range(1, 8)
            ],
            "closer": {"eyebrow": "YOUR CALL", "question": "Does this change your next AI cluster build?", "subtext": "via NVIDIA"},
        }
        validated = storyboard._validate_and_normalize_direction(ai_raw, rich_topic, rich_board)
        self.assertEqual(len(validated["slides"]), 7)
        self.assertGreater(len(validated["slides"][0]["body"]), 140)

    def test_instagram_caption_preserves_more_points_for_clarity(self):
        rich_topic = _sample_topic(10)
        with patch.dict(os.environ, {"STRICT_SOURCE_MODE": "true"}):
            caption = instagram.generate_instagram_caption(rich_topic)
        bullet_lines = [ln for ln in caption.splitlines() if ln.startswith("• ")]
        self.assertGreaterEqual(len(bullet_lines), 5)
        self.assertLessEqual(len(caption), 2200)

    def test_reel_script_and_composer_scale_dynamically_from_6_to_9_beats(self):
        short_topic = _sample_topic(3)
        rich_topic = _sample_topic(12)

        short_script = reel_script.build_local_reel_script(short_topic)
        rich_script = reel_script.build_local_reel_script(rich_topic)

        # Short story stays 6 beats; rich story dynamically inserts extra deep_dive beats (7-9 beats total).
        self.assertEqual(len(short_script["beats"]), 6)
        self.assertGreaterEqual(len(rich_script["beats"]), 8)
        self.assertLessEqual(len(rich_script["beats"]), 9)
        self.assertEqual(rich_script["beats"][0]["kind"], "hook")
        self.assertEqual(rich_script["beats"][-1]["kind"], "interactive")

        # Dynamic HyperFrames composer renders all N scenes cleanly (no hardcoded 6-beat limit).
        n_beats = len(rich_script["beats"])
        beat_files = [f"beat_{i}.jpg" for i in range(n_beats)]
        facts = hyperframes_builder._extract_story_facts(rich_topic, rich_script["beats"], beat_files)
        bundle = composer.build_dynamic_world_bundle(rich_topic, rich_script, facts)

        self.assertEqual(len(bundle["blueprint"]["beat_layouts"]), n_beats)
        for idx in range(n_beats):
            self.assertIn(f'id="scene-{idx}"', bundle["html"])
        self.assertIn(f"const beatCount = {n_beats};", bundle["js"])


if __name__ == "__main__":
    unittest.main()
