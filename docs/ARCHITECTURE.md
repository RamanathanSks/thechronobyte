# Architecture Guide

Chrono Byte is structured as a modular Python package (`poster/`) separated by domain boundary, so you can modify any stage (feeds, AI prompts, CSS styles, video encoding, or Meta API clients) without wading through unrelated code.

## Pipeline Data Flow

```text
python -m poster (or post_daily.py)
   │
   ▼
poster/cli.py              Parse CLI flags, configure logging, catch/redact errors
   │
   ▼
poster/pipeline.py         Orchestrate one run (RunOptions + StoryBundle)
   ├── 1. poster/news/     Scan 76 feeds/newsrooms + 8 public APIs concurrently -> verify original HTML -> score trends -> dedup
   ├── 2. poster/news/assets.py   Download verified photos + scrape live publisher CSS palette
   ├── 3. poster/content/  Draft Threads copy, IG caption, carousel storyboard or 45s Reel script
   │       └── poster/ai/  Optional Gemini / Groq JSON direction + unique AI slide visuals
   ├── 4. poster/render/   Render 1080×1350 carousel JPEGs (HTML/Chrome or Pillow) OR 1080×1920 45s Reel MP4
   └── 5. poster/publish/  Enforce Meta quota/cooldown guards -> upload media -> publish to Threads & Instagram
```

## Package Map

