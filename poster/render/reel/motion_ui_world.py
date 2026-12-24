"""Unified Chrono Byte Motion-UI Reel Engine (Linear/Vercel launch-trailer aesthetic).

Two palette dressings sharing one cohesive, vertical-first motion-graphics design system:
  - `motion_ui_dark`      : Deep obsidian void (#050608) + single category/brand accent glow
  - `motion_ui_editorial` : Warm archival stone (#f4f1ea) + crisp deep ink + single crimson/terracotta accent
                            (used automatically for policy, rumors, lawsuits & investigative dispatches)

Core principles:
  1. Strict single-accent color lock so the viewer's eye snaps immediately to active states & hero numbers.
  2. Custom HTML/CSS/SVG fake UIs (terminal, OS toggle sheet, isometric 3D dot-matrix cube, dot-matrix
     capacity tank, stacked vertical speed race, diff/verification runner, acted-out follow + comment UI).
  3. Zero dead air: every beat splits into 2-3 kinetic sub-stages with motion-blur/scale-punch cuts,
     staggered card drops, live typing clip-path reveals, and full-frame stat slams every ~2-3 seconds.
  4. 3-channel information layering: calm narrator voiceover + top-third 4-corner Figma captions +
     real verified article "nerd receipts" embedded in the UI chrome.
  5. 100% deterministic GSAP timeline (no `textContent:` tweens, XSS-escaped, 30fps HyperFrames ready).
"""

from __future__ import annotations

import html
import re
from typing import Any


def _trunc(text: str, limit: int) -> str:
    s = re.sub(r"\s+", " ", str(text or "")).strip()
    if len(s) <= limit:
        return s
    cut = s[:limit].rsplit(" ", 1)[0].rstrip(" ,;:-")
    return (cut or s[:limit]).strip() + "…"


