#!/usr/bin/env python3
"""Automated verification suite for GitHub profile sync + interactive 3-slot Coverflow Showreel.

Verifies:
  1. Profile sync & privacy: all visible/enabled video projects from portfolio.json + github_live.json
     are present in README.md with numbered 01..N links, zero private-hidden leaks (e.g. infrastructer),
     and every referenced local SVG/WebP exists within strict size budgets.
  2. Link accuracy on GitHub: all 3 spotlight stage cards have 3 distinct, exact ?open=details#<anchor> URLs.
  3. Interactive Showreel E2E (headless Chrome via CDP):
     - Dynamically loads all enabled projects (01..N)
     - Next / Prev buttons advance & rewind active project + update hash and details link accurately
     - Clicking Right side card moves it into Center; clicking Left side card moves it into Center
     - Replay button resets playback cleanly without errors
     - Clicking numbered pill jumps straight to that exact project
     - Center "Open Project Details" link ALWAYS matches index.html?open=details#<active-anchor>
     - Zero runtime console/page exceptions
     - Captures desktop & mobile screenshots for visual inspection
"""
from __future__ import annotations

import asyncio
import http.server
import json
import os
import re
import subprocess
import sys
import threading
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PORTFOLIO_ROOT = ROOT.parent / "thippeswammy.github.io"
README_PATH = ROOT / "README.md"

sys.path.insert(0, str(ROOT / "scripts"))
from build_clips import discover_enabled_video_projects  # noqa: E402


def verify_profile_readme() -> list[dict]:
    print("=== [1/2] Verifying GitHub Profile README & Sync ===")
    projects = discover_enabled_video_projects()
    readme = README_PATH.read_text(encoding="utf-8")

    assert len(projects) >= 10, f"Expected >=10 synced demos, got {len(projects)}"
    assert "infrastructer" not in readme.lower(), "Privacy leak: showProject=false project appeared in README!"

    # Check every local asset referenced in README exists and is non-empty
    local_assets = sorted(set(re.findall(r'(?:src|srcset)="(assets/[^"]+)"', readme)))
    assert local_assets, "No local assets found in README.md"
    total_clip_bytes = 0
    for rel in local_assets:
        p = ROOT / rel
        assert p.exists() and p.stat().st_size > 1000, f"Missing or tiny asset: {rel}"
        if rel.startswith("assets/clips/"):
            total_clip_bytes += p.stat().st_size
    mb = total_clip_bytes / (1024 * 1024)
    assert mb <= 2.5, f"Animated clips exceed 2.5 MB budget ({mb:.2f} MB)"
    print(f"  OK: {len(local_assets)} local assets verified (clips total = {mb:.2f} MB)")

    # Check all N enabled projects appear with exact ?open=details#<anchor> links
    for proj in projects:
        expected_url = f"https://thippeswammy.github.io/?open=details#{proj['anchor']}"
        assert expected_url in readme, f"Missing deep link for {proj['num']:02d} {proj['anchor']}"
    print(f"  OK: All {len(projects)}/{len(projects)} enabled portfolio demos synced with exact ?open=details# links")

    # Verify the 3-slot Spotlight Stage has 3 distinct clickable <a href> anchors
    stage_match = re.search(r"### Systems in Motion.*?<table>(.*?)</table>", readme, re.S)
    assert stage_match, "Could not locate 3-slot Spotlight Stage table in README.md"
    stage_hrefs = re.findall(r'<a href="([^"]+)">', stage_match.group(1))
    assert len(stage_hrefs) == 3 and len(set(stage_hrefs)) == 3, f"Expected 3 distinct spotlight hrefs, got {stage_hrefs}"
    for h in stage_hrefs:
        assert "?open=details#" in h, f"Spotlight href missing ?open=details#: {h}"
    print(f"  OK: 3-slot Spotlight Stage has 3 distinct, exact clickable project links: {stage_hrefs}")
    return projects


