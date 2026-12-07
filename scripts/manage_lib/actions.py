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

import logging
import shutil
import subprocess
import sys
import urllib.error
from pathlib import Path

from .build_helpers import get_project_install_dir
from .dispatch import dispatch_build_to_projects, dispatch_to_projects, should_use_prebuilt
from .externals import setup_externals
from .model import AppContext
from .third_party import setup_third_party
from .tree import list_like_find
from .utils import (
    copy_dirs_with_excludes,
    create_tar_xz_archive,
    create_zip_archive,
    download_file,
    ensure_artifact_destination,
    extract_archive,
    format_ball_filename,
    get_project_dirname,
    git_check_rev_mismatch,
    git_clone,
    git_exact_tag,
    git_safe_checkout_and_pull,
    run_cmd,
)
from .versioning import generate_project_version

logger = logging.getLogger(__name__)


# =====================================================================
# Pure dispatch actions
# =====================================================================

def do_build(context: AppContext) -> None:
    dispatch_build_to_projects(context)


def do_test(context: AppContext) -> None:
    if getattr(context.options, "valgrind", False):
        if context.host.sys_platform != "linux":
            raise RuntimeError(f"--valgrind is only supported on Linux (got {context.host.sys_platform})")
        target = context.options.project
        dirname = "ass" if target == "ass" else get_project_dirname(target)
        bdir = context.paths.workspace_dir / dirname / "build-lin" / context.options.build_type
        run_cmd(context.paths.workspace_dir / dirname, ["meson", "test", "-C", str(bdir), "--wrap=valgrind", "-v"])
        return
    if getattr(context.options, "functional", False):
        desktop_dir = context.paths.workspace_dir / "ass-desktop"
        out_dir = context.paths.artifacts_dir / "functional"
        out_dir.mkdir(parents=True, exist_ok=True)
        btype = context.options.build_type
        if context.host.sys_platform == "win32":
            ass_bin = desktop_dir / "build-win" / "out" / btype / "ass.exe"
        elif context.host.sys_platform == "darwin":
            ass_bin = desktop_dir / "build-mac" / btype / "ass"
        else:
            ass_bin = desktop_dir / "build-lin" / btype / "ass"
        run_cmd(
            desktop_dir,
            [sys.executable, "tests/functional/run_functional_tests.py", "--out-dir", str(out_dir), "--ass-bin", str(ass_bin)],
        )
        return
    dispatch_to_projects(context, "test", build_only=True)


def do_verify(context: AppContext) -> None:
    if getattr(context.options, "clean", False):
        do_clean(context)
        for d in (context.paths.installs_dir, context.paths.artifacts_dir):
            if d.exists():
                shutil.rmtree(d)
    do_setup(context)
    do_build(context)
    do_test(context)
    do_install(context)
    context.options.overwrite = True
    do_bundle(context)


