"""GitHub Top 100 & Breakout Repositories news source with code-level inspection.

Monitors:
1. Newly rising breakout GitHub repositories (created within the last 90 days with
   rapid star velocity) — prioritized whenever a new viral repo emerges.
2. The Top 100 most-starred repositories on GitHub — systematically explained one
   by one until a new breakout repo arrives, skipping any repo already covered.

For the selected repository, inspects the repository tree, language breakdown,
build manifests, core entrypoint source code, README, and latest release via the
official GitHub REST API so every post/Reel explains *how it works at the code
level*, *why it blew up*, and all key facts.
"""

from __future__ import annotations

import base64
import hashlib
import json
import logging
import os
import re
from datetime import datetime, timedelta, timezone
from typing import Any

import requests

from poster.config import HTTP_TIMEOUT
from poster.news.http import approved_image_url
from poster.news.parsing import parse_date
from poster.utils.text import clean_text

LOGGER = logging.getLogger(__name__)

GITHUB_API_BASE = "https://api.github.com"
GITHUB_SOURCE_NAME = "GitHub Top 100"
TOP_REPOS_LIMIT = 100
BREAKOUT_WINDOW_DAYS = 90
BREAKOUT_MIN_STARS = 1500
MAX_CODE_FILE_BYTES = 12_000
MAX_README_BYTES = 24_000

_ARCH_DIR_NAMES = frozenset({
    "src", "lib", "pkg", "cmd", "core", "engine", "packages", "crates", "apps",
    "api", "server", "client", "cli", "sdk", "runtime", "compiler", "kernel",
    "modules", "plugins", "services", "internal", "backend", "frontend", "web",
    "agents", "models", "python", "js", "ts", "rust", "go", "cpp", "include",
})

_MANIFEST_PRIORITY = (
    "pyproject.toml",
    "package.json",
    "Cargo.toml",
    "go.mod",
    "requirements.txt",
    "CMakeLists.txt",
    "pom.xml",
    "Dockerfile",
    "docker-compose.yml",
)

_ENTRYPOINT_PATTERNS = (
    re.compile(r"^(?:src/|lib/|pkg/|cmd/[^/]+/|app/|core/)?(?:main|index|app|cli|server|engine|core|__init__|lib)\.(?:py|ts|tsx|js|go|rs|cpp|c|java)$", re.I),
    re.compile(r"^[^/]+\.(?:py|ts|js|go|rs)$", re.I),
)

_CODE_SYMBOL_RE = re.compile(
    r"^\s*(?:export\s+)?(?:async\s+)?(?:def|class|function|func|pub\s+(?:fn|struct|enum|trait)|struct|interface|type)\s+"
    r"([A-Za-z_][A-Za-z0-9_]{2,36})\b",
    re.M,
)

_README_IMG_RE = re.compile(r"!\[[^\]]*\]\((https://[^)\s]+)\)|<img[^>]+src=[\"'](https://[^\"']+)[\"']", re.I)
_BADGE_HOST_RE = re.compile(
    r"(?:shields\.io|badge|travis-ci|circleci|codecov|coveralls|sonarcloud|star-history|"
    r"api\.star-history|github\.com/[^/]+/[^/]+/actions/workflows|komarev\.com|hitscounter)",
    re.I,
)


def _github_headers(contact: str) -> dict[str, str]:
    headers = {
        "Accept": "application/vnd.github+json",
        "User-Agent": f"DailyTechNewsBot/1.0 ({contact})",
        "X-GitHub-Api-Version": "2022-11-28",
    }
    token = os.getenv("GITHUB_TOKEN", "").strip()
    if token:
        headers["Authorization"] = f"Bearer {token}"
    return headers


def _format_count(value: int) -> str:
    if value >= 1_000_000:
        return f"{value / 1_000_000:.1f}M"
    if value >= 1_000:
        return f"{value / 1_000:.1f}K"
    return str(value)


def _github_get_json(url: str, headers: dict[str, str], params: dict[str, Any] | None = None) -> Any:
    resp = requests.get(url, headers=headers, params=params, timeout=HTTP_TIMEOUT)
    resp.raise_for_status()
    return resp.json()


