# ASS (Advanced Streaming Software) - Managed third-party source fetcher & patcher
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
import shutil
import subprocess
import sys
import tarfile
import tempfile
import tomllib
import urllib.parse
import zipfile
from pathlib import Path
from typing import Any

from ..core.model import AppContext
from ..core.utils import download_file, extract_archive

logger = logging.getLogger(__name__)

STAMP_FILENAME = ".third_party_stamp"


def _compute_stamp(proj_dir: Path, cfg: dict[str, Any]) -> str:
    h = hashlib.sha256()
    h.update(f"version={cfg.get('version', '')}\n".encode("utf-8"))
    h.update(f"sha256={cfg.get('sha256', '').lower()}\n".encode("utf-8"))
    if cfg.get("filename"):
        h.update(f"filename={cfg['filename']}\n".encode("utf-8"))
    for pat in cfg.get("extract", []):
        h.update(f"extract={pat}\n".encode("utf-8"))
    for rel_patch in cfg.get("patches", []):
        p = proj_dir / rel_patch
        if not p.is_file():
            raise FileNotFoundError(f"Missing third-party patch file: {p}")
        h.update(f"patch={rel_patch}\n".encode("utf-8"))
        h.update(p.read_bytes())
    post_script = cfg.get("post_script", "")
    if post_script:
        sp = proj_dir / post_script
        if not sp.is_file():
            raise FileNotFoundError(f"Missing third-party post_script: {sp}")
        h.update(f"post_script={post_script}\n".encode("utf-8"))
        h.update(sp.read_bytes())
    return h.hexdigest()


def _matches_extract(rel_posix: str, patterns: list[str]) -> bool:
    if not patterns:
        return True
    for pat in patterns:
        norm = pat.rstrip("/")
        if rel_posix == norm or rel_posix.startswith(norm + "/") or fnmatch.fnmatch(rel_posix, pat):
            return True
    return False


def _extract_archive(archive: Path, out_dir: Path, patterns: list[str]) -> None:
    lower = archive.name.lower()
    with tempfile.TemporaryDirectory() as raw_tmp:
        raw_root = Path(raw_tmp)
        if lower.endswith((".zip", ".tar.gz", ".tgz", ".tar.xz", ".tar.bz2", ".tar")):
            extract_archive(archive, raw_root)
        else:
            raise RuntimeError(f"Unsupported archive format for third_party: {archive.name}")

        entries = [e for e in raw_root.iterdir() if e.name != "__MACOSX"]
        src_root = entries[0] if (len(entries) == 1 and entries[0].is_dir()) else raw_root

        copied = 0
        for item in sorted(src_root.rglob("*")):
            if item.is_dir():
                continue
            rel = item.relative_to(src_root)
            rel_posix = rel.as_posix()
            if not _matches_extract(rel_posix, patterns):
                continue
            dst = out_dir / rel
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(item, dst, follow_symlinks=False)
            copied += 1
        if copied == 0:
            raise RuntimeError(f"No files matched extract patterns {patterns!r} in {archive.name}")


def _archive_filename(name: str, cfg: dict[str, Any]) -> str:
    url = cfg["download_url"]
    parsed = urllib.parse.urlparse(url)
    base = Path(parsed.path).name
    if base:
        return base if name.lower() in base.lower() else f"{name}-{base}"
    ver = cfg.get("version", "0")
    return f"{name}-{ver}.zip"


def setup_third_party(context: AppContext, proj_dir: Path, manifest_rel: str = "meta/third_party.toml") -> int:
    """Fetch, verify, extract, and patch managed third-party sources declared in meta/third_party.toml."""
    toml_path = proj_dir / manifest_rel
    if not toml_path.is_file():
        return 0

    with toml_path.open("rb") as f:
        data = tomllib.load(f)

    dl_dir = proj_dir / "download"
    processed = 0

    for name, cfg in data.items():
        if not isinstance(cfg, dict):
            continue
        dest_dir = proj_dir / cfg.get("dest", f"third_party/{name}")
        expected_stamp = _compute_stamp(proj_dir, cfg)
        stamp_file = dest_dir / STAMP_FILENAME

        if stamp_file.is_file() and stamp_file.read_text(encoding="utf-8").strip() == expected_stamp:
            logger.info(f"[third_party] {name} ({cfg.get('version', '?')}) already up-to-date at {dest_dir}")
            processed += 1
            continue

        archive = dl_dir / _archive_filename(name, cfg)
        download_file(cfg["download_url"], archive, sha256=cfg.get("sha256", ""))

        dest_dir.parent.mkdir(parents=True, exist_ok=True)
        stage_dir = Path(tempfile.mkdtemp(prefix=f".staging-{name}-", dir=dest_dir.parent))
        try:
            if cfg.get("filename"):
                dst_file = stage_dir / cfg["filename"]
                dst_file.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(archive, dst_file)
            else:
                _extract_archive(archive, stage_dir, cfg.get("extract", []))

            for rel_patch in cfg.get("patches", []):
                patch_abs = (proj_dir / rel_patch).resolve()
                logger.info(f"[third_party] Applying {rel_patch} to {name}...")
                subprocess.run(
                    ["git", "apply", "--whitespace=nowarn", str(patch_abs)],
                    cwd=stage_dir,
                    check=True,
                )

            post_script = cfg.get("post_script", "")
            if post_script:
                script_abs = (proj_dir / post_script).resolve()
                logger.info(f"[third_party] Running {post_script} on {name}...")
                subprocess.run([sys.executable, str(script_abs), str(stage_dir)], cwd=proj_dir, check=True)

            (stage_dir / STAMP_FILENAME).write_text(expected_stamp + "\n", encoding="utf-8")

            if dest_dir.exists():
                for lic_file in dest_dir.iterdir():
                    if lic_file.is_file() and "license" in lic_file.name.lower():
                        dst_lic = stage_dir / lic_file.name
                        if not dst_lic.exists():
                            shutil.copyfile(lic_file, dst_lic)
                shutil.rmtree(dest_dir)
            stage_dir.rename(dest_dir)
        except BaseException:
            if stage_dir.exists():
                shutil.rmtree(stage_dir, ignore_errors=True)
            raise

        logger.info(f"[third_party] Ready: {name} ({cfg.get('version', '?')}) -> {dest_dir}")
        processed += 1

    return processed
