"""``taotell miner submit``: the console receipt must verify or be refused.

The receipts here are built the way ``/mine`` builds them — a plain body dict,
``id = sha256(canonical(body))``, an sr25519 signature over the body with the id
included, then the envelope — not by calling ``build_commit``/``build_reveal``.
That keeps the CLI honest: it accepts an independently built record or nothing.
"""

from __future__ import annotations

import copy
import json
from pathlib import Path

import pytest
from helpers import CLOSE_NOW, MINER_A, MINER_B, OPEN_NOW

from taotell.mechanism import submit as submit_module
from taotell.mechanism.store import Store
from taotell.mechanism.submit import (
    ARRIVAL_TOLERANCE_MINUTES,
    ReceiptError,
    submit_receipt,
)
from taotell.subnet.canonical import digest, parse_utc
from taotell.subnet.protocol import build_commit, commit_hash, sign_body

QUESTION = {
    "id": "sn64-uids-250-20261205",
    "schema": 2,
    "title": "Will netuid 64 still have at least 250 registered UIDs?",
    "category": "subnet-growth",
    "opens_at": "2026-12-05T21:00:00Z",
    "closes_at": "2026-12-05T22:40:00Z",
    "reveal_ends_at": "2026-12-05T22:44:00Z",
    "resolves_at": "2026-12-05T22:48:00Z",
    "resolution_source": {
        "kind": "chain",
        "chain_id": "mainnet",
        "pallet": "SubtensorModule",
        "item": "SubnetworkN",
        "netuid": 64,
    },
    "resolution_anchor": {
        "kind": "block_time",
        "chain_id": "mainnet",
        "at": "2026-12-05T22:48:00Z",
        "selection": "first_block_at_or_after",
    },
    "resolution_rule": {"kind": "threshold", "unit": "uids", "op": ">=", "threshold": 250},
    "void_conditions": [
        {"kind": "netuid_missing", "netuid": 64, "at": "anchor"},
        {"kind": "storage_item_missing", "item": "SubnetworkN", "netuid": 64, "at": "anchor"},
    ],
    "status": "draft",
}
NONCE = "9f2c" + "0" * 60
SUBMISSION_ID = "1b4e28ba2f3d46c8a07e5b93d61c0f4a"
PROBABILITY_BP = 7200
REASON = "chain growth looks steady"
NETWORK = {
    "question_chain_id": "mainnet",
    "question_genesis_hash": "0x2f0555cc76fc2840a25a6ea3b9637146806f1f44b090c175ffde2a7e5ab36c03",
    "question_label": "Bittensor mainnet (finney)",
    "scoring_chain_id": "test",
    "scoring_netuid": 674,
    "scoring_genesis_hash": "0x8f9cf856bf558a14440e75569c9e58594757048d7b3a84b5d25f6bd978263105",
}


def commit_body(
    *,
    hotkey: str = MINER_A.ss58_address,
    chain_id: str = "mainnet",
    question_id: str = QUESTION["id"],
    nonce: str = NONCE,
    submission_id: str = SUBMISSION_ID,
    created_at: str = OPEN_NOW,
    probability_bp: int = PROBABILITY_BP,
    reason: str = REASON,
) -> dict:
    """The commit body the browser composes, before ``id`` and ``signature``."""
    return {
        "type": "commit",
        "schema": 2,
        "question_id": question_id,
        "submission_id": submission_id,
        "version": 1,
        "replaces_id": None,
        "miner_hotkey": hotkey,
        "commit": commit_hash(
            chain_id=chain_id,
            question_id=question_id,
            miner_hotkey=hotkey,
            probability_bp=probability_bp,
            reason=reason,
            nonce=nonce,
        ),
        "chain_id": chain_id,
        "tx_hash": None,
        "anchor": "validator_log",
        "created_at": created_at,
    }


def reveal_body(
    *,
    hotkey: str = MINER_A.ss58_address,
    question_id: str = QUESTION["id"],
    submission_id: str = SUBMISSION_ID,
    nonce: str = NONCE,
    created_at: str = CLOSE_NOW,
    probability_bp: int = PROBABILITY_BP,
    reason: str = REASON,
) -> dict:
    return {
        "type": "reveal",
        "schema": 2,
        "question_id": question_id,
        "submission_id": submission_id,
        "miner_hotkey": hotkey,
        "probability_bp": probability_bp,
        "reason": reason,
        "nonce": nonce,
        "created_at": created_at,
    }