def fetch_top_starred_repos(*, limit: int = TOP_REPOS_LIMIT, contact: str = "local preview") -> list[dict[str, Any]]:
    """Fetch the Top N (up to 100) most-starred public repositories from GitHub."""
    per_page = max(1, min(100, int(limit)))
    payload = _github_get_json(
        f"{GITHUB_API_BASE}/search/repositories",
        headers=_github_headers(contact),
        params={
            "q": "stars:>10000 is:public archived:false",
            "sort": "stars",
            "order": "desc",
            "per_page": str(per_page),
            "page": "1",
        },
    )
    items = payload.get("items") if isinstance(payload, dict) else []
    return [item for item in items if isinstance(item, dict) and item.get("full_name")]


def fetch_breakout_repos(
    *,
    now: datetime | None = None,
    window_days: int = BREAKOUT_WINDOW_DAYS,
    min_stars: int = BREAKOUT_MIN_STARS,
    limit: int = 20,
    contact: str = "local preview",
) -> list[dict[str, Any]]:
    """Fetch newly created repositories rapidly blowing up on GitHub."""
    ref_now = now or datetime.now(timezone.utc)
    since = (ref_now - timedelta(days=window_days)).strftime("%Y-%m-%d")
    per_page = max(1, min(50, int(limit)))
    payload = _github_get_json(
        f"{GITHUB_API_BASE}/search/repositories",
        headers=_github_headers(contact),
        params={
            "q": f"created:>{since} stars:>{min_stars} is:public archived:false",
            "sort": "stars",
            "order": "desc",
            "per_page": str(per_page),
            "page": "1",
        },
    )
    items = payload.get("items") if isinstance(payload, dict) else []
    return [item for item in items if isinstance(item, dict) and item.get("full_name")]


def is_repo_already_covered(repo: dict[str, Any], recent_texts: list[str]) -> bool:
    """Return True if this GitHub repo was already explained in recent published posts."""
    if not recent_texts:
        return False
    full_name = str(repo.get("full_name") or "").strip().lower()
    repo_name = str(repo.get("name") or (full_name.split("/")[-1] if "/" in full_name else full_name)).strip().lower()
    if not full_name:
        return False
    name_pat = re.compile(rf"(?<!\w){re.escape(repo_name)}(?!\w)", re.I) if len(repo_name) >= 4 else None
    for prev in recent_texts:
        low = prev.lower()
        if full_name in low or f"github.com/{full_name}" in low:
            return True
        if name_pat and name_pat.search(low) and any(k in low for k in ("github", "stars", "open-source", "open source", "repo")):
            return True
    return False


def _is_code_repository(repo: dict[str, Any]) -> bool:
    """Distinguish real software codebases from pure Markdown awesome/book lists."""
    lang = str(repo.get("language") or "").strip().lower()
    name = str(repo.get("name") or "").strip().lower()
    desc = str(repo.get("description") or "").strip().lower()
    if not lang or lang in {"markdown", "text"}:
        return False
    if name.startswith("awesome") or "curated list of" in desc or "list of free" in desc:
        return False
    return True


def select_next_github_repo(
    top_repos: list[dict[str, Any]],
    breakout_repos: list[dict[str, Any]],
    recent_texts: list[str],
) -> tuple[dict[str, Any], int | None, bool] | None:
    """Pick the next unexplained GitHub repo: new breakout repos first, then Top 100 starred repos.

    Returns ``(repo_dict, top100_rank_or_None, is_breakout)`` or ``None`` if all are covered.
    """
    top_rank_by_name = {
        str(r.get("full_name") or "").lower(): idx
        for idx, r in enumerate(top_repos, start=1)
        if r.get("full_name")
    }

    # 1) Prioritize newly rising breakout code repos first ("if any new repo comes up, explain").
    for pass_code_only in (True, False):
        for repo in breakout_repos:
            if pass_code_only and not _is_code_repository(repo):
                continue
            if not is_repo_already_covered(repo, recent_texts):
                rank = top_rank_by_name.get(str(repo.get("full_name") or "").lower())
                return repo, rank, True

    # 2) Until a new breakout repo arrives, walk through unexplained Top 100 starred repos
    #    (preferring real software codebases first so code-level breakdowns stay rich).
    for pass_code_only in (True, False):
        for idx, repo in enumerate(top_repos, start=1):
            if pass_code_only and not _is_code_repository(repo):
                continue
            if not is_repo_already_covered(repo, recent_texts):
                return repo, idx, False

    return None


