from __future__ import annotations

import json

from taotell.subnet.canonical import digest
from taotell.mechanism.attacks import CHECKS, run_check
from taotell.mechanism.canonical import sha256_file

from helpers import REPO_ROOT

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


def test_sybil_check_is_pending_core_fix_with_raw_weights():
    results = json.loads(RESULTS.read_text(encoding="utf-8"))
    sybil = next(check for check in results["checks"] if check["name"] == "sybil")
    raw = json.loads((REPO_ROOT / sybil["evidence"]).read_text(encoding="utf-8"))
    assert sybil["status"] in {"pass", "pending_core_fix"}
    if sybil["status"] == "pending_core_fix":
        assert raw["result"]["coldkey_weight_bp"] > 2000
