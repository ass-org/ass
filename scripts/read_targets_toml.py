#!/usr/bin/env python3
# ASS (Advanced Streaming Software) - Print source lists from meta/targets.toml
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

"""Print newline-separated source paths from a project's meta/targets.toml.

Usage: read_targets_toml.py <targets.toml> <target> <platform> [--third-party]
"""

from __future__ import annotations
import sys
from pathlib import Path

if sys.version_info < (3, 11):
    import tomli as tomllib
else:
    import tomllib


def main() -> int:
    if len(sys.argv) < 4:
        print("Usage: read_targets_toml.py <targets.toml> <target> <platform> [--third-party]", file=sys.stderr)
        return 2
    toml_path = Path(sys.argv[1])
    target = sys.argv[2]
    platform = sys.argv[3]
    third_party_only = "--third-party" in sys.argv[4:]

    with toml_path.open("rb") as f:
        data = tomllib.load(f)
    tgt = data["targets"][target]
    if third_party_only:
        items = [*tgt.get("third_party_sources", []), *tgt.get(f"{platform}_third_party_sources", [])]
    else:
        items = [*tgt.get("sources", []), *tgt.get(f"{platform}_sources", [])]
    print("\n".join(items))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