def do_lint(context: AppContext) -> None:
    opts = context.options
    if getattr(opts, "install_hooks", False):
        ass_manage = context.paths.workspace_dir / "ass" / "manage.py"
        repos = [context.paths.workspace_dir / "ass"] + [
            context.paths.workspace_dir / get_project_dirname(p.name)
            for p in context.manifest.resolve_order("all", build_only=False)
        ]
        for repo in repos:
            hooks_dir = repo / ".git" / "hooks"
            if not hooks_dir.is_dir():
                continue
            proj_arg = "ass" if repo.name == "ass" else repo.name.removeprefix("ass-")
            hook_path = hooks_dir / "pre-commit"
            hook_path.write_text(
                f"#!/usr/bin/env bash\nset -euo pipefail\nexec python3 {ass_manage} lint {proj_arg} --licenses --vulture\n",
                encoding="utf-8",
            )
            hook_path.chmod(0o755)
            logger.info(f"[lint] Installed pre-commit hook -> {hook_path}")
        return

    run_all = not any((opts.cppcheck, opts.clang_tidy, opts.clang_format, opts.dead_code, opts.vulture, opts.licenses))
    target = opts.project
    ass_dir = context.paths.workspace_dir / "ass"
    target_dirs = (
        [context.paths.workspace_dir / "ass"]
        + [
            context.paths.workspace_dir / get_project_dirname(p.name)
            for p in context.manifest.resolve_order("all", build_only=False)
            if (context.paths.workspace_dir / get_project_dirname(p.name)).is_dir()
        ]
        if target == "all"
        else [context.paths.workspace_dir / ("ass" if target == "ass" else get_project_dirname(target))]
    )

    if run_all or opts.cppcheck:
        if shutil.which("cppcheck"):
            for d in target_dirs:
                src_subdirs = [str(d / sub) for sub in ("src", "include", "platform", "mods") if (d / sub).is_dir()]
                if src_subdirs:
                    run_cmd(d, ["cppcheck", "--enable=warning", "--suppress=normalCheckLevelMaxBranches", "--quiet", *src_subdirs])
        elif opts.cppcheck:
            raise FileNotFoundError("cppcheck not found in PATH")
        else:
            logger.warning("[lint] cppcheck not found; skipping.")

    if run_all or opts.clang_tidy:
        if shutil.which("clang-tidy"):
            for d in target_dirs:
                cc_json = d / "build-lin" / opts.build_type / "compile_commands.json"
                if cc_json.is_file():
                    c_files = [str(p) for p in (d / "src").rglob("*.c")] if (d / "src").is_dir() else []
                    if c_files:
                        run_cmd(d, ["clang-tidy", "-p", str(cc_json.parent), *c_files])
        elif opts.clang_tidy:
            raise FileNotFoundError("clang-tidy not found in PATH")
        else:
            logger.warning("[lint] clang-tidy not found; skipping.")

    if run_all or opts.clang_format:
        if shutil.which("clang-format"):
            for d in target_dirs:
                if not opts.clang_format and not (d / ".clang-format").is_file():
                    continue
                c_files = [
                    str(p)
                    for sub in ("src", "include", "platform", "mods")
                    if (d / sub).is_dir()
                    for p in (d / sub).rglob("*")
                    if p.suffix.lower() in (".c", ".h", ".cpp", ".hpp")
                ]
                if c_files:
                    run_cmd(d, ["clang-format", "--dry-run", "--Werror", *c_files])
        elif opts.clang_format:
            raise FileNotFoundError("clang-format not found in PATH")
        else:
            logger.warning("[lint] clang-format not found; skipping.")

    if run_all or opts.vulture:
        if shutil.which("vulture"):
            py_targets = [str(d / "scripts") for d in target_dirs if (d / "scripts").is_dir()]
            if (ass_dir / "manage.py").is_file() and (target == "all" or target == "ass"):
                py_targets += [str(ass_dir / "manage.py"), str(ass_dir / "remote.py")]
            if py_targets:
                run_cmd(ass_dir, ["vulture", *py_targets])
        elif opts.vulture:
            raise FileNotFoundError("vulture not found in PATH")
        else:
            logger.warning("[lint] vulture not found; skipping.")

    if getattr(opts, "dead_code", False):
        if context.host.sys_platform != "linux":
            raise RuntimeError("--dead-code is only supported on Linux")
        import os
        import tempfile
        from .build_helpers import resolve_dep_dir
        env = os.environ.copy()
        pc_paths: list[str] = []
        for dep in ("sdl", "sdk", "ffmpeg"):
            dep_dir = resolve_dep_dir(context, dep)
            if dep_dir:
                for sub in ("lib/pkgconfig", "lib64/pkgconfig"):
                    pc = dep_dir / sub
                    if pc.is_dir():
                        pc_paths.append(str(pc))
        if pc_paths:
            prev = env.get("PKG_CONFIG_PATH", "")
            env["PKG_CONFIG_PATH"] = os.pathsep.join([*pc_paths, *([prev] if prev else [])])
        for d in target_dirs:
            if not (d / "meson.build").is_file():
                continue
            with tempfile.TemporaryDirectory() as tmp_bld:
                run_cmd(d, [
                    "meson", "setup", tmp_bld,
                    "-Dc_args=-ffunction-sections -fdata-sections",
                    "-Dcpp_args=-ffunction-sections -fdata-sections",
                    "-Dc_link_args=-Wl,--gc-sections,--print-gc-sections",
                    "-Dcpp_link_args=-Wl,--gc-sections,--print-gc-sections",
                ], env=env)
                run_cmd(d, ["ninja", "-C", tmp_bld], env=env)

    if run_all or opts.licenses:
        run_cmd(ass_dir, [sys.executable, str(ass_dir / "scripts" / "add_license_header.py"), "--check-only", *(str(d) for d in target_dirs)])


