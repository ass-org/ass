#!/usr/bin/env python3
# ASS (Advanced Streaming Software) - multi-OS SSH & containers build/test orchestrator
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

from __future__ import annotations
import argparse
import concurrent.futures
import fnmatch
import json
import logging
import os
import shlex
import shutil
import subprocess
import sys
import tarfile
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

logger = logging.getLogger(__name__)
ROOT_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT_DIR / "scripts"))

if sys.version_info < (3, 9):
    logger.error("Python 3.9+ is needed, sorry.")
    sys.exit(1)
if sys.version_info < (3, 11):
    import tomli as tomllib
else:
    import tomllib

WORKSPACE_DIR = ROOT_DIR.parent
DEFAULT_CONFIG = ROOT_DIR / "meta" / "remote.toml"


@dataclass
class RemoteHost:
    name: str
    ssh: str = ""
    os_name: str = "linux"
    workspace: str = ""
    transport: str = "ssh"
    container: str | None = None
    python: str = "python3"
    shell: str = "bash"
    has_gpu: bool = False
    gui_runner_port: int | None = None
    sync_projects: list[str] | None = None
    env: dict[str, str] = field(default_factory=dict)


@dataclass
class RemoteConfig:
    sync_excludes: list[str]
    default_dist: str
    default_from_source: bool
    default_build_type: str
    default_manage_verbose: bool
    hosts: dict[str, RemoteHost]


def load_remote_config(path: Path) -> RemoteConfig:
    if not path.is_file():
        example = ROOT_DIR / "meta" / "remote.example.toml"
        raise FileNotFoundError(
            f"Remote config not found: {path}\n"
            f"Copy the example first:\n  cp {example} {DEFAULT_CONFIG}"
        )
    with path.open("rb") as f:
        data = tomllib.load(f)

    defaults = data.get("defaults", {})
    default_sync_projects = list(defaults["sync_projects"]) if "sync_projects" in defaults else None
    hosts: dict[str, RemoteHost] = {}
    for name, cfg in data.get("hosts", {}).items():
        transport = cfg.get("transport", "ssh")
        hosts[name] = RemoteHost(
            name=name,
            ssh=cfg.get("ssh", ""),
            os_name=cfg.get("os", "linux"),
            workspace=cfg.get("workspace", str(WORKSPACE_DIR) if transport != "ssh" else ""),
            transport=transport,
            container=cfg.get("container"),
            python=cfg.get("python", "python3"),
            shell=cfg.get("shell", "bash"),
            has_gpu=bool(cfg.get("has_gpu", False)),
            gui_runner_port=int(cfg["gui_runner_port"]) if "gui_runner_port" in cfg else None,
            sync_projects=list(cfg["sync_projects"]) if "sync_projects" in cfg else default_sync_projects,
            env={str(k): str(v) for k, v in cfg.get("env", {}).items()},
        )
    return RemoteConfig(
        sync_excludes=list(defaults.get("sync_excludes", [".git", "__pycache__"])),
        default_dist=str(defaults.get("default_dist", "portable")),
        default_from_source=bool(defaults.get("default_from_source", True)),
        default_build_type=str(defaults.get("default_build_type", "Debug")),
        default_manage_verbose=bool(defaults.get("default_manage_verbose", False)),
        hosts=hosts,
    )


def _resolve_hosts(cfg: RemoteConfig, target: str) -> list[RemoteHost]:
    if target == "all":
        return list(cfg.hosts.values())
    if target not in cfg.hosts:
        avail = ", ".join(cfg.hosts.keys()) or "(none)"
        raise KeyError(f"Unknown host '{target}'. Configured hosts: {avail}")
    return [cfg.hosts[target]]


def _env_prefix(host: RemoteHost, extra_env: dict[str, str] | None = None) -> str:
    merged = dict(host.env)
    if extra_env:
        merged.update(extra_env)
    if not merged:
        return ""
    return "export " + " ".join(f"{k}={shlex.quote(v)}" for k, v in merged.items()) + "; "


