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
on a remote test machine so `ass/remote.py <host> <action> --gui --timeout <sec>` can execute `manage.py`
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
import signal
import socket
import subprocess
import sys
import threading
from pathlib import Path

logger = logging.getLogger("gui_runner")

if sys.version_info < (3, 7):
    logger.error("Python 3.7+ is needed, sorry.")
    sys.exit(1)

ALLOWED_ACTIONS = frozenset({
    "doctor",
    "setup",
    "tree",
    "version",
    "clean",
    "build",
    "test",
    "codesign",
    "install",
    "bundle",
})
ALLOWED_ENV_KEYS = frozenset({"BUILD_TYPE", "VERBOSE", "PREFIX", "DESTDIR", "MANIFEST_DIR"})

_active_lock = threading.Lock()
_active_pids: set[int] = set()
_run_lock = threading.Lock()


def _kill_pid_tree(pid: int) -> bool:
    """Terminate a spawned process and all of its descendants."""
    try:
        if sys.platform == "win32":
            res = subprocess.run(
                ["taskkill", "/F", "/T", "/PID", str(pid)],
                capture_output=True,
                text=True,
                check=False,
            )
            return res.returncode == 0
        try:
            os.killpg(pid, signal.SIGTERM)
        except ProcessLookupError:
            return False
        except PermissionError:
            os.kill(pid, signal.SIGTERM)
        return True
    except Exception as exc:
        logger.warning(f"Failed to kill process tree {pid}: {exc}")
        return False


def _kill_all_active() -> list[int]:
    """Kill every currently tracked child process tree spawned by this runner, plus any orphaned ass* processes."""
    with _active_lock:
        pids = sorted(_active_pids)
    killed: list[int] = []
    for pid in pids:
        if _kill_pid_tree(pid):
            killed.append(pid)
    if sys.platform == "win32":
        for img in ("ass.exe", "ass-tx.exe", "ass-tx-ui.exe", "ass-browser-host.exe", "ass-projectm-host.exe"):
            subprocess.run(["taskkill", "/F", "/IM", img], capture_output=True, text=True, check=False)
    return killed


def _handle_request(req: dict, manage_py: Path, max_timeout: int) -> dict:
    if req.get("control") == "kill":
        killed = _kill_all_active()
        msg = f"Killed active process tree(s): {killed}\n" if killed else "No active child processes to kill.\n"
        logger.info(msg.strip())
        return {"ok": True, "rc": 0, "timed_out": False, "killed": killed, "stdout": msg, "stderr": ""}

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
    env.setdefault("ASS_NO_MSGBOX", "1")
    if isinstance(req_env, dict):
        for k, v in req_env.items():
            if k in ALLOWED_ENV_KEYS and isinstance(v, str):
                env[k] = v

    cmd = [sys.executable, str(manage_py), *args]
    with _run_lock:
        logger.info(f"Running (timeout={timeout_sec}s): {cmd}")
        popen_kwargs: dict = {
            "cwd": manage_py.parent,
            "env": env,
            "stdout": subprocess.PIPE,
            "stderr": subprocess.PIPE,
            "text": True,
            "shell": False,
        }
        if sys.platform == "win32":
            popen_kwargs["creationflags"] = getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
        else:
            popen_kwargs["start_new_session"] = True

        proc = subprocess.Popen(cmd, **popen_kwargs)
        with _active_lock:
            _active_pids.add(proc.pid)
        try:
            stdout, stderr = proc.communicate(timeout=float(timeout_sec))
            return {
                "ok": proc.returncode == 0,
                "rc": proc.returncode,
                "timed_out": False,
                "stdout": stdout or "",
                "stderr": stderr or "",
            }
        except subprocess.TimeoutExpired:
            _kill_pid_tree(proc.pid)
            try:
                stdout, stderr = proc.communicate(timeout=5.0)
            except subprocess.TimeoutExpired:
                proc.kill()
                stdout, stderr = proc.communicate()
            return {
                "ok": False,
                "rc": 124,
                "timed_out": True,
                "stdout": stdout or "",
                "stderr": (stderr or "") + f"\nTimed out after {timeout_sec}s (process tree terminated).\n",
            }
        finally:
            with _active_lock:
                _active_pids.discard(proc.pid)


def _handle_conn(conn: socket.socket, manage_py: Path, max_timeout: int) -> None:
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
                return
            req = json.loads(raw.decode("utf-8"))
            resp = _handle_request(req, manage_py, max_timeout)
        except Exception as exc:
            resp = {"ok": False, "rc": 2, "timed_out": False, "stdout": "", "stderr": str(exc)}
        payload = (json.dumps(resp) + "\n").encode("utf-8")
        conn.sendall(payload)


def serve(port: int, manage_py: Path, max_timeout: int) -> None:
    if not manage_py.is_file():
        raise FileNotFoundError(f"manage.py not found at {manage_py}")

    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as srv:
        srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        srv.bind(("127.0.0.1", port))
        srv.listen(8)
        logger.info(f"Listening on 127.0.0.1:{port} (manage.py={manage_py}, max_timeout={max_timeout}s)")

        while True:
            conn, _ = srv.accept()
            t = threading.Thread(target=_handle_conn, args=(conn, manage_py, max_timeout), daemon=True)
            t.start()


def send_request(port: int, socket_timeout: int) -> int:
    """Read one JSON request from stdin, forward it to the local gui_runner daemon, and exit with its rc."""
    raw = sys.stdin.read().strip()
    if not raw:
        sys.stderr.write("[gui_runner] Empty request on stdin.\n")
        return 2
    s = socket.create_connection(("127.0.0.1", port), timeout=10)
    s.settimeout(socket_timeout)
    s.sendall((raw + "\n").encode("utf-8"))
    buf = b""
    while not buf.endswith(b"\n"):
        c = s.recv(65536)
        if not c:
            break
        buf += c
    s.close()
    resp = json.loads(buf.decode("utf-8"))
    sys.stdout.write(resp.get("stdout", ""))
    sys.stderr.write(resp.get("stderr", ""))
    return int(resp.get("rc", 1))


def main() -> None:
    default_manage = Path(__file__).resolve().parent.parent / "manage.py"
    parser = argparse.ArgumentParser(description="Synchronous loopback manage.py runner for graphical sessions.")
    parser.add_argument("--port", type=int, default=19789, help="Loopback TCP port (default: 19789)")
    parser.add_argument("--manage-py", type=Path, default=default_manage, help="Path to ass/manage.py")
    parser.add_argument("--max-timeout", type=int, default=600, help="Maximum allowed timeout_sec per request (default: 600)")
    parser.add_argument("--send", action="store_true", help="Client mode: read JSON request from stdin and send to daemon")
    parser.add_argument("--socket-timeout", type=int, default=45, help="Client socket timeout in seconds (default: 45)")
    args = parser.parse_args()

    if args.send:
        raise SystemExit(send_request(args.port, args.socket_timeout))

    logging.basicConfig(format="%(asctime)s %(levelname)s %(name)s: %(message)s", level=logging.INFO)
    serve(args.port, args.manage_py.resolve(), args.max_timeout)


if __name__ == "__main__":
    main()