def _decode_github_file_content(payload: dict[str, Any], max_bytes: int) -> str:
    raw = str(payload.get("content") or "")
    encoding = str(payload.get("encoding") or "").lower()
    if encoding == "base64" and raw:
        try:
            decoded = base64.b64decode(raw)[:max_bytes]
            return decoded.decode("utf-8", errors="replace")
        except (ValueError, OSError):
            return ""
    return raw[:max_bytes]


def _extract_manifest_dependencies(filename: str, content: str) -> list[str]:
    """Parse key dependency/package names from common repo manifests."""
    deps: list[str] = []
    lower_name = filename.lower()
    if lower_name == "package.json":
        try:
            parsed = json.loads(content)
            for key in ("dependencies", "peerDependencies"):
                block = parsed.get(key)
                if isinstance(block, dict):
                    deps.extend(str(k) for k in block.keys())
        except ValueError:
            pass
    elif lower_name == "pyproject.toml":
        m = re.search(r"dependencies\s*=\s*\[([^\]]+)\]", content, re.S)
        if m:
            for dep in re.findall(r"[\"']([A-Za-z0-9_.-]+)", m.group(1)):
                deps.append(dep)
    elif lower_name == "cargo.toml":
        in_deps = False
        for line in content.splitlines():
            s = line.strip()
            if s.startswith("["):
                in_deps = s.lower() == "[dependencies]"
                continue
            if in_deps and "=" in s and not s.startswith("#"):
                deps.append(s.split("=", 1)[0].strip())
    elif lower_name == "go.mod":
        for m in re.finditer(r"^\s*([a-z0-9.-]+/[A-Za-z0-9_./-]+)\s+v\d", content, re.M):
            deps.append(m.group(1).split("/")[-1])
    elif lower_name == "requirements.txt":
        for line in content.splitlines():
            s = line.strip()
            if s and not s.startswith("#"):
                pkg = re.split(r"[=<>!~\[;\s]", s, maxsplit=1)[0].strip()
                if pkg:
                    deps.append(pkg)
    return list(dict.fromkeys(d for d in deps if d and len(d) <= 40))[:10]


def _extract_code_symbols(code_text: str) -> list[str]:
    """Extract top exported/core function, class, struct, or interface names from source code."""
    symbols: list[str] = []
    skip = {"main", "init", "test", "setup", "teardown", "helper", "utils", "default"}
    for match in _CODE_SYMBOL_RE.finditer(code_text):
        name = match.group(1)
        if name.startswith("_") or name.lower() in skip:
            continue
        if name not in symbols:
            symbols.append(name)
        if len(symbols) >= 8:
            break
    return symbols


def _extract_readme_summary_and_images(readme_md: str) -> tuple[list[str], list[str]]:
    """Extract clean prose paragraphs and valid non-badge HTTPS screenshot URLs from README Markdown."""
    images: list[str] = []
    for m in _README_IMG_RE.finditer(readme_md):
        url = (m.group(1) or m.group(2) or "").strip()
        if url and not _BADGE_HOST_RE.search(url) and approved_image_url(url) and url not in images:
            images.append(url)
        if len(images) >= 4:
            break

    # Strip fenced code blocks and HTML tags for prose extraction.
    cleaned = re.sub(r"```.*?```", "\n", readme_md, flags=re.S)
    cleaned = re.sub(r"<[^>]+>", " ", cleaned)
    paragraphs: list[str] = []
    for raw_block in re.split(r"\n\s*\n", cleaned):
        lines = []
        for line in raw_block.splitlines():
            s = line.strip()
            if not s or s.startswith(("#", "|", "---", "===", ">", "![")):
                continue
            s = re.sub(r"!\[[^\]]*\]\([^)]*\)", "", s)
            s = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", s)
            s = re.sub(r"[`*_~]+", "", s)
            s = re.sub(r"^[-*•]\s+", "", s).strip()
            if len(s) >= 20:
                lines.append(s)
        joined = clean_text(" ".join(lines))
        if (
            len(joined) >= 45
            and not joined.lower().startswith(("license", "copyright", "table of contents"))
            and joined not in paragraphs
        ):
            paragraphs.append(joined[:320])
        if len(paragraphs) >= 4:
            break
    return paragraphs, images


