"""Instagram captions and hashtags for carousels and Reels.
"""
from __future__ import annotations

import logging
import os
import re
import time

import requests

from poster.ai.llm import GROQ_MODEL, call_groq, resolve_groq_model
from poster.config import MAX_IG_CAPTION_LENGTH, parse_bool_env
from poster.content.context import extract_crisp_points, story_source_material
from poster.content.discussion import pick_discussion_question
from poster.content.storyboard import prepare_ai_direction
from poster.content.threads import URL_PATTERN
from poster.news.catalog import SOURCE_EMOJIS
from poster.news.topics import pick_topic_tag
from poster.news.trends import extract_story_entities
from poster.news.verify import UPCOMING_PATTERN
from poster.utils.seeds import rotation_seed
from poster.utils.text import clean_text, post_weight, shorten

LOGGER = logging.getLogger(__name__)

IG_BODY_TARGET_LENGTH = 1900  # Rich multi-paragraph mobile caption before CTA + hashtags.


IG_HOOK_TEMPLATES = (
    "{emoji} Wait until you see what {source} just revealed ({date_label}) — swipe ↓",
    "🔥 Everyone missed this detail in {source}'s update ({date_label}) — swipe ↓",
    "⚡ This {topic_tag} update from {source} changes the math ({date_label}) — swipe ↓",
)


IG_RUMOR_HOOK_TEMPLATES = (
    "👀 RUMOR ALERT (Unconfirmed) · via {source} ({date_label}) — swipe ↓",
    "⚠️ UNCONFIRMED LEAK / RUMOR · via {source} ({date_label}) — swipe ↓",
)


IG_THREAD_CTAS = (
    "✈️ Send to a friend · 🔖 Save for later · Full story via link in bio · @thechronobyte",
    "✈️ Share with someone who needs this · Source link in bio · @thechronobyte",
    "🔖 Save this breakdown · Read more via link in bio · @thechronobyte",
)


IG_SOURCE_HASHTAGS = {
    "OpenAI": ("#OpenAI", "#ChatGPT"),
    "NVIDIA": ("#NVIDIA", "#CUDA"),
    "Google AI": ("#GoogleAI", "#GeminiAI"),
    "AMD": ("#AMD", "#AMDRadeon"),
    "Microsoft Research": ("#MicrosoftResearch", "#AzureAI"),
    "Apple": ("#Apple", "#AppleNews"),
    "Samsung": ("#Samsung", "#SamsungGalaxy"),
    "PlayStation": ("#PlayStation", "#PS5"),
    "Xbox": ("#Xbox", "#XboxGaming"),
    "Meta": ("#Meta", "#Instagram"),
    "Anthropic": ("#Anthropic", "#ClaudeAI"),
    "NASA": ("#NASA", "#SpaceExploration"),
    "IGN": ("#GamingNews", "#IGN"),
    "Eurogamer": ("#GamingNews", "#VideoGames"),
    "PC Gamer": ("#PCGaming", "#GamingNews"),
    "Polygon": ("#GamingNews", "#VideoGames"),
    "9to5Mac": ("#AppleNews", "#iPhone"),
    "9to5Google": ("#AndroidNews", "#GooglePixel"),
    "Android Authority": ("#Android", "#MobileNews"),
    "Android Police": ("#Android", "#MobileTech"),
    "MacRumors": ("#AppleRumors", "#TechRumors"),
    "The Verge": ("#TechNews", "#Gadgets"),
    "TechCrunch": ("#TechNews", "#Startups"),
    "Tom's Hardware": ("#PCHardware", "#HardwareNews"),
    "XDA Developers": ("#Android", "#MobileTech"),
    "Engadget": ("#TechNews", "#Gadgets"),
    "Gizmodo": ("#TechNews", "#FutureTech"),
    "TechSpot": ("#PCGaming", "#TechNews"),
    "NotebookCheck": ("#UpcomingTech", "#TechLeaks"),
}


