# ASS (Advanced Streaming Software) - shared multi-OS build helpers for project hooks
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
import os
import shutil
from pathlib import Path
from typing import Any

from .model import AppContext, ProjectConfig
from .msbuild_gen import generate_msbuild_project
from .utils import get_project_dirname, resolve_install_root, run_cmd
from .versioning import generate_project_version
from .xcode_gen import generate_xcode_project

logger = logging.getLogger(__name__)


def meson_build_dir(proj_dir: Path, build_type: str) -> Path:
    return proj_dir / "build-lin" / build_type


def _meson_buildtype(build_type: str) -> str:
    return "debugoptimized" if build_type.lower() in ("relwithdebinfo", "release") else "debug"


def get_project_install_dir(context: AppContext, proj_name: str) -> Path:
    cli_prefix = getattr(context.options, "install_prefix", None)
    root = resolve_install_root(context.paths.installs_dir, cli_prefix)
    return root / get_project_dirname(proj_name)


def resolve_dep_dir(context: AppContext, dep_name: str) -> Path | None:
    """Locate a dependency's installed or prebuilt directory."""
    inst = get_project_install_dir(context, dep_name)
    if inst.is_dir():
        return inst
    pre = context.paths.prebuilts_dir / get_project_dirname(dep_name)
    if pre.is_dir():
        return pre
    src = context.paths.workspace_dir / get_project_dirname(dep_name)
    if src.is_dir():
        return src
    return None


def configure_native_project(
    context: AppContext,
    proj: ProjectConfig,
    proj_dir: Path,
    targets: list[dict[str, Any]],
) -> None:
    """
    Generate VERSION + meta/version.h, then run the OS-native configure step:
    - Linux / SteamRT: meson setup build-lin/<BUILD_TYPE>
    - macOS: generate build-mac/<proj>.xcodeproj
    - Windows: generate build-win/<proj>.sln + .vcxproj
    """
    generate_project_version(proj_dir, fallback_rev=proj.rev)
    plat = context.host.sys_platform

    if plat in ("linux", "steamrt"):
        bdir = meson_build_dir(proj_dir, context.options.build_type)
        mtype = _meson_buildtype(context.options.build_type)
        if context.options.profile == "distro":
            cli_prefix = getattr(context.options, "install_prefix", None)
            prefix = cli_prefix or os.getenv("PREFIX", "").strip() or "/usr"
        else:
            prefix = str(get_project_install_dir(context, proj.name))
        if (bdir / "build.ninja").is_file():
            run_cmd(proj_dir, ["meson", "configure", str(bdir), f"--buildtype={mtype}", f"--prefix={prefix}"])
        else:
            run_cmd(proj_dir, ["meson", "setup", str(bdir), f"--buildtype={mtype}", f"--prefix={prefix}"])
    elif plat == "darwin":
        generate_xcode_project(proj_dir, get_project_dirname(proj.name), targets)
    elif plat == "win32":
        generate_msbuild_project(proj_dir, get_project_dirname(proj.name), targets)
    else:
        raise RuntimeError(f"Unsupported platform for configure: {plat}")


def make_native_project(context: AppContext, proj: ProjectConfig, proj_dir: Path) -> None:
    plat = context.host.sys_platform
    jobs = getattr(context.options, "jobs", None)
    btype = context.options.build_type

    if plat in ("linux", "steamrt"):
        bdir = meson_build_dir(proj_dir, btype)
        cmd: list[str | Path] = ["meson", "compile", "-C", bdir]
        if jobs:
            cmd += ["-j", str(jobs)]
        run_cmd(proj_dir, cmd)
    elif plat == "darwin":
        xcodeproj = proj_dir / "build-mac" / f"{get_project_dirname(proj.name)}.xcodeproj"
        cmd = ["xcodebuild", "-project", xcodeproj, "-alltargets", "-configuration", btype, "build"]
        if jobs:
            cmd += ["-jobs", str(jobs)]
        run_cmd(proj_dir, cmd)
    elif plat == "win32":
        sln = proj_dir / "build-win" / f"{get_project_dirname(proj.name)}.sln"
        cmd = ["msbuild", sln, f"/p:Configuration={btype}", "/p:Platform=x64"]
        if jobs:
            cmd += [f"/m:{jobs}"]
        run_cmd(proj_dir, cmd)
    else:
        raise RuntimeError(f"Unsupported platform for make: {plat}")


def find_built_artifact(context: AppContext, proj_dir: Path, name: str, kind: str = "exe") -> Path:
    plat = context.host.sys_platform
    btype = context.options.build_type

    if plat in ("linux", "steamrt"):
        fname = f"lib{name}.so" if kind == "shared_lib" else (f"lib{name}.a" if kind == "static_lib" else name)
        return meson_build_dir(proj_dir, btype) / fname
    if plat == "darwin":
        fname = f"lib{name}.dylib" if kind == "shared_lib" else (f"lib{name}.a" if kind == "static_lib" else name)
        return proj_dir / "build-mac" / "build" / btype / fname
    if plat == "win32":
        fname = f"{name}.dll" if kind == "shared_lib" else (f"{name}.lib" if kind == "static_lib" else f"{name}.exe")
        return proj_dir / "build-win" / "out" / btype / fname
    raise RuntimeError(f"Unsupported platform: {plat}")


def install_distro_project(context: AppContext, proj: ProjectConfig, proj_dir: Path) -> bool:
    """
    When --profile=distro is active on Linux, delegate installation to `meson install`
    so standard FHS paths (bin/, lib/<multiarch>/, include/, share/) and DESTDIR are honored.
    Returns True if handled as a distro install, False for portable layout.
    """
    if context.options.profile != "distro":
        return False
    if not proj.distributable:
        logger.info(f"[{proj.name}] Skipping non-distributable project in distro profile.")
        return True
    bdir = meson_build_dir(proj_dir, context.options.build_type)
    run_cmd(proj_dir, ["meson", "install", "-C", bdir])
    return True


def copy_file_to(src: Path, dst_dir: Path) -> Path:
    dst_dir.mkdir(parents=True, exist_ok=True)
    dst = dst_dir / src.name
    shutil.copy2(src, dst)
    return dst
