"""End-to-end orchestration of one posting cycle.

The flow for a daily run is:

    select story -> download assets -> write copy -> (preview | guard + publish)

Each stage lives in its own package (``news``, ``content``, ``render``, ``publish``);
this module only wires them together and decides *what* runs based on ``RunOptions``.
"""

from __future__ import annotations

import hashlib
import logging
import os
import subprocess
import tempfile
import time
from dataclasses import dataclass, field
from pathlib import Path

import requests

from poster.config import (
    contact_label,
    parse_bool_env,
    parse_nonneg_int_env,
    resolve_ig_post_format,
    resolve_max_carousel_slides,
    should_allow_ai_images,
    should_allow_network_tts,
    should_check_meta_limits,
)
from poster.content.discussion import pick_discussion_question
from poster.content.instagram import (
    generate_instagram_caption,
    generate_instagram_reel_caption,
)
from poster.content.reel_script import prepare_reel_direction
from poster.content.storyboard import prepare_ai_direction
from poster.content.threads import generate_thread
from poster.news.assets import prepare_source_images, prepare_source_theme
from poster.news.selection import get_topic_of_the_day
from poster.news.topics import pick_topic_tag
from poster.publish.guards import (
    check_instagram_publish_guard,
    check_threads_publish_guard,
)
from poster.publish.instagram import (
    fetch_instagram_permalink,
    post_instagram_carousel,
    post_instagram_reel,
)
from poster.publish.media_host import (
    prune_old_github_media,
    resolve_card_image_url,
    resolve_reel_media_urls,
)
from poster.publish.meta import is_meta_auth_error
from poster.publish.threads import publish_thread
from poster.render.carousel.builder import render_news_card, render_news_carousel
from poster.render.reel.renderer import render_news_reel
from poster.reporting import (
    emit_github_annotation,
    format_runtime_error,
    log_pipeline_config,
    write_github_step_summary,
)

LOGGER = logging.getLogger(__name__)

_MB = 1024.0 * 1024.0


class ReelRenderError(RuntimeError):
    """Raised strictly when local Reel rendering fails BEFORE any Meta API call."""


# --------------------------------------------------------------------------- options & state
@dataclass(frozen=True)
class RunOptions:
    """What a daily run is allowed to do. Missing ``DRY_RUN`` always means preview."""

    dry_run: bool
    threads: bool
    instagram: bool
    ig_format: str  # "carousel" | "reel"

    @classmethod
    def from_env(cls) -> RunOptions:
        return cls(
            dry_run=parse_bool_env("DRY_RUN", "true") == "true",
            threads=parse_bool_env("ENABLE_THREADS", "true") == "true",
            instagram=parse_bool_env("ENABLE_INSTAGRAM", "false") == "true",
            ig_format=resolve_ig_post_format(),
        )

    @property
    def wants_reel(self) -> bool:
        return self.instagram and self.ig_format == "reel"


@dataclass
class StoryBundle:
    """Everything produced for one story before anything is rendered or published."""

    topic: dict
    source_images: list[dict] = field(default_factory=list)
    reel_script: dict | None = None
    posts: list[str] = field(default_factory=list)
    ig_caption: str = ""

    @property
    def topic_tag(self) -> str:
        return self.topic.get("topic_tag") or pick_topic_tag(self.topic)


# --------------------------------------------------------------------------- shared helpers
def _media_stem(topic: dict, suffix: str = "") -> str:
    slug = hashlib.sha256(topic["source_url"].encode("utf-8")).hexdigest()[:8]
    return f"{topic['published']:%Y%m%d}-{slug}{suffix}"


def prepare_story_assets(topic: dict, *, download: bool = True) -> list[dict]:
    """Fetch the publisher theme and verified source photos (or skip when Instagram is off)."""
    source_images: list[dict] = []
    if download:
        contact = contact_label()
        prepare_source_theme(topic, contact=contact)
        source_images = prepare_source_images(topic, contact=contact)
    topic["downloaded_image_count"] = len(source_images)
    return source_images


