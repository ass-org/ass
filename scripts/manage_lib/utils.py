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

import fnmatch
import hashlib
import logging
import os
import platform
import shlex
import shutil
import subprocess
import sys
import tarfile
import tempfile
import urllib.error
import urllib.request
import zipfile
from collections.abc import Iterable
from pathlib import Path
from .model import OSInfo, ProjectConfig

logger = logging.getLogger(__name__)


def _detect_arch() -> str:
    m = platform.machine().lower()
    if m in ("x86_64", "amd64", "x64"):
        return "x64"
    if m in ("arm64", "aarch64"):
        return "arm64"
    return m or "unknown"


def detect_os() -> OSInfo:
    arch = _detect_arch()
    if sys.platform == "win32":
        ver = platform.release()
        return OSInfo(sys_platform="win32", pretty=f"windows-{arch}", ver=ver, variant=None)

    if sys.platform == "darwin":
        ver = platform.mac_ver()[0]
        return OSInfo(sys_platform="darwin", pretty=f"macos-{arch}", ver=ver, variant=None)

    if sys.platform == "linux":
        try:
            osr = platform.freedesktop_os_release() or {}
        except OSError:
            osr = {}
        distro = osr.get("ID", "linux")
        ver = osr.get("VERSION_ID", "")
        variant = osr.get("VARIANT")
        if distro == "steamrt":
            return OSInfo(sys_platform="steamrt", pretty=f"steamrt{ver}-{arch}", ver=ver, variant=variant)
        return OSInfo(sys_platform="linux", pretty=f"linux-{arch}", ver=ver, variant=variant)

    return OSInfo(sys_platform=sys.platform, pretty=f"{sys.platform}-{arch}", ver="", variant=None)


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


def git_exact_tag(proj_dir: Path) -> str:
    """Return exact git tag pointing at HEAD if any, else empty string."""
    if not (proj_dir / ".git").exists():
        return ""
    try:
        return run_cmd(proj_dir, ["git", "describe", "--tags", "--exact-match"], capture=True).strip()
    except subprocess.CalledProcessError:
        return ""


def format_ball_filename(
    proj: ProjectConfig,
    os_pretty: str,
    build_type: str,
    kind: str,
    *,
    rev_override: str | None = None,
) -> str:
    rel = proj.ball_pattern.format(
        rev=rev_override or proj.rev,
        project=proj.name,
        pkg_rev=proj.pkg_rev,
        os_pretty=os_pretty,
        build_type=build_type,
        kind=kind,
    )
    return Path(rel).name


def verify_sha256(path: Path, expected: str) -> None:
    """Verify a file's SHA-256 digest when an expected hex digest is provided."""
    if not expected:
        return
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    actual = h.hexdigest().lower()
    if actual != expected.lower():
        raise RuntimeError(f"SHA256 mismatch for {path.name}: expected {expected}, got {actual}")


def download_file(url: str, dest: Path, *, sha256: str = "") -> None:
    """Download url to dest (skipping if already cached and non-empty), with optional SHA-256 check."""
    if dest.is_file() and dest.stat().st_size > 0:
        verify_sha256(dest, sha256)
        logger.info(f"Cached: {dest.name}")
        return
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp_dest = dest.parent / f"unverified-{dest.name}"
    logger.info(f"Downloading {url} -> {dest.name}")
    try:
        if shutil.which("curl"):
            subprocess.run(["curl", "-fsSL", "-o", str(tmp_dest), url], check=True)
        else:
            urllib.request.urlretrieve(url, tmp_dest)
        verify_sha256(tmp_dest, sha256)
        tmp_dest.replace(dest)
    except BaseException:
        tmp_dest.unlink(missing_ok=True)
        raise


