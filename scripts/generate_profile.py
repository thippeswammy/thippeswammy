#!/usr/bin/env python3
"""Generate clean, native, responsive & copy-pasteable README.md for github.com/thippeswammy.

100% native Markdown + GitHub-safe HTML (zero text-in-SVG images so every heading,
capability, and tech-stack skill scales crisply across mobile/desktop/4K, adapts
natively to GitHub dark/light/high-contrast themes, and stays fully selectable & copy-pasteable).

Synced with thippeswammy.github.io:
  - Reads profile & enabled projects dynamically from data/portfolio.json + data/github_live.json
  - Mirrors all 4 portfolio theme presets (amber | rose | emerald | indigo) for accent badges
  - Pairs the auto-synced all-projects rolling coverflow (assets/clips/rolling_showcase.webp)
    with direct links into showreel.html and ?open=details#<anchor>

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

from build_clips import discover_enabled_video_projects, is_project_visible
from portfolio_theme import ACCENT_PRESETS, THEME_ORDER, resolve_default_theme

ROOT = Path(__file__).resolve().parent.parent
README_PATH = ROOT / "README.md"

PORTFOLIO_ROOT = ROOT.parent / "thippeswammy.github.io"
PORTFOLIO_JSON = PORTFOLIO_ROOT / "data" / "portfolio.json"

SITE = "https://thippeswammy.github.io/"
SHOWREEL_URL = f"{SITE}showreel.html"

STACK_LAYERS = [
    ("Languages & Core", ["C++17", "Python", "C11", "Kotlin", "Java", "MATLAB / Simulink", "CMake", "Linux", "Git"]),
    ("CV & Machine Learning", ["PyTorch", "LibTorch", "YOLO / YOLO-World", "SAM2", "CoTracker3", "Depth Anything", "OpenCV", "ONNX"]),
    ("Robotics & 3D Vision", ["ROS 2", "GTSAM", "Open3D", "ORB-SLAM3", "DROID-SLAM", "RTAB-Map", "Nav2", "Gazebo", "TF2"]),
    ("Acceleration & Sensors", ["TensorRT FP16", "CUDA", "Jetson ARM64", "Velodyne LiDAR", "RealSense", "ZED 2i", "IMU / RTK-GNSS"]),
    ("Software, Apps & AI", ["Qt5 / VTK", "PyQt5", "React", "Flask", "Android", "Rerun", "Unity / AR", "MCP / LLM Agents"]),
]


def esc(s: str) -> str:
    return html.escape(str(s), quote=True)


def detail_url(anchor: str) -> str:
    return f"{SITE}?open=details#{anchor}"


def showreel_url(anchor: str = "") -> str:
    return f"{SHOWREEL_URL}#{anchor}" if anchor else SHOWREEL_URL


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


def build_readme(theme_name: str, projects: list[dict], portfolio: dict | None) -> str:
    preset = ACCENT_PRESETS[theme_name]
    acc_cycle = [str(preset["primary"]), str(preset["secondary"]), str(preset["tertiary"])]

    prof = (portfolio or {}).get("profile") or {}
    name = prof.get("name", "Thippeswamy K.S.")
    linkedin = prof.get("linkedin", "https://www.linkedin.com/in/thippeswamy-k-s-448019260/")
    email = prof.get("email", "thippeswamy636408@gmail.com")
    resume = SITE + prof.get("resume", "assets/THIPPESWAMY_KS_CV.pdf")

    # Showreel interactive launcher badge matched to active portfolio theme
    showreel_cta = (
        f'<a href="{SHOWREEL_URL}">'
        f'<img src="https://img.shields.io/badge/{quote("▶  INTERACTIVE SHOWREEL", safe="")}-'
        f'{quote("WATCH & EXPLORE ALL PROJECTS ↗", safe="")}-{acc_cycle[0].lstrip("#")}'
        f'?style=for-the-badge&labelColor=0b0e1e" alt="Open Interactive Showreel to browse, replay, and explore every project"></a>'
    )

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

    # Native copy-pasteable 5-layer Tech Stack (renders cleanly at any resolution & theme)
    stack_lines = [
        f"- **{layer}** — " + " ".join(f"`{item}`" for item in items)
        for layer, items in STACK_LAYERS
    ]

    pages = collect_project_pages(portfolio)
    pages_md = ""
    if pages:
        lines = []
        for nav, items in pages:
            lines.append(f"- **{nav}:** " + " · ".join(f"[{n}]({u})" for n, u in items))
        pages_md = "\n".join(lines)

    out = [
        f'<h1 align="center">{esc(name)}</h1>',
        '<p align="center"><b>Computer Vision, Machine Learning &amp; Robotics Software Engineer</b></p>',
        '<p align="center"><i>Building vision models, 3D perception &amp; robotics software — plus the tools that make them real.</i></p>',
        '<p align="center">',
        '  <code>Junior Robotics Engineer · Virya Autonomous Technologies</code> &nbsp;·&nbsp;',
        '  <code>Bengaluru, India</code> &nbsp;·&nbsp;',
        '  <code>IEEE DISCOVER 2026 Author</code> &nbsp;·&nbsp;',
        '  <code>B.Tech ECE · GITAM (8.55 CGPA)</code>',
        '</p>\n',
        '<p align="center">',
        "  " + action_badge("Portfolio", "thippeswammy.github.io", acc_cycle[0], SITE),
        "  " + action_badge("Showreel", "Watch Live", acc_cycle[2], SHOWREEL_URL),
        "  " + action_badge("Resume", "Download PDF", acc_cycle[1], resume),
        "  " + action_badge("LinkedIn", "Thippeswamy K.S.", "0a66c2", linkedin, "linkedin"),
        "  " + action_badge("Email", email, "0b0e1e", f"mailto:{email}", "gmail"),
        "</p>\n",
        "---\n",
        "### About Me\n",
        "I'm **Thippeswamy K.S.** — a Junior Robotics Engineer at **[Virya Autonomous Technologies](https://www.virya.ai/)**, published **IEEE DISCOVER 2026** author, and B.Tech ECE graduate from GITAM Bengaluru. "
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
        f"  {showreel_cta}",
        "</p>\n",
        f'<p align="center"><sub>Click the reel above or open the <a href="{SHOWREEL_URL}"><b>Interactive Showreel</b></a> to switch projects (<kbd>←</kbd> <kbd>→</kbd>), replay demos (<kbd>R</kbd>), filter by area, and jump straight into any project write-up.</sub></p>\n',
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
        *stack_lines,
        "",
        "### Research & Portfolio\n",
        f"> **Publication:** [*Vision-Based Odometry: Comparative Analysis on Standard and Custom Datasets for Resource-Limited Vehicle Platforms*]({SITE}#publication) — **2026 IEEE DISCOVER** · [IEEE Xplore](https://ieeexplore.ieee.org/abstract/document/11766505/) · [Paper Codebase](https://github.com/thippeswammy/Comparative-Visual-Odometry) · [GITAM-Campus-AV Dataset](https://github.com/GITAM-MURTI-SDVLab/GITAM-Campus-AV)\n",
        "<details>",
        "<summary><b>Explore full portfolio sections &amp; standalone project pages</b></summary>\n",
        f"- **Portfolio Sections:** [Interactive Showreel]({SHOWREEL_URL}) · [CV &amp; ML]({SITE}#cv-ml) · [Robotics]({SITE}#robotics) · [Experience]({SITE}#experience) · [More Work]({SITE}#more-work) · [GitHub Activity Hub]({SITE}#activity) · [Every Repository Explorer]({SITE}explorer.html)",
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
    projects = discover_enabled_video_projects()
    portfolio = json.loads(PORTFOLIO_JSON.read_text(encoding="utf-8")) if PORTFOLIO_JSON.exists() else None
    readme = build_readme(theme_name, projects, portfolio)
    README_PATH.write_text(readme, encoding="utf-8")
    print(f"Wrote native responsive {README_PATH} ({len(readme)} chars, {len(projects)} projects, theme={theme_name})")


if __name__ == "__main__":
    main()
