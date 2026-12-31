"""Ten dynamic Reel delivery & interactive styles mapped from news signals.

Each delivery style governs *how* the story is told (voice tone, hooks,
transitions, section labels, mid-reel interactive prompts, and closer
mechanics) — completely decoupled from the video's visual template, which is
procedurally composed uniquely per news story in ``poster.render.reel.composer``.
"""

from __future__ import annotations

import os
import re
from typing import Any

from poster.news.topics import story_category_key

DELIVERY_STYLES: tuple[str, ...] = (
    "breaking_hot_buzz",
    "sensitive_serious",
    "casual_friend",
    "funny_playful",
    "rumor_detective",
    "versus_debate",
    "hype_drop",
    "deep_lab_nerdy",
    "future_moonshot",
    "builder_hacker",
)

INTERACTIVE_MODES: tuple[str, ...] = (
    "vote",
    "pause_specs",
    "rate_meter",
    "real_or_fake",
    "predict_poll",
    "this_or_that",
)

# --- Signal detectors for news-to-style mapping (ordered by editorial priority) ---

_SENSITIVE_RE = re.compile(
    r"\b(?:ftc|doj|lawsuit|sued|suing|settlement|antitrust|ban|banned|court|judge|trial|"
    r"layoffs?|laid\s+off|job\s+cuts?|breach|hacked|ransomware|vulnerability|zero[- ]day|"
    r"scam|fraud|outage|privacy\s+violation|coppa|class\s+action|recall|recalled|safety|"
    r"fatal|crash|killed|regulator|regulatory|congress|senate|fined|penalty|probe|"
    r"investigation|whistleblower|child(?:ren)?'?s?\s+privacy)\b",
    re.I,
)

_FUNNY_RE = re.compile(
    r"\b(?:absurd|bizarre|hilarious|weird|weirdest|ridiculous|meme|troll|trolling|"
    r"roast|embarrassing|awkward|oops|goofy|unhinged|backfires?|backfired|catastrophic\s+fail|"
    r"april\s+fools?|cursed|chaos|chaotic|wildest|parody|satire|hallucinat(?:es?|ed|ing)|"
    r"glue\s+on\s+pizza|overpriced\s+cloth|smart\s+toaster|weird\s+gadget|funny|comedy|"
    r"blunder|flop|disaster|cringe)\b",
    re.I,
)

_VERSUS_RE = re.compile(
    r"\b(?:vs\.?|versus|takes\s+on|rivals?|rivaling|beats?|beating|dethrones?|"
    r"replaces?|replacing|switches?\s+from|ditch(?:es|ing)|competes?\s+with|"
    r"better\s+than|cheaper\s+than|faster\s+than|head[- ]to[- ]head|showdown|war\s+with)\b",
    re.I,
)

_FUTURE_RE = re.compile(
    r"\b(?:nasa|mars|moon|lunar|artemis|starship|spacex|orbit|orbital|rocket|telescope|"
    r"quantum|fusion|humanoid|robot(?:ics?)?|brain[- ]computer|neuralink|bci|agi|"
    r"autonomous|self[- ]driving|flying\s+car|exoplanet|deep\s+space|satellite)\b",
    re.I,
)

_BUILDER_RE = re.compile(
    r"\b(?:github|open[- ]source|linux|kernel|docker|kubernetes|rust|python|typescript|"
    r"api|sdk|cli|compiler|framework|self[- ]host(?:ed|ing)?|local\s+llm|weights|"
    r"hugging\s+face|git|vscode|ide|developer|developers|devs|coding\s+agent|mcp|"
    r"terminal|command[- ]line|apache\s+2|mit\s+license|repo|repository)\b",
    re.I,
)