def preimage_for(body: dict, *, nonce: str = NONCE, probability_bp: int = PROBABILITY_BP, reason: str = REASON) -> dict:
    return {
        "domain": "taotell.commit.v2",
        "chain_id": body["chain_id"],
        "question_id": body["question_id"],
        "miner_hotkey": body["miner_hotkey"],
        "probability_bp": probability_bp,
        "reason": reason,
        "nonce": nonce,
    }


def seal(body: dict, keypair=MINER_A) -> dict:
    """Seal exactly like the browser: id first, signature over body + id."""
    sealed = {**body, "id": digest(body)}
    return {**sealed, "signature": sign_body(sealed, keypair)}


def receipt_for(body: dict, keypair=MINER_A, *, network: dict | None = None, preimage: dict | None = None) -> dict:
    record = seal(body, keypair)
    receipt = {
        "kind": submit_module.RECEIPT_KIND,
        "schema": 1,
        "receipt_id": digest(record),
        "network": copy.deepcopy(NETWORK if network is None else network),
        "record": record,
    }
    if body["type"] == "commit":
        receipt["preimage"] = preimage or preimage_for(body)
    return receipt


@pytest.fixture()
def store(tmp_path: Path) -> Store:
    store = Store.open(tmp_path / "store")
    store.save_question(QUESTION)
    return store


def submit(store: Store, receipt: dict, *, now: str = OPEN_NOW) -> dict:
    """Submit with the arrival clock pinned inside the question's window.

    ``submit_receipt`` checks arrival as well as the signed timestamp, so every
    acceptance test must say when the file arrived. :data:`OPEN_NOW` is inside
    the commit window and before ``reveal_ends_at``, so it serves both types.
    """
    return submit_receipt(store, receipt, now=now)


