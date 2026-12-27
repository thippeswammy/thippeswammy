#!/usr/bin/env python3
"""Sync Hugging Face Hub live metadata (`data/hf_live.json`), Collections, and the unified Portfolio Static Space.

ZERO duplicate HTML/CSS/JS:
  - Pulls live Hugging Face models, datasets, downloads, likes, and collections via the official HF API
    and writes `thippeswammy.github.io/data/hf_live.json` (rendered by `assets/js/hf-hub.js` + `assets/css/hf-hub.css`
    using 100% of your existing portfolio themes & layout).
  - Mirrors the exact public `thippeswammy.github.io` site (`index.html`, `showreel.html`, `explorer.html`,
    `assets/`, `data/`) directly to `https://huggingface.co/spaces/Thippeswammy/portfolio` (`sdk: static`, `pinned: true`)
    so GitHub Pages and Hugging Face Spaces share one single codebase, design system, 4-theme switcher,
    interactive showreel, and live HF Hub matrix.

Usage:
    python3 scripts/sync_huggingface.py --check
    python3 scripts/sync_huggingface.py --apply
"""
from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
import tempfile
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PORTFOLIO_ROOT = ROOT.parent / "thippeswammy.github.io"
PORTFOLIO_JSON = PORTFOLIO_ROOT / "data" / "portfolio.json"
OVERRIDES_JSON = PORTFOLIO_ROOT / "data" / "platform_overrides.json"
HF_LIVE_JSON = PORTFOLIO_ROOT / "data" / "hf_live.json"
TOKEN_PATH = Path.home() / ".cache" / "huggingface" / "token"

# Rich human summaries, portfolio anchors, and quick CLI/Python snippets for each public HF repo
REPO_ENRICHMENT = {
    "Thippeswammy/adas-indian-road-yolov8l-seg": {
        "summary": "Fine-tuned YOLOv8l-Seg drivable-region segmentation trained on Indian road traffic with SLIC mask refinement.",
        "portfolioAnchor": "#adas-indian-roads",
        "snippet": "hf download Thippeswammy/adas-indian-road-yolov8l-seg",
    },
    "Thippeswammy/adas-indian-road-dataset": {
        "summary": "45,000+ annotated frames (389K+ augmented) from 40 Indian road videos with paired segmentation masks.",
        "portfolioAnchor": "#adas-indian-roads",
        "snippet": "hf download Thippeswammy/adas-indian-road-dataset --repo-type dataset",
    },
    "SDVLab/GITAM-Campus-AV": {
        "summary": "6-sensor campus autonomous vehicle benchmark (RealSense, Velodyne VLP-16, SICK LiDARs, CAN, ~1.2 cm RTK-GNSS GT) for IEEE DISCOVER 2026.",
        "portfolioAnchor": "#repo-gitam-campus-av",
        "snippet": "hf download SDVLab/GITAM-Campus-AV --repo-type dataset",
    },
    "Thippeswammy/InfratrackAdas": {
        "summary": "Public FP16 ONNX perception & metric depth demo models (Depth Anything 3, YOLOv8, SegFormer, MARS re-ID) for InfraStructer.",
        "portfolioAnchor": "#infrastructer",
        "snippet": "hf download Thippeswammy/InfratrackAdas",
    },
}


def load_token() -> str:
    if not TOKEN_PATH.exists():
        raise RuntimeError(f"Hugging Face token not found at {TOKEN_PATH}. Run `hf auth login`.")
    return TOKEN_PATH.read_text(encoding="utf-8").strip()


def hf_api(method: str, path: str, token: str, payload: dict | None = None) -> tuple[int, dict | list | str]:
    url = f"https://huggingface.co{path}"
    headers = {"Authorization": f"Bearer {token}"}
    data = None
    if payload is not None:
        headers["Content-Type"] = "application/json"
        data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            raw = resp.read().decode("utf-8", "replace")
            try:
                return resp.status, json.loads(raw) if raw else {}
            except json.JSONDecodeError:
                return resp.status, raw
    except urllib.error.HTTPError as e:
        raw = e.read().decode("utf-8", "replace")
        try:
            return e.code, json.loads(raw)
        except Exception:
            return e.code, raw


