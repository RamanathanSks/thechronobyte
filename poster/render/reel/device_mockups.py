"""Photorealistic CSS/SVG 3D hardware shells (MacBook Pro & Titanium iPhone Pro) for HyperFrames Reels.

Designed to render razor-sharp at up to 2.4x macro camera zoom inside Chromium without heavy GPU
dependencies: machined Space-Black aluminum bezels, authentic macOS camera notch, scissor-switch
QWERTY keyboard deck with speaker grilles & Force Touch trackpad, subtle glass sheen, and an
animated macOS pointer + glowing accent cursor orb with concentric click ripples.
"""

from __future__ import annotations

import html


def _build_macbook_keyboard_html() -> str:
    """Build an authentic Space-Black MacBook Pro QWERTY keyboard grid."""
    fn_keys = [
        ("esc", "w-esc"), ("F1", ""), ("F2", ""), ("F3", ""), ("F4", ""), ("F5", ""),
        ("F6", ""), ("F7", ""), ("F8", ""), ("F9", ""), ("F10", ""), ("F11", ""), ("F12", ""), ("", "w-pwr"),
    ]
    row1 = [
        ("~", ""), ("1", ""), ("2", ""), ("3", ""), ("4", ""), ("5", ""), ("6", ""),
        ("7", ""), ("8", ""), ("9", ""), ("0", ""), ("-", ""), ("=", ""), ("delete", "w-del"),
    ]
    row2 = [
        ("tab", "w-tab"), ("Q", ""), ("W", ""), ("E", ""), ("R", ""), ("T", ""), ("Y", ""),
        ("U", ""), ("I", ""), ("O", ""), ("P", ""), ("[", ""), ("]", ""), ("\\", ""),
    ]
    row3 = [
        ("caps", "w-caps"), ("A", ""), ("S", ""), ("D", ""), ("F", ""), ("G", ""), ("H", ""),
        ("J", ""), ("K", ""), ("L", ""), (";", ""), ("'", ""), ("return", "w-ret"),
    ]
    row4 = [
        ("shift", "w-lsh"), ("Z", ""), ("X", ""), ("C", ""), ("V", ""), ("B", ""), ("N", ""),
        ("M", ""), (",", ""), (".", ""), ("/", ""), ("shift", "w-rsh"),
    ]
    row5 = [
        ("fn", ""), ("ctrl", ""), ("opt", ""), ("command", "w-cmd"), ("", "w-space"),
        ("command", "w-cmd"), ("opt", ""), ("◀", "w-arr"), ("▲▼", "w-arr"), ("▶", "w-arr"),
    ]

    rows_html: list[str] = []
    for r_idx, row in enumerate((fn_keys, row1, row2, row3, row4, row5)):
        extra = " kb-fn-row" if r_idx == 0 else (" kb-bot-row" if r_idx == 5 else "")
        keys = "".join(
            f'<span class="kb-key {cls}">{html.escape(lbl)}</span>' if cls else f'<span class="kb-key">{html.escape(lbl)}</span>'
            for lbl, cls in row
        )
        rows_html.append(f'<div class="kb-row{extra}">{keys}</div>')
    return "".join(rows_html)


