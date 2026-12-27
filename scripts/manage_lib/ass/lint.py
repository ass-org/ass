# ASS (Advanced Streaming Software) - Workspace linting, ABI check, and pre-commit hooks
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
import shutil
import subprocess
import sys
from pathlib import Path

from ..core.toml_compat import tomllib

from ..core.model import AppContext
from ..core.utils import get_project_dirname, run_cmd

logger = logging.getLogger(__name__)


def _parse_def_exports(def_path: Path) -> set[str]:
    exports: set[str] = set()
    in_exports = False
    for raw in def_path.read_text(encoding="utf-8", errors="ignore").splitlines():
        line = raw.split(";", 1)[0].strip()
        if not line:
            continue
        if line.upper() == "EXPORTS":
            in_exports = True
            continue
        if not in_exports:
            continue
        tok = line.split()[0]
        if tok:
            exports.add(tok)
    return exports


def _check_sdk_abi(ws: Path) -> int:
    sdk_dir = ws / "ass-sdk"
    sdk_inc = sdk_dir / "include"
    sdk_stub = sdk_dir / "stub"
    stub_gen = sdk_dir / "scripts" / "generate-sdk-stubs.py"

    headers = (
        sorted(p for p in sdk_inc.rglob("*.h") if "third_party" not in p.relative_to(sdk_inc).parts)
        if sdk_inc.is_dir()
        else []
    )
    defs = sorted(sdk_stub.glob("*.def")) if sdk_stub.is_dir() else []
    print(f"[ass] ABI inventory: {len(headers)} public header(s), {len(defs)} .def export file(s)")

    errors: list[str] = []
    if not stub_gen.is_file():
        errors.append(f"Missing stub generator: {stub_gen}")
    else:
        spec = importlib.util.spec_from_file_location("ass_sdk_stub_gen", stub_gen)
        assert spec and spec.loader
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        pub = mod.extract_public_sdk_symbols(sdk_inc)

        eng_def = sdk_stub / "ass-engine.def"
        ui_def = sdk_stub / "ass-ui.def"
        if eng_def.is_file():
            eng_exports = _parse_def_exports(eng_def)
            leaked_eng = sorted(eng_exports - pub["engine_allowed"])
            missing_eng = sorted(pub["engine_ass"] - eng_exports)
            if leaked_eng:
                errors.append(f"ass-engine.def leaks {len(leaked_eng)} non-public symbol(s): {', '.join(leaked_eng[:10])}")
            if missing_eng:
                errors.append(f"ass-engine.def missing {len(missing_eng)} public ASS_ENGINE_API symbol(s): {', '.join(missing_eng)}")
        else:
            errors.append(f"Missing {eng_def}")

        if ui_def.is_file():
            ui_exports = _parse_def_exports(ui_def)
            leaked_ui = sorted(ui_exports - pub["ui_allowed"])
            missing_ui = sorted(pub["ui_ass"] - ui_exports)
            if leaked_ui:
                errors.append(f"ass-ui.def leaks {len(leaked_ui)} non-public symbol(s): {', '.join(leaked_ui[:10])}")
            if missing_ui:
                errors.append(f"ass-ui.def missing {len(missing_ui)} public ASS_UI_API symbol(s): {', '.join(missing_ui)}")
        else:
            errors.append(f"Missing {ui_def}")

    ver_hdr = sdk_inc / "ass" / "ass_version.h"
    if ver_hdr.is_file():
        vtxt = ver_hdr.read_text(encoding="utf-8", errors="ignore")
        if not re.search(r"^\s*#define\s+ASS_SDK_ABI_VERSION\s+\d+u?\b", vtxt, flags=re.M):
            errors.append("ass_version.h: ASS_SDK_ABI_VERSION must be a decoupled integer ABI epoch (not ASS_VERSION)")

    sdk_hdr = sdk_inc / "ass" / "ass_sdk.h"
    if sdk_hdr.is_file():
        stxt = sdk_hdr.read_text(encoding="utf-8", errors="ignore")
        if re.search(r"^\s*#define\s+ASS_SDK_ABI_VERSION\b", stxt, flags=re.M):
            errors.append("ass_sdk.h: duplicate #define ASS_SDK_ABI_VERSION (must live only in ass_version.h)")

    meson_file = sdk_dir / "meson.build"
    if meson_file.is_file():
        mtxt = meson_file.read_text(encoding="utf-8", errors="ignore")
        for req_hdr in ("ass_ui_labels.h", "ass_ecs_traits.h", "ass_mod_host_ipc.h"):
            if req_hdr not in mtxt:
                errors.append(f"ass-sdk/meson.build: missing '{req_hdr}' in install_headers")

    if errors:
        for err in errors:
            logger.error(f"[abi] {err}")
            print(f"[ass] ABI ERROR: {err}", file=sys.stderr)
        return 1
    print("[ass] ABI check passed: zero internal leaks, all public ASS_*_API symbols exported, decoupled ABI epoch.")
    return 0


