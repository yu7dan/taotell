#!/usr/bin/env python3
"""Run a command in its own process group, tolerating an existing one.

``os.setsid()`` fails with ``PermissionError`` when the calling process is
already a process-group leader — which happens when the supervisor is started
from a job-control shell: ``nohup cmd &`` then puts the wrapper in its own
group. In that case the wrapper *is* the group leader already, so it just execs
the command; either way the command's process-group id equals its pid, which is
what ``wave-run.sh`` records and signals on stop.

macOS has no ``setsid(1)``, hence this helper. It never prints to stdout; a
failure to create a group is a warning on stderr and the command still runs.
"""

from __future__ import annotations

import os
import sys


def create_session() -> None:
    try:
        os.setsid()
        return
    except PermissionError:
        # Already a process-group leader: nothing to do.
        try:
            os.setpgid(0, 0)
        except OSError:
            pass
    except OSError as error:
        print(f"session_exec: setsid failed: {error}", file=sys.stderr)

    if os.getpgrp() == os.getpid():
        return
    try:
        os.setpgid(0, 0)
    except OSError as error:
        print(
            "session_exec: warning: could not create a process group "
            f"({error}); stop will signal the leader pid",
            file=sys.stderr,
        )


def main() -> int:
    if len(sys.argv) < 2:
        print("usage: session_exec.py command [args...]", file=sys.stderr)
        return 2
    create_session()
    try:
        os.execvp(sys.argv[1], sys.argv[1:])
    except FileNotFoundError as error:
        print(f"session_exec: {error}", file=sys.stderr)
        return 127
    return 0  # unreachable after execvp


if __name__ == "__main__":
    raise SystemExit(main())
