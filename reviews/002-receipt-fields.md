# 002 — Receipt fields on the normalized submission, and the exporter follow-up

Status: dataset fix landed on this branch; exporter follow-up verified and deferred
to the M2 follow-up, per coordinator instruction · 2026-12-07 · branch
`data-integrity`

## What changed in this branch

`src/taotell/api/dataset.py`:

- `normalize_submission()` now carries `submission_id` (commit handle, contract
  §2) and `nonce` (reveal secret, contract §3). A commit without a reveal keeps
  the handle and reports `nonce: null`; no nonce is derived from the commit.
- `_build_submissions()` copies the reveal's `nonce` (and keeps the commit's
  `submission_id`) onto the merged row, so the normalized row no longer loses
  the receipt fields the raw records held.
- `resolution_rank()` fixes the G1/reader bug: a finalize record reuses the
  proposal's `proposed_at`, so ordering resolutions by time selected the
  *proposed* record. Status now ranks before time (see
  `docs/evidence/g1.md`, audit note).

Tests: `tests/product/test_dataset.py` adds
`test_normalized_submission_keeps_receipt_fields` (fails on the old behaviour
with `KeyError: 'submission_id'`), plus two resolution-selection tests.

## The exporter follow-up (site-v2 only)

`src/taotell/api/export.py` does not exist on `main` (it lands with the
`site-v2` M1 commit `b64b462`), so the exporter change cannot be committed on
this branch. It was verified in a scratch worktree of `site-v2` with this
branch's `dataset.py` copied in: `_raw_records()` can be deleted and
`sample_settlement()` can read `dataset.forecasts()` instead. With the diff
below applied, `uv run pytest tests/product/test_export_json.py
tests/product/test_site_export.py -q` gives **22 passed, 5 skipped** (the same
as before the simplification) and `ruff` is clean.

Apply this on top of the `site-v2` merge:

```diff
--- a/src/taotell/api/export.py
+++ b/src/taotell/api/export.py
@@
-def _raw_records(dataset: Dataset, question_id: str, record_type: str) -> list[dict[str, Any]]:
-    """Signed records of one type for a question, exactly as stored (nonce included)."""
-    return [
-        record
-        for record in dataset.records.get(question_id, [])
-        if record.get("type") == record_type
-    ]
-
-
 def sample_settlement(sample_data: Path | None, warnings: list[str] | None = None) -> dict[str, Any] | None:
@@
         "commits": [
             {
-                "miner_hotkey": record.get("miner_hotkey"),
-                "submission_id": record.get("submission_id"),
-                "commit": record.get("commit"),
-                "committed_at": record.get("created_at"),
-                "version": record.get("version"),
+                "miner_hotkey": row["miner_hotkey"],
+                "submission_id": row["submission_id"],
+                "commit": row["commit"],
+                "committed_at": row["committed_at"],
+                "version": row["version"],
             }
-            for record in sorted(_raw_records(dataset, settled["question_id"], "commit"), key=lambda r: str(r.get("created_at")))
+            for row in sorted(
+                dataset.forecasts(settled["question_id"]),
+                key=lambda row: str(row.get("committed_at") or ""),
+            )
         ],
         "reveals": [
             {
-                "miner_hotkey": record.get("miner_hotkey"),
-                "probability_bp": record.get("probability_bp"),
-                "probability": (
-                    record["probability_bp"] / 10_000
-                    if isinstance(record.get("probability_bp"), int)
-                    else None
-                ),
-                "submission_id": record.get("submission_id"),
-                "nonce": record.get("nonce"),
-                "reason": record.get("reason"),
-                "revealed_at": record.get("created_at"),
+                "miner_hotkey": row["miner_hotkey"],
+                "probability_bp": row["probability_bp"],
+                "probability": row["probability"],
+                "submission_id": row["submission_id"],
+                "nonce": row["nonce"],
+                "reason": (row.get("raw") or {}).get("reason"),
+                "revealed_at": row["revealed_at"],
             }
-            for record in sorted(_raw_records(dataset, settled["question_id"], "reveal"), key=lambda r: str(r.get("created_at")))
+            for row in sorted(
+                dataset.forecasts(settled["question_id"]),
+                key=lambda row: str(row.get("revealed_at") or ""),
+            )
+            if row.get("revealed_at")
         ],
```

One side effect to expect after the merge: `sample_settlement()` now reports
`status: "finalized"` for the G1 run (it reported `"proposed"` because of the
reader bug). The sample's commit/reveal rows are unchanged: `submission_id`,
`nonce`, `commit`, timestamps and `reason` are the same values.
