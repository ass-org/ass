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

from __future__ import annotations
import logging
import os
import shutil
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any

from ..ass.externals import external_pkgconfig_paths
from ..core.model import AppContext, ProjectConfig
from ..builders.msbuild_gen import generate_msbuild_project
from ..core.utils import get_project_dirname, resolve_install_root, run_cmd
from ..core.versioning import generate_project_version
from ..builders.xcode_gen import generate_xcode_project
from ..builders.mac_makefile_gen import generate_mac_makefile

logger = logging.getLogger(__name__)


def find_bash() -> Path | None:
    """Locate bash, preferring Git Bash over the Windows WSL System32\\bash.exe stub on win32."""
    if sys.platform == "win32":
        for cand in (
            Path(r"C:\Program Files\Git\bin\bash.exe"),
            Path(r"C:\Program Files\Git\usr\bin\bash.exe"),
        ):
            if cand.is_file():
                return cand
    found = shutil.which("bash")
    return Path(found) if found else None


def find_msbuild() -> Path | None:
    """Locate MSBuild.exe via PATH or Visual Studio's vswhere.exe."""
    found = shutil.which("msbuild")
    if found:
        return Path(found)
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
                    return Path(line)
        except (subprocess.CalledProcessError, OSError):
            pass
    return None


def find_cmake() -> Path | None:
    """Locate cmake via PATH, macOS CMake.app, Visual Studio's bundled CMake (vswhere), or standard Windows install paths."""
    found = shutil.which("cmake")
    if found:
        return Path(found)
    if sys.platform == "darwin":
        cmake_app = Path("/Applications/CMake.app/Contents/bin/cmake")
        if cmake_app.is_file() and os.access(cmake_app, os.X_OK):
            return cmake_app
    if sys.platform == "win32":
        vswhere = Path(r"C:\Program Files (x86)\Microsoft Visual Studio\Installer\vswhere.exe")
        if vswhere.is_file():
            try:
                res = subprocess.run(
                    [
                        str(vswhere),
                        "-latest",
                        "-products", "*",
                        "-find", r"Common7\IDE\CommonExtensions\Microsoft\CMake\CMake\bin\cmake.exe",
                    ],
                    capture_output=True,
                    text=True,
                    check=True,
                )
                for line in res.stdout.splitlines():
                    line = line.strip()
                    if line and Path(line).is_file():
                        return Path(line)
            except (subprocess.CalledProcessError, OSError):
                pass
        for cand in (
            Path(r"C:\Program Files\CMake\bin\cmake.exe"),
            Path(r"C:\Program Files (x86)\CMake\bin\cmake.exe"),
        ):
            if cand.is_file():
                return cand
    return None


def require_tools(proj_name: str, tools: list[str]) -> None:
    missing = []
    for tool in tools:
        if tool == "msbuild":
            found = find_msbuild()
        elif tool == "cmake":
            found = find_cmake()
        elif tool == "bash":
            found = find_bash()
        else:
            found = shutil.which(tool)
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


def meson_build_dir(proj_dir: Path, build_type: str, sanitize: str | None = None) -> Path:
    suffix = f"-{sanitize.replace(',', '_')}" if sanitize else ""
    return proj_dir / "build-lin" / f"{build_type}{suffix}"


def _meson_buildtype(build_type: str) -> str:
    return "debugoptimized" if build_type.lower() in ("relwithdebinfo", "release") else "debug"


def get_project_install_dir(context: AppContext, proj_name: str) -> Path:
    cli_prefix = getattr(context.options, "install_prefix", None)
    root = resolve_install_root(context.paths.installs_dir, cli_prefix)
    return root / get_project_dirname(proj_name)


