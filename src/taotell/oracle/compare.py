"""Compare two validators' bundles file by file.

Every shared file in a bundle is canonical JSON written from pinned chain
reads (see ``store.py``), so two validators that followed the same season
through the same schedule must hold byte-identical files. Comparing two
bundles is comparing hashes; nothing is re-derived here.

Operator-local state — the operator's own miner submissions (``miners/``) and
the validator's weight bookkeeping (``validator/``) — is never shared and is
ignored on both sides.

    taotell oracle compare --data <first> --other <second>
"""

from __future__ import annotations

from pathlib import Path

from taotell.oracle import engine
from taotell.oracle.store import Bundle

LOCAL = ("miners/", "validator/")


def _kind(relative: str) -> str:
    if relative == "config.json":
        return "config"
    head, _, rest = relative.partition("/")
    if head == "sections":
        return "section"
    if head == "epochs":
        return "epoch"
    if head == "rounds":
        name = rest.rpartition("/")[2]
        if name.startswith("resolution-"):
            return "resolution"
        return name.removesuffix(".json")
    return head


def _files(bundle: Bundle) -> dict[str, str]:
    """{relative path: sha256 hex} of every shared file in a bundle."""
    if not bundle.root.is_dir():
        return {}
    found: dict[str, str] = {}
    for path in sorted(bundle.root.rglob("*")):
        relative = path.relative_to(bundle.root).as_posix()
        if not path.is_file() or path.name.startswith("."):
            continue
        if any(relative.startswith(prefix) for prefix in LOCAL):
            continue
        digest = bundle.file_digest(relative)
        if digest is not None:
            found[relative] = digest
    return found


def compare_bundles(first: Bundle, second: Bundle) -> dict:
    """Compare every shared file of two bundles and the latest epoch vector."""
    left = _files(first)
    right = _files(second)
    compared: dict[str, int] = {}
    different: list[str] = []
    for relative, digest in left.items():
        if relative not in right:
            continue
        kind = _kind(relative)
        compared[kind] = compared.get(kind, 0) + 1
        if right[relative] != digest:
            different.append(relative)
    only_first = sorted(set(left) - set(right))
    only_second = sorted(set(right) - set(left))
    latest = []
    for bundle in (first, second):
        epoch = bundle.latest_epoch()
        latest.append(
            None
            if epoch is None
            else {
                "batch_time": epoch["batch_time"],
                "inputs_digest": epoch["inputs_digest"],
                "weights_u16": engine.weights_u16(epoch),
            }
        )
    same = latest[0] == latest[1]
    return {
        "ok": not different and not only_first and not only_second and same,
        "compared": dict(sorted(compared.items())),
        "compared_total": sum(compared.values()),
        "different": different,
        "only_first": only_first,
        "only_second": only_second,
        "latest_epoch": {"first": latest[0], "second": latest[1], "same": same},
        "first": str(Path(first.root)),
        "second": str(Path(second.root)),
    }
