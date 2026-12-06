"""Chain-state snapshots: what a resolution is allowed to point at.

A snapshot is a real file on disk. Its ``sha256`` is the hash of the bytes, so
anyone can re-hash the file; ``state_hash`` is the canonical-JSON digest of the
part of the document that decides the outcome (anchor + queries + metagraph).
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from .canonical import SCHEMA, canonical_json, digest, format_utc, parse_utc, utc_now


def _utc_z(value: str) -> str:
    """Chain timestamps come back as ``+00:00``; storage is always ``Z``."""
    return format_utc(datetime.fromisoformat(value).astimezone(UTC))

SNAPSHOT_SCHEMA = SCHEMA


@dataclass(frozen=True)
class Snapshot:
    path: Path
    document: dict[str, Any]

    @classmethod
    def load(cls, path: str | Path) -> Snapshot:
        target = Path(path)
        document = json.loads(target.read_text(encoding="utf-8"))
        if document.get("schema") != SNAPSHOT_SCHEMA:
            raise ValueError("snapshot schema must be 2")
        for field in ("chain_id", "anchor", "metagraph", "queries", "captured_at"):
            if field not in document:
                raise ValueError(f"snapshot misses {field}")
        return cls(path=target, document=document)

    @property
    def sha256(self) -> str:
        return "sha256:" + hashlib.sha256(self.path.read_bytes()).hexdigest()

    @property
    def state_hash(self) -> str:
        return digest(self.state())

    def state(self) -> dict[str, Any]:
        anchor = self.document["anchor"]
        return {
            "chain_id": self.document["chain_id"],
            "anchor": {
                "block_number": int(anchor["block_number"]),
                "block_hash": anchor["block_hash"],
                "timestamp": anchor["timestamp"],
            },
            "queries": self.document["queries"],
            "metagraph": sorted(
                self.document["metagraph"], key=lambda row: int(row["uid"])
            ),
        }

    @property
    def previous_block(self) -> dict[str, Any] | None:
        block = self.document.get("previous_block")
        if block is None:
            return None
        return {
            "block_number": int(block["block_number"]),
            "block_hash": block["block_hash"],
            "timestamp": block["timestamp"],
        }

    @property
    def anchor(self) -> dict[str, Any]:
        return {
            "chain_id": self.document["chain_id"],
            "block_number": int(self.document["anchor"]["block_number"]),
            "block_hash": self.document["anchor"]["block_hash"],
            "timestamp": self.document["anchor"]["timestamp"],
        }

    def reference(self) -> dict[str, str]:
        """The ``source_snapshot`` block of a Resolution record."""
        return {"path": str(self.path), "sha256": self.sha256, "state_hash": self.state_hash}

    def metagraph(self) -> dict[str, dict[str, Any]]:
        return {row["hotkey"]: row for row in self.document["metagraph"]}

    def query(self, item: str) -> Any:
        return self.document["queries"].get(item)

    def check(self, expected: dict[str, str] | None = None) -> None:
        """Validate the file, and optionally compare it to a recorded reference."""
        parse_utc(self.document["captured_at"])
        if expected is None:
            return
        reference = self.reference()
        if expected.get("sha256") != reference["sha256"]:
            raise ValueError("snapshot sha256 does not match the recorded reference")
        if expected.get("state_hash") != reference["state_hash"]:
            raise ValueError("snapshot state_hash does not match the recorded reference")


def write_snapshot(path: str | Path, document: dict[str, Any]) -> Snapshot:
    """Write a snapshot deterministically and return it with its hashes."""
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    document = dict(document)
    document.setdefault("schema", SNAPSHOT_SCHEMA)
    document.setdefault("captured_at", utc_now())
    # One write: the file bytes are what ``sha256`` hashes, so rewriting would
    # invalidate the reference the resolution commits to.
    target.write_text(canonical_json(document) + "\n", encoding="utf-8")
    return Snapshot.load(target)


async def capture_chain_snapshot(chain: Any, netuid: int, block: int) -> dict[str, Any]:
    """Read the chain state a threshold resolution depends on, at one block.

    ``queries`` holds the raw Subtensor storage values (ints/strings only) and
    ``metagraph`` one row per neuron, so the outcome can be recomputed from the
    file alone.
    """
    from bittensor._generated import storage

    info = await chain.client.chain.block_info(block=block)
    previous = await chain.client.chain.block_info(block=max(1, int(block) - 1))
    view = await chain.client.at(block)
    subnet = await chain.client.subnets.subnet(netuid=int(netuid), block=block)
    metagraph = await chain.client.subnets.metagraph(netuid=int(netuid), block=block)
    hyperparameters = await chain.client.subnets.subnet_hyperparameters(
        netuid=int(netuid), block=block
    )
    def vector(name: str) -> list[int]:
        return [int(value) for value in (raw_values.get(name) or [])]

    raw_values: dict[str, Any] = {}
    for name, item in (
        ("Incentive", storage.SubtensorModule.Incentive),
        ("Emission", storage.SubtensorModule.Emission),
        ("ValidatorPermit", storage.SubtensorModule.ValidatorPermit),
    ):
        raw_values[name] = await view.query(item, [int(netuid)])

    queries = {
        "SubnetworkN": [
            int(netuid),
            int(await view.query(storage.SubtensorModule.SubnetworkN, [int(netuid)])),
        ],
        "Incentive": [int(netuid), vector("Incentive")],
        "Emission": [int(netuid), vector("Emission")],
        "ValidatorPermit": [int(netuid), vector("ValidatorPermit")],
        "MaxAllowedUids": [
            int(netuid),
            int(await view.query(storage.SubtensorModule.MaxAllowedUids, [int(netuid)])),
        ],
        "SubnetTempo": [int(netuid), int(subnet.tempo)],
        "SubnetBurn": [int(netuid), int(subnet.burn.rao)],
        "RegistrationAllowed": [int(netuid), bool(hyperparameters["registration_allowed"])],
    }
    rows = [
        {
            "uid": int(neuron.uid),
            "hotkey": neuron.hotkey,
            "coldkey": neuron.coldkey,
            "active": bool(neuron.active),
            "validator_permit": bool(neuron.validator_permit),
            "alpha_stake_rao": int(neuron.alpha_stake.rao),
            "tao_stake_rao": int(neuron.tao_stake.rao),
            "emission_rao": int(neuron.emission.rao),
            "last_update": int(neuron.last_update),
        }
        for neuron in metagraph.neurons
    ]
    return {
        "schema": SNAPSHOT_SCHEMA,
        "chain_id": chain.network,
        "anchor": {
            "block_number": int(info["number"]),
            "block_hash": info["hash"],
            "timestamp": _utc_z(info["timestamp"]),
        },
        "previous_block": {
            "block_number": int(previous["number"]),
            "block_hash": previous["hash"],
            "timestamp": _utc_z(previous["timestamp"]),
        },
        "captured_at": utc_now(),
        "queries": queries,
        "metagraph": sorted(rows, key=lambda row: row["uid"]),
    }
