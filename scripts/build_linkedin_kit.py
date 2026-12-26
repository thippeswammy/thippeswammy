#!/usr/bin/env python3
"""Generate a first-person LinkedIn Profile Kit + optional zero-scraping drift diff against LinkedIn's official CSV export.

Reads canonical facts from thippeswammy.github.io/data/portfolio.json
and LinkedIn voice/layout overrides from thippeswammy.github.io/data/platform_overrides.json.

Zero private contact info (phone/birthday/private email) is written into tracked repo files.

Usage:
    python3 scripts/build_linkedin_kit.py
    python3 scripts/build_linkedin_kit.py --linkedin-export ~/Downloads/Basic_LinkedInDataExport.zip
"""
from __future__ import annotations

import argparse
import csv
import io
import json
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PORTFOLIO_ROOT = ROOT.parent / "thippeswammy.github.io"
PORTFOLIO_JSON = PORTFOLIO_ROOT / "data" / "portfolio.json"
OVERRIDES_JSON = PORTFOLIO_ROOT / "data" / "platform_overrides.json"
PROJECTS_API_JSON = PORTFOLIO_ROOT / "data" / "projects_api.json"
OUT_MD = ROOT / "assets" / "brand" / "linkedin_profile_kit.md"


def read_export_csvs(export_path: Path) -> dict[str, list[dict[str, str]]]:
    """Parse official LinkedIn 'Get a copy of your data' ZIP archive or extracted folder."""
    tables: dict[str, list[dict[str, str]]] = {}
    targets = {"Profile.csv", "Positions.csv", "Education.csv", "Projects.csv", "Certifications.csv", "Publications.csv", "Skills.csv"}
    if export_path.is_dir():
        for name in targets:
            fp = export_path / name
            if fp.exists():
                with fp.open(encoding="utf-8-sig", newline="") as f:
                    tables[name] = list(csv.DictReader(f))
    elif export_path.is_file() and export_path.suffix.lower() == ".zip":
        with zipfile.ZipFile(export_path) as zf:
            for member in zf.namelist():
                base = Path(member).name
                if base in targets:
                    raw = zf.read(member).decode("utf-8-sig", errors="replace")
                    tables[base] = list(csv.DictReader(io.StringIO(raw)))
    return tables


def build_drift_section(tables: dict[str, list[dict[str, str]]], portfolio: dict, li: dict) -> list[str]:
    lines = ["## Zero-Scraping Drift Check (from Official LinkedIn CSV Export)\n"]
    if not tables:
        lines.append("_No LinkedIn CSV export passed. Pass `--linkedin-export <zip-or-dir>` after downloading from LinkedIn Settings → Data privacy → Get a copy of your data._\n")
        return lines

    if "Positions.csv" in tables:
        pos = tables["Positions.csv"]
        lines.append(f"- **Exported Positions:** {len(pos)} rows")
        for r in pos[:5]:
            lines.append(f"  - `{r.get('Title', '')}` @ `{r.get('Company Name', '')}` ({r.get('Started On', '')} – {r.get('Finished On', '') or 'Present'})")
    if "Projects.csv" in tables:
        exp_titles = {r.get("Title", "").strip() for r in tables["Projects.csv"]}
        want_new = [p["title"] for p in li.get("projects_to_add_first_person", []) if p["title"] not in exp_titles]
        lines.append(f"- **Exported Projects:** {len(exp_titles)} total · Missing flagship additions: {len(want_new)}")
        for t in want_new:
            lines.append(f"  - `[ADD]` {t}")
    if "Publications.csv" in tables:
        lines.append(f"- **Exported Publications:** {len(tables['Publications.csv'])} (target: 1 — IEEE DISCOVER 2026)")
    if "Skills.csv" in tables:
        exp_skills = {r.get("Name", "").strip() for r in tables["Skills.csv"]}
        to_rm = [s for s in li.get("skills_to_remove", []) if s in exp_skills]
        to_add = [s for s in li.get("skills_to_add", []) if s not in exp_skills]
        lines.append(f"- **Exported Skills:** {len(exp_skills)} total · Noise to remove: `{to_rm}` · High-signal to add: `{to_add}`")
    lines.append("")
    return lines


