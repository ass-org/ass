#!/usr/bin/env python3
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

import argparse
import logging
import os
import subprocess
import sys
from pathlib import Path

logger = logging.getLogger(__name__)

ROOT_DIR = Path(__file__).resolve().parent

sys.path.insert(0, str(ROOT_DIR / "scripts"))

if sys.version_info < (3, 9):
    logger.error("Python 3.9+ is needed, sorry.")
    sys.exit(1)

from manage_lib.core.actions import (
    do_build,
    do_bundle,
    do_clean,
    do_codesign,
    do_debug,
    do_docs,
    do_doctor,
    do_install,
    do_lint,
    do_package,
    do_profile,
    do_qa,
    do_setup,
    do_specs,
    do_test,
    do_tree,
    do_verify,
    do_version,
)
from manage_lib.core.manifest import load_manifest
from manage_lib.core.model import AppContext, WorkspacePaths
from manage_lib.core.utils import detect_os

WORKSPACE_DIR = ROOT_DIR.parent
DISTS = ["portable", "installer", "distro"]
BUILD_TYPES = ["Debug", "RelWithDebInfo"]


def _add_common_action_args(
    subparser: argparse.ArgumentParser,
    default_project: str = "desktop",
    *,
    with_from_source: bool = False,
    with_build_type: bool = False,
) -> None:
    subparser.add_argument(
        "project",
        nargs="?",
        default=default_project,
        help=f"Target project name from manifest or 'all' (default: {default_project})",
    )
    subparser.add_argument(
        "--dist",
        choices=DISTS,
        default="portable",
        help="Distribution layout/packaging mode (default: %(default)s)",
    )
    if with_from_source:
        subparser.add_argument(
            "--from-source",
            action="store_true",
            default=False,
            help="Ignore prebuilt archives and build all dependencies from source",
        )
    if with_build_type:
        subparser.add_argument(
            "--build-type",
            choices=BUILD_TYPES,
            default=None,
            help="Build configuration (default: $BUILD_TYPE or Debug)",
        )
    subparser.add_argument(
        "-v",
        "--verbose",
        action="store_true",
        default=argparse.SUPPRESS,
        help="Enable verbose output",
    )


def _do_complete(context: AppContext) -> None:
    if context.options.topic == "projects":
        print("\n".join(context.manifest.projects))


