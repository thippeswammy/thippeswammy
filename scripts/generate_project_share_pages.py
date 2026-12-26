#!/usr/bin/env python3
"""Generate per-project shareable preview pages (`thippeswammy.github.io/p/<anchor>.html`)
and LinkedIn-compatible JPEG OG thumbnails (`assets/p-thumbs/<anchor>.jpg`).

Why:
  LinkedIn, X, Slack, and WhatsApp scrapers ignore `#hash` fragments and do not execute JS.
  Sharing `https://thippeswammy.github.io/p/semantic-robot-perception.html` gives LinkedIn
  that exact project's real title, summary, and real demo/architecture JPEG thumbnail, and
  instantly opens `https://thippeswammy.github.io/?open=details#semantic-robot-perception`
  when clicked!
"""
from __future__ import annotations

import html
import io
import json
import re
import subprocess
import tempfile
import urllib.request
from pathlib import Path

from PIL import Image

from build_clips import discover_enabled_video_projects, is_project_visible

ROOT = Path(__file__).resolve().parent.parent
PORTFOLIO_ROOT = ROOT.parent / "thippeswammy.github.io"
PORTFOLIO_JSON = PORTFOLIO_ROOT / "data" / "portfolio.json"
LIVE_JSON = PORTFOLIO_ROOT / "data" / "github_live.json"
SHARE_DIR = PORTFOLIO_ROOT / "p"
THUMBS_DIR = PORTFOLIO_ROOT / "assets" / "p-thumbs"
SITE = "https://thippeswammy.github.io/"


def esc(s: str) -> str:
    return html.escape(str(s), quote=True)


