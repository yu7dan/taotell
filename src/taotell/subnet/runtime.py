"""Runtime loops: the validator and miner processes that make the subnet live.

Two long-running entry points, both driven by plain JSON files on disk:

* :class:`RuntimeValidator` reads ``<data>/questions/*.json``, serves commit and
  reveal intake over HTTP for every question, resolves a question at its
  ``resolves_at`` from a pinned chain snapshot, moves the resolution through
  ``proposed -> finalized`` (dispute window), writes scores, and pushes the
  aggregate weight vector on chain at most once per weight interval. Its state
  is append-only, so restarting the process never duplicates a score or a weight
  transaction.
* :class:`RuntimeMiner` reads the same questions, derives a probability from a
  baseline artifact with a logistic rule, commits before close and reveals after
  close, keeping its nonces in ``<data>/runtime/miners/<hotkey>.json`` so a
  restart resumes instead of double-committing.

The product CLI (``taotell validator run`` / ``taotell miner run``) forwards its
flags to :func:`main`; the same function also accepts an explicit
``validator``/``miner`` first token, which is what the tests use.

Price questions resolve through ``taotell.mechanism`` (lazy, function-local
imports to keep ``subnet`` <-> ``mechanism`` acyclic): ``gate.daily_close``
captures the closed daily candle and ``questions_v2.settle`` is the settlement
authority. Chain questions resolve on the chain named by the question
(``mainnet`` -> ``finney``, ``test`` -> ``test``), not on ``--network``.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import math
import os
import random
import sys
import tempfile
import threading
import time
from argparse import Namespace
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Protocol
from urllib.parse import parse_qs, urlparse

import bittensor as bt

from .canonical import SCHEMA, format_utc, parse_utc, utc_now
from .miner import _request as http_request
from .protocol import (
    ProtocolError,
    build_commit,
    build_reveal,
    new_nonce,
    new_submission_id,
)
from .scoring import to_u16
from .snapshot import SNAPSHOT_SCHEMA, Snapshot, capture_chain_snapshot, write_snapshot
from .store import RecordStore
from .validator import (
    CLOCK_SKEW_TOLERANCE,
    ERROR_STATUS,
    ScoringIdentity,
    ValidatorService,
)

PINNED_BASELINE_BLOCK = 9_659_014
MIN_PROBABILITY_BP = 200
MAX_PROBABILITY_BP = 9800
DEFAULT_WEIGHT_INTERVAL_BLOCKS = 100
RUNTIME_SCHEMA = SCHEMA


def _now() -> datetime:
    return datetime.now(UTC)


class RuntimeStorageError(RuntimeError):
    """A runtime state file could not be persisted."""


def _write_json(path: Path, payload: dict[str, Any]) -> None:
    """Atomically replace ``path`` with ``payload`` using a unique temp file.

    The temp file is unique per writer so two processes (or a retry after a
    crash) can never trample each other's half-written state, and it is
    fsynced before the rename. On macOS a background/launchd process writing
    under a TCC-protected folder (``~/Desktop``, ``~/Documents``,
    ``~/Downloads``) gets ``PermissionError: [Errno 1]`` on the replace; the
    error is re-raised with the live-root/TCC remedy named, and callers keep
    the loop alive instead of exiting silently.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(dir=str(path.parent), prefix=f".{path.name}.", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(json.dumps(payload, indent=2, sort_keys=True) + "\n")
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp_name, path)
        try:
            directory_fd = os.open(path.parent, os.O_RDONLY)
            try:
                os.fsync(directory_fd)
            finally:
                os.close(directory_fd)
        except OSError:
            # Directory fsync is a durability nicety, not all filesystems allow it.
            pass
    except BaseException as error:
        try:
            os.unlink(tmp_name)
        except FileNotFoundError:
            pass
        if isinstance(error, PermissionError):
            raise RuntimeStorageError(
                f"cannot replace {path}: {error}. On macOS, TCC blocks launchd/background "
                "processes from replacing files under Desktop/Documents/Downloads; keep the "
                "live data tree outside those folders (TAOTELL_DATA_DIR / scripts/migrate-live.sh) "
                "or grant the runner Full Disk Access."
            ) from error
        raise


def _read_json(path: Path) -> dict[str, Any] | None:
    if not path.exists():
        return None
    return json.loads(path.read_text(encoding="utf-8"))


def stored_question(raw: dict[str, Any]) -> dict[str, Any]:
    """The question document inside a stored file.

    New stores write a plain schema-2 document. Older stores wrap the same
    document with a ``sha256`` seal; the seal is evidence about the document,
    not a question field, so it is removed before anything validates the
    question against its schema.
    """
    if "sha256" not in raw:
        return raw
    try:
        from taotell.mechanism.store import unseal
    except ImportError:  # no mechanism workstream on this branch: read as written
        return raw
    return unseal(raw)


