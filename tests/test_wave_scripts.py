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
import stat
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


def test_wave_status_defaults_to_taotell_data_dir(tmp_path: Path) -> None:
    _write_heartbeat(tmp_path)
    env = os.environ.copy()
    env["TAOTELL_DATA_DIR"] = str(tmp_path)
    result = subprocess.run(
        ["bash", str(WAVE_STATUS), "--max-age", "600", "--json"],
        capture_output=True, text=True, cwd=ROOT, timeout=60, check=False, env=env,
    )
    assert result.returncode == 0, (result.stdout, result.stderr)
    payload = json.loads(result.stdout)
    assert payload["ok"] is True
    assert Path(payload["data"]) == tmp_path


def test_migrate_live_refuses_a_tcc_protected_live_root(tmp_path: Path) -> None:
    script = ROOT / "scripts" / "migrate-live.sh"
    protected = Path.home() / "Desktop" / f"taotell-live-test-{tmp_path.name}"
    result = subprocess.run(
        ["bash", str(script), "plan", "--live-root", str(protected)],
        capture_output=True, text=True, cwd=ROOT, timeout=60, check=False,
    )
    assert result.returncode == 2, (result.stdout, result.stderr)
    assert "TCC-protected" in result.stderr


def test_migrate_live_plan_names_the_non_tcc_layout(tmp_path: Path) -> None:
    script = ROOT / "scripts" / "migrate-live.sh"
    live_root = tmp_path / "Application Support" / "TaoTell" / "live"
    result = subprocess.run(
        ["bash", str(script), "plan", "--live-root", str(live_root)],
        capture_output=True, text=True, cwd=ROOT, timeout=60, check=False,
    )
    assert result.returncode == 0, (result.stdout, result.stderr)
    assert f"live root   : {live_root}" in result.stdout
    assert "wave-keepalive" in result.stdout
    assert "rsync" in result.stdout
    assert not live_root.exists()  # plan is read-only


