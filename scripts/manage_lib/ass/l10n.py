# ASS (Advanced Streaming Software) - L10n (.po -> .mo) compilation helpers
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
import logging
import re
import struct
from pathlib import Path

logger = logging.getLogger(__name__)


def _extract_imgui_id(text: str) -> str | None:
    m = re.search(r"###[^\s]*", text)
    if m:
        return m.group(0)
    m = re.search(r"##[^\s]*", text)
    return m.group(0) if m else None


def _unescape_po(s: str) -> str:
    return (
        s.replace('\\"', '"')
        .replace("\\n", "\n")
        .replace("\\t", "\t")
        .replace("\\r", "\r")
        .replace("\\\\", "\\")
    )


def _parse_po(po_path: Path) -> dict[str, str]:
    catalog: dict[str, str] = {}
    msgid: list[str] = []
    msgstr: list[str] = []
    state = None

    def flush() -> None:
        if msgid:
            k = "".join(msgid)
            v = "".join(msgstr)
            if v:
                if k:
                    src_id = _extract_imgui_id(k)
                    dst_id = _extract_imgui_id(v)
                    if src_id and src_id != dst_id:
                        raise ValueError(
                            f"{po_path}: ImGui ID mismatch for {k!r}: expected {src_id!r}, got {dst_id!r}"
                        )
                catalog[k] = v

    for raw in po_path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            if not line:
                flush()
                msgid, msgstr, state = [], [], None
            continue
        if line.startswith("msgid "):
            flush()
            msgid, msgstr, state = [_unescape_po(line[6:].strip()[1:-1])], [], "id"
        elif line.startswith("msgstr "):
            msgstr, state = [_unescape_po(line[7:].strip()[1:-1])], "str"
        elif line.startswith('"') and line.endswith('"'):
            piece = _unescape_po(line[1:-1])
            if state == "id":
                msgid.append(piece)
            elif state == "str":
                msgstr.append(piece)
    flush()
    return catalog


def _write_mo(catalog: dict[str, str], mo_path: Path) -> None:
    keys = sorted(catalog.keys(), key=lambda s: s.encode("utf-8"))
    k_bytes = [k.encode("utf-8") for k in keys]
    v_bytes = [catalog[k].encode("utf-8") for k in keys]
    n = len(keys)
    orig_tab_off = 28
    trans_tab_off = orig_tab_off + n * 8
    strings_off = trans_tab_off + n * 8

    orig_entries: list[tuple[int, int]] = []
    trans_entries: list[tuple[int, int]] = []
    cur = strings_off
    for kb in k_bytes:
        orig_entries.append((len(kb), cur))
        cur += len(kb) + 1
    for vb in v_bytes:
        trans_entries.append((len(vb), cur))
        cur += len(vb) + 1

    mo_path.parent.mkdir(parents=True, exist_ok=True)
    with mo_path.open("wb") as f:
        f.write(struct.pack("<Iiiiiii", 0x950412DE, 0, n, orig_tab_off, trans_tab_off, 0, 0))
        for length, offset in orig_entries:
            f.write(struct.pack("<II", length, offset))
        for length, offset in trans_entries:
            f.write(struct.pack("<II", length, offset))
        for kb in k_bytes:
            f.write(kb + b"\x00")
        for vb in v_bytes:
            f.write(vb + b"\x00")


def compile_locales(src_locale_dir: Path, dst_locale_dir: Path) -> int:
    """Compile all .po catalogs under src_locale_dir into binary .mo files under dst_locale_dir."""
    if not src_locale_dir.is_dir():
        return 0
    count = 0
    for po in sorted(src_locale_dir.rglob("*.po")):
        rel = po.relative_to(src_locale_dir).with_suffix(".mo")
        catalog = _parse_po(po)
        _write_mo(catalog, dst_locale_dir / rel)
        count += 1
    if count:
        logger.info(f"[l10n] Compiled {count} .po catalog(s) -> {dst_locale_dir}")
    return count
