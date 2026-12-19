"""Facts the mechanism page states in public, each with the file it came from.

The page must not turn "we plan to test this" into "we tested this". Every entry
carries ``status`` and ``evidence``; when no harness result exists the check says
``not run``.

Attack results are read from ``data/attacks/results.json`` (mechanism-owned)::

    {"generated_at": "2026-12-06T00:52:03Z",
     "checks": [{"name": "honest", "status": "pass", "simulated": true,
                 "summary": "...", "evidence": "data/attacks/honest.json"}]}

``status`` is one of ``pass`` / ``fail`` / ``not_implemented`` /
``pending_core_fix`` and is shown as Pass / Fail / Not implemented / Pending core
fix. Without that file the seven checks below stay ``not run``.

Fallback override: ``data/mechanism/facts.json`` can still replace network facts
and, when there is no attack results file, individual checks.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

# Genesis hashes read from both chains on 2026-12-07 with
#   uv run python -c "...bt.Subtensor(network=n).chain.block_info(block=0)"
# A commit signature only verifies against the chain its preimage names, so the
# site shows the chain hash next to the chain id a payload is built from.
CHAIN_CHECKS_AT = "2026-12-07T16:00:00Z"
CHAINS: dict[str, dict[str, Any]] = {
    "test": {
        "chain_id": "test",
        "label": "Bittensor testnet",
        "genesis_hash": "0x8f9cf856bf558a14440e75569c9e58594757048d7b3a84b5d25f6bd978263105",
        "rpc": "wss://test.finney.opentensor.ai:443",
        "explorer": None,
    },
    "mainnet": {
        "chain_id": "mainnet",
        "label": "Bittensor mainnet (finney)",
        "genesis_hash": "0x2f0555cc76fc2840a25a6ea3b9637146806f1f44b090c175ffde2a7e5ab36c03",
        "rpc": "wss://entrypoint-finney.opentensor.ai:443",
        "explorer": "https://www.tao.app/block/0",
    },
}


def chain_facts(chain_id: str | None) -> dict[str, Any] | None:
    """Known chain by id, or ``None`` when the id is not a chain in this repo."""
    if not chain_id:
        return None
    known = CHAINS.get(str(chain_id))
    if known is None:
        return None
    return {**known, "checked_at": CHAIN_CHECKS_AT}


# Read from docs/evidence/g1.md (2026-12-06).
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
    "weights_reveal_block_hash": "0x77a5505003dd79e8c5b9c3f242560da27de0a4d5d7c94c6847b6dec546f6ac82",
    "weights_revealed_at": "2026-12-06T00:42:48Z",
    "weights_checked_at": "2026-12-06T00:41:42Z",
    "weights_revealed_row": "UID 0 -> UID 1 (1.0)",
    "weights_source": "docs/evidence/g1.md section 10 (revealed at block 8597956)",
    # A full lifecycle published in git (docs/evidence/g1.md section 12): question
    # g1-netuid674-uids-20261206T053722Z resolved at anchor block 8599429.
    "evidence_run": {
        "question_id": "g1-netuid674-uids-20261206T053722Z",
        "anchor_block": 8599429,
        "anchor_hash": "0x89aba1dcdaa8684b2568d1b3d5fcd1eaa7a8d020d7b9fc929a7e605c8cb90314",
        "anchor_at": "2026-12-06T05:37:24Z",
        "observed": "4 UIDs (netuid 674)",
        "outcome": 1,
        "brier_bp": 400,
        "score_bp": 9600,
        "finalized_at": "2026-12-06T05:56:01Z",
        "snapshot_sha256": "sha256:ecc113aa05414f585f7fe0f1fdfbd79f084ebc23d34611b159de353d1c91f10b",
        "store": "docs/evidence/g1/data",
    },
    "evidence": "docs/evidence/g1.md",
}

# The seven checks in docs/product.md, in the order the page shows them. None of
# them has a published result in this branch, so every one says "not run".
ATTACK_CHECKS: list[dict[str, Any]] = [
    {
        "name": "honest baseline",
        "status": "not run",
        "summary": "Needs a multi-miner run; three bootstrap miners are the target.",
    },
    {
        "name": "lazy (empty submission)",
        "status": "not run",
        "summary": "Rule exists: a submission without a valid reveal produces no score.",
    },
    {
        "name": "copy (copy a peer)",
        "status": "not run",
        "summary": "Rule exists: commit-reveal hides the probability until after close.",
    },
    {
        "name": "collusion (ring)",
        "status": "not run",
        "summary": "Exact-vector clone-cluster cap; statistical near-clone detection is not claimed.",
    },
    {
        "name": "sybil (many keys)",
        "status": "not run",
        "summary": "Linear stake removes the coldkey-splitting amplifier; the attack harness checks it.",
    },
    {
        "name": "stale (old answer)",
        "status": "not run",
        "summary": "Rule exists: only a commit before close can be revealed and scored.",
    },
    {
        "name": "noise (random)",
        "status": "not run",
        "summary": "Needs settled history to measure; no question has settled in this branch.",
    },
]

ATTACK_STATUS_LABELS = {
    "pass": "Pass",
    "fail": "Fail",
    "not_implemented": "Not implemented",
    "pending_core_fix": "Pending core fix",
    "not run": "not run",
}


def attack_status_label(status: Any) -> str:
    """Published status -> the words on the page; unknown values are not hidden."""
    text = str(status or "not run").strip()
    if text in ATTACK_STATUS_LABELS:
        return ATTACK_STATUS_LABELS[text]
    return text.replace("_", " ").capitalize() if text else "not run"


def normalize_attack_check(raw: dict[str, Any]) -> dict[str, Any]:
    status = str(raw.get("status") or "not run")
    return {
        "name": str(raw.get("name") or "unnamed check"),
        "status": status,
        "status_label": attack_status_label(status),
        "simulated": bool(raw.get("simulated")),
        "summary": str(raw.get("summary") or raw.get("detail") or ""),
        "evidence": str(raw.get("evidence") or ""),
    }


def load_attack_results(
    data_root: str | Path,
) -> tuple[list[dict[str, Any]] | None, str | None, str | None, str | None]:
    """Read ``data/attacks/results.json``.

    Returns ``(checks, source, generated_at, error)``. ``checks`` is ``None``
    when the file is absent, so the caller keeps the honest "not run" defaults.
    """
    root = Path(data_root)
    path = root / "attacks" / "results.json"
    # displayed relative to the store, so the page reads "data/attacks/results.json"
    # regardless of where the store is checked out
    source = str(Path(root.name) / "attacks" / "results.json")
    if not path.is_file():
        return None, None, None, None
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        return None, source, None, f"{type(error).__name__}: {error}"
    if not isinstance(payload, dict) or not isinstance(payload.get("checks"), list):
        return None, source, None, "results file has no checks list"
    checks = [
        normalize_attack_check(check)
        for check in payload["checks"]
        if isinstance(check, dict) and check.get("name")
    ]
    if not checks:
        return None, str(path), None, "results file lists no named checks"
    generated = payload.get("generated_at")
    return checks, source, str(generated) if generated else None, None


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

# G2 result quoted by the board's evidence strip. Source: docs/evidence/g2.md —
# five testnet threshold questions on netuid 674 plus one mainnet Emission
# formula question, 3 bootstrap miners each, 18 signed scores.
G2_RUN: dict[str, object] = {
    "questions": 6,
    "scores": 18,
    "source": "docs/evidence/g2.md",
}

SOURCES: list[dict[str, str]] = [
    {"name": "Settlement", "detail": "A pinned chain block state, or a closed Gate.io daily candle."},
    {"name": "Scoring", "detail": "Brier score per question, 1 - Brier as the question score."},
    {
        "name": "Weights",
        "detail": (
            "Time-decayed Brier skill; eligible from 5 finalized questions and strictly above "
            "the 7500 bp 50/50 floor. Raw weight = (decayed score - 7500 bp) x linear stake "
            "(10,000 TAO effective cap), exact-vector clones share a cluster cap, and unallocated "
            "weight burns to UID 0. A 50/50 or zero-stake hotkey earns no weight."
        ),
    },
    {"name": "Records", "detail": "Every commit, reveal, resolution and score has a hash and is append-only."},
]


def load_facts(data_root: str | Path) -> dict[str, Any]:
    """Return the fact set, with published results and overrides applied."""
    checks, attacks_source, attacks_generated_at, attacks_error = load_attack_results(data_root)
    facts: dict[str, Any] = {
        "network": dict(NETWORK),
        "attack_checks": checks or [normalize_attack_check(check) for check in ATTACK_CHECKS],
        "attacks_source": attacks_source,
        "attacks_generated_at": attacks_generated_at,
        "attacks_error": attacks_error,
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
    if isinstance(published.get("attack_checks"), list) and checks is None:
        merged = {check["name"]: check for check in facts["attack_checks"]}
        for check in published["attack_checks"]:
            if not isinstance(check, dict) or not check.get("name"):
                continue
            patch = dict(check)
            if "detail" in patch and "summary" not in patch:
                patch["summary"] = patch.pop("detail")
            merged[check["name"]] = normalize_attack_check(
                {**merged.get(check["name"], {}), **patch}
            )
        facts["attack_checks"] = list(merged.values())
    if isinstance(published.get("limits"), list):
        facts["limits"] = [str(item) for item in published["limits"]]
    facts["override"] = str(override_path)
    return facts
