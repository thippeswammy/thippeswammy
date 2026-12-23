#!/usr/bin/env python3
"""Auto-synced 3-slot rolling coverflow showcase builder for github.com/thippeswammy.

Dynamically discovers ALL visible & demo-enabled video projects from:
  - ../thippeswammy.github.io/data/portfolio.json
  - ../thippeswammy.github.io/data/github_live.json
  - ../thippeswammy.github.io/script/media_sources.json

Rolls smoothly through EVERY enabled video project one after another in a 3-slot
coverflow cinema stage (smaller moving Left · bigger glowing Center spotlight · smaller
moving Right), styled with the active portfolio theme preset (amber | rose | emerald | indigo)
and automatically budgeted under ~4.2 MB for crisp, instant loading on GitHub.
"""
from __future__ import annotations

import argparse
import json
import math
import subprocess
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageFont

from build_clips import CLIPS_DIR, PORTFOLIO_ROOT, discover_enabled_video_projects
from portfolio_theme import ACCENT_PRESETS, THEME_ORDER, resolve_default_theme

ROOT = Path(__file__).resolve().parent.parent
MEDIA_SOURCES_JSON = PORTFOLIO_ROOT / "script" / "media_sources.json"
OUT_WEBP = CLIPS_DIR / "rolling_showcase.webp"

FONT_BOLD = [
    "/usr/share/fonts/truetype/noto/NotoSans-Bold.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
]
FONT_REG = [
    "/usr/share/fonts/truetype/noto/NotoSans-Regular.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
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


def ease_in_out(t: float) -> float:
    t = max(0.0, min(1.0, t))
    return t * t * (3.0 - 2.0 * t)


def lerp(a: float, b: float, t: float) -> float:
    return a + (b - a) * t


def resolve_video_source(proj: dict, ms_doc: dict) -> str:
    if proj.get("local_source") and Path(proj["local_source"]).exists():
        return proj["local_source"]
    local_root = Path(ms_doc.get("local_demo_root", ""))
    repo_entry = (ms_doc.get("repos") or {}).get(proj["repo"]) or {}
    for mi in repo_entry.get("items", []):
        s = str(mi.get("source", ""))
        if mi.get("type") == "video" and s.startswith("local:"):
            cand = local_root / s[len("local:") :]
            if cand.exists():
                return str(cand)
    vsrc = proj.get("video_src", "")
    if vsrc and not vsrc.startswith("http"):
        cand = PORTFOLIO_ROOT / vsrc.lstrip("/")
        if cand.exists():
            return str(cand)
    return vsrc


def decode_frames(
    source: str,
    start: float,
    speed: float,
    crop: str,
    width: int,
    height: int,
    fps: int,
    n_frames: int,
) -> list[Image.Image]:
    filters = []
    if crop:
        filters.append(f"crop={crop}")
    if speed and abs(speed - 1.0) > 1e-3:
        filters.append(f"setpts=PTS/{speed:.3f}")
    filters.append(f"fps={fps}")
    filters.append(
        f"scale={width}:{height}:force_original_aspect_ratio=increase:flags=lanczos,"
        f"crop={width}:{height}"
    )
    dur_needed = (n_frames / fps) * max(speed, 1.0) + 1.5
    cmd = ["ffmpeg", "-v", "error"]
    if not source.startswith("http") and start > 0:
        cmd += ["-ss", f"{start:.2f}"]
    cmd += [
        "-i", source,
        "-t", f"{dur_needed:.2f}",
        "-vf", ",".join(filters),
        "-frames:v", str(n_frames),
        "-f", "rawvideo", "-pix_fmt", "rgb24", "-",
    ]
    raw = subprocess.check_output(cmd, timeout=30)
    fb = width * height * 3
    cnt = len(raw) // fb
    if cnt == 0:
        raise RuntimeError(f"Decoded 0 frames from {source}")
    frames = [Image.frombytes("RGB", (width, height), raw[i * fb : (i + 1) * fb]) for i in range(cnt)]
    while len(frames) < n_frames:
        frames.append(frames[-1].copy())
    return frames


def rounded_mask(w: int, h: int, r: int) -> Image.Image:
    m = Image.new("L", (w, h), 0)
    ImageDraw.Draw(m).rounded_rectangle([0, 0, w - 1, h - 1], radius=r, fill=255)
    return m


def build_base_stage(W: int, H: int, font_mono, preset: dict) -> Image.Image:
    r1, g1, b1 = preset["rgb1"]
    r2, g2, b2 = preset["rgb2"]
    arr = np.zeros((H, W, 3), dtype=np.float32)
    ys = np.linspace(0.0, 1.0, H)[:, None]
    xs = np.linspace(0.0, 1.0, W)[None, :]

    arr[:, :, 0] = 6 + 5 * (1.0 - np.abs(xs - 0.5) * 1.4) + 3 * ys
    arr[:, :, 1] = 6 + 7 * (1.0 - np.abs(xs - 0.5) * 1.4) + 4 * ys
    arr[:, :, 2] = 15 + 13 * (1.0 - np.abs(xs - 0.5) * 1.4) + 6 * ys

    dist_c = ((xs - 0.5) / 0.34) ** 2 + ((ys - 0.46) / 0.44) ** 2
    glow = np.exp(-dist_c * 1.8)
    arr[:, :, 0] += glow * (r1 * 0.14)
    arr[:, :, 1] += glow * (g1 * 0.14)
    arr[:, :, 2] += glow * (b1 * 0.14)

    img = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), mode="RGB").convert("RGBA")
    overlay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(overlay)
    for gx in range(24, W, 28):
        for gy in range(22, H - 24, 28):
            d.point((gx, gy), fill=(148, 163, 184, 24))

    for x in range(20, W - 20):
        u = (x - 20) / max(1, (W - 40))
        d.line([(x, 1), (x, 3)], fill=(int(lerp(r1, r2, u)), int(lerp(g1, g2, u)), int(lerp(b1, b2, u)), 235))

    d.rounded_rectangle([1, 1, W - 2, H - 2], radius=22, outline=(255, 255, 255, 24), width=1)

    d.text((22, H - 24), "● WORK IN MOTION", font=font_mono, fill=(r1, g1, b1, 225))
    right_lbl = "CLICK TO EXPLORE INTERACTIVE SHOWREEL ->"
    bb = d.textbbox((0, 0), right_lbl, font=font_mono)
    d.text((W - 22 - (bb[2] - bb[0]), H - 24), right_lbl, font=font_mono, fill=(148, 163, 184, 195))
    return Image.alpha_composite(img, overlay)


