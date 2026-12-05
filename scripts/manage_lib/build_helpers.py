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
import subprocess
import sys
from pathlib import Path
from typing import Any

from .externals import external_pkgconfig_paths
from .model import AppContext, ProjectConfig
from .msbuild_gen import generate_msbuild_project
from .utils import get_project_dirname, resolve_install_root, run_cmd
from .versioning import generate_project_version
from .xcode_gen import generate_xcode_project

logger = logging.getLogger(__name__)


def find_bash() -> str | None:
    """Locate bash, preferring Git Bash over the Windows WSL System32\\bash.exe stub on win32."""
    if sys.platform == "win32":
        for cand in (
            Path(r"C:\Program Files\Git\bin\bash.exe"),
            Path(r"C:\Program Files\Git\usr\bin\bash.exe"),
        ):
            if cand.is_file():
                return str(cand)
    return shutil.which("bash")


def find_msbuild() -> str | None:
    """Locate MSBuild.exe via PATH or Visual Studio's vswhere.exe."""
    found = shutil.which("msbuild")
    if found:
        return found
    vswhere = Path(r"C:\Program Files (x86)\Microsoft Visual Studio\Installer\vswhere.exe")
    if vswhere.is_file():
        try:
            res = subprocess.run(
                [
                    str(vswhere),
                    "-latest",
                    "-products", "*",
                    "-requires", "Microsoft.Component.MSBuild",
                    "-find", r"MSBuild\**\Bin\MSBuild.exe",
                ],
                capture_output=True,
                text=True,
                check=True,
            )
            for line in res.stdout.splitlines():
                line = line.strip()
                if line and Path(line).is_file():
                    return line
        except (subprocess.CalledProcessError, OSError):
            pass
    return None


def require_tools(proj_name: str, tools: list[str]) -> None:
    missing = []
    for tool in tools:
        found = find_msbuild() if tool == "msbuild" else shutil.which(tool)
        if found:
            logger.info(f"[{proj_name}] {tool} found: {found}")
        else:
            missing.append(tool)
            logger.error(f"[{proj_name}] {tool} not found in PATH")
    if missing:
        logger.error(f"[{proj_name}] Missing prerequisite(s): {', '.join(missing)}")
        sys.exit(2)


def doctor_native_project(
    context: AppContext,
    proj: ProjectConfig,
    *,
    extra_linux: list[str] | None = None,
    extra_darwin: list[str] | None = None,
    extra_win32: list[str] | None = None,
) -> None:
    """Check OS-native C/C++ build tools required by Meson/Xcode/MSBuild projects."""
    if getattr(context.options, "skip_build_checks", False):
        return
    plat = context.host.sys_platform
    if plat in ("linux", "steamrt"):
        tools = ["meson", "gcc", "g++", "pkg-config", *(extra_linux or [])]
    elif plat == "darwin":
        tools = ["xcodebuild", *(extra_darwin or [])]
    elif plat == "win32":
        tools = ["msbuild", "robocopy", *(extra_win32 or [])]
    else:
        tools = []
    require_tools(proj.name, tools)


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


def resolve_sdl_dir(context: AppContext) -> Path | None:
    """Locate staged/installed/prebuilt ass-sdl directory (unused in distro and steamrt)."""
    if context.options.profile == "distro" or context.host.sys_platform == "steamrt":
        return None
    for candidate in (
        get_project_install_dir(context, "sdl"),
        context.paths.prebuilts_dir / "ass-sdl",
        context.paths.workspace_dir / "ass-sdl" / "build-lin" / "stage",
        context.paths.workspace_dir / "ass-sdl" / "build-mac" / "stage",
        context.paths.workspace_dir / "ass-sdl" / "build-win" / "stage",
    ):
        if candidate.is_dir():
            return candidate
    return None


def _enrich_targets_with_sdl(context: AppContext, targets: list[dict[str, Any]]) -> list[dict[str, Any]]:
    sdl_dir = resolve_sdl_dir(context)
    sdk_dir = resolve_dep_dir(context, "sdk")
    plat = context.host.sys_platform
    enriched: list[dict[str, Any]] = []
    for tgt in targets:
        copy_t = dict(tgt)
        # Resolve ../ass-sdk/include to prebuilts/ass-sdk/include when using prebuilt SDK
        if sdk_dir and (sdk_dir / "include").is_dir():
            sdk_inc = str(sdk_dir / "include")
            copy_t["include_dirs"] = [
                sdk_inc if inc == "../ass-sdk/include" else inc
                for inc in copy_t.get("include_dirs", [])
            ]
        if sdl_dir and "SDL3" in copy_t.get("frameworks", []):
            if plat == "darwin":
                copy_t["framework_dirs"] = [*copy_t.get("framework_dirs", []), str(sdl_dir)]
                copy_t["include_dirs"] = [*copy_t.get("include_dirs", []), str(sdl_dir / "SDL3.framework" / "Headers")]
            elif plat == "win32":
                copy_t["include_dirs"] = [*copy_t.get("include_dirs", []), str(sdl_dir / "include")]
                copy_t["lib_dirs"] = [*copy_t.get("lib_dirs", []), str(sdl_dir / "lib" / "x64")]
                copy_t["libs"] = [*copy_t.get("libs", []), "SDL3.lib"]
        enriched.append(copy_t)
    return enriched


