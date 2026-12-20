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

from __future__ import annotations
import hashlib
import json
import shutil
from pathlib import Path
from typing import Any

from ..builders.build_helpers import build_output_dir, get_project_install_dir, resolve_dep_dir
from ..core.model import AppContext
from .externals import resolve_sdl3_image_dir


def resolve_sdl_dir(context: AppContext) -> Path | None:
    """Locate staged/installed/prebuilt ass-sdl directory (unused in distro and steamrt)."""
    if context.options.dist == "distro" or context.host.sys_platform == "steamrt":
        return None
    plat_stage = {
        "linux": context.paths.workspace_dir / "ass-sdl" / "build-lin" / "stage",
        "darwin": context.paths.workspace_dir / "ass-sdl" / "build-mac" / "stage",
        "win32": context.paths.workspace_dir / "ass-sdl" / "build-win" / "stage",
    }.get(context.host.sys_platform)
    candidates = [c for c in (plat_stage, get_project_install_dir(context, "sdl"), context.paths.prebuilt_dir / "ass-sdl") if c is not None]
    for candidate in candidates:
        if candidate.is_dir() and any(candidate.iterdir()):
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
                    for sub in ("third_party",):
                        if (sdk_inc / sub).is_dir():
                            expanded_incs.append(str(sdk_inc / sub))
                    expanded_incs.append(str(sdk_inc))
                else:
                    expanded_incs.append(inc)
            copy_t["include_dirs"] = expanded_incs
        if copy_t.get("link_sdk") or copy_t.get("link_sdk_stubs"):
            sdk_lib_dir = None
            sdk_ws = context.paths.workspace_dir / "ass-sdk"
            if sdk_ws.is_dir():
                ws_out = build_output_dir(context, sdk_ws)
                if ws_out.is_dir():
                    sdk_lib_dir = ws_out
            if sdk_lib_dir is None and sdk_dir and (sdk_dir / "lib").is_dir():
                sdk_lib_dir = sdk_dir / "lib"
            if sdk_lib_dir is None:
                inst_sdk_lib = get_project_install_dir(context, "sdk") / "lib"
                if inst_sdk_lib.is_dir():
                    sdk_lib_dir = inst_sdk_lib
            if sdk_lib_dir is None and sdk_ws.is_dir():
                sdk_lib_dir = build_output_dir(context, sdk_ws)
            if sdk_lib_dir:
                copy_t["lib_dirs"] = [*copy_t.get("lib_dirs", []), str(sdk_lib_dir)]
                if copy_t.get("link_sdk"):
                    sdk_lib_name = "ass-sdk.lib" if plat == "win32" else "ass-sdk"
                    copy_t["libs"] = [*copy_t.get("libs", []), sdk_lib_name]
                for stub in copy_t.get("link_sdk_stubs", []):
                    stub_name = f"{stub}.lib" if plat == "win32" else stub
                    copy_t["libs"] = [*copy_t.get("libs", []), stub_name]
        if "SDL3" in copy_t.get("frameworks", []):
            if sdl_dir is None and context.options.dist != "distro" and plat != "steamrt":
                raise FileNotFoundError(
                    f"[{copy_t.get('name', 'target')}] SDL3 directory not found "
                    "(checked install/ass-sdl, prebuilt/ass-sdl, ass-sdl/build-*/stage). "
                    "Run 'manage.py setup' or 'manage.py build sdl' first."
                )
            if sdl_dir:
                if plat == "darwin":
                    # Staged frameworks take precedence over any stale /Library/Frameworks install.
                    copy_t["framework_dirs"] = [str(sdl_dir), *copy_t.get("framework_dirs", [])]
                    copy_t["include_dirs"] = [*copy_t.get("include_dirs", []), str(sdl_dir / "SDL3.framework" / "Headers")]
                elif plat == "win32":
                    copy_t["include_dirs"] = [*copy_t.get("include_dirs", []), str(sdl_dir / "include")]
                    copy_t["lib_dirs"] = [*copy_t.get("lib_dirs", []), str(sdl_dir / "lib" / "x64")]
                    copy_t["libs"] = [*copy_t.get("libs", []), "SDL3.lib"]
        sdl_img_dir = resolve_sdl3_image_dir(context)
        if sdl_img_dir is None and sdl_dir is not None:
            sdl_img_dir = sdl_dir
        if "SDL3_image" in copy_t.get("frameworks", []) and plat == "darwin":
            if sdl_img_dir is not None and (sdl_img_dir / "SDL3_image.framework").is_dir():
                copy_t["framework_dirs"] = [str(sdl_img_dir), *copy_t.get("framework_dirs", [])]
                copy_t["include_dirs"] = [*copy_t.get("include_dirs", []), str(sdl_img_dir / "SDL3_image.framework" / "Headers")]
        elif "SDL3_image.lib" in copy_t.get("libs", []) and plat == "win32":
            if sdl_img_dir is not None:
                if (sdl_img_dir / "include").is_dir():
                    copy_t["include_dirs"] = [*copy_t.get("include_dirs", []), str(sdl_img_dir / "include")]
                if (sdl_img_dir / "lib" / "x64").is_dir():
                    copy_t["lib_dirs"] = [*copy_t.get("lib_dirs", []), str(sdl_img_dir / "lib" / "x64")]
        enriched.append(copy_t)
    return enriched


