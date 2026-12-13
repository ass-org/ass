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
from pathlib import Path

from ..core.model import AppContext
from ..core.utils import download_file, extract_archive

logger = logging.getLogger(__name__)


def external_os_dir(context: AppContext) -> Path:
    plat = "linux" if context.host.sys_platform in ("linux", "steamrt") else context.host.sys_platform
    return context.paths.prebuilt_dir / "external" / plat


def external_pkgconfig_paths(context: AppContext) -> list[Path]:
    # Always include ass-sdl pkgconfig paths so forksdl.pc is discoverable even in distro/steamrt
    roots = [
        context.paths.installs_dir / "ass-sdl",
        context.paths.prebuilt_dir / "ass-sdl",
        context.paths.workspace_dir / "ass-sdl" / "build-lin" / "stage",
    ]
    if context.options.dist != "distro":
        roots += [
            external_os_dir(context),
            context.paths.installs_dir / "ass-ffmpeg",
            context.paths.prebuilt_dir / "ass-ffmpeg",
            context.paths.workspace_dir / "ass-ffmpeg" / "build" / "stage",
        ]
    found: set[Path] = set()
    for root in roots:
        if root.is_dir():
            for pc in root.rglob("*.pc"):
                found.add(pc.parent)
    return sorted(found)


def _setup_archive_external(name: str, url: str, dest_dir: Path, dl_dir: Path, sha256: str = "") -> None:
    if dest_dir.is_dir() and any(p.is_file() for p in dest_dir.rglob("*")):
        logger.info(f"[externals] {name} already staged at {dest_dir}")
        return
    if dest_dir.is_dir():
        import shutil

        shutil.rmtree(dest_dir)
    archive = dl_dir / url.rsplit("/", 1)[-1]
    download_file(url, archive, sha256=sha256)
    dest_dir.mkdir(parents=True, exist_ok=True)
    extract_archive(archive, dest_dir, strip_root=True)
    logger.info(f"[externals] Extracted {name} -> {dest_dir}")


def _process_externals_toml(
    ext_toml: Path,
    dest_base: Path,
    dl_dir: Path,
    plat: str,
    target_projects: set[str] | None,
) -> None:
    if not ext_toml.is_file():
        return
    with ext_toml.open("rb") as f:
        data = tomllib.load(f)
    url_key = f"{plat}_url"
    sha_key = f"{plat}_sha256"
    for lib_name, cfg in data.items():
        if not isinstance(cfg, dict) or cfg.get("auto_setup") is False:
            continue
        allowed_projects = cfg.get("projects")
        if target_projects is not None and allowed_projects and not (target_projects & set(allowed_projects)):
            continue
        url = cfg.get(url_key) or cfg.get("download_url")
        sha = cfg.get(sha_key) or cfg.get("sha256", "")
        if url:
            _setup_archive_external(f"{lib_name}-{plat}", url, dest_base / lib_name, dl_dir, sha256=sha)


def ensure_external(context: AppContext, lib_name: str, *, dest_dir: Path | None = None) -> Path:
    """Download and extract a named external dependency from ass/meta/externals.toml into prebuilt/external/<os>/<lib>."""
    ext_toml = context.paths.workspace_dir / "ass" / "meta" / "externals.toml"
    if not ext_toml.is_file():
        raise FileNotFoundError(f"[externals] Missing {ext_toml}")
    with ext_toml.open("rb") as f:
        data = tomllib.load(f)
    cfg = data.get(lib_name)
    if not isinstance(cfg, dict):
        raise KeyError(f"[externals] Unknown external '{lib_name}' in {ext_toml}")
    plat = "linux" if context.host.sys_platform in ("linux", "steamrt") else context.host.sys_platform
    url = cfg.get(f"{plat}_url") or cfg.get("download_url")
    sha = cfg.get(f"{plat}_sha256") or cfg.get("sha256", "")
    if not url:
        raise ValueError(f"[externals] No URL for '{lib_name}' on platform '{plat}' in {ext_toml}")
    dl_dir = context.paths.prebuilt_dir / "external" / "download"
    target_dir = dest_dir or (external_os_dir(context) / lib_name)
    _setup_archive_external(f"{lib_name}-{plat}", url, target_dir, dl_dir, sha256=sha)
    return target_dir


def setup_externals(context: AppContext) -> None:
    """
    Download and extract shared externals from `ass/meta/externals.toml` into
    `prebuilt/external/<os>/<lib>` and per-project externals from `<project>/meta/externals.toml`
    into `<project>/external/<platform_dir>/<lib>`.
    Skipped unconditionally in --dist=distro (system pkg-config libraries are used).
    """
    if context.options.dist == "distro":
        logger.info("[externals] Distro mode active: using system libraries unconditionally.")
        return

    from ..builders.external_libs import external_platform_dir
    from ..core.utils import get_project_dirname

    dl_dir = context.paths.prebuilt_dir / "external" / "download"
    plat = "linux" if context.host.sys_platform in ("linux", "steamrt") else context.host.sys_platform
    ordered = context.manifest.resolve_order(context.options.project, build_only=False)
    target_projects = {p.name for p in ordered}
    _process_externals_toml(
        context.paths.workspace_dir / "ass" / "meta" / "externals.toml",
        external_os_dir(context),
        dl_dir,
        plat,
        target_projects,
    )
    plat_dir = external_platform_dir(context)
    for proj in ordered:
        proj_dir = context.paths.workspace_dir / get_project_dirname(proj.name)
        _process_externals_toml(proj_dir / "meta" / "externals.toml", proj_dir / "external" / plat_dir, dl_dir, plat, None)