def resolve_dep_dir(context: AppContext, dep_name: str) -> Path | None:
    """Locate a dependency directory, preferring fresh in-workspace stage/source over install/prebuilt."""
    src = context.paths.workspace_dir / get_project_dirname(dep_name)
    plat_dir = {"linux": "build-lin", "steamrt": "build-steamrt4", "darwin": "build-mac", "win32": "build-win"}.get(
        context.host.sys_platform, "build"
    )
    if src.is_dir():
        for stage in (src / plat_dir / "stage", src / "build" / "stage"):
            if stage.is_dir() and any(stage.iterdir()):
                return stage
        if (src / "include").is_dir():
            return src
    inst = get_project_install_dir(context, dep_name)
    if inst.is_dir() and any(inst.iterdir()):
        return inst
    pre = context.paths.prebuilt_dir / get_project_dirname(dep_name)
    if pre.is_dir() and any(pre.iterdir()):
        return pre
    if src.is_dir():
        return src
    return None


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
    *,
    target_enricher: Callable[[AppContext, list[dict[str, Any]]], list[dict[str, Any]]] | None = None,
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
        sanitize = getattr(context.options, "sanitize", None)
        coverage = getattr(context.options, "coverage", False)
        bdir = meson_build_dir(proj_dir, context.options.build_type, sanitize)
        mtype = _meson_buildtype(context.options.build_type)
        if context.options.dist == "distro":
            cli_prefix = getattr(context.options, "install_prefix", None)
            prefix = cli_prefix or os.getenv("PREFIX", "").strip() or "/usr"
        else:
            prefix = str(get_project_install_dir(context, proj.name))
        pc_paths = external_pkgconfig_paths(context)
        if pc_paths:
            prev = os.environ.get("PKG_CONFIG_PATH", "")
            joined = os.pathsep.join([*(str(p) for p in pc_paths), *([prev] if prev else [])])
            os.environ["PKG_CONFIG_PATH"] = joined
        san_args = [f"-Db_sanitize={sanitize}"] if sanitize else []
        cov_args = ["-Db_coverage=true"] if coverage else []
        ndebug_arg = "-Db_ndebug=false" if context.options.build_type == "Debug" else "-Db_ndebug=true"
        fp_flags = ["-fno-omit-frame-pointer"]
        if context.host.arch == "x64":
            fp_flags.append("-mno-omit-leaf-frame-pointer")
        tracy_enabled = getattr(context.options, "tracy", False)
        c_args = list(fp_flags)
        cpp_args = list(fp_flags)
        tracy_meson: list[str] = []
        if tracy_enabled:
            from ..quality.profiler import ensure_tracy_client

            tracy_dir = ensure_tracy_client(context)
            tracy_inc = tracy_dir / "public"
            c_args += ["-DTRACY_ENABLE=1", f"-I{tracy_inc}"]
            cpp_args += ["-DTRACY_ENABLE=1", f"-I{tracy_inc}"]
            mopts = proj_dir / "meson_options.txt"
            if mopts.is_file() and "'tracy'" in mopts.read_text(encoding="utf-8", errors="ignore"):
                tracy_meson = ["-Dtracy=true"]
        fp_meson = [
            ndebug_arg,
            f"-Dc_args={c_args}",
            f"-Dcpp_args={cpp_args}",
            *tracy_meson,
        ]
        if (bdir / "build.ninja").is_file():
            run_cmd(proj_dir, ["meson", "configure", str(bdir), f"--buildtype={mtype}", f"--prefix={prefix}", *san_args, *cov_args, *fp_meson])
        else:
            run_cmd(proj_dir, ["meson", "setup", str(bdir), f"--buildtype={mtype}", f"--prefix={prefix}", *san_args, *cov_args, *fp_meson])
    elif plat == "darwin":
        if targets:
            final_targets = target_enricher(context, targets) if target_enricher else targets
            generate_xcode_project(proj_dir, get_project_dirname(proj.name), final_targets)
            generate_mac_makefile(proj_dir, get_project_dirname(proj.name), final_targets)
    elif plat == "win32":
        if targets:
            final_targets = target_enricher(context, targets) if target_enricher else targets
            generate_msbuild_project(proj_dir, get_project_dirname(proj.name), final_targets)
    else:
        raise RuntimeError(f"Unsupported platform for configure: {plat}")


