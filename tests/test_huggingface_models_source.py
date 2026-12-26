"""Offline unit tests for the Hugging Face Top 100 & Trending Models architecture-level news source."""

from __future__ import annotations

import os
import unittest
from datetime import datetime, timezone
from unittest.mock import MagicMock, patch

from poster import cli
from poster.content import reel_script
from poster.news import huggingface_models, selection


def _sample_hf_model(
    model_id: str = "deepseek-ai/DeepSeek-R1",
    *,
    likes: int = 12400,
    downloads: int = 4_850_000,
    trending_score: float = 0.0,
    pipeline_tag: str = "text-generation",
    library_name: str = "transformers",
    gated: bool | str = False,
    total_params: int = 671_000_000_000,
    tags: list[str] | None = None,
) -> dict:
    return {
        "id": model_id,
        "likes": likes,
        "downloads": downloads,
        "trendingScore": trending_score,
        "pipeline_tag": pipeline_tag,
        "library_name": library_name,
        "gated": gated,
        "private": False,
        "disabled": False,
        "createdAt": "2025-01-20T09:00:00Z",
        "lastModified": "2026-12-25T10:00:00Z",
        "tags": tags if tags is not None else ["transformers", "safetensors", "license:mit", "text-generation", "moe"],
        "safetensors": {"total": total_params, "parameters": {"BF16": total_params}},
        "siblings": [
            {"rfilename": "config.json"},
            {"rfilename": "tokenizer.json"},
            {"rfilename": "model.safetensors.index.json"},
            {"rfilename": "README.md"},
        ],
    }


