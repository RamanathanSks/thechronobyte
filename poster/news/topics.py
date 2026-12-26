"""Story classification: eligibility patterns, Threads topic tags and category keys.
"""
from __future__ import annotations

import re

from poster.news.catalog import SOURCE_CATEGORIES
from poster.news.verify import PRICE_PATTERN, RUMOR_PATTERN, UPCOMING_PATTERN

TOPIC_PATTERN = re.compile(
    r"\b(ai|artificial intelligence|machine learning|ml|cpus?|gpus?|processors?|"
    r"semiconductors?|chips?|llms?|generative|neural|chatgpt|gpt-\d\w*|gemini|"
    r"deepmind|cuda|blackwell|rubin|geforce|rtx\s*\d+|radeon|ryzen|epyc|xeon|intel|snapdragon|qualcomm|mediatek|"
    r"ram|memory|ddr[3456]|gddr\d|ssd|oled|gaming|games?|xbox|playstation|ps[456]|nintendo|switch|steam|valve|gta|"
    r"smartphones?|iphone|ipad|macbook|ios|android|galaxy|pixel|oneplus|xiaomi|nothing phone|apple|meta|microsoft|sony|"
    r"spacecraft|satellites?|rockets?|starship|spacex|missions?|robotics|quantum|technology|"
    r"cloud|cybersecurity|security|software|data centers?|broadband|wi-fi|wifi|5g|6g|"
    r"internet|streaming|devices?|wearables?|smartwatch|vr|ar|headset|alexa|aws|kindle|payments|fintech|developers?|"
    r"claude|anthropic|figma|notion|copilot|agents?|productivity|automation|apis?|"
    r"upcoming|next[- ]gen|rumou?rs?|leaks?|leaked|unconfirmed|prototype|flagship)\b", re.I,
)


FINANCIAL_PATTERN = re.compile(r"\b(earnings|financial results|dividends?|stockholders?|shareholders?)\b", re.I)


HARDWARE_TOPIC_PATTERN = re.compile(
    r"\b(cpus?|gpus?|processors?|semiconductors?|chips?|ram|memory|ddr[3456]|gddr\d|cuda|blackwell|rubin|geforce|radeon|ryzen|epyc|xeon)\b",
    re.I,
)


ML_TOPIC_PATTERN = re.compile(r"\b(machine learning|neural|llms?)\b", re.I)


def pick_topic_tag(topic: dict) -> str:
    """Select a clean Threads topic_tag (1-50 chars, no '.' or '&')."""
    combined = f"{topic['text']} {topic.get('summary', '')}"
    if PRICE_PATTERN.search(topic["text"]) and HARDWARE_TOPIC_PATTERN.search(combined):
        tag = "Component Prices"
    elif topic["source"] in {"NASA", "ISRO", "Spaceflight News"} or re.search(
        r"\b(spacecraft|rocket|satellite|artemis|starship|isro|spacex)\b", combined, re.I
    ):
        tag = "Space Programs"
    elif topic["source"] in {"Variety", "The Hollywood Reporter", "Deadline", "Collider", "Netflix Tudum"}:
        tag = "Film and Streaming"
    elif topic["source"] in {"Pragmatic Engineer", "Stack Overflow Blog", "Levels.fyi"}:
        tag = "Tech Careers"
    elif re.search(r"\b(smartphones?|iphone|galaxy|pixel\s+\d|mobile phones?|android\s+\d+|ios\s+\d+)\b", combined, re.I):
        tag = "Mobile Phones"
    elif topic["source"] in {
        "Xbox", "PlayStation", "Nintendo", "Steam News", "Steam Charts",
        "IGN", "Eurogamer", "PC Gamer", "Polygon", "VGC", "Gematsu", "GamesRadar+",
    } or re.search(
        r"\b(video games?|gaming|gameplay|ps5|ps6|nintendo switch|gta\s*(?:vi|6))\b", combined, re.I
    ):
        tag = "Video Games"
    elif topic["source"] == "Anthropic" or re.search(r"\bclaude\b", combined, re.I):
        tag = "Claude"
    elif re.search(r"\b(gemini|deepmind)\b", combined, re.I):
        tag = "Google Gemini"
    elif re.search(r"\b(openai|chatgpt|gpt-\d\w*)\b", combined, re.I) or topic["source"] == "OpenAI":
        tag = "OpenAI"
    elif HARDWARE_TOPIC_PATTERN.search(combined) or re.search(
        r"\b(laptops?|desktops?|thunderbolt|monitors?|keyboards?|motherboards?|pc\s+builds?|dock(?:ing)?)\b",
        combined,
        re.I,
    ):
        tag = "AI Hardware" if re.search(r"\b(ai|machine learning)\b", combined, re.I) else "Computer Hardware"
    elif ML_TOPIC_PATTERN.search(combined):
        tag = "Machine Learning"
    elif re.search(r"\b(ai|artificial intelligence)\b", combined, re.I):
        tag = "Artificial Intelligence"
    elif topic.get("is_rumor") or RUMOR_PATTERN.search(topic["text"]):
        tag = "Tech Rumors"
    elif UPCOMING_PATTERN.search(combined):
        tag = "Upcoming Tech"
    else:
        tag = SOURCE_CATEGORIES.get(topic["source"], "New Technology")
    return re.sub(r"\s+", " ", re.sub(r"[.&]+", "", tag)).strip()[:50]


def story_category_key(topic: dict) -> str:
    if topic.get("is_rumor"):
        return "rumor"
    combined = f"{topic.get('source', '')} {topic.get('topic_tag', '')} {topic.get('text', '')}".lower()
    if any(k in combined for k in ("game", "gaming", "xbox", "playstation", "ps5", "ps6", "nintendo", "steam", "ign", "eurogamer", "pc gamer", "polygon", "vgc", "gematsu", "gamesradar")):
        return "gaming"
    if any(k in combined for k in ("iphone", "galaxy", "pixel", "android", "ios", "mobile", "phone", "smartphone")):
        return "mobile"
    if any(k in combined for k in ("nasa", "isro", "space", "rocket", "starship", "artemis", "spacex")):
        return "space"
    if any(k in combined for k in ("ai", "openai", "chatgpt", "gemini", "claude", "llm", "neural", "arxiv", "hugging face")):
        return "ai"
    return "default"
