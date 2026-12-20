# ASS (Advanced Streaming Software) - hook loading & project dispatch helpers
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
import importlib.util
import logging
import re
from pathlib import Path
from typing import Callable

from ..core.model import AppContext, ProjectConfig
from ..core.utils import get_project_dirname

logger = logging.getLogger(__name__)


def load_project_hook(project_dir: Path, project_name: str, action_name: str) -> Callable | None:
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


def should_use_prebuilt(context: AppContext, proj: ProjectConfig) -> bool:
    """
    Decide whether a missing dependency should be fetched as a prebuilt archive
    instead of cloned from git.
    """
    # Never use a prebuilt for the target project itself (unless target is "all")
    if context.options.project == proj.name:
        logger.warning(f"for {proj.name}? No because we are on the target project itself")
        return False
    if proj.type == "sdk":
        logger.warning(f"for {proj.name}? No because sdk is always built from source")
        return False
    if context.options.from_source:
        logger.warning(f"for {proj.name}? No because --from-source flag")
        return False
    if context.options.dist == "distro":
        logger.warning(f"for {proj.name}? No because --dist=distro")
        return False
    if not re.match(r"^v\d+\.\d+\.\d+(?:[.-].+)?$", proj.rev):
        logger.warning(f"for {proj.name}? No because rev '{proj.rev}' is not a release tag")
        return False
    logger.warning(f"for {proj.name}? Yes")
    return True


def dispatch_to_projects(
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

    build_names = {p.name for p in ordered_projects}
    for proj in context.manifest.resolve_order(target, build_only=False):
        if proj.name not in build_names:
            dirname = get_project_dirname(proj.name)
            proj_dir = context.paths.workspace_dir / dirname
            prebuilt_proj_dir = context.paths.prebuilt_dir / dirname
            if not proj_dir.is_dir() and prebuilt_proj_dir.is_dir():
                logger.info(f"[{proj.name}] Using prebuilt at {prebuilt_proj_dir} (headers/runtime).")

    for proj in ordered_projects:
        dirname = get_project_dirname(proj.name)
        proj_dir = context.paths.workspace_dir / dirname
        prebuilt_proj_dir = context.paths.prebuilt_dir / dirname

        if not (proj_dir.is_dir() and any(proj_dir.iterdir())):
            if prebuilt_proj_dir.is_dir():
                logger.info(f"[{proj.name}] Using prebuilt at {prebuilt_proj_dir}, skipping {action_name}.")
                continue
            if allow_missing_dirs:
                logger.info(f"[{proj.name}] Not found on disk ({proj_dir}), skipping {action_name}.")
                continue
            raise FileNotFoundError(
                f"[{proj.name}] Not found at {proj_dir} (and no prebuilt at {prebuilt_proj_dir}). "
                f"Did you run 'manage.py setup {target} --dist={context.options.dist}' first?"
            )

        hook_fn = load_project_hook(proj_dir, proj.name, action_name)
        if hook_fn is None:
            if action_name == "test" and proj.type == "mod":
                from ..ass.mods import verify_mod_package

                logger.info(f"[{proj.name}] Running default mod verification & unit tests...")
                verify_mod_package(context, proj_dir, proj.name)
                ran_any = True
                continue
            logger.info(f"[{proj.name}] No do_{action_name} hook in {proj_dir}/scripts/manage_hooks.py (no-op).")
            continue

        logger.info(f"[{proj.name}] Running do_{action_name}...")
        hook_fn(context, proj, proj_dir)
        if action_name == "install" and proj.type == "mod":
            from ..ass.mods import default_mod_id, sync_mod_to_desktop_install
            from ..builders.build_helpers import get_project_install_dir

            sync_mod_to_desktop_install(context, get_project_install_dir(context, proj.name), default_mod_id(proj.name))
        ran_any = True

    return ran_any


def dispatch_build_to_projects(context: AppContext) -> bool:
    """For each project in dependency order, run configure then make (or do_build) before moving on."""
    target = context.options.project
    ordered_projects = context.manifest.resolve_order(target, build_only=True)
    configure_only_flag = bool(getattr(context.options, "configure_only", False))
    ran_any = False

    build_names = {p.name for p in ordered_projects}
    for proj in context.manifest.resolve_order(target, build_only=False):
        if proj.name not in build_names:
            dirname = get_project_dirname(proj.name)
            proj_dir = context.paths.workspace_dir / dirname
            prebuilt_proj_dir = context.paths.prebuilt_dir / dirname
            if not proj_dir.is_dir() and prebuilt_proj_dir.is_dir():
                logger.info(f"[{proj.name}] Using prebuilt at {prebuilt_proj_dir} (headers/runtime).")

    for proj in ordered_projects:
        dirname = get_project_dirname(proj.name)
        proj_dir = context.paths.workspace_dir / dirname
        prebuilt_proj_dir = context.paths.prebuilt_dir / dirname

        if not (proj_dir.is_dir() and any(proj_dir.iterdir())):
            if prebuilt_proj_dir.is_dir():
                logger.info(f"[{proj.name}] Using prebuilt at {prebuilt_proj_dir}, skipping build.")
                continue
            raise FileNotFoundError(
                f"[{proj.name}] Not found at {proj_dir} (and no prebuilt at {prebuilt_proj_dir}). "
                f"Did you run 'manage.py setup {target} --dist={context.options.dist}' first?"
            )

        skip_compile = configure_only_flag and (target == "all" or proj.name == target)
        build_fn = load_project_hook(proj_dir, proj.name, "build")
        if build_fn is not None:
            if skip_compile:
                logger.info(f"[{proj.name}] --configure-only active; skipping do_build.")
                continue
            logger.info(f"[{proj.name}] Running do_build...")
            build_fn(context, proj, proj_dir)
            ran_any = True
            continue

        cfg_fn = load_project_hook(proj_dir, proj.name, "configure")
        make_fn = load_project_hook(proj_dir, proj.name, "make")
        if cfg_fn is None and make_fn is None:
            logger.info(f"[{proj.name}] No do_build/do_configure/do_make hook in {proj_dir}/scripts/manage_hooks.py (no-op).")
            continue
        if cfg_fn is not None:
            logger.info(f"[{proj.name}] Running do_configure...")
            cfg_fn(context, proj, proj_dir)
            ran_any = True
        if make_fn is not None and not skip_compile:
            import os

            logger.info(f"[{proj.name}] Running do_make...")
            prev_flag = os.environ.get("ASS_IN_MANAGE_BUILD")
            os.environ["ASS_IN_MANAGE_BUILD"] = "1"
            try:
                make_fn(context, proj, proj_dir)
            finally:
                if prev_flag is None:
                    os.environ.pop("ASS_IN_MANAGE_BUILD", None)
                else:
                    os.environ["ASS_IN_MANAGE_BUILD"] = prev_flag
            if proj.type == "mod" and (context.paths.installs_dir / "ass-desktop" / "data" / "mods").is_dir():
                inst_fn = load_project_hook(proj_dir, proj.name, "install")
                if inst_fn is not None:
                    from ..ass.mods import default_mod_id, sync_mod_to_desktop_install
                    from ..builders.build_helpers import get_project_install_dir

                    inst_fn(context, proj, proj_dir)
                    sync_mod_to_desktop_install(context, get_project_install_dir(context, proj.name), default_mod_id(proj.name))
            ran_any = True

    return ran_any
