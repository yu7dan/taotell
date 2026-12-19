"""Attack-check facts: read published results, otherwise stay honestly `not run`."""

from __future__ import annotations

import json
from pathlib import Path

from taotell.api import facts, views
from taotell.api.dataset import Dataset

from .conftest import REPO_ROOT, write_json

RESULTS = {
    "generated_at": "2026-12-06T00:52:03.192565Z",
    "checks": [
        {
            "name": "honest",
            "status": "pass",
            "simulated": True,
            "summary": "3 bootstrap miners on 5 synthetic questions.",
            "evidence": "data/attacks/honest.json",
        },
        {
            "name": "collusion",
            "status": "not_implemented",
            "simulated": True,
            "summary": "No homogeneous-cluster discount in v1.",
            "evidence": "data/attacks/collusion.json",
        },
        {
            "name": "sybil",
            "status": "pending_core_fix",
            "simulated": True,
            "summary": "10 hotkeys share one coldkey.",
            "evidence": "data/attacks/sybil.json",
        },
        {
            "name": "noise",
            "status": "fail",
            "simulated": False,
            "summary": "Noise beat a calibrated forecaster in this run.",
            "evidence": "data/attacks/noise.json",
        },
    ],
}


def test_missing_results_file_keeps_not_run(tmp_path: Path) -> None:
    checks, source, generated, error = facts.load_attack_results(tmp_path)
    assert checks is None
    assert source is None and generated is None and error is None

    loaded = facts.load_facts(tmp_path)
    assert loaded["attacks_source"] is None
    assert loaded["attacks_error"] is None
    assert len(loaded["attack_checks"]) == 7
    assert all(check["status"] == "not run" for check in loaded["attack_checks"])
    assert all(check["status_label"] == "not run" for check in loaded["attack_checks"])
    assert all(check["simulated"] is False for check in loaded["attack_checks"])


def test_results_file_is_read_and_mapped(tmp_path: Path) -> None:
    write_json(tmp_path / "attacks" / "results.json", RESULTS)
    checks, source, generated, error = facts.load_attack_results(tmp_path)
    assert checks is not None
    assert source.endswith("/attacks/results.json")
    assert not Path(source).is_absolute()  # displayed relative to the store
    assert generated == "2026-12-06T00:52:03.192565Z"
    assert error is None

    assert [check["status_label"] for check in checks] == [
        "Pass",
        "Not implemented",
        "Pending core fix",
        "Fail",
    ]
    assert [check["status"] for check in checks] == ["pass", "not_implemented", "pending_core_fix", "fail"]
    assert checks[0]["simulated"] is True
    assert checks[3]["simulated"] is False
    assert checks[0]["evidence"] == "data/attacks/honest.json"
    assert checks[1]["summary"] == "No homogeneous-cluster discount in v1."


def test_unknown_status_is_labelled_not_hidden() -> None:
    assert facts.attack_status_label("pass") == "Pass"
    assert facts.attack_status_label("not_implemented") == "Not implemented"
    assert facts.attack_status_label("pending_core_fix") == "Pending core fix"
    assert facts.attack_status_label("passed") == "Passed"
    assert facts.attack_status_label("not run") == "not run"
    assert facts.attack_status_label(None) == "not run"


def test_malformed_results_file_reports_an_error(tmp_path: Path) -> None:
    write_json(tmp_path / "attacks" / "results.json", {"generated_at": "2026-12-06T00:00:00Z"})
    checks, source, generated, error = facts.load_attack_results(tmp_path)
    assert checks is None
    assert source is not None
    assert generated is None
    assert error and "checks" in error

    (tmp_path / "attacks" / "results.json").write_text("{not json", encoding="utf-8")
    checks, source, generated, error = facts.load_attack_results(tmp_path)
    assert checks is None and error


def test_mechanism_view_exposes_results_and_source(tmp_path: Path) -> None:
    root = tmp_path / "data"
    write_json(root / "attacks" / "results.json", RESULTS)
    view = views.mechanism_view(Dataset.load(root, now="2026-12-06T00:00:00Z"))
    assert view["attacks_source"].endswith("attacks/results.json")
    assert view["attacks_generated_at"] == "2026-12-06T00:52:03.192565Z"
    assert next(check["status_label"] for check in view["attack_checks"]) == "Pass"


def test_results_take_priority_over_the_legacy_override(tmp_path: Path) -> None:
    write_json(tmp_path / "attacks" / "results.json", RESULTS)
    write_json(
        tmp_path / "mechanism" / "facts.json",
        {"attack_checks": [{"name": "honest", "status": "fail", "summary": "override"}]},
    )
    loaded = facts.load_facts(tmp_path)
    honest = next(check for check in loaded["attack_checks"] if check["name"] == "honest")
    assert honest["status"] == "pass"


