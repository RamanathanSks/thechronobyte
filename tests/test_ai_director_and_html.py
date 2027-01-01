"""Offline unit tests for Gemini AI Creative Director and HTML5/CSS3 viral IG renderer."""

from __future__ import annotations

import base64
import io
import json
import os
import re
import tempfile
import unittest
from datetime import datetime, timezone
from unittest.mock import patch

import requests
from PIL import Image, ImageDraw

from poster import cli, pipeline, reporting
from poster.ai import images as ai_images
from poster.ai import llm
from poster.content import storyboard
from poster.news import parsing, trends
from poster.render import browser, palette
from poster.render.carousel import builder as carousel_builder
from poster.render.carousel import html as carousel_html
from poster.utils import imaging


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
        with patch.object(llm.requests, "post", side_effect=resps) as post:
            direction = storyboard.direct_story(self.topic, source_images_count=2, allow_ai=True)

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
        board = storyboard.build_local_storyboard(self.topic, source_images_count=1)
        self.assertIn(board["style"], storyboard.VIRAL_STYLES)
        self.assertIn("==", board["cover"]["headline"])
        serialized = json.dumps(board).lower()
        self.assertNotIn("key takeaways", serialized)
        self.assertNotIn("today we announced", serialized)
        self.assertNotIn("tap link in bio for the verified", serialized)
        self.assertIn("rumor", board["cover"]["kicker"].lower())

    def test_html_builder_covers_all_seven_viral_styles_and_escapes_html(self):
        hero = Image.new("RGB", (1400, 900), (220, 64, 140))
        tall_phone = Image.new("RGB", (500, 1100), (30, 80, 210))
        pal = palette.resolve_live_palette([{"image": hero}], None, 77)
        xss_topic = {**self.topic, "text": "<script>alert(1)</script> Apple testing ==new lens=="}

        rendered_covers = set()
        for style in storyboard.VIRAL_STYLES:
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
            docs = carousel_html.build_carousel_html_docs(
                xss_topic,
                board,
                pal,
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
        self.assertEqual(len(rendered_covers), len(storyboard.VIRAL_STYLES))

    def test_chrome_html_engine_renders_exact_1080x1350_jpegs_offline(self):
        if not browser.find_chromium_binary():
            self.skipTest("No Chromium/Chrome binary installed in test environment")
        hero = Image.new("RGB", (1400, 900), (24, 110, 220))
        with tempfile.TemporaryDirectory() as tmpdir:
            slides = carousel_builder.render_news_carousel(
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

    def test_pipeline_uses_gemini_direction_once_and_never_leaks_key(self):
        os.environ.update({
            "DRY_RUN": "true",
            "ENABLE_THREADS": "true",
            "ENABLE_INSTAGRAM": "true",
            "IG_POST_FORMAT": "carousel",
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
            patch.object(pipeline, "get_topic_of_the_day", return_value={**self.topic}),
            patch.object(storyboard, "direct_story", return_value=fake_dir) as director,
            self.assertLogs(level="INFO") as logs,
        ):
            rc = cli.main([])
        self.assertEqual(rc, 0)
        director.assert_called_once()
        combined = " ".join(logs.output)
        self.assertIn("mechanical aperture lens", combined)
        self.assertNotIn("super-secret-gemini-key", combined)

        # Verify format_runtime_error redacts GEMINI_API_KEY cleanly too.
        err_resp = self._resp({"error": {"code": 403, "message": "Invalid key super-secret-gemini-key"}}, status=403)
        formatted = reporting.format_runtime_error(requests.HTTPError(response=err_resp))
        self.assertNotIn("super-secret-gemini-key", formatted)
        self.assertIn("[REDACTED]", formatted)

    def test_zero_duplicate_images_across_all_slides_even_with_single_source_photo(self):
        hero = Image.new("RGB", (1200, 800), (20, 40, 120))
        ImageDraw.Draw(hero).rectangle((200, 150, 950, 650), fill=(240, 90, 160))
        pal = palette.resolve_live_palette([{"image": hero}], None, 99)
        board = {
            "provider": "gemini:gemini-2.5-flash",
            "style": "pubity_flash",
            "cover": {"kicker": "RUMOR · IPHONE 18", "headline": "Apple Testing ==Variable Aperture== Camera", "subline": ""},
            "slides": [
                {
                    "layout": "bento_facts",
                    "kicker": "CAMERA SPECS",
                    "headline": "Camera and chip ==upgrades==",
                    "tiles": [{"label": "OPTICS", "value": "Variable aperture lens"}, {"label": "CHIP", "value": "New silicon ISP"}],
                },
                {
                    "layout": "versus_split",
                    "kicker": "REALITY CHECK",
                    "headline": "Camera leap or ==early hype?==",
                    "left_label": "WIN",
                    "left_text": "Optical camera depth.",
                    "right_label": "CATCH",
                    "right_text": "Unconfirmed prototype.",
                },
                {
                    "layout": "big_stat",
                    "kicker": "OPTICAL SPEED",
                    "stat": "2.4x",
                    "stat_label": "FASTER SENSOR",
                    "body": "Faster low-light capture.",
                },
            ],
            "closer": {"eyebrow": "BE HONEST", "question": "Upgrading next year?", "subtext": "Unconfirmed rumor"},
        }
        docs = carousel_html.build_carousel_html_docs(
            self.topic,
            board,
            pal,
            [{"image": hero}],
            max_slides=5,
            allow_remote_fonts=False,
            allow_ai_images=False,
        )
        self.assertEqual(len(docs), 5)

        seen_uris: list[str] = []
        for idx, doc in enumerate(docs):
            uris = set(re.findall(r"data:image/jpeg;base64,[A-Za-z0-9+/=]+", doc))
            if idx == 0:
                self.assertEqual(len(uris), 1)
            for u in uris:
                self.assertNotIn(u, seen_uris, f"Slide {idx + 1} reused an image from an earlier slide!")
                seen_uris.append(u)

        motifs = re.findall(r'data-svg-motif="([^"]+)"', "\n".join(docs[1:]))
        self.assertEqual(len(motifs), len(set(motifs)), f"Duplicate SVG fallback motifs found: {motifs}")

    def test_crop_aware_dedup_and_ai_companion_fill_across_gemini_and_flux(self):
        hero = Image.new("RGB", (1600, 900), (18, 28, 68))
        d = ImageDraw.Draw(hero)
        d.ellipse((420, 180, 1180, 740), fill=(235, 70, 130))
        d.rectangle((620, 320, 980, 580), fill=(250, 210, 60))
        hero_crop_4x3 = hero.crop((200, 0, 1400, 900))
        self.assertTrue(
            imaging.are_visuals_duplicate(
                imaging.visual_signature(hero),
                imaging.visual_signature(hero_crop_4x3),
            )
        )

        # Build two distinct synthetic AI images (one returned by Gemini Image, one by Flux).
        ai_img_1 = Image.new("RGB", (800, 600), (12, 90, 70))
        ImageDraw.Draw(ai_img_1).polygon([(50, 550), (400, 60), (750, 550)], fill=(40, 240, 180))
        buf1 = io.BytesIO()
        ai_img_1.save(buf1, format="PNG")
        b64_1 = base64.b64encode(buf1.getvalue()).decode("ascii")

        ai_img_2 = Image.new("RGB", (900, 700), (75, 20, 15))
        ImageDraw.Draw(ai_img_2).rectangle((80, 80, 420, 620), fill=(255, 140, 30))
        buf2 = io.BytesIO()
        ai_img_2.save(buf2, format="JPEG")

        os.environ["GEMINI_API_KEY"] = "secret-gem-img-key"
        board = storyboard.build_local_storyboard(self.topic, source_images_count=1)
        board["slides"] = board["slides"][:1]  # Total 3 slides: Cover + 1 Inner + Closer

        gem_ok = self._resp({"candidates": [{"content": {"parts": [{"inlineData": {"mimeType": "image/png", "data": b64_1}}]}}]})
        gem_429 = self._resp({"error": {"code": 429}}, status=429)
        flux_resp = requests.Response()
        flux_resp.status_code = 200
        flux_resp._content = buf2.getvalue()
        flux_resp.headers["Content-Type"] = "image/jpeg"

        with (
            patch.object(ai_images.requests, "post", side_effect=[gem_ok, gem_429, gem_429]) as post_mock,
            patch.object(ai_images.requests, "get", return_value=flux_resp),
            patch.object(ai_images.time, "sleep"),
        ):
            slots = ai_images.populate_unique_slide_images(
                self.topic,
                board,
                [{"image": hero}, {"image": hero_crop_4x3}],  # Crop must be rejected!
                max_slides=3,
                allow_ai_images=True,
            )

        self.assertEqual(len(slots), 3)
        self.assertTrue(all(s is not None for s in slots))
        self.assertEqual(slots[0]["origin"], "source")
        self.assertTrue(slots[1]["origin"].startswith("gemini:"))
        self.assertEqual(slots[2]["origin"], "flux")
        for call in post_mock.call_args_list:
            self.assertNotIn("secret-gem-img-key", call.args[0])
            self.assertEqual(call.kwargs["headers"]["x-goog-api-key"], "secret-gem-img-key")

    def test_article_image_stem_dedup_and_title_only_trending_tag_guard(self):
        parser = parsing.ArticleEvidence()
        parser.meta_images = [
            ("og:image", "https://www.techspot.com/images/hero-1200x675.jpg"),
            ("twitter:image", "https://www.techspot.com/images/hero-1200x630.jpg"),
        ]
        parser.schema_images = ["https://www.techspot.com/images/16x9/hero.webp"]
        parser.article_images = [
            "https://www.techspot.com/images/hero.jpg",
            "https://www.techspot.com/images/watch-pairing.jpg",
            "https://www.techspot.com/images/gps-run-map.jpg",
        ]
        ordered = parsing.collect_article_images(parser, "https://www.techspot.com/news/123/")
        self.assertEqual(
            ordered[:3],
            [
                "https://www.techspot.com/images/hero-1200x675.jpg",
                "https://www.techspot.com/images/watch-pairing.jpg",
                "https://www.techspot.com/images/gps-run-map.jpg",
            ],
        )

        watch_topic = {
            "source": "TechSpot",
            "text": "Someone finally made Samsung's Galaxy Watch 7 work with an iPhone",
            "paragraphs": ["The developer used Claude to inspect Bluetooth logs during pairing."],
        }
        chosen_tag, matched = trends.resolve_trending_topic_tag(watch_topic, ["Claude"])
        self.assertEqual(chosen_tag, "Galaxy Watch 7")
        self.assertIn("Claude", matched)


if __name__ == "__main__":
    unittest.main()
