"""v2 question schema, validation and settlement selectors.

The v2 contract (docs/interfaces.md) replaces plain field names with exact
Subtensor storage items and fixed-point units. This module is the machine
side of ``docs/questions-v2.md``:

* validate a v2 question file (shape, units, ordering, observability);
* settle it from one pinned block state or one closed exchange candle;
* refuse to settle anything ambiguous -- missing data is VOID, never a guess.

Units are integers, round half up, no floats (v2 invariant 3):

* ``uids``      -- count of registered UIDs / validator permits
* ``rao``       -- TAO in 1e-9
* ``bp``        -- basis points, 0..10000
* ``price_e8``  -- price in 1e-8
"""

from __future__ import annotations

import json
import re
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

from .canonical import parse_utc

SCHEMA = 2
PALLET = "SubtensorModule"
UNITS = ("uids", "rao", "bp", "price_e8")
OPS: dict[str, Any] = {
    ">=": lambda observed, threshold: observed >= threshold,
    "<=": lambda observed, threshold: observed <= threshold,
    ">": lambda observed, threshold: observed > threshold,
    "<": lambda observed, threshold: observed < threshold,
}
ITEMS = ("SubnetworkN", "ValidatorPermit", "Emission", "Incentive")
CATEGORIES = ("subnet-growth", "concentration", "validators", "emission", "price")
STATUSES = ("draft", "open", "locked", "resolving", "resolved", "void", "archived")
CHAIN_IDS = ("mainnet", "testnet", "test")

FORMULAS: dict[str, dict[str, str]] = {
    "emission_sum_rao": {"item": "Emission", "unit": "rao", "field": "emission_sum_rao"},
    "emission_top1_share_bp": {
        "item": "Emission",
        "unit": "bp",
        "field": "emission_top1_share_bp",
        "nonzero_sum": "emission_sum_rao",
        "published_field": "top1_of_earning",
    },
    "incentive_top1_share_bp": {
        "item": "Incentive",
        "unit": "bp",
        "field": "incentive_top1_share_bp",
        "nonzero_sum": "incentive_sum",
    },
    "validator_permit_true_count": {
        "item": "ValidatorPermit",
        "unit": "uids",
        "field": "validators",
    },
}

VOID_KINDS = {
    "netuid_missing": {"required": ("netuid", "at")},
    "storage_item_missing": {"required": ("item", "netuid", "at")},
    "undefined_share": {"required": ("item", "netuid", "at")},
    "exchange_candle_missing": {"required": ("exchange", "pair", "candle_open")},
    "exchange_candle_not_closed": {"required": ("exchange", "pair", "candle_open")},
}

_ID_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*-\d{8}$")
_PAIR_RE = re.compile(r"^[A-Z0-9]{2,15}_[A-Z0-9]{2,15}$")

_QUESTION_KEYS = {
    "id",
    "schema",
    "title",
    "category",
    "opens_at",
    "closes_at",
    "reveal_ends_at",
    "resolves_at",
    "resolution_source",
    "resolution_anchor",
    "resolution_rule",
    "void_conditions",
    "status",
}

_CHAIN_SOURCE_KEYS = {"kind", "chain_id", "pallet", "item", "netuid"}
_EXCHANGE_SOURCE_KEYS = {"kind", "exchange", "pair", "interval", "candle_open", "field", "must_be_closed"}
_BLOCK_TIME_ANCHOR_KEYS = {"kind", "chain_id", "at", "selection"}
_CANDLE_ANCHOR_KEYS = {"kind", "candle_open", "must_be_closed"}
_THRESHOLD_RULE_KEYS = {"kind", "unit", "op", "threshold"}
_FORMULA_RULE_KEYS = {"kind", "name", "unit", "op", "threshold", "args"}

CANDLE_INTERVAL = timedelta(days=1)


class QuestionSchemaError(ValueError):
    def __init__(self, errors: list[str]):
        self.errors = errors
        super().__init__("; ".join(errors))