def load_targets(
    proj_dir: Path,
    platform: str,
    *,
    extra_include_dirs: list[str] | None = None,
    extra_lib_dirs: list[str] | None = None,
    extra_ldflags: list[str] | None = None,
) -> list[dict[str, Any]]:
    """Build declarative target dicts for a platform from <proj_dir>/meta/targets.toml."""
    from ..core.toml_compat import tomllib

    toml_path = proj_dir / "meta" / "targets.toml"
    with toml_path.open("rb") as f:
        data = tomllib.load(f)

    common = data.get("common", {})
    common_inc = [*common.get("include_dirs", []), *common.get(f"{platform}_include_dirs", [])]
    if extra_include_dirs:
        common_inc.extend(extra_include_dirs)

    result: list[dict[str, Any]] = []
    for key, tgt in data.get("targets", {}).items():
        allowed = tgt.get("platforms")
        if allowed and platform not in allowed:
            continue
        kind = tgt.get("kind") or tgt.get("type") or "exe"
        is_mod = kind == "mod"
        sources = [
            *tgt.get("sources", []),
            *tgt.get(f"{platform}_sources", []),
            *tgt.get("third_party_sources", []),
            *tgt.get(f"{platform}_third_party_sources", []),
        ]
        inc_dirs = [
            *common_inc,
            *tgt.get("include_dirs", []),
            *tgt.get(f"{platform}_include_dirs", []),
        ]
        if is_mod:
            for mod_inc in ("meta", "../ass-sdk/include"):
                if mod_inc not in inc_dirs:
                    inc_dirs.append(mod_inc)
        entry: dict[str, Any] = {
            "name": tgt.get("name", key),
            "kind": kind,
            "sources": sources,
            "include_dirs": inc_dirs,
        }
        if tgt.get("product_name"):
            entry["product_name"] = str(tgt["product_name"])
        if tgt.get("def_file"):
            entry["def_file"] = str(tgt["def_file"])
        for field in (
            "defines",
            "frameworks",
            "framework_dirs",
            "libs",
            "system_libs",
            "extra_cflags",
            "extra_cxxflags",
            "extra_ldflags",
            "resources",
        ):
            vals = [*tgt.get(field, []), *tgt.get(f"{platform}_{field}", [])]
            if field == "extra_ldflags" and extra_ldflags and tgt.get("use_extra_ldflags"):
                vals.extend(extra_ldflags)
            if vals:
                entry[field] = vals
        lib_dirs = [*tgt.get("lib_dirs", []), *tgt.get(f"{platform}_lib_dirs", [])]
        if extra_lib_dirs and tgt.get("use_extra_lib_dirs"):
            lib_dirs.extend(extra_lib_dirs)
        if lib_dirs:
            entry["lib_dirs"] = lib_dirs
        if tgt.get("depends_on"):
            entry["depends_on"] = list(tgt["depends_on"])
        if tgt.get("link_sdk"):
            entry["link_sdk"] = True
        if "link_sdk_stubs" in tgt:
            stubs_val = tgt["link_sdk_stubs"]
            if stubs_val:
                entry["link_sdk_stubs"] = list(stubs_val)
        elif is_mod:
            entry["link_sdk_stubs"] = ["ass-engine", "ass-ui"]
        vis_default = True if (is_mod and platform == "darwin") else False
        vis = tgt.get(f"{platform}_visibility_hidden", tgt.get("visibility_hidden", vis_default))
        if vis:
            entry["visibility_hidden"] = bool(vis)
        native_arch = tgt.get(f"{platform}_native_arch_only", tgt.get("native_arch_only", False))
        if native_arch:
            entry["native_arch_only"] = True
        if tgt.get("subsystem"):
            entry["subsystem"] = dict(tgt["subsystem"])
        elif is_mod and platform == "win32":
            entry["subsystem"] = {"Debug": "Windows", "RelWithDebInfo": "Windows"}
        if is_mod:
            defs = list(entry.get("defines", []))
            for d in ("ASS_BUILDING_MOD=1", *(["WIN32_LEAN_AND_MEAN", "_CRT_SECURE_NO_WARNINGS"] if platform == "win32" else [])):
                if d not in defs:
                    defs.append(d)
            entry["defines"] = defs
            fws = list(entry.get("frameworks", []))
            if "SDL3" not in fws:
                fws.append("SDL3")
            entry["frameworks"] = fws
            if platform == "darwin":
                ld_flags = list(entry.get("extra_ldflags", []))
                for rf in ("-Wl,-rpath,@loader_path", "-Wl,-rpath,@executable_path/lib"):
                    if rf not in ld_flags:
                        ld_flags.append(rf)
                entry["extra_ldflags"] = ld_flags
        if "post_build_install" in tgt:
            pbi = tgt["post_build_install"]
            if pbi:
                entry["post_build_install"] = str(pbi)
        elif is_mod:
            entry["post_build_install"] = proj_dir.name.removeprefix("ass-")
        result.append(entry)
    return result