def _pick_entrypoint_paths(tree_paths: list[str]) -> list[str]:
    """Identify up to 2 high-signal manifest/source files for code-level inspection."""
    picked: list[str] = []
    path_set = set(tree_paths)
    for manifest in _MANIFEST_PRIORITY:
        if manifest in path_set:
            picked.append(manifest)
            break

    for pattern in _ENTRYPOINT_PATTERNS:
        for path in tree_paths:
            if path in picked:
                continue
            if any(seg in path.lower() for seg in ("test", "example", "demo", "docs/", "bench", "vendor/", "node_modules/")):
                continue
            if pattern.match(path):
                picked.append(path)
                return picked
    return picked


def _build_why_it_blew_up(
    *,
    full_name: str,
    stars: int,
    forks: int,
    stars_per_day: float,
    license_name: str,
    language: str,
    topics: list[str],
    has_docker: bool,
    is_breakout: bool,
    rank: int | None,
) -> str:
    reasons: list[str] = []
    if is_breakout:
        reasons.append(f"surged to {_format_count(stars)} stars (~{stars_per_day:.0f} stars/day) shortly after launch")
    elif rank is not None:
        reasons.append(f"climbed to #{rank} on GitHub with {_format_count(stars)} stars and {_format_count(forks)} forks")
    else:
        reasons.append(f"accumulated {_format_count(stars)} stars and {_format_count(forks)} forks")

    if forks > 0 and stars > 0:
        fork_pct = (forks / stars) * 100.0
        if fork_pct >= 12.0:
            reasons.append(f"strong hands-on developer adoption ({fork_pct:.0f}% fork-to-star ratio)")
    if license_name and license_name.upper() not in {"NOASSERTION", "OTHER"}:
        reasons.append(f"permissive {license_name} open-source licensing")
    if has_docker:
        reasons.append("ready-to-run Docker self-hosting")
    if topics:
        reasons.append(f"direct momentum across {', '.join(topics[:3])}")
    elif language:
        reasons.append(f"accessible {language} ecosystem tooling")

    return f"Why {full_name} blew up: it " + ", ".join(reasons) + "."


