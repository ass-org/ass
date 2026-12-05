# ASS (Advanced Streaming Software) - shared external prebuilt dependencies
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
import tomllib
import zipfile
from pathlib import Path

from .model import AppContext
from .utils import download_file

logger = logging.getLogger(__name__)


def external_os_dir(context: AppContext) -> Path:
    plat = "linux" if context.host.sys_platform in ("linux", "steamrt") else context.host.sys_platform
    return context.paths.prebuilts_dir / "external" / plat


def external_pkgconfig_paths(context: AppContext) -> list[Path]:
    # Always include ass-sdl pkgconfig paths so forksdl.pc is discoverable even in distro/steamrt
    roots = [
        context.paths.installs_dir / "ass-sdl",
        context.paths.prebuilts_dir / "ass-sdl",
        context.paths.workspace_dir / "ass-sdl" / "build-lin" / "stage",
    ]
    if context.options.profile != "distro":
        roots += [
            external_os_dir(context),
            context.paths.installs_dir / "ass-ffmpeg",
            context.paths.prebuilts_dir / "ass-ffmpeg",
            context.paths.workspace_dir / "ass-ffmpeg" / "build" / "stage",
        ]
    found: set[Path] = set()
    for root in roots:
        if root.is_dir():
            for pc in root.rglob("*.pc"):
                found.add(pc.parent)
    return sorted(found)


def _setup_zip_external(name: str, url: str, dest_dir: Path, dl_dir: Path, sha256: str = "") -> None:
    if dest_dir.is_dir() and any(dest_dir.iterdir()):
        logger.info(f"[externals] {name} already staged at {dest_dir}")
        return
    archive = dl_dir / f"{name}.zip"
    download_file(url, archive, sha256=sha256)
    dest_dir.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(archive, "r") as zf:
        zf.extractall(dest_dir)
    logger.info(f"[externals] Extracted {name} -> {dest_dir}")


def setup_externals(context: AppContext) -> None:
    """
    Download and extract shared prebuilt external libraries into prebuilts/external/<os>/.
    Skipped unconditionally in --profile=distro (system pkg-config libraries are used).
    """
    if context.options.profile == "distro":
        logger.info("[externals] Distro profile active: using system libraries unconditionally.")
        return

    ext_toml = context.options.manifest_dir / "externals.toml"
    if not ext_toml.is_file():
        return
    with ext_toml.open("rb") as f:
        data = tomllib.load(f)

    ext_dir = external_os_dir(context)
    dl_dir = context.paths.prebuilts_dir / "external" / "downloads"
    plat = "linux" if context.host.sys_platform in ("linux", "steamrt") else context.host.sys_platform
    url_key = f"{plat}_url"
    sha_key = f"{plat}_sha256"
    target_projects = {
        p.name for p in context.manifest.resolve_order(context.options.project, build_only=False)
    }

    for lib_name, cfg in data.items():
        if not isinstance(cfg, dict):
            continue
        allowed_projects = cfg.get("projects")
        if allowed_projects and not (target_projects & set(allowed_projects)):
            continue
        if url_key in cfg and cfg[url_key].endswith(".zip"):
            _setup_zip_external(
                f"{lib_name}-{plat}",
                cfg[url_key],
                ext_dir / lib_name,
                dl_dir,
                sha256=cfg.get(sha_key, ""),
            )
