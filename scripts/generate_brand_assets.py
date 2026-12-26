#!/usr/bin/env python3
"""Generate unified visual brand assets synced with portfolio.json & portfolio_theme.py.

Produces:
  1. thippeswammy.github.io/assets/og/og-portfolio.png  (1200x630)
  2. thippeswammy.github.io/assets/og/og-showreel.png   (1200x630)
  3. thippeswammy.github.io/assets/og/og-explorer.png   (1200x630)
  4. thippeswammy/assets/brand/linkedin-banner.png      (1584x396, bottom-left safe zone for headshot)
  5. thippeswammy/assets/brand/showreel-linkedin.mp4    (H.264 MP4 converted from rolling_showcase.webp)
"""
from __future__ import annotations

import argparse
import html
import json
import subprocess
import tempfile
from pathlib import Path

from PIL import Image, ImageSequence

from portfolio_theme import get_svg_palette, resolve_default_theme

ROOT = Path(__file__).resolve().parent.parent
PORTFOLIO_ROOT = ROOT.parent / "thippeswammy.github.io"
PORTFOLIO_JSON = PORTFOLIO_ROOT / "data" / "portfolio.json"
OG_DIR = PORTFOLIO_ROOT / "assets" / "og"
BRAND_DIR = ROOT / "assets" / "brand"
ROLLING_WEBP = ROOT / "assets" / "clips" / "rolling_showcase.webp"


def esc(s: str) -> str:
    return html.escape(str(s), quote=True)


def render_html_to_png(html_content: str, out_path: Path, width: int, height: int) -> None:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", suffix=".html", delete=False, encoding="utf-8") as f:
        f.write(html_content)
        tmp_html = Path(f.name)
    try:
        cmd = [
            "google-chrome",
            "--headless=new",
            "--disable-gpu",
            "--no-sandbox",
            "--hide-scrollbars",
            f"--window-size={width},{height}",
            "--force-device-scale-factor=1",
            f"--screenshot={out_path}",
            f"file://{tmp_html}",
        ]
        subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        # Ensure exact dimensions (trim any chrome viewport padding if present)
        with Image.open(out_path) as im:
            if im.size != (width, height):
                im = im.crop((0, 0, min(width, im.width), min(height, im.height)))
                if im.size != (width, height):
                    im = im.resize((width, height), Image.Resampling.LANCZOS)
                im.save(out_path, optimize=True)
    finally:
        tmp_html.unlink(missing_ok=True)


def base_css(t: dict[str, str], width: int, height: int) -> str:
    return f"""
    * {{ box-sizing: border-box; margin: 0; padding: 0; }}
    html, body {{
      width: {width}px; height: {height}px; overflow: hidden;
      background: linear-gradient(135deg, {t['bg']} 0%, {t['bg2']} 55%, {t['card']} 100%);
      color: {t['text']};
      font-family: 'Inter', -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif;
      position: relative;
    }}
    .dots {{
      position: absolute; inset: 0;
      background-image: radial-gradient({t['dot']} 1.2px, transparent 1.2px);
      background-size: 26px 26px; opacity: 0.34;
    }}
    .glow-a {{
      position: absolute; right: -120px; top: -110px; width: 640px; height: 640px; border-radius: 50%;
      background: radial-gradient(circle, {t['accent']}33 0%, {t['accent2']}12 45%, transparent 72%);
    }}
    .glow-b {{
      position: absolute; left: -90px; bottom: -160px; width: 520px; height: 520px; border-radius: 50%;
      background: radial-gradient(circle, {t['accent2']}22 0%, transparent 70%);
    }}
    .top-bar {{
      position: absolute; top: 0; left: 0; right: 0; height: 5px;
      background: linear-gradient(90deg, {t['accent']}, {t['accent2']}, {t['accent3']});
    }}
    .frame {{
      position: relative; z-index: 2; width: 100%; height: 100%;
    }}
    .mono {{ font-family: 'JetBrains Mono', ui-monospace, SFMono-Regular, Menlo, monospace; }}
    .head-font {{ font-family: 'Outfit', 'Inter', -apple-system, BlinkMacSystemFont, sans-serif; }}
    .kicker {{
      display: inline-flex; align-items: center; gap: 10px;
      font-size: 15px; font-weight: 600; letter-spacing: 0.14em; text-transform: uppercase;
      color: {t['tag_text']};
    }}
    .dot-pulse {{
      width: 9px; height: 9px; border-radius: 50%; background: {t['accent']};
      box-shadow: 0 0 14px {t['accent']};
    }}
    .pill {{
      display: inline-flex; align-items: center; gap: 8px;
      padding: 8px 15px; border-radius: 999px;
      background: {t['pill_bg']}; border: 1px solid {t['border_hi']};
      color: {t['pill_text']}; font-size: 14px; font-weight: 500;
    }}
    .pill strong {{ color: {t['tag_text']}; font-weight: 700; }}
    """