class HuggingFaceTopModelsSourceTests(unittest.TestCase):
    def setUp(self):
        self._env_backup = dict(os.environ)
        self._net_guard = patch(
            "requests.sessions.Session.request",
            side_effect=AssertionError("Unexpected live network call in offline Hugging Face source tests"),
        )
        self._net_guard.start()
        self.now = datetime(2026, 12, 26, 3, 0, tzinfo=timezone.utc)

    def tearDown(self):
        self._net_guard.stop()
        os.environ.clear()
        os.environ.update(self._env_backup)

    @staticmethod
    def _mock_response(payload: object, *, text: str | None = None, status: int = 200) -> MagicMock:
        resp = MagicMock()
        resp.status_code = status
        resp.json.return_value = payload
        if text is not None:
            resp.text = text
            resp.content = text.encode("utf-8")
        resp.raise_for_status.return_value = None
        return resp

    def test_select_next_hf_model_prioritizes_trending_breakout_then_top_100_open_models(self):
        gated_top = _sample_hf_model("meta-llama/Llama-3.1-8B-Instruct", likes=18000, gated="auto")
        deepseek = _sample_hf_model("deepseek-ai/DeepSeek-R1", likes=12400)
        qwen = _sample_hf_model("Qwen/Qwen2.5-Coder-32B-Instruct", likes=9800)
        breakout = _sample_hf_model(
            "mistralai/Mistral-Small-4-24B",
            likes=3200,
            downloads=920_000,
            trending_score=245.0,
        )

        # 1) Newly trending breakout model is picked first!
        picked = huggingface_models.select_next_hf_model([gated_top, deepseek, qwen], [breakout], [])
        self.assertIsNotNone(picked)
        model, rank, is_trending = picked
        self.assertEqual(model["id"], "mistralai/Mistral-Small-4-24B")
        self.assertIsNone(rank)
        self.assertTrue(is_trending)

        # 2) Once breakout is covered, walk through Top 100 open (non-gated) models first.
        recent = ["Trending Hugging Face model mistralai/Mistral-Small-4-24B (3.2K likes)"]
        picked2 = huggingface_models.select_next_hf_model([gated_top, deepseek, qwen], [breakout], recent)
        self.assertIsNotNone(picked2)
        model2, rank2, is_trending2 = picked2
        self.assertEqual(model2["id"], "deepseek-ai/DeepSeek-R1")
        self.assertEqual(rank2, 2)
        self.assertFalse(is_trending2)

        # 3) Once DeepSeek-R1 is covered, advance to Qwen2.5-Coder-32B-Instruct (#3).
        recent.append("Inside #2 Hugging Face model DeepSeek-R1 (12.4K likes) — open weights")
        picked3 = huggingface_models.select_next_hf_model([gated_top, deepseek, qwen], [breakout], recent)
        self.assertIsNotNone(picked3)
        self.assertEqual(picked3[0]["id"], "Qwen/Qwen2.5-Coder-32B-Instruct")
        self.assertEqual(picked3[1], 3)

    def test_analyze_hf_model_story_extracts_config_architecture_moe_gqa_readme_and_why_it_blew_up(self):
        model = _sample_hf_model(
            "deepseek-ai/DeepSeek-R1",
            likes=12400,
            downloads=4_850_000,
            trending_score=310.0,
            total_params=671_000_000_000,
        )
        config_json = {
            "architectures": ["DeepseekV3ForCausalLM"],
            "model_type": "deepseek_v3",
            "num_hidden_layers": 61,
            "hidden_size": 7168,
            "num_attention_heads": 128,
            "num_key_value_heads": 16,
            "max_position_embeddings": 131072,
            "num_local_experts": 256,
            "num_experts_per_tok": 8,
            "torch_dtype": "bfloat16",
        }
        readme_md = (
            "---\nlicense: mit\npipeline_tag: text-generation\n---\n\n"
            "![Badge](https://img.shields.io/badge/license-MIT-blue)\n\n"
            "DeepSeek-R1 is a first-generation open reasoning model trained with large-scale reinforcement learning.\n\n"
            "![Benchmarks](https://huggingface.co/deepseek-ai/DeepSeek-R1/resolve/main/figures/benchmark.png)\n\n"
            "It matches frontier proprietary reasoning models across math, code, and logic benchmarks under an MIT license."
        )

        def fake_get(url, **_kwargs):
            if url.endswith("/raw/main/config.json"):
                return self._mock_response(config_json)
            if url.endswith("/raw/main/README.md"):
                return self._mock_response({}, text=readme_md)
            raise AssertionError(f"Unexpected URL: {url}")

        with patch.object(huggingface_models.requests, "get", side_effect=fake_get):
            story = huggingface_models.analyze_hf_model_story(model, rank=4, is_trending=True, now=self.now)

        self.assertEqual(story["source"], huggingface_models.HF_SOURCE_NAME)
        self.assertEqual(story["source_url"], "https://huggingface.co/deepseek-ai/DeepSeek-R1")
        self.assertIn("DeepSeek-R1", story["text"])
        self.assertIn("DeepseekV3ForCausalLM", story["text"])
        self.assertEqual(len(story["verification"]["sha256"]), 64)

        hf = story["hf_model"]
        self.assertEqual(hf["params_display"], "671.0B")
        self.assertEqual(hf["architecture"], "DeepseekV3ForCausalLM")
        self.assertEqual(hf["layers"], 61)
        self.assertEqual(hf["hidden_size"], 7168)
        self.assertEqual(hf["context_length"], 131072)
        self.assertEqual(hf["moe_experts"], 256)
        self.assertEqual(hf["license"], "MIT")

        joined = " ".join(story["paragraphs"])
        self.assertIn("Why deepseek-ai/DeepSeek-R1 blew up", joined)
        self.assertIn("61 transformer layers", joined)
        self.assertIn("Mixture-of-Experts (8/256 active experts)", joined)
        self.assertIn("128K tokens context window", joined)
        self.assertIn("https://cdn-thumbnails.huggingface.co/social-thumbnails/models/deepseek-ai/DeepSeek-R1.png", story["image_urls"])
        self.assertIn("https://huggingface.co/deepseek-ai/DeepSeek-R1/resolve/main/figures/benchmark.png", story["image_urls"])
        self.assertFalse(any("shields.io" in u for u in story["image_urls"]))

        # Story integrates cleanly into the 10-style Reel director & prompt builder.
        script = reel_script.build_local_reel_script(story)
        self.assertGreaterEqual(len(script["beats"]), 6)
        self.assertLessEqual(len(script["beats"]), 9)
        _, usr_prompt = reel_script._build_reel_prompts(story, script)
        self.assertIn("HUGGINGFACE_MODEL_ARCHITECTURE_INSPECTION", usr_prompt)
        self.assertIn("DeepseekV3ForCausalLM", usr_prompt)

    def test_selection_dedicated_huggingface_top_models_mode_and_cli_flag(self):
        os.environ["NEWS_SOURCE_MODE"] = "huggingface_top_models"
        fake_story = {
            "source": huggingface_models.HF_SOURCE_NAME,
            "allowed_host": "huggingface.co",
            "text": "Inside #1 Hugging Face model DeepSeek-R1 (12.4K likes): how it works under the hood",
            "summary": "Open reasoning model.",
            "paragraphs": ["deepseek-ai/DeepSeek-R1 is an open text generation model."],
            "content_blocks": [],
            "image_urls": ["https://cdn-thumbnails.huggingface.co/social-thumbnails/models/deepseek-ai/DeepSeek-R1.png"],
            "source_url": "https://huggingface.co/deepseek-ai/DeepSeek-R1",
            "published": self.now,
            "is_rumor": False,
            "topic_tag": "Hugging Face AI",
            "verification": {"checked_at": self.now.isoformat(), "sha256": "b" * 64, "publication_date_basis": "HF Hub API"},
        }
        with (
            patch.object(selection, "fetch_recent_thread_texts", return_value=[]),
            patch.object(selection, "fetch_hf_top_model_story", return_value=fake_story) as hf_mock,
        ):
            chosen = selection.get_topic_of_the_day(now=self.now)
        self.assertIsNotNone(chosen)
        self.assertEqual(chosen["source"], huggingface_models.HF_SOURCE_NAME)
        self.assertTrue(chosen.get("discussion_prompt"))
        hf_mock.assert_called_once()

        parsed = cli.build_parser().parse_args(["--source", "huggingface-top-models"])
        self.assertEqual(parsed.source, "huggingface-top-models")


if __name__ == "__main__":
    unittest.main()
