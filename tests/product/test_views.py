"""View models: honest empty states, one settled question, no invented numbers."""

from __future__ import annotations

from taotell.api import Dataset, views

from .conftest import (
    CHAIN_QUESTION,
    HOTKEY_A,
    HOTKEY_C,
    HOTKEY_D,
    PRICE_QUESTION,
    REPO_ROOT,
)


def test_empty_board_has_no_rows_and_no_numbers(empty_dataset: Dataset) -> None:
    board = views.board(empty_dataset, now="2026-12-06T00:00:00Z")
    assert board["rows"] == []
    assert board["counts"] == {
        "questions": 0,
        "scheduled": 0,
        "open": 0,
        "locked": 0,
        "resolving": 0,
        "resolved": 0,
        "void": 0,
        "awaiting": 0,
        "settled": 0,
        "scored_questions": 0,
        "forecasts": 0,
        "miners": 0,
    }
    assert board["updated_at"] is None


def test_empty_rendering_says_no_questions(tmp_path) -> None:
    from taotell.api import render

    html = render.render_board(views.board(Dataset.load(tmp_path / "none")), generated="2026-12-06T00:00:00Z")
    assert "No questions yet" in html
    assert "<dd>0</dd>" in html
    assert "data/questions/" in html


def test_empty_question_page_is_not_reachable(empty_dataset: Dataset) -> None:
    assert views.question_view(empty_dataset, "nope") is None


def test_board_rows_carry_the_documented_columns(settled_dataset: Dataset) -> None:
    board = views.board(settled_dataset)
    rows = {row["id"]: row for row in board["rows"]}
    chain = rows[CHAIN_QUESTION["id"]]
    assert chain["category"] == "subnet-growth"
    assert chain["category_label"] == "Subnet growth"
    assert chain["closes_at"] == "2026-12-19T12:00:00Z"
    assert chain["consensus"] == 0.72
    assert chain["consensus_pct"] == "72%"
    assert chain["participants"] == 3
    assert chain["status"] == "resolved"
    price = rows[PRICE_QUESTION["id"]]
    assert price["consensus"] == 0.35  # equal stakes, so the weighted median is the midpoint
    assert price["participants"] == 2
    assert price["status"] == "open"
    assert board["counts"]["settled"] == 1
    assert board["counts"]["miners"] == 4


def test_question_view_rules_are_exactly_four_lines(settled_dataset: Dataset) -> None:
    view = views.question_view(settled_dataset, CHAIN_QUESTION["id"])
    assert [row["label"] for row in view["rules"]] == ["Source", "Anchor", "Rule", "Window"]
    source, anchor, rule, window = (row["value"] for row in view["rules"])
    assert "SubnetworkN" in source and "netuid 140" in source
    assert "block number" in anchor and "2026-12-20T00:00:00Z" in anchor
    assert ">= 300 UIDs" in rule and "counts as YES" in rule
    assert "Closes" not in window and "closes 2026-12-19T12:00:00Z" in window
    assert view["void_conditions"] and "netuid 140" in view["void_conditions"][0]
    for row in view["rules"]:
        assert "`" not in row["value"], row


def test_formula_rule_states_the_predicate_not_only_the_formula_name() -> None:
    dataset = Dataset.load(REPO_ROOT / "data", now="2026-12-08T00:00:00Z")
    rules = {
        question_id: next(
            row["value"]
            for row in views.question_view(dataset, question_id)["rules"]
            if row["label"] == "Rule"
        )
        for question_id in (
            "sn674-emission-300-20261209",
            "sn674-top1-emission-4500-20261210",
            "sn674-validators-2-20261210",
            "sn18-top1-incentive-5500-20261231",
        )
    }
    assert rules["sn674-emission-300-20261209"] == (
        "emission sum (emission_sum_rao) ≥ 300 TAO — a value exactly equal to the "
        "threshold counts as YES."
    )
    assert rules["sn674-top1-emission-4500-20261210"].startswith(
        "top-1 emission share (emission_top1_share_bp) ≤ 45.00% — "
    )
    assert rules["sn674-validators-2-20261210"].startswith(
        "validator permit count (validator_permit_true_count) ≥ 2 UIDs — "
    )
    assert rules["sn18-top1-incentive-5500-20261231"].startswith(
        "top-1 incentive share (incentive_top1_share_bp) ≥ 55.00% — "
    )