def build_og_html(
    t: dict[str, str],
    *,
    kicker: str,
    title: str,
    subtitle: str,
    url_label: str,
    chips: list[str],
    stats: list[tuple[str, str]],
) -> str:
    chips_html = "".join(f'<span class="pill mono">{esc(c)}</span>' for c in chips)
    stats_html = "".join(
        f'<div class="stat"><div class="sv head-font">{esc(v)}</div><div class="sl">{esc(l)}</div></div>'
        for v, l in stats
    )
    return f"""<!DOCTYPE html>
<html><head><meta charset="utf-8"><style>
{base_css(t, 1200, 630)}
.wrap {{
  padding: 58px 66px 52px; height: 100%; display: flex; flex-direction: column; justify-content: space-between;
}}
.main {{ display: grid; grid-template-columns: 1.38fr 0.78fr; gap: 38px; align-items: center; }}
h1 {{
  font-size: 56px; font-weight: 800; line-height: 1.08; letter-spacing: -0.025em; margin-top: 16px;
  color: {t['text']};
}}
h1 span {{
  background: linear-gradient(90deg, {t['accent']}, {t['accent2']});
  -webkit-background-clip: text; -webkit-text-fill-color: transparent;
}}
.sub {{
  margin-top: 18px; font-size: 21px; line-height: 1.5; color: {t['text2']}; max-width: 690px;
}}
.chips {{ display: flex; flex-wrap: wrap; gap: 10px; margin-top: 24px; }}
.panel {{
  background: rgba(11, 14, 30, 0.86); border: 1px solid {t['border_hi']}; border-radius: 22px;
  padding: 26px; display: flex; flex-direction: column; gap: 14px;
  box-shadow: 0 24px 60px rgba(0, 0, 0, 0.45);
}}
.stat {{
  padding: 14px 16px; border-radius: 14px;
  background: rgba(255, 255, 255, 0.03); border: 1px solid {t['border_hex']};
}}
.sv {{ font-size: 24px; font-weight: 800; color: {t['tag_text']}; }}
.sl {{ font-size: 14px; color: {t['muted']}; margin-top: 3px; }}
.foot {{
  display: flex; justify-content: space-between; align-items: center;
  padding-top: 20px; border-top: 1px solid {t['border_hex']};
}}
.brand {{ font-size: 19px; font-weight: 700; color: {t['text']}; }}
.brand em {{ font-style: normal; color: {t['muted']}; font-weight: 500; margin-left: 10px; font-size: 16px; }}
.url-pill {{
  padding: 9px 18px; border-radius: 999px; font-size: 15px; font-weight: 600;
  background: linear-gradient(90deg, {t['accent']}22, {t['accent2']}22);
  border: 1px solid {t['accent']}88; color: {t['tag_text']};
}}
</style></head>
<body>
  <div class="dots"></div><div class="glow-a"></div><div class="glow-b"></div><div class="top-bar"></div>
  <div class="frame wrap">
    <div class="main">
      <div>
        <div class="kicker mono"><span class="dot-pulse"></span>{esc(kicker)}</div>
        <h1 class="head-font">{title}</h1>
        <p class="sub">{esc(subtitle)}</p>
        <div class="chips">{chips_html}</div>
      </div>
      <div class="panel">{stats_html}</div>
    </div>
    <div class="foot">
      <div class="brand head-font">Thippeswamy K.S.<em>Virya Autonomous Technologies · IEEE DISCOVER 2026</em></div>
      <div class="url-pill mono">{esc(url_label)}</div>
    </div>
  </div>
</body></html>"""


