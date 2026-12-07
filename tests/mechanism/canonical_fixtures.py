"""Canonical payload fixtures shared by the Python mechanism and the site.

Every payload the miner console signs is produced by
``taotell.subnet.canonical``. The site has its own TypeScript encoder
(``site/lib/canonical.ts``) because the browser cannot run Python, so the two
implementations are pinned to these files: each fixture carries a value, the
exact canonical JSON text, and its ``sha256:`` digest. The Python test
``tests/mechanism/test_canonical_fixtures.py`` regenerates them and the
TypeScript test ``site/tests/canonical.test.ts`` reproduces them byte for byte.

The record-body fixtures are built by the real ``build_commit`` /
``build_reveal`` functions with a fixed clock, nonce and submission id, so the
bytes in the browser test are the bytes the mechanism would sign. Regenerate
with::

    uv run python tests/mechanism/canonical_fixtures.py
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT / "src") not in sys.path:  # allow `python tests/mechanism/canonical_fixtures.py`
    sys.path.insert(0, str(ROOT / "src"))

from taotell.subnet.canonical import canonical_json, parse_utc, sha256_hex
from taotell.subnet.protocol import (
    build_commit,
    build_reveal,
    commit_preimage,
)

FIXTURE_DIR = ROOT / "tests" / "fixtures" / "canonical"

# Public development keys and fixed values: the fixtures must be reproducible,
# so no random nonce or submission id is allowed here.
HOTKEY = "5GrwvaEF5zXb26Fz9rcQpDWS57CtERHpNehXCPcNoHGKutQY"  # //Alice, sr25519
QUESTION_ID = "sn64-uids-250-20261205"
CHAIN_ID = "mainnet"
NONCE = "9f2c" + "0" * 60
SUBMISSION_ID = "1b4e28ba2f3d46c8a07e5b93d61c0f4a"
CREATED_AT = "2026-12-05T22:10:00Z"
REASON = 'netuid 64 "growth" looks steady — 250 UIDs at block 9,658,889'

QUESTION = {
    "id": QUESTION_ID,
    "schema": 2,
    "opens_at": "2026-12-05T21:00:00Z",
    "closes_at": "2026-12-05T22:40:00Z",
    "reveal_ends_at": "2026-12-05T22:44:00Z",
    "resolves_at": "2026-12-05T22:48:00Z",
    "chain_id": CHAIN_ID,
}


def _record_body(record: dict[str, Any]) -> dict[str, Any]:
    """The body that is signed: the record without ``signature``, id included."""
    return {key: value for key, value in record.items() if key != "signature"}


def _case(name: str, note: str, value: Any, **extra: Any) -> dict[str, Any]:
    text = canonical_json(value)
    case = {
        "name": name,
        "note": note,
        "value": value,
        "canonical_json": text,
        "sha256": sha256_hex(text.encode("utf-8")),
    }
    case.update(extra)
    return case


def _commit_record() -> dict[str, Any]:
    from bittensor.keyfiles import Keypair

    return build_commit(
        question=QUESTION,
        miner_hotkey=HOTKEY,
        probability_bp=7200,
        reason=REASON,
        nonce=NONCE,
        created_at=parse_utc(CREATED_AT),
        version=1,
        replaces_id=None,
        submission_id=SUBMISSION_ID,
        keypair=Keypair.create_from_uri("//Alice"),
        anchor="validator_log",
        tx_hash=None,
    )


def _reveal_record(commit_record: dict[str, Any]) -> dict[str, Any]:
    from bittensor.keyfiles import Keypair

    return build_reveal(
        commit_record=commit_record,
        probability_bp=7200,
        reason=REASON,
        nonce=NONCE,
        created_at=parse_utc("2026-12-05T22:41:00Z"),
        miner_hotkey=HOTKEY,
        keypair=Keypair.create_from_uri("//Alice"),
    )


def cases() -> list[dict[str, Any]]:
    """The fixture set, in a stable order. One entry per committed file."""
    commit_record = _commit_record()
    reveal_record = _reveal_record(commit_record)
    commit_body = _record_body(commit_record)
    reveal_body = _record_body(reveal_record)
    preimage = commit_preimage(
        chain_id=CHAIN_ID,
        question_id=QUESTION_ID,
        miner_hotkey=HOTKEY,
        probability_bp=7200,
        reason=REASON,
        nonce=NONCE,
    )
    return [
        _case(
            "commit-preimage",
            "Commit preimage: the seven fields whose canonical hash is the commit.",
            preimage,
        ),
        _case(
            "commit-record-body",
            "Signed body of a contract v2 commit record (id included, signature excluded).",
            commit_body,
            builder={
                "questionId": QUESTION_ID,
                "submissionId": SUBMISSION_ID,
                "version": 1,
                "replacesId": None,
                "minerHotkey": HOTKEY,
                "chainId": CHAIN_ID,
                "txHash": None,
                "anchor": "validator_log",
                "probabilityBp": 7200,
                "reason": REASON,
                "nonce": NONCE,
                "createdAt": CREATED_AT,
            },
        ),
        _case(
            "reveal-record-body",
            "Signed body of a contract v2 reveal record (id included, signature excluded).",
            reveal_body,
            builder={
                "questionId": QUESTION_ID,
                "submissionId": SUBMISSION_ID,
                "minerHotkey": HOTKEY,
                "probabilityBp": 7200,
                "reason": REASON,
                "nonce": NONCE,
                "createdAt": "2026-12-05T22:41:00Z",
            },
        ),
        _case(
            "unicode-nfc",
            "NFD input is hashed as NFC; emoji and combining marks must survive encoding.",
            {
                "reason": "cafe\u0301 au lait · 4 % 📈 · Ω ≈ 0.72",
                "miner_hotkey": HOTKEY,
                "note": "e\u0301te\u0301 is written decomposed on purpose",
                "nested": {"a\u030a": "A\u030a", "emoji": "🎯"},
            },
        ),
        _case(
            "key-order",
            "Keys sort by code point, not UTF-16 code unit: U+FF5E < U+1F600.",
            {
                "\uff5e": 1,
                "😀": 2,
                "Z": 3,
                "a": 4,
                "\u00e9": 5,
                "E": 6,
                "aa": 7,
                "a-": 8,
                "": 9,
                "0": 10,
            },
        ),
        _case(
            "numbers-and-nulls",
            "Integers only, nulls stay null, arrays keep order, empty containers stay empty.",
            {
                "probability_bp": 0,
                "tiny": 1,
                "max_int": 9007199254740991,
                "negative": -7200,
                "flag_true": True,
                "flag_false": False,
                "tx_hash": None,
                "replaces_id": None,
                "versions": [1, 2, 3],
                "empty_list": [],
                "empty_object": {},
                "nested": {"deep": [[], {}, [0]]},
            },
        ),
        _case(
            "escapes",
            "Quotes, backslash, control characters, DEL and U+2028 escape exactly as Python does.",
            {
                "quote": 'say "hi"',
                "backslash": "C:\\wallet\\hotkey",
                "tab": "a\tb",
                "newline": "line1\nline2",
                "carriage": "\r",
                "control": "\u0001\u001f",
                "delete": "\u007f",
                "separator": "ls\u2028ps",
                "slash": "</script>",
            },
        ),
    ]


def write_fixtures(directory: Path = FIXTURE_DIR) -> list[Path]:
    directory.mkdir(parents=True, exist_ok=True)
    written = []
    for case in cases():
        path = directory / f"{case['name']}.json"
        path.write_text(
            json.dumps(case, indent=2, sort_keys=True, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )
        written.append(path)
    return written


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    directory = Path(argv[0]) if argv else FIXTURE_DIR
    for path in write_fixtures(directory):
        print(f"wrote {path.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
