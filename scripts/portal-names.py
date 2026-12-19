"""Write the subnet names the site shows: {netuid: name}, read from chain identity.

    python scripts/portal-names.py portal/public/data/names.json [--network finney]

Names are display only. Nothing in a question, an outcome or a score depends on
them, so they live next to the read model rather than in the evidence bundle.
"""

from __future__ import annotations

import argparse
import asyncio
import json
from pathlib import Path


def _text(value: object) -> str | None:
    if value is None:
        return None
    if isinstance(value, str):
        return value
    if isinstance(value, (bytes, bytearray)):
        return bytes(value).decode("utf8", "replace")
    if isinstance(value, (list, tuple)):
        inner = value[0] if value and isinstance(value[0], (list, tuple)) else value
        try:
            return bytes(inner).decode("utf8", "replace")
        except (TypeError, ValueError):
            return None
    return str(value)


async def names(network: str) -> dict[str, str]:
    import bittensor as bt
    from bittensor._generated import storage as st

    client = await bt.Subtensor(network=network)
    head = await client.finalized_block()
    number = head if isinstance(head, int) else (head.get("number") if isinstance(head, dict) else getattr(head, "number", head))
    view = await client.at(int(number))
    out: dict[str, str] = {}
    for key, value in await view.query_map(st.SubtensorModule.SubnetIdentitiesV3):
        raw = getattr(value, "value", value)
        name = raw.get("subnet_name") if isinstance(raw, dict) else getattr(raw, "subnet_name", None)
        text = (_text(name) or "").strip()
        netuid = key[0] if isinstance(key, (list, tuple)) else key
        if text:
            out[str(int(netuid))] = text[:40]
    return dict(sorted(out.items(), key=lambda item: int(item[0])))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("out", type=Path)
    parser.add_argument("--network", default="finney")
    args = parser.parse_args()
    table = asyncio.run(names(args.network))
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(table, ensure_ascii=False, indent=1, sort_keys=False) + "\n")
    print(f"{len(table)} subnet names -> {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
