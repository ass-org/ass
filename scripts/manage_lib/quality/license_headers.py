#!/usr/bin/env python3
# ASS - Check, add, or update the AGPLv3 license and copyright header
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
Check, add, or update the AGPLv3 license and copyright header in C-style (/* */)
and hash-style (#) source files across ASS repositories.

Runs interactively by default: shows a unified diff for each file needing a fix
and asks for confirmation ([y]es / [n]o / [a]ll / [q]uit) before writing.
Use --check-only for non-interactive CI checks (prints non-compliant files to stderr and exits 1).
"""
from __future__ import annotations

import argparse
import difflib
import os
import re
import sys
from pathlib import Path

from ..core.toml_compat import tomllib


_CONFIG_PATH = Path(__file__).resolve().parents[3] / "meta" / "lint" / "license_header.toml"
with _CONFIG_PATH.open("rb") as _f:
    _CFG = tomllib.load(_f)

C_LIKE_EXTENSIONS = set(_CFG["c_like_extensions"])
HASH_EXTENSIONS = set(_CFG["hash_extensions"])
HASH_FILENAMES = set(_CFG["hash_filenames"])
EXCLUDED_DIRS = set(_CFG["excluded_dirs"])
EXCLUDED_FILENAMES = set(_CFG["excluded_filenames"])
COPYRIGHT_LINE = _CFG["copyright_line"]
LICENSE_TEXT_LINES = [*_CFG["license_text_lines"], COPYRIGHT_LINE]

TOP_C_BLOCK_RE = re.compile(
    r"^(?P<prefix>(?:[ \t]*#pragma\s+once[ \t]*\r?\n)?(?:[ \t]*\r?\n)*)"
    r"(?P<comment>/\*.*?\*/)",
    re.DOTALL,
)

COPYRIGHT_RE = re.compile(r"^(?P<lead>[ \t]*(?:\* ?|# ?))Copyright\b.*$", re.MULTILINE)
SELF_PATH = Path(__file__).resolve()


def is_excluded_dir(name: str) -> bool:
    return name in EXCLUDED_DIRS or name.startswith("build") or name.startswith(".")


def detect_style(path: Path) -> str | None:
    if path.name in EXCLUDED_FILENAMES:
        return None
    if path.suffix.lower() in C_LIKE_EXTENSIONS:
        return "c"
    if path.suffix.lower() in HASH_EXTENSIONS or path.name in HASH_FILENAMES:
        return "hash"
    return None


def _detect_newline(text: str) -> str:
    return "\r\n" if "\r\n" in text and "\n" not in text.replace("\r\n", "") else "\n"


def _fix_existing_copyright(text: str) -> str:
    head = text[:2500]
    m = COPYRIGHT_RE.search(head)
    if not m:
        return text
    expected = f"{m.group('lead')}{COPYRIGHT_LINE}"
    if m.group(0) == expected:
        return text
    return text[:m.start()] + expected + text[m.end():]


def compute_updated_content(text: str, style: str) -> str:
    if "Affero GNU" in text[:2500] or "This file is part of ASS." in text[:2500]:
        return _fix_existing_copyright(text)

    nl = _detect_newline(text)
    if style == "c":
        body = nl.join(f" * {line}" if line else " *" for line in LICENSE_TEXT_LINES) + f"{nl} */"
        m = TOP_C_BLOCK_RE.match(text)
        if m:
            prefix, comment, rest = m.group("prefix"), m.group("comment"), text[m.end():]
            lines = comment.splitlines()
            if len(lines) >= 2 and lines[0].strip() == "/*":
                short_desc = lines[1]
                tail = lines[2:-1] if lines[-1].strip() == "*/" else lines[2:]
                while tail and tail[0].strip() in ("*", ""):
                    tail.pop(0)
                while tail and tail[-1].strip() in ("*", ""):
                    tail.pop()
                header = f"/*{nl}{short_desc}{nl}{body}"
                if tail:
                    return f"{prefix}{header}{nl}{nl}/*{nl}" + nl.join(tail) + f"{nl} */{rest}"
                return f"{prefix}{header}{rest}"
        return f"/*{nl}{body}{nl}{nl}{text}"

    # Hash-style (#)
    lines = text.splitlines(keepends=True)
    prefix = ""
    if lines and lines[0].startswith("#!"):
        prefix = lines[0]
        rest = "".join(lines[1:])
    else:
        rest = text
    hash_block = nl.join(f"# {line}" if line else "#" for line in LICENSE_TEXT_LINES)
    return f"{prefix}{hash_block}{nl}{nl}{rest}"


def _is_excluded_relpath(rel_posix: str) -> bool:
    parts = rel_posix.split("/")[:-1]
    if any(is_excluded_dir(part) for part in parts):
        return True
    padded = "/" + "/".join(parts) + "/"
    return any("/" in excl and f"/{excl.strip('/')}/" in padded for excl in EXCLUDED_DIRS)


def iter_source_files(roots: list[Path]):
    import subprocess
    for root in roots:
        if root.is_file():
            if root.resolve() != SELF_PATH and detect_style(root):
                yield root
            continue
        if (root / ".git").exists():
            res = subprocess.run(
                ["git", "-C", str(root), "ls-files", "-z"],
                capture_output=True,
                check=True,
            )
            from ..core.file_classes import is_excluded as fc_is_excluded, load_class_patterns
            fc_pats = load_class_patterns(root.parent, root, {"third_party", "generated"})
            for rel in sorted(res.stdout.decode("utf-8", errors="replace").split("\0")):
                if not rel:
                    continue
                p = root / rel
                if _is_excluded_relpath(rel) or fc_is_excluded(rel, fc_pats):
                    continue
                if p.is_file() and p.resolve() != SELF_PATH and detect_style(p):
                    yield p
            continue
        from ..core.file_classes import is_excluded as fc_is_excluded, load_class_patterns
        fc_pats = load_class_patterns(root.parent, root, {"third_party", "generated"})
        for dirpath, dirnames, filenames in os.walk(root):
            rel_dir = Path(dirpath).relative_to(root).as_posix()
            dirnames[:] = sorted(
                d for d in dirnames
                if not _is_excluded_relpath(f"{d}/x" if rel_dir == "." else f"{rel_dir}/{d}/x")
            )
            for fname in sorted(filenames):
                p = Path(dirpath) / fname
                rel = p.relative_to(root).as_posix()
                if fc_is_excluded(rel, fc_pats):
                    continue
                if p.resolve() != SELF_PATH and detect_style(p):
                    yield p


def check_license_headers(
    roots: list[Path], *, check_only: bool = True, yes: bool = False, verbose: bool = False
) -> int:
    pending: list[tuple[Path, str, str]] = []
    for path in iter_source_files(roots):
        if verbose:
            print(f"Checking {path}")
        style = detect_style(path)
        if not style:
            continue
        try:
            orig = path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            continue
        updated = compute_updated_content(orig, style)
        if updated != orig:
            pending.append((path, orig, updated))

    if not pending:
        print("All checked files have up-to-date license and copyright headers.")
        return 0

    if check_only:
        for path, _, _ in pending:
            print(f"Non-compliant license header: {path}", file=sys.stderr)
        return 1

    apply_all = yes
    return _apply_pending_headers(pending, apply_all)


def main() -> int:
    parser = argparse.ArgumentParser(description="Check/update AGPLv3 license & copyright headers.")
    parser.add_argument("paths", nargs="*", type=Path, default=[Path(".")], help="Files or directories to scan")
    parser.add_argument("--check-only", action="store_true", help="Non-interactive check (exit 1 if changes needed)")
    parser.add_argument("--yes", action="store_true", help="Apply all changes without prompting")
    parser.add_argument("-v", "--verbose", action="store_true", help="List each checked file")
    args = parser.parse_args()
    return check_license_headers(args.paths, check_only=args.check_only, yes=args.yes, verbose=args.verbose)


def _apply_pending_headers(pending: list[tuple[Path, str, str]], apply_all: bool) -> int:
    for path, orig, updated in pending:
        diff = difflib.unified_diff(
            orig.splitlines(keepends=True),
            updated.splitlines(keepends=True),
            fromfile=str(path),
            tofile=f"{path} (updated)",
        )
        sys.stdout.writelines(diff)
        if not apply_all:
            ans = input(f"\nApply update to {path}? [y/N/a/q]: ").strip().lower()
            if ans == "q":
                break
            if ans == "a":
                apply_all = True
            elif ans != "y":
                continue
        path.write_text(updated, encoding="utf-8")
        print(f"Updated: {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