| Layer | Directory / File | Responsibility |
| --- | --- | --- |
| **Entry & Orchestration** | `poster/cli.py`, `poster/__main__.py`, `post_daily.py` | CLI flags (`--save-card`, `--save-reel`, `--source`, `--refresh-token`, `--refresh-ig-token`) |
| | `poster/pipeline.py` | `RunOptions`, `StoryBundle`, preview vs. live publish flow |
| | `poster/config.py` | Environment variable parsers, shared HTTP timeouts & platform limits |
| | `poster/reporting.py` | UTC logging, startup config banner, GitHub Step Summary, secret-redacted errors |
| **News Discovery (`poster/news/`)** | `catalog.py` | All 76 approved feeds/newsrooms, host aliases, categories, emojis |
| | `http.py` | Hardened HTTPS fetcher restricted to approved publisher hosts |
| | `parsing.py` | RSS/Atom/newsroom/sitemap readers and HTML article extractors |
| | `verify.py` | Original-article headline/canonical/date checks, rumor guard, price evidence |
| | `theme.py` | Live publisher color & font scraping from article HTML + CSS |
| | `topics.py` | Topic eligibility patterns, Threads topic tags & category keys |
| | `trends.py` | Google Trends RSS + cross-feed entity buzz scoring |
| | `ranking.py` | 0–100 social-trend & people-interest ranker (Google Trends + Reddit + HN + consensus + velocity + freshness + category rotation) |
| | `dedup.py` | Cross-outlet duplicate detection & publisher variety scoring |
| | `github_repos.py` | GitHub Top 100 & breakout repos scanner + code-level tree/manifest/entrypoint/README analyzer |
| | `huggingface_models.py` | Hugging Face Top 100 & trending models scanner + `config.json`/safetensors/README architecture analyzer |
| | `special_sources.py` | 6 structured public APIs (arXiv AI Papers, Steam Charts, Product Hunt, Hacker News, CISA Security KEV, Spaceflight News) |
| | `selection.py` | Concurrent 76-feed + 8-API scan & winning-story selection (`get_topic_of_the_day`) |
| | `assets.py` | Verified photo download/dedup + stylesheet theme enrichment |
| **AI Providers (`poster/ai/`)** | `llm.py` | Thin Gemini & Groq JSON/text HTTP clients with model fallback |
| | `images.py` | Relatable prompt generation, Gemini/Pollinations Flux generation, zero-duplicate slot fill |
| **Content & Copy (`poster/content/`)** | `context.py` | Clean context blocks & high-signal bullet extraction |
| | `discussion.py` | Topic-tailored closing questions |
| | `storyboard.py` | Carousel creative direction (local deterministic + optional Gemini/Groq) |
| | `reel_script.py`, `reel_styles.py` | 10 dynamic Reel delivery styles (buzz, sensitive, casual, funny, detective, versus, hype, lab, future, builder) & interactive 6-beat scripting |
| | `threads.py` | 1- or 2-part Threads copy within the 500-byte limit |
| | `instagram.py` | Carousel & Reel captions + dynamic hashtag selection |
| **Rendering (`poster/render/`)** | `browser.py` | Headless Chrome/Chromium discovery & shared HTML helpers |
| | `fonts.py` | System font discovery & Pillow text wrapping |
| | `palette.py` | Dynamic HSV palette derivation & CSS custom properties |
| | `carousel/builder.py` | Carousel entry point (HTML/Chrome with Pillow fallback) |
| | `carousel/html.py` + `styles.css` | Bespoke 7-theme HTML5/CSS3 carousel generator |
| | `carousel/constants.py`, `primitives.py`, `slides.py` | Offline Pillow carousel renderer |
| | `reel/renderer.py` | 1080×1920 30 FPS Reel entry point (HyperFrames primary + FFmpeg HUD fallback) |
| | `reel/ai_director_hf.py` | **AI HyperFrames Creative Director** — Gemini/Groq authors bespoke HTML5 + CSS3 + inline SVG + GSAP 3.12 compositions per Reel with strict safety/determinism validation |
| | `reel/composer.py` | Automatic offline / emergency procedural Reel fallback engine (8 surfaces × 6 typography × 5 motion × modular per-beat scenes) |
| | `reel/hyperframes_engine.py`, `hyperframes_builder.py` | Node.js HyperFrames CLI runner, AI-first composition builder (with automatic procedural retry), & Meta-compliant FFmpeg muxing |
| | `reel/device_mockups.py`, `captions_kinetic.py` | 3D MacBook/iPhone CSS mockups & pause/beat-synced 2026 kinetic captions (`hormozi_pop`, `liquid_glass_pill`, `zine_marker`, etc.) |
| | `reel/hud.py` + `hud.css` + `themes/*.css` | Transparent 6-theme HTML/CSS Reel HUD plates (FFmpeg fallback path) |
| | `reel/audio.py` | Normal-speed neural TTS (Edge/Gemini), 4-act synthesized BGM, beat SFX & mastering |
| **Publishing (`poster/publish/`)** | `meta.py` | Shared Meta Graph credential validation, container polling, token refresh |
| | `threads.py` | Threads API container publish + timeout recovery |
| | `instagram.py` | Instagram single/carousel/Reel publish + ghost-publish (2207051) recovery |
| | `media_host.py` | Public HTTPS hosting (GitHub `ig-media` branch / ImgBB) + retention pruning |
| | `guards.py` | Live Meta 24h quota checks & minimum post cooldown enforcement |
| **Shared Utilities (`poster/utils/`)** | `text.py` | Pure Unicode/HTML cleaning, byte weighting & smart truncation |
| | `seeds.py` | Deterministic per-story hashes for layout/copy variation |
| | `imaging.py` | Aspect-crop-invariant perceptual duplicate detection & RGB flattening |

## Where to Edit Common Things

- **Add or edit a news source:** `poster/news/catalog.py` (plus `SOURCES.md`)
- **Tweak carousel visual styles / typography:** `poster/render/carousel/styles.css`
- **Tweak AI HyperFrames Creative Director prompt, safety rails, or creative directions:** `poster/render/reel/ai_director_hf.py`, `poster/render/reel/hyperframes_builder.py`
- **Tweak FFmpeg fallback Reel theme HUDs:** `poster/render/reel/themes/<theme>.css` or `poster/render/reel/hud.css`
- **Adjust AI prompts or style lists:** `poster/content/storyboard.py` (carousels) or `poster/content/reel_script.py` (Reels)
- **Adjust Reel voices, speech rate, BGM moods, or FFmpeg mastering:** `poster/render/reel/audio.py` and `poster/render/reel/renderer.py`
- **Adjust Threads/Instagram copy templates & hashtags:** `poster/content/threads.py`, `poster/content/instagram.py`, `poster/content/discussion.py`
- **Adjust Meta API rate-limit/retry/cooldown rules:** `poster/publish/guards.py`, `poster/publish/threads.py`, `poster/publish/instagram.py`
