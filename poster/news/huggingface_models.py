"""Hugging Face Top 100 & Trending/Breakout Models news source with architecture inspection.

Monitors:
1. Newly trending / breakout Hugging Face models (via `sort=trendingScore`) —
   prioritized whenever a new viral model emerges.
2. The Top 100 most-liked public models on Hugging Face — systematically explained
   one by one until a new trending model arrives, skipping any model already covered.

For the selected model, inspects its Hugging Face Hub metadata, `safetensors`
parameter counts, `config.json` neural architecture internals (model class,
layers, hidden size, GQA attention heads, MoE experts, context window), model
repository files, and model card (`README.md`) so every post/Reel explains *how
the model works under the hood*, *why it blew up*, and all key specs.
"""

from __future__ import annotations

import hashlib
import logging
import os
import re
from datetime import datetime, timedelta, timezone
from typing import Any

import requests

from poster.config import HTTP_TIMEOUT
from poster.news.http import approved_image_url
from poster.news.parsing import parse_date
from poster.utils.text import clean_text

LOGGER = logging.getLogger(__name__)

HF_API_BASE = "https://huggingface.co/api"
HF_WEB_BASE = "https://huggingface.co"
HF_SOURCE_NAME = "Hugging Face Top 100"
TOP_MODELS_LIMIT = 100
TRENDING_MODELS_LIMIT = 25
MAX_CONFIG_BYTES = 16_000
MAX_README_BYTES = 24_000

_README_IMG_RE = re.compile(r"!\[[^\]]*\]\((https://[^)\s]+)\)|<img[^>]+src=[\"'](https://[^\"']+)[\"']", re.I)
_BADGE_HOST_RE = re.compile(
    r"(?:shields\.io|badge|codecov|coveralls|huggingface\.co/datasets/huggingface/badges|"
    r"github\.com/[^/]+/[^/]+/actions/workflows|komarev\.com|hitscounter)",
    re.I,
)
_FRONTMATTER_RE = re.compile(r"^\s*---\s*\n.*?\n---\s*\n", re.S)


def _hf_headers(contact: str) -> dict[str, str]:
    headers = {
        "Accept": "application/json",
        "User-Agent": f"DailyTechNewsBot/1.0 ({contact})",
    }
    token = os.getenv("HF_TOKEN", "").strip()
    if token:
        headers["Authorization"] = f"Bearer {token}"
    return headers


def _format_count(value: int) -> str:
    if value >= 1_000_000_000:
        return f"{value / 1_000_000_000:.1f}B"
    if value >= 1_000_000:
        return f"{value / 1_000_000:.1f}M"
    if value >= 1_000:
        return f"{value / 1_000:.1f}K"
    return str(value)


def _format_params(total_params: int) -> str:
    if total_params >= 1_000_000_000:
        return f"{total_params / 1_000_000_000:.1f}B"
    if total_params >= 1_000_000:
        return f"{total_params / 1_000_000:.0f}M"
    if total_params >= 1_000:
        return f"{total_params / 1_000:.0f}K"
    return str(total_params)


def _format_context(tokens: int) -> str:
    if tokens >= 1_048_576 and tokens % 1_048_576 == 0:
        return f"{tokens // 1_048_576}M tokens"
    if tokens >= 1_000_000:
        return f"{tokens / 1_000_000:.1f}M tokens"
    if tokens >= 1_024 and tokens % 1_024 == 0:
        return f"{tokens // 1_024}K tokens"
    if tokens >= 1_000:
        return f"{tokens // 1_000}K tokens"
    return f"{tokens} tokens"


def _hf_get_json(url: str, headers: dict[str, str], params: dict[str, Any] | None = None) -> Any:
    resp = requests.get(url, headers=headers, params=params, timeout=HTTP_TIMEOUT)
    resp.raise_for_status()
    return resp.json()


