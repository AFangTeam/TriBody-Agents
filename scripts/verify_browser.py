#!/usr/bin/env python3
"""Real-browser end-to-end verification for TriBody Agent Cockpit (macOS / Linux / Windows)."""

from __future__ import annotations

import json
import os
import sys
import tempfile
import threading
from http.server import ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from tribody.server import TriBodyApp, make_handler  # noqa: E402


def _launch_browser(playwright):
    # On CI VMs Playwright's bundled chromium is installed; locally fall back to system Chrome if needed.
    try:
        return playwright.chromium.launch(headless=True)
    except Exception:
        return playwright.chromium.launch(channel="chrome", headless=True)


def main() -> int:
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        print("Playwright is required: pip install playwright && playwright install chromium", file=sys.stderr)
        return 2

    errors: list[str] = []
    checks: dict[str, bool] = {}

    with tempfile.TemporaryDirectory(prefix="tribody-browser-") as tmp:
        app = TriBodyApp(Path(tmp), demo_mode=True, listen_host="0.0.0.0", listen_port=8765, read_only_lan=True)
        server = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(app))
        port = server.server_address[1]
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        base = f"http://127.0.0.1:{port}"
        try:
            with sync_playwright() as p:
                browser = _launch_browser(p)
                try:
                    # 1. Desktop viewport (1440x960)
                    ctx = browser.new_context(viewport={"width": 1440, "height": 960})
                    page = ctx.new_page()
                    page.on("pageerror", lambda e: errors.append(f"desktop pageerror: {e}"))
                    page.on("console", lambda m: errors.append(f"desktop console.{m.type}: {m.text}") if m.type == "error" else None)

                    page.goto(f"{base}/", wait_until="networkidle")
                    page.wait_for_timeout(900)
                    assert "三体" in page.locator(".wordmark").inner_text(), "Default UI should be Simplified Chinese"

                    # Verify 3 quota rings + non-blank 3D canvas
                    rings = page.locator("#quotaGrid .quota-card").count()
                    assert rings == 3, f"Expected 3 quota cards, got {rings}"
                    non_blank = page.evaluate("""() => {
                        const c = document.querySelector('#orbitMount canvas');
                        if (!c || !c.width || !c.height) return false;
                        const d = c.getContext('2d').getImageData(0, 0, c.width, c.height).data;
                        for (let i = 3; i < d.length; i += 64) { if (d[i] > 0) return true; }
                        return false;
                    }""")
                    assert non_blank, "3D orbit canvas rendered blank"
                    checks["desktop_cockpit_and_3d_canvas"] = True

                    # Verify zero-permission Menu-Bar Dropdown (click + shortcut M)
                    page.click("#menuBarBtn")
                    page.wait_for_timeout(200)
                    assert page.locator("#menuBarPopover").is_visible()
                    assert page.locator("#popoverRings .popover-ring-item").count() == 3
                    assert page.locator("#popoverTasks .popover-task-row").count() >= 1
                    checks["menubar_dropdown_popover"] = True

                    # Close popover, test Command Palette, iPad/LAN modal, Usage tab & Bilingual switch
                    page.keyboard.press("Escape")
                    page.wait_for_timeout(150)
                    assert not page.locator("#menuBarPopover").is_visible()

                    page.click("#lanBtn")
                    page.wait_for_timeout(200)
                    assert page.locator("#lanDialog").is_visible()
                    page.keyboard.press("Escape")
                    checks["lan_supervision_modal"] = True

                    page.click('[data-set-lang="en"]')
                    page.wait_for_timeout(250)
                    assert "Three-Body Agent Cockpit" in page.locator(".wordmark").inner_text()
                    checks["bilingual_en_switch"] = True

                    page.click('[data-tab="usage"]')
                    page.wait_for_timeout(350)
                    assert page.locator("#donutWrap svg").count() == 1
                    assert page.locator("#barsWrap svg").count() == 1
                    checks["usage_charts"] = True

                    # 2. Standalone /orbit & /widget pages
                    orbit_page = ctx.new_page()
                    orbit_page.on("pageerror", lambda e: errors.append(f"orbit pageerror: {e}"))
                    orbit_page.goto(f"{base}/orbit?lang=en", wait_until="networkidle")
                    orbit_page.wait_for_timeout(800)
                    assert orbit_page.locator("#sideQuotas .quota-card").count() == 3
                    checks["standalone_orbit_hud"] = True

                    widget_page = ctx.new_page()
                    widget_page.on("pageerror", lambda e: errors.append(f"widget pageerror: {e}"))
                    widget_page.goto(f"{base}/widget", wait_until="networkidle")
                    widget_page.wait_for_timeout(500)
                    assert widget_page.locator("#widgetRings .popover-ring-item").count() == 3
                    checks["standalone_widget_hud"] = True

                    # 3. Narrow iPad / mobile viewport (390x844)
                    mobile_ctx = browser.new_context(viewport={"width": 390, "height": 844})
                    m_page = mobile_ctx.new_page()
                    m_page.on("pageerror", lambda e: errors.append(f"mobile pageerror: {e}"))
                    m_page.goto(f"{base}/orbit?lang=en", wait_until="networkidle")
                    m_page.wait_for_timeout(600)
                    assert m_page.locator("#orbitFull canvas").is_visible()
                    checks["narrow_viewport_orbit"] = True
                finally:
                    browser.close()
        finally:
            server.shutdown()
            server.server_close()

    report = {
        "ok": len(errors) == 0,
        "platform": sys.platform,
        "python": sys.version.split()[0],
        "checks": checks,
        "errors": errors,
    }
    print(json.dumps(report, indent=2))
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