def _is_int(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _check_keys(obj: Any, expected: set[str], where: str, errors: list[str]) -> bool:
    if not isinstance(obj, dict):
        errors.append(f"{where}: must be an object")
        return False
    missing = expected - set(obj)
    extra = set(obj) - expected
    if missing:
        errors.append(f"{where}: missing {sorted(missing)}")
    if extra:
        errors.append(f"{where}: unknown keys {sorted(extra)}")
    return not missing and not extra


def _check_utc(value: Any, where: str, errors: list[str]) -> datetime | None:
    if not isinstance(value, str):
        errors.append(f"{where}: must be an RFC3339 UTC string")
        return None
    try:
        return parse_utc(value)
    except ValueError as exc:
        errors.append(f"{where}: {exc}")
        return None


def _check_threshold_value(unit: str, value: Any, where: str, errors: list[str]) -> None:
    if not _is_int(value):
        errors.append(f"{where}: threshold must be an integer ({unit}), no floats")
        return
    if value < 0:
        errors.append(f"{where}: threshold must be non-negative")
    if unit == "bp" and value > 10000:
        errors.append(f"{where}: bp threshold must be at most 10000")
    if unit == "price_e8" and value <= 0:
        errors.append(f"{where}: price_e8 threshold must be positive")


def check_question(raw: dict[str, Any]) -> list[str]:
    """Return every schema error; empty means valid."""
    errors: list[str] = []
    if not _check_keys(raw, _QUESTION_KEYS, "question", errors):
        return errors
    if raw["schema"] != SCHEMA:
        errors.append(f"question.schema: must be {SCHEMA}")
    question_id = raw["id"]
    if not isinstance(question_id, str) or not _ID_RE.match(question_id):
        errors.append("question.id: must look like <topic>-<slug>-<YYYYMMDD>")
    if not isinstance(raw["title"], str) or not raw["title"].strip():
        errors.append("question.title: must be non-empty")
    if raw["category"] not in CATEGORIES:
        errors.append(f"question.category: unknown {raw['category']!r}")
    if raw["status"] not in STATUSES:
        errors.append(f"question.status: unknown {raw['status']!r}")

    opens = _check_utc(raw["opens_at"], "question.opens_at", errors)
    closes = _check_utc(raw["closes_at"], "question.closes_at", errors)
    reveal_ends = _check_utc(raw["reveal_ends_at"], "question.reveal_ends_at", errors)
    resolves = _check_utc(raw["resolves_at"], "question.resolves_at", errors)
    if opens and closes and reveal_ends and resolves:
        if not opens < closes < reveal_ends < resolves:
            errors.append("question: require opens_at < closes_at < reveal_ends_at < resolves_at")
        suffix = question_id.rsplit("-", 1)[-1] if isinstance(question_id, str) and "-" in question_id else ""
        if resolves.date().strftime("%Y%m%d") != suffix:
            errors.append("question.id: date suffix must equal the UTC date of resolves_at")

    source = raw["resolution_source"]
    source_kind = source.get("kind") if isinstance(source, dict) else None
    if source_kind == "chain":
        _check_keys(source, _CHAIN_SOURCE_KEYS, "resolution_source", errors)
        if source.get("pallet") != PALLET:
            errors.append(f"resolution_source.pallet: must be {PALLET}")
        if source.get("item") not in ITEMS:
            errors.append(f"resolution_source.item: unknown {source.get('item')!r}")
        if not _is_int(source.get("netuid")) or not 0 <= source["netuid"] <= 0xFFFF:
            errors.append("resolution_source.netuid: must be a u16 integer")
        if source.get("chain_id") not in CHAIN_IDS:
            errors.append(f"resolution_source.chain_id: unknown {source.get('chain_id')!r}")
    elif source_kind == "exchange":
        _check_keys(source, _EXCHANGE_SOURCE_KEYS, "resolution_source", errors)
        if source.get("exchange") != "gateio":
            errors.append("resolution_source.exchange: only gateio is supported")
        if not isinstance(source.get("pair"), str) or not _PAIR_RE.match(source["pair"]):
            errors.append("resolution_source.pair: must look like TAO_USDT")
        if source.get("interval") != "1d":
            errors.append("resolution_source.interval: must be 1d")
        if source.get("field") != "close":
            errors.append("resolution_source.field: must be close")
        if source.get("must_be_closed") is not True:
            errors.append("resolution_source.must_be_closed: must be true")
    else:
        errors.append("resolution_source.kind: must be chain or exchange")

    anchor = raw["resolution_anchor"]
    if source_kind == "chain":
        anchor_kind = anchor.get("kind") if isinstance(anchor, dict) else None
        if anchor_kind == "block_time":
            _check_keys(anchor, _BLOCK_TIME_ANCHOR_KEYS, "resolution_anchor", errors)
            if anchor.get("selection") != "first_block_at_or_after":
                errors.append("resolution_anchor.selection: must be first_block_at_or_after")
            at = _check_utc(anchor.get("at"), "resolution_anchor.at", errors)
            if at and resolves and at != resolves:
                errors.append("resolution_anchor.at: must equal resolves_at for block_time anchors")
            if anchor.get("chain_id") != source.get("chain_id"):
                errors.append("resolution_anchor.chain_id: must match resolution_source.chain_id")
            if reveal_ends and at and at <= reveal_ends:
                errors.append("resolution_anchor.at: settlement must be after reveal_ends_at")
        elif anchor_kind == "block":
            _check_keys(anchor, {"kind", "chain_id", "block_number", "block_hash"}, "resolution_anchor", errors)
            if not _is_int(anchor.get("block_number")) or anchor["block_number"] <= 0:
                errors.append("resolution_anchor.block_number: must be a positive integer")
            if not isinstance(anchor.get("block_hash"), str) or not anchor["block_hash"].startswith("0x"):
                errors.append("resolution_anchor.block_hash: must be 0x-prefixed")
            if anchor.get("chain_id") != source.get("chain_id"):
                errors.append("resolution_anchor.chain_id: must match resolution_source.chain_id")
        else:
            errors.append("resolution_anchor.kind: chain questions need block_time or block")
    elif source_kind == "exchange":
        _check_keys(anchor, _CANDLE_ANCHOR_KEYS, "resolution_anchor", errors)
        if anchor.get("kind") != "candle":
            errors.append("resolution_anchor.kind: exchange questions need a candle anchor")
        if anchor.get("must_be_closed") is not True:
            errors.append("resolution_anchor.must_be_closed: must be true")
        candle_open = _check_utc(anchor.get("candle_open"), "resolution_anchor.candle_open", errors)
        if candle_open:
            if candle_open != _check_utc(source.get("candle_open"), "resolution_source.candle_open", errors):
                errors.append("resolution_anchor.candle_open: must match resolution_source.candle_open")
            if candle_open.hour or candle_open.minute or candle_open.second:
                errors.append("resolution_anchor.candle_open: must be a 00:00:00Z daily open")
            if reveal_ends and candle_open < reveal_ends:
                errors.append(
                    "resolution_anchor.candle_open: candle must open at or after reveal_ends_at, "
                    "otherwise the close is partially observable before reveals end"
                )
            if resolves and resolves < candle_open + CANDLE_INTERVAL:
                errors.append("question.resolves_at: must be at or after the candle closes")

    rule = raw["resolution_rule"]
    rule_kind = rule.get("kind") if isinstance(rule, dict) else None
    if rule_kind == "threshold":
        _check_keys(rule, _THRESHOLD_RULE_KEYS, "resolution_rule", errors)
        unit = rule.get("unit")
        if unit not in UNITS:
            errors.append(f"resolution_rule.unit: unknown {unit!r}")
        if rule.get("op") not in OPS:
            errors.append("resolution_rule.op: must be one of >=, <=, >, < (== is not allowed)")
        if unit in UNITS:
            _check_threshold_value(unit, rule.get("threshold"), "resolution_rule.threshold", errors)
        if source_kind == "chain":
            expected_item = {"uids": "SubnetworkN"}.get(unit)
            if expected_item is None:
                errors.append(
                    f"resolution_rule.unit: chain threshold rules only support uids on SubnetworkN, got {unit!r}; "
                    "use a named formula for derived values"
                )
            elif source.get("item") != expected_item:
                errors.append(f"resolution_source.item: unit {unit} requires {expected_item}")
        if source_kind == "exchange" and unit != "price_e8":
            errors.append("resolution_rule.unit: exchange rules must use price_e8")
    elif rule_kind == "formula":
        _check_keys(rule, _FORMULA_RULE_KEYS, "resolution_rule", errors)
        name = rule.get("name")
        spec = FORMULAS.get(name) if isinstance(name, str) else None
        if spec is None:
            errors.append(f"resolution_rule.name: unknown formula {name!r}")
        else:
            if rule.get("unit") != spec["unit"]:
                errors.append(f"resolution_rule.unit: {name} produces {spec['unit']}")
            if source_kind == "chain" and source.get("item") != spec["item"]:
                errors.append(f"resolution_source.item: {name} requires {spec['item']}")
            if rule.get("args") != {}:
                errors.append(f"resolution_rule.args: {name} takes no args")
            _check_threshold_value(spec["unit"], rule.get("threshold"), "resolution_rule.threshold", errors)
        if rule.get("op") not in OPS:
            errors.append("resolution_rule.op: must be one of >=, <=, >, < (== is not allowed)")
        if source_kind == "exchange":
            errors.append("resolution_rule.kind: exchange questions use a threshold rule")
    else:
        errors.append("resolution_rule.kind: must be threshold or formula")

    conditions = raw["void_conditions"]
    if not isinstance(conditions, list) or not conditions:
        errors.append("void_conditions: must be a non-empty list")
    else:
        seen = set()
        for index, condition in enumerate(conditions):
            where = f"void_conditions[{index}]"
            if not isinstance(condition, dict) or "kind" not in condition:
                errors.append(f"{where}: must be an object with kind")
                continue
            kind = condition["kind"]
            if kind not in VOID_KINDS:
                errors.append(f"{where}: unknown kind {kind!r}")
                continue
            seen.add(kind)
            expected = {"kind", *VOID_KINDS[kind]["required"]}
            if set(condition) != expected:
                errors.append(f"{where}: keys must be {sorted(expected)}")
            if "at" in condition and condition["at"] != "anchor":
                errors.append(f"{where}.at: must be anchor")
            if "netuid" in condition and condition["netuid"] != (source.get("netuid") if source_kind == "chain" else None):
                errors.append(f"{where}.netuid: must match resolution_source.netuid")
            if "item" in condition and condition["item"] != source.get("item"):
                errors.append(f"{where}.item: must match resolution_source.item")
            if "pair" in condition and condition["pair"] != source.get("pair"):
                errors.append(f"{where}.pair: must match resolution_source.pair")
            if "candle_open" in condition and condition["candle_open"] != source.get("candle_open"):
                errors.append(f"{where}.candle_open: must match resolution_source.candle_open")
        if source_kind == "chain" and source.get("item") is not None:
            for required in ("netuid_missing", "storage_item_missing"):
                if required not in seen:
                    errors.append(f"void_conditions: chain questions need {required}")
            spec = FORMULAS.get(rule.get("name")) if rule_kind == "formula" else None
            if spec and spec.get("nonzero_sum") and "undefined_share" not in seen:
                errors.append("void_conditions: share questions need undefined_share")
        if source_kind == "exchange":
            for required in ("exchange_candle_missing", "exchange_candle_not_closed"):
                if required not in seen:
                    errors.append(f"void_conditions: exchange questions need {required}")
    return errors


def validate_question(raw: dict[str, Any]) -> dict[str, Any]:
    errors = check_question(raw)
    if errors:
        raise QuestionSchemaError(errors)
    return raw


def load_question(path: str | Path) -> dict[str, Any]:
    path = Path(path)
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise QuestionSchemaError([f"{path.name}: invalid JSON: {exc}"]) from exc
    try:
        return validate_question(raw)
    except QuestionSchemaError as exc:
        raise QuestionSchemaError([f"{path.name}: {error}" for error in exc.errors]) from exc


def load_question_files(directory: str | Path) -> list[dict[str, Any]]:
    """Load the raw registry questions; sealed operator questions are skipped."""
    directory = Path(directory)
    questions = []
    for path in sorted(directory.glob("*.json")):
        raw = json.loads(path.read_text(encoding="utf-8"))
        if "sha256" in raw:  # a stored/operator question, verified by `verify`
            continue
        questions.append(load_question(path))
    ids = [question["id"] for question in questions]
    if len(ids) != len(set(ids)):
        raise QuestionSchemaError([f"{directory}: duplicate question ids"])
    return questions


def observed_value(question: dict[str, Any], state: dict[str, Any]) -> tuple[int | None, str | None]:
    """Return (value, void_reason) for the question's selector from one state."""
    source = question["resolution_source"]
    rule = question["resolution_rule"]
    if source["kind"] == "chain":
        subnet = state.get("netuids", {}).get(str(source["netuid"]))
        if subnet is None or not subnet.get("exists"):
            return None, "netuid_missing"
        if "netuid_missing" in subnet.get("errors", []):
            return None, "netuid_missing"
        if rule["kind"] == "threshold":
            value = subnet.get("registered_uids")
        else:
            spec = FORMULAS[rule["name"]]
            value = subnet.get(spec["field"])
            if spec.get("nonzero_sum") and not subnet.get(spec["nonzero_sum"]):
                return None, "undefined_share"
        if value is None:
            return None, "storage_item_missing"
        return int(value), None

    entry = state.get("prices", {}).get(source["pair"])
    if entry is None or entry.get("candle_open") != source["candle_open"]:
        return None, "exchange_candle_missing"
    if not entry.get("window_closed"):
        return None, "exchange_candle_not_closed"
    value = entry.get("close_e8")
    if value is None:
        return None, "exchange_candle_missing"
    return int(value), None


def settle(question: dict[str, Any], state: dict[str, Any]) -> dict[str, Any]:
    """Settle a validated question against one pinned-block / one-candle state."""
    validate_question(question)
    value, void_reason = observed_value(question, state)
    rule = question["resolution_rule"]
    if void_reason is not None:
        return {
            "question_id": question["id"],
            "observed_raw": None,
            "observed_value": None,
            "unit": rule.get("unit"),
            "outcome": None,
            "void": True,
            "void_reason": void_reason,
        }
    outcome = 1 if OPS[rule["op"]](value, rule["threshold"]) else 0
    return {
        "question_id": question["id"],
        "observed_raw": str(value),
        "observed_value": value,
        "unit": rule.get("unit"),
        "outcome": outcome,
        "void": False,
        "void_reason": None,
    }


def check_against_baseline(question: dict[str, Any], state: dict[str, Any]) -> list[str]:
    """Cross-check a question against a baseline state (real pinned block data).

    This catches the review blocker "Q2 is above the 256 UID cap" and similar
    impossible thresholds before a question goes live.
    """
    errors: list[str] = []
    source = question["resolution_source"]
    rule = question["resolution_rule"]
    if source["kind"] == "chain":
        subnet = state.get("netuids", {}).get(str(source["netuid"]))
        if subnet is None or not subnet.get("exists"):
            return [f"netuid {source['netuid']} is not in the baseline block"]
        max_uids = subnet.get("max_uids")
        if max_uids is None:
            errors.append(f"netuid {source['netuid']}: baseline has no MaxAllowedUids")
        elif rule.get("unit") == "uids" and rule["threshold"] > max_uids:
            errors.append(
                f"{question['id']}: threshold {rule['threshold']} uids exceeds MaxAllowedUids {max_uids}"
            )
        if rule["kind"] == "formula":
            spec = FORMULAS[rule["name"]]
            if subnet.get(spec["field"]) is None:
                errors.append(
                    f"{question['id']}: baseline has no value for formula {rule['name']} "
                    f"on netuid {source['netuid']}"
                )
        elif subnet.get("registered_uids") is None:
            errors.append(f"{question['id']}: baseline has no SubnetworkN for netuid {source['netuid']}")
    else:
        if not state.get("prices"):
            errors.append(f"{question['id']}: baseline has no price reference at all")
    return errors
