"""Question model, lifecycle and rule validation.

The JSON shape is fixed by docs/interfaces.md section 1. A question is
immutable from ``open`` onward: every field except ``status`` is compared
against the stored version before any state change.
"""

from __future__ import annotations

import json
import re
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Any

from .canonical import parse_utc

CHAIN_FIELDS: dict[str, type] = {
    "registered_miners": int,
    "validators": int,
    "emission_total": float,
    "top1_of_earning": float,
}

OPS: dict[str, Callable[[Decimal, Decimal], bool]] = {
    ">=": lambda a, b: a >= b,
    "<=": lambda a, b: a <= b,
    ">": lambda a, b: a > b,
    "<": lambda a, b: a < b,
    "==": lambda a, b: a == b,
}

STATUSES = ("draft", "open", "locked", "resolving", "resolved", "void", "archived")
TRANSITIONS: dict[str, tuple[str, ...]] = {
    "draft": ("open",),
    "open": ("locked", "void"),
    "locked": ("resolving", "void"),
    "resolving": ("resolved", "void"),
    "resolved": ("archived",),
    "void": ("archived",),
    "archived": (),
}

_ID_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*-\d{8}$")
_PAIR_RE = re.compile(r"^[A-Z0-9]{2,15}_[A-Z0-9]{2,15}$")
_HEX64_RE = re.compile(r"^[0-9a-f]{16,128}$")


class QuestionError(ValueError):
    pass


class FrozenQuestionError(QuestionError):
    pass


class InvalidTransition(QuestionError):
    pass


def to_decimal(value: Any) -> Decimal:
    if isinstance(value, bool) or value is None:
        raise QuestionError(f"not a number: {value!r}")
    return Decimal(str(value))


def compare(op: str, observed: Any, threshold: Any) -> bool:
    if op not in OPS:
        raise QuestionError(f"unsupported op: {op!r}")
    return OPS[op](to_decimal(observed), to_decimal(threshold))


@dataclass(frozen=True)
class ChainFieldRule:
    netuid: int
    field: str
    op: str
    threshold: Decimal | int

    kind = "chain_field"

    def to_dict(self) -> dict[str, Any]:
        threshold: Any = self.threshold
        if isinstance(threshold, Decimal):
            threshold = int(threshold) if threshold == threshold.to_integral_value() else float(threshold)
        elif isinstance(threshold, float) and CHAIN_FIELDS[self.field] is int and threshold.is_integer():
            threshold = int(threshold)
        return {
            "kind": self.kind,
            "netuid": self.netuid,
            "field": self.field,
            "op": self.op,
            "threshold": threshold,
        }


@dataclass(frozen=True)
class PriceCloseRule:
    exchange: str
    pair: str
    date: str
    op: str
    threshold: Decimal | int

    kind = "price_close"

    def to_dict(self) -> dict[str, Any]:
        return {
            "kind": self.kind,
            "exchange": self.exchange,
            "pair": self.pair,
            "date": self.date,
            "op": self.op,
            "threshold": float(self.threshold),
        }


ResolutionRule = ChainFieldRule | PriceCloseRule


