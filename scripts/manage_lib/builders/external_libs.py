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

"""Shared helpers for per-project `manage_hooks.py` `do_setup` hooks staging third-party libs in <project>/external/."""
from __future__ import annotations

import logging
import os
import shutil
import tempfile
from pathlib import Path

from ..core.model import AppContext
from ..core.utils import download_file, extract_archive, run_cmd

from ..core.toml_compat import tomllib

logger = logging.getLogger(__name__)


def external_download_dir(context: AppContext) -> Path:
    """Shared download cache (singular 'download', same as manage_lib.ass.externals)."""
    return context.paths.workspace_dir / "download"


def external_platform_dir(context: AppContext) -> str:
    """Per-project external/<subdir> name for the host platform."""
    return {"linux": "linux64", "steamrt": "linux64", "darwin": "macos", "win32": "win64"}.get(
        context.host.sys_platform, context.host.sys_platform
    )


def stage_archive(context: AppContext, name: str, url: str, dest: Path, marker: str, *, sha256: str = "", sha1: str = "") -> bool:
    """Download (cached + digest-checked) and extract an archive into dest (stripping the root dir).

    Skipped when dest/marker already exists. Returns True when something was staged.
    """
    if (dest / marker).exists():
        logger.info(f"[{name}] already staged in {dest}")
        return False
    archive = external_download_dir(context) / url.rsplit("/", 1)[-1].replace("%2B", "+")
    download_file(url, archive, sha256=sha256, sha1=sha1)
    logger.info(f"[{name}] Extracting {archive.name} -> {dest}")
    dest.parent.mkdir(parents=True, exist_ok=True)
    extract_archive(archive, dest, strip_root=True)
    return True


def ensure_cmake(context: AppContext, ext_plat_dir: Path) -> str:
    """Return a cmake executable: PATH, else a portable CMake staged under ext_plat_dir/cmake."""
    # From system
    found = shutil.which("cmake")
    if found:
        return found
    plat = context.host.sys_platform
    if plat == "darwin":
        cmake_app = "/Applications/CMake.app/Contents/bin/cmake"
        if os.path.isfile(cmake_app) and os.access(cmake_app, os.X_OK):
            return cmake_app
    # From staging
    if plat == "win32":
        binrel = "bin/cmake.exe"
    elif plat == "darwin":
        binrel = "CMake.app/Contents/bin/cmake"
    else:
        binrel = "bin/cmake"
    dest = ext_plat_dir / "cmake"
    cmake_bin = dest / binrel
    if not cmake_bin.is_file():
        ext_toml = context.paths.workspace_dir / "meta" / "externals.toml"
        with ext_toml.open("rb") as f:
            cfg = tomllib.load(f).get("cmake", {})
        url_key = "linux_url" if plat in ("linux", "steamrt") else f"{plat}_url"
        sha_key = "linux_sha256" if plat in ("linux", "steamrt") else f"{plat}_sha256"
        url = cfg[url_key]
        sha256 = cfg.get(sha_key, "")
        archive = external_download_dir(context) / url.rsplit("/", 1)[-1]
        download_file(url, archive, sha256=sha256)
        extract_archive(archive, dest, strip_root=True)
    return str(cmake_bin)


def cmake_build_install(context: AppContext, cmake: str, src_dir: Path, prefix: Path, cmake_args: list[str], *, jobs: int | None = None) -> None:
    """Configure, build (Release) and install a CMake project into prefix, in a throwaway build dir."""
    n_jobs = jobs or int(os.environ.get("CMAKE_BUILD_PARALLEL_LEVEL", "") or os.cpu_count() or 2)
    gen_args: list[str] = []
    if context.host.sys_platform == "win32":
        gen_args = ["-A", "x64"]
    elif shutil.which("ninja"):
        gen_args = ["-G", "Ninja"]
    with tempfile.TemporaryDirectory(prefix="ass-cmake-") as tmp:
        build = Path(tmp) / "build"
        if prefix.exists():
            shutil.rmtree(prefix)
        run_cmd(
            src_dir,
            [cmake, "-S", src_dir, "-B", build, *gen_args, "-DCMAKE_BUILD_TYPE=Release",
             f"-DCMAKE_INSTALL_PREFIX={prefix.as_posix()}", *cmake_args],
        )
        run_cmd(src_dir, [cmake, "--build", build, "--config", "Release", "--parallel", str(n_jobs)])
        run_cmd(src_dir, [cmake, "--install", build, "--config", "Release"])
