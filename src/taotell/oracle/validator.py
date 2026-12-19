"""The oracle validator loop.

A validator does four things, all of them reads of pinned public data followed
by a pure step from ``engine.py``:

    open     data-chain section at the round's open time      -> round.json
    close    sealed commitments + registry at the close block -> sealed.json
    reveal   drand signature of the round                     -> sheets.json
    resolve  data-chain section at a resolve time             -> resolution-<h>.json

After a resolution it scores the window and writes an epoch, then sets weights.
Miners never contact it. It holds no state that is not in the bundle, every
step is skipped when its output file exists, and events are processed in
schedule-time order, so a validator that was down for a day replays the same
steps from the archive and ends with the same files.
"""

from __future__ import annotations

import asyncio
import time
from dataclasses import dataclass, field
from typing import Any

from taotell.oracle import chainio, data, engine
from taotell.oracle.store import Bundle, Config

# How long after a schedule time the validator waits before reading its anchor,
# so the first block at or after that time is finalized.
FINALITY_MARGIN = 45
# State older than this is read from the archive endpoint.
LITE_STATE_SECONDS = 2 * 3600
WEIGHT_INTERVAL_BLOCKS = 100


@dataclass
class Clients:
    """Lazily opened chain connections, reopened after an error."""

    config: Config
    _open: dict[str, Any] = field(default_factory=dict)

    async def get(self, role: str) -> Any:
        if role not in self._open:
            if role == "archive":
                endpoint = data.ARCHIVE_ENDPOINTS.get(self.config.data_network, self.config.data_network)
            elif role == "data":
                endpoint = self.config.data_network
            else:
                endpoint = self.config.scoring_network
            self._open[role] = await data.connect(endpoint)
        return self._open[role]

    async def reset(self) -> None:
        for client in self._open.values():
            try:
                await client.close()
            except Exception:  # noqa: BLE001, S110 - closing a broken connection
                pass
        self._open.clear()


