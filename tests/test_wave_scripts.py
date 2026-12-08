"""Tests for the wave operations shell scripts.

These drive the real scripts as subprocesses: a stub command replaces the taotell
argv for the supervisor, and a bad chain endpoint forces the health check's
``--chain`` branch to fail.
"""

from __future__ import annotations

import json
import os
import shutil
import signal
import subprocess
import sys
import time
import uuid
from datetime import UTC, datetime
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
WAVE_RUN = ROOT / "scripts" / "wave-run.sh"
WAVE_STATUS = ROOT / "scripts" / "wave-status.sh"


def _write_heartbeat(data: Path, *, age_seconds: int = 0) -> None:
    runtime = data / "runtime"
    runtime.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(UTC).timestamp() - age_seconds
    iso = datetime.fromtimestamp(stamp, tz=UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
    (runtime / "validator.json").write_text(
        json.dumps(
            {
                "schema": 2,
                "ok": True,
                "network": "test",
                "netuid": 674,
                "validator_hotkey": "5TestHotkey",
                "updated_at": iso,
                "last_poll_at": iso,
                "head": {"chain_id": "test", "block_number": 1},
                "questions": {"total": 0, "open": 0, "pending": 0, "finalized": 0, "scored": 0},
                "price_waiting": [],
                "errors": [],
                "evidence_errors": [],
                "weights": {"pushed": False, "reason": "no eligible miner yet"},
            }
        ),
        encoding="utf-8",
    )


def _processes(marker: str) -> list[int]:
    result = subprocess.run(["pgrep", "-f", marker], capture_output=True, text=True, check=False)
    return [int(line) for line in result.stdout.split() if line.strip()]


def _wait_for(predicate, timeout: float = 8.0, interval: float = 0.2):
    deadline = time.time() + timeout
    while time.time() < deadline:
        if predicate():
            return True
        time.sleep(interval)
    return predicate()


def _kill_matching(marker: str) -> None:
    for pid in _processes(marker):
        try:
            os.kill(pid, signal.SIGKILL)
        except ProcessLookupError:
            pass


def test_wave_status_chain_error_exits_nonzero(tmp_path: Path) -> None:
    _write_heartbeat(tmp_path)
    result = subprocess.run(
        [
            "bash",
            str(WAVE_STATUS),
            "--data",
            str(tmp_path),
            "--max-age",
            "600",
            "--chain",
            "--network",
            "ws://127.0.0.1:1",
        ],
        capture_output=True,
        text=True,
        cwd=ROOT,
        timeout=120,
        check=False,
    )
    assert result.returncode == 1, (result.stdout, result.stderr)
    combined = result.stdout + result.stderr
    assert "chain" in combined.lower()
    assert "PROBLEMS" in result.stdout


def test_wave_status_healthy_offline_exits_zero(tmp_path: Path) -> None:
    _write_heartbeat(tmp_path)
    result = subprocess.run(
        ["bash", str(WAVE_STATUS), "--data", str(tmp_path), "--max-age", "600"],
        capture_output=True,
        text=True,
        cwd=ROOT,
        timeout=60,
        check=False,
    )
    assert result.returncode == 0, (result.stdout, result.stderr)
    assert "heartbeat:" in result.stdout


@pytest.mark.skipif(sys.platform != "darwin", reason="wave-run is the macOS supervisor")
def test_wave_run_start_stop_is_idempotent_and_leaves_no_residue(tmp_path: Path) -> None:
    marker = "sleep 137"
    try:
        start = subprocess.run(
            ["bash", str(WAVE_RUN), "start", "--data", str(tmp_path), "--no-caffeinate",
             "--stub-command", marker],
            capture_output=True, text=True, cwd=ROOT, timeout=60, check=False,
        )
        assert start.returncode == 0, (start.stdout, start.stderr)
        assert _wait_for(lambda: len(_processes(marker)) == 4), _processes(marker)

        again = subprocess.run(
            ["bash", str(WAVE_RUN), "start", "--data", str(tmp_path), "--no-caffeinate",
             "--stub-command", marker],
            capture_output=True, text=True, cwd=ROOT, timeout=60, check=False,
        )
        assert again.returncode == 0
        assert again.stdout.count("already running") == 4
        assert len(_processes(marker)) == 4  # no duplicate processes

        stop = subprocess.run(
            ["bash", str(WAVE_RUN), "stop", "--data", str(tmp_path)],
            capture_output=True, text=True, cwd=ROOT, timeout=120, check=False,
        )
        assert stop.returncode == 0, (stop.stdout, stop.stderr)
        assert _wait_for(lambda: _processes(marker) == []), _processes(marker)
        assert list((tmp_path / "runtime" / "pids").glob("*.pid")) == []
    finally:
        subprocess.run(["bash", str(WAVE_RUN), "stop", "--data", str(tmp_path)], cwd=ROOT,
                       capture_output=True, check=False)
        _kill_matching(marker)


@pytest.mark.skipif(sys.platform != "darwin", reason="wave-run is the macOS supervisor")
def test_wave_run_stop_without_the_roster_variable_leaves_nothing_running(tmp_path: Path) -> None:
    """`start` persists the roster it used, so a later bare `stop` cannot miss a miner.

    WAVE_MINERS is read from the environment by each command. A four-miner start
    followed by a `stop` without the variable used to leave the extra miners
    running with their pid files still on disk — an orphan the next start would
    not know about.
    """
    marker = "sleep 154"
    four = "f1:default:1 f2:default:2 f3:default:3 f4:default:4"
    base = {key: value for key, value in os.environ.items() if key != "WAVE_MINERS"}
    try:
        start = subprocess.run(
            ["bash", str(WAVE_RUN), "start", "--data", str(tmp_path), "--no-caffeinate",
             "--stub-command", marker],
            capture_output=True, text=True, cwd=ROOT, timeout=60, check=False,
            env={**base, "WAVE_MINERS": four},
        )
        assert start.returncode == 0, (start.stdout, start.stderr)
        assert _wait_for(lambda: len(_processes(marker)) == 5), _processes(marker)
        # the roster start used is on disk, one spec per line; <runtime>/miners
        # is the miner loops' own state directory and stays a directory
        roster = tmp_path / "runtime" / "wave-miners"
        assert roster.read_text(encoding="utf-8").split() == four.split()

        # status and stop run without WAVE_MINERS: they follow the persisted roster
        status = subprocess.run(
            ["bash", str(WAVE_RUN), "status", "--data", str(tmp_path)],
            capture_output=True, text=True, cwd=ROOT, timeout=60, check=False, env=base,
        )
        assert status.returncode == 0, (status.stdout, status.stderr)
        for seed in (1, 2, 3, 4):
            assert f"miner-{seed} running" in status.stdout, status.stdout

        stop = subprocess.run(
            ["bash", str(WAVE_RUN), "stop", "--data", str(tmp_path)],
            capture_output=True, text=True, cwd=ROOT, timeout=120, check=False, env=base,
        )
        assert stop.returncode == 0, (stop.stdout, stop.stderr)
        assert _wait_for(lambda: _processes(marker) == []), _processes(marker)
        assert list((tmp_path / "runtime" / "pids").glob("*.pid")) == []
    finally:
        subprocess.run(["bash", str(WAVE_RUN), "stop", "--data", str(tmp_path)], cwd=ROOT,
                       capture_output=True, check=False, env=base)
        _kill_matching(marker)


@pytest.mark.skipif(sys.platform != "darwin", reason="wave-run is the macOS supervisor")
def test_wave_run_roster_does_not_collide_with_the_miners_state_directory(tmp_path: Path) -> None:
    """`runtime/miners/` belongs to the miner loops; the roster lives beside it.

    The roster was persisted to <data>/runtime/miners, which runtime.py already
    uses for one `<hotkey>.json` of miner state per miner. On a data dir that had
    run miners the redirect failed with "Is a directory", no roster was written,
    and a bare `stop`/`status` fell back to the default three while four miners
    were live. The roster file is now <data>/runtime/wave-miners, and that
    directory must come through a full start/status/stop untouched.
    """
    marker = "sleep 158"
    four = "f1:default:1 f2:default:2 f3:default:3 f4:default:4"
    state_dir = tmp_path / "runtime" / "miners"
    state_dir.mkdir(parents=True)
    hotkey = "5CollisionStateHotkey"
    state = {"schema": 2, "hotkey": hotkey, "questions": {"q1": {"commit_id": "sha256:" + "a" * 64}}}
    (state_dir / f"{hotkey}.json").write_text(json.dumps(state), encoding="utf-8")
    before = {path.name: path.read_bytes() for path in state_dir.iterdir()}
    base = {key: value for key, value in os.environ.items() if key != "WAVE_MINERS"}
    try:
        start = subprocess.run(
            ["bash", str(WAVE_RUN), "start", "--data", str(tmp_path), "--no-caffeinate",
             "--stub-command", marker],
            capture_output=True, text=True, cwd=ROOT, timeout=60, check=False,
            env={**base, "WAVE_MINERS": four},
        )
        assert start.returncode == 0, (start.stdout, start.stderr)
        assert "Is a directory" not in start.stderr, start.stderr
        roster = tmp_path / "runtime" / "wave-miners"
        assert roster.read_text(encoding="utf-8").split() == four.split()
        assert _wait_for(lambda: len(_processes(marker)) == 5), _processes(marker)

        status = subprocess.run(
            ["bash", str(WAVE_RUN), "status", "--data", str(tmp_path)],
            capture_output=True, text=True, cwd=ROOT, timeout=60, check=False, env=base,
        )
        assert status.returncode == 0, (status.stdout, status.stderr)
        for seed in (1, 2, 3, 4):
            assert f"miner-{seed} running" in status.stdout, status.stdout

        stop = subprocess.run(
            ["bash", str(WAVE_RUN), "stop", "--data", str(tmp_path)],
            capture_output=True, text=True, cwd=ROOT, timeout=120, check=False, env=base,
        )
        assert stop.returncode == 0, (stop.stdout, stop.stderr)
        assert _wait_for(lambda: _processes(marker) == []), _processes(marker)
        assert list((tmp_path / "runtime" / "pids").glob("*.pid")) == []
    finally:
        subprocess.run(["bash", str(WAVE_RUN), "stop", "--data", str(tmp_path)], cwd=ROOT,
                       capture_output=True, check=False, env=base)
        _kill_matching(marker)

    # the miner loops' state directory is exactly what it was before the wave
    assert {path.name: path.read_bytes() for path in state_dir.iterdir()} == before


@pytest.mark.skipif(sys.platform != "darwin", reason="wave-run is the macOS supervisor")
def test_wave_run_stop_refuses_a_mismatched_pid(tmp_path: Path) -> None:
    """A stale pid file that now belongs to another process must not be killed."""
    stub = "sleep 137"
    decoy = subprocess.Popen(["sleep", "60"])
    try:
        start = subprocess.run(
            ["bash", str(WAVE_RUN), "start", "--data", str(tmp_path), "--no-caffeinate",
             "--stub-command", stub],
            capture_output=True, text=True, cwd=ROOT, timeout=60, check=False,
        )
        assert start.returncode == 0, (start.stdout, start.stderr)
        # point the validator pid file at the decoy with a wrong lstart/marker
        (tmp_path / "runtime" / "pids" / "validator.pid").write_text(
            f"{decoy.pid}|Thu Jan  1 00:00:00 1970|{stub}\n", encoding="utf-8"
        )

        stop = subprocess.run(
            ["bash", str(WAVE_RUN), "stop", "--data", str(tmp_path)],
            capture_output=True, text=True, cwd=ROOT, timeout=120, check=False,
        )
        assert stop.returncode == 1, (stop.stdout, stop.stderr)
        assert "refusing to kill" in stop.stderr
        assert decoy.poll() is None  # the unrelated process is still alive
        assert not (tmp_path / "runtime" / "pids" / "validator.pid").exists()
    finally:
        subprocess.run(["bash", str(WAVE_RUN), "stop", "--data", str(tmp_path)], cwd=ROOT,
                       capture_output=True, check=False)
        decoy.kill()
        decoy.wait(timeout=10)
        _kill_matching(stub)


def _lock_path(data: Path) -> Path:
    return data / "runtime" / ".wave.lock"


def _write_lock(data: Path, *, holder: int | None, age_seconds: int = 0) -> None:
    lock = _lock_path(data)
    lock.mkdir(parents=True, exist_ok=True)
    if holder is not None:
        lstart = subprocess.run(
            ["ps", "-ww", "-p", str(holder), "-o", "lstart="],
            capture_output=True, text=True, check=False,
        ).stdout.strip()
        (lock / "holder").write_text(f"{holder}|{lstart}\n", encoding="utf-8")
    stamp = time.time() - age_seconds
    os.utime(lock, (stamp, stamp))


@pytest.mark.skipif(sys.platform != "darwin", reason="wave-run is the macOS supervisor")
def test_wave_run_recovers_a_stale_lock_with_a_dead_holder(tmp_path: Path) -> None:
    marker = "sleep 141"
    try:
        # dead holder must also be older than the short grace (30s)
        _write_lock(tmp_path, holder=999_999, age_seconds=60)  # no such process
        start = subprocess.run(
            ["bash", str(WAVE_RUN), "start", "--data", str(tmp_path), "--no-caffeinate",
             "--stub-command", marker],
            capture_output=True, text=True, cwd=ROOT, timeout=60, check=False,
        )
        assert start.returncode == 0, (start.stdout, start.stderr)
        assert "stale lock" in start.stderr
        assert not _lock_path(tmp_path).exists()  # the lock is released on exit
        assert len(_processes(marker)) == 4
    finally:
        subprocess.run(["bash", str(WAVE_RUN), "stop", "--data", str(tmp_path)], cwd=ROOT,
                       capture_output=True, check=False)
        _kill_matching(marker)


@pytest.mark.skipif(sys.platform != "darwin", reason="wave-run is the macOS supervisor")
def test_wave_run_recovers_a_lock_with_an_old_mtime(tmp_path: Path) -> None:
    marker = "sleep 142"
    try:
        _write_lock(tmp_path, holder=None, age_seconds=300)
        start = subprocess.run(
            ["bash", str(WAVE_RUN), "start", "--data", str(tmp_path), "--no-caffeinate",
             "--stub-command", marker],
            capture_output=True, text=True, cwd=ROOT, timeout=60, check=False,
        )
        assert start.returncode == 0, (start.stdout, start.stderr)
        assert "age" in start.stderr and "stale lock" in start.stderr
        assert len(_processes(marker)) == 4
    finally:
        subprocess.run(["bash", str(WAVE_RUN), "stop", "--data", str(tmp_path)], cwd=ROOT,
                       capture_output=True, check=False)
        _kill_matching(marker)


@pytest.mark.skipif(sys.platform != "darwin", reason="wave-run is the macOS supervisor")
def test_wave_run_refuses_a_fresh_lock_with_a_dead_holder(tmp_path: Path) -> None:
    marker = "sleep 148"
    try:
        _write_lock(tmp_path, holder=999_999)  # dead, but inside the grace window
        start = subprocess.run(
            ["bash", str(WAVE_RUN), "start", "--data", str(tmp_path), "--no-caffeinate",
             "--stub-command", marker],
            capture_output=True, text=True, cwd=ROOT, timeout=60, check=False,
        )
        assert start.returncode == 1, (start.stdout, start.stderr)
        assert "fresh" in start.stderr
        assert _lock_path(tmp_path).exists()
        assert _processes(marker) == []
    finally:
        _kill_matching(marker)


@pytest.mark.skipif(sys.platform != "darwin", reason="wave-run is the macOS supervisor")
def test_wave_run_respects_a_live_holder_even_when_the_lock_is_old(tmp_path: Path) -> None:
    """A live holder wins over mtime: stop may legitimately hold the lock a minute."""
    marker = "sleep 149"
    try:
        _write_lock(tmp_path, holder=os.getpid(), age_seconds=300)
        start = subprocess.run(
            ["bash", str(WAVE_RUN), "start", "--data", str(tmp_path), "--no-caffeinate",
             "--stub-command", marker],
            capture_output=True, text=True, cwd=ROOT, timeout=60, check=False,
        )
        assert start.returncode == 1, (start.stdout, start.stderr)
        assert "live process" in start.stderr
        assert _lock_path(tmp_path).exists()
        assert _processes(marker) == []
    finally:
        _kill_matching(marker)


@pytest.mark.skipif(sys.platform != "darwin", reason="wave-run is the macOS supervisor")
def test_wave_run_refuses_a_fresh_live_lock(tmp_path: Path) -> None:
    marker = "sleep 143"
    try:
        _write_lock(tmp_path, holder=os.getpid())  # this pytest process is alive
        start = subprocess.run(
            ["bash", str(WAVE_RUN), "start", "--data", str(tmp_path), "--no-caffeinate",
             "--stub-command", marker],
            capture_output=True, text=True, cwd=ROOT, timeout=60, check=False,
        )
        assert start.returncode == 1, (start.stdout, start.stderr)
        assert "in progress" in start.stderr
        assert _lock_path(tmp_path).exists()  # a live lock is never removed
        assert _processes(marker) == []
    finally:
        _kill_matching(marker)


@pytest.mark.skipif(sys.platform != "darwin", reason="wave-run is the macOS supervisor")
def test_wave_run_stop_kills_the_whole_group_not_just_the_leader(tmp_path: Path) -> None:
    """A stub with a background child ('sleep 300 & wait') must leave nothing."""
    stub = tmp_path / "group-stub.sh"
    stub.write_text("#!/bin/bash\nsleep 303 &\nwait\n", encoding="utf-8")
    stub.chmod(0o755)
    marker = "sleep 303"
    try:
        start = subprocess.run(
            ["bash", str(WAVE_RUN), "start", "--data", str(tmp_path / "data"), "--no-caffeinate",
             "--stub-command", str(stub)],
            capture_output=True, text=True, cwd=ROOT, timeout=60, check=False,
        )
        assert start.returncode == 0, (start.stdout, start.stderr)
        # one background sleep per component; give the group a moment to spawn
        assert _wait_for(lambda: len(_processes(marker)) == 4), _processes(marker)

        stop = subprocess.run(
            ["bash", str(WAVE_RUN), "stop", "--data", str(tmp_path / "data")],
            capture_output=True, text=True, cwd=ROOT, timeout=120, check=False,
        )
        assert stop.returncode == 0, (stop.stdout, stop.stderr)
        # a group kill is asynchronous: poll briefly for the last child to exit
        assert _wait_for(lambda: _processes(marker) == []), _processes(marker)
    finally:
        subprocess.run(["bash", str(WAVE_RUN), "stop", "--data", str(tmp_path / "data")], cwd=ROOT,
                       capture_output=True, check=False)
        _kill_matching(marker)


@pytest.mark.skipif(sys.platform != "darwin", reason="wave-run is the macOS supervisor")
def test_wave_run_start_works_from_a_job_control_leader(tmp_path: Path) -> None:
    """Job-control shells put the wrapper in its own group; setsid then EPERMs."""
    marker = "sleep 152"
    try:
        # bash -m enables job control: background jobs become process-group
        # leaders, which is where os.setsid() raises PermissionError
        start = subprocess.run(
            ["bash", "-m", str(WAVE_RUN), "start", "--data", str(tmp_path),
             "--no-caffeinate", "--stub-command", marker],
            capture_output=True, text=True, cwd=ROOT, timeout=90, check=False,
        )
        assert start.returncode == 0, (start.stdout, start.stderr)
        assert _wait_for(lambda: len(_processes(marker)) == 4), _processes(marker)
        assert not list((tmp_path / "runtime" / "pids").glob("*.signalled"))
    finally:
        subprocess.run(["bash", str(WAVE_RUN), "stop", "--data", str(tmp_path)], cwd=ROOT,
                       capture_output=True, check=False)
        _kill_matching(marker)


@pytest.mark.skipif(sys.platform != "darwin", reason="wave-run is the macOS supervisor")
def test_wave_run_start_fails_when_a_component_dies_immediately(tmp_path: Path) -> None:
    failing = tmp_path / "failing-stub.sh"
    failing.write_text("#!/bin/bash\nexit 1\n", encoding="utf-8")
    failing.chmod(0o755)
    start = subprocess.run(
        ["bash", str(WAVE_RUN), "start", "--data", str(tmp_path / "data"), "--no-caffeinate",
         "--stub-command", str(failing)],
        capture_output=True, text=True, cwd=ROOT, timeout=90, check=False,
    )
    assert start.returncode == 1, (start.stdout, start.stderr)
    assert "failed to start" in start.stderr
    assert list((tmp_path / "data" / "runtime" / "pids").glob("*.pid")) == []


REHEARSAL_SCRIPTS = [
    "formula-dress.sh",
    "wave-dress.sh",
    "runtime-demo.sh",
    "g2-run.sh",
    "price-live.sh",
]

OFFICIAL_PATHS = ["data", "data/questions", "data/records", "docs", "docs/evidence", "docs/evidence/g2/data", "", "/"]


def _official_snapshot() -> tuple[int, int]:
    questions = len(list((ROOT / "data" / "questions").glob("*.json")))
    evidence = len(list((ROOT / "docs" / "evidence").rglob("*")))
    return questions, evidence


@pytest.mark.parametrize("script", REHEARSAL_SCRIPTS)
@pytest.mark.parametrize("bad_path", OFFICIAL_PATHS)
def test_rehearsal_scripts_refuse_official_data_paths(script: str, bad_path: str) -> None:
    before = _official_snapshot()
    result = subprocess.run(
        ["bash", str(ROOT / "scripts" / script), "--data", bad_path, "--prepare-only"],
        capture_output=True, text=True, cwd=ROOT, timeout=60, check=False,
    )
    assert result.returncode == 2, (script, bad_path, result.stdout, result.stderr)
    assert _official_snapshot() == before  # nothing created or deleted


@pytest.mark.parametrize("script", ["formula-dress.sh", "wave-dress.sh", "runtime-demo.sh"])
def test_local_rehearsal_paths_require_an_explicit_reset(script: str) -> None:
    relative = f"data/local/guard-test-{uuid.uuid4().hex[:8]}"
    path = ROOT / relative
    try:
        first = subprocess.run(
            ["bash", str(ROOT / "scripts" / script), "--data", relative, "--prepare-only"],
            capture_output=True, text=True, cwd=ROOT, timeout=120, check=False,
        )
        assert first.returncode == 0, (first.stdout, first.stderr)
        assert (path / "questions").is_dir() and list((path / "questions").glob("*.json"))

        second = subprocess.run(
            ["bash", str(ROOT / "scripts" / script), "--data", relative, "--prepare-only"],
            capture_output=True, text=True, cwd=ROOT, timeout=60, check=False,
        )
        assert second.returncode == 2, (second.stdout, second.stderr)
        assert "--reset" in second.stderr

        third = subprocess.run(
            ["bash", str(ROOT / "scripts" / script), "--data", relative, "--reset", "--prepare-only"],
            capture_output=True, text=True, cwd=ROOT, timeout=120, check=False,
        )
        assert third.returncode == 0, (third.stdout, third.stderr)
    finally:
        shutil.rmtree(path, ignore_errors=True)


def test_evidence_script_never_clears_without_the_flag() -> None:
    relative = f"docs/evidence/guard-test-{uuid.uuid4().hex[:8]}"
    path = ROOT / relative
    try:
        path.mkdir(parents=True)
        marker = path / "keep-me.txt"
        marker.write_text("official evidence\n", encoding="utf-8")

        refused = subprocess.run(
            ["bash", str(ROOT / "scripts" / "g2-run.sh"), "--data", relative, "--prepare-only"],
            capture_output=True, text=True, cwd=ROOT, timeout=60, check=False,
        )
        assert refused.returncode == 2, (refused.stdout, refused.stderr)
        assert "--reset-evidence" in refused.stderr
        assert marker.exists()  # nothing was cleared

        cleared = subprocess.run(
            ["bash", str(ROOT / "scripts" / "g2-run.sh"), "--data", relative,
             "--reset-evidence", "--prepare-only"],
            capture_output=True, text=True, cwd=ROOT, timeout=120, check=False,
        )
        assert cleared.returncode == 0, (cleared.stdout, cleared.stderr)
        assert not marker.exists()
        assert list((path / "questions").glob("*.json"))
    finally:
        shutil.rmtree(path, ignore_errors=True)