def build_space_readme() -> str:
    return """---
title: Thippeswamy K S — AI, CV & Robotics Portfolio
emoji: 🤖
colorFrom: yellow
colorTo: red
sdk: static
pinned: true
short_description: Computer Vision, SLAM & Robotics portfolio & live demos
---

# Thippeswamy K S — Unified Portfolio & Hugging Face Hub

Mirrored directly from [`thippeswammy.github.io`](https://thippeswammy.github.io/) using one shared codebase, theme system, interactive showreel, and live Hugging Face Hub matrix.
"""


def sync_collections(username: str, collections_cfg: list[dict], excluded: set[str], token: str, apply_changes: bool) -> list[dict]:
    print("\n=== Hugging Face Collections ===")
    rc, existing = hf_api("GET", f"/api/collections?owner={username}", token)
    existing_list = existing if rc == 200 and isinstance(existing, list) else []
    by_title = {c.get("title"): c for c in existing_list}
    print(f"  Existing collections ({len(existing_list)}): {list(by_title.keys())}")

    for col in collections_cfg:
        title = col["title"]
        desc = col["description"]
        items = [it for it in col["items"] if it["id"] not in excluded]
        cur = by_title.get(title)
        if not cur:
            print(f"  [DIFF] Missing collection: {title!r} ({len(items)} items)")
            if not apply_changes:
                continue
            rc_c, created = hf_api("POST", "/api/collections", token, {
                "title": title,
                "namespace": username,
                "description": desc,
                "private": False,
            })
            print(f"    Created collection -> HTTP {rc_c}")
            if rc_c not in (200, 201) or not isinstance(created, dict):
                print(f"    ERROR: {created}", file=sys.stderr)
                continue
            cur = created
        else:
            print(f"  [OK] Collection exists: {title!r} (slug={cur.get('slug')})")

        slug = cur.get("slug")
        if not slug or not apply_changes:
            continue
        existing_ids = {(it.get("id"), it.get("type")) for it in (cur.get("items") or [])}
        for it in items:
            key = (it["id"], it["type"])
            if key in existing_ids:
                continue
            rc_i, res_i = hf_api("POST", f"/api/collections/{slug}/items", token, {
                "item": {"id": it["id"], "type": it["type"]},
                "note": it.get("note", ""),
            })
            print(f"    Added {it['type']}:{it['id']} -> HTTP {rc_i}" + ("" if rc_i in (200, 201) else f" ({res_i})"))

    # Re-fetch fresh collections for data/hf_live.json
    rc2, fresh = hf_api("GET", f"/api/collections?owner={username}", token)
    return fresh if rc2 == 200 and isinstance(fresh, list) else existing_list