def do_codesign(context: AppContext) -> None:
    dispatch_to_projects(context, "codesign", build_only=True)


def do_install(context: AppContext) -> None:
    dispatch_to_projects(context, "install", build_only=True)


# =====================================================================
# Centralized / partially centralized actions
# =====================================================================

def do_doctor(context: AppContext) -> None:
    logger.info(
        f"[ass] Checking host prerequisites ({context.host.sys_platform}/{context.host.pretty})..."
    )

    missing = 0
    for req in ("git",):
        reqpath = shutil.which(req)
        if reqpath:
            logger.info(f"[ass] {req} found: {reqpath}")
        else:
            missing += 1
            logger.error(f"[ass] {req} not found in PATH")

    if missing > 0:
        logger.error(f"[ass] {missing} missing prerequisite(s).")
        sys.exit(2)

    dispatch_to_projects(context, "doctor", build_only=False, allow_missing_dirs=True)


def do_setup(context: AppContext) -> None:
    target = context.options.project
    dist = context.options.dist
    build_type = context.options.build_type
    expand_rt = context.options.from_source or dist == "distro"
    ordered_projects = context.manifest.resolve_order(target, build_only=False, expand_runtime_deps=expand_rt)

    logger.info(f"[ass] Workspace setup (project={target}, dist={dist}, build_type={build_type})")

    for proj in ordered_projects:
        dirname = get_project_dirname(proj.name)
        proj_dir = context.paths.workspace_dir / dirname
        prebuilt_proj_dir = context.paths.prebuilts_dir / dirname

        # Case 1: Project is already present on disk (local clone or CI actions/checkout).
        # Never touch git unless --sync is explicitly requested.
        if proj_dir.is_dir():
            if context.options.sync:
                logger.info(f"[{proj.name}] --sync requested: updating {proj_dir} to {proj.rev}")
                git_safe_checkout_and_pull(proj_dir, proj.rev)
            else:
                git_check_rev_mismatch(proj_dir, proj.rev)
            continue
        else:
            logger.warning(f"[{proj.name}] is absent on disk (no {proj_dir})")

        # Case 2: Project is absent on disk.
        if should_use_prebuilt(context, proj):
            if prebuilt_proj_dir.is_dir():
                logger.info(f"[{proj.name}] Prebuilt already cached at {prebuilt_proj_dir}")
                continue

            is_noarch = proj.type == "assets"
            ball_os = "any" if is_noarch else context.host.pretty
            ext = ".zip" if (is_noarch or context.host.sys_platform == "win32") else ".tar.xz"
            bt_candidates = ["any"] if is_noarch else (
                [build_type, "RelWithDebInfo"] if build_type != "RelWithDebInfo" else [build_type]
            )
            fetched = False
            for cand_bt in bt_candidates:
                ball_rel = proj.ball_pattern.format(
                    rev=proj.rev,
                    project=proj.name,
                    pkg_rev=proj.pkg_rev,
                    os_pretty=ball_os,
                    build_type=cand_bt,
                    kind="portable",
                )
                ball_url = f"{proj.ball_base}{ball_rel}{ext}"
                archive_path = (
                    context.paths.workspace_dir / "ass" / "download" / ball_url.rsplit("/", 1)[-1]
                )
                try:
                    download_file(ball_url, archive_path)
                except (subprocess.CalledProcessError, urllib.error.URLError, OSError) as e:
                    logger.warning(f"[{proj.name}] Failed to download prebuilt archive {ball_url}: {e}")
                    continue

                extract_archive(archive_path, prebuilt_proj_dir, strip_root=True)
                logger.info(f"[{proj.name}] Extracted prebuilt archive into {prebuilt_proj_dir}")
                fetched = True
                break
            if fetched:
                continue

            # Chicken-and-egg fallback: prebuilt not available yet -> clone from source
            logger.warning(
                f"[{proj.name}] Prebuilt unavailable; falling back to git clone from {proj.repo_base}"
            )

        logger.info(f"[{proj.name}] Cloning into {proj_dir} (rev={proj.rev})")
        git_clone(context.paths.workspace_dir, proj.repo_base, proj.name, proj.rev)

    for proj in ordered_projects:
        proj_dir = context.paths.workspace_dir / get_project_dirname(proj.name)
        if proj_dir.is_dir():
            setup_third_party(context, proj_dir)

    if getattr(context.options, "repos_only", False):
        logger.info("[ass] --repos-only active: skipping external and per-project asset downloads.")
        return

    setup_externals(context)
    dispatch_to_projects(context, "setup", build_only=False, allow_missing_dirs=True)


