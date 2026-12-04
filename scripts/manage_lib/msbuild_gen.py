# ASS (Advanced Streaming Software) - native MSBuild project generator (Windows, zero PowerShell)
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
import uuid
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

_NS = uuid.UUID("7a1c8e30-2a4b-4c5d-9e6f-1234567890ab")


def _guid(seed: str) -> str:
    return "{" + str(uuid.uuid5(_NS, seed)).upper() + "}"


def generate_msbuild_project(proj_dir: Path, proj_name: str, targets: list[dict[str, Any]]) -> Path:
    """
    Generate build-win/<proj_name>.sln and per-target .vcxproj files directly from Python
    (no PowerShell required).
    """
    build_win = proj_dir / "build-win"
    build_win.mkdir(parents=True, exist_ok=True)
    sln_path = build_win / f"{proj_name}.sln"

    sln_projects: list[str] = []
    sln_configs: list[str] = []

    for tgt in targets:
        tname = tgt["name"]
        kind = tgt.get("kind", "exe")
        cfg_type = {
            "exe": "Application",
            "shared_lib": "DynamicLibrary",
            "static_lib": "StaticLibrary",
        }.get(kind, "Application")
        tguid = _guid(f"{proj_name}:{tname}")
        vcxproj = build_win / f"{tname}.vcxproj"

        inc_dirs = ";".join(
            inc.replace("/", "\\") if Path(inc).is_absolute() else f"..\\{inc.replace('/', chr(92))}"
            for inc in tgt.get("include_dirs", [])
        )
        lib_dirs = ";".join(d.replace("/", "\\") for d in tgt.get("lib_dirs", []))
        libs = ";".join(tgt.get("libs", []))
        cl_items = "\n".join(
            f'    <ClCompile Include="..\\{src.replace("/", chr(92))}" />'
            for src in tgt.get("sources", [])
        )

        link_block = ""
        if lib_dirs or libs:
            link_block = (
                "    <Link>\n"
                f"      <AdditionalLibraryDirectories>{lib_dirs};%(AdditionalLibraryDirectories)</AdditionalLibraryDirectories>\n"
                f"      <AdditionalDependencies>{libs};%(AdditionalDependencies)</AdditionalDependencies>\n"
                "    </Link>\n"
            )

        xml = f"""<?xml version="1.0" encoding="utf-8"?>
<Project DefaultTargets="Build" xmlns="http://schemas.microsoft.com/developer/msbuild/2003">
  <ItemGroup Label="ProjectConfigurations">
    <ProjectConfiguration Include="Debug|x64">
      <Configuration>Debug</Configuration>
      <Platform>x64</Platform>
    </ProjectConfiguration>
    <ProjectConfiguration Include="RelWithDebInfo|x64">
      <Configuration>RelWithDebInfo</Configuration>
      <Platform>x64</Platform>
    </ProjectConfiguration>
  </ItemGroup>
  <PropertyGroup Label="Globals">
    <ProjectGuid>{tguid}</ProjectGuid>
    <RootNamespace>{tname}</RootNamespace>
  </PropertyGroup>
  <Import Project="$(VCTargetsPath)\\Microsoft.Cpp.Default.props" />
  <PropertyGroup Label="Configuration">
    <ConfigurationType>{cfg_type}</ConfigurationType>
    <PlatformToolset>$(DefaultPlatformToolset)</PlatformToolset>
    <CharacterSet>Unicode</CharacterSet>
  </PropertyGroup>
  <Import Project="$(VCTargetsPath)\\Microsoft.Cpp.props" />
  <PropertyGroup>
    <OutDir>$(ProjectDir)out\\$(Configuration)\\</OutDir>
    <IntDir>$(ProjectDir)obj\\$(Configuration)\\{tname}\\</IntDir>
  </PropertyGroup>
  <ItemDefinitionGroup>
    <ClCompile>
      <AdditionalIncludeDirectories>{inc_dirs};%(AdditionalIncludeDirectories)</AdditionalIncludeDirectories>
      <LanguageStandard_C>stdc11</LanguageStandard_C>
      <WarningLevel>Level3</WarningLevel>
    </ClCompile>
{link_block}  </ItemDefinitionGroup>
  <ItemGroup>
{cl_items}
  </ItemGroup>
  <Import Project="$(VCTargetsPath)\\Microsoft.Cpp.targets" />
</Project>
"""
        vcxproj.write_text(xml, encoding="utf-8")
        sln_projects.append(
            f'Project("{{8BC9CEB8-8B4A-11D0-8D11-00A0C91BC942}}") = "{tname}", "{tname}.vcxproj", "{tguid}"\nEndProject'
        )
        for cfg in ("Debug", "RelWithDebInfo"):
            sln_configs.append(f"\t\t{tguid}.{cfg}|x64.ActiveCfg = {cfg}|x64")
            sln_configs.append(f"\t\t{tguid}.{cfg}|x64.Build.0 = {cfg}|x64")

    sln_content = "\n".join([
        "Microsoft Visual Studio Solution File, Format Version 12.00",
        "# Visual Studio Version 17",
        *sln_projects,
        "Global",
        "\tGlobalSection(SolutionConfigurationPlatforms) = preSolution",
        "\t\tDebug|x64 = Debug|x64",
        "\t\tRelWithDebInfo|x64 = RelWithDebInfo|x64",
        "\tEndGlobalSection",
        "\tGlobalSection(ProjectConfigurationPlatforms) = postSolution",
        *sln_configs,
        "\tEndGlobalSection",
        "EndGlobal",
        "",
    ])
    sln_path.write_text(sln_content, encoding="utf-8")
    logger.info(f"[{proj_name}] Generated MSBuild solution: {sln_path}")
    return sln_path
