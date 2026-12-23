"""The oracle miner: answer the open round and seal the sheet on chain.

A miner needs the round's questions and the public history. Both are in the
bundle a validator publishes (and both can be recomputed from the chain with
the same code). It then makes one chain call per round: a drand-timelocked
``Commitments.set_commitment`` signed by its hotkey. There is no validator
endpoint to reach, no reveal step, and nothing to keep secret after sealing.

Besides the reference strategies this module carries the adversarial miners
that run on the testnet next to the honest ones, so the defences in
``contribution.py`` are exercised by real chain traffic:

    coin        50% on everything
    reference   the public reference on everything
    noise       the reference plus random noise
    clone:<s>   exactly what strategy <s> answers (a second identity, same model)
    jitter:<s>  strategy <s> plus small random noise (a disguised second identity)
    replay:<hk> the ciphertext bytes of another hotkey, copied from chain state
    late:<s>    strategy <s>, sealed after the close block
"""

from __future__ import annotations

import asyncio
import random
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from taotell.oracle import chainio, data, engine, factory
from taotell.oracle import sheet as sheet_format
from taotell.oracle.store import Bundle, Config
from taotell.oracle.strategies import STRATEGIES, Strategy, make

# Do not start a sheet this close to the close time: the extrinsic must be in a
# block before the close anchor.
SEAL_DEADLINE_MARGIN = 90
ADVERSARIAL = ("coin", "reference", "noise")


def replay_strategy(bundle: Bundle, config: Config, strategy: Strategy, upto: int) -> None:
    """Feed a strategy every stored round before ``upto`` and the outcomes
    resolved before round ``upto`` opens, exactly as it would have seen them."""
    schedule = config.schedule
    cutoff = schedule.opens_at(upto)
    for index in bundle.round_indices():
        if index >= upto:
            break
        round_doc = bundle.read(bundle.round_path(index, "round"))
        if round_doc is None:
            continue
        questions = [factory.Question.from_json(q) for q in round_doc["questions"]]
        if index not in strategy.seen_rounds:
            strategy.forecast(questions, engine.history_sections(bundle, config, index), schedule.period)
        for horizon in schedule.horizons:
            if schedule.resolves_at(index, horizon) >= cutoff:
                continue
            resolution = bundle.read(bundle.resolution_path(index, horizon))
            for question_id, outcome in (resolution or {}).get("outcomes", {}).items():
                if outcome is not None:
                    strategy.observe(question_id, int(outcome))


def pretrain(strategy: Strategy, dataset: Path | None = None) -> int:
    """Warm-start a strategy on recorded mainnet history before the season.

    Replays the bundled sections through the live factory and keeps the design
    rows and outcomes under a ``pre:`` prefix, so they never collide with live
    question ids. Returns the number of labelled rows added. Training data is a
    miner's own business; the validator never sees it.
    """
    from taotell.oracle import backtest

    path = dataset or _dataset_path()
    if path is None or not path.exists():
        return 0
    scratch = make(strategy.name)
    backtest.replay(backtest.load_sections(path), [scratch])
    added = 0
    for question_id, label in scratch.labels.items():
        key = f"pre:{question_id}"
        strategy.rows[key] = scratch.rows[question_id]
        strategy.family_of[key] = scratch.family_of[question_id]
        strategy.labels[key] = label
        added += 1
    return added


def _dataset_path() -> Path | None:
    from taotell.oracle import backtest

    for base in (Path.cwd(), *Path(__file__).resolve().parents):
        candidate = base / backtest.DATASET
        if candidate.exists():
            return candidate
    return None


