"""Validator runtime: accept commits/reveals, resolve, finalize, score, weight.

Lifecycle (contract v2 §5):

    commit  ->  reveal  ->  resolution.proposed  ->  resolution.finalized  ->  score

Nothing is mutated: finalization writes a *new* resolution record with
``status=finalized`` that ``supersedes`` the proposed one, and scores are only
written after that. Scores are per question; weights are aggregated across every
finalized question in the store (contract §6), so the five-question eligibility
gate is evaluated on real history rather than on one question.
"""

from __future__ import annotations

import json
import re
import threading
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any
from urllib.parse import parse_qs, urlparse

from .canonical import SCHEMA, canonical_json, digest, format_utc, parse_utc, utc_now
from .protocol import (
    ProtocolError,
    build_commit,
    check_windows,
    seal,
    verify_record,
    verify_reveal,
)
from .scoring import ScoreRow, WeightResult, aggregate_weights, brier_bp, score_bp
from .snapshot import Snapshot
from .store import RecordStore

DEFAULT_DISPUTE_WINDOW = timedelta(hours=24)
# Server wall-clock tolerance for a record's self-reported created_at. Shared
# with the runtime's chain-anchor skew handling so both sides use one bound.
CLOCK_SKEW_TOLERANCE = timedelta(seconds=30)


_IDENTITY_TOKEN = object()
# Set only inside ScoringIdentity.from_chain_port, so __post_init__ can tell a
# factory construction from a caller's dataclasses.replace()/direct call.
_BUILD_GUARD = threading.local()


@dataclass(frozen=True)
class ScoringIdentity:
    """Trusted miner identity for scoring and weights (delivery subnet).

    The only way to build one is :meth:`from_chain_port`, which reads the
    metagraph and head block itself from a chain port; the rows are frozen and
    the block hash pins what was read. ``ValidatorService`` accepts only this
    type (or None for legacy stores that score against the question snapshot).
    This is an API boundary that makes a caller-supplied identity map impossible,
    not a sandbox against a hostile Python process.
    """

    netuid: int
    network: str
    block_number: int
    block_hash: str
    rows: tuple[tuple[str, tuple[tuple[str, Any], ...]], ...]
    # Stamped by from_chain_port via object.__setattr__. init=False keeps the
    # token out of dataclasses.replace(), so a forged ``rows`` cannot be
    # wrapped in a valid identity.
    _token: Any = field(default=None, init=False, repr=False, compare=False)

    def __post_init__(self) -> None:
        building = getattr(_BUILD_GUARD, "active", False)
        if not building and self._token is not _IDENTITY_TOKEN:
            raise TypeError(
                "ScoringIdentity is built by ScoringIdentity.from_chain_port(port, ...); "
                "a caller-supplied identity map is not accepted"
            )
        if not re.fullmatch(r"[0-9a-f]{64}", str(self.block_hash)):
            raise ValueError("ScoringIdentity needs a 64-hex block hash")
        if not self.rows:
            raise ValueError("ScoringIdentity needs a non-empty hotkey set")
        for hotkey, fields in self.rows:
            values = dict(fields)
            if not isinstance(hotkey, str) or not isinstance(values.get("coldkey"), str):
                raise TypeError("ScoringIdentity rows must be (hotkey, coldkey)")
            try:
                int(values["alpha_stake_rao"])
            except (KeyError, TypeError, ValueError) as error:
                raise ValueError(f"ScoringIdentity row {hotkey} has no integer stake") from error

    @classmethod
    async def from_chain_port(
        cls, port: Any, *, netuid: int, network: str | None = None
    ) -> ScoringIdentity:
        """Read the delivery metagraph through a real ``SubnetChainPort``.

        The provenance boundary is: final class + **exact** type + capability
        token. ``SubnetChainPort`` cannot be subclassed, ``type(port)`` must be
        that exact class (an ``isinstance``-spoofing ``__class__`` property is
        rejected), and the instance must carry the module-private ``_PORT_TOKEN``.
        The lazy import avoids the subnet.validator <-> subnet.runtime cycle.

        This is an API boundary, not an in-process sandbox: monkeypatching a real
        instance's methods (how the tests build fake chain state), stamping the
        token with ``object.__setattr__``, or editing this source are explicitly
        outside the threat model.
        """
        from .runtime import _PORT_TOKEN, SubnetChainPort

        # Exact type, not isinstance: an object can fake isinstance with a
        # ``__class__`` property, but type() reads the real class slot.
        if type(port) is not SubnetChainPort or getattr(
            port, "_port_token", None
        ) is not _PORT_TOKEN:
            raise TypeError(
                "ScoringIdentity.from_chain_port needs a real subnet.runtime.SubnetChainPort; "
                f"got {type(port).__name__}"
            )
        head = await port.head()
        chain_id = str(head.get("chain_id") or "")
        if network is not None and network != chain_id:
            raise ValueError(
                f"network {network!r} does not match the port chain {chain_id!r}"
            )
        raw_rows = await port.metagraph(int(netuid))
        rows = tuple(
            (
                str(row["hotkey"]),
                (
                    ("coldkey", str(row["coldkey"])),
                    ("alpha_stake_rao", int(row["alpha_stake_rao"])),
                    ("uid", int(row.get("uid", -1))),
                    ("validator_permit", bool(row.get("validator_permit", False))),
                ),
            )
            for row in raw_rows
        )
        _BUILD_GUARD.active = True
        try:
            identity = cls(
                netuid=int(netuid),
                network=chain_id or (network or ""),
                block_number=int(head["block_number"]),
                block_hash=str(head["block_hash"]).removeprefix("0x"),
                rows=rows,
            )
        finally:
            _BUILD_GUARD.active = False
        object.__setattr__(identity, "_token", _IDENTITY_TOKEN)
        return identity

    def metagraph(self) -> dict[str, dict[str, Any]]:
        return {hotkey: dict(fields) for hotkey, fields in self.rows}

    def hotkey_row(self, hotkey: str) -> dict[str, Any] | None:
        for candidate, fields in self.rows:
            if candidate == hotkey:
                return dict(fields)
        return None


