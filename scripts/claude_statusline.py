#!/usr/bin/env python3
"""Optional Claude Code status line. Run from any working directory."""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from tribody.config import resolve_data_dir
from tribody.quota_sync import QuotaError, save_claude_statusline


def main() -> None:
    # No prompts, model calls, transcript reads or changes to Claude's settings.
    try:
        event = json.loads(sys.stdin.buffer.read(1048576))
        if not isinstance(event, dict):
            return
        record = save_claude_statusline(resolve_data_dir(), event)
    except (ValueError, OSError, QuotaError):
        return
    parts = [f"{w['window_label']} {w['remaining_pct']:g}%" for w in record["windows"]]
    print("Claude Code | " + " | ".join(parts) + " left")


if __name__ == "__main__":
    main()
