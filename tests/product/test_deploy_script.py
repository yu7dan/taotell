"""The deploy script's guards and its npx fallback, without deploying anything."""

from __future__ import annotations

import json
import os
import stat
import subprocess
from pathlib import Path

from .conftest import REPO_ROOT

SCRIPT = REPO_ROOT / "scripts" / "deploy-vercel.sh"


def write_executable(path: Path, body: str) -> Path:
    path.write_text(body, encoding="utf-8")
    path.chmod(path.stat().st_mode | stat.S_IXUSR)
    return path


def make_fixture(tmp_path: Path) -> dict[str, Path]:
    """A stand-in site tree, so the guards can be tested without a real build."""
    site = tmp_path / "site"
    out = site / "out"
    (out / "api").mkdir(parents=True)
    (out / "assets").mkdir()
    (site / "package.json").write_text("{}\n", encoding="utf-8")
    (out / "index.html").write_text("<!doctype html>\n", encoding="utf-8")
    (out / "sitemap.xml").write_text("<urlset/>\n", encoding="utf-8")
    (out / "api" / "health.json").write_text("{}\n", encoding="utf-8")
    (out / "assets" / "logo.png").write_bytes(b"\x89PNG\r\n\x1a\n")
    config = tmp_path / "vercel.json"
    config.write_text(json.dumps({"outputDirectory": "out"}), encoding="utf-8")
    return {"site": site, "out": out, "config": config}


def make_bin(
    tmp_path: Path, *, vercel: bool, npx: bool, npm: bool = True, logged_in: bool = True
) -> Path:
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir(exist_ok=True)
    log = tmp_path / "calls.log"
    if vercel:
        result = "exit 0" if logged_in else "exit 1"
        write_executable(
            bin_dir / "vercel",
            f"""#!/usr/bin/env bash
printf 'vercel %s\\n' "$*" >> "{log}"
case "$1" in whoami) {result} ;; esac
exit 0
""",
        )
    if npx:
        write_executable(
            bin_dir / "npx",
            f"""#!/usr/bin/env bash
printf 'npx %s\\n' "$*" >> "{log}"
case "$3" in whoami) {("exit 0" if logged_in else "exit 1")} ;; esac
exit 0
""",
        )
    if npm:
        write_executable(
            bin_dir / "npm",
            f"""#!/usr/bin/env bash
printf 'npm %s\\n' "$*" >> "{log}"
exit 0
""",
        )
    return bin_dir


def run_script(bin_dir: Path, fixture: dict[str, Path] | None, tmp_path: Path) -> subprocess.CompletedProcess[str]:
    env = {
        "PATH": f"{bin_dir}:/usr/bin:/bin",
        "HOME": os.environ.get("HOME", "/tmp"),
        "TMPDIR": str(tmp_path),
    }
    if fixture is not None:
        env["TAOTELL_SITE_DIR"] = str(fixture["site"])
        env["TAOTELL_OUT_DIR"] = str(fixture["out"])
        env["TAOTELL_VERCEL_CONFIG"] = str(fixture["config"])
    return subprocess.run(
        ["bash", str(SCRIPT)],
        cwd=str(REPO_ROOT),
        env=env,
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )


def calls(tmp_path: Path) -> list[str]:
    log = tmp_path / "calls.log"
    return log.read_text(encoding="utf-8").splitlines() if log.exists() else []


def test_uses_the_global_vercel_when_present(tmp_path: Path) -> None:
    fixture = make_fixture(tmp_path)
    bin_dir = make_bin(tmp_path, vercel=True, npx=False)
    result = run_script(bin_dir, fixture, tmp_path)
    assert result.returncode == 0, result.stderr
    log = calls(tmp_path)
    assert log[0] == "vercel whoami"
    assert log[1] == "npm run build"
    assert log[2] == "npm test"
    assert log[3] == "vercel --prod --yes --name taotell-site"
    assert "via vercel" in result.stdout


def test_falls_back_to_npx_without_a_global_cli(tmp_path: Path) -> None:
    fixture = make_fixture(tmp_path)
    bin_dir = make_bin(tmp_path, vercel=False, npx=True)
    result = run_script(bin_dir, fixture, tmp_path)
    assert result.returncode == 0, result.stderr
    log = calls(tmp_path)
    assert log[0] == "npx --yes vercel whoami"
    assert log[1] == "npm run build"
    assert log[2] == "npm test"
    assert log[3] == "npx --yes vercel --prod --yes --name taotell-site"
    assert "via npx --yes vercel" in result.stdout


def test_stops_when_not_logged_in(tmp_path: Path) -> None:
    fixture = make_fixture(tmp_path)
    bin_dir = make_bin(tmp_path, vercel=True, npx=False, logged_in=False)
    result = run_script(bin_dir, fixture, tmp_path)
    assert result.returncode == 1
    assert "not logged in" in result.stderr
    # the build never starts when the session is missing
    assert calls(tmp_path) == ["vercel whoami"]


def test_stops_without_a_cli(tmp_path: Path) -> None:
    fixture = make_fixture(tmp_path)
    bin_dir = make_bin(tmp_path, vercel=False, npx=False)
    result = run_script(bin_dir, fixture, tmp_path)
    assert result.returncode == 1
    assert "Vercel CLI not found" in result.stderr


def test_stops_without_the_deployed_files(tmp_path: Path) -> None:
    fixture = make_fixture(tmp_path)
    (fixture["out"] / "api" / "health.json").unlink()
    bin_dir = make_bin(tmp_path, vercel=True, npx=False)
    result = run_script(bin_dir, fixture, tmp_path)
    assert result.returncode == 1
    assert "api/health.json is missing" in result.stderr
    assert "vercel --prod" not in " ".join(calls(tmp_path))


def test_stops_before_upload_when_fresh_build_checks_fail(tmp_path: Path) -> None:
    fixture = make_fixture(tmp_path)
    bin_dir = make_bin(tmp_path, vercel=True, npx=False)
    npm = bin_dir / "npm"
    npm.write_text(
        """#!/usr/bin/env bash
printf 'npm %s\\n' "$*" >> "__LOG__"
if [ "$1" = "test" ]; then exit 1; fi
exit 0
""".replace("__LOG__", str(tmp_path / "calls.log")),
        encoding="utf-8",
    )
    npm.chmod(npm.stat().st_mode | stat.S_IXUSR)
    result = run_script(bin_dir, fixture, tmp_path)
    assert result.returncode == 1
    assert "fresh build failed its checks" in result.stderr
    assert "vercel --prod" not in " ".join(calls(tmp_path))


def test_script_never_prints_a_token() -> None:
    source = SCRIPT.read_text(encoding="utf-8")
    assert "printenv" not in source
    assert "env |" not in source
    # VERCEL_TOKEN may be mentioned in comments/messages, but no output line echoes it
    for line in source.splitlines():
        stripped = line.strip()
        if stripped.startswith(("echo", "printf")):
            assert "TOKEN" not in stripped, line
