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

from __future__ import annotations
import logging
from pathlib import Path

from ..core.model import AppContext
from ..core.utils import download_file, extract_archive

from ..core.toml_compat import tomllib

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


def resolve_sdl3_image_dir(context: AppContext) -> Path | None:
    """Locate staged SDL3_image external directory (unused in distro and steamrt)."""
    if context.options.dist == "distro" or context.host.sys_platform == "steamrt":
        return None
    cand = external_os_dir(context) / "sdl3_image"
    if cand.is_dir() and any(cand.iterdir()):
        return cand
    return None


def _extract_dmg_frameworks(dmg_path: Path, dest_dir: Path) -> None:
    """Mount a macOS .dmg read-only and copy its macOS *.framework bundle(s) into dest_dir."""
    import shutil
    import subprocess
    import tempfile

    with tempfile.TemporaryDirectory() as mnt:
        subprocess.run(["hdiutil", "attach", "-nobrowse", "-readonly", "-mountpoint", mnt, str(dmg_path)], check=True)
        try:
            mnt_path = Path(mnt)
            candidates = sorted(
                p for p in mnt_path.rglob("*.framework")
                if p.is_dir()
                and p.parent.suffix != ".framework"
                and ("macos" in str(p).lower() or p.parent == mnt_path)
            )
            if not candidates:
                raise FileNotFoundError(f"No macOS .framework bundle found in {dmg_path.name}")
            dest_dir.mkdir(parents=True, exist_ok=True)
            for fw in candidates:
                dst_fw = dest_dir / fw.name
                if dst_fw.exists():
                    shutil.rmtree(dst_fw)
                shutil.copytree(fw, dst_fw, symlinks=True)
        finally:
            subprocess.run(["hdiutil", "detach", mnt], check=False)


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
    if archive.suffix == ".dmg":
        _extract_dmg_frameworks(archive, dest_dir)
    else:
        extract_archive(archive, dest_dir, strip_root=True)
    logger.info(f"[externals] Extracted {name} -> {dest_dir}")


def _process_externals_toml(ext_toml: Path, dest_base: Path, dl_dir: Path, plat: str, target_projects: set[str] | None,) -> None:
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
    dl_dir = context.paths.workspace_dir / "download"
    target_dir = dest_dir or (external_os_dir(context) / lib_name)
    _setup_archive_external(f"{lib_name}-{plat}", url, target_dir, dl_dir, sha256=sha)
    return target_dir


def ensure_linux_sdl3_image_built(context: AppContext, sdl_prefix: Path) -> Path | None:
    """Build SDL3_image from the staged source tarball under prebuilt/external/linux/sdl3_image on Linux."""
    if context.options.dist == "distro" or context.host.sys_platform != "linux":
        return None
    img_dir = external_os_dir(context) / "sdl3_image"
    if not img_dir.is_dir():
        return None
    if any(img_dir.rglob("sdl3-image.pc")):
        return img_dir
    if not (img_dir / "CMakeLists.txt").is_file():
        return img_dir

    import subprocess
    import tempfile

    with tempfile.TemporaryDirectory(prefix="ass-sdl3-image-") as tmp:
        bld_dir = Path(tmp) / "build"
        subprocess.run(
            [
                "cmake", "-S", str(img_dir), "-B", str(bld_dir),
                "-DCMAKE_BUILD_TYPE=Release",
                f"-DCMAKE_INSTALL_PREFIX={img_dir}",
                f"-DCMAKE_PREFIX_PATH={sdl_prefix}",
                "-DSDLIMAGE_SHARED=ON", "-DSDLIMAGE_STATIC=OFF",
                "-DSDLIMAGE_TESTS=OFF", "-DSDLIMAGE_SAMPLES=OFF",
            ],
            check=True,
        )
        subprocess.run(["cmake", "--build", str(bld_dir), "--parallel"], check=True)
        subprocess.run(["cmake", "--install", str(bld_dir)], check=True)

    for pc_file in img_dir.rglob("*.pc"):
        rel_depth = len(pc_file.parent.relative_to(img_dir).parts)
        rel_prefix = "${pcfiledir}" + ("/.." * rel_depth)
        lines = pc_file.read_text(encoding="utf-8").splitlines()
        new_lines = [f"prefix={rel_prefix}" if line.startswith("prefix=") else line for line in lines]
        pc_file.write_text("\n".join(new_lines) + "\n", encoding="utf-8")
    logger.info(f"[externals] Built SDL3_image -> {img_dir}")
    return img_dir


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

    dl_dir = context.paths.workspace_dir / "download"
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