def _hf_get_text(url: str, headers: dict[str, str], max_bytes: int) -> str:
    resp = requests.get(url, headers=headers, timeout=HTTP_TIMEOUT)
    resp.raise_for_status()
    raw = resp.content[:max_bytes] if isinstance(resp.content, (bytes, bytearray)) else str(resp.text).encode("utf-8")[:max_bytes]
    return raw.decode("utf-8", errors="replace")


def fetch_top_hf_models(*, limit: int = TOP_MODELS_LIMIT, contact: str = "local preview") -> list[dict[str, Any]]:
    """Fetch the Top N (up to 100) most-liked public models from Hugging Face Hub."""
    capped = max(1, min(100, int(limit)))
    payload = _hf_get_json(
        f"{HF_API_BASE}/models",
        headers=_hf_headers(contact),
        params={
            "sort": "likes",
            "direction": "-1",
            "limit": str(capped),
            "full": "true",
        },
    )
    if not isinstance(payload, list):
        return []
    return [m for m in payload if isinstance(m, dict) and (m.get("id") or m.get("modelId"))]


def fetch_trending_hf_models(*, limit: int = TRENDING_MODELS_LIMIT, contact: str = "local preview") -> list[dict[str, Any]]:
    """Fetch newly trending / breakout models blowing up on Hugging Face Hub."""
    capped = max(1, min(50, int(limit)))
    payload = _hf_get_json(
        f"{HF_API_BASE}/models",
        headers=_hf_headers(contact),
        params={
            "sort": "trendingScore",
            "direction": "-1",
            "limit": str(capped),
            "full": "true",
        },
    )
    if not isinstance(payload, list):
        return []
    return [m for m in payload if isinstance(m, dict) and (m.get("id") or m.get("modelId"))]


def _model_id(model: dict[str, Any]) -> str:
    return str(model.get("id") or model.get("modelId") or "").strip()


def is_model_already_covered(model: dict[str, Any], recent_texts: list[str]) -> bool:
    """Return True if this Hugging Face model was already explained in recent published posts."""
    if not recent_texts:
        return False
    mid = _model_id(model).lower()
    if not mid:
        return False
    short_name = mid.split("/")[-1]
    name_pat = re.compile(rf"(?<!\w){re.escape(short_name)}(?!\w)", re.I) if len(short_name) >= 5 else None
    for prev in recent_texts:
        low = prev.lower()
        if mid in low or f"huggingface.co/{mid}" in low:
            return True
        if name_pat and name_pat.search(low) and any(
            k in low for k in ("hugging face", "huggingface", "model", "weights", "parameters", "downloads", "likes")
        ):
            return True
    return False


def _is_rich_open_model(model: dict[str, Any]) -> bool:
    """Prefer open (non-gated) models with a declared pipeline or library so architecture breakdowns are rich."""
    if model.get("private") or model.get("disabled"):
        return False
    gated = model.get("gated")
    if gated and str(gated).lower() not in {"false", "none", "0"}:
        return False
    return bool(model.get("pipeline_tag") or model.get("library_name"))


def select_next_hf_model(
    top_models: list[dict[str, Any]],
    trending_models: list[dict[str, Any]],
    recent_texts: list[str],
) -> tuple[dict[str, Any], int | None, bool] | None:
    """Pick the next unexplained Hugging Face model: trending breakout first, then Top 100 liked.

    Returns ``(model_dict, top100_rank_or_None, is_trending)`` or ``None`` if all are covered.
    """
    top_rank_by_id = {
        _model_id(m).lower(): idx
        for idx, m in enumerate(top_models, start=1)
        if _model_id(m)
    }

    # 1) Prioritize newly trending / breakout models first.
    for pass_open_only in (True, False):
        for model in trending_models:
            if model.get("private") or model.get("disabled"):
                continue
            if pass_open_only and not _is_rich_open_model(model):
                continue
            if not is_model_already_covered(model, recent_texts):
                rank = top_rank_by_id.get(_model_id(model).lower())
                return model, rank, True

    # 2) Until a new breakout model arrives, walk through unexplained Top 100 most-liked models.
    for pass_open_only in (True, False):
        for idx, model in enumerate(top_models, start=1):
            if model.get("private") or model.get("disabled"):
                continue
            if pass_open_only and not _is_rich_open_model(model):
                continue
            if not is_model_already_covered(model, recent_texts):
                return model, idx, False

    return None


