"""Where the live record store lives.

`TAOTELL_DATA_DIR` always wins. On a host where the live wave was migrated to
a macOS non-TCC live-root (``scripts/migrate-live.sh`` writes
``~/.config/taotell/live-root``), a bare CLI/site build must still read the live
store rather than the stale checkout copy under ``data/``. Only existing
question stores are accepted as fallbacks so a dangling pointer never hides a
real checkout.
"""

from __future__ import annotations

import os
from pathlib import Path


def live_root_pointer() -> Path:
    override = os.environ.get("TAOTELL_LIVE_ROOT_FILE")
    if override:
        return Path(override)
    return Path.home() / ".config" / "taotell" / "live-root"


def live_root_candidates() -> list[Path]:
    candidates: list[Path] = []
    try:
        text = live_root_pointer().read_text(encoding="utf-8").strip()
    except OSError:
        text = ""
    if text:
        candidates.append(Path(text) / "data")
    candidates.append(
        Path.home() / "Library" / "Application Support" / "TaoTell" / "live" / "data"
    )
    return candidates


def resolve_default_data_dir(fallback: str | Path = "data") -> str:
    env = os.environ.get("TAOTELL_DATA_DIR")
    if env:
        return env
    for candidate in live_root_candidates():
        if (candidate / "questions").is_dir():
            return str(candidate)
    return str(fallback)
