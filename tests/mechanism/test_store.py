from __future__ import annotations

import json

import pytest
from helpers import MINER_A, chain_question, commit_forecast, new_store

from taotell.mechanism.canonical import sha256_json
from taotell.mechanism.store import (
    AlreadyExists,
    IntegrityError,
    StoreError,
    read_sealed,
    seal,
    unseal,
    write_sealed,
)
from taotell.subnet.canonical import CanonicalError


def test_seal_and_unseal_round_trip():
    payload = {"question_id": "q-20261205", "probability_bp": 7200}
    sealed = seal(payload)
    assert sealed["sha256"] == sha256_json(payload)
    assert unseal(sealed) == payload
    with pytest.raises(StoreError):
        seal(sealed)


def test_unseal_detects_any_field_change():
    sealed = seal({"a": 1, "b": "two"})
    sealed["a"] = 2
    with pytest.raises(IntegrityError):
        unseal(sealed)
    with pytest.raises(IntegrityError):
        unseal({"a": 1})


def test_floats_are_rejected_by_the_canonical_encoder():
    with pytest.raises(CanonicalError):
        seal({"probability": 0.72})


def test_write_sealed_refuses_overwrite(tmp_path):
    path = tmp_path / "artifact.json"
    write_sealed(path, {"a": 1})
    assert read_sealed(path) == {"a": 1}
    with pytest.raises(AlreadyExists):
        write_sealed(path, {"a": 1})
    write_sealed(path, {"a": 2}, overwrite=True)
    assert read_sealed(path) == {"a": 2}


def test_signed_records_are_content_addressed_and_journaled(tmp_path):
    store = new_store(tmp_path)
    question = chain_question()
    first = commit_forecast(store, question, MINER_A, 3000)
    again = commit_forecast(store, question, MINER_A, 3000)
    assert first["id"] == again["id"]
    assert store.records.verify()["ok"]
    assert len(store.records.records(question["id"], {"commit"})) == 1
    lines = store.journal_entries()
    assert lines and lines[0]["record_id"] == first["id"]


def test_tampered_record_breaks_store_verification(tmp_path):
    store = new_store(tmp_path)
    question = chain_question()
    record = commit_forecast(store, question, MINER_A, 3000)
    path = store.root / "records" / question["id"] / f"{record['id']}.json"
    raw = json.loads(path.read_text())
    raw["version"] = 99
    path.write_text(json.dumps(raw))
    report = store.records.verify()
    assert report["ok"] is False
    assert report["problems"]


def test_append_heals_a_record_written_without_its_journal_line(tmp_path):
    """Crash between record file and journal line must not leave a permanent orphan."""
    store = new_store(tmp_path)
    question = chain_question()
    record = commit_forecast(store, question, MINER_A, 3000)
    # Simulate the interrupted append: record file exists, journal line never landed.
    store.records.journal_path.write_text("", encoding="utf-8")
    assert store.records.verify()["ok"] is False

    returned = store.records.append(record)
    assert returned["id"] == record["id"]
    assert len(store.journal_entries()) == 1
    assert store.records.verify()["ok"] is True
    # Calling append again is still idempotent (no second journal line).
    store.records.append(record)
    assert len(store.journal_entries()) == 1