def load_target_sources(proj_dir: Path, target: str, platform: str, *, include_third_party: bool = True) -> list[str]:
    """Load source file lists for a target/platform from <proj_dir>/meta/targets.toml."""
    from ..core.toml_compat import tomllib

    toml_path = proj_dir / "meta" / "targets.toml"
    with toml_path.open("rb") as f:
        data = tomllib.load(f)
    tgt = data["targets"][target]
    sources = [*tgt.get("sources", []), *tgt.get(f"{platform}_sources", [])]
    if include_third_party:
        sources += [*tgt.get("third_party_sources", []), *tgt.get(f"{platform}_third_party_sources", [])]
    return sources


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
        dirname = get_project_dirname(proj.name)
        use_ide = getattr(context.options, "use_ide", False)
        mac_makefile = proj_dir / "build-mac" / "Makefile"
        if not use_ide and mac_makefile.is_file():
            cmd = ["make", "-C", proj_dir / "build-mac", "-f", "Makefile", f"BUILD_TYPE={btype}"]
            if jobs:
                cmd += [f"-j{jobs}"]
            run_cmd(proj_dir, cmd)
            return
        ide_proj = proj_dir / "ide" / f"{dirname}.xcodeproj"
        if ide_proj.is_dir():
            xcodeproj = ide_proj
            cmd = [
                "xcodebuild", "-project", xcodeproj, "-alltargets", "-configuration", btype,
                f"SYMROOT={proj_dir / 'build-mac' / 'build'}",
                f"OBJROOT={proj_dir / 'build-mac' / 'obj'}",
                "build",
            ]
        else:
            xcodeproj = proj_dir / "build-mac" / f"{dirname}.xcodeproj"
            cmd = ["xcodebuild", "-project", xcodeproj, "-alltargets", "-configuration", btype, "build"]
        if jobs:
            cmd += ["-jobs", str(jobs)]
        run_cmd(proj_dir, cmd)
    elif plat == "win32":
        dirname = get_project_dirname(proj.name)
        ide_sln = proj_dir / "ide" / f"{dirname}.sln"
        sln = ide_sln if ide_sln.is_file() else proj_dir / "build-win" / f"{dirname}.sln"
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
    is_shared = kind in ("shared_lib", "mod")

    if plat in ("linux", "steamrt"):
        fname = f"lib{name}.so" if is_shared else (f"lib{name}.a" if kind == "static_lib" else name)
        return meson_build_dir(proj_dir, btype) / fname
    if plat == "darwin":
        fname = f"lib{name}.dylib" if is_shared else (f"lib{name}.a" if kind == "static_lib" else name)
        return proj_dir / "build-mac" / "build" / btype / fname
    if plat == "win32":
        fname = f"{name}.dll" if is_shared else (f"{name}.lib" if kind == "static_lib" else f"{name}.exe")
        return proj_dir / "build-win" / "out" / btype / fname
    raise RuntimeError(f"Unsupported platform: {plat}")


def install_distro_project(context: AppContext, proj: ProjectConfig, proj_dir: Path) -> bool:
    """
    When --dist=distro is active on Linux, delegate installation to `meson install`
    so standard FHS paths (bin/, lib/<multiarch>/, include/, share/) and DESTDIR are honored.
    Returns True if handled as a distro install, False for portable/installer layout.
    """
    if context.options.dist != "distro":
        return False
    if not proj.distributable:
        logger.info(f"[{proj.name}] Skipping non-distributable project in distro mode.")
        return True
    bdir = meson_build_dir(proj_dir, context.options.build_type)
    run_cmd(proj_dir, ["meson", "install", "-C", bdir])
    return True


def copy_file_to(src: Path, dst_dir: Path) -> Path:
    dst_dir.mkdir(parents=True, exist_ok=True)
    dst = dst_dir / src.name
    if dst.is_file():
        s_st, d_st = src.stat(), dst.stat()
        if s_st.st_size == d_st.st_size and s_st.st_mtime_ns == d_st.st_mtime_ns:
            return dst
    # Unlink before copying on macOS so Apple Silicon creates a fresh APFS vnode
    # instead of corrupting the kernel's code-signature cache on in-place overwrite.
    if (sys.platform == "darwin" and dst.exists()) or dst.is_symlink():
        dst.unlink()
    shutil.copy2(src, dst)
    return dst
