"""Custom illustrated 30 FPS animated SVG host character ('Byte') for HyperFrames Reels.

Every facial feature and gesture group has an explicit DOM ID so GSAP can animate:
- 9 Preston Blair lip-sync mouth shapes (#mouth-X through #mouth-H)
- Smooth eye blinks (#char-eyelids)
- 6 beat-matched brow/eye emotion overlays (#brows-excited .. #brows-asking)
- 4 expressive arm/hand poses (#arm-wave, #arm-open, #arm-point-up, #arm-chin)
- Natural idle breathing (#char-body) and head sway (#char-head)
- Live brand-color synced headphones LED, visor glint, and hoodie trim via CSS var(--pop)
"""

from __future__ import annotations


def build_host_character_svg() -> str:
    """Return the self-contained animated SVG markup for Chrono Byte's host character ('Byte')."""
    return """<svg id="host-svg" viewBox="0 0 320 340" width="300" height="318" xmlns="http://www.w3.org/2000/svg" aria-label="Byte AI Tech Host">
  <defs>
    <radialGradient id="studioAura" cx="50%" cy="55%" r="50%">
      <stop offset="0%" stop-color="var(--pop)" stop-opacity="0.34"/>
      <stop offset="68%" stop-color="var(--pop)" stop-opacity="0.09"/>
      <stop offset="100%" stop-color="var(--pop)" stop-opacity="0"/>
    </radialGradient>
    <linearGradient id="hoodieGrad" x1="0%" y1="0%" x2="100%" y2="100%">
      <stop offset="0%" stop-color="#202536"/>
      <stop offset="100%" stop-color="#111420"/>
    </linearGradient>
    <linearGradient id="skinGrad" x1="25%" y1="0%" x2="75%" y2="100%">
      <stop offset="0%" stop-color="#fbd2b4"/>
      <stop offset="100%" stop-color="#eab38c"/>
    </linearGradient>
    <linearGradient id="hairGrad" x1="0%" y1="0%" x2="100%" y2="100%">
      <stop offset="0%" stop-color="#23283d"/>
      <stop offset="100%" stop-color="#0f121d"/>
    </linearGradient>
    <linearGradient id="visorGlint" x1="0%" y1="0%" x2="100%" y2="100%">
      <stop offset="0%" stop-color="#ffffff" stop-opacity="0.32"/>
      <stop offset="50%" stop-color="var(--pop)" stop-opacity="0.16"/>
      <stop offset="100%" stop-color="#ffffff" stop-opacity="0.04"/>
    </linearGradient>
    <filter id="neonGlow" x="-25%" y="-25%" width="150%" height="150%">
      <feGaussianBlur stdDeviation="3.5" result="blur"/>
      <feMerge>
        <feMergeNode in="blur"/>
        <feMergeNode in="SourceGraphic"/>
      </feMerge>
    </filter>
  </defs>

  <!-- Studio backdrop halo -->
  <circle cx="160" cy="184" r="146" fill="url(#studioAura)"/>
  <circle cx="160" cy="184" r="126" fill="rgba(10,12,20,0.62)" stroke="var(--pop)" stroke-opacity="0.45" stroke-width="2.5"/>

  <!-- Breathing torso & hoodie -->
  <g id="char-body" style="transform-origin: 160px 320px;">
    <!-- Hoodie shoulders -->
    <path d="M 62 325 C 66 254, 102 228, 160 228 C 218 228, 254 254, 258 325 Z" fill="url(#hoodieGrad)" stroke="#313954" stroke-width="2.5"/>
    <!-- Brand-accent collar & zipper stripe -->
    <path d="M 116 234 Q 160 264 204 234" fill="none" stroke="var(--pop)" stroke-width="5" stroke-linecap="round" filter="url(#neonGlow)"/>
    <line x1="160" y1="252" x2="160" y2="322" stroke="var(--pop)" stroke-opacity="0.65" stroke-width="3" stroke-linecap="round"/>
    <!-- Subtle chest badge -->
    <rect x="184" y="272" width="38" height="20" rx="6" fill="rgba(255,255,255,0.08)" stroke="var(--pop)" stroke-width="1.5"/>
    <text x="203" y="286" text-anchor="middle" fill="var(--pop)" font-family="monospace" font-size="11" font-weight="700">CB</text>
    <!-- Neck -->
    <rect x="142" y="198" width="36" height="38" rx="14" fill="#df9f77"/>
    <path d="M 142 214 Q 160 226 178 214" fill="rgba(0,0,0,0.14)"/>

    <!-- Head + Hair + Headphones + Face -->
    <g id="char-head" style="transform-origin: 160px 206px;">
      <!-- Headphone band behind hair -->
      <path d="M 86 146 C 84 62, 236 62, 234 146" fill="none" stroke="#1c2130" stroke-width="14" stroke-linecap="round"/>
      <path d="M 88 142 C 88 68, 232 68, 232 142" fill="none" stroke="var(--pop)" stroke-width="3.5" stroke-linecap="round" opacity="0.85"/>

      <!-- Left & Right studio headphone earcups -->
      <rect x="70" y="128" width="24" height="54" rx="12" fill="#181d2c" stroke="#3c4663" stroke-width="2"/>
      <rect x="74" y="139" width="7" height="32" rx="3.5" fill="var(--pop)" filter="url(#neonGlow)"/>
      <rect x="226" y="128" width="24" height="54" rx="12" fill="#181d2c" stroke="#3c4663" stroke-width="2"/>
      <rect x="239" y="139" width="7" height="32" rx="3.5" fill="var(--pop)" filter="url(#neonGlow)"/>

      <!-- Ears -->
      <ellipse cx="98" cy="155" rx="10" ry="15" fill="#eab38c"/>
      <ellipse cx="222" cy="155" rx="10" ry="15" fill="#eab38c"/>

      <!-- Face contour -->
      <path d="M 102 128 C 102 88, 218 88, 218 128 L 216 164 C 214 202, 188 218, 160 218 C 132 218, 106 202, 104 164 Z" fill="url(#skinGrad)"/>

      <!-- Warm cheek highlights -->
      <ellipse cx="122" cy="168" rx="11" ry="6" fill="#ff8f7c" opacity="0.24"/>
      <ellipse cx="198" cy="168" rx="11" ry="6" fill="#ff8f7c" opacity="0.24"/>

      <!-- Stylized swept tech hair -->
      <path d="M 96 138 C 94 78, 140 60, 178 66 C 216 72, 230 98, 224 138 C 216 116, 200 102, 174 102 C 154 102, 134 114, 118 118 C 108 120, 102 128, 96 138 Z" fill="url(#hairGrad)"/>
      <!-- Hair accent lock -->
      <path d="M 134 86 Q 162 72 192 84" fill="none" stroke="var(--pop)" stroke-opacity="0.45" stroke-width="3" stroke-linecap="round"/>

      <!-- Eyes -->
      <g id="char-eyes">
        <!-- Left Eye -->
        <ellipse cx="134" cy="146" rx="11" ry="12" fill="#ffffff"/>
        <circle cx="136" cy="146" r="6.5" fill="#182032"/>
        <circle cx="138" cy="143" r="2.4" fill="#ffffff"/>
        <!-- Right Eye -->
        <ellipse cx="186" cy="146" rx="11" ry="12" fill="#ffffff"/>
        <circle cx="184" cy="146" r="6.5" fill="#182032"/>
        <circle cx="186" cy="143" r="2.4" fill="#ffffff"/>
        <!-- Eyelids for smooth blinks (scaleY: 0 -> 1 -> 0) -->
        <g id="char-eyelids" style="transform-origin: 160px 134px; transform: scaleY(0);">
          <rect x="120" y="133" width="28" height="27" rx="10" fill="#efb892"/>
          <rect x="172" y="133" width="28" height="27" rx="10" fill="#efb892"/>
          <path d="M 122 152 Q 134 157 146 152" fill="none" stroke="#222638" stroke-width="2.6" stroke-linecap="round"/>
          <path d="M 174 152 Q 186 157 198 152" fill="none" stroke="#222638" stroke-width="2.6" stroke-linecap="round"/>
        </g>
      </g>

      <!-- Subtle translucent tech glasses rim -->
      <rect x="115" y="132" width="38" height="28" rx="9" fill="url(#visorGlint)" stroke="var(--pop)" stroke-opacity="0.7" stroke-width="2"/>
      <rect x="167" y="132" width="38" height="28" rx="9" fill="url(#visorGlint)" stroke="var(--pop)" stroke-opacity="0.7" stroke-width="2"/>
      <line x1="153" y1="145" x2="167" y2="145" stroke="var(--pop)" stroke-opacity="0.85" stroke-width="2.4"/>

      <!-- Nose -->
      <path d="M 160 154 L 157 166 Q 160 169 164 166" fill="none" stroke="#c88d67" stroke-width="2.4" stroke-linecap="round"/>

      <!-- 6 Emotion Eyebrow Groups (toggled per beat by GSAP) -->
      <g id="brows-explaining" opacity="1">
        <path d="M 121 125 Q 134 120 146 124" fill="none" stroke="#181c2b" stroke-width="4" stroke-linecap="round"/>
        <path d="M 174 124 Q 186 120 199 125" fill="none" stroke="#181c2b" stroke-width="4" stroke-linecap="round"/>
      </g>
      <g id="brows-excited" opacity="0">
        <path d="M 120 121 Q 134 113 147 119" fill="none" stroke="#181c2b" stroke-width="4.2" stroke-linecap="round"/>
        <path d="M 173 119 Q 186 113 200 121" fill="none" stroke="#181c2b" stroke-width="4.2" stroke-linecap="round"/>
      </g>
      <g id="brows-pointing" opacity="0">
        <path d="M 121 124 Q 134 118 147 123" fill="none" stroke="#181c2b" stroke-width="4" stroke-linecap="round"/>
        <path d="M 173 121 Q 186 115 199 122" fill="none" stroke="#181c2b" stroke-width="4" stroke-linecap="round"/>
      </g>
      <g id="brows-amazed" opacity="0">
        <path d="M 120 118 Q 134 109 147 117" fill="none" stroke="#181c2b" stroke-width="4.4" stroke-linecap="round"/>
        <path d="M 173 117 Q 186 109 200 118" fill="none" stroke="#181c2b" stroke-width="4.4" stroke-linecap="round"/>
      </g>
      <g id="brows-skeptical" opacity="0">
        <path d="M 121 127 Q 134 126 147 128" fill="none" stroke="#181c2b" stroke-width="4.2" stroke-linecap="round"/>
        <path d="M 173 123 Q 186 113 199 121" fill="none" stroke="#181c2b" stroke-width="4.2" stroke-linecap="round"/>
      </g>
      <g id="brows-asking" opacity="0">
        <path d="M 121 120 Q 134 115 147 122" fill="none" stroke="#181c2b" stroke-width="4" stroke-linecap="round"/>
        <path d="M 173 122 Q 186 115 199 120" fill="none" stroke="#181c2b" stroke-width="4" stroke-linecap="round"/>
      </g>

      <!-- 9 Preston Blair Lip-Sync Mouth Shapes (exact millisecond sync by GSAP!) -->
      <g id="char-mouths">
        <!-- X: Rest gentle confident smile -->
        <g id="mouth-X" opacity="1">
          <path d="M 145 186 Q 160 194 175 186" fill="none" stroke="#4a2420" stroke-width="3.6" stroke-linecap="round"/>
        </g>
        <!-- A: Closed pressed lips (M, B, P) -->
        <g id="mouth-A" opacity="0">
          <path d="M 144 188 Q 160 189 176 188" fill="none" stroke="#4a2420" stroke-width="4.2" stroke-linecap="round"/>
        </g>
        <!-- B: Clenched teeth consonants (S, T, K, N, D) -->
        <g id="mouth-B" opacity="0">
          <rect x="145" y="182" width="30" height="10" rx="5" fill="#4a1d1f"/>
          <rect x="147" y="183" width="26" height="4.5" rx="2" fill="#ffffff"/>
        </g>
        <!-- C: Medium open vowel (E, EH, I) -->
        <g id="mouth-C" opacity="0">
          <path d="M 143 182 Q 160 180 177 182 C 177 196, 143 196, 143 182 Z" fill="#4a1d1f"/>
          <path d="M 146 183 L 174 183 L 172 187 L 148 187 Z" fill="#ffffff"/>
          <ellipse cx="160" cy="193" rx="9" ry="3.5" fill="#d96b6b"/>
        </g>
        <!-- D: Wide open vowel (A, AH, AA) -->
        <g id="mouth-D" opacity="0">
          <path d="M 142 180 Q 160 178 178 180 C 179 201, 141 201, 142 180 Z" fill="#3f1619"/>
          <path d="M 145 181 L 175 181 L 173 186 L 147 186 Z" fill="#ffffff"/>
          <ellipse cx="160" cy="196" rx="11" ry="4.5" fill="#dc6c6c"/>
        </g>
        <!-- E: Rounded vowel (O, OH) -->
        <g id="mouth-E" opacity="0">
          <ellipse cx="160" cy="189" rx="11" ry="10.5" fill="#3f1619" stroke="#783d36" stroke-width="2"/>
          <ellipse cx="160" cy="194" rx="6" ry="3.5" fill="#dc6c6c"/>
        </g>
        <!-- F: Upper teeth on lower lip (F, V) -->
        <g id="mouth-F" opacity="0">
          <path d="M 145 184 Q 160 183 175 184 L 173 190 Q 160 192 147 190 Z" fill="#ffffff" stroke="#4a2420" stroke-width="2"/>
          <path d="M 146 190 Q 160 194 174 190" fill="none" stroke="#994d42" stroke-width="3" stroke-linecap="round"/>
        </g>
        <!-- G: Tongue behind teeth (L, TH) -->
        <g id="mouth-G" opacity="0">
          <path d="M 144 182 Q 160 180 176 182 C 176 195, 144 195, 144 182 Z" fill="#4a1d1f"/>
          <rect x="148" y="182" width="24" height="4" rx="2" fill="#ffffff"/>
          <path d="M 150 190 Q 160 185 170 190 Q 160 195 150 190 Z" fill="#e57373"/>
        </g>
        <!-- H: Puckered tight round (OO, W, R) -->
        <g id="mouth-H" opacity="0">
          <ellipse cx="160" cy="189" rx="7.5" ry="7.5" fill="#3f1619" stroke="#783d36" stroke-width="2.2"/>
        </g>
      </g>
    </g>

    <!-- 4 Expressive Arm / Gesture Overlays (switched smoothly by emotion) -->
    <!-- Pose 1: Open explaining gesture -->
    <g id="arm-open" opacity="1" style="transform-origin: 242px 292px;">
      <path d="M 232 288 C 248 268, 266 254, 276 242" fill="none" stroke="#22283c" stroke-width="20" stroke-linecap="round"/>
      <circle cx="279" cy="236" r="14" fill="url(#skinGrad)"/>
      <path d="M 271 229 L 284 220 M 277 234 L 292 227" stroke="#eab38c" stroke-width="5" stroke-linecap="round"/>
    </g>
    <!-- Pose 2: Pointing UP directly toward the animated visual stage! -->
    <g id="arm-point-up" opacity="0" style="transform-origin: 244px 288px;">
      <path d="M 232 288 C 254 252, 266 220, 270 184" fill="none" stroke="#22283c" stroke-width="20" stroke-linecap="round"/>
      <circle cx="271" cy="176" r="13" fill="url(#skinGrad)"/>
      <line x1="271" y1="168" x2="271" y2="144" stroke="#fbd2b4" stroke-width="7" stroke-linecap="round"/>
      <circle cx="271" cy="138" r="5" fill="var(--pop)" filter="url(#neonGlow)"/>
    </g>
    <!-- Pose 3: Excited energy hand raise -->
    <g id="arm-wave" opacity="0" style="transform-origin: 78px 288px;">
      <path d="M 86 288 C 66 258, 56 230, 54 198" fill="none" stroke="#22283c" stroke-width="20" stroke-linecap="round"/>
      <circle cx="53" cy="188" r="14" fill="url(#skinGrad)"/>
      <path d="M 44 179 L 40 164 M 52 176 L 52 160 M 60 179 L 64 166" stroke="#fbd2b4" stroke-width="5" stroke-linecap="round"/>
    </g>
    <!-- Pose 4: Skeptical / thinking hand near chin -->
    <g id="arm-chin" opacity="0" style="transform-origin: 120px 288px;">
      <path d="M 102 290 C 114 254, 128 232, 144 218" fill="none" stroke="#22283c" stroke-width="19" stroke-linecap="round"/>
      <circle cx="148" cy="214" r="12" fill="url(#skinGrad)"/>
    </g>
  </g>
</svg>"""