def _ssh_run(host: RemoteHost, remote_cmd: str, *, check: bool = True) -> int:
    full_cmd = f"{_env_prefix(host)}{remote_cmd}"
    if host.transport == "distrobox":
        cmd = ["distrobox", "enter", host.container or host.name, "--", host.shell, "-lc", full_cmd]
        logger.warning(f"[{host.name}] $ {shlex.join(cmd)}")
        res = subprocess.run(cmd, check=check)
    elif host.transport == "podman":
        cmd = ["podman", "exec", host.container or host.name, host.shell, "-lc", full_cmd]
        logger.warning(f"[{host.name}] $ {shlex.join(cmd)}")
        res = subprocess.run(cmd, check=check)
    elif host.os_name == "win32":
        bash_exe = r'"C:\Program Files\Git\bin\bash.exe"'
        cmd = ["ssh", host.ssh, f"{bash_exe} -s"]
        script = f"export PATH=/usr/bin:$PATH\n{full_cmd}\n"
        logger.warning(f"[{host.name}] $ {shlex.join(cmd)} <<'EOF'\n{script}EOF")
        res = subprocess.run(cmd, input=script, text=True, check=check)
    else:
        cmd = ["ssh", host.ssh, full_cmd]
        logger.warning(f"[{host.name}] $ {shlex.join(cmd)}")
        res = subprocess.run(cmd, check=check)
    return res.returncode


def _is_sync_excluded(rel_posix: str, name: str, excludes: list[str]) -> bool:
    for pat in excludes:
        norm = pat.strip("/")
        if not norm:
            continue
        if "/" in norm:
            # Anchored, segment-wise glob ("ass-*/third_party" does not match "ass-sdk/include/third_party")
            rel_parts, pat_parts = rel_posix.split("/"), norm.split("/")
            if len(rel_parts) == len(pat_parts) and all(fnmatch.fnmatch(r, q) for r, q in zip(rel_parts, pat_parts)):
                return True
        else:
            if name == norm or fnmatch.fnmatch(name, norm):
                return True
    return False


def _known_projects() -> set[str]:
    """Project names from the manifest (MANIFEST_DIR or meta/), plus the orchestrator itself ('ass')."""
    mf = os.getenv("MANIFEST_DIR")
    path = (Path(mf).resolve() if mf else ROOT_DIR / "meta") / "manifest.repo.toml"
    names = {"ass"}
    if path.is_file():
        with path.open("rb") as f:
            names |= set(tomllib.load(f).get("projects", {}))
    return names


def _validate_project_names(parser: argparse.ArgumentParser, names: list[str], allow_all: bool) -> None:
    known = _known_projects()
    bad = [n for n in names if not (allow_all and n == "all") and n.removeprefix("ass-") not in known and n not in known]
    if bad:
        parser.error(f"unknown project(s): {', '.join(bad)} (known: {', '.join(sorted(known))}{', all' if allow_all else ''})")


def _compute_sync_excludes(
    cfg: RemoteConfig,
    host: RemoteHost,
    only_projects: list[str] | None = None,
    exclude_projects: list[str] | None = None,
) -> list[str]:
    excludes = list(cfg.sync_excludes)
    effective_only = only_projects if only_projects is not None else host.sync_projects
    if effective_only is not None and "all" not in effective_only:
        allowed = {"ass"}
        for p in effective_only:
            allowed.add(p)
            if not p.startswith("ass"):
                allowed.add(f"ass-{p}")
        for entry in WORKSPACE_DIR.iterdir():
            if entry.is_dir() and (entry.name == "ass" or entry.name.startswith("ass-")):
                if entry.name not in allowed:
                    excludes.append(entry.name)
    if exclude_projects:
        for p in exclude_projects:
            excludes.append(p)
            if not p.startswith("ass"):
                excludes.append(f"ass-{p}")
    return excludes


