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


def _win_path(p: str) -> str:
    if Path(p).is_absolute():
        return p.replace("/", "\\")
    return "..\\" + p.replace("/", "\\")


def generate_msbuild_project(proj_dir: Path, proj_name: str, targets: list[dict[str, Any]]) -> Path:
    """
    Generate build-win/<proj_name>.sln and per-target .vcxproj files directly from Python
    (no PowerShell required). Supports C11, C++17, .rc resources, per-target defines,
    SubSystem selection, .def module definition files, and intra-solution ProjectReferences.
    """
    build_win = proj_dir / "build-win"
    build_win.mkdir(parents=True, exist_ok=True)
    sln_path = build_win / f"{proj_name}.sln"

    target_guids = {tgt["name"]: _guid(f"{proj_name}:{tgt['name']}") for tgt in targets}
    target_kinds = {tgt["name"]: tgt.get("kind", "exe") for tgt in targets}
    sln_projects_exe: list[str] = []
    sln_projects_other: list[str] = []
    sln_configs: list[str] = []

    for tgt in targets:
        tname = tgt["name"]
        prod_name = tgt.get("product_name", tname)
        kind = tgt.get("kind", "exe")
        cfg_type = {
            "exe": "Application",
            "shared_lib": "DynamicLibrary",
            "mod": "DynamicLibrary",
            "static_lib": "StaticLibrary",
        }.get(kind, "Application")
        tguid = target_guids[tname]
        vcxproj = build_win / f"{tname}.vcxproj"

        inc_dirs = ";".join(_win_path(inc) for inc in tgt.get("include_dirs", []))
        lib_dirs = ";".join(_win_path(d) for d in tgt.get("lib_dirs", []))
        all_libs = [*tgt.get("libs", []), *tgt.get("system_libs", [])]
        libs = ";".join(all_libs)
        base_defines = list(tgt.get("defines", []))

        cl_items = "\n".join(
            f'    <ClCompile Include="{_win_path(src)}" />'
            for src in tgt.get("sources", [])
        )
        rc_items = "\n".join(
            f'    <ResourceCompile Include="{_win_path(rc)}" />'
            for rc in tgt.get("resources", [])
        )
        rc_group = f"  <ItemGroup>\n{rc_items}\n  </ItemGroup>\n" if rc_items else ""

        proj_refs: list[str] = []
        sln_deps: list[str] = []
        for dep_name in tgt.get("depends_on", []):
            if dep_name in target_guids:
                dguid = target_guids[dep_name]
                sln_deps.append(f"\t\t{dguid} = {dguid}")
                if target_kinds.get(dep_name) in ("shared_lib", "static_lib", "mod"):
                    proj_refs.append(
                        f'    <ProjectReference Include="{dep_name}.vcxproj">\n'
                        f"      <Project>{dguid}</Project>\n"
                        f"    </ProjectReference>"
                    )
        ref_group = "  <ItemGroup>\n" + "\n".join(proj_refs) + "\n  </ItemGroup>\n" if proj_refs else ""

        def_file = tgt.get("def_file")
        subsystem_cfg = tgt.get("subsystem")
        post_build_install = tgt.get("post_build_install")

        def _cfg_item_def(cfg_name: str) -> str:
            is_dbg = cfg_name == "Debug"
            cfg_defs = [*base_defines, *(["_DEBUG"] if is_dbg else ["NDEBUG"])]
            defs_str = ";".join(cfg_defs) + ";%(PreprocessorDefinitions)"
            opt = "Disabled" if is_dbg else "MaxSpeed"
            rt_lib = "MultiThreadedDebugDLL" if is_dbg else "MultiThreadedDLL"

            link_lines: list[str] = []
            if kind != "static_lib":
                link_lines.append("      <GenerateDebugInformation>true</GenerateDebugInformation>")
                if lib_dirs:
                    link_lines.append(
                        f"      <AdditionalLibraryDirectories>{lib_dirs};%(AdditionalLibraryDirectories)</AdditionalLibraryDirectories>"
                    )
                if libs:
                    link_lines.append(
                        f"      <AdditionalDependencies>{libs};%(AdditionalDependencies)</AdditionalDependencies>"
                    )
                if def_file:
                    link_lines.append(f"      <ModuleDefinitionFile>{_win_path(def_file)}</ModuleDefinitionFile>")
                if isinstance(subsystem_cfg, dict) and cfg_name in subsystem_cfg:
                    link_lines.append(f"      <SubSystem>{subsystem_cfg[cfg_name]}</SubSystem>")
                elif kind == "exe":
                    link_lines.append("      <SubSystem>Console</SubSystem>")
                elif isinstance(subsystem_cfg, str):
                    link_lines.append(f"      <SubSystem>{subsystem_cfg}</SubSystem>")

            link_block = ""
            if link_lines:
                link_block = "    <Link>\n" + "\n".join(link_lines) + "\n    </Link>\n"

            rc_block = ""
            if rc_items:
                rc_block = (
                    "    <ResourceCompile>\n"
                    f"      <AdditionalIncludeDirectories>{inc_dirs};%(AdditionalIncludeDirectories)</AdditionalIncludeDirectories>\n"
                    "    </ResourceCompile>\n"
                )

            post_build_block = ""
            if post_build_install:
                post_build_block = (
                    "    <PostBuildEvent>\n"
                    f'      <Command>if "%ASS_IN_MANAGE_BUILD%"=="" if exist "$(ProjectDir)..\\..\\ass\\manage.py" '
                    f'python "$(ProjectDir)..\\..\\ass\\manage.py" install {post_build_install}</Command>\n'
                    "    </PostBuildEvent>\n"
                )

            return (
                f"  <ItemDefinitionGroup Condition=\"'$(Configuration)|$(Platform)'=='{cfg_name}|x64'\">\n"
                f"    <ClCompile>\n"
                f"      <AdditionalIncludeDirectories>{inc_dirs};%(AdditionalIncludeDirectories)</AdditionalIncludeDirectories>\n"
                f"      <PreprocessorDefinitions>{defs_str}</PreprocessorDefinitions>\n"
                f"      <LanguageStandard>stdcpp17</LanguageStandard>\n"
                f"      <LanguageStandard_C>stdc11</LanguageStandard_C>\n"
                f"      <Optimization>{opt}</Optimization>\n"
                f"      <RuntimeLibrary>{rt_lib}</RuntimeLibrary>\n"
                f"      <DebugInformationFormat>ProgramDatabase</DebugInformationFormat>\n"
                f"      <WarningLevel>Level3</WarningLevel>\n"
                f"    </ClCompile>\n"
                f"{rc_block}"
                f"{link_block}"
                f"{post_build_block}"
                f"  </ItemDefinitionGroup>\n"
            )

        xml = (
            '<?xml version="1.0" encoding="utf-8"?>\n'
            '<Project DefaultTargets="Build" xmlns="http://schemas.microsoft.com/developer/msbuild/2003">\n'
            '  <ItemGroup Label="ProjectConfigurations">\n'
            '    <ProjectConfiguration Include="Debug|x64">\n'
            "      <Configuration>Debug</Configuration>\n"
            "      <Platform>x64</Platform>\n"
            "    </ProjectConfiguration>\n"
            '    <ProjectConfiguration Include="RelWithDebInfo|x64">\n'
            "      <Configuration>RelWithDebInfo</Configuration>\n"
            "      <Platform>x64</Platform>\n"
            "    </ProjectConfiguration>\n"
            "  </ItemGroup>\n"
            '  <PropertyGroup Label="Globals">\n'
            f"    <ProjectGuid>{tguid}</ProjectGuid>\n"
            f"    <RootNamespace>{tname}</RootNamespace>\n"
            "  </PropertyGroup>\n"
            '  <Import Project="$(VCTargetsPath)\\Microsoft.Cpp.Default.props" />\n'
            '  <PropertyGroup Label="Configuration">\n'
            f"    <ConfigurationType>{cfg_type}</ConfigurationType>\n"
            "    <PlatformToolset>$(DefaultPlatformToolset)</PlatformToolset>\n"
            "    <CharacterSet>Unicode</CharacterSet>\n"
            "  </PropertyGroup>\n"
            '  <Import Project="$(VCTargetsPath)\\Microsoft.Cpp.props" />\n'
            "  <PropertyGroup>\n"
            "    <OutDir>$(ProjectDir)out\\$(Configuration)\\</OutDir>\n"
            f"    <IntDir>$(ProjectDir)obj\\$(Configuration)\\{tname}\\</IntDir>\n"
            f"    <TargetName>{prod_name}</TargetName>\n"
            "  </PropertyGroup>\n"
            + _cfg_item_def("Debug")
            + _cfg_item_def("RelWithDebInfo")
            + f"  <ItemGroup>\n{cl_items}\n  </ItemGroup>\n"
            + rc_group
            + ref_group
            + '  <Import Project="$(VCTargetsPath)\\Microsoft.Cpp.targets" />\n'
            "</Project>\n"
        )
        vcxproj.write_text(xml, encoding="utf-8")

        if sln_deps:
            dep_sec = (
                "\tProjectSection(ProjectDependencies) = postProject\n"
                + "\n".join(sln_deps)
                + "\n\tEndProjectSection\n"
            )
        else:
            dep_sec = ""
        entry = (
            f'Project("{{8BC9CEB8-8B4A-11D0-8D11-00A0C91BC942}}") = "{tname}", "{tname}.vcxproj", "{tguid}"\n'
            f"{dep_sec}EndProject"
        )
        if tgt["kind"] == "exe":
            sln_projects_exe.append(entry)
        else:
            sln_projects_other.append(entry)
        for cfg in ("Debug", "RelWithDebInfo"):
            sln_configs.append(f"\t\t{tguid}.{cfg}|x64.ActiveCfg = {cfg}|x64")
            sln_configs.append(f"\t\t{tguid}.{cfg}|x64.Build.0 = {cfg}|x64")

    sln_content = "\n".join([
        "Microsoft Visual Studio Solution File, Format Version 12.00",
        "# Visual Studio Version 17",
        *sln_projects_exe,
        *sln_projects_other,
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