def _migration_fixture(tmp_path: Path) -> dict[str, Path]:
    source = tmp_path / "source"
    (source / "scripts").mkdir(parents=True)
    (source / "src").mkdir(parents=True)
    (source / "deploy" / "launchd").mkdir(parents=True)
    (source / "scripts" / "wave-run.sh").write_text(
        '#!/bin/bash\nprintf \'%s\\n\' "$*" >> "$(cd "$(dirname "$0")/.." && pwd)/wave-run.calls"\nexit 0\n',
        encoding="utf-8",
    )
    (source / "scripts" / "wave-launchd.sh").write_text("#!/bin/bash\nexit 0\n", encoding="utf-8")
    (source / "src" / "taotell_marker.py").write_text("# live code\n", encoding="utf-8")
    shutil.copy2(
        ROOT / "deploy" / "launchd" / "com.taotell.wave.plist.template",
        source / "deploy" / "launchd" / "com.taotell.wave.plist.template",
    )
    data = source / "data"
    for sub in ("questions", "records", "evidence", "snapshots/test", "baselines", "runtime/miners", "runtime/pids"):
        (data / sub).mkdir(parents=True, exist_ok=True)
    qsrc = sorted((ROOT / "data" / "questions").glob("*.json"))[:2]
    for path in qsrc:
        shutil.copy2(path, data / "questions" / path.name)
    (data / "records" / "q1").mkdir(parents=True)
    (data / "records" / "q1" / "rec1.json").write_text('{"id":"r1"}\n', encoding="utf-8")
    (data / "journal.jsonl").write_text('{"line":1}\n', encoding="utf-8")
    (data / "events.jsonl").write_text('{"event":1}\n', encoding="utf-8")
    (data / "evidence" / "q1.json").write_text('{"n_scores":0}\n', encoding="utf-8")
    (data / "snapshots" / "test" / "1-q1.json").write_text('{"snapshot":1}\n', encoding="utf-8")
    (data / "baselines" / "mainnet.json").write_text('{"baseline":1}\n', encoding="utf-8")
    (data / "runtime" / "validator.json").write_text('{"ok":false}\n', encoding="utf-8")
    (data / "runtime" / "weights.json").write_text('{"pushed":false}\n', encoding="utf-8")
    (data / "runtime" / "wave-miners").write_text("taotell:miner:1\n", encoding="utf-8")
    (data / "runtime" / "miners" / "hotkey.json").write_text('{"hotkey":"h"}\n', encoding="utf-8")
    (data / "runtime" / "pids" / "old.pid").write_text("999999|stale|marker\n", encoding="utf-8")
    (data / "runtime" / "validator.json.tmp").write_text("stale tmp\n", encoding="utf-8")
    (data / "runtime" / ".wave.lock").mkdir()
    (data / "runtime" / ".wave.lock" / "holder").write_text("1|x\n", encoding="utf-8")

    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    log = tmp_path / "calls.log"
    uv = bin_dir / "uv"
    uv.write_text(
        """#!/usr/bin/env bash
echo "uv $*" >> "__LOG__"
mkdir -p .venv/bin
printf '#!/usr/bin/env bash\\nexit 0\\n' > .venv/bin/taotell
printf '#!/usr/bin/env bash\\nexit 0\\n' > .venv/bin/python
chmod +x .venv/bin/taotell .venv/bin/python
exit 0
""".replace("__LOG__", str(log)),
        encoding="utf-8",
    )
    uv.chmod(uv.stat().st_mode | stat.S_IXUSR)
    launchctl = bin_dir / "launchctl"
    loaded_state = tmp_path / "launchd.loaded"
    launchctl.write_text(
        """#!/usr/bin/env bash
echo "launchctl $*" >> "__LOG__"
case "$1" in
  print) [ -f "__STATE__" ] && exit 0 || exit 1 ;;
  bootstrap) touch "__STATE__"; exit 0 ;;
  bootout|unload|remove) rm -f "__STATE__"; exit 0 ;;
  load) touch "__STATE__"; exit 0 ;;
esac
exit 0
""".replace("__LOG__", str(log)).replace("__STATE__", str(loaded_state)),
        encoding="utf-8",
    )
    launchctl.chmod(launchctl.stat().st_mode | stat.S_IXUSR)
    for name, body in (("pgrep", "#!/usr/bin/env bash\nexit 1\n"), ("screen", "#!/usr/bin/env bash\nexit 0\n")):
        stub = bin_dir / name
        stub.write_text(body, encoding="utf-8")
        stub.chmod(stub.stat().st_mode | stat.S_IXUSR)
    home = tmp_path / "home"
    plist_dir = home / "Library" / "LaunchAgents"
    plist_dir.mkdir(parents=True)
    old_plist = plist_dir / "com.taotell.wave.plist"
    old_plist.write_text("<plist>old-worker</plist>\n", encoding="utf-8")
    return {
        "source": source,
        "data": data,
        "live": tmp_path / "Application Support" / "TaoTell-test" / "live",
        "home": home,
        "bin": bin_dir,
        "log": log,
        "old_plist": old_plist,
        "env": tmp_path / "wave.env",
        "pointer": tmp_path / "live-root",
    }


def _run_migrate(
    fixture: dict[str, Path], *args: str, skip_legacy: bool = True
) -> subprocess.CompletedProcess[str]:
    env = os.environ.copy()
    env.update(
        {
            "HOME": str(fixture["home"]),
            "PATH": f"{fixture['bin']}:/usr/bin:/bin:/usr/sbin:/sbin",
            "TAOTELL_WAVE_ENV": str(fixture["env"]),
            "TAOTELL_LIVE_ROOT_FILE": str(fixture["pointer"]),
        }
    )
    command = [
        "bash",
        str(ROOT / "scripts" / "migrate-live.sh"),
        *args,
        "--live-root",
        str(fixture["live"]),
        "--source-root",
        str(fixture["source"]),
    ]
    if skip_legacy:
        command.append("--skip-legacy-stop")
    return subprocess.run(
        command,
        capture_output=True,
        text=True,
        cwd=ROOT,
        env=env,
        timeout=120,
        check=False,
    )


def _tree_bytes(root: Path) -> dict[str, bytes]:
    return {
        path.relative_to(root).as_posix(): path.read_bytes()
        for path in sorted(root.rglob("*"))
        if path.is_file()
    }


