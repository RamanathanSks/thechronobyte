"""Offline unit tests for Gemini AI Creative Director and HTML5/CSS3 viral IG renderer."""

from datetime import datetime, timezone
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from PIL import Image
import requests

import ai_director
import card_generator as cg
import html_renderer
import post_daily as bot


class AIDirectorAndHtmlRendererTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.dict(os.environ, {"ALLOW_REMOTE_FONTS": "false"}, clear=True))
        self.enterContext(
            patch("requests.sessions.Session.request", side_effect=AssertionError("Unexpected network call"))
        )
        self.topic = {
            "source": "MacRumors",
            "allowed_host": "www.macrumors.com",
            "topic_tag": "iPhone 18 Pro",
            "text": "Apple reportedly testing variable aperture camera for iPhone 18 Pro",
            "summary": "Supply chain reports say Apple is testing a mechanical aperture lens.",
            "paragraphs": [
                "Today we announced a 2.4x faster optical sensor assembly entering early validation.",
                "The lens adjusts light intake mechanically for sharper low-light photography and natural depth of field.",
                "Mass production of the new camera module is reportedly targeted for late next year.",
            ],
            "source_url": "https://www.macrumors.com/2026/12/13/iphone-18-pro-variable-aperture/",
            "published": datetime(2026, 12, 13, 12, tzinfo=timezone.utc),
            "is_rumor": True,
        }

    @staticmethod
    def _resp(payload: dict, status: int = 200) -> requests.Response:
        resp = requests.Response()
        resp.status_code = status
        resp._content = json.dumps(payload).encode("utf-8")
        resp.headers["Content-Type"] = "application/json"
        return resp

    def test_gemini_director_uses_header_key_handles_429_fallback_and_enforces_rumor_guard(self):
        os.environ["GEMINI_API_KEY"] = "secret-gemini-key-xyz"
        ai_payload = {
            "style": "pubity_flash",
            "cover": {
                "kicker": "IPHONE 18 PRO",  # Intentionally omits RUMOR to verify auto-enforcement.
                "headline": "Apple Testing ==Variable Aperture== Lens for iPhone 18 Pro",
                "subline": "",
            },
            "slides": [
                {
                    "layout": "big_stat",
                    "kicker": "OPTICAL JUMP",
                    "stat": "2.4x",
                    "stat_label": "FASTER SENSOR PIPELINE",
                    "headline": "Real optics over ==fake blur==",
                    "body": "Mechanical blades let the sensor adapt to low light naturally.",
                },
                {
                    "layout": "versus_split",
                    "kicker": "KEY TAKEAWAYS",  # Banned cliche -> should be replaced automatically.
                    "headline": "Upgrade or ==wait?==",
                    "left_label": "THE WIN",
                    "left_text": "DSLR-style depth control in a pocket camera.",
                    "right_label": "THE CATCH",
                    "right_text": "Still an early supply-chain test, not officially confirmed.",
                },
            ],
            "closer": {
                "eyebrow": "BE HONEST",
                "question": "Would a mechanical camera lens make you upgrade?",
                "subtext": "via MacRumors",
            },
            "ig_caption": (
                "Apple might finally bring a mechanical variable aperture lens to iPhone 18 Pro.\n\n"
                "Instead of relying only on software portrait blur, the lens physically adjusts light intake for cleaner night shots.\n\n"
                "Would this actually make you upgrade next year?"
            ),
            "threads_posts": [
                "Apple is testing a variable aperture camera for iPhone 18 Pro — mechanical blades instead of fake portrait blur.",
                "If this actually ships next year, are you upgrading or sticking with your current phone?",
            ],
        }
        resps = [
            self._resp({"error": {"code": 429, "message": "Rate limited"}}, status=429),
            self._resp({"candidates": [{"content": {"parts": [{"text": json.dumps(ai_payload)}]}}]}, status=200),
        ]
        with patch.object(ai_director.requests, "post", side_effect=resps) as post:
            direction = ai_director.direct_story(self.topic, source_images_count=2, allow_ai=True)

        self.assertEqual(post.call_count, 2)
        for call in post.call_args_list:
            # Secret must NEVER appear in URL query string; must use x-goog-api-key header.
            self.assertNotIn("secret-gemini-key-xyz", call.args[0])
            self.assertEqual(call.kwargs["headers"]["x-goog-api-key"], "secret-gemini-key-xyz")
            self.assertEqual(call.kwargs["json"]["generationConfig"]["responseMimeType"], "application/json")

        self.assertEqual(direction["provider"], "gemini:gemini-2.5-flash-lite")
        self.assertEqual(direction["style"], "pubity_flash")
        self.assertIn("RUMOR", direction["cover"]["kicker"])
        self.assertNotIn("KEY TAKEAWAYS", direction["slides"][1]["kicker"])
        self.assertIn("rumor", direction["ig_caption"].lower())
        self.assertIn("rumor", direction["threads_posts"][0].lower())
        self.assertIn("rumor", direction["closer"]["subtext"].lower())

    def test_local_storyboard_strips_first_person_pr_and_avoids_boilerplate(self):
        board = ai_director.build_local_storyboard(self.topic, source_images_count=1)
        self.assertIn(board["style"], ai_director.VIRAL_STYLES)
        self.assertIn("==", board["cover"]["headline"])
        serialized = json.dumps(board).lower()
        self.assertNotIn("key takeaways", serialized)
        self.assertNotIn("today we announced", serialized)
        self.assertNotIn("tap link in bio for the verified", serialized)
        self.assertIn("rumor", board["cover"]["kicker"].lower())

    def test_html_builder_covers_all_seven_viral_styles_and_escapes_html(self):
        hero = Image.new("RGB", (1400, 900), (220, 64, 140))
        tall_phone = Image.new("RGB", (500, 1100), (30, 80, 210))
        palette = cg._resolve_live_palette([{"image": hero}], None, 77)
        xss_topic = {**self.topic, "text": "<script>alert(1)</script> Apple testing ==new lens=="}

        rendered_covers = set()
        for style in ai_director.VIRAL_STYLES:
            board = {
                "provider": "gemini:gemini-2.5-flash",
                "style": style,
                "cover": {
                    "kicker": "RUMOR · APPLE",
                    "headline": "<script>x</script> Apple Testing ==Variable Aperture== Lens",
                    "subline": "Mechanical optics coming to Pro models",
                },
                "slides": [
                    {"layout": "photo_caption", "kicker": "CLOSER LOOK", "headline": "Real ==glass==", "body": "Sharper low light."},
                    {"layout": "big_stat", "kicker": "SPEED", "stat": "2.4x", "stat_label": "FASTER", "body": "Big optical jump."},
                    {"layout": "bento_facts", "kicker": "SPECS", "headline": "Key ==changes==", "tiles": [{"label": "LENS", "value": "Variable aperture"}, {"label": "CHIP", "value": "Next-gen ISP"}]},
                ],
                "closer": {"eyebrow": "REAL TALK", "question": "Upgrading or skipping?", "subtext": "Unconfirmed rumor"},
            }
            docs = html_renderer.build_carousel_html_docs(
                xss_topic,
                board,
                palette,
                [{"image": hero}, {"image": tall_phone}],
                allow_remote_fonts=False,
            )
            self.assertEqual(len(docs), 5)
            rendered_covers.add(docs[0])
            combined = "\n".join(docs)
            self.assertNotIn("<script>x</script>", combined)
            self.assertIn("&lt;script&gt;x&lt;/script&gt;", combined)
            self.assertIn("data:image/jpeg;base64,", docs[0])
            self.assertNotIn("KEY TAKEAWAYS", combined)
            self.assertNotIn("FULL ARTICLE &amp; DISCUSSION", combined)
            self.assertIn("photo-smart", docs[1])  # Tall phone screenshot gets smart blurred-ambient frame.
        self.assertEqual(len(rendered_covers), len(ai_director.VIRAL_STYLES))

    def test_chrome_html_engine_renders_exact_1080x1350_jpegs_offline(self):
        if not html_renderer.find_chromium_binary():
            self.skipTest("No Chromium/Chrome binary installed in test environment")
        hero = Image.new("RGB", (1400, 900), (24, 110, 220))
        with tempfile.TemporaryDirectory() as tmpdir:
            slides = cg.render_news_carousel(
                self.topic,
                tmpdir,
                theme="pubity_flash",
                max_slides=4,
                stem="viral",
                source_images=[hero],
            )
            self.assertGreaterEqual(len(slides), 3)
            for p in slides:
                self.assertTrue(p.is_file())
                with Image.open(p) as img:
                    self.assertEqual((img.format, img.size, img.mode), ("JPEG", (1080, 1350), "RGB"))

    def test_post_daily_uses_gemini_direction_once_and_never_leaks_key(self):
        os.environ.update({
            "DRY_RUN": "true",
            "ENABLE_THREADS": "true",
            "ENABLE_INSTAGRAM": "true",
            "STRICT_SOURCE_MODE": "false",
            "GEMINI_API_KEY": "super-secret-gemini-key",
            "CARD_RENDERER": "pillow",
        })
        fake_dir = {
            "provider": "gemini:gemini-2.5-flash",
            "style": "pubity_flash",
            "cover": {"kicker": "RUMOR · APPLE", "headline": "Apple Testing ==Variable Aperture==", "subline": ""},
            "slides": [],
            "closer": {"eyebrow": "BE HONEST", "question": "Upgrading or skipping?", "subtext": "via MacRumors"},
            "ig_caption": "👀 Rumor watch: Apple is testing a mechanical aperture lens for iPhone 18 Pro.\n\nWould you upgrade for real optical control?",
            "threads_posts": ["👀 Rumor: Apple is reportedly testing a variable aperture camera for iPhone 18 Pro. Worth waiting for?"],
        }
        with (
            patch.object(bot, "get_topic_of_the_day", return_value={**self.topic}),
            patch.object(ai_director, "direct_story", return_value=fake_dir) as director,
            self.assertLogs(level="INFO") as logs,
        ):
            rc = bot.main([])
        self.assertEqual(rc, 0)
        director.assert_called_once()
        combined = " ".join(logs.output)
        self.assertIn("mechanical aperture lens", combined)
        self.assertNotIn("super-secret-gemini-key", combined)

        # Verify _format_runtime_error redacts GEMINI_API_KEY cleanly too.
        err_resp = self._resp({"error": {"code": 403, "message": "Invalid key super-secret-gemini-key"}}, status=403)
        formatted = bot._format_runtime_error(requests.HTTPError(response=err_resp))
        self.assertNotIn("super-secret-gemini-key", formatted)
        self.assertIn("[REDACTED]", formatted)


if __name__ == "__main__":
    unittest.main()
