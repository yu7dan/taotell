from __future__ import annotations

import pytest
from helpers import (
    DISPUTE_WINDOW,
    FINALIZE_NOW,
    OPEN_NOW,
    OPERATOR,
    RESOLVE_NOW,
    SNAPSHOT_PATH,
    chain_question,
    new_store,
    snapshot_copy,
)

from taotell.mechanism.records import score_question
from taotell.mechanism.resolution import (
    ResolutionNotFinal,
    ResolutionTooEarly,
    SnapshotTooEarly,
    finalize,
    latest_resolution,
    resolve,
    verify_attestations,
)
from taotell.subnet.protocol import verify_record


def test_resolution_is_proposed_signed_and_pins_the_block(tmp_path):
    store = new_store(tmp_path)
    question = chain_question()
    record = resolve(store, question, SNAPSHOT_PATH, OPERATOR, now=RESOLVE_NOW, dispute_window=DISPUTE_WINDOW)
    verify_record(record)
    assert record["status"] == "proposed"
    assert record["finalized_at"] is None
    assert record["dispute_window_ends_at"] == "2026-12-05T23:49:00Z"
    assert record["anchor"] == {
        "chain_id": "mainnet",
        "block_number": 9658889,
        "block_hash": "0x46fcc3655894e4c9cf52967fd3407984cbcb2c4bc8ee56ea58914e49b97e2d39",
    }
    assert record["observed"] == {"raw": "256", "value": 256}
    assert record["outcome"] == 1
    assert verify_attestations(record)


def test_resolution_before_resolves_at_is_rejected(tmp_path):
    store = new_store(tmp_path)
    with pytest.raises(ResolutionTooEarly):
        resolve(store, chain_question(), SNAPSHOT_PATH, OPERATOR, now=OPEN_NOW)


def test_early_snapshot_is_rejected(tmp_path):
    store = new_store(tmp_path)
    early = snapshot_copy(tmp_path, lambda state: state.update(captured_at="2026-12-05T22:40:00Z"))
    with pytest.raises(SnapshotTooEarly):
        resolve(store, chain_question(), early, OPERATOR, now=RESOLVE_NOW)


def test_scores_are_refused_before_finalization(tmp_path):
    store = new_store(tmp_path)
    question = chain_question()
    store.save_question(question)
    resolve(store, question, SNAPSHOT_PATH, OPERATOR, now=RESOLVE_NOW, dispute_window=DISPUTE_WINDOW)
    with pytest.raises(Exception) as error:
        score_question(store, question["id"], OPERATOR, now=RESOLVE_NOW)
    assert "not finalized" in str(error.value)


def test_finalize_waits_for_the_dispute_window_then_succeeds(tmp_path):
    store = new_store(tmp_path)
    question = chain_question()
    resolve(store, question, SNAPSHOT_PATH, OPERATOR, now=RESOLVE_NOW, dispute_window=DISPUTE_WINDOW)
    with pytest.raises(ResolutionNotFinal):
        finalize(store, question["id"], OPERATOR, now="2026-12-05T23:00:00Z")
    finalized = finalize(store, question["id"], OPERATOR, now=FINALIZE_NOW)
    assert finalized["status"] == "finalized"
    assert finalized["finalized_at"] == FINALIZE_NOW
    verify_record(finalized)
    assert latest_resolution(store, question["id"])["id"] == finalized["id"]


def test_missing_netuid_is_void_not_a_guess(tmp_path):
    store = new_store(tmp_path)
    missing = snapshot_copy(tmp_path, lambda state: state["subnets"].pop("64"))
    record = resolve(store, chain_question(), missing, OPERATOR, now=RESOLVE_NOW, dispute_window=DISPUTE_WINDOW)
    assert record["void"] is True
    assert record["outcome"] is None
    assert record["void_reason"] == "netuid_missing"


def test_source_snapshot_records_sha_and_state_hash(tmp_path):
    store = new_store(tmp_path)
    record = resolve(store, chain_question(), SNAPSHOT_PATH, OPERATOR, now=RESOLVE_NOW, dispute_window=DISPUTE_WINDOW)
    source = record["source_snapshot"]
    assert source["sha256"].startswith("sha256:")
    assert source["state_hash"].startswith("sha256:")


def test_a_relocated_store_finds_its_snapshots_by_position_or_name(tmp_path):
    """The signed resolution records the path on the machine that wrote it. A
    clone on another machine must still find the file below its own store."""
    from types import SimpleNamespace

    from taotell.mechanism.resolution import InvalidSnapshot, snapshot_path_for

    store = SimpleNamespace(root=tmp_path / "data")
    nested = store.root / "snapshots" / "test" / "8666886-q.json"
    nested.parent.mkdir(parents=True)
    nested.write_text("{}")
    recorded = "/Users/someone/Library/Application Support/TaoTell/live/data/snapshots/test/8666886-q.json"
    assert snapshot_path_for(store, recorded) == nested
    # only the file name survives: still found when it is unique in the store
    assert snapshot_path_for(store, "/elsewhere/8666886-q.json") == nested
    (store.root / "snapshots" / "other").mkdir()
    (store.root / "snapshots" / "other" / "8666886-q.json").write_text("{}")
    with pytest.raises(InvalidSnapshot):
        snapshot_path_for(store, "/elsewhere/8666886-q.json")  # ambiguous by name
    assert snapshot_path_for(store, recorded) == nested  # position is still exact
    with pytest.raises(InvalidSnapshot):
        snapshot_path_for(store, "/elsewhere/snapshots/test/missing.json")
