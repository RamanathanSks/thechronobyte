# Chrono Byte — Automated Tech, Gaming, Film & Space News Publisher

An MIT-licensed Python automation that monitors **76 curated tech, AI, hardware, gaming, film, career, India tech, and space feeds plus 8 structured public APIs** (GitHub Top 100, Hugging Face Top 100, arXiv AI Papers, Steam Charts, Product Hunt, Hacker News, CISA KEV Security, and Spaceflight News), verifies original publisher articles, and publishes twice daily to **Threads** and **Instagram** (alternating between bespoke **HTML5/CSS3 Carousels** and **45-second 6-beat AI Reels** with neural voiceover, synthesized music/SFX, and karaoke captions).

## Project Structure

```text
.
├── poster/                      # Core Python package (run with `python -m poster`)
│   ├── cli.py                   # CLI entry point (--save-card, --save-reel, --source, token refresh)
│   ├── pipeline.py              # Daily orchestration (RunOptions, StoryBundle, preview/publish)
│   ├── config.py                # Environment parsers & shared limits/timeouts
│   ├── reporting.py             # UTC logging, GitHub Step Summary, secret-safe error formatting
│   ├── news/                    # Feed catalog (76 feeds + 8 APIs), HTTPS fetch, HTML verify, trends, dedup
│   ├── ai/                      # Gemini & Groq JSON clients + zero-duplicate AI slide visuals
│   ├── content/                 # Storyboard, 45s Reel script, Threads & Instagram copy/hashtags
│   ├── render/
│   │   ├── carousel/            # 1080×1350 carousel builder, HTML renderer + styles.css, Pillow fallback
│   │   └── reel/                # 1080×1920 30fps Reels: HyperFrames dynamic composer + FFmpeg HUD fallback, audio mastering
│   ├── publish/                 # Meta Graph clients (Threads & IG), media hosting, quota/spacing guards
│   └── utils/                   # Pure text helpers, deterministic seeds, perceptual image dedup
├── hyperframes_studio/          # Node.js 22 + GSAP + HyperFrames runtime for 3D motion-graphics Reels
├── tests/                       # 130+ offline unit & integration tests (zero live network calls)
├── docs/
│   ├── ARCHITECTURE.md          # Package map, data flow & where to edit common things
│   └── CONFIGURATION.md         # Full environment variable reference
├── post_daily.py                # Thin CLI wrapper delegating to `poster.cli:main`
├── pyproject.toml               # Package metadata, Ruff lint config & console script entry point
├── SOURCES.md                   # Approved publisher catalog & provenance notes
└── .github/workflows/daily_post.yml  # Twice-daily CI schedule (03:17 & 15:17 UTC)
```

See [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) for the module map and [docs/CONFIGURATION.md](docs/CONFIGURATION.md) for every environment variable.

## Quick Start

```sh
python -m venv .venv
# PowerShell: .\.venv\Scripts\Activate.ps1
# macOS/Linux: source .venv/bin/activate
python -m pip install -r requirements.txt
```

### Run locally (always safe preview by default)

```sh
# Preview today's story (DRY_RUN defaults to true)
python -m poster

# Save a local carousel preview + caption (no posts sent)
python -m poster --save-card preview/card.jpg

# Save a local 45s Reel MP4 + cover + caption (no posts sent)
python -m poster --save-reel preview/reel.mp4

# Preview a code-level breakdown of the next breakout or Top 100 starred GitHub repo
python -m poster --source github-top-repos --save-reel preview/github_repo.mp4

# Preview an architecture-level breakdown of the next trending or Top 100 Hugging Face model
python -m poster --source huggingface-top-models --save-reel preview/hf_model.mp4

# Preview any structured API source (arxiv, steam-charts, product-hunt, hacker-news, cisa-security, spaceflight)
python -m poster --source arxiv --save-reel preview/arxiv.mp4

# Renew long-lived Meta tokens locally (refused in CI)
THREADS_ACCESS_TOKEN="..." python -m poster --refresh-token
IG_ACCESS_TOKEN="..." python -m poster --refresh-ig-token
```

> `python post_daily.py ...` remains supported as a thin wrapper around `python -m poster`.

### Tests & Linting

```sh
# Run the full offline test suite
python -m unittest discover -s tests -v

# Lint with Ruff (optional dev dependency: pip install -e ".[dev]")
ruff check poster tests post_daily.py
```

## Sources and Accuracy

Every run scans **76 approved RSS/newsroom/sitemap endpoints plus 8 structured public APIs** (see [poster/news/catalog.py](poster/news/catalog.py), [poster/news/special_sources.py](poster/news/special_sources.py), and [SOURCES.md](SOURCES.md)).

Before any candidate story can be selected:

1. **Strict HTTPS & host checks:** Feeds, newsrooms, and articles must use HTTPS on their approved publisher hostname. Credentials in URLs, unusual ports, and unapproved redirects are rejected before following.
2. **Original page verification:** The fetched HTML page must confirm the headline via H1 or publisher metadata, and any canonical URL must stay on the approved domain.
3. **Freshness & provenance:** Publication dates must fall within `MAX_NEWS_AGE_HOURS` (default `72`, range `1`–`168`) with no future timestamps. Original article metadata takes precedence over feed dates; Atom `updated` timestamps require original publication metadata.
4. **Rumor & price guards:** Rumor/leak stories are explicitly labeled (`RUMOR`) across Threads, captions, carousels, and Reels. Price stories require an explicit amount, original currency, and market in the article paragraph and are never presented as live retailer quotes.
5. **Cross-outlet deduplication:** Recent published posts are inspected to skip already-covered stories even when reported by a different outlet, while preferring publisher variety.

Every GitHub Actions run appends the source URL, check time, date basis, and SHA-256 fingerprint of the fetched HTML to `$GITHUB_STEP_SUMMARY`.

## GitHub Actions Automation

`.github/workflows/daily_post.yml` runs twice daily (`03:17 UTC` = Morning Carousel, `15:17 UTC` = Evening 45s AI Reel) and supports manual `workflow_dispatch` runs with `dry_run` and `ig_format` (`auto` / `carousel` / `reel`) inputs.

### Repository Secrets & Variables

- **Secrets:** `THREADS_USER_ID`, `THREADS_ACCESS_TOKEN`, `IG_USER_ID`, `IG_ACCESS_TOKEN`, `GEMINI_API_KEY` (optional), `GROQ_API_KEY` (optional), `IMGBB_API_KEY` (optional; otherwise uses the repo's `ig-media` branch via `GITHUB_TOKEN`).
- **Variables:** Set `ENABLE_THREADS_POSTING=true` and/or `ENABLE_INSTAGRAM_POSTING=true` under **Settings → Secrets and variables → Actions → Variables** to allow live publishing. Leaving both unset keeps every run in `DRY_RUN` preview mode.

Copy [.env.example](.env.example) to `.env` for local configuration, or see [docs/CONFIGURATION.md](docs/CONFIGURATION.md) for all tuning flags (rate-limit guards, cooldown intervals, renderer choice, voice providers, and retention pruning).

## License

[MIT](LICENSE)