def try_download_and_extract_archive(url: str, dest_dir: Path) -> bool:
    """
    Download a prebuilt archive (.tar.xz or .zip) and extract it into dest_dir,
    stripping a single top-level wrapper directory if present.
    Returns True on success, False if not found (404) or unreachable (chicken-and-egg fallback).
    """
    is_tar_xz = url.endswith(".tar.xz")
    suffix = ".tar.xz" if is_tar_xz else ".zip"
    logger.info(f"Trying prebuilt archive: {url}")
    try:
        with urllib.request.urlopen(url, timeout=15) as resp:
            if resp.status != 200:
                logger.warning(f"Prebuilt archive returned HTTP {resp.status}: {url}")
                return False
            with tempfile.NamedTemporaryFile(suffix=suffix, delete=False) as tmp:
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
        with tempfile.TemporaryDirectory() as extract_tmp:
            extract_root = Path(extract_tmp)
            if is_tar_xz:
                with tarfile.open(tmp_path, "r:xz") as tf:
                    tf.extractall(extract_root, filter="tar")
            else:
                with zipfile.ZipFile(tmp_path, "r") as zf:
                    zf.extractall(extract_root)

            entries = list(extract_root.iterdir())
            src_root = entries[0] if (len(entries) == 1 and entries[0].is_dir()) else extract_root
            if dest_dir.exists():
                shutil.rmtree(dest_dir)
            shutil.copytree(src_root, dest_dir, symlinks=True)
        logger.info(f"Extracted prebuilt archive into {dest_dir}")
        return True
    finally:
        tmp_path.unlink(missing_ok=True)


