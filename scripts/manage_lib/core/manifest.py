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

from pathlib import Path
import tomllib
from ..core.model import DepKind, Dependency, ProjectConfig, Manifest

def _parse_dependencies(raw_deps: list[str | dict]) -> list[Dependency]:
    deps: list[Dependency] = []
    for item in raw_deps:
        if isinstance(item, str):
            deps.append(Dependency(name=item, kind=DepKind.BINARY))
        elif isinstance(item, dict):
            for key in ("name", "kind"):
                if key not in item:
                    raise ValueError(f"Invalid dependency, missing '{key}' key: {item}")
            deps.append(
                Dependency(
                    name=item["name"],
                    kind=DepKind(item["kind"]),
                )
            )
        else:
            raise TypeError(f"Invalid dependency, accepts only str or dict: {item!r}")
    return deps


def _additive_merge(base: dict, override: dict) -> dict:
    """Recursively merges override into base: dicts merge, lists append, scalars overwrite."""
    for key, value in override.items():
        if key in base:
            if isinstance(base[key], dict) and isinstance(value, dict):
                _additive_merge(base[key], value)
            elif isinstance(base[key], list) and isinstance(value, list):
                base[key].extend(value)
            else:
                base[key] = value
        else:
            base[key] = value
    return base


def load_manifest(manifest_dir: Path) -> Manifest:
    manifest_repo_path = manifest_dir / "manifest.repo.toml"
    manifest_local_path = manifest_dir / "manifest.local.toml"

    if not manifest_repo_path.is_file():
        raise FileNotFoundError(f"Manifest not found: {manifest_repo_path}")
    with manifest_repo_path.open("rb") as f:
        data = tomllib.load(f)

    if manifest_local_path.is_file():
        with manifest_local_path.open("rb") as f:
            local_data = tomllib.load(f)
            _additive_merge(data, local_data)

    defaults = data.get("project_defaults", {})
    default_ball_pattern = defaults.get("ball_pattern")
    if not default_ball_pattern:
        raise ValueError("Manifest does not contains a project_defaults.ball_pattern value")
    default_ball_base = defaults.get("ball_base", "")
    default_repo_base = defaults.get("repo_base", "")
    default_pkg_rev = str(defaults.get("pkg_rev", "1"))
    default_ignore_dirs = set(defaults.get("ignore_dirs", [".git", "__pycache__"]))

    projects = {
        name: ProjectConfig(
            ball_base=cfg.get("ball_base", default_ball_base),
            ball_pattern=cfg.get("ball_pattern", default_ball_pattern),
            repo_base=cfg.get("repo_base", default_repo_base),
            pkg_rev=str(cfg.get("pkg_rev", default_pkg_rev)),
            name=name,
            type=cfg.get("type", ""),
            rev=cfg.get("rev", "main"),
            distributable=bool(cfg.get("distributable", True)),
            macos_universal=bool(cfg.get("macos_universal", False)),
            depends_on=_parse_dependencies(cfg.get("depends_on", [])),
        )
        for name, cfg in data.get("projects", {}).items()
    }

    return Manifest(projects=projects, ignore_dirs=default_ignore_dirs)
