#!/usr/bin/env python3
"""Generate dark/light custom SVGs and README.md for github.com/thippeswammy.

100% synced with thippeswammy.github.io:
  - Reads ALL visible & demo-enabled projects dynamically from data/portfolio.json + data/github_live.json
  - Mirrors all 4 portfolio themes (amber, rose, emerald, indigo) from appearance.defaultTheme
  - Renders an individually clickable 3-slot Spotlight Stage (Left 27% · Center Hero 44% · Right 27%)
    where EVERY playing clip links directly to its EXACT project (?open=details#<anchor>)
  - Links directly to the interactive Coverflow player (showreel.html) for full Left/Right/Replay/1..N control
  - Includes a numbered 01..N quick-jump dock + expandable <details> visual gallery for all enabled demos

Usage:
    python3 scripts/generate_profile.py                  # uses portfolio.json defaultTheme
    python3 scripts/generate_profile.py --theme rose     # preview any of the 4 portfolio themes
"""
from __future__ import annotations

import argparse
import html
import json
from pathlib import Path
from urllib.parse import quote

from build_clips import CLIPS_DIR, OVERRIDES_JSON, discover_enabled_video_projects, is_project_visible
from portfolio_theme import ACCENT_PRESETS, THEME_ORDER, get_svg_palette, resolve_default_theme

ROOT = Path(__file__).resolve().parent.parent
SVG_DIR = ROOT / "assets" / "svg"
README_PATH = ROOT / "README.md"

PORTFOLIO_ROOT = ROOT.parent / "thippeswammy.github.io"
PORTFOLIO_JSON = PORTFOLIO_ROOT / "data" / "portfolio.json"

SITE = "https://thippeswammy.github.io/"
SHOWREEL_URL = f"{SITE}showreel.html"

STACK_LAYERS = [
    ("LANGUAGES & CORE", ["C++17", "Python", "C11", "Kotlin", "Java", "MATLAB / Simulink", "CMake", "Linux", "Git"]),
    ("CV & MACHINE LEARNING", ["PyTorch", "LibTorch", "YOLO / YOLO-World", "SAM2", "CoTracker3", "Depth Anything", "OpenCV", "ONNX"]),
    ("ROBOTICS & 3D VISION", ["ROS 2", "GTSAM", "Open3D", "ORB-SLAM3", "DROID-SLAM", "RTAB-Map", "Nav2", "Gazebo", "TF2"]),
    ("ACCELERATION & SENSORS", ["TensorRT FP16", "CUDA", "Jetson ARM64", "Velodyne LiDAR", "RealSense", "ZED 2i", "IMU / RTK-GNSS"]),
    ("SOFTWARE, APPS & AI", ["Qt5 / VTK", "PyQt5", "React", "Flask", "Android", "Rerun", "Unity / AR", "MCP / LLM Agents"]),
]


def esc(s: str) -> str:
    return html.escape(str(s), quote=True)


def detail_url(anchor: str) -> str:
    return f"{SITE}?open=details#{anchor}"


def showreel_url(anchor: str = "") -> str:
    return f"{SHOWREEL_URL}#{anchor}" if anchor else SHOWREEL_URL


def render_theme_swatches(active_theme: str, t: dict[str, str], x: int, y: int) -> str:
    parts = [f'    <g transform="translate({x}, {y})">']
    parts.append(
        f'      <rect x="0" y="0" width="76" height="22" rx="11" fill="{t["pill_bg"]}" stroke="{t["border_hi"]}" stroke-width="1"/>'
    )
    for idx, name in enumerate(THEME_ORDER):
        cx = 14 + idx * 16
        cy = 11
        col = str(ACCENT_PRESETS[name]["primary"])
        if name == active_theme:
            parts.append(f'      <circle cx="{cx}" cy="{cy}" r="5.5" fill="none" stroke="{col}" stroke-width="1.3" opacity="0.9"/>')
            parts.append(f'      <circle cx="{cx}" cy="{cy}" r="3.4" fill="{col}"/>')
        else:
            parts.append(f'      <circle cx="{cx}" cy="{cy}" r="3.1" fill="{col}" opacity="0.55"/>')
    parts.append("    </g>")
    return "\n".join(parts)


