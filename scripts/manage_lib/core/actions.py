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


from ..builders.build_helpers import get_project_install_dir
from ..core.dispatch import dispatch_build_to_projects, dispatch_to_projects, should_use_prebuilt
from ..ass.externals import setup_externals
from ..core.model import AppContext, ProjectConfig
from ..ass.third_party import setup_third_party
from ..core.tree import list_like_find
from ..core.utils import (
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
from ..core.versioning import generate_project_version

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


def do_docs(context: AppContext) -> None:
    """Generate Doxygen API documentation and MkDocs Material static site (delegates to manage_lib.ass.docs)."""
    from ..ass.docs import run_docs

    run_docs(context)


def do_package(context: AppContext) -> None:
    """Build native distro packages (e.g. .deb) into artifacts/<distro>[-<version>]/."""
    from ..packaging.linux import run_package

    run_package(context)


def do_profile(context: AppContext) -> None:
    """Capture CPU profile with perf or Tracy."""
    from ..quality.profiler import run_profile

    run_profile(context)


def do_debug(context: AppContext) -> None:
    """Launch target under a native debugger (gdb/lldb) or RenderDoc/Metal GPU capture."""
    from ..quality.debugger import run_debug

    run_debug(context)


def do_qa(context: AppContext) -> None:
    """Run quality assurance checks (SBOM, SPDX, SLOC count)."""
    opts = context.options
    run_all = not any((getattr(opts, "sbom", False), getattr(opts, "spdx", None), getattr(opts, "sloccount", False)))

    if run_all or getattr(opts, "sbom", False) or getattr(opts, "spdx", None):
        from ..quality.sbom import collect_sbom, print_sbom_summary, write_spdx

        sbom = collect_sbom(context)
        if run_all or getattr(opts, "sbom", False):
            print_sbom_summary(sbom)
        spdx_arg = getattr(opts, "spdx", None)
        if spdx_arg:
            spdx_path = Path(spdx_arg)
            if not spdx_path.is_absolute():
                spdx_path = context.paths.workspace_dir / spdx_path
            write_spdx(sbom, spdx_path)
            print(f"[ass] SPDX 3.0.1 SBOM written: {spdx_path}")

    if run_all or getattr(opts, "sloccount", False):
        from ..quality.sloccount import run_sloccount

        rc = run_sloccount(context)
        if rc != 0:
            sys.exit(rc)


def do_specs(context: AppContext) -> None:
    """Validate ass/specs requirements, print matrix, or analyze git diff impact."""
    from ..quality.specs import run_specs

    rc = run_specs(context)
    if rc != 0:
        sys.exit(rc)


def do_lint(context: AppContext) -> None:
    """Run workspace linters, ABI inventory, and pre-commit hook setup (delegates to manage_lib.ass.lint)."""
    from ..ass.lint import run_lint

    run_lint(context)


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

    if getattr(context.options, "dev", False):
        if context.host.sys_platform != "linux":
            logger.warning("[ass] --dev checks are currently only targeted at Linux.")
        else:
            for dev_tool in ("doxygen", "dot", "mkdocs", "clang-tidy", "clang-format", "cppcheck", "shellcheck", "ruff"):
                tpath = shutil.which(dev_tool)
                if tpath:
                    logger.info(f"[ass] [dev] {dev_tool} found: {tpath}")
                else:
                    missing += 1
                    hint = " (graphviz)" if dev_tool == "dot" else ""
                    logger.error(f"[ass] [dev] {dev_tool}{hint} not found in PATH")
            import importlib.util

            if importlib.util.find_spec("material") is not None:
                logger.info("[ass] [dev] mkdocs-material (python module 'material') found")
            else:
                missing += 1
                logger.error("[ass] [dev] mkdocs-material (python module 'material') not found")

    if missing > 0:
        logger.error(f"[ass] {missing} missing prerequisite(s).")
        sys.exit(2)

    dispatch_to_projects(context, "doctor", build_only=False, allow_missing_dirs=True)


def _ball_os_candidates(context: AppContext, proj: ProjectConfig) -> list[str]:
    """Return ordered prebuilt os_pretty candidates (first entry is the bundle target)."""
    if proj.type == "assets":
        return ["any"]
    if context.host.sys_platform == "darwin":
        return ["macos-universal", context.host.pretty]
    return [context.host.pretty]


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
        prebuilt_proj_dir = context.paths.prebuilt_dir / dirname

        # Case 1: Project is already present on disk (local clone or CI actions/checkout).
        # Treat an empty leftover directory (e.g. after cleaning build-*) as absent.
        # Never touch git unless --sync is explicitly requested.
        if proj_dir.is_dir() and any(proj_dir.iterdir()):
            if getattr(context.options, "sync", False):
                logger.info(f"[{proj.name}] --sync requested: updating {proj_dir} to {proj.rev}")
                git_safe_checkout_and_pull(proj_dir, proj.rev)
            else:
                git_check_rev_mismatch(proj_dir, proj.rev)
            continue
        else:
            logger.warning(f"[{proj.name}] is absent on disk (no {proj_dir})")

        # Case 2: Project is absent on disk.
        if should_use_prebuilt(context, proj):
            if prebuilt_proj_dir.is_dir() and any(p.is_file() for p in prebuilt_proj_dir.rglob("*")):
                logger.info(f"[{proj.name}] Prebuilt already cached at {prebuilt_proj_dir}")
                continue
            if prebuilt_proj_dir.is_dir():
                shutil.rmtree(prebuilt_proj_dir)

            is_noarch = proj.type == "assets"
            os_candidates = _ball_os_candidates(context, proj)
            ext = ".zip" if (is_noarch or context.host.sys_platform == "win32") else ".tar.xz"
            bt_candidates = ["any"] if is_noarch else (
                [build_type, "RelWithDebInfo"] if build_type != "RelWithDebInfo" else [build_type]
            )
            fetched = False
            for cand_os in os_candidates:
                for cand_bt in bt_candidates:
                    ball_rel = proj.ball_pattern.format(
                        rev=proj.rev,
                        project=proj.name,
                        pkg_rev=proj.pkg_rev,
                        os_pretty=cand_os,
                        build_type=cand_bt,
                        kind="portable",
                    )
                    ball_url = f"{proj.ball_base}{ball_rel}{ext}"
                    archive_path = (
                        context.paths.workspace_dir / "download" / ball_url.rsplit("/", 1)[-1]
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
        prebuilt_proj_dir = context.paths.prebuilt_dir / dirname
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

    if getattr(context.options, "source_only_bundle", False):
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
        from manage_lib.quality.sbom import collect_sbom, write_spdx
        sbom = collect_sbom(context)
        if fmt == "dir":
            ensure_artifact_destination(out_dir, overwrite=overwrite)
            out_dir.mkdir(parents=True, exist_ok=True)
            copy_dirs_with_excludes(src_dirs, ignore_dirs, out_dir)
            write_spdx(sbom, out_dir / "SBOM.spdx.json", doc_name=artifact_name)
            print(f"ARTIFACT={artifact_name}")
        else:
            ext = ".tar.xz" if fmt == "tar.xz" else ".zip"
            artifact_archive = artifact_name + ext
            out_archive = context.paths.artifacts_dir / artifact_archive
            ensure_artifact_destination(out_archive, overwrite=overwrite)
            ensure_artifact_destination(out_dir, overwrite=overwrite)
            out_dir.mkdir(parents=True, exist_ok=True)
            copy_dirs_with_excludes(src_dirs, ignore_dirs, out_dir)
            write_spdx(sbom, out_dir / "SBOM.spdx.json", doc_name=artifact_name)
            if fmt == "tar.xz":
                create_tar_xz_archive(out_dir, out_archive, ignore_dirs=ignore_dirs)
            else:
                create_zip_archive(out_dir, out_archive, ignore_dirs=ignore_dirs)
            shutil.rmtree(out_dir)
            print(f"ARTIFACT={artifact_archive}")
        return

    if target == "all":
        ordered = context.manifest.resolve_order("all", build_only=True)
        for proj in ordered:
            if not proj.distributable:
                continue
            saved_proj = context.options.project
            context.options.project = proj.name
            try:
                do_bundle(context)
            finally:
                context.options.project = saved_proj
        return

    ref_proj = context.manifest.projects[target]
    if not ref_proj.distributable:
        logger.warning(f"[{ref_proj.name}] Project is marked distributable=false in manifest; skipping bundle.")
        return

    from manage_lib.quality.sbom import collect_sbom, write_spdx
    sbom = collect_sbom(context)
    ran_hook = dispatch_to_projects(context, "bundle", build_only=True)
    if ran_hook:
        write_spdx(sbom, context.paths.artifacts_dir / f"{ref_proj.name}.spdx.json", doc_name=ref_proj.name)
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
        ball_os = _ball_os_candidates(context, ref_proj)[0]
        ball_bt = "any" if is_noarch else build_type
        artifact_name = format_ball_filename(ref_proj, ball_os, ball_bt, dist, rev_override=effective_rev)
        out_dir = context.paths.artifacts_dir / artifact_name
        default_fmt = "zip" if (is_noarch or context.host.sys_platform == "win32") else "tar.xz"
        fmt = getattr(context.options, "format", None) or default_fmt
        if fmt == "dir":
            ensure_artifact_destination(out_dir, overwrite=overwrite)
            shutil.copytree(install_src, out_dir, symlinks=True)
            write_spdx(sbom, out_dir / "SBOM.spdx.json", doc_name=artifact_name)
            print(f"ARTIFACT={artifact_name}")
        else:
            ext = ".tar.xz" if fmt == "tar.xz" else ".zip"
            artifact_archive = artifact_name + ext
            out_archive = context.paths.artifacts_dir / artifact_archive
            ensure_artifact_destination(out_archive, overwrite=overwrite)
            ensure_artifact_destination(out_dir, overwrite=overwrite)
            shutil.copytree(install_src, out_dir, symlinks=True)
            write_spdx(sbom, out_dir / "SBOM.spdx.json", doc_name=artifact_name)
            if fmt == "tar.xz":
                create_tar_xz_archive(out_dir, out_archive, ignore_dirs=ignore_dirs)
            else:
                create_zip_archive(out_dir, out_archive, ignore_dirs=ignore_dirs)
            shutil.rmtree(out_dir)
            print(f"ARTIFACT={artifact_archive}")
        return
