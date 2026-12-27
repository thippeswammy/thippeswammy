#!/usr/bin/env python3
"""Auto-sync enabled portfolio projects and build individually clickable looping WebP clips.

Reads ALL visible & demo-enabled projects dynamically from:
  - ../thippeswammy.github.io/data/portfolio.json
  - ../thippeswammy.github.io/data/github_live.json

Generates compact, theme-framed looping animated .webp clips in assets/clips/<anchor>.webp
so EVERY visible card on github.com/thippeswammy is its OWN independent <a href> link
(100% accurate click-to-project navigation with zero mismatch!).
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from portfolio_theme import ACCENT_PRESETS, THEME_ORDER, resolve_default_theme

ROOT = Path(__file__).resolve().parent.parent
PORTFOLIO_ROOT = ROOT.parent / "thippeswammy.github.io"
PORTFOLIO_JSON = PORTFOLIO_ROOT / "data" / "portfolio.json"
LIVE_JSON = PORTFOLIO_ROOT / "data" / "github_live.json"
OVERRIDES_JSON = ROOT / "scripts" / "clip_overrides.json"
CLIPS_DIR = ROOT / "assets" / "clips"

FONT_BOLD = [
    "/usr/share/fonts/truetype/noto/NotoSans-Bold.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
]
FONT_MONO = [
    "/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf",
    "/usr/share/fonts/truetype/noto/NotoSans-Bold.ttf",
]


def load_font(candidates: list[str], size: int):
    for p in candidates:
        if Path(p).exists():
            return ImageFont.truetype(p, size)
    return ImageFont.load_default()


def slug(s: str) -> str:
    return re.sub(r"^-|-$", "", re.sub(r"[^a-z0-9]+", "-", str(s).lower()))


def is_project_visible(obj: dict) -> bool:
    if not obj:
        return False
    if obj.get("showProject") is False or obj.get("hidden") is True:
        return False
    vis = obj.get("visibility")
    if isinstance(vis, dict) and vis.get("showProject") is False:
        return False
    return True


def is_demo_allowed(obj: dict) -> bool:
    if not is_project_visible(obj):
        return False
    priv = bool(obj.get("private") or (obj.get("status") or {}).get("kind") == "private")
    vis = obj.get("visibility")
    sd = vis.get("showDemo") if (isinstance(vis, dict) and isinstance(vis.get("showDemo"), bool)) else obj.get("showDemo")
    if sd is False:
        return False
    if priv and sd is not True:
        return False
    return True


def discover_enabled_video_projects() -> list[dict]:
    """Dynamically collect ALL visible, demo-enabled portfolio projects that have video demos."""
    pf = json.loads(PORTFOLIO_JSON.read_text(encoding="utf-8"))
    live = json.loads(LIVE_JSON.read_text(encoding="utf-8")).get("repos", {})
    ov_doc = json.loads(OVERRIDES_JSON.read_text(encoding="utf-8")) if OVERRIDES_JSON.exists() else {}
    overrides = ov_doc.get("overrides") or {}

    def first_video(obj: dict, repo_keys: list[str]) -> tuple[str, dict] | None:
        if not is_demo_allowed(obj):
            return None
        for rk in repo_keys:
            if rk and rk in live:
                for d in live[rk].get("demos", []):
                    if d.get("type") == "video":
                        return rk, d
        return None

    def normalize_poster(poster: str) -> str:
        if not poster:
            return ""
        if poster.startswith("http"):
            return poster
        return f"https://thippeswammy.github.io/{poster.lstrip('/')}"

    projects: list[dict] = []
    seen_anchors: set[str] = set()

    def register(anchor: str, title: str, section: str, obj: dict, repo_keys: list[str], kind: str) -> None:
        if anchor in seen_anchors:
            return
        hit = first_video(obj, repo_keys)
        if not hit:
            return
        seen_anchors.add(anchor)
        rk, demo = hit
        ov = overrides.get(anchor) or {}
        short_title = ov.get("short_label") or title.split(":")[0].strip()
        if len(short_title) > 22:
            short_title = short_title[:21].rstrip() + "…"
        projects.append({
            "anchor": anchor,
            "title": title.split(":")[0].strip(),
            "short_label": short_title,
            "section": section,
            "category": ov.get("category") or section.upper(),
            "kind": kind,
            "repo": rk,
            "video_src": demo.get("src", ""),
            "poster_url": normalize_poster(demo.get("poster", "")),
            "local_source": ov.get("local", ""),
            "start": float(ov.get("start", 1.5)),
            "speed": float(ov.get("speed", 1.3)),
            "crop": ov.get("crop", ""),
        })

    def extract_item_repos(it: dict) -> list[str]:
        out: list[str] = []
        url = str(it.get("url") or "")
        m = re.search(r"github\.com/([^/?#]+)/([^/?#]+)", url)
        if m:
            out.append(m.group(2) if m.group(1) == "thippeswammy" else f"{m.group(1)}/{m.group(2)}")
        if it.get("repo"):
            out.append(it["repo"])
        elif it.get("name") and " " not in it["name"]:
            out.append(it["name"])
        for a in it.get("also", []):
            if not is_project_visible(a):
                continue
            au = str(a.get("url") or "")
            am = re.search(r"github\.com/([^/?#]+)/([^/?#]+)", au)
            if am:
                out.append(am.group(2) if am.group(1) == "thippeswammy" else f"{am.group(1)}/{am.group(2)}")
            elif a.get("repo"):
                out.append(a["repo"])
        out.extend(it.get("mediaRepos", []))
        return [r for r in out if r]

    for part in pf.get("parts", []):
        nav = part.get("nav", "Projects")
        for f in part.get("featured", []):
            if not is_project_visible(f):
                continue
            rks = [f.get("repo")] + f.get("repos", []) + f.get("mediaRepos", [])
            register(f["id"], f["title"], nav, f, rks, "featured")
        for g in part.get("groups", []):
            for it in g.get("items", []):
                if not is_project_visible(it):
                    continue
                register("repo-" + slug(it["name"]), it["name"], nav, it, extract_item_repos(it), "group")

    for g in (pf.get("more_work") or {}).get("groups", []):
        gtitle = g.get("title", "More Work")
        for it in g.get("items", []):
            if not is_project_visible(it):
                continue
            register("repo-" + slug(it["name"]), it["name"], gtitle, it, extract_item_repos(it), "more")

    # Assign 1-based global index matching portfolio order
    for idx, p in enumerate(projects, 1):
        p["num"] = idx
    return projects


def rounded_mask(w: int, h: int, r: int) -> Image.Image:
    m = Image.new("L", (w, h), 0)
    ImageDraw.Draw(m).rounded_rectangle([0, 0, w - 1, h - 1], radius=r, fill=255)
    return m


def render_clip_webp(
    proj: dict,
    out_path: Path,
    width: int,
    height: int,
    fps: int,
    duration_s: float,
    is_center_spotlight: bool,
    preset: dict,
    max_kb: int,
) -> int:
    source = proj["local_source"]
    if not source or not Path(source).exists():
        # Fall back to relative local asset inside portfolio repo if present
        cand = PORTFOLIO_ROOT / proj["video_src"].lstrip("/")
        if cand.exists():
            source = str(cand)
        else:
            raise FileNotFoundError(f"No local source for {proj['anchor']}")

    n_frames = max(12, int(round(duration_s * fps)))
    filters = []
    if proj["crop"]:
        filters.append(f"crop={proj['crop']}")
    if proj["speed"] and abs(proj["speed"] - 1.0) > 1e-3:
        filters.append(f"setpts=PTS/{proj['speed']:.3f}")
    filters.append(f"fps={fps}")
    filters.append(
        f"scale={width}:{height}:force_original_aspect_ratio=increase:flags=lanczos,"
        f"crop={width}:{height}"
    )
    dur_in = duration_s * max(proj["speed"], 1.0) + 1.5
    raw = subprocess.check_output([
        "ffmpeg", "-v", "error",
        "-ss", f"{proj['start']:.2f}",
        "-i", source,
        "-t", f"{dur_in:.2f}",
        "-vf", ",".join(filters),
        "-frames:v", str(n_frames),
        "-f", "rawvideo", "-pix_fmt", "rgb24", "-"
    ])
    fb = width * height * 3
    cnt = len(raw) // fb
    frames = [Image.frombytes("RGB", (width, height), raw[i * fb : (i + 1) * fb]) for i in range(cnt)]
    while len(frames) < n_frames:
        frames.append(frames[-1].copy())

    r1, g1, b1 = preset["rgb1"]
    r2, g2, b2 = preset["rgb2"]
    pr, pg, pb = preset["pill_hi_rgb"]

    f_title = load_font(FONT_BOLD, 17 if is_center_spotlight else 14)
    f_pill = load_font(FONT_MONO, 10 if is_center_spotlight else 9)

    # Pre-build static overlay (gradient scrim + pills + theme frame)
    overlay = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    scrim_h = int(height * 0.42)
    scrim = np.zeros((height, width, 4), dtype=np.uint8)
    grad = np.linspace(0.0, 1.0, scrim_h) ** 1.45
    scrim[height - scrim_h :, :, 0] = 6
    scrim[height - scrim_h :, :, 1] = 6
    scrim[height - scrim_h :, :, 2] = 15
    scrim[height - scrim_h :, :, 3] = (grad * 225).astype(np.uint8)[:, None]
    overlay = Image.alpha_composite(overlay, Image.fromarray(scrim, mode="RGBA"))

    d = ImageDraw.Draw(overlay)
    # Top-left numbered category pill
    cat_txt = f"{proj['num']:02d} · {proj['category']}"
    tb = d.textbbox((0, 0), cat_txt, font=f_pill)
    pw, ph = tb[2] - tb[0] + 16, tb[3] - tb[1] + 9
    d.rounded_rectangle(
        [10, 10, 10 + pw, 10 + ph],
        radius=ph // 2,
        fill=(6, 6, 15, 210),
        outline=(r1, g1, b1, 210) if is_center_spotlight else (148, 163, 184, 140),
        width=1,
    )
    d.text((18, 14), cat_txt, font=f_pill, fill=(pr, pg, pb, 255) if is_center_spotlight else (226, 232, 240, 240))

    # Bottom title + OPEN CTA pill
    d.text((12, height - (30 if is_center_spotlight else 26)), proj["short_label"], font=f_title, fill=(248, 250, 252, 255))
    cta = "DETAILS >" if is_center_spotlight else "OPEN >"
    cb = d.textbbox((0, 0), cta, font=f_pill)
    cw, ch = cb[2] - cb[0] + 14, cb[3] - cb[1] + 8
    cx1, cy1 = width - 10 - cw, height - 10 - ch
    d.rounded_rectangle(
        [cx1, cy1, cx1 + cw, cy1 + ch],
        radius=ch // 2,
        fill=(r1, g1, b1, 55 if is_center_spotlight else 36),
        outline=(r2, g2, b2, 220) if is_center_spotlight else (r1, g1, b1, 165),
        width=1,
    )
    d.text((cx1 + 7, cy1 + 3), cta, font=f_pill, fill=(pr, pg, pb, 255))

    # Signature 3px top gradient bar on center spotlight
    if is_center_spotlight:
        for x in range(14, width - 14):
            u = (x - 14) / max(1, width - 28)
            rr = int(r1 + (r2 - r1) * u)
            gg = int(g1 + (g2 - g1) * u)
            bb = int(b1 + (b2 - b1) * u)
            d.line([(x, 1), (x, 3)], fill=(rr, gg, bb, 245))

    rad = 16 if is_center_spotlight else 12
    mask = rounded_mask(width, height, rad)
    border_rgba = (r1, g1, b1, 245) if is_center_spotlight else (148, 163, 184, 110)
    border_w = 2 if is_center_spotlight else 1

    # Composite frames over #06060f base with rounded corners
    out_frames: list[Image.Image] = []
    for fr in frames:
        comp = Image.alpha_composite(fr.convert("RGBA"), overlay)
        base = Image.new("RGBA", (width, height), (6, 6, 15, 255))
        base.paste(comp, (0, 0), mask)
        ImageDraw.Draw(base).rounded_rectangle([0, 0, width - 1, height - 1], radius=rad, outline=border_rgba, width=border_w)
        out_frames.append(base.convert("RGB"))

    out_path.parent.mkdir(parents=True, exist_ok=True)
    q = 72 if is_center_spotlight else 64
    while q >= 38:
        cmd = [
            "ffmpeg", "-y", "-v", "error",
            "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{width}x{height}", "-r", str(fps), "-i", "-",
            "-c:v", "libwebp_anim", "-lossless", "0", "-q:v", str(q), "-compression_level", "4", "-loop", "0",
            str(out_path),
        ]
        proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
        assert proc.stdin is not None
        for fr in out_frames:
            proc.stdin.write(fr.tobytes())
        proc.stdin.close()
        if proc.wait() != 0:
            raise RuntimeError(f"ffmpeg failed for {out_path}")
        size = out_path.stat().st_size
        if size <= max_kb * 1024 or q <= 42:
            return size
        q -= 8
    return out_path.stat().st_size


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--theme", choices=list(THEME_ORDER), default=None)
    args = ap.parse_args()

    theme_name = resolve_default_theme(args.theme)
    preset = ACCENT_PRESETS[theme_name]
    ov_doc = json.loads(OVERRIDES_JSON.read_text(encoding="utf-8")) if OVERRIDES_JSON.exists() else {}
    spotlight_ids = ov_doc.get("spotlight_order") or []
    live_ids = set(ov_doc.get("live_webp_ids") or [])

    projects = discover_enabled_video_projects()
    by_anchor = {p["anchor"]: p for p in projects}
    center_id = spotlight_ids[1] if len(spotlight_ids) >= 2 else (projects[0]["anchor"] if projects else "")

    # Remove stale legacy single-image reel so repo stays lean
    old_reel = CLIPS_DIR / "spotlight_reel.webp"
    if old_reel.exists():
        old_reel.unlink()

    total_bytes = 0
    for p in projects:
        anc = p["anchor"]
        if anc not in live_ids:
            continue
        is_center = anc == center_id
        is_side = anc in spotlight_ids and not is_center
        w, h = (460, 260) if is_center else ((360, 204) if is_side else (320, 180))
        fps = 10 if (is_center or is_side) else 8
        dur = 3.2 if (is_center or is_side) else 2.6
        max_kb = 480 if is_center else (340 if is_side else 240)
        out_p = CLIPS_DIR / f"{anc}.webp"
        try:
            sz = render_clip_webp(p, out_p, w, h, fps, dur, is_center, preset, max_kb)
            total_bytes += sz
            print(f"  [CLIP] {p['num']:02d} {anc:28s} -> {out_p.name} ({sz / 1024:.0f} KB, {w}x{h}@{fps}fps)")
        except Exception as e:
            print(f"  [SKIP] {anc}: {e}")

    print(f"Total animated clips size: {total_bytes / (1024 * 1024):.2f} MB across {len(list(CLIPS_DIR.glob('*.webp')))} files (theme={theme_name})")


if __name__ == "__main__":
    main()