def create_zip_archive(src_dir: Path, out_zip: Path, ignore_dirs: set[str] | None = None) -> None:
    """Create a portable .zip archive from one directory, preserving Unix symlinks and permissions."""
    if ignore_dirs is None:
        ignore_dirs = set()
    out_zip.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(out_zip, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for root, dirs, files in os.walk(src_dir, followlinks=False):
            kept_dirs = []
            for d in sorted(dirs):
                if d in ignore_dirs:
                    continue
                dpath = Path(root) / d
                if dpath.is_symlink():
                    arcname = (Path(src_dir.name) / dpath.relative_to(src_dir)).as_posix()
                    zi = zipfile.ZipInfo(arcname)
                    zi.create_system = 3
                    zi.external_attr = (0o120777 << 16)
                    zf.writestr(zi, os.readlink(dpath))
                else:
                    kept_dirs.append(d)
            dirs[:] = kept_dirs
            for fname in sorted(files):
                fpath = Path(root) / fname
                arcname = (Path(src_dir.name) / fpath.relative_to(src_dir)).as_posix()
                if fpath.is_symlink():
                    zi = zipfile.ZipInfo(arcname)
                    zi.create_system = 3
                    zi.external_attr = (0o120777 << 16)
                    zf.writestr(zi, os.readlink(fpath))
                else:
                    zf.write(fpath, arcname)


def create_tar_xz_archive(src_dir: Path, out_tar_xz: Path, ignore_dirs: set[str] | None = None) -> None:
    """Create a .tar.xz archive from one directory, preserving file and directory symlinks."""
    if ignore_dirs is None:
        ignore_dirs = set()
    out_tar_xz.parent.mkdir(parents=True, exist_ok=True)
    with tarfile.open(out_tar_xz, "w:xz") as tf:
        for root, dirs, files in os.walk(src_dir, followlinks=False):
            kept_dirs = []
            for d in sorted(dirs):
                if d in ignore_dirs:
                    continue
                dpath = Path(root) / d
                if dpath.is_symlink():
                    arcname = (Path(src_dir.name) / dpath.relative_to(src_dir)).as_posix()
                    tf.add(dpath, arcname=arcname, recursive=False)
                else:
                    kept_dirs.append(d)
            dirs[:] = kept_dirs
            for fname in sorted(files):
                fpath = Path(root) / fname
                arcname = (Path(src_dir.name) / fpath.relative_to(src_dir)).as_posix()
                tf.add(fpath, arcname=arcname, recursive=False)


def ensure_artifact_destination(target_path: Path, *, overwrite: bool = False) -> None:
    """
    Guard against overwriting an existing artifact directory or archive.
    - When overwrite=True: remove existing artifact unconditionally.
    - In CI or non-interactive terminals without overwrite=True: fail immediately without prompting.
    - In interactive mode: ask user to [d]elete or [c]ancel (default: cancel).
    """
    if not target_path.exists():
        return

    if overwrite:
        if target_path.is_dir():
            shutil.rmtree(target_path)
        else:
            target_path.unlink()
        logger.info(f"Removed existing artifact (--overwrite): {target_path}")
        return

    if os.getenv("CI") or not sys.stdin.isatty():
        logger.error(f"Artifact already exists: {target_path} (pass --overwrite to replace in non-interactive/CI mode)")
        sys.exit(1)

    try:
        answer = input(f"Artifact '{target_path}' already exists. [d]elete / [c]ancel? [c]: ").strip().lower()
    except EOFError:
        answer = "c"

    if answer in ("d", "delete", "s", "supprimer"):
        if target_path.is_dir():
            shutil.rmtree(target_path)
        else:
            target_path.unlink()
        logger.info(f"Removed existing artifact: {target_path}")
    else:
        logger.error(f"Cancelled by user: existing artifact left untouched ({target_path})")
        sys.exit(1)


def resolve_install_root(
    default_installs_dir: Path,
    cli_install_prefix: str | None = None,
) -> Path:
    """
    Resolve the installation root honoring standard packaging conventions:
    1. --install-prefix CLI argument (if provided)
    2. PREFIX environment variable (if set)
    3. default_installs_dir (<workspace>/installs)
    If DESTDIR is set in the environment (standard Debian/GNU packaging),
    it is prepended to the resolved prefix.
    """
    env_prefix = os.getenv("PREFIX", "").strip()
    env_destdir = os.getenv("DESTDIR", "").strip()

    if cli_install_prefix:
        base = Path(cli_install_prefix)
    elif env_prefix:
        base = Path(env_prefix)
    else:
        base = default_installs_dir

    if env_destdir:
        rel_base = str(base).lstrip("/\\")
        return Path(env_destdir) / rel_base

    return base.resolve()

def copy_dirs_with_excludes(
    src_dirs: Iterable[str | Path],
    excludes: Iterable[str | Path],
    out_dir: str | Path,
) -> None:
    out_path = Path(out_dir)
    out_path.mkdir(parents=True, exist_ok=True)

    # Normalise les motifs et ignore les lignes vides ou commentaires
    raw_patterns = [
        p.as_posix() if isinstance(p, Path) else p.strip()
        for p in excludes
    ]
    patterns = [p for p in raw_patterns if p and not p.startswith("#")]

    def is_ignored(rel_path: Path, is_dir: bool) -> bool:
        rel_posix = rel_path.as_posix()
        name = rel_path.name

        for pat in patterns:
            dir_only = pat.endswith("/")
            clean_pat = pat.rstrip("/")

            # Un motif finissant par '/' ne s'applique qu'aux dossiers
            if dir_only and not is_dir:
                continue

            # Si le motif contient un '/' (ex: "build/temp" ou "/root.txt"),
            # on le compare au chemin relatif complet depuis la racine copiée
            if "/" in clean_pat:
                target_pat = clean_pat.lstrip("/")
                if fnmatch.fnmatch(rel_posix, target_pat):
                    return True
            # Sinon, on le compare uniquement au nom du fichier/dossier (ex: "*.pyc", ".git")
            else:
                if fnmatch.fnmatch(name, clean_pat):
                    return True

        return False

    for src in src_dirs:
        src_path = Path(src)
        dest = out_path / src_path.name

        if src_path.is_dir():
            def ignore_func(current_dir: str, names: list[str]) -> set[str]:
                current_path = Path(current_dir)
                rel_dir = current_path.relative_to(src_path)
                ignored = set()

                for name in names:
                    item_path = current_path / name
                    if is_ignored(rel_dir / name, item_path.is_dir()):
                        ignored.add(name)

                return ignored

            shutil.copytree(
                src_path,
                dest,
                symlinks=True,
                dirs_exist_ok=True,
                ignore=ignore_func,
            )
        else:
            if not is_ignored(Path(src_path.name), is_dir=False):
                shutil.copy2(src_path, dest, follow_symlinks=False)