def render_hero_svg(theme_name: str, mode: str) -> str:
    t = get_svg_palette(theme_name, mode)
    W, H = 920, 218
    R = t["radius"]
    glow_op = "0.19" if mode == "dark" else "0.10"
    grid_op = "0.20" if mode == "dark" else "0.28"
    swatches = render_theme_swatches(theme_name, t, W - 102, 24)
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" role="img" aria-label="Thippeswamy K.S. — Computer Vision, Machine Learning and Robotics Software Engineer">
  <defs>
    <linearGradient id="bg-{mode}" x1="0" y1="0" x2="1" y2="1">
      <stop offset="0%" stop-color="{t['bg']}"/>
      <stop offset="55%" stop-color="{t['bg2']}"/>
      <stop offset="100%" stop-color="{t['card']}"/>
    </linearGradient>
    <linearGradient id="grad-{mode}" x1="0" y1="0" x2="1" y2="0">
      <stop offset="0%" stop-color="{t['accent']}"/>
      <stop offset="100%" stop-color="{t['accent2']}"/>
    </linearGradient>
    <radialGradient id="glow-{mode}" cx="82%" cy="42%" r="48%">
      <stop offset="0%" stop-color="{t['accent']}" stop-opacity="{glow_op}"/>
      <stop offset="55%" stop-color="{t['accent2']}" stop-opacity="0.06"/>
      <stop offset="100%" stop-color="{t['bg']}" stop-opacity="0"/>
    </radialGradient>
    <pattern id="dots-{mode}" width="24" height="24" patternUnits="userSpaceOnUse">
      <circle cx="2" cy="2" r="1" fill="{t['dot']}" opacity="{grid_op}"/>
    </pattern>
    <clipPath id="clip-{mode}">
      <rect width="{W}" height="{H}" rx="{R}"/>
    </clipPath>
  </defs>
  <style>
    .font-h {{ font-family: 'Outfit', -apple-system, BlinkMacSystemFont, 'Segoe UI', Inter, Roboto, sans-serif; }}
    .font-b {{ font-family: 'Inter', -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Helvetica, Arial, sans-serif; }}
    .font-m {{ font-family: 'JetBrains Mono', ui-monospace, SFMono-Regular, Menlo, Consolas, monospace; }}
    @keyframes dashFlow {{
      0% {{ stroke-dashoffset: 240; }}
      100% {{ stroke-dashoffset: 0; }}
    }}
    @keyframes pulseDot {{
      0%, 100% {{ opacity: 0.95; r: 4; }}
      50% {{ opacity: 0.45; r: 5.5; }}
    }}
    .traj {{ stroke-dasharray: 8 6; animation: dashFlow 9s linear infinite; }}
    .pulse {{ animation: pulseDot 2.8s ease-in-out infinite; }}
  </style>
  <g clip-path="url(#clip-{mode})">
    <rect width="{W}" height="{H}" fill="url(#bg-{mode})"/>
    <rect width="{W}" height="{H}" fill="url(#dots-{mode})"/>
    <rect width="{W}" height="{H}" fill="url(#glow-{mode})"/>
    <rect x="0" y="0" width="{W}" height="3" fill="url(#grad-{mode})"/>

    <g transform="translate(650, 26)" opacity="0.9">
      <circle cx="145" cy="84" r="74" fill="none" stroke="{t['border_hi']}" stroke-width="1" stroke-dasharray="3 5"/>
      <circle cx="145" cy="84" r="46" fill="none" stroke="{t['border_hi']}" stroke-width="1" stroke-dasharray="2 4"/>
      <circle cx="145" cy="84" r="22" fill="none" stroke="{t['accent']}" stroke-opacity="0.38" stroke-width="1"/>
      <line x1="66" y1="84" x2="224" y2="84" stroke="{t['border_hi']}" stroke-width="0.8"/>
      <line x1="145" y1="8" x2="145" y2="160" stroke="{t['border_hi']}" stroke-width="0.8"/>
      <path class="traj" d="M 56 130 C 90 116, 94 62, 134 70 C 174 78, 178 34, 222 42" fill="none" stroke="url(#grad-{mode})" stroke-width="2.2" stroke-linecap="round"/>
      <circle cx="56" cy="130" r="3" fill="{t['muted']}"/>
      <circle cx="134" cy="70" r="3.5" fill="{t['accent']}"/>
      <circle class="pulse" cx="222" cy="42" r="4" fill="{t['accent2']}"/>
      <text x="145" y="174" text-anchor="middle" class="font-m" font-size="9.5" fill="{t['dim']}" letter-spacing="1.1">CV · ML · ROBOTICS</text>
    </g>

