#!/usr/bin/env python3
"""Single unified entrypoint to check, build, and sync all 4 platforms from portfolio.json + platform_overrides.json.

Usage:
    python3 scripts/sync_all.py --check
    python3 scripts/sync_all.py --build
    python3 scripts/sync_all.py --apply-apis
    python3 scripts/sync_all.py --apply-apis --linkedin-export ~/Downloads/Basic_LinkedInDataExport.zip
"""
from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parent


def run_step(label: str, cmd: list[str]) -> int:
    print(f"\n==================== {label} ====================")
    p = subprocess.run(cmd)
    return p.returncode


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--check", action="store_true", help="Audit drift across GitHub API, Hugging Face API, and LinkedIn export")
    ap.add_argument("--build", action="store_true", help="Regenerate README, SVGs, OG cards, LinkedIn banner, and LinkedIn kit")
    ap.add_argument("--apply-apis", action="store_true", help="Build everything AND push GitHub + Hugging Face API updates")
    ap.add_argument("--skip-mp4", action="store_true", help="Skip re-encoding showreel-linkedin.mp4 for faster runs")
    ap.add_argument("--linkedin-export", default=None, help="Optional LinkedIn official data export .zip or directory")
    args = ap.parse_args()

    if not (args.check or args.build or args.apply_apis):
        args.check = True

    rc = 0
    if args.build or args.apply_apis:
        rc |= run_step("1/5 GitHub Profile README & SVGs", [sys.executable, str(SCRIPTS / "generate_profile.py")])
        rc |= run_step("2/5 Per-Project Share Pages & Thumbnails (/p/*.html)", [sys.executable, str(SCRIPTS / "generate_project_share_pages.py")])
        brand_cmd = [sys.executable, str(SCRIPTS / "generate_brand_assets.py")]
        if args.skip_mp4:
            brand_cmd.append("--skip-mp4")
        rc |= run_step("3/5 Brand Assets (LinkedIn Banner & MP4)", brand_cmd)
        li_cmd = [sys.executable, str(SCRIPTS / "build_linkedin_kit.py")]
        if args.linkedin_export:
            li_cmd.extend(["--linkedin-export", args.linkedin_export])
        rc |= run_step("4/5 LinkedIn First-Person Sync Kit", li_cmd)

    if args.apply_apis:
        rc |= run_step("5a/5 GitHub Profile & Repo Homepages API Sync", [sys.executable, str(SCRIPTS / "sync_github_profile.py"), "--apply"])
        rc |= run_step("5b/5 Hugging Face Static Space & Collections API Sync", [sys.executable, str(SCRIPTS / "sync_huggingface.py"), "--apply"])
    elif args.check:
        rc |= run_step("GitHub API Drift Check", [sys.executable, str(SCRIPTS / "sync_github_profile.py"), "--check"])
        rc |= run_step("Hugging Face API Drift Check", [sys.executable, str(SCRIPTS / "sync_huggingface.py"), "--check"])
        if args.linkedin_export:
            rc |= run_step("LinkedIn CSV Export Drift Check", [sys.executable, str(SCRIPTS / "build_linkedin_kit.py"), "--linkedin-export", args.linkedin_export])

    return 0 if rc == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
