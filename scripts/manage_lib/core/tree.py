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
import os
import stat
from datetime import datetime
from pathlib import Path

def get_file_type(st_mode: int) -> str:
    if stat.S_ISLNK(st_mode):
        return "l"  # Symbolic link
    if stat.S_ISDIR(st_mode):
        return "d"  # Directory
    if stat.S_ISREG(st_mode):
        return "f"  # Regular file
    if stat.S_ISFIFO(st_mode):
        return "p"  # Named pipe (FIFO)
    if stat.S_ISSOCK(st_mode):
        return "s"  # Socket
    if stat.S_ISBLK(st_mode):
        return "b"  # Block device
    if stat.S_ISCHR(st_mode):
        return "c"  # Character device
    return "?"

def print_entry(path: Path) -> None:
    try:
        st = path.lstat()
        mod_date = datetime.fromtimestamp(st.st_mtime).astimezone().isoformat(timespec="seconds")
        size = st.st_size
        ftype = get_file_type(st.st_mode)
        print(f"{mod_date} {size:>12} {ftype} {path}")
    except OSError:
        print(f"{'N/A':<25} {'-':>12} ? {path}")

def list_like_find(root_dir: str = ".", ignore_dirs: set[str] | None = None) -> None:
    if ignore_dirs is None:
        ignore_dirs = {".git", "__pycache__"}

    root = Path(root_dir)
    print_entry(root)

    for current_root, dirs, files in os.walk(root):
        dirs[:] = sorted([d for d in dirs if d not in ignore_dirs])
        files.sort()

        current_path = Path(current_root)
        for name in dirs + files:
            print_entry(current_path / name)