{swatches}

    <g transform="translate(34, 26)">
      <rect x="0" y="0" width="388" height="24" rx="12" fill="{t['pill_bg']}" stroke="{t['border_hi']}" stroke-width="1"/>
      <circle cx="14" cy="12" r="4" fill="{t['accent']}"/>
      <text x="26" y="15.5" class="font-m" font-size="10" font-weight="700" fill="{t['accent']}" letter-spacing="0.8">JUNIOR ROBOTICS ENGINEER · VIRYA AUTONOMOUS</text>
    </g>

    <text x="34" y="96" class="font-h" font-size="36" font-weight="800" fill="{t['text']}" letter-spacing="-0.6">Thippeswamy K S</text>
    <text x="34" y="124" class="font-h" font-size="14.5" font-weight="600" fill="url(#grad-{mode})">Computer Vision, Machine Learning &amp; Robotics Software Engineer</text>
    <text x="34" y="154" class="font-b" font-size="13.5" fill="{t['text2']}">Building vision models, 3D perception &amp; robotics software — plus the tools that make them real.</text>
    <line x1="34" y1="175" x2="640" y2="175" stroke="{t['border_hex']}" stroke-width="1"/>
    <text x="34" y="197" class="font-m" font-size="10.5" fill="{t['muted']}" letter-spacing="0.4">BENGALURU, INDIA   ·   IEEE DISCOVER 2026 AUTHOR   ·   B.TECH ECE · GITAM (8.55 CGPA)</text>
  </g>
  <rect x="0.5" y="0.5" width="{W - 1}" height="{H - 1}" rx="{R}" fill="none" stroke="{t['border_hex']}" stroke-width="1"/>
