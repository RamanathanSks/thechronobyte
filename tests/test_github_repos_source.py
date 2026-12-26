"""Offline unit tests for the GitHub Top 100 & Breakout Repositories code-level news source."""

from __future__ import annotations

import base64
import os
import unittest
from datetime import datetime, timezone
from unittest.mock import MagicMock, patch

from poster import cli
from poster.content import reel_script
from poster.news import github_repos, selection


def _b64(text: str) -> str:
    return base64.b64encode(text.encode("utf-8")).decode("ascii")


def _sample_repo(
    full_name: str = "ollama/ollama",
    *,
    stars: int = 128400,
    forks: int = 10500,
    language: str = "Go",
    description: str = "Get up and running with Llama, DeepSeek, and other large language models locally.",
    created_at: str = "2023-06-26T19:39:32Z",
    pushed_at: str = "2026-12-25T10:00:00Z",
    topics: list[str] | None = None,
) -> dict:
    owner, name = full_name.split("/", 1)
    return {
        "full_name": full_name,
        "name": name,
        "owner": {"login": owner},
        "html_url": f"https://github.com/{full_name}",
        "description": description,
        "stargazers_count": stars,
        "forks_count": forks,
        "open_issues_count": 412,
        "language": language,
        "default_branch": "main",
        "license": {"spdx_id": "MIT", "name": "MIT License"},
        "topics": topics if topics is not None else ["llm", "ai", "golang", "local-models"],
        "created_at": created_at,
        "pushed_at": pushed_at,
    }


