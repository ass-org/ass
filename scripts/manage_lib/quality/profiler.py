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

"""CPU profiling helpers for manage.py profile (--perf and --tracy)."""

import gzip
import logging
import shutil
import subprocess
from pathlib import Path

from manage_lib.builders.build_helpers import find_built_artifact
from manage_lib.core.model import AppContext
from manage_lib.core.utils import download_file, extract_archive, get_project_dirname

from ..core.toml_compat import tomllib

logger = logging.getLogger(__name__)


def ensure_tracy_client(context: AppContext) -> Path:
    """Download and extract Tracy client sources into prebuilt/external/tracy if absent."""
    tracy_dir = context.paths.prebuilt_dir / "external" / "tracy"
    client_cpp = tracy_dir / "public" / "TracyClient.cpp"
    if client_cpp.is_file():
        return tracy_dir
    ext_toml = context.paths.ass_dir / "meta" / "externals.toml"
    with ext_toml.open("rb") as f:
        cfg = tomllib.load(f).get("tracy", {})
    url = cfg["download_url"]
    version = cfg.get("version", "0.11.1")
    sha256 = cfg.get("sha256", "")
    dl_dir = context.paths.workspace_dir / "download"
    archive = dl_dir / url.rsplit("/", 1)[-1]
    download_file(url, archive, sha256=sha256)
    extract_archive(archive, tracy_dir, strip_root=True)
    if not client_cpp.is_file():
        raise FileNotFoundError(f"TracyClient.cpp not found after extraction under {tracy_dir}")
    logger.info(f"[profile] Tracy v{version} staged at {tracy_dir}")
    return tracy_dir


def _resolve_target_binary(context: AppContext, proj_name: str) -> Path:
    proj_dir = context.paths.workspace_dir / get_project_dirname(proj_name)
    exe_name = "ass" if proj_name == "desktop" else ("ass-tx" if proj_name == "tx" else proj_name)
    return find_built_artifact(context, proj_dir, exe_name, kind="exe")


def run_profile(context: AppContext) -> None:
    opts = context.options
    target = opts.project
    extra_args = [a for a in (getattr(opts, "extra_args", None) or []) if a != "--"]

    if getattr(opts, "tracy", False):
        ensure_tracy_client(context)
        exe = _resolve_target_binary(context, target)
        if not exe.is_file():
            raise FileNotFoundError(
                f"Target binary not found: {exe}. Build it first with: "
                f"./manage.py build {target} --build-type={opts.build_type} --tracy"
            )
        print(f"[profile] Launching {exe} for Tracy capture (connect tracy-profiler on localhost:8086)...")
        subprocess.run([str(exe), *extra_args], cwd=str(exe.parent), check=False)
        return

    # Default: --perf (Linux)
    if context.host.sys_platform not in ("linux", "steamrt"):
        raise RuntimeError("perf profiling is only supported on Linux. Use --tracy on Windows/macOS.")
    if not shutil.which("perf"):
        raise FileNotFoundError("perf not found in PATH (install linux-perf / linux-tools-common)")

    paranoid_path = Path("/proc/sys/kernel/perf_event_paranoid")
    if paranoid_path.is_file():
        try:
            pval = int(paranoid_path.read_text(encoding="utf-8").strip())
            if pval > 1:
                logger.warning(
                    f"[profile] perf_event_paranoid={pval} (> 1). "
                    "If perf fails, run: sudo sysctl -w kernel.perf_event_paranoid=1"
                )
        except ValueError:
            pass

    exe = _resolve_target_binary(context, target)
    if not exe.is_file():
        raise FileNotFoundError(
            f"Target binary not found: {exe}. Build it first with: "
            f"./manage.py build {target} --build-type={opts.build_type}"
        )

    freq = int(getattr(opts, "freq", 999) or 999)
    out_gz = Path(getattr(opts, "out", None) or (context.paths.artifacts_dir / f"profile-{target}.perf.gz"))
    if not out_gz.is_absolute():
        out_gz = context.paths.workspace_dir / out_gz
    out_gz.parent.mkdir(parents=True, exist_ok=True)
    perf_data = out_gz.with_suffix("").with_suffix(".perf.data")

    print(f"[profile] Recording {exe} at {freq} Hz (--call-graph fp)...")
    subprocess.run(
        ["perf", "record", "-F", str(freq), "--call-graph", "fp", "-o", str(perf_data), "--", str(exe), *extra_args],
        cwd=str(exe.parent),
        check=False,
    )
    if not perf_data.is_file():
        raise RuntimeError(f"perf did not produce {perf_data}")

    print(f"[profile] Exporting {perf_data} -> {out_gz}...")
    proc = subprocess.Popen(["perf", "script", "-i", str(perf_data), "-F", "+pid"], stdout=subprocess.PIPE)
    assert proc.stdout is not None
    with gzip.open(out_gz, "wb") as gz:
        shutil.copyfileobj(proc.stdout, gz)
    rc = proc.wait()
    if rc != 0:
        raise subprocess.CalledProcessError(rc, ["perf", "script"])

    print(f"[profile] Ready: {out_gz}")
    print(f"  - Hotspot : hotspot {perf_data}")
    print(f"  - Firefox : https://profiler.firefox.com  (drop {out_gz.name})")
    print(f"  - Perfetto: https://ui.perfetto.dev/      (open {out_gz.name})")