_DEEP_LAB_RE = re.compile(
    r"\b(?:benchmark|benchmarks|cpu|gpu|npu|tpu|rtx|ryzen|radeon|xeon|snapdragon|"
    r"silicon|nm\b|2nm|3nm|ghz|mhz|khz|tops|teraflops|vram|gddr|ddr5|pcie|ssd|"
    r"architecture|transistor|cooling|overclock|watt|efficiency|latency|throughput|"
    r"chipset|wafer|foundry|tsmc|intel|amd|nvidia)\b",
    re.I,
)

_HYPE_DROP_RE = re.compile(
    r"\b(?:trailer|teaser|premiere|unveils?|unveiled|announces?\s+new|flagship|"
    r"iphone|galaxy\s+s|pixel\s+\d|ps5|ps6|playstation|xbox|nintendo|switch\s+2|"
    r"gta|halo|warcraft|elden|zelda|esports|console|headset|earbuds|keynote|"
    r"hands[- ]on|first\s+look|launch(?:es|ed|ing)?|drops?|reveal(?:s|ed)?)\b",
    re.I,
)

_HOT_BUZZ_RE = re.compile(
    r"\b(?:breaking|just\s+dropped|viral|record[- ]breaking|shatters?|massive|"
    r"shocking|surprise|unexpected|overnight|skyrockets?|billion|trillion|"
    r"everyone\s+is\s+talking|changes?\s+everything|blockbuster|historic|mega)\b",
    re.I,
)


