#!/usr/bin/env python3
"""Build the structured Project Routing & Share API (v2.0) for thippeswammy.github.io.

Outputs (all derived canonically from data/portfolio.json + data/github_live.json):
  1. thippeswammy.github.io/data/projects_api.json   (Schema v2.0 machine-readable catalog, v1.0-compatible)
  2. thippeswammy.github.io/p/<id>.html              (Project Details share route with exact 1200x630 JPEG OG card -> /?open=details#<id>)
  3. thippeswammy.github.io/s/<id>.html              (Project Showreel share route for ALL Showreel projects -> /showreel.html#<id>)
  4. thippeswammy.github.io/f/<slug>.html            (Featured LinkedIn/social share routes with preserved metadata & query forwarding)
  5. thippeswammy.github.io/assets/p-thumbs/<id>.jpg (Exact 1200x630 LinkedIn/Slack/X-compatible ambient-framed JPEG thumbnails)

Works uniformly for ALL visible projects—both public repos AND private projects with visibility/demo enabled
(e.g. semantic-robot-perception, connect2park, scenecomposer)—while strictly enforcing showProject=false privacy gates.
"""
from __future__ import annotations

import argparse
import hashlib
import html
import io
import json
import re
import subprocess
import tempfile
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

from PIL import Image, ImageDraw, ImageEnhance, ImageFilter

from build_clips import discover_enabled_video_projects, is_project_visible

ROOT = Path(__file__).resolve().parent.parent
PORTFOLIO_ROOT = ROOT.parent / "thippeswammy.github.io"
PORTFOLIO_JSON = PORTFOLIO_ROOT / "data" / "portfolio.json"
LIVE_JSON = PORTFOLIO_ROOT / "data" / "github_live.json"
OVERRIDES_JSON = PORTFOLIO_ROOT / "data" / "platform_overrides.json"
API_JSON = PORTFOLIO_ROOT / "data" / "projects_api.json"
SHARE_DETAILS_DIR = PORTFOLIO_ROOT / "p"
SHARE_SHOWREEL_DIR = PORTFOLIO_ROOT / "s"
SHARE_FEATURED_DIR = PORTFOLIO_ROOT / "f"
THUMBS_DIR = PORTFOLIO_ROOT / "assets" / "p-thumbs"
F_THUMBS_DIR = PORTFOLIO_ROOT / "assets" / "f-thumbs"
MANIFEST_PATH = THUMBS_DIR / ".thumbs_manifest.json"
SITE = "https://thippeswammy.github.io/"
HF_SPACE_URL = "https://huggingface.co/spaces/Thippeswammy/portfolio"
HF_DIRECT_URL = "https://thippeswammy-portfolio.hf.space/"
OG_W, OG_H = 1200, 630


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


def collect_entry_repo_keys(entry: dict) -> list[str]:
    candidates: list[str] = []

    def add(rk: str | None) -> None:
        if rk and rk not in candidates:
            candidates.append(rk)

    add(entry.get("repo"))
    for r in (entry.get("repos") or []):
        add(r)
    if entry.get("url"):
        add(repo_from_url(entry["url"]))
    elif entry.get("name") and " " not in str(entry.get("name")):
        add(str(entry["name"]))
    for a in (entry.get("also") or []):
        if not is_project_visible(a):
            continue
        add(repo_from_url(a.get("url")) or a.get("repo"))
    for r in (entry.get("mediaRepos") or []):
        add(r)
    return candidates