def stage_sdl_runtime(context: AppContext, dst_dir: Path) -> None:
    """Copy shipped SDL3 runtime library/framework into dst_dir (build or install dir) for non-distro builds."""
    sdl_dir = resolve_sdl_dir(context)
    if not sdl_dir:
        return
    dst_dir.mkdir(parents=True, exist_ok=True)
    plat = context.host.sys_platform
    if plat in ("linux", "steamrt"):
        for lib_sub in ("lib", "lib64"):
            ldir = sdl_dir / lib_sub
            if ldir.is_dir():
                for so in ldir.glob("libSDL3.so*"):
                    dst = dst_dir / so.name
                    if dst.exists() or dst.is_symlink():
                        dst.unlink()
                    shutil.copy2(so, dst, follow_symlinks=False)
    elif plat == "win32":
        dll = sdl_dir / "lib" / "x64" / "SDL3.dll"
        if dll.is_file():
            shutil.copy2(dll, dst_dir / "SDL3.dll")
    elif plat == "darwin":
        fw = sdl_dir / "SDL3.framework"
        if fw.is_dir():
            dst_fw = dst_dir / "SDL3.framework"
            if dst_fw.exists():
                shutil.rmtree(dst_fw)
            shutil.copytree(fw, dst_fw, symlinks=True)


def resolve_ffmpeg_dir(context: AppContext) -> Path | None:
    """Locate staged/installed/prebuilt ass-ffmpeg directory for non-distro builds."""
    if context.options.profile == "distro":
        return None
    for candidate in (
        get_project_install_dir(context, "ffmpeg"),
        context.paths.prebuilts_dir / "ass-ffmpeg",
        context.paths.workspace_dir / "ass-ffmpeg" / "build" / "stage",
    ):
        if candidate.is_dir():
            return candidate
    return None


def stage_ffmpeg_runtime(context: AppContext, dst_dir: Path) -> None:
    """Copy shipped FFmpeg shared runtime libraries into dst_dir for non-distro builds."""
    ff_dir = resolve_ffmpeg_dir(context)
    if not ff_dir:
        return
    dst_dir.mkdir(parents=True, exist_ok=True)
    plat = context.host.sys_platform
    if plat in ("linux", "steamrt"):
        patterns = ("libav*.so*", "libsw*.so*")
        subdirs = ("lib", "lib64")
    elif plat == "darwin":
        patterns = ("libav*.dylib", "libsw*.dylib")
        subdirs = ("lib",)
    elif plat == "win32":
        patterns = ("av*.dll", "sw*.dll")
        subdirs = ("bin", "lib")
    else:
        return
    for sub in subdirs:
        sdir = ff_dir / sub
        if not sdir.is_dir():
            continue
        for pat in patterns:
            for lib in sdir.glob(pat):
                dst = dst_dir / lib.name
                if dst.exists() or dst.is_symlink():
                    dst.unlink()
                shutil.copy2(lib, dst, follow_symlinks=False)


def build_output_dir(context: AppContext, proj_dir: Path) -> Path:
    plat = context.host.sys_platform
    btype = context.options.build_type
    if plat in ("linux", "steamrt"):
        return meson_build_dir(proj_dir, btype)
    if plat == "darwin":
        return proj_dir / "build-mac" / "build" / btype
    if plat == "win32":
        return proj_dir / "build-win" / "out" / btype
    raise RuntimeError(f"Unsupported platform: {plat}")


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
        pc_paths = external_pkgconfig_paths(context)
        if pc_paths:
            prev = os.environ.get("PKG_CONFIG_PATH", "")
            joined = os.pathsep.join([*(str(p) for p in pc_paths), *([prev] if prev else [])])
            os.environ["PKG_CONFIG_PATH"] = joined
        if (bdir / "build.ninja").is_file():
            run_cmd(proj_dir, ["meson", "configure", str(bdir), f"--buildtype={mtype}", f"--prefix={prefix}"])
        else:
            run_cmd(proj_dir, ["meson", "setup", str(bdir), f"--buildtype={mtype}", f"--prefix={prefix}"])
    elif plat == "darwin":
        generate_xcode_project(proj_dir, get_project_dirname(proj.name), _enrich_targets_with_sdl(context, targets))
    elif plat == "win32":
        generate_msbuild_project(proj_dir, get_project_dirname(proj.name), _enrich_targets_with_sdl(context, targets))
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
        msbuild = find_msbuild() or "msbuild"
        cmd = [msbuild, sln, f"/p:Configuration={btype}", "/p:Platform=x64"]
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
