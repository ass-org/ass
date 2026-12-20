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
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
import argparse

class DepKind(str, Enum):
    HEADERS = "headers"
    BINARY = "binary"
    RUNTIME = "runtime"


@dataclass
class Dependency:
    name: str
    kind: DepKind = DepKind.BINARY


@dataclass
class ProjectConfig:
    ball_base: str
    ball_pattern: str
    repo_base: str
    pkg_rev: str
    name: str
    type: str  # e.g., "sdk", "app", "companion", "mod"
    rev: str
    distributable: bool = True
    depends_on: list[Dependency] = field(default_factory=list)


@dataclass
class Manifest:
    projects: dict[str, ProjectConfig]
    ignore_dirs: set[str] = field(default_factory=lambda: {".git", "__pycache__"})

    def resolve_order(
        self,
        project_name: str,
        *,
        build_only: bool = True,
        expand_runtime_deps: bool = False,
    ) -> list[ProjectConfig]:
        """
        Return dependency-ordered list of projects (dependencies first).
        - project_name == "all": resolve all projects in topological order.
        - build_only=True: skip HEADERS and RUNTIME dependencies (only include BINARY deps).
        - build_only=False: include all dependency kinds (headers + binary + runtime).
        - expand_runtime_deps=False: include RUNTIME deps themselves (e.g. prebuilt desktop),
          without recursing into their transitive build dependencies (tx, sdl, assets).
        """
        if project_name != "all" and project_name not in self.projects:
            raise KeyError(f"Unknown project name: '{project_name}'")

        visited: set[str] = set()
        visiting: set[str] = set()
        order: list[ProjectConfig] = []

        def _dfs(name: str, *, shallow: bool = False) -> None:
            if name in visited:
                return
            if name in visiting:
                raise ValueError(f"Cyclic dependency detected involving '{name}'")
            visiting.add(name)
            proj = self.projects[name]
            if not shallow:
                for dep in proj.depends_on:
                    if dep.name not in self.projects:
                        raise ValueError(f"Unknown dep '{dep.name}' for '{name}'")
                    if build_only and dep.kind in (DepKind.HEADERS, DepKind.RUNTIME):
                        continue
                    dep_shallow = (dep.kind == DepKind.RUNTIME and not expand_runtime_deps)
                    _dfs(dep.name, shallow=dep_shallow)
            visiting.remove(name)
            visited.add(name)
            order.append(proj)

        if project_name == "all":
            for name in self.projects:
                _dfs(name)
        else:
            _dfs(project_name)
        return order


@dataclass
class OSInfo:
    sys_platform: str
    pretty: str
    ver: str
    variant: str | None
    arch: str = "x64"


@dataclass
class WorkspacePaths:
    workspace_dir: Path
    prebuilt_dir: Path
    installs_dir: Path
    artifacts_dir: Path
    assets_dir: Path


@dataclass
class AppContext:
    options: argparse.Namespace
    manifest: Manifest
    host: OSInfo
    paths: WorkspacePaths