def do_tree(context: AppContext) -> None:
    list_like_find(context.paths.workspace_dir / "ass")
    target = context.options.project
    ordered_projects = context.manifest.resolve_order(target, build_only=False)
    for proj in ordered_projects:
        dirname = get_project_dirname(proj.name)
        proj_dir = context.paths.workspace_dir / dirname
        prebuilt_proj_dir = context.paths.prebuilts_dir / dirname
        if proj_dir.is_dir():
            list_like_find(proj_dir)
        elif prebuilt_proj_dir.is_dir():
            list_like_find(prebuilt_proj_dir)


def do_version(context: AppContext) -> None:
    target = context.options.project
    ordered_projects = context.manifest.resolve_order(target, build_only=False)
    for proj in ordered_projects:
        proj_dir = context.paths.workspace_dir / get_project_dirname(proj.name)
        if proj_dir.is_dir():
            ver = generate_project_version(proj_dir, fallback_rev=proj.rev)
            print(f"{proj.name}={ver}")


def do_clean(context: AppContext) -> None:
    target = context.options.project
    ordered_projects = context.manifest.resolve_order(target, build_only=True)
    for proj in ordered_projects:
        proj_dir = context.paths.workspace_dir / get_project_dirname(proj.name)
        for bname in ("build-lin", "build-mac", "build-win"):
            bdir = proj_dir / bname
            if bdir.is_dir():
                shutil.rmtree(bdir)
                logger.info(f"[{proj.name}] Removed {bdir}")