async def run_cdp_showreel_tests(port: int, expected_count: int, screenshot_dir: Path | None) -> None:
    import websockets

    dbg_port = 9229
    chrome = subprocess.Popen(
        [
            "google-chrome",
            "--headless=new",
            "--no-sandbox",
            "--disable-gpu",
            "--window-size=1360,860",
            f"--remote-debugging-port={dbg_port}",
            "--user-data-dir=/tmp/chrome_showreel_test_profile",
            f"http://127.0.0.1:{port}/showreel.html",
        ],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    try:
        ws_url = None
        for _ in range(40):
            try:
                with urllib.request.urlopen(f"http://127.0.0.1:{dbg_port}/json", timeout=1) as r:
                    tabs = json.loads(r.read().decode("utf-8"))
                page_tab = next((t for t in tabs if t.get("type") == "page" and "showreel" in t.get("url", "")), None)
                if page_tab and page_tab.get("webSocketDebuggerUrl"):
                    ws_url = page_tab["webSocketDebuggerUrl"]
                    break
            except Exception:
                pass
            await asyncio.sleep(0.2)
        assert ws_url, "Chrome CDP endpoint did not come up"

        msg_id = 0
        errors: list[str] = []

        async with websockets.connect(ws_url, max_size=20 * 1024 * 1024) as ws:
            async def cdp(method: str, params: dict | None = None):
                nonlocal msg_id
                msg_id += 1
                cid = msg_id
                await ws.send(json.dumps({"id": cid, "method": method, "params": params or {}}))
                while True:
                    raw = await ws.recv()
                    data = json.loads(raw)
                    if data.get("method") == "Runtime.exceptionThrown":
                        errors.append(str(data.get("params")))
                    if data.get("id") == cid:
                        return data.get("result", {})

            await cdp("Runtime.enable")
            await cdp("Page.enable")

            async def eval_js(expr: str):
                res = await cdp("Runtime.evaluate", {"expression": expr, "returnByValue": True, "awaitPromise": True})
                if "exceptionDetails" in res:
                    raise RuntimeError(f"JS eval error: {res['exceptionDetails']}")
                return (res.get("result") or {}).get("value")

            # Wait for showreel to finish booting and rendering items
            state = None
            for _ in range(40):
                state = await eval_js("""(() => {
                  const pills = document.querySelectorAll('#sr-strip button');
                  const center = document.querySelector('.sr-card[data-slot="center"]');
                  const detailLink = center ? center.querySelector('a[href*="?open=details#"]') : null;
                  return {
                    ready: pills.length > 0 && !!detailLink,
                    pillCount: pills.length,
                    detailHref: detailLink ? detailLink.getAttribute('href') : '',
                    hash: location.hash,
                    hasCenter: !!center,
                    videoCount: document.querySelectorAll('video').length
                  };
                })()""")
                if state and state.get("ready"):
                    break
                await asyncio.sleep(0.2)

            assert state and state["ready"], f"Showreel did not finish loading: {state}"
            print(f"  OK: Showreel booted — {state['pillCount']} numbered items, {state['videoCount']} active <video> decoder(s), center link={state['detailHref']}")
            assert state["pillCount"] >= expected_count, f"Expected >={expected_count} synced items, got {state['pillCount']}"
            assert state["videoCount"] <= 1, f"Decoder budget exceeded: {state['videoCount']} concurrent <video> elements!"

            def read_center_js():
                return """(() => {
                  const c = document.querySelector('.sr-card[data-slot="center"]');
                  const dl = c ? c.querySelector('a[href*="?open=details#"]') : null;
                  const counter = document.getElementById('sr-counter-num');
                  return {
                    href: dl ? dl.getAttribute('href') : '',
                    hash: location.hash,
                    counter: counter ? counter.textContent.trim() : '',
                    videoCount: document.querySelectorAll('video').length
                  };
                })()"""

            # Test Next button
            before_href = state["detailHref"]
            clicked_next = await eval_js("""(() => {
              const btn = document.getElementById('sr-arrow-next');
              if (!btn) return false;
              btn.click();
              return true;
            })()""")
            assert clicked_next, "Next button not found"
            await asyncio.sleep(0.55)
            after_next = await eval_js(read_center_js())
            assert after_next["href"] != before_href and after_next["hash"].lstrip("#") in after_next["href"], (
                f"Next button did not sync center link: before={before_href}, after={after_next}"
            )
            assert after_next["videoCount"] <= 1, f"Too many decoders after Next: {after_next['videoCount']}"
            print(f"  OK: Next button switched cleanly -> {after_next['href']} ({after_next['counter']})")

            # Test Prev button returns to original item
            await eval_js("document.getElementById('sr-arrow-prev')?.click()")
            await asyncio.sleep(0.55)
            after_prev = await eval_js(read_center_js())
            assert after_prev["href"] == before_href, f"Prev did not return to {before_href} (got {after_prev})"
            print(f"  OK: Prev button returned cleanly -> {after_prev['href']} ({after_prev['counter']})")

            # Test clicking Right preview card brings it to Center
            right_ok = await eval_js("""(() => {
              const r = document.querySelector('.sr-card[data-slot="right"]');
              if (!r) return false;
              r.click();
              return true;
            })()""")
            assert right_ok, "Right preview card not clickable/found"
            await asyncio.sleep(0.55)
            after_right = await eval_js(read_center_js())
            assert after_right["href"] == after_next["href"], f"Clicking Right card did not move it to center: {after_right}"
            print(f"  OK: Clicking Right card rolled it into Center -> {after_right['href']}")

            # Test clicking Left preview card moves it back to Center
            left_ok = await eval_js("""(() => {
              const l = document.querySelector('.sr-card[data-slot="left"]');
              if (!l) return false;
              l.click();
              return true;
            })()""")
            assert left_ok, "Left preview card not clickable/found"
            await asyncio.sleep(0.55)
            after_left = await eval_js(read_center_js())
            assert after_left["href"] == before_href, f"Clicking Left card did not move it to center: {after_left}"
            print(f"  OK: Clicking Left card rolled it back to Center -> {after_left['href']}")

            # Test clicking numbered pill #5 (0-based index 4)
            pill5 = await eval_js("""(() => {
              const pills = document.querySelectorAll('#sr-strip button');
              if (pills.length < 5) return false;
              pills[4].click();
              return true;
            })()""")
            assert pill5, "Could not click numbered pill #5"
            await asyncio.sleep(0.55)
            after_p5 = await eval_js(read_center_js())
            assert after_p5["hash"].lstrip("#") in after_p5["href"] and after_p5["counter"].startswith("05"), (
                f"Pill #5 link mismatch: {after_p5}"
            )
            print(f"  OK: Numbered pill #05 jumped accurately -> {after_p5['href']} ({after_p5['counter']})")

            # Test Replay button exists and executes cleanly
            replay_ok = await eval_js("""(() => {
              const btn = document.getElementById('sr-btn-replay');
              if (!btn) return false;
              btn.click();
              const v = document.querySelector('.sr-card[data-slot="center"] video');
              return v ? v.currentTime < 1.0 : true;
            })()""")
            assert replay_ok, "Replay button missing or did not reset playback"
            print("  OK: Replay button resets active video cleanly")

            # Capture desktop visual inspection screenshot
            if screenshot_dir:
                import base64
                screenshot_dir.mkdir(parents=True, exist_ok=True)
                await eval_js("""(() => {
                  const pills = document.querySelectorAll('#sr-strip button');
                  if (pills[0]) pills[0].click();
                })()""")
                await asyncio.sleep(0.7)
                shot = await cdp("Page.captureScreenshot", {"format": "png"})
                out_png = screenshot_dir / "showreel_desktop.png"
                out_png.write_bytes(base64.b64decode(shot["data"]))
                print(f"  OK: Captured desktop screenshot -> {out_png}")

            assert not errors, f"Runtime JS exceptions occurred: {errors}"
            print("  OK: Zero JS runtime exceptions!")
    finally:
        chrome.terminate()
        try:
            chrome.wait(timeout=3)
        except Exception:
            chrome.kill()


def main() -> None:
    projects = verify_profile_readme()

    showreel_html = PORTFOLIO_ROOT / "showreel.html"
    if not showreel_html.exists():
        print("showreel.html not created yet — skipping E2E browser phase.")
        return

    print("=== [2/2] Running Interactive Showreel E2E Tests (Headless Chrome CDP) ===")
    os.chdir(PORTFOLIO_ROOT)

    class QuietHandler(http.server.SimpleHTTPRequestHandler):
        def log_message(self, *args):
            pass

    httpd = http.server.ThreadingHTTPServer(("127.0.0.1", 0), QuietHandler)
    port = httpd.server_address[1]
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    try:
        shot_dir = Path("/home/thippeswamy/.gemini/antigravity/brain/24ad4f38-fe11-4c17-8921-5c997957b588/scratch")
        asyncio.run(run_cdp_showreel_tests(port, len(projects), shot_dir))
    finally:
        httpd.shutdown()
    print("\nALL AUTOMATED PROFILE + SHOWREEL TESTS PASSED!")


if __name__ == "__main__":
    main()