def sync_workspace(
    cfg: RemoteConfig,
    host: RemoteHost,
    only_projects: list[str] | None = None,
    exclude_projects: list[str] | None = None,
) -> None:
    """
    Strictly ONE-WAY sync from local WORKSPACE_DIR to host.workspace:
    - Linux/macOS: rsync -az --delete
    - Windows (win32): clean remote source dirs then stream symlink-free tar.gz over SSH
    """
    excludes = _compute_sync_excludes(cfg, host, only_projects, exclude_projects)
    if host.transport != "ssh":
        if Path(host.workspace).resolve() == WORKSPACE_DIR.resolve():
            logger.info(f"[{host.name}] Skipping sync (container shares local workspace).")
            return
        cmd = ["rsync", "-az", "--delete"]
        for excl in excludes:
            cmd += ["--exclude", excl]
        cmd += [f"{WORKSPACE_DIR}/", f"{host.workspace}/"]
        logger.warning(f"[{host.name}] $ {shlex.join(cmd)}")
        subprocess.run(cmd, check=True)
        return
    if host.os_name == "win32":
        ws_q = shlex.quote(host.workspace)
        # Only wipe project dirs that are actually part of this sync; excluded ones are left untouched.
        synced_dirs = sorted(
            e.name
            for e in WORKSPACE_DIR.iterdir()
            if e.is_dir() and (e.name == "ass" or e.name.startswith("ass-")) and not _is_sync_excluded(e.name, e.name, excludes)
        )
        dirs_q = " ".join(f"{ws_q}/{shlex.quote(d)}" for d in synced_dirs)
        _ssh_run(
            host,
            f"mkdir -p {ws_q} && "
            f"for d in {dirs_q}; do "
            f"if [ -d \"$d\" ]; then /usr/bin/find \"$d\" -mindepth 1 -maxdepth 1 "
            f"! -name 'build-win' ! -name 'download' ! -name 'third_party' ! -name 'external' ! -name '.git' -exec rm -rf {{}} +; fi; done",
        )
        bash_exe = r'"C:\Program Files\Git\bin\bash.exe"'
        extract_cmd = f'{bash_exe} -c "tar -xzf - -C {host.workspace}"'
        logger.warning(f"[{host.name}] $ <tarfile stream (no symlinks)> | ssh {host.ssh} {extract_cmd}")
        p2 = subprocess.Popen(["ssh", host.ssh, extract_cmd], stdin=subprocess.PIPE)
        skipped_symlinks = 0
        try:
            assert p2.stdin is not None
            with tarfile.open(fileobj=p2.stdin, mode="w|gz") as tf:
                for dirpath, dirnames, filenames in os.walk(WORKSPACE_DIR, followlinks=False):
                    dp = Path(dirpath)
                    rel_dir = dp.relative_to(WORKSPACE_DIR)
                    kept_dirs: list[str] = []
                    for d in sorted(dirnames):
                        full_d = dp / d
                        rel_d = (rel_dir / d).as_posix() if rel_dir != Path(".") else d
                        if full_d.is_symlink():
                            skipped_symlinks += 1
                            continue
                        if _is_sync_excluded(rel_d, d, excludes):
                            continue
                        kept_dirs.append(d)
                    dirnames[:] = kept_dirs
                    for f in sorted(filenames):
                        full_f = dp / f
                        rel_f = (rel_dir / f).as_posix() if rel_dir != Path(".") else f
                        if full_f.is_symlink():
                            skipped_symlinks += 1
                            continue
                        if _is_sync_excluded(rel_f, f, excludes):
                            continue
                        tf.add(full_f, arcname=rel_f, recursive=False)
            p2.stdin.close()
        except Exception:
            if p2.stdin:
                p2.stdin.close()
            p2.wait()
            raise
        rc2 = p2.wait()
        if skipped_symlinks:
            logger.info(f"[{host.name}] Skipped {skipped_symlinks} symlink(s) during win32 sync.")
        if rc2 != 0:
            raise RuntimeError(f"tar-over-ssh sync failed (ssh={rc2})")
        return

    _ssh_run(host, f"mkdir -p {shlex.quote(host.workspace)}")
    if not shutil.which("rsync"):
        raise RuntimeError("rsync is required in PATH for one-way remote sync.")

    cmd = ["rsync", "-az", "--delete"]
    for excl in excludes:
        cmd += ["--exclude", excl]
    if logger.isEnabledFor(logging.INFO):
        cmd.append("--itemize-changes")
    cmd += [f"{WORKSPACE_DIR}/", f"{host.ssh}:{host.workspace}/"]
    logger.warning(f"[{host.name}] $ {shlex.join(cmd)}")
    subprocess.run(cmd, check=True)