DELIVERY_PROFILES: dict[str, dict[str, Any]] = {
    "breaking_hot_buzz": {
        "label": "Hot Buzz Flash",
        "tone": "Urgent, punchy, high-energy breaking-desk creator delivering hot trending news fast and clean.",
        "ai_voice_rules": (
            "Open mid-action in the first 2 seconds with a curiosity-gap breaking hook that stops scrolling immediately. "
            "Tease the twist or standout stat early (open loop) so viewers watch to the end, keep sentences punchy and "
            "grounded in verified facts — zero press-release fluff, high forwardability."
        ),
        "audio_moods": ("cyber_pulse", "arcade_drive"),
        "voice_vibes": ("energetic_male", "crisp_female"),
        "hook_badge": "WAIT FOR THE CATCH",
        "share_trigger": "SEND TO YOUR GROUP CHAT ✈️",
        "hook_templates": (
            "Wait — {subj} just quietly made a massive move, and almost nobody caught the real catch yet.",
            "Stop scrolling — {subj} just set every timeline on fire, and wait until you hear the number behind it.",
            "Everyone is talking about {subj} right now, but here is the part most people missed.",
        ),
        "setup_leads": ("Here is what just went live: ", "Here is what actually happened: "),
        "dive_leads": ("Three ripple effects hitting fast: ", "Here is why timelines are blowing up: "),
        "stat_leads": ("Look at the number turning heads: {stat}. ", "Wait until you see this scale: {stat}. "),
        "catch_leads": ("Hold on — before the hype runs wild, here is the real catch. ", "Here is the plot twist nobody is mentioning yet. "),
        "kickers": {
            "setup": "WHAT JUST DROPPED",
            "deep_dive": "WHY IT BLEW UP",
            "numbers": "THE NUMBER",
            "catch": "THE REAL CATCH",
        },
        "chip_label": "JUST DROPPED",
        "dive_title": "3 THINGS CHANGING FAST",
        "contrast_labels": ("THE HYPE", "THE CATCH"),
        "mid_prompts": ("WAIT FOR THE TWIST ⚡", "SEND THIS TO A FRIEND ✈️", "WORTH THE BUZZ? 👇"),
        "interactive_modes": ("vote", "this_or_that"),
        "vote_options": ("HUGE WIN 🔥", "OVERHYPED 🥱", "REAL SHIFT OR PURE NOISE?"),
        "closer_spoken": "Send this to someone watching {subj} — and tell us below: {a} or {b}?",
    },
    "sensitive_serious": {
        "label": "Serious & Grounded Dispatch",
        "tone": "Calm, respectful, empathetic, journalistic clarity — ZERO memes, ZERO hype, ZERO flippant emojis.",
        "ai_voice_rules": (
            "This is a sensitive or high-stakes story (legal, privacy, security, layoffs, safety, or policy). "
            "Use a steady, respectful, transparent tone. Focus on who is affected, verified facts, and real consequences. "
            "Never use joking slang or flippant emojis like skulls or fire."
        ),
        "audio_moods": ("clean_minimal", "dark_tension"),
        "voice_vibes": ("british_tech", "crisp_female"),
        "hook_badge": "HIGH-IMPACT UPDATE",
        "share_trigger": "SHARE WITH SOMEONE AFFECTED",
        "hook_templates": (
            "An important update involving {subj} just came out, and the details directly affect everyday users.",
            "If you or someone you know relies on {subj}, here are the verified facts you need to know today.",
        ),
        "setup_leads": ("Here is what is officially confirmed. ", "Here is what happened and who is impacted. "),
        "dive_leads": ("The key verified details: ", "Here is what the record actually shows: "),
        "stat_leads": ("To understand the scale, look at this figure: {stat}. ", "Here is the number at the center of it: {stat}. "),
        "catch_leads": ("What remains unresolved right now: ", "Here is what still needs to happen next. "),
        "kickers": {
            "setup": "CONFIRMED FACTS",
            "deep_dive": "WHO IS AFFECTED",
            "numbers": "SCALE OF IMPACT",
            "catch": "WHAT HAPPENS NEXT",
        },
        "chip_label": "OFFICIAL RECORD",
        "dive_title": "VERIFIED KEY FACTS",
        "contrast_labels": ("CONFIRMED", "STILL PENDING"),
        "mid_prompts": ("VERIFIED FACTS ONLY", "READ THE FULL RECORD", "HIGH-IMPACT UPDATE"),
        "interactive_modes": ("pause_specs", "vote"),
        "vote_options": ("FAIR OUTCOME", "NOT ENOUGH", "DOES THIS GO FAR ENOUGH?"),
        "closer_spoken": "Share this with someone affected — and tell us your take: {a} or {b}?",
    },
    "casual_friend": {
        "label": "Casual Coffee-Chat Friend",
        "tone": "Warm, relaxed, relatable friend sharing a cool everyday tech update over coffee.",
        "ai_voice_rules": (
            "Talk like a smart friend texting you something genuinely useful before anyone else noticed. "
            "Open with a relatable everyday POV hook, keep phrasing effortless, and give people a reason to save or forward it."
        ),
        "audio_moods": ("clean_minimal", "orbital_ambient"),
        "voice_vibes": ("crisp_female", "energetic_male"),
        "hook_badge": "SAVE THIS UPDATE",
        "share_trigger": "SEND TO A FRIEND WHO USES THIS ✈️",
        "hook_templates": (
            "If you use {subj} every day, wait until you see what just quietly changed.",
            "POV: You just caught this {subj} update before anyone in your group chat noticed.",
            "Okay, quick {subj} update that might actually save you time this week.",
        ),
        "setup_leads": ("Basically, here is what changed. ", "In plain English, here is the update. "),
        "dive_leads": ("Here is what you will actually notice day to day: ", "The three nice touches here: "),
        "stat_leads": ("One wild detail to put it in perspective — {stat}. ", "Look at this standout number: {stat}. "),
        "catch_leads": ("Only catch to keep on your radar before you try it: ", "One honest nitpick before you jump in: "),
        "kickers": {
            "setup": "THE QUICK GIST",
            "deep_dive": "WHAT YOU'LL NOTICE",
            "numbers": "STANDOUT DETAIL",
            "catch": "HONEST CATCH",
        },
        "chip_label": "PLAIN ENGLISH",
        "dive_title": "WHAT YOU'LL NOTICE",
        "contrast_labels": ("NICE WIN", "SMALL CATCH"),
        "mid_prompts": ("WOULD YOU USE THIS? 👀", "SAVE THIS FOR LATER 🔖", "SEND TO A FRIEND ✈️"),
        "interactive_modes": ("this_or_that", "rate_meter", "vote"),
        "vote_options": ("ACTUALLY NICE ✨", "WON'T NOTICE ✌️", "USING THIS OR IGNORING IT?"),
        "closer_spoken": "Send this to a friend who uses {subj} — be honest, {a} or {b}?",
    },
    "funny_playful": {
        "label": "Playful / Cheeky Roast",
        "tone": "Witty, lighthearted, lightly ironic tech commentary — playful humor while staying 100% factually accurate.",
        "ai_voice_rules": (
            "Deliver the verified facts with sharp, deadpan wit and playful timing — like a clever tech comedian "
            "reacting to an absurd or cheeky industry moment. Make it super forwardable to friends while keeping every fact 100% accurate."
        ),
        "audio_moods": ("arcade_drive", "clean_minimal"),
        "voice_vibes": ("energetic_male", "hype_gaming"),
        "hook_badge": "NO WAY THIS IS REAL",
        "share_trigger": "SEND TO YOUR MOST CHAOTIC FRIEND 😂",
        "hook_templates": (
            "You cannot make this up — {subj} actually did this, and wait until you hear the number.",
            "Wait, read that again — yes, {subj} really just pulled this off, and it gets even wilder.",
        ),
        "setup_leads": ("So here is what actually went down. ", "Believe it or not, here is the real story. "),
        "dive_leads": ("It somehow keeps getting funnier: ", "Wait until you hear these three details: "),
        "stat_leads": ("And yes, the real number is {stat}. ", "Somehow, {stat} is a real number in this story. "),
        "catch_leads": ("Now for the serious reality check behind the comedy: ", "Jokes aside, here is the real catch: "),
        "kickers": {
            "setup": "WAIT, REALLY?",
            "deep_dive": "IT GETS WILDER",
            "numbers": "REAL NUMBER",
            "catch": "JOKES ASIDE",
        },
        "chip_label": "ACTUALLY REAL",
        "dive_title": "THE WILDEST DETAILS",
        "contrast_labels": ("THE PUNCHLINE", "THE REALITY"),
        "mid_prompts": ("RATE THIS CHAOS 1-10 😂", "WAIT FOR THE NUMBER 💀", "WHO APPROVED THIS?!"),
        "interactive_modes": ("rate_meter", "vote"),
        "vote_options": ("GENIUS 😂", "TOTAL CHAOS 💀", "RATE THIS MOVE BELOW"),
        "closer_spoken": "Send this to someone who needs a laugh — score it: {a} or {b}?",
    },
    "rumor_detective": {
        "label": "Investigative Leak Detective",
        "tone": "Sharp, curious noir-detective unpacking unconfirmed leaks with clear grain-of-salt skepticism.",
        "ai_voice_rules": (
            "Play the sharp investigative tech detective examining an unconfirmed leak/rumor. "
            "Always explicitly flag 'RUMOR'/'LEAK' in Beat 1 and remind viewers it is unconfirmed in the catch beat. "
            "Treat every detail like a clue in a dossier, never as confirmed fact."
        ),
        "audio_moods": ("dark_tension", "cyber_pulse"),
        "voice_vibes": ("british_tech", "energetic_male"),
        "hook_badge": "RUMOR / LEAK WATCH",
        "share_trigger": "SEND TO YOUR TECH SPEC NERD 🕵️",
        "hook_templates": (
            "Rumor alert — a wild {subj} leak just surfaced, so grab a grain of salt and look at clue number one.",
            "Unconfirmed leak watch: whispers around {subj} just dropped, and one alleged detail changes everything.",
        ),
        "setup_leads": ("Here is what the leak claims right now. ", "According to the unconfirmed report: "),
        "dive_leads": ("Three clues standing out in this leak: ", "Putting the pieces on the board: "),
        "stat_leads": ("The alleged headline figure is {stat}. ", "The rumored number raising eyebrows is {stat}. "),
        "catch_leads": ("Big disclaimer — this is still an unconfirmed rumor. ", "Keep your skepticism high because nothing is official yet. "),
        "kickers": {
            "setup": "THE CLAIMED LEAK",
            "deep_dive": "CLUES ON THE BOARD",
            "numbers": "ALLEGED FIGURE",
            "catch": "GRAIN OF SALT",
        },
        "chip_label": "UNCONFIRMED CLUE",
        "dive_title": "3 CLUES IN THE LEAK",
        "contrast_labels": ("IF TRUE", "UNCONFIRMED CATCH"),
        "mid_prompts": ("REAL OR FAKE? DECIDE NOW 🕵️", "UNCONFIRMED LEAK FILE", "BUYING THIS RUMOR?"),
        "interactive_modes": ("real_or_fake", "vote"),
        "vote_options": ("BUYING IT 🕵️", "PURE CAP 💀", "REAL LEAK OR FAKE HYPE?"),
        "closer_spoken": "Send this leak to a friend and call it — {a} or {b}?",
    },
    "versus_debate": {
        "label": "Rivalry / Versus Debate Desk",
        "tone": "Crisp sports-desk commentator framing a head-to-head tech rivalry and letting viewers pick a corner.",
        "ai_voice_rules": (
            "Frame the story like a heated, high-stakes head-to-head debate desk: open with the contrarian tension, "
            "contrast the real winners and losers cleanly, and push viewers to pick a side and tag/DM a friend who disagrees."
        ),
        "audio_moods": ("cyber_pulse", "arcade_drive"),
        "voice_vibes": ("energetic_male", "british_tech"),
        "hook_badge": "PICK YOUR SIDE ⚔️",
        "share_trigger": "SEND TO SOMEONE ON THE OTHER TEAM ⚔️",
        "hook_templates": (
            "Hot take incoming — {subj} just threw a direct punch at its biggest rival, and pick your side now.",
            "This rivalry just escalated fast — {subj} made a move that puts everyone else on notice.",
        ),
        "setup_leads": ("Here is the matchup on the table. ", "Here is what just shifted the rivalry. "),
        "dive_leads": ("Where this battle actually gets decided: ", "Three points separating the two sides: "),
        "stat_leads": ("The scoreboard number to watch is {stat}. ", "Look at the head-to-head gap: {stat}. "),
        "catch_leads": ("Before declaring a winner, look at the other side. ", "Here is why the debate is far from over. "),
        "kickers": {
            "setup": "THE MATCHUP",
            "deep_dive": "BATTLEGROUND POINTS",
            "numbers": "SCOREBOARD",
            "catch": "THE COUNTERPUNCH",
        },
        "chip_label": "HEAD TO HEAD",
        "dive_title": "HOW THEY STACK UP",
        "contrast_labels": ("THE EDGE", "THE WEAK SPOT"),
        "mid_prompts": ("PICK YOUR SIDE NOW ⚔️", "WHO WINS THIS ROUND?", "DEBATE IN COMMENTS"),
        "interactive_modes": ("this_or_that", "vote"),
        "vote_options": ("TEAM CHALLENGER ⚡", "STICK WITH CLASSIC 🛡️", "WHO TAKES THIS ROUND?"),
        "closer_spoken": "Send this to someone who disagrees — {a} or {b}? Settle it below.",
    },
    "hype_drop": {
        "label": "Premiere / Launch Hype Drop",
        "tone": "Electric keynote/trailer premiere energy celebrating a major hardware, phone, or gaming reveal.",
        "ai_voice_rules": (
            "Capture the thrill of a flagship product launch or game reveal: open immediately on the jaw-dropping hook, "
            "highlight the standout upgrade, and keep the catch honest about price or rollout limits so viewers trust and share it."
        ),
        "audio_moods": ("arcade_drive", "cyber_pulse"),
        "voice_vibes": ("hype_gaming", "energetic_male"),
        "hook_badge": "JUST UNVEILED 🔥",
        "share_trigger": "SEND TO YOUR SQUAD 🎮",
        "hook_templates": (
            "Do not blink — {subj} just dropped the reveal fans have been waiting on, and wait for the spec.",
            "First look alert: {subj} just pulled the curtain back on its biggest drop yet.",
        ),
        "setup_leads": ("Here is the headline reveal. ", "Here is what just took center stage. "),
        "dive_leads": ("The three upgrades stealing the spotlight: ", "Standout features you need to see: "),
        "stat_leads": ("The flex spec everyone is zooming in on: {stat}. ", "Check out this headline spec: {stat}. "),
        "catch_leads": ("Now before you hit pre-order, check the fine print. ", "One honest catch before you get hyped: "),
        "kickers": {
            "setup": "THE REVEAL",
            "deep_dive": "SPOTLIGHT UPGRADES",
            "numbers": "FLEX SPEC",
            "catch": "BEFORE YOU BUY",
        },
        "chip_label": "JUST UNVEILED",
        "dive_title": "TOP 3 STANDOUTS",
        "contrast_labels": ("THE HYPE", "THE FINE PRINT"),
        "mid_prompts": ("DAY ONE OR SKIP? 🔥", "CHECK THAT SPEC 👀", "SEND TO YOUR SQUAD ✈️"),
        "interactive_modes": ("vote", "rate_meter"),
        "vote_options": ("DAY ONE 🔥", "WAIT & SEE 👀", "PRE-ORDERING OR PASSING?"),
        "closer_spoken": "Send this to your squad — final verdict: {a} or {b}?",
    },
    "deep_lab_nerdy": {
        "label": "Deep Lab / Engineering Breakdown",
        "tone": "Smart, curious hardware & systems engineer showing the clever engineering trick under the hood.",
        "ai_voice_rules": (
            "Explain the engineering or benchmark breakthrough like a sharp hardware lab host: open with the shocking "
            "performance gap or clever trick, prove it with real specs, and make it save-worthy for builders and hardware fans."
        ),
        "audio_moods": ("cyber_pulse", "clean_minimal"),
        "voice_vibes": ("british_tech", "crisp_female"),
        "hook_badge": "SAVE THESE SPECS ⚙️",
        "share_trigger": "SEND TO YOUR HARDWARE NERD ✈️",
        "hook_templates": (
            "Hardware nerds, stop everything — {subj} just posted a result that breaks the usual rulebook.",
            "Look under the hood — {subj} just pulled off a seriously clever engineering trick.",
        ),
        "setup_leads": ("Here is the technical shift in plain terms. ", "Here is what changed under the hood. "),
        "dive_leads": ("Three engineering levers driving this: ", "Breaking down the architecture step by step: "),
        "stat_leads": ("The benchmark figure that stands out is {stat}. ", "Look at the measured gain: {stat}. "),
        "catch_leads": ("In real-world testing, here is the practical limit. ", "Here is the engineering trade-off to watch. "),
        "kickers": {
            "setup": "UNDER THE HOOD",
            "deep_dive": "ENGINEERING BREAKDOWN",
            "numbers": "BENCHMARK READOUT",
            "catch": "REAL-WORLD LIMIT",
        },
        "chip_label": "LAB BRIEF",
        "dive_title": "HOW THE TECH WORKS",
        "contrast_labels": ("THE GAIN", "THE BOTTLENECK"),
        "mid_prompts": ("GUESS THE BENCHMARK 📊", "SAVE FOR SPECS 🔖", "LAB TELEMETRY ⚙️"),
        "interactive_modes": ("pause_specs", "predict_poll", "vote"),
        "vote_options": ("REAL LEAP ⚙️", "SPEC SHEET FLEX 📉", "REAL UPGRADE OR BENCHMARK NOISE?"),
        "closer_spoken": "Save this spec sheet and call it — {a} or {b}?",
    },
    "future_moonshot": {
        "label": "Future / Sci-Fi Moonshot",
        "tone": "Wonder-filled, forward-looking science & frontier-tech storyteller bridging today's breakthrough to tomorrow.",
        "ai_voice_rules": (
            "Tell the story with genuine scientific awe and high-retention pacing — open with a 'this sounds like 2035' "
            "curiosity hook, connect the verified milestone to everyday life, and stay honest about real timelines."
        ),
        "audio_moods": ("orbital_ambient", "clean_minimal"),
        "voice_vibes": ("crisp_female", "british_tech"),
        "hook_badge": "FUTURE JUST HIT 🚀",
        "share_trigger": "SEND TO SOMEONE WHO LOVES SCI-FI 🚀",
        "hook_templates": (
            "This sounds like 2035, yet {subj} just made it real today — wait until you see how.",
            "We might actually be living in the sci-fi timeline — {subj} just crossed a wild milestone.",
        ),
        "setup_leads": ("Here is the breakthrough that just happened. ", "Here is the milestone on the table today. "),
        "dive_leads": ("Three signals of where this leads next: ", "Why researchers are paying close attention: "),
        "stat_leads": ("Let this scale sink in: {stat}. ", "Here is the mind-bending number behind it: {stat}. "),
        "catch_leads": ("Of course, the future takes time — here is the reality check. ", "Here is the hurdle still standing in the way. "),
        "kickers": {
            "setup": "THE BREAKTHROUGH",
            "deep_dive": "WHAT IT UNLOCKS",
            "numbers": "COSMIC SCALE",
            "catch": "TIMELINE REALITY",
        },
        "chip_label": "NEXT FRONTIER",
        "dive_title": "ROAD TO THE FUTURE",
        "contrast_labels": ("THE VISION", "THE HURDLE"),
        "mid_prompts": ("PREDICT THE TIMELINE 🚀", "SCI-FI BECOMING REAL", "SEND TO A SPACE FAN ✈️"),
        "interactive_modes": ("predict_poll", "vote"),
        "vote_options": ("SOONER THAN WE THINK 🚀", "YEARS AWAY ⏳", "REALITY SOON OR DECADE AWAY?"),
        "closer_spoken": "Send this to a sci-fi fan and lock in your guess — {a} or {b}?",
    },
    "builder_hacker": {
        "label": "Indie Builder / Dev Ship",
        "tone": "Pragmatic, sharp developer-to-developer breakdown focused on workflow speed, openness, and shipping.",
        "ai_voice_rules": (
            "Speak like a sharp indie developer DMing a killer open-source drop to a coding friend. "
            "Lead with the workflow pain it kills, show real numbers/architecture, and make developers hit Save immediately."
        ),
        "audio_moods": ("cyber_pulse", "clean_minimal"),
        "voice_vibes": ("energetic_male", "crisp_female"),
        "hook_badge": "BOOKMARK THIS REPO 💻",
        "share_trigger": "SEND TO YOUR DEV FRIEND 💻",
        "hook_templates": (
            "Devs, save this right now — {subj} just shipped something blowing up GitHub and engineering feeds.",
            "Stop paying for bloated workflows — {subj} just dropped a release builders are rushing to try.",
        ),
        "setup_leads": ("Here is what just shipped. ", "Here is the workflow upgrade in one line. "),
        "dive_leads": ("Three features devs actually care about: ", "What you get out of the box: "),
        "stat_leads": ("The number builders will love: {stat}. ", "Here is the speed and scale metric: {stat}. "),
        "catch_leads": ("Before migrating your stack, check this gotcha. ", "One integration catch to watch before adopting: "),
        "kickers": {
            "setup": "JUST SHIPPED",
            "deep_dive": "IN THE STACK",
            "numbers": "DEV METRIC",
            "catch": "STACK GOTCHA",
        },
        "chip_label": "DEV RELEASE",
        "dive_title": "3 BUILDER WINS",
        "contrast_labels": ("SHIP IT", "WATCH OUT"),
        "mid_prompts": ("SAVE FOR YOUR STACK 🔖", "SEND TO A DEV FRIEND 💻", "SHIP OR SKIP? ⚡"),
        "interactive_modes": ("this_or_that", "pause_specs", "vote"),
        "vote_options": ("SHIPPING IT 💻", "PASSING FOR NOW ⏭️", "ADDING THIS TO YOUR STACK?"),
        "closer_spoken": "Send this to your dev friend and vote — {a} or {b}?",
    },
}