def main() -> None:
    host=detect_os()
    prog="./manage.py"
    if host.sys_platform == "win32":
        prog="python manage.py"

    parser = argparse.ArgumentParser(
        prog=prog,
        formatter_class=argparse.RawDescriptionHelpFormatter,
        description="Orchestrates source-tree setup, native builds, tests, and bundling for ASS.",
        epilog=f"""
  Usage:
    {prog} <action> <project> [--dist=portable|installer|distro] [options]

  Examples:
    {prog} doctor
    {prog} setup desktop
    {prog} setup all --from-source
    {prog} build desktop --dist=distro
    {prog} bundle all --source-only-bundle

  Recognized environment variables:
    BUILD_TYPE=Debug (default) | RelWithDebInfo
    MANIFEST_DIR=./something    Read manifest files from this dir instead of ./meta
    VERBOSE=1                   Enable verbose mode (same as -v)
""",
    )
    parser.add_argument("-v", "--verbose", action="store_true", default=False, help="Enable verbose output")

    action_subparsers = parser.add_subparsers(
        dest="action",
        required=True,
        metavar="<action>",
        help=f"Run '{prog} <action> -h' for action-specific help",
    )

    p_doctor = action_subparsers.add_parser("doctor", help="Check host system prerequisites")
    _add_common_action_args(p_doctor, default_project="all")
    p_doctor.add_argument("--skip-build-checks", action="store_true", help="Skip checking build system tools in PATH (for non build contexts)")
    p_doctor.add_argument(
        "--dev",
        action="store_true",
        help="Check developer tools (doxygen, dot/graphviz, mkdocs, mkdocs-material, clang-tidy, clang-format, cppcheck, shellcheck, ruff)",
    )
    p_doctor.set_defaults(func=do_doctor)

    p_setup = action_subparsers.add_parser("setup", help="Prepare workspace (prebuilt / git clones)")
    _add_common_action_args(p_setup, default_project="desktop", with_from_source=True, with_build_type=True)
    p_setup.add_argument(
        "--sync",
        action="store_true",
        help="Explicitly checkout and fast-forward pull existing local git repos to manifest rev",
    )
    p_setup.add_argument(
        "--repos-only",
        action="store_true",
        help="Only clone/sync git repos; skip external and per-project asset downloads (e.g. for sourceballs)",
    )
    p_setup.set_defaults(func=do_setup)

    p_tree = action_subparsers.add_parser("tree", help="Show workspace file tree (useful in CI logs)")
    _add_common_action_args(p_tree, default_project="all")
    p_tree.set_defaults(func=do_tree)

    p_version = action_subparsers.add_parser("version", help="Generate VERSION and meta/version.h for target project(s)")
    _add_common_action_args(p_version, default_project="desktop")
    p_version.set_defaults(func=do_version)

    p_clean = action_subparsers.add_parser("clean", help="Remove build directories for target project(s)")
    _add_common_action_args(p_clean, default_project="desktop")
    p_clean.set_defaults(func=do_clean)

    p_build = action_subparsers.add_parser("build", help="Configure and compile targets in dependency order")
    _add_common_action_args(p_build, default_project="desktop", with_from_source=True, with_build_type=True)
    p_build.add_argument("-j", "--jobs", type=int, help="Number of parallel build jobs")
    p_build.add_argument(
        "--configure-only",
        action="store_true",
        default=False,
        help="Only run configure/IDE-generation on the target project (upstream deps are still built)",
    )
    p_build.add_argument("--sanitize", default=None, help="Enable Meson sanitizer (e.g. address,undefined or thread)")
    p_build.add_argument("--tracy", action="store_true", help="Enable opt-in Tracy profiler instrumentation (-DTRACY_ENABLE=1)")
    p_build.add_argument("--use-ide", action="store_true", help="Force building through native IDE toolchain (xcodebuild / MSBuild)")
    p_build.set_defaults(func=do_build)

    p_test = action_subparsers.add_parser("test", help="Run test suites")
    _add_common_action_args(p_test, default_project="desktop", with_build_type=True)
    p_test.add_argument("--valgrind", action="store_true", help="Run unit tests under Valgrind/Memcheck (Linux)")
    p_test.add_argument("--functional", action="store_true", help="Run real-GPU functional test suite")
    p_test.add_argument("--without-gpu", action="store_true", help="Only run tests that do not require a GPU")
    p_test.add_argument("--stress", action="store_true", help="Run stress/fuzz test suites")
    p_test.add_argument("--sanitize", default=None, help="Run tests from sanitized Meson build (e.g. address,undefined or thread)")
    p_test.add_argument("--coverage", action="store_true", help="Enable Meson code coverage (-Db_coverage=true)")
    p_test.set_defaults(func=do_test)

    p_codesign = action_subparsers.add_parser("codesign", help="Sign executables (not for mods)")
    _add_common_action_args(p_codesign, default_project="desktop", with_build_type=True)
    p_codesign.set_defaults(func=do_codesign)

    p_install = action_subparsers.add_parser("install", help="Install artifacts into --install-prefix")
    _add_common_action_args(p_install, default_project="desktop", with_build_type=True)
    p_install.add_argument("--install-prefix", help="Root directory to install into")
    p_install.set_defaults(func=do_install)

    p_bundle = action_subparsers.add_parser("bundle", help="Produce distributable archive or directory")
    _add_common_action_args(p_bundle, default_project="desktop", with_build_type=True)
    p_bundle.add_argument("--source-only-bundle", action="store_true", help="Produce a source-only archive")
    p_bundle.add_argument("--overwrite", action="store_true", default=False, help="Overwrite existing artifact without prompting")
    p_bundle.add_argument(
        "--format",
        choices=["zip", "tar.xz", "dir"],
        default=None,
        help="Output format: zip, tar.xz, or uncompressed dir (default: tar.xz for source-only, zip otherwise)",
    )
    p_bundle.set_defaults(func=do_bundle)

    p_verify = action_subparsers.add_parser("verify", help="Run setup -> build -> test -> install -> bundle")
    _add_common_action_args(p_verify, default_project="desktop", with_from_source=True, with_build_type=True)
    p_verify.add_argument("--clean", action="store_true", help="Wipe build/install/artifacts dirs before running")
    p_verify.set_defaults(func=do_verify)

    p_lint = action_subparsers.add_parser("lint", help="Run static analysis, dead-code, and license checks")
    _add_common_action_args(p_lint, default_project="desktop", with_build_type=True)
    p_lint.add_argument("--cppcheck", action="store_true", help="Run cppcheck (C/C++ static analysis & unused functions)")
    p_lint.add_argument("--clang-tidy", action="store_true", help="Run clang-tidy using Meson compile_commands.json")
    p_lint.add_argument("--clang-format", action="store_true", help="Run clang-format --dry-run --Werror")
    p_lint.add_argument("--staged", action="store_true", help="Limit --clang-format to git staged files")
    p_lint.add_argument("--vulture", action="store_true", help="Run vulture (Python dead-code detection)")
    p_lint.add_argument("--ruff", action="store_true", help="Run ruff linter on Python scripts")
    p_lint.add_argument("--licenses", action="store_true", help="Run add_license_header.py --check-only")
    p_lint.add_argument("--abi", action="store_true", help="Check ass-sdk public headers and .def symbol exports")
    p_lint.add_argument("--install-hooks", action="store_true", help="Install git pre-commit hooks across workspace repos")
    p_lint.set_defaults(func=do_lint)

    # Hidden helper for shell completion scripts (not listed in -h)
    p_complete = action_subparsers.add_parser("_complete")
    # argparse (<=3.13) lists add_parser(help=SUPPRESS) entries as '==SUPPRESS=='; drop the help entry instead
    action_subparsers._choices_actions = [a for a in action_subparsers._choices_actions if a.dest != "_complete"]
    p_complete.add_argument("topic", choices=["projects"])
    p_complete.set_defaults(func=_do_complete)

    p_docs = action_subparsers.add_parser("docs", help="Generate Doxygen API and MkDocs documentation (all, mkdocs, doxygen, sdk, desktop, tx)")
    p_docs.add_argument("project", nargs="?", default="all", help="Target: all (default), mkdocs, doxygen, sdk, desktop, or tx")
    p_docs.add_argument("--serve", action="store_true", help="Serve generated docs on http://local-hostname:8000 (/docs and /docs/api) in the foreground")
    p_docs.add_argument("-v", "--verbose", action="store_true", default=argparse.SUPPRESS, help="Enable verbose output")
    p_docs.set_defaults(func=do_docs)

    p_qa = action_subparsers.add_parser("qa", help="Run quality assurance checks (SBOM, SPDX, SLOC count)")
    _add_common_action_args(p_qa, default_project="all", with_build_type=True)
    p_qa.add_argument("--sbom", action="store_true", help="Inventory projects, third_party/, externals, direct_deps, and runtime loads")
    p_qa.add_argument("--spdx", nargs="?", const="artifacts/SBOM.spdx.json", default=None,
                      help="Write SPDX 3.0.1 JSON-LD SBOM to PATH (default: artifacts/SBOM.spdx.json)")
    p_qa.add_argument("--sloccount", action="store_true", help="Count source lines of code (excluding third_party and generated headers)")
    p_qa.add_argument("--wide", action="store_true", help="Display wide output format for --sloccount")
    p_qa.add_argument("--details", action="store_true", help="Display per-file SLOC details for --sloccount")
    p_qa.set_defaults(func=do_qa)

    p_specs = action_subparsers.add_parser(
        "specs",
        help="Validate ass/specs requirements, print traceability matrix, or analyze git diff impact",
    )
    _add_common_action_args(p_specs, default_project="all")
    p_specs.add_argument(
        "--check",
        action="store_true",
        help="Validate TOML schema, IDs, repo names, and dangling REQ-* references",
    )
    p_specs.add_argument(
        "--matrix",
        action="store_true",
        help="Print requirements traceability & verification coverage matrix",
    )
    p_specs.add_argument(
        "--impact",
        nargs="?",
        const="WORKTREE",
        default=None,
        metavar="BASE_REF",
        help="Analyze impacted REQ-* for working tree changes or git diff BASE_REF",
    )
    p_specs.add_argument(
        "--staged",
        action="store_true",
        help="With --impact, inspect only staged (--cached) changes",
    )
    p_specs.add_argument(
        "--ai-prompt",
        action="store_true",
        help="With --impact, emit a structured AI regression-review prompt",
    )
    p_specs.add_argument(
        "--out",
        default=None,
        metavar="PATH",
        help="Write --matrix (Markdown) or --impact output to a file",
    )
    p_specs.set_defaults(func=do_specs)

    p_package = action_subparsers.add_parser("package", help="Build native Linux distro packages into artifacts/<distro>[-<version>]/")
    _add_common_action_args(p_package, default_project="all")
    distro_group = p_package.add_mutually_exclusive_group(required=True)
    for _d in ("debian", "ubuntu", "fedora", "arch", "gentoo", "opensuse", "alpine"):
        distro_group.add_argument(f"--{_d}", action="store_true", help=f"Build packages for {_d}")
    p_package.add_argument("--distro-version", default=None, help="Target distro version/codename (e.g. bookworm, 12, 24.04)")
    p_package.add_argument("--pkg-version", default=None, help="Override package version (e.g. v0.5.3 or 3.0.0)")
    p_package.set_defaults(func=do_package)

    p_profile = action_subparsers.add_parser("profile", help="Capture CPU profile with perf or Tracy")
    _add_common_action_args(p_profile, default_project="desktop", with_build_type=True)
    prof_group = p_profile.add_mutually_exclusive_group()
    prof_group.add_argument("--perf", action="store_true", help="Capture Linux perf flamegraph (.perf.gz)")
    prof_group.add_argument("--tracy", action="store_true", help="Launch target built with --tracy for Tracy capture")
    p_profile.add_argument("--freq", type=int, default=999, help="perf sampling frequency in Hz (default: 999)")
    p_profile.add_argument("--out", default=None, help="Output path for .perf.gz (default: artifacts/profile-<proj>.perf.gz)")
    p_profile.add_argument("extra_args", nargs=argparse.REMAINDER, help="Extra arguments forwarded to the profiled binary (after --)")
    p_profile.set_defaults(func=do_profile)

    p_debug = action_subparsers.add_parser("debug", help="Launch target under a debugger (gdb/lldb) or RenderDoc GPU capture")
    _add_common_action_args(p_debug, default_project="desktop", with_build_type=True)
    dbg_group = p_debug.add_mutually_exclusive_group()
    dbg_group.add_argument("--renderdoc", action="store_true", help="Launch with RenderDoc (Linux/Windows) or Metal (macOS) GPU capture enabled")
    dbg_group.add_argument("--gdb", action="store_true", help="Launch target under gdb")
    dbg_group.add_argument("--lldb", action="store_true", help="Launch target under lldb")
    p_debug.add_argument("extra_args", nargs=argparse.REMAINDER, help="Extra arguments forwarded to the target binary (after --)")
    p_debug.set_defaults(func=do_debug)

    p_targets = action_subparsers.add_parser("targets", help="Print newline-separated source paths from meta/targets.toml for Meson")
    p_targets.add_argument("toml_path", help="Path to meta/targets.toml")
    p_targets.add_argument("target", help="Target name in [targets.<name>]")
    p_targets.add_argument("platform", help="Platform key (linux, windows, macos)")
    p_targets.add_argument("--third-party", action="store_true", help="Print third-party sources instead of first-party sources")
    def _do_targets(ctx):
        from manage_lib.core.toml_compat import tomllib
        opts = ctx.options
        with Path(opts.toml_path).open("rb") as f:
            data = tomllib.load(f)
        tgt = data["targets"][opts.target]
        if opts.third_party:
            items = [*tgt.get("third_party_sources", []), *tgt.get(f"{opts.platform}_third_party_sources", [])]
        else:
            items = [*tgt.get("sources", []), *tgt.get(f"{opts.platform}_sources", [])]
        print("\n".join(items))
        return 0
    p_targets.set_defaults(func=_do_targets)

    options = parser.parse_args()

    if not options.verbose:
        options.verbose = os.getenv("VERBOSE", "").lower() in {"1", "true"}

    if not hasattr(options, "from_source"):
        options.from_source = False
    cli_btype = getattr(options, "build_type", None)
    options.build_type = cli_btype or os.getenv("BUILD_TYPE", "Debug")
    mf = os.getenv("MANIFEST_DIR")
    options.manifest_dir = Path(mf).resolve() if mf else ROOT_DIR / "meta"

    level = logging.INFO if options.verbose else logging.WARNING
    logging.basicConfig(format="%(levelname)s %(funcName)s: %(message)s", level=level)

    context = AppContext(
        options=options,
        host=host,
        manifest=load_manifest(options.manifest_dir),
        paths=WorkspacePaths(
            workspace_dir=WORKSPACE_DIR,
            prebuilt_dir=WORKSPACE_DIR / "prebuilt",
            installs_dir=WORKSPACE_DIR / "install",
            artifacts_dir=WORKSPACE_DIR / "artifacts",
        ),
    )
    try:
        options.func(context)
    except (KeyError, ValueError, NotImplementedError, FileNotFoundError) as exc:
        logging.error("%s", exc)
        sys.exit(2)
    except subprocess.CalledProcessError as exc:
        logging.error(f"Command failed (exit {exc.returncode}): {exc.cmd}")
        sys.exit(exc.returncode or 1)


if __name__ == "__main__":
    main()