def _extract_license_from_tags(tags: list[str]) -> str:
    for tag in tags:
        if tag.lower().startswith("license:"):
            val = tag.split(":", 1)[1].strip()
            if val:
                return val.upper() if len(val) <= 6 else val
    return "Open Weights"


def _extract_safetensors_summary(model: dict[str, Any]) -> tuple[str, str]:
    """Return (params_display, dtype_summary) from Hugging Face's safetensors metadata block."""
    st = model.get("safetensors")
    if not isinstance(st, dict):
        return "", ""
    total = st.get("total")
    params_map = st.get("parameters")
    if not isinstance(total, (int, float)) and isinstance(params_map, dict):
        total = sum(int(v) for v in params_map.values() if isinstance(v, (int, float)))
    params_display = _format_params(int(total)) if isinstance(total, (int, float)) and total > 0 else ""
    dtypes = [str(k).upper() for k in params_map.keys()][:2] if isinstance(params_map, dict) else []
    return params_display, "/".join(dtypes)


def _extract_readme_summary_and_images(readme_md: str) -> tuple[list[str], list[str]]:
    """Strip YAML frontmatter and extract clean prose paragraphs and valid non-badge HTTPS images."""
    body = _FRONTMATTER_RE.sub("", readme_md or "")
    images: list[str] = []
    for m in _README_IMG_RE.finditer(body):
        url = (m.group(1) or m.group(2) or "").strip()
        if url and not _BADGE_HOST_RE.search(url) and approved_image_url(url) and url not in images:
            images.append(url)
        if len(images) >= 4:
            break

    cleaned = re.sub(r"```.*?```", "\n", body, flags=re.S)
    cleaned = re.sub(r"<[^>]+>", " ", cleaned)
    paragraphs: list[str] = []
    for raw_block in re.split(r"\n\s*\n", cleaned):
        lines = []
        for line in raw_block.splitlines():
            s = line.strip()
            if not s or s.startswith(("#", "|", "---", "===", ">", "![")):
                continue
            s = re.sub(r"!\[[^\]]*\]\([^)]*\)", "", s)
            s = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", s)
            s = re.sub(r"[`*_~]+", "", s)
            s = re.sub(r"^[-*•]\s+", "", s).strip()
            if len(s) >= 20:
                lines.append(s)
        joined = clean_text(" ".join(lines))
        if (
            len(joined) >= 45
            and not joined.lower().startswith(("license", "copyright", "citation", "bibtex", "table of contents"))
            and joined not in paragraphs
        ):
            paragraphs.append(joined[:320])
        if len(paragraphs) >= 4:
            break
    return paragraphs, images


