# 更新日志 / Changelog

## v0.2.2 — 2026-12-09
- **中文优先默认体验**：根目录 `README.md`、GitHub About、Web App（`/`、`/orbit`、`/widget`）、PWA 清单、Demo 遥测、CLI `status` 与实景截图全部切换为 **简体中文优先**，同时保留完整英文入口 `README.en.md`、`README.zh-CN.md` 兼容跳转与界面右上角 `中文 / EN` 一键切换。

## v0.2.1 — 2026-12-09
- **Repository & Brand Suffix**: Renamed to **TriBody Agent Cockpit** (`AFangTeam/TriBody-Agent-Cockpit`) so the purpose is clear at a glance.
- **Windows Compatibility Fixes**:
  - Fixed PowerShell single-element array unwrapping in `scripts/setup.ps1` and `scripts/start.ps1` (`@(Resolve-Python)`), added `PYTHONUTF8=1` and `py -3` fallback.
  - Updated `tribody/verify.py` to support both `python` and `python3` allowlist prefixes, Windows-safe `shlex.split`, and `sys.executable` dispatch.
  - Removed directory-`mtime` assumption in `tribody/collectors.py` for reliable NTFS inbox detection.
- **Browser & Clean-Install Verification**: Fixed `?lang=` query parameter override when clicking `EN / 中文`, and added `scripts/verify_browser.py`, `scripts/verify_release_install.py`, and `docs/desktop-vm.yml` (Windows Server 2022/2025 + macOS + Linux Desktop VM verification template).

## v0.2.0 — 2026-12-09
- **Web-App Menu-Bar Dropdown HUD (`M`)**: Zero-permission dropdown popover in the topbar replicating a native menu-bar monitor (3 circular quota rings, burn rates, pending decision actions, running task charge bars, quick refresh & calibrate).
- **SVG Circular Quota Rings & Reset Countdowns**: Upgraded main Cockpit cards, standalone `/orbit` HUD, and `/widget` with circular quota arcs and live reset countdown timers.
- **iPad & LAN Supervision Mode (`--lan`, `--read-only-lan`)**: Added `/api/remote-info` LAN discovery, copyable iPad/secondary-screen URLs, and optional read-only LAN enforcement (pure supervision, no direct-chat clutter).
- **Installable PWA Web App**: Added `manifest.webmanifest`, `apple-touch-icon` (`/icon-512.png`), and standalone viewport tags for Safari "Add to Dock", Chrome "Install App", and iPad "Add to Home Screen".
- **Active Task Upgrades & `⌘K` Command Palette**: Added status filter chips with live counts, task stage/progress charge bars, Task Detail & Event Timeline dialog, rework action, and keyboard shortcuts.
- **Zero-Permission JSON Inbox Collector (`data/inbox/`)**: Drop structured `.json` telemetry events into `data/inbox/` for automatic live ingestion without OS permissions or long-running daemons.
- **Docs, Screenshots & Release Packaging**: Added real rendered UI screenshots, CI workflow template (`docs/desktop-vm.yml`), and `TriBody-Agent-Cockpit.zip` release packaging.

## v0.1.0 — 2026-12-09
- Initial public release of TriBody: Three-body AI Cockpit, interactive 3D Optical-Volume Orbital Visualizer with Session Satellites & light-stream handoffs, dynamic 3-track routing, scarce-advisor 5h gate ledger, SHA-256 receipt verifier, bilingual EN/ZH UI, Demo Mode, and Interview-First Agent Onboarding.