class GitHubTopReposSourceTests(unittest.TestCase):
    def setUp(self):
        self._env_backup = dict(os.environ)
        self._net_guard = patch(
            "requests.sessions.Session.request",
            side_effect=AssertionError("Unexpected live network call in offline GitHub source tests"),
        )
        self._net_guard.start()
        self.now = datetime(2026, 12, 25, 18, 0, tzinfo=timezone.utc)

    def tearDown(self):
        self._net_guard.stop()
        os.environ.clear()
        os.environ.update(self._env_backup)

    @staticmethod
    def _mock_response(payload: object, status: int = 200) -> MagicMock:
        resp = MagicMock()
        resp.status_code = status
        resp.json.return_value = payload
        resp.raise_for_status.return_value = None
        return resp

    def test_select_next_github_repo_prioritizes_new_breakout_then_top_100_codebases(self):
        awesome = _sample_repo(
            "sindresorhus/awesome",
            stars=340000,
            language="",
            description="Awesome lists about all kinds of interesting topics",
        )
        ollama = _sample_repo("ollama/ollama", stars=128400, language="Go")
        vllm = _sample_repo("vllm-project/vllm", stars=64200, language="Python")
        breakout = _sample_repo(
            "acme/hyper-agent",
            stars=14500,
            language="Rust",
            created_at="2026-11-20T00:00:00Z",
        )

        # 1) When a new breakout repo appears and is uncovered, it wins first!
        picked = github_repos.select_next_github_repo([awesome, ollama, vllm], [breakout], [])
        self.assertIsNotNone(picked)
        repo, rank, is_breakout = picked
        self.assertEqual(repo["full_name"], "acme/hyper-agent")
        self.assertIsNone(rank)
        self.assertTrue(is_breakout)

        # 2) Once the breakout repo is covered, walk through Top 100 codebases (skipping awesome list first).
        recent = ["Breakout GitHub repo acme/hyper-agent hits 14.5K stars — inside its Rust code"]
        picked2 = github_repos.select_next_github_repo([awesome, ollama, vllm], [breakout], recent)
        self.assertIsNotNone(picked2)
        repo2, rank2, is_breakout2 = picked2
        self.assertEqual(repo2["full_name"], "ollama/ollama")
        self.assertEqual(rank2, 2)
        self.assertFalse(is_breakout2)

        # 3) Once ollama is also covered, move to the next unexplained Top 100 repo (vllm).
        recent.append("Inside #2 GitHub repo ollama (128.4K stars) — open-source Go architecture")
        picked3 = github_repos.select_next_github_repo([awesome, ollama, vllm], [breakout], recent)
        self.assertIsNotNone(picked3)
        self.assertEqual(picked3[0]["full_name"], "vllm-project/vllm")
        self.assertEqual(picked3[1], 3)

    def test_analyze_github_repo_story_extracts_code_architecture_symbols_deps_and_why_it_blew_up(self):
        repo = _sample_repo("vllm-project/vllm", stars=68500, forks=11200, language="Python")
        pyproject = '[project]\nname = "vllm"\ndependencies = ["torch>=2.4", "transformers>=4.45", "fastapi"]\n'
        core_py = (
            "class PagedAttentionEngine:\n"
            "    pass\n\n"
            "async def generate_batch(prompts):\n"
            "    return prompts\n\n"
            "class BlockSpaceManager:\n"
            "    pass\n"
        )
        readme = (
            "![Build](https://img.shields.io/badge/build-passing-green)\n\n"
            "vLLM is a fast and easy-to-use library for LLM inference and serving with PagedAttention.\n\n"
            "![Architecture](https://raw.githubusercontent.com/vllm-project/vllm/main/docs/arch.png)\n\n"
            "It delivers up to 24x higher throughput than standard HuggingFace Transformers serving."
        )

        def fake_get(url, **_kwargs):
            if url.endswith("/languages"):
                return self._mock_response({"Python": 82000, "C++": 18000})
            if url.endswith("/releases/latest"):
                return self._mock_response({"tag_name": "v0.8.2"})
            if "/git/trees/" in url:
                return self._mock_response({
                    "tree": [
                        {"path": "src", "type": "tree"},
                        {"path": "core", "type": "tree"},
                        {"path": "Dockerfile", "type": "blob"},
                        {"path": "pyproject.toml", "type": "blob"},
                        {"path": "src/engine.py", "type": "blob"},
                        {"path": "tests/test_engine.py", "type": "blob"},
                    ]
                })
            if url.endswith("/contents/pyproject.toml"):
                return self._mock_response({"encoding": "base64", "content": _b64(pyproject)})
            if url.endswith("/contents/src/engine.py"):
                return self._mock_response({"encoding": "base64", "content": _b64(core_py)})
            if url.endswith("/readme"):
                return self._mock_response({"encoding": "base64", "content": _b64(readme)})
            raise AssertionError(f"Unexpected URL: {url}")

        with patch.object(github_repos.requests, "get", side_effect=fake_get):
            story = github_repos.analyze_github_repo_story(repo, rank=18, is_breakout=False, now=self.now)

        self.assertEqual(story["source"], github_repos.GITHUB_SOURCE_NAME)
        self.assertEqual(story["source_url"], "https://github.com/vllm-project/vllm")
        self.assertIn("#18", story["text"])
        self.assertIn("68.5K", story["text"])
        self.assertEqual(len(story["verification"]["sha256"]), 64)

        gh = story["github_repo"]
        self.assertEqual(gh["rank"], 18)
        self.assertIn("src", gh["architecture_dirs"])
        self.assertIn("core", gh["architecture_dirs"])
        self.assertEqual(gh["entrypoint"], "src/engine.py")
        self.assertIn("PagedAttentionEngine", gh["code_symbols"])
        self.assertIn("generate_batch", gh["code_symbols"])
        self.assertIn("torch", gh["dependencies"])
        self.assertEqual(gh["latest_release"], "v0.8.2")

        joined = " ".join(story["paragraphs"])
        self.assertIn("Why vllm-project/vllm blew up", joined)
        self.assertIn("PagedAttentionEngine", joined)
        self.assertIn("v0.8.2", joined)
        self.assertIn("https://opengraph.githubassets.com/1/vllm-project/vllm", story["image_urls"])
        self.assertIn("https://raw.githubusercontent.com/vllm-project/vllm/main/docs/arch.png", story["image_urls"])
        self.assertFalse(any("shields.io" in u for u in story["image_urls"]))

        # Story works seamlessly with the 10-style Reel director & prompts.
        script = reel_script.build_local_reel_script(story)
        self.assertGreaterEqual(len(script["beats"]), 6)
        self.assertLessEqual(len(script["beats"]), 9)
        _, usr_prompt = reel_script._build_reel_prompts(story, script)
        self.assertIn("GITHUB_REPO_CODE_INSPECTION", usr_prompt)
        self.assertIn("PagedAttentionEngine", usr_prompt)

    def test_selection_dedicated_github_top_repos_mode_and_cli_flag(self):
        os.environ["NEWS_SOURCE_MODE"] = "github_top_repos"
        fake_story = {
            "source": github_repos.GITHUB_SOURCE_NAME,
            "allowed_host": "github.com",
            "text": "Inside #1 GitHub repo ollama (128.4K stars): how the Go codebase works",
            "summary": "Local LLM runner.",
            "paragraphs": ["ollama/ollama is an open-source Go repository."],
            "content_blocks": [],
            "image_urls": ["https://opengraph.githubassets.com/1/ollama/ollama"],
            "source_url": "https://github.com/ollama/ollama",
            "published": self.now,
            "is_rumor": False,
            "topic_tag": "GitHub Open Source",
            "verification": {"checked_at": self.now.isoformat(), "sha256": "a" * 64, "publication_date_basis": "GitHub API"},
        }
        with (
            patch.object(selection, "fetch_recent_thread_texts", return_value=[]),
            patch.object(selection, "fetch_github_top_repo_story", return_value=fake_story) as gh_mock,
        ):
            chosen = selection.get_topic_of_the_day(now=self.now)
        self.assertIsNotNone(chosen)
        self.assertEqual(chosen["source"], github_repos.GITHUB_SOURCE_NAME)
        self.assertTrue(chosen.get("discussion_prompt"))
        gh_mock.assert_called_once()

        parsed = cli.build_parser().parse_args(["--source", "github-top-repos"])
        self.assertEqual(parsed.source, "github-top-repos")


if __name__ == "__main__":
    unittest.main()
