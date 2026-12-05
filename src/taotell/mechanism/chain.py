"""Read the four settlement fields straight from SubtensorModule storage.

Field mapping (see docs/mechanism.md for the prose version):

==================  =====================================================  ==========
field               storage item                                           unit
==================  =====================================================  ==========
registered_miners   SubtensorModule::SubnetworkN[netuid]                   count (u16)
validators          count(true) in SubtensorModule::ValidatorPermit[netuid] count
emission_total      sum(SubtensorModule::Emission[netuid]) / 1e9            TAO
top1_of_earning     max(Emission[netuid]) / sum(Emission[netuid])          ratio
==================  =====================================================  ==========

``Emission[netuid]`` is a ``Vec<u64>`` of per-UID emission in rao at the
snapshot block; ``SubnetworkN`` is the number of registered UIDs. All reads are
pinned to one finalized block hash so the four fields are mutually consistent.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from ._xxhash import storage_prefix
from .rpc import SubstrateRpc

PALLET = "SubtensorModule"

NETWORKS: dict[str, str] = {
    "mainnet": "wss://entrypoint-finney.opentensor.ai:443",
    "testnet": "wss://test.finney.opentensor.ai:443",
}

RAO_PER_TAO = 1_000_000_000


class ChainDataError(RuntimeError):
    """Storage returned something the mechanism cannot interpret."""


def decode_u16(data: bytes) -> int:
    if len(data) < 2:
        raise ChainDataError(f"expected u16, got {len(data)} bytes")
    return int.from_bytes(data[:2], "little")


def decode_u64(data: bytes) -> int:
    if len(data) < 8:
        raise ChainDataError(f"expected u64, got {len(data)} bytes")
    return int.from_bytes(data[:8], "little")


def decode_bool(data: bytes) -> bool:
    if len(data) < 1 or data[0] not in (0, 1):
        raise ChainDataError(f"expected bool, got {data[:1].hex()}")
    return data[0] == 1


def decode_compact_length(data: bytes) -> tuple[int, int]:
    """Return (value, bytes_consumed) for a SCALE compact integer."""
    if not data:
        raise ChainDataError("empty compact")
    mode = data[0] & 0x03
    if mode == 0:
        return data[0] >> 2, 1
    if mode == 1:
        if len(data) < 2:
            raise ChainDataError("truncated compact u16")
        return int.from_bytes(data[:2], "little") >> 2, 2
    if mode == 2:
        if len(data) < 4:
            raise ChainDataError("truncated compact u32")
        return int.from_bytes(data[:4], "little") >> 2, 4
    byte_len = (data[0] >> 2) + 4
    if len(data) < 1 + byte_len:
        raise ChainDataError("truncated compact big")
    return int.from_bytes(data[1 : 1 + byte_len], "little"), 1 + byte_len


def decode_vec_u64(data: bytes) -> list[int]:
    length, offset = decode_compact_length(data)
    end = offset + 8 * length
    if len(data) < end:
        raise ChainDataError(f"Vec<u64> truncated: want {end} bytes, have {len(data)}")
    return [int.from_bytes(data[i : i + 8], "little") for i in range(offset, end, 8)]


def decode_vec_bool(data: bytes) -> list[bool]:
    length, offset = decode_compact_length(data)
    end = offset + length
    if len(data) < end:
        raise ChainDataError(f"Vec<bool> truncated: want {end} bytes, have {len(data)}")
    values = data[offset:end]
    if any(b not in (0, 1) for b in values):
        raise ChainDataError("Vec<bool> contains a non-boolean byte")
    return [b == 1 for b in values]


def map_key(item: str, encoded_key: bytes) -> bytes:
    """Storage key for a map whose hasher is Identity (raw SCALE key)."""
    return storage_prefix(PALLET, item) + encoded_key


def _key(item: str, netuid: int) -> bytes:
    if not 0 <= netuid <= 0xFFFF:
        raise ValueError(f"netuid out of u16 range: {netuid}")
    return map_key(item, netuid.to_bytes(2, "little"))


@dataclass(frozen=True)
class SubnetFields:
    netuid: int
    exists: bool
    registered_miners: int | None
    validators: int | None
    emission_total_rao: int | None
    top1_emission_rao: int | None
    top1_uid: int | None
    uid_count_permits: int | None
    uid_count_emission: int | None
    error: str | None = None

    def to_snapshot(self) -> dict[str, Any]:
        emission_total = None
        top1 = None
        if self.emission_total_rao is not None:
            emission_total = round(self.emission_total_rao / RAO_PER_TAO, 9)
        if self.emission_total_rao and self.top1_emission_rao is not None:
            top1 = round(self.top1_emission_rao / self.emission_total_rao, 6)
        return {
            "netuid": self.netuid,
            "exists": self.exists,
            "registered_miners": self.registered_miners,
            "validators": self.validators,
            "emission_total": emission_total,
            "emission_total_rao": self.emission_total_rao,
            "top1_of_earning": top1,
            "top1_emission_rao": self.top1_emission_rao,
            "top1_uid": self.top1_uid,
            "uid_count_permits": self.uid_count_permits,
            "uid_count_emission": self.uid_count_emission,
            "error": self.error,
        }


def read_subnet(rpc: SubstrateRpc, netuid: int, block_hash: str) -> SubnetFields:
    added_raw = rpc.storage(_key("NetworksAdded", netuid), block_hash)
    exists = bool(added_raw and decode_bool(added_raw))
    n_raw = rpc.storage(_key("SubnetworkN", netuid), block_hash)
    registered = decode_u16(n_raw) if n_raw else None
    permits_raw = rpc.storage(_key("ValidatorPermit", netuid), block_hash)
    emission_raw = rpc.storage(_key("Emission", netuid), block_hash)

    if not exists:
        return SubnetFields(netuid, False, None, None, None, None, None, None, None, "subnet not in NetworksAdded")
    if registered is None:
        return SubnetFields(netuid, True, None, None, None, None, None, None, None, "SubnetworkN missing")

    permits: list[bool] | None = None
    emission: list[int] | None = None
    error = None
    try:
        permits = decode_vec_bool(permits_raw) if permits_raw else []
    except ChainDataError as exc:
        error = f"ValidatorPermit: {exc}"
    try:
        emission = decode_vec_u64(emission_raw) if emission_raw else []
    except ChainDataError as exc:
        error = (error + "; " if error else "") + f"Emission: {exc}"

    if permits is not None and len(permits) != registered:
        error = (error + "; " if error else "") + (
            f"ValidatorPermit length {len(permits)} != SubnetworkN {registered}"
        )
        permits = None
    if emission is not None and len(emission) != registered:
        error = (error + "; " if error else "") + (
            f"Emission length {len(emission)} != SubnetworkN {registered}"
        )
        emission = None

    validators = sum(1 for p in permits if p) if permits is not None else None
    total_rao = sum(emission) if emission is not None else None
    top1_rao = None
    top1_uid = None
    if emission:
        top1_uid = max(range(len(emission)), key=lambda i: emission[i])
        top1_rao = emission[top1_uid]
    return SubnetFields(
        netuid=netuid,
        exists=True,
        registered_miners=registered,
        validators=validators,
        emission_total_rao=total_rao,
        top1_emission_rao=top1_rao,
        top1_uid=top1_uid,
        uid_count_permits=len(permits) if permits is not None else None,
        uid_count_emission=len(emission) if emission is not None else None,
        error=error,
    )


def capture_chain_fields(
    netuids: list[int], network: str = "mainnet", endpoint: str | None = None
) -> dict[str, Any]:
    """Capture the four fields for each netuid at one finalized block."""
    url = endpoint or NETWORKS.get(network)
    if not url:
        raise ValueError(f"unknown network {network!r}; known: {sorted(NETWORKS)}")
    with SubstrateRpc(url) as rpc:
        head_hash = rpc.finalized_head()
        head = rpc.header(head_hash)
        block_number = int(head["number"], 16) if isinstance(head["number"], str) else int(head["number"])
        chain_name = rpc.request("system_chain")
        subnets = {}
        for netuid in netuids:
            fields = read_subnet(rpc, netuid, head_hash)
            subnets[str(netuid)] = fields.to_snapshot()
        return {
            "network": network,
            "endpoint": url,
            "chain": chain_name,
            "block": block_number,
            "block_hash": head_hash,
            "finalized": True,
            "subnets": subnets,
        }
