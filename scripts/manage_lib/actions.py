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

import importlib.util
import logging
import shutil
import sys
from pathlib import Path
from typing import Callable, Optional

from .model import AppContext, ProjectConfig
from .tree import list_like_find
from .utils import (
    create_zip_archive,
    copy_dirs_with_excludes,
    format_ball_filename,
    format_ball_url,
    get_project_dirname,
    git_check_rev_mismatch,
    git_clone,
    git_safe_checkout_and_pull,
    try_download_and_extract_zip,
)

logger = logging.getLogger(__name__)


def _load_project_hook(project_dir: Path, project_name: str, action_name: str) -> Optional[Callable]:
    func_name = f"do_{action_name}"
    hook_file = project_dir / "scripts" / "manage_hooks.py"
    if hook_file.is_file():
        module_name = f"ass_hook_{project_name.replace('-', '_')}"
        spec = importlib.util.spec_from_file_location(module_name, hook_file)
        if spec and spec.loader:
            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)
            return getattr(module, func_name, None)
    return None


def _should_use_prebuilt(context: AppContext, proj: ProjectConfig) -> bool:
    """
    Decide whether a missing dependency should be fetched as a prebuilt archive
    instead of cloned from git.
    """
    if context.options.from_source:
        return False
    if context.options.profile in ("core-dev", "distro"):
        return False
    # Never use a prebuilt for the target project itself (unless target is "all")
    if context.options.project == proj.name:
        return False
    return True


def _dispatch_to_projects(
    context: AppContext,
    action_name: str,
    *,
    build_only: bool = True,
    allow_missing_dirs: bool = False,
) -> bool:
    """
    Run do_<action> on dependency-ordered projects.
    Returns True if at least one project hook was executed.
    """
    target = context.options.project
    ordered_projects = context.manifest.resolve_order(target, build_only=build_only)
    ran_any = False

    for proj in ordered_projects:
        dirname = get_project_dirname(proj.name)
        proj_dir = context.workspace_dir / dirname
        prebuilt_proj_dir = context.prebuilt_dir / dirname

        if not proj_dir.is_dir():
            if prebuilt_proj_dir.is_dir():
                logger.info(f"[{proj.name}] Using prebuilt at {prebuilt_proj_dir}, skipping {action_name}.")
                continue
            if allow_missing_dirs:
                logger.info(f"[{proj.name}] Not found on disk ({proj_dir}), skipping {action_name}.")
                continue
            raise FileNotFoundError(
                f"[{proj.name}] Not found at {proj_dir} (and no prebuilt at {prebuilt_proj_dir}). "
                f"Did you run 'manage.py setup {target} --profile={context.options.profile}' first?"
            )

        hook_fn = _load_project_hook(proj_dir, proj.name, action_name)
        if hook_fn is None:
            logger.info(f"[{proj.name}] No do_{action_name} hook in {proj_dir}/scripts/manage_hooks.py (no-op).")
            continue

        logger.info(f"[{proj.name}] Running do_{action_name}...")
        hook_fn(context, proj, proj_dir)
        ran_any = True

    return ran_any


# =====================================================================
# Partially centralized actions
# =====================================================================

def do_doctor(context: AppContext) -> None:
    logger.info(
        f"[ass] Checking host prerequisites ({context.host.sys_platform}/{context.host.pretty})..."
    )

    reqlist = ["python3", "git"]
    if not context.options.skip_build_checks:
        if context.host.sys_platform == "win32":
            reqlist += ["dxc", "msbuild", "robocopy"]
        elif context.host.sys_platform in ("linux", "steamrt"):
            reqlist += ["meson", "gcc", "g++"]
        elif context.host.sys_platform == "darwin":
            reqlist += ["xcodebuild"]

    missing = 0
    for req in reqlist:
        reqpath = shutil.which(req)
        if reqpath:
            logger.info(f"[ass] {req} found: {reqpath}")
        else:
            missing += 1
            logger.error(f"[ass] {req} not found in PATH")

    if missing > 0:
        logger.error(f"[ass] {missing} missing prerequisite(s).")
        sys.exit(2)

    _dispatch_to_projects(context, "doctor", build_only=False, allow_missing_dirs=True)


