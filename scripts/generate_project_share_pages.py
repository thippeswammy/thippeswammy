#!/usr/bin/env python3
"""Build the structured Project Routing & Share API for thippeswammy.github.io.

Outputs (all derived canonically from data/portfolio.json + data/github_live.json):
  1. thippeswammy.github.io/data/projects_api.json  (Schema v1.0 machine-readable catalog)
  2. thippeswammy.github.io/p/<id>.html             (Project Details share route with JPEG OG thumbnail -> /?open=details#<id>)
  3. thippeswammy.github.io/s/<id>.html             (Project Showreel share route with JPEG OG thumbnail -> /showreel.html#<id>)
  4. thippeswammy.github.io/assets/p-thumbs/<id>.jpg (LinkedIn/Slack/X-compatible JPEG thumbnails)

Works uniformly for ALL visible projects—both public repos AND private projects with visibility/demo enabled
(e.g. semantic-robot-perception, connect2park, scenecomposer)—while strictly enforcing showProject=false privacy gates.
"""
from __future__ import annotations

import html
import io
import json
import re
import subprocess
import tempfile
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

from PIL import Image

from build_clips import discover_enabled_video_projects, is_project_visible

ROOT = Path(__file__).resolve().parent.parent
PORTFOLIO_ROOT = ROOT.parent / "thippeswammy.github.io"
PORTFOLIO_JSON = PORTFOLIO_ROOT / "data" / "portfolio.json"
LIVE_JSON = PORTFOLIO_ROOT / "data" / "github_live.json"
API_JSON = PORTFOLIO_ROOT / "data" / "projects_api.json"
SHARE_DETAILS_DIR = PORTFOLIO_ROOT / "p"
SHARE_SHOWREEL_DIR = PORTFOLIO_ROOT / "s"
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
    if entry.get("media") and entry["media"].get("src"):
        return entry["media"]["src"]
    dg = entry.get("diagram")
    if isinstance(dg, dict) and dg.get("src"):
        return dg["src"]
    if isinstance(dg, list) and dg and dg[0].get("src"):
        return dg[0]["src"]
    return None


def make_jpeg_thumb(src: str, out_jpg: Path) -> tuple[int, int] | None:
    """Convert local/remote poster (WebP/PNG/JPG/SVG) into a LinkedIn-compatible JPEG thumbnail."""
    out_jpg.parent.mkdir(parents=True, exist_ok=True)
    # Reuse fresh existing thumbnail if already built to keep sync fast
    if out_jpg.exists() and out_jpg.stat().st_size > 2000:
        try:
            with Image.open(out_jpg) as existing:
                return existing.size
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
        if src.startswith(SITE):
            lp = PORTFOLIO_ROOT / src[len(SITE):]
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
            rgb.thumbnail((1200, 675), Image.Resampling.LANCZOS)
            rgb.save(out_jpg, format="JPEG", quality=86, optimize=True)
            return rgb.size
    except Exception as e:
        print(f"  [WARN] Failed converting {src} -> {out_jpg.name}: {e}")
        return None