IG_TOPIC_HASHTAGS = {
    "OpenAI": ("#GenerativeAI", "#LLM"),
    "Google Gemini": ("#DeepMind", "#MultimodalAI"),
    "AI Hardware": ("#AIHardware", "#GPUs", "#Semiconductors"),
    "Machine Learning": ("#MachineLearning", "#DeepLearning"),
    "Artificial Intelligence": ("#ArtificialIntelligence", "#TechInnovation"),
    "Video Games": ("#Gaming", "#GamingNews", "#VideoGames"),
    "Mobile Phones": ("#Smartphones", "#MobileNews", "#MobileTech"),
    "Upcoming Tech": ("#UpcomingTech", "#FutureTech", "#TechLaunch"),
    "Tech Rumors": ("#TechRumors", "#TechLeaks", "#RumorAlert"),
    "Component Prices": ("#HardwarePrices", "#PCComponents"),
    "Computer Hardware": ("#Hardware", "#PCComponents", "#PCBuild"),
    "Tech Industry": ("#Technology", "#TechIndustry"),
    "Space Programs": ("#Space", "#SpaceTechnology"),
    "New Technology": ("#Technology", "#Innovation"),
    "Claude": ("#Claude", "#Anthropic", "#AI"),
    "Design Tools": ("#DesignTools", "#ProductDesign"),
    "Productivity": ("#Productivity", "#Software"),
    "Cloud Computing": ("#CloudComputing", "#Cloud"),
    "Developer Tools": ("#DeveloperTools", "#Software"),
    "Cybersecurity": ("#Cybersecurity", "#Security"),
    "Financial Technology": ("#FinTech", "#Technology"),
    "Connectivity": ("#Networking", "#Connectivity"),
}


IG_BASE_HASHTAGS = ("#TechNews", "#TheChronoByte")


def _to_hashtag(term: str) -> str | None:
    """Convert a trending topic or entity name into a clean CamelCase Instagram hashtag."""
    parts = re.findall(r"[A-Za-z0-9]+", term)
    if not parts:
        return None
    formatted = []
    for p in parts:
        has_internal_upper = any(c.isupper() for c in p[1:])
        if p.isupper() or has_internal_upper or any(c.isdigit() for c in p):
            formatted.append(p)
        else:
            formatted.append(p.capitalize())
    joined = "".join(formatted)
    if len(joined) < 2 or len(joined) > 28 or joined.isdigit():
        return None
    return f"#{joined}"


def _pick_instagram_hashtags(topic: dict, max_tags: int = 6) -> str:
    """Build tight, 2026-SEO-aligned trending + entity + niche Instagram hashtags ending with #TheChronoByte."""
    brand_tag = "#TheChronoByte"
    base_topic = pick_topic_tag(topic)
    topic_tag = topic.get("topic_tag") or base_topic

    dynamic_tags: list[str] = []
    for trend in topic.get("matched_trends") or []:
        ht = _to_hashtag(trend)
        if ht:
            dynamic_tags.append(ht)
    for entity in extract_story_entities(topic, max_entities=3):
        ht = _to_hashtag(entity)
        if ht:
            dynamic_tags.append(ht)
    if topic.get("is_rumor"):
        dynamic_tags.extend(["#TechRumors", "#RumorAlert"])
    if UPCOMING_PATTERN.search(topic.get("text", "")):
        dynamic_tags.append("#UpcomingTech")

    candidates = (
        tuple(dynamic_tags[:4])
        + IG_SOURCE_HASHTAGS.get(topic["source"], ())
        + IG_TOPIC_HASHTAGS.get(topic_tag, ())
        + IG_TOPIC_HASHTAGS.get(base_topic, ())
        + IG_BASE_HASHTAGS
    )
    unique: list[str] = []
    seen = {brand_tag.lower()}
    for tag in candidates:
        lowered = tag.lower()
        if lowered not in seen:
            seen.add(lowered)
            unique.append(tag)
        if len(unique) == max(0, max_tags - 1):
            break
    unique.append(brand_tag)
    return " ".join(unique[:max_tags])


def _instagram_footer(topic: dict) -> str:
    """Build the Threads link-in-bio pointer + hashtags footer for Instagram."""
    seed = rotation_seed(topic)
    cta = IG_THREAD_CTAS[seed % len(IG_THREAD_CTAS)]
    hashtags = _pick_instagram_hashtags(topic)
    return f"{cta}\n\n{hashtags}"