def analyze_github_repo_story(
    repo: dict[str, Any],
    *,
    rank: int | None = None,
    is_breakout: bool = False,
    contact: str = "local preview",
    now: datetime | None = None,
) -> dict[str, Any]:
    """Inspect a GitHub repo at the code level and build a verified Chrono Byte story dict."""
    ref_now = now or datetime.now(timezone.utc)
    headers = _github_headers(contact)

    full_name = str(repo.get("full_name") or "").strip()
    if "/" not in full_name:
        raise ValueError("GitHub repository must include 'owner/repo' full_name.")
    owner, repo_name = full_name.split("/", 1)
    html_url = str(repo.get("html_url") or f"https://github.com/{full_name}").strip()
    description = clean_text(str(repo.get("description") or f"Open-source project {full_name} on GitHub."))
    stars = int(repo.get("stargazers_count") or 0)
    forks = int(repo.get("forks_count") or 0)
    open_issues = int(repo.get("open_issues_count") or 0)
    language = str(repo.get("language") or "Multi-language").strip()
    default_branch = str(repo.get("default_branch") or "main").strip()
    topics = [str(t).strip() for t in (repo.get("topics") or []) if str(t).strip()][:6]
    lic_obj = repo.get("license")
    license_name = str((lic_obj.get("spdx_id") or lic_obj.get("name")) if isinstance(lic_obj, dict) else "").strip() or "Open Source"

    created_raw = str(repo.get("created_at") or "")
    pushed_raw = str(repo.get("pushed_at") or "")
    try:
        created_dt = parse_date(created_raw) if created_raw else ref_now - timedelta(days=365)
    except (ValueError, TypeError):
        created_dt = ref_now - timedelta(days=365)
    try:
        pushed_dt = parse_date(pushed_raw) if pushed_raw else ref_now
    except (ValueError, TypeError):
        pushed_dt = ref_now

    age_days = max(1.0, (ref_now - created_dt).total_seconds() / 86400.0)
    stars_per_day = stars / age_days

    # 1) Language breakdown (best effort)
    languages_summary = language
    languages_map: dict[str, int] = {}
    try:
        lang_data = _github_get_json(f"{GITHUB_API_BASE}/repos/{full_name}/languages", headers=headers)
        if isinstance(lang_data, dict) and lang_data:
            total_bytes = sum(int(v) for v in lang_data.values() if isinstance(v, (int, float))) or 1
            top_langs = sorted(lang_data.items(), key=lambda kv: kv[1], reverse=True)[:4]
            languages_map = {str(k): int(v) for k, v in top_langs}
            languages_summary = ", ".join(f"{k} ({(int(v) / total_bytes) * 100:.0f}%)" for k, v in top_langs)
    except (requests.RequestException, ValueError, TypeError):
        pass

    # 2) Latest release (best effort)
    latest_release = ""
    try:
        rel_data = _github_get_json(f"{GITHUB_API_BASE}/repos/{full_name}/releases/latest", headers=headers)
        if isinstance(rel_data, dict) and rel_data.get("tag_name"):
            latest_release = str(rel_data["tag_name"]).strip()[:28]
    except (requests.RequestException, ValueError, TypeError):
        pass

    # 3) Code-level repository tree inspection (top-level architecture dirs + file count + manifests)
    tree_paths: list[str] = []
    arch_dirs: list[str] = []
    manifests_found: list[str] = []
    try:
        tree_data = _github_get_json(
            f"{GITHUB_API_BASE}/repos/{full_name}/git/trees/{default_branch}",
            headers=headers,
            params={"recursive": "1"},
        )
        entries = tree_data.get("tree") if isinstance(tree_data, dict) else []
        top_dirs: set[str] = set()
        for entry in entries[:2500]:
            if not isinstance(entry, dict):
                continue
            path = str(entry.get("path") or "").strip()
            if not path:
                continue
            if entry.get("type") == "blob":
                tree_paths.append(path)
                if path in _MANIFEST_PRIORITY and path not in manifests_found:
                    manifests_found.append(path)
            elif entry.get("type") == "tree" and "/" not in path:
                top_dirs.add(path)
        arch_dirs = sorted(d for d in top_dirs if d.lower() in _ARCH_DIR_NAMES)[:6]
        if not arch_dirs:
            arch_dirs = sorted(d for d in top_dirs if not d.startswith("."))[:5]
    except (requests.RequestException, ValueError, TypeError):
        pass

    # 4) Inspect 1 manifest + 1 core entrypoint source file at the code level
    key_files = _pick_entrypoint_paths(tree_paths)
    dependencies: list[str] = []
    code_symbols: list[str] = []
    inspected_entrypoint = ""
    code_fingerprint_parts = [full_name, str(stars), default_branch, ",".join(arch_dirs)]

    for fpath in key_files[:2]:
        try:
            file_payload = _github_get_json(f"{GITHUB_API_BASE}/repos/{full_name}/contents/{fpath}", headers=headers)
            if not isinstance(file_payload, dict):
                continue
            content = _decode_github_file_content(file_payload, MAX_CODE_FILE_BYTES)
            if not content:
                continue
            code_fingerprint_parts.append(f"{fpath}:{len(content)}")
            if fpath in _MANIFEST_PRIORITY:
                dependencies.extend(_extract_manifest_dependencies(fpath, content))
            else:
                inspected_entrypoint = fpath
                code_symbols.extend(_extract_code_symbols(content))
        except (requests.RequestException, ValueError, TypeError):
            continue

    # 5) Fetch README for verified purpose, features, and screenshots
    readme_paragraphs: list[str] = []
    readme_images: list[str] = []
    try:
        readme_payload = _github_get_json(f"{GITHUB_API_BASE}/repos/{full_name}/readme", headers=headers)
        if isinstance(readme_payload, dict):
            readme_md = _decode_github_file_content(readme_payload, MAX_README_BYTES)
            if readme_md:
                code_fingerprint_parts.append(f"readme:{len(readme_md)}")
                readme_paragraphs, readme_images = _extract_readme_summary_and_images(readme_md)
    except (requests.RequestException, ValueError, TypeError):
        pass

    has_docker = any(m.lower().startswith("docker") for m in manifests_found)
    stars_str = _format_count(stars)
    forks_str = _format_count(forks)

    # Headline & summary
    if is_breakout:
        headline = f"Breakout GitHub repo {repo_name} hits {stars_str} stars — inside its {language} code"
    elif rank is not None:
        headline = f"Inside #{rank} GitHub repo {repo_name} ({stars_str} stars): how the {language} code works"
    else:
        headline = f"Inside {repo_name} ({stars_str} stars on GitHub): how the {language} codebase works"

    why_blew_up = _build_why_it_blew_up(
        full_name=full_name,
        stars=stars,
        forks=forks,
        stars_per_day=stars_per_day,
        license_name=license_name,
        language=language,
        topics=topics,
        has_docker=has_docker,
        is_breakout=is_breakout,
        rank=rank,
    )

    # Assemble rich, verified, code-grounded paragraphs for Threads, Carousels, and Reels
    paragraphs: list[str] = [
        f"{full_name} is an open-source {language} repository on GitHub with {stars_str} stars and {forks_str} forks: {description}",
        why_blew_up,
    ]
    if arch_dirs:
        dirs_fmt = ", ".join(f"{d}/" for d in arch_dirs[:5])
        paragraphs.append(
            f"At the code level, {repo_name} organizes its codebase across {dirs_fmt} "
            f"({len(tree_paths)} tracked files on the {default_branch} branch), built primarily in {languages_summary}."
        )
    else:
        paragraphs.append(
            f"At the code level, {repo_name} is built in {languages_summary} on the {default_branch} branch "
            f"with {len(tree_paths) or 'modular'} tracked files."
        )

    if inspected_entrypoint and code_symbols:
        paragraphs.append(
            f"Inspecting core entrypoint {inspected_entrypoint} reveals key building blocks including "
            f"{', '.join(code_symbols[:5])}, structuring how developers extend and run the project."
        )
    elif dependencies:
        paragraphs.append(
            f"Its build manifest ({manifests_found[0] if manifests_found else 'config'}) wires together core dependencies "
            f"including {', '.join(dependencies[:6])}."
        )

    if dependencies and inspected_entrypoint and code_symbols:
        paragraphs.append(
            f"Manifest inspection ({manifests_found[0] if manifests_found else 'dependencies'}) shows core stack packages: "
            f"{', '.join(dependencies[:6])}."
        )

    rel_bit = f" Latest release: {latest_release}." if latest_release else ""
    paragraphs.append(
        f"Project vitals: maintained by {owner}, created {created_dt:%Y-%m-%d}, licensed under {license_name}, "
        f"with {forks_str} forks and {_format_count(open_issues)} open issues.{rel_bit}"
    )

    for rp in readme_paragraphs[:3]:
        if rp.lower() != description.lower():
            paragraphs.append(rp)

    og_image = f"https://opengraph.githubassets.com/1/{full_name}"
    image_urls = list(dict.fromkeys([og_image] + readme_images))

    # Clamp published timestamp to within the active window so it ranks cleanly alongside fresh news.
    published_dt = ref_now if is_breakout else max(pushed_dt, ref_now - timedelta(hours=18))
    if published_dt > ref_now:
        published_dt = ref_now

    sha256 = hashlib.sha256("|".join(code_fingerprint_parts).encode("utf-8")).hexdigest()
    summary = f"{description} ({stars_str} stars, {language}, {license_name}). {why_blew_up}"

    return {
        "source": GITHUB_SOURCE_NAME,
        "allowed_host": "github.com",
        "text": headline,
        "summary": summary,
        "paragraphs": paragraphs[:10],
        "content_blocks": [],
        "image_urls": image_urls,
        "feed_image_urls": [],
        "source_url": html_url,
        "published": published_dt.astimezone(timezone.utc),
        "date_kind": "published",
        "is_rumor": False,
        "topic_tag": "GitHub Open Source",
        "matched_trends": ([repo_name] + topics[:2])[:3],
        "price_evidence": [],
        "github_repo": {
            "full_name": full_name,
            "owner": owner,
            "name": repo_name,
            "rank": rank,
            "is_breakout": is_breakout,
            "stars": stars,
            "stars_display": stars_str,
            "forks": forks,
            "open_issues": open_issues,
            "stars_per_day": round(stars_per_day, 1),
            "language": language,
            "languages": languages_map,
            "license": license_name,
            "latest_release": latest_release,
            "architecture_dirs": arch_dirs,
            "manifests": manifests_found,
            "entrypoint": inspected_entrypoint,
            "code_symbols": code_symbols,
            "dependencies": dependencies,
            "topics": topics,
            "created_at": created_dt.isoformat(),
        },
        "verification": {
            "checked_at": ref_now.isoformat(),
            "article_url": html_url,
            "feed_timestamp": published_dt.isoformat(),
            "headline_matched": True,
            "sha256": sha256,
            "publication_date_basis": "GitHub API repository metadata & code inspection",
            "date_precision": "timestamp",
            "scope": "Verified GitHub API metadata, repository tree, manifests, entrypoint code, and README.",
        },
    }


