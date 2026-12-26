#!/usr/bin/env python3
"""Audit & sync GitHub profile metadata, social accounts, and repo homepages via official `gh api`.

Reads canonical facts from thippeswammy.github.io/data/portfolio.json
and GitHub overrides from thippeswammy.github.io/data/platform_overrides.json.

Usage:
    python3 scripts/sync_github_profile.py --check
    python3 scripts/sync_github_profile.py --apply
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PORTFOLIO_ROOT = ROOT.parent / "thippeswammy.github.io"
PORTFOLIO_JSON = PORTFOLIO_ROOT / "data" / "portfolio.json"
OVERRIDES_JSON = PORTFOLIO_ROOT / "data" / "platform_overrides.json"


def gh_json(args: list[str], input_data: dict | None = None) -> tuple[int, dict | list | str]:
    cmd = ["gh", *args]
    stdin_str = json.dumps(input_data) if input_data is not None else None
    p = subprocess.run(cmd, input=stdin_str, text=True, capture_output=True)
    out = p.stdout.strip()
    if p.returncode != 0:
        return p.returncode, (p.stderr.strip() or out)
    try:
        return 0, json.loads(out) if out else {}
    except json.JSONDecodeError:
        return 0, out


def has_user_scope() -> bool:
    p = subprocess.run(["gh", "auth", "status"], text=True, capture_output=True)
    text = (p.stdout + "\n" + p.stderr).lower()
    return "'user'" in text or '"user"' in text or " user," in text or " user'" in text


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--apply", action="store_true", help="Apply profile & repo homepage updates via GitHub API")
    ap.add_argument("--check", action="store_true", help="Audit drift only (default)")
    ap.add_argument(
        "--prune-extra-socials",
        action="store_true",
        help="Remove GitHub social links not listed in canonical config before adding new ones (GitHub max = 4 links)",
    )
    args = ap.parse_args()
    apply_changes = args.apply

    portfolio = json.loads(PORTFOLIO_JSON.read_text(encoding="utf-8"))
    overrides = json.loads(OVERRIDES_JSON.read_text(encoding="utf-8"))
    prof = portfolio["profile"]
    gh_cfg = overrides["github"]

    desired_user = {
        "name": gh_cfg["name"],
        "bio": gh_cfg["bio"],
        "company": gh_cfg["company"],
        "location": gh_cfg["location"],
        "blog": portfolio["site"],
        "hireable": bool(gh_cfg.get("hireable", True)),
    }
    desired_socials = [prof["linkedin"]]
    for u in gh_cfg.get("social_links_extra", []):
        if u and u not in desired_socials:
            desired_socials.append(u)

    rc, cur_user = gh_json(["api", "user"])
    if rc != 0 or not isinstance(cur_user, dict):
        print(f"ERROR reading GitHub user via gh api: {cur_user}", file=sys.stderr)
        return 1

    rc_s, cur_socials_raw = gh_json(["api", "user/social_accounts"])
    cur_socials = [s.get("url") for s in cur_socials_raw] if rc_s == 0 and isinstance(cur_socials_raw, list) else []

    print("=== GitHub Profile Sidebar Drift ===")
    user_diff = {}
    for k, v in desired_user.items():
        cv = cur_user.get(k)
        if cv != v:
            user_diff[k] = (cv, v)
            print(f"  [DIFF] {k}: {cv!r} -> {v!r}")
    if not user_diff:
        print("  [OK] Profile sidebar matches canonical config.")

    missing_socials = [u for u in desired_socials if u not in cur_socials]
    extra_socials = [u for u in cur_socials if u not in desired_socials]
    print(f"  Current social links ({len(cur_socials)}/4 max): {cur_socials}")
    if missing_socials:
        print(f"  [DIFF] Missing social links: {missing_socials}")
        if len(cur_socials) + len(missing_socials) > 4:
            print(
                f"  [INFO] GitHub allows max 4 social links ({len(cur_socials)} existing + {len(missing_socials)} new = "
                f"{len(cur_socials) + len(missing_socials)}). Pass --prune-extra-socials to remove {extra_socials} first."
            )
    else:
        print("  [OK] All desired social links present.")

    if apply_changes and (user_diff or missing_socials or (args.prune_extra_socials and extra_socials)):
        if not has_user_scope():
            print(
                "  [SKIP PROFILE WRITE] `gh` token lacks `user` scope. Run `gh auth refresh -s user` "
                "and re-run `python3 scripts/sync_github_profile.py --apply`."
            )
        else:
            if user_diff:
                rc_p, res_p = gh_json(["api", "-X", "PATCH", "user", "--input", "-"], desired_user)
                print(f"  [APPLIED] PATCH /user -> rc={rc_p}")
                if rc_p != 0:
                    print(f"    stderr: {res_p}")
            if args.prune_extra_socials and extra_socials:
                rc_d, res_d = gh_json(
                    ["api", "-X", "DELETE", "user/social_accounts", "--input", "-"],
                    {"account_urls": extra_socials},
                )
                print(f"  [APPLIED] DELETE extra social_accounts ({extra_socials}) -> rc={rc_d}")
                if rc_d != 0:
                    print(f"    stderr: {res_d}")
                else:
                    cur_socials = [u for u in cur_socials if u not in extra_socials]
            if missing_socials:
                slots_left = max(0, 4 - len(cur_socials))
                to_add = missing_socials[:slots_left]
                if not to_add:
                    print("  [SKIP] 0/4 social slots free. Re-run with --prune-extra-socials to replace old links.")
                else:
                    rc_a, res_a = gh_json(
                        ["api", "-X", "POST", "user/social_accounts", "--input", "-"],
                        {"account_urls": to_add},
                    )
                    print(f"  [APPLIED] POST /user/social_accounts ({to_add}) -> rc={rc_a}")
                    if rc_a != 0:
                        print(f"    stderr: {res_a}")

    print("\n=== GitHub Repo Homepages Drift ===")
    repo_homepages: dict[str, str] = gh_cfg.get("repo_homepages", {})
    for repo, want_hp in repo_homepages.items():
        rc_r, rdata = gh_json(["api", f"repos/thippeswammy/{repo}"])
        if rc_r != 0 or not isinstance(rdata, dict):
            print(f"  [WARN] Could not read thippeswammy/{repo}: {rdata}")
            continue
        cur_hp = rdata.get("homepage") or ""
        if cur_hp != want_hp:
            print(f"  [DIFF] {repo}: homepage {cur_hp!r} -> {want_hp!r}")
            if apply_changes:
                rc_u, res_u = gh_json(
                    ["api", "-X", "PATCH", f"repos/thippeswammy/{repo}", "--input", "-"],
                    {"homepage": want_hp},
                )
                print(f"    [APPLIED] PATCH {repo} -> rc={rc_u}" + ("" if rc_u == 0 else f" ({res_u})"))
        else:
            print(f"  [OK] {repo}: homepage synced")

    print("\n=== GitHub Pinned Repositories Check ===")
    rc_q, qdata = gh_json([
        "api", "graphql", "-f",
        'query={ user(login: "thippeswammy") { pinnedItems(first: 6, types: REPOSITORY) { nodes { ... on Repository { name } } } } }',
    ])
    if rc_q == 0 and isinstance(qdata, dict):
        cur_pins = [n["name"] for n in qdata["data"]["user"]["pinnedItems"]["nodes"]]
        rec_pins = gh_cfg.get("recommended_pinned", [])
        print(f"  Current pinned:     {cur_pins}")
        print(f"  Recommended pinned: {rec_pins}")
        if set(cur_pins) != set(rec_pins):
            print("  [NOTE] GitHub's API does not expose pin mutation; update in github.com/thippeswammy -> 'Customize your pins'.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
