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

"""Centralized per-project file classification (third_party, generated, etc.)."""
from __future__ import annotations

import fnmatch
import os
from pathlib import Path, PurePosixPath

from ..core.toml_compat import tomllib


def load_class_patterns(workspace_dir: Path, project_dir: Path, classes: set[str]) -> list[str]:
    """Load ordered glob patterns (including '!' negations) for the requested classes."""
    patterns: list[str] = []
    for toml_path in (workspace_dir / "ass" / "meta" / "files.toml", project_dir / "meta" / "files.toml"):
        if not toml_path.is_file():
            continue
        with open(toml_path, "rb") as f:
            raw_classes = tomllib.load(f).get("classes", {})
        for cls in sorted(classes):
            patterns.extend(str(p) for p in raw_classes.get(cls, []))
    return patterns


def _match_glob(rel_posix: str, pattern: str) -> bool:
    """Match a POSIX relative path against a glob pattern supporting '**/'."""
    if fnmatch.fnmatch(rel_posix, pattern):
        return True
    if "**/" in pattern:
        return fnmatch.fnmatch(rel_posix, pattern.replace("**/", ""))
    return PurePosixPath(rel_posix).match(pattern)


def is_excluded(rel_posix: str, patterns: list[str]) -> bool:
    """Return True if rel_posix is matched by patterns (last matching rule wins)."""
    excluded = False
    for pat in patterns:
        if pat.startswith("!"):
            if excluded and _match_glob(rel_posix, pat[1:]):
                excluded = False
        elif not excluded and _match_glob(rel_posix, pat):
            excluded = True
    return excluded


def collect_excluded_files(root_dir: Path, patterns: list[str], *, base_dir: Path | None = None) -> list[Path]:
    """Walk root_dir and return concrete file paths excluded by patterns (relative to base_dir or root_dir)."""
    if not patterns or not root_dir.is_dir():
        return []
    rel_base = base_dir or root_dir
    excluded: list[Path] = []
    for dirpath, _, filenames in os.walk(root_dir):
        dp = Path(dirpath)
        for fname in filenames:
            fpath = dp / fname
            rel = fpath.relative_to(rel_base).as_posix()
            if is_excluded(rel, patterns):
                excluded.append(fpath)
    return sorted(excluded)