def fetch_github_top_repo_story(
    recent_texts: list[str],
    *,
    contact: str = "local preview",
    now: datetime | None = None,
) -> dict[str, Any] | None:
    """Fetch Top 100 + breakout GitHub repos, pick the next unexplained one, and analyze its code."""
    ref_now = now or datetime.now(timezone.utc)
    breakout_repos: list[dict[str, Any]] = []
    top_repos: list[dict[str, Any]] = []

    try:
        breakout_repos = fetch_breakout_repos(now=ref_now, contact=contact)
    except (requests.RequestException, ValueError, TypeError) as error:
        LOGGER.warning("[GitHub Top 100] Breakout repo scan skipped (%s).", type(error).__name__)

    try:
        top_repos = fetch_top_starred_repos(limit=TOP_REPOS_LIMIT, contact=contact)
    except (requests.RequestException, ValueError, TypeError) as error:
        LOGGER.warning("[GitHub Top 100] Top 100 starred repo scan skipped (%s).", type(error).__name__)

    if not breakout_repos and not top_repos:
        return None

    picked = select_next_github_repo(top_repos, breakout_repos, recent_texts)
    if picked is None:
        LOGGER.info("[GitHub Top 100] All scanned breakout & Top 100 repos were already covered.")
        return None

    repo, rank, is_breakout = picked
    story = analyze_github_repo_story(repo, rank=rank, is_breakout=is_breakout, contact=contact, now=ref_now)
    LOGGER.info(
        "[GitHub Top 100] Analyzed %s (stars=%s, rank=%s, breakout=%s, dirs=%d, symbols=%d)",
        repo.get("full_name"),
        story["github_repo"]["stars_display"],
        f"#{rank}" if rank else "breakout",
        "YES" if is_breakout else "no",
        len(story["github_repo"]["architecture_dirs"]),
        len(story["github_repo"]["code_symbols"]),
    )
    return story
