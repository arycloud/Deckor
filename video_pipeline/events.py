from __future__ import annotations

import json
from datetime import datetime
from typing import Callable

# When set, events go to the TUI callback instead of stdout.
# The Textual app sets this before running the pipeline worker.
_handler: Callable[[dict], None] | None = None


def set_handler(fn: Callable[[dict], None] | None) -> None:
    global _handler
    _handler = fn


def emit(
    event_type: str,
    stage: str,
    message: str,
    percent: int | None = None,
    data: dict | None = None,
) -> None:
    payload: dict = {
        "type": event_type,
        "stage": stage,
        "message": message,
        "timestamp": datetime.now().isoformat(),
    }
    if percent is not None:
        payload["percent"] = percent
    if data:
        payload["data"] = data

    if _handler is not None:
        _handler(payload)
    else:
        # Fallback: JSON to stdout for subprocess/CLI mode
        print(json.dumps(payload), flush=True)