def build_macbook_pro_html(screen_scenes_html: str, *, date_label: str = "Fri Dec 19  9:41 AM") -> str:
    """Wrap live HTML scenes inside a photorealistic 3D tilted Space-Black MacBook Pro rig."""
    kb_html = _build_macbook_keyboard_html()
    return f"""
<div class="device-rig macbook-rig" id="device-rig">
  <!-- Upper Display Assembly -->
  <div class="mb-lid">
    <div class="mb-bezel">
      <!-- Authentic MacBook Pro Camera Notch -->
      <div class="mb-notch"><span class="mb-cam-lens"></span></div>
      <!-- Live 16:10 Retina Screen Viewport -->
      <div class="mb-screen" id="device-screen">
        <!-- Authentic macOS Menu Bar -->
        <div class="macos-menubar" id="macos-menubar">
          <div class="mb-menu-left">
            <svg class="apple-mark" viewBox="0 0 16 16" width="12" height="12" xmlns="http://www.w3.org/2000/svg"><path d="M8 1 L14 8 L8 15 L2 8 Z" fill="currentColor"/></svg>
            <span class="menu-app" id="menu-app-name">ChronoByte</span>
            <span>File</span><span>Edit</span><span>View</span><span>Window</span><span>Help</span>
          </div>
          <div class="mb-menu-right">
            <span class="menu-dot"></span>
            <span class="menu-batt"><i></i></span>
            <span class="menu-clock">{html.escape(date_label)}</span>
          </div>
        </div>

        <!-- All Choreographed Screen Scenes -->
        <div class="screen-stage" id="screen-stage">
          {screen_scenes_html}
        </div>

        <!-- Cinematic Diagonal Scanner Laser Sweep (animated on Beat 2) -->
        <div class="scan-beam" id="scan-beam"></div>

        <!-- Animated macOS Pointer + Glowing Brand Cursor Orb + Concentric Click Ripples -->
        <div class="cursor-layer" id="cursor-layer">
          <div class="click-ripple r1" id="click-ripple-1"></div>
          <div class="click-ripple r2" id="click-ripple-2"></div>
          <div class="cursor-orb" id="cursor-orb"></div>
          <svg class="cursor-arrow" id="cursor-arrow" viewBox="0 0 32 36" width="34" height="38" xmlns="http://www.w3.org/2000/svg">
            <path d="M4 3 L4 29 L11.2 22.4 L16.2 33 L20.2 31.1 L15.2 20.5 L25 20.5 Z"
                  fill="#0b0d12" stroke="#ffffff" stroke-width="2.2" stroke-linejoin="round"/>
          </svg>
        </div>

        <!-- Subtle Anti-Reflective Display Glass Sheen -->
        <div class="screen-glare"></div>
      </div>
    </div>
    <!-- Display Hinge Strip -->
    <div class="mb-hinge"></div>
  </div>

  <!-- Perspective-Tilted Space-Gray Aluminum Keyboard Deck -->
  <div class="mb-base-wrap">
    <div class="mb-base">
      <div class="mb-deck-top">
        <div class="mb-speaker left"></div>
        <div class="mb-kb-well">{kb_html}</div>
        <div class="mb-speaker right"></div>
      </div>
      <div class="mb-trackpad"></div>
      <div class="mb-lip-notch"></div>
    </div>
    <div class="mb-front-edge"></div>
  </div>
</div>
"""


def build_iphone_pro_html(screen_scenes_html: str, *, time_label: str = "9:41") -> str:
    """Wrap live HTML scenes inside a photorealistic 3D Titanium iPhone Pro rig for mobile stories."""
    return f"""
<div class="device-rig iphone-rig" id="device-rig">
  <div class="ip-chassis">
    <!-- Side Titanium Hardware Buttons -->
    <div class="ip-btn-action"></div>
    <div class="ip-btn-vol-up"></div>
    <div class="ip-btn-vol-dn"></div>
    <div class="ip-btn-power"></div>

    <div class="ip-bezel">
      <div class="ip-screen" id="device-screen">
        <!-- iOS Status Bar + Dynamic Island -->
        <div class="ios-statusbar">
          <span class="ios-time">{html.escape(time_label)}</span>
          <div class="ios-island"><span class="ios-cam"></span></div>
          <div class="ios-icons">
            <span class="ios-sig"><i></i><i></i><i></i><i></i></span>
            <span class="ios-batt"><i></i></span>
          </div>
        </div>

        <!-- All Choreographed Screen Scenes -->
        <div class="screen-stage iphone-screen-stage" id="screen-stage">
          {screen_scenes_html}
        </div>

        <!-- Cinematic Scanner Sweep -->
        <div class="scan-beam" id="scan-beam"></div>

        <!-- Animated Touch / Pointer Indicator + Concentric Click Ripples -->
        <div class="cursor-layer" id="cursor-layer">
          <div class="click-ripple r1" id="click-ripple-1"></div>
          <div class="click-ripple r2" id="click-ripple-2"></div>
          <div class="cursor-orb" id="cursor-orb"></div>
          <svg class="cursor-arrow" id="cursor-arrow" viewBox="0 0 32 36" width="32" height="36" xmlns="http://www.w3.org/2000/svg">
            <path d="M4 3 L4 29 L11.2 22.4 L16.2 33 L20.2 31.1 L15.2 20.5 L25 20.5 Z"
                  fill="#0b0d12" stroke="#ffffff" stroke-width="2.2" stroke-linejoin="round"/>
          </svg>
        </div>

        <div class="ios-home-bar"></div>
        <div class="screen-glare"></div>
      </div>
    </div>
  </div>
</div>
"""