def build_route_html(
    *,
    mode: str,
    anchor: str,
    title: str,
    description: str,
    thumb_url: str,
    thumb_size: tuple[int, int] | None,
    has_showreel: bool,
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
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>{esc(full_title)}</title>
  <meta name="description" content="{esc(description)}">
  <meta property="og:type" content="{'video.other' if is_showreel else 'article'}">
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
      <a class="btn primary" href="{esc(target_rel)}">{esc(primary_lbl)}</a>
{alt_btn}      <a class="btn" href="../">Portfolio Home</a>
    </div>
  </div>
</body>
</html>
"""


def extract_external_links(raw: dict) -> dict[str, object]:
    github = raw.get("url") if (raw.get("url") and "github.com" in str(raw.get("url"))) else None
    pages = raw.get("page")
    hf_links: list[str] = []
    for l in (raw.get("links") or []) + (raw.get("extraLinks") or []):
        u = str(l.get("url") or "")
        if not u:
            continue
        if not github and "github.com/" in u:
            github = u
        if not pages and ".github.io/" in u:
            pages = u
        if "huggingface.co/" in u and u not in hf_links:
            hf_links.append(u)
    return {"github": github, "pages": pages, "huggingface": hf_links}


def verify_api_integrity(api_doc: dict, hidden_ids: set[str]) -> None:
    projects = api_doc.get("projects") or {}
    for hid in hidden_ids:
        assert hid not in projects, f"Privacy leak: hidden project {hid} in projects_api.json!"
        assert not (SHARE_DETAILS_DIR / f"{hid}.html").exists(), f"Privacy leak: /p/{hid}.html exists!"
        assert not (SHARE_SHOWREEL_DIR / f"{hid}.html").exists(), f"Privacy leak: /s/{hid}.html exists!"
    for pid, p in projects.items():
        assert (SHARE_DETAILS_DIR / f"{pid}.html").exists(), f"Missing /p/{pid}.html"
        if p.get("hasShowreel"):
            assert (SHARE_SHOWREEL_DIR / f"{pid}.html").exists(), f"Missing /s/{pid}.html"
            assert p["links"]["shareShowreel"] == f"{SITE}s/{pid}.html"
        assert p["links"]["shareDetails"] == f"{SITE}p/{pid}.html"
    print(f"  [API VERIFIED] {len(projects)} projects, 0 privacy leaks, all /p & /s routes intact")


def main() -> int:
    portfolio = json.loads(PORTFOLIO_JSON.read_text(encoding="utf-8"))
    live = json.loads(LIVE_JSON.read_text(encoding="utf-8")) if LIVE_JSON.exists() else {}
    live_repos = live.get("repos") or {}
    owner_name = (portfolio.get("profile") or {}).get("name", "Thippeswamy K S")
    fallback_avatar = (portfolio.get("profile") or {}).get("avatar", "https://avatars.githubusercontent.com/u/73697198?v=4")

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
                "category": cat,
                "description": strip_html(f.get("tagline") or f.get("short") or ""),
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
                    "category": cat,
                    "description": strip_html(it.get("desc") or ""),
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
                "category": g.get("title") or "More work",
                "description": strip_html(it.get("desc") or ""),
                "raw": it,
                "private": bool(it.get("private")),
                "showDemo": it.get("showDemo", not bool(it.get("private"))),
            })

    SHARE_DETAILS_DIR.mkdir(parents=True, exist_ok=True)
    SHARE_SHOWREEL_DIR.mkdir(parents=True, exist_ok=True)
    THUMBS_DIR.mkdir(parents=True, exist_ok=True)

    keep_p = {f"{e['anchor']}.html" for e in entries}
    keep_s = {f"{e['anchor']}.html" for e in entries if e["anchor"] in enabled_video_anchors}
    keep_thumbs = {f"{e['anchor']}.jpg" for e in entries}

    for old in SHARE_DETAILS_DIR.glob("*.html"):
        if old.name not in keep_p:
            old.unlink()
    for old in SHARE_SHOWREEL_DIR.glob("*.html"):
        if old.name not in keep_s:
            old.unlink()
    for old in THUMBS_DIR.glob("*.jpg"):
        if old.name not in keep_thumbs:
            old.unlink()

    api_projects: dict[str, dict] = {}
    thumb_ok = 0
    showreel_pages = 0

    for e in entries:
        anchor = e["anchor"]
        has_sr = anchor in enabled_video_anchors
        allow_priv_media = bool(e["showDemo"] is True)
        poster_src = find_poster_source(e["raw"], live_repos, allow_priv_media)
        thumb_url = fallback_avatar
        thumb_size = None
        if poster_src:
            out_jpg = THUMBS_DIR / f"{anchor}.jpg"
            sz = make_jpeg_thumb(poster_src, out_jpg)
            if sz:
                thumb_url = f"{SITE}assets/p-thumbs/{anchor}.jpg"
                thumb_size = sz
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
            owner_name=owner_name,
        )
        (SHARE_DETAILS_DIR / f"{anchor}.html").write_text(p_html, encoding="utf-8")

        # 2. Showreel share route (/s/<anchor>.html) when project has an enabled demo
        if has_sr:
            s_html = build_route_html(
                mode="showreel",
                anchor=anchor,
                title=e["title"],
                description=e["description"],
                thumb_url=thumb_url,
                thumb_size=thumb_size,
                has_showreel=True,
                owner_name=owner_name,
            )
            (SHARE_SHOWREEL_DIR / f"{anchor}.html").write_text(s_html, encoding="utf-8")
            showreel_pages += 1

        ext_links = extract_external_links(e["raw"])
        api_projects[anchor] = {
            "id": anchor,
            "title": e["title"],
            "category": e["category"],
            "summary": e["description"],
            "visibility": {
                "private": e["private"],
                "showProject": True,
                "showDemo": bool(e["showDemo"]),
            },
            "hasShowreel": has_sr,
            "thumbnail": thumb_url,
            "links": {
                "shareDetails": f"{SITE}p/{anchor}.html",
                "shareShowreel": f"{SITE}s/{anchor}.html" if has_sr else None,
                "directDetails": f"{SITE}?open=details#{anchor}",
                "directShowreel": f"{SITE}showreel.html#{anchor}" if has_sr else None,
                "github": ext_links["github"],
                "pages": ext_links["pages"],
                "huggingface": ext_links["huggingface"],
            },
        }

    api_doc = {
        "schemaVersion": "1.0",
        "generatedAt": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "baseUrl": SITE,
        "routes": {
            "detailsSharePattern": f"{SITE}p/{{id}}.html",
            "showreelSharePattern": f"{SITE}s/{{id}}.html",
            "detailsDirectPattern": f"{SITE}?open=details#{{id}}",
            "showreelDirectPattern": f"{SITE}showreel.html#{{id}}",
        },
        "counts": {
            "total": len(api_projects),
            "withThumbnails": thumb_ok,
            "withShowreel": showreel_pages,
            "privateShowcaseEnabled": sum(1 for p in api_projects.values() if p["visibility"]["private"]),
        },
        "projects": api_projects,
    }
    API_JSON.write_text(json.dumps(api_doc, indent=2) + "\n", encoding="utf-8")
    print(
        f"Built projects_api.json ({len(api_projects)} projects, {showreel_pages} /s/*.html showreel routes, "
        f"{thumb_ok} JPEG thumbs, {api_doc['counts']['privateShowcaseEnabled']} private-demo-enabled)"
    )
    verify_api_integrity(api_doc, hidden_ids)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