def _strip_emoji(text: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9\s'&.,!?/-]", "", str(text or "")).strip()
    return re.sub(r"\s+", " ", cleaned)


def resolve_motion_accent(facts: dict[str, Any], *, editorial: bool) -> dict[str, str]:
    """Return a strict single-accent token set tailored to the story's category & mode."""
    cat = str(facts.get("category") or "default").strip().lower()
    domain = str(facts.get("ui_domain") or "dev").strip().lower()
    is_rumor = bool(facts.get("is_rumor"))
    seed = int(facts.get("seed") or 0)

    if editorial:
        if is_rumor:
            return {"pop": "#dc2626", "pop_rgb": "220, 38, 38", "on_pop": "#ffffff", "warn": "#b91c1c"}
        return {"pop": "#d9480f", "pop_rgb": "217, 72, 15", "on_pop": "#ffffff", "warn": "#dc2626"}

    # Dark Obsidian single-accent lock — crisp, unmistakable Chrono Byte tokens per domain
    if domain == "dev" or cat == "ai":
        if seed % 2 == 0:
            return {"pop": "#22d3ee", "pop_rgb": "34, 211, 238", "on_pop": "#041016", "warn": "#fb923c"}
        return {"pop": "#34d399", "pop_rgb": "52, 211, 153", "on_pop": "#04140e", "warn": "#fb923c"}
    if domain == "mobile" or cat == "mobile":
        return {"pop": "#60a5fa", "pop_rgb": "96, 165, 250", "on_pop": "#050d1a", "warn": "#fb923c"}
    if cat == "gaming":
        return {"pop": "#a3e635", "pop_rgb": "163, 230, 53", "on_pop": "#091202", "warn": "#fb923c"}
    if domain == "hardware":
        return {"pop": "#fbbf24", "pop_rgb": "251, 191, 36", "on_pop": "#140d02", "warn": "#f87171"}
    if cat == "space":
        return {"pop": "#a78bfa", "pop_rgb": "167, 139, 250", "on_pop": "#0d081c", "warn": "#fb923c"}
    return {"pop": "#38bdf8", "pop_rgb": "56, 189, 248", "on_pop": "#041018", "warn": "#fb923c"}


def _build_isometric_cube_svg(editorial: bool) -> str:
    """Build a crisp 3D isometric wireframe + 4x4x4 dot-matrix lattice SVG with glowing active clusters."""
    stroke_muted = "rgba(15, 19, 26, 0.16)" if editorial else "rgba(255, 255, 255, 0.12)"
    dot_muted = "rgba(15, 19, 26, 0.22)" if editorial else "rgba(148, 163, 184, 0.30)"

    # Isometric projection helper for a 3x3x3 cube centered at (260, 172)
    cx, cy = 260.0, 174.0
    step = 42.0
    cos30 = 0.8660254
    sin30 = 0.5

    def iso(x: float, y: float, z: float) -> tuple[float, float]:
        px = cx + (x - y) * step * cos30
        py = cy + (x + y) * step * sin30 - z * step
        return round(px, 1), round(py, 1)

    # Outer wireframe cube edges (coordinates in [-1.5, 1.5])
    c_pts = {
        (dx, dy, dz): iso(dx * 1.5, dy * 1.5, dz * 1.5)
        for dx in (-1, 1)
        for dy in (-1, 1)
        for dz in (-1, 1)
    }
    edge_pairs = [
        ((-1, -1, -1), (1, -1, -1)), ((-1, -1, -1), (-1, 1, -1)), ((-1, -1, -1), (-1, -1, 1)),
        ((1, 1, 1), (-1, 1, 1)), ((1, 1, 1), (1, -1, 1)), ((1, 1, 1), (1, 1, -1)),
        ((1, -1, -1), (1, 1, -1)), ((1, -1, -1), (1, -1, 1)),
        ((-1, 1, -1), (1, 1, -1)), ((-1, 1, -1), (-1, 1, 1)),
        ((-1, -1, 1), (1, -1, 1)), ((-1, -1, 1), (-1, 1, 1)),
    ]
    wire_lines = "".join(
        f'<line x1="{c_pts[a][0]}" y1="{c_pts[a][1]}" x2="{c_pts[b][0]}" y2="{c_pts[b][1]}" '
        f'stroke="{stroke_muted}" stroke-width="1.6" />'
        for a, b in edge_pairs
    )

    # 3x3x3 interior lattice nodes; pick two organic active clusters that light up dynamically
    active_coords = {
        (1, 0, 1), (1, 1, 1), (0, 1, 1), (1, 1, 0),
        (0, 0, 0), (-1, 0, 1), (0, -1, 1), (1, 0, 0),
    }
    dots_svg: list[str] = []
    active_idx = 0
    for iz in (-1, 0, 1):
        for iy in (-1, 0, 1):
            for ix in (-1, 0, 1):
                px, py = iso(ix * 1.0, iy * 1.0, iz * 1.0)
                if (ix, iy, iz) in active_coords:
                    dots_svg.append(
                        f'<g class="mu-cube-hot" id="mu-ch-{active_idx}">'
                        f'  <circle cx="{px}" cy="{py}" r="11" fill="rgba(var(--pop-rgb), 0.24)" />'
                        f'  <circle cx="{px}" cy="{py}" r="4.8" fill="var(--pop)" />'
                        f"</g>"
                    )
                    active_idx += 1
                else:
                    dots_svg.append(f'<circle cx="{px}" cy="{py}" r="2.8" fill="{dot_muted}" />')

    # Subtle diagonal accent connector between active cluster nodes
    p_a = iso(0, 0, 0)
    p_b = iso(1, 1, 1)
    p_c = iso(-1, 0, 1)
    p_d = iso(1, 0, 0)
    cluster_links = (
        f'<path id="mu-cube-link" d="M {p_c[0]} {p_c[1]} L {p_a[0]} {p_a[1]} L {p_b[0]} {p_b[1]} L {p_d[0]} {p_d[1]}" '
        f'fill="none" stroke="var(--pop)" stroke-width="2.6" stroke-dasharray="280" stroke-dashoffset="280" opacity="0.92" />'
    )
    weight_color = "rgba(15, 19, 26, 0.45)" if editorial else "rgba(226, 232, 240, 0.55)"
    float_weights = (
        f'<text x="368" y="96" fill="{weight_color}" font-family="JetBrains Mono, monospace" font-size="13" font-weight="700">0.94</text>'
        f'<text x="112" y="138" fill="{weight_color}" font-family="JetBrains Mono, monospace" font-size="13" font-weight="700">0.81</text>'
        f'<text x="376" y="244" fill="{weight_color}" font-family="JetBrains Mono, monospace" font-size="13" font-weight="700">0.76</text>'
        f'<text x="122" y="256" fill="{weight_color}" font-family="JetBrains Mono, monospace" font-size="13" font-weight="700">ACTIVE</text>'
    )

    return (
        f'<svg class="mu-cube-svg" viewBox="0 0 520 340" width="680" height="445" xmlns="http://www.w3.org/2000/svg">'
        f"  {wire_lines}"
        f"  {cluster_links}"
        f'  {"".join(dots_svg)}'
        f"  {float_weights}"
        f"</svg>"
    )


def _build_beat1_hook_ui(facts: dict[str, Any], editorial: bool) -> str:
    """Domain-adaptive custom motion-graphic UI for Beat 1A (zero raw screen recordings)."""
    domain = facts["ui_domain"]
    brand = html.escape(facts["brand"])
    slug = html.escape(facts["slug"])
    source = html.escape(facts["source"])
    source_host = html.escape(facts["source_host"])
    cmd = html.escape(facts["terminal_cmd"])
    stat = html.escape(facts["stat"])
    banner = html.escape(_trunc(facts["banner"], 52))
    setup_short = html.escape(_trunc(facts["setup_text"], 76))
    date_short = html.escape(facts["date_short"])
    is_rumor = bool(facts["is_rumor"])

    if editorial or domain == "policy_rumor":
        status_pill = "UNCONFIRMED LEAK" if is_rumor else "VERIFIED DISPATCH"
        return f"""
        <div class="mu-win mu-dispatch-win" id="mu-b1-win">
          <div class="mu-wbar">
            <div class="mu-dots"><i></i><i></i><i></i></div>
            <span class="mu-wtitle">chronobyte // {source_host}</span>
            <span class="mu-pill accent">{status_pill}</span>
          </div>
          <div class="mu-disp-body">
            <div class="mu-disp-meta">
              <span>REF · {slug.upper()}</span>
              <span>{date_short}</span>
            </div>
            <div class="mu-redact-wrap">
              <div class="mu-redact-bar" id="mu-b1-redact"></div>
              <div class="mu-disp-h1">{banner}</div>
            </div>
            <div class="mu-disp-row" id="mu-b1-r1">
              <span class="mu-mono-k">SOURCE</span>
              <span class="mu-mono-v">{source}</span>
              <span class="mu-status-tag old" id="mu-b1-st-old">PRIOR</span>
            </div>
            <div class="mu-disp-row active" id="mu-b1-r2">
              <span class="mu-mono-k">STATUS</span>
              <span class="mu-mono-v">{setup_short}</span>
              <span class="mu-status-tag live" id="mu-b1-st-new">ACTIVE</span>
            </div>
          </div>
        </div>
        """

    if domain == "mobile":
        return f"""
        <div class="mu-win mu-os-win" id="mu-b1-win">
          <div class="mu-wbar">
            <div class="mu-dots"><i></i><i></i><i></i></div>
            <span class="mu-wtitle">{brand} · System Controls</span>
            <span class="mu-pill accent">LIVE UPDATE</span>
          </div>
          <div class="mu-os-body">
            <div class="mu-os-toast" id="mu-b1-toast">
              <span class="mu-toast-ic">{html.escape(facts['monogram'])}</span>
              <div class="mu-toast-txt">
                <div class="mu-toast-k">{source.upper()} · JUST ANNOUNCED</div>
                <div class="mu-toast-v">{banner}</div>
              </div>
            </div>
            <div class="mu-os-toggle-row" id="mu-b1-r2">
              <div class="mu-os-tmeta">
                <div class="mu-os-tlbl">{html.escape(_trunc(facts['setup_label'], 28))}</div>
                <div class="mu-os-tsub">{setup_short}</div>
              </div>
              <div class="mu-switch" id="mu-b1-switch">
                <span class="mu-switch-knob" id="mu-b1-knob"></span>
              </div>
            </div>
            <div class="mu-os-foot">
              <span>{source_host}</span>
              <span class="mu-accent-txt">{stat}</span>
            </div>
          </div>
          <div class="mu-cursor" id="mu-b1-cursor">
            <div class="mu-ripple" id="mu-b1-rip"></div>
            <svg viewBox="0 0 28 32" width="32" height="36"><path d="M4 3 L4 26 L10.2 20.4 L14.8 30 L18.4 28.2 L13.8 18.8 L22.5 18.8 Z" fill="#0b0d12" stroke="#ffffff" stroke-width="2.2" stroke-linejoin="round"/></svg>
          </div>
        </div>
        """

    # Default flagship dark-mode terminal / command console (dev, ai, hardware, space, general)
    prior_lbl = html.escape(_trunc(facts["cmp_a_lbl"].lower().replace(" ", "-"), 20))
    return f"""
    <div class="mu-win mu-term-win" id="mu-b1-win">
      <div class="mu-wbar">
        <div class="mu-dots"><i></i><i></i><i></i></div>
        <span class="mu-wtitle">{slug} · zsh</span>
        <span class="mu-wmeta">{source_host}</span>
      </div>
      <div class="mu-term-body">
        <div class="mu-term-cmd-row">
          <span class="mu-prompt">❯</span>
          <span class="mu-type-line" id="mu-b1-type">{cmd}</span>
          <span class="mu-caret" id="mu-b1-caret"></span>
        </div>
        <div class="mu-proc-list">
          <div class="mu-proc-row" id="mu-b1-r1">
            <span class="mu-proc-dot dim" id="mu-b1-dot-old"></span>
            <span class="mu-proc-name" id="mu-b1-name-old">{prior_lbl}</span>
            <span class="mu-proc-meta">{html.escape(facts['cmp_a_val'])}</span>
            <span class="mu-status-tag old" id="mu-b1-st-old">REPLACED</span>
          </div>
          <div class="mu-proc-row active" id="mu-b1-r2">
            <span class="mu-proc-dot live"></span>
            <span class="mu-proc-name hi">{slug}</span>
            <span class="mu-proc-meta accent">{stat}</span>
            <span class="mu-status-tag live" id="mu-b1-st-new">ACTIVE</span>
          </div>
        </div>
        <div class="mu-term-summary" id="mu-b1-sum">
          <span class="mu-term-k">RECEIPT //</span> {banner}
        </div>
      </div>
    </div>
    """


def _build_beat3_metaphor(facts: dict[str, Any]) -> str:
    """Build Beat 3 visual metaphor: Dot-Matrix Capacity Tank + Tree OR Self-Drawing Pipeline."""
    use_tank = facts["b3_mode"] == "tank"
    bullets = facts["bullets"]
    slug = html.escape(facts["slug"])
    stat = html.escape(facts["stat"])
    stat_lbl = html.escape(facts["stat_label"])

    if use_tank:
        file_names = (f"01_{slug}_core.spec", "02_architecture.md", "03_rollout.cfg")
        tree_rows = "".join(
            f'<div class="mu-tree-row" id="mu-b3-r{i}">'
            f'  <span class="mu-tree-check" id="mu-b3-ck{i}">✓</span>'
            f'  <div class="mu-tree-txt">'
            f'    <div class="mu-tree-file">{html.escape(file_names[i])}</div>'
            f'    <div class="mu-tree-desc">{html.escape(_trunc(bullets[i], 54))}</div>'
            f"  </div>"
            f"</div>"
            for i in range(3)
        )
        # 6 rows x 14 cols = 84 crisp dots; active dots fill smoothly from bottom-left!
        fill_count = max(36, min(78, int(round(84 * (facts["cmp_b_pct"] / 100.0) * 0.86))))
        dots_html = "".join(
            f'<span class="mu-dot{" hot" if idx < fill_count else ""}" id="mu-td-{idx}"></span>'
            for idx in range(84)
        )
        return f"""
        <div class="mu-b3-stack">
          <div class="mu-win mu-tree-win">
            <div class="mu-wbar">
              <div class="mu-dots"><i></i><i></i><i></i></div>
              <span class="mu-wtitle">{slug}-brief/</span>
              <span class="mu-pill accent">3 RECEIPTS</span>
            </div>
            <div class="mu-tree-body">{tree_rows}</div>
          </div>

          <div class="mu-win mu-tank-win">
            <div class="mu-tank-hdr">
              <span class="mu-mono-k">CAPACITY // {stat_lbl}</span>
              <span class="mu-tank-val" id="mu-b3-tval">{stat}</span>
            </div>
            <div class="mu-dot-grid" id="mu-b3-grid">{dots_html}</div>
            <div class="mu-tank-scale">
              <span>0</span>
              <span>VERIFIED SCALE</span>
              <span class="mu-accent-txt">{stat}</span>
            </div>
          </div>
        </div>
        """

    # Self-drawing 3-stage vertical architecture pipeline
    pipe_items: list[str] = []
    tags = ("STAGE 01", "STAGE 02", "STAGE 03")
    for i in range(3):
        pipe_items.append(
            f'<div class="mu-pipe-card" id="mu-b3-r{i}">'
            f'  <div class="mu-pipe-top">'
            f'    <span class="mu-pipe-idx">{tags[i]}</span>'
            f'    <span class="mu-pipe-ck" id="mu-b3-ck{i}">✓ LOCKED</span>'
            f"  </div>"
            f'  <div class="mu-pipe-txt">{html.escape(_trunc(bullets[i], 68))}</div>'
            f"</div>"
        )
        if i < 2:
            pipe_items.append(
                f'<svg class="mu-pipe-wire" viewBox="0 0 80 56" width="80" height="56">'
                f'  <line x1="40" y1="2" x2="40" y2="54" stroke="var(--border)" stroke-width="3" />'
                f'  <line id="mu-b3-w{i}" x1="40" y1="2" x2="40" y2="54" stroke="var(--pop)" stroke-width="3.5" '
                f'        stroke-dasharray="56" stroke-dashoffset="56" stroke-linecap="round" />'
                f"</svg>"
            )
    return f'<div class="mu-pipe-wrap">{"".join(pipe_items)}</div>'


def _build_beat6_cta(facts: dict[str, Any], handle: str) -> str:
    """Build Beat 6 acted-out @thechronobyte follow tap + live vote/comment or pause specs card."""
    esc_handle = html.escape(handle)
    raw_h = re.sub(r"[^A-Za-z0-9]", "", handle).lower()
    if "chronobyte" in raw_h:
        monogram = "CB"
    else:
        trimmed = raw_h[3:] if raw_h.startswith("the") and len(raw_h) > 4 else raw_h
        monogram = html.escape(trimmed[:2].upper() or "CB")
    cta_mode = facts.get("cta_mode") or "vote"

    if cta_mode == "pause_specs" and facts.get("specs"):
        spec_rows = "".join(
            f'<div class="mu-spec-row" id="mu-sp-{i}">'
            f'  <span class="mu-spec-k">{html.escape(str(s.get("k") or ""))}</span>'
            f'  <span class="mu-spec-v">{html.escape(str(s.get("v") or ""))}</span>'
            f"</div>"
            for i, s in enumerate(facts["specs"][:4])
        )
        main_card = f"""
        <div class="mu-win mu-cta-card" id="mu-b6-card">
          <div class="mu-cta-eyebrow">{html.escape(facts.get('pause_title') or 'PAUSE FOR FULL BRIEF')}</div>
          <div class="mu-spec-list">{spec_rows}</div>
          <div class="mu-save-toast" id="mu-b6-toast">
            <span class="mu-accent-txt">★</span> Save this brief for later
          </div>
        </div>
        """
    else:
        opt_a = html.escape(facts["opt_a"])
        opt_b = html.escape(facts["opt_b"])
        opt_a_clean = html.escape(_strip_emoji(facts["opt_a"]) or "Option A")
        comment_preview = f'"{opt_a_clean} — this changes everything."'
        main_card = f"""
        <div class="mu-win mu-cta-card" id="mu-b6-card">
          <div class="mu-cta-eyebrow">COMMUNITY VERDICT</div>
          <div class="mu-cta-q">{html.escape(facts['prompt_q'])}</div>
          <div class="mu-vote-stack">
            <div class="mu-vopt a" id="s5-va">
              <span class="mu-vkey">A</span>
              <span class="mu-vtxt">{opt_a}</span>
              <span class="mu-vcheck" id="mu-b6-vck">✓</span>
            </div>
            <div class="mu-vopt b" id="s5-vb">
              <span class="mu-vkey">B</span>
              <span class="mu-vtxt">{opt_b}</span>
              <span class="mu-vcheck dim">○</span>
            </div>
          </div>
          <div class="mu-comment-box" id="mu-b6-cbox">
            <span class="mu-c-av">YOU</span>
            <span class="mu-c-type" id="mu-b6-ctype">{comment_preview}</span>
            <span class="mu-c-send" id="mu-b6-send">↑</span>
          </div>
          <div class="mu-save-toast" id="mu-b6-toast">Drop your take below ↓</div>
        </div>
        """

    return f"""
    <div class="mu-b6-wrap">
      <div class="mu-win mu-prof-card" id="mu-b6-prof">
        <div class="mu-prof-left">
          <div class="mu-prof-av">{monogram}</div>
          <div class="mu-prof-meta">
            <div class="mu-prof-h">{esc_handle} <span class="mu-vdot">✓</span></div>
            <div class="mu-prof-sub">Daily Verified Tech &amp; AI Briefs</div>
          </div>
        </div>
        <div class="mu-follow-wrap">
          <div class="mu-follow-btn idle" id="mu-f-idle">Follow</div>
          <div class="mu-follow-btn done" id="mu-f-done">Following ✓</div>
        </div>
      </div>

      {main_card}

      <div class="mu-cursor b6" id="mu-b6-cursor">
        <div class="mu-ripple" id="mu-b6-rip"></div>
        <svg viewBox="0 0 28 32" width="32" height="36"><path d="M4 3 L4 26 L10.2 20.4 L14.8 30 L18.4 28.2 L13.8 18.8 L22.5 18.8 Z" fill="#0b0d12" stroke="#ffffff" stroke-width="2.2" stroke-linejoin="round"/></svg>
      </div>
    </div>
    """


def build_motion_ui_world(
    facts: dict[str, Any],
    *,
    handle: str,
    editorial: bool = False,
) -> dict[str, str]:
    """Build the unified Chrono Byte Motion-UI Reel world (dark obsidian or warm editorial)."""
    accent = resolve_motion_accent(facts, editorial=editorial)
    esc_handle = html.escape(handle)
    brand = html.escape(facts["brand"])
    source = html.escape(facts["source"])
    stat = html.escape(facts["stat"])
    stat_lbl = html.escape(facts["stat_label"])
    stat_sub = html.escape(_trunc(facts["stat_sub"], 94))
    hero_slam = html.escape(facts["hero_slam"])
    hero_slam_sub = html.escape(facts["hero_slam_sub"])
    delta_badge = html.escape(facts["delta_badge"])
    date_short = html.escape(facts["date_short"])

    receipt_cards = facts["receipt_cards"][:3]
    receipts_html = "".join(
        f'<div class="mu-rcard" id="mu-b2-c{i}">'
        f'  <div class="mu-rc-top">'
        f'    <span class="mu-rc-num">0{i + 1}</span>'
        f'    <span class="mu-rc-k">{html.escape(c["k"])}</span>'
        f'    <span class="mu-rc-tag">{html.escape(c["tag"])}</span>'
        f"  </div>"
        f'  <div class="mu-rc-v">{html.escape(_trunc(c["v"], 68))}</div>'
        f"</div>"
        for i, c in enumerate(receipt_cards)
    )

    # Stream bars for Beat 4 vertical live race
    dim_bars = "".join(
        f'<span class="mu-sbar dim" style="width:{w}%"></span>'
        for w in (56, 38, 64, 44, 52)
    )
    hot_bars = "".join(
        f'<span class="mu-sbar hot" id="mu-sb-{i}" style="width:{w}%"></span>'
        for i, w in enumerate((92, 78, 96, 86, 94))
    )

    theme_cls = "mu-editorial" if editorial else "mu-dark"
    cap_mode = "figma_motion_editorial" if editorial else "figma_motion_dark"
    verdict_badge = "UNCONFIRMED" if facts["is_rumor"] else "1 FLAG"
    verify_status = "UNCONFIRMED RUMOR" if facts["is_rumor"] else "VERIFIED ARTICLE"

    body_html = f"""
    <div class="mu-world {theme_cls}" id="mu-world">
      <div class="mu-ambient" id="mu-ambient"></div>
      <div class="mu-grid"></div>

      <!-- Minimal Linear/Vercel-grade top hairline status bar -->
      <div class="mu-topbar">
        <div class="mu-tb-row">
          <div class="mu-brand-pill">
            <span class="mu-live-dot"></span>
            <span>{esc_handle}</span>
          </div>
          <div class="mu-beat-pills" id="mu-beat-pills">
            <span class="mu-bp" id="mu-bp-0">01</span>
            <span class="mu-bp" id="mu-bp-1">02</span>
            <span class="mu-bp" id="mu-bp-2">03</span>
            <span class="mu-bp" id="mu-bp-3">04</span>
            <span class="mu-bp" id="mu-bp-4">05</span>
            <span class="mu-bp" id="mu-bp-5">06</span>
          </div>
        </div>
        <div class="mu-prog-track"><div class="mu-prog-fill" id="mu-prog-fill"></div></div>
      </div>

      <!-- MAIN CUSTOM MOTION-UI STAGE (y = 430..1620, unobstructed by top captions & IG bottom chrome) -->
      <div class="mu-stage">

        <!-- BEAT 1: Domain-Adaptive Hook UI (1A) -> Dopamine Hero Impact Slam (1B) -->
        <div class="mu-scene" id="scene-0" style="opacity:1;">
          <div class="mu-substage" id="mu-b1-a">
            {_build_beat1_hook_ui(facts, editorial)}
          </div>
          <div class="mu-substage mu-slam-stage" id="mu-b1-b" style="opacity:0;">
            <div class="mu-slam-ring" id="mu-b1-ring"></div>
            <div class="mu-slam-k">{hero_slam_sub}</div>
            <div class="mu-slam-num" id="mu-b1-num">{hero_slam}</div>
            <div class="mu-slam-foot">{source.upper()} · {date_short}</div>
          </div>
        </div>

        <!-- BEAT 2: Isometric 3D Dot-Matrix Architecture Reveal (2A) -> 3 Physical Receipt Cards (2B) -->
        <div class="mu-scene" id="scene-1" style="opacity:0;">
          <div class="mu-b2-cube-wrap" id="mu-b2-cube">
            <div class="mu-float-tag tl">SRC // {source.upper()}</div>
            <div class="mu-float-tag tr">{brand.upper()}</div>
            {_build_isometric_cube_svg(editorial)}
            <div class="mu-reveal-strip" id="mu-b2-rev">
              <span class="mu-pill accent">{html.escape(facts['setup_label'])}</span>
              <p>{html.escape(_trunc(facts['setup_text'], 84))}</p>
            </div>
          </div>
          <div class="mu-rcards-stack" id="mu-b2-cards" style="opacity:0;">
            {receipts_html}
          </div>
        </div>

        <!-- BEAT 3: Living Dot-Matrix Capacity Tank + Tree OR Self-Drawing Architecture Pipeline -->
        <div class="mu-scene" id="scene-2" style="opacity:0;">
          {_build_beat3_metaphor(facts)}
        </div>

        <!-- BEAT 4: Vertical-First Top-to-Bottom Live Race (4A) -> Colossal Stat Slam (4B) -->
        <div class="mu-scene" id="scene-3" style="opacity:0;">
          <div class="mu-substage mu-race-stage" id="mu-b4-a">
            <div class="mu-win mu-race-card dim" id="mu-r-top">
              <div class="mu-rc-hdr">
                <span class="mu-race-lbl">{html.escape(facts['cmp_a_lbl'])}</span>
                <span class="mu-race-val dim">{html.escape(facts['cmp_a_val'])}</span>
              </div>
              <div class="mu-rtrack"><div class="mu-rfill dim" id="mu-rf-a"></div></div>
              <div class="mu-stream-lines">{dim_bars}</div>
            </div>

            <div class="mu-delta-divider" id="mu-b4-delta">
              <span class="mu-dd-line"></span>
              <span class="mu-dd-pill">{delta_badge}</span>
              <span class="mu-dd-line"></span>
            </div>

            <div class="mu-win mu-race-card hot" id="mu-r-bot">
              <div class="mu-rc-hdr">
                <span class="mu-race-lbl hot"><i class="mu-live-dot"></i> {html.escape(facts['cmp_b_lbl'])}</span>
                <span class="mu-race-val hot">{html.escape(facts['cmp_b_val'])}</span>
              </div>
              <div class="mu-rtrack"><div class="mu-rfill hot" id="mu-rf-b"></div></div>
              <div class="mu-stream-lines">{hot_bars}</div>
              <div class="mu-win-badge" id="mu-b4-win">✓ STANDOUT METRIC</div>
            </div>
          </div>

          <div class="mu-substage mu-slam-stage" id="mu-b4-b" style="opacity:0;">
            <div class="mu-slam-ring" id="mu-b4-ring"></div>
            <div class="mu-slam-k">{stat_lbl}</div>
            <div class="mu-slam-num xl" id="mu-b4-num">{stat}</div>
            <p class="mu-slam-sub">{stat_sub}</p>
          </div>
        </div>

        <!-- BEAT 5: Living Verification Runner (5A) + Linear/GitHub Reality Check Diff (5B) -->
        <div class="mu-scene" id="scene-4" style="opacity:0;">
          <div class="mu-b5-wrap">
            <div class="mu-win mu-todo-win" id="mu-b5-todo">
              <div class="mu-wbar">
                <div class="mu-dots"><i></i><i></i><i></i></div>
                <span class="mu-wtitle">verify · reality-check</span>
                <span class="mu-pill warn" id="mu-b5-flag">{verdict_badge}</span>
              </div>
              <div class="mu-todo-list">
                <div class="mu-todo-item" id="mu-td-0">
                  <span class="mu-tck ok" id="mu-tck-0">✓</span>
                  <span class="mu-ttxt">Source verified via {source}</span>
                  <span class="mu-tbadge ok">PASS</span>
                </div>
                <div class="mu-todo-item" id="mu-td-1">
                  <span class="mu-tck ok" id="mu-tck-1">✓</span>
                  <span class="mu-ttxt">{html.escape(_trunc(facts['upside_lbl'], 26))}: confirmed in release</span>
                  <span class="mu-tbadge ok">PASS</span>
                </div>
                <div class="mu-todo-item" id="mu-td-2">
                  <span class="mu-tck warn" id="mu-tck-2">!</span>
                  <span class="mu-ttxt">{html.escape(_trunc(facts['catch_lbl'], 26))}: watch fine print</span>
                  <span class="mu-tbadge warn">{verdict_badge}</span>
                </div>
              </div>
            </div>

            <div class="mu-win mu-diff-win" id="mu-b5-diff">
              <div class="mu-wbar">
                <span class="mu-wtitle">reality_check.diff</span>
                <span class="mu-wmeta">{verify_status}</span>
              </div>
              <div class="mu-diff-hunk win" id="mu-df-win">
                <div class="mu-dh-ln">01</div>
                <div class="mu-dh-sign">+</div>
                <div class="mu-dh-body">
                  <div class="mu-dh-k">{html.escape(facts['upside_lbl'])}</div>
                  <div class="mu-dh-t">{html.escape(_trunc(facts['upside_txt'], 94))}</div>
                </div>
              </div>
              <div class="mu-diff-hunk catch" id="mu-df-catch">
                <div class="mu-dh-ln">02</div>
                <div class="mu-dh-sign">!</div>
                <div class="mu-dh-body">
                  <div class="mu-dh-k warn">{html.escape(facts['catch_lbl'])}</div>
                  <div class="mu-dh-t">{html.escape(_trunc(facts['catch_txt'], 94))}</div>
                </div>
              </div>
            </div>
          </div>
        </div>

        <!-- BEAT 6: Acted-Out @thechronobyte Follow Tap + Live Vote / Comment Micro-Interaction -->
        <div class="mu-scene" id="scene-5" style="opacity:0;">
          {_build_beat6_cta(facts, handle)}
        </div>

      </div>
    </div>
    """

    css = f"""
      :root {{
        --pop: {accent['pop']};
        --pop-rgb: {accent['pop_rgb']};
        --on-pop: {accent['on_pop']};
        --warn: {accent['warn']};
      }}
      .mu-dark {{
        --bg: #050608;
        --surface: #0b0e14;
        --surface-2: #111622;
        --chrome: #131823;
        --border: rgba(255, 255, 255, 0.10);
        --border-hi: rgba(var(--pop-rgb), 0.55);
        --ink: #f8fafc;
        --ink-2: #cbd5e1;
        --muted: #64748b;
        --grid-dot: rgba(255, 255, 255, 0.07);
        --shadow: 0 36px 90px rgba(0, 0, 0, 0.78);
        --ambient-alpha: 0.16;
      }}
      .mu-editorial {{
        --bg: #f4f1ea;
        --surface: #fbf9f4;
        --surface-2: #f1ece2;
        --chrome: #ebe5d9;
        --border: rgba(15, 19, 26, 0.16);
        --border-hi: rgba(var(--pop-rgb), 0.65);
        --ink: #0e1116;
        --ink-2: #334155;
        --muted: #78716c;
        --grid-dot: rgba(15, 19, 26, 0.08);
        --shadow: 0 24px 60px rgba(15, 19, 26, 0.12);
        --ambient-alpha: 0.10;
      }}
      #root {{ background: {'#f4f1ea' if editorial else '#050608'}; color: {'#0e1116' if editorial else '#f8fafc'}; }}
      .mu-world {{
        position: absolute; inset: 0; overflow: hidden;
        background: var(--bg); color: var(--ink);
        font-family: 'Plus Jakarta Sans', 'Inter', -apple-system, BlinkMacSystemFont, sans-serif;
      }}
      .mu-ambient {{
        position: absolute; top: 380px; left: 40px; width: 1000px; height: 1080px;
        border-radius: 50%; pointer-events: none; z-index: 1;
        background: radial-gradient(circle, rgba(var(--pop-rgb), var(--ambient-alpha)) 0%, transparent 68%);
      }}
      .mu-grid {{
        position: absolute; inset: 0; pointer-events: none; z-index: 2;
        background-image: radial-gradient(var(--grid-dot) 1.5px, transparent 1.5px);
        background-size: 32px 32px;
        -webkit-mask-image: radial-gradient(circle at 50% 52%, black 22%, transparent 82%);
        mask-image: radial-gradient(circle at 50% 52%, black 22%, transparent 82%);
      }}

      /* Top Minimal Chrome + Progress Rail */
      .mu-topbar {{
        position: absolute; top: 142px; left: 56px; right: 56px; z-index: 80;
        display: flex; flex-direction: column; gap: 10px;
      }}
      .mu-tb-row {{ display: flex; justify-content: space-between; align-items: center; }}
      .mu-brand-pill {{
        display: inline-flex; align-items: center; gap: 10px;
        font-family: 'JetBrains Mono', monospace; font-size: 16px; font-weight: 800;
        letter-spacing: 0.06em; color: var(--ink-2);
      }}
      .mu-live-dot {{
        display: inline-block; width: 9px; height: 9px; border-radius: 50%;
        background: var(--pop); box-shadow: 0 0 12px var(--pop);
      }}
      .mu-beat-pills {{ display: flex; gap: 8px; }}
      .mu-bp {{
        font-family: 'JetBrains Mono', monospace; font-size: 13px; font-weight: 800;
        padding: 4px 9px; border-radius: 6px; color: var(--muted);
        border: 1px solid var(--border); background: var(--surface);
      }}
      .mu-bp.on {{ color: var(--on-pop); background: var(--pop); border-color: var(--pop); }}
      .mu-prog-track {{
        width: 100%; height: 3px; border-radius: 99px; background: var(--border); overflow: hidden;
      }}
      .mu-prog-fill {{
        width: 100%; height: 100%; background: var(--pop);
        box-shadow: 0 0 16px var(--pop); transform-origin: left center; transform: scaleX(0);
      }}

      /* Main Motion-UI Stage */
      .mu-stage {{
        position: absolute; top: 430px; left: 52px; right: 52px; bottom: 265px; z-index: 20;
      }}
      .mu-scene {{
        position: absolute; inset: 0; display: flex; align-items: center; justify-content: center;
      }}
      .mu-substage {{
        position: absolute; inset: 0; display: flex; flex-direction: column;
        align-items: center; justify-content: center;
      }}

      /* Shared Custom Fake UI Window */
      .mu-win {{
        position: relative; width: 100%; border-radius: 22px; overflow: hidden;
        background: var(--surface); border: 1.5px solid var(--border);
        box-shadow: var(--shadow);
      }}
      .mu-wbar {{
        height: 54px; padding: 0 22px; background: var(--chrome);
        border-bottom: 1px solid var(--border);
        display: flex; align-items: center; justify-content: space-between; gap: 14px;
      }}
      .mu-dots {{ display: flex; gap: 8px; }}
      .mu-dots i {{ width: 11px; height: 11px; border-radius: 50%; background: var(--border); display: block; }}
      .mu-dots i:first-child {{ background: rgba(248, 113, 113, 0.72); }}
      .mu-dots i:nth-child(2) {{ background: rgba(251, 191, 36, 0.72); }}
      .mu-dots i:nth-child(3) {{ background: rgba(var(--pop-rgb), 0.85); }}
      .mu-wtitle {{
        font-family: 'JetBrains Mono', monospace; font-size: 16px; font-weight: 700;
        color: var(--ink-2); letter-spacing: 0.02em; flex: 1;
      }}
      .mu-wmeta {{
        font-family: 'JetBrains Mono', monospace; font-size: 14px; font-weight: 700; color: var(--muted);
      }}
      .mu-pill {{
        font-family: 'JetBrains Mono', monospace; font-size: 13px; font-weight: 900;
        letter-spacing: 0.10em; padding: 6px 12px; border-radius: 99px; white-space: nowrap;
      }}
      .mu-pill.accent {{
        background: rgba(var(--pop-rgb), 0.16); color: var(--pop);
        border: 1px solid rgba(var(--pop-rgb), 0.45);
      }}
      .mu-pill.warn {{
        background: rgba(251, 146, 60, 0.16); color: var(--warn);
        border: 1px solid rgba(251, 146, 60, 0.45);
      }}
      .mu-accent-txt {{ color: var(--pop); font-weight: 900; }}
      .mu-mono-k {{
        font-family: 'JetBrains Mono', monospace; font-size: 15px; font-weight: 800;
        letter-spacing: 0.12em; color: var(--muted);
      }}

      /* BEAT 1A: Terminal Hook */
      .mu-term-body {{ padding: 34px 32px; display: flex; flex-direction: column; gap: 26px; }}
      .mu-term-cmd-row {{
        display: flex; align-items: center; gap: 14px;
        padding: 18px 22px; border-radius: 14px; background: var(--surface-2);
        border: 1px solid var(--border);
        font-family: 'JetBrains Mono', monospace; font-size: 24px; font-weight: 700;
      }}
      .mu-prompt {{ color: var(--pop); font-weight: 900; }}
      .mu-type-line {{
        color: var(--ink); white-space: nowrap; overflow: hidden;
        clip-path: inset(0 100% 0 0);
      }}
      .mu-caret {{
        width: 11px; height: 26px; background: var(--pop); display: inline-block; flex-shrink: 0;
      }}
      .mu-proc-list {{ display: flex; flex-direction: column; gap: 14px; }}
      .mu-proc-row {{
        display: flex; align-items: center; gap: 16px; padding: 20px 22px;
        border-radius: 14px; background: var(--surface-2); border: 1.5px solid var(--border);
      }}
      .mu-proc-row.active {{
        border-color: var(--border-hi);
        background: linear-gradient(90deg, rgba(var(--pop-rgb), 0.12), var(--surface-2));
      }}
      .mu-proc-dot {{ width: 12px; height: 12px; border-radius: 50%; flex-shrink: 0; }}
      .mu-proc-dot.dim {{ background: var(--muted); }}
      .mu-proc-dot.live {{ background: var(--pop); box-shadow: 0 0 14px var(--pop); }}
      .mu-proc-name {{
        font-family: 'JetBrains Mono', monospace; font-size: 23px; font-weight: 800;
        color: var(--ink-2); flex: 1;
      }}
      .mu-proc-name.hi {{ color: var(--ink); }}
      .mu-proc-meta {{
        font-family: 'JetBrains Mono', monospace; font-size: 20px; font-weight: 800; color: var(--muted);
      }}
      .mu-proc-meta.accent {{ color: var(--pop); }}
      .mu-status-tag {{
        font-family: 'JetBrains Mono', monospace; font-size: 14px; font-weight: 900;
        letter-spacing: 0.08em; padding: 6px 12px; border-radius: 8px;
      }}
      .mu-status-tag.old {{ background: rgba(248, 113, 113, 0.16); color: #f87171; border: 1px solid rgba(248, 113, 113, 0.35); }}
      .mu-status-tag.live {{ background: var(--pop); color: var(--on-pop); }}
      .mu-term-summary {{
        font-size: 24px; font-weight: 700; line-height: 1.32; color: var(--ink-2);
        padding-top: 8px; border-top: 1px solid var(--border);
      }}
      .mu-term-k {{ font-family: 'JetBrains Mono', monospace; font-size: 17px; font-weight: 900; color: var(--pop); margin-right: 8px; }}

      /* BEAT 1A: Mobile OS Control Sheet */
      .mu-os-body {{ padding: 32px; display: flex; flex-direction: column; gap: 24px; }}
      .mu-os-toast {{
        display: flex; align-items: center; gap: 18px; padding: 22px;
        border-radius: 18px; background: var(--surface-2); border: 1.5px solid var(--border-hi);
      }}
      .mu-toast-ic {{
        width: 58px; height: 58px; border-radius: 15px; flex-shrink: 0;
        background: var(--pop); color: var(--on-pop);
        font-family: 'Space Grotesk', sans-serif; font-size: 24px; font-weight: 900;
        display: flex; align-items: center; justify-content: center;
      }}
      .mu-toast-k {{ font-family: 'JetBrains Mono', monospace; font-size: 14px; font-weight: 800; color: var(--pop); margin-bottom: 6px; }}
      .mu-toast-v {{ font-size: 26px; font-weight: 800; line-height: 1.22; color: var(--ink); }}
      .mu-os-toggle-row {{
        display: flex; align-items: center; justify-content: space-between; gap: 20px;
        padding: 24px 26px; border-radius: 18px; background: var(--surface-2); border: 1.5px solid var(--border);
      }}
      .mu-os-tlbl {{ font-family: 'JetBrains Mono', monospace; font-size: 15px; font-weight: 900; color: var(--muted); margin-bottom: 8px; }}
      .mu-os-tsub {{ font-size: 24px; font-weight: 750; line-height: 1.28; color: var(--ink); }}
      .mu-switch {{
        position: relative; width: 92px; height: 50px; border-radius: 99px; flex-shrink: 0;
        background: var(--border); border: 2px solid var(--border); padding: 4px;
      }}
      .mu-switch-knob {{
        display: block; width: 38px; height: 38px; border-radius: 50%; background: #ffffff;
        box-shadow: 0 4px 12px rgba(0, 0, 0, 0.35);
      }}
      .mu-os-foot {{
        display: flex; justify-content: space-between; align-items: center;
        font-family: 'JetBrains Mono', monospace; font-size: 18px; color: var(--muted);
      }}

      /* BEAT 1A: Editorial Dispatch Window */
      .mu-disp-body {{ padding: 34px 32px; display: flex; flex-direction: column; gap: 22px; }}
      .mu-disp-meta {{
        display: flex; justify-content: space-between;
        font-family: 'JetBrains Mono', monospace; font-size: 15px; font-weight: 800; color: var(--muted);
      }}
      .mu-redact-wrap {{ position: relative; padding: 14px 0; }}
      .mu-redact-bar {{
        position: absolute; inset: 4px 0; background: var(--ink); z-index: 5; transform-origin: right center;
      }}
      .mu-disp-h1 {{
        font-family: 'Space Grotesk', sans-serif; font-size: 42px; font-weight: 900; line-height: 1.12; color: var(--ink);
      }}
      .mu-disp-row {{
        display: flex; align-items: center; gap: 16px; padding: 18px 20px;
        border-radius: 14px; background: var(--surface-2); border: 1.5px solid var(--border);
      }}
      .mu-disp-row.active {{ border-color: var(--border-hi); }}
      .mu-mono-v {{ font-size: 21px; font-weight: 700; color: var(--ink); flex: 1; line-height: 1.25; }}

      /* BEAT 1B & 4B: Full-Frame Dopamine Stat Slam */
      .mu-slam-stage {{ text-align: center; gap: 18px; padding: 0 20px; }}
      .mu-slam-ring {{
        position: absolute; width: 320px; height: 320px; border-radius: 50%;
        border: 3px solid var(--pop); opacity: 0; pointer-events: none;
        box-shadow: 0 0 80px rgba(var(--pop-rgb), 0.45);
      }}
      .mu-slam-k {{
        font-family: 'JetBrains Mono', monospace; font-size: 22px; font-weight: 900;
        letter-spacing: 0.22em; color: var(--pop); text-transform: uppercase;
      }}
      .mu-slam-num {{
        font-family: 'Space Grotesk', 'Plus Jakarta Sans', sans-serif;
        font-size: {164 if len(facts['hero_slam']) <= 6 else (126 if len(facts['hero_slam']) <= 10 else 96)}px;
        font-weight: 900; line-height: 0.96; letter-spacing: -0.04em;
        color: var(--ink); text-shadow: 0 0 64px rgba(var(--pop-rgb), 0.32);
      }}
      .mu-slam-num.xl {{
        font-size: {174 if len(facts['stat']) <= 6 else (132 if len(facts['stat']) <= 10 else 102)}px;
        color: var(--pop);
      }}
      .mu-slam-foot {{
        font-family: 'JetBrains Mono', monospace; font-size: 18px; font-weight: 800;
        letter-spacing: 0.14em; color: var(--muted); margin-top: 8px;
      }}
      .mu-slam-sub {{
        font-size: 31px; font-weight: 700; line-height: 1.32; color: var(--ink-2);
        max-width: 860px; margin-top: 8px;
      }}

      /* BEAT 2: Isometric 3D Dot-Matrix Cube + 3 Deliverable Cards */
      .mu-b2-cube-wrap {{
        position: relative; width: 100%; display: flex; flex-direction: column;
        align-items: center; gap: 20px;
      }}
      .mu-float-tag {{
        position: absolute; top: 10px; padding: 7px 14px; border-radius: 8px;
        font-family: 'JetBrains Mono', monospace; font-size: 14px; font-weight: 800;
        background: var(--surface); border: 1px solid var(--border); color: var(--muted);
      }}
      .mu-float-tag.tl {{ left: 8px; }}
      .mu-float-tag.tr {{ right: 8px; color: var(--pop); border-color: var(--border-hi); }}
      .mu-cube-svg {{ display: block; width: 680px; height: 445px; }}
      .mu-reveal-strip {{
        width: 100%; padding: 26px 28px; border-radius: 20px;
        background: var(--surface); border: 1.5px solid var(--border);
        display: flex; flex-direction: column; align-items: flex-start; gap: 14px;
        box-shadow: var(--shadow);
      }}
      .mu-reveal-strip p {{ font-size: 30px; font-weight: 800; line-height: 1.24; color: var(--ink); }}

      .mu-rcards-stack {{
        position: absolute; inset: 0; display: flex; flex-direction: column;
        justify-content: center; gap: 20px;
      }}
      .mu-rcard {{
        width: 100%; padding: 28px 30px; border-radius: 20px;
        background: var(--surface); border: 1.5px solid var(--border);
        box-shadow: var(--shadow); display: flex; flex-direction: column; gap: 12px;
      }}
      .mu-rcard:last-child {{ border-color: var(--border-hi); }}
      .mu-rc-top {{ display: flex; align-items: center; gap: 14px; }}
      .mu-rc-num {{
        font-family: 'JetBrains Mono', monospace; font-size: 16px; font-weight: 900;
        padding: 5px 11px; border-radius: 8px; background: var(--pop); color: var(--on-pop);
      }}
      .mu-rc-k {{
        font-family: 'JetBrains Mono', monospace; font-size: 18px; font-weight: 900;
        letter-spacing: 0.12em; color: var(--ink); flex: 1;
      }}
      .mu-rc-tag {{
        font-family: 'JetBrains Mono', monospace; font-size: 14px; font-weight: 800;
        color: var(--pop); background: rgba(var(--pop-rgb), 0.12); padding: 5px 11px; border-radius: 6px;
      }}
      .mu-rc-v {{ font-size: 29px; font-weight: 750; line-height: 1.24; color: var(--ink-2); }}

      /* BEAT 3A: Tree + Dot-Matrix Capacity Tank */
      .mu-b3-stack {{ width: 100%; display: flex; flex-direction: column; gap: 22px; }}
      .mu-tree-body {{ padding: 22px 24px; display: flex; flex-direction: column; gap: 14px; }}
      .mu-tree-row {{
        display: flex; align-items: center; gap: 16px; padding: 15px 18px;
        border-radius: 14px; background: var(--surface-2); border: 1px solid var(--border);
      }}
      .mu-tree-check {{
        width: 34px; height: 34px; border-radius: 9px; flex-shrink: 0;
        background: rgba(var(--pop-rgb), 0.16); color: var(--pop); border: 1.5px solid var(--border-hi);
        font-family: 'JetBrains Mono', monospace; font-size: 18px; font-weight: 900;
        display: flex; align-items: center; justify-content: center;
      }}
      .mu-tree-file {{
        font-family: 'JetBrains Mono', monospace; font-size: 15px; font-weight: 800; color: var(--pop); margin-bottom: 3px;
      }}
      .mu-tree-desc {{ font-size: 23px; font-weight: 750; line-height: 1.22; color: var(--ink); }}

      .mu-tank-win {{ padding: 26px 28px; display: flex; flex-direction: column; gap: 18px; }}
      .mu-tank-hdr {{ display: flex; justify-content: space-between; align-items: baseline; }}
      .mu-tank-val {{
        font-family: 'Space Grotesk', sans-serif; font-size: 44px; font-weight: 900; color: var(--pop);
      }}
      .mu-dot-grid {{
        display: grid; grid-template-columns: repeat(14, 1fr); gap: 11px;
        padding: 18px; border-radius: 14px; background: var(--surface-2); border: 1px solid var(--border);
      }}
      .mu-dot {{
        width: 100%; aspect-ratio: 1 / 1; border-radius: 5px;
        background: var(--border); opacity: 0.45;
      }}
      .mu-dot.hot {{ background: var(--pop); box-shadow: 0 0 10px rgba(var(--pop-rgb), 0.55); opacity: 0.16; }}
      .mu-tank-scale {{
        display: flex; justify-content: space-between;
        font-family: 'JetBrains Mono', monospace; font-size: 15px; font-weight: 800; color: var(--muted);
      }}

      /* BEAT 3B: Vertical Self-Drawing Pipeline */
      .mu-pipe-wrap {{ width: 100%; display: flex; flex-direction: column; align-items: center; }}
      .mu-pipe-card {{
        width: 100%; padding: 28px 30px; border-radius: 20px;
        background: var(--surface); border: 1.5px solid var(--border);
        box-shadow: var(--shadow); display: flex; flex-direction: column; gap: 12px;
      }}
      .mu-pipe-top {{ display: flex; justify-content: space-between; align-items: center; }}
      .mu-pipe-idx {{
        font-family: 'JetBrains Mono', monospace; font-size: 16px; font-weight: 900;
        letter-spacing: 0.12em; color: var(--pop);
      }}
      .mu-pipe-ck {{
        font-family: 'JetBrains Mono', monospace; font-size: 14px; font-weight: 900;
        padding: 5px 12px; border-radius: 99px; background: var(--pop); color: var(--on-pop);
      }}
      .mu-pipe-txt {{ font-size: 30px; font-weight: 800; line-height: 1.24; color: var(--ink); }}
      .mu-pipe-wire {{ display: block; margin: 2px 0; }}

      /* BEAT 4A: Vertical-First Top-to-Bottom Live Race */
      .mu-race-stage {{ gap: 22px; }}
      .mu-race-card {{ padding: 30px 32px; display: flex; flex-direction: column; gap: 18px; }}
      .mu-race-card.dim {{ opacity: 0.78; }}
      .mu-race-card.hot {{
        border-color: var(--border-hi);
        box-shadow: var(--shadow), 0 0 60px rgba(var(--pop-rgb), 0.18);
      }}
      .mu-rc-hdr {{ display: flex; justify-content: space-between; align-items: baseline; gap: 16px; }}
      .mu-race-lbl {{
        font-family: 'JetBrains Mono', monospace; font-size: 20px; font-weight: 900;
        letter-spacing: 0.08em; color: var(--muted); display: inline-flex; align-items: center; gap: 10px;
      }}
      .mu-race-lbl.hot {{ color: var(--ink); }}
      .mu-race-val {{ font-family: 'Space Grotesk', sans-serif; font-size: 48px; font-weight: 900; }}
      .mu-race-val.dim {{ color: var(--muted); }}
      .mu-race-val.hot {{ color: var(--pop); }}
      .mu-rtrack {{
        width: 100%; height: 26px; border-radius: 99px; background: var(--surface-2);
        border: 1px solid var(--border); overflow: hidden;
      }}
      .mu-rfill {{ width: 100%; height: 100%; transform-origin: left center; transform: scaleX(0); border-radius: 99px; }}
      .mu-rfill.dim {{ background: var(--muted); opacity: 0.55; }}
      .mu-rfill.hot {{ background: var(--pop); box-shadow: 0 0 24px var(--pop); }}
      .mu-stream-lines {{ display: flex; flex-direction: column; gap: 8px; }}
      .mu-sbar {{ display: block; height: 8px; border-radius: 99px; transform-origin: left center; }}
      .mu-sbar.dim {{ background: var(--border); }}
      .mu-sbar.hot {{ background: rgba(var(--pop-rgb), 0.35); transform: scaleX(0); }}
      .mu-win-badge {{
        align-self: flex-start; font-family: 'JetBrains Mono', monospace; font-size: 15px; font-weight: 900;
        padding: 7px 14px; border-radius: 8px; background: var(--pop); color: var(--on-pop); opacity: 0;
      }}
      .mu-delta-divider {{
        width: 100%; display: flex; align-items: center; gap: 16px;
      }}
      .mu-dd-line {{ flex: 1; height: 1.5px; background: var(--border); }}
      .mu-dd-pill {{
        font-family: 'JetBrains Mono', monospace; font-size: 18px; font-weight: 900;
        padding: 8px 18px; border-radius: 99px;
        background: rgba(var(--pop-rgb), 0.16); color: var(--pop); border: 1.5px solid var(--border-hi);
      }}

      /* BEAT 5: Verification Runner + Code/Spec Diff Card */
      .mu-b5-wrap {{ width: 100%; display: flex; flex-direction: column; gap: 22px; }}
      .mu-todo-list {{ padding: 20px 24px; display: flex; flex-direction: column; gap: 12px; }}
      .mu-todo-item {{
        display: flex; align-items: center; gap: 14px; padding: 14px 16px;
        border-radius: 12px; background: var(--surface-2); border: 1px solid var(--border);
      }}
      .mu-tck {{
        width: 32px; height: 32px; border-radius: 8px; flex-shrink: 0;
        font-family: 'JetBrains Mono', monospace; font-size: 18px; font-weight: 900;
        display: flex; align-items: center; justify-content: center;
      }}
      .mu-tck.ok {{ background: var(--pop); color: var(--on-pop); }}
      .mu-tck.warn {{ background: var(--warn); color: #090a0d; }}
      .mu-ttxt {{ font-size: 21px; font-weight: 700; color: var(--ink); flex: 1; }}
      .mu-tbadge {{
        font-family: 'JetBrains Mono', monospace; font-size: 13px; font-weight: 900;
        padding: 5px 10px; border-radius: 6px;
      }}
      .mu-tbadge.ok {{ background: rgba(var(--pop-rgb), 0.15); color: var(--pop); }}
      .mu-tbadge.warn {{ background: rgba(251, 146, 60, 0.18); color: var(--warn); }}

      .mu-diff-hunk {{
        display: flex; align-items: flex-start; gap: 14px; padding: 22px 24px;
        border-bottom: 1px solid var(--border);
      }}
      .mu-diff-hunk:last-child {{ border-bottom: none; }}
      .mu-diff-hunk.win {{ background: rgba(var(--pop-rgb), 0.08); }}
      .mu-diff-hunk.catch {{ background: rgba(251, 146, 60, 0.09); }}
      .mu-dh-ln {{
        font-family: 'JetBrains Mono', monospace; font-size: 18px; font-weight: 700;
        color: var(--muted); padding-top: 4px; width: 28px; flex-shrink: 0;
      }}
      .mu-dh-sign {{
        font-family: 'JetBrains Mono', monospace; font-size: 24px; font-weight: 900;
        color: var(--pop); width: 24px; flex-shrink: 0;
      }}
      .mu-diff-hunk.catch .mu-dh-sign {{ color: var(--warn); }}
      .mu-dh-k {{
        font-family: 'JetBrains Mono', monospace; font-size: 15px; font-weight: 900;
        letter-spacing: 0.12em; color: var(--pop); margin-bottom: 8px;
      }}
      .mu-dh-k.warn {{ color: var(--warn); }}
      .mu-dh-t {{ font-size: 26px; font-weight: 750; line-height: 1.26; color: var(--ink); }}

      /* BEAT 6: Acted-Out @thechronobyte Profile Follow + Live Vote/Comment UI */
      .mu-b6-wrap {{
        position: relative; width: 100%; display: flex; flex-direction: column; gap: 22px;
      }}
      .mu-prof-card {{
        padding: 22px 26px; display: flex; align-items: center; justify-content: space-between; gap: 16px;
      }}
      .mu-prof-left {{ display: flex; align-items: center; gap: 16px; }}
      .mu-prof-av {{
        width: 66px; height: 66px; border-radius: 50%; flex-shrink: 0;
        background: var(--pop); color: var(--on-pop);
        font-family: 'Space Grotesk', sans-serif; font-size: 26px; font-weight: 900;
        display: flex; align-items: center; justify-content: center;
      }}
      .mu-prof-h {{ font-size: 26px; font-weight: 900; color: var(--ink); display: flex; align-items: center; gap: 8px; }}
      .mu-vdot {{
        width: 22px; height: 22px; border-radius: 50%; background: var(--pop); color: var(--on-pop);
        font-size: 13px; display: inline-flex; align-items: center; justify-content: center;
      }}
      .mu-prof-sub {{ font-size: 18px; font-weight: 600; color: var(--muted); margin-top: 2px; }}
      .mu-follow-wrap {{ position: relative; width: 176px; height: 50px; flex-shrink: 0; }}
      .mu-follow-btn {{
        position: absolute; inset: 0; border-radius: 12px;
        font-family: 'Space Grotesk', sans-serif; font-size: 21px; font-weight: 900;
        display: flex; align-items: center; justify-content: center;
      }}
      .mu-follow-btn.idle {{ background: var(--ink); color: var(--bg); }}
      .mu-follow-btn.done {{ background: var(--pop); color: var(--on-pop); opacity: 0; }}

      .mu-cta-card {{ padding: 34px 32px; display: flex; flex-direction: column; gap: 22px; }}
      .mu-cta-eyebrow {{
        font-family: 'JetBrains Mono', monospace; font-size: 16px; font-weight: 900;
        letter-spacing: 0.16em; color: var(--pop);
      }}
      .mu-cta-q {{
        font-family: 'Space Grotesk', sans-serif; font-size: 42px; font-weight: 900;
        line-height: 1.12; color: var(--ink);
      }}
      .mu-vote-stack {{ display: flex; flex-direction: column; gap: 14px; }}
      .mu-vopt {{
        display: flex; align-items: center; gap: 16px; padding: 22px 24px;
        border-radius: 16px; border: 1.5px solid var(--border); background: var(--surface-2);
      }}
      .mu-vopt.a {{ border-color: var(--border-hi); background: rgba(var(--pop-rgb), 0.12); }}
      .mu-vkey {{
        width: 38px; height: 38px; border-radius: 10px; flex-shrink: 0;
        background: var(--pop); color: var(--on-pop);
        font-family: 'JetBrains Mono', monospace; font-size: 20px; font-weight: 900;
        display: flex; align-items: center; justify-content: center;
      }}
      .mu-vopt.b .mu-vkey {{ background: var(--border); color: var(--ink-2); }}
      .mu-vtxt {{ font-size: 28px; font-weight: 850; color: var(--ink); flex: 1; }}
      .mu-vcheck {{ font-size: 24px; font-weight: 900; color: var(--pop); }}
      .mu-vcheck.dim {{ color: var(--muted); }}

      .mu-comment-box {{
        display: flex; align-items: center; gap: 14px; padding: 14px 18px;
        border-radius: 99px; background: var(--surface-2); border: 1.5px solid var(--border);
      }}
      .mu-c-av {{
        font-family: 'JetBrains Mono', monospace; font-size: 13px; font-weight: 900;
        padding: 6px 10px; border-radius: 99px; background: var(--border); color: var(--ink);
      }}
      .mu-c-type {{
        font-size: 20px; font-weight: 650; color: var(--ink-2); flex: 1;
        white-space: nowrap; overflow: hidden; clip-path: inset(0 100% 0 0);
      }}
      .mu-c-send {{
        width: 38px; height: 38px; border-radius: 50%; background: var(--pop); color: var(--on-pop);
        font-size: 20px; font-weight: 900; display: flex; align-items: center; justify-content: center;
      }}
      .mu-save-toast {{
        align-self: center; font-family: 'JetBrains Mono', monospace; font-size: 17px; font-weight: 800;
        color: var(--muted); letter-spacing: 0.06em;
      }}
      .mu-spec-list {{ display: flex; flex-direction: column; gap: 12px; }}
      .mu-spec-row {{
        display: flex; justify-content: space-between; align-items: center; gap: 16px;
        padding: 16px 20px; border-radius: 14px; background: var(--surface-2); border: 1px solid var(--border);
      }}
      .mu-spec-k {{ font-family: 'JetBrains Mono', monospace; font-size: 15px; font-weight: 900; color: var(--pop); }}
      .mu-spec-v {{ font-size: 21px; font-weight: 750; color: var(--ink); text-align: right; }}

      /* Animated Vector Cursor + Ripple */
      .mu-cursor {{
        position: absolute; top: 0; left: 0; z-index: 60; pointer-events: none; opacity: 0;
      }}
      .mu-ripple {{
        position: absolute; top: -12px; left: -12px; width: 42px; height: 42px;
        border-radius: 50%; border: 3px solid var(--pop); opacity: 0; transform: scale(0.3);
      }}
    """

    js = """
      // Smooth global progress rail + gentle ambient glow breath
      tl.to("#mu-prog-fill", { scaleX: 1, duration: totalDur, ease: "none" }, 0);
      tl.fromTo("#mu-ambient", { scale: 0.94, opacity: 0.82 }, { scale: 1.08, opacity: 1.0, duration: totalDur, ease: "none" }, 0);

      (CFG.beats || []).forEach((b, i) => {
        const t0 = b.start;
        const dur = Math.max(1.8, b.end - b.start);

        // Active beat indicator pills in top bar
        for (let pi = 0; pi < 6; pi++) {
          const bp = document.getElementById("mu-bp-" + pi);
          if (bp) {
            tl.set(bp, { className: pi === i ? "mu-bp on" : "mu-bp" }, t0);
          }
        }

        // Snappy scale-punch scene transitions (zero sluggish fades)
        if (i > 0) {
          tl.to("#scene-" + (i - 1), { opacity: 0, scale: 0.95, duration: 0.22, ease: "power2.in" }, Math.max(0, t0 - 0.10));
          tl.fromTo("#scene-" + i, { opacity: 0, scale: 1.05 }, { opacity: 1, scale: 1.0, duration: 0.28, ease: "power3.out" }, Math.max(0, t0 - 0.06));
        } else {
          tl.set("#scene-0", { opacity: 1, scale: 1.0 }, 0);
        }

        if (i === 0) {
          // BEAT 1A: Custom Hook UI (terminal typing / OS toggle / editorial redaction)
          tl.fromTo("#mu-b1-win", { y: 34, opacity: 0, scale: 0.96 }, { y: 0, opacity: 1, scale: 1.0, duration: 0.45, ease: "power3.out" }, t0 + 0.04);
          if (document.getElementById("mu-b1-type")) {
            tl.to("#mu-b1-type", { clipPath: "inset(0 0% 0 0)", duration: Math.min(1.4, dur * 0.26), ease: "none" }, t0 + 0.30);
            tl.fromTo("#mu-b1-r1", { opacity: 0.95 }, { opacity: 0.48, duration: 0.35 }, t0 + Math.min(1.5, dur * 0.28));
            tl.fromTo("#mu-b1-r2", { y: 18, opacity: 0 }, { y: 0, opacity: 1, duration: 0.42, ease: "back.out(1.6)" }, t0 + Math.min(1.85, dur * 0.34));
          }
          if (document.getElementById("mu-b1-redact")) {
            tl.to("#mu-b1-redact", { scaleX: 0, duration: 0.72, ease: "power3.inOut" }, t0 + 0.40);
            tl.fromTo("#mu-b1-r2", { y: 16, opacity: 0 }, { y: 0, opacity: 1, duration: 0.42, ease: "power3.out" }, t0 + 1.15);
          }
          if (document.getElementById("mu-b1-switch")) {
            tl.fromTo("#mu-b1-cursor", { x: 640, y: 380, opacity: 0 }, { x: 830, y: 270, opacity: 1, duration: 0.75, ease: "power2.inOut" }, t0 + 0.45);
            tl.fromTo("#mu-b1-rip", { scale: 0.3, opacity: 0.95 }, { scale: 1.8, opacity: 0, duration: 0.45, ease: "power2.out" }, t0 + 1.20);
            tl.to("#mu-b1-switch", { backgroundColor: CFG.pop, borderColor: CFG.pop, duration: 0.26 }, t0 + 1.22);
            tl.to("#mu-b1-knob", { x: 42, duration: 0.26, ease: "back.out(1.8)" }, t0 + 1.22);
          }
          // BEAT 1B: Dopamine Hero Impact Slam (~58% through Beat 1)
          const slamAt = t0 + dur * 0.58;
          tl.to("#mu-b1-a", { opacity: 0, scale: 0.92, duration: 0.22, ease: "power2.in" }, slamAt - 0.06);
          tl.fromTo("#mu-b1-b", { opacity: 0 }, { opacity: 1, duration: 0.16 }, slamAt);
          tl.fromTo("#mu-b1-num", { scale: 1.65, opacity: 0 }, { scale: 1.0, opacity: 1, duration: 0.40, ease: "power4.out" }, slamAt + 0.02);
          tl.fromTo("#mu-b1-ring", { scale: 0.4, opacity: 0.9 }, { scale: 3.1, opacity: 0, duration: 0.95, ease: "power2.out" }, slamAt + 0.08);
        } else if (i === 1) {
          // BEAT 2A: 3D Isometric Dot-Matrix Cube activation
          tl.fromTo("#mu-b2-cube", { y: 24, opacity: 0, scale: 0.95 }, { y: 0, opacity: 1, scale: 1.0, duration: 0.45, ease: "power3.out" }, t0 + 0.04);
          tl.to("#mu-cube-link", { attr: { "stroke-dashoffset": 0 }, strokeDashoffset: 0, duration: 0.90, ease: "power2.inOut" }, t0 + 0.30);
          for (let ci = 0; ci < 8; ci++) {
            const dot = document.getElementById("mu-ch-" + ci);
            if (dot) {
              tl.fromTo(dot, { opacity: 0.15, scale: 0.6 }, { opacity: 1, scale: 1.0, duration: 0.30, ease: "back.out(2.0)" }, t0 + 0.24 + ci * 0.12);
            }
          }
          // BEAT 2B: 3 Physical Receipt Cards drop in cleanly (~44% through Beat 2)
          const cardsAt = t0 + dur * 0.44;
          tl.to("#mu-b2-cube", { opacity: 0.12, scale: 0.88, y: -40, duration: 0.36, ease: "power2.inOut" }, cardsAt - 0.06);
          tl.set("#mu-b2-cards", { opacity: 1 }, cardsAt);
          for (let k = 0; k < 3; k++) {
            tl.fromTo(
              "#mu-b2-c" + k,
              { y: -38, opacity: 0, scale: 0.95 },
              { y: 0, opacity: 1, scale: 1.0, duration: 0.42, ease: "back.out(1.4)" },
              cardsAt + k * Math.min(0.65, (dur * 0.45) / 3.0)
            );
          }
        } else if (i === 2) {
          // BEAT 3: Dot-Matrix Capacity Tank OR Self-Drawing Pipeline
          for (let ri = 0; ri < 3; ri++) {
            const stAt = t0 + 0.16 + ri * Math.min(1.15, (dur * 0.55) / 3.0);
            tl.fromTo("#mu-b3-r" + ri, { y: 20, opacity: 0 }, { y: 0, opacity: 1, duration: 0.38, ease: "power3.out" }, stAt);
            tl.fromTo("#mu-b3-ck" + ri, { scale: 0.5, opacity: 0 }, { scale: 1.0, opacity: 1, duration: 0.28, ease: "back.out(2.0)" }, stAt + 0.24);
            const wire = document.getElementById("mu-b3-w" + ri);
            if (wire) {
              tl.to(wire, { attr: { "stroke-dashoffset": 0 }, strokeDashoffset: 0, duration: 0.35, ease: "power2.out" }, stAt + 0.32);
            }
          }
          const hotDots = document.querySelectorAll("#mu-b3-grid .mu-dot.hot");
          if (hotDots.length > 0) {
            const span = Math.max(1.2, dur * 0.62);
            const perDot = span / hotDots.length;
            hotDots.forEach((d, di) => {
              tl.to(d, { opacity: 1, scale: 1.04, duration: 0.14, ease: "power2.out" }, t0 + 0.45 + di * perDot);
            });
          }
        } else if (i === 3) {
          // BEAT 4A: Vertical-First Stacked Live Comparison Race
          tl.fromTo("#mu-r-top", { y: -24, opacity: 0 }, { y: 0, opacity: 0.78, duration: 0.38, ease: "power3.out" }, t0 + 0.06);
          tl.fromTo("#mu-b4-delta", { scale: 0.7, opacity: 0 }, { scale: 1.0, opacity: 1, duration: 0.32, ease: "back.out(1.8)" }, t0 + 0.24);
          tl.fromTo("#mu-r-bot", { y: 26, opacity: 0 }, { y: 0, opacity: 1, duration: 0.42, ease: "power3.out" }, t0 + 0.18);
          tl.fromTo("#mu-rf-a", { scaleX: 0 }, { scaleX: CFG.cmpAPct, duration: 1.55, ease: "power1.out" }, t0 + 0.42);
          tl.fromTo("#mu-rf-b", { scaleX: 0 }, { scaleX: CFG.cmpBPct, duration: 0.95, ease: "power3.out" }, t0 + 0.46);
          for (let si = 0; si < 5; si++) {
            tl.fromTo("#mu-sb-" + si, { scaleX: 0 }, { scaleX: 1, duration: 0.28, ease: "power2.out" }, t0 + 0.56 + si * 0.14);
          }
          tl.fromTo("#mu-b4-win", { y: 10, opacity: 0 }, { y: 0, opacity: 1, duration: 0.32, ease: "back.out(1.7)" }, t0 + 1.45);
          // BEAT 4B: Colossal Stat Slam (~62% through Beat 4)
          const slam4 = t0 + dur * 0.62;
          tl.to("#mu-b4-a", { opacity: 0, scale: 0.93, duration: 0.22, ease: "power2.in" }, slam4 - 0.06);
          tl.fromTo("#mu-b4-b", { opacity: 0 }, { opacity: 1, duration: 0.16 }, slam4);
          tl.fromTo("#mu-b4-num", { scale: 1.72, opacity: 0 }, { scale: 1.0, opacity: 1, duration: 0.42, ease: "power4.out" }, slam4 + 0.02);
          tl.fromTo("#mu-b4-ring", { scale: 0.35, opacity: 0.95 }, { scale: 3.4, opacity: 0, duration: 1.0, ease: "power2.out" }, slam4 + 0.08);
        } else if (i === 4) {
          // BEAT 5: Living Verification Runner + Reality Check Diff Card
          for (let ti = 0; ti < 3; ti++) {
            tl.fromTo("#mu-td-" + ti, { x: -24, opacity: 0 }, { x: 0, opacity: 1, duration: 0.36, ease: "power3.out" }, t0 + 0.14 + ti * 0.45);
          }
          tl.fromTo("#mu-b5-flag", { scale: 0.6, opacity: 0 }, { scale: 1.0, opacity: 1, duration: 0.32, ease: "back.out(2.0)" }, t0 + 1.25);
          const diffAt = t0 + dur * 0.40;
          tl.fromTo("#mu-b5-diff", { y: 34, opacity: 0 }, { y: 0, opacity: 1, duration: 0.45, ease: "power3.out" }, diffAt);
          tl.fromTo("#mu-df-win", { x: -18, opacity: 0 }, { x: 0, opacity: 1, duration: 0.36, ease: "power2.out" }, diffAt + 0.18);
          tl.fromTo("#mu-df-catch", { x: 18, opacity: 0 }, { x: 0, opacity: 1, duration: 0.36, ease: "power2.out" }, diffAt + 0.65);
        } else {
          // BEAT 6: Acted-Out @thechronobyte Follow Tap + Live Comment / Spec CTA
          tl.fromTo("#mu-b6-prof", { y: -22, opacity: 0 }, { y: 0, opacity: 1, duration: 0.40, ease: "power3.out" }, t0 + 0.06);
          tl.fromTo("#mu-b6-card", { y: 28, opacity: 0 }, { y: 0, opacity: 1, duration: 0.46, ease: "power3.out" }, t0 + 0.18);
          // Cursor glides onto Follow button & taps it -> Following ✓
          tl.fromTo("#mu-b6-cursor", { x: 640, y: 210, opacity: 0 }, { x: 848, y: 58, opacity: 1, duration: 0.72, ease: "power2.inOut" }, t0 + 0.35);
          tl.fromTo("#mu-b6-rip", { scale: 0.3, opacity: 0.95 }, { scale: 1.9, opacity: 0, duration: 0.44, ease: "power2.out" }, t0 + 1.06);
          tl.to("#mu-f-idle", { opacity: 0, duration: 0.16 }, t0 + 1.08);
          tl.fromTo("#mu-f-done", { opacity: 0, scale: 0.88 }, { opacity: 1, scale: 1.0, duration: 0.28, ease: "back.out(2.0)" }, t0 + 1.08);
          tl.to("#mu-b6-cursor", { opacity: 0, duration: 0.28 }, t0 + 1.65);
          if (document.getElementById("s5-va")) {
            tl.fromTo("#s5-va", { scale: 0.94, opacity: 0 }, { scale: 1.0, opacity: 1, duration: 0.36, ease: "back.out(1.6)" }, t0 + 0.50);
            tl.fromTo("#s5-vb", { scale: 0.94, opacity: 0 }, { scale: 1.0, opacity: 1, duration: 0.36, ease: "back.out(1.6)" }, t0 + 0.68);
          }
          if (document.getElementById("mu-b6-ctype")) {
            tl.to("#mu-b6-ctype", { clipPath: "inset(0 0% 0 0)", duration: Math.min(1.4, dur * 0.32), ease: "none" }, t0 + 1.35);
          }
          tl.fromTo("#mu-b6-toast", { y: 10, opacity: 0 }, { y: 0, opacity: 1, duration: 0.35, ease: "power2.out" }, t0 + 1.75);
        }
      });
    """

    return {
        "html": body_html,
        "css": css,
        "js": js,
        "caption_mode": cap_mode,
        "accent": accent,
    }