def answers_for(
    mode: str,
    bundle: Bundle,
    config: Config,
    index: int,
    questions: list[factory.Question],
    cache: dict[str, Strategy],
    seed: str,
) -> dict[str, int]:
    """``{question_id: probability_bp}`` for a mode; missing ids are abstentions."""
    base = mode.split(":", 1)[1] if ":" in mode else mode
    kind = mode.split(":", 1)[0] if ":" in mode else ""
    if base == "coin":
        return {q.id: 5000 for q in questions}
    if base == "reference":
        return {q.id: q.reference_bp for q in questions}
    if base == "noise":
        rng = random.Random(f"{seed}:{index}")
        return {
            q.id: min(9950, max(50, q.reference_bp + int(rng.gauss(0, 1500)))) for q in questions
        }
    if kind == "plugin":
        from taotell.oracle.sdk import load_plugin

        if mode not in cache:
            cache[mode] = load_plugin(base)
        strategy = cache[mode]
    elif base not in STRATEGIES:
        raise ValueError(f"unknown miner mode {mode}")
    else:
        if base not in cache:
            cache[base] = make(base)
            pretrain(cache[base])
        strategy = cache[base]
    replay_strategy(bundle, config, strategy, index)
    answers = strategy.forecast(
        questions, engine.history_sections(bundle, config, index), config.schedule.period
    )
    if kind == "jitter":
        rng = random.Random(f"{seed}:{index}")
        answers = {
            qid: min(9950, max(50, value + rng.choice((-100, -50, 0, 50, 100))))
            for qid, value in answers.items()
        }
    return answers


def encode_sheet(index: int, public_key: bytes, questions: list[factory.Question], answers: dict[str, int]) -> bytes:
    values = [
        sheet_format.value_from_bp(answers[q.id]) if q.id in answers else sheet_format.ABSTAIN
        for q in questions
    ]
    return sheet_format.encode(index, public_key, values)


@dataclass
class OracleMiner:
    bundle: Bundle
    config: Config
    wallet: Any
    mode: str = "trend"
    client: Any | None = None
    strategies: dict[str, Strategy] = field(default_factory=dict)

    @property
    def hotkey(self) -> str:
        return self.wallet.hotkey.ss58_address

    def _receipt_path(self, index: int) -> str:
        return f"miners/{self.hotkey}/{index:05d}.json"

    async def _client(self) -> Any:
        if self.client is None:
            self.client = await data.connect(self.config.scoring_network)
        return self.client

    async def tick(self, now: int | None = None) -> dict:
        now = int(time.time()) if now is None else int(now)
        schedule = self.config.schedule
        kind = self.mode.split(":", 1)[0] if ":" in self.mode else ""
        index = schedule.round_open_at(now)
        if kind == "late":
            # the round whose commit window just ended, before its sheets unlock
            latest = schedule.latest_opened(now)
            if latest is None or not schedule.closes_at(latest) + 20 <= now < schedule.reveals_at(latest) - 15:
                return {"sealed": False, "reason": "not in the late window"}
            index = latest
        elif index is None:
            return {"sealed": False, "reason": "no round is open"}
        elif schedule.closes_at(index) - now < SEAL_DEADLINE_MARGIN:
            return {"sealed": False, "reason": "too close to the close time"}
        if self.bundle.exists(self._receipt_path(index)):
            return {"sealed": False, "reason": "already sealed", "round": index}
        round_doc = self.bundle.read(self.bundle.round_path(index, "round"))
        if round_doc is None:
            return {"sealed": False, "reason": "round not published yet", "round": index}
        questions = [factory.Question.from_json(q) for q in round_doc["questions"]]
        if not questions:
            return {"sealed": False, "reason": "round has no questions", "round": index}
        client = await self._client()
        reveal_round = int(round_doc["reveal_round"])
        if kind == "replay":
            target = self.mode.split(":", 1)[1]
            victim = (await chainio.sealed_from_head(client, self.config.netuid)).get(target)
            if victim is None or victim.reveal_round != reveal_round:
                return {"sealed": False, "reason": "nothing to replay yet", "round": index}
            result = await chainio.seal_raw(client, self.wallet, self.config.netuid, victim.ciphertext, reveal_round)
            answered = 0
        else:
            mode = self.mode.split(":", 1)[1] if kind in ("late", "clone") else self.mode
            answers = await asyncio.to_thread(
                answers_for, mode, self.bundle, self.config, index, questions, self.strategies, self.hotkey
            )
            payload = encode_sheet(index, bytes(self.wallet.hotkey.public_key), questions, answers)
            result = await chainio.seal(client, self.wallet, self.config.netuid, payload, reveal_round)
            answered = len(answers)
        receipt = {
            "round": index,
            "mode": self.mode,
            "answered": answered,
            "questions": len(questions),
            "reveal_round": reveal_round,
            "success": bool(result.success),
            "extrinsic": getattr(result, "extrinsic_id", None),
            "message": str(getattr(result, "message", "")),
        }
        if result.success:
            self.bundle.write(self._receipt_path(index), receipt)
        return {"sealed": bool(result.success), **receipt}

    async def close(self) -> None:
        if self.client is not None:
            await self.client.close()
            self.client = None