</svg>
"""


def render_stack_svg(theme_name: str, mode: str) -> str:
    t = get_svg_palette(theme_name, mode)
    W = 920
    R = t["radius"]
    row_h = 44
    pad_top = 48
    pad_bottom = 18
    H = pad_top + len(STACK_LAYERS) * row_h + pad_bottom
    label_x = 26
    pills_start_x = 212

    rows_svg = []
    for idx, (layer_name, items) in enumerate(STACK_LAYERS):
        ry = pad_top + idx * row_h
        if idx > 0:
            rows_svg.append(
                f'    <line x1="24" y1="{ry - 6}" x2="{W - 24}" y2="{ry - 6}" stroke="{t["border_hex"]}" stroke-width="1"/>'
            )
        dy = ry + 15
        rows_svg.append(
            f'    <rect x="{label_x}" y="{dy - 3}" width="6" height="6" rx="1.5" fill="url(#s-grad-{mode})" transform="rotate(45 {label_x + 3} {dy})"/>'
        )
        rows_svg.append(
            f'    <text x="{label_x + 15}" y="{ry + 19}" class="font-m" font-size="10.2" font-weight="700" fill="{t["text2"]}" letter-spacing="0.5">{esc(layer_name)}</text>'
        )

        cx = pills_start_x
        for item in items:
            pw = max(44, int(round(len(item) * 6.45 + 18)))
            if cx + pw > W - 20:
                break
            rows_svg.append(
                f'    <rect x="{cx}" y="{ry + 3}" width="{pw}" height="24" rx="8" fill="{t["pill_bg"]}" stroke="{t["pill_border"]}" stroke-width="1"/>'
            )
            rows_svg.append(
                f'    <text x="{cx + pw / 2:.1f}" y="{ry + 18.5}" text-anchor="middle" class="font-m" font-size="10.5" font-weight="600" fill="{t["pill_text"]}">{esc(item)}</text>'
            )
            cx += pw + 6

    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" role="img" aria-label="Defined 5-Layer Engineering Tech Stack">
  <defs>
    <linearGradient id="s-bg-{mode}" x1="0" y1="0" x2="1" y2="1">
      <stop offset="0%" stop-color="{t['bg']}"/>
      <stop offset="100%" stop-color="{t['card']}"/>
    </linearGradient>
    <linearGradient id="s-grad-{mode}" x1="0" y1="0" x2="1" y2="0">
      <stop offset="0%" stop-color="{t['accent']}"/>
      <stop offset="100%" stop-color="{t['accent2']}"/>
    </linearGradient>
    <clipPath id="s-clip-{mode}">
      <rect width="{W}" height="{H}" rx="{R}"/>
    </clipPath>
  </defs>
  <style>
    .font-b {{ font-family: 'Inter', -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Helvetica, Arial, sans-serif; }}
    .font-m {{ font-family: 'JetBrains Mono', ui-monospace, SFMono-Regular, Menlo, Consolas, monospace; }}
  </style>
  <g clip-path="url(#s-clip-{mode})">
    <rect width="{W}" height="{H}" fill="url(#s-bg-{mode})"/>
    <rect x="0" y="0" width="{W}" height="3" fill="url(#s-grad-{mode})"/>
    <text x="26" y="29" class="font-m" font-size="10.5" font-weight="700" fill="{t['accent']}" letter-spacing="1.2">TECH STACK  ·  COMPUTER VISION, ML, ROBOTICS &amp; SOFTWARE</text>
{chr(10).join(rows_svg)}
  </g>
  <rect x="0.5" y="0.5" width="{W - 1}" height="{H - 1}" rx="{R}" fill="none" stroke="{t['border_hex']}" stroke-width="1"/>
</svg>
"""


