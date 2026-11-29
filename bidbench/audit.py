"""Append-only log of every specialist call (tool, inputs, result, time), so a person can follow what was run."""
from __future__ import annotations

import json
import os
from datetime import datetime, timezone
from pathlib import Path

LOG = Path(os.environ.get("BIDBENCH_LOG", Path.home() / ".bidbench" / "calls.jsonl"))


def log_call(tool: str, args: dict, ok: bool, ms: float) -> None:
    try:
        LOG.parent.mkdir(parents=True, exist_ok=True)
        with LOG.open("a", encoding="utf-8") as f:
            f.write(json.dumps({"at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "tool": tool,
                                "args": args, "ok": ok, "ms": round(ms, 1)}) + "\n")
    except OSError:
        pass  # logging must never break a call
