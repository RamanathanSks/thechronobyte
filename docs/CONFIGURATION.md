# Configuration Reference

All runtime behavior is controlled via environment variables (see `.env.example` for a copyable local template). Missing `DRY_RUN` always defaults to safe preview mode (`DRY_RUN=true`).

## Core Pipeline

| Variable | Default | Description |
| --- | --- | --- |
| `DRY_RUN` | `true` | `true` previews locally without calling Threads/Instagram publish APIs; `false` publishes live. |
| `ENABLE_THREADS` | `true` | Enable/disable Threads post generation and publishing. |
| `ENABLE_INSTAGRAM` | `false` | Enable/disable Instagram carousel/Reel rendering and publishing. |
| `IG_POST_FORMAT` | `reel` | Instagram is **Reels-only** by default (unset, `reel`, `auto`, and `alternate` all publish dynamic Reels on every run). Set `carousel` explicitly only for local carousel previews. |
| `ALLOW_IG_CAROUSEL_FALLBACK` | `false` | When `false` (default), a Reel render failure never falls back to posting an Instagram carousel. |
| `MAX_CAROUSEL_SLIDES` | `10` | Maximum Instagram carousel slides (`2`–`10`); slides scale dynamically to fit all key facts without cutting content. |
| `MAX_NEWS_AGE_HOURS` | `72` | Story freshness window (`1`–`168`). |
| `STRICT_SOURCE_MODE` | `true` | `true` preserves publisher wording with zero LLM rewriting; `false` enables Gemini/Groq Creative Director. |
| `ENABLE_GOOGLE_TRENDS` | `true` | Pull Google Trends RSS (`US`, `IN`) to boost trending stories, tags, and hashtags. |
| `ENABLE_SOCIAL_TRENDS` | auto | Pull live Reddit (`r/technology`, `r/LocalLLaMA`, `r/gaming`, `r/movies`, `r/cscareerquestions`) + Hacker News velocity signals. |
| `ENABLE_TREND_RANKING` | auto | Rank verified candidates by a 0–100 social-trend, cross-outlet consensus, velocity, freshness & category-rotation score. |
| `ENABLE_GITHUB_TOP_REPOS` | auto | Enable/disable scanning GitHub's Top 100 starred + breakout repositories with code-level inspection. |
| `ENABLE_HF_TOP_MODELS` | auto | Enable/disable scanning Hugging Face's Top 100 liked + trending models with `config.json` architecture inspection. |
| `ENABLE_SPECIAL_SOURCES` | auto | Enable/disable the 6 structured public APIs (arXiv AI Papers, Steam Charts, Product Hunt, Hacker News, CISA Security KEV, Spaceflight News). |
| `HF_TOKEN` | *(empty)* | Optional Hugging Face bearer token for higher Hub API rate limits. |
| `NEWS_SOURCE_MODE` | `all` | `all`, `feeds`, `github_top_repos`, `huggingface_top_models`, `arxiv`, `steam_charts`, `product_hunt`, `hacker_news`, `cisa_security`, or `spaceflight` (also `--source` CLI flag). |

## Meta Credentials & Publishing

| Variable | Default | Description |
| --- | --- | --- |
| `THREADS_USER_ID` | *(empty)* | Numeric Threads user ID (or `me`). |
| `THREADS_ACCESS_TOKEN` | *(empty)* | Long-lived Threads OAuth 2.0 user token (60-day TTL). |
| `THREADS_REPLY_CONTROL` | `everyone` | `everyone`, `accounts_you_follow`, `mentioned_only`, or `followers_only`. |
| `IG_USER_ID` | *(empty)* | Numeric Instagram Business/Creator Graph user ID. |
| `IG_ACCESS_TOKEN` | *(empty)* | Long-lived Instagram / Facebook Graph access token. |

## Media Hosting (Instagram)

Instagram's Graph API requires public HTTPS URLs for images and Reel videos. Resolution priority:

1. `IG_IMAGE_URL` / `IG_VIDEO_URL` (+ optional `IG_COVER_URL`) — explicit override URLs
2. `IMGBB_API_KEY` — uploads carousel JPEGs to ImgBB (24h TTL; Reels require GitHub or `IG_VIDEO_URL`)
3. `GITHUB_TOKEN` + `GITHUB_REPOSITORY` — pushes JPEGs/MP4s to the orphan `ig-media` branch and serves via `raw.githubusercontent.com`

| Variable | Default | Description |
| --- | --- | --- |
| `IG_MEDIA_RETENTION_DAYS` | `0` | When `> 0`, deletes `ig-media` assets older than N days after each publish (CI uses `14`). |

## AI Creative Director & Imagery

