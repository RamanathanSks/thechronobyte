"""Offline unit tests for the 0-100 social-trend & people-interest ranking engine."""
from __future__ import annotations

import os
import unittest
from datetime import datetime, timedelta, timezone
from unittest.mock import patch

import requests

from poster.news import catalog, ranking, selection


class _MockJsonResp:
    def __init__(self, payload):
        self._payload = payload
        self.status_code = 200

    def raise_for_status(self):
        return None

    def json(self):
        return self._payload


class TrendInterestRankingTests(unittest.TestCase):
    def setUp(self):
        self._net_guard = patch.object(
            requests.sessions.Session,
            "request",
            side_effect=AssertionError("Live network access is forbidden in tests"),
        )
        self._net_guard.start()

    def tearDown(self):
        self._net_guard.stop()

    def test_trending_high_consensus_story_beats_newer_low_interest_blog_post(self):
        now = datetime(2026, 12, 26, 12, 0, tzinfo=timezone.utc)
        signals = {
            "google_trends": ["GTA 6", "Blackwell Ultra"],
            "reddit_terms": {"gta 6": 0.95, "rockstar": 0.8},
            "hn_terms": {"blackwell": 0.7},
            "cross_feed_counts": {"gta 6": 5, "rockstar": 4},
        }
        trending_6h_ago = {
            "source": "IGN",
            "text": "GTA 6 Official Trailer 3 Reveals Release Date and Vice City Gameplay",
            "summary": "Rockstar Games dropped the third official trailer for GTA 6.",
            "paragraphs": ["Rockstar confirmed the GTA 6 release window and showed new gameplay."],
            "published": now - timedelta(hours=6),
            "topic_tag": "Video Games",
        }
        quiet_5m_ago = {
            "source": "Cisco",
            "text": "Cisco Announces Minor Enterprise Router Firmware Maintenance Patch",
            "summary": "Routine firmware maintenance update for enterprise customers.",
            "paragraphs": ["Enterprise customers can download the minor patch today."],
            "published": now - timedelta(minutes=5),
            "topic_tag": "Networking",
        }
        recent_history = {"recent_sources": ["openai"], "recent_categories": ["ai", "ai"]}

        s_trend = ranking.score_story_candidate(trending_6h_ago, signals=signals, now=now, recent_history=recent_history)
        s_quiet = ranking.score_story_candidate(quiet_5m_ago, signals=signals, now=now, recent_history=recent_history)

        self.assertGreater(s_trend["score"], s_quiet["score"] + 35.0)
        self.assertGreaterEqual(s_trend["trend_pts"], 20.0)
        self.assertEqual(s_trend["consensus_pts"], 25.0)
        self.assertGreater(s_trend["variety_pts"], 0.0)

    def test_category_and_publisher_rotation_penalizes_back_to_back_repeats(self):
        now = datetime(2026, 12, 26, 12, 0, tzinfo=timezone.utc)
        empty_signals = {"google_trends": [], "reddit_terms": {}, "hn_terms": {}, "cross_feed_counts": {}}
        recent_history = {
            "recent_sources": ["openai", "anthropic", "google ai"],
            "recent_categories": ["ai", "ai", "ai"],
        }
        repeat_ai = {
            "source": "OpenAI",
            "text": "OpenAI Updates ChatGPT Sidebar Layout",
            "published": now - timedelta(hours=1),
            "topic_tag": "OpenAI",
        }
        fresh_space = {
            "source": "ISRO",
            "text": "ISRO Launches Gaganyaan Orbital Test Mission",
            "published": now - timedelta(hours=2),
            "topic_tag": "Space Programs",
        }

        s_repeat = ranking.score_story_candidate(repeat_ai, signals=empty_signals, now=now, recent_history=recent_history)
        s_fresh = ranking.score_story_candidate(fresh_space, signals=empty_signals, now=now, recent_history=recent_history)

        self.assertLess(s_repeat["variety_pts"], 0.0)
        self.assertGreater(s_fresh["variety_pts"], 0.0)
        self.assertGreater(s_fresh["score"], s_repeat["score"])

    def test_breakout_github_repo_outscores_evergreen_top100_backlog(self):
        now = datetime(2026, 12, 26, 12, 0, tzinfo=timezone.utc)
        empty_signals = {"google_trends": [], "reddit_terms": {}, "hn_terms": {}, "cross_feed_counts": {}}
        breakout = {
            "source": "GitHub Top 100",
            "text": "New Open-Source Repo acme/flash-agent Surges Past 12K Stars",
            "published": now,
            "topic_tag": "Open Source",
            "github_repo": {"is_breakout": True, "stars_per_day": 420.0},
        }
        backlog = {
            "source": "GitHub Top 100",
            "text": "Inside classic/legacy-lib: 85K Stars on GitHub",
            "published": now,
            "topic_tag": "Open Source",
            "github_repo": {"is_breakout": False, "stars_per_day": 12.0},
        }
        s_breakout = ranking.score_story_candidate(breakout, signals=empty_signals, now=now)
        s_backlog = ranking.score_story_candidate(backlog, signals=empty_signals, now=now)
        self.assertGreater(s_breakout["score"], s_backlog["score"] + 10.0)
        self.assertLessEqual(s_backlog["freshness_pts"], 8.0)

    def test_reddit_and_hn_trend_parsers_extract_weighted_terms_offline(self):
        reddit_payload = {
            "data": {
                "children": [
                    {
                        "data": {
                            "title": "DeepSeek R2 open-source weights drop on Hugging Face",
                            "ups": 3200,
                            "num_comments": 450,
                            "stickied": False,
                        }
                    }
                ]
            }
        }
        hn_item = {"title": "Show HN: Mistral releases new local coding model", "score": 480, "descendants": 220}

        def fake_get(url, **kwargs):
            if "reddit.com" in url:
                return _MockJsonResp(reddit_payload)
            if "topstories.json" in url:
                return _MockJsonResp([101])
            return _MockJsonResp(hn_item)

        with patch.object(ranking.requests, "get", side_effect=fake_get):
            r_terms = ranking.fetch_reddit_trend_terms(subreddits=("LocalLLaMA",))
            h_terms = ranking.fetch_hn_trend_terms(limit=1)

        self.assertIn("deepseek", r_terms)
        self.assertGreaterEqual(r_terms["deepseek"], 0.9)
        self.assertIn("mistral", h_terms)
        self.assertGreaterEqual(h_terms["mistral"], 0.9)

    def test_selection_with_trend_ranking_enabled_picks_trending_story_and_attaches_ranking(self):
        now = datetime(2026, 12, 26, 12, 0, tzinfo=timezone.utc)
        rss_a = f"""<?xml version="1.0" encoding="UTF-8"?>
        <rss version="2.0"><channel>
          <item>
            <title>Cisco Posts Minor Router Maintenance Note</title>
            <link>https://blogs.cisco.com/security/minor-router-note</link>
            <pubDate>{(now - timedelta(minutes=10)).strftime('%a, %d %b %Y %H:%M:%S +0000')}</pubDate>
          </item>
        </channel></rss>""".encode("utf-8")
        rss_b = f"""<?xml version="1.0" encoding="UTF-8"?>
        <rss version="2.0"><channel>
          <item>
            <title>NVIDIA Unveils Blackwell Ultra GPU With Record Benchmark</title>
            <link>https://blogs.nvidia.com/blog/blackwell-ultra-launch/</link>
            <pubDate>{(now - timedelta(hours=5)).strftime('%a, %d %b %Y %H:%M:%S +0000')}</pubDate>
          </item>
        </channel></rss>""".encode("utf-8")

        test_feeds = [
            ("Cisco", "https://blogs.cisco.com/feed", "blogs.cisco.com"),
            ("NVIDIA", "https://blogs.nvidia.com/feed/", "blogs.nvidia.com"),
        ]

        def fake_fetch(url, host, contact):
            if "cisco" in url:
                return rss_a, url, "application/xml"
            return rss_b, url, "application/xml"

        def fake_verify(candidate, contact, now_dt, hours, document=None):
            return {
                "paragraphs": [f"Verified full article details for {candidate['text']}."],
                "verification": {"checked_at": now_dt.isoformat(), "sha256": "abc123", "publication_date_basis": "article"},
            }

        fake_signals = {
            "google_trends": ["Blackwell Ultra"],
            "reddit_terms": {"nvidia": 0.95, "blackwell ultra": 1.0},
            "hn_terms": {"blackwell": 0.85},
            "cross_feed_counts": {},
        }

        with (
            patch.object(catalog, "NEWS_FEEDS", test_feeds),
            patch.dict(
                os.environ,
                {
                    "ENABLE_TREND_RANKING": "true",
                    "ENABLE_SOCIAL_TRENDS": "true",
                    "ENABLE_GOOGLE_TRENDS": "true",
                    "ENABLE_GITHUB_TOP_REPOS": "false",
                    "ENABLE_HF_TOP_MODELS": "false",
                    "ENABLE_SPECIAL_SOURCES": "false",
                },
            ),
            patch.object(selection, "fetch_source", side_effect=fake_fetch),
            patch.object(selection, "verify_article", side_effect=fake_verify),
            patch.object(selection, "fetch_social_trend_signals", return_value=fake_signals),
            patch.object(selection, "fetch_recent_thread_texts", return_value=[]),
        ):
            winner = selection.get_topic_of_the_day(now=now)

        self.assertIsNotNone(winner)
        self.assertEqual(winner["source"], "NVIDIA")
        self.assertIn("ranking", winner)
        self.assertGreater(winner["ranking"]["score"], 45.0)


if __name__ == "__main__":
    unittest.main()