def inspect_project_media(entry: dict, live_repos: dict, allow_private_media: bool) -> dict:
    """Return media counts and best poster source matching cards.js + showreel.js."""
    videos = 0
    images = 0
    diagrams = 0
    runners = 0
    poster_src: str | None = None

    for rk in collect_entry_repo_keys(entry):
        lr = live_repos.get(rk)
        if not lr:
            continue
        if lr.get("private") and not allow_private_media:
            continue
        runners += len(lr.get("runners") or [])
        for d in (lr.get("demos") or []):
            dtype = d.get("type", "image")
            if dtype == "video":
                videos += 1
            else:
                images += 1
            if not poster_src:
                p = d.get("poster") or (d.get("src") if dtype == "image" else None)
                if p:
                    poster_src = p

    if not poster_src and entry.get("media") and entry["media"].get("src"):
        poster_src = entry["media"]["src"]
        if videos == 0 and images == 0:
            images += 1

    dg = entry.get("diagram")
    if isinstance(dg, dict) and dg.get("src"):
        diagrams += 1
        if not poster_src:
            poster_src = dg["src"]
    elif isinstance(dg, list):
        for d in dg:
            if isinstance(d, dict) and d.get("src"):
                diagrams += 1
                if not poster_src:
                    poster_src = d["src"]

    return {
        "videos": videos,
        "images": images,
        "diagrams": diagrams,
        "runners": runners,
        "totalDemos": videos + images + diagrams,
        "posterSrc": poster_src,
    }


def compose_og_1200x630(im: Image.Image) -> Image.Image:
    """Standardize any poster/diagram into an exact 1200x630 (1.905:1) LinkedIn/X large-card JPEG.

    - Landscape images near 1.91:1 (ratio in [1.68, 2.15]) and >= 1050px wide are cleanly cover-cropped to 1200x630.
    - Portrait, ultra-wide, smaller, or diagram inputs are sharply contained over a blurred dark ambient fill
      with a subtle frame and 3px amber-to-rose brand bar matching MediaStage.
    """
    rgb = im.convert("RGB")
    w, h = rgb.size
    if w <= 0 or h <= 0:
        return Image.new("RGB", (OG_W, OG_H), (6, 6, 15))
    ratio = w / h
    target_ratio = OG_W / OG_H

    if 1.68 <= ratio <= 2.15 and w >= 1050:
        if ratio > target_ratio:
            new_w = int(round(h * target_ratio))
            x0 = (w - new_w) // 2
            cropped = rgb.crop((x0, 0, x0 + new_w, h))
        else:
            new_h = int(round(w / target_ratio))
            y0 = (h - new_h) // 2
            cropped = rgb.crop((0, y0, w, y0 + new_h))
        return cropped.resize((OG_W, OG_H), Image.Resampling.LANCZOS)

    # Blurred ambient cover backdrop
    if ratio > target_ratio:
        bg_h = OG_H
        bg_w = max(OG_W, int(round(OG_H * ratio)))
    else:
        bg_w = OG_W
        bg_h = max(OG_H, int(round(OG_W / ratio)))
    bg = rgb.resize((bg_w, bg_h), Image.Resampling.BILINEAR)
    bx = (bg_w - OG_W) // 2
    by = (bg_h - OG_H) // 2
    bg = bg.crop((bx, by, bx + OG_W, by + OG_H))
    bg = bg.filter(ImageFilter.GaussianBlur(radius=26))
    bg = ImageEnhance.Brightness(bg).enhance(0.32)
    bg = ImageEnhance.Color(bg).enhance(1.25)
    tint = Image.new("RGB", (OG_W, OG_H), (6, 6, 15))
    canvas = Image.blend(bg, tint, 0.35)

    # Contain sharp foreground inside comfortable safe margins
    pad_x, pad_y = 44, 34
    max_w, max_h = OG_W - pad_x * 2, OG_H - pad_y * 2
    scale = min(max_w / w, max_h / h)
    # Allow gentle upscaling (up to 1.6x) for crisp small captures so LinkedIn cards never look tiny
    scale = min(scale, 1.6)
    fw = max(1, int(round(w * scale)))
    fh = max(1, int(round(h * scale)))
    fg = rgb.resize((fw, fh), Image.Resampling.LANCZOS)
    ox = (OG_W - fw) // 2
    oy = (OG_H - fh) // 2

    draw = ImageDraw.Draw(canvas)
    draw.rectangle([ox - 2, oy - 2, ox + fw + 1, oy + fh + 1], outline=(56, 68, 96), width=2)
    canvas.paste(fg, (ox, oy))
    # Subtle 3px top portfolio accent gradient (amber #f59e0b -> rose #fb7185)
    for x in range(OG_W):
        t = x / max(1, OG_W - 1)
        r = int(245 + (251 - 245) * t)
        g = int(158 + (113 - 158) * t)
        b = int(11 + (133 - 11) * t)
        draw.line([(x, 0), (x, 2)], fill=(r, g, b))
    return canvas


