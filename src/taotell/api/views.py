"""View models shared by the static site and the JSON API.

One dataset, one set of numbers: the HTML pages and the API responses are built
from the same dictionaries, so the board cannot disagree with ``/questions``.

Nothing here guesses. Missing submissions produce ``None`` and the renderer
prints ``--`` with a sentence that says why.
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from . import facts as facts_module
from .consensus import consensus_bp, display_consensus
from .dataset import (
    DISPLAY_STATUSES,
    Dataset,
    format_utc,
    parse_utc,
    record_sort_time,
    short_utc,
)

HERO_TITLE = "The open forecast record for Bittensor."
HERO_SUBHEAD = (
    "Miners submit one probability per question. The subnet settles against pinned chain data "
    "or a named exchange candle. The board is read-only."
)

SCOREBOARD_TITLE = "The public scoreboard for TaoTell forecasts."
SCOREBOARD_SUBHEAD = (
    "Calibration, Brier and hit rate, computed from the same signed records anyone can recompute."
)

G1_URL = "https://github.com/yu7dan/taotell/blob/main/docs/evidence/g1.md"
G2_URL = "https://github.com/yu7dan/taotell/blob/main/docs/evidence/g2.md"
ATTACKS_URL = "https://github.com/yu7dan/taotell/blob/main/docs/evidence/attacks.md"

MIN_RANKED_QUESTIONS = 5
HISTOGRAM_BINS = 10

CATEGORY_LABELS = {
    "subnet-growth": "Subnet growth",
    "concentration": "Concentration",
    "validators": "Validators",
    "emission": "Emission",
    "price": "Price",
}

STATUS_LABELS = {
    "scheduled": "Scheduled",
    "open": "Open",
    "locked": "Locked",
    "resolving": "Resolving",
    "resolved": "Resolved",
    "void": "Void",
    "awaiting": "Awaiting",
}

# Human words for the formula names in the registry, so the Rule line states the
# predicate instead of only the formula. The raw name stays in parentheses and
# an unknown name falls back to the formula sentence below.
FORMULA_LABELS = {
    "emission_sum_rao": "emission sum",
    "emission_top1_share_bp": "top-1 emission share",
    "incentive_top1_share_bp": "top-1 incentive share",
    "validator_permit_true_count": "validator permit count",
}

OP_SYMBOLS = {">=": "≥", "<=": "≤", ">": ">", "<": "<"}


def status_label(question: dict[str, Any]) -> str:
    """The lifecycle state as one word; the wave header carries the open time."""
    status = str(question.get("display_status") or "awaiting")
    return STATUS_LABELS.get(status, status)


CATEGORY_SLUGS = {
    "subnet-growth": "growth",
    "concentration": "concentration",
    "validators": "validators",
    "emission": "emission",
    "price": "price",
}


def category_slug(category: str) -> str:
    """Short class name for the category chip; unknown categories stay neutral."""
    return CATEGORY_SLUGS.get(category, "other")

def category_label(category: str) -> str:
    return CATEGORY_LABELS.get(category, category or "uncategorized")


def format_value(unit: str | None, value: Any) -> str:
    """Fixed-point integer to human text; never rounds silently to a wrong scale."""
    if value is None:
        return "--"
    if isinstance(value, bool):
        return str(value)
    if isinstance(value, str):
        return value
    if isinstance(value, float) and unit in (None, "", "price_e8"):
        return f"{value:.2f}" if unit else f"{value}"
    try:
        number = float(value)
    except (TypeError, ValueError):
        return str(value)
    if unit == "rao":
        return f"{number / 1e9:.9f} TAO".replace(".000000000 TAO", " TAO")
    if unit == "bp":
        return f"{number / 100:.2f}%"
    if unit == "price_e8":
        return f"{number / 1e8:.2f}"
    if unit == "uids":
        return f"{int(number)} UIDs"
    return str(value)


def percent(probability: float | None) -> str:
    return "--" if probability is None else f"{round(probability * 100)}%"


# --- rules ------------------------------------------------------------------

# The names readers see for a venue. The record itself keeps the API slug.
EXCHANGE_LABELS = {"gateio": "Gate.io"}


def exchange_label(exchange: Any) -> str:
    name = str(exchange or "exchange")
    return EXCHANGE_LABELS.get(name.lower(), name)


def describe_fields(fields: dict[str, Any]) -> str:
    """A fallback for a shape this module does not know: prose, never JSON."""
    return ", ".join(f"{key} {value}" for key, value in sorted(fields.items()))


def describe_source(question: dict[str, Any]) -> str:
    source = question["resolution_source"]
    kind = source.get("kind")
    if kind == "chain":
        return (
            f"Subtensor storage item {source.get('pallet')}.{source.get('item')} "
            f"for netuid {source.get('netuid')} on chain {source.get('chain_id')}."
        )
    if kind == "exchange":
        field = source.get("field", "close")
        return (
            f"{exchange_label(source.get('exchange'))} {source.get('pair')} daily candle, "
            f"using its {field} field, candle opening {source.get('candle_open')}."
        )
    return f"Source fields: {describe_fields(source)}." if source else "not stated"


def describe_anchor(question: dict[str, Any]) -> str:
    anchor = question["resolution_anchor"]
    kind = anchor.get("kind")
    if kind == "block_time":
        return (
            f"First block at or after {anchor.get('at')} on chain {anchor.get('chain_id')}; "
            "the resolution record pins the block number and block hash."
        )
    if kind in ("candle", "candle_close"):
        source = question.get("resolution_source") or {}
        exchange = (
            exchange_label(source.get("exchange"))
            if isinstance(source, dict) and source.get("exchange")
            else ""
        )
        interval = source.get("interval") if isinstance(source, dict) else None
        cadence = "daily" if interval in (None, "1d") else str(interval)
        what = " ".join(part for part in (exchange, cadence) if part)
        closed = anchor.get("must_be_closed", True)
        tail = "it must be closed." if closed else "it need not be closed."
        return f"The {what} candle that opens {anchor.get('candle_open')}; {tail}"
    return f"Anchor fields: {describe_fields(anchor)}." if anchor else "not stated"


def describe_rule(question: dict[str, Any]) -> str:
    rule = question["resolution_rule"]
    kind = rule.get("kind")
    if kind == "threshold":
        unit = rule.get("unit")
        threshold = format_value(unit, rule.get("threshold"))
        op = rule.get("op")
        equality = "counts as YES" if op in (">=", "<=") else "counts as NO"
        return f"{op} {threshold} — a value exactly equal to the threshold {equality}."
    if kind == "formula":
        name = rule.get("name")
        arguments = rule.get("args") or {}
        label = FORMULA_LABELS.get(str(name))
        if label is not None:
            op = str(rule.get("op"))
            threshold = format_value(rule.get("unit"), rule.get("threshold"))
            symbol = OP_SYMBOLS.get(op, op)
            equality = "counts as YES" if op in (">=", "<=") else "counts as NO"
            subject = f"{label} ({name})"
            if arguments:
                rendered = ", ".join(
                    f"{key} {value}" for key, value in sorted(arguments.items())
                )
                subject = f"{subject} with {rendered}"
            return (
                f"{subject} {symbol} {threshold} — a value exactly equal to the "
                f"threshold {equality}."
            )
        if arguments:
            rendered = ", ".join(
                f"{key} {value}" for key, value in sorted(arguments.items())
            )
            return (
                f"Formula {name} with {rendered}; defined in the mechanism docs "
                "with a worked example."
            )
        return f"Formula {name}, defined in the mechanism docs with a worked example."
    return f"Rule fields: {describe_fields(rule)}." if rule else "not stated"


def describe_window(question: dict[str, Any]) -> str:
    return (
        f"Opens {question.get('opens_at')} · closes {question.get('closes_at')} · "
        f"reveal until {question.get('reveal_ends_at')} · resolves {question.get('resolves_at')} (UTC)."
    )


def describe_void(condition: dict[str, Any]) -> str:
    kind = condition.get("kind")
    if kind == "netuid_missing":
        return f"VOID if netuid {condition.get('netuid')} is missing from the pinned snapshot."
    if kind == "storage_item_missing":
        return (
            f"VOID if storage item {condition.get('item')} is missing for "
            f"netuid {condition.get('netuid')}."
        )
    if kind == "undefined_share":
        return (
            f"VOID if the share derived from {condition.get('item')} for netuid "
            f"{condition.get('netuid')} is undefined (zero denominator)."
        )
    if kind == "exchange_candle_missing":
        return (
            f"VOID if the {condition.get('exchange')} {condition.get('pair')} candle at "
            f"{condition.get('candle_open')} is still missing after the 2-hour retry."
        )
    if kind == "exchange_candle_not_closed":
        return (
            f"VOID if the {condition.get('exchange')} {condition.get('pair')} candle at "
            f"{condition.get('candle_open')} is not closed at the anchor."
        )
    return f"VOID if {describe_fields(condition)}."


def rules(question: dict[str, Any]) -> list[dict[str, str]]:
    """The four frozen lines: source, anchor, rule, window."""
    return [
        {"label": "Source", "value": describe_source(question)},
        {"label": "Anchor", "value": describe_anchor(question)},
        {"label": "Rule", "value": describe_rule(question)},
        {"label": "Window", "value": describe_window(question)},
    ]


def void_conditions(question: dict[str, Any]) -> list[str]:
    conditions = question.get("void_conditions") or []
    if not conditions:
        return ["VOID if the source data is missing at the anchor (no score, no weight)."]
    return [describe_void(condition) for condition in conditions]


# --- question parts ---------------------------------------------------------


def histogram(submissions: list[dict[str, Any]]) -> list[dict[str, Any]]:
    bins = [0] * HISTOGRAM_BINS
    for submission in submissions:
        probability = submission.get("probability")
        if probability is None:
            continue
        index = min(int(float(probability) * HISTOGRAM_BINS), HISTOGRAM_BINS - 1)
        bins[index] += 1
    return [
        {
            "index": index,
            "from": index / HISTOGRAM_BINS,
            "to": (index + 1) / HISTOGRAM_BINS,
            "label": f"{index * 10}-{(index + 1) * 10}",
            "count": count,
        }
        for index, count in enumerate(bins)
    ]


def timeline(question: dict[str, Any], resolution: dict[str, Any] | None, has_scores: bool) -> list[dict[str, str]]:
    status = str(question.get("display_status") or "awaiting")
    reached_open = status in ("open", "locked", "resolving", "resolved", "void")
    reached_close = status in ("locked", "resolving", "resolved", "void")
    reached_resolve = status in ("resolving", "resolved", "void")
    finalized = resolution is not None and resolution.get("status") in ("finalized", "settled")
    if has_scores:
        scored_step = {
            "label": "Scored",
            "at": (resolution or {}).get("finalized_at"),
            "state": "done",
        }
    elif finalized:
        # Finalized with zero scored forecasts (nobody revealed / VOID): the
        # settlement is done, but the page must not claim a pending score step.
        scored_step = {
            "label": "Settled (no scored forecasts)",
            "at": (resolution or {}).get("finalized_at"),
            "state": "done",
        }
    else:
        scored_step = {
            "label": "Scored",
            "at": (resolution or {}).get("finalized_at"),
            "state": "pending",
        }
    steps = [
        {"label": "Open", "at": question.get("opens_at"), "state": "done" if reached_open else "pending"},
        {"label": "Close", "at": question.get("closes_at"), "state": "done" if reached_close else "pending"},
        {
            "label": "Reveal ends",
            "at": question.get("reveal_ends_at"),
            "state": "done" if reached_resolve else "pending",
        },
        {
            "label": "Resolve",
            "at": question.get("resolves_at"),
            "state": "done" if resolution is not None else ("active" if reached_resolve else "pending"),
        },
        scored_step,
    ]
    return steps


def settlement(question_id: str, resolution: dict[str, Any] | None, scores: list[dict[str, Any]]) -> dict[str, Any] | None:
    if resolution is None:
        return None
    final = resolution.get("status") in ("finalized", "settled")
    if resolution["void"]:
        label = "VOID"
    elif not final:
        label = "proposed"
    elif resolution["outcome"] == 1:
        label = "YES"
    elif resolution["outcome"] == 0:
        label = "NO"
    else:
        label = "not final"
    anchor = resolution.get("anchor") or {}
    snapshot = resolution.get("source_snapshot") or {}
    return {
        "outcome": resolution["outcome"],
        "outcome_label": label,
        "void": resolution["void"],
        "void_reason": resolution.get("void_reason"),
        "observed": resolution.get("observed") or {},
        "anchor": anchor,
        "snapshot": snapshot,
        "status": resolution.get("status"),
        "proposed_at": resolution.get("proposed_at"),
        "finalized_at": resolution.get("finalized_at"),
        "attestations": len(resolution.get("attestations") or []),
        "n_scores": len(scores),
    }


# --- views ------------------------------------------------------------------


def question_records(dataset: Dataset, question_id: str) -> list[dict[str, Any]]:
    """Every record for one question: commit, reveal, resolution and score (§9).

    Resolutions and scores are loaded from their own directories (§10) and may
    also appear under ``records/``; each record id is returned once. The list is
    ordered by the timestamp its type actually carries, so a commit sorts by
    ``created_at``, a resolution by ``proposed_at`` and a score by
    ``computed_at`` — the merged stream then reads in the order things happened.
    """
    merged: list[dict[str, Any]] = list(dataset.records.get(question_id, []))
    seen = {record.get("id") for record in merged if record.get("id")}
    resolution = dataset.resolutions.get(question_id)
    if resolution is not None:
        raw = resolution.get("raw") or {}
        if raw.get("id") not in seen:
            merged.append(raw)
            seen.add(raw.get("id"))
    for score in dataset.scores.get(question_id, []):
        raw = score.get("raw") or {}
        if raw.get("id") not in seen:
            merged.append(raw)
            seen.add(raw.get("id"))
    return sorted(
        merged,
        key=lambda record: (
            record_sort_time(record),
            str(record.get("type") or ""),
            str(record.get("id") or ""),
        ),
    )


def weights_state(network: dict[str, Any]) -> dict[str, str]:
    """What the chain shows for the first weight set, in the evidence file's words.

    ``docs/evidence/g1.md`` records ``weights_storage: {}`` until the drand
    reveal round; a commit is not a revealed row, so the page must not claim one.
    """
    state = str(network.get("weights_state") or "pending_reveal")
    extrinsic = network.get("weights_extrinsic")
    detail_parts: list[str] = []
    if state == "revealed":
        block = network.get("weights_reveal_block")
        row = network.get("weights_revealed_row")
        label = " · ".join(
            part
            for part in (
                "First weights set",
                f"block {block}" if block else "",
                row or "",
            )
            if part
        )
        if extrinsic:
            detail_parts.append(f"commit extrinsic {extrinsic}")
        if network.get("weights_revealed_at"):
            detail_parts.append(f"revealed {network['weights_revealed_at']}")
    else:
        label = "Weight commit submitted; reveal pending"
        if extrinsic:
            detail_parts.append(f"commit extrinsic {extrinsic}")
        if network.get("weights_reveal_round"):
            detail_parts.append(f"reveal round {network['weights_reveal_round']}")
        if network.get("weights_reveals_at"):
            detail_parts.append(f"expected reveal {network['weights_reveals_at']}")
    return {
        "state": state,
        "label": label,
        "detail": " · ".join(detail_parts),
        "source": str(network.get("weights_source") or ""),
    }


def _eligible_revealed(dataset: Dataset, question_id: str) -> list[dict[str, Any]]:
    """Revealed rows annotated with the mechanism's next-round eligibility.

    Consensus, histogram and board participant counts must exclude a hotkey
    cooled out after a missed reveal in the previous round, matching the
    scoring/weight path and docs/mechanism.md §3.
    """
    revealed = dataset.revealed(question_id)
    if not revealed:
        return []
    question = dataset.questions.get(question_id)
    if question is None:
        return [row for row in revealed if row.get("valid", True) is not False]
    from taotell.mechanism.eligibility import annotate
    from taotell.mechanism.store import Store as MechanismStore

    annotated = annotate(MechanismStore.open(dataset.root), question["raw"], revealed)
    return [
        row
        for row in annotated
        if row.get("eligible") is True and row.get("valid", True) is not False
    ]


def _question_payload(question: dict[str, Any]) -> dict[str, Any]:
    """Contract fields only, no display helpers."""
    raw = dict(question["raw"])
    raw.pop("sha256", None)
    raw["series"] = question_series(question)
    return raw


def question_view(dataset: Dataset, question_id: str) -> dict[str, Any] | None:
    question = dataset.questions.get(question_id)
    if question is None:
        return None
    forecasts = dataset.forecasts(question_id)
    revealed_all = dataset.revealed(question_id)
    revealed = _eligible_revealed(dataset, question_id)
    resolution = dataset.resolutions.get(question_id)
    scores = dataset.scores.get(question_id, [])
    aggregate = display_consensus(consensus_bp(question_id, revealed))
    return {
        "question": _question_payload(question),
        "status": question["display_status"],
        "status_label": status_label(question),
        "series": question_series(question),
        "raw_status": question["raw_status"],
        "category_label": category_label(question.get("category", "")),
        "category_slug": category_slug(question.get("category", "")),
        "closes_at_short": short_utc(question.get("closes_at")),
        "reveal_ends_at_short": short_utc(question.get("reveal_ends_at")),
        "resolves_at_short": short_utc(question.get("resolves_at")),
        "settlement_date": (short_utc(question.get("resolves_at")) or "")[:10],
        "consensus": aggregate,
        "forecasts_total": len(forecasts),
        "revealed_total": len(revealed_all),
        "eligible_revealed_total": len(revealed),
        "unrevealed_total": len(forecasts) - len(revealed_all),
        "histogram": histogram(revealed),
        "rules": rules(question),
        "void_conditions": void_conditions(question),
        "timeline": timeline(question, resolution, bool(scores)),
        "settlement": settlement(question_id, resolution, scores),
        "scores": scores,
        "miner_entry": {
            "note": (
                "The board is read-only. Commit and Reveal are signed JSON records: the taotell CLI "
                "writes them today, and the browser console signs the same records with the hotkey in "
                "the Polkadot.js extension and exports a receipt. No custody, no server-side signing."
            ),
            "commit": (
                f"uv run taotell miner commit --question {question_id} "
                '--wallet-name <wallet-name> --hotkey <hotkey> --probability-bp 7200 '
                '--reason "<one sentence>"'
            ),
            "reveal": (
                f"uv run taotell miner reveal --question {question_id} "
                "--wallet-name <wallet-name> --hotkey <hotkey> --submission-id <printed-id> "
                '--probability-bp 7200 --reason "<one sentence>" --nonce <printed-nonce>'
            ),
            "status": "uv run taotell miner status --hotkey <hotkey>",
        },
    }


def waves(dataset: Dataset) -> list[dict[str, Any]]:
    """First-screen lines: one entry per group, with an explicit series kind.

    Derived from the loaded question files, never hardcoded. A question's
    ``series`` says which public series it belongs to; a file without the field
    is a tournament question, so every file written before the field existed
    groups exactly as it did before.

    * tournament: one group per distinct ``opens_at``, labelled ``Wave N`` with
      N counting tournament groups only (a daily round never takes a wave
      number);
    * daily: one group per UTC opening date, labelled ``Daily · 9 Dec 2026``.

    Groups stay chronological by opening instant. Within a group the settle
    date is the earliest resolve date; questions that settle later are named
    with their own date, not rounded away.
    """
    if not dataset.questions:
        return []

    grouped: dict[tuple[str, str], list[dict[str, Any]]] = {}
    for question in dataset.questions.values():
        grouped.setdefault(_series_key(question), []).append(question)

    def group_opening(item: tuple[tuple[str, str], list[dict[str, Any]]]) -> datetime:
        instants = [
            parse_utc(question.get("opens_at")) for question in item[1]
        ]
        known = [instant for instant in instants if instant is not None]
        return min(known) if known else datetime.max.replace(tzinfo=UTC)

    ordered = sorted(grouped.items(), key=lambda item: (group_opening(item), item[0]))

    result: list[dict[str, Any]] = []
    wave_number = 0
    for (kind, _key), questions in ordered:
        openings = [
            parse_utc(question.get("opens_at")) for question in questions
        ]
        known = [opening for opening in openings if opening is not None]
        opening = min(known) if known else None
        settle_dates = sorted(
            format_utc(parse_utc(question.get("resolves_at")))[:10]
            for question in questions
            if parse_utc(question.get("resolves_at")) is not None
        )
        counts: dict[str, int] = {}
        for date in settle_dates:
            counts[date] = counts.get(date, 0) + 1
        dates = sorted(counts)
        if kind == "daily":
            label = (
                f"Daily · {opening.day} {opening.strftime('%b %Y')}"
                if opening is not None
                else "Daily"
            )
        else:
            wave_number += 1
            label = f"Wave {wave_number}"
        result.append(
            {
                "kind": kind,
                "label": label,
                "opens_at": short_utc(format_utc(opening)) if opening else None,
                "questions": len(questions),
                "settles": dates[0] if dates else None,
                "later": [{"date": date, "questions": counts[date]} for date in dates[1:]],
            }
        )
    return result


def question_series(question: dict[str, Any]) -> str:
    """The public series a question belongs to; no field means tournament."""
    return str(question.get("series") or "tournament")


def _series_key(question: dict[str, Any]) -> tuple[str, str]:
    """The grouping key shared by ``waves()`` and ``board()``.

    Tournament groups key on the exact opening instant; daily groups key on the
    UTC opening date, so two questions in the same daily round stay together
    even if their ``opens_at`` differ by a minute.
    """
    series = question_series(question)
    opening = parse_utc(question.get("opens_at"))
    if opening is None:
        return (series, "")
    if series == "daily":
        return (series, opening.date().isoformat())
    return (series, format_utc(opening))


def _group_key(group: dict[str, Any]) -> tuple[str, str]:
    """The same key derived from an exported group."""
    return _series_key(
        {
            "series": group.get("kind"),
            "opens_at": group.get("opens_at"),
        }
    )


def _event_label(wave: dict[str, Any]) -> str:
    """How the callout names a group: ``wave 1`` reads as prose, ``Daily · …``
    is a printed label and is never lowercased into a wave."""
    label = str(wave.get("label") or "")
    return label.lower() if wave.get("kind", "tournament") == "tournament" else label


def next_event(dataset: Dataset, waves_list: list[dict[str, Any]]) -> dict[str, Any] | None:
    """What the first screen should say next: upcoming round, open round, or settled.

    Derived from the group opening instants and the observation clock, so a
    pre-open build and an in-wave build tell the truth instead of showing a
    countdown or a hardcoded date.
    """
    observed = dataset.observed_at
    if not waves_list or observed is None:
        return None
    for wave in waves_list:
        label = _event_label(wave)
        opens = parse_utc(wave.get("opens_at"))
        if opens is not None and observed < opens:
            return {
                "kind": "upcoming",
                "kind_label": wave.get("kind"),
                "label": wave["label"],
                "opens_at": wave.get("opens_at"),
                "settles": wave.get("settles"),
                "questions": wave["questions"],
                "text": (
                    f"Next: {label} opens {wave.get('opens_at')} · "
                    f"{wave['questions']} question{'s' if wave['questions'] != 1 else ''}"
                ),
            }
        settles = parse_utc(f"{wave['settles']}T23:59:59Z") if wave.get("settles") else None
        if settles is not None and observed <= settles:
            return {
                "kind": "open",
                "kind_label": wave.get("kind"),
                "label": wave["label"],
                "opens_at": wave.get("opens_at"),
                "settles": wave.get("settles"),
                "questions": wave["questions"],
                "text": (
                    f"Open now: {label} · {wave['questions']} "
                    f"question{'s' if wave['questions'] != 1 else ''} · settles {wave.get('settles')}"
                ),
            }
    return {
        "kind": "settled",
        "kind_label": None,
        "label": None,
        "opens_at": None,
        "settles": None,
        "questions": 0,
        "text": "Every question has reached its settlement date; the track record has the results.",
    }


def evidence_strip(dataset: Dataset) -> list[dict[str, str | None]]:
    """The boundary facts, visible on the board instead of only in the footer.

    NetUID and the weights state come from ``facts.py``; the attack counts come
    from the published ``data/attacks/results.json``; the G2 counts are the
    published run quoted in ``facts.G2_RUN``.
    """
    published = facts_module.load_facts(dataset.root)
    network = published["network"]
    checks = published["attack_checks"]
    passing = sum(1 for check in checks if check.get("status") == "pass")
    weights = (
        "weights revealed on chain"
        if network.get("weights_state") == "revealed"
        else "registration recorded"
    )
    groups: dict[str, list[str]] = {}
    for check in checks:
        status = str(check.get("status") or "not run")
        if status == "pass":
            continue
        groups.setdefault(status, []).append(str(check.get("name")))
    gap_parts: list[str] = []
    for status, names in groups.items():
        joined = ", ".join(names)
        if status == "not_implemented":
            gap_parts.append(f"{joined} not implemented")
        elif status == "not run":
            gap_parts.append("checks not run")
        elif status == "fail":
            gap_parts.append(f"{joined} failed")
        elif status == "pending_core_fix":
            gap_parts.append(f"{joined} pending core fix")
        else:
            gap_parts.append(f"{joined} {status.replace('_', ' ')}")
    attacks = f"{passing} pass"
    if gap_parts:
        attacks += " · " + " · ".join(gap_parts)
    g2 = facts_module.G2_RUN
    words = {1: "one", 2: "two", 3: "three", 4: "four", 5: "five", 6: "six", 7: "seven", 8: "eight", 9: "nine", 10: "ten"}
    question_word = words.get(int(g2["questions"]), str(g2["questions"]))
    return [
        {
            "kind": "netuid",
            "label": f"Testnet NetUID {network.get('netuid')}",
            "detail": f"{network.get('network')} · network=test",
            "href": G1_URL,
        },
        {
            "kind": "g1",
            "label": "G1 on-chain",
            "detail": str(weights),
            "href": G1_URL,
        },
        {
            "kind": "g2",
            "label": f"G2 {question_word} questions · {g2['scores']} scores",
            "detail": "five testnet thresholds + one mainnet formula",
            "href": G2_URL,
        },
        {
            "kind": "attacks",
            "label": f"Attacks {attacks}",
            "detail": (
                "all simulated; collusion is an exact-vector clone cap only "
                "(near-clone detection not implemented)"
            ),
            "href": ATTACKS_URL,
        },
        {
            "kind": "readonly",
            "label": "Board read-only · no custody, no funds",
            "detail": "the board cannot submit or sign; miner records are signed client-side",
            "href": None,
        },
    ]


def first_scores(waves_list: list[dict[str, Any]]) -> dict[str, str] | None:
    """The settlement dates of the earliest group, in order (start/end)."""
    if not waves_list:
        return None
    first = waves_list[0]
    dates = [first["settles"]] if first.get("settles") else []
    dates.extend(later["date"] for later in first.get("later", []))
    if not dates:
        return None
    dates = sorted(set(dates))
    return {"start": dates[0], "end": dates[-1]}


def board(dataset: Dataset, *, now: str | None = None) -> dict[str, Any]:
    rows = []
    for question_id in dataset.question_ids():
        question = dataset.questions[question_id]
        revealed = _eligible_revealed(dataset, question_id)
        aggregate = display_consensus(consensus_bp(question_id, revealed))
        rows.append(
            {
                "id": question_id,
                "title": question["title"],
                "category": question["category"],
                "category_label": category_label(question["category"]),
                "category_slug": category_slug(question["category"]),
                "series": question_series(question),
                "closes_at": question.get("closes_at"),
                "closes_at_short": short_utc(question.get("closes_at")),
                "opens_at": question.get("opens_at"),
                "status": question["display_status"],
                "status_label": status_label(question),
                "raw_status": question["raw_status"],
                "consensus": aggregate["median"],
                "consensus_pct": percent(aggregate["median"]),
                "participants": aggregate["n"],
                "forecasts_total": len(dataset.forecasts(question_id)),
                "has_resolution": question_id in dataset.resolutions,
            }
        )
    counts = {"questions": len(rows)}
    for status in DISPLAY_STATUSES:
        counts[status] = sum(1 for row in rows if row["status"] == status)
    # `settled` is the finalized-resolution count (resolved + void), which is
    # what the track record can actually show; `resolved`/`void` above are the
    # per-question display states.
    counts["settled"] = len(dataset.settled())
    counts["scored_questions"] = _scored_question_count(dataset)
    counts["forecasts"] = sum(row["participants"] for row in rows)
    counts["miners"] = len(dataset.miners())

    waves_list = waves(dataset)
    groups: list[dict[str, Any]] = []
    for wave in waves_list:
        key = _group_key(wave)
        groups.append(
            {
                **wave,
                "rows": [row for row in rows if _series_key(row) == key],
            }
        )

    return {
        "rows": rows,
        "groups": groups,
        "counts": counts,
        "hero_title": HERO_TITLE,
        "hero_subhead": HERO_SUBHEAD,
        "evidence": evidence_strip(dataset),
        "first_scores": first_scores(waves_list),
        "waves": waves_list,
        "next_event": next_event(dataset, waves_list),
        "updated_at": dataset.updated_at(),
        "now": now,
    }


def _calibration_bins(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    buckets: dict[int, list[tuple[float, int]]] = {}
    for row in rows:
        probability = row.get("probability")
        outcome = row.get("outcome")
        if probability is None or outcome not in (0, 1):
            continue
        index = min(int(float(probability) * HISTOGRAM_BINS), HISTOGRAM_BINS - 1)
        buckets.setdefault(index, []).append((float(probability), int(outcome)))
    bins = []
    for index in sorted(buckets):
        values = buckets[index]
        bins.append(
            {
                "index": index,
                "label": f"{index * 10}-{(index + 1) * 10}%",
                "n": len(values),
                "predicted": round(sum(p for p, _ in values) / len(values), 4),
                "observed": round(sum(o for _, o in values) / len(values), 4),
            }
        )
    return bins


def _scored_question_count(dataset: Dataset) -> int:
    """Settled questions that actually have at least one scored forecast.

    `settled` counts every finalized resolution (including zero-forecast
    rounds); `scored_questions` counts the subset that can appear in the score
    tables and cumulative series. Keeping the two separate means a zero-
    forecast settlement is reported as settled, never as a fake score row.
    """
    return sum(
        1
        for question_id in dataset.settled()
        if any(
            row.get("outcome") in (0, 1) for row in dataset.scores.get(question_id, [])
        )
    )


def track_record(dataset: Dataset, *, now: str | None = None) -> dict[str, Any]:
    settled_ids = dataset.settled()
    scored_rows: list[dict[str, Any]] = []
    per_question: list[dict[str, Any]] = []
    for question_id in settled_ids:
        scores = [row for row in dataset.scores.get(question_id, []) if row.get("outcome") in (0, 1)]
        if not scores:
            continue
        question = dataset.questions[question_id]
        resolution = dataset.resolutions[question_id]
        at = resolution.get("finalized_at") or question.get("resolves_at") or ""
        mean_brier = sum(row["brier"] for row in scores if row["brier"] is not None) / len(scores)
        per_question.append(
            {
                "id": question_id,
                "title": question["title"],
                "outcome": resolution["outcome"],
                "at": at,
                "n": len(scores),
                "mean_brier": round(mean_brier, 6),
                "category": question["category"],
                "category_label": category_label(question["category"]),
            }
        )
        for row in scores:
            scored_rows.append({**row, "category": question["category"], "at": at})

    per_question.sort(key=lambda row: row["at"])

    by_category: dict[str, list[dict[str, Any]]] = {}
    for row in scored_rows:
        by_category.setdefault(row["category"], []).append(row)
    categories = []
    for category, rows in sorted(by_category.items()):
        calls = [row for row in rows if row.get("probability") is not None]
        hits = sum(
            1
            for row in calls
            if (row["probability"] >= 0.5 and row["outcome"] == 1)
            or (row["probability"] < 0.5 and row["outcome"] == 0)
        )
        categories.append(
            {
                "category": category,
                "category_label": category_label(category),
                "n": len(calls),
                "hit_rate": round(hits / len(calls), 4) if calls else None,
                "mean_brier": round(sum(row["brier"] for row in calls) / len(calls), 6) if calls else None,
            }
        )

    by_miner: dict[str, list[dict[str, Any]]] = {}
    for row in scored_rows:
        if row.get("miner_hotkey"):
            by_miner.setdefault(row["miner_hotkey"], []).append(row)
    leaderboard = []
    for hotkey, rows in by_miner.items():
        scores = [row["score"] for row in rows if row["score"] is not None]
        briers = [row["brier"] for row in rows if row["brier"] is not None]
        leaderboard.append(
            {
                "miner_hotkey": hotkey,
                "n": len(rows),
                "mean_score": round(sum(scores) / len(scores), 6) if scores else None,
                "mean_brier": round(sum(briers) / len(briers), 6) if briers else None,
                "ranked": len(rows) >= MIN_RANKED_QUESTIONS,
            }
        )
    leaderboard.sort(key=lambda row: (-(row["mean_score"] or 0.0), row["miner_hotkey"]))

    # The next real settlement, so the empty state can name a date from the data
    # instead of a guess: the earliest resolves_at among the loaded questions.
    resolve_dates = sorted(
        format_utc(parse_utc(question.get("resolves_at")))
        for question in dataset.questions.values()
        if parse_utc(question.get("resolves_at")) is not None
    )
    first_settlement = None
    if resolve_dates:
        first = parse_utc(resolve_dates[0])
        if first is not None:
            first_settlement = f"{first.day} {first.strftime('%b')}"

    return {
        "hero_title": SCOREBOARD_TITLE,
        "hero_subhead": SCOREBOARD_SUBHEAD,
        "first_settlement": first_settlement,
        "settled_questions": len(settled_ids),
        "scored_questions": len(per_question),
        "scores": len(scored_rows),
        "min_ranked_questions": MIN_RANKED_QUESTIONS,
        "calibration": _calibration_bins(scored_rows),
        "per_question": per_question,
        "categories": categories,
        "leaderboard": leaderboard,
        "now": now,
    }


def miner_view(dataset: Dataset, hotkey: str) -> dict[str, Any] | None:
    forecasts = []
    for question_id in dataset.question_ids():
        for submission in dataset.forecasts(question_id):
            if submission["miner_hotkey"] != hotkey:
                continue
            question = dataset.questions[question_id]
            forecasts.append(
                {
                    "question_id": question_id,
                    "title": question["title"],
                    "status": question["display_status"],
                    "probability": submission["probability"],
                    "revealed": submission["valid"],
                    "stake_tao": submission["stake_tao"],
                    "committed_at": submission["committed_at"],
                    "revealed_at": submission["revealed_at"],
                }
            )
    scored = []
    for question_id in dataset.question_ids():
        for row in dataset.scores.get(question_id, []):
            if row["miner_hotkey"] != hotkey:
                continue
            scored.append(
                {
                    "question_id": question_id,
                    "probability": row["probability"],
                    "outcome": row["outcome"],
                    "brier": row["brier"],
                    "score": row["score"],
                    "computed_at": row["computed_at"],
                }
            )
    if not forecasts and not scored:
        return None
    scores = [row["score"] for row in scored if row["score"] is not None]
    briers = [row["brier"] for row in scored if row["brier"] is not None]
    return {
        "miner_hotkey": hotkey,
        "forecasts": forecasts,
        "scores": scored,
        "summary": {
            "n_questions": len(scored),
            "n_forecasts": len(forecasts),
            "mean_score": round(sum(scores) / len(scores), 6) if scores else None,
            "mean_brier": round(sum(briers) / len(briers), 6) if briers else None,
            "ranked": len(scored) >= MIN_RANKED_QUESTIONS,
            "min_ranked_questions": MIN_RANKED_QUESTIONS,
        },
        "calibration": _calibration_bins(
            [
                {"probability": row["probability"], "outcome": row["outcome"]}
                for row in scored
            ]
        ),
    }


def mechanism_view(
    dataset: Dataset, *, now: str | None = None, static_api: bool = False
) -> dict[str, Any]:
    published = facts_module.load_facts(dataset.root)
    steps = [
        {
            "number": 1,
            "title": "Question",
            "detail": "Source, anchor, threshold and window are frozen before the question opens; the title is just a title.",
        },
        {
            "number": 2,
            "title": "Commit",
            "detail": "A miner commits the hash of probability, reason and nonce before close. Nothing but the hash is public.",
        },
        {
            "number": 3,
            "title": "Settle",
            "detail": (
                "At the anchor the operator publishes the pinned snapshot or candle with its "
                "sha256, then a published dispute window (24 hours by default; 2 hours for the "
                "tournament waves, so a 12/24 question finalizes by 02:00Z and scores land the "
                "same night)."
            ),
        },
        {
            "number": 4,
            "title": "Score",
            "detail": "Brier score per question, 1 - Brier as the score, time-decayed for weights; signed records are append-only.",
        },
    ]
    return {
        "hero_title": HERO_TITLE,
        "hero_subhead": HERO_SUBHEAD,
        "steps": steps,
        "network": published["network"],
        "weights": weights_state(published["network"]),
        "evidence_run": published["network"].get("evidence_run"),
        "attack_checks": published["attack_checks"],
        "attacks_source": published.get("attacks_source"),
        "attacks_generated_at": published.get("attacks_generated_at"),
        "attacks_error": published.get("attacks_error"),
        "limits": published["limits"],
        "sources": published["sources"],
        "facts_override": published["override"],
        "counts": {
            "questions": len(dataset.questions),
            "settled": len(dataset.settled()),
            "miners": len(dataset.miners()),
            "records": sum(len(rows) for rows in dataset.records.values()),
        },
        "api": [
            {"method": "GET", "path": "/questions", "note": "Board rows; ?status=&limit=&cursor="},
            {"method": "GET", "path": "/questions/{id}", "note": "One question with rules and settlement"},
            {"method": "GET", "path": "/questions/{id}/consensus", "note": "Median, mean, p25/p75, IQR"},
            {"method": "GET", "path": "/questions/{id}/records", "note": "Commit, reveal, resolution, score records"},
            {"method": "GET", "path": "/miners/{hotkey}", "note": "Forecasts and scores for one miner"},
            {"method": "GET", "path": "/miners/{hotkey}/calibration", "note": "Calibration bins for one miner"},
            {"method": "GET", "path": "/health", "note": "Dataset counts and updated_at"},
        ],
        "miner_entry": (
            "The board is read-only and the API is GET-only. Miners sign Commit/Reveal records with the "
            "CLI today (`taotell miner commit`, `taotell miner reveal`, `taotell miner status`); the "
            "browser console signs the same records with the extension and exports a receipt, with no "
            "custody and no server-side signing. Operators use `taotell resolve`, `taotell score`, "
            "`taotell verify`."
        ),
        "static_api": static_api,
        "now": now,
    }


def health(dataset: Dataset) -> dict[str, Any]:
    return {
        "status": "ok",
        "questions": len(dataset.questions),
        "records": sum(len(rows) for rows in dataset.records.values()),
        "settled": len(dataset.settled()),
        "scored_questions": _scored_question_count(dataset),
        "miners": len(dataset.miners()),
        "skipped_files": len(dataset.problems),
        "updated_at": dataset.updated_at(),
    }


def generated_at(now: str | None) -> str:
    if now:
        parsed = parse_utc(now)
        if parsed is not None:
            return format_utc(parsed)
    return format_utc(datetime.now(tz=UTC))