| Variable | Default | Description |
| --- | --- | --- |
| `GEMINI_API_KEY` | *(empty)* | Gemini API key (sent via `x-goog-api-key` header, never in URLs). |
| `GEMINI_MODEL` | `gemini-2.5-flash` | Preferred Gemini text/JSON model (falls back to `gemini-2.5-flash-lite`). |
| `GEMINI_IMAGE_MODEL` | `gemini-nano-banana-2.1` | Preferred Google AI Studio image model via Interactions API (falls back to `gemini-3.1-flash-lite-image` & `gemini-nano-banana-3`, then Flux). |
| `ENABLE_AI_VIDEO_BROLL` | `false` | Opt-in (`true`) to generate a 9:16 vertical AI B-roll clip via Google AI Studio (paid tier; keeps $0/month HyperFrames motion when `false`). |
| `GEMINI_VIDEO_MODEL` | `gemini-omni-1.2-flash` | Google AI Studio video generation model used when `ENABLE_AI_VIDEO_BROLL=true`. |
| `GROQ_API_KEY` | *(empty)* | Optional Groq API key (fallback LLM when Gemini is absent/rate-limited). |
| `GROQ_MODEL` | `llama-3.3-70b-versatile` | Preferred Groq model for AI direction. |
| `ENABLE_AI_IMAGES` | auto | `true`/`false` to fill slides/beats lacking distinct source photos with relatable AI visuals. |
| `ENABLE_FREE_FLUX_FALLBACK` | `true` | Allow Pollinations Flux image fallback when Gemini image generation is unavailable. |
| `POLLINATIONS_API_KEY` | *(empty)* | Optional Pollinations bearer token. |

## Rendering & Audio

| Variable | Default | Description |
| --- | --- | --- |
| `CARD_RENDERER` | `auto` | `auto` (headless Chrome with Pillow fallback), `html`, or `pillow`. |
| `CARD_STYLE` | *(empty)* | Force a specific carousel style (`pubity_flash`, `cinema_spotlight`, `verge_magazine`, `cyber_bento`, `swiss_brutalist`, `complex_highlight`, `social_breaking`, `liquid_glass_2026`, `zine_collage`). |
| `ALLOW_REMOTE_FONTS` | `true` | `false` disables Google Fonts network stylesheet links (used in offline tests). |
| `CHROME_BIN` | *(empty)* | Explicit path to Chrome/Chromium binary (auto-detected if omitted). |
| `FFMPEG_BIN` | *(empty)* | Explicit path to FFmpeg binary (falls back to `imageio-ffmpeg`). |
| `REEL_ENGINE` | `auto` | `auto` (HyperFrames dynamic studio with FFmpeg fallback), `hyperframes`, or `ffmpeg`. |
| `REEL_DELIVERY_STYLE` | auto | Optional override for the 10 news-mapped delivery styles (`breaking_hot_buzz`, `sensitive_serious`, `casual_friend`, `funny_playful`, `rumor_detective`, `versus_debate`, `hype_drop`, `deep_lab_nerdy`, `future_moonshot`, `builder_hacker`). |
| `REEL_CINEMA_STYLE` | `ai_director` | `ai_director` (default) lets Gemini/Groq author 100% bespoke HTML5 + CSS3 + SVG + GSAP HyperFrames Reels per story; falls back automatically to `dynamic` (procedural composer) offline or on error. Set `dynamic` to force procedural mode. |
| `ENABLE_AI_HYPERFRAMES_DIRECTOR` | `true` | Enable/disable AI-authored bespoke HyperFrames compositions (requires `STRICT_SOURCE_MODE=false` and `GEMINI_API_KEY` or `GROQ_API_KEY`). |
| `HYPERFRAMES_QUALITY` | `standard` | HyperFrames capture quality (`draft`, `standard`, or `high`). |
| `HYPERFRAMES_WORKERS` | auto | Explicit worker count (`1`–`8`) for HyperFrames rendering (CI defaults to `--low-memory-mode`). |
| `HYPERFRAMES_STUDIO_DIR` | `hyperframes_studio` | Override path to the Node.js HyperFrames studio directory. |
| `HYPERFRAMES_FFPROBE_PATH` | *(empty)* | Explicit path to `ffprobe` binary (auto-detected or resolved via `ffprobe-static`). |
| `ENABLE_REEL_TTS` | auto | `true` enables neural voiceover; `false` uses offline silent track with word timing estimation. |
| `REEL_VOICE_PROVIDER` | `edge` | `edge` (Microsoft Edge neural voices) or `gemini` (Gemini TTS preview). |
| `REEL_VOICE_RATE` | `+0%` | Edge TTS speaking rate adjustment (e.g. `+0%` normal speed, `+5%`, `-5%`). |

## Live Meta Quota & Spacing Guards

| Variable | Default | Description |
| --- | --- | --- |
| `CHECK_META_LIMITS` | `false` | Enable live Meta `/threads_publishing_limit` & `/content_publishing_limit` checks before posting. |
| `MIN_POST_INTERVAL_HOURS` | `0` | Minimum hours required since the last published post on each platform (CI schedule uses `6`). |
| `MAX_THREADS_POSTS_PER_24H` | `meta` | Conservative 24h cap for Threads posts (CI uses `6`). |
| `MAX_IG_POSTS_PER_24H` | `meta` | Conservative 24h cap for Instagram posts (CI uses `3`). |
