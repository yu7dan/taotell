#!/usr/bin/env python3
"""Export compact live telemetry for the /evidence Evidence Room page.

Writes ``evidence-live.json`` into the portal's live data directory on every
publish so the Evidence Room stays 100% live as new rounds and epochs land.

Usage:
    python3 scripts/portal-evidence-live.py <tt_data_dir> <live_out_dir>
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

METRIC_SHORT = {
    "moving_price": "mp",
    "tao_in_emission": "em",
    "tao_reserve": "tr",
    "pool_price": "pp",
}

KNOWN_EXTERNAL_META = {
    "5Fh8AWLuhBZ1573XzDoBrvxswuMowd7aJyA8k15EBM9H9TTQ": {
        "os": "Native Windows 11 · plugin:strategy_regime.py",
        "reg": "8765330-0007",
        "verify": "recompute ok · 0 diff (cross-OS)",
    },
    "5DFi1BeaLhfA1NbuxdHsThHwQ1PgsdmJf31KgMekzovNccKD": {
        "os": "Windows 11 / WSL1 · generalist (faucet-funded)",
        "reg": "8765223-0007",
        "verify": "recompute 14s · 0 diff (cross-OS)",
    },
    "5GvYmSuiHW5DMwJoLEaYMcQRBDCvTUBW29YYoGcpivZwzj4d": {
        "os": "Clean-checkout bundle-sync continuous node",
        "reg": "UID 12",
        "verify": "continuous bundle sync",
    },
}


def build_evidence_live(tt_data: Path, live_out: Path) -> dict:
    oracle = tt_data / "oracle"
    summary_path = live_out / "summary.json"
    summary = json.loads(summary_path.read_text(encoding="utf-8"))
    miner_by_hk = {m["hotkey"]: m for m in summary.get("miners", [])}
    history_meta = summary.get("history", [])

    # 1. Per-epoch sequential walk across scored epochs (latest 120 kept compact)
    epoch_files = sorted((oracle / "epochs").glob("*.json"))
    walk_history = []
    start_offset = max(0, len(epoch_files) - 120)
    for idx in range(start_offset, len(epoch_files)):
        ep = json.loads(epoch_files[idx].read_text(encoding="utf-8"))
        miners_map = ep.get("miners", {})
        weights = ep.get("weights_bp", {})
        rows = []
        for hk, m in miners_map.items():
            meta = miner_by_hk.get(hk, {})
            uid = meta.get("uid")
            if uid == 0:
                continue
            label = meta.get("label") or hk[:8]
            role = (meta.get("role") or "").lower()
            kind = "adversary" if "adversary" in role else ("outside" if ("outside" in role or not role) else "honest")
            ref_b = m.get("reference_brier_sum") or 0
            sk_pct = round((m.get("skill_sum", 0) / ref_b) * 100.0, 2) if ref_b > 0 else 0.0
            rows.append(
                {
                    "uid": uid,
                    "name": label,
                    "kind": kind,
                    "eligible": bool(m.get("eligible")),
                    "rank": m.get("rank") or 0,
                    "weight_bp": weights.get(hk, 0),
                    "skill_pct": sk_pct,
                    "answered": m.get("answered", 0),
                    "reason": m.get("reason", ""),
                }
            )
        rows.sort(
            key=lambda r: (
                0 if r["weight_bp"] > 0 else (1 if r["eligible"] else (2 if r["kind"] == "outside" else (3 if r["kind"] == "honest" else 4))),
                -r["weight_bp"],
                r["rank"] if r["rank"] > 0 else 999,
                -r["skill_pct"],
                r["uid"] if r["uid"] is not None else 999,
            )
        )
        # Keep paid miners + key informative rows so payload stays lightweight
        kept = []
        seen = set()
        for r in rows:
            if (
                r["weight_bp"] > 0
                or r["kind"] == "outside"
                or r["name"] in ("jitter", "clone", "coin", "replay", "late")
            ) and r["name"] not in seen:
                seen.add(r["name"])
                kept.append(r)
        batch_iso = history_meta[idx]["batch"] if idx < len(history_meta) else ""
        walk_history.append(
            {
                "batches": ep.get("batches", idx + 1),
                "batch": batch_iso,
                "questions": ep.get("questions", 0),
                "skill_bp": ep.get("skill_bp", 0),
                "burn_bp": ep.get("burn_bp", 0),
                "inputs": ep.get("inputs", 0),
                "digest": ep.get("inputs_digest", ""),
                "rows": kept[:12],
            }
        )

    # 2. Pick latest fully 24h-resolved round that contains an independent third-party external seal
    ext_hks = [
        hk
        for hk, m in miner_by_hk.items()
        if ("outside" in (m.get("role") or "").lower() or not m.get("role")) and m.get("uid") not in (0, 12)
    ]
    round_dirs = sorted((oracle / "rounds").iterdir(), reverse=True)
    chosen_dir = None
    chosen_ext_hk = None
    fallback_dir = None
    for rdir in round_dirs:
        if not rdir.is_dir():
            continue
        if not (rdir / "resolution-24h.json").is_file() or not (rdir / "sheets.json").is_file():
            continue
        sh = json.loads((rdir / "sheets.json").read_text(encoding="utf-8")).get("sheets", {})
        if not sh:
            continue
        if fallback_dir is None:
            fallback_dir = rdir
        for ehk in ext_hks:
            if ehk in sh:
                chosen_dir = rdir
                chosen_ext_hk = ehk
                break
        if chosen_dir is not None:
            break

    sheet_round = None
    target_dir = chosen_dir or fallback_dir
    if target_dir is not None:
        rdoc = json.loads((target_dir / "round.json").read_text(encoding="utf-8"))
        shdoc = json.loads((target_dir / "sheets.json").read_text(encoding="utf-8"))
        sdoc = json.loads((target_dir / "sealed.json").read_text(encoding="utf-8"))
        outcomes = {}
        for rn in ("resolution-06h.json", "resolution-24h.json"):
            rp = target_dir / rn
            if rp.is_file():
                outcomes.update(json.loads(rp.read_text(encoding="utf-8")).get("outcomes", {}))
        qs = rdoc.get("questions", [])
        q_compact = [
            [
                q["netuid"],
                METRIC_SHORT.get(q["metric"], q["metric"]),
                q["horizon"] // 3600,
                q["rung"],
                q["reference_bp"],
                outcomes.get(q["id"], -1),
            ]
            for q in qs
        ]
        hk_by_label = {(m.get("label") or ""): hk for hk, m in miner_by_hk.items()}
        showcase: list[tuple[str, str]] = []
        for lbl in ("trend",):
            if lbl in hk_by_label:
                showcase.append((lbl, hk_by_label[lbl]))
        if chosen_ext_hk:
            ext_lbl = miner_by_hk.get(chosen_ext_hk, {}).get("label") or chosen_ext_hk[:8]
            showcase.append((ext_lbl, chosen_ext_hk))
        for lbl in ("jitter", "coin", "replay"):
            if lbl in hk_by_label:
                showcase.append((lbl, hk_by_label[lbl]))

        miners_sheets = {}
        for name, hk in showcase:
            meta = miner_by_hk.get(hk, {})
            seal_info = sdoc.get("sealed", {}).get(hk, {})
            rej = shdoc.get("rejected", {}).get(hk)
            ans = shdoc.get("sheets", {}).get(hk)
            b_sum = r_sum = 0.0
            hits = total = 0
            if ans:
                for qi, q in enumerate(qs):
                    y = outcomes.get(q["id"])
                    if y is None or qi >= len(ans) or ans[qi] == 0:
                        continue
                    p = ans[qi] / 200.0
                    pr = q["reference_bp"] / 10000.0
                    b_sum += (p - y) ** 2
                    r_sum += (pr - y) ** 2
                    if (p >= 0.5 and y == 1) or (p < 0.5 and y == 0):
                        hits += 1
                    total += 1
            miners_sheets[name] = {
                "uid": meta.get("uid"),
                "hk": hk,
                "role": meta.get("role", ""),
                "commit_block": seal_info.get("commit_block"),
                "cipher_hex": (seal_info.get("ciphertext") or "")[:96],
                "rejected": rej,
                "answers": ans,
                "brier": round(b_sum / total, 4) if total else None,
                "ref_brier": round(r_sum / total, 4) if total else None,
                "skill_pct": round((1.0 - b_sum / r_sum) * 100.0, 2) if r_sum > 0 else None,
                "hit_rate": round(hits / total * 100.0, 1) if total else None,
                "weight_bp": meta.get("weight_bp", 0),
            }
        sheet_round = {
            "r": rdoc["index"],
            "opens_at": rdoc.get("opens_at", ""),
            "reveal_round": rdoc.get("reveal_round"),
            "note": (
                "Latest 24h-resolved round with independent external seal"
                if chosen_ext_hk
                else "Latest 24h-resolved live round"
            ),
            "order": [name for name, _ in showcase],
            "questions": q_compact,
            "miners": miners_sheets,
        }

    # 3. External & bundle-sync nodes live dossier
    latest_ep = json.loads(epoch_files[-1].read_text(encoding="utf-8")) if epoch_files else {}
    ext_cards = []
    for m in summary.get("miners", []):
        role = m.get("role") or ""
        if m.get("uid") == 0:
            continue
        if not role or "outside" in role.lower():
            hk = m["hotkey"]
            em = (latest_ep.get("miners") or {}).get(hk) or {}
            ref_b = em.get("reference_brier_sum") or 0
            sk = round(em.get("skill_sum", 0) / ref_b * 100.0, 2) if ref_b > 0 else None
            extra = KNOWN_EXTERNAL_META.get(
                hk,
                {
                    "os": role or "Independent external miner",
                    "reg": f"UID {m.get('uid')}",
                    "verify": "bundle-synced on NetUID 674",
                },
            )
            ext_cards.append(
                {
                    "uid": m.get("uid"),
                    "label": m.get("label") or hk[:10],
                    "hk": hk,
                    "admitted": m.get("admitted", 0),
                    "answered": em.get("answered", 0),
                    "skill_pct": sk,
                    "weight_bp": m.get("weight_bp", 0),
                    "os": extra["os"],
                    "reg": extra["reg"],
                    "verify": extra["verify"],
                }
            )
    ext_cards.sort(key=lambda c: (0 if c["uid"] in (13, 14) else 1, -(c["skill_pct"] or -999), c["uid"] or 999))

    # 4. Live adversaries summary
    live_adversaries = []
    for m in summary.get("miners", []):
        role = m.get("role") or ""
        if "adversary" in role.lower():
            hk = m["hotkey"]
            em = (latest_ep.get("miners") or {}).get(hk) or {}
            live_adversaries.append(
                {
                    "uid": m.get("uid"),
                    "name": m.get("label") or hk[:10],
                    "role": role,
                    "admitted": m.get("admitted", 0),
                    "rejected": m.get("rejected", 0),
                    "answered": em.get("answered", 0),
                    "eligible": bool(em.get("eligible")),
                    "reason": em.get("reason", ""),
                    "weight_bp": m.get("weight_bp", 0),
                }
            )
    live_adversaries.sort(key=lambda a: (0 if a["name"] == "jitter" else 1, a["uid"] or 99))

    return {
        "walk_history": walk_history,
        "sheet_round": sheet_round,
        "ext_cards": ext_cards,
        "live_adversaries": live_adversaries,
    }


def main() -> int:
    if len(sys.argv) != 3:
        raise SystemExit(f"usage: {sys.argv[0]} <tt_data_dir> <live_out_dir>")
    tt_data = Path(sys.argv[1])
    live_out = Path(sys.argv[2])
    payload = build_evidence_live(tt_data, live_out)
    dest = live_out / "evidence-live.json"
    dest.write_text(json.dumps(payload, separators=(",", ":")), encoding="utf-8")
    print(
        f"exported {dest} ({dest.stat().st_size:,} bytes; "
        f"epochs={len(payload['walk_history'])}, round={payload['sheet_round']['r'] if payload['sheet_round'] else None})"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
