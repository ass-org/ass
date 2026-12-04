#!/usr/bin/env python3
# ASS (Advanced Streaming Software) - Synchronous graphical-session manage.py runner
# This file is part of ASS.
#
# ASS is free software: you can redistribute it and/or modify it under the terms of the Affero GNU
# General Public License as published by the Free Software Foundation, either version 3 of the
# License, or (at your option) any later version.
#
# ASS is distributed in the hope that it will be useful, but WITHOUT ANY WARRANTY; without even
# the implied warranty of MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See the Affero GNU
# General Public License for more details.
#
# You should have received a copy of the Affero GNU General Public License along with ASS.
# If not, see <https://www.gnu.org/licenses/>
#
# Copyright 2026 ludolpif <ludolpif@ass-project.org> and ASS contributors.

"""
Run this script inside an interactive graphical session (Windows desktop, Wayland, macOS)
on a remote test machine so `ass/remote.py --gui --timeout <sec>` can execute `manage.py`
actions inside that graphical session without arbitrary shell execution.

Security boundaries:
- Binds strictly to 127.0.0.1 (loopback only).
- Synchronous, single-request-at-a-time TCP JSON-line server (no async).
- Only allows whitelisted `manage.py` actions via subprocess(..., shell=False).
- Requires an explicit positive `timeout_sec` <= max_timeout on every request.
"""

import argparse
import json
import logging
import os
import socket
import subprocess
import sys
from pathlib import Path

if sys.version_info < (3, 11):
    print("Python 3.11+ is needed, sorry.", file=sys.stderr)
    sys.exit(1)

ALLOWED_ACTIONS = frozenset({
    "doctor",
    "setup",
    "tree",
    "version",
    "clean",
    "configure",
    "make",
    "test",
    "codesign",
    "install",
    "bundle",
})
ALLOWED_ENV_KEYS = frozenset({"BUILD_TYPE", "VERBOSE", "PREFIX", "DESTDIR", "MANIFEST_DIR"})

logger = logging.getLogger("gui_runner")


def _handle_request(req: dict, manage_py: Path, max_timeout: int) -> dict:
    args = req.get("args")
    timeout_sec = req.get("timeout_sec")
    req_env = req.get("env") or {}

    if not isinstance(args, list) or not args or not all(isinstance(a, str) for a in args):
        return {"ok": False, "rc": 2, "timed_out": False, "stdout": "", "stderr": "Invalid or empty 'args' list."}

    action = args[0]
    if action not in ALLOWED_ACTIONS:
        return {
            "ok": False,
            "rc": 2,
            "timed_out": False,
            "stdout": "",
            "stderr": f"Action '{action}' is not allowed. Allowed: {sorted(ALLOWED_ACTIONS)}",
        }

    if not isinstance(timeout_sec, (int, float)) or timeout_sec <= 0 or timeout_sec > max_timeout:
        return {
            "ok": False,
            "rc": 2,
            "timed_out": False,
            "stdout": "",
            "stderr": f"Missing or invalid 'timeout_sec' (must be > 0 and <= {max_timeout}).",
        }

    env = os.environ.copy()
    if isinstance(req_env, dict):
        for k, v in req_env.items():
            if k in ALLOWED_ENV_KEYS and isinstance(v, str):
                env[k] = v

    cmd = [sys.executable, str(manage_py), *args]
    logger.info(f"Running (timeout={timeout_sec}s): {cmd}")
    try:
        res = subprocess.run(
            cmd,
            cwd=manage_py.parent,
            env=env,
            capture_output=True,
            text=True,
            timeout=float(timeout_sec),
            shell=False,
        )
        return {
            "ok": res.returncode == 0,
            "rc": res.returncode,
            "timed_out": False,
            "stdout": res.stdout,
            "stderr": res.stderr,
        }
    except subprocess.TimeoutExpired as exc:
        return {
            "ok": False,
            "rc": 124,
            "timed_out": True,
            "stdout": exc.stdout.decode("utf-8", errors="replace") if isinstance(exc.stdout, bytes) else (exc.stdout or ""),
            "stderr": (exc.stderr.decode("utf-8", errors="replace") if isinstance(exc.stderr, bytes) else (exc.stderr or ""))
            + f"\nTimed out after {timeout_sec}s.\n",
        }


def serve(port: int, manage_py: Path, max_timeout: int) -> None:
    if not manage_py.is_file():
        raise FileNotFoundError(f"manage.py not found at {manage_py}")

    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as srv:
        srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        srv.bind(("127.0.0.1", port))
        srv.listen(4)
        logger.info(f"Listening on 127.0.0.1:{port} (manage.py={manage_py}, max_timeout={max_timeout}s)")

        while True:
            conn, addr = srv.accept()
            with conn:
                try:
                    raw = b""
                    while not raw.endswith(b"\n"):
                        chunk = conn.recv(65536)
                        if not chunk:
                            break
                        raw += chunk
                        if len(raw) > 1_048_576:
                            raise ValueError("Request payload too large")
                    if not raw:
                        continue
                    req = json.loads(raw.decode("utf-8"))
                    resp = _handle_request(req, manage_py, max_timeout)
                except Exception as exc:
                    resp = {"ok": False, "rc": 2, "timed_out": False, "stdout": "", "stderr": str(exc)}
                payload = (json.dumps(resp) + "\n").encode("utf-8")
                conn.sendall(payload)


def main() -> None:
    default_manage = Path(__file__).resolve().parent.parent / "manage.py"
    parser = argparse.ArgumentParser(description="Synchronous loopback manage.py runner for graphical sessions.")
    parser.add_argument("--port", type=int, default=19789, help="Loopback TCP port (default: 19789)")
    parser.add_argument("--manage-py", type=Path, default=default_manage, help="Path to ass/manage.py")
    parser.add_argument("--max-timeout", type=int, default=600, help="Maximum allowed timeout_sec per request (default: 600)")
    args = parser.parse_args()

    logging.basicConfig(format="%(asctime)s %(levelname)s %(name)s: %(message)s", level=logging.INFO)
    serve(args.port, args.manage_py.resolve(), args.max_timeout)


if __name__ == "__main__":
    main()