def classify_delivery_style(topic: dict[str, Any]) -> str:
    """Dynamically map a verified news story to one of the 10 delivery styles based on its signals."""
    override = os.getenv("REEL_DELIVERY_STYLE", "").strip().lower()
    if override in DELIVERY_STYLES:
        return override

    headline = str(topic.get("text") or "")
    summary = str(topic.get("summary") or "")
    lead_paras = " ".join(str(p) for p in (topic.get("paragraphs") or [])[:3])
    source = str(topic.get("source") or "").lower()
    tag = str(topic.get("topic_tag") or "").lower()
    title_sum = f"{headline} {summary}"
    full_blob = f"{source} {tag} {title_sum} {lead_paras}"

    # 1) Unconfirmed leaks & rumors always get the investigative detective framing (preserves rumor guards).
    if topic.get("is_rumor"):
        return "rumor_detective"

    # 2) Sensitive / legal / safety / layoffs / privacy / security stories must NEVER be hyped or joked about.
    if _SENSITIVE_RE.search(title_sum):
        return "sensitive_serious"

    # 3) Playful, absurd, meme-worthy, or funny tech moments.
    if _FUNNY_RE.search(title_sum):
        return "funny_playful"

    # 4) Explicit head-to-head rivalries / comparisons / switches.
    if _VERSUS_RE.search(headline):
        return "versus_debate"

    # 5) Space, robotics, quantum, frontier sci-fi moonshots.
    if story_category_key(topic) == "space" or _FUTURE_RE.search(title_sum):
        return "future_moonshot"

    # 6) Developer tools, GitHub, open-source, Linux, SDK/API drops.
    if source in {"github", "mozilla", "cloudflare"} or _BUILDER_RE.search(title_sum):
        return "builder_hacker"

    # 7) Deep hardware, CPUs/GPUs, silicon architecture, benchmarks.
    if source in {"tom's hardware", "amd", "nvidia", "techspot"} or _DEEP_LAB_RE.search(title_sum):
        return "deep_lab_nerdy"

    # 8) Hot trending buzz (matched Google/cross-feed trends + high-buzz language).
    matched_trends = topic.get("matched_trends") or []
    if _HOT_BUZZ_RE.search(title_sum) or (len(matched_trends) >= 2 and not _HYPE_DROP_RE.search(headline)):
        return "breaking_hot_buzz"

    # 9) Flagship launches, gaming trailers, consoles, mobile unveils.
    if story_category_key(topic) in {"gaming", "mobile"} or _HYPE_DROP_RE.search(title_sum):
        return "hype_drop"

    # 10) Everyday consumer / software / quality-of-life updates -> casual coffee-chat friend.
    if len(matched_trends) >= 1 and any(k in full_blob.lower() for k in ("million", "billion", "first", "major")):
        return "breaking_hot_buzz"
    return "casual_friend"


def get_delivery_style_profile(style: str) -> dict[str, Any]:
    """Return the style profile dictionary for any valid delivery style ID."""
    return DELIVERY_PROFILES.get(style, DELIVERY_PROFILES["casual_friend"])