@dataclass
class ValidatorService:
    """Pure service layer; the HTTP server and scripts call into this."""

    question: dict[str, Any]
    store: RecordStore
    operator: Any  # sr25519 Keypair of the operator/validator hotkey
    dispute_window: timedelta = DEFAULT_DISPUTE_WINDOW
    # Identity for scoring/weights: the delivery subnet, built by the runtime.
    # None keeps the legacy behaviour (score against the question snapshot).
    scoring_identity: ScoringIdentity | None = None
    _lock: threading.Lock = field(default_factory=threading.Lock, repr=False)

    def __post_init__(self) -> None:
        check_windows(self.question)
        if self.question.get("chain_id") is None:
            raise ProtocolError("invalid_question", "question has no chain_id")
        if self.dispute_window < timedelta(0):
            raise ProtocolError("invalid_question", "dispute window cannot be negative")
        if self.scoring_identity is not None and not isinstance(
            self.scoring_identity, ScoringIdentity
        ):
            raise TypeError(
                "scoring_identity must be a ScoringIdentity built from the delivery "
                f"metagraph, not {type(self.scoring_identity).__name__}"
            )

    # --- intake -----------------------------------------------------------

    def submit_commit(
        self, record: dict[str, Any], *, now: datetime | None = None
    ) -> dict[str, Any]:
        verify_record(record)
        self._require(record, "commit")
        self._require_not_resolved(record["question_id"])
        if now is not None:
            self._check_commit_clock(record, now)
        existing = self.store.commit_for_submission(record["question_id"], record["submission_id"])
        if existing is not None:
            return existing
        self._require_open(parse_utc(record["created_at"]))
        latest = self.store.latest_commit(
            record["question_id"], record["miner_hotkey"], parse_utc(self.question["closes_at"])
        )
        expected_version = 1 if latest is None else int(latest["version"]) + 1
        if int(record["version"]) != expected_version:
            raise ProtocolError(
                "invalid_question",
                "commit version is not the next free version",
                expected_version=expected_version,
                received=int(record["version"]),
            )
        if latest is not None and record.get("replaces_id") != latest["id"]:
            raise ProtocolError(
                "invalid_question",
                "commit replaces_id must point at the previous version",
                previous_id=latest["id"],
            )
        with self._lock:
            self.store.append(record)
        return record

    def submit_reveal(
        self, record: dict[str, Any], *, now: datetime | None = None
    ) -> dict[str, Any]:
        verify_record(record)
        self._require(record, "reveal")
        self._require_not_resolved(record["question_id"])
        if now is not None:
            self._check_reveal_clock(record, now)
        existing = self.store.reveal_for_submission(record["question_id"], record["submission_id"])
        if existing is not None:
            return existing
        commit = self.store.commit_for_submission(record["question_id"], record["submission_id"])
        if commit is None:
            raise ProtocolError(
                "not_revealed",
                "reveal has no matching commit",
                submission_id=record["submission_id"],
            )
        latest = self.store.latest_commit(
            record["question_id"], commit["miner_hotkey"], parse_utc(self.question["closes_at"])
        )
        if latest is None or latest["submission_id"] != commit["submission_id"]:
            raise ProtocolError(
                "invalid_question",
                "reveal does not target the latest commit version before close",
                expected_submission_id=None if latest is None else latest["submission_id"],
            )
        verify_reveal(commit_record=commit, reveal_record=record, question=self.question)
        with self._lock:
            self.store.append(record)
        return record

    def _require(self, record: dict[str, Any], record_type: str) -> None:
        if record.get("type") != record_type:
            raise ProtocolError("invalid_question", f"expected a {record_type} record")
        if int(record.get("schema", 0)) != SCHEMA:
            raise ProtocolError("invalid_question", "record schema must be 2")
        if record.get("question_id") != self.question["id"]:
            raise ProtocolError(
                "invalid_question",
                "record belongs to another question",
                expected=self.question["id"],
            )
        if record_type in ("commit", "reveal"):
            signer = (record.get("signature") or {}).get("signer_hotkey")
            if signer != record.get("miner_hotkey"):
                raise ProtocolError(
                    "invalid_question", "miner record must be signed by the miner hotkey"
                )
        # Commits carry chain_id; reveals bind the chain through the commit
        # preimage they must match (contract §3), so only check when present.
        if "chain_id" in record and record["chain_id"] != self.question["chain_id"]:
            raise ProtocolError(
                "invalid_question",
                "record was signed for another chain",
                expected=self.question["chain_id"],
            )

    def _require_open(self, moment: datetime) -> None:
        if moment < parse_utc(self.question["opens_at"]):
            raise ProtocolError(
                "question_closed",
                "question is not open yet",
                question_id=self.question["id"],
                opens_at=self.question["opens_at"],
            )
        if moment >= parse_utc(self.question["closes_at"]):
            raise ProtocolError(
                "question_closed",
                "question is closed",
                question_id=self.question["id"],
                closes_at=self.question["closes_at"],
            )

    def _require_not_resolved(self, question_id: str) -> None:
        if self.store.records(question_id, {"resolution"}):
            raise ProtocolError(
                "question_closed",
                "question already has a resolution; no new records are accepted",
                question_id=question_id,
            )

    def _check_skew(self, record: dict[str, Any], now: datetime) -> None:
        created = parse_utc(record["created_at"])
        if abs(now - created) > CLOCK_SKEW_TOLERANCE:
            raise ProtocolError(
                "clock_skew",
                "record created_at is outside the server clock tolerance "
                f"({int(CLOCK_SKEW_TOLERANCE.total_seconds())}s)",
                created_at=record["created_at"],
                server_time=format_utc(now),
            )

    def _check_commit_clock(self, record: dict[str, Any], now: datetime) -> None:
        self._check_skew(record, now)
        question = self.question
        if now < parse_utc(question["opens_at"]):
            raise ProtocolError(
                "question_closed",
                "question is not open yet",
                question_id=question["id"],
                opens_at=question["opens_at"],
                server_time=format_utc(now),
            )
        if now >= parse_utc(question["closes_at"]):
            raise ProtocolError(
                "question_closed",
                "question is closed",
                question_id=question["id"],
                closes_at=question["closes_at"],
                server_time=format_utc(now),
            )

    def _check_reveal_clock(self, record: dict[str, Any], now: datetime) -> None:
        self._check_skew(record, now)
        question = self.question
        if now < parse_utc(question["closes_at"]):
            raise ProtocolError(
                "question_closed",
                "reveal arrived before the question closed",
                closes_at=question["closes_at"],
                server_time=format_utc(now),
            )
        if now >= parse_utc(question["reveal_ends_at"]):
            raise ProtocolError(
                "not_revealed",
                "reveal arrived after reveal_ends_at",
                reveal_ends_at=question["reveal_ends_at"],
                server_time=format_utc(now),
            )

    # --- revealed submissions ---------------------------------------------

    def revealed_submissions(
        self, question_id: str | None = None
    ) -> list[tuple[dict[str, Any], dict[str, Any]]]:
        """``(commit, reveal)`` for the latest commit before close that was revealed.

        A newer commit without a reveal invalidates the older revealed version,
        because the latest version before close is the only scoreable one.
        """
        question_id = question_id or self.question["id"]
        question = self._question(question_id)
        closes = parse_utc(question["closes_at"])
        reveals = {
            record["submission_id"]: record
            for record in self.store.records(question_id, {"reveal"})
        }
        latest: dict[str, dict[str, Any]] = {}
        for commit in self.store.records(question_id, {"commit"}):
            if parse_utc(commit["created_at"]) >= closes:
                continue
            hotkey = commit["miner_hotkey"]
            current = latest.get(hotkey)
            newer = current is None or int(commit["version"]) > int(current["version"])
            if newer:
                latest[hotkey] = commit
        pairs = []
        for commit in latest.values():
            reveal = reveals.get(commit["submission_id"])
            if reveal is not None:
                pairs.append((commit, reveal))
        pairs.sort(key=lambda pair: pair[0]["miner_hotkey"])
        return pairs

    def _question(self, question_id: str) -> dict[str, Any]:
        if question_id == self.question["id"]:
            return self.question
        path = self.store.root / "questions" / f"{question_id}.json"
        if not path.exists():
            raise ProtocolError("not_found", "unknown question", question_id=question_id)
        return json.loads(path.read_text(encoding="utf-8"))

    # --- resolution lifecycle ---------------------------------------------

    def resolutions(self, question_id: str | None = None) -> list[dict[str, Any]]:
        return self.store.records(question_id or self.question["id"], {"resolution"})

    def finalized_resolution(
        self, question_id: str | None = None, resolution_id: str | None = None
    ) -> dict[str, Any] | None:
        """Latest finalized resolution for a question (optionally by id)."""
        candidates = [
            record
            for record in self.resolutions(question_id)
            if record.get("status") == "finalized"
        ]
        if resolution_id is not None:
            return next((record for record in candidates if record["id"] == resolution_id), None)
        if not candidates:
            return None
        return max(candidates, key=lambda record: (record.get("finalized_at") or "", record["id"]))

    def proposed_resolution(self, question_id: str | None = None) -> dict[str, Any] | None:
        pending = [
            record
            for record in self.resolutions(question_id)
            if record.get("status") == "proposed"
        ]
        if not pending:
            return None
        return max(pending, key=lambda record: (record.get("proposed_at") or "", record["id"]))

    def _check_anchor(self, anchor: dict[str, Any], previous: dict[str, Any] | None) -> None:
        """Anchor must be the first block at or after ``resolves_at``."""
        resolves_at = parse_utc(self.question["resolves_at"])
        if parse_utc(anchor["timestamp"]) < resolves_at:
            raise ProtocolError(
                "invalid_question",
                "anchor block is before resolves_at",
                resolves_at=self.question["resolves_at"],
                anchor_timestamp=anchor["timestamp"],
            )
        if previous is None:
            raise ProtocolError(
                "invalid_question", "snapshot has no previous_block, anchor cannot be verified"
            )
        if int(previous["block_number"]) != int(anchor["block_number"]) - 1:
            raise ProtocolError(
                "invalid_question",
                "previous_block is not the block before the anchor",
                previous_block=previous["block_number"],
                anchor_block=anchor["block_number"],
            )
        if parse_utc(previous["timestamp"]) >= resolves_at:
            raise ProtocolError(
                "invalid_question",
                "an earlier block already satisfied resolves_at",
                previous_timestamp=previous["timestamp"],
                resolves_at=self.question["resolves_at"],
            )

    def _check_price(
        self, observed: dict[str, Any], snapshot: Snapshot, *, void: bool = False
    ) -> None:
        """Price resolutions are anchored on a daily candle, not a block."""
        source = self.question.get("resolution_source") or {}
        pair = source.get("pair")
        candle_open = source.get("candle_open")
        close = snapshot.query("CandleClose")
        if not isinstance(close, list) or len(close) != 2 or close[0] != pair:
            raise ProtocolError(
                "invalid_question",
                "snapshot has no CandleClose for this pair",
                pair=pair,
            )
        window = snapshot.query("CandleWindowClosed")
        if not isinstance(window, list) or (window[1] is not True and not void):
            raise ProtocolError(
                "invalid_question",
                "snapshot candle is not closed",
                pair=pair,
            )
        opened = snapshot.query("CandleOpen")
        if not isinstance(opened, list) or opened[0] != pair or opened[1] != candle_open:
            raise ProtocolError(
                "invalid_question",
                "snapshot candle does not match the question's candle_open",
                candle_open=candle_open,
            )
        value = observed.get("value")
        if not void and (value is None or int(value) != int(close[1])):
            raise ProtocolError(
                "invalid_question",
                "observed value does not match the candle close",
                observed=value,
                candle=close[1],
            )

    def _check_observed(
        self, observed: dict[str, Any], snapshot: Snapshot, *, void: bool = False
    ) -> None:
        """Recompute the observed value from the snapshot's chain reads."""
        if void:
            return
        source = self.question.get("resolution_source") or {}
        item = source.get("item")
        if not item:
            raise ProtocolError("invalid_question", "question has no resolution_source.item")
        netuid = int(source.get("netuid", self.question.get("netuid", 0)))
        entry = snapshot.query(item)
        if not isinstance(entry, list) or len(entry) != 2:
            raise ProtocolError(
                "invalid_question", "snapshot does not contain the resolution item", item=item
            )
        if int(entry[0]) != netuid:
            raise ProtocolError(
                "invalid_question", "snapshot item belongs to another netuid", expected=netuid
            )
        if isinstance(entry[1], list):
            # vector items (ValidatorPermit/Emission/Incentive) are settled by
            # the mechanism formula path; there is no scalar to compare here.
            return
        expected = int(entry[1])
        if int(observed.get("value", -1)) != expected:
            raise ProtocolError(
                "invalid_question",
                "observed value does not match the snapshot",
                observed=observed.get("value"),
                snapshot=expected,
            )

    def propose_resolution(
        self,
        *,
        observed: dict[str, Any],
        outcome: int | None,
        snapshot: Snapshot,
        now: datetime | None = None,
        void: bool = False,
        void_reason: str | None = None,
        supersedes: str | None = None,
    ) -> dict[str, Any]:
        """Write the ``proposed`` resolution record (no scores yet)."""
        existing = self.finalized_resolution()
        if existing is not None and supersedes is None:
            return existing
        proposed = self.proposed_resolution()
        if proposed is not None and supersedes is None:
            return proposed
        moment = now or datetime.now().astimezone()
        snapshot.check()
        anchor = snapshot.anchor
        if anchor["chain_id"] != self.question["chain_id"]:
            raise ProtocolError(
                "invalid_question",
                "snapshot belongs to another chain",
                expected=self.question["chain_id"],
            )
        if moment < parse_utc(anchor["timestamp"]):
            raise ProtocolError(
                "invalid_question",
                "cannot propose a resolution before the anchor block time",
                anchor_timestamp=anchor["timestamp"],
            )
        source = self.question.get("resolution_source") or {}
        if source.get("kind") == "exchange":
            self._check_price(observed, snapshot, void=void)
        else:
            self._check_anchor(anchor, snapshot.previous_block)
            self._check_observed(observed, snapshot, void=void)
        if void and outcome is not None:
            raise ProtocolError("invalid_question", "void resolutions have outcome=null")
        if not void and outcome not in (0, 1):
            raise ProtocolError("invalid_question", "outcome must be 0 or 1")

        body = {
            "type": "resolution",
            "schema": SCHEMA,
            "question_id": self.question["id"],
            "chain_id": self.question["chain_id"],
            "anchor": anchor,
            "source_snapshot": snapshot.reference(),
            "observed": observed,
            "outcome": None if void else int(outcome),
            "void": bool(void),
            "void_reason": void_reason,
            "status": "proposed",
            "proposed_at": format_utc(moment),
            "dispute_window_ends_at": format_utc(moment + self.dispute_window),
            "finalized_at": None,
            "supersedes": supersedes,
        }
        body["attestations"] = [_attest(self.operator, body)]
        resolution = seal(body, self.operator)
        with self._lock:
            self.store.append(resolution)
        return resolution

    def confirm_resolution(
        self, resolution_id: str, *, now: datetime | None = None
    ) -> dict[str, Any]:
        """Finalize a proposed resolution after its dispute window, then score."""
        moment = now or datetime.now().astimezone()
        record = self.store.read(self.question["id"], resolution_id)
        if record.get("type") != "resolution":
            raise ProtocolError("invalid_question", "record is not a resolution")
        if record.get("status") == "finalized":
            return record
        if record.get("status") != "proposed":
            raise ProtocolError("invalid_question", "only proposed resolutions can be finalized")
        if moment < parse_utc(record["dispute_window_ends_at"]):
            raise ProtocolError(
                "invalid_question",
                "dispute window has not ended",
                dispute_window_ends_at=record["dispute_window_ends_at"],
            )
        anchor = record["anchor"]
        if moment < parse_utc(anchor["timestamp"]):
            raise ProtocolError(
                "invalid_question",
                "cannot finalize before the anchor block time",
                anchor_timestamp=anchor["timestamp"],
            )
        existing = self.finalized_resolution()
        # Idempotent for a retry, but a correction (which names the current
        # finalized record in ``supersedes``) is allowed to finalize.
        if existing is not None and record.get("supersedes") != existing["id"]:
            return existing

        body = {
            "type": "resolution",
            "schema": SCHEMA,
            "question_id": record["question_id"],
            "chain_id": record["chain_id"],
            "anchor": anchor,
            "source_snapshot": record["source_snapshot"],
            "observed": record["observed"],
            "outcome": record["outcome"],
            "void": record["void"],
            "void_reason": record.get("void_reason"),
            "status": "finalized",
            "proposed_at": record["proposed_at"],
            "dispute_window_ends_at": record["dispute_window_ends_at"],
            "finalized_at": format_utc(moment),
            "supersedes": record["id"],
        }
        body["attestations"] = [_attest(self.operator, body)]
        finalized = seal(body, self.operator)
        with self._lock:
            self.store.append(finalized)
        self._write_scores(finalized, moment)
        return finalized

    def finalize(
        self,
        *,
        observed: dict[str, Any],
        outcome: int | None,
        snapshot: Snapshot,
        now: datetime | None = None,
        void: bool = False,
        void_reason: str | None = None,
        supersedes: str | None = None,
    ) -> dict[str, Any]:
        """Propose and (when the dispute window has already passed) finalize."""
        moment = now or datetime.now().astimezone()
        resolution = self.propose_resolution(
            observed=observed,
            outcome=outcome,
            snapshot=snapshot,
            now=moment,
            void=void,
            void_reason=void_reason,
            supersedes=supersedes,
        )
        if resolution.get("status") == "finalized":
            return resolution
        return self.confirm_resolution(resolution["id"], now=moment)

    def _write_scores(self, resolution: dict[str, Any], moment: datetime) -> list[dict[str, Any]]:
        return self.ensure_scores(resolution, now=moment, sync_weights=True)

    def ensure_scores(
        self,
        resolution: dict[str, Any] | None = None,
        *,
        now: datetime | None = None,
        sync_weights: bool = False,
    ) -> list[dict[str, Any]]:
        """Write any missing score rows for a finalized resolution; idempotent.

        ``confirm_resolution`` persists the finalized resolution before scoring.
        If a score write fails midway, the next tick calls this again: already
        written (miner, resolution) rows are skipped and only the missing ones
        are appended, so the store heals without duplicate score records.

        A healthy finalized question (every revealed submission already has a
        score row for this ``resolution_id``) returns before loading the
        snapshot or recomputing weights, so per-tick recovery is cheap and does
        not append score weight corrections as time decay moves.
        """
        finalized = resolution or self.finalized_resolution()
        if finalized is None:
            return []
        if finalized.get("status") not in ("finalized", "settled"):
            return []
        if finalized.get("void"):
            return []
        moment = now or datetime.now().astimezone()
        question_id = finalized["question_id"]
        existing = {
            record["miner_hotkey"]
            for record in self.store.records(question_id, {"score"})
            if record.get("resolution_id") == finalized.get("id")
        }
        revealed = self.revealed_submissions(question_id)
        # Apply the documented next-round cooldown on the runtime path: a hotkey
        # that committed and missed a reveal in the previous round produces no
        # score in the next round.
        from taotell.mechanism.eligibility import eligibility as check_eligibility
        from taotell.mechanism.store import Store as MechanismStore

        mechanism_store = MechanismStore.open(self.store.root)
        question_document = self._question(question_id)
        eligible_pairs: list[tuple[dict[str, Any], dict[str, Any]]] = []
        for commit, reveal in revealed:
            hotkey = commit["miner_hotkey"]
            is_eligible, _audit = check_eligibility(
                mechanism_store, question_document, hotkey
            )
            if is_eligible:
                eligible_pairs.append((commit, reveal))
        eligible_hotkeys = {commit["miner_hotkey"] for commit, _ in eligible_pairs}
        if not sync_weights and eligible_hotkeys <= existing:
            # Healthy path: no snapshot load, no weights() call, no writes.
            return []
        snapshot = Snapshot.load(finalized["source_snapshot"]["path"])
        snapshot.check(finalized["source_snapshot"])
        # Identity for scoring: the delivery subnet (674) when the runtime
        # supplies it, otherwise the question's own anchored metagraph.
        metagraph = self.scoring_identity.metagraph() if self.scoring_identity else snapshot.metagraph()
        stakes = {hotkey: int(row.get("alpha_stake_rao", 0)) for hotkey, row in metagraph.items()}
        written: list[dict[str, Any]] = []
        for commit, reveal in eligible_pairs:
            hotkey = commit["miner_hotkey"]
            if hotkey not in metagraph or hotkey in existing:
                continue
            probability_bp = int(reveal["probability_bp"])
            brier = brier_bp(probability_bp, int(finalized["outcome"]))
            score_record = {
                "type": "score",
                "schema": SCHEMA,
                "question_id": question_id,
                "chain_id": finalized["chain_id"],
                "miner_hotkey": hotkey,
                "probability_bp": probability_bp,
                "outcome": int(finalized["outcome"]),
                "brier_bp": brier,
                "score_bp": score_bp(probability_bp, int(finalized["outcome"])),
                "stake_rao": str(stakes.get(hotkey, 0)),
                "weight_bp": 0,
                "computed_at": format_utc(moment),
                "resolution_id": finalized["id"],
                "supersedes": self._previous_score_id(question_id, hotkey),
            }
            sealed = seal(score_record, self.operator)
            with self._lock:
                self.store.append(sealed)
            existing.add(hotkey)
            written.append(sealed)

        # Sync the §6 weight vector only when rows were actually written or a
        # fresh finalize explicitly asked for it. Recomputing weights on every
        # healthy tick would be O(N^2) and would append score corrections as
        # the time decay changes the target weight_bp.
        if written or sync_weights:
            weights = self.weights(now=moment)
            self._sync_score_weights(weights, moment)
        return written

    def _sync_score_weights(self, weights: WeightResult, moment: datetime) -> None:
        for question_id in self.all_questions():
            resolution = self.finalized_resolution(question_id)
            if resolution is None:
                continue
            latest: dict[str, dict[str, Any]] = {}
            for record in self.store.records(question_id, {"score"}):
                if record.get("resolution_id") != resolution["id"]:
                    continue
                current = latest.get(record["miner_hotkey"])
                if current is None or _score_is_newer(record, current):
                    latest[record["miner_hotkey"]] = record
            for index, (hotkey, record) in enumerate(sorted(latest.items())):
                target = weights.weights_bp.get(hotkey, 0)
                if record.get("weight_bp") == target:
                    continue
                corrected = {
                    key: value
                    for key, value in record.items()
                    if key not in ("id", "signature", "supersedes")
                }
                corrected["supersedes"] = record["id"]
                corrected["weight_bp"] = target
                # strictly newer than the record it supersedes, so the latest
                # version is unambiguous even within the same second
                corrected["computed_at"] = format_utc(moment + timedelta(seconds=index + 1))
                with self._lock:
                    self.store.append(seal(corrected, self.operator))

    def _previous_score_id(self, question_id: str, hotkey: str) -> str | None:
        previous = [
            record
            for record in self.store.records(question_id, {"score"})
            if record.get("miner_hotkey") == hotkey
        ]
        if not previous:
            return None
        return max(previous, key=lambda record: parse_utc(record["computed_at"]))["id"]

    # --- scores and weights -----------------------------------------------

    def score_rows(self, question_ids: list[str] | None = None) -> list[ScoreRow]:
        """Every final score in the store, one row per (question, miner).

        The coldkey for each hotkey is resolved from the *anchored metagraph
        snapshot* of the question, never from the caller, so a fake coldkey map
        cannot hide identity; weight itself uses linear stake plus the
        exact-vector clone-cluster cap and UID 0 burn routing.
        """
        question_ids = question_ids or self.all_questions()
        rows: list[ScoreRow] = []
        for question_id in question_ids:
            resolution = self.finalized_resolution(question_id)
            if resolution is None or resolution.get("void"):
                continue
            snapshot = Snapshot.load(resolution["source_snapshot"]["path"])
            snapshot.check(resolution["source_snapshot"])
            metagraph = self.scoring_identity.metagraph() if self.scoring_identity else snapshot.metagraph()
            latest_by_miner: dict[str, dict[str, Any]] = {}
            for record in self.store.records(question_id, {"score"}):
                if record.get("resolution_id") != resolution["id"]:
                    continue
                current = latest_by_miner.get(record["miner_hotkey"])
                if current is None or _score_is_newer(record, current):
                    latest_by_miner[record["miner_hotkey"]] = record
            for record in latest_by_miner.values():
                hotkey = record["miner_hotkey"]
                if hotkey not in metagraph:
                    raise ValueError(f"hotkey {hotkey} is not in the anchored snapshot")
                rows.append(
                    ScoreRow(
                        question_id=question_id,
                        miner_hotkey=hotkey,
                        coldkey=metagraph[hotkey]["coldkey"],
                        score_bp=int(record["score_bp"]),
                        finalized_at=parse_utc(resolution["finalized_at"]),
                        stake_rao=int(record["stake_rao"]),
                    )
                )
        return rows

    def all_questions(self) -> list[str]:
        directory = self.store.root / "questions"
        if directory.exists():
            ids = [path.stem for path in sorted(directory.glob("*.json"))]
            if self.question["id"] not in ids:
                ids.append(self.question["id"])
            return ids
        return [self.question["id"]]

    def weights(
        self, now: datetime | None = None, *, burn_hotkey: str | None = None
    ) -> WeightResult:
        """Aggregate finalized scores. ``burn_hotkey`` must be a verified UID 0 target.

        The service deliberately does not assume the operator is UID 0: the
        chain-connected runtime resolves UID 0 and passes it explicitly. Without
        a target, unallocated weight stays in ``burn_bp`` for the caller.
        """
        rows = self.score_rows()
        # Weights are published only after a resolution is finalized; before that
        # there is no weight vector and no burn to push early.
        finalized_exists = any(
            self.finalized_resolution(question_id) is not None
            for question_id in self.all_questions()
        )
        if not finalized_exists:
            return WeightResult()
        return aggregate_weights(
            rows,
            now or datetime.now().astimezone(),
            burn_hotkey=burn_hotkey,
        )

    def push_weights(
        self, chain: Any, wallet: Any, netuid: int, weights: WeightResult
    ) -> dict[str, Any]:
        return chain.set_weights(netuid, weights.u16, wallet)