def run_manage_via_gui_runner(
    host: RemoteHost,
    manage_args: list[str],
    build_type: str,
    timeout_sec: int,
    *,
    manage_verbose: bool = False,
) -> None:
    if not host.gui_runner_port:
        raise RuntimeError(
            f"Host '{host.name}' has no 'gui_runner_port' configured in meta/remote.toml."
        )
    if timeout_sec <= 0:
        raise ValueError("--timeout must be a positive integer when using --gui.")

    req_env = {"BUILD_TYPE": build_type}
    if manage_verbose:
        req_env["VERBOSE"] = "1"
    payload = json.dumps({
        "args": manage_args,
        "timeout_sec": timeout_sec,
        "env": req_env,
    })
    client_py = (
        "import json, socket, sys; "
        f"s = socket.create_connection(('127.0.0.1', {host.gui_runner_port}), timeout=10); "
        f"s.settimeout({timeout_sec + 15}); "
        f"s.sendall(({payload!r} + '\\n').encode('utf-8')); "
        "buf = b''; "
        "\nwhile not buf.endswith(b'\\n'):\n"
        " c = s.recv(65536)\n"
        " if not c: break\n"
        " buf += c\n"
        "s.close(); "
        "r = json.loads(buf.decode('utf-8')); "
        "sys.stdout.write(r.get('stdout', '')); "
        "sys.stderr.write(r.get('stderr', '')); "
        "sys.exit(int(r.get('rc', 1)))"
    )
    remote_cmd = f"{shlex.quote(host.python)} -c {shlex.quote(client_py)}"
    _ssh_run(host, remote_cmd)


def kill_via_gui_runner(host: RemoteHost) -> None:
    if not host.gui_runner_port:
        raise RuntimeError(
            f"Host '{host.name}' has no 'gui_runner_port' configured in meta/remote.toml."
        )
    payload = json.dumps({"control": "kill"})
    client_py = (
        "import json, socket, sys; "
        f"s = socket.create_connection(('127.0.0.1', {host.gui_runner_port}), timeout=10); "
        "s.settimeout(15); "
        f"s.sendall(({payload!r} + '\\n').encode('utf-8')); "
        "buf = b''; "
        "\nwhile not buf.endswith(b'\\n'):\n"
        " c = s.recv(65536)\n"
        " if not c: break\n"
        " buf += c\n"
        "s.close(); "
        "r = json.loads(buf.decode('utf-8')); "
        "sys.stdout.write(r.get('stdout', '')); "
        "sys.stderr.write(r.get('stderr', '')); "
        "sys.exit(int(r.get('rc', 1)))"
    )
    remote_cmd = f"{shlex.quote(host.python)} -c {shlex.quote(client_py)}"
    _ssh_run(host, remote_cmd)


def run_manage(
    host: RemoteHost,
    action: str,
    project: str,
    dist: str,
    build_type: str,
    extra_args: list[str],
    *,
    from_source: bool = False,
    manage_verbose: bool = False,
    use_gui: bool = False,
    timeout_sec: int | None = None,
) -> None:
    manage_args = [action, project, f"--dist={dist}"]
    if from_source and action in ("setup", "build") and "--from-source" not in extra_args:
        manage_args.append("--from-source")
    manage_args.extend(extra_args)
    if manage_verbose and "-v" not in manage_args and "--verbose" not in manage_args:
        manage_args.append("-v")
    if action == "test" and not host.has_gpu and not use_gui and "--without-gpu" not in extra_args:
        manage_args.append("--without-gpu")
    if use_gui:
        if timeout_sec is None:
            raise ValueError("--timeout <seconds> is required when using --gui.")
        run_manage_via_gui_runner(host, manage_args, build_type, timeout_sec, manage_verbose=manage_verbose)
        return
    remote_cmd = (
        f"cd {shlex.quote(host.workspace)}/ass && "
        f"BUILD_TYPE={shlex.quote(build_type)} "
        f"{shlex.join([host.python, './manage.py', *manage_args])}"
    )
    _ssh_run(host, remote_cmd)