def test_unknown_formula_keeps_the_formula_sentence() -> None:
    question = {
        **CHAIN_QUESTION,
        "resolution_rule": {
            "kind": "formula",
            "name": "emission_per_uid_rao",
            "unit": "rao",
            "op": ">=",
            "threshold": 1,
            "args": {"netuid": 140},
        },
    }
    assert views.describe_rule(question) == (
        "Formula emission_per_uid_rao with netuid 140; defined in the mechanism docs "
        "with a worked example."
    )


def test_price_question_renders_exchange_rules(settled_dataset: Dataset) -> None:
    view = views.question_view(settled_dataset, PRICE_QUESTION["id"])
    source, anchor, rule, _ = (row["value"] for row in view["rules"])
    assert "Gate.io" in source and "TAO_USDT" in source and "candle" in source
    assert "must_be_closed" not in anchor and "{" not in anchor
    assert "opens 2026-12-24T00:00:00Z" in anchor and "must be closed" in anchor
    assert "150.00" in rule
    assert "candle at 2026-12-24T00:00:00Z" in view["void_conditions"][0]
    for row in view["rules"]:
        assert "`" not in row["value"], row
        assert "();" not in row["value"], row


def test_question_view_distribution_and_settlement(settled_dataset: Dataset) -> None:
    view = views.question_view(settled_dataset, CHAIN_QUESTION["id"])
    counts = {bin_["index"]: bin_["count"] for bin_ in view["histogram"]}
    assert counts[5] == 1 and counts[7] == 1 and counts[9] == 1
    assert sum(counts.values()) == 3
    assert view["forecasts_total"] == 4
    assert view["revealed_total"] == 3
    assert view["unrevealed_total"] == 1

    settlement = view["settlement"]
    assert settlement["outcome_label"] == "YES"
    assert settlement["outcome"] == 1
    assert settlement["observed"]["raw"] == "312"
    assert settlement["anchor"]["block_number"] == 9659014
    assert settlement["n_scores"] == 3
    assert settlement["attestations"] == 1

    timeline = {step["label"]: step["state"] for step in view["timeline"]}
    assert timeline == {"Open": "done", "Close": "done", "Reveal ends": "done", "Resolve": "done", "Scored": "done"}


def test_open_question_has_no_settlement_and_no_consensus_guess(settled_dataset: Dataset) -> None:
    view = views.question_view(settled_dataset, PRICE_QUESTION["id"])
    assert view["settlement"] is None
    timeline = {step["label"]: step["state"] for step in view["timeline"]}
    assert timeline["Resolve"] == "pending" and timeline["Scored"] == "pending"


def test_track_record_uses_only_settled_questions(settled_dataset: Dataset) -> None:
    track = views.track_record(settled_dataset)
    assert track["settled_questions"] == 1
    assert track["scores"] == 3
    assert [bin_["n"] for bin_ in track["calibration"]] == [1, 1, 1]
    assert all(bin_["observed"] == 1.0 for bin_ in track["calibration"])
    assert track["per_question"][0]["id"] == CHAIN_QUESTION["id"]
    assert track["per_question"][0]["mean_brier"] == round((0.0784 + 0.2025 + 0.01) / 3, 6)

    category = track["categories"][0]
    assert category["category"] == "subnet-growth"
    assert category["n"] == 3
    assert category["hit_rate"] == 1.0
    assert category["mean_brier"] == round((0.0784 + 0.2025 + 0.01) / 3, 6)

    leaderboard = track["leaderboard"]
    assert leaderboard[0]["miner_hotkey"] == HOTKEY_C
    assert all(row["ranked"] is False for row in leaderboard)
    assert track["min_ranked_questions"] == 5


def test_track_record_empty(empty_dataset: Dataset) -> None:
    track = views.track_record(empty_dataset)
    assert track["settled_questions"] == 0
    assert track["calibration"] == []
    assert track["leaderboard"] == []
    assert track["categories"] == []


def test_miner_view_and_missing_miner(settled_dataset: Dataset) -> None:
    view = views.miner_view(settled_dataset, HOTKEY_A)
    assert view is not None
    assert view["summary"]["n_forecasts"] == 2
    assert view["summary"]["n_questions"] == 1
    assert view["summary"]["ranked"] is False
    assert views.miner_view(settled_dataset, HOTKEY_D) is not None  # committed, never revealed
    assert views.miner_view(settled_dataset, "5Nobody") is None


def test_mechanism_page_reports_unrun_checks_as_unrun(settled_dataset: Dataset) -> None:
    view = views.mechanism_view(settled_dataset)
    assert view["network"]["netuid"] == 674
    assert view["network"]["network"] == "Bittensor testnet"
    names = [check["name"] for check in view["attack_checks"]]
    assert len(names) == 7
    assert {"honest baseline", "lazy (empty submission)", "copy (copy a peer)"} <= set(names)
    assert all(check["status"] == "not run" for check in view["attack_checks"])
    assert any("chosen by this project" in limit for limit in view["limits"])
    assert [step["number"] for step in view["steps"]] == [1, 2, 3, 4]