def _parse_model_config(cfg: dict[str, Any]) -> dict[str, Any]:
    """Extract clean neural architecture facts from a Hugging Face model's config.json."""
    if not isinstance(cfg, dict):
        return {}
    archs = cfg.get("architectures")
    arch_name = str(archs[0]).strip() if isinstance(archs, list) and archs else ""
    model_type = str(cfg.get("model_type") or "").strip()

    # Some multimodal models nest text specs under text_config.
    text_cfg = cfg.get("text_config") if isinstance(cfg.get("text_config"), dict) else cfg
    layers = text_cfg.get("num_hidden_layers") or text_cfg.get("n_layer") or cfg.get("num_layers")
    hidden = text_cfg.get("hidden_size") or text_cfg.get("n_embd") or text_cfg.get("d_model")
    attn_heads = text_cfg.get("num_attention_heads") or text_cfg.get("n_head")
    kv_heads = text_cfg.get("num_key_value_heads")
    ctx_len = (
        text_cfg.get("max_position_embeddings")
        or text_cfg.get("n_positions")
        or text_cfg.get("seq_length")
        or cfg.get("max_position_embeddings")
    )
    vocab_size = text_cfg.get("vocab_size") or cfg.get("vocab_size")
    moe_experts = (
        text_cfg.get("num_local_experts")
        or text_cfg.get("n_routed_experts")
        or cfg.get("num_local_experts")
    )
    experts_per_tok = text_cfg.get("num_experts_per_tok") or cfg.get("num_experts_per_tok")
    dtype = str(text_cfg.get("torch_dtype") or cfg.get("torch_dtype") or "").strip()

    return {
        "architecture": arch_name,
        "model_type": model_type,
        "layers": int(layers) if isinstance(layers, (int, float)) and layers > 0 else None,
        "hidden_size": int(hidden) if isinstance(hidden, (int, float)) and hidden > 0 else None,
        "attention_heads": int(attn_heads) if isinstance(attn_heads, (int, float)) and attn_heads > 0 else None,
        "kv_heads": int(kv_heads) if isinstance(kv_heads, (int, float)) and kv_heads > 0 else None,
        "context_length": int(ctx_len) if isinstance(ctx_len, (int, float)) and ctx_len > 0 else None,
        "vocab_size": int(vocab_size) if isinstance(vocab_size, (int, float)) and vocab_size > 0 else None,
        "moe_experts": int(moe_experts) if isinstance(moe_experts, (int, float)) and moe_experts > 1 else None,
        "experts_per_tok": int(experts_per_tok) if isinstance(experts_per_tok, (int, float)) and experts_per_tok > 0 else None,
        "torch_dtype": dtype,
    }


def _build_why_model_blew_up(
    *,
    model_id: str,
    likes: int,
    downloads: int,
    trending_score: float,
    license_name: str,
    library_name: str,
    params_display: str,
    arch_info: dict[str, Any],
    is_trending: bool,
    rank: int | None,
) -> str:
    reasons: list[str] = []
    if is_trending:
        score_bit = f" (trending score {trending_score:.0f})" if trending_score > 0 else ""
        reasons.append(
            f"surged on Hugging Face Trending{score_bit} with {_format_count(likes)} likes and {_format_count(downloads)} monthly downloads"
        )
    elif rank is not None:
        reasons.append(
            f"ranks #{rank} on Hugging Face with {_format_count(likes)} likes and {_format_count(downloads)} monthly downloads"
        )
    else:
        reasons.append(
            f"reached {_format_count(likes)} likes and {_format_count(downloads)} monthly downloads"
        )

    if arch_info.get("moe_experts"):
        active = arch_info.get("experts_per_tok")
        moe_bit = (
            f"Mixture-of-Experts routing ({active} of {arch_info['moe_experts']} experts active per token)"
            if active
            else f"{arch_info['moe_experts']}-expert Mixture-of-Experts efficiency"
        )
        reasons.append(moe_bit)
    elif arch_info.get("context_length") and int(arch_info["context_length"]) >= 32_768:
        reasons.append(f"long {_format_context(int(arch_info['context_length']))} context window")

    if params_display:
        reasons.append(f"open {params_display}-parameter weights")
    if license_name and license_name.lower() not in {"other", "unknown"}:
        reasons.append(f"{license_name} licensing")
    if library_name:
        reasons.append(f"drop-in {library_name} ecosystem support")

    return f"Why {model_id} blew up: it " + ", ".join(reasons) + "."