def parse_rule(raw: Any) -> ResolutionRule:
    if not isinstance(raw, dict):
        raise QuestionError("resolution_rule must be an object")
    kind = raw.get("kind")
    if kind == "chain_field":
        if set(raw) != {"kind", "netuid", "field", "op", "threshold"}:
            raise QuestionError(f"chain_field rule keys: {sorted(raw)}")
        netuid = raw["netuid"]
        if isinstance(netuid, bool) or not isinstance(netuid, int) or not 0 <= netuid <= 65535:
            raise QuestionError(f"netuid must be a u16 int, got {netuid!r}")
        field_name = raw["field"]
        if field_name not in CHAIN_FIELDS:
            raise QuestionError(f"unknown chain field {field_name!r}; known: {sorted(CHAIN_FIELDS)}")
        op = raw["op"]
        if op not in OPS:
            raise QuestionError(f"unsupported op {op!r}")
        threshold = raw["threshold"]
        if isinstance(threshold, bool) or not isinstance(threshold, (int, float)):
            raise QuestionError(f"threshold must be a number, got {threshold!r}")
        if CHAIN_FIELDS[field_name] is int and not float(threshold).is_integer():
            raise QuestionError(f"{field_name} threshold must be an integer")
        if field_name in ("registered_miners", "validators") and threshold < 0:
            raise QuestionError(f"{field_name} threshold must be non-negative")
        if field_name == "emission_total" and threshold <= 0:
            raise QuestionError("emission_total threshold must be positive")
        if field_name == "top1_of_earning" and not 0 <= threshold <= 1:
            raise QuestionError("top1_of_earning threshold must be in [0, 1]")
        return ChainFieldRule(netuid=netuid, field=field_name, op=op, threshold=threshold)
    if kind == "price_close":
        if set(raw) != {"kind", "exchange", "pair", "date", "op", "threshold"}:
            raise QuestionError(f"price_close rule keys: {sorted(raw)}")
        if raw["exchange"] != "gateio":
            raise QuestionError(f"only gateio is supported, got {raw['exchange']!r}")
        if not isinstance(raw["pair"], str) or not _PAIR_RE.match(raw["pair"]):
            raise QuestionError(f"pair must look like TAO_USDT, got {raw['pair']!r}")
        rule_date = raw["date"]
        if not isinstance(rule_date, str) or not re.match(r"^\d{4}-\d{2}-\d{2}$", rule_date):
            raise QuestionError(f"date must be YYYY-MM-DD, got {rule_date!r}")
        if raw["op"] not in OPS:
            raise QuestionError(f"unsupported op {raw['op']!r}")
        threshold = raw["threshold"]
        if isinstance(threshold, bool) or not isinstance(threshold, (int, float)):
            raise QuestionError(f"threshold must be a number, got {threshold!r}")
        if threshold <= 0:
            raise QuestionError("price threshold must be positive")
        return PriceCloseRule(
            exchange="gateio",
            pair=raw["pair"],
            date=rule_date,
            op=raw["op"],
            threshold=threshold,
        )
    raise QuestionError(f"unknown rule kind {kind!r}")


def parse_rule_date(rule: PriceCloseRule) -> str:
    from .gate import parse_date

    return parse_date(rule.date).isoformat()