def test_facts_override_file(settled_data) -> None:
    from .conftest import write_json

    write_json(
        settled_data / "mechanism" / "facts.json",
        {"attack_checks": [{"name": "lazy (empty submission)", "status": "passed", "detail": "harness v1"}]},
    )
    dataset = Dataset.load(settled_data)
    view = views.mechanism_view(dataset)
    lazy = next(check for check in view["attack_checks"] if check["name"].startswith("lazy"))
    assert lazy["status"] == "passed"
    assert view["facts_override"] is not None


def test_proposed_resolution_is_not_reported_as_settled(settled_data) -> None:
    import json

    from .conftest import CHAIN_QUESTION

    resolution_path = next((settled_data / "resolutions" / CHAIN_QUESTION["id"]).glob("*.json"))
    payload = json.loads(resolution_path.read_text())
    payload["status"] = "proposed"
    payload["finalized_at"] = None
    resolution_path.write_text(json.dumps(payload))

    dataset = Dataset.load(settled_data)
    view = views.question_view(dataset, CHAIN_QUESTION["id"])
    assert view["settlement"]["outcome_label"] == "proposed"
    assert CHAIN_QUESTION["id"] not in dataset.settled()
    assert views.track_record(dataset)["settled_questions"] == 0


def test_void_resolution_renders_as_void_without_scores(settled_data) -> None:
    import json

    from .conftest import CHAIN_QUESTION

    resolution_path = next((settled_data / "resolutions" / CHAIN_QUESTION["id"]).glob("*.json"))
    payload = json.loads(resolution_path.read_text())
    payload["void"] = True
    payload["outcome"] = None
    payload["void_reason"] = "netuid_missing: netuid 140 is missing from snapshot 2026-12-19"
    resolution_path.write_text(json.dumps(payload))
    for stale in (settled_data / "scores" / CHAIN_QUESTION["id"]).glob("*.json"):
        stale.unlink()

    dataset = Dataset.load(settled_data)
    view = views.question_view(dataset, CHAIN_QUESTION["id"])
    assert view["settlement"]["outcome_label"] == "VOID"
    assert "netuid_missing" in view["settlement"]["void_reason"]
    assert view["scores"] == []
    from taotell.api import render

    html = render.render_question(view, generated="2026-12-06T00:00:00Z")
    assert "VOID" in html
    assert "No scored forecasts" in html
    timeline = {step["label"]: step["state"] for step in view["timeline"]}
    assert timeline["Settled (no scored forecasts)"] == "done"
    assert "Scored" not in timeline


def test_formula_rule_is_rendered_from_its_args(tmp_path) -> None:
    from .conftest import write_json

    question = {
        "id": "sn11-top1-20261224",
        "schema": 2,
        "title": "Will netuid 11 keep a top-1 incentive share of at most 50%?",
        "category": "concentration",
        "opens_at": "2026-12-17T00:00:00Z",
        "closes_at": "2026-12-23T12:00:00Z",
        "reveal_ends_at": "2026-12-23T18:00:00Z",
        "resolves_at": "2026-12-24T00:00:00Z",
        "resolution_source": {
            "kind": "chain",
            "chain_id": "mainnet",
            "pallet": "SubtensorModule",
            "item": "Incentive",
            "netuid": 11,
        },
        "resolution_anchor": {
            "kind": "block_time",
            "chain_id": "mainnet",
            "at": "2026-12-24T00:00:00Z",
            "selection": "first_block_at_or_after",
        },
        "resolution_rule": {
            "kind": "formula",
            "name": "incentive_top1_share_bp",
            "args": {"netuid": 11, "unit": "bp"},
        },
        "void_conditions": [{"kind": "undefined_share", "item": "Incentive", "netuid": 11, "at": "anchor"}],
        "status": "draft",
    }
    write_json(tmp_path / "data" / "questions" / f"{question['id']}.json", question)
    dataset = Dataset.load(tmp_path / "data")
    view = views.question_view(dataset, question["id"])
    rule = view["rules"][2]["value"]
    assert "incentive_top1_share_bp" in rule
    assert "netuid 11" in rule and "unit bp" in rule
    assert "`" not in rule and "();" not in rule
    assert "zero denominator" in view["void_conditions"][0]