def render_showreel_cta_svg(theme_name: str, mode: str) -> str:
    """Animated dark/light interactive-style transport CTA bar matching portfolio tokens."""
    t = get_svg_palette(theme_name, mode)
    W, H = 920, 56
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" role="img" aria-label="Open Interactive Showreel to browse, switch, and replay every project">
  <defs>
    <linearGradient id="c-bg-{mode}" x1="0" y1="0" x2="1" y2="0">
      <stop offset="0%" stop-color="{t['card']}"/>
      <stop offset="50%" stop-color="{t['bg2']}"/>
      <stop offset="100%" stop-color="{t['card']}"/>
    </linearGradient>
    <linearGradient id="c-grad-{mode}" x1="0" y1="0" x2="1" y2="0">
      <stop offset="0%" stop-color="{t['accent']}"/>
      <stop offset="100%" stop-color="{t['accent2']}"/>
    </linearGradient>
    <clipPath id="c-clip-{mode}">
      <rect width="{W}" height="{H}" rx="16"/>
    </clipPath>
  </defs>
  <style>
    .font-h {{ font-family: 'Outfit', -apple-system, BlinkMacSystemFont, 'Segoe UI', Inter, Roboto, sans-serif; }}
    .font-m {{ font-family: 'JetBrains Mono', ui-monospace, SFMono-Regular, Menlo, Consolas, monospace; }}
    @keyframes pulseRing {{
      0%, 100% {{ opacity: 0.9; transform: scale(1); }}
      50% {{ opacity: 0.35; transform: scale(1.22); }}
    }}
    @keyframes scanBar {{
      0% {{ transform: translateX(-180px); opacity: 0; }}
      20% {{ opacity: 0.85; }}
      80% {{ opacity: 0.85; }}
      100% {{ transform: translateX(920px); opacity: 0; }}
    }}
    .scan {{ animation: scanBar 5.5s ease-in-out infinite; }}
  </style>
  <g clip-path="url(#c-clip-{mode})">
    <rect width="{W}" height="{H}" fill="url(#c-bg-{mode})"/>
    <rect class="scan" x="0" y="0" width="160" height="2.5" fill="url(#c-grad-{mode})"/>

    <!-- Left decorative transport controls pill -->
    <g transform="translate(18, 12)">
      <rect x="0" y="0" width="114" height="32" rx="16" fill="{t['pill_bg']}" stroke="{t['border_hi']}" stroke-width="1"/>
      <text x="19" y="21" text-anchor="middle" class="font-m" font-size="14" font-weight="700" fill="{t['muted']}">‹</text>
      <text x="45" y="20" text-anchor="middle" class="font-m" font-size="12" font-weight="700" fill="{t['muted']}">↺</text>
      <circle cx="71" cy="16" r="10" fill="url(#c-grad-{mode})"/>
      <polygon points="68.5,11.8 76,16 68.5,20.2" fill="#06060f"/>
      <text x="96" y="21" text-anchor="middle" class="font-m" font-size="14" font-weight="700" fill="{t['muted']}">›</text>
    </g>

    <!-- Center message -->
    <text x="150" y="26" class="font-h" font-size="14.5" font-weight="700" fill="{t['text']}">Explore Interactive Showreel</text>
    <text x="150" y="42" class="font-m" font-size="10.2" fill="{t['muted']}">Switch projects · Replay demos · Filter by area · Jump straight into full write-ups</text>

    <!-- Right CTA pill -->
    <g transform="translate(744, 12)">
      <rect x="0" y="0" width="158" height="32" rx="16" fill="url(#c-grad-{mode})"/>
      <text x="79" y="20.5" text-anchor="middle" class="font-h" font-size="12.5" font-weight="700" fill="#06060f">Watch &amp; Explore ↗</text>
    </g>
  </g>
  <rect x="0.5" y="0.5" width="{W - 1}" height="{H - 1}" rx="16" fill="none" stroke="{t['border_hi']}" stroke-width="1"/>
