#!/usr/bin/env python3
"""Stateful per-round Telegram broadcast for TaoTell Live Alerts.

Reads the live published /api/signals and summary.json, formats a crisp dTAO
round briefing, and posts it once per newly revealed round to the configured
public Telegram channel (TELEGRAM_CHANNEL_ID) using TELEGRAM_BOT_TOKEN.

Usage:
    # Preview the exact message for the current round without sending
    python3 scripts/telegram-broadcast.py --dry-run

    # Broadcast if the latest revealed round has not been posted yet
    python3 scripts/telegram-broadcast.py

    # Force-post the current round even if already recorded in state file
    python3 scripts/telegram-broadcast.py --force
"""

from __future__ import annotations

import argparse
import json
import os
import time
import urllib.request
from pathlib import Path

DEFAULT_API = "https://taotell-site.vercel.app"
DEFAULT_STATE = Path.home() / "Library/Application Support/TaoTell/oracle-s1/telegram-broadcast.json"
DEFAULT_ENV = Path.home() / ".config/taotell/telegram.env"


def load_env_file(path: Path) -> None:
    if not path.is_file():
        return
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, val = line.split("=", 1)
        os.environ.setdefault(key.strip(), val.strip().strip('"').strip("'"))


def fetch_json(url: str, timeout: float = 15.0) -> dict:
    req = urllib.request.Request(url, headers={"User-Agent": "taotell-broadcast/1.0", "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def format_broadcast(sig: dict, summary: dict) -> str:
    rnd = sig.get("round")
    ep = summary.get("epoch") or {}
    skill_pct = (ep.get("skill_bp", 0) / 100.0) if ep else 0.0
    burn_pct = (ep.get("burn_bp", 0) / 100.0) if ep else 0.0
    batches = ep.get("batches", 0)
    questions = ep.get("questions", 0)

    lines = [
        f"📡 TaoTell Live dTAO Briefing — Round {rnd} (NetUID {summary.get('netuid', 674)})",
        f"Oracle Skill: +{skill_pct:.2f}% · Burn to UID 0: {burn_pct:.1f}% ({questions:,} Qs / {batches} batches)",
        "",
        "1) 24h Moving-Price Downside Watch:",
    ]
    for item in (sig.get("deregistration_watch") or [])[:3]:
        drop08 = (item.get("p_drop_08sigma") or 0.0) * 100.0
        below = (item.get("p_below_open") or 0.0) * 100.0
        delta = item.get("delta_pts", 0.0)
        lines.append(f"• SN{item['netuid']}: {drop08:.1f}% (>0.8σ drop) · {below:.1f}% below open ({delta:+.1f} pts)")

    lines.append("")
    lines.append("2) Top Emission Yield Shifts (6h / 24h):")
    for item in (sig.get("emission_shifts") or [])[:3]:
        p = (item.get("p_at_or_above_open") or 0.0) * 100.0
        delta = item.get("delta_pts", 0.0)
        lines.append(f"• SN{item['netuid']} ({item['horizon_hours']}h): {item['direction']} {p:.1f}% ({delta:+.1f} pts)")

    lines.append("")
    lines.append("3) Pool TAO Reserve Flows (24h):")
    for item in (sig.get("reserve_flows") or [])[:2]:
        p = (item.get("p_at_or_above_open") or 0.0) * 100.0
        delta = item.get("delta_pts", 0.0)
        lines.append(f"• SN{item['netuid']}: {item['direction']} {p:.1f}% ({delta:+.1f} pts)")

    lines.extend(
        [
            "",
            "🔍 Radar: https://taotell-site.vercel.app/app/radar",
            "✅ Verify weights in browser: https://taotell-site.vercel.app/app/verify",
            "🤖 Query any subnet: @taotell_radar_bot",
        ]
    )
    return "\n".join(lines)


def post_telegram(token: str, chat_id: str, text: str) -> dict:
    body = json.dumps(
        {"chat_id": chat_id, "text": text, "disable_web_page_preview": True}
    ).encode("utf-8")
    req = urllib.request.Request(
        f"https://api.telegram.org/bot{token}/sendMessage",
        data=body,
        headers={"Content-Type": "application/json", "User-Agent": "taotell-broadcast/1.0"},
    )
    with urllib.request.urlopen(req, timeout=15.0) as resp:
        return json.loads(resp.read().decode("utf-8"))


def main() -> int:
    parser = argparse.ArgumentParser(description="Broadcast latest TaoTell round briefing to Telegram channel.")
    parser.add_argument("--api", default=DEFAULT_API)
    parser.add_argument("--state", type=Path, default=DEFAULT_STATE)
    parser.add_argument("--env-file", type=Path, default=DEFAULT_ENV)
    parser.add_argument("--dry-run", action="store_true", help="Print the formatted message without sending")
    parser.add_argument("--force", action="store_true", help="Send even if this round was already broadcast")
    args = parser.parse_args()

    load_env_file(args.env_file)
    sig = fetch_json(f"{args.api.rstrip('/')}/api/signals?source=live&limit=5")
    summary = fetch_json(f"{args.api.rstrip('/')}/data/live/summary.json")
    rnd = sig.get("round")
    if rnd is None:
        print("broadcast skipped: no live round available")
        return 0

    prev_round = None
    if args.state.is_file():
        try:
            prev_round = json.loads(args.state.read_text(encoding="utf-8")).get("last_round")
        except (OSError, ValueError):
            prev_round = None

    message = format_broadcast(sig, summary)
    if args.dry_run:
        print(message)
        return 0

    if not args.force and prev_round == rnd:
        return 0

    token = os.environ.get("TELEGRAM_BOT_TOKEN")
    channel_id = os.environ.get("TELEGRAM_CHANNEL_ID")
    if not token or not channel_id:
        print("broadcast skipped: TELEGRAM_BOT_TOKEN or TELEGRAM_CHANNEL_ID not configured")
        return 0

    result = post_telegram(token, channel_id, message)
    if not result.get("ok"):
        raise SystemExit(f"telegram sendMessage failed: {result}")

    args.state.parent.mkdir(parents=True, exist_ok=True)
    args.state.write_text(
        json.dumps(
            {
                "last_round": rnd,
                "channel_id": channel_id,
                "message_id": (result.get("result") or {}).get("message_id"),
                "sent_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            },
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    print(f"broadcast  telegram {channel_id} round {rnd}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