def test_migrate_live_copies_preserves_data_syncs_registry_and_rolls_back(tmp_path: Path) -> None:
    fixture = _migration_fixture(tmp_path)
    source_before = _tree_bytes(fixture["data"])

    result = _run_migrate(fixture, "migrate", "--install")
    assert result.returncode == 0, (result.stdout, result.stderr)
    live_data = fixture["live"] / "data"

    # Preserved byte-for-byte: records, journal, events, evidence, snapshots,
    # questions, baselines, wave-miners, runtime/miners and runtime state.
    for relative in (
        "records/q1/rec1.json",
        "journal.jsonl",
        "events.jsonl",
        "evidence/q1.json",
        "snapshots/test/1-q1.json",
        "baselines/mainnet.json",
        "runtime/validator.json",
        "runtime/weights.json",
        "runtime/wave-miners",
        "runtime/miners/hotkey.json",
    ):
        assert (live_data / relative).read_bytes() == (fixture["data"] / relative).read_bytes(), relative
    assert sorted(p.name for p in (live_data / "questions").glob("*.json")) == sorted(
        p.name for p in (fixture["data"] / "questions").glob("*.json")
    )
    # Stale pids, locks and tmp files are not carried over.
    assert list((live_data / "runtime" / "pids").iterdir()) == []
    assert not (live_data / "runtime" / ".wave.lock").exists()
    assert not (live_data / "runtime" / "validator.json.tmp").exists()
    # Source data untouched.
    assert _tree_bytes(fixture["data"]) == source_before

    plist_text = (fixture["live"] / "com.taotell.wave.plist").read_text(encoding="utf-8")
    assert f"{fixture['live']}/scripts/wave-launchd.sh" in plist_text
    assert f"{fixture['live']}/data" in plist_text
    assert "__ROOT__" not in plist_text
    assert (fixture["live"] / ".venv" / "bin" / "taotell").exists()
    assert str(fixture["live"]) in fixture["env"].read_text(encoding="utf-8")
    assert fixture["pointer"].read_text(encoding="utf-8").strip() == str(fixture["live"])
    # --install backed up the old plist and installed the new one.
    assert (fixture["home"] / "Library" / "LaunchAgents" / "com.taotell.wave.plist").read_text(
        encoding="utf-8"
    ) == plist_text
    backup = Path((fixture["live"] / ".launchd-backup").read_text(encoding="utf-8").strip())
    assert backup.read_text(encoding="utf-8") == "<plist>old-worker</plist>\n"

    # Refresh (--force): live runtime state is preserved, while new read-only
    # questions/baselines from the source registry appear without restarting.
    live_record = live_data / "records" / "q1" / "live-only.json"
    live_record.write_text('{"live":true}\n', encoding="utf-8")
    with (live_data / "journal.jsonl").open("a", encoding="utf-8") as handle:
        handle.write('{"line":2}\n')
    new_question = sorted((ROOT / "data" / "questions").glob("*.json"))[2]
    shutil.copy2(new_question, fixture["data"] / "questions" / new_question.name)
    (fixture["data"] / "baselines" / "new-baseline.json").write_text('{"b":2}\n', encoding="utf-8")
    refresh = _run_migrate(fixture, "migrate", "--force")
    assert refresh.returncode == 0, (refresh.stdout, refresh.stderr)
    assert (live_data / "questions" / new_question.name).exists()
    assert (live_data / "baselines" / "new-baseline.json").exists()
    assert live_record.read_text(encoding="utf-8") == '{"live":true}\n'
    assert '{"line":2}' in (live_data / "journal.jsonl").read_text(encoding="utf-8")
    # A refresh stopped the live-root wave (if any) before replacing code, and
    # reloaded the existing LaunchAgent after the refresh.
    assert "stop --data" in (fixture["live"] / "wave-run.calls").read_text(encoding="utf-8")
    reload_calls = fixture["log"].read_text(encoding="utf-8")
    assert "launchctl bootout gui/" in reload_calls
    assert "launchctl bootstrap gui/" in reload_calls

    # sync-registry copies a newly published question without touching live records.
    newest = sorted((ROOT / "data" / "questions").glob("*.json"))[3]
    shutil.copy2(newest, fixture["data"] / "questions" / newest.name)
    sync = _run_migrate(fixture, "sync-registry")
    assert sync.returncode == 0, (sync.stdout, sync.stderr)
    assert (live_data / "questions" / newest.name).exists()
    assert live_record.read_text(encoding="utf-8") == '{"live":true}\n'

    # Rollback restores the previous LaunchAgent and keeps live data/tree.
    rollback = _run_migrate(fixture, "rollback")
    assert rollback.returncode == 0, (rollback.stdout, rollback.stderr)
    assert (fixture["home"] / "Library" / "LaunchAgents" / "com.taotell.wave.plist").read_text(
        encoding="utf-8"
    ) == "<plist>old-worker</plist>\n"
    assert live_record.exists()
    assert not fixture["pointer"].exists()
    calls = fixture["log"].read_text(encoding="utf-8")
    assert "uv sync" in calls
    assert "launchctl bootstrap" in calls
    assert "launchctl bootout" in calls