def strip_html(s: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", str(s or ""))).strip()


def slug(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", str(s).lower()).strip("-")


def repo_from_url(url: str | None) -> str | None:
    if not url:
        return None
    m = re.search(r"github\.com/([^/?#]+)/([^/?#]+)", url)
    if not m:
        return None
    return m.group(2) if m.group(1) == "thippeswammy" else f"{m.group(1)}/{m.group(2)}"


def find_poster_source(entry: dict, live_repos: dict, allow_private_media: bool) -> str | None:
    # 1. Live synced video/image demo poster
    candidates = []
    if entry.get("repo"):
        candidates.append(entry["repo"])
    if entry.get("url"):
        r = repo_from_url(entry["url"])
        if r and r not in candidates:
            candidates.append(r)
    for r in (entry.get("mediaRepos") or []):
        if r not in candidates:
            candidates.append(r)

    for rk in candidates:
        lr = live_repos.get(rk)
        if not lr:
            continue
        if lr.get("private") and not allow_private_media:
            continue
        for d in (lr.get("demos") or []):
            p = d.get("poster") or (d.get("src") if d.get("type") == "image" else None)
            if p:
                return p
    # 2. Static portfolio.json media
    if entry.get("media") and entry["media"].get("src"):
        return entry["media"]["src"]
    # 3. Diagram SVG
    dg = entry.get("diagram")
    if isinstance(dg, dict) and dg.get("src"):
        return dg["src"]
    if isinstance(dg, list) and dg and dg[0].get("src"):
        return dg[0]["src"]
    return None


def make_jpeg_thumb(src: str, out_jpg: Path) -> tuple[int, int] | None:
    """Convert any local or remote poster (WebP/PNG/JPG/SVG) into a LinkedIn-safe 16:9 JPEG thumbnail."""
    out_jpg.parent.mkdir(parents=True, exist_ok=True)
    raw_bytes: bytes | None = None
    is_svg = src.lower().endswith(".svg")

    local_path = (PORTFOLIO_ROOT / src) if not src.startswith("http") else None
    if local_path and local_path.exists():
        if is_svg:
            # Render SVG via headless Chrome into PNG then save JPEG
            with tempfile.NamedTemporaryFile(suffix=".png", delete=False) as tf:
                tmp_png = Path(tf.name)
            try:
                subprocess.run(
                    [
                        "google-chrome", "--headless=new", "--disable-gpu", "--no-sandbox",
                        "--hide-scrollbars", "--window-size=1200,630",
                        f"--screenshot={tmp_png}", f"file://{local_path.resolve()}",
                    ],
                    check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                )
                with Image.open(tmp_png) as im:
                    rgb = im.convert("RGB")
                    rgb.save(out_jpg, format="JPEG", quality=88, optimize=True)
                    return rgb.size
            finally:
                tmp_png.unlink(missing_ok=True)
        raw_bytes = local_path.read_bytes()
    elif src.startswith("http"):
        # Reuse local copy if pointing to our own site
        if src.startswith(SITE):
            rel = src[len(SITE):]
            lp = PORTFOLIO_ROOT / rel
            if lp.exists():
                raw_bytes = lp.read_bytes()
        if raw_bytes is None:
            try:
                req = urllib.request.Request(src, headers={"User-Agent": "Mozilla/5.0"})
                with urllib.request.urlopen(req, timeout=15) as r:
                    raw_bytes = r.read()
            except Exception as e:
                print(f"  [WARN] Could not fetch thumbnail {src}: {e}")
                return None

    if not raw_bytes:
        return None
    try:
        with Image.open(io.BytesIO(raw_bytes)) as im:
            rgb = im.convert("RGB")
            # Fit cleanly within 1200x675 while preserving aspect ratio (no awkward cropping)
            rgb.thumbnail((1200, 675), Image.Resampling.LANCZOS)
            rgb.save(out_jpg, format="JPEG", quality=86, optimize=True)
            return rgb.size
    except Exception as e:
        print(f"  [WARN] Failed converting {src} -> {out_jpg.name}: {e}")
        return None


def build_share_page_html(
    *,
    anchor: str,
    title: str,
    description: str,
    thumb_url: str,
    thumb_size: tuple[int, int] | None,
    has_showreel: bool,
    owner_name: str,
) -> str:
    page_url = f"{SITE}p/{anchor}.html"
    target_rel = f"../?open=details#{anchor}"
    showreel_rel = f"../showreel.html#{anchor}"
    full_title = f"{title} — {owner_name}"
    dim_tags = ""
    if thumb_size:
        dim_tags = (
            f'  <meta property="og:image:width" content="{thumb_size[0]}">\n'
            f'  <meta property="og:image:height" content="{thumb_size[1]}">\n'
        )
    showreel_btn = (
        f'      <a class="btn" href="{esc(showreel_rel)}">Watch in Showreel ▶</a>\n'
        if has_showreel else ""
    )
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>{esc(full_title)}</title>
  <meta name="description" content="{esc(description)}">
  <meta property="og:type" content="article">
  <meta property="og:site_name" content="{esc(owner_name)} — Portfolio">
  <meta property="og:title" content="{esc(full_title)}">
  <meta property="og:description" content="{esc(description)}">
  <meta property="og:image" content="{esc(thumb_url)}">
{dim_tags}  <meta property="og:url" content="{esc(page_url)}">
  <meta name="twitter:card" content="summary_large_image">
  <meta name="twitter:title" content="{esc(full_title)}">
  <meta name="twitter:description" content="{esc(description)}">
  <meta name="twitter:image" content="{esc(thumb_url)}">
  <link rel="canonical" href="{esc(page_url)}">
  <meta http-equiv="refresh" content="0;url={esc(target_rel)}">
  <script>window.location.replace({json.dumps(target_rel)});</script>
  <style>
    body {{ margin: 0; min-height: 100vh; display: grid; place-items: center; padding: 24px;
      background: #06060f; color: #f1f5f9; font-family: -apple-system, BlinkMacSystemFont, 'Inter', sans-serif; }}
    .card {{ max-width: 560px; padding: 28px; border-radius: 18px; background: #0b0e1e; border: 1px solid rgba(255,255,255,.12); }}
    h1 {{ font-size: 20px; margin: 0 0 10px; line-height: 1.3; }}
    p {{ font-size: 14px; color: #94a3b8; margin: 0 0 18px; line-height: 1.55; }}
    .btns {{ display: flex; flex-wrap: wrap; gap: 10px; }}
    .btn {{ padding: 9px 15px; border-radius: 10px; text-decoration: none; font-size: 13.5px; font-weight: 600;
      color: #f1f5f9; background: rgba(255,255,255,.06); border: 1px solid rgba(255,255,255,.14); }}
    .btn.primary {{ background: linear-gradient(90deg, #f59e0b, #fb7185); color: #090b16; border: 0; }}
  </style>
</head>
<body>
  <div class="card">
    <h1>{esc(title)}</h1>
    <p>{esc(description)}</p>
    <div class="btns">
      <a class="btn primary" href="{esc(target_rel)}">Open Project Details →</a>
{showreel_btn}      <a class="btn" href="../">Portfolio Home</a>
    </div>
  </div>
</body>
</html>
"""


def main() -> int:
    portfolio = json.loads(PORTFOLIO_JSON.read_text(encoding="utf-8"))
    live = json.loads(LIVE_JSON.read_text(encoding="utf-8")) if LIVE_JSON.exists() else {}
    live_repos = live.get("repos") or {}
    owner_name = (portfolio.get("profile") or {}).get("name", "Thippeswamy K S")
    fallback_avatar = (portfolio.get("profile") or {}).get("avatar", "https://avatars.githubusercontent.com/u/73697198?v=4")

    enabled_video_anchors = {p["anchor"] for p in discover_enabled_video_projects()}

    entries: list[dict] = []
    for part in portfolio.get("parts", []):
        for f in part.get("featured", []):
            if not is_project_visible(f):
                continue
            entries.append({
                "anchor": f["id"],
                "title": f["title"],
                "description": strip_html(f.get("tagline") or f.get("short") or ""),
                "raw": f,
                "allow_priv": bool(f.get("showDemo") is True),
            })
        for g in part.get("groups", []):
            for it in g.get("items", []):
                if not is_project_visible(it):
                    continue
                entries.append({
                    "anchor": f"repo-{slug(it['name'])}",
                    "title": it["name"],
                    "description": strip_html(it.get("desc") or ""),
                    "raw": it,
                    "allow_priv": bool(it.get("showDemo") is True),
                })
    for g in (portfolio.get("more_work") or {}).get("groups", []):
        for it in g.get("items", []):
            if not is_project_visible(it):
                continue
            entries.append({
                "anchor": f"repo-{slug(it['name'])}",
                "title": it["name"],
                "description": strip_html(it.get("desc") or ""),
                "raw": it,
                "allow_priv": bool(it.get("showDemo") is True),
            })

    SHARE_DIR.mkdir(parents=True, exist_ok=True)
    THUMBS_DIR.mkdir(parents=True, exist_ok=True)

    # Clean stale pages for projects no longer visible (ensures zero privacy leaks)
    keep_files = {f"{e['anchor']}.html" for e in entries}
    for old in SHARE_DIR.glob("*.html"):
        if old.name not in keep_files:
            old.unlink()

    thumb_ok = 0
    for e in entries:
        anchor = e["anchor"]
        poster_src = find_poster_source(e["raw"], live_repos, e["allow_priv"])
        thumb_url = fallback_avatar
        thumb_size = None
        if poster_src:
            out_jpg = THUMBS_DIR / f"{anchor}.jpg"
            sz = make_jpeg_thumb(poster_src, out_jpg)
            if sz:
                thumb_url = f"{SITE}assets/p-thumbs/{anchor}.jpg"
                thumb_size = sz
                thumb_ok += 1
        page_html = build_share_page_html(
            anchor=anchor,
            title=e["title"],
            description=e["description"],
            thumb_url=thumb_url,
            thumb_size=thumb_size,
            has_showreel=anchor in enabled_video_anchors,
            owner_name=owner_name,
        )
        (SHARE_DIR / f"{anchor}.html").write_text(page_html, encoding="utf-8")

    print(f"Generated {len(entries)} project share pages in {SHARE_DIR} ({thumb_ok} with real JPEG thumbnails)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
