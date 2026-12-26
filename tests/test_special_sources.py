"""Offline unit tests for the 6 structured API sources and expanded 76-feed publisher catalog."""

from __future__ import annotations

import os
import unittest
from datetime import datetime, timezone
from unittest.mock import MagicMock, patch

from poster import cli
from poster.content import reel_styles
from poster.news import catalog, http, selection, special_sources, topics


class SpecialSourcesAndExpandedCatalogTests(unittest.TestCase):
    def setUp(self):
        self._env_backup = dict(os.environ)
        self._net_guard = patch(
            "requests.sessions.Session.request",
            side_effect=AssertionError("Unexpected live network call in offline special-source tests"),
        )
        self._net_guard.start()
        self.now = datetime(2026, 12, 26, 3, 15, tzinfo=timezone.utc)

    def tearDown(self):
        self._net_guard.stop()
        os.environ.clear()
        os.environ.update(self._env_backup)

    @staticmethod
    def _mock_response(*, payload: object = None, content: bytes = b"", status: int = 200) -> MagicMock:
        resp = MagicMock()
        resp.status_code = status
        resp.content = content
        resp.json.return_value = payload
        resp.raise_for_status.return_value = None
        return resp

    def test_expanded_catalog_urls_hosts_categories_and_emojis_are_valid(self):
        self.assertGreaterEqual(len(catalog.NEWS_FEEDS), 76)
        names = [src for src, _, _ in catalog.NEWS_FEEDS]
        self.assertEqual(len(names), len(set(names)), "Duplicate source name in NEWS_FEEDS")

        for src, url, host in catalog.NEWS_FEEDS:
            self.assertTrue(http.approved_url(url, host), f"Feed URL failed approved_url: {src} -> {url} ({host})")
            self.assertIn(src, catalog.SOURCE_EMOJIS, f"Missing emoji for {src}")

        for expected_new in (
            "Ars Technica", "MIT Technology Review", "Wired", "Hugging Face Blog",
            "Mistral AI", "Cohere", "Netflix TechBlog", "Discord Engineering", "Uber Engineering",
            "Intel", "Qualcomm", "ARM", "VideoCardz", "ServeTheHome",
            "Nintendo", "Steam News", "VGC", "Gematsu", "GamesRadar+",
            "Variety", "The Hollywood Reporter", "Deadline", "Collider", "Netflix Tudum",
            "Pragmatic Engineer", "Stack Overflow Blog", "Levels.fyi",
            "ISRO", "Inc42", "Entrackr",
        ):
            self.assertIn(expected_new, set(names))

        # Film & Career topic tags classify cleanly.
        self.assertEqual(topics.pick_topic_tag({"source": "Variety", "text": "Dune 3 trailer drops", "summary": ""}), "Film and Streaming")
        self.assertEqual(topics.pick_topic_tag({"source": "Pragmatic Engineer", "text": "Engineering hiring report", "summary": ""}), "Tech Careers")
        self.assertEqual(topics.pick_topic_tag({"source": "ISRO", "text": "Gaganyaan test mission", "summary": ""}), "Space Programs")

    def test_arxiv_steam_product_hunt_hn_cisa_and_spaceflight_sources(self):
        # 1) arXiv AI Papers
        arxiv_xml = b"""<?xml version="1.0" encoding="UTF-8"?>
        <feed xmlns="http://www.w3.org/2005/Atom">
          <entry>
            <id>http://arxiv.org/abs/2612.12345v1</id>
            <published>2026-12-25T14:00:00Z</published>
            <title>Sparse World Models for Real-Time Robotics Control</title>
            <summary>We introduce a sparse world-model architecture that cuts inference latency by 4.2x on edge GPUs. Our method achieves state-of-the-art manipulation success across 12 real-world robotics benchmarks with 30% less training compute.</summary>
            <author><name>A. Researcher</name></author>
            <author><name>B. Scientist</name></author>
            <category term="cs.RO" />
            <category term="cs.AI" />
          </entry>
        </feed>"""
        with patch.object(special_sources.requests, "get", return_value=self._mock_response(content=arxiv_xml)):
            arxiv_story = special_sources.fetch_arxiv_paper_story([], now=self.now)
        self.assertIsNotNone(arxiv_story)
        self.assertEqual(arxiv_story["source"], special_sources.ARXIV_SOURCE_NAME)
        self.assertIn("2612.12345v1", arxiv_story["source_url"])
        self.assertEqual(len(arxiv_story["verification"]["sha256"]), 64)

        # 2) Steam Live Charts
        charts_json = {"response": {"ranks": [{"rank": 1, "appid": 730, "last_week_rank": 3, "peak_in_game": 1420000}]}}
        app_json = {
            "730": {
                "success": True,
                "data": {
                    "name": "Counter-Strike 2",
                    "short_description": "The next era of competitive tactical FPS gaming on Source 2.",
                    "developers": ["Valve"],
                    "genres": [{"description": "Action"}],
                    "is_free": True,
                    "release_date": {"date": "27 Sep, 2023"},
                    "header_image": "https://shared.akamai.steamstatic.com/store_item_assets/steam/apps/730/header.jpg",
                },
            }
        }
        with patch.object(
            special_sources.requests,
            "get",
            side_effect=[self._mock_response(payload=charts_json), self._mock_response(payload=app_json)],
        ):
            steam_story = special_sources.fetch_steam_charts_story([], now=self.now)
        self.assertIsNotNone(steam_story)
        self.assertEqual(steam_story["source"], special_sources.STEAM_SOURCE_NAME)
        self.assertIn("1.4M", steam_story["text"])
        self.assertEqual(steam_story["topic_tag"], "Video Games")

        # 3) Product Hunt
        ph_xml = b"""<?xml version="1.0" encoding="UTF-8"?>
        <feed xmlns="http://www.w3.org/2005/Atom">
          <entry>
            <title>WarpCode AI</title>
            <link href="https://www.producthunt.com/posts/warpcode-ai" />
            <published>2026-12-25T16:00:00Z</published>
            <content>Local-first terminal coding agent that refactors repositories offline. Discussion | Link</content>
          </entry>
        </feed>"""
        with patch.object(special_sources.requests, "get", return_value=self._mock_response(content=ph_xml)):
            ph_story = special_sources.fetch_product_hunt_story([], now=self.now)
        self.assertIsNotNone(ph_story)
        self.assertEqual(ph_story["source"], special_sources.PRODUCT_HUNT_SOURCE_NAME)
        self.assertIn("WarpCode AI", ph_story["text"])

        # 4) Hacker News
        hn_item = {
            "id": 420001,
            "type": "story",
            "title": "Show HN: Zero-dependency SQLite vector engine in pure C",
            "score": 412,
            "descendants": 128,
            "by": "builder",
            "time": int(self.now.timestamp()) - 3600,
            "url": "https://github.com/builder/sqlite-vec-c",
        }
        with patch.object(
            special_sources.requests,
            "get",
            side_effect=[
                self._mock_response(payload=[420001]),
                self._mock_response(payload=[420001]),
                self._mock_response(payload=hn_item),
            ],
        ):
            hn_story = special_sources.fetch_hacker_news_story([], now=self.now)
        self.assertIsNotNone(hn_story)
        self.assertEqual(hn_story["source"], special_sources.HN_SOURCE_NAME)
        self.assertIn("412 points", hn_story["paragraphs"][0])

        # 5) CISA Security KEV -> automatically maps to sensitive_serious delivery style!
        kev_json = {
            "vulnerabilities": [
                {
                    "cveID": "CVE-2026-99999",
                    "vendorProject": "Google",
                    "product": "Chrome",
                    "vulnerabilityName": "Google Chrome V8 Type Confusion Vulnerability",
                    "dateAdded": "2026-12-25",
                    "shortDescription": "Actively exploited zero-day allowing remote code execution in V8.",
                    "requiredAction": "Update Chrome immediately.",
                    "dueDate": "2027-01-15",
                    "knownRansomwareCampaignUse": "Known",
                }
            ]
        }
        with patch.object(special_sources.requests, "get", return_value=self._mock_response(payload=kev_json)):
            cisa_story = special_sources.fetch_cisa_kev_story([], now=self.now)
        self.assertIsNotNone(cisa_story)
        self.assertEqual(cisa_story["source"], special_sources.CISA_SOURCE_NAME)
        self.assertIn("CVE-2026-99999", cisa_story["text"])
        self.assertEqual(reel_styles.classify_delivery_style(cisa_story), "sensitive_serious")

        # 6) Spaceflight News API v4
        sf_json = {
            "results": [
                {
                    "title": "ISRO completes Gaganyaan uncrewed orbital test readiness review",
                    "url": "https://spacenews.com/isro-gaganyaan-readiness/",
                    "image_url": "https://spacenews.com/wp-content/uploads/2026/12/gaganyaan.jpg",
                    "news_site": "SpaceNews",
                    "summary": "India's space agency confirmed final cryogenic stage checks ahead of its uncrewed orbital demonstration flight.",
                    "published_at": "2026-12-25T20:00:00Z",
                }
            ]
        }
        with patch.object(special_sources.requests, "get", return_value=self._mock_response(payload=sf_json)):
            sf_story = special_sources.fetch_spaceflight_news_story([], now=self.now)
        self.assertIsNotNone(sf_story)
        self.assertEqual(sf_story["source"], special_sources.SPACEFLIGHT_SOURCE_NAME)
        self.assertEqual(sf_story["topic_tag"], "Space Programs")
        self.assertIn("https://spacenews.com/wp-content/uploads/2026/12/gaganyaan.jpg", sf_story["image_urls"])

    def test_dedicated_cli_and_selection_modes_for_special_sources(self):
        for flag in ("arxiv", "steam-charts", "product-hunt", "hacker-news", "cisa-security", "spaceflight"):
            parsed = cli.build_parser().parse_args(["--source", flag])
            self.assertEqual(parsed.source, flag)

        os.environ["NEWS_SOURCE_MODE"] = "arxiv"
        fake_story = {
            "source": special_sources.ARXIV_SOURCE_NAME,
            "allowed_host": "arxiv.org",
            "text": "New arXiv AI paper: Test",
            "summary": "Summary",
            "paragraphs": ["Para 1"],
            "content_blocks": [],
            "image_urls": [],
            "source_url": "https://arxiv.org/abs/2612.12345v1",
            "published": self.now,
            "is_rumor": False,
            "topic_tag": "AI Research",
            "verification": {"checked_at": self.now.isoformat(), "sha256": "c" * 64, "publication_date_basis": "arXiv"},
        }
        with (
            patch.object(selection, "fetch_recent_thread_texts", return_value=[]),
            patch.object(selection, "fetch_single_special_source", return_value=fake_story) as sp_mock,
        ):
            chosen = selection.get_topic_of_the_day(now=self.now)
        self.assertIsNotNone(chosen)
        self.assertEqual(chosen["source"], special_sources.ARXIV_SOURCE_NAME)
        sp_mock.assert_called_once()


if __name__ == "__main__":
    unittest.main()
