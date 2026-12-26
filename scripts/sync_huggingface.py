#!/usr/bin/env python3
"""Sync Hugging Face Static Portfolio Space & Curated Collections via official Hugging Face Hub API.

Reads canonical facts from thippeswammy.github.io/data/portfolio.json
and Hugging Face overrides from thippeswammy.github.io/data/platform_overrides.json.

Usage:
    python3 scripts/sync_huggingface.py --check
    python3 scripts/sync_huggingface.py --apply
"""
from __future__ import annotations

import argparse
import html
import json
import subprocess
import sys
import tempfile
import urllib.error
import urllib.request
from pathlib import Path

from portfolio_theme import get_svg_palette, resolve_default_theme

ROOT = Path(__file__).resolve().parent.parent
PORTFOLIO_ROOT = ROOT.parent / "thippeswammy.github.io"
PORTFOLIO_JSON = PORTFOLIO_ROOT / "data" / "portfolio.json"
OVERRIDES_JSON = PORTFOLIO_ROOT / "data" / "platform_overrides.json"
TOKEN_PATH = Path.home() / ".cache" / "huggingface" / "token"


def esc(s: str) -> str:
    return html.escape(str(s), quote=True)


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
title: Thippeswamy K.S. — AI, CV & Robotics Portfolio
emoji: 🤖
colorFrom: yellow
colorTo: red
sdk: static
pinned: true
short_description: Computer Vision, SLAM & Robotics portfolio & live demos
---

# Thippeswamy K.S. — Interactive Portfolio & Open Models Hub