def _score_is_newer(record: dict[str, Any], current: dict[str, Any]) -> bool:
    """Newer timestamp wins; on a tie, a correcting record wins."""
    left, right = parse_utc(record["computed_at"]), parse_utc(current["computed_at"])
    if left != right:
        return left > right
    return record.get("supersedes") is not None and current.get("supersedes") is None


def _attest(operator: Any, body: dict[str, Any]) -> dict[str, Any]:
    """Validator attestation over the resolution without the attestation list."""
    signed = {**body, "attestations": []}
    payload = canonical_json(signed).encode("utf-8")
    return {
        "scheme": "sr25519",
        "validator_hotkey": operator.ss58_address,
        "signature_hex": "0x" + bytes(operator.sign(payload)).hex(),
        "payload_sha256": digest(signed),
    }


def verify_attestation(resolution: dict[str, Any]) -> bool:
    """Check every validator attestation on a sealed resolution."""
    from bittensor.keyfiles import Keypair
    from bittensor.sp_core import CRYPTO_SR25519

    body = {
        key: value
        for key, value in resolution.items()
        if key not in ("id", "signature", "attestations")
    }
    signed = {**body, "attestations": []}
    payload = canonical_json(signed).encode("utf-8")
    attestations = resolution.get("attestations") or []
    if not attestations:
        return False
    for attestation in attestations:
        if attestation.get("scheme") != "sr25519":
            return False
        if attestation.get("payload_sha256") != digest(signed):
            return False
        try:
            public = Keypair(
                ss58_address=attestation["validator_hotkey"], crypto_type=CRYPTO_SR25519
            )
            if not public.verify(payload, bytes.fromhex(attestation["signature_hex"][2:])):
                return False
        except Exception:  # noqa: BLE001 - bad address or hex means "not attested"
            return False
    return True