def render_card(
    frame: Image.Image,
    proj: dict,
    idx: int,
    total: int,
    tw: int,
    th: int,
    focus: float,
    side_pos: float,
    fonts: dict,
    preset: dict,
) -> Image.Image:
    r1, g1, b1 = preset["rgb1"]
    r2, g2, b2 = preset["rgb2"]
    pr, pg, pb = preset["pill_hi_rgb"]
    cr, cg, cb_c = preset["cta_hi_rgb"]

    im = frame.resize((tw, th), Image.Resampling.LANCZOS)
    bright = lerp(0.54, 1.0, focus)
    if bright < 0.99:
        im = ImageEnhance.Brightness(im).enhance(bright)
    im = im.convert("RGBA")

    scrim_h = max(42, int(th * 0.42))
    scrim = np.zeros((th, tw, 4), dtype=np.uint8)
    grad = np.linspace(0.0, 1.0, scrim_h) ** 1.45
    scrim[th - scrim_h :, :, 0] = 6
    scrim[th - scrim_h :, :, 1] = 6
    scrim[th - scrim_h :, :, 2] = 15
    scrim[th - scrim_h :, :, 3] = (grad * int(lerp(165, 220, focus))).astype(np.uint8)[:, None]
    im = Image.alpha_composite(im, Image.fromarray(scrim, mode="RGBA"))

    txt = Image.new("RGBA", (tw, th), (0, 0, 0, 0))
    d = ImageDraw.Draw(txt)

    if focus > 0.35:
        ap = int(255 * min(1.0, (focus - 0.35) / 0.65))
        cat_txt = f"{idx + 1:02d}/{total:02d} · {proj['category']}"
        tb = d.textbbox((0, 0), cat_txt, font=fonts["pill"])
        pw, ph = tb[2] - tb[0] + 16, tb[3] - tb[1] + 9
        d.rounded_rectangle(
            [11, 11, 11 + pw, 11 + ph],
            radius=ph // 2,
            fill=(6, 6, 15, int(210 * ap / 255)),
            outline=(r1, g1, b1, int(195 * ap / 255)),
            width=1,
        )
        d.text((19, 15), cat_txt, font=fonts["pill"], fill=(pr, pg, pb, ap))

        d.text((13, th - 34), proj["short_label"], font=fonts["title"], fill=(248, 250, 252, ap))
        cta = "WATCH >"
        cb = d.textbbox((0, 0), cta, font=fonts["pill"])
        cw, ch = cb[2] - cb[0] + 14, cb[3] - cb[1] + 8
        cx1, cy1 = tw - 11 - cw, th - 11 - ch
        d.rounded_rectangle(
            [cx1, cy1, cx1 + cw, cy1 + ch],
            radius=ch // 2,
            fill=(r1, g1, b1, int(48 * ap / 255)),
            outline=(r2, g2, b2, int(205 * ap / 255)),
            width=1,
        )
        d.text((cx1 + 7, cy1 + 3), cta, font=fonts["pill"], fill=(cr, cg, cb_c, ap))
    else:
        lbl = proj["short_label"]
        if side_pos > 0:
            sb = d.textbbox((0, 0), lbl, font=fonts["side"])
            d.text((tw - 10 - (sb[2] - sb[0]), th - 22), lbl, font=fonts["side"], fill=(226, 232, 240, 215))
        else:
            d.text((10, th - 22), lbl, font=fonts["side"], fill=(226, 232, 240, 215))

    im = Image.alpha_composite(im, txt)
    rad = int(lerp(10, 14, focus))
    card = Image.new("RGBA", (tw, th), (0, 0, 0, 0))
    card.paste(im, (0, 0), rounded_mask(tw, th, rad))

    bd = ImageDraw.Draw(card)
    if focus > 0.25:
        bd.rounded_rectangle(
            [0, 0, tw - 1, th - 1],
            radius=rad,
            outline=(int(lerp(148, r1, focus)), int(lerp(163, g1, focus)), int(lerp(184, b1, focus)), int(lerp(75, 245, focus))),
            width=2,
        )
    else:
        bd.rounded_rectangle([0, 0, tw - 1, th - 1], radius=rad, outline=(148, 163, 184, 65), width=1)
    return card