@pytest.mark.skipif(sys.platform != "darwin", reason="macOS caffeinate/session semantics")
def test_wave_run_caffeinate_is_detached_in_its_own_group_and_stopped(tmp_path: Path) -> None:
    # Unique fractional seconds so a concurrent test run cannot be counted too.
    marker = f"sleep 188.{uuid.uuid4().int % 1000000}"
    try:
        start = subprocess.run(
            ["bash", str(WAVE_RUN), "start", "--data", str(tmp_path), "--stub-command", marker],
            capture_output=True, text=True, cwd=ROOT, timeout=60, check=False,
        )
        assert start.returncode == 0, (start.stdout, start.stderr)
        assert _wait_for(lambda: len(_processes(marker)) == 4), _processes(marker)
        caff_file = tmp_path / "runtime" / "pids" / "caffeinate-validator.pid"
        assert _wait_for(lambda: caff_file.exists()), "no caffeinate pid file"
        caff_pid = int(caff_file.read_text(encoding="utf-8").split("|")[0])
        assert _wait_for(
            lambda: "caffeinate" in subprocess.run(
                ["ps", "-ww", "-p", str(caff_pid), "-o", "command="],
                capture_output=True, text=True, check=False,
            ).stdout
        ), "caffeinate command not visible"
        command = subprocess.run(
            ["ps", "-ww", "-p", str(caff_pid), "-o", "command="],
            capture_output=True, text=True, check=False,
        ).stdout
        assert "-s -w" in command
        pgid = subprocess.run(
            ["ps", "-o", "pgid=", "-p", str(caff_pid)],
            capture_output=True, text=True, check=False,
        ).stdout.strip()
        assert pgid == str(caff_pid)  # session_exec: own process group, survives job exit

        stop = subprocess.run(
            ["bash", str(WAVE_RUN), "stop", "--data", str(tmp_path)],
            capture_output=True, text=True, cwd=ROOT, timeout=120, check=False,
        )
        assert stop.returncode == 0, (stop.stdout, stop.stderr)
        assert _wait_for(lambda: _processes(marker) == []), _processes(marker)
        assert _wait_for(
            lambda: subprocess.run(
                ["kill", "-0", str(caff_pid)], capture_output=True, check=False
            ).returncode != 0
        ), "caffeinate still alive after stop"
        assert not caff_file.exists()
    finally:
        subprocess.run(
            ["bash", str(WAVE_RUN), "stop", "--data", str(tmp_path)],
            cwd=ROOT, capture_output=True, check=False,
        )
        _kill_matching(marker)


