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

"""Build-time native shader compiler for ASS (DFSG-compliant on Linux via glslangValidator)."""

from __future__ import annotations

import argparse
import logging
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from ..core.model import AppContext

logger = logging.getLogger(__name__)

ENTRYPOINTS_RE = re.compile(r'entrypoints\s*=\s*"([^"]+)"')
STAGE_RE = re.compile(r'stage\s*=\s*"([^"]+)"')


def _find_shadercross(workspace_dir: Path) -> Path | None:
    exe = "shadercross.exe" if sys.platform == "win32" else "shadercross"
    found = shutil.which(exe)
    if found:
        return Path(found)
    plat_prebuilt = "win32" if sys.platform == "win32" else "darwin" if sys.platform == "darwin" else "linux"
    plat_legacy = "win64" if sys.platform == "win32" else "macos" if sys.platform == "darwin" else "linux64"
    for cand in (
        workspace_dir / "ass-mod-shader-hotreload" / "external" / plat_legacy / "sdl3_shadercross" / "bin" / exe,
        workspace_dir / "prebuilt" / "external" / plat_prebuilt / "sdl3_shadercross" / "bin" / exe,
        workspace_dir / "ass-desktop" / "external" / plat_legacy / "sdl_shadercross" / "bin" / exe,
    ):
        if cand.is_file():
            return cand
    return None


