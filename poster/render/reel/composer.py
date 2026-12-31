"""Zero-preset procedural Reel video template composer.

Instead of mapping styles to fixed static templates, this engine synthesizes a
**unique video blueprint** for every single news story by combining independent
visual axes derived from the story's own identity & content DNA:

  - 8 Backdrop / Surface Materials (light & dark, contrast-safe)
  - 6 Editorial Typography Pairings
  - 5 GSAP Motion & Transition Grammars
  - 3 Progress Chrome Treatments & 3 Card Accent Treatments
  - Modular per-beat stage layouts (5 Hero × 4 Setup × 4 Deep-Dive × 4 Data-Viz
    × 4 Twist/Contrast × 5 Interactive Closer modules) + animated mid-reel
    interactive prompt pill

Over 384,000+ distinct valid visual templates — zero preset template per style.
"""

from __future__ import annotations

import hashlib
import html
from typing import Any

from poster.render.reel.device_mockups import (
    DEVICE_MOCKUP_CSS,
    build_iphone_pro_html,
    build_macbook_pro_html,
)

# --------------------------------------------------------------------------- axes
SURFACE_MATERIALS: tuple[str, ...] = (
    "obsidian_mesh",
    "warm_editorial_paper",
    "blueprint_cad_grid",
    "volumetric_aurora",
    "cinema_letterbox_bleed",
    "swiss_colorblock",
    "terminal_matrix_dark",
    "frosted_studio_light",
    "liquid_glass_2026",
    "viral_split_feed",
    "tactile_zine_grain",
)

LIGHT_SURFACES = frozenset({"warm_editorial_paper", "frosted_studio_light", "tactile_zine_grain"})

TYPOGRAPHY_PAIRINGS: dict[str, tuple[str, str, str]] = {
    "poster_impact": ("'Anton', 'Space Grotesk', sans-serif", "'Plus Jakarta Sans', sans-serif", "'JetBrains Mono', monospace"),
    "editorial_serif": ("'Playfair Display', Georgia, serif", "'Plus Jakarta Sans', sans-serif", "'JetBrains Mono', monospace"),
    "geometric_tech": ("'Space Grotesk', sans-serif", "'Plus Jakarta Sans', sans-serif", "'JetBrains Mono', monospace"),
    "avant_display": ("'Syne', 'Space Grotesk', sans-serif", "'Plus Jakarta Sans', sans-serif", "'JetBrains Mono', monospace"),
    "classic_magazine": ("'Instrument Serif', Georgia, serif", "'Space Grotesk', sans-serif", "'JetBrains Mono', monospace"),
    "crisp_modern": ("'Plus Jakarta Sans', sans-serif", "'Plus Jakarta Sans', sans-serif", "'JetBrains Mono', monospace"),
}
TYPOGRAPHY_KEYS: tuple[str, ...] = tuple(TYPOGRAPHY_PAIRINGS.keys())

MOTION_GRAMMARS: tuple[str, ...] = (
    "whip_slide",
    "depth_zoom",
    "clip_wipe",
    "tilt_3d",
    "snap_editorial",
    "punch_cut_zoom",
    "kinetic_glitch_snap",
)

PROGRESS_STYLES: tuple[str, ...] = ("top_bar", "beat_pills", "corner_counter")
ACCENT_TREATMENTS: tuple[str, ...] = ("glass_glow", "editorial_rule", "brutalist_offset")

HERO_LAYOUTS: tuple[str, ...] = (
    "hero_split_poster",
    "hero_magazine_cover",
    "hero_macbook_reveal",
    "hero_iphone_lockscreen",
    "hero_breaking_ticker",
    "hero_viral_split",
    "hero_kinetic_slam",
)
SETUP_LAYOUTS: tuple[str, ...] = (
    "setup_diag_split",
    "setup_timeline_shift",
    "setup_ui_window",
    "setup_highlighter_clip",
)
DIVE_LAYOUTS: tuple[str, ...] = (
    "dive_filmstrip_carousel",
    "dive_connected_nodes",
    "dive_notification_cascade",
    "dive_bento_grid",
)
STAT_LAYOUTS: tuple[str, ...] = (
    "stat_shockwave_hero",
    "stat_radial_gauge",
    "stat_bar_race",
    "stat_split_cards",
)
TWIST_LAYOUTS: tuple[str, ...] = (
    "twist_versus_split",
    "twist_stamped_dossier",
    "twist_balance_meters",
    "twist_quote_spotlight",
)
CLOSER_LAYOUTS: tuple[str, ...] = (
    "interactive_ab_battle",
    "interactive_rating_meter",
    "interactive_real_or_fake",
    "interactive_pause_brief",
    "interactive_predict_poll",
)


def _story_entropy_bytes(topic: dict[str, Any]) -> bytes:
    """Return 32 deterministic pseudo-random bytes uniquely tied to THIS specific news story."""
    raw = "|".join([
        str(topic.get("source_url") or ""),
        str(topic.get("text") or ""),
        str(topic.get("source") or ""),
        str(topic.get("summary") or "")[:160],
        str(topic.get("published") or ""),
    ])
    return hashlib.sha256(raw.encode("utf-8", errors="ignore")).digest()


def _pick_from(pool: tuple[str, ...], digest: bytes, offset: int) -> str:
    val = int.from_bytes(digest[offset : offset + 2], "big")
    return pool[val % len(pool)]


def _img(fname: str | None, cls: str, img_id: str = "") -> str:
    id_attr = f' id="{img_id}"' if img_id else ""
    if fname:
        return f'<img class="{cls}"{id_attr} src="./{html.escape(fname)}" alt="" />'
    return f'<div class="{cls} grad-fallback"{id_attr}></div>'


def _trunc(text: str, limit: int) -> str:
    s = str(text or "").strip()
    if len(s) <= limit:
        return s
    cut = s[:limit].rsplit(" ", 1)[0].rstrip(" ,;:-")
    return (cut or s[:limit]).strip() + "…"


def synthesize_video_blueprint(
    topic: dict[str, Any],
    reel_script: dict[str, Any],
    facts: dict[str, Any],
) -> dict[str, Any]:
    """Synthesize a unique, non-preset video blueprint from the specific news story's DNA."""
    digest = _story_entropy_bytes(topic)
    has_photo = bool(any(facts.get("imgs") or []))
    beats = list(reel_script.get("beats") or [])
    b1_scene = beats[1].get("visual_scene") if len(beats) > 1 and isinstance(beats[1], dict) else {}
    numbers_beat = next((b for b in beats if isinstance(b, dict) and b.get("kind") == "numbers"), beats[-3] if len(beats) >= 3 else {})
    b3_scene = numbers_beat.get("visual_scene") if isinstance(numbers_beat, dict) else {}
    closer_beat = next((b for b in reversed(beats) if isinstance(b, dict) and b.get("kind") == "interactive"), beats[-1] if beats else {})
    dive_count = max(1, sum(1 for b in beats if isinstance(b, dict) and b.get("kind") == "deep_dive"))

    # Surface: pick dynamically from all 8 surfaces (exclude full-bleed photo if no photo available).
    surface_pool = SURFACE_MATERIALS if has_photo else tuple(s for s in SURFACE_MATERIALS if s != "cinema_letterbox_bleed")
    surface = _pick_from(surface_pool, digest, 0)
    is_light = surface in LIGHT_SURFACES

    typography = _pick_from(TYPOGRAPHY_KEYS, digest, 2)
    motion = _pick_from(MOTION_GRAMMARS, digest, 4)
    progress_style = _pick_from(PROGRESS_STYLES, digest, 6)
    accent_treatment = _pick_from(ACCENT_TREATMENTS, digest, 8)

    # Caption mode must harmonize with light vs dark surface contrast (including 2026 viral modes).
    if is_light:
        caption_mode = "zine_marker" if surface == "tactile_zine_grain" else _pick_from(("paper_ink", "zine_marker"), digest, 10)
    elif surface == "liquid_glass_2026":
        caption_mode = "liquid_glass_pill"
    else:
        dark_caps = ("hormozi_pop", "liquid_glass_pill", "bold_pill_bot", "cinema_bot", "figma_top", "hud_top")
        caption_mode = _pick_from(dark_caps, digest, 10)
    captions_at_bottom = caption_mode in {"cinema_bot", "bold_pill_bot", "hormozi_pop"}

    # Modular per-beat layouts (each beat independently selected from story entropy + beat content!).
    hero_layout = _pick_from(HERO_LAYOUTS, digest, 12)

    if isinstance(b1_scene, dict) and b1_scene.get("type") == "ui_simulation" and digest[14] % 2 == 0:
        setup_layout = "setup_ui_window"
    elif isinstance(b1_scene, dict) and b1_scene.get("type") == "timeline_shift" and digest[14] % 2 == 0:
        setup_layout = "setup_timeline_shift"
    else:
        setup_layout = _pick_from(SETUP_LAYOUTS, digest, 14)

    base_dive_idx = int.from_bytes(digest[16:18], "big") % len(DIVE_LAYOUTS)
    dive_layouts = [DIVE_LAYOUTS[(base_dive_idx + k) % len(DIVE_LAYOUTS)] for k in range(dive_count)]

    if isinstance(b3_scene, dict) and b3_scene.get("type") == "animated_bar_chart" and digest[18] % 2 == 0:
        stat_layout = "stat_bar_race"
    else:
        stat_layout = _pick_from(STAT_LAYOUTS, digest, 18)

    twist_layout = _pick_from(TWIST_LAYOUTS, digest, 20)

    # Final interactive module maps to the story's interactive closer mode (6 modes -> 5 rich UI modules).
    closer_mode = str(closer_beat.get("mode") or "vote").strip().lower() if isinstance(closer_beat, dict) else "vote"
    closer_map = {
        "pause_specs": "interactive_pause_brief",
        "rate_meter": "interactive_rating_meter",
        "real_or_fake": "interactive_real_or_fake",
        "predict_poll": "interactive_predict_poll",
        "this_or_that": "interactive_ab_battle",
        "vote": "interactive_ab_battle",
    }
    closer_layout = closer_map.get(closer_mode, "interactive_ab_battle")

    beat_layouts = [
        hero_layout,
        setup_layout,
        *dive_layouts,
        stat_layout,
        twist_layout,
        closer_layout,
    ]
    signature = (
        f"{surface}+{typography}+{motion}"
        f"[{'|'.join(beat_layouts)}]"
    )
    return {
        "surface": surface,
        "is_light": is_light,
        "typography": typography,
        "motion": motion,
        "caption_mode": caption_mode,
        "captions_at_bottom": captions_at_bottom,
        "progress_style": progress_style,
        "accent_treatment": accent_treatment,
        "beat_layouts": beat_layouts,
        "dive_count": dive_count,
        "closer_mode": closer_mode,
        "signature": signature,
    }