@dataclass
class Question:
    id: str
    title: str
    category: str
    opens_at: str
    closes_at: str
    resolves_at: str
    resolution_source: str
    resolution_rule: ResolutionRule
    edge_cases: str
    void_rule: str
    status: str = "draft"

    # -- serialization ------------------------------------------------------
    @classmethod
    def from_dict(cls, raw: dict[str, Any]) -> Question:
        required = {
            "id",
            "title",
            "category",
            "opens_at",
            "closes_at",
            "resolves_at",
            "resolution_source",
            "resolution_rule",
            "edge_cases",
            "void_rule",
            "status",
        }
        missing = required - set(raw)
        if missing:
            raise QuestionError(f"question missing keys: {sorted(missing)}")
        extra = set(raw) - required
        if extra:
            raise QuestionError(f"question has unknown keys: {sorted(extra)}")
        question = cls(
            id=raw["id"],
            title=raw["title"],
            category=raw["category"],
            opens_at=raw["opens_at"],
            closes_at=raw["closes_at"],
            resolves_at=raw["resolves_at"],
            resolution_source=raw["resolution_source"],
            resolution_rule=parse_rule(raw["resolution_rule"]),
            edge_cases=raw["edge_cases"],
            void_rule=raw["void_rule"],
            status=raw["status"],
        )
        question.validate()
        return question

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "title": self.title,
            "category": self.category,
            "opens_at": self.opens_at,
            "closes_at": self.closes_at,
            "resolves_at": self.resolves_at,
            "resolution_source": self.resolution_source,
            "resolution_rule": self.resolution_rule.to_dict(),
            "edge_cases": self.edge_cases,
            "void_rule": self.void_rule,
            "status": self.status,
        }

    # -- validation ---------------------------------------------------------
    def validate(self) -> None:
        if not isinstance(self.id, str) or not _ID_RE.match(self.id):
            raise QuestionError(f"id must be {{topic}}-{{slug}}-{{YYYYMMDD}}, got {self.id!r}")
        if not isinstance(self.title, str) or not self.title.strip():
            raise QuestionError("title must be a non-empty string")
        if self.category not in {"subnet-growth", "concentration", "validators", "emission", "price"}:
            raise QuestionError(f"unknown category {self.category!r}")
        opens = parse_utc(self.opens_at)
        closes = parse_utc(self.closes_at)
        resolves = parse_utc(self.resolves_at)
        if not opens < closes <= resolves:
            raise QuestionError("require opens_at < closes_at <= resolves_at")
        if not isinstance(self.resolution_source, str) or not self.resolution_source.strip():
            raise QuestionError("resolution_source must be a non-empty string")
        if not isinstance(self.edge_cases, str) or not self.edge_cases.strip():
            raise QuestionError("edge_cases must be a non-empty string")
        if self.void_rule != "exclude":
            raise QuestionError("void_rule must be 'exclude'")
        if self.status not in STATUSES:
            raise QuestionError(f"unknown status {self.status!r}")
        if isinstance(self.resolution_rule, PriceCloseRule):
            if self.category != "price":
                raise QuestionError("price_close rule requires category 'price'")
            candle_open = parse_rule_date(self.resolution_rule)
            resolve_date = parse_utc(self.resolves_at).date()
            if (resolve_date - date.fromisoformat(candle_open)).days != 1:
                raise QuestionError(
                    "price_close date is the candle's open date; resolves_at must be the next UTC day"
                )
        if isinstance(self.resolution_rule, ChainFieldRule) and self.category == "price":
            raise QuestionError("chain_field rule cannot use category 'price'")

    # -- lifecycle ----------------------------------------------------------
    def transition(self, new_status: str, now: str | None = None) -> None:
        if new_status not in STATUSES:
            raise InvalidTransition(f"unknown status {new_status!r}")
        if new_status not in TRANSITIONS[self.status]:
            raise InvalidTransition(f"{self.id}: {self.status} -> {new_status} is not allowed")
        if now is not None:
            parse_utc(now)
        self.status = new_status

    def is_open_at(self, now: str) -> bool:
        return self.status == "open" and parse_utc(self.opens_at) <= parse_utc(now) < parse_utc(self.closes_at)

    def frozen_payload(self) -> dict[str, Any]:
        payload = self.to_dict()
        payload.pop("status")
        return payload

    def assert_unchanged(self, previous: Question) -> None:
        if self.frozen_payload() != previous.frozen_payload():
            raise FrozenQuestionError(f"{self.id}: fields other than status cannot change after creation")

    # -- file IO ------------------------------------------------------------
    @classmethod
    def load(cls, path: str | Path) -> Question:
        raw = json.loads(Path(path).read_text(encoding="utf-8"))
        return cls.from_dict(raw)

    def dump(self, path: str | Path) -> None:
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(self.to_dict(), indent=2, sort_keys=False, ensure_ascii=False) + "\n", encoding="utf-8")


def persist(store: Any, question: Question) -> str:
    """Save a question, refusing any change other than ``status``."""
    from .store import read_json, unseal

    path = store.question_path(question.id)
    if path.exists():
        # Older stores seal the question file; new ones write the plain document.
        raw = read_json(path)
        previous = Question.from_dict(unseal(raw) if "sha256" in raw else raw)
        question.assert_unchanged(previous)
        return store.save_question(question.to_dict(), overwrite=True)
    return store.save_question(question.to_dict())


def create(store: Any, raw: dict[str, Any], *, now: str) -> Question:
    """Validate and persist a new question; opens it if it is already live."""
    question = Question.from_dict(raw)
    if question.status not in ("draft", "open"):
        raise QuestionError(f"new questions start as draft or open, got {question.status!r}")
    if question.status == "draft" and parse_utc(now) >= parse_utc(question.opens_at):
        question.status = "open"
    if question.status == "open" and parse_utc(now) >= parse_utc(question.closes_at):
        raise QuestionError(f"{question.id} already closed at {question.closes_at}")
    persist(store, question)
    return question