def _render_carousel(topic: dict, out_dir: Path | str, stem: str, source_images: list[dict]) -> list[Path]:
    return render_news_carousel(
        topic,
        out_dir,
        stem=stem,
        max_slides=resolve_max_carousel_slides(),
        discussion_prompt=topic.get("discussion_prompt") or pick_discussion_question(topic),
        source_images=source_images,
        allow_ai_images=should_allow_ai_images(),
    )


def _render_reel(
    topic: dict, video: Path, cover: Path, source_images: list[dict], script: dict | None
) -> dict:
    return render_news_reel(
        topic,
        video,
        cover_output_jpg=cover,
        source_images=source_images,
        reel_script=script,
        allow_ai_images=should_allow_ai_images(),
        allow_network_tts=should_allow_network_tts(),
    )


def _describe_reel(meta: dict) -> str:
    style_bit = f", style={meta['delivery_style']}" if meta.get("delivery_style") else ""
    return (
        f"{meta['duration']:.1f}s, {meta['size_bytes'] / _MB:.2f} MB, "
        f"template={meta.get('template', 'studio_glass')}{style_bit}, mood={meta['audio_mood']}"
    )


def _prune_hosted_media(*, explicit_url: str) -> None:
    """Delete expired media from the GitHub ``ig-media`` branch when retention is configured."""
    retention_days = parse_nonneg_int_env("IG_MEDIA_RETENTION_DAYS", 0)
    gh_token = os.getenv("GITHUB_TOKEN", "").strip()
    gh_repo = os.getenv("GITHUB_REPOSITORY", "").strip()
    uses_imgbb = bool(os.getenv("IMGBB_API_KEY", "").strip())
    if retention_days <= 0 or not gh_token or not gh_repo or explicit_url or uses_imgbb:
        return
    try:
        prune_old_github_media(gh_repo, gh_token, keep_days=retention_days)
    except (requests.RequestException, ValueError, KeyError, TypeError) as error:
        LOGGER.warning("[5/6 Host] Skipped ig-media cleanup (%s).", type(error).__name__)


# --------------------------------------------------------------------------- Instagram publishing
def publish_instagram_card(topic: dict, caption: str, source_images: list[dict] | None = None) -> str:
    """Render the carousel, upload slides to a public HTTPS host and publish to Instagram."""
    contact = contact_label()
    prepare_source_theme(topic, contact=contact)
    if source_images is None:
        source_images = prepare_source_images(topic, contact=contact)

    stem = _media_stem(topic)
    explicit_single_url = os.getenv("IG_IMAGE_URL", "").strip()

    with tempfile.TemporaryDirectory() as tmpdir:
        if explicit_single_url:
            card_path = render_news_card(
                topic,
                Path(tmpdir) / f"{stem}.jpg",
                source_images=source_images,
                allow_ai_images=should_allow_ai_images(),
            )
            image_urls = [resolve_card_image_url(card_path)]
        else:
            slide_paths = _render_carousel(topic, tmpdir, stem, source_images)
            image_urls = [resolve_card_image_url(p) for p in slide_paths]

    media_id = post_instagram_carousel(image_urls, caption)
    permalink = fetch_instagram_permalink(media_id)
    if permalink:
        LOGGER.info("[6/6 Instagram] Live post permalink: %s", permalink)
    _prune_hosted_media(explicit_url=explicit_single_url)
    return media_id


def publish_instagram_reel(topic: dict, caption: str, source_images: list[dict] | None = None) -> str:
    """Render the Reel MP4 + cover, upload to a public HTTPS host and publish to Instagram."""
    contact = contact_label()
    prepare_source_theme(topic, contact=contact)
    if source_images is None:
        source_images = prepare_source_images(topic, contact=contact)
    script = topic.get("reel_script") if isinstance(topic.get("reel_script"), dict) else prepare_reel_direction(topic)

    stem = _media_stem(topic, "-reel")
    explicit_video_url = os.getenv("IG_VIDEO_URL", "").strip()

    with tempfile.TemporaryDirectory() as tmpdir:
        video_path = Path(tmpdir) / f"{stem}.mp4"
        cover_path = Path(tmpdir) / f"{stem}-cover.jpg"
        if not explicit_video_url:
            try:
                _render_reel(topic, video_path, cover_path, source_images, script)
            except (RuntimeError, ValueError, OSError, subprocess.SubprocessError) as error:
                raise ReelRenderError(f"Local Reel render failed before upload: {error}") from error
        video_url, cover_url = resolve_reel_media_urls(video_path, cover_path)

    media_id = post_instagram_reel(video_url, caption, cover_url=cover_url, share_to_feed=True)
    permalink = fetch_instagram_permalink(media_id)
    if permalink:
        LOGGER.info("[6/6 Instagram] Live Reel permalink: %s", permalink)
    _prune_hosted_media(explicit_url=explicit_video_url)
    return media_id


