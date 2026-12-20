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

from __future__ import annotations
import fnmatch
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

from ..core.model import AppContext
from ..core.utils import get_project_dirname

from ..core.toml_compat import tomllib


_DEFAULT_CONFIG_PATH = Path(__file__).resolve().parents[3] / "meta" / "sloccount.toml"

_DEFAULT_EXCLUDED_DIRS = {
    ".git",
    "__pycache__",
    "build",
    "build-lin",
    "build-mac",
    "build-win",
    "build-steamrt4",
    "third_party",
    "external",
    "forksdl",
    "download",
    "artifacts",
    "prebuilt",
    "install",
    "docs/api",
}

_DEFAULT_EXCLUDED_FILENAMES = {
    "version.h",
    "flecs.h",
    "dcimgui.h",
    "FSDL_gpu.h",
    "ass_icons_font.h",
}


def load_sloccount_config(config_path: Path | None = None) -> tuple[set[str], set[str], list[str]]:
    """Load excluded_dirs, excluded_filenames, and excluded_globs from sloccount.toml."""
    path = config_path or _DEFAULT_CONFIG_PATH
    if not path.is_file():
        return set(_DEFAULT_EXCLUDED_DIRS), set(_DEFAULT_EXCLUDED_FILENAMES), []

    with open(path, "rb") as f:
        data = tomllib.load(f)

    excluded_dirs = set(data.get("excluded_dirs", _DEFAULT_EXCLUDED_DIRS))
    excluded_filenames = set(data.get("excluded_filenames", _DEFAULT_EXCLUDED_FILENAMES))
    excluded_globs = list(data.get("excluded_globs", []))
    return excluded_dirs, excluded_filenames, excluded_globs


def _is_excluded_dir(rel_dir: Path, excluded_dirs: set[str]) -> bool:
    rel_posix = rel_dir.as_posix()
    for part in rel_dir.parts:
        if part in excluded_dirs:
            return True
    for pattern in excluded_dirs:
        if "/" in pattern and (rel_posix == pattern or rel_posix.startswith(pattern + "/")):
            return True
    return False


def _is_excluded_file(filename: str, rel_file: Path, excluded_filenames: set[str], excluded_globs: list[str]) -> bool:
    if filename in excluded_filenames:
        return True
    rel_posix = rel_file.as_posix()
    for pat in excluded_globs:
        if fnmatch.fnmatch(filename, pat) or fnmatch.fnmatch(rel_posix, pat):
            return True
    return False


def _resolve_target_dirs(context: AppContext) -> list[Path]:
    ws = context.paths.workspace_dir
    target = context.options.project
    if target == "all":
        dirs = [ws / "ass"]
        for p in context.manifest.resolve_order("all", build_only=False):
            pdir = ws / get_project_dirname(p.name)
            if pdir.is_dir():
                dirs.append(pdir)
        return dirs

    pdir = ws / ("ass" if target == "ass" else get_project_dirname(target))
    if not pdir.is_dir():
        raise FileNotFoundError(f"Project directory not found: {pdir}")
    return [pdir]


def _stage_filtered_tree(
    target_dirs: list[Path],
    staging_root: Path,
    excluded_dirs: set[str],
    excluded_filenames: set[str],
    excluded_globs: list[str],
) -> int:
    """Symlink non-excluded source files into staging_root so sloccount counts only wanted files."""
    count = 0
    for proj_dir in target_dirs:
        proj_stage = staging_root / proj_dir.name
        for root, dirs, files in os.walk(proj_dir, followlinks=False):
            root_path = Path(root)
            rel_dir = root_path.relative_to(proj_dir)

            # Prune excluded subdirectories in-place
            kept_dirs: list[str] = []
            for d in dirs:
                cand_rel = Path(d) if rel_dir == Path(".") else rel_dir / d
                if not _is_excluded_dir(cand_rel, excluded_dirs):
                    kept_dirs.append(d)
            dirs[:] = kept_dirs

            for fname in files:
                rel_file = Path(fname) if rel_dir == Path(".") else rel_dir / fname
                if _is_excluded_file(fname, rel_file, excluded_filenames, excluded_globs):
                    continue
                src = root_path / fname
                dst = proj_stage / rel_file
                dst.parent.mkdir(parents=True, exist_ok=True)
                os.symlink(src, dst)
                count += 1
    return count


def run_sloccount(context: AppContext) -> int:
    """Run sloccount on target project(s) with exclusions from meta/sloccount.toml."""
    sloccount_bin = shutil.which("sloccount")
    if not sloccount_bin:
        raise FileNotFoundError("sloccount not found in PATH; install sloccount to count lines of code.")

    excluded_dirs, excluded_filenames, excluded_globs = load_sloccount_config()
    target_dirs = _resolve_target_dirs(context)

    with tempfile.TemporaryDirectory(prefix="ass-sloccount-") as tmp:
        tmp_path = Path(tmp)
        data_dir = tmp_path / "data"
        src_dir = tmp_path / "src"
        data_dir.mkdir(parents=True, exist_ok=True)
        src_dir.mkdir(parents=True, exist_ok=True)

        file_count = _stage_filtered_tree(
            target_dirs,
            src_dir,
            excluded_dirs,
            excluded_filenames,
            excluded_globs,
        )
        if file_count == 0:
            print("[ass] sloccount: no matching source files found.")
            return 0

        cmd: list[str] = [sloccount_bin, "--datadir", str(data_dir), "--follow"]
        if getattr(context.options, "wide", False):
            cmd.append("--wide")
        if getattr(context.options, "details", False):
            cmd.append("--details")
        cmd.append(str(src_dir))

        res = subprocess.run(cmd, check=False)
        return res.returncode