DEVICE_MOCKUP_CSS = """
  /* ============== 3D MACBOOK PRO HARDWARE RIG ============== */
  .macbook-rig {
    position: relative;
    width: 980px;
    transform-style: preserve-3d;
    display: flex;
    flex-direction: column;
    align-items: center;
  }
  .mb-lid {
    position: relative;
    width: 890px;
    border-radius: 26px 26px 10px 10px;
    background: linear-gradient(145deg, #3c414c 0%, #1c1f26 22%, #0e1015 100%);
    padding: 3px;
    box-shadow:
      0 42px 110px rgba(0, 0, 0, 0.88),
      0 0 0 1px rgba(255, 255, 255, 0.14),
      0 0 110px rgba(var(--pop-rgb), 0.18);
  }
  .mb-bezel {
    position: relative;
    width: 100%;
    background: #06070a;
    border-radius: 23px 23px 7px 7px;
    padding: 12px 12px 14px 12px;
    box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.14);
  }
  .mb-notch {
    position: absolute;
    top: 12px;
    left: 50%;
    transform: translateX(-50%);
    width: 124px;
    height: 24px;
    background: #050608;
    border-radius: 0 0 11px 11px;
    z-index: 60;
    display: flex;
    align-items: center;
    justify-content: center;
  }
  .mb-cam-lens {
    width: 8px;
    height: 8px;
    border-radius: 50%;
    background: radial-gradient(circle at 35% 35%, #2a3c5f, #090b10 70%);
    border: 1px solid rgba(255, 255, 255, 0.08);
  }
  .mb-screen {
    position: relative;
    width: 860px;
    height: 556px;
    border-radius: 12px 12px 4px 4px;
    overflow: hidden;
    background: #090b10;
  }
  .mb-hinge {
    width: 720px;
    height: 10px;
    margin: 0 auto;
    background: linear-gradient(180deg, #090a0e 0%, #242830 55%, #0a0c10 100%);
    border-radius: 0 0 4px 4px;
  }

  /* Perspective-Tilted Space-Gray Keyboard Deck */
  .mb-base-wrap {
    position: relative;
    width: 964px;
    margin-top: -4px;
    perspective: 1100px;
  }
  .mb-base {
    width: 964px;
    height: 365px;
    background: linear-gradient(180deg, #525763 0%, #464b56 14%, #3c404a 55%, #2f333c 100%);
    border-radius: 12px 12px 26px 26px;
    padding: 18px 26px 18px 26px;
    transform: rotateX(40deg);
    transform-origin: top center;
    box-shadow:
      inset 0 2px 1px rgba(255, 255, 255, 0.32),
      inset 0 -3px 6px rgba(0, 0, 0, 0.45),
      0 42px 80px rgba(0, 0, 0, 0.85);
    display: flex;
    flex-direction: column;
    align-items: center;
    justify-content: space-between;
  }
  .mb-deck-top {
    width: 100%;
    display: flex;
    align-items: stretch;
    gap: 14px;
  }
  .mb-speaker {
    width: 44px;
    border-radius: 6px;
    background-image: radial-gradient(rgba(12, 14, 18, 0.65) 1.1px, transparent 1.1px);
    background-size: 5px 5px;
    opacity: 0.72;
  }
  .mb-kb-well {
    flex: 1;
    background: #14161b;
    border-radius: 10px;
    padding: 8px;
    box-shadow: inset 0 2px 6px rgba(0, 0, 0, 0.85), 0 1px 0 rgba(255, 255, 255, 0.14);
    display: flex;
    flex-direction: column;
    gap: 5px;
  }
  .kb-row {
    display: flex;
    gap: 5px;
    height: 31px;
  }
  .kb-fn-row { height: 22px; }
  .kb-bot-row { height: 34px; }
  .kb-key {
    flex: 1;
    background: linear-gradient(180deg, #23262e 0%, #191b22 100%);
    border-radius: 4px;
    border: 1px solid rgba(255, 255, 255, 0.06);
    box-shadow: 0 2px 0 #090a0d;
    color: rgba(255, 255, 255, 0.56);
    font-family: 'Inter', 'Plus Jakarta Sans', sans-serif;
    font-size: 9px;
    font-weight: 500;
    display: flex;
    align-items: center;
    justify-content: center;
    letter-spacing: 0.02em;
  }
  .kb-key.w-esc, .kb-key.w-del, .kb-key.w-tab { flex: 1.5; }
  .kb-key.w-caps, .kb-key.w-ret { flex: 1.85; }
  .kb-key.w-lsh, .kb-key.w-rsh { flex: 2.3; }
  .kb-key.w-cmd { flex: 1.35; font-size: 7.5px; }
  .kb-key.w-space { flex: 5.2; }
  .kb-key.w-arr { flex: 0.9; font-size: 7.5px; }
  .kb-key.w-pwr { flex: 1; border-radius: 50%; max-width: 24px; }

  .mb-trackpad {
    width: 340px;
    height: 112px;
    border-radius: 10px;
    background: linear-gradient(180deg, #4b505c 0%, #404550 100%);
    border: 1px solid rgba(0, 0, 0, 0.38);
    box-shadow: inset 0 1px 2px rgba(255, 255, 255, 0.14);
  }
  .mb-lip-notch {
    position: absolute;
    bottom: 0;
    left: 50%;
    transform: translateX(-50%);
    width: 110px;
    height: 6px;
    border-radius: 0 0 6px 6px;
    background: rgba(15, 17, 22, 0.55);
  }
  .mb-front-edge {
    width: 892px;
    height: 10px;
    margin: -72px auto 0 auto;
    border-radius: 0 0 18px 18px;
    background: linear-gradient(180deg, #272b33 0%, #15171c 100%);
    box-shadow: 0 18px 40px rgba(0, 0, 0, 0.85);
  }

  /* macOS Menu Bar */
  .macos-menubar {
    position: absolute;
    top: 0; left: 0; right: 0;
    height: 26px;
    padding: 0 14px;
    background: rgba(10, 12, 18, 0.42);
    display: flex;
    align-items: center;
    justify-content: space-between;
    font-family: 'Inter', 'Plus Jakarta Sans', sans-serif;
    font-size: 11px;
    font-weight: 500;
    color: rgba(255, 255, 255, 0.88);
    z-index: 45;
  }
  .mb-menu-left, .mb-menu-right { display: flex; align-items: center; gap: 11px; }
  .apple-mark { font-size: 13px; }
  .menu-app { font-weight: 700; }
  .menu-dot { width: 8px; height: 8px; border-radius: 50%; background: var(--pop); box-shadow: 0 0 8px var(--pop); }
  .menu-batt {
    width: 18px; height: 9px; border-radius: 2px;
    border: 1px solid rgba(255,255,255,0.72);
    padding: 1px; display: inline-flex;
  }
  .menu-batt i { display: block; width: 100%; height: 100%; background: #ffffff; border-radius: 1px; }

  /* ============== 3D TITANIUM IPHONE PRO RIG ============== */
  .iphone-rig {
    position: relative;
    width: 530px;
    transform-style: preserve-3d;
    display: flex;
    justify-content: center;
  }
  .ip-chassis {
    position: relative;
    width: 510px;
    height: 1020px;
    border-radius: 68px;
    background: linear-gradient(145deg, #4f5563 0%, #262a33 25%, #16181f 75%, #373c47 100%);
    padding: 6px;
    box-shadow:
      0 50px 130px rgba(0, 0, 0, 0.92),
      0 0 0 1px rgba(255, 255, 255, 0.18),
      0 0 110px rgba(var(--pop-rgb), 0.22);
  }
  .ip-btn-action { position: absolute; left: -4px; top: 180px; width: 4px; height: 38px; border-radius: 3px 0 0 3px; background: #454b57; }
  .ip-btn-vol-up { position: absolute; left: -4px; top: 245px; width: 4px; height: 72px; border-radius: 3px 0 0 3px; background: #454b57; }
  .ip-btn-vol-dn { position: absolute; left: -4px; top: 334px; width: 4px; height: 72px; border-radius: 3px 0 0 3px; background: #454b57; }
  .ip-btn-power  { position: absolute; right: -4px; top: 270px; width: 4px; height: 108px; border-radius: 0 3px 3px 0; background: #454b57; }
  .ip-bezel {
    width: 100%;
    height: 100%;
    border-radius: 62px;
    background: #050608;
    padding: 13px;
  }
  .ip-screen {
    position: relative;
    width: 100%;
    height: 100%;
    border-radius: 50px;
    overflow: hidden;
    background: #090b10;
  }
  .ios-statusbar {
    position: absolute;
    top: 14px; left: 26px; right: 26px;
    height: 32px;
    display: flex;
    align-items: center;
    justify-content: space-between;
    z-index: 60;
    color: #ffffff;
    font-family: 'Inter', 'Plus Jakarta Sans', sans-serif;
    font-size: 15px;
    font-weight: 700;
  }
  .ios-island {
    width: 126px; height: 32px;
    border-radius: 99px;
    background: #020305;
    display: flex; align-items: center; justify-content: flex-end; padding-right: 12px;
  }
  .ios-cam { width: 11px; height: 11px; border-radius: 50%; background: radial-gradient(circle at 35% 35%, #2a3c5f, #06080d 72%); }
  .ios-icons { display: flex; align-items: center; gap: 8px; }
  .ios-sig { display: inline-flex; align-items: flex-end; gap: 2px; height: 11px; }
  .ios-sig i { width: 3px; background: #ffffff; border-radius: 1px; display: block; }
  .ios-sig i:nth-child(1) { height: 4px; }
  .ios-sig i:nth-child(2) { height: 6px; }
  .ios-sig i:nth-child(3) { height: 8px; }
  .ios-sig i:nth-child(4) { height: 11px; }
  .ios-batt { width: 22px; height: 11px; border-radius: 3px; border: 1.5px solid rgba(255,255,255,0.8); padding: 1.5px; display: inline-flex; }
  .ios-batt i { width: 100%; height: 100%; background: #ffffff; border-radius: 1px; display: block; }
  .ios-home-bar {
    position: absolute;
    bottom: 10px; left: 50%;
    transform: translateX(-50%);
    width: 148px; height: 5px;
    border-radius: 99px;
    background: rgba(255, 255, 255, 0.72);
    z-index: 60;
  }

  /* ============== SHARED SCREEN EFFECTS (GLARE, SCAN BEAM, CURSOR) ============== */
  .screen-stage {
    position: absolute;
    inset: 0;
    overflow: hidden;
  }
  .screen-glare {
    position: absolute;
    inset: 0;
    pointer-events: none;
    z-index: 55;
    background: linear-gradient(118deg, rgba(255,255,255,0.09) 0%, rgba(255,255,255,0.02) 32%, transparent 48%, transparent 100%);
  }
  .scan-beam {
    position: absolute;
    top: -120px;
    left: -260px;
    width: 200px;
    height: 980px;
    transform: rotate(18deg);
    background: linear-gradient(90deg, transparent 0%, rgba(56, 189, 248, 0.16) 40%, rgba(125, 211, 252, 0.92) 50%, rgba(56, 189, 248, 0.18) 62%, transparent 100%);
    box-shadow: 0 0 42px rgba(56, 189, 248, 0.65);
    opacity: 0;
    pointer-events: none;
    z-index: 50;
  }
  .cursor-layer {
    position: absolute;
    top: 0; left: 0;
    width: 0; height: 0;
    z-index: 54;
    pointer-events: none;
    opacity: 0;
  }
  .cursor-arrow {
    position: absolute;
    top: -3px; left: -3px;
    filter: drop-shadow(0 6px 10px rgba(0, 0, 0, 0.55));
  }
  .cursor-orb {
    position: absolute;
    top: -22px; left: -22px;
    width: 44px; height: 44px;
    border-radius: 50% 50% 50% 6px;
    transform: rotate(-45deg);
    background: radial-gradient(circle at 35% 35%, #ffffff 0%, var(--pop) 48%, rgba(var(--pop-rgb), 0.9) 100%);
    border: 2.5px solid #ffffff;
    box-shadow: 0 8px 24px rgba(var(--pop-rgb), 0.72);
    opacity: 0;
  }
  .click-ripple {
    position: absolute;
    top: -36px; left: -36px;
    width: 72px; height: 72px;
    border-radius: 50%;
    border: 2.5px solid var(--pop);
    opacity: 0;
    transform: scale(0.2);
  }
  .click-ripple.r2 {
    border-width: 1.5px;
    border-color: rgba(255, 255, 255, 0.7);
  }
"""