def build_kit_markdown(portfolio: dict, overrides: dict, tables: dict[str, list[dict[str, str]]]) -> str:
    prof = portfolio["profile"]
    pub = portfolio["publication"]
    li = overrides["linkedin"]
    edu = portfolio["education"][0]

    lines: list[str] = [
        "# LinkedIn Profile Sync Kit (First-Person Engineering Voice)\n",
        "> Auto-generated from `thippeswammy.github.io/data/portfolio.json` + `platform_overrides.json`.\n"
        "> Companion media: `assets/brand/linkedin-banner.png` (1584×396) & `assets/brand/showreel-linkedin.mp4` (H.264 MP4).\n",
    ]
    if tables:
        lines.extend(build_drift_section(tables, portfolio, li))

    lines.extend([
        "## 1. Top Card & Contact Info\n",
        f"- **Display Name:** `{prof['name']}`",
        f"- **Headline:** `{li['headline']}`",
        f"- **Location:** `{li['location']}`",
        f"- **Top-Card Custom Link:** `{li['top_card_website']['label']}` → `{li['top_card_website']['url']}`",
        f"- **Banner Image:** `assets/brand/linkedin-banner.png` (1584×396 px)",
        "- **Contact Info Websites:**",
        *[f"  - **{w['label']}:** {w['url']}" for w in li.get("contact_websites", [])],
        f"- **Public Email (if synced):** `{prof['email']}`\n",
        "## 2. About Section\n",
        "```text",
        li["about"],
        "```",
        f"- **Top 5 Skills (in About):** `{' · '.join(li.get('top_skills', []))}`\n",
        "## 3. Featured Section (Recommended Order)\n",
    ])
    for idx, f in enumerate(li.get("featured", []), 1):
        lines.append(f"{idx}. **{f['title']}** — {f['url']} *(note: {f.get('note', '')})*")

    lines.extend(["\n## 4. Experience Updates\n", "### Virya Autonomous Technologies *(Bengaluru, Karnataka, India)*\n"])
    for role in li["experience_overrides"]["virya_progression"]:
        lines.extend([
            f"#### {role['title']} · {role['type']} · `{role['dates']}` ({role['workplace']})",
            "```text",
            role["description"],
            "```",
            f"- **Skills:** `{', '.join(role['skills'])}`\n",
        ])

    lines.append("### MURTI (SDV) GITAM\n")
    for role in li["experience_overrides"]["murti_roles"]:
        lines.extend([
            f"#### {role['title']} · Internship · `{role['dates']}`",
            "```text",
            role["description"],
            "```",
            f"- **Skills:** `{', '.join(role['skills'])}`\n",
        ])

    lines.extend([
        "## 5. Publication (Add Native LinkedIn Publication)\n",
        f"- **Title:** `{pub['title']}`",
        f"- **Publisher / Venue:** `{pub['venue']}`",
        f"- **Publication Date:** `2026`",
        f"- **URL:** `{pub['url']}`",
        "- **Co-Authors:** `N Sai Pranay Kumar`, `Dr. Prithvi Sekhar Pagala`",
        "- **Description:**",
        "```text",
        pub["abstract"],
        "```\n",
        "## 6. Education Fix\n",
        f"- **GITAM Deemed University:** `{edu['title']}` · Grade: `8.55` · `2022 – 2026` *(fixes EEE → ECE and 8.8 → 8.55)*\n",
        "## 7. New Flagship Projects to Add (First-Person Voice)\n",
    ])
    for p in li.get("projects_to_add_first_person", []):
        lines.extend([
            f"### {p['title']} (`{p['dates']}`)",
            f"- **Associated with:** `{p.get('associated') or 'Independent'}`",
            f"- **Links:** " + " · ".join(p.get("urls", [])),
            f"- **Skills:** `{', '.join(p.get('skills', []))}`",
            "```text",
            p["description"],
            "```\n",
        ])

    lines.append("## 8. Existing LinkedIn Projects to Refresh (First-Person Voice)\n")
    for key, p in li.get("projects_to_refresh_first_person", {}).items():
        lines.extend([
            f"### {key} → `{p.get('new_title', key)}`",
            *( [f"- **Dates:** `{p['new_dates']}`"] if p.get("new_dates") else [] ),
            f"- **Links:** " + " · ".join(p.get("urls", [])),
            f"- **Skills:** `{', '.join(p.get('skills', []))}`",
            "```text",
            p["description"],
            "```\n",
        ])

    lines.append("## 9. Typo & Broken Link Fixes (Keeping All 2018–2021 School Java Games Individually)\n")
    for fix in li.get("typo_and_link_fixes", []):
        lines.append(f"- {json.dumps(fix, ensure_ascii=False)}")

    lines.extend([
        "\n## 10. Skills & Languages Cleanup\n",
        "- **Languages section:** Remove `Java`; add your spoken languages (e.g., English, Kannada, Hindi).",
        f"- **Remove typos/noise skills:** `{', '.join(li.get('skills_to_remove', []))}`",
        f"- **Add missing core skills:** `{', '.join(li.get('skills_to_add', []))}`\n",
        "## 11. Structured Project Share API Reference (`data/projects_api.json`)\n",
        "Use `/p/<id>.html` (Details modal + thumbnail) or `/s/<id>.html` (Showreel demo + thumbnail) for LinkedIn, CV, and external links (works for both public and private-demo-enabled projects):\n",
        "| Project | Visibility | Details Share URL (`/p/`) | Showreel Share URL (`/s/`) |",
        "|---|---|---|---|",
    ])
    if PROJECTS_API_JSON.exists():
        api_doc = json.loads(PROJECTS_API_JSON.read_text(encoding="utf-8"))
        for pid, p in (api_doc.get("projects") or {}).items():
            vis = "Private (demo)" if p["visibility"]["private"] else "Public"
            p_url = p["links"]["shareDetails"]
            s_url = p["links"].get("shareShowreel") or "—"
            lines.append(f"| {p['title']} | {vis} | {p_url} | {s_url} |")
    lines.append("")
    return "\n".join(lines)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--linkedin-export", type=Path, default=None, help="Path to official LinkedIn data export .zip or extracted directory")
    ap.add_argument("--out", type=Path, default=OUT_MD)
    args = ap.parse_args()

    portfolio = json.loads(PORTFOLIO_JSON.read_text(encoding="utf-8"))
    overrides = json.loads(OVERRIDES_JSON.read_text(encoding="utf-8"))
    tables = read_export_csvs(args.linkedin_export) if args.linkedin_export else {}
    md = build_kit_markdown(portfolio, overrides, tables)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(md, encoding="utf-8")
    print(f"Wrote LinkedIn Profile Kit to {args.out} ({len(md)} chars, export_tables={len(tables)})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