# --------------------------------------------------------------------------- per-beat HTML builders
def _render_hero_beat(layout: str, facts: dict[str, Any], date_label: str, hook_badge: str = "") -> str:
    imgs = facts["imgs"]
    eyebrow = "UNCONFIRMED LEAK" if facts["is_rumor"] else f"{facts['source'].upper()} · {facts['brand'].upper()}"
    flash_badge = hook_badge or ("RUMOR / LEAK WATCH" if facts["is_rumor"] else "WAIT FOR THE CATCH")
    words = facts["banner"].split()
    half = max(1, len(words) // 2)
    line_a = " ".join(words[:half])
    line_b = " ".join(words[half:]) or facts["brand"]

    if layout == "hero_viral_split":
        return f"""
        <div class="dyn-viral-split" id="s0-card">
          <div class="dyn-vs-media">
            {_img(imgs[0], "dyn-cover-img", "s0-img")}
            <div class="dyn-vs-scrim"></div>
            <div class="dyn-flash-badge" id="s0-pop">⚡ {html.escape(flash_badge)}</div>
            <div class="dyn-vs-stat-chip">{html.escape(facts['stat'])}</div>
          </div>
          <div class="dyn-vs-copy">
            <div class="dyn-eyebrow">{html.escape(eyebrow)}</div>
            <div class="dyn-kinetic-a" id="s0-title">{html.escape(line_a.upper())}</div>
            <div class="dyn-kinetic-b">{html.escape(line_b.upper())}</div>
            <p class="dyn-sub">{html.escape(_trunc(facts['setup_text'], 84))}</p>
          </div>
        </div>"""

    if layout == "hero_kinetic_slam":
        return f"""
        <div class="dyn-kinetic-hero" id="s0-card">
          {_img(imgs[0], "dyn-cover-img", "s0-img")}
          <div class="dyn-kinetic-scrim"></div>
          <div class="dyn-kinetic-top">
            <span class="dyn-flash-badge" id="s0-pop">⚡ {html.escape(flash_badge)}</span>
          </div>
          <div class="dyn-kinetic-center">
            <div class="dyn-eyebrow">{html.escape(eyebrow)}</div>
            <div class="dyn-slam-line a" id="s0-title">{html.escape(line_a.upper())}</div>
            <div class="dyn-slam-line b">{html.escape(line_b.upper())}</div>
            <div class="dyn-slam-stat">{html.escape(facts['stat'])} · {html.escape(facts['brand'].upper())}</div>
          </div>
        </div>"""

    if layout == "hero_macbook_reveal":
        screen = f"""
        <div class="dyn-mb-screen">
          {_img(imgs[0], "dyn-cover-img", "s0-img")}
          <div class="dyn-cover-scrim"></div>
          <div class="dyn-mb-copy">
            <span class="dyn-pill">{html.escape(eyebrow)}</span>
            <h1 class="dyn-mb-h1" id="s0-title">{html.escape(facts['banner'])}</h1>
          </div>
          <div class="dyn-pop-badge" id="s0-pop">
            <span class="dyn-mono-tag">{html.escape(facts['monogram'])}</span>
            <strong>{html.escape(facts['stat'])}</strong>
          </div>
        </div>"""
        return f"""
        <div class="dyn-hero-device" id="s0-rig">
          {build_macbook_pro_html(screen, date_label=date_label)}
        </div>"""

    if layout == "hero_iphone_lockscreen":
        screen = f"""
        <div class="dyn-ip-lock">
          {_img(imgs[0], "dyn-cover-img", "s0-img")}
          <div class="dyn-cover-scrim"></div>
          <div class="dyn-ip-time">9:41</div>
          <div class="dyn-ip-date">{html.escape(date_label)}</div>
          <div class="dyn-ip-notif" id="s0-pop">
            <span class="dyn-mono-tag">{html.escape(facts['monogram'])}</span>
            <div>
              <strong>{html.escape(facts['source'])} · NOW</strong>
              <p>{html.escape(_trunc(facts['banner'], 64))}</p>
            </div>
          </div>
        </div>"""
        return f"""
        <div class="dyn-hero-phone">
          <div class="dyn-bg-giant" id="s0-title">{html.escape(facts['brand'].upper())}</div>
          {build_iphone_pro_html(screen)}
        </div>"""

    if layout == "hero_magazine_cover":
        return f"""
        <div class="dyn-mag-card" id="s0-card">
          <div class="dyn-mag-top">
            <span>{html.escape(facts['source'].upper())}</span>
            <span>{html.escape(facts['brand'].upper())}</span>
          </div>
          <div class="dyn-mag-photo">
            {_img(imgs[0], "dyn-cover-img", "s0-img")}
            <div class="dyn-stat-chip" id="s0-pop">{html.escape(facts['stat'])}</div>
          </div>
          <div class="dyn-mag-body">
            <div class="dyn-eyebrow">{html.escape(eyebrow)}</div>
            <h1 class="dyn-h1" id="s0-title">{html.escape(facts['banner'])}</h1>
          </div>
        </div>"""

    if layout == "hero_breaking_ticker":
        return f"""
        <div class="dyn-ticker-hero" id="s0-card">
          <div class="dyn-ticker-bar">
            <span class="dyn-live-dot"></span>
            <span>{html.escape(eyebrow)}</span>
          </div>
          <div class="dyn-ticker-media">
            {_img(imgs[0], "dyn-cover-img", "s0-img")}
            <div class="dyn-diag-slash"></div>
          </div>
          <div class="dyn-ticker-copy">
            <h1 class="dyn-h1" id="s0-title">{html.escape(facts['banner'])}</h1>
            <p class="dyn-sub" id="s0-pop">{html.escape(_trunc(facts['setup_text'], 88))}</p>
          </div>
        </div>"""

    # Default: hero_split_poster
    return f"""
    <div class="dyn-poster-hero" id="s0-card">
      {_img(imgs[0], "dyn-cover-img", "s0-img")}
      <div class="dyn-poster-scrim"></div>
      <div class="dyn-poster-stack">
        <div class="dyn-eyebrow" id="s0-pop">{html.escape(eyebrow)}</div>
        <div class="dyn-poster-a" id="s0-title">{html.escape(line_a.upper())}</div>
        <div class="dyn-poster-b">{html.escape(line_b.upper())}</div>
      </div>
    </div>"""


def _render_setup_beat(layout: str, facts: dict[str, Any], beat_spec: dict[str, Any]) -> str:
    imgs = facts["imgs"]
    scene = beat_spec.get("visual_scene") if isinstance(beat_spec.get("visual_scene"), dict) else {}

    if layout == "setup_ui_window":
        app_title = str(scene.get("app_title") or facts["brand"])[:24]
        toggle_lbl = str(scene.get("toggle_label") or facts["setup_label"])[:46]
        toggle_on = bool(scene.get("toggle_on", True))
        st_before = str(scene.get("status_before") or "BEFORE")[:18]
        st_after = str(scene.get("status_after") or "UPDATED")[:18]
        return f"""
        <div class="dyn-card dyn-ui-win" id="s1-card">
          <div class="dyn-win-bar">
            <span class="dyn-dots"><i class="r"></i><i class="y"></i><i class="g"></i></span>
            <span class="dyn-win-title">{html.escape(app_title)}</span>
          </div>
          <div class="dyn-ui-photo">{_img(imgs[1], "dyn-cover-img", "s1-img")}</div>
          <div class="dyn-ui-toggle-row">
            <div>
              <div class="dyn-eyebrow">{html.escape(facts['setup_label'])}</div>
              <div class="dyn-ui-lbl">{html.escape(toggle_lbl)}</div>
            </div>
            <div class="dyn-switch {'on' if toggle_on else 'off'}" id="s1-accent">
              <span class="dyn-knob"></span>
            </div>
          </div>
          <div class="dyn-ui-states">
            <span class="muted">{html.escape(st_before)}</span>
            <span>→</span>
            <span class="active">{html.escape(st_after)}</span>
          </div>
          <p class="dyn-lead">{html.escape(facts['setup_text'])}</p>
        </div>"""

    if layout == "setup_timeline_shift":
        b_lbl = str(scene.get("before_label") or "BEFORE")[:18]
        b_txt = str(scene.get("before_text") or facts["bullets"][0])[:84]
        n_lbl = str(scene.get("now_label") or facts["setup_label"])[:18]
        n_txt = str(scene.get("now_text") or facts["setup_text"])[:96]
        return f"""
        <div class="dyn-timeline" id="s1-card">
          <div class="dyn-card dyn-tl-box muted-box">
            <div class="dyn-eyebrow">{html.escape(b_lbl)}</div>
            <p class="dyn-lead">{html.escape(_trunc(b_txt, 82))}</p>
          </div>
          <div class="dyn-tl-arrow" id="s1-accent">↓</div>
          <div class="dyn-card dyn-tl-box focus-box">
            <div class="dyn-eyebrow">{html.escape(n_lbl)}</div>
            <p class="dyn-lead strong">{html.escape(_trunc(n_txt, 96))}</p>
          </div>
        </div>"""

    if layout == "setup_highlighter_clip":
        return f"""
        <div class="dyn-card dyn-clip-card" id="s1-card">
          <div class="dyn-clip-top">
            <span class="dyn-pill">{html.escape(facts['source'].upper())}</span>
            <span class="dyn-eyebrow">{html.escape(facts['setup_label'])}</span>
          </div>
          <div class="dyn-clip-media">{_img(imgs[1], "dyn-cover-img", "s1-img")}</div>
          <div class="dyn-hl-wrap">
            <div class="dyn-hl-bar" id="s1-accent"></div>
            <p class="dyn-clip-quote">{html.escape(facts['setup_text'])}</p>
          </div>
        </div>"""

    # Default: setup_diag_split
    return f"""
    <div class="dyn-split-setup" id="s1-card">
      <div class="dyn-split-media" id="s1-accent">
        {_img(imgs[1], "dyn-cover-img", "s1-img")}
      </div>
      <div class="dyn-card dyn-split-copy">
        <div class="dyn-eyebrow">{html.escape(facts['setup_label'])}</div>
        <p class="dyn-lead strong">{html.escape(facts['setup_text'])}</p>
      </div>
    </div>"""


def _render_dive_beat(layout: str, facts: dict[str, Any], beat_spec: dict[str, Any], *, beat_idx: int = 2) -> str:
    imgs = facts["imgs"]
    title = str(beat_spec.get("title") or beat_spec.get("kicker") or "KEY DETAILS")[:32]
    raw_b = [str(x).strip() for x in (beat_spec.get("bullets") or []) if str(x).strip()]
    bullets = raw_b[:3] if raw_b else list(facts["bullets"][:3])
    while len(bullets) < 3:
        bullets.append(facts["bullets"][len(bullets) % len(facts["bullets"])])
    pfx = f"s{beat_idx}"

    if layout == "dive_connected_nodes":
        rows = "".join(
            f'<div class="dyn-node-item" id="{pfx}-item-{i}">'
            f'  <span class="dyn-node-num">0{i + 1}</span>'
            f'  <p>{html.escape(_trunc(txt, 88))}</p>'
            f'</div>'
            for i, txt in enumerate(bullets)
        )
        return f"""
        <div class="dyn-nodes-wrap">
          <div class="dyn-section-h">{html.escape(title)}</div>
          <div class="dyn-nodes-stage">
            <svg class="dyn-spine-svg" viewBox="0 0 40 520" preserveAspectRatio="none">
              <line id="{pfx}-spine" x1="20" y1="20" x2="20" y2="500" stroke="var(--pop)" stroke-width="5" stroke-dasharray="480" stroke-dashoffset="480" />
            </svg>
            <div class="dyn-node-list">{rows}</div>
          </div>
        </div>"""

    if layout == "dive_bento_grid":
        return f"""
        <div class="dyn-bento-wrap">
          <div class="dyn-section-h">{html.escape(title)}</div>
          <div class="dyn-bento-grid">
            <div class="dyn-card dyn-bento-wide" id="{pfx}-item-0">
              <span class="dyn-eyebrow">01 · CORE DETAIL</span>
              <p class="dyn-lead strong">{html.escape(_trunc(bullets[0], 92))}</p>
            </div>
            <div class="dyn-card dyn-bento-sq" id="{pfx}-item-1">
              <span class="dyn-eyebrow">02</span>
              <p class="dyn-bento-p">{html.escape(_trunc(bullets[1], 78))}</p>
            </div>
            <div class="dyn-card dyn-bento-sq accent-card" id="{pfx}-item-2">
              <span class="dyn-eyebrow">03</span>
              <p class="dyn-bento-p">{html.escape(_trunc(bullets[2], 78))}</p>
            </div>
          </div>
        </div>"""

    if layout == "dive_notification_cascade":
        cards = "".join(
            f'<div class="dyn-card dyn-notif-card" id="{pfx}-item-{i}">'
            f'  <span class="dyn-mono-tag">{html.escape(facts["monogram"])}</span>'
            f'  <div><div class="dyn-eyebrow">{html.escape(facts["source"])} · POINT 0{i + 1}</div>'
            f'  <p class="dyn-notif-p">{html.escape(_trunc(txt, 88))}</p></div>'
            f'</div>'
            for i, txt in enumerate(bullets)
        )
        return f"""
        <div class="dyn-notif-wrap">
          <div class="dyn-section-h">{html.escape(title)}</div>
          <div class="dyn-notif-stack">{cards}</div>
        </div>"""

    # Default: dive_filmstrip_carousel
    strip = "".join(
        f'<div class="dyn-card dyn-film-card" id="{pfx}-item-{i}">'
        f'  <div class="dyn-film-img">{_img(imgs[(beat_idx + i) % len(imgs)], "dyn-cover-img")}</div>'
        f'  <div class="dyn-film-meta"><span class="dyn-node-num">0{i + 1}</span>'
        f'  <p>{html.escape(_trunc(txt, 84))}</p></div>'
        f'</div>'
        for i, txt in enumerate(bullets)
    )
    return f"""
    <div class="dyn-film-wrap">
      <div class="dyn-section-h">{html.escape(title)}</div>
      <div class="dyn-film-track" id="{pfx}-track">{strip}</div>
    </div>"""


def _render_stat_beat(layout: str, facts: dict[str, Any]) -> str:
    imgs = facts["imgs"]

    if layout == "stat_radial_gauge":
        return f"""
        <div class="dyn-card dyn-gauge-card" id="s3-card">
          <div class="dyn-eyebrow">{html.escape(facts['stat_label'])}</div>
          <div class="dyn-gauge-box">
            <svg viewBox="0 0 320 320" class="dyn-gauge-svg">
              <circle cx="160" cy="160" r="126" fill="none" stroke="var(--card-border)" stroke-width="20" stroke-dasharray="594 792" stroke-linecap="round" transform="rotate(135 160 160)" />
              <circle id="s3-arc" cx="160" cy="160" r="126" fill="none" stroke="var(--pop)" stroke-width="20" stroke-dasharray="594 792" stroke-dashoffset="594" stroke-linecap="round" transform="rotate(135 160 160)" />
            </svg>
            <div class="dyn-gauge-val" id="s3-num">{html.escape(facts['stat'])}</div>
          </div>
          <p class="dyn-lead">{html.escape(_trunc(facts['stat_sub'], 92))}</p>
        </div>"""

    if layout == "stat_bar_race":
        return f"""
        <div class="dyn-card dyn-bars-card" id="s3-card">
          <div class="dyn-eyebrow">{html.escape(facts['stat_label'])}</div>
          <div class="dyn-bar-group">
            <div class="dyn-bar-row">
              <div class="dyn-bar-hdr"><span>{html.escape(facts['cmp_a_lbl'])}</span><strong>{html.escape(facts['cmp_a_val'])}</strong></div>
              <div class="dyn-bar-track"><i class="dyn-bar-fill muted" id="s3-bar-a"></i></div>
            </div>
            <div class="dyn-bar-row">
              <div class="dyn-bar-hdr"><span class="pop-txt">{html.escape(facts['cmp_b_lbl'])}</span><strong class="pop-txt">{html.escape(facts['cmp_b_val'])}</strong></div>
              <div class="dyn-bar-track"><i class="dyn-bar-fill pop" id="s3-bar-b"></i></div>
            </div>
          </div>
          <p class="dyn-lead">{html.escape(_trunc(facts['stat_sub'], 92))}</p>
        </div>"""

    if layout == "stat_split_cards":
        return f"""
        <div class="dyn-stat-split" id="s3-card">
          <div class="dyn-card dyn-tier">
            <div class="dyn-eyebrow">{html.escape(facts['cmp_a_lbl'])}</div>
            <div class="dyn-tier-val muted">{html.escape(facts['cmp_a_val'])}</div>
          </div>
          <div class="dyn-card dyn-tier feat">
            <div class="dyn-eyebrow pop-txt">{html.escape(facts['cmp_b_lbl'])}</div>
            <div class="dyn-tier-val" id="s3-num">{html.escape(facts['cmp_b_val'])}</div>
            <div class="dyn-bar-track"><i class="dyn-bar-fill pop" id="s3-bar-b"></i></div>
            <p class="dyn-sub">{html.escape(_trunc(facts['stat_sub'], 76))}</p>
          </div>
        </div>"""

    # Default: stat_shockwave_hero
    return f"""
    <div class="dyn-shock-wrap" id="s3-card">
      <div class="dyn-shock-bg">{_img(imgs[3], "dyn-cover-img")}</div>
      <div class="dyn-shock-scrim"></div>
      <div class="dyn-ring r1" id="s3-ring-1"></div>
      <div class="dyn-ring r2" id="s3-ring-2"></div>
      <div class="dyn-shock-inner">
        <div class="dyn-eyebrow">{html.escape(facts['stat_label'])}</div>
        <div class="dyn-shock-num" id="s3-num">{html.escape(facts['stat'])}</div>
        <p class="dyn-shock-sub">{html.escape(_trunc(facts['stat_sub'], 90))}</p>
      </div>
    </div>"""


def _render_twist_beat(layout: str, facts: dict[str, Any]) -> str:
    imgs = facts["imgs"]
    stamp_txt = "UNCONFIRMED" if facts["is_rumor"] else facts["catch_lbl"]

    if layout == "twist_stamped_dossier":
        return f"""
        <div class="dyn-dossier-wrap">
          <div class="dyn-card dyn-dos-row" id="s4-left">
            <div class="dyn-eyebrow">+ {html.escape(facts['upside_lbl'])}</div>
            <p class="dyn-lead strong">{html.escape(facts['upside_txt'])}</p>
          </div>
          <div class="dyn-stamp" id="s4-badge">{html.escape(stamp_txt)}</div>
          <div class="dyn-card dyn-dos-row catch" id="s4-right">
            <div class="dyn-eyebrow warn">! {html.escape(facts['catch_lbl'])}</div>
            <p class="dyn-lead">{html.escape(facts['catch_txt'])}</p>
          </div>
        </div>"""

    if layout == "twist_balance_meters":
        return f"""
        <div class="dyn-bal-wrap">
          <div class="dyn-card dyn-bal-card" id="s4-left">
            <div class="dyn-eyebrow">+ {html.escape(facts['upside_lbl'])}</div>
            <p class="dyn-lead strong">{html.escape(facts['upside_txt'])}</p>
            <div class="dyn-bar-track"><i class="dyn-bar-fill pop" id="s4-m1"></i></div>
          </div>
          <div class="dyn-card dyn-bal-card catch" id="s4-right">
            <div class="dyn-eyebrow warn">! {html.escape(facts['catch_lbl'])}</div>
            <p class="dyn-lead">{html.escape(facts['catch_txt'])}</p>
            <div class="dyn-bar-track"><i class="dyn-bar-fill warn" id="s4-m2"></i></div>
          </div>
        </div>"""

    if layout == "twist_quote_spotlight":
        return f"""
        <div class="dyn-card dyn-quote-card" id="s4-left">
          <div class="dyn-quote-media">{_img(imgs[4], "dyn-cover-img")}</div>
          <div class="dyn-quote-body">
            <span class="dyn-pill">{html.escape(facts['upside_lbl'])}</span>
            <p class="dyn-lead strong">{html.escape(facts['upside_txt'])}</p>
            <div class="dyn-quote-divider" id="s4-badge"></div>
            <div class="dyn-eyebrow warn">{html.escape(facts['catch_lbl'])}</div>
            <p class="dyn-lead" id="s4-right">{html.escape(facts['catch_txt'])}</p>
          </div>
        </div>"""

    # Default: twist_versus_split
    return f"""
    <div class="dyn-vs-wrap">
      <div class="dyn-card dyn-vs-box" id="s4-left">
        <div class="dyn-eyebrow">+ {html.escape(facts['upside_lbl'])}</div>
        <p class="dyn-lead strong">{html.escape(facts['upside_txt'])}</p>
      </div>
      <div class="dyn-vs-orb" id="s4-badge">VS</div>
      <div class="dyn-card dyn-vs-box catch" id="s4-right">
        <div class="dyn-eyebrow warn">! {html.escape(facts['catch_lbl'])}</div>
        <p class="dyn-lead">{html.escape(facts['catch_txt'])}</p>
      </div>
    </div>"""


def _render_closer_beat(
    layout: str,
    facts: dict[str, Any],
    beat_spec: dict[str, Any],
    handle: str,
    share_trigger: str = "",
) -> str:
    share_text = share_trigger or "SEND TO A FRIEND ✈️"
    share_ribbon = f'<div class="dyn-share-ribbon" id="s5-share">{html.escape(share_text)}</div>'

    if layout == "interactive_pause_brief":
        specs = beat_spec.get("specs") if isinstance(beat_spec.get("specs"), list) else []
        if not specs:
            specs = [
                {"k": "SOURCE", "v": facts["source"]},
                {"k": "KEY SHIFT", "v": _trunc(facts["setup_text"], 54)},
                {"k": "KEY NUMBER", "v": facts["stat"]},
                {"k": "THE CATCH", "v": _trunc(facts["catch_txt"], 54)},
            ]
        rows = "".join(
            f'<div class="dyn-spec-row" id="s5-row-{i}">'
            f'  <span class="dyn-spec-k">{html.escape(str(s.get("k") or "")[:18])}</span>'
            f'  <span class="dyn-spec-v">{html.escape(_trunc(str(s.get("v") or ""), 58))}</span>'
            f'</div>'
            for i, s in enumerate(specs[:4])
        )
        p_title = str(beat_spec.get("pause_title") or "⏸ PAUSE FOR FULL BRIEF")[:30]
        return f"""
        <div class="dyn-card dyn-closer-card" id="s5-card">
          <div class="dyn-pill">{html.escape(p_title)}</div>
          <div class="dyn-spec-list">{rows}</div>
          {share_ribbon}
          <div class="dyn-handle">{html.escape(handle)} · VERIFIED BRIEF</div>
        </div>"""

    if layout == "interactive_rating_meter":
        ticks = "".join(f'<span class="dyn-tick">{n}</span>' for n in (1, 3, 5, 7, 10))
        return f"""
        <div class="dyn-card dyn-closer-card" id="s5-card">
          <div class="dyn-eyebrow">COMMENT YOUR SCORE (1–10)</div>
          <div class="dyn-closer-q">{html.escape(facts['prompt_q'])}</div>
          <div class="dyn-meter-box">
            <div class="dyn-meter-track">
              <div class="dyn-meter-fill" id="s5-meter"></div>
              <div class="dyn-meter-knob" id="s5-knob">?</div>
            </div>
            <div class="dyn-meter-ticks">{ticks}</div>
          </div>
          <div class="dyn-vrow">
            <div class="dyn-vbtn a" id="s5-va">{html.escape(facts['opt_a'])}</div>
            <div class="dyn-vbtn b" id="s5-vb">{html.escape(facts['opt_b'])}</div>
          </div>
          {share_ribbon}
          <div class="dyn-handle">{html.escape(handle)}</div>
        </div>"""

    if layout == "interactive_real_or_fake":
        return f"""
        <div class="dyn-card dyn-closer-card" id="s5-card">
          <div class="dyn-eyebrow">DETECTIVE VERDICT · COMMENT BELOW</div>
          <div class="dyn-closer-q">{html.escape(facts['prompt_q'])}</div>
          <div class="dyn-verdict-row">
            <div class="dyn-verdict-stamp a" id="s5-va">{html.escape(facts['opt_a'])}</div>
            <div class="dyn-verdict-stamp b" id="s5-vb">{html.escape(facts['opt_b'])}</div>
          </div>
          {share_ribbon}
          <div class="dyn-handle">{html.escape(handle)} · LEAK WATCH</div>
        </div>"""

    if layout == "interactive_predict_poll":
        return f"""
        <div class="dyn-card dyn-closer-card" id="s5-card">
          <div class="dyn-eyebrow">LOCK IN YOUR PREDICTION</div>
          <div class="dyn-closer-q">{html.escape(facts['prompt_q'])}</div>
          <div class="dyn-pred-stack">
            <div class="dyn-pred-opt a" id="s5-va"><span>A</span><strong>{html.escape(facts['opt_a'])}</strong></div>
            <div class="dyn-pred-opt b" id="s5-vb"><span>B</span><strong>{html.escape(facts['opt_b'])}</strong></div>
          </div>
          {share_ribbon}
          <div class="dyn-handle">{html.escape(handle)} · FUTURE WATCH</div>
        </div>"""

    # Default: interactive_ab_battle
    return f"""
    <div class="dyn-card dyn-closer-card" id="s5-card">
      <div class="dyn-eyebrow">DROP YOUR VOTE IN COMMENTS</div>
      <div class="dyn-closer-q">{html.escape(facts['prompt_q'])}</div>
      <div class="dyn-vrow">
        <div class="dyn-vbtn a" id="s5-va">{html.escape(facts['opt_a'])}</div>
        <div class="dyn-vbtn b" id="s5-vb">{html.escape(facts['opt_b'])}</div>
      </div>
      {share_ribbon}
      <div class="dyn-handle">{html.escape(handle)}</div>
    </div>"""


# --------------------------------------------------------------------------- surface & chrome builders
def _surface_background_html(surface: str, facts: dict[str, Any]) -> str:
    imgs = facts["imgs"]
    if surface == "liquid_glass_2026":
        return (
            '<div class="dyn-bg-layer surf-liquid">'
            f'  {_img(imgs[0], "dyn-cover-img liq-bg-blur")}'
            '  <div class="liq-scrim"></div>'
            '  <div class="liq-prism p1" id="bg-orb-1"></div>'
            '  <div class="liq-prism p2" id="bg-orb-2"></div>'
            '</div>'
        )
    if surface == "viral_split_feed":
        return (
            '<div class="dyn-bg-layer surf-viral-split">'
            '  <div class="vs-bg-top"></div>'
            '  <div class="vs-bg-beam" id="bg-orb-1"></div>'
            '  <div class="vs-bg-bot"></div>'
            '</div>'
        )
    if surface == "tactile_zine_grain":
        return (
            '<div class="dyn-bg-layer surf-zine">'
            '  <div class="zine-halftone"></div>'
            '  <div class="zine-tape t1" id="bg-orb-1"></div>'
            '  <div class="zine-tape t2" id="bg-orb-2"></div>'
            '</div>'
        )
    if surface == "blueprint_cad_grid":
        return (
            '<div class="dyn-bg-layer surf-cad">'
            '  <div class="cad-floor"></div>'
            '  <div class="cad-cross tl">+</div><div class="cad-cross tr">+</div>'
            '  <div class="cad-cross bl">+</div><div class="cad-cross br">+</div>'
            '</div>'
        )
    if surface == "volumetric_aurora":
        return (
            '<div class="dyn-bg-layer surf-aurora">'
            '  <div class="aur-orb o1" id="bg-orb-1"></div>'
            '  <div class="aur-orb o2" id="bg-orb-2"></div>'
            f'  <div class="aur-wm">{html.escape(facts["brand"].upper())}</div>'
            '</div>'
        )
    if surface == "cinema_letterbox_bleed":
        return (
            '<div class="dyn-bg-layer surf-cinema">'
            f'  {_img(imgs[0], "dyn-cover-img cin-bg-blur")}'
            '  <div class="cin-scrim"></div>'
            '  <div class="cin-flare" id="bg-orb-1"></div>'
            '  <div class="cin-bar top"></div><div class="cin-bar bot"></div>'
            '</div>'
        )
    if surface == "swiss_colorblock":
        return (
            '<div class="dyn-bg-layer surf-swiss">'
            '  <div class="sw-block a"></div><div class="sw-block b"></div>'
            '</div>'
        )
    if surface == "terminal_matrix_dark":
        return (
            '<div class="dyn-bg-layer surf-term">'
            '  <div class="term-scan"></div>'
            '</div>'
        )
    if surface == "warm_editorial_paper":
        return '<div class="dyn-bg-layer surf-paper"><div class="paper-grid"></div></div>'
    if surface == "frosted_studio_light":
        return (
            '<div class="dyn-bg-layer surf-light">'
            '  <div class="aur-orb o1 light-orb" id="bg-orb-1"></div>'
            '  <div class="aur-orb o2 light-orb" id="bg-orb-2"></div>'
            '</div>'
        )
    return (
        '<div class="dyn-bg-layer surf-obsidian">'
        '  <div class="aur-orb o1" id="bg-orb-1"></div>'
        '  <div class="aur-orb o2" id="bg-orb-2"></div>'
        '</div>'
    )


def _progress_chrome_html(progress_style: str, beat_count: int = 6) -> str:
    if progress_style == "beat_pills":
        pills = "".join(f'<span class="dyn-ppill" id="ppill-{i}"></span>' for i in range(max(1, beat_count)))
        return f'<div class="dyn-prog-pills">{pills}</div>'
    if progress_style == "corner_counter":
        return '<div class="dyn-prog-bar"><i id="dyn-pfill"></i></div>'
    return '<div class="dyn-prog-bar"><i id="dyn-pfill"></i></div>'


def _build_motion_js(bp: dict[str, Any]) -> str:
    motion = bp["motion"]
    beat_layouts = bp["beat_layouts"]
    beat_count = len(beat_layouts)
    dive_indices = list(range(2, max(3, beat_count - 3)))
    stat_idx = max(3, beat_count - 3)
    twist_idx = max(4, beat_count - 2)
    closer_idx = max(5, beat_count - 1)

    if motion == "whip_slide":
        enter_from = "{ opacity: 0, x: 90, scale: 0.96 }"
        enter_to = "{ opacity: 1, x: 0, scale: 1, duration: 0.42, ease: 'power3.out' }"
        exit_to = "{ opacity: 0, x: -75, duration: 0.24, ease: 'power2.in' }"
    elif motion == "depth_zoom":
        enter_from = "{ opacity: 0, scale: 1.09 }"
        enter_to = "{ opacity: 1, scale: 1, duration: 0.48, ease: 'power3.out' }"
        exit_to = "{ opacity: 0, scale: 0.93, duration: 0.24, ease: 'power2.in' }"
    elif motion == "clip_wipe":
        enter_from = "{ opacity: 0, y: 55, clipPath: 'inset(14% 0% 0% 0%)' }"
        enter_to = "{ opacity: 1, y: 0, clipPath: 'inset(0% 0% 0% 0%)', duration: 0.46, ease: 'power3.out' }"
        exit_to = "{ opacity: 0, y: -36, duration: 0.22, ease: 'power2.in' }"
    elif motion == "tilt_3d":
        enter_from = "{ opacity: 0, rotateY: -12, scale: 0.93 }"
        enter_to = "{ opacity: 1, rotateY: 0, scale: 1, duration: 0.50, ease: 'back.out(1.3)' }"
        exit_to = "{ opacity: 0, rotateY: 10, duration: 0.24, ease: 'power2.in' }"
    elif motion == "punch_cut_zoom":
        enter_from = "{ opacity: 0, scale: 1.16 }"
        enter_to = "{ opacity: 1, scale: 1, duration: 0.30, ease: 'expo.out' }"
        exit_to = "{ opacity: 0, scale: 0.90, duration: 0.16, ease: 'power2.in' }"
    elif motion == "kinetic_glitch_snap":
        enter_from = "{ opacity: 0, x: -46, skewX: -6, scale: 1.05 }"
        enter_to = "{ opacity: 1, x: 0, skewX: 0, scale: 1, duration: 0.28, ease: 'back.out(1.6)' }"
        exit_to = "{ opacity: 0, x: 38, skewX: 5, duration: 0.16, ease: 'power2.in' }"
    else:
        enter_from = "{ opacity: 0, y: 42 }"
        enter_to = "{ opacity: 1, y: 0, duration: 0.36, ease: 'power2.out' }"
        exit_to = "{ opacity: 0, y: -24, duration: 0.20, ease: 'power2.in' }"

    dive_anim_js = "\n".join(
        f"""
  // Deep-dive beat {di} sequential stagger
  [0, 1, 2].forEach((idx) => {{
    const item = document.getElementById("s{di}-item-" + idx);
    if (item) {{
      tl.fromTo(item, {{ opacity: 0, y: 34, scale: 0.95 }}, {{ opacity: 1, y: 0, scale: 1, duration: 0.42, ease: "back.out(1.4)" }}, b({di}).start + 0.25 + idx * 0.65);
    }}
  }});
  if (document.getElementById("s{di}-spine")) {{
    tl.to("#s{di}-spine", {{ strokeDashoffset: 0, duration: Math.max(1.2, (b({di}).end - b({di}).start) * 0.7), ease: "power2.out" }}, b({di}).start + 0.2);
  }}"""
        for di in dive_indices
    )

    return f"""
  const beatCount = {beat_count};
  const b = (i) => CFG.beats[i] || {{ start: i * 5, end: (i + 1) * 5 }};

  // Ambient background orb / flare motion
  if (document.getElementById("bg-orb-1")) {{
    tl.to("#bg-orb-1", {{ x: 90, y: 65, scale: 1.15, duration: totalDur, ease: "sine.inOut" }}, 0);
  }}
  if (document.getElementById("bg-orb-2")) {{
    tl.to("#bg-orb-2", {{ x: -80, y: -55, scale: 1.12, duration: totalDur, ease: "sine.inOut" }}, 0);
  }}
  if (document.getElementById("dyn-pfill")) {{
    tl.fromTo("#dyn-pfill", {{ scaleX: 0 }}, {{ scaleX: 1, duration: totalDur, ease: "none" }}, 0);
  }}

  // Beat pills progression
  for (let i = 0; i < beatCount; i++) {{
    const pill = document.getElementById("ppill-" + i);
    if (pill) {{
      tl.to(pill, {{ backgroundColor: CFG.pop, scaleY: 1.4, duration: 0.25 }}, b(i).start);
    }}
  }}

  // Mid-reel interactive viewer prompt (pops in early, pulses mid-video, clears before closer)
  if (document.getElementById("mid-interact-pill")) {{
    tl.fromTo("#mid-interact-pill", {{ opacity: 0, y: -20, scale: 0.9 }}, {{ opacity: 1, y: 0, scale: 1, duration: 0.38, ease: "back.out(1.7)" }}, b(0).start + 0.55);
    tl.to("#mid-interact-pill", {{ scale: 1.06, duration: 0.32, yoyo: true, repeat: 1, ease: "sine.inOut" }}, b({stat_idx}).start + 0.4);
    tl.to("#mid-interact-pill", {{ opacity: 0, y: -14, duration: 0.25 }}, b({closer_idx}).start - 0.15);
  }}

  // Per-scene choreography + 2.5-second pattern-interrupt engine ({motion})
  const flashEl = document.getElementById("viral-flash-cut");
  for (let i = 0; i < beatCount; i++) {{
    const el = document.getElementById("scene-" + i);
    if (!el) continue;
    const st = b(i).start;
    const en = b(i).end;
    const dur = Math.max(1.0, en - st);
    if (i === 0) {{
      tl.set(el, {{ opacity: 1 }}, 0);
      tl.fromTo(el, {{ scale: 1.06 }}, {{ scale: 1.0, duration: 0.38, ease: "expo.out" }}, 0);
    }} else {{
      tl.fromTo(el, {enter_from}, {enter_to}, st);
      if (flashEl) {{
        tl.fromTo(flashEl, {{ opacity: 0.22 }}, {{ opacity: 0, duration: 0.16, ease: "power2.out" }}, st);
      }}
    }}
    // 2.5-second retention pattern interrupt: punch-zoom camera shifts so no static frame exceeds 2.5s
    if (dur >= 3.6) {{
      for (let tOff = 2.4; tOff < dur - 0.9; tOff += 2.5) {{
        const punchScale = (Math.round(tOff) % 2 === 0) ? 1.048 : 1.018;
        tl.to(el, {{ scale: punchScale, duration: 0.22, ease: "power2.out" }}, st + tOff);
        tl.to(el, {{ scale: 1.0, duration: 0.45, ease: "power1.out" }}, st + tOff + 0.24);
      }}
    }}
    if (i < beatCount - 1) {{
      tl.to(el, {exit_to}, Math.max(st + 0.4, en - 0.24));
    }}
  }}

  // Beat 0 accent animations ({beat_layouts[0]})
  if (document.getElementById("s0-img")) {{
    tl.fromTo("#s0-img", {{ scale: 1.12 }}, {{ scale: 1.0, duration: Math.max(1.2, b(0).end - b(0).start), ease: "power1.out" }}, b(0).start);
  }}
  if (document.getElementById("s0-pop")) {{
    tl.fromTo("#s0-pop", {{ opacity: 0, scale: 0.72, y: 20 }}, {{ opacity: 1, scale: 1, y: 0, duration: 0.48, ease: "back.out(1.8)" }}, b(0).start + 0.35);
  }}
  if (document.getElementById("s0-rig")) {{
    tl.fromTo("#s0-rig", {{ rotateX: 8, rotateY: -8, scale: 0.92 }}, {{ rotateX: 0, rotateY: 2, scale: 1.02, duration: Math.max(1.5, b(0).end - b(0).start), ease: "power2.out" }}, b(0).start);
  }}

  // Beat 1 accent animations ({beat_layouts[1]})
  if (document.getElementById("s1-accent")) {{
    tl.fromTo("#s1-accent", {{ opacity: 0.4, scaleX: 0.2 }}, {{ opacity: 1, scaleX: 1, duration: 0.65, ease: "power3.out" }}, b(1).start + 0.25);
  }}
{dive_anim_js}

  // Data-viz animations (beat {stat_idx})
  if (document.getElementById("s3-num")) {{
    tl.fromTo("#s3-num", {{ opacity: 0, scale: 0.6 }}, {{ opacity: 1, scale: 1, duration: 0.52, ease: "back.out(2.0)" }}, b({stat_idx}).start + 0.2);
  }}
  if (document.getElementById("s3-arc")) {{
    const targetOffset = Math.round(594 * (1 - Math.min(0.96, Math.max(0.45, CFG.cmpBPct || 0.84))));
    tl.to("#s3-arc", {{ strokeDashoffset: targetOffset, duration: 1.25, ease: "power3.out" }}, b({stat_idx}).start + 0.25);
  }}
  if (document.getElementById("s3-bar-a")) {{
    tl.fromTo("#s3-bar-a", {{ scaleX: 0 }}, {{ scaleX: CFG.cmpAPct || 0.4, duration: 0.8, ease: "power2.out" }}, b({stat_idx}).start + 0.3);
  }}
  if (document.getElementById("s3-bar-b")) {{
    tl.fromTo("#s3-bar-b", {{ scaleX: 0 }}, {{ scaleX: CFG.cmpBPct || 0.95, duration: 1.0, ease: "power3.out" }}, b({stat_idx}).start + 0.55);
  }}
  if (document.getElementById("s3-ring-1")) {{
    tl.fromTo("#s3-ring-1", {{ scale: 0.4, opacity: 0.75 }}, {{ scale: 1.55, opacity: 0, duration: 1.3, ease: "power2.out" }}, b({stat_idx}).start + 0.25);
  }}
  if (document.getElementById("s3-ring-2")) {{
    tl.fromTo("#s3-ring-2", {{ scale: 0.4, opacity: 0.55 }}, {{ scale: 1.85, opacity: 0, duration: 1.5, ease: "power2.out" }}, b({stat_idx}).start + 0.55);
  }}

  // Contrast / twist animations (beat {twist_idx})
  if (document.getElementById("s4-left")) {{
    tl.fromTo("#s4-left", {{ opacity: 0, x: -42 }}, {{ opacity: 1, x: 0, duration: 0.44, ease: "power3.out" }}, b({twist_idx}).start + 0.15);
  }}
  if (document.getElementById("s4-right")) {{
    tl.fromTo("#s4-right", {{ opacity: 0, x: 42 }}, {{ opacity: 1, x: 0, duration: 0.44, ease: "power3.out" }}, b({twist_idx}).start + 0.45);
  }}
  if (document.getElementById("s4-badge")) {{
    tl.fromTo("#s4-badge", {{ opacity: 0, scale: 1.6, rotate: -14 }}, {{ opacity: 1, scale: 1, rotate: -6, duration: 0.42, ease: "back.out(2.2)" }}, b({twist_idx}).start + 0.65);
  }}
  if (document.getElementById("s4-m1")) {{
    tl.fromTo("#s4-m1", {{ scaleX: 0 }}, {{ scaleX: 0.86, duration: 0.75, ease: "power2.out" }}, b({twist_idx}).start + 0.4);
  }}
  if (document.getElementById("s4-m2")) {{
    tl.fromTo("#s4-m2", {{ scaleX: 0 }}, {{ scaleX: 0.62, duration: 0.75, ease: "power2.out" }}, b({twist_idx}).start + 0.7);
  }}

  // Interactive closer animations (beat {closer_idx})
  if (document.getElementById("s5-va")) {{
    tl.fromTo("#s5-va", {{ opacity: 0, y: 26, scale: 0.9 }}, {{ opacity: 1, y: 0, scale: 1, duration: 0.4, ease: "back.out(1.8)" }}, b({closer_idx}).start + 0.3);
    tl.to("#s5-va", {{ scale: 1.05, duration: 0.35, yoyo: true, repeat: 1, ease: "sine.inOut" }}, b({closer_idx}).start + 1.3);
  }}
  if (document.getElementById("s5-vb")) {{
    tl.fromTo("#s5-vb", {{ opacity: 0, y: 26, scale: 0.9 }}, {{ opacity: 1, y: 0, scale: 1, duration: 0.4, ease: "back.out(1.8)" }}, b({closer_idx}).start + 0.5);
    tl.to("#s5-vb", {{ scale: 1.05, duration: 0.35, yoyo: true, repeat: 1, ease: "sine.inOut" }}, b({closer_idx}).start + 2.0);
  }}
  if (document.getElementById("s5-meter")) {{
    tl.fromTo("#s5-meter", {{ scaleX: 0 }}, {{ scaleX: 0.78, duration: 1.1, ease: "power2.out" }}, b({closer_idx}).start + 0.35);
  }}
  if (document.getElementById("s5-knob")) {{
    tl.fromTo("#s5-knob", {{ left: "6%" }}, {{ left: "78%", duration: 1.1, ease: "power2.out" }}, b({closer_idx}).start + 0.35);
  }}
  [0, 1, 2, 3].forEach((idx) => {{
    const row = document.getElementById("s5-row-" + idx);
    if (row) {{
      tl.fromTo(row, {{ opacity: 0, x: -24 }}, {{ opacity: 1, x: 0, duration: 0.34, ease: "power2.out" }}, b({closer_idx}).start + 0.25 + idx * 0.25);
    }}
  }});
  if (document.getElementById("s5-share")) {{
    tl.fromTo("#s5-share", {{ opacity: 0, y: 18, scale: 0.92 }}, {{ opacity: 1, y: 0, scale: 1, duration: 0.42, ease: "back.out(1.8)" }}, b({closer_idx}).start + 0.72);
    tl.to("#s5-share", {{ scale: 1.05, duration: 0.34, yoyo: true, repeat: 1, ease: "sine.inOut" }}, b({closer_idx}).start + 1.85);
  }}
"""


def _build_dynamic_css(bp: dict[str, Any]) -> str:
    display_font, body_font, mono_font = TYPOGRAPHY_PAIRINGS[bp["typography"]]
    is_light = bp["is_light"]
    surface = bp["surface"]
    accent = bp["accent_treatment"]
    stage_top = "220px" if bp["captions_at_bottom"] else "430px"
    stage_bot = "380px" if bp["captions_at_bottom"] else "195px"

    if is_light:
        bg_hex = "#f5efe2" if surface in {"warm_editorial_paper", "tactile_zine_grain"} else "#eef2f7"
        fg_hex = "#11141c"
        fg_muted = "#475569"
        card_bg = "rgba(255, 255, 255, 0.90)"
        card_border = "rgba(17, 20, 28, 0.16)"
        pill_bg = "#11141c"
        pill_fg = "#ffffff"
    else:
        bg_hex = "#040a16" if surface == "blueprint_cad_grid" else ("#080b10" if surface == "terminal_matrix_dark" else "#0a0d16")
        fg_hex = "#f8fafc"
        fg_muted = "rgba(226, 232, 240, 0.74)"
        card_bg = "rgba(18, 24, 40, 0.62)" if surface == "liquid_glass_2026" else "rgba(15, 21, 35, 0.84)"
        card_border = "rgba(255, 255, 255, 0.24)" if surface == "liquid_glass_2026" else "rgba(255, 255, 255, 0.14)"
        pill_bg = "rgba(var(--pop-rgb), 0.18)"
        pill_fg = "#ffffff"

    if accent == "brutalist_offset":
        card_radius = "4px"
        card_shadow = "10px 10px 0px rgba(var(--pop-rgb), 0.85)"
        card_bwidth = "3px"
    elif accent == "editorial_rule":
        card_radius = "14px"
        card_shadow = "0 18px 46px rgba(0, 0, 0, 0.26)"
        card_bwidth = "2px"
    else:
        card_radius = "26px"
        card_shadow = "0 24px 64px rgba(0, 0, 0, 0.42), 0 0 0 1px rgba(var(--pop-rgb), 0.18)"
        card_bwidth = "1.5px"

    return f"""
  {DEVICE_MOCKUP_CSS}
  :root {{
    --dyn-bg: {bg_hex};
    --dyn-fg: {fg_hex};
    --dyn-muted: {fg_muted};
    --card-bg: {card_bg};
    --card-border: {card_border};
    --pill-bg: {pill_bg};
    --pill-fg: {pill_fg};
    --disp-font: {display_font};
    --body-font: {body_font};
    --mono-font: {mono_font};
    --card-radius: {card_radius};
    --card-shadow: {card_shadow};
    --card-bw: {card_bwidth};
  }}
  .dyn-world {{
    position: relative; width: 1080px; height: 1920px; overflow: hidden;
    background: var(--dyn-bg); color: var(--dyn-fg); font-family: var(--body-font);
    perspective: 1400px;
  }}
  .dyn-flash-cut {{
    position: absolute; inset: 0; z-index: 99; pointer-events: none;
    background: radial-gradient(circle at 50% 40%, #ffffff, rgba(var(--pop-rgb), 0.85));
    opacity: 0; mix-blend-mode: screen;
  }}
  .dyn-bg-layer {{ position: absolute; inset: 0; pointer-events: none; z-index: 1; overflow: hidden; }}
  .surf-obsidian {{ background: radial-gradient(circle at 22% 18%, rgba(var(--pop-rgb), 0.22), transparent 52%), #080b14; }}
  .surf-aurora {{ background: radial-gradient(circle at 50% 45%, rgba(var(--pop-rgb), 0.30), #060913 70%); }}
  .surf-paper {{ background: #f4efe6; }}
  .paper-grid {{ position: absolute; inset: 0; background-image: radial-gradient(rgba(17,20,28,0.09) 1.5px, transparent 1.5px); background-size: 32px 32px; }}
  .surf-light {{ background: linear-gradient(160deg, #f6f8fc 0%, #e7edf6 100%); }}
  .surf-cad {{ background: #040a16; background-image: linear-gradient(rgba(56,189,248,0.09) 1px, transparent 1px), linear-gradient(90deg, rgba(56,189,248,0.09) 1px, transparent 1px); background-size: 64px 64px; }}
  .cad-floor {{ position: absolute; left: -120px; right: -120px; bottom: -160px; height: 640px; background-image: linear-gradient(rgba(56,189,248,0.18) 1px, transparent 1px), linear-gradient(90deg, rgba(56,189,248,0.18) 1px, transparent 1px); background-size: 72px 72px; transform: perspective(500px) rotateX(62deg); }}
  .cad-cross {{ position: absolute; font-family: var(--mono-font); font-size: 26px; color: rgba(56,189,248,0.45); }}
  .cad-cross.tl {{ top: 96px; left: 48px; }} .cad-cross.tr {{ top: 96px; right: 48px; }}
  .cad-cross.bl {{ bottom: 140px; left: 48px; }} .cad-cross.br {{ bottom: 140px; right: 48px; }}
  .surf-swiss {{ background: #0b0e17; }}
  .sw-block.a {{ position: absolute; top: 0; left: 0; width: 100%; height: 42%; background: rgba(var(--pop-rgb), 0.18); }}
  .sw-block.b {{ position: absolute; bottom: 0; right: 0; width: 46%; height: 58%; background: rgba(var(--wash-rgb), 0.14); }}
  .surf-term {{ background: #070a0f; }}
  .term-scan {{ position: absolute; inset: 0; background: repeating-linear-gradient(0deg, rgba(255,255,255,0.025) 0 2px, transparent 2px 6px); }}
  .cin-bg-blur {{ filter: blur(28px) brightness(0.32); transform: scale(1.12); }}
  .cin-scrim {{ position: absolute; inset: 0; background: linear-gradient(180deg, rgba(0,0,0,0.68), rgba(0,0,0,0.45) 45%, rgba(0,0,0,0.86)); }}
  .cin-flare {{ position: absolute; top: 28%; left: -10%; width: 120%; height: 14px; background: linear-gradient(90deg, transparent, rgba(var(--pop-rgb), 0.65), transparent); filter: blur(12px); }}
  .cin-bar {{ position: absolute; left: 0; right: 0; height: 92px; background: #000000; z-index: 60; }}
  .cin-bar.top {{ top: 0; }} .cin-bar.bot {{ bottom: 0; }}
  /* 2026 Viral Surfaces: Apple Liquid Glass, Split Feed, Tactile Zine */
  .surf-liquid {{ background: #060914; }}
  .liq-bg-blur {{ filter: blur(42px) saturate(1.65) brightness(0.42); transform: scale(1.18); }}
  .liq-scrim {{ position: absolute; inset: 0; background: radial-gradient(circle at 24% 20%, rgba(var(--pop-rgb), 0.28), transparent 55%), linear-gradient(180deg, rgba(5,8,18,0.48), rgba(5,8,18,0.82)); }}
  .liq-prism {{ position: absolute; border-radius: 42%; border: 2px solid rgba(255,255,255,0.20); background: linear-gradient(135deg, rgba(255,255,255,0.12), rgba(var(--pop-rgb), 0.14)); backdrop-filter: blur(24px); }}
  .liq-prism.p1 {{ width: 520px; height: 520px; top: -110px; right: -120px; transform: rotate(22deg); }}
  .liq-prism.p2 {{ width: 480px; height: 480px; bottom: -140px; left: -130px; transform: rotate(-18deg); }}
  .surf-viral-split {{ background: #06080f; }}
  .vs-bg-top {{ position: absolute; top: 0; left: 0; right: 0; height: 48%; background: linear-gradient(180deg, rgba(var(--pop-rgb), 0.22), transparent); }}
  .vs-bg-beam {{ position: absolute; top: 47%; left: -10%; width: 120%; height: 6px; background: linear-gradient(90deg, transparent, var(--pop), transparent); box-shadow: 0 0 28px rgba(var(--pop-rgb), 0.75); }}
  .vs-bg-bot {{ position: absolute; bottom: 0; left: 0; right: 0; height: 52%; background: #070910; }}
  .surf-zine {{ background: #f5efe2; }}
  .zine-halftone {{ position: absolute; inset: 0; background-image: radial-gradient(rgba(15,17,22,0.14) 2px, transparent 2px); background-size: 22px 22px; }}
  .zine-tape {{ position: absolute; height: 54px; width: 420px; background: rgba(var(--pop-rgb), 0.28); border: 2px solid rgba(15,17,22,0.22); }}
  .zine-tape.t1 {{ top: 72px; right: -80px; transform: rotate(12deg); }}
  .zine-tape.t2 {{ bottom: 130px; left: -90px; transform: rotate(-9deg); }}
  .aur-orb {{ position: absolute; border-radius: 50%; filter: blur(95px); opacity: 0.45; }}
  .aur-orb.o1 {{ width: 680px; height: 680px; top: -120px; left: -120px; background: var(--pop); }}
  .aur-orb.o2 {{ width: 620px; height: 620px; bottom: -100px; right: -120px; background: rgb(var(--wash-rgb)); }}
  .aur-orb.light-orb {{ opacity: 0.22; }}
  .aur-wm {{ position: absolute; top: 44%; left: 50%; transform: translate(-50%, -50%); font-family: var(--disp-font); font-size: 210px; font-weight: 900; color: rgba(255,255,255,0.06); white-space: nowrap; letter-spacing: -0.03em; }}

  /* Top chrome + mid-reel interactive viewer pill */
  .dyn-prog-bar {{ position: absolute; top: 82px; left: 56px; right: 56px; height: 8px; border-radius: 99px; background: var(--card-border); z-index: 98; overflow: hidden; }}
  .dyn-prog-bar i {{ display: block; width: 100%; height: 100%; background: var(--pop); transform-origin: left center; }}
  .dyn-prog-pills {{ position: absolute; top: 80px; left: 56px; right: 56px; display: flex; gap: 10px; z-index: 98; }}
  .dyn-ppill {{ flex: 1; height: 8px; border-radius: 99px; background: var(--card-border); }}
  .dyn-mid-pill {{
    position: absolute; top: 118px; left: 56px; z-index: 96;
    display: inline-flex; align-items: center; gap: 12px;
    padding: 12px 24px; border-radius: 999px;
    background: var(--pill-bg); color: var(--pill-fg);
    border: 1.5px solid rgba(var(--pop-rgb), 0.55);
    font-family: var(--mono-font); font-size: 20px; font-weight: 800; letter-spacing: 0.10em;
    box-shadow: 0 12px 28px rgba(0,0,0,0.28); opacity: 0;
  }}
  .dyn-mid-dot {{ width: 12px; height: 12px; border-radius: 50%; background: var(--pop); }}

  /* Main dynamic stage (safely avoids top/bottom captions & IG right icons) */
  .dyn-stage {{
    position: absolute; top: {stage_top}; bottom: {stage_bot};
    left: 56px; right: 112px; z-index: 20;
  }}
  .dyn-scene {{
    position: absolute; inset: 0; opacity: 0;
    display: flex; flex-direction: column; justify-content: center;
  }}
  .dyn-card {{
    background: var(--card-bg); border: var(--card-bw) solid var(--card-border);
    border-radius: var(--card-radius); box-shadow: var(--card-shadow);
    backdrop-filter: blur(22px) saturate(140%); padding: 34px;
  }}
  .dyn-cover-img {{ width: 100%; height: 100%; object-fit: cover; display: block; }}
  .dyn-cover-scrim {{ position: absolute; inset: 0; background: linear-gradient(180deg, rgba(0,0,0,0.22), rgba(0,0,0,0.78)); }}
  .dyn-eyebrow {{ font-family: var(--mono-font); font-size: 18px; font-weight: 800; letter-spacing: 0.14em; color: var(--pop); text-transform: uppercase; margin-bottom: 12px; }}
  .dyn-eyebrow.warn {{ color: #f59e0b; }}
  .dyn-pill {{ display: inline-block; padding: 8px 18px; border-radius: 999px; background: var(--pop); color: var(--on-pop); font-family: var(--mono-font); font-size: 17px; font-weight: 900; letter-spacing: 0.12em; text-transform: uppercase; }}
  .dyn-mono-tag {{ display: inline-flex; align-items: center; justify-content: center; width: 46px; height: 46px; border-radius: 12px; background: var(--pop); color: var(--on-pop); font-family: var(--mono-font); font-size: 20px; font-weight: 900; flex: 0 0 46px; }}
  .dyn-h1 {{ font-family: var(--disp-font); font-size: 56px; font-weight: 900; line-height: 1.06; color: var(--dyn-fg); }}
  .dyn-section-h {{ font-family: var(--disp-font); font-size: 46px; font-weight: 900; line-height: 1.08; margin-bottom: 24px; color: var(--dyn-fg); }}
  .dyn-lead {{ font-size: 31px; font-weight: 600; line-height: 1.32; color: var(--dyn-fg); }}
  .dyn-lead.strong {{ font-weight: 800; }}
  .dyn-sub {{ font-size: 25px; font-weight: 600; line-height: 1.35; color: var(--dyn-muted); margin-top: 12px; }}
  .pop-txt {{ color: var(--pop); }}

  /* Hero variants (including 2026 Viral Split & Kinetic Slam) */
  .dyn-flash-badge {{
    display: inline-flex; align-items: center; gap: 10px;
    padding: 12px 24px; border-radius: 999px;
    background: var(--pop); color: var(--on-pop);
    font-family: var(--mono-font); font-size: 21px; font-weight: 900; letter-spacing: 0.12em;
    box-shadow: 0 12px 32px rgba(var(--pop-rgb), 0.55);
  }}
  .dyn-viral-split {{
    height: 100%; display: flex; flex-direction: column; overflow: hidden;
    border-radius: var(--card-radius); border: var(--card-bw) solid var(--card-border);
    background: var(--card-bg); box-shadow: var(--card-shadow);
  }}
  .dyn-vs-media {{ position: relative; flex: 1 1 54%; overflow: hidden; }}
  .dyn-vs-scrim {{ position: absolute; inset: 0; background: linear-gradient(180deg, rgba(0,0,0,0.34), transparent 45%, rgba(0,0,0,0.72)); }}
  .dyn-vs-media .dyn-flash-badge {{ position: absolute; top: 24px; left: 24px; z-index: 4; }}
  .dyn-vs-stat-chip {{ position: absolute; right: 24px; bottom: 20px; z-index: 4; padding: 10px 22px; border-radius: 14px; background: rgba(7,10,18,0.86); border: 2px solid var(--pop); color: #ffffff; font-family: var(--disp-font); font-size: 34px; font-weight: 900; }}
  .dyn-vs-copy {{ flex: 1 1 46%; padding: 30px 32px; display: flex; flex-direction: column; justify-content: center; }}
  .dyn-kinetic-a {{ font-family: var(--disp-font); font-size: 58px; font-weight: 900; line-height: 1.02; color: var(--dyn-fg); }}
  .dyn-kinetic-b {{ font-family: var(--disp-font); font-size: 58px; font-weight: 900; line-height: 1.02; color: var(--pop); }}
  .dyn-kinetic-hero {{
    position: relative; height: 100%; border-radius: var(--card-radius); overflow: hidden;
    border: var(--card-bw) solid rgba(var(--pop-rgb), 0.45); box-shadow: var(--card-shadow);
  }}
  .dyn-kinetic-scrim {{ position: absolute; inset: 0; background: linear-gradient(180deg, rgba(0,0,0,0.52) 0%, rgba(0,0,0,0.68) 55%, rgba(0,0,0,0.94) 100%); }}
  .dyn-kinetic-top {{ position: absolute; top: 34px; left: 34px; z-index: 5; }}
  .dyn-kinetic-center {{ position: absolute; left: 34px; right: 34px; bottom: 48px; z-index: 5; display: flex; flex-direction: column; gap: 8px; }}
  .dyn-slam-line {{ font-family: var(--disp-font); font-size: 76px; font-weight: 900; line-height: 0.98; letter-spacing: -0.01em; }}
  .dyn-slam-line.a {{ color: #ffffff; text-shadow: 0 10px 30px rgba(0,0,0,0.90); }}
  .dyn-slam-line.b {{ color: var(--pop); text-shadow: 0 0 36px rgba(var(--pop-rgb), 0.65), 0 10px 30px rgba(0,0,0,0.92); }}
  .dyn-slam-stat {{ margin-top: 14px; display: inline-block; align-self: flex-start; padding: 10px 20px; border-radius: 12px; background: rgba(255,255,255,0.12); backdrop-filter: blur(16px); border: 1.5px solid rgba(255,255,255,0.22); font-family: var(--mono-font); font-size: 20px; font-weight: 900; color: #ffffff; }}
  .dyn-poster-hero {{ position: relative; height: 100%; border-radius: var(--card-radius); overflow: hidden; border: var(--card-bw) solid var(--card-border); box-shadow: var(--card-shadow); }}
  .dyn-poster-scrim {{ position: absolute; inset: 0; background: linear-gradient(180deg, rgba(0,0,0,0.18) 0%, rgba(0,0,0,0.88) 88%); }}
  .dyn-poster-stack {{ position: absolute; left: 38px; right: 38px; bottom: 44px; z-index: 4; }}
  .dyn-poster-a {{ font-family: var(--disp-font); font-size: 68px; font-weight: 900; line-height: 1.02; color: #ffffff; }}
  .dyn-poster-b {{ font-family: var(--disp-font); font-size: 68px; font-weight: 900; line-height: 1.02; color: var(--pop); }}
  .dyn-mag-card {{ background: var(--card-bg); border: var(--card-bw) solid var(--card-border); border-radius: var(--card-radius); overflow: hidden; box-shadow: var(--card-shadow); }}
  .dyn-mag-top {{ display: flex; justify-content: space-between; padding: 18px 28px; font-family: var(--mono-font); font-size: 16px; font-weight: 800; border-bottom: 1.5px solid var(--card-border); }}
  .dyn-mag-photo {{ position: relative; height: 500px; overflow: hidden; }}
  .dyn-stat-chip {{ position: absolute; right: 24px; bottom: 24px; padding: 12px 24px; border-radius: 14px; background: var(--pop); color: var(--on-pop); font-family: var(--disp-font); font-size: 36px; font-weight: 900; }}
  .dyn-mag-body {{ padding: 30px; }}
  .dyn-ticker-hero {{ display: flex; flex-direction: column; gap: 22px; }}
  .dyn-ticker-bar {{ display: flex; align-items: center; gap: 14px; padding: 14px 24px; border-radius: 14px; background: var(--pop); color: var(--on-pop); font-family: var(--mono-font); font-size: 20px; font-weight: 900; }}
  .dyn-live-dot {{ width: 14px; height: 14px; border-radius: 50%; background: var(--on-pop); }}
  .dyn-ticker-media {{ position: relative; height: 470px; border-radius: var(--card-radius); overflow: hidden; border: var(--card-bw) solid var(--card-border); }}
  .dyn-diag-slash {{ position: absolute; right: -40px; bottom: -40px; width: 220px; height: 220px; background: var(--pop); transform: rotate(28deg); opacity: 0.35; }}
  .dyn-hero-device {{ display: flex; align-items: center; justify-content: center; transform: scale(0.92); }}
  .dyn-mb-screen {{ position: relative; width: 100%; height: 100%; overflow: hidden; }}
  .dyn-mb-copy {{ position: absolute; left: 26px; right: 26px; bottom: 26px; z-index: 4; }}
  .dyn-mb-h1 {{ font-family: var(--disp-font); font-size: 34px; font-weight: 900; color: #fff; margin-top: 10px; line-height: 1.08; }}
  .dyn-pop-badge {{ position: absolute; top: 22px; right: 22px; z-index: 6; display: flex; align-items: center; gap: 12px; padding: 10px 18px; border-radius: 16px; background: #fff; color: #0c101a; font-family: var(--disp-font); font-size: 28px; font-weight: 900; }}
  .dyn-hero-phone {{ position: relative; display: flex; align-items: center; justify-content: center; transform: scale(0.84); }}
  .dyn-bg-giant {{ position: absolute; font-family: var(--disp-font); font-size: 190px; font-weight: 900; color: rgba(var(--pop-rgb), 0.16); white-space: nowrap; z-index: 0; }}
  .dyn-ip-lock {{ position: relative; width: 100%; height: 100%; padding: 84px 24px 28px; display: flex; flex-direction: column; align-items: center; color: #fff; }}
  .dyn-ip-lock .dyn-cover-img {{ position: absolute; inset: 0; z-index: 0; }}
  .dyn-ip-time {{ position: relative; z-index: 3; font-size: 74px; font-weight: 800; line-height: 1; }}
  .dyn-ip-date {{ position: relative; z-index: 3; font-size: 20px; opacity: 0.85; margin-top: 6px; }}
  .dyn-ip-notif {{ position: relative; z-index: 4; margin-top: auto; width: 100%; display: flex; gap: 14px; padding: 18px; border-radius: 22px; background: rgba(15,20,32,0.88); backdrop-filter: blur(14px); border: 1px solid rgba(255,255,255,0.18); }}
  .dyn-ip-notif strong {{ font-size: 16px; color: var(--pop); display: block; }}
  .dyn-ip-notif p {{ font-size: 19px; font-weight: 700; color: #fff; margin-top: 4px; line-height: 1.25; }}

  /* Setup variants */
  .dyn-ui-win {{ padding: 26px; display: flex; flex-direction: column; gap: 20px; }}
  .dyn-win-bar {{ display: flex; align-items: center; justify-content: space-between; font-family: var(--mono-font); font-size: 17px; font-weight: 700; color: var(--dyn-muted); }}
  .dyn-dots {{ display: flex; gap: 8px; }}
  .dyn-dots i {{ width: 13px; height: 13px; border-radius: 50%; display: block; }}
  .dyn-dots .r {{ background: #ef4444; }} .dyn-dots .y {{ background: #f59e0b; }} .dyn-dots .g {{ background: #22c55e; }}
  .dyn-ui-photo {{ height: 320px; border-radius: 16px; overflow: hidden; }}
  .dyn-ui-toggle-row {{ display: flex; align-items: center; justify-content: space-between; gap: 16px; padding: 20px 22px; border-radius: 16px; border: 1.5px solid var(--card-border); }}
  .dyn-ui-lbl {{ font-size: 26px; font-weight: 800; }}
  .dyn-switch {{ width: 88px; height: 48px; border-radius: 99px; padding: 5px; display: flex; align-items: center; background: #475569; }}
  .dyn-switch.on {{ background: var(--pop); justify-content: flex-end; }}
  .dyn-knob {{ width: 38px; height: 38px; border-radius: 50%; background: #ffffff; }}
  .dyn-ui-states {{ display: flex; align-items: center; gap: 16px; font-family: var(--mono-font); font-size: 18px; font-weight: 800; }}
  .dyn-ui-states .muted {{ color: var(--dyn-muted); }} .dyn-ui-states .active {{ color: var(--pop); }}
  .dyn-timeline {{ display: flex; flex-direction: column; gap: 22px; }}
  .dyn-tl-box.muted-box {{ opacity: 0.78; }}
  .dyn-tl-box.focus-box {{ border-color: var(--pop); }}
  .dyn-tl-arrow {{ text-align: center; font-size: 46px; font-weight: 900; color: var(--pop); line-height: 1; }}
  .dyn-clip-card {{ display: flex; flex-direction: column; gap: 22px; }}
  .dyn-clip-top {{ display: flex; align-items: center; justify-content: space-between; }}
  .dyn-clip-media {{ height: 390px; border-radius: 16px; overflow: hidden; }}
  .dyn-hl-wrap {{ position: relative; padding: 14px 18px; }}
  .dyn-hl-bar {{ position: absolute; left: 0; right: 0; top: 0; bottom: 0; background: rgba(var(--pop-rgb), 0.18); border-left: 6px solid var(--pop); transform-origin: left center; }}
  .dyn-clip-quote {{ position: relative; z-index: 2; font-size: 32px; font-weight: 800; line-height: 1.28; }}
  .dyn-split-setup {{ display: flex; flex-direction: column; gap: 24px; }}
  .dyn-split-media {{ height: 470px; border-radius: var(--card-radius); overflow: hidden; border: var(--card-bw) solid var(--card-border); clip-path: polygon(0 0, 100% 0, 100% 90%, 0 100%); }}

  /* Deep-dive variants */
  .dyn-nodes-stage {{ position: relative; display: flex; gap: 24px; }}
  .dyn-spine-svg {{ width: 40px; flex: 0 0 40px; height: 520px; }}
  .dyn-node-list {{ flex: 1; display: flex; flex-direction: column; gap: 22px; }}
  .dyn-node-item {{ background: var(--card-bg); border: var(--card-bw) solid var(--card-border); border-radius: var(--card-radius); padding: 26px; display: flex; gap: 20px; align-items: flex-start; }}
  .dyn-node-num {{ font-family: var(--mono-font); font-size: 24px; font-weight: 900; color: var(--pop); }}
  .dyn-node-item p {{ font-size: 28px; font-weight: 700; line-height: 1.28; }}
  .dyn-bento-grid {{ display: grid; grid-template-columns: 1fr 1fr; gap: 20px; }}
  .dyn-bento-wide {{ grid-column: 1 / -1; }}
  .dyn-bento-sq.accent-card {{ border-color: var(--pop); }}
  .dyn-bento-p {{ font-size: 26px; font-weight: 700; line-height: 1.3; }}
  .dyn-notif-stack {{ display: flex; flex-direction: column; gap: 22px; }}
  .dyn-notif-card {{ display: flex; gap: 20px; align-items: flex-start; padding: 26px; }}
  .dyn-notif-p {{ font-size: 27px; font-weight: 700; line-height: 1.28; }}
  .dyn-film-track {{ display: flex; flex-direction: column; gap: 20px; }}
  .dyn-film-card {{ padding: 18px; display: flex; gap: 20px; align-items: center; }}
  .dyn-film-img {{ width: 200px; height: 155px; border-radius: 14px; overflow: hidden; flex: 0 0 200px; }}
  .dyn-film-meta p {{ font-size: 25px; font-weight: 700; line-height: 1.26; margin-top: 6px; }}

  /* Data-viz / Stat variants */
  .dyn-gauge-card {{ text-align: center; display: flex; flex-direction: column; align-items: center; gap: 20px; }}
  .dyn-gauge-box {{ position: relative; width: 340px; height: 320px; display: flex; align-items: center; justify-content: center; }}
  .dyn-gauge-svg {{ width: 320px; height: 320px; }}
  .dyn-gauge-val {{ position: absolute; font-family: var(--disp-font); font-size: 72px; font-weight: 900; color: var(--dyn-fg); }}
  .dyn-bars-card {{ display: flex; flex-direction: column; gap: 26px; }}
  .dyn-bar-group {{ display: flex; flex-direction: column; gap: 26px; }}
  .dyn-bar-hdr {{ display: flex; justify-content: space-between; font-family: var(--mono-font); font-size: 22px; font-weight: 800; margin-bottom: 10px; }}
  .dyn-bar-track {{ width: 100%; height: 26px; border-radius: 99px; background: var(--card-border); overflow: hidden; }}
  .dyn-bar-fill {{ display: block; width: 100%; height: 100%; border-radius: 99px; transform-origin: left center; }}
  .dyn-bar-fill.muted {{ background: #64748b; }} .dyn-bar-fill.pop {{ background: var(--pop); }} .dyn-bar-fill.warn {{ background: #f59e0b; }}
  .dyn-stat-split {{ display: flex; flex-direction: column; gap: 22px; }}
  .dyn-tier.feat {{ border-color: var(--pop); }}
  .dyn-tier-val {{ font-family: var(--disp-font); font-size: 70px; font-weight: 900; line-height: 1.05; margin-bottom: 14px; }}
  .dyn-tier-val.muted {{ font-size: 48px; color: var(--dyn-muted); }}
  .dyn-shock-wrap {{ position: relative; height: 82%; border-radius: var(--card-radius); overflow: hidden; display: flex; align-items: center; justify-content: center; text-align: center; border: var(--card-bw) solid var(--card-border); }}
  .dyn-shock-bg {{ position: absolute; inset: 0; }}
  .dyn-shock-scrim {{ position: absolute; inset: 0; background: rgba(7,10,18,0.74); }}
  .dyn-ring {{ position: absolute; width: 320px; height: 320px; border-radius: 50%; border: 4px solid var(--pop); pointer-events: none; }}
  .dyn-shock-inner {{ position: relative; z-index: 4; padding: 36px; }}
  .dyn-shock-num {{ font-family: var(--disp-font); font-size: 112px; font-weight: 900; line-height: 1; color: #ffffff; text-shadow: 0 0 40px rgba(var(--pop-rgb), 0.75); }}
  .dyn-shock-sub {{ font-size: 29px; font-weight: 700; color: rgba(255,255,255,0.92); margin-top: 18px; line-height: 1.3; }}

  /* Twist / Contrast variants */
  .dyn-vs-wrap, .dyn-dossier-wrap, .dyn-bal-wrap {{ position: relative; display: flex; flex-direction: column; gap: 24px; }}
  .dyn-vs-box.catch, .dyn-dos-row.catch, .dyn-bal-card.catch {{ border-color: rgba(245, 158, 11, 0.55); }}
  .dyn-vs-orb {{ align-self: center; width: 78px; height: 78px; border-radius: 50%; background: var(--pop); color: var(--on-pop); display: flex; align-items: center; justify-content: center; font-family: var(--disp-font); font-size: 32px; font-weight: 900; margin: -12px 0; z-index: 4; }}
  .dyn-stamp {{ align-self: flex-end; padding: 10px 24px; border: 4px solid #ef4444; color: #ef4444; font-family: var(--mono-font); font-size: 24px; font-weight: 900; letter-spacing: 0.14em; margin: -12px 18px -12px 0; z-index: 5; background: var(--card-bg); }}
  .dyn-bal-card {{ display: flex; flex-direction: column; gap: 16px; }}
  .dyn-quote-card {{ padding: 0; overflow: hidden; }}
  .dyn-quote-media {{ height: 310px; overflow: hidden; }}
  .dyn-quote-body {{ padding: 30px; display: flex; flex-direction: column; gap: 14px; }}
  .dyn-quote-divider {{ height: 3px; width: 100%; background: var(--pop); margin: 6px 0; }}

  /* Interactive Closer variants (5 distinct interactive UIs + DM-Share Ribbon) */
  .dyn-closer-card {{ text-align: center; display: flex; flex-direction: column; gap: 24px; padding: 40px 34px; border-color: rgba(var(--pop-rgb), 0.6); }}
  .dyn-closer-q {{ font-family: var(--disp-font); font-size: 48px; font-weight: 900; line-height: 1.08; }}
  .dyn-vrow {{ display: grid; grid-template-columns: 1fr 1fr; gap: 18px; }}
  .dyn-vbtn {{ padding: 28px 18px; border-radius: 18px; font-family: var(--disp-font); font-size: 30px; font-weight: 900; }}
  .dyn-vbtn.a {{ background: var(--pop); color: var(--on-pop); }}
  .dyn-vbtn.b {{ background: transparent; color: var(--dyn-fg); border: 3px solid var(--card-border); }}
  .dyn-share-ribbon {{
    align-self: center; padding: 14px 28px; border-radius: 999px;
    background: rgba(var(--pop-rgb), 0.18); border: 2px solid var(--pop);
    color: var(--dyn-fg); font-family: var(--mono-font); font-size: 20px; font-weight: 900; letter-spacing: 0.10em;
  }}
  .dyn-meter-box {{ padding: 14px 8px; }}
  .dyn-meter-track {{ position: relative; height: 24px; border-radius: 99px; background: var(--card-border); }}
  .dyn-meter-fill {{ height: 100%; width: 100%; border-radius: 99px; background: linear-gradient(90deg, var(--pop), #f59e0b); transform-origin: left center; }}
  .dyn-meter-knob {{ position: absolute; top: 50%; transform: translate(-50%, -50%); width: 58px; height: 58px; border-radius: 50%; background: #fff; color: #11141c; font-family: var(--disp-font); font-size: 28px; font-weight: 900; display: flex; align-items: center; justify-content: center; box-shadow: 0 8px 24px rgba(0,0,0,0.45); }}
  .dyn-meter-ticks {{ display: flex; justify-content: space-between; margin-top: 18px; font-family: var(--mono-font); font-size: 19px; font-weight: 800; color: var(--dyn-muted); }}
  .dyn-verdict-row {{ display: grid; grid-template-columns: 1fr 1fr; gap: 20px; }}
  .dyn-verdict-stamp {{ padding: 30px 16px; border-radius: 14px; font-family: var(--mono-font); font-size: 26px; font-weight: 900; letter-spacing: 0.08em; }}
  .dyn-verdict-stamp.a {{ border: 4px solid #22c55e; color: #22c55e; }}
  .dyn-verdict-stamp.b {{ border: 4px solid #ef4444; color: #ef4444; }}
  .dyn-pred-stack {{ display: flex; flex-direction: column; gap: 16px; text-align: left; }}
  .dyn-pred-opt {{ display: flex; align-items: center; gap: 18px; padding: 22px 24px; border-radius: 18px; border: 2px solid var(--card-border); font-size: 28px; }}
  .dyn-pred-opt.a {{ border-color: var(--pop); background: rgba(var(--pop-rgb), 0.14); }}
  .dyn-pred-opt span {{ width: 46px; height: 46px; border-radius: 50%; background: var(--pop); color: var(--on-pop); display: inline-flex; align-items: center; justify-content: center; font-family: var(--mono-font); font-size: 22px; font-weight: 900; flex: 0 0 46px; }}
  .dyn-spec-list {{ display: flex; flex-direction: column; gap: 14px; text-align: left; }}
  .dyn-spec-row {{ display: flex; flex-direction: column; gap: 4px; padding: 16px 20px; border-radius: 14px; border: 1.5px solid var(--card-border); }}
  .dyn-spec-k {{ font-family: var(--mono-font); font-size: 16px; font-weight: 900; color: var(--pop); letter-spacing: 0.12em; }}
  .dyn-spec-v {{ font-size: 25px; font-weight: 700; line-height: 1.25; }}
  .dyn-handle {{ font-family: var(--mono-font); font-size: 18px; font-weight: 800; letter-spacing: 0.14em; color: var(--dyn-muted); margin-top: 6px; }}
"""


def build_dynamic_world_bundle(
    topic: dict[str, Any],
    reel_script: dict[str, Any],
    facts: dict[str, Any],
    *,
    handle: str = "@thechronobyte",
    date_label: str = "Fri Dec 19  9:41 AM",
) -> dict[str, Any]:
    """Compose a 100% unique HTML/CSS/JS HyperFrames bundle dynamically from this news story."""
    bp = synthesize_video_blueprint(topic, reel_script, facts)
    beats = list(reel_script.get("beats") or [])
    b1 = beats[1] if len(beats) > 1 and isinstance(beats[1], dict) else {}
    dive_beats = [b for b in beats if isinstance(b, dict) and b.get("kind") == "deep_dive"]
    if not dive_beats:
        dive_beats = [beats[2] if len(beats) > 2 and isinstance(beats[2], dict) else {}]
    closer_beat = next(
        (b for b in reversed(beats) if isinstance(b, dict) and b.get("kind") == "interactive"),
        beats[-1] if beats and isinstance(beats[-1], dict) else {},
    )

    hook_badge = str(reel_script.get("hook_badge") or "").strip()
    share_trigger = str(reel_script.get("share_trigger") or "").strip()

    layouts = bp["beat_layouts"]
    dive_count = bp.get("dive_count", 1)
    scenes = [
        _render_hero_beat(layouts[0], facts, date_label, hook_badge=hook_badge),
        _render_setup_beat(layouts[1], facts, b1),
    ]
    for di in range(dive_count):
        db = dive_beats[min(di, len(dive_beats) - 1)]
        scenes.append(_render_dive_beat(layouts[2 + di], facts, db, beat_idx=2 + di))
    scenes.extend([
        _render_stat_beat(layouts[2 + dive_count], facts),
        _render_twist_beat(layouts[3 + dive_count], facts),
        _render_closer_beat(layouts[4 + dive_count], facts, closer_beat, handle, share_trigger=share_trigger),
    ])

    scenes_html = "".join(
        f'<div class="dyn-scene" id="scene-{idx}">{content}</div>'
        for idx, content in enumerate(scenes)
    )
    mid_prompt = str(reel_script.get("interactive_hook") or "").strip()
    mid_pill_html = (
        f'<div class="dyn-mid-pill" id="mid-interact-pill">'
        f'  <span class="dyn-mid-dot"></span>'
        f'  <span>{html.escape(mid_prompt)}</span>'
        f'</div>'
        if mid_prompt
        else ""
    )

    world_html = f"""
    <div class="dyn-world" data-blueprint="{html.escape(bp['signature'])}">
      {_surface_background_html(bp['surface'], facts)}
      <div class="dyn-flash-cut" id="viral-flash-cut"></div>
      {_progress_chrome_html(bp['progress_style'], beat_count=len(scenes))}
      {mid_pill_html}
      <div class="dyn-stage">
        {scenes_html}
      </div>
    </div>
    """

    return {
        "html": world_html,
        "css": _build_dynamic_css(bp),
        "js": _build_motion_js(bp),
        "caption_mode": bp["caption_mode"],
        "blueprint": bp,
        "signature": bp["signature"],
    }