def do_setup(context: AppContext) -> None:
    target = context.options.project
    profile = context.options.profile
    build_type = context.options.build_type
    ordered_projects = context.manifest.resolve_order(target, build_only=False)

    logger.info(f"[ass] Workspace setup (project={target}, profile={profile}, build_type={build_type})")

    for proj in ordered_projects:
        dirname = get_project_dirname(proj.name)
        proj_dir = context.workspace_dir / dirname
        prebuilt_proj_dir = context.prebuilt_dir / dirname

        # Case 1: Project is already present on disk (local clone or CI actions/checkout).
        # Never touch git unless --sync is explicitly requested.
        if proj_dir.is_dir():
            if context.options.sync:
                logger.info(f"[{proj.name}] --sync requested: updating {proj_dir} to {proj.rev}")
                git_safe_checkout_and_pull(proj_dir, proj.rev)
            else:
                git_check_rev_mismatch(proj_dir, proj.rev)
            continue

        # Case 2: Project is absent on disk.
        if _should_use_prebuilt(context, proj):
            if prebuilt_proj_dir.is_dir():
                logger.info(f"[{proj.name}] Prebuilt already cached at {prebuilt_proj_dir}")
                continue

            ball_url = format_ball_url(proj, context.host.pretty, build_type, "portable")
            if try_download_and_extract_zip(ball_url, prebuilt_proj_dir):
                continue

            # Chicken-and-egg fallback: prebuilt not available yet -> clone from source
            logger.warning(
                f"[{proj.name}] Prebuilt unavailable; falling back to git clone from {proj.repo_base}"
            )

        logger.info(f"[{proj.name}] Cloning into {proj_dir} (rev={proj.rev})")
        git_clone(context.workspace_dir, proj.repo_base, proj.name, proj.rev)

    _dispatch_to_projects(context, "setup", build_only=False, allow_missing_dirs=True)


def do_tree(context: AppContext) -> None:
    list_like_find(context.workspace_dir / "ass")
    target = context.options.project
    ordered_projects = context.manifest.resolve_order(target, build_only=False)
    for proj in ordered_projects:
        dirname = get_project_dirname(proj.name)
        proj_dir = context.workspace_dir / dirname
        prebuilt_proj_dir = context.prebuilt_dir / dirname
        if proj_dir.is_dir():
            list_like_find(proj_dir)
        elif prebuilt_proj_dir.is_dir():
            list_like_find(prebuilt_proj_dir)

def do_bundle(context: AppContext) -> None:
    target = context.options.project
    build_type = context.options.build_type

    if context.options.source_only_bundle:
        ordered_projects = context.manifest.resolve_order(target, build_only=False)
        src_dirs = [context.workspace_dir / "ass"]
        for proj in ordered_projects:
            pdir = context.workspace_dir / get_project_dirname(proj.name)
            if pdir.is_dir():
                src_dirs.append(pdir)
        ref_proj = (
            context.manifest.projects[target]
            if target in context.manifest.projects
            else next(iter(context.manifest.projects.values()))
        )
        artifact_name = format_ball_filename(ref_proj, "any", "any", "sources")
        if target == "all":
            artifact_name = artifact_name.replace(f"ass-{ref_proj.name}-", "ass-all-")
        out_dir = context.artifacts_dir / artifact_name
        out_dir.mkdir(parents=True, exist_ok=True)
        excludes = { ".git", "__pycache__" }
        copy_dirs_with_excludes(src_dirs, excludes, out_dir)

        if context.options.no_zip:
            print(f"ARTIFACT={artifact_name}")
        else:
            artifact_name_zip = artifact_name + ".zip"
            create_zip_archive(out_dir, context.artifacts_dir / artifact_name_zip)
            print(f"ARTIFACT={artifact_name_zip}")
        return

    ran_hook = _dispatch_to_projects(context, "bundle", build_only=True)
    if not ran_hook:
        # Hello-world fallback artifact so CI pipelines can be wired end-to-end
        src_dirs = [context.workspace_dir / "ass"]
        ref_proj = (
            context.manifest.projects[target]
            if target in context.manifest.projects
            else next(iter(context.manifest.projects.values()))
        )
        # FIXME should be the install dir
        pdir = context.workspace_dir / get_project_dirname(ref_proj.name)
        if pdir.is_dir():
            src_dirs.append(pdir)

        artifact_name = format_ball_filename(ref_proj, context.host.pretty, build_type, "portable")
        if target == "all":
            raise RuntimeError("Unsupported 'all' for bundle without --source-only-bundle")

        out_dir = context.artifacts_dir / artifact_name
        out_dir.mkdir(parents=True, exist_ok=True)
        excludes = { ".git", "__pycache__" }
        copy_dirs_with_excludes(src_dirs, excludes, out_dir)

        if context.options.no_zip:
            print(f"ARTIFACT={artifact_name}")
        else:
            artifact_name_zip = artifact_name + ".zip"
            create_zip_archive(out_dir, context.artifacts_dir / artifact_name_zip)
            print(f"ARTIFACT={artifact_name_zip}")
        return


# =====================================================================
# Mostly decentralized actions
# =====================================================================

def do_configure(context: AppContext) -> None:
    _dispatch_to_projects(context, "configure", build_only=True)


def do_make(context: AppContext) -> None:
    _dispatch_to_projects(context, "make", build_only=True)


def do_test(context: AppContext) -> None:
    _dispatch_to_projects(context, "test", build_only=True)


def do_codesign(context: AppContext) -> None:
    _dispatch_to_projects(context, "codesign", build_only=True)


def do_install(context: AppContext) -> None:
    _dispatch_to_projects(context, "install", build_only=True)
