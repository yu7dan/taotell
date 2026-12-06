"""Facts the mechanism page states in public, each with the file it came from.

The page must not turn "we plan to test this" into "we tested this". Every entry
carries ``status`` and ``evidence``; anything that has not been run says
``not run`` in the UI.

Override: if ``data/mechanism/facts.json`` exists it replaces the constants
below, so the mechanism workstream can publish results without touching this
package. The expected shape::

    {"network": {...}, "attack_checks": [{"name": ..., "status": ...}], ...}
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

# Read from docs/evidence/g1.md and docs/status/core.md (2026-12-06).
NETWORK: dict[str, Any] = {
    "network": "Bittensor testnet",
    "netuid": 674,
    "registered_block": 8597537,
    "registration_extrinsic": "8597537-0008",
    "subnet_started_extrinsic": "8597584-0006",
    "miner_uid": 1,
    "miner_extrinsic": "8597620-0008",
    # The drand reveal round 34571430 landed: block 8597956 (2026-12-06T00:42:48Z)
    # holds weights_storage {"0": {"1": 1.0}} and the timelocked commits are gone.
    # The set_weights commit extrinsic is still recorded separately, because a
    # commit is not the revealed row.
    "weights_state": "revealed",
    "weights_extrinsic": "8597707-0005",
    "weights_reveal_block": 8597956,
    "weights_revealed_at": "2026-12-06T00:42:48Z",
    "weights_revealed_row": "UID 0 -> UID 1 (1.0)",
    "weights_source": "chain read at block 8597956",
    "evidence": "docs/evidence/g1.md",
}

# The seven checks in docs/product.md. None of them has a harness in this
# branch yet, so every one of them is reported as not run.
ATTACK_CHECKS: list[dict[str, str]] = [
    {
        "name": "honest baseline",
        "status": "not run",
        "detail": "Needs a multi-miner run; three bootstrap miners are the target.",
    },
    {
        "name": "lazy (empty submission)",
        "status": "not run",
        "detail": "Rule exists: a submission without a valid reveal produces no score.",
    },
    {
        "name": "copy (copy a peer)",
        "status": "not run",
        "detail": "Rule exists: commit-reveal hides the probability until after close.",
    },
    {
        "name": "collusion (ring)",
        "status": "not run",
        "detail": "No discount for homogeneous clusters is implemented yet.",
    },
    {
        "name": "sybil (many keys)",
        "status": "not run",
        "detail": "Per-hotkey stake cap exists; a sybil run is not part of G1.",
    },
    {
        "name": "stale (old answer)",
        "status": "not run",
        "detail": "Rule exists: only a commit before close can be revealed and scored.",
    },
    {
        "name": "noise (random)",
        "status": "not run",
        "detail": "Needs settled history to measure; no question has settled in this branch.",
    },
]

LIMITS: list[str] = [
    (
        "v1 is operator-validator authoritative: independent validators can reproduce scores "
        "from records, but the operator's attestation is the one used for weights."
    ),
    (
        "Reference lines and thresholds in the questions are chosen by this project, not an "
        "official standard."
    ),
    "Attack checks are only reported as passed when a harness produced a raw result.",
]

SOURCES: list[dict[str, str]] = [
    {"name": "Settlement", "detail": "A pinned chain block state, or a closed Gate.io daily candle."},
    {"name": "Scoring", "detail": "Brier score per question, 1 - Brier as the question score."},
    {"name": "Weights", "detail": "Time-decayed score average; eligible from 5 finalized questions."},
    {"name": "Records", "detail": "Every commit, reveal, resolution and score has a hash and is append-only."},
]


def load_facts(data_root: str | Path) -> dict[str, Any]:
    """Return the fact set, with the published override applied when present."""
    facts: dict[str, Any] = {
        "network": dict(NETWORK),
        "attack_checks": [dict(check) for check in ATTACK_CHECKS],
        "limits": list(LIMITS),
        "sources": [dict(source) for source in SOURCES],
        "override": None,
    }
    override_path = Path(data_root) / "mechanism" / "facts.json"
    if not override_path.is_file():
        return facts
    try:
        published = json.loads(override_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return facts
    if not isinstance(published, dict):
        return facts
    if isinstance(published.get("network"), dict):
        facts["network"].update(published["network"])
    if isinstance(published.get("attack_checks"), list):
        merged = {check["name"]: check for check in facts["attack_checks"]}
        for check in published["attack_checks"]:
            if isinstance(check, dict) and check.get("name"):
                merged[check["name"]] = {**merged.get(check["name"], {}), **check}
        facts["attack_checks"] = list(merged.values())
    if isinstance(published.get("limits"), list):
        facts["limits"] = [str(item) for item in published["limits"]]
    facts["override"] = str(override_path)
    return facts