def _fetch_remote_dir(host: RemoteHost, remote_dir: str, local_dir: Path, *, delete: bool = False, check: bool = True) -> None:
    local_dir.mkdir(parents=True, exist_ok=True)
    if host.transport != "ssh":
        if Path(remote_dir).resolve() == local_dir.resolve():
            logger.info(f"[{host.name}] Skipping fetch (container shares local directory {local_dir}).")
            return
        cmd = ["rsync", "-az"]
        if delete:
            cmd.append("--delete")
        cmd += [f"{remote_dir}/", f"{local_dir}/"]
        logger.warning(f"[{host.name}] $ {shlex.join(cmd)}")
        subprocess.run(cmd, check=check)
        return
    if host.os_name == "win32":
        bash_exe = r'"C:\Program Files\Git\bin\bash.exe"'
        remote_tar = f'{bash_exe} -c "tar -czf - -C {remote_dir} ."'
        logger.warning(f"[{host.name}] $ ssh {host.ssh} {remote_tar} | tar -xzf - -C {local_dir}")
        p1 = subprocess.Popen(["ssh", host.ssh, remote_tar], stdout=subprocess.PIPE)
        p2 = subprocess.Popen(["tar", "-xzf", "-", "-C", str(local_dir)], stdin=p1.stdout)
        if p1.stdout:
            p1.stdout.close()
        rc2 = p2.wait()
        rc1 = p1.wait()
        if check and (rc1 != 0 or rc2 != 0):
            raise RuntimeError(f"tar-over-ssh fetch failed (ssh={rc1}, tar={rc2})")
        return
    cmd = ["rsync", "-az"]
    if delete:
        cmd.append("--delete")
    cmd += [f"{host.ssh}:{remote_dir}/", f"{local_dir}/"]
    logger.warning(f"[{host.name}] $ {shlex.join(cmd)}")
    subprocess.run(cmd, check=check)


def fetch_artifacts(host: RemoteHost) -> None:
    _fetch_remote_dir(host, f"{host.workspace}/artifacts", WORKSPACE_DIR / "artifacts")


def fetch_captures(host: RemoteHost, build_type: str = "Debug") -> None:
    os_build_dirs = {
        "linux": "build-lin",
        "darwin": "build-mac",
        "win32": "build-win",
    }
    if host.container == "steamrt4":
        bdir = "build-steamrt4"
    else:
        bdir = os_build_dirs.get(host.os_name, "build-lin")
    remote_cap = f"{host.workspace}/ass-desktop/{bdir}/{build_type}/data/captures"
    local_dst = WORKSPACE_DIR / "artifacts" / f"captures-{host.name}"
    _fetch_remote_dir(host, remote_cap, local_dst, check=False)


def run_functional_tests(
    cfg: RemoteConfig,
    host: RemoteHost,
    extra_args: list[str],
    fetch: bool,
) -> None:
    remote_out = f"{host.workspace}/artifacts/functional-{host.name}"
    if "--ass-bin" not in extra_args:
        btype = cfg.default_build_type
        if host.os_name == "win32":
            ass_bin = f"{host.workspace}/ass-desktop/build-win/out/{btype}/ass.exe"
        elif host.os_name == "darwin":
            ass_bin = f"{host.workspace}/ass-desktop/build-mac/build/{btype}/ass"
        else:
            ass_bin = f"{host.workspace}/ass-desktop/build-lin/{btype}/ass"
        extra_args = ["--ass-bin", ass_bin, *extra_args]
    cmd_parts = [
        host.python,
        "tests/functional/run_functional_tests.py",
        "--out-dir",
        remote_out,
        *extra_args,
    ]
    rc = _ssh_run(
        host,
        f"cd {shlex.quote(host.workspace)}/ass-desktop && {shlex.join(cmd_parts)}",
        check=False,
    )
    if fetch:
        local_dst = WORKSPACE_DIR / "artifacts" / f"functional-{host.name}"
        _fetch_remote_dir(host, remote_out, local_dst, delete=True, check=False)
        logger.info(f"[{host.name}] Fetched functional test report -> {local_dst}")
    if rc != 0:
        raise RuntimeError(f"Functional tests failed on {host.name} (exit={rc})")


