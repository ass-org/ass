# ASS (Advanced Streaming Software) - native Xcode project generator (macOS 15/26)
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

import hashlib
import logging
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)


def _xcode_id(seed: str) -> str:
    return hashlib.sha1(seed.encode("utf-8")).hexdigest()[:24].upper()


def generate_xcode_project(proj_dir: Path, proj_name: str, targets: list[dict[str, Any]]) -> Path:
    """
    Generate a minimal, deterministic build-mac/<proj_name>.xcodeproj/project.pbxproj
    from a declarative list of targets:
      [{"name": "ass", "kind": "exe"|"static_lib"|"shared_lib",
        "sources": [...], "include_dirs": [...], "frameworks": [...]}]
    """
    build_mac = proj_dir / "build-mac"
    xcodeproj = build_mac / f"{proj_name}.xcodeproj"
    xcodeproj.mkdir(parents=True, exist_ok=True)
    pbxproj = xcodeproj / "project.pbxproj"

    file_refs: list[str] = []
    build_files: list[str] = []
    target_blocks: list[str] = []
    source_phases: list[str] = []
    config_blocks: list[str] = []
    config_lists: list[str] = []
    target_ids: list[str] = []
    product_refs: list[str] = []

    proj_id = _xcode_id(f"PROJ:{proj_name}")
    main_grp_id = _xcode_id(f"GRP:main:{proj_name}")
    src_grp_id = _xcode_id(f"GRP:src:{proj_name}")
    prod_grp_id = _xcode_id(f"GRP:prod:{proj_name}")
    proj_cfg_list_id = _xcode_id(f"CFGLIST:proj:{proj_name}")
    proj_dbg_id = _xcode_id(f"CFG:proj:Debug:{proj_name}")
    proj_rel_id = _xcode_id(f"CFG:proj:RelWithDebInfo:{proj_name}")

    all_src_ids: list[str] = []

    for tgt in targets:
        tname = tgt["name"]
        kind = tgt.get("kind", "exe")
        if kind == "shared_lib":
            prod_type = "com.apple.product-type.library.dynamic"
            prod_file = f"lib{tname}.dylib"
            ft = "compiled.mach-o.dylib"
        elif kind == "static_lib":
            prod_type = "com.apple.product-type.library.static"
            prod_file = f"lib{tname}.a"
            ft = "archive.ar"
        else:
            prod_type = "com.apple.product-type.tool"
            prod_file = tname
            ft = "compiled.mach-o.executable"

        tid = _xcode_id(f"TGT:{proj_name}:{tname}")
        target_ids.append(tid)
        prod_id = _xcode_id(f"PROD:{proj_name}:{tname}")
        product_refs.append(prod_id)
        file_refs.append(
            f'\t\t{prod_id} /* {prod_file} */ = {{isa = PBXFileReference; '
            f'explicitFileType = "{ft}"; includeInIndex = 0; path = "{prod_file}"; sourceTree = BUILT_PRODUCTS_DIR; }};'
        )

        src_phase_id = _xcode_id(f"PHS:src:{proj_name}:{tname}")
        bld_ids: list[str] = []
        for src in tgt.get("sources", []):
            fid = _xcode_id(f"FILE:{proj_name}:{src}")
            if fid not in all_src_ids:
                all_src_ids.append(fid)
                file_refs.append(
                    f'\t\t{fid} /* {src} */ = {{isa = PBXFileReference; '
                    f'path = "../{src}"; sourceTree = SOURCE_ROOT; }};'
                )
            bid = _xcode_id(f"BLD:{proj_name}:{tname}:{src}")
            bld_ids.append(bid)
            build_files.append(f'\t\t{bid} /* {src} */ = {{isa = PBXBuildFile; fileRef = {fid}; }};')

        bld_list = ", ".join(bld_ids)
        source_phases.append(
            f"\t\t{src_phase_id} /* Sources */ = {{\n"
            f"\t\t\tisa = PBXSourcesBuildPhase;\n"
            f"\t\t\tbuildActionMask = 2147483647;\n"
            f"\t\t\tfiles = ({bld_list});\n"
            f"\t\t\trunOnlyForDeploymentPostprocessing = 0;\n"
            f"\t\t}};"
        )

        inc_flags = ", ".join(
            f'"{inc}"' if Path(inc).is_absolute() else f'"../{inc}"'
            for inc in tgt.get("include_dirs", [])
        )
        fw_dirs = ", ".join(f'"{d}"' for d in tgt.get("framework_dirs", []))
        fw_flags_list = []
        for fw in tgt.get("frameworks", []):
            fw_flags_list.extend([f'"-framework"', f'"{fw}"'])
        if tgt.get("frameworks"):
            fw_flags_list.append('"-Wl,-rpath,@executable_path"')
        fw_flags = ", ".join(fw_flags_list)
        t_cfg_list_id = _xcode_id(f"CFGLIST:tgt:{proj_name}:{tname}")
        t_dbg_id = _xcode_id(f"CFG:tgt:Debug:{proj_name}:{tname}")
        t_rel_id = _xcode_id(f"CFG:tgt:RelWithDebInfo:{proj_name}:{tname}")

        exec_prefix = 'lib' if kind in ("shared_lib", "static_lib") else ''
        for cid, cname, opt in ((t_dbg_id, "Debug", "0"), (t_rel_id, "RelWithDebInfo", "s")):
            config_blocks.append(
                f"\t\t{cid} /* {cname} */ = {{\n"
                f"\t\t\tisa = XCBuildConfiguration;\n"
                f"\t\t\tbuildSettings = {{\n"
                f'\t\t\t\tEXECUTABLE_PREFIX = "{exec_prefix}";\n'
                f'\t\t\t\tGCC_OPTIMIZATION_LEVEL = {opt};\n'
                f'\t\t\t\tHEADER_SEARCH_PATHS = ({inc_flags});\n'
                f'\t\t\t\tFRAMEWORK_SEARCH_PATHS = ({fw_dirs});\n'
                f'\t\t\t\tOTHER_LDFLAGS = ({fw_flags});\n'
                f'\t\t\t\tPRODUCT_NAME = "{tname}";\n'
                f"\t\t\t}};\n"
                f'\t\t\tname = "{cname}";\n'
                f"\t\t}};"
            )
        config_lists.append(
            f"\t\t{t_cfg_list_id} = {{\n"
            f"\t\t\tisa = XCConfigurationList;\n"
            f"\t\t\tbuildConfigurations = ({t_dbg_id}, {t_rel_id});\n"
            f"\t\t\tdefaultConfigurationIsVisible = 0;\n"
            f'\t\t\tdefaultConfigurationName = "Debug";\n'
            f"\t\t}};"
        )
        target_blocks.append(
            f"\t\t{tid} /* {tname} */ = {{\n"
            f"\t\t\tisa = PBXNativeTarget;\n"
            f"\t\t\tbuildConfigurationList = {t_cfg_list_id};\n"
            f"\t\t\tbuildPhases = ({src_phase_id});\n"
            f"\t\t\tbuildRules = ();\n"
            f"\t\t\tdependencies = ();\n"
            f'\t\t\tname = "{tname}";\n'
            f'\t\t\tproductName = "{tname}";\n'
            f"\t\t\tproductReference = {prod_id};\n"
            f'\t\t\tproductType = "{prod_type}";\n'
            f"\t\t}};"
        )

    for cid, cname in ((proj_dbg_id, "Debug"), (proj_rel_id, "RelWithDebInfo")):
        config_blocks.append(
            f"\t\t{cid} /* {cname} */ = {{\n"
            f"\t\t\tisa = XCBuildConfiguration;\n"
            f"\t\t\tbuildSettings = {{\n"
            f'\t\t\t\tALWAYS_SEARCH_USER_PATHS = NO;\n'
            f'\t\t\t\tCLANG_C_LANGUAGE_STANDARD = gnu11;\n'
            f'\t\t\t\tMACOSX_DEPLOYMENT_TARGET = 15.0;\n'
            f'\t\t\t\tSDKROOT = macosx;\n'
            f"\t\t\t}};\n"
            f'\t\t\tname = "{cname}";\n'
            f"\t\t}};"
        )
    config_lists.append(
        f"\t\t{proj_cfg_list_id} = {{\n"
        f"\t\t\tisa = XCConfigurationList;\n"
        f"\t\t\tbuildConfigurations = ({proj_dbg_id}, {proj_rel_id});\n"
        f"\t\t\tdefaultConfigurationIsVisible = 0;\n"
        f'\t\t\tdefaultConfigurationName = "Debug";\n'
        f"\t\t}};"
    )

    content = "\n".join([
        "// !$*UTF8*$!",
        "{",
        "\tarchiveVersion = 1;",
        "\tclasses = {};",
        "\tobjectVersion = 56;",
        "\tobjects = {",
        *build_files,
        *file_refs,
        f"\t\t{main_grp_id} = {{isa = PBXGroup; children = ({src_grp_id}, {prod_grp_id}); sourceTree = \"<group>\"; }};",
        f"\t\t{src_grp_id} = {{isa = PBXGroup; children = ({', '.join(all_src_ids)}); name = Sources; sourceTree = \"<group>\"; }};",
        f"\t\t{prod_grp_id} = {{isa = PBXGroup; children = ({', '.join(product_refs)}); name = Products; sourceTree = \"<group>\"; }};",
        *target_blocks,
        f"\t\t{proj_id} = {{isa = PBXProject; buildConfigurationList = {proj_cfg_list_id}; compatibilityVersion = \"Xcode 15.0\"; mainGroup = {main_grp_id}; productRefGroup = {prod_grp_id}; targets = ({', '.join(target_ids)}); }};",
        *source_phases,
        *config_blocks,
        *config_lists,
        "\t};",
        f"\trootObject = {proj_id};",
        "}",
        "",
    ])
    pbxproj.write_text(content, encoding="utf-8")
    logger.info(f"[{proj_name}] Generated Xcode project: {xcodeproj}")
    return xcodeproj
