"""Chain access for the subnet runtime (bittensor v11 intents).

The wrapper keeps every chain read or write in one place so the miner,
validator and scripts never build extrinsics themselves. All amounts are RAO
strings, all times RFC3339 UTC, all hashes as returned by the chain.
"""

from __future__ import annotations

from typing import Any, Self

import bittensor as bt

from .canonical import SCHEMA, utc_now


def _result_payload(result: bt.ExtrinsicResult) -> dict[str, Any]:
    """JSON-safe summary of an extrinsic result (recorded as evidence)."""
    return {
        "schema": SCHEMA,
        "success": bool(result.success),
        "message": result.message,
        "block_hash": result.block_hash,
        "extrinsic_id": result.extrinsic_id,
        "explorer_url": result.explorer_url,
        "error": getattr(result.error, "code", None) if result.error else None,
        "data": {key: value for key, value in (result.data or {}).items()},
        "recorded_at": utc_now(),
    }


def _balance_rao(balance: Any) -> str:
    """``Balance`` -> RAO string (integers only, contract §0)."""
    return str(int(getattr(balance, "rao", balance)))


def hotkey_of(wallet: Any) -> str:
    """Hotkey address for a ``Wallet`` or a bare keypair (local dev chains)."""
    try:
        return wallet.hotkeypub.ss58_address
    except Exception:  # noqa: BLE001 - a public-key file may simply be absent
        hotkey = getattr(wallet, "hotkey", None)
    return hotkey.ss58_address if hotkey is not None else wallet.ss58_address


class SubnetChain:
    """Async chain client bound to one network (``test``, ``finney`` or a ws://)."""

    def __init__(self, network: str = "test") -> None:
        self.network = network
        self._client: bt.Client | None = None

    async def __aenter__(self) -> Self:
        await self.connect()
        return self

    async def __aexit__(self, *_exc: object) -> None:
        await self.close()

    async def connect(self) -> None:
        if self._client is None:
            self._client = await bt.Subtensor(network=self.network)

    async def close(self) -> None:
        if self._client is not None:
            await self._client.close()
            self._client = None

    @property
    def client(self) -> bt.Client:
        if self._client is None:
            raise RuntimeError("SubnetChain is not connected; use `async with` or await connect()")
        return self._client

    # --- reads ------------------------------------------------------------

    async def head(self) -> dict[str, Any]:
        """Current head block as a ``BlockRef`` (contract §0)."""
        number = await self.client.block()
        info = await self.client.chain.block_info(block=number)
        return {
            "chain_id": self.network,
            "block_number": int(info["number"]),
            "block_hash": info["hash"],
            "timestamp": info["timestamp"],
        }

    async def block_at_or_after(self, moment: str, timeout_seconds: float = 180.0) -> dict[str, Any]:
        """First block whose timestamp is at or after ``moment`` (RFC3339 UTC).

        Waits for the chain head to pass ``moment`` first, because block
        timestamps lag wall clock time by a few seconds.
        """
        import asyncio
        import time
        from datetime import datetime

        from .canonical import parse_utc

        target = parse_utc(moment)
        deadline = time.monotonic() + timeout_seconds
        while True:
            head = await self.head()
            head_time = datetime.fromisoformat(head["timestamp"])
            if head_time >= target:
                break
            if time.monotonic() > deadline:
                raise LookupError(
                    f"chain head is before {moment} after {timeout_seconds:.0f}s"
                )
            await asyncio.sleep(2)
        low, high = 1, head["block_number"]
        found: dict[str, Any] | None = None
        while low <= high:
            middle = (low + high) // 2
            info = await self.client.chain.block_info(block=middle)
            stamp = datetime.fromisoformat(info["timestamp"])
            if stamp >= target:
                found = {
                    "chain_id": self.network,
                    "block_number": int(info["number"]),
                    "block_hash": info["hash"],
                    "timestamp": info["timestamp"],
                }
                high = middle - 1
            else:
                low = middle + 1
        if found is None:
            raise LookupError(f"chain head is before {moment}")
        return found

    async def balance_rao(self, ss58_address: str) -> str:
        return _balance_rao(await self.client.balances.balance(coldkey_ss58=ss58_address))

    async def subnet_exists(self, netuid: int) -> bool:
        states = await self.client.subnets.subnet_states()
        return int(netuid) in states

    async def network_registration_cost_rao(self) -> str:
        """Cost of creating a new subnet."""
        return _balance_rao(await self.client.subnets.subnet_registration_cost())

    async def neuron_registration_cost_rao(self, netuid: int) -> str:
        """Burn cost of registering a hotkey on an existing subnet."""
        subnet = await self.client.subnets.subnet(netuid=int(netuid))
        return _balance_rao(subnet.burn)

    async def uid_of(self, netuid: int, hotkey_ss58: str) -> int | None:
        return await self.client.neurons.uid(netuid=int(netuid), hotkey_ss58=hotkey_ss58)

    async def metagraph(self, netuid: int) -> Any:
        return await self.client.subnets.metagraph(netuid=int(netuid))

    # --- writes -----------------------------------------------------------

    async def register_subnet(self, wallet: bt.Wallet) -> dict[str, Any]:
        """Create a subnet owned by ``wallet``'s coldkey; returns netuid + tx."""
        before = {info.netuid for info in await self.client.subnets.all()}
        result = await self.client.execute(bt.RegisterSubnet(), wallet)
        payload = _result_payload(result)
        netuid = (result.data or {}).get("netuid")
        if netuid is None:
            after = {info.netuid for info in await self.client.subnets.all()}
            created = sorted(after - before)
            netuid = created[0] if len(created) == 1 else None
        payload["netuid"] = None if netuid is None else int(netuid)
        return payload

    async def register_neuron(self, netuid: int, wallet: bt.Wallet) -> dict[str, Any]:
        """Register the wallet's hotkey on ``netuid`` by paying the burn cost."""
        result = await self.client.execute(bt.BurnedRegister(netuid=int(netuid)), wallet)
        payload = _result_payload(result)
        payload["uid"] = await self.uid_of(netuid, hotkey_of(wallet))
        return payload

    async def start_subnet(self, netuid: int, wallet: bt.Wallet) -> dict[str, Any]:
        """Activate a freshly registered subnet (owner only)."""
        return _result_payload(await self.client.execute(bt.StartCall(netuid=int(netuid)), wallet))

    async def set_weights(
        self, netuid: int, u16_weights: dict[str, int], wallet: bt.Wallet
    ) -> dict[str, Any]:
        """Set validator weights from ``{hotkey: u16}``; resolves UIDs first."""
        metagraph = await self.metagraph(int(netuid))
        uid_of = {neuron.hotkey: neuron.uid for neuron in metagraph.neurons}
        uids: list[int] = []
        weights: list[int] = []
        missing: list[str] = []
        for hotkey, weight in u16_weights.items():
            uid = uid_of.get(hotkey)
            if uid is None:
                missing.append(hotkey)
                continue
            uids.append(int(uid))
            weights.append(int(weight))
        if not uids:
            raise ValueError("no weight target is registered on the subnet: " + ", ".join(missing))
        result = await self.client.execute(bt.SetWeights(netuid=int(netuid), uids=uids, weights=weights), wallet)
        payload = _result_payload(result)
        payload["uids"] = uids
        payload["weights"] = weights
        payload["skipped_not_registered"] = missing
        return payload