def stage_sdl_runtime(context: AppContext, dst_dir: Path) -> None:
    """Copy shipped SDL3, SDL3_image, and forksdl runtime libraries/frameworks into dst_dir."""
    sdl_dir = resolve_sdl_dir(context)
    sdl_img_dir = resolve_sdl3_image_dir(context)
    if not sdl_dir and not sdl_img_dir:
        return
    dst_dir.mkdir(parents=True, exist_ok=True)
    plat = context.host.sys_platform
    roots = [r for r in (sdl_dir, sdl_img_dir) if r is not None]
    if plat in ("linux", "steamrt"):
        for root in roots:
            for lib_sub in ("lib", "lib64"):
                ldir = root / lib_sub
                if ldir.is_dir():
                    for pattern in ("libSDL3.so*", "libSDL3_image.so*", "libforksdl.so*"):
                        for so in ldir.glob(pattern):
                            dst = dst_dir / so.name
                            if dst.exists() or dst.is_symlink():
                                dst.unlink()
                            shutil.copy2(so, dst, follow_symlinks=False)
    elif plat == "win32":
        for root in roots:
            for dll_name in ("SDL3.dll", "SDL3_image.dll", "forksdl.dll"):
                dll = root / "lib" / "x64" / dll_name
                if dll.is_file():
                    dst = dst_dir / dll.name
                    if dst.is_file():
                        s_st, d_st = dll.stat(), dst.stat()
                        if s_st.st_size == d_st.st_size and s_st.st_mtime_ns == d_st.st_mtime_ns:
                            continue
                    shutil.copy2(dll, dst)
    elif plat == "darwin":
        for root in roots:
            for fw_name in ("SDL3.framework", "SDL3_image.framework"):
                fw = root / fw_name
                if fw.is_dir():
                    dst_fw = dst_dir / fw_name
                    if dst_fw.exists():
                        shutil.rmtree(dst_fw)
                    shutil.copytree(fw, dst_fw, symlinks=True)
            for lib_sub in ("lib", "lib64"):
                ldir = root / lib_sub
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
                if plat == "win32" and dst.is_file():
                    s_st, d_st = lib.stat(), dst.stat()
                    if s_st.st_size == d_st.st_size and s_st.st_mtime_ns == d_st.st_mtime_ns:
                        continue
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
        (dst_dir / "ass.tag").write_text("portable\n", encoding="utf-8")


def stage_portable_launchers(dst_dir: Path, *, is_windows: bool) -> None:
    """Create root ass.sh / ass.cmd launcher scripts forwarding ass.args + CLI args to bin/ass-launcher (or bin/ass)."""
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
            "set \"BIN=%ROOT%bin\\ass-launcher.exe\"\r\n"
            "if not exist \"%BIN%\" set \"BIN=%ROOT%bin\\ass.exe\"\r\n"
            "\"%BIN%\" %EXTRA_ARGS% %*\r\n"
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
            "BIN=\"$ROOT/bin/ass-launcher\"\n"
            "[[ -x \"$BIN\" ]] || BIN=\"$ROOT/bin/ass\"\n"
            "exec \"$BIN\" \"${EXTRA_ARGS[@]}\" \"$@\"\n",
            encoding="utf-8",
        )
        sh_path.chmod(0o755)


def generate_trusted_mods_manifest(mods_dir: Path, out_json_path: Path) -> None:
    """Hash installed mod primaries and companions under mods_dir into trusted_mods.json (schema_version 1)."""
    trusted: list[dict[str, str]] = []
    if mods_dir.is_dir():
        for mod_dir in sorted(p for p in mods_dir.iterdir() if p.is_dir()):
            mname = mod_dir.name
            primary_names = (f"{mname}.dll", f"lib{mname}.so", f"{mname}.so", f"lib{mname}.dylib", f"{mname}.dylib")
            primary = next((mod_dir / n for n in primary_names if (mod_dir / n).is_file()), None)
            if not primary:
                continue
            sha = hashlib.sha256(primary.read_bytes()).hexdigest()
            companions = sorted(
                f for f in mod_dir.iterdir()
                if f.is_file() and f != primary and f.suffix in (".so", ".dylib", ".dll")
            )
            comp_sha = ""
            if companions:
                h = hashlib.sha256()
                for c in companions:
                    h.update(c.name.encode("utf-8"))
                    h.update(b"\0")
                    h.update(c.read_bytes())
                comp_sha = h.hexdigest()
            trusted.append({
                "id": mname,
                "filename": primary.name,
                "sha256": sha,
                "companions_sha256": comp_sha,
            })
    out_json_path.parent.mkdir(parents=True, exist_ok=True)
    out_json_path.write_text(
        json.dumps({"schema_version": 1, "trusted_mods": trusted}, indent=2) + "\n",
        encoding="utf-8",
    )


def audit_steamrt_bundle(bundle_dir: Path) -> None:
    """Ensure no libSDL3.so* is shipped in a SteamRT4 bundle (system SteamRT SDL3 must be used)."""
    offenders = list(bundle_dir.rglob("libSDL3.so*"))
    if offenders:
        names = ", ".join(str(p.relative_to(bundle_dir)) for p in offenders)
        raise RuntimeError(f"SteamRT4 bundle must not ship SDL3 libraries: {names}")
