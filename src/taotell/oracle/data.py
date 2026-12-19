"""Pinned chain reads: anchors, sections and the scoring-chain registry.

Everything the oracle knows about the world comes through these three reads,
each pinned to one block:

    anchor(time)       first block whose Timestamp.Now is at or after a time
    section(block)     the storage values the question factory reads (data chain)
    registry(block)    the hotkeys registered on the subnet (scoring chain)

The public finney entrypoint keeps roughly three hours of state; older blocks
need an archive endpoint, which rate-limits bursts of historical reads. A
validator that stays up reads every anchor while it is recent. Backfills (the
volatility history before the first round, or a second validator catching up)
go through the archive, paced by :data:`ARCHIVE_PACE_SECONDS` and retried.
"""

from __future__ import annotations

import asyncio
from typing import Any

ARCHIVE_ENDPOINTS = {"finney": "wss://archive.chain.opentensor.ai:443"}
SLOT_MS = 12_000
ARCHIVE_PACE_SECONDS = 1.0
RETRY_DELAYS = (5.0, 20.0, 45.0, 90.0)


async def connect(network: str) -> Any:
    """A client for a network name (``finney``, ``test``) or a ws(s):// endpoint."""
    import bittensor as bt

    if network.startswith(("ws://", "wss://")):
        client = bt.Client(network, archive_endpoints=[], fallback_endpoints=[])
        await client.connect()
        return client
    return await bt.Subtensor(network=network)


async def retrying(call: Any, *, pace: float = 0.0) -> Any:
    """Run ``call()`` and retry on transient or rate-limit errors."""
    last: Exception | None = None
    for delay in (0.0, *RETRY_DELAYS):
        if delay:
            await asyncio.sleep(delay)
        try:
            result = await call()
            if pace:
                await asyncio.sleep(pace)
            return result
        except Exception as error:  # noqa: BLE001 - the transport raises many types
            last = error
    raise RuntimeError(f"chain read failed after retries: {last}") from last


async def _timestamp_ms(client: Any, block: int, pace: float) -> int:
    from bittensor._generated import storage as st

    return int(await retrying(lambda: client.query(st.Timestamp.Now, block=block), pace=pace))


async def anchor(client: Any, unix_seconds: int, *, chain: str, pace: float = 0.0) -> dict:
    """First block with ``Timestamp.Now >= unix_seconds``.

    Interpolation search on the block timestamp. The result is exact, not
    estimated: it is returned only after reading ``ts(block) >= T`` and
    ``ts(block - 1) < T``. Raises ``LookupError`` while the finalized head is
    still before the time.
    """
    target_ms = int(unix_seconds) * 1000
    high = int(await retrying(client.finalized_block))
    high_ms = await _timestamp_ms(client, high, pace)
    if high_ms < target_ms:
        raise LookupError("the finalized head is still before the anchor time")

    low: int | None = None
    low_ms = 0
    margin = 1
    while low is None:
        probe = max(1, high - (high_ms - target_ms) // SLOT_MS - margin)
        probe_ms = await _timestamp_ms(client, probe, pace)
        if probe_ms < target_ms:
            low, low_ms = probe, probe_ms
        elif probe == 1:
            raise LookupError("the anchor time is before block 1")
        else:
            high, high_ms, margin = probe, probe_ms, margin * 8

    while high - low > 1:
        probe = low + -(-(target_ms - low_ms) // SLOT_MS)
        probe = min(max(probe, low + 1), high - 1)
        probe_ms = await _timestamp_ms(client, probe, pace)
        if probe_ms >= target_ms:
            high, high_ms = probe, probe_ms
        else:
            low, low_ms = probe, probe_ms

    info = await retrying(lambda: client.chain.block_info(block=high), pace=pace)
    return {
        "chain": chain,
        "block": high,
        "hash": str(info["hash"]),
        "timestamp_ms": high_ms,
        "previous_timestamp_ms": low_ms,
    }


def _bits(value: Any) -> int:
    if value is None:
        return 0
    return int(value["bits"]) if isinstance(value, dict) else int(value)


async def section(client: Any, pinned: dict, *, pace: float = 0.0) -> dict:
    """The factory's inputs at one pinned block of the data chain.

    Only registered netuids are included: raw storage returns defaults (not
    errors) for a netuid that does not exist.
    """
    from bittensor._generated import storage as st

    module = st.SubtensorModule
    block = int(pinned["block"])
    view = await retrying(lambda: client.at(block), pace=pace)
    added = await retrying(lambda: view.query_map(module.NetworksAdded), pace=pace)
    netuids = sorted(int(key) for key, present in added if present and int(key) != 0)
    keys = [[netuid] for netuid in netuids]
    tao, alpha, moving, emission, registered = await asyncio.gather(
        retrying(lambda: view.query_batch(module.SubnetTAO, keys), pace=pace),
        retrying(lambda: view.query_batch(module.SubnetAlphaIn, keys), pace=pace),
        retrying(lambda: view.query_batch(module.SubnetMovingPrice, keys), pace=pace),
        retrying(lambda: view.query_batch(module.SubnetTaoInEmission, keys), pace=pace),
        retrying(lambda: view.query_batch(module.NetworkRegisteredAt, keys), pace=pace),
    )
    subnets = {
        str(netuid): {
            "tao": int(tao[index] or 0),
            "alpha": int(alpha[index] or 0),
            "moving_price_bits": _bits(moving[index]),
            "tao_in_emission": int(emission[index] or 0),
            "registered_at": int(registered[index] or 0),
        }
        for index, netuid in enumerate(netuids)
    }
    return {
        "chain": pinned["chain"],
        "block": block,
        "hash": pinned["hash"],
        "timestamp_ms": int(pinned["timestamp_ms"]),
        "subnets": subnets,
    }


async def registry(client: Any, netuid: int, block: int) -> dict[str, dict]:
    """``{hotkey: {"uid", "registered_at"}}`` on the scoring subnet at a block."""
    metagraph = await retrying(
        lambda: client.subnets.metagraph(netuid=int(netuid), block=int(block), commitments=False)
    )
    return {
        neuron.hotkey: {
            "uid": int(neuron.uid),
            "registered_at": int(neuron.block_at_registration or 0),
        }
        for neuron in metagraph.neurons
    }