def file_sha8(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()[:8]


def source_fingerprint(src: str) -> str:
    local_path = (PORTFOLIO_ROOT / src) if not src.startswith("http") else None
    if local_path and local_path.exists():
        st = local_path.stat()
        return hashlib.sha256(f"{src}|{st.st_size}|{int(st.st_mtime)}".encode()).hexdigest()[:12]
    return hashlib.sha256(src.encode()).hexdigest()[:12]


def make_jpeg_thumb(src: str, out_jpg: Path, manifest: dict, force: bool = False) -> tuple[tuple[int, int], str] | None:
    """Convert local/remote poster (WebP/PNG/JPG/SVG) into an exact 1200x630 LinkedIn-compatible JPEG thumbnail."""
    out_jpg.parent.mkdir(parents=True, exist_ok=True)
    fp = source_fingerprint(src)
    key = out_jpg.name
    if not force and out_jpg.exists() and out_jpg.stat().st_size > 2000 and manifest.get(key) == fp:
        try:
            with Image.open(out_jpg) as existing:
                if existing.size == (OG_W, OG_H):
                    return existing.size, file_sha8(out_jpg)
        except Exception:
            pass

    raw_bytes: bytes | None = None
    is_svg = src.lower().endswith(".svg")
    local_path = (PORTFOLIO_ROOT / src) if not src.startswith("http") else None

    if local_path and local_path.exists():
        if is_svg:
            with tempfile.NamedTemporaryFile(suffix=".png", delete=False) as tf:
                tmp_png = Path(tf.name)
            try:
                subprocess.run(
                    [
                        "google-chrome", "--headless=new", "--disable-gpu", "--no-sandbox",
                        "--hide-scrollbars", f"--window-size={OG_W},{OG_H}",
                        f"--screenshot={tmp_png}", f"file://{local_path.resolve()}",
                    ],
                    check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                )
                with Image.open(tmp_png) as im:
                    out_im = compose_og_1200x630(im)
                    out_im.save(out_jpg, format="JPEG", quality=88, optimize=True)
                    manifest[key] = fp
                    return out_im.size, file_sha8(out_jpg)
            finally:
                tmp_png.unlink(missing_ok=True)
        raw_bytes = local_path.read_bytes()
    elif src.startswith("http"):
        if src.startswith(SITE):
            lp = PORTFOLIO_ROOT / src[len(SITE):].split("?", 1)[0]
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
            out_im = compose_og_1200x630(im)
            out_im.save(out_jpg, format="JPEG", quality=86, optimize=True)
            manifest[key] = fp
            return out_im.size, file_sha8(out_jpg)
    except Exception as e:
        print(f"  [WARN] Failed converting {src} -> {out_jpg.name}: {e}")
        return None


def build_redirect_script(target: str, is_external: bool = False) -> str:
    if is_external:
        return (
            f'(function(){{var t={json.dumps(target)};'
            'try{if(window.top&&window.top!==window){window.top.location.replace(t);return;}}catch(e){}'
            'window.location.replace(t);})();'
        )
    return (
        f'(function(){{try{{var u=new URL({json.dumps(target)},location.href);'
        'new URLSearchParams(location.search).forEach(function(v,k){if(!u.searchParams.has(k))u.searchParams.set(k,v);});'
        f'location.replace(u.href);}}catch(e){{location.replace({json.dumps(target)});}}}})();'
    )


def build_route_html(
    *,
    mode: str,
    anchor: str,
    title: str,
    description: str,
    thumb_url: str,
    thumb_size: tuple[int, int] | None,
    has_showreel: bool,
    has_video: bool,
    owner_name: str,
) -> str:
    is_showreel = mode == "showreel"
    route_prefix = "s" if is_showreel else "p"
    page_url = f"{SITE}{route_prefix}/{anchor}.html"
    target_rel = f"../showreel.html#{anchor}" if is_showreel else f"../?open=details#{anchor}"
    alt_rel = f"../?open=details#{anchor}" if is_showreel else f"../showreel.html#{anchor}"
    full_title = (f"Demo Showreel: {title} — {owner_name}") if is_showreel else (f"{title} — {owner_name}")
    primary_lbl = "Watch Demo in Showreel ▶" if is_showreel else "Open Project Details →"
    alt_lbl = "Open Project Details →" if is_showreel else "Watch in Showreel ▶"
    og_type = "video.other" if (is_showreel and has_video) else "article"

    dim_tags = ""
    if thumb_size:
        dim_tags = (
            f'  <meta property="og:image:width" content="{thumb_size[0]}">\n'
            f'  <meta property="og:image:height" content="{thumb_size[1]}">\n'
        )
    alt_btn = (
        f'      <a class="btn" href="{esc(alt_rel)}">{esc(alt_lbl)}</a>\n'
        if (is_showreel or has_showreel) else ""
    )
    redir_js = build_redirect_script(target_rel, is_external=False)
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <meta name="robots" content="noindex, follow">
  <title>{esc(full_title)}</title>
  <meta name="description" content="{esc(description)}">
  <meta property="og:type" content="{og_type}">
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
  <script>{redir_js}</script>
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
      <a class="btn primary" href="{esc(target_rel)}">{esc(primary_lbl)}</a>
{alt_btn}      <a class="btn" href="../">Portfolio Home</a>
    </div>
  </div>
</body>
</html>
"""


def build_featured_html(
    *,
    slug_name: str,
    title: str,
    description: str,
    thumb_url: str,
    thumb_size: tuple[int, int] | None,
    target_url: str,
    cta_label: str,
    owner_name: str,
) -> str:
    page_url = f"{SITE}f/{slug_name}.html"
    is_ext = target_url.startswith(("http://", "https://"))
    dim_tags = ""
    if thumb_size:
        dim_tags = (
            f'  <meta property="og:image:width" content="{thumb_size[0]}">\n'
            f'  <meta property="og:image:height" content="{thumb_size[1]}">\n'
        )
    redir_js = build_redirect_script(target_url, is_external=is_ext)
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <meta name="robots" content="noindex, follow">
  <title>{esc(title)}</title>
  <meta name="description" content="{esc(description)}">
  <meta property="og:type" content="website">
  <meta property="og:site_name" content="{esc(owner_name)} — Portfolio">
  <meta property="og:title" content="{esc(title)}">
  <meta property="og:description" content="{esc(description)}">
  <meta property="og:image" content="{esc(thumb_url)}">
{dim_tags}  <meta property="og:url" content="{esc(page_url)}">
  <meta name="twitter:card" content="summary_large_image">
  <meta name="twitter:title" content="{esc(title)}">
  <meta name="twitter:description" content="{esc(description)}">
  <meta name="twitter:image" content="{esc(thumb_url)}">
  <link rel="canonical" href="{esc(page_url)}">
  <meta http-equiv="refresh" content="0;url={esc(target_url)}">
  <script>{redir_js}</script>
  <style>
    body {{ margin: 0; min-height: 100vh; display: grid; place-items: center; padding: 24px;
      background: #06060f; color: #f1f5f9; font-family: -apple-system, BlinkMacSystemFont, 'Inter', sans-serif; }}
    .card {{ max-width: 560px; padding: 28px; border-radius: 18px; background: #0b0e1e; border: 1px solid rgba(255,255,255,.12); }}
    h1 {{ font-size: 20px; margin: 0 0 10px; line-height: 1.3; }}
    p {{ font-size: 14px; color: #94a3b8; margin: 0 0 18px; line-height: 1.55; }}
    .btn {{ display: inline-block; padding: 10px 16px; border-radius: 10px; text-decoration: none; font-size: 13.5px; font-weight: 600;
      background: linear-gradient(90deg, #f59e0b, #fb7185); color: #090b16; }}
  </style>
</head>
<body>
  <div class="card">
    <h1>{esc(title)}</h1>
    <p>{esc(description)}</p>
    <a class="btn" href="{esc(target_url)}">{esc(cta_label)}</a>
  </div>
</body>
</html>
"""


def build_featured_routes(owner_name: str, prof: dict, project_count: int) -> dict[str, dict]:
    """Generate/refresh /f/*.html routes and normalize their thumbnails to 1200x630."""
    SHARE_FEATURED_DIR.mkdir(parents=True, exist_ok=True)
    specs = [
        {
            "slug": "portfolio",
            "title": f"Interactive Portfolio — AI, Computer Vision & Robotics | {owner_name}",
            "description": "Live vision, SLAM & robotics demos, IEEE DISCOVER 2026 paper, Hugging Face Hub, and open-source engineering tools.",
            "target": "../",
            "directUrl": SITE,
            "cta": "Open Interactive Portfolio →",
        },
        {
            "slug": "showreel",
            "title": f"Interactive Engineering Showreel — {project_count} Projects & Live Demos | {owner_name}",
            "description": "Switch projects and replay real-world Indian road perception, SAM2 auto-labeling, Jetson SLAM, and ROS 2 demos.",
            "target": "../showreel.html",
            "directUrl": f"{SITE}showreel.html",
            "cta": "Watch Interactive Showreel ▶",
        },
        {
            "slug": "huggingface",
            "title": f"Hugging Face Hub — Open Models, Datasets & Portfolio Space | {owner_name}",
            "description": "Open YOLOv8l-Seg Indian road weights, 45K+ annotated dataset, GITAM-Campus-AV benchmark, and live portfolio Space.",
            "target": prof.get("huggingface") or "https://huggingface.co/Thippeswammy",
            "directUrl": prof.get("huggingface") or "https://huggingface.co/Thippeswammy",
            "cta": "Open Hugging Face Profile ↗",
        },
        {
            "slug": "github",
            "title": "GitHub — Open-Source CV, SLAM & Robotics (@thippeswammy)",
            "description": "AutoSegmentor (PyPI), IEEE DISCOVER 2026 VO Benchmark, DROID-SLAM Jetson, ORB-SLAM3 ROS 2, RTAB-Map SuperPoint, and LaneMappingTool.",
            "target": prof.get("github") or "https://github.com/thippeswammy",
            "directUrl": prof.get("github") or "https://github.com/thippeswammy",
            "cta": "Open GitHub Profile ↗",
        },
    ]

    featured_api: dict[str, dict] = {}
    for sp in specs:
        slug_name = sp["slug"]
        thumb_path = F_THUMBS_DIR / f"{slug_name}.jpg"
        thumb_size: tuple[int, int] | None = None
        sha8 = ""
        if thumb_path.exists():
            with Image.open(thumb_path) as im:
                if im.size != (OG_W, OG_H):
                    out_im = compose_og_1200x630(im)
                    out_im.save(thumb_path, format="JPEG", quality=88, optimize=True)
                    thumb_size = out_im.size
                else:
                    thumb_size = im.size
            sha8 = file_sha8(thumb_path)
        thumb_url = f"{SITE}assets/f-thumbs/{slug_name}.jpg" + (f"?v={sha8}" if sha8 else "")
        html_out = build_featured_html(
            slug_name=slug_name,
            title=sp["title"],
            description=sp["description"],
            thumb_url=thumb_url,
            thumb_size=thumb_size,
            target_url=sp["target"],
            cta_label=sp["cta"],
            owner_name=owner_name,
        )
        (SHARE_FEATURED_DIR / f"{slug_name}.html").write_text(html_out, encoding="utf-8")
        featured_api[slug_name] = {
            "shareUrl": f"{SITE}f/{slug_name}.html",
            "directUrl": sp["directUrl"],
            "thumbnail": thumb_url,
            "width": thumb_size[0] if thumb_size else None,
            "height": thumb_size[1] if thumb_size else None,
            "hash": sha8 or None,
            "title": sp["title"],
        }
    return featured_api


def extract_external_links(raw: dict) -> dict[str, object]:
    github = raw.get("url") if (raw.get("url") and "github.com" in str(raw.get("url"))) else None
    pages = raw.get("page")
    pypi = None
    hf_links: list[str] = []
    for l in (raw.get("links") or []) + (raw.get("extraLinks") or []):
        u = str(l.get("url") or "")
        if not u:
            continue
        if not github and "github.com/" in u:
            github = u
        if not pages and ".github.io/" in u:
            pages = u
        if not pypi and "pypi.org/" in u:
            pypi = u
        if "huggingface.co/" in u and u not in hf_links:
            hf_links.append(u)
    return {"github": github, "pages": pages, "pypi": pypi, "huggingface": hf_links}


def verify_api_integrity(api_doc: dict, hidden_ids: set[str]) -> None:
    projects = api_doc.get("projects") or {}
    featured = api_doc.get("featured") or {}
    for hid in hidden_ids:
        assert hid not in projects, f"Privacy leak: hidden project {hid} in projects_api.json!"
        assert not (SHARE_DETAILS_DIR / f"{hid}.html").exists(), f"Privacy leak: /p/{hid}.html exists!"
        assert not (SHARE_SHOWREEL_DIR / f"{hid}.html").exists(), f"Privacy leak: /s/{hid}.html exists!"
    for slug_name, fobj in featured.items():
        assert (SHARE_FEATURED_DIR / f"{slug_name}.html").exists(), f"Missing /f/{slug_name}.html"
        assert fobj["shareUrl"] == f"{SITE}f/{slug_name}.html"
    for pid, p in projects.items():
        assert (SHARE_DETAILS_DIR / f"{pid}.html").exists(), f"Missing /p/{pid}.html"
        if p.get("hasShowreel"):
            assert (SHARE_SHOWREEL_DIR / f"{pid}.html").exists(), f"Missing /s/{pid}.html"
            assert p["links"]["shareShowreel"] == f"{SITE}s/{pid}.html"
        assert p["links"]["shareDetails"] == f"{SITE}p/{pid}.html"
        og = p.get("og") or {}
        assert og.get("width") == OG_W and og.get("height") == OG_H, f"Non-1200x630 OG thumb on {pid}: {og}"
    print(
        f"  [API VERIFIED] v{api_doc['schemaVersion']}: {len(projects)} projects, "
        f"{len(featured)} featured routes, 0 privacy leaks, all 1200x630 thumbs & /p /s /f routes intact"
    )


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--force-thumbs", action="store_true", help="Rebuild all 1200x630 OG thumbnails from source")
    args = ap.parse_args()

    portfolio = json.loads(PORTFOLIO_JSON.read_text(encoding="utf-8"))
    live = json.loads(LIVE_JSON.read_text(encoding="utf-8")) if LIVE_JSON.exists() else {}
    live_repos = live.get("repos") or {}
    prof = portfolio.get("profile") or {}
    owner_name = prof.get("name", "Thippeswamy K S")
    fallback_avatar = prof.get("avatar", "https://avatars.githubusercontent.com/u/73697198?v=4")

    enabled_video_anchors = {p["anchor"] for p in discover_enabled_video_projects()}

    entries: list[dict] = []
    hidden_ids: set[str] = set()

    for part in portfolio.get("parts", []):
        cat = part.get("nav") or part.get("title") or part.get("id")
        for f in part.get("featured", []):
            if not is_project_visible(f):
                hidden_ids.add(f["id"])
                continue
            entries.append({
                "anchor": f["id"],
                "title": f["title"],
                "shortTitle": f["title"].split(":")[0].strip(),
                "category": cat,
                "description": strip_html(f.get("tagline") or f.get("short") or ""),
                "tags": list(f.get("tags") or []),
                "raw": f,
                "private": bool(f.get("private") or (f.get("status") or {}).get("kind") == "private"),
                "showDemo": f.get("showDemo", not bool(f.get("private"))),
            })
        for g in part.get("groups", []):
            for it in g.get("items", []):
                aid = f"repo-{slug(it['name'])}"
                if not is_project_visible(it):
                    hidden_ids.add(aid)
                    continue
                entries.append({
                    "anchor": aid,
                    "title": it["name"],
                    "shortTitle": it["name"],
                    "category": cat,
                    "description": strip_html(it.get("desc") or ""),
                    "tags": [t.strip() for t in str(it.get("tech") or "").split("·") if t.strip()],
                    "raw": it,
                    "private": bool(it.get("private")),
                    "showDemo": it.get("showDemo", not bool(it.get("private"))),
                })
    for g in (portfolio.get("more_work") or {}).get("groups", []):
        for it in g.get("items", []):
            aid = f"repo-{slug(it['name'])}"
            if not is_project_visible(it):
                hidden_ids.add(aid)
                continue
            entries.append({
                "anchor": aid,
                "title": it["name"],
                "shortTitle": it["name"],
                "category": g.get("title") or "More work",
                "description": strip_html(it.get("desc") or ""),
                "tags": [t.strip() for t in str(it.get("tech") or "").split("·") if t.strip()],
                "raw": it,
                "private": bool(it.get("private")),
                "showDemo": it.get("showDemo", not bool(it.get("private"))),
            })

    SHARE_DETAILS_DIR.mkdir(parents=True, exist_ok=True)
    SHARE_SHOWREEL_DIR.mkdir(parents=True, exist_ok=True)
    THUMBS_DIR.mkdir(parents=True, exist_ok=True)

    manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8")) if MANIFEST_PATH.exists() else {}

    api_projects: dict[str, dict] = {}
    thumb_ok = 0
    showreel_pages = 0
    video_showreel_count = 0
    keep_p: set[str] = set()
    keep_s: set[str] = set()
    keep_thumbs: set[str] = set()

    for idx, e in enumerate(entries, 1):
        anchor = e["anchor"]
        keep_p.add(f"{anchor}.html")
        keep_thumbs.add(f"{anchor}.jpg")

        allow_priv_media = bool(e["showDemo"] is True)
        media_info = inspect_project_media(e["raw"], live_repos, allow_priv_media)
        has_sr = media_info["totalDemos"] > 0 and (not e["private"] or allow_priv_media)
        has_vid = (anchor in enabled_video_anchors) or (media_info["videos"] > 0 and has_sr)
        if has_sr:
            keep_s.add(f"{anchor}.html")
        if has_vid:
            video_showreel_count += 1

        poster_src = media_info["posterSrc"]
        thumb_url = fallback_avatar
        thumb_size: tuple[int, int] | None = None
        thumb_hash: str | None = None
        if poster_src:
            out_jpg = THUMBS_DIR / f"{anchor}.jpg"
            res = make_jpeg_thumb(poster_src, out_jpg, manifest, force=args.force_thumbs)
            if res:
                thumb_size, thumb_hash = res
                thumb_url = f"{SITE}assets/p-thumbs/{anchor}.jpg?v={thumb_hash}"
                thumb_ok += 1

        # 1. Details share route (/p/<anchor>.html)
        p_html = build_route_html(
            mode="details",
            anchor=anchor,
            title=e["title"],
            description=e["description"],
            thumb_url=thumb_url,
            thumb_size=thumb_size,
            has_showreel=has_sr,
            has_video=has_vid,
            owner_name=owner_name,
        )
        (SHARE_DETAILS_DIR / f"{anchor}.html").write_text(p_html, encoding="utf-8")

        # 2. Showreel share route (/s/<anchor>.html) for ALL projects appearing in showreel.html (0 404s)
        if has_sr:
            s_html = build_route_html(
                mode="showreel",
                anchor=anchor,
                title=e["title"],
                description=e["description"],
                thumb_url=thumb_url,
                thumb_size=thumb_size,
                has_showreel=True,
                has_video=has_vid,
                owner_name=owner_name,
            )
            (SHARE_SHOWREEL_DIR / f"{anchor}.html").write_text(s_html, encoding="utf-8")
            showreel_pages += 1

        ext_links = extract_external_links(e["raw"])
        platforms = e["raw"].get("platforms") if isinstance(e["raw"].get("platforms"), list) else ["github", "huggingface"]
        api_projects[anchor] = {
            "id": anchor,
            "num": idx,
            "title": e["title"],
            "shortTitle": e["shortTitle"],
            "category": e["category"],
            "summary": e["description"],
            "tags": e["tags"][:8],
            "mediaCounts": {
                "videos": media_info["videos"],
                "images": media_info["images"],
                "diagrams": media_info["diagrams"],
                "runners": media_info["runners"],
            },
            "visibility": {
                "private": e["private"],
                "showProject": True,
                "showDemo": bool(e["showDemo"]),
                "platforms": platforms,
            },
            "hasShowreel": has_sr,
            "hasVideoDemo": has_vid,
            "thumbnail": thumb_url,
            "og": {
                "image": thumb_url,
                "width": thumb_size[0] if thumb_size else None,
                "height": thumb_size[1] if thumb_size else None,
                "hash": thumb_hash,
                "typeDetails": "article",
                "typeShowreel": "video.other" if has_vid else "article",
            },
            "links": {
                "shareDetails": f"{SITE}p/{anchor}.html",
                "shareShowreel": f"{SITE}s/{anchor}.html" if has_sr else None,
                "directDetails": f"{SITE}?open=details#{anchor}",
                "directShowreel": f"{SITE}showreel.html#{anchor}" if has_sr else None,
                "github": ext_links["github"],
                "pages": ext_links["pages"],
                "pypi": ext_links["pypi"],
                "huggingface": ext_links["huggingface"],
            },
            "linkedin": {
                "recommendedUrl": f"{SITE}p/{anchor}.html",
                "showreelUrl": f"{SITE}s/{anchor}.html" if has_sr else None,
            },
        }

    # Prune stale share pages & thumbnails
    for old in SHARE_DETAILS_DIR.glob("*.html"):
        if old.name not in keep_p:
            old.unlink()
    for old in SHARE_SHOWREEL_DIR.glob("*.html"):
        if old.name not in keep_s:
            old.unlink()
    for old in THUMBS_DIR.glob("*.jpg"):
        if old.name not in keep_thumbs:
            old.unlink()
    MANIFEST_PATH.write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8")

    featured_api = build_featured_routes(owner_name, prof, len(api_projects))

    api_doc = {
        "schemaVersion": "2.0",
        "generatedAt": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "baseUrl": SITE,
        "mirrorUrls": {
            "githubPages": SITE,
            "hfSpace": HF_SPACE_URL,
            "hfDirect": HF_DIRECT_URL,
        },
        "routes": {
            "detailsSharePattern": f"{SITE}p/{{id}}.html",
            "showreelSharePattern": f"{SITE}s/{{id}}.html",
            "featuredSharePattern": f"{SITE}f/{{slug}}.html",
            "detailsDirectPattern": f"{SITE}?open=details#{{id}}",
            "showreelDirectPattern": f"{SITE}showreel.html#{{id}}",
        },
        "usage": {
            "linkedin": "Share links.shareDetails (/p/{id}.html) or links.shareShowreel (/s/{id}.html) for guaranteed 1200x630 JPEG OG cards + instant redirect.",
            "cacheBust": "Thumbnails include ?v={og.hash} so LinkedInBot refreshes automatically after media changes.",
        },
        "counts": {
            "total": len(api_projects),
            "withThumbnails": thumb_ok,
            "withShowreel": showreel_pages,
            "withVideoShowreel": video_showreel_count,
            "featured": len(featured_api),
            "privateShowcaseEnabled": sum(1 for p in api_projects.values() if p["visibility"]["private"]),
        },
        "featured": featured_api,
        "projects": api_projects,
    }
    API_JSON.write_text(json.dumps(api_doc, indent=2) + "\n", encoding="utf-8")
    print(
        f"Built projects_api.json v2.0 ({len(api_projects)} projects, {showreel_pages} /s/*.html routes, "
        f"{len(featured_api)} /f/*.html routes, {thumb_ok} 1200x630 JPEG thumbs, "
        f"{api_doc['counts']['privateShowcaseEnabled']} private-demo-enabled)"
    )
    verify_api_integrity(api_doc, hidden_ids)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
