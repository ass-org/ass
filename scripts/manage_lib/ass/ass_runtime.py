# ASS (Advanced Streaming Software) - ASS-specific runtime staging, packaging, and target helpers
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

import hashlib
import json
import shutil
from pathlib import Path
from typing import Any

from ..builders.build_helpers import build_output_dir, get_project_install_dir, resolve_dep_dir
from ..ass.externals import external_os_dir
from ..core.model import AppContext


def resolve_sdl_dir(context: AppContext) -> Path | None:
    """Locate staged/installed/prebuilt ass-sdl directory (unused in distro and steamrt)."""
    if context.options.dist == "distro" or context.host.sys_platform == "steamrt":
        return None
    for candidate in (
        get_project_install_dir(context, "sdl"),
        context.paths.prebuilt_dir / "ass-sdl",
        context.paths.workspace_dir / "ass-sdl" / "build-lin" / "stage",
        context.paths.workspace_dir / "ass-sdl" / "build-mac" / "stage",
        context.paths.workspace_dir / "ass-sdl" / "build-win" / "stage",
    ):
        if candidate.is_dir():
            return candidate
    return None


def prepare_ass_targets(context: AppContext, targets: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Enrich declarative Xcode/MSBuild targets with ASS SDK and SDL3 paths."""
    sdl_dir = resolve_sdl_dir(context)
    sdk_dir = resolve_dep_dir(context, "sdk")
    plat = context.host.sys_platform
    enriched: list[dict[str, Any]] = []
    for tgt in targets:
        copy_t = dict(tgt)
        if sdk_dir and (sdk_dir / "include").is_dir():
            sdk_inc = sdk_dir / "include"
            expanded_incs: list[str] = []
            for inc in copy_t.get("include_dirs", []):
                if inc == "../ass-sdk/include" or inc == str(sdk_inc):
                    for sub in ("ass", "tx", "third_party"):
                        if (sdk_inc / sub).is_dir():
                            expanded_incs.append(str(sdk_inc / sub))
                    expanded_incs.append(str(sdk_inc))
                else:
                    expanded_incs.append(inc)
            copy_t["include_dirs"] = expanded_incs
        if copy_t.get("link_sdk") or copy_t.get("link_sdk_stubs"):
            sdk_lib_dir = None
            if sdk_dir and (sdk_dir / "lib").is_dir():
                sdk_lib_dir = sdk_dir / "lib"
            elif (context.paths.workspace_dir / "ass-sdk").is_dir():
                cand = build_output_dir(context, context.paths.workspace_dir / "ass-sdk")
                if cand.is_dir():
                    sdk_lib_dir = cand
            if sdk_lib_dir:
                copy_t["lib_dirs"] = [*copy_t.get("lib_dirs", []), str(sdk_lib_dir)]
                if copy_t.get("link_sdk"):
                    sdk_lib_name = "ass-sdk.lib" if plat == "win32" else "ass-sdk"
                    copy_t["libs"] = [*copy_t.get("libs", []), sdk_lib_name]
                for stub in copy_t.get("link_sdk_stubs", []):
                    stub_name = f"{stub}.lib" if plat == "win32" else stub
                    copy_t["libs"] = [*copy_t.get("libs", []), stub_name]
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
                for pattern in ("libSDL3.so*", "libSDL3_image.so*", "libforksdl.so*"):
                    for so in ldir.glob(pattern):
                        dst = dst_dir / so.name
                        if dst.exists() or dst.is_symlink():
                            dst.unlink()
                        shutil.copy2(so, dst, follow_symlinks=False)
    elif plat == "win32":
        for dll in (
            sdl_dir / "lib" / "x64" / "SDL3.dll",
            sdl_dir / "lib" / "x64" / "SDL3_image.dll",
            sdl_dir / "lib" / "x64" / "forksdl.dll",
        ):
            if dll.is_file():
                shutil.copy2(dll, dst_dir / dll.name)
    elif plat == "darwin":
        for fw_name in ("SDL3.framework", "SDL3_image.framework"):
            fw = sdl_dir / fw_name
            if fw.is_dir():
                dst_fw = dst_dir / fw_name
                if dst_fw.exists():
                    shutil.rmtree(dst_fw)
                shutil.copytree(fw, dst_fw, symlinks=True)
        for lib_sub in ("lib", "lib64"):
            ldir = sdl_dir / lib_sub
            if ldir.is_dir():
                for dylib in ldir.glob("libforksdl*.dylib"):
                    dst = dst_dir / dylib.name
                    if dst.exists() or dst.is_symlink():
                        dst.unlink()
                    shutil.copy2(dylib, dst, follow_symlinks=False)


def resolve_ffmpeg_dir(context: AppContext) -> Path | None:
    """Locate staged/installed/prebuilt ass-ffmpeg directory for non-distro builds."""
    if context.options.dist == "distro":
        return None
    for candidate in (
        get_project_install_dir(context, "ffmpeg"),
        context.paths.prebuilt_dir / "ass-ffmpeg",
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


def stage_shadercross_runtime(context: AppContext, dst_dir: Path) -> None:
    """Copy shipped SDL3_shadercross runtime libraries into dst_dir for non-distro builds."""
    if context.options.dist == "distro":
        return
    sc_root = external_os_dir(context) / "sdl3_shadercross"
    if not sc_root.is_dir():
        return
    dst_dir.mkdir(parents=True, exist_ok=True)
    plat = context.host.sys_platform
    if plat in ("linux", "steamrt"):
        patterns = ("libSDL3_shadercross*.so*", "libspirv-cross*.so*", "libdxcompiler*.so*")
    elif plat == "darwin":
        patterns = ("libSDL3_shadercross*.dylib", "libspirv-cross*.dylib", "libdxcompiler*.dylib")
    elif plat == "win32":
        patterns = ("SDL3_shadercross.dll", "spirv-cross-c-shared.dll", "dxcompiler.dll", "dxil.dll")
    else:
        return
    for pat in patterns:
        for lib in sc_root.rglob(pat):
            if not (lib.is_file() or lib.is_symlink()):
                continue
            dst = dst_dir / lib.name
            if dst.exists() or dst.is_symlink():
                dst.unlink()
            shutil.copy2(lib, dst, follow_symlinks=False)


def stage_data_tree(src_data_dir: Path, dst_dir: Path, *, create_portable_marker: bool = True) -> None:
    """Copy a project's data/ tree into dst_dir/data/ and create ASS runtime directories."""
    dst_data = dst_dir / "data"
    if src_data_dir.is_dir():
        shutil.copytree(
            src_data_dir,
            dst_data,
            dirs_exist_ok=True,
            ignore=shutil.ignore_patterns("*.pot", "*.po"),
        )
    dst_locale = dst_data / "locale"
    if dst_locale.is_dir():
        for ext in ("*.pot", "*.po"):
            for stale in dst_locale.rglob(ext):
                stale.unlink()
    for sub in (
        "assets/fonts",
        "assets/9slice",
        "cache/crashes",
        "cache/shaders",
        "cache/mods_shadow",
        "captures",
        "config/local",
    ):
        (dst_data / sub).mkdir(parents=True, exist_ok=True)
    if create_portable_marker:
        (dst_dir / "portable.txt").write_text("portable\n", encoding="utf-8")


def stage_portable_launchers(dst_dir: Path, *, is_windows: bool) -> None:
    """Create root ass.sh / ass.cmd launcher scripts that forward ass.args + CLI args to bin/ass."""
    if is_windows:
        cmd_path = dst_dir / "ass.cmd"
        cmd_path.write_text(
            "@echo off\r\n"
            "setlocal EnableDelayedExpansion\r\n"
            "set \"ROOT=%~dp0\"\r\n"
            "set \"EXTRA_ARGS=\"\r\n"
            "if exist \"%ROOT%ass.args\" (\r\n"
            "    for /f \"usebackq eol=# tokens=* delims=\" %%A in (\"%ROOT%ass.args\") do (\r\n"
            "        if not \"%%~A\"==\"\" set \"EXTRA_ARGS=!EXTRA_ARGS! %%A\"\r\n"
            "    )\r\n"
            ")\r\n"
            "\"%ROOT%bin\\ass.exe\" %EXTRA_ARGS% %*\r\n"
            "exit /b %ERRORLEVEL%\r\n",
            encoding="utf-8",
        )
    else:
        sh_path = dst_dir / "ass.sh"
        sh_path.write_text(
            "#!/usr/bin/env bash\n"
            "set -euo pipefail\n"
            "ROOT=\"$(cd \"$(dirname \"${BASH_SOURCE[0]}\")\" && pwd)\"\n"
            "EXTRA_ARGS=()\n"
            "if [[ -f \"$ROOT/ass.args\" ]]; then\n"
            "    while IFS= read -r line || [[ -n \"$line\" ]]; do\n"
            "        line=\"${line%%#*}\"\n"
            "        line=\"${line#\"${line%%[![:space:]]*}\"}\"\n"
            "        line=\"${line%\"${line##*[![:space:]]}\"}\"\n"
            "        [[ -z \"$line\" ]] && continue\n"
            "        # shellcheck disable=SC2206\n"
            "        EXTRA_ARGS+=($line)\n"
            "    done < \"$ROOT/ass.args\"\n"
            "fi\n"
            "exec \"$ROOT/bin/ass\" \"${EXTRA_ARGS[@]}\" \"$@\"\n",
            encoding="utf-8",
        )
        sh_path.chmod(0o755)


def generate_trusted_mods_manifest(mods_dir: Path, out_json_path: Path) -> None:
    """Hash all mod shared libraries under mods_dir into a SHA-256 trusted_mods.json manifest."""
    entries: dict[str, str] = {}
    if mods_dir.is_dir():
        for lib in sorted(mods_dir.rglob("*")):
            if lib.is_file() and lib.suffix in (".so", ".dylib", ".dll"):
                rel = lib.relative_to(mods_dir).as_posix()
                entries[rel] = hashlib.sha256(lib.read_bytes()).hexdigest()
    out_json_path.parent.mkdir(parents=True, exist_ok=True)
    out_json_path.write_text(json.dumps({"mods": entries}, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def audit_steamrt_bundle(bundle_dir: Path) -> None:
    """Ensure no libSDL3.so* is shipped in a SteamRT4 bundle (system SteamRT SDL3 must be used)."""
    offenders = list(bundle_dir.rglob("libSDL3.so*"))
    if offenders:
        names = ", ".join(str(p.relative_to(bundle_dir)) for p in offenders)
        raise RuntimeError(f"SteamRT4 bundle must not ship SDL3 libraries: {names}")