def _clean_multiline_caption(text: str) -> str:
    """Normalize paragraph spacing cleanly for Instagram without collapsing line breaks."""
    paragraphs = []
    for raw_para in re.split(r"\n\s*\n", text.strip()):
        cleaned = clean_text(raw_para.replace("**", "")).strip('"“”')
        if cleaned:
            paragraphs.append(cleaned)
    return "\n\n".join(paragraphs)


def _build_instagram_caption_template(topic: dict) -> str:
    """Build a crisp, emoji-accented Instagram caption with trending hashtags and explicit rumor labeling."""
    seed = rotation_seed(topic)
    emoji = SOURCE_EMOJIS.get(topic["source"], "⚡")
    is_rumor = bool(topic.get("is_rumor"))
    topic_tag = topic.get("topic_tag") or pick_topic_tag(topic)
    date_label = topic["published"].strftime("%b %d").replace(" 0", " ")
    hooks = IG_RUMOR_HOOK_TEMPLATES if is_rumor else IG_HOOK_TEMPLATES
    hook = hooks[seed % len(hooks)].format(
        emoji=emoji,
        source=topic["source"],
        date_label=date_label,
        topic_tag=topic_tag,
    )
    question = f"💬 {topic.get('discussion_prompt') or pick_discussion_question(topic)}"
    footer = _instagram_footer(topic)

    body_budget = min(
        IG_BODY_TARGET_LENGTH,
        MAX_IG_CAPTION_LENGTH - post_weight(f"\n\n{footer}"),
    )
    sections = [hook]
    headline = topic["text"].strip()
    if headline:
        sections.append(headline if headline[-1] in ".!?" else f"{headline}.")
    if is_rumor:
        sections.append("⚠️ Note: This is an unconfirmed rumor/leak — wait for official confirmation.")

    points = extract_crisp_points(topic, max_points=7)
    bullets: list[str] = []
    for pt in points:
        trial_bullets = "\n".join(bullets + [f"• {pt}"])
        candidate = "\n\n".join(sections + [trial_bullets, question])
        if post_weight(candidate) <= body_budget:
            bullets.append(f"• {pt}")
        elif not bullets:
            remaining = body_budget - post_weight("\n\n".join(sections + ["• ", question]))
            if remaining >= 80:
                bullets.append(f"• {shorten(pt, remaining)}")
            break
        else:
            break
    if bullets:
        sections.append("\n".join(bullets))

    if post_weight("\n\n".join(sections + [question])) <= body_budget:
        sections.append(question)
    body = shorten("\n\n".join(sections), body_budget)
    return shorten(f"{body}\n\n{footer}", MAX_IG_CAPTION_LENGTH)