@dataclass
class OracleValidator:
    bundle: Bundle
    config: Config
    wallet: Any | None = None  # None: compute and store, never set weights
    clients: Clients | None = None
    log: list[str] = field(default_factory=list)

    def __post_init__(self) -> None:
        if self.clients is None:
            self.clients = Clients(self.config)

    def _note(self, message: str) -> None:
        self.log.append(message)

    # --- pinned reads -------------------------------------------------------

    async def _section_at(self, moment: int, now: int) -> dict:
        """The data-chain section anchored at a schedule time (cached in the bundle)."""
        path = self.bundle.section_path(moment)
        stored = self.bundle.read(path)
        if stored is not None:
            return stored
        old = now - moment > LITE_STATE_SECONDS
        client = await self.clients.get("archive" if old else "data")
        pace = data.ARCHIVE_PACE_SECONDS if old else 0.0
        pinned = await data.anchor(client, moment, chain=self.config.data_network, pace=pace)
        section = await data.section(client, pinned, pace=pace)
        self.bundle.write(path, section)
        self._note(f"section {moment} -> block {section['block']}")
        return section

    async def prefetch(self, index: int = 0) -> int:
        """Fetch the history sections a round needs, before the round opens."""
        schedule = self.config.schedule
        now = int(time.time())
        fetched = 0
        try:
            for offset in range(self.config.factory.lookback_rounds, 0, -1):
                moment = schedule.genesis + (index - offset) * schedule.period
                if moment + FINALITY_MARGIN <= now:
                    await self._section_at(moment, now)
                    fetched += 1
        finally:
            await self.close()
        return fetched

    # --- events -------------------------------------------------------------

    def _events(self, now: int) -> list[tuple[int, int, str, int, int]]:
        schedule = self.config.schedule
        latest = schedule.latest_opened(now - FINALITY_MARGIN)
        if latest is None:
            return []
        events: list[tuple[int, int, str, int, int]] = []
        for index in range(latest + 1):
            events.append((schedule.opens_at(index), 0, "open", index, 0))
            events.append((schedule.closes_at(index), 1, "close", index, 0))
            events.append((schedule.reveals_at(index), 2, "reveal", index, 0))
            for horizon in schedule.horizons:
                events.append((schedule.resolves_at(index, horizon), 3, "resolve", index, horizon))
        return sorted(event for event in events if event[0] + FINALITY_MARGIN <= now)

    def _done(self, kind: str, index: int, horizon: int) -> bool:
        if kind == "open":
            return self.bundle.exists(self.bundle.round_path(index, "round"))
        if kind == "close":
            return self.bundle.exists(self.bundle.round_path(index, "sealed"))
        if kind == "reveal":
            return self.bundle.exists(self.bundle.round_path(index, "sheets"))
        return self.bundle.exists(self.bundle.resolution_path(index, horizon))

    async def _open(self, index: int, now: int) -> None:
        schedule = self.config.schedule
        for offset in range(self.config.factory.lookback_rounds, 0, -1):
            await self._section_at(schedule.genesis + (index - offset) * schedule.period, now)
        section = await self._section_at(schedule.opens_at(index), now)
        document = engine.build_round_document(self.bundle, self.config, index, section)
        self.bundle.write(self.bundle.round_path(index, "round"), document)
        self._note(f"round {index} opened with {len(document['questions'])} questions")

    async def _close(self, index: int) -> None:
        schedule = self.config.schedule
        client = await self.clients.get("scoring")
        anchor = await data.anchor(client, schedule.closes_at(index), chain=self.config.scoring_network)
        sealed = await chainio.sealed_at(client, self.config.netuid, anchor["block"])
        registry = await data.registry(client, self.config.netuid, anchor["block"])
        document = engine.sealed_document(index, anchor, registry, sealed, schedule.reveal_round(index))
        self.bundle.write(self.bundle.round_path(index, "sealed"), document)
        self._note(f"round {index} closed at block {anchor['block']} with {len(document['sealed'])} sealed sheets")

    async def _reveal(self, index: int) -> None:
        round_doc = self.bundle.read(self.bundle.round_path(index, "round"))
        sealed_doc = self.bundle.read(self.bundle.round_path(index, "sealed"))
        if round_doc is None or sealed_doc is None:
            raise LookupError(f"round {index} is not closed yet")
        signature = await asyncio.to_thread(chainio.drand_signature, int(round_doc["reveal_round"]))
        document = engine.sheets_document(round_doc, sealed_doc, signature)
        self.bundle.write(self.bundle.round_path(index, "sheets"), document)
        self._note(
            f"round {index} revealed: {len(document['sheets'])} admitted, {len(document['rejected'])} rejected"
        )

    async def _resolve(self, index: int, horizon: int, now: int) -> None:
        schedule = self.config.schedule
        round_doc = self.bundle.read(self.bundle.round_path(index, "round"))
        if round_doc is None:
            raise LookupError(f"round {index} has no questions yet")
        moment = schedule.resolves_at(index, horizon)
        section = await self._section_at(moment, now)
        document = engine.resolution_document(round_doc, horizon, schedule.batch_id(index, horizon), section)
        self.bundle.write(self.bundle.resolution_path(index, horizon), document)
        self.bundle.write(self.bundle.epoch_path(moment), engine.epoch_document(self.bundle, self.config, moment))
        decided = sum(1 for value in document["outcomes"].values() if value is not None)
        self._note(f"round {index} +{horizon // 3600}h resolved {decided} questions at block {section['block']}")

    async def advance(self, now: int | None = None, max_events: int = 50) -> dict:
        """Process every due event in schedule order. Returns a report."""
        now = int(time.time()) if now is None else int(now)
        self.log = []
        processed = 0
        waiting: str | None = None
        for moment, _priority, kind, index, horizon in self._events(now):
            if self._done(kind, index, horizon):
                continue
            if processed >= max_events:
                waiting = "more events pending"
                break
            try:
                if kind == "open":
                    await self._open(index, now)
                elif kind == "close":
                    await self._close(index)
                elif kind == "reveal":
                    await self._reveal(index)
                else:
                    await self._resolve(index, horizon, now)
                processed += 1
            except LookupError as error:
                waiting = f"{kind} {index}: {error}"
                break
            except Exception as error:  # noqa: BLE001 - reconnect and retry on the next tick
                waiting = f"{kind} {index} failed: {type(error).__name__}: {error}"
                await self.clients.reset()
                break
        report = {"now": now, "processed": processed, "waiting": waiting, "log": list(self.log)}
        if self.wallet is not None:
            try:
                report["weights"] = await self.push_weights()
            except Exception as error:  # noqa: BLE001 - a rejected push is retried next tick
                report["weights"] = {"pushed": False, "reason": f"{type(error).__name__}: {error}"}
                await self.clients.reset()
        return report

    # --- weights ------------------------------------------------------------

    async def push_weights(self) -> dict:
        """Set the latest epoch's vector on chain when it changed or went stale."""
        import bittensor as bt

        epoch = self.bundle.latest_epoch()
        client = await self.clients.get("scoring")
        head = int(await client.block())
        state = self.bundle.read("validator/weights.json") or {}
        if state.get("u16") and head - int(state.get("block") or 0) < WEIGHT_INTERVAL_BLOCKS:
            same_epoch = state.get("epoch") == (None if epoch is None else epoch["batch_time"])
            if same_epoch:
                return {"pushed": False, "reason": "unchanged inside the interval", "block": state.get("block")}
        metagraph = await client.subnets.metagraph(netuid=self.config.netuid, commitments=False)
        uid_of = {neuron.hotkey: int(neuron.uid) for neuron in metagraph.neurons}
        burn_hotkey = next((hotkey for hotkey, uid in uid_of.items() if uid == 0), None)
        vector = engine.chain_vector(epoch, burn_hotkey)
        if not vector:
            return {"pushed": False, "reason": "empty vector"}
        same = state.get("u16") == vector
        if same and head - int(state.get("block") or 0) < WEIGHT_INTERVAL_BLOCKS:
            return {"pushed": False, "reason": "unchanged inside the interval", "block": state.get("block")}
        pairs = sorted((uid_of[hotkey], weight) for hotkey, weight in vector.items() if hotkey in uid_of)
        if not pairs:
            return {"pushed": False, "reason": "no weight target is registered"}
        result = await client.execute(
            bt.SetWeights(
                netuid=self.config.netuid,
                uids=[uid for uid, _ in pairs],
                weights=[weight for _, weight in pairs],
            ),
            self.wallet,
        )
        outcome = {
            "pushed": bool(result.success),
            "block": head,
            "extrinsic": getattr(result, "extrinsic_id", None),
            "message": str(getattr(result, "message", "")),
            "epoch": None if epoch is None else epoch["batch_time"],
            "u16": vector,
            "uids": dict(pairs),
        }
        if result.success:
            self.bundle.write("validator/weights.json", outcome)
        return outcome

    async def close(self) -> None:
        await self.clients.reset()


async def run_forever(validator: OracleValidator, interval: float = 20.0, once: bool = False) -> None:
    try:
        while True:
            report = await validator.advance()
            for line in report["log"]:
                print(line, flush=True)
            weights = report.get("weights") or {}
            if weights.get("pushed"):
                print(f"weights set at block {weights['block']}: {weights['uids']}", flush=True)
            if once:
                if report["waiting"]:
                    print(f"waiting: {report['waiting']}", flush=True)
                return
            validator.bundle.write(
                "validator/heartbeat.json",
                {"at": report["now"], "waiting": report["waiting"], "weights": weights},
            )
            await asyncio.sleep(interval if report["processed"] == 0 else 1.0)
    finally:
        await validator.close()
