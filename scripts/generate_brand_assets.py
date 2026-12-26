#!/usr/bin/env python3
"""Generate clean plain-gradient LinkedIn placeholder banner (1584x396) and MP4 showreel.

Custom OG PNGs are intentionally skipped until user provides custom artwork.
"""
from __future__ import annotations

import argparse
import subprocess
import tempfile
from pathlib import Path

from PIL import Image, ImageSequence

ROOT = Path(__file__).resolve().parent.parent
BRAND_DIR = ROOT / "assets" / "brand"
ROLLING_WEBP = ROOT / "assets" / "clips" / "rolling_showcase.webp"


def generate_plain_smooth_banner(out_path: Path, width: int = 1584, height: int = 396) -> None:
    """Smooth, minimal cool obsidian-to-slate gradient with zero text or clutter."""
    out_path.parent.mkdir(parents=True, exist_ok=True)
    im = Image.new("RGB", (width, height))
    px = im.load()
    # Smooth diagonal cool dark gradient: #080d18 -> #101b2e -> #13253d
    for y in range(height):
        ty = y / max(1, height - 1)
        for x in range(width):
            tx = x / max(1, width - 1)
            t = 0.72 * tx + 0.28 * ty
            r = int(8 + (19 - 8) * t)
            g = int(13 + (37 - 13) * t)
            b = int(24 + (61 - 24) * t)
            px[x, y] = (r, g, b)
    im.save(out_path, optimize=True)


def convert_webp_to_mp4(webp_path: Path, mp4_path: Path) -> bool:
    if not webp_path.exists():
        return False
    mp4_path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        im = Image.open(webp_path)
        durations = []
        count = 0
        for idx, frame in enumerate(ImageSequence.Iterator(im)):
            dur = frame.info.get("duration", 100)
            durations.append(dur if dur > 0 else 100)
            rgb = frame.convert("RGB")
            w, h = rgb.size
            ew, eh = w - (w % 2), h - (h % 2)
            if (ew, eh) != (w, h):
                rgb = rgb.crop((0, 0, ew, eh))
            rgb.save(tmp / f"frame_{idx:05d}.png")
            count += 1
        if count == 0:
            return False
        avg_ms = sum(durations) / len(durations)
        fps = max(1.0, min(30.0, round(1000.0 / avg_ms, 2)))
        cmd = [
            "ffmpeg", "-y",
            "-framerate", str(fps),
            "-i", str(tmp / "frame_%05d.png"),
            "-c:v", "libx264",
            "-pix_fmt", "yuv420p",
            "-crf", "20",
            "-movflags", "+faststart",
            str(mp4_path),
        ]
        subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return True


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--skip-mp4", action="store_true")
    args = ap.parse_args()

    generate_plain_smooth_banner(BRAND_DIR / "linkedin-banner.png")
    mp4_ok = False
    if not args.skip_mp4:
        mp4_ok = convert_webp_to_mp4(ROLLING_WEBP, BRAND_DIR / "showreel-linkedin.mp4")
    print(f"Generated smooth plain LinkedIn banner in {BRAND_DIR} (mp4={mp4_ok})")


if __name__ == "__main__":
    main()