def _execute_across_hosts(
    hosts: list[RemoteHost],
    fn: Callable[[RemoteHost], None],
    parallel: bool,
) -> None:
    results: list[tuple[str, str, bool, float, str]] = []

    def _run_one(h: RemoteHost) -> tuple[str, str, bool, float, str]:
        t0 = time.monotonic()
        try:
            fn(h)
            return (h.name, h.os_name, True, time.monotonic() - t0, "")
        except Exception as exc:
            return (h.name, h.os_name, False, time.monotonic() - t0, str(exc))

    if parallel and len(hosts) > 1:
        with concurrent.futures.ThreadPoolExecutor(max_workers=len(hosts)) as pool:
            futs = [pool.submit(_run_one, h) for h in hosts]
            for fut in concurrent.futures.as_completed(futs):
                results.append(fut.result())
    else:
        for h in hosts:
            results.append(_run_one(h))

    if len(hosts) > 1:
        print("\n=== Remote Execution Summary ===")
        for name, os_name, ok, dt, err in sorted(results, key=lambda r: r[0]):
            status = "PASS" if ok else "FAIL"
            line = f"  [{status}] {name:14s} ({os_name:6s})  {dt:5.1f}s"
            if err:
                line += f"  -> {err}"
            print(line)

    if any(not r[2] for r in results):
        sys.exit(1)


def _complete(topic: str) -> None:
    """Hidden helper for shell completion scripts: print one candidate per line (never fails loudly)."""
    if topic == "hosts":
        cfg_path = Path(os.getenv("REMOTE_CONFIG", str(DEFAULT_CONFIG)))
        if cfg_path.is_file():
            print("\n".join(load_remote_config(cfg_path).hosts))
    elif topic == "projects":
        print("\n".join(sorted(_known_projects() - {"ass"})))


