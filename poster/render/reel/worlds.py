"""Five genuinely distinct, cinema-grade motion-graphics worlds for HyperFrames Reels.

Each world defines its own completely different visual environment (background, lighting,
typography, camera language, and living motion mechanics — zero shared template boxes):

  1. `cinema_trailer_3d`  — Full-bleed anamorphic cinema trailer (lens flare, diagonal clip-path
                            split-screen, horizontal sliding film-strip, shockwave kinetic stat)
  2. `paper_docu_vox`     — Bright warm editorial newsprint (#f3efe6), animated newspaper front page,
                            glowing highlighter pen sweep, self-drawing ink SVG diagram, rising
                            graph-paper bar columns, and red-ink stamp slam
  3. `neon_hud_hardware`  — Deep midnight CAD blueprint navy (#040a16) with perspective wireframe
                            floor, racing speed-bars, animated SVG circuit traces, and 270° radial gauge
  4. `apple_keynote_3d`   — Obsidian studio + Space-Black 3D MacBook Pro with continuous macro zooms,
                            cyan laser scan sweep, and live cursor click ripples
  5. `kinetic_phone_glow` — Volumetric brand-colored fog with giant typography layered BEHIND a
                            3D Titanium iPhone Pro, cascading iOS notifications, and Control Center flip
"""

from __future__ import annotations

import html
from typing import Any

from poster.render.reel.device_mockups import (
    DEVICE_MOCKUP_CSS,
    build_iphone_pro_html,
    build_macbook_pro_html,
)
from poster.render.reel.motion_ui_world import build_motion_ui_world

CINEMA_STYLES = (
    "motion_ui_dark",
    "motion_ui_editorial",
    "cinema_trailer_3d",
    "paper_docu_vox",
    "neon_hud_hardware",
    "apple_keynote_3d",
    "kinetic_phone_glow",
)


def _img(fname: str | None, cls: str, img_id: str = "") -> str:
    id_attr = f' id="{img_id}"' if img_id else ""
    if fname:
        return f'<img class="{cls}"{id_attr} src="./{fname}" alt="" />'
    return f'<div class="{cls} grad-fallback"{id_attr}></div>'


def _trunc(text: str, limit: int) -> str:
    s = str(text or "").strip()
    if len(s) <= limit:
        return s
    cut = s[:limit].rsplit(" ", 1)[0].rstrip(" ,;:-")
    return (cut or s[:limit]).strip() + "…"


