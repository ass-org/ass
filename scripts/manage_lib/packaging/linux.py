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

from __future__ import annotations
import email.utils
import logging
import re
import shutil
import subprocess
import tarfile
import tempfile
import urllib.request
import zipfile
from dataclasses import dataclass
from pathlib import Path

from ..core.model import AppContext
from ..core.utils import format_ball_filename, run_cmd

logger = logging.getLogger(__name__)

SUPPORTED_DISTROS = (
    "debian",
    "ubuntu",
    "fedora",
    "arch",
    "gentoo",
    "opensuse",
    "alpine",
)


@dataclass(frozen=True)
class DebianPackageSpec:
    name: str
    template_subdir: str
    archive_kind: str  # "tar.xz" or "zip" or "tar.gz"


DEBIAN_PACKAGES: dict[str, DebianPackageSpec] = {
    "ass": DebianPackageSpec(name="ass", template_subdir="ass", archive_kind="tar.xz"),
    "assets": DebianPackageSpec(name="ass-assets", template_subdir="ass-assets", archive_kind="zip"),
}

_PROJECT_ALIASES: dict[str, str] = {
    "ass": "ass",
    "desktop": "ass",
    "assets": "assets",
    "ass-assets": "assets",
}


def _resolve_output_dir(context: AppContext, distro: str, distro_version: str | None) -> Path:
    folder = f"{distro}-{distro_version}" if distro_version else distro
    return context.paths.artifacts_dir / folder


def _resolve_pkg_version(context: AppContext, pkg_key: str, override: str | None) -> str:
    if override:
        return override
    if pkg_key == "ass":
        proj = context.manifest.projects.get("desktop")
        return proj.rev if proj else "v0.5.3"
    if pkg_key == "assets":
        proj = context.manifest.projects.get("assets")
        return proj.rev if proj else "v0.5.3"
    raise ValueError(f"Unknown package key: {pkg_key}")


def _update_debian_changelog(changelog_file: Path, pkg_name: str, deb_version: str) -> None:
    if not changelog_file.is_file():
        raise FileNotFoundError(f"{changelog_file} not found.")

    last_deb_ver = subprocess.check_output(
        ["dpkg-parsechangelog", "-l", str(changelog_file), "-S", "Version"],
        text=True,
    ).strip()
    last_upstream = last_deb_ver.split("-", 1)[0]

    gt = subprocess.run(["dpkg", "--compare-versions", deb_version, "gt", last_upstream], check=False)
    if gt.returncode == 0:
        logger.info(f"[{pkg_name}] Updating changelog: {last_upstream} -> {deb_version}-1 (New upstream release)")
        maintainer = subprocess.check_output(
            ["dpkg-parsechangelog", "-l", str(changelog_file), "-S", "Maintainer"],
            text=True,
        ).strip()
        date_rfc2822 = email.utils.formatdate(localtime=True)
        old_content = changelog_file.read_text(encoding="utf-8")
        new_entry = (
            f"{pkg_name} ({deb_version}-1) unstable; urgency=medium\n\n"
            f"  * New upstream release.\n\n"
            f" -- {maintainer}  {date_rfc2822}\n\n"
        )
        changelog_file.write_text(new_entry + old_content, encoding="utf-8")
        return

    lt = subprocess.run(["dpkg", "--compare-versions", deb_version, "lt", last_upstream], check=False)
    if lt.returncode == 0:
        raise RuntimeError(
            f"Requested version '{deb_version}' is older than latest changelog version "
            f"'{last_upstream}' ({last_deb_ver}). Refusing to downgrade debian/changelog."
        )


def _parse_watch_base_url(watch_file: Path, pkg_key: str) -> str:
    if not watch_file.is_file():
        raise FileNotFoundError(f"{watch_file} not found.")
    for line in watch_file.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line.startswith(("http://", "https://")):
            first_tok = line.split()[0]
            return re.sub(r"/v\(.*$", "", first_tok)
    raise RuntimeError(f"Could not parse upstream base URL from {watch_file}")


def _download_if_missing(url: str, dest: Path) -> None:
    if dest.is_file():
        return
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_suffix(dest.suffix + ".tmp")
    logger.info(f"[package] Downloading {url} -> {dest}")
    urllib.request.urlretrieve(url, tmp)
    tmp.replace(dest)


def _copy_debian_template(template_dir: Path, dst_debian_dir: Path) -> None:
    dst_debian_dir.mkdir(parents=True, exist_ok=True)
    for item in template_dir.iterdir():
        if item.name in ("build", "README.md"):
            continue
        target = dst_debian_dir / item.name
        if item.is_dir():
            shutil.copytree(item, target, symlinks=True, dirs_exist_ok=True)
        else:
            shutil.copy2(item, target)