def build_linkedin_banner_html(t: dict[str, str], prof: dict[str, object]) -> str:
    """1584x396 LinkedIn cover banner with bottom-left clear safe zone (x < 430) for headshot."""
    chips = ["C++17 & Python", "PyTorch · TensorRT", "ROS 2 · SLAM", "Visual Odometry", "Sensor Fusion"]
    chips_html = "".join(f'<span class="pill mono">{esc(c)}</span>' for c in chips)
    return f"""<!DOCTYPE html>
<html><head><meta charset="utf-8"><style>
{base_css(t, 1584, 396)}
.traj-svg {{ position: absolute; inset: 0; width: 100%; height: 100%; z-index: 1; opacity: 0.72; }}
.wrap {{
  position: relative; z-index: 2; height: 100%;
  padding: 44px 68px 40px 440px;
  display: flex; flex-direction: column; justify-content: space-between;
}}
.row-top {{ display: flex; justify-content: space-between; align-items: center; }}
h1 {{
  font-size: 46px; font-weight: 800; line-height: 1.1; letter-spacing: -0.02em; margin-top: 10px;
}}
h1 span {{
  background: linear-gradient(90deg, {t['accent']}, {t['accent2']});
  -webkit-background-clip: text; -webkit-text-fill-color: transparent;
}}
.sub {{ font-size: 20px; color: {t['text2']}; margin-top: 10px; max-width: 960px; line-height: 1.4; }}
.chips {{ display: flex; flex-wrap: wrap; gap: 10px; margin-top: 18px; }}
.pill {{ padding: 7px 14px; font-size: 14px; }}
.links-row {{
  display: flex; gap: 22px; align-items: center;
  padding-top: 14px; border-top: 1px solid {t['border_hex']};
  font-size: 15px; color: {t['muted']};
}}
.links-row b {{ color: {t['tag_text']}; font-weight: 600; }}
.badge-ieee {{
  padding: 7px 15px; border-radius: 999px; font-size: 13.5px; font-weight: 600;
  background: {t['accent']}1f; border: 1px solid {t['accent']}77; color: {t['tag_text']};
}}
</style></head>
<body>
  <div class="dots"></div><div class="glow-a"></div><div class="glow-b"></div><div class="top-bar"></div>
  <svg class="traj-svg" viewBox="0 0 1584 396" xmlns="http://www.w3.org/2000/svg">
    <defs>
      <linearGradient id="tr" x1="0" y1="0" x2="1" y2="0">
        <stop offset="0%" stop-color="{t['accent']}" stop-opacity="0.0"/>
        <stop offset="35%" stop-color="{t['accent']}" stop-opacity="0.55"/>
        <stop offset="100%" stop-color="{t['accent2']}" stop-opacity="0.85"/>
      </linearGradient>
    </defs>
    <path d="M 40 310 C 170 250, 220 95, 390 120 C 520 140, 620 42, 790 64" fill="none" stroke="url(#tr)" stroke-width="2.2" stroke-dasharray="9 7"/>
    <circle cx="195" cy="185" r="5" fill="{t['accent']}" opacity="0.65"/>
    <circle cx="390" cy="120" r="6" fill="{t['accent2']}" opacity="0.75"/>
    <circle cx="195" cy="185" r="18" fill="none" stroke="{t['accent']}" stroke-opacity="0.25" stroke-width="1.4"/>
    <circle cx="390" cy="120" r="22" fill="none" stroke="{t['accent2']}" stroke-opacity="0.25" stroke-width="1.4"/>
  </svg>
  <div class="frame wrap">
    <div>
      <div class="row-top">
        <div class="kicker mono"><span class="dot-pulse"></span>Spatial Intelligence · Embodied AI · Autonomous Systems</div>
        <div class="badge-ieee mono">IEEE DISCOVER 2026 Author</div>
      </div>
      <h1 class="head-font">Robotics, Computer Vision &amp; <span>Real-Time Perception</span></h1>
      <p class="sub">Turning raw cameras, LiDAR, IMU &amp; GNSS into reliable 3D spatial understanding and autonomous action.</p>
      <div class="chips">{chips_html}</div>
    </div>
    <div class="links-row mono">
      <span>Portfolio: <b>thippeswammy.github.io</b></span>
      <span>·</span>
      <span>GitHub: <b>github.com/thippeswammy</b></span>
      <span>·</span>
      <span>Hugging Face: <b>huggingface.co/Thippeswammy</b></span>
    </div>
  </div>
</body></html>"""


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
            # Ensure even dimensions for yuv420p H.264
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
    ap = argparse.ArgumentParser()
    ap.add_argument("--theme", default=None)
    ap.add_argument("--skip-mp4", action="store_true")
    args = ap.parse_args()

    theme = resolve_default_theme(args.theme)
    t = get_svg_palette(theme, "dark")
    data = json.loads(PORTFOLIO_JSON.read_text(encoding="utf-8"))
    prof = data["profile"]

    og_portfolio = build_og_html(
        t,
        kicker="AI · Computer Vision · Autonomous Robotics",
        title="Thippeswamy K.S.<br><span>Perception &amp; Robotics</span>",
        subtitle="Building real-time computer vision, SLAM, visual odometry, sensor fusion, and ML/robotics tools that work in the physical world.",
        url_label="thippeswammy.github.io",
        chips=["C++17", "PyTorch", "TensorRT FP16", "ROS 2", "SLAM", "SAM2"],
        stats=[
            ("IEEE DISCOVER 2026", "Published vision-based odometry paper & RTK-GNSS dataset"),
            ("PyPI · HF · GitHub", "AutoSegmentor, Indian Road ADAS, SLAM & C++17 pipelines"),
            ("Virya Autonomous", "Junior Robotics Engineer · AMR SLAM & ROS 2"),
        ],
    )
    render_html_to_png(og_portfolio, OG_DIR / "og-portfolio.png", 1200, 630)

    og_showreel = build_og_html(
        t,
        kicker="Interactive Engineering Showreel",
        title="Work in Motion:<br><span>Live Vision &amp; SLAM Demos</span>",
        subtitle="Switch projects, replay demos, and inspect real-world Indian road perception, SAM2 auto-labeling, Jetson SLAM, and ROS 2 robotics.",
        url_label="thippeswammy.github.io/showreel.html",
        chips=["AutoSegmentor", "Indian Road ADAS", "DROID-SLAM", "ORB-SLAM3", "RTAB-Map", "LaneMappingTool"],
        stats=[
            ("17+ Video Demos", "Interactive 3-slot coverflow showreel"),
            ("45K+ → 389K+", "Indian road dataset & live Hugging Face demo Space"),
            ("−97% Jerk", "Real autonomous buggy steering-wiggle reduction"),
        ],
    )
    render_html_to_png(og_showreel, OG_DIR / "og-showreel.png", 1200, 630)

    og_explorer = build_og_html(
        t,
        kicker="Complete Repository Explorer",
        title="Every Open-Source<br><span>Repo &amp; Experiment</span>",
        subtitle="Searchable archive across Computer Vision, Deep Learning, ROS 2, SLAM, Automotive dSPACE HIL/SIL, Embedded Systems, and Software.",
        url_label="thippeswammy.github.io/explorer.html",
        chips=["Computer Vision", "SLAM & VO", "ROS 2", "dSPACE HIL/SIL", "Android", "Java Arcade"],
        stats=[
            ("70+ Public Repos", "Synced live with GitHub metadata & demos"),
            ("8 Verified Certs", "Anthropic, DeepLearning.AI, U of Toronto & Duke"),
            ("4 Platforms", "GitHub · Portfolio · Hugging Face · LinkedIn"),
        ],
    )
    render_html_to_png(og_explorer, OG_DIR / "og-explorer.png", 1200, 630)

    banner_html = build_linkedin_banner_html(t, prof)
    render_html_to_png(banner_html, BRAND_DIR / "linkedin-banner.png", 1584, 396)

    mp4_ok = False
    if not args.skip_mp4:
        mp4_ok = convert_webp_to_mp4(ROLLING_WEBP, BRAND_DIR / "showreel-linkedin.mp4")

    print(f"Generated OG cards in {OG_DIR} and brand assets in {BRAND_DIR} (theme={theme}, mp4={mp4_ok})")


if __name__ == "__main__":
    main()