def test_override_still_works_without_a_results_file(tmp_path: Path) -> None:
    write_json(
        tmp_path / "mechanism" / "facts.json",
        {"attack_checks": [{"name": "honest baseline", "status": "pass", "detail": "harness v1"}]},
    )
    loaded = facts.load_facts(tmp_path)
    honest = next(check for check in loaded["attack_checks"] if check["name"] == "honest baseline")
    assert honest["status"] == "pass"
    assert honest["status_label"] == "Pass"
    assert honest["summary"] == "harness v1"


def test_the_mechanism_worktree_results_parse_when_present() -> None:
    """If the mechanism worktree is checked out next to this one, its file must parse."""
    candidate = REPO_ROOT.parent / "taotell-mechanism" / "data"
    if not (candidate / "attacks" / "results.json").is_file():
        return  # optional: the path only exists in the multi-worktree layout
    loaded = facts.load_facts(candidate)
    assert loaded["attacks_source"] is not None
    assert loaded["attacks_error"] is None
    assert len(loaded["attack_checks"]) == 7
    statuses = {check["status"] for check in loaded["attack_checks"]}
    assert statuses <= {"pass", "fail", "not_implemented", "pending_core_fix"}
    labels = {check["status_label"] for check in loaded["attack_checks"]}
    assert labels <= {"Pass", "Fail", "Not implemented", "Pending core fix"}


def test_results_file_is_valid_json_in_this_repo() -> None:
    """Guard the committed data/ tree: any results file must parse, not silently disappear."""
    path = REPO_ROOT / "data" / "attacks" / "results.json"
    if not path.is_file():
        return
    payload = json.loads(path.read_text(encoding="utf-8"))
    assert isinstance(payload.get("checks"), list)


def test_runtime_facts_match_the_published_evidence() -> None:
    loaded = facts.load_facts(REPO_ROOT / "data")
    network = loaded["network"]
    assert network["netuid"] == 674
    # section 10 of docs/evidence/g1.md: the revealed weights row
    assert network["weights_state"] == "revealed"
    assert network["weights_reveal_block"] == 8597956
    assert network["weights_revealed_row"] == "UID 0 -> UID 1 (1.0)"
    assert network["weights_extrinsic"] == "8597707-0005"
    # section 12: the published record set and its anchor
    run = network["evidence_run"]
    assert run["question_id"] == "g1-netuid674-uids-20261206T053722Z"
    assert run["anchor_block"] == 8599429
    assert run["outcome"] == 1
    assert run["score_bp"] == 9600


def test_mechanism_page_states_the_evidence_run_without_pending() -> None:
    from taotell.api import render

    view = views.mechanism_view(Dataset.load(REPO_ROOT / "data", now="2026-12-06T00:00:00Z"))
    html = render.render_how(view, generated="2026-12-06T00:00:00Z")
    assert "g1-netuid674-uids-20261206T053722Z" in html
    assert "8599429" in html
    assert "0.9600" in html
    assert "8597956" in html
    assert "pending" not in html.lower()
    assert "reveal pending" not in html


def test_committed_attack_results_are_published_and_honest() -> None:
    path = REPO_ROOT / "data" / "attacks" / "results.json"
    loaded = facts.load_facts(REPO_ROOT / "data")
    assert loaded["attacks_error"] is None
    statuses = {check["name"]: check["status"] for check in loaded["attack_checks"]}
    assert len(statuses) == 7
    assert statuses["collusion"] == "pass"
    assert statuses["sybil"] == "pass"
    assert statuses["noise"] == "pass"
    assert sum(1 for status in statuses.values() if status == "pass") == 7
    assert path.is_file()


def test_weights_copy_names_stake_and_the_coldkey_cap() -> None:
    """The Weights row must not read as calibration only."""
    from taotell.api import render

    view = views.mechanism_view(Dataset.load(REPO_ROOT / "data", now="2026-12-06T00:00:00Z"))
    weights = next(source for source in view["sources"] if source["name"] == "Weights")
    detail = weights["detail"]
    assert "stake" in detail.lower()
    assert "7500 bp 50/50 floor" in detail
    assert "linear uncapped" in detail
    assert "unallocated weight burns to UID 0" in detail
    assert "Time-decayed score average" not in detail

    html = render.render_how(view, generated="2026-12-06T00:00:00Z")
    assert "7500 bp 50/50 floor" in html
    assert "Raw weight = (decayed score - 7500 bp) x linear uncapped" in html
    assert "unallocated weight burns to UID 0" in html