# ===========================================================================
# WORLD 1: CINEMA TRAILER 3D (Gaming / Film / Entertainment / Major Reveals)
# ===========================================================================
def _build_world_cinema_trailer(facts: dict[str, Any], handle: str) -> dict[str, str]:
    imgs = facts["imgs"]
    words = facts["banner"].split()
    half = max(1, len(words) // 2)
    line_a = " ".join(words[:half]).upper()
    line_b = " ".join(words[half:]).upper() or facts["brand"].upper()
    eyebrow = "UNCONFIRMED LEAK" if facts["is_rumor"] else f"{facts['source'].upper()} · EXCLUSIVE"

    strip_cards = "".join(
        f'<div class="ct-strip-card">'
        f'  {_img(imgs[i % len(imgs)], "ct-strip-img")}'
        f'  <div class="ct-strip-fade"></div>'
        f'  <div class="ct-strip-meta"><span class="ct-strip-num">0{i+1}</span><p>{html.escape(_trunc(txt, 62))}</p></div>'
        f"</div>"
        for i, txt in enumerate(facts["bullets"])
    )

    body_html = f"""
    <div class="ct-root">
      <!-- Subtle Cinema Anamorphic Lens Flare & Letterbox Bars -->
      <div class="ct-flare" id="ct-flare"></div>
      <div class="ct-bar-top"></div>
      <div class="ct-bar-bot"></div>

      <!-- BEAT 1: Full-Bleed Cinema Hero + Giant Split Poster Typography -->
      <div class="ct-scene" id="scene-0" style="opacity:1;">
        {_img(imgs[0], "ct-full-img", "s0-img")}
        <div class="ct-vignette"></div>
        <div class="ct-title-stack">
          <div class="ct-eyebrow" id="ct-eye">{html.escape(eyebrow)}</div>
          <div class="ct-poster-line a" id="ct-l1">{html.escape(line_a)}</div>
          <div class="ct-poster-line b" id="ct-l2">{html.escape(line_b)}</div>
        </div>
      </div>

      <!-- BEAT 2: Diagonal Clip-Path Split-Screen Wipe -->
      <div class="ct-scene" id="scene-1" style="opacity:0;">
        {_img(imgs[1], "ct-full-img ct-dim", "s1-img")}
        <div class="ct-diag-top" id="ct-diag-top">
          {_img(imgs[1], "ct-full-img")}
          <div class="ct-diag-edge"></div>
        </div>
        <div class="ct-diag-copy" id="ct-diag-copy">
          <div class="ct-eyebrow">{html.escape(facts['setup_label'])}</div>
          <div class="ct-split-txt">{html.escape(_trunc(facts['setup_text'], 96))}</div>
        </div>
      </div>

      <!-- BEAT 3: Horizontal Sliding Cinema Film-Strip Gallery -->
      <div class="ct-scene" id="scene-2" style="opacity:0;">
        {_img(imgs[2], "ct-full-img ct-blur")}
        <div class="ct-strip-hdr">INSIDE THE STORY</div>
        <div class="ct-strip-track" id="ct-strip-track">
          {strip_cards}
        </div>
      </div>

      <!-- BEAT 4: Shockwave Giant Metric / Date Impact Slam -->
      <div class="ct-scene ct-impact-scene" id="scene-3" style="opacity:0;">
        {_img(imgs[3], "ct-full-img ct-blur")}
        <div class="ct-shockwave" id="ct-shock"></div>
        <div class="ct-impact-inner">
          <div class="ct-eyebrow">{html.escape(facts['stat_label'])}</div>
          <div class="ct-mega-slam" id="ct-slam">{html.escape(facts['stat'])}</div>
          <p class="ct-impact-sub">{html.escape(_trunc(facts['stat_sub'], 92))}</p>
        </div>
      </div>

      <!-- BEAT 5: Dual Tension Curtain (Cool Upside vs Warm Amber Catch) -->
      <div class="ct-scene" id="scene-4" style="opacity:0;">
        {_img(imgs[4], "ct-full-img ct-blur")}
        <div class="ct-curtain-wrap">
          <div class="ct-half win" id="ct-h1">
            <div class="ct-half-k">{html.escape(facts['upside_lbl'])}</div>
            <p class="ct-half-t">{html.escape(_trunc(facts['upside_txt'], 86))}</p>
          </div>
          <div class="ct-half catch" id="ct-h2">
            <div class="ct-half-k amber">{html.escape(facts['catch_lbl'])}</div>
            <p class="ct-half-t">{html.escape(_trunc(facts['catch_txt'], 86))}</p>
          </div>
        </div>
      </div>

      <!-- BEAT 6: IMAX End-Credit Vote Slate -->
      <div class="ct-scene ct-closer" id="scene-5" style="opacity:0;">
        {_img(imgs[5], "ct-full-img ct-blur")}
        <div class="ct-closer-box">
          <div class="ct-eyebrow">SOUND OFF</div>
          <div class="ct-closer-q">{html.escape(facts['prompt_q'])}</div>
          <div class="ct-vote-row">
            <div class="ct-vbtn a" id="s5-va">{html.escape(facts['opt_a'])}</div>
            <div class="ct-vbtn b" id="s5-vb">{html.escape(facts['opt_b'])}</div>
          </div>
          <div class="ct-credit">{html.escape(handle)}</div>
        </div>
      </div>
    </div>
    """

    css = """
      #root { background: #030406; }
      .ct-root { position: absolute; inset: 0; overflow: hidden; }
      .ct-scene { position: absolute; inset: 0; overflow: hidden; }
      .ct-full-img { position: absolute; inset: -30px; width: calc(100% + 60px); height: calc(100% + 60px); object-fit: cover; }
      .ct-full-img.ct-dim { filter: brightness(0.28) saturate(1.1); }
      .ct-full-img.ct-blur { filter: blur(22px) brightness(0.24) saturate(1.15); }
      .ct-vignette { position: absolute; inset: 0; background: linear-gradient(180deg, rgba(0,0,0,0.78) 0%, rgba(0,0,0,0.12) 38%, rgba(0,0,0,0.45) 62%, rgba(0,0,0,0.95) 95%); }
      .ct-bar-top { position: absolute; top: 0; left: 0; right: 0; height: 155px; background: linear-gradient(180deg, #000000 55%, transparent 100%); z-index: 40; pointer-events: none; }
      .ct-bar-bot { position: absolute; bottom: 0; left: 0; right: 0; height: 220px; background: linear-gradient(0deg, #000000 55%, transparent 100%); z-index: 40; pointer-events: none; }
      .ct-flare {
        position: absolute; top: 44%; left: -400px; width: 1400px; height: 9px; z-index: 38; opacity: 0; pointer-events: none;
        background: linear-gradient(90deg, transparent, rgba(var(--pop-rgb), 0.9), #ffffff, rgba(var(--pop-rgb), 0.9), transparent);
        box-shadow: 0 0 80px 18px rgba(var(--pop-rgb), 0.65);
      }

      /* Beat 1 Poster Typography */
      .ct-title-stack {
        position: absolute; top: 760px; left: 56px; right: 56px; text-align: center; z-index: 15;
      }
      .ct-eyebrow {
        font-family: 'JetBrains Mono', monospace; font-size: 18px; font-weight: 800;
        letter-spacing: 0.24em; color: var(--pop); margin-bottom: 18px;
        text-shadow: 0 0 24px rgba(var(--pop-rgb), 0.65);
      }
      .ct-poster-line {
        font-family: 'Anton', Impact, sans-serif; font-size: 102px; line-height: 0.96;
        letter-spacing: 0.02em; text-transform: uppercase;
        text-shadow: 0 18px 48px rgba(0,0,0,0.92);
      }
      .ct-poster-line.a { color: #ffffff; }
      .ct-poster-line.b { color: var(--pop); text-shadow: 0 0 42px rgba(var(--pop-rgb), 0.55), 0 16px 40px rgba(0,0,0,0.92); }

      /* Beat 2 Diagonal Split-Screen */
      .ct-diag-top {
        position: absolute; inset: 0;
        clip-path: polygon(0 0, 100% 0, 100% 48%, 0 60%);
        overflow: hidden;
      }
      .ct-diag-edge {
        position: absolute; left: -40px; right: -40px; top: 53%; height: 6px;
        background: var(--pop); box-shadow: 0 0 32px var(--pop);
        transform: rotate(-6.8deg);
      }
      .ct-diag-copy {
        position: absolute; top: 1090px; left: 64px; right: 112px; z-index: 18;
      }
      .ct-split-txt {
        font-family: 'Space Grotesk', sans-serif; font-size: 42px; font-weight: 800;
        line-height: 1.18; color: #ffffff; text-shadow: 0 10px 30px rgba(0,0,0,0.85);
      }

      /* Beat 3 Sliding Film Strip */
      .ct-strip-hdr {
        position: absolute; top: 340px; left: 0; right: 0; text-align: center; z-index: 15;
        font-family: 'JetBrains Mono', monospace; font-size: 18px; font-weight: 800; letter-spacing: 0.24em; color: var(--pop);
      }
      .ct-strip-track {
        position: absolute; top: 430px; left: 0; display: flex; gap: 36px; padding: 0 160px; z-index: 16;
      }
      .ct-strip-card {
        position: relative; width: 720px; height: 790px; flex: 0 0 720px;
        border-radius: 26px; overflow: hidden; border: 2px solid rgba(255,255,255,0.20);
        box-shadow: 0 36px 90px rgba(0,0,0,0.82);
      }
      .ct-strip-img { width: 100%; height: 100%; object-fit: cover; display: block; filter: brightness(0.75); }
      .ct-strip-fade { position: absolute; inset: 0; background: linear-gradient(180deg, transparent 35%, rgba(0,0,0,0.92) 92%); }
      .ct-strip-meta { position: absolute; bottom: 38px; left: 36px; right: 36px; }
      .ct-strip-num {
        display: inline-block; padding: 6px 14px; border-radius: 8px; background: var(--pop); color: var(--on-pop);
        font-family: 'JetBrains Mono', monospace; font-size: 20px; font-weight: 900; margin-bottom: 14px;
      }
      .ct-strip-meta p { font-family: 'Space Grotesk', sans-serif; font-size: 38px; font-weight: 800; line-height: 1.18; color: #ffffff; }

      /* Beat 4 Shockwave Impact */
      .ct-impact-scene { display: flex; align-items: center; justify-content: center; }
      .ct-shockwave {
        position: absolute; top: 50%; left: 50%; width: 280px; height: 280px; margin: -140px 0 0 -140px;
        border-radius: 50%; border: 6px solid var(--pop); opacity: 0;
        box-shadow: 0 0 60px var(--pop);
      }
      .ct-impact-inner { position: relative; z-index: 16; text-align: center; padding: 0 70px; }
      .ct-mega-slam {
        font-family: 'Anton', Impact, sans-serif; font-size: 164px; line-height: 0.96;
        color: #ffffff; text-shadow: 0 0 64px rgba(var(--pop-rgb), 0.72), 0 18px 50px rgba(0,0,0,0.95);
        margin-bottom: 22px;
      }
      .ct-impact-sub { font-size: 34px; font-weight: 700; line-height: 1.3; color: #e2e8f0; }

      /* Beat 5 Tension Split */
      .ct-curtain-wrap {
        position: absolute; top: 380px; left: 56px; right: 56px; height: 840px;
        display: flex; flex-direction: column; gap: 28px; z-index: 16;
      }
      .ct-half {
        flex: 1; padding: 44px 42px; border-radius: 26px; display: flex; flex-direction: column; justify-content: center; gap: 16px;
      }
      .ct-half.win { background: linear-gradient(135deg, rgba(var(--pop-rgb), 0.34), rgba(8,12,22,0.92)); border: 2px solid var(--pop); }
      .ct-half.catch { background: linear-gradient(135deg, rgba(251, 146, 60, 0.28), rgba(14,10,10,0.92)); border: 2px solid #fb923c; }
      .ct-half-k { font-family: 'JetBrains Mono', monospace; font-size: 20px; font-weight: 900; letter-spacing: 0.18em; color: var(--pop); }
      .ct-half-k.amber { color: #fb923c; }
      .ct-half-t { font-family: 'Space Grotesk', sans-serif; font-size: 38px; font-weight: 800; line-height: 1.22; color: #ffffff; }

      /* Beat 6 End Slate */
      .ct-closer { display: flex; align-items: center; justify-content: center; }
      .ct-closer-box { position: relative; z-index: 16; width: 880px; text-align: center; display: flex; flex-direction: column; align-items: center; gap: 26px; }
      .ct-closer-q { font-family: 'Anton', Impact, sans-serif; font-size: 72px; line-height: 1.04; text-transform: uppercase; letter-spacing: 0.02em; color: #ffffff; text-shadow: 0 10px 34px rgba(0,0,0,0.88); }
      .ct-vote-row { display: grid; grid-template-columns: 1fr 1fr; gap: 20px; width: 100%; }
      .ct-vbtn { padding: 26px 20px; border-radius: 16px; font-family: 'Space Grotesk', sans-serif; font-size: 30px; font-weight: 900; }
      .ct-vbtn.a { background: var(--pop); color: var(--on-pop); }
      .ct-vbtn.b { background: rgba(255,255,255,0.12); color: #ffffff; border: 2px solid rgba(255,255,255,0.32); }
      .ct-credit { font-family: 'JetBrains Mono', monospace; font-size: 20px; font-weight: 700; letter-spacing: 0.18em; color: rgba(255,255,255,0.75); }
    """

    js = """
      (CFG.beats || []).forEach((b, i) => {
        const t0 = b.start;
        const dur = Math.max(1.5, b.end - b.start);
        if (i > 0) {
          tl.to("#scene-" + (i - 1), { opacity: 0, duration: 0.25 }, Math.max(0, t0 - 0.08));
          tl.fromTo("#scene-" + i, { opacity: 0 }, { opacity: 1, duration: 0.28 }, Math.max(0, t0 - 0.06));
        } else {
          tl.set("#scene-0", { opacity: 1 }, 0);
        }
        const im = document.getElementById("s" + i + "-img");
        if (im) tl.fromTo(im, { scale: 1.16 }, { scale: 1.02, duration: dur, ease: "none" }, t0);

        if (i === 0) {
          tl.fromTo("#ct-l1", { x: -160, opacity: 0 }, { x: 0, opacity: 1, duration: 0.65, ease: "power3.out" }, t0 + 0.10);
          tl.fromTo("#ct-l2", { x: 160, opacity: 0 }, { x: 0, opacity: 1, duration: 0.65, ease: "power3.out" }, t0 + 0.22);
          tl.fromTo("#ct-flare", { x: -300, opacity: 0 }, { x: 900, opacity: 0.95, duration: 1.05, ease: "power2.inOut" }, t0 + 0.35);
          tl.to("#ct-flare", { opacity: 0, duration: 0.25 }, t0 + 1.35);
        } else if (i === 1) {
          tl.fromTo("#ct-diag-top", { y: -120, opacity: 0 }, { y: 0, opacity: 1, duration: 0.72, ease: "power3.out" }, t0);
          tl.fromTo("#ct-diag-copy", { y: 80, opacity: 0 }, { y: 0, opacity: 1, duration: 0.65, ease: "power3.out" }, t0 + 0.20);
        } else if (i === 2) {
          // Smooth horizontal film-strip scroll across all 3 tall gallery cards!
          tl.fromTo("#ct-strip-track", { x: 40 }, { x: -1480, duration: dur, ease: "power1.inOut" }, t0);
        } else if (i === 3) {
          tl.fromTo("#ct-slam", { scale: 2.3, opacity: 0 }, { scale: 1.0, opacity: 1, duration: 0.55, ease: "power4.out" }, t0 + 0.12);
          tl.fromTo("#ct-shock", { scale: 0.3, opacity: 0.95 }, { scale: 4.5, opacity: 0, duration: 1.1, ease: "power2.out" }, t0 + 0.30);
        } else if (i === 4) {
          tl.fromTo("#ct-h1", { x: -120, opacity: 0 }, { x: 0, opacity: 1, duration: 0.60, ease: "power3.out" }, t0 + 0.12);
          tl.fromTo("#ct-h2", { x: 120, opacity: 0 }, { x: 0, opacity: 1, duration: 0.60, ease: "power3.out" }, t0 + Math.min(1.4, dur * 0.34));
        } else {
          tl.fromTo("#s5-va", { scale: 0.85, opacity: 0 }, { scale: 1, opacity: 1, duration: 0.45, ease: "back.out(1.7)" }, t0 + 0.30);
          tl.fromTo("#s5-vb", { scale: 0.85, opacity: 0 }, { scale: 1, opacity: 1, duration: 0.45, ease: "back.out(1.7)" }, t0 + 0.48);
        }
      });
    """
    return {"html": body_html, "css": css, "js": js, "caption_mode": "cinema_bot"}


# ===========================================================================
# WORLD 2: PAPER DOCU VOX (Bright Warm Editorial Newsprint — Opposite of Dark!)
# ===========================================================================
def _build_world_paper_docu(facts: dict[str, Any], handle: str, date_label: str) -> dict[str, str]:
    imgs = facts["imgs"]
    masthead = "RUMOR WATCH · UNCONFIRMED" if facts["is_rumor"] else "THE CHRONO BYTE · DISPATCH"
    stamp_txt = "UNCONFIRMED" if facts["is_rumor"] else "REALITY CHECK"

    ink_nodes = "".join(
        f'<div class="px-node" id="px-n-{i}">'
        f'  <span class="px-num">0{i+1}</span><p>{html.escape(_trunc(txt, 66))}</p>'
        f"</div>"
        + (
            f'<svg class="px-arrow" viewBox="0 0 60 54" width="60" height="54">'
            f'  <line id="px-al-{i}" x1="30" y1="2" x2="30" y2="42" stroke="#111318" stroke-width="4" stroke-dasharray="44" stroke-dashoffset="44" stroke-linecap="round"/>'
            f'  <polyline id="px-ah-{i}" points="18,32 30,46 42,32" fill="none" stroke="#111318" stroke-width="4" stroke-linecap="round" stroke-linejoin="round" opacity="0"/>'
            f"</svg>"
            if i < 2
            else ""
        )
        for i, txt in enumerate(facts["bullets"])
    )

    body_html = f"""
    <div class="px-world">
      <div class="px-grain"></div>

      <!-- BEAT 1: Animated Newspaper Front Page -->
      <div class="px-scene" id="scene-0" style="opacity:1;">
        <div class="px-sheet" id="px-front">
          <div class="px-mast">
            <span>{html.escape(masthead)}</span>
            <span>{html.escape(date_label.split()[0].upper())} · {html.escape(facts['source'].upper())}</span>
          </div>
          <div class="px-rule thick" id="px-r1"></div>
          <div class="px-rule thin" id="px-r2"></div>
          <h1 class="px-serif-h1" id="px-h1">{html.escape(facts['banner'])}</h1>
          <div class="px-photo-box">{_img(imgs[0], "px-photo", "s0-img")}</div>
          <div class="px-photo-cap">FIG 01. {html.escape(_trunc(facts['headline'], 58))}</div>
        </div>
      </div>

      <!-- BEAT 2: Shadowed Article Clipping + Animated Highlighter Pen Sweep! -->
      <div class="px-scene" id="scene-1" style="opacity:0;">
        <div class="px-clip-card" id="px-clip">
          <div class="px-clip-hdr">
            <span class="px-clip-src">{html.escape(facts['source'].upper())}</span>
            <span class="px-clip-tag">{html.escape(facts['setup_label'])}</span>
          </div>
          <p class="px-clip-quote">
            <span class="px-hi-box"><span class="px-hi-bar" id="px-hi-bar"></span><span class="px-hi-fg">{html.escape(facts['setup_text'])}</span></span>
          </p>
          <div class="px-clip-photo">{_img(imgs[1], "px-photo", "s1-img")}</div>
        </div>
      </div>

      <!-- BEAT 3: Self-Drawing Black-Ink SVG Flowchart on Cream Paper -->
      <div class="px-scene" id="scene-2" style="opacity:0;">
        <div class="px-diagram">
          <div class="px-sec-lbl">HOW IT CONNECTS</div>
          {ink_nodes}
        </div>
      </div>

      <!-- BEAT 4: Engineering Graph-Paper Rising Bar Columns -->
      <div class="px-scene px-graph-bg" id="scene-3" style="opacity:0;">
        <div class="px-chart-sheet">
          <div class="px-sec-lbl">{html.escape(facts['stat_label'])}</div>
          <div class="px-big-num" id="px-num">{html.escape(facts['stat'])}</div>
          <div class="px-cols-stage">
            <div class="px-col-item">
              <div class="px-col-val">{html.escape(facts['cmp_a_val'])}</div>
              <div class="px-col-track"><div class="px-col-bar dim" id="px-cb-0"></div></div>
              <div class="px-col-lbl">{html.escape(facts['cmp_a_lbl'])}</div>
            </div>
            <div class="px-col-item">
              <div class="px-col-val accent">{html.escape(facts['cmp_b_val'])}</div>
              <div class="px-col-track"><div class="px-col-bar hi" id="px-cb-1"></div></div>
              <div class="px-col-lbl bold">{html.escape(facts['cmp_b_lbl'])}</div>
            </div>
          </div>
          <p class="px-foot">{html.escape(_trunc(facts['stat_sub'], 96))}</p>
        </div>
      </div>

      <!-- BEAT 5: Dossier Card + Slamming Red Ink Stamp! -->
      <div class="px-scene" id="scene-4" style="opacity:0;">
        <div class="px-dossier">
          <div class="px-stamp" id="px-stamp">{html.escape(stamp_txt)}</div>
          <div class="px-dos-box">
            <div class="px-dos-k">+ {html.escape(facts['upside_lbl'])}</div>
            <p class="px-dos-t">{html.escape(facts['upside_txt'])}</p>
          </div>
          <div class="px-dos-box warn">
            <div class="px-dos-k red">! {html.escape(facts['catch_lbl'])}</div>
            <p class="px-dos-t">{html.escape(facts['catch_txt'])}</p>
          </div>
        </div>
      </div>

      <!-- BEAT 6: Editorial Brutalist Poll on Cream Paper -->
      <div class="px-scene" id="scene-5" style="opacity:0;">
        <div class="px-poll">
          <div class="px-sec-lbl">YOUR VERDICT</div>
          <div class="px-poll-q">{html.escape(facts['prompt_q'])}</div>
          <div class="px-poll-btns">
            <div class="px-btn a" id="s5-va">{html.escape(facts['opt_a'])}</div>
            <div class="px-btn b" id="s5-vb">{html.escape(facts['opt_b'])}</div>
          </div>
          <div class="px-brand">{html.escape(handle)} · VERIFIED TECH BRIEF</div>
        </div>
      </div>
    </div>
    """

    css = """
      #root { background: #f3efe6; color: #111318; }
      .px-world {
        position: absolute; inset: 0; background: #f3efe6; color: #111318; overflow: hidden;
        background-image: radial-gradient(rgba(17, 19, 24, 0.08) 1px, transparent 1px);
        background-size: 24px 24px;
      }
      .px-scene {
        position: absolute; top: 430px; left: 64px; right: 64px; bottom: 250px;
        display: flex; align-items: center; justify-content: center;
      }
      .px-sheet {
        width: 100%; background: #fbf9f4; border: 3px solid #111318;
        box-shadow: 14px 14px 0 #111318; padding: 34px 36px;
      }
      .px-mast {
        display: flex; justify-content: space-between; font-family: 'JetBrains Mono', monospace;
        font-size: 16px; font-weight: 800; letter-spacing: 0.10em; color: #111318; margin-bottom: 12px;
      }
      .px-rule { width: 100%; background: #111318; transform-origin: left center; }
      .px-rule.thick { height: 5px; margin-bottom: 5px; }
      .px-rule.thin { height: 2px; margin-bottom: 22px; }
      .px-serif-h1 {
        font-family: 'Playfair Display', Georgia, serif; font-size: 56px; font-weight: 900;
        line-height: 1.08; color: #0e1015; margin-bottom: 24px;
      }
      .px-photo-box { width: 100%; height: 430px; border: 3px solid #111318; overflow: hidden; margin-bottom: 12px; }
      .px-photo { width: 100%; height: 100%; object-fit: cover; display: block; }
      .px-photo-cap { font-family: 'JetBrains Mono', monospace; font-size: 14px; font-weight: 700; color: #4b5563; }

      /* Beat 2 Article Clip + Highlighter */
      .px-clip-card {
        width: 100%; background: #ffffff; border: 3px solid #111318;
        box-shadow: 14px 14px 0 var(--pop); padding: 38px 38px;
      }
      .px-clip-hdr { display: flex; justify-content: space-between; align-items: center; margin-bottom: 22px; }
      .px-clip-src { font-family: 'JetBrains Mono', monospace; font-size: 18px; font-weight: 900; background: #111318; color: #fbf9f4; padding: 6px 14px; }
      .px-clip-tag { font-family: 'JetBrains Mono', monospace; font-size: 16px; font-weight: 800; color: #475569; letter-spacing: 0.10em; }
      .px-clip-quote { font-family: 'Playfair Display', Georgia, serif; font-size: 40px; font-weight: 800; line-height: 1.32; color: #0e1015; margin-bottom: 28px; }
      .px-hi-box { position: relative; display: inline; }
      .px-hi-bar { position: absolute; inset: 4px -6px; background: rgba(var(--pop-rgb), 0.42); transform-origin: left center; transform: scaleX(0); z-index: 0; }
      .px-hi-fg { position: relative; z-index: 1; }
      .px-clip-photo { width: 100%; height: 320px; border: 3px solid #111318; overflow: hidden; }

      /* Beat 3 Self-Drawing Ink Flowchart */
      .px-diagram { width: 100%; display: flex; flex-direction: column; align-items: center; }
      .px-sec-lbl {
        font-family: 'JetBrains Mono', monospace; font-size: 18px; font-weight: 900; letter-spacing: 0.18em;
        background: var(--pop); color: var(--on-pop); padding: 7px 16px; margin-bottom: 26px; align-self: flex-start;
      }
      .px-node {
        width: 100%; padding: 26px 28px; background: #ffffff; border: 3px solid #111318;
        box-shadow: 8px 8px 0 #111318; display: flex; align-items: center; gap: 20px;
      }
      .px-num {
        flex: 0 0 56px; height: 56px; background: #111318; color: #fbf9f4;
        font-family: 'JetBrains Mono', monospace; font-size: 22px; font-weight: 900;
        display: flex; align-items: center; justify-content: center;
      }
      .px-node p { font-family: 'Space Grotesk', sans-serif; font-size: 29px; font-weight: 800; line-height: 1.24; color: #111318; }
      .px-arrow { display: block; margin: 6px 0; }

      /* Beat 4 Graph-Paper Rising Columns */
      .px-chart-sheet {
        width: 100%; background: #ffffff; border: 3px solid #111318; box-shadow: 14px 14px 0 #111318; padding: 36px;
        background-image: linear-gradient(rgba(59,130,246,0.12) 1px, transparent 1px), linear-gradient(90deg, rgba(59,130,246,0.12) 1px, transparent 1px);
        background-size: 32px 32px;
      }
      .px-big-num { font-family: 'Playfair Display', Georgia, serif; font-size: 106px; font-weight: 900; line-height: 1.0; color: #0e1015; margin-bottom: 24px; }
      .px-cols-stage { display: grid; grid-template-columns: 1fr 1fr; gap: 36px; align-items: end; height: 360px; margin-bottom: 24px; border-bottom: 4px solid #111318; padding-bottom: 12px; }
      .px-col-item { height: 100%; display: flex; flex-direction: column; align-items: center; justify-content: flex-end; gap: 10px; }
      .px-col-val { font-family: 'Space Grotesk', sans-serif; font-size: 30px; font-weight: 900; color: #475569; }
      .px-col-val.accent { color: #111318; font-size: 38px; }
      .px-col-track { width: 150px; height: 240px; display: flex; align-items: flex-end; }
      .px-col-bar { width: 100%; height: 100%; transform-origin: bottom center; transform: scaleY(0); border: 3px solid #111318; }
      .px-col-bar.dim { background: #cbd5e1; }
      .px-col-bar.hi { background: var(--pop); }
      .px-col-lbl { font-family: 'JetBrains Mono', monospace; font-size: 16px; font-weight: 800; color: #475569; text-align: center; }
      .px-col-lbl.bold { color: #111318; }
      .px-foot { font-size: 26px; font-weight: 700; line-height: 1.3; color: #1e293b; }

      /* Beat 5 Dossier + Red Ink Stamp */
      .px-dossier { position: relative; width: 100%; display: flex; flex-direction: column; gap: 26px; }
      .px-stamp {
        position: absolute; top: -38px; right: 12px; z-index: 20;
        padding: 10px 24px; border: 5px solid #dc2626; color: #dc2626; background: rgba(251,249,244,0.92);
        font-family: 'Anton', Impact, sans-serif; font-size: 38px; letter-spacing: 0.08em;
        transform: rotate(-8deg) scale(2.2); opacity: 0;
      }
      .px-dos-box { background: #ffffff; border: 3px solid #111318; box-shadow: 10px 10px 0 #111318; padding: 34px 36px; }
      .px-dos-box.warn { box-shadow: 10px 10px 0 #dc2626; }
      .px-dos-k { font-family: 'JetBrains Mono', monospace; font-size: 18px; font-weight: 900; letter-spacing: 0.14em; color: #111318; margin-bottom: 12px; }
      .px-dos-k.red { color: #dc2626; }
      .px-dos-t { font-family: 'Space Grotesk', sans-serif; font-size: 32px; font-weight: 800; line-height: 1.24; color: #111318; }

      /* Beat 6 Editorial Poll */
      .px-poll {
        width: 100%; background: #ffffff; border: 4px solid #111318; box-shadow: 14px 14px 0 var(--pop);
        padding: 48px 40px; text-align: center; display: flex; flex-direction: column; align-items: center; gap: 28px;
      }
      .px-poll-q { font-family: 'Playfair Display', Georgia, serif; font-size: 52px; font-weight: 900; line-height: 1.1; color: #0e1015; }
      .px-poll-btns { display: grid; grid-template-columns: 1fr 1fr; gap: 18px; width: 100%; }
      .px-btn { padding: 26px 16px; border: 3px solid #111318; font-family: 'Space Grotesk', sans-serif; font-size: 28px; font-weight: 900; }
      .px-btn.a { background: var(--pop); color: var(--on-pop); }
      .px-btn.b { background: #111318; color: #fbf9f4; }
      .px-brand { font-family: 'JetBrains Mono', monospace; font-size: 17px; font-weight: 800; letter-spacing: 0.14em; color: #475569; }
    """

    js = """
      (CFG.beats || []).forEach((b, i) => {
        const t0 = b.start;
        const dur = Math.max(1.5, b.end - b.start);
        if (i > 0) {
          tl.to("#scene-" + (i - 1), { opacity: 0, duration: 0.24 }, Math.max(0, t0 - 0.08));
          tl.fromTo("#scene-" + i, { opacity: 0 }, { opacity: 1, duration: 0.28 }, Math.max(0, t0 - 0.06));
        } else {
          tl.set("#scene-0", { opacity: 1 }, 0);
        }
        const im = document.getElementById("s" + i + "-img");
        if (im) tl.fromTo(im, { scale: 1.0 }, { scale: 1.08, duration: dur, ease: "none" }, t0);

        if (i === 0) {
          tl.fromTo("#px-front", { y: 40, opacity: 0, rotationZ: -1.4 }, { y: 0, opacity: 1, rotationZ: -0.4, duration: 0.60, ease: "power3.out" }, t0);
          tl.fromTo("#px-r1", { scaleX: 0 }, { scaleX: 1, duration: 0.55, ease: "power2.out" }, t0 + 0.15);
          tl.fromTo("#px-r2", { scaleX: 0 }, { scaleX: 1, duration: 0.55, ease: "power2.out" }, t0 + 0.25);
        } else if (i === 1) {
          tl.fromTo("#px-clip", { y: 45, opacity: 0, rotationZ: 1.6 }, { y: 0, opacity: 1, rotationZ: 0.6, duration: 0.58, ease: "power3.out" }, t0);
          tl.to("#px-hi-bar", { scaleX: 1, duration: 1.25, ease: "power2.inOut" }, t0 + 0.65);
        } else if (i === 2) {
          for (let si = 0; si < 3; si++) {
            const stAt = t0 + 0.20 + si * Math.min(1.4, (dur - 0.8) / 3.0);
            tl.fromTo("#px-n-" + si, { y: 26, opacity: 0 }, { y: 0, opacity: 1, duration: 0.45, ease: "power3.out" }, stAt);
            if (si < 2) {
              tl.to("#px-al-" + si, { attr: { "stroke-dashoffset": 0 }, strokeDashoffset: 0, duration: 0.40, ease: "power2.inOut" }, stAt + 0.36);
              tl.to("#px-ah-" + si, { opacity: 1, duration: 0.15 }, stAt + 0.72);
            }
          }
        } else if (i === 3) {
          tl.to("#px-cb-0", { scaleY: CFG.cmpAPct, duration: 0.90, ease: "power3.out" }, t0 + 0.30);
          tl.to("#px-cb-1", { scaleY: CFG.cmpBPct, duration: 1.10, ease: "power3.out" }, t0 + 0.55);
          tl.fromTo("#px-num", { scale: 0.86, opacity: 0 }, { scale: 1, opacity: 1, duration: 0.55, ease: "back.out(1.6)" }, t0 + 0.15);
        } else if (i === 4) {
          tl.fromTo("#px-stamp", { scale: 2.3, opacity: 0, rotationZ: -14 }, { scale: 1.0, opacity: 1, rotationZ: -7, duration: 0.42, ease: "power4.out" }, t0 + 0.55);
        } else {
          tl.fromTo("#s5-va", { scale: 0.88, opacity: 0 }, { scale: 1, opacity: 1, duration: 0.40, ease: "back.out(1.6)" }, t0 + 0.25);
          tl.fromTo("#s5-vb", { scale: 0.88, opacity: 0 }, { scale: 1, opacity: 1, duration: 0.40, ease: "back.out(1.6)" }, t0 + 0.45);
        }
      });
    """
    return {"html": body_html, "css": css, "js": js, "caption_mode": "paper_ink"}


# ===========================================================================
# WORLD 3: NEON HUD HARDWARE (Midnight Blueprint CAD + 270° Radial Gauge)
# ===========================================================================
def _build_world_neon_hud(facts: dict[str, Any], handle: str) -> dict[str, str]:
    imgs = facts["imgs"]
    circuit_nodes = "".join(
        f'<div class="nh-node" id="nh-n-{i}"><span class="nh-nid">SYS·0{i+1}</span><p>{html.escape(_trunc(txt, 60))}</p></div>'
        for i, txt in enumerate(facts["bullets"])
    )

    body_html = f"""
    <div class="nh-world">
      <!-- Perspective Blueprint Grid Floor + Corner Crosshairs -->
      <div class="nh-grid-floor" id="nh-grid"></div>
      <div class="nh-scanline" id="nh-scan"></div>
      <span class="nh-cross tl">+</span><span class="nh-cross tr">+</span>
      <span class="nh-cross bl">+</span><span class="nh-cross br">+</span>

      <!-- BEAT 1: Precision CAD Crosshair Hardware Reveal -->
      <div class="nh-scene" id="scene-0" style="opacity:1;">
        <div class="nh-cad-frame" id="nh-hero">
          <span class="nh-br tl"></span><span class="nh-br tr"></span>
          <span class="nh-br bl"></span><span class="nh-br br"></span>
          {_img(imgs[0], "nh-img", "s0-img")}
          <div class="nh-cad-tag">{html.escape(facts['brand'].upper())} // SPEC</div>
          <div class="nh-cad-metric">{html.escape(facts['stat'])}</div>
        </div>
        <div class="nh-title">{html.escape(facts['banner'])}</div>
      </div>

      <!-- BEAT 2: Head-to-Head Racing Telemetry Tracks -->
      <div class="nh-scene" id="scene-1" style="opacity:0;">
        <div class="nh-panel">
          <div class="nh-pk">// TELEMETRY DELTA</div>
          <div class="nh-race-row">
            <div class="nh-r-hdr"><span>{html.escape(facts['cmp_a_lbl'])}</span><span>{html.escape(facts['cmp_a_val'])}</span></div>
            <div class="nh-r-track"><div class="nh-r-fill dim" id="nh-r0"></div></div>
          </div>
          <div class="nh-race-row">
            <div class="nh-r-hdr hi"><span>{html.escape(facts['cmp_b_lbl'])}</span><span>{html.escape(facts['cmp_b_val'])}</span></div>
            <div class="nh-r-track"><div class="nh-r-fill hi" id="nh-r1"></div></div>
          </div>
          <p class="nh-lead">{html.escape(_trunc(facts['setup_text'], 100))}</p>
          <div class="nh-photo-strip">{_img(imgs[1], "nh-img", "s1-img")}</div>
        </div>
      </div>

      <!-- BEAT 3: Animated SVG Circuit Schematic Branching Outward -->
      <div class="nh-scene" id="scene-2" style="opacity:0;">
        <div class="nh-circuit-wrap">
          <div class="nh-core-chip">{html.escape(facts['monogram'])} CORE</div>
          <svg class="nh-traces" viewBox="0 0 880 120" width="880" height="120">
            <path id="nh-tr-0" d="M 440 0 L 440 48 L 150 48 L 150 116" fill="none" stroke="#38bdf8" stroke-width="3.5" stroke-dasharray="420" stroke-dashoffset="420"/>
            <path id="nh-tr-1" d="M 440 0 L 440 116" fill="none" stroke="#38bdf8" stroke-width="3.5" stroke-dasharray="140" stroke-dashoffset="140"/>
            <path id="nh-tr-2" d="M 440 0 L 440 48 L 730 48 L 730 116" fill="none" stroke="#38bdf8" stroke-width="3.5" stroke-dasharray="420" stroke-dashoffset="420"/>
          </svg>
          <div class="nh-nodes-stack">{circuit_nodes}</div>
        </div>
      </div>

      <!-- BEAT 4: 270° SVG Radial Neon Speedometer Gauge -->
      <div class="nh-scene" id="scene-3" style="opacity:0;">
        <div class="nh-gauge-stage">
          <svg class="nh-gauge-svg" viewBox="0 0 440 440" width="520" height="520">
            <circle cx="220" cy="220" r="176" fill="none" stroke="rgba(56,189,248,0.16)" stroke-width="26"
                    stroke-dasharray="830 1200" stroke-linecap="round" transform="rotate(135 220 220)"/>
            <circle id="nh-arc" cx="220" cy="220" r="176" fill="none" stroke="#38bdf8" stroke-width="26"
                    stroke-dasharray="830 1200" stroke-dashoffset="830" stroke-linecap="round" transform="rotate(135 220 220)"/>
          </svg>
          <div class="nh-gauge-center">
            <span class="nh-pk">{html.escape(facts['stat_label'])}</span>
            <div class="nh-gauge-num">{html.escape(facts['stat'])}</div>
          </div>
          <p class="nh-gauge-sub">{html.escape(_trunc(facts['stat_sub'], 96))}</p>
        </div>
      </div>

      <!-- BEAT 5: Opposing Center-Out Telemetry Balance -->
      <div class="nh-scene" id="scene-4" style="opacity:0;">
        <div class="nh-panel">
          <div class="nh-pk">// SYSTEM VERDICT</div>
          <div class="nh-bal-item win">
            <span class="nh-bal-k">+ {html.escape(facts['upside_lbl'])}</span>
            <p>{html.escape(facts['upside_txt'])}</p>
            <div class="nh-r-track"><div class="nh-r-fill hi" id="s4-m1"></div></div>
          </div>
          <div class="nh-bal-item catch">
            <span class="nh-bal-k amber">! {html.escape(facts['catch_lbl'])}</span>
            <p>{html.escape(facts['catch_txt'])}</p>
            <div class="nh-r-track"><div class="nh-r-fill amber" id="s4-m2"></div></div>
          </div>
        </div>
      </div>

      <!-- BEAT 6: CAD Poll Lockup -->
      <div class="nh-scene" id="scene-5" style="opacity:0;">
        <div class="nh-panel closer">
          <div class="nh-pk">// INPUT REQUIRED</div>
          <div class="nh-closer-q">{html.escape(facts['prompt_q'])}</div>
          <div class="nh-vrow">
            <div class="nh-vbtn a" id="s5-va">{html.escape(facts['opt_a'])}</div>
            <div class="nh-vbtn b" id="s5-vb">{html.escape(facts['opt_b'])}</div>
          </div>
          <div class="nh-brand">{html.escape(handle)} // HARDWARE LAB</div>
        </div>
      </div>
    </div>
    """

    css = """
      #root { background: #040a16; color: #f8fafc; }
      .nh-world {
        position: absolute; inset: 0; overflow: hidden;
        background: radial-gradient(circle at 50% 42%, #0a1b36 0%, #040a16 64%, #02050c 100%);
      }
      .nh-grid-floor {
        position: absolute; inset: -60px; opacity: 0.45; pointer-events: none;
        background-image:
          linear-gradient(rgba(56, 189, 248, 0.16) 1px, transparent 1px),
          linear-gradient(90deg, rgba(56, 189, 248, 0.16) 1px, transparent 1px);
        background-size: 56px 56px;
        transform: perspective(900px) rotateX(28deg);
      }
      .nh-scanline {
        position: absolute; left: 0; right: 0; top: 0; height: 4px; opacity: 0.55; pointer-events: none;
        background: linear-gradient(90deg, transparent, #38bdf8, transparent);
        box-shadow: 0 0 28px #38bdf8;
      }
      .nh-cross { position: absolute; font-family: 'JetBrains Mono', monospace; font-size: 28px; color: rgba(56,189,248,0.45); }
      .nh-cross.tl { top: 190px; left: 46px; }
      .nh-cross.tr { top: 190px; right: 46px; }
      .nh-cross.bl { bottom: 210px; left: 46px; }
      .nh-cross.br { bottom: 210px; right: 46px; }

      .nh-scene {
        position: absolute; top: 455px; left: 64px; right: 64px; bottom: 255px;
        display: flex; flex-direction: column; align-items: center; justify-content: center; gap: 26px;
      }
      .nh-cad-frame {
        position: relative; width: 100%; height: 590px; padding: 14px;
        border: 1.5px solid rgba(56, 189, 248, 0.35); background: rgba(6, 16, 34, 0.80);
      }
      .nh-br { position: absolute; width: 32px; height: 32px; border: 4px solid #38bdf8; }
      .nh-br.tl { top: -3px; left: -3px; border-right: none; border-bottom: none; }
      .nh-br.tr { top: -3px; right: -3px; border-left: none; border-bottom: none; }
      .nh-br.bl { bottom: -3px; left: -3px; border-right: none; border-top: none; }
      .nh-br.br { bottom: -3px; right: -3px; border-left: none; border-top: none; }
      .nh-img { width: 100%; height: 100%; object-fit: cover; display: block; }
      .nh-cad-tag {
        position: absolute; top: 28px; left: 28px; padding: 8px 16px;
        background: rgba(4, 10, 22, 0.88); border: 1.5px solid #38bdf8;
        font-family: 'JetBrains Mono', monospace; font-size: 16px; font-weight: 800; color: #38bdf8;
      }
      .nh-cad-metric {
        position: absolute; bottom: 28px; right: 28px; padding: 12px 24px;
        background: #38bdf8; color: #040a16;
        font-family: 'Space Grotesk', sans-serif; font-size: 44px; font-weight: 900;
      }
      .nh-title { font-family: 'Space Grotesk', sans-serif; font-size: 44px; font-weight: 800; line-height: 1.12; text-align: center; }

      .nh-panel {
        width: 100%; padding: 38px; background: rgba(6, 15, 32, 0.90);
        border: 1.5px solid rgba(56, 189, 248, 0.45); box-shadow: 0 0 60px rgba(56, 189, 248, 0.14);
        display: flex; flex-direction: column; gap: 22px;
      }
      .nh-panel.closer { align-items: center; text-align: center; padding: 52px 38px; gap: 28px; }
      .nh-pk { font-family: 'JetBrains Mono', monospace; font-size: 17px; font-weight: 800; letter-spacing: 0.16em; color: #38bdf8; }
      .nh-race-row { display: flex; flex-direction: column; gap: 10px; }
      .nh-r-hdr { display: flex; justify-content: space-between; font-family: 'JetBrains Mono', monospace; font-size: 22px; font-weight: 800; color: #94a3b8; }
      .nh-r-hdr.hi { color: #ffffff; }
      .nh-r-track { width: 100%; height: 28px; background: rgba(56, 189, 248, 0.12); border: 1px solid rgba(56,189,248,0.28); overflow: hidden; }
      .nh-r-fill { width: 100%; height: 100%; transform-origin: left center; transform: scaleX(0); }
      .nh-r-fill.dim { background: rgba(148, 163, 184, 0.45); }
      .nh-r-fill.hi { background: linear-gradient(90deg, #0284c7, #38bdf8); box-shadow: 0 0 24px #38bdf8; }
      .nh-r-fill.amber { background: #fb923c; }
      .nh-lead { font-size: 28px; font-weight: 700; line-height: 1.28; color: #e2e8f0; }
      .nh-photo-strip { width: 100%; height: 260px; border: 1.5px solid rgba(56,189,248,0.35); overflow: hidden; }

      .nh-circuit-wrap { width: 100%; display: flex; flex-direction: column; align-items: center; }
      .nh-core-chip {
        padding: 16px 34px; border: 2px solid #38bdf8; background: rgba(56,189,248,0.16);
        font-family: 'JetBrains Mono', monospace; font-size: 24px; font-weight: 900; color: #38bdf8;
        box-shadow: 0 0 36px rgba(56,189,248,0.35);
      }
      .nh-traces { display: block; width: 100%; }
      .nh-nodes-stack { width: 100%; display: flex; flex-direction: column; gap: 16px; }
      .nh-node {
        padding: 22px 26px; background: rgba(8, 19, 40, 0.92); border: 1.5px solid rgba(56,189,248,0.45);
        display: flex; align-items: center; gap: 18px;
      }
      .nh-nid { font-family: 'JetBrains Mono', monospace; font-size: 16px; font-weight: 900; color: #38bdf8; flex: 0 0 88px; }
      .nh-node p { font-size: 26px; font-weight: 700; line-height: 1.24; color: #f8fafc; }

      .nh-gauge-stage { position: relative; display: flex; flex-direction: column; align-items: center; text-align: center; gap: 20px; }
      .nh-gauge-svg { display: block; filter: drop-shadow(0 0 24px rgba(56,189,248,0.45)); }
      .nh-gauge-center {
        position: absolute; top: 175px; left: 0; right: 0;
        display: flex; flex-direction: column; align-items: center; gap: 8px;
      }
      .nh-gauge-num { font-family: 'Space Grotesk', sans-serif; font-size: 98px; font-weight: 900; line-height: 1.0; color: #ffffff; }
      .nh-gauge-sub { font-size: 28px; font-weight: 700; line-height: 1.3; color: #cbd5e1; max-width: 820px; }

      .nh-bal-item { display: flex; flex-direction: column; gap: 12px; padding: 22px; background: rgba(255,255,255,0.03); border: 1px solid rgba(56,189,248,0.28); }
      .nh-bal-item.catch { border-color: rgba(251, 146, 60, 0.45); }
      .nh-bal-k { font-family: 'JetBrains Mono', monospace; font-size: 16px; font-weight: 900; color: #38bdf8; }
      .nh-bal-k.amber { color: #fb923c; }
      .nh-bal-item p { font-size: 28px; font-weight: 700; line-height: 1.26; }

      .nh-closer-q { font-family: 'Space Grotesk', sans-serif; font-size: 46px; font-weight: 900; line-height: 1.12; }
      .nh-vrow { display: grid; grid-template-columns: 1fr 1fr; gap: 18px; width: 100%; }
      .nh-vbtn { padding: 24px 16px; font-family: 'Space Grotesk', sans-serif; font-size: 28px; font-weight: 900; }
      .nh-vbtn.a { background: #38bdf8; color: #040a16; }
      .nh-vbtn.b { border: 2px solid #38bdf8; color: #ffffff; background: rgba(56,189,248,0.10); }
      .nh-brand { font-family: 'JetBrains Mono', monospace; font-size: 16px; font-weight: 800; letter-spacing: 0.16em; color: #38bdf8; }
    """

    js = """
      tl.fromTo("#nh-scan", { y: 180 }, { y: 1720, duration: totalDur, ease: "none" }, 0);
      (CFG.beats || []).forEach((b, i) => {
        const t0 = b.start;
        const dur = Math.max(1.5, b.end - b.start);
        if (i > 0) {
          tl.to("#scene-" + (i - 1), { opacity: 0, duration: 0.24 }, Math.max(0, t0 - 0.08));
          tl.fromTo("#scene-" + i, { opacity: 0 }, { opacity: 1, duration: 0.28 }, Math.max(0, t0 - 0.06));
        } else {
          tl.set("#scene-0", { opacity: 1 }, 0);
        }
        const im = document.getElementById("s" + i + "-img");
        if (im) tl.fromTo(im, { scale: 1.0 }, { scale: 1.07, duration: dur, ease: "none" }, t0);

        if (i === 0) {
          tl.fromTo("#nh-hero", { scale: 0.92, opacity: 0 }, { scale: 1.0, opacity: 1, duration: 0.60, ease: "power3.out" }, t0);
        } else if (i === 1) {
          tl.to("#nh-r0", { scaleX: CFG.cmpAPct, duration: 1.25, ease: "power2.out" }, t0 + 0.30);
          tl.to("#nh-r1", { scaleX: CFG.cmpBPct, duration: 0.85, ease: "power4.out" }, t0 + 0.55);
        } else if (i === 2) {
          for (let ti = 0; ti < 3; ti++) {
            tl.to("#nh-tr-" + ti, { attr: { "stroke-dashoffset": 0 }, strokeDashoffset: 0, duration: 0.55, ease: "power2.out" }, t0 + 0.20 + ti * 0.22);
            tl.fromTo("#nh-n-" + ti, { opacity: 0, y: 20 }, { opacity: 1, y: 0, duration: 0.45, ease: "power3.out" }, t0 + 0.45 + ti * 0.45);
          }
        } else if (i === 3) {
          const targetOff = Math.round(830 * (1.0 - Math.max(0.35, CFG.cmpBPct * 0.86)));
          tl.to("#nh-arc", { attr: { "stroke-dashoffset": targetOff }, strokeDashoffset: targetOff, duration: 1.35, ease: "power3.out" }, t0 + 0.25);
        } else if (i === 4) {
          tl.to("#s4-m1", { scaleX: 0.84, duration: 0.90, ease: "power3.out" }, t0 + 0.35);
          tl.to("#s4-m2", { scaleX: 0.60, duration: 0.90, ease: "power3.out" }, t0 + Math.min(1.4, dur * 0.38));
        } else {
          tl.fromTo("#s5-va", { scale: 0.86, opacity: 0 }, { scale: 1, opacity: 1, duration: 0.40, ease: "back.out(1.7)" }, t0 + 0.25);
          tl.fromTo("#s5-vb", { scale: 0.86, opacity: 0 }, { scale: 1, opacity: 1, duration: 0.40, ease: "back.out(1.7)" }, t0 + 0.45);
        }
      });
    """
    return {"html": body_html, "css": css, "js": js, "caption_mode": "hud_top"}


# ===========================================================================
# WORLD 4: APPLE KEYNOTE 3D (Obsidian Studio + 3D MacBook Pro Macro Zooms)
# ===========================================================================
def _build_world_apple_keynote(facts: dict[str, Any], handle: str, date_label: str) -> dict[str, str]:
    imgs = facts["imgs"]
    b = facts["brand"]
    eyebrow = "UNCONFIRMED LEAK" if facts["is_rumor"] else f"{facts['source'].upper()} · {b.upper()}"
    rows = "".join(
        f'<div class="ak-step-row" id="s2-row-{i}"><span class="ak-sn">0{i+1}</span><span class="ak-st">{html.escape(_trunc(txt, 58))}</span></div>'
        for i, txt in enumerate(facts["bullets"])
    )
    tags_html = "".join(f'<span class="ak-tag">#{html.escape(t)}</span>' for t in facts["tags"][:4])
    scenes = f"""
      <div class="sc-layer" id="scene-0" style="opacity:1;">
        {_img(imgs[0], "sc-bg-cover dim-photo", "s0-img")}
        <div class="sc-vignette"></div>
        <div class="ak-hero">
          <div class="ak-eye">{html.escape(eyebrow)}</div>
          <div class="ak-h1" id="s0-title">{html.escape(facts['banner'])}</div>
          <div class="ak-pop" id="s0-pop"><span class="ak-mono">{html.escape(facts['monogram'])}</span><span class="ak-pstat">{html.escape(facts['stat'])}</span></div>
        </div>
      </div>
      <div class="sc-layer ak-os" id="scene-1" style="opacity:0;">
        <div class="ak-split">
          <div class="ak-win"><div class="ak-wbar"><span class="tl-dots"><i class="r"></i><i class="y"></i><i class="g"></i></span><span>{html.escape(b)}</span></div>
            <div class="ak-wpad"><div class="ak-tag-sm">{html.escape(facts['setup_label'])}</div><div class="ak-blg">{html.escape(facts['setup_text'])}</div></div>
          </div>
          <div class="ak-pbox">{_img(imgs[1], "full-cover", "s1-img")}</div>
        </div>
      </div>
      <div class="sc-layer ak-dark" id="scene-2" style="opacity:0;">
        <div class="ak-hdr"><span class="tl-dots"><i class="r"></i><i class="y"></i><i class="g"></i></span><span>{html.escape(b)} · Architecture</span></div>
        <div class="ak-app-body">
          <div class="ak-col">{rows}<div class="ak-tags">{tags_html}</div></div>
          <div class="ak-thumb">{_img(imgs[2], "full-cover", "s2-img")}</div>
        </div>
      </div>
      <div class="sc-layer ak-pr" id="scene-3" style="opacity:0;">
        <div class="ak-pr-top"><span class="ak-eye">BY THE NUMBERS</span></div>
        <div class="ak-pr-grid">
          <div class="ak-card" id="s3-left"><div class="ak-tier">{html.escape(facts['cmp_a_lbl'])}</div><div class="ak-val muted">{html.escape(facts['cmp_a_val'])}</div></div>
          <div class="ak-card feat"><div class="ak-tier acc">{html.escape(facts['cmp_b_lbl'])}</div><div class="ak-val">{html.escape(facts['cmp_b_val'])}</div><div class="ak-bar"><i id="s3-bar-fill"></i></div><div class="ak-note">✓ {html.escape(_trunc(facts['stat_sub'], 58))}</div></div>
        </div>
        <div class="ak-spot" id="s3-vignette"></div>
      </div>
      <div class="sc-layer ak-dark" id="scene-4" style="opacity:0;">
        <div class="ak-hdr"><span class="tl-dots"><i class="r"></i><i class="y"></i><i class="g"></i></span><span>System Diff</span></div>
        <div class="ak-diff">
          <div class="ak-dbox win"><span>+ {html.escape(facts['upside_lbl'])}</span><p>{html.escape(facts['upside_txt'])}</p><div class="ak-m"><i class="win" id="s4-m1"></i></div></div>
          <div class="ak-dbox catch"><span>- {html.escape(facts['catch_lbl'])}</span><p>{html.escape(facts['catch_txt'])}</p><div class="ak-m"><i class="catch" id="s4-m2"></i></div></div>
        </div>
      </div>
      <div class="sc-layer ak-closer" id="scene-5" style="opacity:0;">
        {_img(imgs[5], "sc-bg-cover blur-dim")}
        <div class="ak-cl-in">
          <div class="ak-eye">YOUR TAKE</div>
          <div class="ak-cl-q">{html.escape(facts['prompt_q'])}</div>
          <div class="ak-vrow"><div class="ak-vp a" id="s5-va">{html.escape(facts['opt_a'])}</div><div class="ak-vp b" id="s5-vb">{html.escape(facts['opt_b'])}</div></div>
          <div class="ak-lock">{html.escape(handle)}</div>
        </div>
      </div>
    """

    body_html = f"""
      <svg class="studio-arcs" viewBox="0 0 1080 1920" width="1080" height="1920"><circle id="ring-1" cx="920" cy="140" r="880" fill="none" stroke="rgba(255,255,255,0.055)" stroke-width="14"/><circle id="ring-2" cx="120" cy="1760" r="760" fill="none" stroke="rgba(255,255,255,0.045)" stroke-width="12"/></svg>
      <div class="studio-glow"></div>
      <div class="camera-stage"><div class="camera-rig" id="camera-rig" style="top:560px;left:50px;">{build_macbook_pro_html(scenes, date_label=date_label)}</div></div>
    """

    css = f"""
      #root {{ background: radial-gradient(circle at 50% 48%, #10131d 0%, #06070b 65%); }}
      .studio-arcs {{ position: absolute; inset: 0; pointer-events: none; z-index: 1; }}
      .studio-glow {{ position: absolute; top: 440px; left: 80px; width: 920px; height: 820px; border-radius: 50%; background: radial-gradient(circle, rgba(var(--pop-rgb), 0.20), transparent 72%); z-index: 2; }}
      .camera-stage {{ position: absolute; inset: 0; perspective: 1800px; z-index: 15; }}
      .camera-rig {{ position: absolute; transform-origin: center center; transform-style: preserve-3d; }}
      {DEVICE_MOCKUP_CSS}
      .full-cover {{ width: 100%; height: 100%; object-fit: cover; display: block; }}
      .sc-bg-cover {{ position: absolute; inset: 0; width: 100%; height: 100%; object-fit: cover; display: block; }}
      .dim-photo {{ filter: brightness(0.62); }}
      .blur-dim {{ filter: blur(18px) brightness(0.30); transform: scale(1.08); }}
      .sc-layer {{ position: absolute; inset: 0; overflow: hidden; }}
      .sc-vignette {{ position: absolute; inset: 0; background: linear-gradient(180deg, rgba(6,8,14,0.65), rgba(6,8,14,0.20) 45%, rgba(6,8,14,0.88)); }}
      .tl-dots {{ display: inline-flex; gap: 6px; }} .tl-dots i {{ width: 9px; height: 9px; border-radius: 50%; display: block; }}
      .tl-dots i.r {{ background: #ff5f56; }} .tl-dots i.y {{ background: #ffbd2e; }} .tl-dots i.g {{ background: #27c93f; }}
      .ak-hero {{ position: relative; z-index: 5; width: 100%; height: 100%; padding: 46px 36px; display: flex; flex-direction: column; align-items: center; justify-content: center; text-align: center; }}
      .ak-eye {{ font-size: 13px; font-weight: 800; letter-spacing: 0.18em; color: var(--pop); margin-bottom: 10px; }}
      .ak-h1 {{ font-family: 'Space Grotesk', sans-serif; font-size: 42px; font-weight: 900; line-height: 1.08; color: #fff; text-shadow: 0 10px 32px rgba(0,0,0,0.85); max-width: 720px; }}
      .ak-pop {{ position: absolute; top: 53%; left: 50%; transform: translate(-50%,-50%) scale(0.3); opacity: 0; z-index: 14; padding: 18px 28px; border-radius: 26px; background: #fff; color: #0c101a; display: flex; align-items: center; gap: 16px; white-space: nowrap; box-shadow: 0 28px 68px rgba(0,0,0,0.75); }}
      .ak-mono {{ width: 62px; height: 62px; border-radius: 16px; background: var(--pop); color: var(--on-pop); font-size: 24px; font-weight: 900; display: flex; align-items: center; justify-content: center; }}
      .ak-pstat {{ font-family: 'Space Grotesk', sans-serif; font-size: 40px; font-weight: 900; }}
      .ak-os {{ background: linear-gradient(175deg, #0d1322, #161d2e); padding: 42px 24px 24px 24px; }}
      .ak-split {{ display: flex; gap: 16px; height: 100%; align-items: center; }}
      .ak-win {{ flex: 1.25; height: 420px; border-radius: 14px; background: #f8fafc; color: #111521; overflow: hidden; display: flex; flex-direction: column; }}
      .ak-wbar {{ height: 30px; padding: 0 12px; background: #eef1f6; display: flex; align-items: center; gap: 10px; font-size: 11px; font-weight: 700; color: #475569; }}
      .ak-wpad {{ flex: 1; padding: 24px; display: flex; flex-direction: column; justify-content: center; gap: 12px; }}
      .ak-tag-sm {{ font-size: 11px; font-weight: 800; letter-spacing: 0.14em; color: #2563eb; }}
      .ak-blg {{ font-size: 22px; font-weight: 800; line-height: 1.26; color: #0f172a; }}
      .ak-pbox {{ flex: 0.95; height: 420px; border-radius: 14px; overflow: hidden; border: 1px solid rgba(255,255,255,0.16); }}
      .ak-dark {{ background: #0d1017; padding: 36px 22px 20px 22px; display: flex; flex-direction: column; gap: 16px; }}
      .ak-hdr {{ display: flex; align-items: center; gap: 12px; padding-bottom: 10px; border-bottom: 1px solid rgba(255,255,255,0.10); font-size: 13px; font-weight: 700; color: #cbd5e1; }}
      .ak-app-body {{ flex: 1; display: flex; gap: 16px; }}
      .ak-col {{ flex: 1.3; display: flex; flex-direction: column; justify-content: center; gap: 10px; }}
      .ak-step-row {{ padding: 13px 15px; border-radius: 11px; background: #151924; border: 1px solid rgba(255,255,255,0.09); display: flex; align-items: center; gap: 12px; }}
      .ak-sn {{ font-family: 'JetBrains Mono', monospace; font-size: 12px; font-weight: 800; color: var(--pop); }}
      .ak-st {{ font-size: 14.5px; font-weight: 700; color: #f8fafc; }}
      .ak-tags {{ display: flex; gap: 6px; flex-wrap: wrap; }} .ak-tag {{ padding: 4px 10px; border-radius: 99px; background: rgba(59,130,246,0.18); color: #60a5fa; font-size: 11px; font-weight: 700; }}
      .ak-thumb {{ flex: 0.85; border-radius: 12px; overflow: hidden; }}
      .ak-pr {{ background: #0c0d11; padding: 42px 34px; display: flex; flex-direction: column; justify-content: center; gap: 18px; }}
      .ak-pr-top {{ text-align: center; }}
      .ak-pr-grid {{ display: grid; grid-template-columns: 0.85fr 1.15fr; gap: 18px; }}
      .ak-card {{ background: #141720; border: 1px solid rgba(255,255,255,0.10); border-radius: 14px; padding: 22px; }}
      .ak-card.feat {{ background: #181c28; border-color: rgba(var(--pop-rgb), 0.7); }}
      .ak-tier {{ font-size: 14px; font-weight: 700; color: #94a3b8; margin-bottom: 8px; }} .ak-tier.acc {{ color: var(--pop); }}
      .ak-val {{ font-family: 'Space Grotesk', sans-serif; font-size: 48px; font-weight: 900; color: #fff; margin-bottom: 14px; }} .ak-val.muted {{ color: #94a3b8; font-size: 36px; }}
      .ak-bar {{ width: 100%; height: 10px; border-radius: 99px; background: rgba(255,255,255,0.12); overflow: hidden; margin-bottom: 12px; }}
      .ak-bar i {{ display: block; width: 100%; height: 100%; background: var(--pop); transform-origin: left center; transform: scaleX(0); }}
      .ak-note {{ font-size: 12px; color: #cbd5e1; }}
      .ak-spot {{ position: absolute; inset: 0; opacity: 0; pointer-events: none; background: radial-gradient(circle at 68% 55%, transparent 25%, rgba(4,5,8,0.74) 76%); }}
      .ak-diff {{ flex: 1; display: grid; grid-template-columns: 1fr 1fr; gap: 16px; align-items: center; }}
      .ak-dbox {{ padding: 22px; border-radius: 14px; background: #151924; border: 1px solid rgba(255,255,255,0.10); }}
      .ak-dbox.win {{ border-color: rgba(var(--pop-rgb), 0.65); }} .ak-dbox span {{ font-family: 'JetBrains Mono', monospace; font-size: 12px; font-weight: 800; color: var(--pop); display: block; margin-bottom: 8px; }}
      .ak-dbox.catch span {{ color: #fb923c; }} .ak-dbox p {{ font-size: 17px; font-weight: 700; color: #fff; margin-bottom: 12px; }}
      .ak-m {{ width: 100%; height: 8px; border-radius: 99px; background: rgba(255,255,255,0.12); overflow: hidden; }}
      .ak-m i {{ display: block; width: 100%; height: 100%; transform-origin: left center; transform: scaleX(0); }}
      .ak-m i.win {{ background: var(--pop); }} .ak-m i.catch {{ background: #fb923c; }}
      .ak-cl-in {{ position: relative; z-index: 5; width: 100%; height: 100%; padding: 36px; display: flex; flex-direction: column; align-items: center; justify-content: center; text-align: center; gap: 18px; }}
      .ak-cl-q {{ font-family: 'Space Grotesk', sans-serif; font-size: 32px; font-weight: 900; }}
      .ak-vrow {{ display: flex; gap: 14px; }} .ak-vp {{ padding: 16px 28px; border-radius: 14px; font-size: 22px; font-weight: 800; }}
      .ak-vp.a {{ background: var(--pop); color: var(--on-pop); }} .ak-vp.b {{ background: rgba(255,255,255,0.12); border: 1.5px solid rgba(255,255,255,0.3); }}
      .ak-lock {{ font-family: 'JetBrains Mono', monospace; font-size: 15px; color: rgba(255,255,255,0.8); }}
    """

    js = """
      tl.fromTo("#ring-1", { rotation: 0, svgOrigin: "920 140" }, { rotation: 15, svgOrigin: "920 140", duration: totalDur, ease: "none" }, 0);
      tl.fromTo("#ring-2", { rotation: 0, svgOrigin: "120 1760" }, { rotation: -14, svgOrigin: "120 1760", duration: totalDur, ease: "none" }, 0);
      function cursorClick(atT, x, y, useOrb) {
        tl.to("#cursor-layer", { opacity: 1, x: x, y: y, duration: 0.50, ease: "power3.inOut" }, Math.max(0, atT - 0.45));
        tl.set("#cursor-orb", { opacity: useOrb ? 1 : 0 }, Math.max(0, atT - 0.45));
        tl.set("#cursor-arrow", { opacity: useOrb ? 0 : 1 }, Math.max(0, atT - 0.45));
        tl.fromTo("#click-ripple-1", { scale: 0.18, opacity: 0.95 }, { scale: 1.85, opacity: 0, duration: 0.55, ease: "power2.out" }, atT);
      }
      (CFG.beats || []).forEach((b, i) => {
        const t0 = b.start;
        const dur = Math.max(1.5, b.end - b.start);
        if (i > 0) {
          tl.to("#scene-" + (i - 1), { opacity: 0, duration: 0.26 }, Math.max(0, t0 - 0.08));
          tl.fromTo("#scene-" + i, { opacity: 0 }, { opacity: 1, duration: 0.28 }, Math.max(0, t0 - 0.06));
        } else {
          tl.set("#scene-0", { opacity: 1 }, 0);
        }
        if (i === 0) {
          tl.fromTo("#camera-rig", { scale: 0.92, y: 40, rotationZ: -4.8 }, { scale: 1.0, y: 4, rotationZ: -2.8, duration: dur, ease: "power2.out" }, t0);
          const popAt = t0 + Math.min(2.3, dur * 0.44);
          tl.to("#s0-title", { opacity: 0, y: -16, duration: 0.32 }, Math.max(t0, popAt - 0.10));
          tl.fromTo("#s0-pop", { scale: 0.28, opacity: 0 }, { scale: 1.04, opacity: 1, duration: 0.60, ease: "back.out(1.7)" }, popAt);
        } else if (i === 1) {
          tl.to("#camera-rig", { scale: 1.44, x: 35, y: 120, rotationZ: -1.6, duration: 0.90, ease: "power3.inOut" }, t0);
          tl.fromTo("#scan-beam", { x: -160, opacity: 0 }, { x: 1120, opacity: 0.92, duration: 1.45, ease: "power2.inOut" }, t0 + 0.55);
          tl.to("#scan-beam", { opacity: 0, duration: 0.25 }, t0 + 1.95);
          cursorClick(t0 + Math.min(2.4, dur * 0.48), 340, 310, false);
        } else if (i === 2) {
          tl.to("#camera-rig", { scale: 1.54, x: -42, y: 145, rotationZ: -2.0, duration: 0.90, ease: "power3.inOut" }, t0);
          for (let si = 0; si < 3; si++) {
            const sAt = t0 + 0.50 + si * Math.max(1.0, (dur - 1.0) / 3.0);
            tl.fromTo("#s2-row-" + si, { opacity: 0.3, x: -16 }, { opacity: 1, x: 0, duration: 0.40 }, sAt);
            cursorClick(sAt + 0.20, 320, 165 + si * 95, true);
          }
        } else if (i === 3) {
          tl.set("#cursor-layer", { opacity: 0 }, t0);
          tl.to("#camera-rig", { scale: 1.30, x: -30, y: 120, rotationZ: -2.0, duration: 0.75, ease: "power3.inOut" }, t0);
          const zAt = t0 + Math.min(1.5, dur * 0.30);
          tl.to("#camera-rig", { scale: 1.78, x: -175, y: 255, rotationZ: -1.2, duration: 1.05, ease: "power3.inOut" }, zAt);
          tl.to("#s3-left", { opacity: 0.25, duration: 0.70 }, zAt);
          tl.to("#s3-vignette", { opacity: 1, duration: 0.70 }, zAt);
          tl.to("#s3-bar-fill", { scaleX: CFG.cmpBPct, duration: 0.90, ease: "power3.out" }, zAt + 0.15);
        } else if (i === 4) {
          tl.to("#camera-rig", { scale: 1.42, x: 18, y: 128, rotationZ: 2.0, duration: 0.90, ease: "power3.inOut" }, t0);
          tl.to("#s4-m1", { scaleX: 0.82, duration: 0.90, ease: "power3.out" }, t0 + 0.45);
          tl.to("#s4-m2", { scaleX: 0.62, duration: 0.90, ease: "power3.out" }, t0 + Math.min(1.4, dur * 0.38));
        } else {
          tl.to("#camera-rig", { scale: 1.12, x: 0, y: 45, rotationZ: -1.2, duration: 0.90, ease: "power3.inOut" }, t0);
        }
      });
    """
    return {"html": body_html, "css": css, "js": js, "caption_mode": "figma_top"}


# ===========================================================================
# WORLD 5: KINETIC PHONE GLOW (Volumetric Color Fog + Depth-Layered iPhone Pro)
# ===========================================================================
def _build_world_kinetic_phone(facts: dict[str, Any], handle: str) -> dict[str, str]:
    imgs = facts["imgs"]
    b = facts["brand"].upper()
    notifs = "".join(
        f'<div class="kp-notif" id="kp-nf-{i}">'
        f'  <span class="kp-nf-ic">{html.escape(facts["monogram"])}</span>'
        f'  <div><strong>{html.escape(facts["source"])} · now</strong><p>{html.escape(_trunc(txt, 58))}</p></div>'
        f"</div>"
        for i, txt in enumerate(facts["bullets"][:2])
    )
    scenes = f"""
      <div class="sc-layer" id="scene-0" style="opacity:1;">
        {_img(imgs[0], "sc-bg-cover kp-img-dim", "s0-img")}
        <div class="kp-lock-clock">9:41</div>
        <div class="kp-lock-badge">{html.escape(facts['stat'])} · {html.escape(b)}</div>
      </div>
      <div class="sc-layer kp-notif-bg" id="scene-1" style="opacity:0;">
        {_img(imgs[1], "sc-bg-cover kp-blur")}
        <div class="kp-notifs-col">{notifs}</div>
      </div>
      <div class="sc-layer kp-app-bg" id="scene-2" style="opacity:0;">
        <div class="kp-app-pad">
          <div class="kp-app-h">{html.escape(facts['setup_label'])}</div>
          <div class="kp-app-photo">{_img(imgs[2], "full-cover", "s2-img")}</div>
          <p class="kp-app-p">{html.escape(_trunc(facts['bullets'][2], 88))}</p>
        </div>
      </div>
      <div class="sc-layer kp-wid-bg" id="scene-3" style="opacity:0;">
        <div class="kp-widget">
          <span class="kp-wk">{html.escape(facts['stat_label'])}</span>
          <div class="kp-wnum">{html.escape(facts['stat'])}</div>
          <p class="kp-wsub">{html.escape(_trunc(facts['stat_sub'], 76))}</p>
        </div>
      </div>
      <div class="sc-layer kp-cc-bg" id="scene-4" style="opacity:0;">
        <div class="kp-cc-wrap">
          <div class="kp-cc-tile win"><span>{html.escape(facts['upside_lbl'])}</span><p>{html.escape(_trunc(facts['upside_txt'], 74))}</p></div>
          <div class="kp-cc-tile catch"><span>{html.escape(facts['catch_lbl'])}</span><p>{html.escape(_trunc(facts['catch_txt'], 74))}</p></div>
        </div>
      </div>
      <div class="sc-layer kp-wid-bg" id="scene-5" style="opacity:0;">
        <div class="kp-widget">
          <span class="kp-wk">YOUR CALL</span>
          <div class="kp-cq">{html.escape(facts['prompt_q'])}</div>
          <div class="kp-vbtn a" id="s5-va">{html.escape(facts['opt_a'])}</div>
          <div class="kp-vbtn b" id="s5-vb">{html.escape(facts['opt_b'])}</div>
          <div class="kp-hl">{html.escape(handle)}</div>
        </div>
      </div>
    """

    body_html = f"""
      <div class="kp-fog"></div>
      <!-- Giant Bold Depth Typography LAYERED BEHIND the 3D Titanium iPhone! -->
      <div class="kp-bg-word" id="kp-bg-word">{html.escape(b)}</div>
      <!-- Foreground Floating Spec Chips -->
      <div class="kp-float-chip left" id="kp-fc-1">{html.escape(facts['stat'])}</div>
      <div class="kp-float-chip right" id="kp-fc-2">{html.escape(facts['source'].upper())}</div>
      <div class="camera-stage"><div class="camera-rig" id="camera-rig" style="top:500px;left:275px;">{build_iphone_pro_html(scenes, time_label="9:41")}</div></div>
    """

    css = f"""
      #root {{ background: radial-gradient(circle at 50% 42%, rgba(var(--pop-rgb), 0.42) 0%, #0a1020 55%, #04060d 100%); }}
      .kp-fog {{ position: absolute; inset: 0; background: radial-gradient(circle at 50% 56%, rgba(var(--pop-rgb), 0.32), transparent 62%); pointer-events: none; z-index: 1; }}
      .kp-bg-word {{
        position: absolute; top: 430px; left: 0; right: 0; text-align: center; z-index: 4; pointer-events: none;
        font-family: 'Anton', Impact, sans-serif; font-size: 210px; line-height: 0.9; letter-spacing: 0.02em;
        color: rgba(255, 255, 255, 0.14); white-space: nowrap;
      }}
      .kp-float-chip {{
        position: absolute; z-index: 32; padding: 14px 24px; border-radius: 18px;
        background: rgba(15, 20, 34, 0.92); border: 2px solid var(--pop);
        font-family: 'Space Grotesk', sans-serif; font-size: 26px; font-weight: 900; color: #ffffff;
        box-shadow: 0 22px 54px rgba(0, 0, 0, 0.72), 0 0 36px rgba(var(--pop-rgb), 0.45);
      }}
      .kp-float-chip.left {{ top: 820px; left: 48px; }}
      .kp-float-chip.right {{ top: 1090px; right: 48px; }}
      .camera-stage {{ position: absolute; inset: 0; perspective: 1800px; z-index: 15; }}
      .camera-rig {{ position: absolute; transform-origin: center center; transform-style: preserve-3d; }}
      {DEVICE_MOCKUP_CSS}
      .full-cover {{ width: 100%; height: 100%; object-fit: cover; display: block; }}
      .sc-bg-cover {{ position: absolute; inset: 0; width: 100%; height: 100%; object-fit: cover; display: block; }}
      .sc-layer {{ position: absolute; inset: 0; overflow: hidden; }}
      .kp-img-dim {{ filter: brightness(0.68); }} .kp-blur {{ filter: blur(18px) brightness(0.45); transform: scale(1.08); }}
      .kp-lock-clock {{ position: relative; z-index: 5; margin-top: 120px; text-align: center; font-size: 98px; font-weight: 800; letter-spacing: -0.04em; text-shadow: 0 10px 30px rgba(0,0,0,0.65); }}
      .kp-lock-badge {{ position: absolute; bottom: 90px; left: 32px; right: 32px; z-index: 5; padding: 16px 20px; border-radius: 20px; background: rgba(10,12,18,0.82); border: 1.5px solid var(--pop); text-align: center; font-size: 22px; font-weight: 800; }}
      .kp-notifs-col {{ position: relative; z-index: 5; padding: 110px 24px; display: flex; flex-direction: column; gap: 18px; }}
      .kp-notif {{ padding: 20px; border-radius: 22px; background: rgba(255,255,255,0.94); color: #0f172a; display: flex; gap: 14px; align-items: flex-start; box-shadow: 0 18px 40px rgba(0,0,0,0.45); }}
      .kp-nf-ic {{ flex: 0 0 44px; height: 44px; border-radius: 12px; background: var(--pop); color: var(--on-pop); font-weight: 900; display: flex; align-items: center; justify-content: center; }}
      .kp-notif strong {{ font-size: 13px; color: #64748b; display: block; margin-bottom: 4px; }}
      .kp-notif p {{ font-size: 19px; font-weight: 800; line-height: 1.26; }}
      .kp-app-bg {{ background: #0d1220; }}
      .kp-app-pad {{ padding: 88px 24px 30px 24px; display: flex; flex-direction: column; gap: 18px; }}
      .kp-app-h {{ font-family: 'JetBrains Mono', monospace; font-size: 14px; font-weight: 900; color: var(--pop); letter-spacing: 0.14em; }}
      .kp-app-photo {{ width: 100%; height: 420px; border-radius: 22px; overflow: hidden; }}
      .kp-app-p {{ font-size: 23px; font-weight: 700; line-height: 1.28; color: #f8fafc; }}
      .kp-wid-bg {{ background: radial-gradient(circle at 50% 45%, rgba(var(--pop-rgb), 0.34), #080c16 74%); display: flex; align-items: center; justify-content: center; padding: 30px; }}
      .kp-widget {{ width: 100%; text-align: center; display: flex; flex-direction: column; align-items: center; gap: 16px; }}
      .kp-wk {{ font-family: 'JetBrains Mono', monospace; font-size: 15px; font-weight: 900; letter-spacing: 0.16em; color: var(--pop); }}
      .kp-wnum {{ font-family: 'Space Grotesk', sans-serif; font-size: 86px; font-weight: 900; line-height: 1.0; color: #ffffff; }}
      .kp-wsub {{ font-size: 22px; line-height: 1.3; color: #e2e8f0; }}
      .kp-cc-bg {{ background: #090d18; padding: 92px 24px; }}
      .kp-cc-wrap {{ display: flex; flex-direction: column; gap: 18px; }}
      .kp-cc-tile {{ padding: 26px; border-radius: 24px; background: rgba(255,255,255,0.08); border: 1.5px solid rgba(255,255,255,0.16); }}
      .kp-cc-tile.win {{ border-color: var(--pop); background: rgba(var(--pop-rgb), 0.16); }}
      .kp-cc-tile span {{ font-family: 'JetBrains Mono', monospace; font-size: 13px; font-weight: 900; color: var(--pop); display: block; margin-bottom: 8px; }}
      .kp-cc-tile.catch span {{ color: #fb923c; }}
      .kp-cc-tile p {{ font-size: 23px; font-weight: 800; line-height: 1.26; }}
      .kp-cq {{ font-family: 'Space Grotesk', sans-serif; font-size: 30px; font-weight: 900; line-height: 1.15; }}
      .kp-vbtn {{ width: 100%; padding: 20px; border-radius: 16px; font-size: 24px; font-weight: 900; }}
      .kp-vbtn.a {{ background: var(--pop); color: var(--on-pop); }}
      .kp-vbtn.b {{ background: rgba(255,255,255,0.12); border: 1.5px solid rgba(255,255,255,0.3); }}
      .kp-hl {{ font-family: 'JetBrains Mono', monospace; font-size: 15px; color: rgba(255,255,255,0.75); margin-top: 8px; }}
    """

    js = """
      tl.fromTo("#kp-bg-word", { y: 30 }, { y: -40, duration: totalDur, ease: "none" }, 0);
      (CFG.beats || []).forEach((b, i) => {
        const t0 = b.start;
        const dur = Math.max(1.5, b.end - b.start);
        if (i > 0) {
          tl.to("#scene-" + (i - 1), { opacity: 0, duration: 0.26 }, Math.max(0, t0 - 0.08));
          tl.fromTo("#scene-" + i, { opacity: 0 }, { opacity: 1, duration: 0.28 }, Math.max(0, t0 - 0.06));
        } else {
          tl.set("#scene-0", { opacity: 1 }, 0);
        }
        if (i === 0) {
          tl.fromTo("#camera-rig", { scale: 0.84, y: 40, rotationZ: -4.2 }, { scale: 0.92, y: 0, rotationZ: -2.0, duration: dur, ease: "power2.out" }, t0);
          tl.fromTo("#kp-fc-1", { x: -120, opacity: 0 }, { x: 0, opacity: 1, duration: 0.65, ease: "back.out(1.7)" }, t0 + 0.35);
          tl.fromTo("#kp-fc-2", { x: 120, opacity: 0 }, { x: 0, opacity: 1, duration: 0.65, ease: "back.out(1.7)" }, t0 + 0.55);
        } else if (i === 1) {
          tl.to(["#kp-fc-1", "#kp-fc-2"], { opacity: 0, duration: 0.30 }, t0);
          tl.to("#camera-rig", { scale: 1.12, y: 15, rotationZ: 1.8, duration: 0.85, ease: "power3.inOut" }, t0);
          tl.fromTo("#kp-nf-0", { y: -70, opacity: 0 }, { y: 0, opacity: 1, duration: 0.55, ease: "back.out(1.5)" }, t0 + 0.30);
          tl.fromTo("#kp-nf-1", { y: -70, opacity: 0 }, { y: 0, opacity: 1, duration: 0.55, ease: "back.out(1.5)" }, t0 + 1.15);
        } else if (i === 2) {
          tl.to("#camera-rig", { scale: 1.16, y: 20, rotationZ: -1.6, duration: 0.85, ease: "power3.inOut" }, t0);
        } else if (i === 3) {
          tl.to("#camera-rig", { scale: 1.24, y: 30, rotationZ: 0.0, duration: 0.85, ease: "power3.inOut" }, t0);
        } else if (i === 4) {
          tl.to("#camera-rig", { scale: 1.10, y: 12, rotationZ: 1.8, duration: 0.85, ease: "power3.inOut" }, t0);
        } else {
          tl.to("#camera-rig", { scale: 0.96, y: 0, rotationZ: -1.0, duration: 0.85, ease: "power3.inOut" }, t0);
        }
      });
    """
    return {"html": body_html, "css": css, "js": js, "caption_mode": "figma_top"}


def build_world_bundle(
    style: str,
    facts: dict[str, Any],
    *,
    handle: str,
    date_label: str,
) -> dict[str, str]:
    """Dispatch to Chrono Byte's unified Motion-UI worlds or legacy specialty worlds."""
    if style == "motion_ui_dark":
        return build_motion_ui_world(facts, handle=handle, editorial=False)
    if style == "motion_ui_editorial":
        return build_motion_ui_world(facts, handle=handle, editorial=True)
    if style == "cinema_trailer_3d":
        return _build_world_cinema_trailer(facts, handle)
    if style == "paper_docu_vox":
        return _build_world_paper_docu(facts, handle, date_label)
    if style == "neon_hud_hardware":
        return _build_world_neon_hud(facts, handle)
    if style == "kinetic_phone_glow":
        return _build_world_kinetic_phone(facts, handle)
    return _build_world_apple_keynote(facts, handle, date_label)
