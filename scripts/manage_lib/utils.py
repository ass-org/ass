# ASS (Advanced Streaming Software) - multi-project multi-os build orchestration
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

import logging
import os
import platform
import shlex
import subprocess
import sys
import tempfile
import urllib.error
import urllib.request
import zipfile
from pathlib import Path
from .model import OSInfo, ProjectConfig

logger = logging.getLogger(__name__)


def detect_os() -> OSInfo:
    if sys.platform == "win32":
        ver = platform.release()
        return OSInfo(sys_platform="win32", pretty=f"windows{ver}", ver=ver, variant=None)

    if sys.platform == "darwin":
        ver = platform.mac_ver()[0]
        return OSInfo(sys_platform="darwin", pretty=f"macos{ver}", ver=ver, variant=None)

    if sys.platform == "linux":
        try:
            osr = platform.freedesktop_os_release() or {}
        except OSError:
            osr = {}
        distro = osr.get("ID", "linux")
        ver = osr.get("VERSION_ID", "")
        pretty = f"{distro}{ver}"
        variant = osr.get("VARIANT")
        sys_plat = "steamrt" if distro == "steamrt" else "linux"
        return OSInfo(sys_platform=sys_plat, pretty=pretty, ver=ver, variant=variant)

    return OSInfo(sys_platform=sys.platform, pretty=sys.platform, ver="", variant=None)


def get_project_dirname(project_name: str) -> str:
    if project_name == "ass":
        return "ass"
    return f"ass-{project_name}"


def run_cmd(cwd: Path, cmd: list[str | Path], *, capture: bool = False) -> str:
    cmd_str = [str(c) for c in cmd]
    logger.info(f"[{cwd.name}] $ {shlex.join(cmd_str)}")
    res = subprocess.run(cmd_str, cwd=cwd, capture_output=capture, text=True, check=True)
    return res.stdout if capture else ""


def git_clone(cwd: Path, repo_base: str, project_name: str, rev: str, depth: int | None = None) -> None:
    dirname = get_project_dirname(project_name)
    url = f"{repo_base.rstrip('/')}/{dirname}"
    cmd: list[str] = ["git", "clone"]
    if depth:
        cmd += ["--depth", str(depth)]
    if rev:
        cmd += ["-b", rev]
    cmd += [url, dirname]
    run_cmd(cwd, cmd)


def git_safe_checkout_and_pull(cwd: Path, rev: str, remote: str = "origin") -> None:
    status = run_cmd(cwd, ["git", "status", "--porcelain"], capture=True)
    if status.strip():
        raise RuntimeError(f"Aborted: uncommitted changes in {cwd}:\n{status.rstrip()}")
    run_cmd(cwd, ["git", "fetch", remote, "--tags"])
    run_cmd(cwd, ["git", "checkout", rev])
    # Only fast-forward pull if on a branch (not detached HEAD / tag)
    branch = run_cmd(cwd, ["git", "rev-parse", "--abbrev-ref", "HEAD"], capture=True).strip()
    if branch != "HEAD":
        run_cmd(cwd, ["git", "pull", "--ff-only", remote, branch])


def git_check_rev_mismatch(proj_dir: Path, expected_rev: str) -> None:
    """Warn if a local git repository is not at the revision declared in the manifest."""
    if not (proj_dir / ".git").exists():
        return
    try:
        exact_tags = run_cmd(proj_dir, ["git", "tag", "--points-at", "HEAD"], capture=True).splitlines()
        branch = run_cmd(proj_dir, ["git", "rev-parse", "--abbrev-ref", "HEAD"], capture=True).strip()
        commit = run_cmd(proj_dir, ["git", "rev-parse", "--short", "HEAD"], capture=True).strip()
    except subprocess.CalledProcessError:
        return

    if expected_rev in exact_tags or expected_rev == branch or commit.startswith(expected_rev):
        logger.info(f"[{proj_dir.name}] local git rev matches manifest ({expected_rev})")
    else:
        current = exact_tags[0] if exact_tags else (branch if branch != "HEAD" else commit)
        logger.warning(
            f"[{proj_dir.name}] local git rev '{current}' does not match manifest rev '{expected_rev}' "
            f"(not touching your working copy; pass --sync to switch)."
        )


def format_ball_filename(
    proj: ProjectConfig,
    os_pretty: str,
    build_type: str,
    kind: str,
) -> str:
    rel = proj.ball_pattern.format(
        rev=proj.rev,
        project=proj.name,
        pkg_rev=proj.pkg_rev,
        os_pretty=os_pretty,
        build_type=build_type,
        kind=kind,
    )
    return Path(rel).name


def format_ball_url(
    proj: ProjectConfig,
    os_pretty: str,
    build_type: str,
    kind: str,
) -> str:
    rel = proj.ball_pattern.format(
        rev=proj.rev,
        project=proj.name,
        pkg_rev=proj.pkg_rev,
        os_pretty=os_pretty,
        build_type=build_type,
        kind=kind,
    )
    return f"{proj.ball_base.rstrip('/')}/{rel.lstrip('/')}"


def try_download_and_extract_zip(url: str, dest_dir: Path) -> bool:
    """
    Download a prebuilt .zip archive and extract it into dest_dir.
    Returns True on success, False if not found (404) or unreachable (chicken-and-egg fallback).
    """
    logger.info(f"Trying prebuilt archive: {url}")
    try:
        with urllib.request.urlopen(url, timeout=15) as resp:
            if resp.status != 200:
                logger.warning(f"Prebuilt archive returned HTTP {resp.status}: {url}")
                return False
            with tempfile.NamedTemporaryFile(suffix=".zip", delete=False) as tmp:
                tmp.write(resp.read())
                tmp_path = Path(tmp.name)
    except urllib.error.HTTPError as e:
        if e.code == 404:
            logger.warning(f"Prebuilt archive not found (404): {url}")
        else:
            logger.warning(f"HTTP error {e.code} fetching prebuilt archive: {url}")
        return False
    except urllib.error.URLError as e:
        logger.warning(f"Network error fetching prebuilt archive ({e.reason}): {url}")
        return False

    try:
        dest_dir.mkdir(parents=True, exist_ok=True)
        with zipfile.ZipFile(tmp_path, "r") as zf:
            zf.extractall(dest_dir)
        logger.info(f"Extracted prebuilt archive into {dest_dir}")
        return True
    finally:
        tmp_path.unlink(missing_ok=True)


def create_zip_archive(src_dirs: list[Path], out_zip: Path, ignore_dirs: set[str] | None = None) -> Path:
    """Create a portable .zip archive from one or more directories."""
    if ignore_dirs is None:
        ignore_dirs = {".git", "__pycache__", "build", "artifacts", ".prebuilts"}
    out_zip.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(out_zip, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for src in src_dirs:
            if not src.is_dir():
                continue
            for root, dirs, files in os.walk(src):
                dirs[:] = sorted(d for d in dirs if d not in ignore_dirs)
                for fname in sorted(files):
                    fpath = Path(root) / fname
                    arcname = Path(src.name) / fpath.relative_to(src)
                    zf.write(fpath, arcname)
    return out_zip
