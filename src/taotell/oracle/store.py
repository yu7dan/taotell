"""The evidence bundle: every input and output of the oracle as files.

    <root>/config.json                         schedule, networks, parameters
    <root>/sections/<unix>.json                data-chain state at a schedule time
    <root>/rounds/<index>/round.json           open anchor, base rates, questions
    <root>/rounds/<index>/sealed.json          close anchor, registry, ciphertexts
    <root>/rounds/<index>/sheets.json          drand signature, opened sheets
    <root>/rounds/<index>/resolution-<h>.json  resolve anchor, outcomes
    <root>/epochs/<unix>.json                  scores and weights after a batch

Every file is canonical JSON (sorted keys, no whitespace, integers only where
the chain gave integers) and contains no wall-clock time of the machine that
wrote it. Two validators that read the same chain therefore write the same
bytes, and comparing two bundles is comparing hashes.
"""

from __future__ import annotations

import hashlib
import json
import os
from dataclasses import asdict
from pathlib import Path
from typing import Any

from taotell.oracle.contribution import Params
from taotell.oracle.factory import FactoryParams
from taotell.oracle.rounds import Schedule


def canonical(document: Any) -> bytes:
    return json.dumps(
        document, sort_keys=True, separators=(",", ":"), ensure_ascii=False
    ).encode("utf-8")


def digest(document: Any) -> str:
    return hashlib.sha256(canonical(document)).hexdigest()


class Bundle:
    def __init__(self, root: Path | str) -> None:
        self.root = Path(root)

    # --- generic file I/O ---------------------------------------------------

    def read(self, relative: str) -> Any | None:
        path = self.root / relative
        try:
            return json.loads(path.read_bytes())
        except FileNotFoundError:
            return None

    def write(self, relative: str, document: Any) -> str:
        """Atomic write of canonical JSON; returns its sha256."""
        path = self.root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        payload = canonical(document)
        temporary = path.with_name(f".{path.name}.{os.getpid()}.tmp")
        temporary.write_bytes(payload)
        os.replace(temporary, path)
        return hashlib.sha256(payload).hexdigest()

    def exists(self, relative: str) -> bool:
        return (self.root / relative).exists()

    def file_digest(self, relative: str) -> str | None:
        try:
            return hashlib.sha256((self.root / relative).read_bytes()).hexdigest()
        except FileNotFoundError:
            return None

    # --- paths --------------------------------------------------------------

    @staticmethod
    def section_path(unix_seconds: int) -> str:
        return f"sections/{int(unix_seconds)}.json"

    @staticmethod
    def round_path(index: int, name: str) -> str:
        return f"rounds/{int(index):05d}/{name}.json"

    @staticmethod
    def resolution_path(index: int, horizon: int) -> str:
        return f"rounds/{int(index):05d}/resolution-{int(horizon) // 3600:02d}h.json"

    @staticmethod
    def epoch_path(unix_seconds: int) -> str:
        return f"epochs/{int(unix_seconds)}.json"

    def round_indices(self) -> list[int]:
        directory = self.root / "rounds"
        if not directory.exists():
            return []
        return sorted(int(path.name) for path in directory.iterdir() if path.name.isdigit())

    def epoch_times(self) -> list[int]:
        directory = self.root / "epochs"
        if not directory.exists():
            return []
        return sorted(int(path.stem) for path in directory.glob("*.json") if path.stem.isdigit())

    def latest_epoch(self) -> dict | None:
        times = self.epoch_times()
        return self.read(self.epoch_path(times[-1])) if times else None


# --- config ------------------------------------------------------------------


def config_document(
    *,
    netuid: int,
    scoring_network: str,
    data_network: str,
    schedule: Schedule,
    factory: FactoryParams,
    scoring: Params,
    window_days: int = 14,
) -> dict:
    return {
        "schema": 1,
        "netuid": int(netuid),
        "scoring_network": scoring_network,
        "data_network": data_network,
        "window_days": int(window_days),
        "schedule": {**asdict(schedule), "horizons": list(schedule.horizons)},
        "factory": {**asdict(factory), "families": [list(item) for item in factory.families]},
        "scoring": asdict(scoring),
    }


class Config:
    def __init__(self, document: dict) -> None:
        self.document = document
        self.netuid = int(document["netuid"])
        self.scoring_network = str(document["scoring_network"])
        self.data_network = str(document["data_network"])
        self.window_days = int(document["window_days"])
        schedule = dict(document["schedule"])
        schedule["horizons"] = tuple(schedule["horizons"])
        self.schedule = Schedule(**schedule)
        factory = dict(document["factory"])
        factory["families"] = tuple((str(m), int(h)) for m, h in factory["families"])
        self.factory = FactoryParams(**factory)
        self.scoring = Params(**document["scoring"])

    @classmethod
    def load(cls, bundle: Bundle) -> Config:
        document = bundle.read("config.json")
        if document is None:
            raise FileNotFoundError(f"no oracle config at {bundle.root}; run `taotell oracle init`")
        return cls(document)
