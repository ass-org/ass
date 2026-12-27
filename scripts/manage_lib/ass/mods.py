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

"""Shared verification, unit-test execution, and staging helpers for internal and external ASS mods."""
from __future__ import annotations

import json
import logging
import os
import shutil
import subprocess
from pathlib import Path

from ..builders.build_helpers import (
    build_output_dir,
    configure_native_project,
    copy_file_to,
    find_built_artifact,
    load_targets,
    meson_build_dir,
)
from ..core.model import AppContext, ProjectConfig
from ..core.utils import run_cmd
from .ass_runtime import generate_trusted_mods_manifest, prepare_ass_targets
from .shaders import compile_shader_tree, stage_mod_shaders

logger = logging.getLogger(__name__)


def configure_mod_project(
    context: AppContext,
    proj: ProjectConfig,
    proj_dir: Path,
    *,
    extra_include_dirs: list[str] | None = None,
    extra_lib_dirs: list[str] | None = None,
    extra_ldflags: list[str] | None = None,
) -> None:
    """Configure an ASS mod from meta/targets.toml across Linux (Meson), macOS (Xcode+Make), and Windows (MSBuild)."""
    plat = context.host.sys_platform
    if plat in ("darwin", "win32"):
        targets = load_targets(
            proj_dir,
            plat,
            extra_include_dirs=extra_include_dirs,
            extra_lib_dirs=extra_lib_dirs,
            extra_ldflags=extra_ldflags,
        )
        configure_native_project(context, proj, proj_dir, targets, target_enricher=prepare_ass_targets)
    else:
        configure_native_project(context, proj, proj_dir, [])


def default_mod_id(proj_name: str) -> str:
    """Convert a manifest project name (e.g. 'mod-skel-source') to C mod ID ('mod_skel_source')."""
    return proj_name.replace("-", "_")


def find_mod_manifest(src_root: Path, mod_id: str) -> Path | None:
    """Locate <mod_id>.json under meta/ (preferred) or src_root."""
    for cand in (src_root / "meta" / f"{mod_id}.json", src_root / f"{mod_id}.json"):
        if cand.is_file():
            return cand
    return None