def draw_progress_bar(canvas: Image.Image, n: int, active_idx: int, trans_t: float, preset: dict) -> None:
    """Clean continuous progress bar along bottom center (scales cleanly for any N projects)."""
    r1, g1, b1 = preset["rgb1"]
    r2, g2, b2 = preset["rgb2"]
    W, H = canvas.size
    d = ImageDraw.Draw(canvas)
    bar_w = 240
    bar_h = 5
    x0 = (W - bar_w) // 2
    y0 = H - 20
    d.rounded_rectangle([x0, y0, x0 + bar_w, y0 + bar_h], radius=3, fill=(30, 41, 59, 180))
    seg_w = max(14, bar_w / max(1, n))
    pos_f = (active_idx + trans_t) % n
    hx0 = x0 + (pos_f / n) * (bar_w - seg_w)
    d.rounded_rectangle([int(hx0), y0, int(hx0 + seg_w), y0 + bar_h], radius=3, fill=(r1, g1, b1, 255))


def encode_webp(frames: list[Image.Image], out_path: Path, fps: int, quality: int) -> int:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    W, H = frames[0].size
    cmd = [
        "ffmpeg", "-y", "-v", "error",
        "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(fps), "-i", "-",
        "-c:v", "libwebp_anim", "-lossless", "0", "-q:v", str(quality), "-compression_level", "4", "-loop", "0",
        str(out_path),
    ]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    assert proc.stdin is not None
    for fr in frames:
        proc.stdin.write(fr.tobytes())
    proc.stdin.close()
    if proc.wait() != 0:
        raise RuntimeError("ffmpeg webp encode failed")
    return out_path.stat().st_size


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--theme", choices=list(THEME_ORDER), default=None)
    ap.add_argument("--max-mb", type=float, default=4.2)
    args = ap.parse_args()

    theme_name = resolve_default_theme(args.theme)
    preset = ACCENT_PRESETS[theme_name]
    ms_doc = json.loads(MEDIA_SOURCES_JSON.read_text(encoding="utf-8")) if MEDIA_SOURCES_JSON.exists() else {}

    all_projs = discover_enabled_video_projects()
    W, H = 860, 286
    spot_w, spot_h = 460, 222
    side_w, side_h = 210, 124
    fps = 9
    hold_f = 15    # ~1.67s spotlight hold per project
    trans_f = 4    # ~0.44s smooth ease-in-out roll
    step_f = hold_f + trans_f
    decode_n = step_f * 3 + trans_f

    decoded: list[tuple[dict, list[Image.Image]]] = []
    print(f"Auto-syncing rolling showcase across {len(all_projs)} enabled video projects (theme={theme_name})...")
    for p in all_projs:
        src = resolve_video_source(p, ms_doc)
        try:
            frames = decode_frames(src, p["start"], p["speed"], p["crop"], spot_w, spot_h, fps, decode_n)
            decoded.append((p, frames))
            print(f"  [OK] {p['num']:02d} {p['short_label']:22s} <- {Path(src).name}")
        except Exception as e:
            print(f"  [SKIP] {p['num']:02d} {p['short_label']}: {e}")

    assert decoded, "No clips could be decoded!"
    n = len(decoded)
    total_frames = n * step_f
    fonts = {
        "title": load_font(FONT_BOLD, 16),
        "pill": load_font(FONT_MONO, 9),
        "side": load_font(FONT_BOLD, 11),
        "stage_mono": load_font(FONT_MONO, 9),
    }

    base_stage = build_base_stage(W, H, fonts["stage_mono"], preset)
    r1, g1, b1 = preset["rgb1"]
    glow_layer = Image.new("RGBA", (spot_w + 36, spot_h + 36), (0, 0, 0, 0))
    ImageDraw.Draw(glow_layer).rounded_rectangle([16, 16, spot_w + 20, spot_h + 20], radius=16, fill=(r1, g1, b1, 70))
    glow_layer = glow_layer.filter(ImageFilter.GaussianBlur(radius=11))

    def slot_geom(pos: float):
        focus = max(0.0, 1.0 - abs(pos))
        fs = ease_in_out(focus)
        w = int(round(lerp(side_w, spot_w, fs)))
        h = int(round(lerp(side_h, spot_h, fs)))
        if abs(pos) <= 1.0:
            cx = W / 2.0 + pos * 312.0
            alpha = 1.0
        else:
            s = 1.0 if pos > 0 else -1.0
            cx = W / 2.0 + s * (312.0 + (abs(pos) - 1.0) * 215.0)
            alpha = max(0.0, 1.0 - (abs(pos) - 1.0) * 1.15)
        cy = lerp(136.0, 130.0, fs)
        return cx, cy, w, h, fs, alpha

    print(f"Compositing {total_frames} frames ({total_frames / fps:.1f}s @ {fps} fps across {n} projects)...")
    out_frames: list[Image.Image] = []
    for g_idx in range(total_frames):
        slide_idx = g_idx // step_f
        local_f = g_idx % step_f
        t_roll = 0.0 if local_f < hold_f else ease_in_out((local_f - hold_f + 1) / trans_f)

        canvas = base_stage.copy()
        offsets = [-1, 0, 1] + ([2] if t_roll > 0.0 else [])
        draw_list = []
        for off in offsets:
            c_idx = (slide_idx + off) % n
            pos = off - t_roll
            cx, cy, cw, ch, focus, alpha = slot_geom(pos)
            if alpha <= 0.02:
                continue
            phase = (g_idx - (c_idx - 1) * step_f) % decode_n
            draw_list.append((focus, c_idx, pos, cx, cy, cw, ch, alpha, phase))
        draw_list.sort(key=lambda x: x[0])

        for focus, c_idx, pos, cx, cy, cw, ch, alpha, phase in draw_list:
            proj, frs = decoded[c_idx]
            card = render_card(frs[phase], proj, c_idx, n, cw, ch, focus, pos, fonts, preset)
            if alpha < 0.99:
                card.putalpha(card.split()[3].point(lambda v: int(v * alpha)))
            x0, y0 = int(round(cx - cw / 2.0)), int(round(cy - ch / 2.0))
            if focus > 0.55:
                ha_amt = (focus - 0.55) / 0.45
                halo = glow_layer.resize((cw + 32, ch + 32), Image.Resampling.BILINEAR)
                halo.putalpha(halo.split()[3].point(lambda v: int(v * ha_amt * 0.88)))
                canvas.alpha_composite(halo, (x0 - 16, y0 - 16))
            if x0 < 0 or y0 < 0 or x0 + cw > W or y0 + ch > H:
                tmp = Image.new("RGBA", (W, H), (0, 0, 0, 0))
                tmp.paste(card, (x0, y0), card)
                canvas = Image.alpha_composite(canvas, tmp)
            else:
                canvas.alpha_composite(card, (x0, y0))

        draw_progress_bar(canvas, n, slide_idx, t_roll, preset)
        out_frames.append(canvas.convert("RGB"))

    # Clean up legacy individual .webp clips so only the auto-synced rolling reel lives in assets/clips/
    CLIPS_DIR.mkdir(parents=True, exist_ok=True)
    for old in CLIPS_DIR.glob("*.webp"):
        if old.name != OUT_WEBP.name:
            old.unlink()

    max_bytes = int(args.max_mb * 1024 * 1024)
    q = 66
    while q >= 36:
        sz = encode_webp(out_frames, OUT_WEBP, fps=fps, quality=q)
        mb = sz / (1024 * 1024)
        print(f"Encoded {OUT_WEBP} at q={q}: {mb:.2f} MB ({n} rolling projects)")
        if sz <= max_bytes or q <= 40:
            break
        q -= 6


if __name__ == "__main__":
    main()