def generate_instagram_caption(topic: dict) -> str:
    """Generate an Instagram feed caption via Gemini AI Director, Groq, or clean fallback."""
    fallback = _build_instagram_caption_template(topic)
    if parse_bool_env("STRICT_SOURCE_MODE", "true") == "true":
        first_line = fallback.splitlines()[0] if fallback else ""
        LOGGER.info(
            "[3/6 Copy] Instagram source-text caption ready | hook=%d/125 chars | total=%d/%d.",
            len(first_line),
            len(fallback),
            MAX_IG_CAPTION_LENGTH,
        )
        return fallback

    direction = topic.get("ai_direction") if isinstance(topic.get("ai_direction"), dict) else None
    if direction is None and os.getenv("GEMINI_API_KEY", "").strip():
        direction = prepare_ai_direction(topic, source_images_count=int(topic.get("downloaded_image_count") or 0))
    if isinstance(direction, dict) and direction.get("ig_caption"):
        footer = _instagram_footer(topic)
        body_budget = min(
            IG_BODY_TARGET_LENGTH,
            MAX_IG_CAPTION_LENGTH - post_weight(f"\n\n{footer}"),
        )
        body = shorten(direction["ig_caption"], body_budget)
        caption = shorten(f"{body}\n\n{footer}", MAX_IG_CAPTION_LENGTH)
        first_line = caption.splitlines()[0] if caption else ""
        LOGGER.info(
            "[3/6 Copy] Instagram AI Director (%s) caption ready | hook=%d/125 chars | total=%d/%d.",
            direction.get("provider", "ai"),
            len(first_line),
            len(caption),
            MAX_IG_CAPTION_LENGTH,
        )
        return caption

    api_key = os.getenv("GROQ_API_KEY", "").strip()
    if not api_key:
        first_line = fallback.splitlines()[0] if fallback else ""
        LOGGER.info(
            "[3/6 Copy] Instagram template caption ready | hook=%d/125 chars | total=%d/%d.",
            len(first_line),
            len(fallback),
            MAX_IG_CAPTION_LENGTH,
        )
        return fallback

    started = time.monotonic()
    footer = _instagram_footer(topic)
    body_budget = min(
        IG_BODY_TARGET_LENGTH,
        MAX_IG_CAPTION_LENGTH - post_weight(f"\n\n{footer}"),
    )
    source_material = story_source_material(topic, max_context_chars=3000)
    system_prompt = (
        "Write a high-retention, 2026-SEO-optimized Instagram caption for a viral multi-card tech carousel. "
        "Line 1 MUST be a scroll-stopping curiosity/tension hook under 95 characters containing natural searchable "
        "keywords before the '...more' fold. Follow with 2-3 punchy, human-sounding paragraphs covering concrete "
        "facts, numbers, and why it matters to everyday users, then end with 1 crisp debate question + natural "
        "DM-share nudge ('Send this to a friend who...'). "
        "No URLs, no domain names, no hashtags, no @mentions, no Markdown (**bold** or bullet *). "
        f"Stay under {body_budget} characters total."
    )

    try:
        content = call_groq(api_key, system_prompt, source_material, max_tokens=620)
        body = _clean_multiline_caption(content)
        if (
            not body
            or URL_PATTERN.search(body)
            or "@" in body
            or "#" in body
            or post_weight(body) > body_budget
        ):
            raise ValueError("Groq response did not fit the Instagram caption format.")
        caption = f"{body}\n\n{footer}"
        first_line = caption.splitlines()[0] if caption else ""
        LOGGER.info(
            "[3/6 Copy] Instagram Groq (%s) caption ready | hook=%d/125 chars | total=%d/%d | %.2fs.",
            resolve_groq_model(GROQ_MODEL),
            len(first_line),
            len(caption),
            MAX_IG_CAPTION_LENGTH,
            time.monotonic() - started,
        )
        return caption
    except (requests.RequestException, ValueError, KeyError, IndexError, TypeError) as error:
        LOGGER.warning(
            "Groq unavailable or returned an invalid Instagram caption (%s, %.2fs); using the template.",
            type(error).__name__,
            time.monotonic() - started,
        )
        return fallback


def generate_instagram_reel_caption(topic: dict, reel_script: dict | None = None) -> str:
    """Generate a Reel-native Instagram caption (preferring Reel Director copy when available)."""
    script = reel_script if isinstance(reel_script, dict) else topic.get("reel_script")
    if (
        isinstance(script, dict)
        and script.get("ig_caption")
        and parse_bool_env("STRICT_SOURCE_MODE", "true") != "true"
    ):
        footer = _instagram_footer(topic)
        body_budget = min(
            IG_BODY_TARGET_LENGTH,
            MAX_IG_CAPTION_LENGTH - post_weight(f"\n\n{footer}"),
        )
        body = shorten(str(script["ig_caption"]), body_budget)
        caption = shorten(f"{body}\n\n{footer}", MAX_IG_CAPTION_LENGTH)
        LOGGER.info(
            "[3/6 Copy] Instagram Reel Director (%s) caption ready | total=%d/%d.",
            script.get("provider", "ai"),
            len(caption),
            MAX_IG_CAPTION_LENGTH,
        )
        return caption
    fallback = generate_instagram_caption(topic)
    return re.sub(r"—\s*swipe\s*↓", "— watch till the end ↓", fallback, flags=re.I)