def _find_dxc() -> Path | None:
    found = shutil.which("dxc.exe" if sys.platform == "win32" else "dxc")
    if found:
        return Path(found)
    if sys.platform == "win32":
        kits = Path(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")) / "Windows Kits" / "10" / "bin"
        if kits.is_dir():
            for p in sorted(kits.glob("*/x64/dxc.exe"), reverse=True):
                return p
    return None


def _shader_meta(hlsl_path: Path) -> tuple[str, list[str]] | None:
    name = hlsl_path.name
    is_vert = name.endswith(".vert.hlsl")
    is_frag = name.endswith(".frag.hlsl")
    text = hlsl_path.read_text(encoding="utf-8", errors="replace")
    has_tag = ("@filter" in text) or ("@shader" in text)
    if not (is_vert or is_frag or has_tag):
        return None
    stage = "vertex" if is_vert else "fragment"
    m_stage = STAGE_RE.search(text)
    if m_stage and m_stage.group(1).strip() == "vertex":
        stage = "vertex"
    m_ep = ENTRYPOINTS_RE.search(text)
    eps = [e.strip() for e in m_ep.group(1).split(",") if e.strip()] if m_ep else ["main"]
    return stage, eps


def _run_compiler(cmd: list[str], *, env: dict[str, str] | None = None) -> None:
    res = subprocess.run(cmd, env=env, capture_output=True, text=True, check=False)
    if res.returncode != 0:
        if res.stdout:
            sys.stderr.write(res.stdout)
        if res.stderr:
            sys.stderr.write(res.stderr)
        raise subprocess.CalledProcessError(res.returncode, cmd)


def _compile_one(
    hlsl: Path,
    include_dir: Path,
    out_stem: Path,
    stage: str,
    ep: str,
    target_os: str,
    workspace_dir: Path,
    min_mtime: float,
) -> bool:
    out_stem.parent.mkdir(parents=True, exist_ok=True)
    if target_os in ("linux", "steamrt"):
        out_path = out_stem.with_suffix(out_stem.suffix + ".spv")
        if out_path.is_file() and out_path.stat().st_mtime >= min_mtime:
            return False
        glslang = shutil.which("glslangValidator")
        if glslang:
            gstage = "vert" if stage == "vertex" else "frag"
            _run_compiler([glslang, "-D", "-V", "-S", gstage, "-e", ep, f"-I{include_dir}", "-o", str(out_path), str(hlsl)])
            return True
        sc = _find_shadercross(workspace_dir)
        if sc:
            env = os.environ.copy()
            env["LD_LIBRARY_PATH"] = f"{sc.parent.parent / 'lib'}:{env.get('LD_LIBRARY_PATH', '')}"
            _run_compiler(
                [str(sc), str(hlsl), "-I", str(include_dir), "-s", "HLSL", "-d", "SPIRV", "-t", stage, "-e", ep, "-o", str(out_path)],
                env=env,
            )
            return True
        raise FileNotFoundError("Neither glslangValidator (glslang-tools) nor shadercross found for Linux SPIR-V build.")

    if target_os == "win32":
        out_path = out_stem.with_suffix(out_stem.suffix + ".dxil")
        if out_path.is_file() and out_path.stat().st_mtime >= min_mtime:
            return False
        dxc = _find_dxc()
        if dxc:
            profile = "vs_6_0" if stage == "vertex" else "ps_6_0"
            _run_compiler([str(dxc), "-T", profile, "-E", ep, "-I", str(include_dir), "-Fo", str(out_path), str(hlsl)])
            return True
        sc = _find_shadercross(workspace_dir)
        if sc:
            _run_compiler([str(sc), str(hlsl), "-I", str(include_dir), "-s", "HLSL", "-d", "DXIL", "-t", stage, "-e", ep, "-o", str(out_path)])
            return True
        raise FileNotFoundError("Neither dxc.exe nor shadercross.exe found for Windows DXIL build.")

    if target_os == "darwin":
        out_path = out_stem.with_suffix(out_stem.suffix + ".msl")
        if out_path.is_file() and out_path.stat().st_mtime >= min_mtime:
            return False
        sc = _find_shadercross(workspace_dir)
        if sc:
            env = os.environ.copy()
            env["DYLD_LIBRARY_PATH"] = f"{sc.parent.parent / 'lib'}:{env.get('DYLD_LIBRARY_PATH', '')}"
            _run_compiler(
                [str(sc), str(hlsl), "-I", str(include_dir), "-s", "HLSL", "-d", "MSL", "-t", stage, "-e", ep, "-o", str(out_path)],
                env=env,
            )
            return True
        glslang = shutil.which("glslangValidator")
        spv_cross = shutil.which("spirv-cross")
        if glslang and spv_cross:
            tmp_spv = out_path.with_suffix(".tmp.spv")
            try:
                gstage = "vert" if stage == "vertex" else "frag"
                _run_compiler([glslang, "-D", "-V", "-S", gstage, "-e", ep, f"-I{include_dir}", "-o", str(tmp_spv), str(hlsl)])
                _run_compiler([spv_cross, "--msl", str(tmp_spv), "--output", str(out_path)])
            finally:
                tmp_spv.unlink(missing_ok=True)
            return True
        raise FileNotFoundError("Neither shadercross nor glslangValidator+spirv-cross found for macOS MSL build.")
    return False


def compile_shader_tree(
    src_root: Path,
    out_root: Path,
    include_dir: Path,
    target_os: str,
    workspace_dir: Path,
) -> int:
    """Compile all annotated/staged .hlsl shaders under src_root into out_root for target_os."""
    if not src_root.is_dir():
        return 0
    inc_mtime = 0.0
    if include_dir.is_dir():
        for inc_hlsl in include_dir.glob("*.hlsl"):
            if not inc_hlsl.name.endswith((".vert.hlsl", ".frag.hlsl")):
                inc_mtime = max(inc_mtime, inc_hlsl.stat().st_mtime)
    compiled = 0
    for hlsl in sorted(src_root.rglob("*.hlsl")):
        meta = _shader_meta(hlsl)
        if not meta:
            continue
        stage, eps = meta
        rel = hlsl.relative_to(src_root)
        rel_no_hlsl = rel.with_suffix("")
        min_mtime = max(hlsl.stat().st_mtime, inc_mtime)
        for ep in eps:
            if ep == "main":
                out_stem = out_root / rel_no_hlsl
            else:
                out_stem = out_root / rel_no_hlsl.parent / f"{rel_no_hlsl.name}.{ep}"
            if _compile_one(hlsl, include_dir, out_stem, stage, ep, target_os, workspace_dir, min_mtime):
                compiled += 1
    if compiled:
        logger.info(f"[shaders] Compiled {compiled} shader target(s) -> {out_root}")
    return compiled


def stage_mod_shaders(context: AppContext, proj_dir: Path, dst_mod_dir: Path, *, compile_now: bool = True) -> int:
    """Copy a mod's shaders/ tree into dst_mod_dir/shaders and compile .hlsl shaders if present."""
    src_shaders = proj_dir / "shaders"
    if not src_shaders.is_dir():
        return 0
    dst_shaders = dst_mod_dir / "shaders"
    shutil.copytree(src_shaders, dst_shaders, dirs_exist_ok=True)
    if not compile_now:
        return 0
    ws = context.paths.workspace_dir
    inc_dir = ws / "ass-desktop" / "data" / "shaders"
    if not inc_dir.is_dir():
        inc_dir = src_shaders
    return compile_shader_tree(src_shaders, dst_shaders, inc_dir, context.host.sys_platform, ws)


def ensure_build_shader_compiler(context: AppContext) -> None:
    """Ensure a build-time HLSL compiler is available for the host OS (downloads darwin shadercross if needed)."""
    plat = context.host.sys_platform
    if plat in ("linux", "steamrt"):
        if not shutil.which("glslangValidator"):
            logger.warning("[shaders] glslangValidator not found in PATH (install glslang-tools).")
        return
    if plat == "win32":
        if not _find_dxc() and not _find_shadercross(context.paths.workspace_dir):
            logger.info("[shaders] dxc.exe not in PATH; will probe Windows Kits or shadercross.")
        return
    if plat == "darwin":
        if shutil.which("glslangValidator") and shutil.which("spirv-cross"):
            return
        if _find_shadercross(context.paths.workspace_dir) is not None:
            return
        from .externals import ensure_external

        sc_dir = ensure_external(context, "sdl3_shadercross")
        logger.info(f"[shaders] Staged build-time shadercross -> {sc_dir}")


def main() -> None:
    ap = argparse.ArgumentParser(description="Compile ASS HLSL shaders to host-native format.")
    ap.add_argument("--src-dir", required=True, type=Path)
    ap.add_argument("--out-dir", required=True, type=Path)
    ap.add_argument("--include-dir", required=True, type=Path)
    ap.add_argument("--stamp", type=Path, default=None)
    ap.add_argument("--target-os", default=sys.platform)
    args = ap.parse_args()

    workspace_dir = Path(__file__).resolve().parents[4]
    n = compile_shader_tree(args.src_dir, args.out_dir, args.include_dir, args.target_os, workspace_dir)
    if args.stamp:
        args.stamp.parent.mkdir(parents=True, exist_ok=True)
        args.stamp.write_text(f"compiled={n}\n", encoding="utf-8")


if __name__ == "__main__":
    main()
