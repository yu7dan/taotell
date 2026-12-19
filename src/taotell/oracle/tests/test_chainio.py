"""Chain I/O helpers that need no chain: key decoding, row parsing, admission."""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from taotell.oracle import chainio, sheet

ALICE = "5GrwvaEF5zXb26Fz9rcQpDWS57CtERHpNehXCPcNoHGKutQY"
ALICE_KEY = bytes.fromhex("d43593c715fdd31c61141abd04a99fd6822c8558854ccde39a5684e7a56da27d")
BOB = "5FHneW46xGXgs5mUiveU4sbTyGBzmstUspZC92UhjJM694ty"
BOB_KEY = bytes.fromhex("8eaf04151687736326c9fea17e25fc5287613693c912909cb226aa4794f26a48")


def test_public_key_of_decodes_and_checks_the_checksum():
    assert chainio.public_key_of(ALICE) == ALICE_KEY
    assert chainio.public_key_of(BOB) == BOB_KEY
    with pytest.raises(ValueError):
        chainio.public_key_of(ALICE[:-1] + ("a" if ALICE[-1] != "a" else "b"))


def test_compact_length_matches_scale():
    assert chainio._compact_length(1) == b"\x04"
    assert chainio._compact_length(63) == b"\xfc"
    assert chainio._compact_length(64) == b"\x01\x01"
    assert chainio._compact_length(307) == b"\xcd\x04"


def _row(block, encrypted, reveal_round):
    return SimpleNamespace(
        block=block,
        fields=[{"TimelockEncrypted": {"encrypted": encrypted, "reveal_round": reveal_round}}],
    )


def test_sealed_from_rows_reads_hex_and_skips_plain_commitments():
    rows = {
        ALICE: _row(10, "0x0102ff", 77),
        BOB: SimpleNamespace(block=11, fields=[{"Raw4": b"abcd"}]),
        "empty": SimpleNamespace(block=12, fields=[]),
    }
    sealed = chainio.sealed_from_rows(rows)
    assert list(sealed) == [ALICE]
    assert sealed[ALICE].ciphertext == b"\x01\x02\xff"
    assert sealed[ALICE].commit_block == 10 and sealed[ALICE].reveal_round == 77


def test_admit_binds_round_hotkey_and_length(monkeypatch):
    payloads = {
        b"alice": sheet.encode(5, ALICE_KEY, [100, 120, 0]),
        b"replay": sheet.encode(5, ALICE_KEY, [100, 120, 0]),  # Bob replays Alice's bytes
        b"stale": sheet.encode(4, ALICE_KEY, [100, 120, 0]),
        b"garbage": b"not a sheet",
    }

    def fake_open(ciphertext, reveal_round, signature):
        if ciphertext == b"broken":
            raise ValueError("bad ciphertext")
        return payloads[ciphertext]

    monkeypatch.setattr(chainio, "open_sealed", fake_open)
    sealed = {
        ALICE: chainio.Sealed(ALICE, 10, 77, b"alice"),
        BOB: chainio.Sealed(BOB, 11, 77, b"replay"),
        "unregistered": chainio.Sealed("unregistered", 11, 77, b"alice"),
        "other-round": chainio.Sealed("other-round", 9, 76, b"alice"),
    }
    sheets, rejected = chainio.admit(
        sealed,
        reveal_round=77,
        round_index=5,
        questions=3,
        drand_signature_hex="00",
        public_keys={ALICE: ALICE_KEY, BOB: BOB_KEY},
    )
    assert list(sheets) == [ALICE]
    assert sheets[ALICE].values == (100, 120, 0)
    assert rejected == {
        BOB: "sheet was sealed for a different hotkey",
        "unregistered": "hotkey is not registered on the subnet",
    }

    for ciphertext, reason in ((b"stale", "round"), (b"garbage", "not a TaoTell sheet"), (b"broken", "does not open")):
        _, rejected = chainio.admit(
            {ALICE: chainio.Sealed(ALICE, 10, 77, ciphertext)},
            reveal_round=77,
            round_index=5,
            questions=3,
            drand_signature_hex="00",
            public_keys={ALICE: ALICE_KEY},
        )
        assert reason in rejected[ALICE]
