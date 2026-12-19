from __future__ import annotations

import json

from helpers import REPO_ROOT

from taotell.mechanism.attacks import CHECKS, run_check
from taotell.mechanism.canonical import sha256_file
from taotell.subnet.canonical import digest

RESULTS = REPO_ROOT / "data" / "attacks" / "results.json"
STATUSES = {"pass", "fail", "not_implemented", "pending_core_fix"}


def test_results_schema_and_evidence_files():
    results = json.loads(RESULTS.read_text(encoding="utf-8"))
    assert set(results) == {"generated_at", "checks"}
    assert results["generated_at"].endswith("Z")
    assert {check["name"] for check in results["checks"]} == set(CHECKS)
    for check in results["checks"]:
        assert set(check) == {"name", "status", "simulated", "summary", "evidence", "raw_sha256", "file_sha256"}
        assert check["status"] in STATUSES
        assert check["simulated"] is True
        assert check["raw_sha256"].startswith("sha256:")
        path = REPO_ROOT / check["evidence"]
        assert path.exists(), check["evidence"]
        assert sha256_file(path) == check["file_sha256"]
        raw = json.loads(path.read_text(encoding="utf-8"))
        assert raw["name"] == check["name"]
        assert raw["status"] == check["status"]
        assert raw["simulated"] is True
        recorded = raw.pop("raw_sha256")
        assert recorded == digest(raw)


def test_honest_check_passes_from_signed_records(tmp_path):
    raw = run_check("honest", tmp_path, repo_root=REPO_ROOT)
    assert raw["status"] == "pass"
    assert raw["result"]["all_verified"] is True
    assert {record["type"] for record in raw["records"]} >= {"commit", "reveal", "resolution", "score"}


def test_lazy_check_passes_with_next_round_cooldown(tmp_path):
    raw = run_check("lazy", tmp_path, repo_root=REPO_ROOT)
    assert raw["status"] == "pass"
    assert raw["result"]["round2_excluded"]
    assert raw["result"]["verify_ok"] == [True, True, True]
    assert raw["result"]["lazy_has_no_score"] is True
    assert raw["result"]["unrevealed"][0]["status"] == "unrevealed"


def test_copy_check_passes_when_copying_is_rejected(tmp_path):
    raw = run_check("copy", tmp_path, repo_root=REPO_ROOT)
    assert raw["status"] == "pass"
    assert set(raw["result"]["errors"]) == {"commit_after_close", "reveal_without_own_commit"}


def test_sybil_check_passes_without_coldkey_split_amplification(tmp_path):
    raw = run_check("sybil", tmp_path, repo_root=REPO_ROOT)
    assert raw["status"] == "pass"
    assert raw["result"]["linear_stake"] is True
    assert raw["result"]["split_weight_bp"] <= raw["result"]["solid_weight_bp"]
    assert raw["result"]["collusion_clusters"]


def test_noise_check_requires_zero_weight_for_50_50(tmp_path):
    raw = run_check("noise", tmp_path, repo_root=REPO_ROOT)
    assert raw["status"] == "pass"
    assert raw["result"]["noise_weight_bp"] == 0
    assert raw["result"]["calibrated_weight_bp"] > 0
    assert raw["result"]["noisy_decayed_score_bp"] <= raw["result"]["no_information_score_bp"]


def test_collusion_check_passes_with_clone_discount(tmp_path):
    raw = run_check("collusion", tmp_path, repo_root=REPO_ROOT)
    assert raw["status"] == "pass"
    assert raw["result"]["clone_weight_bp"] < raw["result"]["clone_weight_without_discount_bp"]
    assert raw["result"]["clusters"]