def test_migrate_live_refuses_running_source_or_live_wave(tmp_path: Path) -> None:
    """migrate --force/initial must hard-stop and verify runners before touching data."""
    fixture = _migration_fixture(tmp_path)
    source_script = fixture["source"] / "scripts" / "wave-run.sh"
    source_before = _tree_bytes(fixture["data"])

    def stop_removing_script() -> None:
        source_script.write_text(
            """#!/usr/bin/env bash
printf '%s\\n' "$*" >> "$(cd "$(dirname "$0")/.." && pwd)/wave-run.calls"
if [ "$1" = "stop" ]; then
  data=""
  shift
  while [ $# -gt 0 ]; do
    if [ "$1" = "--data" ]; then data="$2"; shift 2; else shift; fi
  done
  if [ -n "$data" ]; then rm -f "$data/runtime/pids"/*.pid; fi
fi
exit 0
""",
            encoding="utf-8",
        )

    # 1. source wave stop exits non-zero: abort BEFORE copying anything.
    source_script.write_text("#!/usr/bin/env bash\necho stop-failed >&2\nexit 1\n", encoding="utf-8")
    failed = _run_migrate(fixture, "migrate", skip_legacy=False)
    assert failed.returncode == 1, (failed.stdout, failed.stderr)
    assert "failed to stop the source wave" in failed.stderr
    assert not fixture["live"].exists()
    assert _tree_bytes(fixture["data"]) == source_before

    # 2. stop reports success but leaves a live pid: still refuse.
    sleeper = subprocess.Popen(["sleep", "30"])
    try:
        source_script.write_text("#!/usr/bin/env bash\nexit 0\n", encoding="utf-8")
        (fixture["data"] / "runtime" / "pids" / "validator.pid").write_text(
            f"{sleeper.pid}||still-running\n", encoding="utf-8"
        )
        still = _run_migrate(fixture, "migrate", skip_legacy=False)
        assert still.returncode == 1, (still.stdout, still.stderr)
        assert "still has a live process" in still.stderr
        assert "refusing to copy data" in still.stderr
        assert not fixture["live"].exists()
        assert {
            k: v for k, v in _tree_bytes(fixture["data"]).items() if not k.startswith("runtime/pids/")
        } == {
            k: v for k, v in source_before.items() if not k.startswith("runtime/pids/")
        }
    finally:
        sleeper.kill()
        sleeper.wait(timeout=10)

    # 3. proper stop removes pids; initial migrate now succeeds.
    stop_removing_script()
    ok = _run_migrate(fixture, "migrate", skip_legacy=False)
    assert ok.returncode == 0, (ok.stdout, ok.stderr)
    assert list((fixture["data"] / "runtime" / "pids").glob("*.pid")) == []
    live_data = fixture["live"] / "data"
    assert (live_data / "records" / "q1" / "rec1.json").exists()
    live_record = live_data / "records" / "q1" / "live-only.json"
    live_record.write_text('{"live":true}\n', encoding="utf-8")

    # 4. --force refresh refuses when the live-root stop fails.
    live_script = fixture["live"] / "scripts" / "wave-run.sh"
    live_script.write_text("#!/usr/bin/env bash\necho live-stop-failed >&2\nexit 1\n", encoding="utf-8")
    failed_live = _run_migrate(fixture, "migrate", "--force", skip_legacy=False)
    assert failed_live.returncode == 1, (failed_live.stdout, failed_live.stderr)
    assert "could not stop the live wave" in failed_live.stderr
    assert live_record.read_text(encoding="utf-8") == '{"live":true}\n'

    # 5. --force refresh refuses when a live-root pid is still alive.
    sleeper = subprocess.Popen(["sleep", "30"])
    try:
        live_script.write_text("#!/usr/bin/env bash\nexit 0\n", encoding="utf-8")
        live_pids = live_data / "runtime" / "pids"
        live_pids.mkdir(parents=True, exist_ok=True)
        (live_pids / "miner-1.pid").write_text(f"{sleeper.pid}||live\n", encoding="utf-8")
        still_live = _run_migrate(fixture, "migrate", "--force", skip_legacy=False)
        assert still_live.returncode == 1, (still_live.stdout, still_live.stderr)
        assert "still has a live process" in still_live.stderr
        assert "refusing to refresh while the live-root wave is still running" in still_live.stderr
        assert live_record.read_text(encoding="utf-8") == '{"live":true}\n'
    finally:
        sleeper.kill()
        sleeper.wait(timeout=10)

    # 6. Once stopped/clean, refresh proceeds and preserves live records.
    live_script.write_text(
        """#!/usr/bin/env bash
printf '%s\\n' "$*" >> "$(cd "$(dirname "$0")/.." && pwd)/wave-run.calls"
exit 0
""",
        encoding="utf-8",
    )
    refreshed = _run_migrate(fixture, "migrate", "--force", skip_legacy=False)
    assert refreshed.returncode == 0, (refreshed.stdout, refreshed.stderr)
    assert live_record.read_text(encoding="utf-8") == '{"live":true}\n'