def sync_bundle(url: str, data_dir: Path, timeout: float = 30.0) -> int:
    """Fetch the bundle a validator publishes and unpack it under ``data_dir``.

    ``url`` is the address of its ``bundle.tar.gz`` (rounds, sections,
    resolutions and the season config, under ``oracle/``). A miner needs it to
    know each round's questions and to train on resolved ones. Only regular
    files under ``oracle/`` are written, never ``oracle/miners`` (this miner's
    own receipts) or ``oracle/validator``; unchanged files are left alone.
    Returns the number of files written.
    """
    import io
    import tarfile
    import urllib.request

    request = urllib.request.Request(url, headers={"User-Agent": "taotell-miner"})
    with urllib.request.urlopen(request, timeout=timeout) as response:
        payload = response.read()
    written = 0
    with tarfile.open(fileobj=io.BytesIO(payload), mode="r:gz") as archive:
        for member in archive.getmembers():
            parts = Path(member.name).parts
            if not member.isfile() or len(parts) < 2 or parts[0] != "oracle" or ".." in parts:
                continue
            if parts[1] in ("miners", "validator"):
                continue
            handle = archive.extractfile(member)
            if handle is None:
                continue
            content = handle.read()
            target = data_dir.joinpath(*parts)
            if target.exists() and target.read_bytes() == content:
                continue
            target.parent.mkdir(parents=True, exist_ok=True)
            partial = target.with_name(target.name + ".part")
            partial.write_bytes(content)
            partial.replace(target)
            written += 1
    return written


async def run_forever(
    miner: OracleMiner,
    interval: float = 30.0,
    once: bool = False,
    sync: Callable[[], int] | None = None,
    sync_every: float = 300.0,
) -> None:
    """Seal one sheet per round, forever. With ``sync`` (see ``sync_bundle``)
    the published bundle is refreshed every ``sync_every`` seconds, and at once
    when a round is open but its questions have not arrived yet."""
    last_sync = time.monotonic() if sync else 0.0
    try:
        while True:
            try:
                report = await miner.tick()
                waiting = report.get("reason") == "round not published yet"
                if sync and (waiting or time.monotonic() - last_sync >= sync_every):
                    last_sync = time.monotonic()
                    try:
                        fetched = await asyncio.to_thread(sync)
                    except Exception as error:  # noqa: BLE001 - the publisher may be briefly unreachable
                        fetched = 0
                        print(f"{miner.hotkey[:8]} bundle sync failed: {type(error).__name__}: {error}", flush=True)
                    if fetched and waiting:
                        report = await miner.tick()
            except Exception as error:  # noqa: BLE001 - reconnect and try again
                report = {"sealed": False, "reason": f"{type(error).__name__}: {error}"}
                await miner.close()
            if report.get("sealed") or once:
                print(f"{miner.hotkey[:8]} {miner.mode}: {report}", flush=True)
            if once:
                return
            await asyncio.sleep(interval)
    finally:
        await miner.close()