def main() -> None:
    if len(sys.argv) >= 3 and sys.argv[1] == "_complete":
        _complete(sys.argv[2])
        return
    parser = argparse.ArgumentParser(
        prog="./remote.py",
        description="One-way sync & remote multi-OS build/test orchestration over SSH & containers.",
        epilog="Special command: './remote.py list' lists configured remote hosts.",
    )
    parser.add_argument("--config", type=Path, default=None, help="Path to remote.toml (default: meta/remote.toml)")
    parser.add_argument("-v", "--verbose", action="store_true", help="Enable verbose logging")
    parser.add_argument("--parallel", action="store_true", help="Run multi-host ('all') commands in parallel")
    parser.add_argument("host", help="Host name from remote.toml, 'all', or 'list'")
    sub = parser.add_subparsers(dest="command", metavar="<command>")

    p_sync = sub.add_parser("sync", help="One-way sync local workspace (with --delete) to host(s)")
    p_sync.add_argument("projects", nargs="*", default=[],
                        help="Projects to sync (plus 'ass'). Omit for the host's sync_projects default (remote.toml), 'all' for everything")
    p_sync.add_argument("--exclude-projects", nargs="+", default=None, help="Exclude these projects from sync")

    forwarded_actions = (
        "build", "bundle", "clean", "docs", "doctor", "install",
        "lint", "package", "profile", "qa", "setup", "specs", "test",
    )
    for act in forwarded_actions:
        p_act = sub.add_parser(act, help=f"Forward 'manage.py {act}' to host(s)")
        p_act.add_argument("project", nargs="?", default="desktop", help="Project name or 'all' (default: desktop)")
        p_act.add_argument("--gui", action="store_true", help="Dispatch manage.py via remote gui_runner.py (requires --timeout)")
        p_act.add_argument("--timeout", type=int, default=None, help="Mandatory timeout in seconds when using --gui")
        p_act.add_argument("--dist", default=None, help="Override manage.py --dist (portable|installer|distro)")
        p_act.add_argument("--from-source", action="store_true", default=None, help="Pass --from-source to manage.py setup/build")
        p_act.add_argument("--build-type", default=None, help="Override BUILD_TYPE (Debug|RelWithDebInfo)")

    p_verify = sub.add_parser("verify", help="Run setup -> build -> test -> install -> bundle on host(s)")
    p_verify.add_argument("project", nargs="?", default="desktop", help="Project name or 'all' (default: desktop)")
    p_verify.add_argument("--dist", default=None, help="Override manage.py --dist (portable|installer|distro)")
    p_verify.add_argument("--from-source", action="store_true", default=None, help="Pass --from-source to manage.py setup/build")
    p_verify.add_argument("--build-type", default=None, help="Override BUILD_TYPE (Debug|RelWithDebInfo)")
    p_verify.add_argument("--fetch", action="store_true", help="Fetch produced artifacts back to local artifacts/")

    p_clean = sub.add_parser("clean-build", help="Wipe remote build/install dirs then run full verify")
    p_clean.add_argument("project", nargs="?", default="desktop", help="Project name or 'all' (default: desktop)")
    p_clean.add_argument("--dist", default=None, help="Override manage.py --dist (portable|installer|distro)")
    p_clean.add_argument("--from-source", action="store_true", default=None, help="Pass --from-source to manage.py setup/build")
    p_clean.add_argument("--build-type", default=None, help="Override BUILD_TYPE (Debug|RelWithDebInfo)")
    p_clean.add_argument("--fetch", action="store_true", help="Fetch produced artifacts back to local artifacts/")

    p_ft = sub.add_parser("functional-test", help="Run real-GPU functional test suite on a host and fetch report")
    p_ft.add_argument("--no-fetch", action="store_true", help="Do not fetch report/screenshots back locally")
    p_ft.add_argument("extra", nargs=argparse.REMAINDER, help="Extra arguments forwarded to run_functional_tests.py")

    sub.add_parser("fetch-artifacts", help="Fetch remote artifacts/ into local workspace artifacts/")
    p_fc = sub.add_parser("fetch-captures", help="Fetch conventional desktop data/captures/ into local artifacts/captures-<host>/")
    p_fc.add_argument("--build-type", default=None, help="Override BUILD_TYPE (Debug|RelWithDebInfo)")

    sub.add_parser("gui-kill", help="Kill active child process tree(s) spawned by remote gui_runner.py")

    p_cmd = sub.add_parser("cmd", help="Run an arbitrary shell command on a host (with its configured env)")
    p_cmd.add_argument("remote_args", nargs=argparse.REMAINDER, help="Command to execute on remote host")

    raw_argv = sys.argv[1:]
    if "--" in raw_argv:
        sep_idx = raw_argv.index("--")
        argv_main, argv_extra = raw_argv[:sep_idx], raw_argv[sep_idx + 1:]
    else:
        argv_main, argv_extra = raw_argv, []

    args, unknown = parser.parse_known_args(argv_main)
    if unknown:
        if args.command in (*forwarded_actions, "verify", "clean-build"):
            argv_extra = [*unknown, *argv_extra]
        else:
            parser.error(f"unrecognized arguments: {' '.join(unknown)}")
    logging.basicConfig(
        format="%(levelname)s %(funcName)s: %(message)s",
        level=logging.INFO if args.verbose else logging.WARNING,
    )

    cfg_path = args.config or Path(os.getenv("REMOTE_CONFIG", str(DEFAULT_CONFIG)))
    cfg = load_remote_config(cfg_path)

    if args.host == "list" or args.command == "list":
        for h in cfg.hosts.values():
            gpu = "gpu" if h.has_gpu else "no-gpu"
            print(f"{h.name:14s}  os={h.os_name:8s}  ssh={h.ssh:14s}  {gpu:6s}  ws={h.workspace}")
        return
    if not args.command:
        parser.error("the following arguments are required: command")

    if args.command == "sync":
        _validate_project_names(parser, args.projects, allow_all=True)
        _validate_project_names(parser, args.exclude_projects or [], allow_all=False)
        args.only_projects = None
        if args.projects:
            args.only_projects = list(dict.fromkeys(args.projects))
        _execute_across_hosts(
            _resolve_hosts(cfg, args.host),
            lambda h: sync_workspace(cfg, h, args.only_projects, args.exclude_projects),
            args.parallel,
        )
        return

    if args.command in forwarded_actions:
        act_name = args.command
        dist = args.dist or cfg.default_dist
        from_source = cfg.default_from_source if args.from_source is None else args.from_source
        btype = args.build_type or os.getenv("BUILD_TYPE", cfg.default_build_type)
        extra = argv_extra

        def _do_run(h: RemoteHost) -> None:
            run_manage(
                h,
                act_name,
                args.project,
                dist,
                btype,
                extra,
                from_source=from_source,
                manage_verbose=cfg.default_manage_verbose,
                use_gui=args.gui,
                timeout_sec=args.timeout,
            )

        _execute_across_hosts(_resolve_hosts(cfg, args.host), _do_run, args.parallel)
        return

    if args.command in ("verify", "clean-build"):
        dist = args.dist or cfg.default_dist
        from_source = cfg.default_from_source if args.from_source is None else args.from_source
        btype = args.build_type or os.getenv("BUILD_TYPE", cfg.default_build_type)
        is_clean = args.command == "clean-build"

        def _do_verify(h: RemoteHost) -> None:
            if is_clean:
                run_manage(h, "clean", args.project, dist, btype, [], manage_verbose=cfg.default_manage_verbose)
                _ssh_run(h, f"rm -rf {shlex.quote(h.workspace)}/install {shlex.quote(h.workspace)}/artifacts")
            for act in ("setup", "build", "test", "install"):
                run_manage(
                    h,
                    act,
                    args.project,
                    dist,
                    btype,
                    [],
                    from_source=from_source,
                    manage_verbose=cfg.default_manage_verbose,
                )
            _ssh_run(h, f"rm -rf {shlex.quote(h.workspace)}/artifacts")
            run_manage(h, "bundle", args.project, dist, btype, ["--overwrite"], manage_verbose=cfg.default_manage_verbose)
            if args.fetch:
                fetch_artifacts(h)

        _execute_across_hosts(_resolve_hosts(cfg, args.host), _do_verify, args.parallel)
        return

    if args.command == "functional-test":
        host = _resolve_hosts(cfg, args.host)[0]
        extra = argv_extra
        run_functional_tests(cfg, host, extra, fetch=not args.no_fetch)
        return

    if args.command == "fetch-artifacts":
        _execute_across_hosts(_resolve_hosts(cfg, args.host), fetch_artifacts, args.parallel)
        return

    if args.command == "fetch-captures":
        bt = args.build_type or cfg.default_build_type
        _execute_across_hosts(_resolve_hosts(cfg, args.host), lambda h: fetch_captures(h, bt), args.parallel)
        return

    if args.command == "gui-kill":
        _execute_across_hosts(_resolve_hosts(cfg, args.host), kill_via_gui_runner, args.parallel)
        return

    if args.command == "cmd":
        host = _resolve_hosts(cfg, args.host)[0]
        rargs = [a for a in args.remote_args if a != "--"]
        if not rargs:
            parser.error("Provide a command after host, e.g. ./remote.py cmd ass-d13 -- uname -a")
        cmd_str = rargs[0] if len(rargs) == 1 else shlex.join(rargs)
        _ssh_run(host, f"cd {shlex.quote(host.workspace)} && {cmd_str}")
        return


if __name__ == "__main__":
    try:
        main()
    except subprocess.CalledProcessError as exc:
        logging.error(f"Remote command failed (exit {exc.returncode})")
        sys.exit(exc.returncode or 1)