</svg>
"""


def picture_tag(name: str, alt: str, href: str = "") -> str:
    pic = (
        f'<picture>\n'
        f'  <source media="(prefers-color-scheme: dark)" srcset="assets/svg/{name}-dark.svg">\n'
        f'  <source media="(prefers-color-scheme: light)" srcset="assets/svg/{name}-light.svg">\n'
        f'  <img src="assets/svg/{name}-dark.svg" alt="{esc(alt)}" width="100%">\n'
        f'</picture>'
    )
    if href:
        return f'<a href="{href}">\n{pic}\n</a>'
    return pic


def dock_badge(num: int, label: str, color_hex: str, href: str) -> str:
    left = quote(f"{num:02d}", safe="")
    right = quote(label.replace("-", "--"), safe="")
    c = color_hex.lstrip("#")
    url = f"https://img.shields.io/badge/{left}-{right}-0b0e1e?style=flat-square&labelColor={c}"
    return f'<a href="{href}"><img src="{url}" alt="{num:02d} — Open {esc(label)} demo and details"></a>'


def action_badge(label: str, message: str, color_hex: str, href: str, logo: str = "", style: str = "flat-square") -> str:
    l = quote(label.replace("-", "--"), safe="")
    m = quote(message.replace("-", "--"), safe="")
    c = color_hex.lstrip("#")
    url = f"https://img.shields.io/badge/{l}-{m}-{c}?style={style}"
    if logo:
        url += f"&logo={logo}&logoColor=white"
    return f'<a href="{href}"><img src="{url}" alt="{esc(label)}"></a>'


def collect_project_pages(portfolio: dict | None) -> list[tuple[str, list[tuple[str, str]]]]:
    if not portfolio:
        return []
    areas = []
    sources = [(p.get("nav", ""), p.get("groups", [])) for p in portfolio.get("parts", [])]
    sources.append(("More work", (portfolio.get("more_work") or {}).get("groups", [])))
    for nav, groups in sources:
        pages = []
        for g in groups:
            for it in g.get("items", []):
                if not is_project_visible(it):
                    continue
                for entry in [it] + [a for a in it.get("also", []) if is_project_visible(a)]:
                    if entry.get("page") and not entry.get("private"):
                        pages.append((entry["name"], entry["page"]))
        if pages:
            areas.append((nav, pages))
    return areas


def clip_img_src(proj: dict) -> str:
    """Use committed live looping .webp clip if generated, else synced portfolio poster."""
    local_webp = CLIPS_DIR / f"{proj['anchor']}.webp"
    if local_webp.exists():
        return f"assets/clips/{proj['anchor']}.webp"
    return proj.get("poster_url") or ""


def build_readme(theme_name: str, projects: list[dict], portfolio: dict | None) -> str:
    preset = ACCENT_PRESETS[theme_name]
    acc_cycle = [str(preset["primary"]), str(preset["secondary"]), str(preset["tertiary"])]

    prof = (portfolio or {}).get("profile") or {}
    linkedin = prof.get("linkedin", "https://www.linkedin.com/in/thippeswamy-ks/")
    huggingface = prof.get("huggingface", "https://huggingface.co/Thippeswammy")
    email = prof.get("email", "thippeswamy636408@gmail.com")
    resume = SITE + prof.get("resume", "assets/THIPPESWAMY_KS_CV.pdf")

    # Expandable native GitHub <details> visual gallery for ALL projects (direct 100%-accurate links)
    gallery_rows = []
    for i in range(0, len(projects), 3):
        chunk = projects[i : i + 3]
        cells = []
        for p in chunk:
            src = p.get("poster_url") or ""
            d_href = detail_url(p["anchor"])
            r_href = showreel_url(p["anchor"])
            cells.append(
                f'      <td width="33%" align="center" valign="top">\n'
                f'        <a href="{d_href}"><img src="{src}" alt="{esc(p["title"])}" width="100%"></a><br>\n'
                f'        <sub><b><a href="{d_href}">{esc(p["short_label"])}</a></b> · <a href="{r_href}">Watch ▶</a></sub>\n'
                f'      </td>'
            )
        while len(cells) < 3:
            cells.append('      <td width="33%"></td>')
        gallery_rows.append("    <tr>\n" + "\n".join(cells) + "\n    </tr>")

    pages = collect_project_pages(portfolio)
    pages_md = ""
    if pages:
        lines = []
        for nav, items in pages:
            lines.append(f"- **{nav}:** " + " · ".join(f"[{n}]({u})" for n, u in items))
        pages_md = "\n".join(lines)

    out = [
        '<p align="center">',
        picture_tag("hero", "Thippeswamy K S — Computer Vision, Machine Learning & Robotics Software Engineer", SITE),
        "</p>\n",
        '<p align="center">',
        "  " + action_badge("Portfolio", "thippeswammy.github.io", acc_cycle[0], SITE),
        "  " + action_badge("Showreel", "Watch Live", acc_cycle[2], SHOWREEL_URL),
        "  " + action_badge("Resume", "Download PDF", acc_cycle[1], resume),
        "  " + action_badge("Hugging Face", "Thippeswammy", "ffd21e", huggingface, "huggingface"),
        "  " + action_badge("LinkedIn", "Thippeswamy K S", "0a66c2", linkedin, "linkedin"),
        "  " + action_badge("Email", email, "0b0e1e", f"mailto:{email}", "gmail"),
        "</p>\n",
        "### About Me\n",
        "I'm **Thippeswamy K S** — a Junior Robotics Engineer at **[Virya Autonomous Technologies](https://www.virya.ai/)**, published **IEEE DISCOVER 2026** author, and B.Tech ECE graduate from GITAM Bengaluru. "
        "My work sits at the intersection of **computer vision, machine learning, robotics software, and developer tooling**.\n",
        "I care most about software that holds up outside clean benchmarks: training perception models on messy real-world video, fusing cameras and LiDAR into reliable 3D understanding, optimizing inference in **C++17, PyTorch, and TensorRT**, and building the desktop, web, mobile, and dataset tools that make complex ML and robotics workflows effortless to run.\n",
        "---\n",
        "### Work in Motion\n",
        '<p align="center">',
        f'  <a href="{SHOWREEL_URL}">',
        '    <img src="assets/clips/rolling_showcase.webp" alt="Rolling 3-slot showcase across all computer vision, robotics, and software projects — click to open interactive showreel" width="100%">',
        "  </a>",
        "</p>\n",
        '<p align="center">',
        picture_tag("showreel-cta", "Explore Interactive Showreel — Switch projects, replay demos, and jump into full write-ups", SHOWREEL_URL),
        "</p>\n",
        "<details>",
        "<summary><b>Browse individual projects directly</b></summary>\n",
        "  <table>",
        *gallery_rows,
        "  </table>\n",
        "</details>\n",
        "---\n",
        "### What I Work On & Enjoy Building\n",
        "- **Computer Vision & Machine Learning** — Object detection, drivable-road and instance segmentation, multi-object tracking with appearance re-ID, monocular depth estimation, open-vocabulary detection (`YOLO-World`), and synthetic/auto-labeled data pipelines built for real-world traffic and indoor scenes ([Indian Road ADAS]("
        + detail_url("adas-indian-roads")
        + "), [LaneLinesDetection]("
        + detail_url("repo-lanelinesdetection")
        + "), [SceneComposer]("
        + detail_url("repo-scenecomposer")
        + "), [ZED 2i Stereo]("
        + detail_url("repo-zed2i")
        + ")).",
        "- **Robotics Software, 3D Perception & SLAM** — Writing modular **ROS 2** stacks, classical and deep monocular/stereo/RGB-D & LiDAR-visual SLAM (`ORB-SLAM3`, `DROID-SLAM`, `RTAB-Map + SuperPoint/SuperGlue`), pose-graph optimization (`GTSAM`), camera–LiDAR TF2 fusion, and 3D uneven-terrain navigation ([Semantic Robot Perception]("
        + detail_url("semantic-robot-perception")
        + "), [IEEE VO Benchmark]("
        + detail_url("vo-benchmark")
        + "), [DROID-SLAM]("
        + detail_url("repo-droid-slam")
        + "), [ORB-SLAM3]("
        + detail_url("repo-orb-slam3")
        + "), [RTAB-Map]("
        + detail_url("repo-rtab-ws")
        + "), [3D Mesh Nav]("
        + detail_url("repo-sdf-to-nav-mesh")
        + ")).",
        "- **High-Performance Systems & Real-Time Deployment** — Bridging research code and production speed: converting Python/ROS prototypes into multi-threaded **C++17, LibTorch, ONNX, CUDA, and TensorRT FP16** pipelines profiled on laptops and ARM64 NVIDIA Jetson hardware, backed by reproducible multi-dataset evaluation harnesses.",
        "- **Developer Tools, Apps & AI Software** — I love building practical software around ML and robotics, not just models: a PyPI SAM2 + CoTracker3 video auto-labeling desktop app ([AutoSegmentor]("
        + detail_url("autosegmentor")
        + ")), a React + Flask B-spline lane-graph editor ([LaneMappingTool]("
        + detail_url("repo-lanemappingtool")
        + ")), a pure C11 zero-ROS dataset API & web viewer ([GITAM-Campus-AV]("
        + detail_url("repo-gitam-campus-av")
        + ")), a Kotlin Android synchronized camera/IMU/GNSS recorder ([phone-sensor-recorder](https://github.com/thippeswammy/phone-sensor-recorder)), a multi-modal OODA/MCP desktop AI agent ([JarvisControlSystem]("
        + detail_url("repo-jarviscontrolsystem")
        + ")), and automotive simulation/HIL workflows ([MBD-dSPACE]("
        + detail_url("repo-mbd-dspace")
        + ")).\n",
        "### Tech Stack\n",
        '<p align="center">',
        picture_tag("stack", "Defined 5-layer tech stack across Languages, CV/ML, Robotics/3D, Acceleration/Sensors, and Software/Apps", f"{SITE}#skills"),
        "</p>\n",
        "### Research & Portfolio\n",
        f"> **Publication:** [*Vision-Based Odometry: Comparative Analysis on Standard and Custom Datasets for Resource-Limited Vehicle Platforms*]({SITE}#publication) — **2026 IEEE DISCOVER** · [IEEE Xplore](https://ieeexplore.ieee.org/abstract/document/11766505/) · [Paper Codebase](https://github.com/thippeswammy/Comparative-Visual-Odometry) · [GITAM-Campus-AV Dataset](https://github.com/GITAM-MURTI-SDVLab/GITAM-Campus-AV) · [Hugging Face Dataset](https://huggingface.co/datasets/SDVLab/GITAM-Campus-AV)\n",
        "<details>",
        "<summary><b>Explore full portfolio sections &amp; standalone project pages</b></summary>\n",
        f"- **Portfolio Sections:** [Interactive Showreel]({SHOWREEL_URL}) · [CV &amp; ML]({SITE}#cv-ml) · [Robotics]({SITE}#robotics) · [Publication]({SITE}#publication) · [More Work]({SITE}#more-work) · [Hugging Face Hub]({SITE}#huggingface) · [Experience]({SITE}#experience) · [GitHub Activity Hub]({SITE}#activity)",
    ]
    if pages_md:
        out.append(pages_md)
    out.extend([
        "",
        "</details>\n",
        f'<sub>Always open to Computer Vision, Machine Learning, Robotics Software, and AI Systems collaborations — reach out via <a href="{SITE}#contact">thippeswammy.github.io</a> or <a href="mailto:{email}">email</a>.</sub>\n',
    ])
    return "\n".join(out)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--theme", choices=list(THEME_ORDER), default=None, help="override portfolio.json defaultTheme")
    args = ap.parse_args()

    theme_name = resolve_default_theme(args.theme)
    SVG_DIR.mkdir(parents=True, exist_ok=True)
    for mode in ("dark", "light"):
        (SVG_DIR / f"hero-{mode}.svg").write_text(render_hero_svg(theme_name, mode), encoding="utf-8")
        (SVG_DIR / f"showreel-cta-{mode}.svg").write_text(render_showreel_cta_svg(theme_name, mode), encoding="utf-8")
        (SVG_DIR / f"stack-{mode}.svg").write_text(render_stack_svg(theme_name, mode), encoding="utf-8")
    print(f"Generated 6 dark/light SVGs in {SVG_DIR} (theme={theme_name})")

    projects = discover_enabled_video_projects()
    portfolio = json.loads(PORTFOLIO_JSON.read_text(encoding="utf-8")) if PORTFOLIO_JSON.exists() else None
    readme = build_readme(theme_name, projects, portfolio)
    README_PATH.write_text(readme, encoding="utf-8")
    print(f"Wrote {README_PATH} ({len(readme)} chars, {len(projects)} synced demos, theme={theme_name})")


if __name__ == "__main__":
    main()
