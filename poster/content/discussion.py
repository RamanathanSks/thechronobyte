"""Topic-tailored discussion questions that close Threads posts and carousels.
"""
from __future__ import annotations

from poster.news.topics import pick_topic_tag
from poster.utils.seeds import rotation_seed

DISCUSSION_PROMPTS = {
    "OpenAI": (
        "Would you rely on this in your daily workflow, or wait for wider rollout? 👇",
        "Genuine game-changer or just incremental hype? Drop your take 👇",
        "Where do you see this helping most — personal use or teams? 👇",
    ),
    "Google Gemini": (
        "How does this stack up against ChatGPT and Claude right now? 👇",
        "Would this change how you search, code, or research every day? 👇",
        "What's the first thing you'd test this on? 👇",
    ),
    "Claude": (
        "Team Claude, ChatGPT, or Gemini right now — does this change your pick? 👇",
        "Would you switch your daily workflow over to this? 👇",
        "Big step forward or still missing something key? Tell me below 👇",
    ),
    "AI Hardware": (
        "What matters more right now: raw compute speed or efficiency per watt? 👇",
        "How much does hardware like this unlock for local & edge AI? 👇",
        "Massive silicon move — which workloads win biggest here? 👇",
    ),
    "Machine Learning": (
        "How fast do you see ideas like this hitting everyday apps? 👇",
        "Which real-world problem needs breakthroughs like this most? 👇",
        "Real leap forward or lab demo for now? Drop your take 👇",
    ),
    "Artificial Intelligence": (
        "Hot take time — genuine breakthrough or overhyped? 👇",
        "Would you adopt this on Day 1 or wait to see how it holds up? 👇",
        "Where does this hit hardest in 2026–2027? 👇",
    ),
    "Video Games": (
        "Day-1 play, wait for reviews, or easy skip? Drop your pick 👇",
        "W update or L move for players? Be honest 👇",
        "Does this actually get you hyped to boot up your console/PC? 👇",
        "What's the ONE feature you're still waiting for here? 👇",
    ),
    "Mobile Phones": (
        "Upgrade-worthy or keeping your current phone another year? 👇",
        "Does this beat your current daily driver, or nah? 👇",
        "Spec bump or genuinely useful everyday upgrade — what do you think? 👇",
        "Team iOS or Team Android — how does this look from your side? 👇",
    ),
    "Upcoming Tech": (
        "Hyped for this release or waiting for real-world benchmarks first? 👇",
        "If this ships as teased, is it an instant cop or a wait-and-see? 👇",
        "What price point would actually make this worth buying? 👇",
    ),
    "Tech Rumors": (
        "Buying this rumor or calling cap until it's official? 👇",
        "If this leak turns out true, huge W or underwhelming? 👇",
        "Scale of 1–10: how believable is this rumor to you? 👇",
    ),
    "Computer Hardware": (
        "Worth upgrading your rig for, or holding onto your current setup? 👇",
        "Raw performance or lower thermals/price — what wins your vote? 👇",
        "Is this the upgrade PC builders were actually waiting for? 👇",
    ),
    "Component Prices": (
        "Fair pricing for the specs, or totally out of touch? 👇",
        "Buying at launch price or waiting for street discounts? 👇",
    ),
    "Space Programs": (
        "What's the space milestone you're most excited to watch live next? 👇",
        "Wild milestone — how close are we to seeing this go routine? 👇",
    ),
    "Tech Industry": (
        "Smart move or misstep — where do you land on this? 👇",
        "Would you actually use this, or does it feel unnecessary? 👇",
        "Big W or hard pass? Drop your take below 👇",
    ),
    "New Technology": (
        "Cool future tech you'd actually use, or gimmick? 👇",
        "How many years before this becomes mainstream? 👇",
    ),
    "Design Tools": (
        "Designers — does this speed up your workflow or add clutter? 👇",
        "Switching over or sticking with your current stack? 👇",
    ),
    "Productivity": (
        "Would this actually save you hours every week, or just another app? 👇",
        "Clean upgrade or feature bloat? Tell me below 👇",
    ),
    "Cloud Computing": (
        "Devs & infra folks — big win for your stack or overkill? 👇",
        "Does this move the needle for your cloud deployments? 👇",
    ),
    "Developer Tools": (
        "Devs — trying this today or sticking to what already works? 👇",
        "Genuine DX upgrade or hype? Drop your take 👇",
    ),
    "Cybersecurity": (
        "Are we finally closing these gaps, or just playing catch-up? 👇",
        "Does this change how you lock down your own devices/accounts? 👇",
    ),
    "Financial Technology": (
        "Would you trust this with your everyday payments? 👇",
        "Big convenience upgrade or privacy concern? 👇",
    ),
    "Connectivity": (
        "Would you actually notice this speed jump day to day? 👇",
        "Ready to upgrade your home/mobile setup for this? 👇",
    ),
}


def pick_discussion_question(topic: dict) -> str:
    """Select the deterministic interactive reader prompt shared across Threads, IG captions, and closing cards."""
    seed = rotation_seed(topic)
    if topic.get("is_rumor"):
        prompts = DISCUSSION_PROMPTS["Tech Rumors"]
        return prompts[seed % len(prompts)]
    base_tag = pick_topic_tag(topic)
    topic_tag = topic.get("topic_tag") or base_tag
    prompts = DISCUSSION_PROMPTS.get(topic_tag) or DISCUSSION_PROMPTS.get(base_tag) or DISCUSSION_PROMPTS["Artificial Intelligence"]
    return prompts[seed % len(prompts)]