def run_lint(context: AppContext) -> None:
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
                f"#!/usr/bin/env bash\nset -euo pipefail\nexec python3 {ass_manage} lint {proj_arg} --licenses --vulture --clang-format --staged\n",
                encoding="utf-8",
            )
            hook_path.chmod(0o755)
            logger.info(f"[lint] Installed pre-commit hook -> {hook_path}")
        return

    run_all = not any(
        (opts.cppcheck, opts.clang_tidy, opts.clang_format, opts.vulture, getattr(opts, "ruff", False), opts.licenses, getattr(opts, "abi", False))
    )
    if run_all or getattr(opts, "abi", False):
        rc = _check_sdk_abi(context.paths.workspace_dir)
        if rc != 0:
            sys.exit(rc)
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
                        ct_cmd: list[str | Path] = ["clang-tidy", "--quiet", "-p", str(cc_json.parent)]
                        if (d / "src" / "engine" / "ass_pch.h").is_file():
                            ct_cmd.append(f"--extra-arg=-I{d / 'src' / 'engine'}")
                        ct_cmd.extend(c_files)
                        run_cmd(d, ct_cmd)
        elif opts.clang_tidy:
            raise FileNotFoundError("clang-tidy not found in PATH")
        else:
            logger.warning("[lint] clang-tidy not found; skipping.")

    if run_all or opts.clang_format:
        if shutil.which("clang-format"):
            for d in target_dirs:
                if not opts.clang_format and not (d / ".clang-format").is_file():
                    continue
                if getattr(opts, "staged", False) and (d / ".git").exists():
                    res = subprocess.run(
                        ["git", "-C", str(d), "diff", "--cached", "--name-only", "--diff-filter=ACM", "-z"],
                        capture_output=True,
                        check=True,
                    )
                    c_files = [
                        str(d / rel)
                        for rel in res.stdout.decode("utf-8", errors="replace").split("\0")
                        if rel and Path(rel).suffix.lower() in (".c", ".h", ".cpp", ".hpp") and (d / rel).is_file()
                    ]
                else:
                    c_files = [
                        str(p)
                        for sub in ("src", "include", "platform", "mods")
                        if (d / sub).is_dir()
                        for p in (d / sub).rglob("*")
                        if p.suffix.lower() in (".c", ".h", ".cpp", ".hpp") and "third_party" not in p.parts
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
                lint_toml = ass_dir / "meta" / "lint.toml"
                ignore_names = []
                if lint_toml.is_file():
                    with lint_toml.open("rb") as lf:
                        ignore_names = tomllib.load(lf).get("vulture", {}).get("ignore_names", [])
                vulture_cmd: list[str | Path] = ["vulture"]
                if ignore_names:
                    vulture_cmd += ["--ignore-names", ",".join(ignore_names)]
                vulture_cmd.extend(py_targets)
                run_cmd(ass_dir, vulture_cmd)
        elif opts.vulture:
            raise FileNotFoundError("vulture not found in PATH")
        else:
            logger.warning("[lint] vulture not found; skipping.")

    if run_all or getattr(opts, "ruff", False):
        if shutil.which("ruff"):
            py_targets = [str(d / "scripts") for d in target_dirs if (d / "scripts").is_dir()]
            if (ass_dir / "manage.py").is_file() and (target == "all" or target == "ass"):
                py_targets += [str(ass_dir / "manage.py"), str(ass_dir / "remote.py")]
            if py_targets:
                ruff_cfg = ass_dir / "pyproject.toml"
                ruff_cmd: list[str | Path] = ["ruff", "check"]
                if ruff_cfg.is_file():
                    ruff_cmd += ["--config", str(ruff_cfg)]
                ruff_cmd += ["--force-exclude", *py_targets]
                run_cmd(ass_dir, ruff_cmd)
        elif getattr(opts, "ruff", False):
            raise FileNotFoundError("ruff not found in PATH")
        else:
            logger.warning("[lint] ruff not found; skipping.")

    if run_all or opts.licenses:
        from ..quality.license_headers import check_license_headers
        rc = check_license_headers(target_dirs, check_only=True)
        if rc != 0:
            sys.exit(rc)