# --------------------------------------------------------------------------- local preview commands
def save_card(target: Path, started: float) -> int:
    """Render the carousel + caption for today's story to disk (no network posting)."""
    topic = get_topic_of_the_day()
    if topic is None:
        LOGGER.info("Pipeline completed in %.2fs (no story to save).", time.monotonic() - started)
        return 0
    source_images = prepare_story_assets(topic)
    prepare_ai_direction(topic, source_images_count=len(source_images))
    slides = _render_carousel(topic, target.parent, target.stem, source_images)
    if slides and slides[0] != target:
        slides[0].replace(target)
        slides[0] = target
    caption = generate_instagram_caption(topic)
    caption_path = target.with_suffix(".caption.txt")
    caption_path.write_text(caption + "\n", encoding="utf-8")
    LOGGER.info(
        "Saved %d preview card slide(s) (%s) and Instagram caption to %s (%s chars; no posts sent)."
        "\n\n--- [Instagram Caption Preview] ---\n%s",
        len(slides),
        ", ".join(p.name for p in slides),
        caption_path,
        len(caption),
        caption,
    )
    LOGGER.info("Pipeline completed in %.2fs.", time.monotonic() - started)
    return 0


def save_reel(target: Path, started: float) -> int:
    """Render the Reel MP4 + cover + caption for today's story to disk (no network posting)."""
    topic = get_topic_of_the_day()
    if topic is None:
        LOGGER.info("Pipeline completed in %.2fs (no story to save).", time.monotonic() - started)
        return 0
    source_images = prepare_story_assets(topic)
    script = prepare_reel_direction(topic)
    if target.suffix.lower() != ".mp4":
        target = target.with_suffix(".mp4")
    cover_target = target.with_suffix(".cover.jpg")
    meta = _render_reel(topic, target, cover_target, source_images, script)
    caption = generate_instagram_reel_caption(topic, script)
    caption_path = target.with_suffix(".caption.txt")
    caption_path.write_text(caption + "\n", encoding="utf-8")
    LOGGER.info(
        "Saved 45s Reel preview %s (%.2f MB, %.2fs, template=%s, voice=%s, mood=%s), cover %s, and caption %s "
        "(no posts sent).\n\n--- [Instagram Reel Caption Preview] ---\n%s",
        target,
        meta["size_bytes"] / _MB,
        meta["duration"],
        meta.get("template", "studio_glass"),
        meta["voice_provider"],
        meta["audio_mood"],
        cover_target,
        caption_path,
        caption,
    )
    LOGGER.info("Pipeline completed in %.2fs.", time.monotonic() - started)
    return 0


# --------------------------------------------------------------------------- daily run
def build_story_bundle(topic: dict, options: RunOptions) -> StoryBundle:
    """Download assets and write all copy needed for the enabled platforms."""
    bundle = StoryBundle(topic=topic)
    bundle.source_images = prepare_story_assets(topic, download=options.instagram)
    prepare_ai_direction(topic, source_images_count=len(bundle.source_images))
    if options.wants_reel:
        bundle.reel_script = prepare_reel_direction(topic)
    if options.threads:
        bundle.posts = generate_thread(topic)
    if options.instagram:
        bundle.ig_caption = (
            generate_instagram_reel_caption(topic, bundle.reel_script)
            if options.ig_format == "reel"
            else generate_instagram_caption(topic)
        )
    return bundle


