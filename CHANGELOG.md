# Changelog

All notable changes to **TriBody** are documented here.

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
