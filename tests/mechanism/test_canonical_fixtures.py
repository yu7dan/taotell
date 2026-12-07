"""The canonical fixtures are the contract between Python and the site.

``site/tests/canonical.test.ts`` reproduces these files byte for byte. This test
fails when the committed files drift from :mod:`canonical_fixtures`, so the
browser can never sign bytes the CLI would hash differently.
"""

from __future__ import annotations

import json

import canonical_fixtures as fixtures

from taotell.subnet.canonical import canonical_json, digest, sha256_hex


def _committed() -> dict[str, dict]:
    return {
        path.name.removesuffix(".json"): json.loads(path.read_text(encoding="utf-8"))
        for path in sorted(fixtures.FIXTURE_DIR.glob("*.json"))
    }


def test_fixture_set_matches_the_generator():
    committed = _committed()
    generated = {case["name"]: case for case in fixtures.cases()}
    assert set(committed) == set(generated), "run: uv run python tests/mechanism/canonical_fixtures.py"
    for name, case in generated.items():
        assert committed[name] == case, f"{name}.json is stale; regenerate the fixtures"


def test_every_fixture_pins_bytes_and_hash():
    for case in fixtures.cases():
        text = case["canonical_json"]
        assert canonical_json(case["value"]) == text, case["name"]
        assert text == text.strip(), case["name"]
        assert sha256_hex(text.encode("utf-8")) == case["sha256"], case["name"]


def test_no_insignificant_whitespace_and_sorted_keys():
    for case in fixtures.cases():
        assert ": " not in case["canonical_json"], case["name"]
        assert ", " not in case["canonical_json"], case["name"]
        if isinstance(case["value"], dict) and len(case["value"]) > 1:
            keys = list(case["value"])
            assert keys != sorted(keys) or all(
                case["canonical_json"].index(json.dumps(key, ensure_ascii=False))
                < case["canonical_json"].index(json.dumps(other, ensure_ascii=False))
                for key, other in zip(sorted(keys), sorted(keys)[1:])
            ), case["name"]


def test_record_fixtures_are_the_bytes_the_mechanism_signs():
    cases = {case["name"]: case for case in fixtures.cases()}
    preimage = cases["commit-preimage"]
    commit = cases["commit-record-body"]["value"]
    body = {key: value for key, value in commit.items() if key != "id"}
    assert digest(body) == commit["id"]
    assert cases["commit-record-body"]["sha256"] == sha256_hex(
        canonical_json(commit).encode("utf-8")
    )
    assert commit["commit"] == preimage["sha256"]
    assert commit["created_at"] == fixtures.CREATED_AT
    assert commit["submission_id"] == fixtures.SUBMISSION_ID

    reveal = cases["reveal-record-body"]["value"]
    reveal_body = {key: value for key, value in reveal.items() if key != "id"}
    assert digest(reveal_body) == reveal["id"]
    assert reveal["nonce"] == fixtures.NONCE
    assert reveal["submission_id"] == commit["submission_id"]
