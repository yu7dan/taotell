from __future__ import annotations

import json

import pytest

from taotell.mechanism.canonical import sha256_json
from taotell.mechanism.store import (
    AlreadyExists,
    GENESIS_HASH,
    IntegrityError,
    Store,
    StoreError,
    journal_entry_hash,
    read_json,
    read_sealed,
    safe_hotkey,
    seal,
    unseal,
    verify_journal,
    write_sealed,
)

from helpers import new_store


def test_seal_and_unseal_round_trip():
    payload = {"question_id": "q-20261205", "probability": 0.72}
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


def test_write_sealed_refuses_overwrite(tmp_path):
    path = tmp_path / "artifact.json"
    write_sealed(path, {"a": 1})
    assert read_sealed(path) == {"a": 1}
    with pytest.raises(AlreadyExists):
        write_sealed(path, {"a": 1})
    write_sealed(path, {"a": 2}, overwrite=True)
    assert read_sealed(path) == {"a": 2}


def test_snapshot_files_are_immutable(tmp_path):
    store = new_store(tmp_path)
    payload = {"schema": 1, "date": "2026-12-05", "captured_at": "2026-12-05T22:48:07Z"}
    store.save_snapshot(payload)
    with pytest.raises(AlreadyExists):
        store.save_snapshot(payload)
    assert store.snapshot_path("2026-12-05").exists()
    assert store.snapshot_path("2026-12-05", "-r1").name == "2026-12-05-r1.json"
    assert store.snapshot_path("2026-12-05", "-live-225336").name == "2026-12-05-live-225336.json"


def test_snapshot_path_rejects_bad_input(tmp_path):
    store = new_store(tmp_path)
    with pytest.raises(StoreError):
        store.snapshot_path("05-12-2026")
    with pytest.raises(StoreError):
        store.snapshot_path("2026-12-05", "../x")


def test_safe_hotkey_rejects_paths_and_short_strings():
    safe_hotkey("5FHneW46xGXgs5mUiveU4sbTyGBzmstUspZC92UhjJM694ty")
    for bad in ("../../etc/passwd", "short", "has space here 1234567890"):
        with pytest.raises(StoreError):
            safe_hotkey(bad)


def test_journal_is_a_hash_chain(tmp_path):
    store = new_store(tmp_path)
    first = store.journal_append("created", "q1", {"a": 1}, at="2026-12-05T22:00:00Z")
    second = store.journal_append("scored", "q1", {"b": 2}, at="2026-12-05T22:01:00Z")
    assert first["prev_hash"] == GENESIS_HASH
    assert second["prev_hash"] == first["hash"]
    assert first["hash"] == journal_entry_hash(first)
    entries = store.journal_entries()
    assert verify_journal(entries) == []
    assert [entry["seq"] for entry in entries] == [1, 2]


def test_journal_detects_edits_and_breaks(tmp_path):
    store = new_store(tmp_path)
    store.journal_append("created", "q1", {"a": 1}, at="2026-12-05T22:00:00Z")
    store.journal_append("scored", "q1", {"b": 2}, at="2026-12-05T22:01:00Z")
    path = store.journal_path()

    lines = path.read_text().splitlines()
    tampered = json.loads(lines[0])
    tampered["data"]["a"] = 999
    lines[0] = json.dumps(tampered)
    path.write_text("\n".join(lines) + "\n")
    errors = verify_journal(store.journal_entries())
    assert errors and "hash mismatch" in errors[0]

    with pytest.raises(IntegrityError):
        store.journal_append("scored", "q1", {}, at="2026-12-05T22:02:00Z")


def test_journal_rejects_malformed_lines(tmp_path):
    store = new_store(tmp_path)
    store.journal_append("created", "q1", {}, at="2026-12-05T22:00:00Z")
    with open(store.journal_path(), "a", encoding="utf-8") as fh:
        fh.write("not json\n")
    with pytest.raises(IntegrityError):
        store.journal_entries()


def test_store_directories_are_created(tmp_path):
    store = Store.open(tmp_path / "data")
    for sub in ("questions", "snapshots", "submissions", "resolutions", "scores", "records"):
        assert (store.root / sub).is_dir()


def test_question_and_resolution_are_stored_sealed(tmp_path):
    store = new_store(tmp_path)
    store.save_question({"id": "q-20261205", "status": "open"})
    raw = read_json(store.question_path("q-20261205"))
    assert "sha256" in raw
    assert read_sealed(store.question_path("q-20261205")) == {"id": "q-20261205", "status": "open"}


def test_v2_registry_files_are_not_mistaken_for_v1_artifacts(tmp_path):
    from taotell.mechanism.verify import verify_all

    store = new_store(tmp_path)
    plain = tmp_path / "v2-question.json"
    plain.write_text(
        '{"id":"sn42-uids-450-20261224","schema":2,"resolution_rule":{"kind":"threshold"}}',
        encoding="utf-8",
    )
    target = store.root / "questions" / "sn42-uids-450-20261224.json"
    target.write_text(plain.read_text(), encoding="utf-8")

    assert store.list_questions() == []
    assert store.count_question_files() == 1
    report = verify_all(store)
    assert report["ok"] is True
    assert report["n_questions"] == 0
    assert report["skipped_unsealed"] == 1
