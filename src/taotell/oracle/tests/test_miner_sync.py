"""A miner on another machine follows the season through the published bundle."""

from __future__ import annotations

import io
import tarfile
from pathlib import Path

from taotell.oracle.miner import sync_bundle


def _archive(path: Path, files: dict[str, bytes]) -> str:
    with tarfile.open(path, "w:gz") as archive:
        for name, content in files.items():
            info = tarfile.TarInfo(name)
            info.size = len(content)
            archive.addfile(info, io.BytesIO(content))
    return path.as_uri()


def test_sync_writes_the_bundle_and_nothing_else(tmp_path: Path) -> None:
    data = tmp_path / "data"
    receipt = data / "oracle" / "miners" / "5Mine" / "00000.json"
    receipt.parent.mkdir(parents=True)
    receipt.write_text("mine")
    url = _archive(
        tmp_path / "bundle.tar.gz",
        {
            "oracle/config.json": b"{}",
            "oracle/rounds/00000/round.json": b'{"index":0}',
            "oracle/miners/5Mine/00000.json": b"overwritten",
            "oracle/validator/weights.json": b"{}",
            "oracle/../escape.json": b"x",
            "elsewhere/file.json": b"x",
        },
    )
    assert sync_bundle(url, data) == 2
    assert (data / "oracle" / "rounds" / "00000" / "round.json").read_bytes() == b'{"index":0}'
    assert receipt.read_text() == "mine"
    assert not (data / "oracle" / "validator").exists()
    assert not (data / "escape.json").exists() and not (data / "elsewhere").exists()


def test_sync_leaves_unchanged_files_alone(tmp_path: Path) -> None:
    data = tmp_path / "data"
    url = _archive(tmp_path / "bundle.tar.gz", {"oracle/config.json": b"{}", "oracle/rounds/00000/round.json": b"a"})
    assert sync_bundle(url, data) == 2
    assert sync_bundle(url, data) == 0
    url = _archive(tmp_path / "bundle.tar.gz", {"oracle/config.json": b"{}", "oracle/rounds/00000/round.json": b"a", "oracle/rounds/00001/round.json": b"b"})
    assert sync_bundle(url, data) == 1