# --- HTTP server -----------------------------------------------------------

ERROR_STATUS = {
    "invalid_question": HTTPStatus.BAD_REQUEST,
    "clock_skew": HTTPStatus.BAD_REQUEST,
    "question_closed": HTTPStatus.CONFLICT,
    "already_committed": HTTPStatus.CONFLICT,
    "not_revealed": HTTPStatus.CONFLICT,
    "not_found": HTTPStatus.NOT_FOUND,
    "rate_limited": HTTPStatus.TOO_MANY_REQUESTS,
    "internal": HTTPStatus.INTERNAL_SERVER_ERROR,
}


def _ok(data: Any) -> dict[str, Any]:
    return {"ok": True, "data": data, "updated_at": utc_now(), "next_cursor": None}


def _error(code: str, message: str, **details: Any) -> dict[str, Any]:
    return {"ok": False, "error": {"code": code, "message": message, "details": details}}


class ValidatorHTTPServer:
    """Minimal HTTP surface for miners: POST /commit, POST /reveal, GET /records."""

    def __init__(
        self,
        service: ValidatorService,
        host: str = "127.0.0.1",
        port: int = 8091,
        clock: Callable[[], datetime] | None = None,
    ) -> None:
        self.service = service
        self.clock = clock or (lambda: datetime.now(UTC))
        handler = _make_handler(service, self.clock)
        self.httpd = ThreadingHTTPServer((host, port), handler)
        self.host = self.httpd.server_address[0]
        self.port = int(self.httpd.server_address[1])

    def serve_forever(self) -> None:
        self.httpd.serve_forever()

    def shutdown(self) -> None:
        self.httpd.shutdown()

    @property
    def url(self) -> str:
        return f"http://{self.host}:{self.port}"


