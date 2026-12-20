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

"""Interactive debugging and GPU frame capture helpers for manage.py debug [--renderdoc]."""

from __future__ import annotations

import logging
import os
import shutil
import subprocess
from pathlib import Path

from ..builders.build_helpers import find_built_artifact
from ..core.model import AppContext
from ..core.utils import get_project_dirname

logger = logging.getLogger(__name__)


def _resolve_debug_binary(context: AppContext, proj_name: str) -> Path:
    proj_dir = context.paths.workspace_dir / get_project_dirname(proj_name)
    exe_name = "ass" if proj_name == "desktop" else ("ass-tx" if proj_name == "tx" else proj_name)
    return find_built_artifact(context, proj_dir, exe_name, kind="exe")


def run_debug(context: AppContext) -> None:
    opts = context.options
    target = opts.project
    extra_args = [a for a in (getattr(opts, "extra_args", None) or []) if a != "--"]
    plat = context.host.sys_platform

    exe = _resolve_debug_binary(context, target)
    if not exe.is_file():
        raise FileNotFoundError(
            f"Target binary not found: {exe}. Build it first with: "
            f"./manage.py build {target} --build-type={opts.build_type}"
        )

    env = os.environ.copy()
    if getattr(opts, "renderdoc", False):
        env["ASS_GPU_CAPTURE"] = "1"
        run_args = list(extra_args)
        if target == "desktop" and "--gpu-capture" not in run_args:
            run_args.insert(0, "--gpu-capture")

        if plat == "darwin":
            env["METAL_CAPTURE_ENABLED"] = "1"
            print(f"[debug] Launching {exe} with Metal GPU capture enabled (open .gputrace in Xcode Instruments)...")
            subprocess.run([str(exe), *run_args], cwd=str(exe.parent), env=env, check=False)
            return

        env["ENABLE_VULKAN_RENDERDOC_CAPTURE"] = "1"
        rdoc_cmd = shutil.which("renderdoccmd")
        if rdoc_cmd:
            cap_dir = context.paths.artifacts_dir / "captures"
            cap_dir.mkdir(parents=True, exist_ok=True)
            cap_tpl = cap_dir / f"{target}_frame"
            print(f"[debug] Launching {exe} under renderdoccmd capture -> {cap_tpl}_*.rdc (press Shift+F12 to capture)...")
            subprocess.run(
                [rdoc_cmd, "capture", "-d", str(exe.parent), "-c", str(cap_tpl), str(exe), *run_args],
                cwd=str(exe.parent),
                env=env,
                check=False,
            )
            return

        print(f"[debug] Launching {exe} with in-app RenderDoc capture enabled (ENABLE_VULKAN_RENDERDOC_CAPTURE=1)...")
        subprocess.run([str(exe), *run_args], cwd=str(exe.parent), env=env, check=False)
        return

    use_gdb = bool(getattr(opts, "gdb", False))
    use_lldb = bool(getattr(opts, "lldb", False))
    if use_gdb:
        dbg = shutil.which("gdb")
        if not dbg:
            raise FileNotFoundError("gdb not found in PATH")
        cmd = [dbg, "--args", str(exe), *extra_args]
    elif use_lldb:
        dbg = shutil.which("lldb")
        if not dbg:
            raise FileNotFoundError("lldb not found in PATH")
        cmd = [dbg, "--", str(exe), *extra_args]
    elif plat == "darwin":
        dbg = shutil.which("lldb")
        if not dbg:
            raise FileNotFoundError("lldb not found in PATH (install Xcode Command Line Tools)")
        cmd = [dbg, "--", str(exe), *extra_args]
    elif plat == "win32":
        dbg = shutil.which("lldb") or shutil.which("cdb") or shutil.which("vsjitdebugger")
        if not dbg:
            raise FileNotFoundError("No debugger (lldb / cdb / vsjitdebugger) found in PATH; open build-win/*.sln in Visual Studio.")
        cmd = [dbg, "--", str(exe), *extra_args] if Path(dbg).stem.lower() == "lldb" else [dbg, str(exe), *extra_args]
    else:
        if shutil.which("gdb"):
            cmd = ["gdb", "--args", str(exe), *extra_args]
        elif shutil.which("lldb"):
            cmd = ["lldb", "--", str(exe), *extra_args]
        else:
            raise FileNotFoundError("Neither gdb nor lldb found in PATH")

    print(f"[debug] Launching: {' '.join(cmd)}")
    subprocess.run(cmd, cwd=str(exe.parent), env=env, check=False)
