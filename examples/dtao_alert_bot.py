"""Ready-to-run dTAO Risk & Yield Alert Bot consuming TaoTell's public /api/signals.

Zero external dependencies (Python stdlib only). Polls TaoTell's public signals
endpoint and prints or pushes (Telegram / Discord / JSON webhook) concise
alerts whenever a new 6-hour round unlocks.

Usage:
    # Print the latest dTAO signals once
    python3 examples/dtao_alert_bot.py --once

    # Push to a Telegram chat on every new round
    TELEGRAM_BOT_TOKEN=... TELEGRAM_CHAT_ID=... python3 examples/dtao_alert_bot.py

    # Push to a Discord or generic JSON webhook
    WEBHOOK_URL=https://discord.com/api/webhooks/... python3 examples/dtao_alert_bot.py --once
"""

from __future__ import annotations

import argparse
import json
import os
import time
import urllib.request

DEFAULT_URL = "https://taotell-site.vercel.app/api/signals?source=live&limit=5"


def fetch_signals(url: str, timeout: float = 15.0) -> dict:
    req = urllib.request.Request(url, headers={"User-Agent": "taotell-alert-bot/1.0"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def format_alert(data: dict) -> str:
    rnd = data.get("round")
    src = data.get("source", "live")
    lines = [f"TaoTell dTAO Radar — Round {rnd} ({src})", ""]
    lines.append("1. Deregistration / Moving-Price Downside Watch (24h):")
    for item in data.get("deregistration_watch", [])[:3]:
        drop08 = (item.get("p_drop_08sigma") or 0) * 100
        below = (item.get("p_below_open") or 0) * 100
        lines.append(
            f"  - SN{item['netuid']:>3d}: P(down >0.8σ)={drop08:.1f}% | P(below open)={below:.1f}% "
            f"(Δ {item['delta_pts']:+.1f} pts vs base rate)"
        )
    lines.append("")
    lines.append("2. Top Emission Yield Shifts (6h / 24h):")
    for item in data.get("emission_shifts", [])[:3]:
        p = item["p_at_or_above_open"] * 100
        lines.append(
            f"  - SN{item['netuid']:>3d} ({item['horizon_hours']}h): {item['direction']} "
            f"P(>= open)={p:.1f}% (Δ {item['delta_pts']:+.1f} pts vs base rate)"
        )
    lines.append("")
    lines.append("3. Top Pool TAO Reserve Flows (24h):")
    for item in data.get("reserve_flows", [])[:3]:
        p = item["p_at_or_above_open"] * 100
        lines.append(
            f"  - SN{item['netuid']:>3d}: {item['direction']} "
            f"P(>= open)={p:.1f}% (Δ {item['delta_pts']:+.1f} pts vs base rate)"
        )
    verify = (data.get("verify") or {}).get("how")
    if verify:
        lines.append(f"\nVerify weights in browser: {verify}")
    return "\n".join(lines)


def post_json(url: str, payload: dict) -> None:
    body = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(
        url, data=body, headers={"Content-Type": "application/json", "User-Agent": "taotell-alert-bot/1.0"}
    )
    with urllib.request.urlopen(req, timeout=15.0):
        pass


def dispatch(message: str, data: dict) -> None:
    print(message, flush=True)
    token = os.environ.get("TELEGRAM_BOT_TOKEN")
    chat_id = os.environ.get("TELEGRAM_CHAT_ID")
    if token and chat_id:
        post_json(f"https://api.telegram.org/bot{token}/sendMessage", {"chat_id": chat_id, "text": message})
    webhook = os.environ.get("WEBHOOK_URL")
    if webhook:
        payload = {"content": message} if "discord.com" in webhook else {"text": message, "signals": data}
        post_json(webhook, payload)


def main() -> int:
    parser = argparse.ArgumentParser(description="Poll TaoTell /api/signals and dispatch dTAO alerts.")
    parser.add_argument("--url", default=DEFAULT_URL)
    parser.add_argument("--interval", type=int, default=300, help="poll interval in seconds")
    parser.add_argument("--once", action="store_true", help="fetch once and exit")
    args = parser.parse_args()
    seen_round = None
    while True:
        try:
            data = fetch_signals(args.url)
            rnd = data.get("round")
            if rnd is not None and (args.once or rnd != seen_round):
                dispatch(format_alert(data), data)
                seen_round = rnd
        except (OSError, ValueError) as err:
            print(f"[taotell-alert-bot] error: {err}", flush=True)
        if args.once:
            return 0
        time.sleep(args.interval)


if __name__ == "__main__":
    raise SystemExit(main())