def _make_handler(
    service: ValidatorService, clock: Callable[[], datetime]
) -> Callable[..., BaseHTTPRequestHandler]:
    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, format: str, *args: Any) -> None:  # keep test output clean
            return

        def do_GET(self) -> None:
            parsed = urlparse(self.path)
            if parsed.path == "/health":
                self._respond(
                    HTTPStatus.OK, _ok({"status": "ok", "question_id": service.question["id"]})
                )
                return
            if parsed.path == "/records":
                query = parse_qs(parsed.query)
                question_id = (query.get("question_id") or [service.question["id"]])[0]
                records = service.store.records(question_id)
                self._respond(HTTPStatus.OK, _ok(records))
                return
            self._respond(HTTPStatus.NOT_FOUND, _error("not_found", "unknown path", path=parsed.path))

        def do_POST(self) -> None:
            parsed = urlparse(self.path)
            try:
                payload = self._read_json()
                if parsed.path == "/commit":
                    record = service.submit_commit(payload, now=clock())
                elif parsed.path == "/reveal":
                    record = service.submit_reveal(payload, now=clock())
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
            except Exception as error:  # noqa: BLE001 - pragma: no cover - defensive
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


def build_commit_for_question(
    *,
    question: dict[str, Any],
    keypair: Any,
    probability_bp: int,
    reason: str,
    nonce: str,
    created_at: datetime | None = None,
    version: int = 1,
    replaces_id: str | None = None,
) -> dict[str, Any]:
    """Convenience wrapper used by miners and replay scripts."""
    return build_commit(
        question=question,
        miner_hotkey=keypair.ss58_address,
        probability_bp=probability_bp,
        reason=reason,
        nonce=nonce,
        created_at=created_at or datetime.now().astimezone(),
        version=version,
        replaces_id=replaces_id,
        keypair=keypair,
    )


__all__ = [
    "DEFAULT_DISPUTE_WINDOW",
    "ScoringIdentity",
    "ValidatorHTTPServer",
    "ValidatorService",
    "build_commit_for_question",
    "verify_attestation",
]