Static HTML Space synced directly from [`portfolio.json`](https://github.com/thippeswammy/thippeswammy.github.io) showcasing open-source computer vision models, autonomous driving datasets, IEEE DISCOVER 2026 visual odometry research, and robotics software.
"""


def build_space_index_html(portfolio: dict, theme: str) -> str:
    t = get_svg_palette(theme, "dark")
    prof = portfolio["profile"]
    pub = portfolio["publication"]
    certs = portfolio.get("certifications") or []

    # Collect visible public projects cleanly (strictly honoring showProject != false)
    cards = []
    for part in portfolio.get("parts", []):
        for f in part.get("featured", []):
            if f.get("showProject") is False:
                continue
            cards.append({
                "cat": part["nav"],
                "title": f["title"],
                "desc": f.get("short") or f.get("tagline") or "",
                "tags": (f.get("tags") or [])[:5],
                "url": f"https://thippeswammy.github.io/?open=details#{f['id']}",
                "links": f.get("links") or [],
            })
        for g in part.get("groups", []):
            for it in g.get("items", []):
                if it.get("showProject") is False:
                    continue
                if it.get("private") and it.get("showProject") is not True:
                    continue
                slug = "".join(c if c.isalnum() else "-" for c in it["name"].lower()).strip("-")
                while "--" in slug:
                    slug = slug.replace("--", "-")
                links = []
                if it.get("url"):
                    links.append({"label": "GitHub", "url": it["url"]})
                if it.get("page"):
                    links.append({"label": "Docs", "url": it["page"]})
                for xl in it.get("extraLinks") or []:
                    links.append(xl)
                cards.append({
                    "cat": part["nav"],
                    "title": it["name"],
                    "desc": it.get("desc", ""),
                    "tags": [x.strip() for x in str(it.get("tech", "")).split("·") if x.strip()][:5],
                    "url": f"https://thippeswammy.github.io/?open=details#repo-{slug}",
                    "links": links,
                })

    hf_items = [
        ("Model", "Thippeswammy/adas-indian-road-yolov8l-seg", "YOLOv8l-Seg drivable-region segmentation trained on Indian road traffic.", "https://huggingface.co/Thippeswammy/adas-indian-road-yolov8l-seg"),
        ("Dataset", "Thippeswammy/adas-indian-road-dataset", "45,000+ annotated frames (389K+ augmented) from 40 Indian road videos.", "https://huggingface.co/datasets/Thippeswammy/adas-indian-road-dataset"),
        ("Dataset", "SDVLab/GITAM-Campus-AV", "6-sensor campus autonomous vehicle benchmark with ~1.2 cm RTK-GNSS ground truth (IEEE DISCOVER 2026).", "https://huggingface.co/datasets/SDVLab/GITAM-Campus-AV"),
        ("Model", "Thippeswammy/InfratrackAdas", "Public FP16 ONNX perception & depth demo models for InfraStructer.", "https://huggingface.co/Thippeswammy/InfratrackAdas"),
    ]

    hf_cards_html = "".join(
        f'''<a class="card hf-card" href="{esc(url)}" target="_blank" rel="noopener">
          <div class="row-top"><span class="badge">{esc(kind)}</span><span class="ext">↗</span></div>
          <h3>{esc(name)}</h3>
          <p>{esc(desc)}</p>
        </a>'''
        for kind, name, desc, url in hf_items
    )

    proj_cards_html = "".join(
        f'''<article class="card proj-card" data-cat="{esc(c['cat'])}">
          <div class="row-top"><span class="badge">{esc(c['cat'])}</span></div>
          <h3><a href="{esc(c['url'])}" target="_blank" rel="noopener">{esc(c['title'])} ↗</a></h3>
          <p>{esc(c['desc'])}</p>
          <div class="tags">{"".join(f'<span>{esc(tg)}</span>' for tg in c['tags'])}</div>
          <div class="links">{"".join(f'<a href="{esc(l["url"])}" target="_blank" rel="noopener">{esc(l["label"])} ↗</a>' for l in c["links"][:3])}</div>
        </article>'''
        for c in cards[:12]
    )

    certs_html = "".join(
        f'''<div class="cert-pill">
          <b>{esc(c['title'])}</b>
          <span>{esc(c['issuer'])}{(' · ' + esc(c['issued'])) if c.get('issued') else ''}</span>
          <div class="links">
            <a href="{esc(c['verifyUrl'])}" target="_blank" rel="noopener">Verify ↗</a>
            {f'<a href="{esc(c["repoUrl"])}" target="_blank" rel="noopener">Repo ↗</a>' if c.get('repoUrl') else ''}
          </div>
        </div>'''
        for c in certs
    )

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>{esc(prof['name'])} — AI, Computer Vision &amp; Robotics Portfolio</title>
  <style>
    :root {{
      --bg: {t['bg']}; --bg2: {t['bg2']}; --card: {t['card']};
      --border: {t['border_hex']}; --border-hi: {t['border_hi']};
      --text: {t['text']}; --text2: {t['text2']}; --muted: {t['muted']};
      --accent: {t['accent']}; --accent2: {t['accent2']}; --tag: {t['tag_text']};
    }}
    * {{ box-sizing: border-box; margin: 0; padding: 0; }}
    body {{
      font-family: -apple-system, BlinkMacSystemFont, 'Inter', 'Segoe UI', Roboto, sans-serif;
      background: radial-gradient(circle at 85% 8%, {t['accent']}1c, transparent 38%), linear-gradient(180deg, var(--bg), var(--bg2));
      color: var(--text); line-height: 1.55; padding: 28px 20px 56px;
    }}
    .wrap {{ max-width: 1080px; margin: 0 auto; }}
    .hero {{
      background: rgba(11, 14, 30, 0.88); border: 1px solid var(--border-hi); border-radius: 22px;
      padding: 34px 36px; position: relative; overflow: hidden;
    }}
    .hero::before {{ content: ""; position: absolute; top: 0; left: 0; right: 0; height: 4px; background: linear-gradient(90deg, var(--accent), var(--accent2)); }}
    .eyebrow {{ font-size: 12.5px; letter-spacing: .14em; text-transform: uppercase; color: var(--tag); font-weight: 700; font-family: ui-monospace, monospace; }}
    h1 {{ font-size: clamp(26px, 4vw, 40px); font-weight: 800; margin-top: 10px; line-height: 1.12; }}
    h1 span {{ background: linear-gradient(90deg, var(--accent), var(--accent2)); -webkit-background-clip: text; -webkit-text-fill-color: transparent; }}
    .lead {{ color: var(--text2); margin-top: 12px; max-width: 780px; font-size: 15.5px; }}
    .btns {{ display: flex; flex-wrap: wrap; gap: 10px; margin-top: 20px; }}
    .btn {{
      display: inline-flex; align-items: center; gap: 7px; padding: 9px 16px; border-radius: 999px;
      text-decoration: none; font-size: 13.5px; font-weight: 600; color: var(--text);
      background: rgba(255,255,255,0.05); border: 1px solid var(--border-hi); transition: .2s;
    }}
    .btn:hover {{ border-color: var(--accent); transform: translateY(-1px); }}
    .btn.primary {{ background: linear-gradient(90deg, var(--accent), var(--accent2)); color: #090b16; border: 0; }}
    .reel {{ margin-top: 22px; border-radius: 16px; overflow: hidden; border: 1px solid var(--border); display: block; }}
    .reel img {{ width: 100%; display: block; }}
    section {{ margin-top: 34px; }}
    .sec-head {{ display: flex; justify-content: space-between; align-items: baseline; flex-wrap: wrap; gap: 10px; margin-bottom: 14px; }}
    h2 {{ font-size: 21px; font-weight: 800; }}
    .tabs {{ display: flex; gap: 8px; flex-wrap: wrap; }}
    .tab {{
      padding: 6px 13px; border-radius: 999px; font-size: 12.5px; font-weight: 600; cursor: pointer;
      background: rgba(255,255,255,0.04); border: 1px solid var(--border); color: var(--muted);
    }}
    .tab.active, .tab:hover {{ color: #fff; border-color: var(--accent); background: {t['accent']}22; }}
    .grid {{ display: grid; grid-template-columns: repeat(auto-fill, minmax(290px, 1fr)); gap: 14px; }}
    .card {{
      background: rgba(11, 14, 30, 0.85); border: 1px solid var(--border); border-radius: 16px;
      padding: 18px; display: flex; flex-direction: column; gap: 9px; text-decoration: none; color: inherit; transition: .2s;
    }}
    .card:hover {{ border-color: var(--accent); transform: translateY(-2px); }}
    .row-top {{ display: flex; justify-content: space-between; align-items: center; }}
    .badge {{ font-size: 11px; font-family: ui-monospace, monospace; padding: 3px 9px; border-radius: 999px; background: {t['accent']}1f; border: 1px solid {t['accent']}55; color: var(--tag); }}
    .ext {{ color: var(--muted); font-size: 14px; }}
    .card h3 {{ font-size: 15.5px; font-weight: 700; line-height: 1.3; }}
    .card h3 a {{ color: var(--text); text-decoration: none; }}
    .card h3 a:hover {{ color: var(--tag); }}
    .card p {{ font-size: 13.4px; color: var(--text2); display: -webkit-box; -webkit-line-clamp: 3; -webkit-box-orient: vertical; overflow: hidden; }}
    .tags {{ display: flex; flex-wrap: wrap; gap: 6px; margin-top: 2px; }}
    .tags span {{ font-size: 11px; font-family: ui-monospace, monospace; color: var(--muted); background: rgba(255,255,255,0.04); border: 1px solid var(--border); padding: 2px 8px; border-radius: 7px; }}
    .links {{ display: flex; flex-wrap: wrap; gap: 8px; margin-top: auto; padding-top: 8px; border-top: 1px solid rgba(255,255,255,0.05); }}
    .links a {{ font-size: 12px; font-weight: 600; color: var(--tag); text-decoration: none; }}
    .links a:hover {{ text-decoration: underline; }}
    .pub {{ background: rgba(11, 14, 30, 0.85); border: 1px solid var(--border-hi); border-radius: 16px; padding: 20px 22px; }}
    .pub p {{ color: var(--text2); font-size: 13.8px; margin-top: 8px; }}
    details.certs {{ background: rgba(11, 14, 30, 0.85); border: 1px solid var(--border-hi); border-radius: 16px; padding: 16px 20px; }}
    details.certs summary {{ cursor: pointer; font-weight: 700; font-size: 16px; color: var(--text); list-style: none; display: flex; justify-content: space-between; align-items: center; }}
    .cert-grid {{ display: grid; grid-template-columns: repeat(auto-fill, minmax(260px, 1fr)); gap: 10px; margin-top: 14px; }}
    .cert-pill {{ padding: 12px 14px; border-radius: 12px; background: rgba(255,255,255,0.03); border: 1px solid var(--border); display: flex; flex-direction: column; gap: 4px; }}
    .cert-pill b {{ font-size: 13.5px; }}
    .cert-pill span {{ font-size: 12px; color: var(--muted); }}
    footer {{ margin-top: 38px; text-align: center; font-size: 12.8px; color: var(--muted); }}
    footer a {{ color: var(--tag); text-decoration: none; }}
  </style>
</head>
<body>
  <div class="wrap">
    <header class="hero">
      <div class="eyebrow">{esc(prof['eyebrow'])}</div>
      <h1>{esc(prof['name'])} — <span>{esc(prof['role'])}</span></h1>
      <p class="lead">Junior Robotics Engineer at Virya Autonomous Technologies · Published IEEE DISCOVER 2026 author · Building real-time computer vision, SLAM, visual odometry, sensor fusion, and open datasets &amp; tools in C++17, PyTorch, TensorRT, and ROS 2.</p>
      <div class="btns">
        <a class="btn primary" href="https://thippeswammy.github.io/" target="_blank" rel="noopener">Full Interactive Portfolio ↗</a>
        <a class="btn" href="https://thippeswammy.github.io/showreel.html" target="_blank" rel="noopener">Interactive Showreel ▶</a>
        <a class="btn" href="{esc(prof['github'])}" target="_blank" rel="noopener">GitHub ↗</a>
        <a class="btn" href="{esc(prof['linkedin'])}" target="_blank" rel="noopener">LinkedIn ↗</a>
        <a class="btn" href="https://thippeswammy.github.io/{esc(prof['resume'])}" target="_blank" rel="noopener">Resume PDF ↗</a>
      </div>
      <a class="reel" href="https://thippeswammy.github.io/showreel.html" target="_blank" rel="noopener" title="Click to open full interactive showreel">
        <img src="https://raw.githubusercontent.com/thippeswammy/thippeswammy/main/assets/clips/rolling_showcase.webp" alt="Rolling showcase across AI, Computer Vision, SLAM, and Robotics demos">
      </a>
    </header>

    <section>
      <div class="sec-head"><h2>Open Models &amp; Datasets on Hugging Face</h2></div>
      <div class="grid">{hf_cards_html}</div>
    </section>

    <section>
      <div class="sec-head">
        <h2>Selected Projects &amp; Open Source</h2>
        <div class="tabs">
          <button class="tab active" data-filter="all">All</button>
          <button class="tab" data-filter="CV &amp; ML">CV &amp; ML</button>
          <button class="tab" data-filter="Robotics">Robotics &amp; SLAM</button>
        </div>
      </div>
      <div class="grid" id="proj-grid">{proj_cards_html}</div>
    </section>

    <section>
      <div class="sec-head"><h2>Published Research</h2></div>
      <div class="pub">
        <span class="badge">{esc(pub['venue'])}</span>
        <h3 style="margin-top:8px"><a href="{esc(pub['url'])}" target="_blank" rel="noopener" style="color:var(--text);text-decoration:none">{esc(pub['title'])} ↗</a></h3>
        <p>{esc(pub['abstract'])}</p>
        <div class="links" style="margin-top:12px">
          <a href="{esc(pub['url'])}" target="_blank" rel="noopener">IEEE Xplore ↗</a>
          <a href="https://github.com/thippeswammy/Comparative-Visual-Odometry" target="_blank" rel="noopener">Paper Codebase ↗</a>
          <a href="https://huggingface.co/datasets/SDVLab/GITAM-Campus-AV" target="_blank" rel="noopener">HF Dataset (SDVLab) ↗</a>
        </div>
      </div>
    </section>

    <section>
      <details class="certs">
        <summary><span>Licenses &amp; Certifications ({len(certs)} verified)</span><span class="badge">Expand ▾</span></summary>
        <div class="cert-grid">{certs_html}</div>
      </details>
    </section>

    <footer>
      Synced from <a href="https://thippeswammy.github.io/" target="_blank" rel="noopener">thippeswammy.github.io</a> ·
      <a href="{esc(prof['github'])}" target="_blank" rel="noopener">GitHub</a> ·
      <a href="{esc(prof['huggingface'])}" target="_blank" rel="noopener">Hugging Face</a> ·
      <a href="{esc(prof['linkedin'])}" target="_blank" rel="noopener">LinkedIn</a>
    </footer>
  </div>
  <script>
    document.querySelectorAll('.tab').forEach(btn => {{
      btn.addEventListener('click', () => {{
        document.querySelectorAll('.tab').forEach(b => b.classList.remove('active'));
        btn.classList.add('active');
        const f = btn.dataset.filter;
        document.querySelectorAll('.proj-card').forEach(c => {{
          c.style.display = (f === 'all' || c.dataset.cat === f) ? '' : 'none';
        }});
      }});
    }});
  </script>
</body>
</html>"""


def sync_static_space(space_id: str, portfolio: dict, theme: str, token: str, apply_changes: bool) -> None:
    print(f"=== Hugging Face Static Space: {space_id} ===")
    rc, info = hf_api("GET", f"/api/spaces/{space_id}", token)
    exists = rc == 200
    print(f"  Space exists: {exists} (HTTP {rc})")
    if not apply_changes:
        return

    if not exists:
        ns, name = space_id.split("/", 1)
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

    # Upload README.md & index.html via `hf upload` (clean, authenticated, zero credential leakage in git remote)
    with tempfile.TemporaryDirectory() as td:
        d = Path(td)
        (d / "README.md").write_text(build_space_readme(), encoding="utf-8")
        (d / "index.html").write_text(build_space_index_html(portfolio, theme), encoding="utf-8")
        p = subprocess.run(
            ["hf", "upload", space_id, str(d), ".", "--repo-type", "space", "--commit-message", "Sync static portfolio Space from portfolio.json"],
            text=True,
            capture_output=True,
        )
        print(f"  Uploaded Space files -> rc={p.returncode}")
        if p.returncode != 0:
            print(f"  stderr: {p.stderr.strip()}", file=sys.stderr)


def sync_collections(username: str, collections_cfg: list[dict], excluded: set[str], token: str, apply_changes: bool) -> None:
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
                print(f"    [OK] Item present: {it['type']}:{it['id']}")
                continue
            rc_i, res_i = hf_api("POST", f"/api/collections/{slug}/items", token, {
                "item": {"id": it["id"], "type": it["type"]},
                "note": it.get("note", ""),
            })
            print(f"    Added {it['type']}:{it['id']} -> HTTP {rc_i}" + ("" if rc_i in (200, 201) else f" ({res_i})"))


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--apply", action="store_true", help="Create/update Space and Collections via official HF API")
    ap.add_argument("--check", action="store_true", help="Audit drift only")
    args = ap.parse_args()

    token = load_token()
    portfolio = json.loads(PORTFOLIO_JSON.read_text(encoding="utf-8"))
    overrides = json.loads(OVERRIDES_JSON.read_text(encoding="utf-8"))
    hf_cfg = overrides["huggingface"]
    theme = resolve_default_theme()

    sync_static_space(hf_cfg["static_portfolio_space"], portfolio, theme, token, args.apply)
    sync_collections(
        hf_cfg["username"],
        hf_cfg.get("collections", []),
        set(hf_cfg.get("excluded_repos", [])),
        token,
        args.apply,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