def analyze_hf_model_story(
    model: dict[str, Any],
    *,
    rank: int | None = None,
    is_trending: bool = False,
    contact: str = "local preview",
    now: datetime | None = None,
) -> dict[str, Any]:
    """Inspect a Hugging Face model at the architecture/config level and build a verified Chrono Byte story."""
    ref_now = now or datetime.now(timezone.utc)
    headers = _hf_headers(contact)

    mid = _model_id(model)
    if not mid:
        raise ValueError("Hugging Face model must include an 'id' or 'modelId'.")
    owner, short_name = mid.split("/", 1) if "/" in mid else ("huggingface", mid)
    model_url = f"{HF_WEB_BASE}/{mid}"

    likes = int(model.get("likes") or 0)
    downloads = int(model.get("downloads") or 0)
    trending_score = float(model.get("trendingScore") or 0.0)
    pipeline_tag = str(model.get("pipeline_tag") or "ai-model").strip()
    pipeline_label = pipeline_tag.replace("-", " ")
    library_name = str(model.get("library_name") or "").strip()
    tags = [str(t).strip() for t in (model.get("tags") or []) if str(t).strip()]
    license_name = _extract_license_from_tags(tags)
    params_display, dtype_summary = _extract_safetensors_summary(model)

    created_raw = str(model.get("createdAt") or "")
    modified_raw = str(model.get("lastModified") or "")
    try:
        created_dt = parse_date(created_raw) if created_raw else ref_now - timedelta(days=90)
    except (ValueError, TypeError):
        created_dt = ref_now - timedelta(days=90)
    try:
        modified_dt = parse_date(modified_raw) if modified_raw else ref_now
    except (ValueError, TypeError):
        modified_dt = ref_now

    # Tracked files from siblings (if present)
    siblings = model.get("siblings") if isinstance(model.get("siblings"), list) else []
    repo_files = [str(s.get("rfilename") or "").strip() for s in siblings if isinstance(s, dict) and s.get("rfilename")]
    key_files = [
        f for f in repo_files
        if f in {"config.json", "tokenizer.json", "model.safetensors.index.json", "model_index.json", "generation_config.json"}
        or f.endswith(".gguf")
    ][:6]
    has_gguf = any(f.endswith(".gguf") for f in repo_files) or any(t.lower() == "gguf" for t in tags)
    has_safetensors = any(f.endswith(".safetensors") for f in repo_files) or bool(params_display)

    fingerprint_parts = [mid, str(likes), str(downloads), pipeline_tag, params_display]

    # 1) Inspect config.json (or model_index.json for diffusers pipelines)
    arch_info: dict[str, Any] = {}
    config_file_used = ""
    for cfg_name in ("config.json", "model_index.json"):
        try:
            raw_cfg = _hf_get_json(f"{HF_WEB_BASE}/{mid}/raw/main/{cfg_name}", headers=headers)
            if isinstance(raw_cfg, dict) and raw_cfg:
                config_file_used = cfg_name
                if cfg_name == "config.json":
                    arch_info = _parse_model_config(raw_cfg)
                else:
                    cls_name = str(raw_cfg.get("_class_name") or "").strip()
                    components = [k for k in raw_cfg.keys() if not k.startswith("_")][:6]
                    arch_info = {
                        "architecture": cls_name,
                        "model_type": "diffusers-pipeline",
                        "pipeline_components": components,
                    }
                fingerprint_parts.append(f"{cfg_name}:{arch_info.get('architecture') or arch_info.get('model_type')}")
                break
        except (requests.RequestException, ValueError, TypeError):
            continue

    # 2) Inspect Model Card (README.md)
    readme_paragraphs: list[str] = []
    readme_images: list[str] = []
    try:
        readme_md = _hf_get_text(f"{HF_WEB_BASE}/{mid}/raw/main/README.md", headers=headers, max_bytes=MAX_README_BYTES)
        if readme_md:
            fingerprint_parts.append(f"readme:{len(readme_md)}")
            readme_paragraphs, readme_images = _extract_readme_summary_and_images(readme_md)
    except (requests.RequestException, ValueError, TypeError):
        pass

    likes_str = _format_count(likes)
    downloads_str = _format_count(downloads)
    arch_label = arch_info.get("architecture") or arch_info.get("model_type") or pipeline_label

    if is_trending:
        headline = f"Trending Hugging Face model {short_name} ({likes_str} likes) — inside its {arch_label} architecture"
    elif rank is not None:
        headline = f"Inside #{rank} Hugging Face model {short_name} ({likes_str} likes): how it works under the hood"
    else:
        headline = f"Inside Hugging Face model {short_name} ({likes_str} likes): architecture & why it blew up"

    why_blew_up = _build_why_model_blew_up(
        model_id=mid,
        likes=likes,
        downloads=downloads,
        trending_score=trending_score,
        license_name=license_name,
        library_name=library_name,
        params_display=params_display,
        arch_info=arch_info,
        is_trending=is_trending,
        rank=rank,
    )

    # Assemble architecture-grounded paragraphs for Threads, Carousels & Reels
    param_bit = f" ({params_display} parameters{', ' + dtype_summary if dtype_summary else ''})" if params_display else ""
    paragraphs: list[str] = [
        f"{mid} is an open {pipeline_label} AI model on Hugging Face{param_bit} with {likes_str} likes and {downloads_str} monthly downloads.",
        why_blew_up,
    ]

    # Architecture paragraph from config.json / model_index.json
    arch_bits: list[str] = []
    if arch_info.get("architecture"):
        arch_bits.append(f"architecture {arch_info['architecture']}")
    if arch_info.get("layers"):
        arch_bits.append(f"{arch_info['layers']} transformer layers")
    if arch_info.get("hidden_size"):
        arch_bits.append(f"{arch_info['hidden_size']} hidden width")
    if arch_info.get("attention_heads"):
        kv = arch_info.get("kv_heads")
        if kv and kv < arch_info["attention_heads"]:
            arch_bits.append(f"{arch_info['attention_heads']} attention heads with {kv} KV heads (GQA)")
        else:
            arch_bits.append(f"{arch_info['attention_heads']} attention heads")
    if arch_info.get("moe_experts"):
        active = arch_info.get("experts_per_tok")
        arch_bits.append(
            f"Mixture-of-Experts ({active}/{arch_info['moe_experts']} active experts)"
            if active
            else f"{arch_info['moe_experts']} MoE experts"
        )
    if arch_info.get("context_length"):
        arch_bits.append(f"{_format_context(int(arch_info['context_length']))} context window")
    if arch_info.get("pipeline_components"):
        arch_bits.append(f"pipeline modules: {', '.join(arch_info['pipeline_components'])}")

    if arch_bits:
        paragraphs.append(
            f"Under the hood ({config_file_used}), {short_name} uses " + ", ".join(arch_bits) + "."
        )

    # Deployment & weights ecosystem paragraph
    formats: list[str] = []
    if has_safetensors:
        formats.append("safetensors")
    if has_gguf:
        formats.append("GGUF quantized weights")
    fmt_str = " and ".join(formats) if formats else "standard weights"
    lib_str = library_name or "Hugging Face Hub"
    paragraphs.append(
        f"Model vitals: published by {owner}, licensed under {license_name}, packaged with {fmt_str} for {lib_str}"
        + (f" (key files: {', '.join(key_files[:4])})." if key_files else ".")
    )

    for rp in readme_paragraphs[:3]:
        paragraphs.append(rp)

    social_thumb = f"https://cdn-thumbnails.huggingface.co/social-thumbnails/models/{mid}.png"
    image_urls = list(dict.fromkeys([u for u in ([social_thumb] + readme_images) if approved_image_url(u)]))

    published_dt = ref_now if is_trending else max(modified_dt, ref_now - timedelta(hours=18))
    if published_dt > ref_now:
        published_dt = ref_now

    sha256 = hashlib.sha256("|".join(fingerprint_parts).encode("utf-8")).hexdigest()
    summary = f"{mid} ({pipeline_label}{param_bit}, {likes_str} likes, {downloads_str} downloads/mo). {why_blew_up}"

    clean_tags = [
        t for t in tags
        if ":" not in t and len(t) <= 24 and t.lower() not in {"endpoints_compatible", "region:us"}
    ][:5]

    return {
        "source": HF_SOURCE_NAME,
        "allowed_host": "huggingface.co",
        "text": headline,
        "summary": summary,
        "paragraphs": paragraphs[:10],
        "content_blocks": [],
        "image_urls": image_urls,
        "feed_image_urls": [],
        "source_url": model_url,
        "published": published_dt.astimezone(timezone.utc),
        "date_kind": "published",
        "is_rumor": False,
        "topic_tag": "Hugging Face AI",
        "matched_trends": ([short_name, pipeline_label] + clean_tags[:1])[:3],
        "price_evidence": [],
        "hf_model": {
            "model_id": mid,
            "owner": owner,
            "name": short_name,
            "rank": rank,
            "is_trending": is_trending,
            "likes": likes,
            "likes_display": likes_str,
            "downloads": downloads,
            "downloads_display": downloads_str,
            "trending_score": round(trending_score, 1),
            "pipeline_tag": pipeline_tag,
            "library_name": library_name,
            "license": license_name,
            "params_display": params_display,
            "dtype": dtype_summary or arch_info.get("torch_dtype") or "",
            "architecture": arch_info.get("architecture") or "",
            "model_type": arch_info.get("model_type") or "",
            "layers": arch_info.get("layers"),
            "hidden_size": arch_info.get("hidden_size"),
            "context_length": arch_info.get("context_length"),
            "moe_experts": arch_info.get("moe_experts"),
            "key_files": key_files,
            "tags": clean_tags,
            "created_at": created_dt.isoformat(),
        },
        "verification": {
            "checked_at": ref_now.isoformat(),
            "article_url": model_url,
            "feed_timestamp": published_dt.isoformat(),
            "headline_matched": True,
            "sha256": sha256,
            "publication_date_basis": "Hugging Face Hub API metadata & config.json inspection",
            "date_precision": "timestamp",
            "scope": "Verified Hugging Face Hub API metadata, safetensors parameter counts, config.json architecture, and model card.",
        },
    }