def _preview(bundle: StoryBundle, options: RunOptions) -> tuple[str, str]:
    """Log/render previews without calling any publishing API. Returns (threads_status, ig_status)."""
    topic = bundle.topic
    if options.threads:
        LOGGER.info(
            "DRY RUN: no Threads request made (%s part(s)). Post preview:\n%s\n[Topic: %s | Link card: %s]",
            len(bundle.posts),
            "\n\n--- [Reply in Thread] ---\n\n".join(bundle.posts),
            bundle.topic_tag,
            topic["source_url"],
        )
    ig_status = "Disabled"
    if options.wants_reel:
        stem = _media_stem(topic, "-reel")
        with tempfile.TemporaryDirectory() as tmpdir:
            meta = _render_reel(
                topic,
                Path(tmpdir) / f"{stem}.mp4",
                Path(tmpdir) / f"{stem}-cover.jpg",
                bundle.source_images,
                bundle.reel_script,
            )
        LOGGER.info(
            "DRY RUN: no Instagram request made (45s Reel %.2fs, %.2f MB, template=%s, voice=%s, mood=%s). "
            "Caption preview (%s chars):\n%s",
            meta["duration"],
            meta["size_bytes"] / _MB,
            meta.get("template", "studio_glass"),
            meta["voice_provider"],
            meta["audio_mood"],
            len(bundle.ig_caption),
            bundle.ig_caption,
        )
        ig_status = f"45s Reel rendered ({_describe_reel(meta)}) + caption previewed (dry run)"
    elif options.instagram:
        with tempfile.TemporaryDirectory() as tmpdir:
            slides = _render_carousel(topic, tmpdir, _media_stem(topic), bundle.source_images)
        LOGGER.info(
            "DRY RUN: no Instagram request made (%d carousel slide(s), %d source photo(s) ready). "
            "Caption preview (%s chars):\n%s",
            len(slides),
            len(bundle.source_images),
            len(bundle.ig_caption),
            bundle.ig_caption,
        )
        ig_status = f"{len(slides)}-slide carousel rendered + caption previewed (dry run)"
    threads_status = "Previewed (dry run)" if options.threads else "Disabled"
    return threads_status, ig_status


def _publish_threads(bundle: StoryBundle, check_limits: bool) -> tuple[str, bool]:
    allowed, reason = check_threads_publish_guard(len(bundle.posts)) if check_limits else (True, "OK")
    if not allowed:
        return f"Skipped ({reason})", True
    try:
        post_ids = publish_thread(bundle.posts, bundle.topic["source_url"], topic_tag=bundle.topic_tag)
    except (requests.RequestException, ValueError, RuntimeError, OSError) as error:
        detail = format_runtime_error(error)
        LOGGER.error("Threads publish failed: %s", detail)
        if is_meta_auth_error(error):
            emit_github_annotation(
                "error",
                "THREADS_ACCESS_TOKEN expired or invalid. Refresh locally via 'python -m poster --refresh-token' "
                "and update the GitHub Actions secret.",
            )
        return f"Failed ({detail})", False
    LOGGER.info(
        "Posted successfully to Threads (%s part(s), root ID: %s, topic: %s).",
        len(post_ids),
        post_ids[0],
        bundle.topic_tag,
    )
    return f"Published (`{', '.join(post_ids)}`)", True