def _build_debian_package(context: AppContext, spec: DebianPackageSpec, version: str, out_dir: Path) -> None:
    deb_version = version.removeprefix("v")
    ws = context.paths.workspace_dir
    template_dir = ws / "ass" / "packaging" / "linux" / spec.template_subdir / "debian"
    dl_dir = ws / "download"

    _update_debian_changelog(template_dir / "changelog", spec.name, deb_version)
    base_url = _parse_watch_base_url(template_dir / "watch", spec.template_subdir)

    if spec.template_subdir == "ass":
        ball_name = f"ass-{version}-sources.tar.xz"
        ball_url = f"{base_url}/{version}/{ball_name}"
    elif spec.template_subdir == "ass-assets":
        assets_proj = context.manifest.projects["assets"]
        ball_name = f"{format_ball_filename(assets_proj, 'any', 'any', 'portable', rev_override=version)}.zip"
        ball_url = f"{base_url}/{version}/{ball_name}"
    else:
        raise ValueError(f"Unsupported Debian package template: {spec.template_subdir}")

    ball_path = dl_dir / ball_name
    _download_if_missing(ball_url, ball_path)

    with tempfile.TemporaryDirectory(prefix=f"ass-pkg-{spec.name}-") as tmp:
        build_root = Path(tmp)
        logger.info(f"[{spec.name}] Extracting {ball_name}...")
        if spec.archive_kind == "zip":
            src_dir = build_root / f"{spec.name}-{deb_version}"
            src_dir.mkdir(parents=True, exist_ok=True)
            with zipfile.ZipFile(ball_path, "r") as zf:
                zf.extractall(src_dir)
        else:
            mode = "r:xz" if spec.archive_kind == "tar.xz" else "r:gz"
            with tarfile.open(ball_path, mode) as tf:
                tf.extractall(build_root)
            if spec.template_subdir == "ass" and (build_root / f"ass-{version}-sources").is_dir():
                src_dir = build_root / f"ass-{version}-sources"
            else:
                subdirs = [p for p in build_root.iterdir() if p.is_dir()]
                src_dir = subdirs[0] if subdirs else build_root

        _copy_debian_template(template_dir, src_dir / "debian")
        logger.info(f"[{spec.name}] Building binary .deb packages for {spec.name} {deb_version}...")
        run_cmd(src_dir, ["dpkg-buildpackage", "-b", "-us", "-uc", "-d"])

        produced = [
            p for p in build_root.iterdir()
            if p.is_file() and p.suffix in (".deb", ".buildinfo", ".changes")
        ]
        if not produced:
            raise RuntimeError(f"No .deb artifacts produced in {build_root}")

        for artifact in produced:
            dest = out_dir / artifact.name
            shutil.copy2(artifact, dest)
            print(f"[{spec.name}] Produced {dest}")


def run_package(context: AppContext) -> None:
    opts = context.options
    distro = next((d for d in SUPPORTED_DISTROS if getattr(opts, d, False)), None)
    if not distro:
        raise RuntimeError(f"No target distro specified (choose one of: {', '.join('--' + d for d in SUPPORTED_DISTROS)})")

    distro_version = getattr(opts, "distro_version", None)
    out_dir = _resolve_output_dir(context, distro, distro_version)

    if distro != "debian":
        # TODO: implement packaging for ubuntu, fedora, arch, gentoo, opensuse, alpine
        raise NotImplementedError(
            f"Packaging for '{distro}' (output dir: {out_dir}) is not implemented yet (TODO)."
        )

    for tool in ("dpkg-buildpackage", "dpkg-parsechangelog", "dpkg"):
        if not shutil.which(tool):
            raise FileNotFoundError(f"{tool} not found in PATH; install dpkg-dev/debhelper to build .deb packages.")

    out_dir.mkdir(parents=True, exist_ok=True)

    target = opts.project
    if target == "all":
        pkg_keys = list(DEBIAN_PACKAGES.keys())
    else:
        mapped = _PROJECT_ALIASES.get(target)
        if not mapped:
            raise ValueError(
                f"Unknown package target '{target}'. Valid targets: all, {', '.join(DEBIAN_PACKAGES.keys())}"
            )
        pkg_keys = [mapped]

    pkg_version_override = getattr(opts, "pkg_version", None)
    for key in pkg_keys:
        spec = DEBIAN_PACKAGES[key]
        ver = _resolve_pkg_version(context, key, pkg_version_override)
        _build_debian_package(context, spec, ver, out_dir)