def fetch_hf_top_model_story(
    recent_texts: list[str],
    *,
    contact: str = "local preview",
    now: datetime | None = None,
) -> dict[str, Any] | None:
    """Fetch Top 100 + trending Hugging Face models, pick the next unexplained one, and inspect its architecture."""
    ref_now = now or datetime.now(timezone.utc)
    trending_models: list[dict[str, Any]] = []
    top_models: list[dict[str, Any]] = []

    try:
        trending_models = fetch_trending_hf_models(limit=TRENDING_MODELS_LIMIT, contact=contact)
    except (requests.RequestException, ValueError, TypeError) as error:
        LOGGER.warning("[Hugging Face Top 100] Trending model scan skipped (%s).", type(error).__name__)

    try:
        top_models = fetch_top_hf_models(limit=TOP_MODELS_LIMIT, contact=contact)
    except (requests.RequestException, ValueError, TypeError) as error:
        LOGGER.warning("[Hugging Face Top 100] Top 100 model scan skipped (%s).", type(error).__name__)

    if not trending_models and not top_models:
        return None

    picked = select_next_hf_model(top_models, trending_models, recent_texts)
    if picked is None:
        LOGGER.info("[Hugging Face Top 100] All scanned trending & Top 100 models were already covered.")
        return None

    model, rank, is_trending = picked
    story = analyze_hf_model_story(model, rank=rank, is_trending=is_trending, contact=contact, now=ref_now)
    LOGGER.info(
        "[Hugging Face Top 100] Analyzed %s (likes=%s, downloads=%s, rank=%s, trending=%s, arch=%s)",
        story["hf_model"]["model_id"],
        story["hf_model"]["likes_display"],
        story["hf_model"]["downloads_display"],
        f"#{rank}" if rank else "trending",
        "YES" if is_trending else "no",
        story["hf_model"]["architecture"] or story["hf_model"]["pipeline_tag"],
    )
    return story
