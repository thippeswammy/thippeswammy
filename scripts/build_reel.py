#!/usr/bin/env python3
"""Composite a 3-slot rolling coverflow video reel (animated WebP) for GitHub README.

Each project in scripts/reel_config.json plays live motion inside the large spotlight
center card while previous and next projects preview on the left and right slots, then
smoothly rolls left with cubic ease-in-out slide + scale transitions.

Adding or reordering projects only requires editing scripts/reel_config.json and
re-running this script.
"""
from __future__ import annotations

import argparse
import json
import math
import subprocess
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageFont

from portfolio_theme import ACCENT_PRESETS, THEME_ORDER, resolve_default_theme

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_CONFIG = ROOT / "scripts" / "reel_config.json"
DEFAULT_OUT = ROOT / "assets" / "clips" / "spotlight_reel.webp"

FONT_BOLD_CANDIDATES = [
    "/usr/share/fonts/truetype/noto/NotoSans-Bold.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
]
FONT_REG_CANDIDATES = [
    "/usr/share/fonts/truetype/noto/NotoSans-Regular.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
]
FONT_MONO_CANDIDATES = [
    "/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf",
    "/usr/share/fonts/truetype/noto/NotoSans-Bold.ttf",
]


def load_font(candidates: list[str], size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    for path in candidates:
        if Path(path).exists():
            return ImageFont.truetype(path, size)
    return ImageFont.load_default()


def ease_in_out(t: float) -> float:
    t = max(0.0, min(1.0, t))
    return t * t * (3.0 - 2.0 * t)


def lerp(a: float, b: float, t: float) -> float:
    return a + (b - a) * t


def extract_clip_frames(
    source: str,
    start: float,
    speed: float,
    crop: str,
    width: int,
    height: int,
    fps: int,
    n_frames: int,
) -> list[Image.Image]:
    """Decode n_frames RGB images from source video at requested size via ffmpeg."""
    filters = []
    if crop:
        filters.append(f"crop={crop}")
    if speed and abs(speed - 1.0) > 1e-3:
        filters.append(f"setpts=PTS/{speed:.3f}")
    filters.append(f"fps={fps}")
    # Cover-crop to exact target aspect ratio for crisp full-bleed framing
    filters.append(
        f"scale={width}:{height}:force_original_aspect_ratio=increase:flags=lanczos,"
        f"crop={width}:{height}"
    )
    vf = ",".join(filters)
    dur_needed = (n_frames / fps) * max(speed, 1.0) + 1.5

    cmd = [
        "ffmpeg",
        "-v", "error",
        "-ss", f"{start:.2f}",
        "-i", source,
        "-t", f"{dur_needed:.2f}",
        "-vf", vf,
        "-frames:v", str(n_frames),
        "-f", "rawvideo",
        "-pix_fmt", "rgb24",
        "-",
    ]
    raw = subprocess.check_output(cmd)
    frame_bytes = width * height * 3
    count = len(raw) // frame_bytes
    if count == 0:
        raise RuntimeError(f"Decoded 0 frames from {source}")
    frames = [
        Image.frombytes("RGB", (width, height), raw[i * frame_bytes : (i + 1) * frame_bytes])
        for i in range(count)
    ]
    # Pad cleanly if source clip ended slightly early
    while len(frames) < n_frames:
        frames.append(frames[-1].copy())
    return frames


def rounded_mask(w: int, h: int, radius: int) -> Image.Image:
    mask = Image.new("L", (w, h), 0)
    d = ImageDraw.Draw(mask)
    d.rounded_rectangle([0, 0, w - 1, h - 1], radius=radius, fill=255)
    return mask


def build_base_stage(W: int, H: int, font_mono, preset: dict) -> Image.Image:
    """Create the dark cinema canvas matching thippeswammy.github.io tokens & active theme."""
    r1, g1, b1 = preset["rgb1"]
    r2, g2, b2 = preset["rgb2"]
    arr = np.zeros((H, W, 3), dtype=np.float32)
    ys = np.linspace(0.0, 1.0, H)[:, None]
    xs = np.linspace(0.0, 1.0, W)[None, :]

    # Exact tokens.css dark surfaces (#06060f -> #0b0e1e)
    arr[:, :, 0] = 6 + 5 * (1.0 - np.abs(xs - 0.5) * 1.4) + 3 * ys
    arr[:, :, 1] = 6 + 7 * (1.0 - np.abs(xs - 0.5) * 1.4) + 4 * ys
    arr[:, :, 2] = 15 + 13 * (1.0 - np.abs(xs - 0.5) * 1.4) + 6 * ys

    # Active theme ambient glow behind center spotlight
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
            d.point((gx, gy), fill=(148, 163, 184, 26))

    # Signature full-width 3px portfolio gradient accent bar (var(--grad))
    for x in range(20, W - 20):
        u = (x - 20) / max(1, (W - 40))
        r = int(lerp(r1, r2, u))
        g = int(lerp(g1, g2, u))
        b = int(lerp(b1, b2, u))
        d.line([(x, 1), (x, 3)], fill=(r, g, b, 235))

    # Outer 22px rounded border frame (matching --r: 22px)
    d.rounded_rectangle([1, 1, W - 2, H - 2], radius=22, outline=(255, 255, 255, 24), width=1)

    # Bottom subtle stage captions
    d.text((24, H - 26), "● LIVE MOTION REEL", font=font_mono, fill=(r1, g1, b1, 225))
    right_lbl = "CLICK PROJECT DOCK BELOW -> FULL HD DEMO & DETAILS"
    bbox = d.textbbox((0, 0), right_lbl, font=font_mono)
    rw = bbox[2] - bbox[0]
    d.text((W - 24 - rw, H - 26), right_lbl, font=font_mono, fill=(148, 163, 184, 190))

    return Image.alpha_composite(img, overlay)


def render_card(
    frame: Image.Image,
    clip: dict,
    clip_idx: int,
    total_clips: int,
    target_w: int,
    target_h: int,
    focus: float,
    side_pos: float,
    fonts: dict,
    preset: dict,
) -> Image.Image:
    """Render one rounded project card scaled to (target_w, target_h) with focus in [0, 1]."""
    r1, g1, b1 = preset["rgb1"]
    r2, g2, b2 = preset["rgb2"]
    pr, pg, pb = preset["pill_hi_rgb"]
    cr, cg, cb_c = preset["cta_hi_rgb"]
    im = frame.resize((target_w, target_h), Image.Resampling.LANCZOS)

    # Dim non-focused side cards cleanly so the spotlight pops
    bright = lerp(0.54, 1.0, focus)
    if bright < 0.99:
        im = ImageEnhance.Brightness(im).enhance(bright)

    im = im.convert("RGBA")

    # Bottom gradient scrim for crisp readable overlay text
    scrim_h = max(46, int(target_h * 0.42))
    scrim = np.zeros((target_h, target_w, 4), dtype=np.uint8)
    grad = np.linspace(0.0, 1.0, scrim_h) ** 1.45
    max_alpha = int(lerp(165, 220, focus))
    scrim[target_h - scrim_h :, :, 0] = 6
    scrim[target_h - scrim_h :, :, 1] = 8
    scrim[target_h - scrim_h :, :, 2] = 18
    scrim[target_h - scrim_h :, :, 3] = (grad * max_alpha).astype(np.uint8)[:, None]
    im = Image.alpha_composite(im, Image.fromarray(scrim, mode="RGBA"))

    # Overlay typography
    txt_layer = Image.new("RGBA", (target_w, target_h), (0, 0, 0, 0))
    d = ImageDraw.Draw(txt_layer)

    if focus > 0.35:
        # Top-left index + category pill on active/entering card
        a_pill = int(255 * min(1.0, (focus - 0.35) / 0.65))
        cat_text = f"{clip_idx + 1:02d}/{total_clips:02d}  ·  {clip['category']}"
        tb = d.textbbox((0, 0), cat_text, font=fonts["pill"])
        pw, ph = tb[2] - tb[0] + 18, tb[3] - tb[1] + 10
        d.rounded_rectangle(
            [12, 12, 12 + pw, 12 + ph],
            radius=ph // 2,
            fill=(6, 6, 15, int(210 * a_pill / 255)),
            outline=(r1, g1, b1, int(195 * a_pill / 255)),
            width=1,
        )
        d.text((21, 16), cat_text, font=fonts["pill"], fill=(pr, pg, pb, a_pill))

        # Bottom-left Title + Subtitle
        title_y = target_h - 46
        d.text((14, title_y), clip["title"], font=fonts["title"], fill=(248, 250, 252, a_pill))
        d.text((14, title_y + 23), clip["subtitle"], font=fonts["sub"], fill=(203, 213, 225, int(225 * a_pill / 255)))

        # Bottom-right subtle badge
        cta = "OPEN HD >"
        cb = d.textbbox((0, 0), cta, font=fonts["pill"])
        cw, ch = cb[2] - cb[0] + 16, cb[3] - cb[1] + 9
        cx1 = target_w - 12 - cw
        cy1 = target_h - 14 - ch
        d.rounded_rectangle(
            [cx1, cy1, cx1 + cw, cy1 + ch],
            radius=ch // 2,
            fill=(r1, g1, b1, int(44 * a_pill / 255)),
            outline=(r2, g2, b2, int(205 * a_pill / 255)),
            width=1,
        )
        d.text((cx1 + 8, cy1 + 4), cta, font=fonts["pill"], fill=(cr, cg, cb_c, a_pill))
    else:
        # Compact title on smaller side cards — align away from the center card so never clipped!
        lbl = clip["dock_label"]
        if side_pos > 0:
            sb = d.textbbox((0, 0), lbl, font=fonts["side"])
            sw = sb[2] - sb[0]
            d.text((target_w - 12 - sw, target_h - 24), lbl, font=fonts["side"], fill=(226, 232, 240, 215))
        else:
            d.text((12, target_h - 24), lbl, font=fonts["side"], fill=(226, 232, 240, 215))

    im = Image.alpha_composite(im, txt_layer)

    # Apply rounded mask
    rad = int(lerp(10, 14, focus))
    mask = rounded_mask(target_w, target_h, rad)
    card = Image.new("RGBA", (target_w, target_h), (0, 0, 0, 0))
    card.paste(im, (0, 0), mask)

    # Border outline (Active theme primary when spotlighted, subtle slate on sides)
    bd = ImageDraw.Draw(card)
    if focus > 0.25:
        r = int(lerp(148, r1, focus))
        g = int(lerp(163, g1, focus))
        b = int(lerp(184, b1, focus))
        a = int(lerp(75, 245, focus))
        bd.rounded_rectangle([0, 0, target_w - 1, target_h - 1], radius=rad, outline=(r, g, b, a), width=2)
    else:
        bd.rounded_rectangle([0, 0, target_w - 1, target_h - 1], radius=rad, outline=(148, 163, 184, 65), width=1)

    return card


def draw_progress_dots(canvas: Image.Image, n: int, active_idx: int, trans_t: float, preset: dict) -> None:
    """Draw smooth animated capsule dots along the bottom center."""
    r1, g1, b1 = preset["rgb1"]
    W, H = canvas.size
    d = ImageDraw.Draw(canvas)
    y = H - 22
    dot_h = 6
    gap = 9
    widths = []
    next_idx = (active_idx + 1) % n
    for i in range(n):
        if i == active_idx:
            w = lerp(24.0, 8.0, trans_t)
        elif i == next_idx:
            w = lerp(8.0, 24.0, trans_t)
        else:
            w = 8.0
        widths.append(w)
    total_w = sum(widths) + gap * (n - 1)
    cx = (W - total_w) / 2.0
    for i, w in enumerate(widths):
        active_amt = (1.0 - trans_t) if i == active_idx else (trans_t if i == next_idx else 0.0)
        r = int(lerp(100, r1, active_amt))
        g = int(lerp(116, g1, active_amt))
        b = int(lerp(139, b1, active_amt))
        a = int(lerp(135, 255, active_amt))
        x0 = int(round(cx))
        x1 = int(round(cx + w))
        d.rounded_rectangle([x0, y, max(x0 + 6, x1), y + dot_h], radius=3, fill=(r, g, b, a))
        cx += w + gap


def encode_webp(frames_rgb: list[Image.Image], out_path: Path, fps: int, quality: int) -> int:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    W, H = frames_rgb[0].size
    cmd = [
        "ffmpeg",
        "-y",
        "-v", "error",
        "-f", "rawvideo",
        "-pix_fmt", "rgb24",
        "-s", f"{W}x{H}",
        "-r", str(fps),
        "-i", "-",
        "-c:v", "libwebp_anim",
        "-lossless", "0",
        "-q:v", str(quality),
        "-compression_level", "4",
        "-loop", "0",
        str(out_path),
    ]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    assert proc.stdin is not None
    for fr in frames_rgb:
        proc.stdin.write(fr.tobytes())
    proc.stdin.close()
    ret = proc.wait()
    if ret != 0:
        raise RuntimeError(f"ffmpeg webp encode failed with exit code {ret}")
    return out_path.stat().st_size


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--config", default=str(DEFAULT_CONFIG))
    ap.add_argument("--out", default=str(DEFAULT_OUT))
    ap.add_argument("--theme", choices=list(THEME_ORDER), default=None, help="override portfolio.json defaultTheme")
    ap.add_argument("--preview-dir", default="", help="optional folder to dump sample PNG keyframes")
    args = ap.parse_args()

    theme_name = resolve_default_theme(args.theme)
    preset = ACCENT_PRESETS[theme_name]
    print(f"Using portfolio theme preset: {theme_name}")

    cfg = json.loads(Path(args.config).read_text(encoding="utf-8"))
    cc = cfg["canvas"]
    W, H = int(cc["width"]), int(cc["height"])
    fps = int(cc["fps"])
    hold_f = max(1, int(round(cc["hold_seconds"] * fps)))
    trans_f = max(1, int(round(cc["transition_seconds"] * fps)))
    step_f = hold_f + trans_f
    clips = cfg["clips"]
    n = len(clips)
    total_frames = n * step_f

    # Decode each clip at full spotlight resolution (496x240) for crisp scaling
    spot_w, spot_h = 496, 240
    side_w, side_h = 228, 134
    # A clip stays visible across 3 slots (right -> center -> left) = ~3*step_f frames
    decode_n = min(total_frames, step_f * 3 + trans_f)
    print(f"Decoding {n} clips ({decode_n} frames @ {fps} fps each)...")
    clip_frames: list[list[Image.Image]] = []
    for c in clips:
        print(f"  -> {c['title']} ({c['source']})")
        clip_frames.append(
            extract_clip_frames(
                source=c["source"],
                start=float(c.get("start", 0.0)),
                speed=float(c.get("speed", 1.0)),
                crop=c.get("crop", ""),
                width=spot_w,
                height=spot_h,
                fps=fps,
                n_frames=decode_n,
            )
        )

    fonts = {
        "title": load_font(FONT_BOLD_CANDIDATES, 18),
        "sub": load_font(FONT_REG_CANDIDATES, 12),
        "pill": load_font(FONT_MONO_CANDIDATES, 10),
        "side": load_font(FONT_BOLD_CANDIDATES, 12),
        "stage_mono": load_font(FONT_MONO_CANDIDATES, 10),
    }

    base_stage = build_base_stage(W, H, fonts["stage_mono"], preset)

    # Slot coordinates: slot_pos in [-2, 2]
    # -1 = left preview, 0 = spotlight center, +1 = right preview
    def slot_geometry(pos: float) -> tuple[float, float, int, int, float, float]:
        """Return (cx, cy, w, h, focus, alpha) for continuous slot position pos."""
        # Clamp and compute focus (1 at center, 0 at |pos| >= 1)
        focus = max(0.0, 1.0 - abs(pos))
        # Smooth ease on scale
        f_scale = ease_in_out(focus)
        w = int(round(lerp(side_w, spot_w, f_scale)))
        h = int(round(lerp(side_h, spot_h, f_scale)))

        # Horizontal centers: left=126, center=460, right=794, offscreen=-100 / 1020
        if abs(pos) <= 1.0:
            cx = W / 2.0 + pos * 334.0
        else:
            sign = 1.0 if pos > 0 else -1.0
            cx = W / 2.0 + sign * (334.0 + (abs(pos) - 1.0) * 230.0)

        cy = lerp(148.0, 142.0, f_scale)
        # Opacity fades smoothly beyond |pos| > 1.0
        if abs(pos) <= 1.0:
            alpha = 1.0
        else:
            alpha = max(0.0, 1.0 - (abs(pos) - 1.0) * 1.15)
        return cx, cy, w, h, f_scale, alpha

    # Pre-create active theme spotlight drop glow
    r1, g1, b1 = preset["rgb1"]
    glow_layer = Image.new("RGBA", (spot_w + 40, spot_h + 40), (0, 0, 0, 0))
    gd = ImageDraw.Draw(glow_layer)
    gd.rounded_rectangle([18, 18, spot_w + 22, spot_h + 22], radius=16, fill=(r1, g1, b1, 75))
    glow_layer = glow_layer.filter(ImageFilter.GaussianBlur(radius=12))

    # Build all composited frames
    print(f"Compositing {total_frames} frames ({total_frames / fps:.1f}s @ {fps} fps)...")
    out_frames: list[Image.Image] = []
    # Track per-clip playback cursor so each clip plays continuously across its visible lifespan
    for g_idx in range(total_frames):
        slide_idx = g_idx // step_f
        local_f = g_idx % step_f
        if local_f < hold_f:
            t_roll = 0.0
        else:
            t_roll = ease_in_out((local_f - hold_f + 1) / trans_f)

        frame_canvas = base_stage.copy()

        # Visible relative offsets: -1 (left), 0 (center), +1 (right), +2 (entering from right)
        offsets = [-1, 0, 1] + ([2] if t_roll > 0.0 else [])
        # Draw back-to-front by lowest focus first so the spotlight card stays on top
        draw_list = []
        for off in offsets:
            c_idx = (slide_idx + off) % n
            pos = off - t_roll
            cx, cy, cw, ch, focus, alpha = slot_geometry(pos)
            if alpha <= 0.02:
                continue
            # Continuous frame index for clip c_idx
            # Offset so when clip enters right slot it starts near frame 0
            clip_phase = (g_idx - (c_idx - 1) * step_f) % decode_n
            draw_list.append((focus, c_idx, pos, cx, cy, cw, ch, alpha, clip_phase))

        draw_list.sort(key=lambda item: item[0])

        for focus, c_idx, pos, cx, cy, cw, ch, alpha, clip_phase in draw_list:
            src_fr = clip_frames[c_idx][clip_phase]
            card = render_card(src_fr, clips[c_idx], c_idx, n, cw, ch, focus, pos, fonts, preset)
            if alpha < 0.99:
                a_ch = card.split()[3].point(lambda v: int(v * alpha))
                card.putalpha(a_ch)

            x0 = int(round(cx - cw / 2.0))
            y0 = int(round(cy - ch / 2.0))

            # Subtle amber spotlight halo behind center card
            if focus > 0.55:
                halo_a = (focus - 0.55) / 0.45
                halo = glow_layer.resize((cw + 36, ch + 36), Image.Resampling.BILINEAR)
                ha = halo.split()[3].point(lambda v: int(v * halo_a * 0.9))
                halo.putalpha(ha)
                frame_canvas.alpha_composite(halo, (x0 - 18, y0 - 18))

            # Composite card cleanly even if partially off-screen
            if x0 < 0 or y0 < 0 or x0 + cw > W or y0 + ch > H:
                tmp = Image.new("RGBA", (W, H), (0, 0, 0, 0))
                tmp.paste(card, (x0, y0), card)
                frame_canvas = Image.alpha_composite(frame_canvas, tmp)
            else:
                frame_canvas.alpha_composite(card, (x0, y0))

        draw_progress_dots(frame_canvas, n, slide_idx, t_roll, preset)

        # Round the outer stage corners cleanly onto transparent? GitHub renders well with dark/opaque rounded frame
        out_frames.append(frame_canvas.convert("RGB"))

    if args.preview_dir:
        pdir = Path(args.preview_dir)
        pdir.mkdir(parents=True, exist_ok=True)
        # Save sample frames: clip 0 hold, clip 0->1 mid-transition, clip 2 hold, clip 4 hold
        sample_indices = [
            min(hold_f // 2, total_frames - 1),
            min(hold_f + trans_f // 2, total_frames - 1),
            min(2 * step_f + hold_f // 2, total_frames - 1),
            min(4 * step_f + hold_f // 2, total_frames - 1),
        ]
        for idx in sample_indices:
            out_frames[idx].save(pdir / f"reel_frame_{idx:03d}.png")
        print(f"Saved preview keyframes to {pdir}")

    # Encode WebP with automatic size budget guard
    out_path = Path(args.out)
    max_bytes = int(float(cc.get("max_file_mb", 4.2)) * 1024 * 1024)
    q = int(cc.get("initial_quality", 70))
    while q >= 42:
        size = encode_webp(out_frames, out_path, fps=fps, quality=q)
        mb = size / (1024 * 1024)
        print(f"Encoded {out_path} at q={q}: {mb:.2f} MB")
        if size <= max_bytes or q <= 45:
            break
        q -= 6

    print("Done!")


if __name__ == "__main__":
    main()