def load_questions(data_dir: Path) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Read ``<data>/questions/*.json``; returns ``(questions, errors)``."""
    directory = data_dir / "questions"
    questions: list[dict[str, Any]] = []
    errors: list[dict[str, Any]] = []
    if not directory.exists():
        return questions, errors
    for path in sorted(directory.glob("*.json")):
        try:
            question = json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as error:
            errors.append({"question_file": str(path), "error": f"invalid JSON: {error}"})
            continue
        try:
            question = stored_question(question)
        except Exception as error:  # noqa: BLE001 - a bad artifact must not stop the loop
            errors.append({"question_file": str(path), "error": f"{type(error).__name__}: {error}"})
            continue
        if question.get("schema") != SCHEMA:
            errors.append({"question_file": str(path), "error": "schema must be 2"})
            continue
        questions.append(question)
    return questions, errors


def runtime_question(question: dict[str, Any], network: str) -> dict[str, Any]:
    """Attach the record domain to a question that was built in-process.

    Registry questions declare their own top-level ``chain_id`` (contract v2
    §1), so this only fills in questions constructed at runtime (demo/local
    questions). An exchange question must declare its domain: this helper never
    invents one from ``--network`` for a venue source, so a domainless price
    question fails at validation/commit instead of being silently signed for
    the delivery network.
    """
    effective = dict(question)
    if effective.get("chain_id"):
        return effective
    source = effective.get("resolution_source")
    if not isinstance(source, dict):
        return effective
    if source.get("chain_id"):
        effective["chain_id"] = source["chain_id"]
        return effective
    if source.get("kind") == "exchange":
        return effective
    effective["chain_id"] = network
    return effective


def outcome_from_rule(rule: dict[str, Any], value: float) -> int:
    threshold = float(rule["threshold"])
    op = rule["op"]
    if op == ">=":
        matched = value >= threshold
    elif op == ">":
        matched = value > threshold
    elif op == "<=":
        matched = value <= threshold
    elif op == "<":
        matched = value < threshold
    else:
        raise ValueError(f"unsupported op {op!r}")
    return 1 if matched else 0


# --- chain port -------------------------------------------------------------


class ChainPort(Protocol):
    """The chain operations the runtime needs; faked in tests."""

    async def head(self) -> dict[str, Any]: ...

    async def block_at_or_after(self, moment: str) -> dict[str, Any]: ...

    async def capture(self, netuid: int, block: int) -> dict[str, Any]: ...

    async def uid_of(self, netuid: int, hotkey: str) -> int | None: ...

    async def set_weights(
        self, netuid: int, u16: dict[str, int], wallet: Any
    ) -> dict[str, Any]: ...

    async def pending_weight_commit(self, netuid: int, hotkey: str) -> bool: ...

    async def revealed_weights(self, netuid: int) -> dict[int, dict[int, float]]: ...

    async def uids_for(self, netuid: int, hotkeys: list[str]) -> dict[str, int]: ...

    async def metagraph(self, netuid: int) -> list[dict[str, Any]]: ...


# Capability stamped on real chain ports. ``ScoringIdentity.from_chain_port``
# requires it, so a duck-typed object cannot mint a trusted identity.
_PORT_TOKEN = object()


class SubnetChainPort:
    """Default port: one reused :class:`SubnetChain` connection per process.

    The class is final: subclassing it would let a caller combine the capability
    token with fabricated ``head``/``metagraph`` methods.
    ``ScoringIdentity.from_chain_port`` additionally requires ``type(port) is
    SubnetChainPort`` (exact class, not ``isinstance``) and the private token.
    Tests exercise fake chain state by monkeypatching methods on a real instance.

    This is an API boundary (final class + exact type + token), not an in-process
    sandbox: monkeypatching an instance, stamping the token with
    ``object.__setattr__``, or editing this file are explicitly out of scope.

    ``block_at_or_after`` searches a bounded window below the head instead of the
    whole chain: public testnet endpoints rate-limit historical block reads, and
    questions always resolve within days of the head anyway. If a question is
    older than the window, it falls back to the full search.
    """

    def __init_subclass__(cls, **kwargs: Any) -> None:
        raise TypeError("SubnetChainPort is final; use the real chain port")

    def __init__(
        self,
        network: str,
        search_window_blocks: int = 30_000,
        retry_attempts: int = 3,
        retry_delay_seconds: float = 2.0,
    ) -> None:
        object.__setattr__(self, "_port_token", _PORT_TOKEN)
        self.network = network
        self.search_window_blocks = search_window_blocks
        self.retry_attempts = retry_attempts
        self.retry_delay_seconds = retry_delay_seconds
        self.call_timeout_seconds = 45.0
        self._chain = None

    async def _connection(self) -> Any:
        """Open the chain once and reuse it; a wave tick makes dozens of reads."""
        from .chain import SubnetChain

        if self._chain is None:
            client = SubnetChain(self.network)
            await client.__aenter__()
            self._chain = client
        return self._chain

    async def reset(self) -> None:
        """Drop the cached connection so the next call reconnects."""
        chain, self._chain = self._chain, None
        if chain is not None:
            try:
                await chain.__aexit__(None, None, None)
            except Exception:  # noqa: BLE001 - a dead socket is already gone
                return

    async def close(self) -> None:
        await self.reset()

    async def _with_chain(self, fn: Callable[[Any], Any]) -> Any:
        chain = await self._connection()
        return await fn(chain)

    async def _retry(self, call: Callable[[], Any]) -> Any:
        last: Exception | None = None
        for attempt in range(self.retry_attempts):
            try:
                return await asyncio.wait_for(call(), timeout=self.call_timeout_seconds)
            except Exception as error:
                last = error
                message = f"{type(error).__name__}: {error}".lower()
                retryable = (
                    "rate limit" in message
                    or "rpcpolicy" in message
                    or isinstance(error, TimeoutError)
                )
                await self.reset()
                if not retryable:
                    raise
                await asyncio.sleep(self.retry_delay_seconds * (attempt + 1))
        raise last if last is not None else RuntimeError("retry failed")

    async def head(self) -> dict[str, Any]:
        return await self._retry(lambda: self._with_chain(lambda chain: chain.head()))

    async def block_at_or_after(self, moment: str) -> dict[str, Any]:
        async def search() -> dict[str, Any]:
            from .canonical import parse_utc

            target = parse_utc(moment)
            chain = await self._connection()
            if chain is not None:
                head = await chain.head()
                head_time = parse_utc(head["timestamp"] if head["timestamp"].endswith("Z")
                                      else format_utc(datetime.fromisoformat(head["timestamp"]).astimezone(UTC)))
                if head_time >= target:
                    # The head often *is* the first block at/after resolves_at when
                    # the loop resolves within one poll; one read at head-1 proves
                    # it and avoids a historical binary search.
                    previous = await chain.client.chain.block_info(block=int(head["block_number"]) - 1)
                    previous_time = parse_utc(
                        previous["timestamp"] if previous["timestamp"].endswith("Z")
                        else format_utc(datetime.fromisoformat(previous["timestamp"]).astimezone(UTC))
                    )
                    if previous_time < target:
                        return {**head, "timestamp": format_utc(head_time)}
                low = max(1, int(head["block_number"]) - self.search_window_blocks)
                high = int(head["block_number"])
                found: dict[str, Any] | None = None
                while low <= high:
                    middle = (low + high) // 2
                    info = await chain.client.chain.block_info(block=middle)
                    stamp = parse_utc(
                        info["timestamp"] if info["timestamp"].endswith("Z")
                        else format_utc(datetime.fromisoformat(info["timestamp"]).astimezone(UTC))
                    )
                    if stamp >= target:
                        found = {
                            "chain_id": self.network,
                            "block_number": int(info["number"]),
                            "block_hash": info["hash"],
                            "timestamp": format_utc(stamp),
                        }
                        high = middle - 1
                    else:
                        low = middle + 1
                if found is None:
                    if parse_utc(head["timestamp"]) < target:
                        raise LookupError(f"chain head is before {moment}")
                    return await chain.block_at_or_after(moment)
                return found

        return await self._retry(search)

    async def capture(self, netuid: int, block: int) -> dict[str, Any]:
        return await self._retry(
            lambda: self._with_chain(lambda chain: capture_chain_snapshot(chain, netuid, block))
        )

    async def uid_of(self, netuid: int, hotkey: str) -> int | None:
        return await self._with_chain(lambda chain: chain.uid_of(netuid, hotkey))

    async def set_weights(
        self, netuid: int, u16: dict[str, int], wallet: Any
    ) -> dict[str, Any]:
        return await self._with_chain(lambda chain: chain.set_weights(netuid, u16, wallet))

    async def pending_weight_commit(self, netuid: int, hotkey: str) -> bool:
        async def read(chain: Any) -> bool:
            commits = await chain.client.weights.timelocked_weight_commits(netuid=netuid)
            for entries in (commits or {}).values():
                for entry in entries or []:
                    if entry.get("hotkey") == hotkey:
                        return True
            return False

        return await self._retry(lambda: self._with_chain(read))

    async def revealed_weights(self, netuid: int) -> dict[int, dict[int, float]]:
        async def read(chain: Any) -> dict[int, dict[int, float]]:
            rows = await chain.client.weights.weights(netuid=netuid)
            return {
                int(validator_uid): {int(dest): float(weight) for dest, weight in row.items()}
                for validator_uid, row in (rows or {}).items()
            }

        return await self._retry(lambda: self._with_chain(read))

    async def uids_for(self, netuid: int, hotkeys: list[str]) -> dict[str, int]:
        async def read(chain: Any) -> dict[str, int]:
            metagraph = await chain.metagraph(netuid)
            wanted = set(hotkeys)
            return {n.hotkey: int(n.uid) for n in metagraph.neurons if n.hotkey in wanted}

        return await self._retry(lambda: self._with_chain(read))

    async def metagraph(self, netuid: int) -> list[dict[str, Any]]:
        async def read(chain: Any) -> list[dict[str, Any]]:
            metagraph = await chain.metagraph(netuid)
            return [
                {
                    "uid": int(neuron.uid),
                    "hotkey": neuron.hotkey,
                    "coldkey": neuron.coldkey,
                    "active": bool(neuron.active),
                    "validator_permit": bool(neuron.validator_permit),
                    "alpha_stake_rao": int(neuron.alpha_stake.rao),
                }
                for neuron in metagraph.neurons
            ]

        return await self._retry(lambda: self._with_chain(read))


# --- price source -----------------------------------------------------------


# --- validator runtime ------------------------------------------------------


class PriceResolutionPending(RuntimeError):
    """Price question reached resolves_at but the mechanism resolver is not merged."""


class PriceAnchorUnavailable(RuntimeError):
    """The price question's declared chain could not supply an anchor block.

    Settlement stops for that question and the runtime reports the message. It
    never anchors on the delivery network and never relabels the record.
    """


def utc_z(value: str) -> str:
    """Normalise a chain timestamp (``Z`` or ``+00:00``) to RFC3339 ``Z``."""
    if value.endswith("Z"):
        return format_utc(parse_utc(value))
    return format_utc(datetime.fromisoformat(value).astimezone(UTC))


def _weights_match(
    revealed_row: dict[int, float], u16: dict[str, int], uids: dict[str, int]
) -> bool:
    """Compare an on-chain weight row with our u16 vector (normalized 0..1)."""
    expected = {
        uids[hotkey]: value for hotkey, value in u16.items() if hotkey in uids and value > 0
    }
    total = sum(expected.values())
    if not expected or total <= 0:
        return False
    normalized = {uid: value / total for uid, value in expected.items()}
    # The chain keeps zero-weight destinations in its row; they say nothing
    # about the vector, so compare the non-zero part only.
    observed = {uid: weight for uid, weight in revealed_row.items() if weight}
    if set(observed) != set(normalized):
        return False
    return all(abs(observed[uid] - normalized[uid]) < 1e-3 for uid in normalized)


CHAIN_NETWORKS: dict[str, str] = {
    "mainnet": "finney",
    "finney": "finney",
    "test": "test",
    "testnet": "test",
    "local": "local",
    "devnet": "devnet",
}


@dataclass
class RuntimeValidator:
    """Multi-question validator loop; see the module docstring."""

    data_dir: Path
    network: str
    netuid: int
    wallet: Any
    operator: Any
    dispute_window: timedelta = timedelta(hours=24)
    poll_seconds: float = 30.0
    weight_interval_blocks: int = DEFAULT_WEIGHT_INTERVAL_BLOCKS
    chain: ChainPort | None = None
    chain_factory: Callable[[str], ChainPort] | None = None
    candle_fetcher: Callable[[dict[str, Any]], dict[str, Any]] | None = None
    clock: Callable[[], datetime] = _now
    store: RecordStore = field(init=False)
    questions: dict[str, dict[str, Any]] = field(default_factory=dict, init=False)
    services: dict[str, ValidatorService] = field(default_factory=dict, init=False)
    errors: list[dict[str, Any]] = field(default_factory=list, init=False)
    question_errors: list[dict[str, Any]] = field(default_factory=list, init=False)
    price_pending: list[dict[str, Any]] = field(default_factory=list, init=False)
    evidence_errors: list[dict[str, Any]] = field(default_factory=list, init=False)
    _scoring_cache: ScoringIdentity | None = field(default=None, init=False)
    _scoring_unavailable: bool = field(default=False, init=False)
    chain_ports: dict[str, ChainPort] = field(default_factory=dict, init=False)
    _weights_pushed_at: str | None = field(default=None, init=False)
    # tick reloads and the ThreadingHTTPServer intake run concurrently; swap the
    # question/service maps atomically under this lock and read snapshots.
    _questions_lock: threading.RLock = field(default_factory=threading.RLock, init=False, repr=False)

    def __post_init__(self) -> None:
        self.data_dir = Path(self.data_dir)
        self.store = RecordStore(self.data_dir)
        if self.chain is None:
            self.chain = SubnetChainPort(self.network)
        self.reload_questions()

    def port_for(self, chain_id: str | None) -> ChainPort:
        """The chain a question resolves on, keyed by its ``chain_id``.

        Official registry questions are ``chain_id=mainnet``; the weight push
        still happens on ``--network``. Faking this with one port would read
        mainnet storage from testnet and sign it as mainnet.
        """
        key = chain_id or self.network
        if key not in self.chain_ports:
            network = CHAIN_NETWORKS.get(key, key)
            if self.chain_factory is not None:
                self.chain_ports[key] = self.chain_factory(network)
            elif key == self.network and self.chain is not None:
                self.chain_ports[key] = self.chain
            else:
                self.chain_ports[key] = SubnetChainPort(network)
        return self.chain_ports[key]

    def reload_questions(self) -> None:
        # Serialize reloads and build complete local dicts before swapping. A
        # stale concurrent reload can otherwise overwrite a newer snapshot and
        # make an already-published question look unknown (HTTP 404).
        with self._questions_lock:
            questions, errors = load_questions(self.data_dir)
            question_errors = list(errors)
            new_questions: dict[str, dict[str, Any]] = {}
            new_services: dict[str, ValidatorService] = {}
            for question in questions:
                try:
                    from taotell.mechanism.questions_v2 import check_question

                    validation_errors = check_question(question)
                except ImportError:
                    validation_errors = []
                if validation_errors:
                    question_errors.append(
                        {
                            "question_id": question.get("id"),
                            "error": "QuestionSchemaError: " + "; ".join(validation_errors),
                        }
                    )
                    continue
                # A runtime-built question may omit the domain; the shim only fills
                # a chain-sourced one from --network (an exchange question must
                # declare its own domain, see runtime_question).
                effective = runtime_question(question, self.network)
                try:
                    service = ValidatorService(
                        question=effective,
                        store=self.store,
                        operator=self.operator,
                        dispute_window=self.dispute_window,
                    )
                except Exception as error:  # noqa: BLE001 - one bad question must not stop the loop
                    question_errors.append(
                        {"question_id": question.get("id"), "error": f"{type(error).__name__}: {error}"}
                    )
                    continue
                new_questions[question["id"]] = question
                new_services[question["id"]] = service
            self.questions = new_questions
            self.services = new_services
            self.question_errors = question_errors

    def snapshot(self) -> tuple[dict[str, dict[str, Any]], dict[str, ValidatorService], list[dict[str, Any]]]:
        """A stable (questions, services, question_errors) snapshot.

        The dicts are replaced, never mutated after publication, so iterating a
        returned snapshot is safe even if a reload swaps in a newer one.
        """
        with self._questions_lock:
            return self.questions, self.services, list(self.question_errors)

    def services_snapshot(self) -> dict[str, ValidatorService]:
        with self._questions_lock:
            return self.services

    def questions_snapshot(self) -> dict[str, dict[str, Any]]:
        with self._questions_lock:
            return self.questions

    def _question_file_exists(self, question_id: Any) -> bool:
        """Whether an unknown HTTP id names an actual file in questions/."""
        if not isinstance(question_id, str) or not question_id:
            return False
        if "/" in question_id or "\\" in question_id or ".." in question_id:
            return False
        try:
            return (self.data_dir / "questions" / f"{question_id}.json").is_file()
        except OSError:
            return False

    # --- loop -------------------------------------------------------------

    def run_forever(self, once: bool = False) -> int:
        while True:
            try:
                report = self.tick()
                line = {"runtime": "validator", "ok": not self.errors, **report}
            except Exception as error:  # noqa: BLE001 - a storage/chain fault must not kill the loop
                line = {
                    "runtime": "validator",
                    "ok": False,
                    "errors": [{"question_id": None, "error": f"{type(error).__name__}: {error}"}],
                    "checked_at": format_utc(self.clock()),
                }
                if once:
                    print(json.dumps(line, sort_keys=True))
                    sys.stdout.flush()
                    return 1
            print(json.dumps(line, sort_keys=True))
            sys.stdout.flush()
            if once:
                return 0 if line.get("ok") else 1
            time.sleep(self.poll_seconds)

    def tick(self, now: datetime | None = None) -> dict[str, Any]:
        moment = now or self.clock()
        self.reload_questions()
        questions, services, question_errors = self.snapshot()
        self.errors = list(question_errors)
        report = asyncio.run(self._tick_async(moment, questions, services))
        try:
            self._write_heartbeat(moment, report)
        except Exception as error:  # noqa: BLE001 - keep polling and report the write failure
            self.errors.append(
                {"question_id": None, "error": f"heartbeat write failed: {type(error).__name__}: {error}"}
            )
            report["errors"] = self.errors
        return report

    async def _tick_async(
        self,
        now: datetime,
        questions: dict[str, dict[str, Any]] | None = None,
        services: dict[str, ValidatorService] | None = None,
    ) -> dict[str, Any]:
        if questions is None or services is None:
            questions, services, _ = self.snapshot()
        # The connection is reused inside one tick (a wave tick makes dozens of
        # reads) but must be dropped before the next asyncio.run(); a websocket
        # is bound to the loop that opened it.
        try:
            return await self._tick_body(now, questions, services)
        finally:
            ports = [self.chain, *self.chain_ports.values()]
            for port in ports:
                reset = getattr(port, "reset", None)
                if reset is None:
                    continue
                try:
                    await reset()
                except Exception as error:  # noqa: BLE001 - a dead socket is already gone
                    self.errors.append(
                        {"question_id": None, "error": f"port reset: {type(error).__name__}: {error}"}
                    )

    async def _tick_body(
        self,
        now: datetime,
        questions: dict[str, dict[str, Any]] | None = None,
        services: dict[str, ValidatorService] | None = None,
    ) -> dict[str, Any]:
        if questions is None or services is None:
            questions, services, _ = self.snapshot()
        head = await self.chain.head()
        scoring_identity = await self._scoring_identity(now)
        proposed = 0
        finalized = 0
        for service in services.values():
            service.scoring_identity = scoring_identity
        for question_id, service in list(services.items()):
            try:
                changed = await self._advance_question(service, now, questions)
                proposed += int(changed["proposed"])
                finalized += int(changed["finalized"])
            except PriceResolutionPending:
                continue
            except ProtocolError as error:
                self.errors.append(
                    {"question_id": question_id, "code": error.code, "error": error.message}
                )
            except Exception as error:  # noqa: BLE001 - one bad question must not stop the loop
                self.errors.append(
                    {"question_id": question_id, "error": f"{type(error).__name__}: {error}"}
                )
        for question_id, service in services.items():
            if service.finalized_resolution() is not None:
                self._join_evidence(question_id)
        weights_report: dict[str, Any]
        try:
            weights_report = await self._push_weights(now, head, services)
        except Exception as error:  # noqa: BLE001 - a weights write/chain fault must not fail the tick
            message = f"{type(error).__name__}: {error}"
            self.errors.append({"question_id": None, "error": f"weights: {message}"})
            weights_report = {"pushed": False, "reason": "error", "error": message}
        weights = weights_report
        return {
            "head": head,
            "proposed": proposed,
            "finalized": finalized,
            "weights": weights,
            "questions": self._question_counts(now, services),
            "errors": self.errors,
            "checked_at": format_utc(now),
        }

    async def _advance_question(
        self,
        service: ValidatorService,
        now: datetime,
        questions: dict[str, dict[str, Any]] | None = None,
    ) -> dict[str, Any]:
        question = service.question
        changed = {"proposed": False, "finalized": False}
        finalized = service.finalized_resolution()
        if finalized is not None:
            # Self-heal a finalize whose score write failed: the finalized
            # record is already durable, so retry only the missing score rows
            # (idempotent; existing scores are not duplicated). A healthy
            # finalized question returns immediately without loading snapshots
            # or recomputing weights.
            service.ensure_scores(finalized, now=now)
            return changed
        pending = service.proposed_resolution()
        if pending is None:
            if now < parse_utc(question["resolves_at"]):
                return changed
            if not await self._propose(service, now, questions):
                return changed
            changed["proposed"] = True
            pending = service.proposed_resolution()
        confirm_now = now
        if pending is not None:
            # propose may have adopted the chain's block time, which can be a
            # few seconds ahead of the host clock
            confirm_now = max(now, parse_utc(pending["proposed_at"]))
        if pending is not None and confirm_now >= parse_utc(pending["dispute_window_ends_at"]):
            if self._scoring_unavailable:
                self.errors.append(
                    {
                        "question_id": question["id"],
                        "error": "scoring identity unavailable; finalize deferred",
                    }
                )
                return changed
            service.confirm_resolution(pending["id"], now=confirm_now)
            changed["finalized"] = True
        return changed

    def evidence_path(self, question_id: str) -> Path:
        return self.data_dir / "evidence" / f"{question_id}.json"

    def _join_evidence(self, question_id: str) -> None:
        """Idempotent mechanism evidence join once a question is finalized."""
        if self.evidence_path(question_id).exists():
            return
        try:
            from taotell.mechanism.records import record_question
            from taotell.mechanism.store import Store

            record_question(Store.open(self.data_dir), question_id)
        except Exception as error:  # noqa: BLE001 - a join failure must not block the loop
            self.evidence_errors = [
                item for item in self.evidence_errors if item.get("question_id") != question_id
            ]
            self.evidence_errors.append(
                {
                    "question_id": question_id,
                    "error": f"{type(error).__name__}: {error}",
                }
            )

    async def _propose(
        self,
        service: ValidatorService,
        now: datetime,
        questions: dict[str, dict[str, Any]] | None = None,
    ) -> bool:
        question = service.question
        source = question.get("resolution_source") or {}
        kind = source.get("kind")
        if kind == "chain":
            chain_id = source.get("chain_id") or question["chain_id"]
            netuid = int(source.get("netuid", self.netuid))
            port = self.port_for(chain_id)
            anchor = await port.block_at_or_after(question["resolves_at"])
            anchor = {**anchor, "timestamp": utc_z(anchor["timestamp"])}
            anchor_time = parse_utc(anchor["timestamp"])
            if now < anchor_time:
                # The chain's block time is authoritative and can run a few
                # seconds ahead of the host clock; adopt it for small skew and
                # wait only when the gap is implausible.
                if anchor_time - now > CLOCK_SKEW_TOLERANCE:
                    return False
                now = anchor_time
            document = await port.capture(netuid, int(anchor["block_number"]))
            document["chain_id"] = chain_id
            document["network"] = CHAIN_NETWORKS.get(chain_id, chain_id)
            # One snapshot per (block, question): several questions can settle in
            # the same block (the wave resolves eight mainnet questions at
            # 00:00Z), and a block-only path would let the later capture
            # overwrite the earlier one, breaking that resolution's sha256.
            snapshot = write_snapshot(
                self.store.root
                / "snapshots"
                / chain_id
                / f"{anchor['block_number']}-{question['id']}.json",
                document,
            )
            # mechanism owns the settlement formulas (threshold on registered
            # UIDs, ValidatorPermit count, Emission/Incentive sums and top-1
            # shares); the runtime only supplies the pinned snapshot.
            from taotell.mechanism.questions_v2 import settle_from_snapshot

            # settle() validates the registry question, so hand it the file as
            # written (the service copy has an injected top-level chain_id).
            registry_question = (questions if questions is not None else self.questions_snapshot()).get(
                question["id"], question
            )
            settlement = settle_from_snapshot(registry_question, document)
            value = settlement["observed_value"]
            observed = {
                "raw": "missing" if value is None else str(value),
                "value": value,
            }
            service.propose_resolution(
                observed=observed,
                outcome=None if settlement["void"] else int(settlement["outcome"]),
                snapshot=snapshot,
                now=now,
                void=bool(settlement["void"]),
                void_reason=settlement["void_reason"],
            )
            return True
        elif kind == "exchange":
            if not await self._propose_price(service, now):
                raise PriceResolutionPending(question["id"])
            return True
        raise ProtocolError("invalid_question", f"resolution kind {kind!r} is not supported")

    def _fetch_candle(self, question: dict[str, Any]) -> dict[str, Any]:
        """Daily candle for an exchange question, via the mechanism gate.

        The import is lazy: ``taotell.mechanism`` imports ``taotell.subnet``
        helpers, so importing it at module load would create a cycle.
        """
        source = question["resolution_source"]
        if self.candle_fetcher is not None:
            return self.candle_fetcher(source)
        from decimal import Decimal

        from taotell.mechanism.gate import daily_close, price_e8

        candle = daily_close(source["pair"], source["candle_open"][:10])
        close = candle.close if isinstance(candle.close, Decimal) else Decimal(str(candle.close))
        return {
            "exchange": source["exchange"],
            "pair": source["pair"],
            "candle_open": source["candle_open"],
            "close_e8": price_e8(close),
            "window_closed": bool(candle.window_closed),
        }

    def _settle_price(
        self, question: dict[str, Any], candle: dict[str, Any]
    ) -> tuple[int | None, bool, str | None, int | None]:
        """Outcome/void for a price question; mechanism's settle is authoritative."""
        source = question["resolution_source"]
        state = {
            "netuids": {},
            "prices": {
                source["pair"]: {
                    "exchange": candle["exchange"],
                    "pair": source["pair"],
                    "candle_open": source["candle_open"],
                    "close_e8": int(candle["close_e8"]),
                    "window_closed": bool(candle["window_closed"]),
                }
            },
        }
        try:
            from taotell.mechanism.questions_v2 import settle

            settlement = settle(question, state)
            return (
                settlement["outcome"],
                bool(settlement["void"]),
                settlement["void_reason"],
                settlement["observed_value"],
            )
        except Exception:  # noqa: BLE001 - fall back to the contract rule
            value = int(candle["close_e8"])
            if candle.get("window_closed") is not True:
                return None, True, "exchange_candle_not_closed", None
            return outcome_from_rule(question["resolution_rule"], float(value)), False, None, value

    def _price_void_reason(self, question: dict[str, Any], code: str) -> str | None:
        for condition in question.get("void_conditions") or []:
            if condition.get("kind") == code:
                return code
        return None

    def _mark_price_waiting(self, question: dict[str, Any], reason: str) -> None:
        self.price_pending = [
            item for item in self.price_pending if item.get("question_id") != question["id"]
        ]
        self.price_pending.append({"question_id": question["id"], "reason": reason})

    async def _price_anchor(self, question: dict[str, Any]) -> dict[str, Any]:
        """The price question's anchor block, read from its declared chain.

        A price question is registered and scored on ``--network`` (the delivery
        subnet, testnet), but its observation anchor is the question's own record
        domain — ``chain_id``, ``mainnet`` for the registry — read over that
        chain's RPC. There is no fallback to the delivery chain.

        The port reports the endpoint it talks to (``finney`` for ``mainnet``);
        the record keeps the question's declared ``chain_id``. Any other chain
        id is refused rather than relabelled.
        """
        chain_id = str(question.get("chain_id") or "")
        if not chain_id:
            raise PriceAnchorUnavailable(
                "price anchor unavailable: question declares no chain_id"
            )
        try:
            port = self.port_for(chain_id)
            head = await port.head()
        except Exception as error:  # any transport failure is the same answer here
            raise PriceAnchorUnavailable(
                f"price anchor unavailable on {chain_id}: {type(error).__name__}: {error}"
            ) from error
        if not isinstance(head, dict) or str(head.get("chain_id")) not in {
            chain_id,
            CHAIN_NETWORKS.get(chain_id, chain_id),
        }:
            answered = head.get("chain_id") if isinstance(head, dict) else head
            raise PriceAnchorUnavailable(
                f"price anchor unavailable on {chain_id}: chain answered {answered!r}"
            )
        try:
            return {
                "chain_id": chain_id,
                "block_number": int(head["block_number"]),
                "block_hash": str(head["block_hash"]),
                "timestamp": utc_z(str(head["timestamp"])),
            }
        except (KeyError, TypeError, ValueError) as error:
            raise PriceAnchorUnavailable(
                f"price anchor unavailable on {chain_id}: incomplete block {head!r}"
            ) from error

    def _price_snapshot(
        self,
        question: dict[str, Any],
        anchor: dict[str, Any],
        *,
        close_e8: int | None,
        window_closed: bool,
        candle: dict[str, Any] | None = None,
    ) -> Snapshot:
        """Write the schema-2 snapshot a price resolution points at."""
        source = question["resolution_source"]
        pair = source["pair"]
        document: dict[str, Any] = {
            "schema": SNAPSHOT_SCHEMA,
            "chain_id": anchor["chain_id"],
            "network": CHAIN_NETWORKS.get(anchor["chain_id"], anchor["chain_id"]),
            "anchor": {
                "block_number": anchor["block_number"],
                "block_hash": anchor["block_hash"],
                "timestamp": anchor["timestamp"],
            },
            "captured_at": utc_now(),
            "queries": {
                "CandleClose": [pair, close_e8],
                "CandleOpen": [pair, source["candle_open"]],
                "CandleWindowClosed": [pair, window_closed],
            },
            "netuids": {},
            "metagraph": [],
            "subnets": {},
        }
        if close_e8 is not None and window_closed:
            document["prices"] = {
                pair: {
                    "exchange": (candle or {}).get("exchange", source["exchange"]),
                    "pair": pair,
                    "candle_open": source["candle_open"],
                    "date": source["candle_open"][:10],
                    "close_e8": close_e8,
                    "window_closed": True,
                }
            }
        if candle is not None:
            document["market"] = candle
        return write_snapshot(
            self.store.root
            / "snapshots"
            / anchor["chain_id"]
            / "price"
            / f"{question['id']}.json",
            document,
        )

    async def _propose_price(self, service: ValidatorService, now: datetime) -> bool:
        """Propose a real price resolution; returns False when it must wait.

        The candle comes from the venue; the anchor block comes from the
        question's declared chain (``_price_anchor``), never from the delivery
        network.
        """
        question = service.question
        try:
            candle = self._fetch_candle(question)
        except Exception as error:
            text = f"{error}".lower()
            if "still open" in text or "not closed" in text:
                self._mark_price_waiting(question, "candle_not_closed")
                return False
            if "no daily candle" in text or "has no" in text:
                void_reason = self._price_void_reason(question, "exchange_candle_missing")
                if void_reason is None:
                    self._mark_price_waiting(question, "candle_missing")
                    return False
                anchor = await self._price_anchor(question)
                snapshot = self._price_snapshot(
                    question, anchor, close_e8=None, window_closed=False
                )
                service.propose_resolution(
                    observed={"raw": "missing", "value": None},
                    outcome=None,
                    snapshot=snapshot,
                    now=max(now, parse_utc(anchor["timestamp"])),
                    void=True,
                    void_reason=void_reason,
                )
                self.price_pending = [
                    item for item in self.price_pending if item.get("question_id") != question["id"]
                ]
                return True
            raise
        if candle.get("window_closed") is not True:
            self._mark_price_waiting(question, "candle_not_closed")
            return False

        anchor = await self._price_anchor(question)
        snapshot = self._price_snapshot(
            question,
            anchor,
            close_e8=int(candle["close_e8"]),
            window_closed=True,
            candle=candle,
        )
        now = max(now, parse_utc(anchor["timestamp"]))
        outcome, void, void_reason, observed_value = self._settle_price(question, candle)
        service.propose_resolution(
            observed={
                "raw": "missing" if observed_value is None else str(observed_value),
                "value": observed_value,
            },
            outcome=None if void else int(outcome),
            snapshot=snapshot,
            now=now,
            void=void,
            void_reason=void_reason,
        )
        self.price_pending = [
            item for item in self.price_pending if item.get("question_id") != question["id"]
        ]
        return True

    async def _push_weights(
        self,
        now: datetime,
        head: dict[str, Any],
        services: dict[str, ValidatorService] | None = None,
    ) -> dict[str, Any]:
        # One hotkey can carry one weight vector. Since the oracle season the
        # vector belongs to the oracle validator; this runtime keeps resolving
        # and recording its question waves but must not overwrite it.
        if os.environ.get("TAOTELL_SET_WEIGHTS", "on").strip().lower() in {"0", "off", "false", "no"}:
            return {"pushed": False, "reason": "weights are set by the oracle validator (TAOTELL_SET_WEIGHTS=off)"}
        if services is None:
            services = self.services_snapshot()
        service = next(iter(services.values()), None)
        if service is None:
            return {"pushed": False, "reason": "no questions"}
        weights = service.weights(now=now)
        operator_hotkey = getattr(self.operator, "ss58_address", "")
        # Route unallocated weight to the verified UID 0 burn target. The
        # service does not assume the operator is UID 0; if the operator is not
        # UID 0 (for example in a future multi-validator setup), read the
        # metagraph to find UID 0 instead of burning to the wrong neuron.
        if weights.burn_bp > 0:
            operator_uid = None
            if operator_hotkey:
                operator_uid = (
                    await self.chain.uids_for(self.netuid, [operator_hotkey])
                ).get(operator_hotkey)
            burn_target = operator_hotkey if operator_uid == 0 else None
            if burn_target is None:
                try:
                    rows = await self.chain.metagraph(self.netuid)
                except Exception as error:  # noqa: BLE001 - no target means no burn push
                    return {
                        "pushed": False,
                        "reason": f"burn_target_unavailable: {type(error).__name__}: {error}",
                        "burn_bp": weights.burn_bp,
                    }
                uid0 = next(
                    (
                        str(row.get("hotkey"))
                        for row in rows
                        if int(row.get("uid", -1)) == 0 and row.get("hotkey")
                    ),
                    None,
                )
                if uid0 is None:
                    return {
                        "pushed": False,
                        "reason": "burn_target_unavailable: no UID 0 in metagraph",
                        "burn_bp": weights.burn_bp,
                    }
                burn_target = uid0
            weights.weights_bp[burn_target] = (
                weights.weights_bp.get(burn_target, 0) + weights.burn_bp
            )
            weights.u16[burn_target] = to_u16(weights.weights_bp[burn_target])
            weights.burn_target = burn_target
        if not weights.u16:
            return {
                "pushed": False,
                "reason": "no eligible miner yet",
                "not_ranked": weights.not_ranked,
            }
        state_path = self.data_dir / "runtime" / "weights.json"
        previous = _read_json(state_path) or {}
        same_vector = previous.get("u16") == weights.u16
        last_block = int(previous.get("block_number") or 0)
        current_block = int(head["block_number"])
        inside_interval = (
            same_vector and current_block - last_block < self.weight_interval_blocks
        )

        if operator_hotkey and await self.chain.pending_weight_commit(self.netuid, operator_hotkey):
            return {
                "pushed": False,
                "reason": "pending_reveal",
                "u16": weights.u16,
            }

        uids = await self.chain.uids_for(self.netuid, list(weights.u16))
        revealed = await self.chain.revealed_weights(self.netuid)
        validator_uid = uids.get(operator_hotkey)
        if validator_uid is None:
            validator_uid = (await self.chain.uids_for(self.netuid, [operator_hotkey])).get(
                operator_hotkey
            )
        if validator_uid is not None and _weights_match(
            revealed.get(int(validator_uid), {}), weights.u16, uids
        ):
            if inside_interval:
                return {
                    "pushed": False,
                    "reason": "already revealed on chain",
                    "vector": weights.u16,
                    "block_number": last_block,
                }
            # The vector matches the chain, but the interval has elapsed. Renew
            # set_weights so the validator stays active between question waves.
        elif inside_interval:
            return {
                "pushed": False,
                "reason": "same vector inside the weight interval",
                "block_number": last_block,
            }
        try:
            result = await self.chain.set_weights(self.netuid, weights.u16, self.wallet)
        except Exception as error:  # noqa: BLE001 - the chain rate limit is a state, not a crash
            return {
                "pushed": False,
                "reason": f"weight push rejected, will retry: {type(error).__name__}: {error}",
                "u16": weights.u16,
            }
        if result.get("success") is not True:
            # Do not persist the interval state: the next tick must retry.
            return {
                "pushed": False,
                "reason": f"set_weights failed, will retry: {result.get('message')}",
                "u16": weights.u16,
                "result": result,
            }
        record = {
            "schema": RUNTIME_SCHEMA,
            "netuid": self.netuid,
            "u16": weights.u16,
            "weights_bp": weights.weights_bp,
            "eligible": weights.eligible,
            "burn_bp": weights.burn_bp,
            "burn_target": weights.burn_target,
            "pushed_at": format_utc(now),
            "block_number": current_block,
            "block_hash": head.get("block_hash"),
            "result": result,
        }
        _write_json(state_path, record)
        self._weights_pushed_at = record["pushed_at"]
        return {"pushed": bool(result.get("success")), **record}

    async def _scoring_identity(self, now: datetime) -> ScoringIdentity | None:
        """Delivery-subnet identity (674 on testnet), never the question's chain.

        The question snapshot decides observed/outcome; this identity decides
        coldkey, stake and UID for linear-stake scoring and the clone-cluster
        cap. When it cannot be
        read the runtime keeps the last good identity; if it never had one it
        returns None and refuses to finalize (never falls back to the question's
        metagraph, which belongs to another subnet).
        """
        try:
            identity = await ScoringIdentity.from_chain_port(
                self.chain, netuid=self.netuid, network=self.network
            )
            if identity.netuid != self.netuid or identity.network != self.network:
                raise ValueError(
                    f"scoring identity is {identity.network}/{identity.netuid}, "
                    f"expected {self.network}/{self.netuid}"
                )
        except Exception as error:  # noqa: BLE001 - report and retry, do not swap chains
            self.errors.append(
                {
                    "question_id": None,
                    "error": f"scoring identity: {type(error).__name__}: {error}",
                }
            )
            self._scoring_unavailable = self._scoring_cache is None
            return self._scoring_cache
        self._scoring_cache = identity
        self._scoring_unavailable = False
        return identity

    def _question_counts(
        self, now: datetime, services: dict[str, ValidatorService] | None = None
    ) -> dict[str, Any]:
        if services is None:
            services = self.services_snapshot()
        counts = {"total": len(services), "open": 0, "pending": 0, "finalized": 0, "scored": 0}
        for service in services.values():
            question = service.question
            if parse_utc(question["opens_at"]) <= now < parse_utc(question["closes_at"]):
                counts["open"] += 1
            finalized = service.finalized_resolution()
            if finalized is None and service.proposed_resolution() is not None:
                counts["pending"] += 1
            if finalized is not None:
                counts["finalized"] += 1
            counts["scored"] += len(
                {record["miner_hotkey"] for record in service.store.records(question["id"], {"score"})}
            )
        return counts

    def _write_heartbeat(self, now: datetime, report: dict[str, Any]) -> None:
        _, services, _ = self.snapshot()
        heartbeat = {
            "schema": RUNTIME_SCHEMA,
            "ok": not self.errors,
            "network": self.network,
            "netuid": self.netuid,
            "validator_hotkey": self.operator.ss58_address,
            "updated_at": format_utc(now),
            "last_poll_at": report.get("checked_at"),
            "head": report.get("head"),
            "questions": report.get("questions"),
            "pending_resolutions": [
                {
                    "question_id": question_id,
                    "dispute_window_ends_at": record["dispute_window_ends_at"],
                }
                for question_id, service in services.items()
                if service.finalized_resolution() is None
                and (record := service.proposed_resolution()) is not None
            ],
            "finalized": [
                {"question_id": question_id, "resolution_id": record["id"]}
                for question_id, service in services.items()
                if (record := service.finalized_resolution()) is not None
            ],
            "price_resolution_pending": [item["question_id"] for item in self.price_pending],
            "price_waiting": list(self.price_pending),
            "evidence_errors": self.evidence_errors,
            "weights": report.get("weights"),
            "errors": self.errors,
        }
        _write_json(self.data_dir / "runtime" / "validator.json", heartbeat)


class RuntimeHTTPServer:
    """Commit/reveal intake for many questions, routed by ``question_id``."""

    def __init__(self, runtime: RuntimeValidator, host: str = "127.0.0.1", port: int = 8091) -> None:
        self.runtime = runtime
        handler = _make_runtime_handler(runtime)
        self.httpd = ThreadingHTTPServer((host, port), handler)
        self.host = self.httpd.server_address[0]
        self.port = int(self.httpd.server_address[1])
        self._thread: threading.Thread | None = None

    @property
    def url(self) -> str:
        return f"http://{self.host}:{self.port}"

    def start(self) -> RuntimeHTTPServer:
        self._thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)
        self._thread.start()
        return self

    def shutdown(self) -> None:
        self.httpd.shutdown()
        if self._thread is not None:
            self._thread.join(timeout=5)


def _ok(data: Any) -> dict[str, Any]:
    return {"ok": True, "data": data, "updated_at": utc_now(), "next_cursor": None}


def _error(code: str, message: str, **details: Any) -> dict[str, Any]:
    return {"ok": False, "error": {"code": code, "message": message, "details": details}}


def _make_runtime_handler(runtime: RuntimeValidator) -> Callable[..., BaseHTTPRequestHandler]:
    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, format: str, *args: Any) -> None:
            return

        def _service(self, question_id: str) -> ValidatorService | None:
            _, services, _ = runtime.snapshot()
            service = services.get(question_id)
            if service is None and runtime._question_file_exists(question_id):
                # Only a real question file may trigger a reload; an arbitrary
                # unknown id must not force a full rescan on every request.
                runtime.reload_questions()
                _, services, _ = runtime.snapshot()
                service = services.get(question_id)
            return service

        def do_GET(self) -> None:
            parsed = urlparse(self.path)
            if parsed.path == "/health":
                self._respond(
                    HTTPStatus.OK,
                    _ok(
                        {
                            "status": "ok",
                            "questions": runtime._question_counts(runtime.clock()),
                            "validator_hotkey": runtime.operator.ss58_address,
                        }
                    ),
                )
                return
            if parsed.path == "/records":
                query = parse_qs(parsed.query)
                question_id = (query.get("question_id") or [""])[0]
                service = self._service(question_id)
                if service is None:
                    self._respond(
                        HTTPStatus.NOT_FOUND, _error("not_found", "unknown question", question_id=question_id)
                    )
                    return
                self._respond(HTTPStatus.OK, _ok(service.store.records(question_id)))
                return
            self._respond(HTTPStatus.NOT_FOUND, _error("not_found", "unknown path", path=parsed.path))

        def do_POST(self) -> None:
            parsed = urlparse(self.path)
            try:
                payload = self._read_json()
                question_id = payload.get("question_id")
                service = self._service(question_id)
                if service is None:
                    self._respond(
                        HTTPStatus.NOT_FOUND, _error("not_found", "unknown question", question_id=question_id)
                    )
                    return
                if parsed.path == "/commit":
                    record = service.submit_commit(payload, now=runtime.clock())
                elif parsed.path == "/reveal":
                    record = service.submit_reveal(payload, now=runtime.clock())
                else:
                    self._respond(
                        HTTPStatus.NOT_FOUND, _error("not_found", "unknown path", path=parsed.path)
                    )
                    return
            except ProtocolError as error:
                self._respond(
                    ERROR_STATUS.get(error.code, HTTPStatus.BAD_REQUEST),
                    _error(error.code, error.message, **error.details),
                )
                return
            except Exception as error:  # noqa: BLE001 - defensive: never kill the server
                self._respond(HTTPStatus.INTERNAL_SERVER_ERROR, _error("internal", str(error)))
                return
            self._respond(HTTPStatus.OK, _ok(record))

        def _read_json(self) -> dict[str, Any]:
            length = int(self.headers.get("Content-Length") or 0)
            raw = self.rfile.read(length) if length else b"{}"
            try:
                payload = json.loads(raw.decode("utf-8"))
            except json.JSONDecodeError as error:
                raise ProtocolError("invalid_question", f"body is not JSON: {error}") from error
            if not isinstance(payload, dict):
                raise ProtocolError("invalid_question", "body must be a JSON object")
            return payload

        def _respond(self, status: HTTPStatus, payload: dict[str, Any]) -> None:
            body = json.dumps(payload, sort_keys=True).encode("utf-8")
            self.send_response(int(status))
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

    return Handler


# --- miner runtime ----------------------------------------------------------


def probability_from_baseline(
    question: dict[str, Any],
    baseline: dict[str, Any],
    *,
    seed: int,
    noise: float = 0.15,
) -> int:
    """Logistic probability in basis points from a baseline value and the rule.

    ``baseline`` is a JSON artifact with ``value`` (threshold rules) or
    ``numerator``/``denominator`` (ratio rules) and a ``scale``. The seed makes
    three miners with the same baseline disagree deterministically.
    """
    rule = question.get("resolution_rule") or {}
    kind = rule.get("kind")
    if kind in ("threshold", "formula"):
        value = float(baseline["value"])
    elif kind == "ratio":
        value = float(baseline["numerator"]) / float(baseline["denominator"])
    else:
        return 5000
    threshold = float(rule["threshold"])
    scale = float(baseline.get("scale") or max(abs(threshold) * 0.05, 1.0))
    z = (value - threshold) / scale
    if rule.get("op") in ("<=", "<"):
        z = -z
    rng = random.Random(f"{seed}:{question['id']}")
    z += rng.gauss(0.0, noise)
    probability = 1.0 / (1.0 + math.exp(-z))
    # convert to the contract's two-decimal probability exactly once
    basis_points = round(probability * 100) * 100
    return max(MIN_PROBABILITY_BP, min(MAX_PROBABILITY_BP, basis_points))


@dataclass
class RuntimeMiner:
    data_dir: Path
    validator_url: str
    keypair: Any
    seed: int = 1
    noise: float = 0.15
    poll_seconds: float = 30.0
    network: str = "test"
    clock: Callable[[], datetime] = _now
    timeout_seconds: float = 15.0
    questions: dict[str, dict[str, Any]] = field(default_factory=dict, init=False)
    questions_errors: list[dict[str, Any]] = field(default_factory=list, init=False)

    def __post_init__(self) -> None:
        self.data_dir = Path(self.data_dir)
        self.reload_questions()

    @property
    def hotkey(self) -> str:
        return self.keypair.ss58_address

    @property
    def state_path(self) -> Path:
        return self.data_dir / "runtime" / "miners" / f"{self.hotkey}.json"

    def reload_questions(self) -> None:
        questions, errors = load_questions(self.data_dir)
        self.questions = {}
        for question in questions:
            # Same shim as the validator: chain-sourced runtime questions fall
            # back to --network; an exchange question must declare its own
            # domain and is never given one here.
            self.questions[question["id"]] = runtime_question(question, self.network)
        self.questions_errors = errors

    def run_forever(self, once: bool = False) -> int:
        while True:
            try:
                report = self.tick()
                line = {"runtime": "miner", **report}
            except Exception as error:  # noqa: BLE001 - keep the loop alive across storage/network faults
                line = {
                    "runtime": "miner",
                    "hotkey": self.hotkey,
                    "checked_at": format_utc(self.clock()),
                    "actions": [],
                    "errors": [{"question_id": None, "error": f"{type(error).__name__}: {error}"}],
                    "committed": 0,
                    "revealed": 0,
                }
                if once:
                    print(json.dumps(line, sort_keys=True))
                    sys.stdout.flush()
                    return 1
            print(json.dumps(line, sort_keys=True))
            sys.stdout.flush()
            if once:
                return 0 if not line["errors"] else 1
            time.sleep(self.poll_seconds)

    def _baseline_payload(self) -> dict[str, Any] | None:
        """The pinned mainnet baseline state, loaded once per process."""
        try:
            from taotell.mechanism.baseline import load_baseline
            from taotell.mechanism.store import Store
        except ImportError:  # mechanism not installed in this checkout
            return None
        try:
            payload, _sha = load_baseline(Store.open(self.data_dir), "mainnet", PINNED_BASELINE_BLOCK)
            return payload
        except Exception:  # noqa: BLE001 - a missing baseline is a normal state
            return None

    def baseline_value(self, question: dict[str, Any]) -> float | None:
        """Prior value for the question from the pinned baseline.

        Chain questions go through mechanism's ``observed_value`` (payload is
        already the settlement state); price questions read the baseline candle
        close for their pair, because the question's own ``candle_open`` is a
        future date that cannot match a past baseline candle.
        """
        payload = self._baseline_payload()
        if payload is None:
            return None
        source = question.get("resolution_source") or {}
        kind = source.get("kind")
        if kind == "chain":
            if source.get("chain_id", question.get("chain_id")) != "mainnet":
                return None
            try:
                from taotell.mechanism.questions_v2 import observed_value

                value, _void_reason = observed_value(question, payload)
            except Exception:  # noqa: BLE001 - unsupported selector means no prior
                return None
            return None if value is None else float(value)
        if kind == "exchange":
            entry = (payload.get("prices") or {}).get(source.get("pair"))
            close = None if entry is None else entry.get("close_e8")
            return None if close is None else float(close)
        return None

    def prior(self, question: dict[str, Any]) -> dict[str, Any]:
        """Baseline artifact for the logistic prior, falling back to the threshold.

        ``data/baselines/<question_id>.json`` keeps working as an explicit
        override; otherwise the pinned mainnet baseline is the source and only a
        missing netuid/pair falls back to ``threshold * 1.1``.
        """
        stored = _read_json(self.data_dir / "baselines" / f"{question['id']}.json")
        if stored is not None:
            return {**stored, "source": stored.get("source", "file:baselines")}
        value = self.baseline_value(question)
        if value is not None:
            return {"value": value, "source": f"baseline:{PINNED_BASELINE_BLOCK}"}
        threshold = float(question["resolution_rule"]["threshold"])
        return {"value": threshold * 1.1, "source": "fallback:threshold*1.1"}

    def _save_state(self, state: dict[str, Any], moment: datetime) -> None:
        state["schema"] = RUNTIME_SCHEMA
        state["hotkey"] = self.hotkey
        state["updated_at"] = format_utc(moment)
        _write_json(self.state_path, state)

    def tick(self, now: datetime | None = None) -> dict[str, Any]:
        moment = now or self.clock()
        # Hot reload: a question added while this process is running must be seen
        # on the next tick without a restart (a missed daily round otherwise
        # stays invisible for the whole lifetime of the miner).
        self.reload_questions()
        state = _read_json(self.state_path) or {
            "schema": RUNTIME_SCHEMA,
            "hotkey": self.hotkey,
            "questions": {},
        }
        entries: dict[str, dict[str, Any]] = state.setdefault("questions", {})
        actions: list[dict[str, Any]] = []
        errors: list[dict[str, Any]] = []
        for question_id, question in self.questions.items():
            try:
                action = self._advance(question, entries, moment, state)
                if action is not None:
                    actions.append(action)
            except ProtocolError as error:
                errors.append({"question_id": question_id, "code": error.code, "error": error.message})
            except Exception as error:  # noqa: BLE001 - keep the other questions moving
                errors.append(
                    {"question_id": question_id, "error": f"{type(error).__name__}: {error}"}
                )
        try:
            self._save_state(state, moment)
        except Exception as error:  # noqa: BLE001 - report, do not kill the loop
            errors.append(
                {"question_id": None, "error": f"state write failed: {type(error).__name__}: {error}"}
            )
        return {
            "hotkey": self.hotkey,
            "checked_at": format_utc(moment),
            "actions": actions,
            "errors": errors + self.questions_errors,
            "committed": sum(1 for entry in entries.values() if entry.get("commit_id")),
            "revealed": sum(1 for entry in entries.values() if entry.get("reveal_id")),
        }

    def _advance(
        self,
        question: dict[str, Any],
        entries: dict[str, dict[str, Any]],
        now: datetime,
        state: dict[str, Any],
    ) -> dict[str, Any] | None:
        question_id = question["id"]
        entry = entries.setdefault(question_id, {})
        opens = parse_utc(question["opens_at"])
        closes = parse_utc(question["closes_at"])
        reveal_ends = parse_utc(question["reveal_ends_at"])
        if not entry.get("commit_id") and opens <= now < closes:
            baseline = self.prior(question)
            probability_bp = probability_from_baseline(
                question, baseline, seed=self.seed, noise=self.noise
            )
            nonce = entry.get("nonce") or new_nonce()
            submission_id = entry.get("submission_id") or new_submission_id()
            entry.update(
                {
                    "probability_bp": probability_bp,
                    "nonce": nonce,
                    "submission_id": submission_id,
                    "committed_at": format_utc(now),
                    "prior_source": baseline.get("source"),
                    "prior_value": baseline.get("value"),
                }
            )
            # Persist the nonce and submission id BEFORE the HTTP call: if the
            # process dies after the validator stored the commit, a restart
            # resends the same submission_id (idempotent) instead of double-signing.
            self._save_state(state, now)
            record = build_commit(
                question=question,
                miner_hotkey=self.hotkey,
                probability_bp=probability_bp,
                reason=entry.get("reason") or "baseline logistic + seeded noise",
                nonce=nonce,
                created_at=now,
                submission_id=submission_id,
                keypair=self.keypair,
            )
            stored = http_request(self.validator_url + "/commit", record, self.timeout_seconds)
            entry["commit_id"] = stored["id"]
            self._save_state(state, now)
            return {
                "question_id": question_id,
                "action": "commit",
                "commit_id": stored["id"],
                "probability_bp": probability_bp,
                "prior_source": baseline.get("source"),
                "prior_value": baseline.get("value"),
                "http_status": 200,
            }
        if entry.get("commit_id") and not entry.get("reveal_id") and closes <= now < reveal_ends:
            record = build_reveal(
                commit_record={
                    "question_id": question_id,
                    "submission_id": entry["submission_id"],
                },
                probability_bp=int(entry["probability_bp"]),
                reason=entry.get("reason") or "baseline logistic + seeded noise",
                nonce=entry["nonce"],
                created_at=now,
                miner_hotkey=self.hotkey,
                keypair=self.keypair,
            )
            stored = http_request(self.validator_url + "/reveal", record, self.timeout_seconds)
            entry["reveal_id"] = stored["id"]
            entry["revealed_at"] = format_utc(now)
            self._save_state(state, now)
            return {"question_id": question_id, "action": "reveal", "reveal_id": stored["id"]}
        return None


# --- CLI --------------------------------------------------------------------


def build_parser(kind: str) -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog=f"taotell {kind} run")
    parser.add_argument("--data", default=os.environ.get("TAOTELL_DATA_DIR", "data"))
    parser.add_argument("--network", default="test")
    parser.add_argument("--netuid", type=int, default=None)
    parser.add_argument("--port", type=int, default=8091)
    parser.add_argument("--poll", type=float, default=30.0)
    parser.add_argument("--once", action="store_true")
    parser.add_argument("--now", default=None, help="fixed RFC3339 UTC time (replay/one-shot)")
    parser.add_argument("--wallet-path", default=None)
    if kind == "validator":
        parser.add_argument("--wallet-name", default="taotell")
        parser.add_argument("--hotkey", default="validator")
        parser.add_argument("--dispute-seconds", type=int, default=86400)
        parser.add_argument("--weight-interval-blocks", type=int, default=DEFAULT_WEIGHT_INTERVAL_BLOCKS)
        parser.add_argument("--no-http", action="store_true", help="do not serve the intake endpoint")
    else:
        parser.add_argument("--validator-url", required=True)
        parser.add_argument("--wallet-name", default="taotell")
        parser.add_argument("--hotkey", default=None)
        parser.add_argument("--seed", type=int, default=1)
        parser.add_argument("--noise", type=float, default=0.15)
    return parser


def _split_kind(argv: list[str]) -> tuple[str | None, list[str]]:
    tokens = list(argv)
    if tokens and tokens[0] in ("validator", "miner"):
        kind = tokens.pop(0)
        if tokens and tokens[0] == "run":
            tokens.pop(0)
        return kind, tokens
    for candidate in ("validator", "miner"):
        if candidate in sys.argv:
            return candidate, tokens
    return None, tokens


def _load_keypair(args: Namespace, kind: str) -> Any:
    """Load the signing hotkey; bootstrap wallets may name theirs ``default``."""
    hotkey = args.hotkey or (args.wallet_name if kind == "miner" else "validator")
    path = {"path": args.wallet_path} if args.wallet_path else {}

    def load(name: str) -> Any:
        return bt.Wallet(name=args.wallet_name, hotkey=name, **path).hotkey

    try:
        return load(hotkey)
    except FileNotFoundError:
        available = sorted(
            file.name
            for file in (bt.Wallet(name=args.wallet_name, **path).path / args.wallet_name / "hotkeys").glob("*")
        )
        if "default" in available and hotkey not in available:
            return load("default")
        raise SystemExit(
            f"hotkey {hotkey!r} not found in wallet {args.wallet_name!r}; "
            f"available hotkeys: {', '.join(available) or 'none'}"
        ) from None


def _fixed_now(args: Namespace) -> datetime | None:
    return parse_utc(args.now) if args.now else None


def _run_validator(args: Namespace) -> int:
    if args.netuid is None:
        raise SystemExit("--netuid is required")
    operator = _load_keypair(args, "validator")
    wallet = bt.Wallet(name=args.wallet_name, hotkey=args.hotkey or "validator")
    runtime = RuntimeValidator(
        data_dir=Path(args.data),
        network=args.network,
        netuid=args.netuid,
        wallet=wallet,
        operator=operator,
        dispute_window=timedelta(seconds=args.dispute_seconds),
        poll_seconds=args.poll,
        weight_interval_blocks=args.weight_interval_blocks,
    )
    server = None
    if not args.no_http:
        server = RuntimeHTTPServer(runtime, port=args.port).start()
    fixed = _fixed_now(args)
    try:
        if args.once or fixed is not None:
            report = runtime.tick(fixed)
            print(json.dumps({"runtime": "validator", **report}, sort_keys=True))
            return 0 if not report["errors"] else 1
        return runtime.run_forever()
    finally:
        if server is not None:
            server.shutdown()


def _run_miner(args: Namespace) -> int:
    keypair = _load_keypair(args, "miner")
    miner = RuntimeMiner(
        data_dir=Path(args.data),
        validator_url=args.validator_url.rstrip("/"),
        keypair=keypair,
        seed=args.seed,
        noise=args.noise,
        poll_seconds=args.poll,
        network=args.network,
    )
    fixed = _fixed_now(args)
    if fixed is not None:
        return 0 if not miner.tick(fixed)["errors"] else 1
    return miner.run_forever(once=args.once)


def main(argv: list[str] | None = None) -> int:
    """Entry point used by ``taotell validator run`` / ``taotell miner run``.

    Accepts the forwarded flags (with the kind inferred from ``sys.argv``) or an
    explicit ``validator``/``miner`` first token, as the tests use.
    """
    tokens = list(sys.argv[1:] if argv is None else argv)
    kind, rest = _split_kind(tokens)
    if kind is None:
        print("usage: taotell {validator|miner} run --help", file=sys.stderr)
        return 2
    parser = build_parser(kind)
    try:
        args = parser.parse_args(rest)
    except SystemExit as error:  # --help / parse errors already printed
        return int(error.code or 0)
    try:
        return _run_validator(args) if kind == "validator" else _run_miner(args)
    except KeyboardInterrupt:
        return 0
    except SystemExit as error:
        print(str(error), file=sys.stderr)
        return 2
    except Exception as error:  # noqa: BLE001 - the CLI prints one line, not a traceback
        print(f"taotell {kind} run failed: {type(error).__name__}: {error}", file=sys.stderr)
        return 1


def validator_main(argv: list[str] | None = None) -> int:
    return main(["validator", *list(argv or [])])


def miner_main(argv: list[str] | None = None) -> int:
    return main(["miner", *list(argv or [])])


__all__ = [
    "ChainPort",
    "RuntimeHTTPServer",
    "RuntimeMiner",
    "RuntimeValidator",
    "SubnetChainPort",
    "main",
    "miner_main",
    "outcome_from_rule",
    "probability_from_baseline",
    "validator_main",
]


if __name__ == "__main__":  # `python -m taotell.subnet.runtime validator run ...`
    raise SystemExit(main())