def write(tmp_path: Path, receipt: dict, name: str = "receipt.json") -> Path:
    path = tmp_path / name
    path.write_text(json.dumps(receipt, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return path


# --- the happy path -------------------------------------------------------


def test_valid_commit_is_appended(store: Store):
    receipt = receipt_for(commit_body())
    summary = submit(store, receipt)
    assert summary["type"] == "commit"
    assert summary["record_id"] == receipt["record"]["id"]
    assert summary["submission_id"] == SUBMISSION_ID
    assert summary["nonce"] == NONCE
    assert summary["commit"] == receipt["record"]["commit"]
    assert Path(summary["path"]).is_file()
    stored = store.records.read(QUESTION["id"], receipt["record"]["id"])
    assert stored == receipt["record"]
    journal = store.records.verify()
    assert journal["ok"], journal["problems"]
    events = [json.loads(line) for line in store.events_path().read_text().splitlines()]
    assert events[-1]["event"] == "commit"
    assert events[-1]["data"]["via"] == "console_receipt"


def test_valid_commit_and_reveal_pair(store: Store):
    commit = receipt_for(commit_body())
    submit(store, commit)
    reveal = receipt_for(reveal_body(), preimage=None)
    summary = submit(store, reveal)
    assert summary["type"] == "reveal"
    assert summary["commit_id"] == commit["record"]["id"]
    from taotell.mechanism.submission import revealed_submissions

    revealed = revealed_submissions(store, QUESTION)
    assert [item["commit"]["id"] for item in revealed] == [commit["record"]["id"]]
    assert [item["reveal"]["id"] for item in revealed] == [reveal["record"]["id"]]


def test_commit_matches_the_mechanism_record_shape(store: Store):
    """The browser body must equal the mechanism's own record body, field for field."""
    receipt = receipt_for(commit_body())
    mechanism = build_commit(
        question={**QUESTION, "chain_id": "mainnet"},
        miner_hotkey=MINER_A.ss58_address,
        probability_bp=PROBABILITY_BP,
        reason=REASON,
        nonce=NONCE,
        created_at=parse_utc(OPEN_NOW),
        version=1,
        replaces_id=None,
        submission_id=SUBMISSION_ID,
        keypair=MINER_A,
    )
    browser = {key: value for key, value in receipt["record"].items() if key != "signature"}
    reference = {key: value for key, value in mechanism.items() if key != "signature"}
    assert browser == reference


# --- refusals -------------------------------------------------------------


def test_wrong_hotkey_signature_is_refused(store: Store):
    body = commit_body()
    record = seal(body, MINER_B)
    receipt = {
        "kind": submit_module.RECEIPT_KIND,
        "schema": 1,
        "receipt_id": digest(record),
        "network": copy.deepcopy(NETWORK),
        "record": record,
        "preimage": preimage_for(body),
    }
    with pytest.raises(ReceiptError) as caught:
        submit(store, receipt)
    assert caught.value.code == "wrong_hotkey"
    assert store.records.records(QUESTION["id"]) == []


def test_tampered_signature_is_refused(store: Store):
    receipt = receipt_for(commit_body())
    signature = receipt["record"]["signature"]["signature_hex"]
    flipped = "0x" + ("0" if signature[2] != "0" else "1") + signature[3:]
    receipt["record"]["signature"]["signature_hex"] = flipped
    receipt["receipt_id"] = digest(receipt["record"])
    with pytest.raises(ReceiptError) as caught:
        submit(store, receipt)
    assert caught.value.code == "bad_signature"
    assert store.records.records(QUESTION["id"]) == []


def test_edited_body_is_refused_before_the_signature(store: Store):
    receipt = receipt_for(commit_body())
    receipt["record"]["reason_free_note"] = "extra"
    with pytest.raises(ReceiptError) as caught:
        submit(store, receipt)
    assert caught.value.code == "invalid_receipt"
    assert "unexpected fields" in caught.value.message


def test_wrong_chain_domain_is_refused(store: Store):
    receipt = receipt_for(commit_body(chain_id="test"))
    with pytest.raises(ReceiptError) as caught:
        submit(store, receipt)
    assert caught.value.code == "wrong_chain_domain"
    assert "frozen question" in caught.value.message
    assert store.records.records(QUESTION["id"]) == []


def test_receipt_network_block_must_match_the_question(store: Store):
    network = {**NETWORK, "question_chain_id": "test"}
    receipt = receipt_for(commit_body(), network=network)
    with pytest.raises(ReceiptError) as caught:
        submit(store, receipt)
    assert caught.value.code == "wrong_chain_domain"


def test_commit_before_open_and_after_close_are_refused(store: Store):
    early = receipt_for(commit_body(created_at="2026-12-05T20:59:59Z"))
    with pytest.raises(ReceiptError) as caught:
        submit(store, early)
    assert caught.value.code == "question_not_open"

    late = receipt_for(commit_body(created_at="2026-12-05T22:40:00Z"))
    with pytest.raises(ReceiptError) as caught:
        submit(store, late)
    assert caught.value.code == "question_closed"
    assert "device clock" not in caught.value.message  # the clock hint lives in the CLI
    assert store.records.records(QUESTION["id"]) == []


def test_reveal_window_is_enforced(store: Store):
    submit(store, receipt_for(commit_body()))
    before = receipt_for(reveal_body(created_at="2026-12-05T22:31:00Z"))
    with pytest.raises(ReceiptError) as caught:
        submit(store, before)
    assert caught.value.code == "reveal_not_open"

    after = receipt_for(reveal_body(created_at="2026-12-05T22:44:00Z"))
    with pytest.raises(ReceiptError) as caught:
        submit(store, after)
    assert caught.value.code == "reveal_closed"
    assert [r["type"] for r in store.records.records(QUESTION["id"])] == ["commit"]


def test_duplicate_commit_is_refused(store: Store):
    receipt = receipt_for(commit_body())
    submit(store, receipt)
    with pytest.raises(ReceiptError) as caught:
        submit(store, copy.deepcopy(receipt))
    assert caught.value.code == "duplicate"
    assert len(store.records.records(QUESTION["id"])) == 1


def test_duplicate_reveal_is_refused(store: Store):
    submit(store, receipt_for(commit_body()))
    reveal = receipt_for(reveal_body())
    submit(store, reveal)
    with pytest.raises(ReceiptError) as caught:
        submit(store, copy.deepcopy(reveal))
    assert caught.value.code == "duplicate"


def test_second_console_commit_needs_the_cli(store: Store):
    submit(store, receipt_for(commit_body()))
    replacement_nonce = "1" * 64
    body = commit_body(
        submission_id="ffffffffffffffffffffffffffffffff",
        nonce=replacement_nonce,
        created_at="2026-12-05T22:20:00Z",
    )
    other = receipt_for(body, preimage=preimage_for(body, nonce=replacement_nonce))
    with pytest.raises(ReceiptError) as caught:
        submit(store, other)
    assert caught.value.code == "duplicate"
    assert "taotell miner commit" in caught.value.message


def test_reveal_without_commit_is_refused(store: Store):
    with pytest.raises(ReceiptError) as caught:
        submit(store, receipt_for(reveal_body()))
    assert caught.value.code == "no_commit"


def test_reveal_with_a_different_probability_is_refused(store: Store):
    submit(store, receipt_for(commit_body()))
    mismatched = receipt_for(reveal_body(probability_bp=7000))
    with pytest.raises(ReceiptError) as caught:
        submit(store, mismatched)
    assert caught.value.code == "reveal_mismatch"


def test_edited_preimage_is_refused(store: Store):
    body = commit_body()
    preimage = preimage_for(body)
    preimage["nonce"] = "0" * 64
    receipt = receipt_for(body, preimage=preimage)
    with pytest.raises(ReceiptError) as caught:
        submit(store, receipt)
    assert caught.value.code == "preimage_mismatch"
    assert store.records.records(QUESTION["id"]) == []


def test_unknown_question_is_refused(store: Store):
    receipt = receipt_for(commit_body(question_id="not-a-question-in-this-store"))
    with pytest.raises(ReceiptError) as caught:
        submit(store, receipt)
    assert caught.value.code == "unknown_question"


def test_receipt_from_another_kind_is_refused(store: Store):
    receipt = receipt_for(commit_body())
    receipt["kind"] = "taotell.receipt.v0"
    with pytest.raises(ReceiptError) as caught:
        submit(store, receipt)
    assert caught.value.code == "invalid_receipt"


# --- the CLI surface ------------------------------------------------------


def _run_mechanism(capsys, argv):
    from taotell.mechanism.cli import main

    code = main(argv)
    captured = capsys.readouterr()
    return code, json.loads(captured.out)


def test_cli_submit_writes_to_store_flag(tmp_path: Path, capsys, store: Store):
    path = write(tmp_path, receipt_for(commit_body()))
    target = tmp_path / "scratch-store"
    Store.open(target).save_question(QUESTION)
    code, out = _run_mechanism(
        capsys,
        [
            "--data", str(tmp_path / "unused"), "--now", OPEN_NOW,
            "submit", "--file", str(path), "--store", str(target),
        ],
    )
    assert code == 0, out
    assert out["ok"] is True
    assert out["submitted"]["store"] == str(target)
    assert (target / "records" / QUESTION["id"]).is_dir()
    assert not (tmp_path / "unused" / "questions").exists()

    code, out = _run_mechanism(
        capsys, ["--data", str(target), "--now", OPEN_NOW, "submit", "--file", str(path)]
    )
    assert code != 0
    assert out["ok"] is False
    assert "already in the store" in out["error"]


def test_product_cli_routes_miner_submit(tmp_path: Path, capsys):
    from taotell.cli import main as product_main

    path = write(tmp_path, receipt_for(commit_body()))
    store_dir = tmp_path / "product-store"
    Store.open(store_dir).save_question(QUESTION)
    code = product_main(
        [
            "miner", "submit", "--file", str(path), "--store", str(store_dir), "--now", OPEN_NOW,
        ]
    )
    captured = json.loads(capsys.readouterr().out)
    assert code == 0, captured
    assert captured["submitted"]["question_id"] == QUESTION["id"]


def test_cli_reports_a_bad_receipt_as_json(tmp_path: Path, capsys):
    path = tmp_path / "broken.json"
    path.write_text("{not json", encoding="utf-8")
    code, out = _run_mechanism(capsys, ["--data", str(tmp_path / "s"), "submit", "--file", str(path)])
    assert code == 1
    assert out["ok"] is False
    assert out["code"] == "invalid_receipt"
    assert "not JSON" in out["error"]


# --- the record domain: one rule, from protocol.question_domain() ----------
#
# ``submit`` must not carry its own precedence. The four cases below pin the
# order the mechanism uses: a top-level ``chain_id`` wins, a chain-sourced
# question may fall back to ``resolution_source.chain_id``, a question that
# declares two different domains is refused, and a question that declares none
# is refused before anything is written.

PRICE_QUESTION_PATH = (
    Path(__file__).resolve().parents[2] / "data" / "questions" / "btcusdt-close-45000-20261225.json"
)
PRICE_NOW = "2026-12-17T12:00:00Z"


def store_with(tmp_path: Path, question: dict) -> Store:
    store = Store.open(tmp_path / "domain-store")
    store.save_question(question)
    return store


def test_a_question_with_only_resolution_source_chain_id_still_signs(store: Store):
    """The fixture question has no top-level chain_id; the source declares mainnet."""
    question = dict(QUESTION)
    assert "chain_id" not in question
    assert question["resolution_source"]["chain_id"] == "mainnet"
    summary = submit(store, receipt_for(commit_body()))
    assert summary["chain_id"] == "mainnet"
    stored = store.records.read(QUESTION["id"], summary["record_id"])
    assert stored["chain_id"] == "mainnet"


def test_top_level_chain_id_wins_over_the_source(tmp_path: Path):
    question = {
        **QUESTION,
        "id": "sn64-top-level-domain-20261205",
        "chain_id": "test",
        "resolution_source": {**QUESTION["resolution_source"], "chain_id": "test"},
    }
    store = store_with(tmp_path, question)
    body = commit_body(question_id=question["id"], chain_id="test")
    network = {**NETWORK, "question_chain_id": "test"}
    summary = submit(store, receipt_for(body, network=network))
    assert summary["chain_id"] == "test"

    wrong = commit_body(question_id=question["id"], chain_id="mainnet")
    with pytest.raises(ReceiptError) as caught:
        submit(store, receipt_for(wrong, network={**NETWORK, "question_chain_id": "mainnet"}))
    assert caught.value.code == "wrong_chain_domain"


def test_a_question_that_declares_two_domains_is_refused(tmp_path: Path):
    question = {**QUESTION, "id": "sn64-conflicting-domain-20261205", "chain_id": "test"}
    store = store_with(tmp_path, question)
    body = commit_body(question_id=question["id"], chain_id="test")
    with pytest.raises(ReceiptError) as caught:
        submit_receipt(
            store, receipt_for(body, network={**NETWORK, "question_chain_id": "test"})
        )
    assert caught.value.code == "no_question_domain"
    assert "disagrees" in caught.value.message
    assert store.records.records(question["id"]) == []


def test_a_domainless_exchange_question_is_refused(tmp_path: Path):
    question = {
        **QUESTION,
        "id": "btcusdt-without-domain-20261205",
        "category": "price",
        "resolution_source": {
            "kind": "exchange",
            "exchange": "gateio",
            "pair": "BTC_USDT",
            "interval": "1d",
            "field": "close",
        },
    }
    question.pop("chain_id", None)
    store = store_with(tmp_path, question)
    body = commit_body(question_id=question["id"], chain_id="mainnet")
    with pytest.raises(ReceiptError) as caught:
        submit(store, receipt_for(body))
    assert caught.value.code == "no_question_domain"
    assert "no chain_id" in caught.value.message
    assert store.records.records(question["id"]) == []


def test_the_real_price_question_signs_its_declared_mainnet_domain(tmp_path: Path):
    """The four price questions declare chain_id mainnet (data-integrity merge)."""
    sealed = json.loads(PRICE_QUESTION_PATH.read_text(encoding="utf-8"))
    question = {key: value for key, value in sealed.items() if key != "sha256"}
    assert question["resolution_source"]["kind"] == "exchange"
    assert question["chain_id"] == "mainnet"

    store = Store.open(tmp_path / "price-store")
    store.question_path(question["id"]).write_text(
        json.dumps(sealed, indent=2, sort_keys=True, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    body = commit_body(question_id=question["id"], chain_id="mainnet", created_at=PRICE_NOW)
    summary = submit(store, receipt_for(body))
    assert summary["chain_id"] == "mainnet"
    assert summary["question_id"] == question["id"]

    venue_domain = commit_body(question_id=question["id"], chain_id="gateio", created_at=PRICE_NOW)
    with pytest.raises(ReceiptError) as caught:
        submit(store, receipt_for(venue_domain))
    assert caught.value.code == "wrong_chain_domain"
    assert "gateio" in caught.value.message


# --- arrival time: the CLI is the window gate, not a format check ----------
#
# ``created_at`` is signed by the miner, so a receipt can claim any time. The
# arrival clock is the one this side owns: a commit is refused from closes_at
# and a reveal from reveal_ends_at, each plus ARRIVAL_TOLERANCE_MINUTES. The
# question closes at 22:40:00 and reveals end at 22:44:00.


def test_the_arrival_tolerance_is_a_named_constant():
    assert ARRIVAL_TOLERANCE_MINUTES == 2


def test_a_commit_that_arrives_after_the_close_is_refused(store: Store):
    receipt = receipt_for(commit_body())
    with pytest.raises(ReceiptError) as caught:
        submit_receipt(store, receipt, now="2026-12-05T22:42:00Z")
    assert caught.value.code == "too_late"
    assert "closes_at 2026-12-05T22:40:00Z" in caught.value.message
    assert "2 minutes" in caught.value.message
    assert store.records.records(QUESTION["id"]) == []


def test_a_commit_just_inside_the_drift_tolerance_is_accepted(store: Store):
    summary = submit_receipt(store, receipt_for(commit_body()), now="2026-12-05T22:41:59Z")
    assert summary["received_at"] == "2026-12-05T22:41:59Z"
    assert len(store.records.records(QUESTION["id"])) == 1


def test_a_backdated_commit_is_still_refused_on_arrival(store: Store):
    """created_at says 22:10; the file arrives two days later."""
    receipt = receipt_for(commit_body())
    with pytest.raises(ReceiptError) as caught:
        submit_receipt(store, receipt, now="2026-12-07T09:00:00Z")
    assert caught.value.code == "too_late"
    assert store.records.records(QUESTION["id"]) == []


def test_a_reveal_that_arrives_after_reveal_ends_at_is_refused(store: Store):
    submit(store, receipt_for(commit_body()))
    reveal = receipt_for(reveal_body())
    with pytest.raises(ReceiptError) as caught:
        submit_receipt(store, reveal, now="2026-12-05T22:46:00Z")
    assert caught.value.code == "too_late"
    assert "reveal_ends_at 2026-12-05T22:44:00Z" in caught.value.message
    assert [record["type"] for record in store.records.records(QUESTION["id"])] == ["commit"]


def test_a_reveal_inside_the_drift_tolerance_is_accepted(store: Store):
    submit(store, receipt_for(commit_body()))
    summary = submit_receipt(store, receipt_for(reveal_body()), now="2026-12-05T22:45:30Z")
    assert summary["type"] == "reveal"


def test_cli_refusal_exits_one_and_names_the_code(tmp_path: Path, capsys):
    path = write(tmp_path, receipt_for(commit_body()))
    target = tmp_path / "late-store"
    Store.open(target).save_question(QUESTION)
    code, out = _run_mechanism(
        capsys,
        [
            "--data", str(target), "--now", "2026-12-07T09:00:00Z",
            "submit", "--file", str(path),
        ],
    )
    assert code == 1, out
    assert out["ok"] is False
    assert out["code"] == "too_late"


# --- the commit preimage domain must be the one a reveal recomputes --------


def test_a_commit_preimage_with_another_domain_is_refused(store: Store):
    body = commit_body()
    preimage = preimage_for(body)
    preimage["domain"] = "taotell.commit.v1"
    body["commit"] = digest(preimage)
    receipt = receipt_for(body, preimage=preimage)
    with pytest.raises(ReceiptError) as caught:
        submit(store, receipt)
    assert caught.value.code == "preimage_mismatch"
    assert "taotell.commit.v2" in caught.value.message
    assert store.records.records(QUESTION["id"]) == []