def run_mod_unit_tests(context: AppContext, proj_dir: Path, proj_name: str) -> None:
    """Auto-discover and run mod unit tests (Meson on Linux, test executables on Windows/macOS)."""
    plat = context.host.sys_platform
    btype = context.options.build_type
    if plat in ("linux", "steamrt"):
        bdir = meson_build_dir(proj_dir, btype, getattr(context.options, "sanitize", None))
        intro_tests = bdir / "meson-info" / "intro-tests.json"
        if intro_tests.is_file():
            try:
                tests = json.loads(intro_tests.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                tests = []
            if tests:
                run_cmd(proj_dir, ["meson", "test", "-C", str(bdir), "--print-errorlogs"])
        return

    out_dir = build_output_dir(context, proj_dir)
    if not out_dir.is_dir():
        return
    test_bins = sorted(
        p for p in out_dir.iterdir()
        if p.is_file()
        and (plat == "win32" and p.suffix.lower() == ".exe" or plat != "win32" and os.access(p, os.X_OK))
        and (p.stem.startswith("test_") or p.stem.endswith(("_test", "_tests")))
    )
    for tbin in test_bins:
        logger.info(f"[{proj_name}] Running unit test: {tbin.name}")
        run_cmd(proj_dir, [str(tbin)])


def verify_mod_package(
    context: AppContext,
    proj_dir: Path,
    proj_name: str,
    mod_id: str | None = None,
    *,
    built_lib: Path | None = None,
) -> None:
    """Verify built mod binary, JSON manifest, required exported symbols, and run any unit tests."""
    mid = mod_id or default_mod_id(proj_name)
    mod_lib = built_lib or find_built_artifact(context, proj_dir, mid, kind="shared_lib")
    if not mod_lib.is_file() or mod_lib.stat().st_size == 0:
        raise FileNotFoundError(f"[{proj_name}] Built mod library missing or empty: {mod_lib}")

    manifest = find_mod_manifest(proj_dir, mid)
    if not manifest:
        raise FileNotFoundError(f"[{proj_name}] Missing mod manifest: {proj_dir / 'meta' / (mid + '.json')}")
    with open(manifest, encoding="utf-8") as f:
        data = json.load(f)
    if not data.get("name"):
        raise ValueError(f"[{proj_name}] Invalid mod manifest (missing 'name'): {manifest}")

    if context.host.sys_platform in ("linux", "steamrt") and shutil.which("nm"):
        out = subprocess.check_output(["nm", "-D", str(mod_lib)], text=True)
        for sym in ("ass_mod_init", "ass_mod_shutdown", "ass_mod_get_version", "ass_mod_get_abi_version"):
            if sym not in out:
                raise RuntimeError(f"[{proj_name}] Missing required mod symbol '{sym}' in {mod_lib}")

    run_mod_unit_tests(context, proj_dir, proj_name)
    logger.info(f"[{proj_name}] Mod artifact, manifest, and unit tests verified: {mod_lib.name}")


def stage_mod_package(
    context: AppContext,
    src_root: Path,
    dst_dir: Path,
    mod_id: str,
    *,
    built_lib: Path,
    compile_shaders: bool = False,
    shaders_inc: Path | None = None,
    built_shaders_dir: Path | None = None,
) -> None:
    """Stage a mod's shared library, manifest JSON, and shaders (internal or external) into dst_dir."""
    if built_lib.is_file():
        copy_file_to(built_lib, dst_dir)

    manifest = find_mod_manifest(src_root, mod_id)
    if manifest:
        copy_file_to(manifest, dst_dir)

    shaders_src = src_root / "shaders"
    if not shaders_src.is_dir():
        return

    if shaders_inc is not None:
        # In-tree desktop mod: copy sources and compile or reuse built shaders
        shutil.copytree(shaders_src, dst_dir / "shaders", dirs_exist_ok=True)
        if compile_shaders:
            compile_shader_tree(shaders_src, dst_dir / "shaders", shaders_inc, context.host.sys_platform, context.paths.workspace_dir)
        elif built_shaders_dir and built_shaders_dir.is_dir():
            shutil.copytree(built_shaders_dir, dst_dir / "shaders", dirs_exist_ok=True)
    else:
        # External mod: reuse staged shaders from build output or stage on demand
        if built_shaders_dir and built_shaders_dir.is_dir():
            shutil.copytree(built_shaders_dir, dst_dir / "shaders", dirs_exist_ok=True)
        else:
            stage_mod_shaders(context, src_root, dst_dir, compile_now=False)


def _copy_if_changed(src: Path, dst: Path) -> None:
    dst.parent.mkdir(parents=True, exist_ok=True)
    if src.is_symlink():
        target = os.readlink(src)
        if dst.is_symlink() and os.readlink(dst) == target:
            return
        if dst.exists() or dst.is_symlink():
            dst.unlink()
        os.symlink(target, dst)
        return
    if dst.is_file() and not dst.is_symlink():
        st_s, st_d = src.stat(), dst.stat()
        if st_s.st_size == st_d.st_size and st_s.st_mtime_ns == st_d.st_mtime_ns:
            return
    shutil.copy2(src, dst)


def sync_mod_to_desktop_install(context: AppContext, mod_install_dir: Path, mod_id: str) -> None:
    """Incrementally sync staged mod into install/ass-desktop and active desktop build dir for live dev reload."""
    if not mod_install_dir.is_dir():
        return
    desktop_dir = context.paths.workspace_dir / "ass-desktop"
    targets = [
        context.paths.installs_dir / "ass-desktop",
        build_output_dir(context, desktop_dir),
    ]
    legacy_dirname = f"ass-{mod_id.replace('_', '-')}"
    for desktop_root in targets:
        desktop_mods = desktop_root / "data" / "mods"
        if not desktop_mods.is_dir():
            continue
        legacy_dir = desktop_mods / legacy_dirname
        if legacy_dir != (desktop_mods / mod_id) and legacy_dir.exists():
            shutil.rmtree(legacy_dir)
        dst_root = desktop_mods / mod_id
        for src in mod_install_dir.rglob("*"):
            if src.is_dir() and not src.is_symlink():
                continue
            rel = src.relative_to(mod_install_dir)
            _copy_if_changed(src, dst_root / rel)
        trusted_manifest = desktop_root / "data" / "init" / "trusted_mods.json"
        if trusted_manifest.parent.is_dir():
            generate_trusted_mods_manifest(desktop_mods, trusted_manifest)
        logger.info(f"[{mod_id}] Synced live dev mod -> {dst_root}")