def fetch_and_write_hf_live(username: str, space_id: str, excluded: set[str], raw_collections: list[dict], token: str) -> dict:
    print("\n=== Fetching Live Hugging Face Hub Matrix -> data/hf_live.json ===")
    repo_targets = [
        ("model", "Thippeswammy/adas-indian-road-yolov8l-seg"),
        ("dataset", "Thippeswammy/adas-indian-road-dataset"),
        ("dataset", "SDVLab/GITAM-Campus-AV"),
        ("model", "Thippeswammy/InfratrackAdas"),
    ]
    repos_out = []
    total_dl = 0
    total_likes = 0
    model_cnt = 0
    ds_cnt = 0

    for kind, rid in repo_targets:
        if rid in excluded:
            continue
        api_kind = "datasets" if kind == "dataset" else "models"
        rc, info = hf_api("GET", f"/api/{api_kind}/{rid}", token)
        if rc != 200 or not isinstance(info, dict):
            print(f"  [WARN] Failed to fetch {kind}:{rid} (HTTP {rc})")
            continue
        dl = int(info.get("downloads") or 0)
        likes = int(info.get("likes") or 0)
        total_dl += dl
        total_likes += likes
        if kind == "dataset":
            ds_cnt += 1
        else:
            model_cnt += 1

        card = info.get("cardData") or {}
        raw_tags = [
            t for t in (info.get("tags") or [])
            if isinstance(t, str) and not t.startswith(("license:", "region:", "language:", "size_categories:", "task_categories:", "arxiv:", "dataset:"))
        ]
        enrich = REPO_ENRICHMENT.get(rid, {})
        url = f"https://huggingface.co/datasets/{rid}" if kind == "dataset" else f"https://huggingface.co/{rid}"
        repos_out.append({
            "id": rid,
            "kind": kind,
            "url": url,
            "downloads": dl,
            "likes": likes,
            "pipelineTag": info.get("pipeline_tag") or (card.get("task_categories", [None])[0] if isinstance(card.get("task_categories"), list) and card.get("task_categories") else None),
            "license": card.get("license") if isinstance(card.get("license"), str) else None,
            "tags": raw_tags[:6],
            "lastModified": info.get("lastModified"),
            "summary": enrich.get("summary", ""),
            "portfolioAnchor": enrich.get("portfolioAnchor", ""),
            "snippet": enrich.get("snippet", ""),
        })

    cols_out = []
    for c in raw_collections:
        slug = c.get("slug", "")
        c_items = []
        for it in (c.get("items") or []):
            iid = it.get("id", "")
            if iid in excluded:
                continue
            itype = it.get("type", "model")
            if itype == "dataset":
                iurl = f"https://huggingface.co/datasets/{iid}"
            elif itype == "space":
                iurl = f"https://huggingface.co/spaces/{iid}"
            else:
                iurl = f"https://huggingface.co/{iid}"
            c_items.append({"id": iid, "type": itype, "url": iurl})
        cols_out.append({
            "slug": slug,
            "title": c.get("title", ""),
            "description": c.get("description", ""),
            "url": f"https://huggingface.co/collections/{slug}",
            "items": c_items,
        })

    hf_live = {
        "updatedAt": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "username": username,
        "spaceUrl": f"https://huggingface.co/spaces/{space_id}",
        "summary": {
            "models": model_cnt,
            "datasets": ds_cnt,
            "spaces": 1,
            "collections": len(cols_out),
            "downloads": total_dl,
            "likes": total_likes,
        },
        "repos": repos_out,
        "collections": cols_out,
    }
    HF_LIVE_JSON.write_text(json.dumps(hf_live, indent=2) + "\n", encoding="utf-8")
    print(f"  Wrote {HF_LIVE_JSON} ({len(repos_out)} repos, {len(cols_out)} collections, downloads={total_dl}, likes={total_likes})")
    return hf_live