def do_bundle(context: AppContext) -> None:
    target = context.options.project
    build_type = context.options.build_type
    dist = context.options.dist
    overwrite = bool(getattr(context.options, "overwrite", False))
    ignore_dirs = context.manifest.ignore_dirs

    if context.options.source_only_bundle:
        ordered_projects = context.manifest.resolve_order(target, build_only=False, expand_runtime_deps=True)
        src_dirs = [context.paths.workspace_dir / "ass"]
        for proj in ordered_projects:
            pdir = context.paths.workspace_dir / get_project_dirname(proj.name)
            if pdir.is_dir():
                src_dirs.append(pdir)
        ref_proj = (
            context.manifest.projects[target]
            if target in context.manifest.projects
            else next(iter(context.manifest.projects.values()))
        )
        ref_dir = context.paths.workspace_dir / ("ass" if target == "all" else get_project_dirname(ref_proj.name))
        effective_rev = git_exact_tag(ref_dir) or ref_proj.rev
        prefix = "ass" if target == "all" else get_project_dirname(ref_proj.name)
        artifact_name = f"{prefix}-{effective_rev}-sources"

        out_dir = context.paths.artifacts_dir / artifact_name
        fmt = getattr(context.options, "format", None) or "tar.xz"
        if fmt == "dir":
            ensure_artifact_destination(out_dir, overwrite=overwrite)
            out_dir.mkdir(parents=True, exist_ok=True)
            copy_dirs_with_excludes(src_dirs, ignore_dirs, out_dir)
            print(f"ARTIFACT={artifact_name}")
        else:
            ext = ".tar.xz" if fmt == "tar.xz" else ".zip"
            artifact_archive = artifact_name + ext
            out_archive = context.paths.artifacts_dir / artifact_archive
            ensure_artifact_destination(out_archive, overwrite=overwrite)
            ensure_artifact_destination(out_dir, overwrite=overwrite)
            out_dir.mkdir(parents=True, exist_ok=True)
            copy_dirs_with_excludes(src_dirs, ignore_dirs, out_dir)
            if fmt == "tar.xz":
                create_tar_xz_archive(out_dir, out_archive, ignore_dirs=ignore_dirs)
            else:
                create_zip_archive(out_dir, out_archive, ignore_dirs=ignore_dirs)
            shutil.rmtree(out_dir)
            print(f"ARTIFACT={artifact_archive}")
        return

    if target == "all":
        raise RuntimeError("Unsupported 'all' for bundle without --source-only-bundle")

    ref_proj = context.manifest.projects[target]
    if not ref_proj.distributable:
        logger.warning(f"[{ref_proj.name}] Project is marked distributable=false in manifest; skipping bundle.")
        return

    ran_hook = dispatch_to_projects(context, "bundle", build_only=True)
    if not ran_hook:
        install_src = get_project_install_dir(context, ref_proj.name)
        if not install_src.is_dir():
            raise FileNotFoundError(
                f"[{ref_proj.name}] Install directory not found: {install_src}. "
                f"Did you run 'manage.py install {target} --dist={dist}' first?"
            )

        ref_dir = context.paths.workspace_dir / get_project_dirname(ref_proj.name)
        effective_rev = git_exact_tag(ref_dir) or ref_proj.rev
        is_noarch = ref_proj.type == "assets"
        ball_os = "any" if is_noarch else context.host.pretty
        ball_bt = "any" if is_noarch else build_type
        artifact_name = format_ball_filename(ref_proj, ball_os, ball_bt, dist, rev_override=effective_rev)
        out_dir = context.paths.artifacts_dir / artifact_name
        default_fmt = "zip" if (is_noarch or context.host.sys_platform == "win32") else "tar.xz"
        fmt = getattr(context.options, "format", None) or default_fmt
        if fmt == "dir":
            ensure_artifact_destination(out_dir, overwrite=overwrite)
            shutil.copytree(install_src, out_dir, symlinks=True)
            print(f"ARTIFACT={artifact_name}")
        else:
            ext = ".tar.xz" if fmt == "tar.xz" else ".zip"
            artifact_archive = artifact_name + ext
            out_archive = context.paths.artifacts_dir / artifact_archive
            ensure_artifact_destination(out_archive, overwrite=overwrite)
            ensure_artifact_destination(out_dir, overwrite=overwrite)
            shutil.copytree(install_src, out_dir, symlinks=True)
            if fmt == "tar.xz":
                create_tar_xz_archive(out_dir, out_archive, ignore_dirs=ignore_dirs)
            else:
                create_zip_archive(out_dir, out_archive, ignore_dirs=ignore_dirs)
            shutil.rmtree(out_dir)
            print(f"ARTIFACT={artifact_archive}")
        return