def _publish_instagram(bundle: StoryBundle, options: RunOptions, check_limits: bool) -> tuple[str, bool]:
    allowed, reason = check_instagram_publish_guard() if check_limits else (True, "OK")
    if not allowed:
        return f"Skipped ({reason})", True
    try:
        if options.ig_format == "reel":
            try:
                ig_id = publish_instagram_reel(bundle.topic, bundle.ig_caption, source_images=bundle.source_images)
                LOGGER.info("Posted successfully to Instagram Reels (media ID: %s).", ig_id)
                return f"Published 45s Reel (media ID `{ig_id}`)", True
            except ReelRenderError as render_err:
                if parse_bool_env("ALLOW_IG_CAROUSEL_FALLBACK", "false") != "true":
                    raise
                # Optional fallback when explicitly enabled: Meta was never contacted yet.
                LOGGER.warning(
                    "Instagram Reel rendering failed before upload (%s); falling back to visual carousel.",
                    render_err,
                )
                emit_github_annotation(
                    "warning",
                    "Instagram Reel render failed before upload; automatically published visual carousel fallback.",
                )
                fallback_caption = generate_instagram_caption(bundle.topic)
                ig_id = publish_instagram_card(bundle.topic, fallback_caption, source_images=bundle.source_images)
                LOGGER.info("Posted successfully to Instagram via carousel fallback (media ID: %s).", ig_id)
                return f"Published carousel fallback after Reel render issue (media ID `{ig_id}`)", True
        ig_id = publish_instagram_card(bundle.topic, bundle.ig_caption, source_images=bundle.source_images)
        LOGGER.info("Posted successfully to Instagram (media ID: %s).", ig_id)
        return f"Published (media ID `{ig_id}`)", True
    except (requests.RequestException, ValueError, RuntimeError, OSError, subprocess.SubprocessError) as error:
        detail = format_runtime_error(error)
        LOGGER.error("Instagram publish failed: %s", detail)
        if is_meta_auth_error(error):
            emit_github_annotation(
                "error",
                "IG_ACCESS_TOKEN expired or invalid. Refresh locally via 'python -m poster --refresh-ig-token' "
                "and update the GitHub Actions secret.",
            )
        return f"Failed ({detail})", False


def run_daily(started: float) -> int:
    """Run one scheduled cycle. Returns a process exit code (non-zero if any publish failed)."""
    options = RunOptions.from_env()
    log_pipeline_config(
        "true" if options.dry_run else "false",
        "true" if options.threads else "false",
        "true" if options.instagram else "false",
        ig_format=options.ig_format,
    )

    try:
        topic = get_topic_of_the_day()
    except (requests.RequestException, ValueError, RuntimeError, OSError) as error:
        detail = format_runtime_error(error)
        write_github_step_summary(
            dry_run=options.dry_run,
            elapsed_s=time.monotonic() - started,
            topic=None,
            threads_status=f"Aborted during feed selection ({detail})",
            ig_status=f"Aborted during feed selection ({detail})",
            posts=[],
            ig_caption="",
        )
        raise
    if topic is None:
        write_github_step_summary(
            dry_run=options.dry_run,
            elapsed_s=time.monotonic() - started,
            topic=None,
            threads_status="Skipped (no fresh unposted story)",
            ig_status="Skipped (no fresh unposted story)",
            posts=[],
            ig_caption="",
        )
        LOGGER.info("Pipeline completed in %.2fs (no qualifying story).", time.monotonic() - started)
        return 0

    try:
        bundle = build_story_bundle(topic, options)
    except (requests.RequestException, ValueError, RuntimeError, OSError) as error:
        detail = format_runtime_error(error)
        write_github_step_summary(
            dry_run=options.dry_run,
            elapsed_s=time.monotonic() - started,
            topic=topic,
            threads_status=f"Aborted during story prep ({detail})",
            ig_status=f"Aborted during story prep ({detail})",
            posts=[],
            ig_caption="",
        )
        raise

    if options.dry_run:
        threads_status, ig_status = _preview(bundle, options)
        errors = 0
    else:
        check_limits = should_check_meta_limits()
        threads_status = ig_status = "Disabled"
        errors = 0
        if options.threads:
            threads_status, ok = _publish_threads(bundle, check_limits)
            errors += not ok
        if options.instagram:
            ig_status, ok = _publish_instagram(bundle, options, check_limits)
            errors += not ok

    elapsed = time.monotonic() - started
    write_github_step_summary(
        dry_run=options.dry_run,
        elapsed_s=elapsed,
        topic=topic,
        threads_status=threads_status,
        ig_status=ig_status,
        posts=bundle.posts,
        ig_caption=bundle.ig_caption,
    )
    if options.dry_run:
        LOGGER.info("DRY RUN pipeline completed in %.2fs.", elapsed)
        return 0
    LOGGER.info("LIVE pipeline completed in %.2fs (errors=%d).", elapsed, errors)
    return 0 if errors == 0 else 1