def sync_unified_static_space(space_id: str, token: str, apply_changes: bool) -> None:
    """Mirror exact public thippeswammy.github.io files into the Hugging Face Static Space (zero duplicate code)."""
    print(f"\n=== Hugging Face Unified Static Space: {space_id} ===")
    rc, _ = hf_api("GET", f"/api/spaces/{space_id}", token)
    exists = rc == 200
    print(f"  Space exists: {exists} (HTTP {rc})")
    if not apply_changes:
        return

    if not exists:
        _, name = space_id.split("/", 1)
        rc_c, res_c = hf_api("POST", "/api/repos/create", token, {
            "type": "space",
            "name": name,
            "organization": None,
            "sdk": "static",
            "private": False,
        })
        print(f"  Created Space {space_id}: HTTP {rc_c}")
        if rc_c not in (200, 201, 409):
            print(f"  ERROR creating space: {res_c}", file=sys.stderr)
            return

    # Stage ONLY clean public portfolio files + explicitly opted-in private showcase media (strictly excluding platform_overrides.json, explorer.html, temp/, .git/, script/)
    public_files = ["index.html", "showreel.html", "sw.js", ".nojekyll"]
    public_dirs = ["assets", "data", "f", "p", "s"]
    portfolio = json.loads(PORTFOLIO_JSON.read_text(encoding="utf-8"))
    opted_in_private_slugs: set[str] = set()

    def _scan_opted_in(obj: dict):
        if not obj or obj.get("showProject") is False or obj.get("hidden") is True:
            return
        vis = obj.get("visibility")
        if isinstance(vis, dict) and vis.get("showProject") is False:
            return
        sd = vis.get("showDemo") if (isinstance(vis, dict) and isinstance(vis.get("showDemo"), bool)) else obj.get("showDemo")
        is_priv = bool(obj.get("private") or (isinstance(obj.get("status"), dict) and obj["status"].get("kind") == "private"))
        if is_priv and sd is True:
            rk = obj.get("repo") or obj.get("name")
            if rk:
                opted_in_private_slugs.add(rk.replace("/", "__"))

    for part in portfolio.get("parts", []):
        for f in part.get("featured", []):
            _scan_opted_in(f)
        for g in part.get("groups", []):
            for it in g.get("items", []):
                _scan_opted_in(it)
    for g in (portfolio.get("more_work") or {}).get("groups", []):
        for it in g.get("items", []):
            _scan_opted_in(it)

    with tempfile.TemporaryDirectory() as td:
        stage = Path(td)
        (stage / "README.md").write_text(build_space_readme(), encoding="utf-8")
        for fn in public_files:
            src = PORTFOLIO_ROOT / fn
            if src.exists():
                shutil.copy2(src, stage / fn)
        for dn in public_dirs:
            src_d = PORTFOLIO_ROOT / dn
            if src_d.exists():
                shutil.copytree(src_d, stage / dn, ignore=shutil.ignore_patterns(".DS_Store", "*.tmp", "platform_overrides.json"))
        # Mirror explicitly opted-in private showcase media (e.g. semantic-robot-perception) so HF Space has zero 404s
        for pslug in sorted(opted_in_private_slugs):
            src_m = PORTFOLIO_ROOT / "media" / "private" / pslug
            if src_m.exists():
                dst_m = stage / "media" / "private" / pslug
                dst_m.parent.mkdir(parents=True, exist_ok=True)
                shutil.copytree(src_m, dst_m, ignore=shutil.ignore_patterns(".DS_Store", "*.tmp"))
                print(f"  Staged opted-in private media for HF Space: media/private/{pslug}")
        # Verify zero broken relative media references in staged data/github_live.json
        staged_live = stage / "data" / "github_live.json"
        if staged_live.exists():
            live_doc = json.loads(staged_live.read_text(encoding="utf-8"))
            missing_media = []
            for rk, rv in (live_doc.get("repos") or {}).items():
                for d in rv.get("demos") or []:
                    for mk in ("src", "poster", "fullUrl"):
                        mv = d.get(mk) or ""
                        if mv and not mv.startswith(("http://", "https://")) and not (stage / mv).exists():
                            missing_media.append((rk, mk, mv))
            if missing_media:
                raise RuntimeError(f"Aborted HF Space upload — missing staged relative media: {missing_media}")
        p = subprocess.run(
            [
                "hf", "upload", space_id, str(stage), ".",
                "--repo-type", "space",
                "--delete", "*",
                "--commit-message", "Sync unified portfolio codebase & live HF Hub matrix from thippeswammy.github.io",
            ],
            text=True,
            capture_output=True,
        )
        print(f"  Uploaded unified portfolio Space -> rc={p.returncode}")
        if p.returncode != 0:
            print(f"  stderr: {p.stderr.strip()}", file=sys.stderr)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--apply", action="store_true", help="Sync HF Collections, write data/hf_live.json, and deploy unified HF Space")
    ap.add_argument("--check", action="store_true", help="Audit drift & refresh local data/hf_live.json only")
    args = ap.parse_args()

    token = load_token()
    overrides = json.loads(OVERRIDES_JSON.read_text(encoding="utf-8"))
    hf_cfg = overrides["huggingface"]
    excluded = set(hf_cfg.get("excluded_repos", []))
    space_id = hf_cfg["static_portfolio_space"]
    username = hf_cfg["username"]

    cols = sync_collections(username, hf_cfg.get("collections", []), excluded, token, args.apply)
    fetch_and_write_hf_live(username, space_id, excluded, cols, token)
    sync_unified_static_space(space_id, token, args.apply)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
