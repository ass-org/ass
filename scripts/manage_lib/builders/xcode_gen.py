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


def _q(val: str) -> str:
    escaped = val.replace("\\", "\\\\").replace('"', '\\"')
    return f'"{escaped}"'


def _q_flag(val: str) -> str:
    return _q(val.replace('"', '\\"'))


def generate_xcode_project(proj_dir: Path, proj_name: str, targets: list[dict[str, Any]]) -> Path:
    """
    Generate a deterministic build-mac/<proj_name>.xcodeproj/project.pbxproj
    from a declarative list of targets:
      {
        "name": "ass",
        "kind": "exe" | "static_lib" | "shared_lib",
        "sources": [...],
        "include_dirs": [...],
        "defines": [...],
        "frameworks": [...],
        "framework_dirs": [...],
        "lib_dirs": [...],
        "libs": [...],
        "depends_on": [...],
        "visibility_hidden": bool,
        "extra_cflags": [...],
        "extra_cxxflags": [...],
        "extra_ldflags": [...],
      }
    """
    build_mac = proj_dir / "build-mac"
    xcodeproj = build_mac / f"{proj_name}.xcodeproj"
    xcodeproj.mkdir(parents=True, exist_ok=True)
    pbxproj = xcodeproj / "project.pbxproj"

    file_refs: list[str] = []
    build_files: list[str] = []
    target_blocks: list[str] = []
    source_phases: list[str] = []
    framework_phases: list[str] = []
    shell_phases: list[str] = []
    proxy_blocks: list[str] = []
    dep_blocks: list[str] = []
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

    # Pre-compute target IDs and product file refs for intra-project dependencies
    target_meta: dict[str, tuple[str, str, str, str]] = {}
    for tgt in targets:
        tname = tgt["name"]
        prod_name = tgt.get("product_name", tname)
        kind = tgt.get("kind", "exe")
        if kind in ("shared_lib", "mod"):
            prod_file = f"lib{prod_name}.dylib"
        elif kind == "static_lib":
            prod_file = f"lib{prod_name}.a"
        else:
            prod_file = prod_name
        tid = _xcode_id(f"TGT:{proj_name}:{tname}")
        prod_id = _xcode_id(f"PROD:{proj_name}:{tname}")
        target_meta[tname] = (tid, prod_id, prod_file, kind)

    all_src_ids: list[str] = []

    for tgt in targets:
        tname = tgt["name"]
        prod_name = tgt.get("product_name", tname)
        kind = tgt.get("kind", "exe")
        if kind in ("shared_lib", "mod"):
            prod_type = "com.apple.product-type.library.dynamic"
            ft = "compiled.mach-o.dylib"
        elif kind == "static_lib":
            prod_type = "com.apple.product-type.library.static"
            ft = "archive.ar"
        else:
            prod_type = "com.apple.product-type.tool"
            ft = "compiled.mach-o.executable"

        tid, prod_id, prod_file, _ = target_meta[tname]
        target_ids.append(tid)
        product_refs.append(prod_id)
        file_refs.append(
            f'\t\t{prod_id} /* {prod_file} */ = {{isa = PBXFileReference; '
            f'explicitFileType = "{ft}"; includeInIndex = 0; path = {_q(prod_file)}; sourceTree = BUILT_PRODUCTS_DIR; }};'
        )

        src_phase_id = _xcode_id(f"PHS:src:{proj_name}:{tname}")
        bld_ids: list[str] = []
        has_objc = False
        for src in tgt.get("sources", []):
            if src.endswith((".m", ".mm")):
                has_objc = True
            fid = _xcode_id(f"FILE:{proj_name}:{src}")
            if fid not in all_src_ids:
                all_src_ids.append(fid)
                rel_src = src if Path(src).is_absolute() else f"../{src}"
                file_refs.append(
                    f'\t\t{fid} /* {src} */ = {{isa = PBXFileReference; '
                    f'path = {_q(rel_src)}; sourceTree = SOURCE_ROOT; }};'
                )
            bid = _xcode_id(f"BLD:{proj_name}:{tname}:{src}")
            bld_ids.append(bid)
            build_files.append(f'\t\t{bid} /* {src} */ = {{isa = PBXBuildFile; fileRef = {fid}; }};')

        source_phases.append(
            f"\t\t{src_phase_id} /* Sources */ = {{\n"
            f"\t\t\tisa = PBXSourcesBuildPhase;\n"
            f"\t\t\tbuildActionMask = 2147483647;\n"
            f"\t\t\tfiles = ({', '.join(bld_ids)});\n"
            f"\t\t\trunOnlyForDeploymentPostprocessing = 0;\n"
            f"\t\t}};"
        )

        # Intra-project target dependencies + linked library products phase
        tgt_dep_ids: list[str] = []
        fw_bld_ids: list[str] = []
        for dep_name in tgt.get("depends_on", []):
            if dep_name not in target_meta:
                continue
            dep_tid, dep_prod_id, dep_prod_file, dep_kind = target_meta[dep_name]
            proxy_id = _xcode_id(f"PROXY:{proj_name}:{tname}:{dep_name}")
            dep_id = _xcode_id(f"DEP:{proj_name}:{tname}:{dep_name}")
            tgt_dep_ids.append(dep_id)
            proxy_blocks.append(
                f"\t\t{proxy_id} = {{\n"
                f"\t\t\tisa = PBXContainerItemProxy;\n"
                f"\t\t\tcontainerPortal = {proj_id};\n"
                f"\t\t\tproxyType = 1;\n"
                f"\t\t\tremoteGlobalIDString = {dep_tid};\n"
                f'\t\t\tremoteInfo = "{dep_name}";\n'
                f"\t\t}};"
            )
            dep_blocks.append(
                f"\t\t{dep_id} = {{\n"
                f"\t\t\tisa = PBXTargetDependency;\n"
                f"\t\t\ttarget = {dep_tid};\n"
                f"\t\t\ttargetProxy = {proxy_id};\n"
                f"\t\t}};"
            )
            if dep_kind in ("shared_lib", "static_lib", "mod"):
                link_bid = _xcode_id(f"BLDLINK:{proj_name}:{tname}:{dep_name}")
                fw_bld_ids.append(link_bid)
                build_files.append(
                    f'\t\t{link_bid} /* {dep_prod_file} */ = {{isa = PBXBuildFile; fileRef = {dep_prod_id}; }};'
                )

        phases = [src_phase_id]
        if fw_bld_ids:
            fw_phase_id = _xcode_id(f"PHS:fw:{proj_name}:{tname}")
            phases.append(fw_phase_id)
            framework_phases.append(
                f"\t\t{fw_phase_id} /* Frameworks */ = {{\n"
                f"\t\t\tisa = PBXFrameworksBuildPhase;\n"
                f"\t\t\tbuildActionMask = 2147483647;\n"
                f"\t\t\tfiles = ({', '.join(fw_bld_ids)});\n"
                f"\t\t\trunOnlyForDeploymentPostprocessing = 0;\n"
                f"\t\t}};"
            )

        post_build_install = tgt.get("post_build_install")
        if post_build_install:
            sh_phase_id = _xcode_id(f"PHS:sh:{proj_name}:{tname}")
            phases.append(sh_phase_id)
            script_body = (
                'if [ -z "${ASS_IN_MANAGE_BUILD:-}" ] && [ -f "${SRCROOT}/../../ass/manage.py" ]; then\\n'
                f'  PATH="/opt/homebrew/bin:/usr/local/bin:${{PATH}}" python3 "${{SRCROOT}}/../../ass/manage.py" install {post_build_install}\\n'
                "fi\\n"
            )
            escaped_script = script_body.replace('"', '\\"')
            shell_phases.append(
                f"\t\t{sh_phase_id} /* Stage {tname} */ = {{\n"
                f"\t\t\tisa = PBXShellScriptBuildPhase;\n"
                f"\t\t\talwaysOutOfDate = 1;\n"
                f"\t\t\tbuildActionMask = 2147483647;\n"
                f"\t\t\tfiles = ();\n"
                f"\t\t\tinputPaths = ();\n"
                f'\t\t\tname = "Stage {tname}";\n'
                f"\t\t\toutputPaths = ();\n"
                f"\t\t\trunOnlyForDeploymentPostprocessing = 0;\n"
                f"\t\t\tshellPath = /bin/sh;\n"
                f'\t\t\tshellScript = "{escaped_script}";\n'
                f"\t\t}};"
            )

        inc_flags = ", ".join(
            _q(inc if Path(inc).is_absolute() else f"../{inc}")
            for inc in tgt.get("include_dirs", [])
        )
        fw_dirs = ", ".join(
            _q(d if Path(d).is_absolute() else f"../{d}")
            for d in tgt.get("framework_dirs", [])
        )
        lib_dirs = ", ".join(
            _q(d if Path(d).is_absolute() else f"../{d}")
            for d in tgt.get("lib_dirs", [])
        )

        ld_flags_list: list[str] = []
        for fw in tgt.get("frameworks", []):
            ld_flags_list.extend([_q("-framework"), _q(fw)])
        for lib in tgt.get("libs", []):
            if lib.endswith((".a", ".dylib")) or "/" in lib:
                ld_flags_list.append(_q(lib))
            else:
                stem = lib[3:] if lib.startswith("lib") else lib
                ld_flags_list.append(_q(f"-l{stem}"))
        extra_ld = tgt.get("extra_ldflags", [])
        if kind in ("exe", "shared_lib", "mod"):
            for rf in ("-Wl,-rpath,@executable_path", "-Wl,-rpath,@loader_path"):
                if rf not in extra_ld:
                    ld_flags_list.append(_q(rf))
        for flag in extra_ld:
            ld_flags_list.append(_q(flag))
        ld_flags = ", ".join(ld_flags_list)

        base_defines = list(tgt.get("defines", []))
        extra_cflags = ", ".join(_q_flag(f) for f in tgt.get("extra_cflags", []))
        extra_cxxflags = ", ".join(_q_flag(f) for f in tgt.get("extra_cxxflags", []))

        t_cfg_list_id = _xcode_id(f"CFGLIST:tgt:{proj_name}:{tname}")
        t_dbg_id = _xcode_id(f"CFG:tgt:Debug:{proj_name}:{tname}")
        t_rel_id = _xcode_id(f"CFG:tgt:RelWithDebInfo:{proj_name}:{tname}")

        exec_prefix = "lib" if kind in ("shared_lib", "static_lib", "mod") else ""
        for cid, cname, opt, cfg_defs in (
            (t_dbg_id, "Debug", "0", []),
            (t_rel_id, "RelWithDebInfo", "s", ["NDEBUG=1"]),
        ):
            all_defs = ", ".join([_q("$(inherited)"), *(_q(d) for d in base_defines + cfg_defs)])
            settings = [
                f'\t\t\t\tEXECUTABLE_PREFIX = "{exec_prefix}";',
                f"\t\t\t\tGCC_OPTIMIZATION_LEVEL = {opt};",
                f"\t\t\t\tGCC_PREPROCESSOR_DEFINITIONS = ({all_defs});",
                f"\t\t\t\tHEADER_SEARCH_PATHS = ({inc_flags});",
                f"\t\t\t\tFRAMEWORK_SEARCH_PATHS = ({fw_dirs});",
                f"\t\t\t\tLIBRARY_SEARCH_PATHS = ({lib_dirs});",
                f"\t\t\t\tOTHER_LDFLAGS = ({ld_flags});",
                f"\t\t\t\tPRODUCT_NAME = {_q(prod_name)};",
            ]
            if kind in ("shared_lib", "mod"):
                settings.append('\t\t\t\tDYLIB_INSTALL_NAME_BASE = "@rpath";')
            if tgt.get("native_arch_only", False):
                settings.append('\t\t\t\tARCHS = "$(NATIVE_ARCH_ACTUAL)";')
                settings.append("\t\t\t\tONLY_ACTIVE_ARCH = YES;")
            if tgt.get("visibility_hidden", False):
                settings.append("\t\t\t\tGCC_SYMBOLS_PRIVATE_EXTERN = YES;")
            if has_objc:
                settings.append("\t\t\t\tCLANG_ENABLE_OBJC_ARC = YES;")
            if extra_cflags:
                settings.append(f"\t\t\t\tOTHER_CFLAGS = ({extra_cflags});")
            if extra_cxxflags:
                settings.append(f"\t\t\t\tOTHER_CPLUSPLUSFLAGS = ({extra_cxxflags});")
            config_blocks.append(
                f"\t\t{cid} /* {cname} */ = {{\n"
                f"\t\t\tisa = XCBuildConfiguration;\n"
                f"\t\t\tbuildSettings = {{\n"
                + "\n".join(settings)
                + "\n\t\t\t};\n"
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
            f"\t\t\tbuildPhases = ({', '.join(phases)});\n"
            f"\t\t\tbuildRules = ();\n"
            f"\t\t\tdependencies = ({', '.join(tgt_dep_ids)});\n"
            f'\t\t\tname = "{tname}";\n'
            f"\t\t\tproductName = {_q(prod_name)};\n"
            f"\t\t\tproductReference = {prod_id};\n"
            f'\t\t\tproductType = "{prod_type}";\n'
            f"\t\t}};"
        )

    for cid, cname in ((proj_dbg_id, "Debug"), (proj_rel_id, "RelWithDebInfo")):
        config_blocks.append(
            f"\t\t{cid} /* {cname} */ = {{\n"
            f"\t\t\tisa = XCBuildConfiguration;\n"
            f"\t\t\tbuildSettings = {{\n"
            f"\t\t\t\tALWAYS_SEARCH_USER_PATHS = NO;\n"
            f"\t\t\t\tCLANG_C_LANGUAGE_STANDARD = gnu11;\n"
            f'\t\t\t\tCLANG_CXX_LANGUAGE_STANDARD = "c++17";\n'
            f'\t\t\t\tCLANG_CXX_LIBRARY = "libc++";\n'
            f"\t\t\t\tMACOSX_DEPLOYMENT_TARGET = 15.0;\n"
            f"\t\t\t\tSDKROOT = macosx;\n"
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
        *proxy_blocks,
        *file_refs,
        *framework_phases,
        f'\t\t{main_grp_id} = {{isa = PBXGroup; children = ({src_grp_id}, {prod_grp_id}); sourceTree = "<group>"; }};',
        f'\t\t{src_grp_id} = {{isa = PBXGroup; children = ({", ".join(all_src_ids)}); name = Sources; sourceTree = "<group>"; }};',
        f'\t\t{prod_grp_id} = {{isa = PBXGroup; children = ({", ".join(product_refs)}); name = Products; sourceTree = "<group>"; }};',
        *target_blocks,
        f'\t\t{proj_id} = {{isa = PBXProject; buildConfigurationList = {proj_cfg_list_id}; compatibilityVersion = "Xcode 15.0"; '
        f'mainGroup = {main_grp_id}; productRefGroup = {prod_grp_id}; targets = ({", ".join(target_ids)}); }};',
        *source_phases,
        *shell_phases,
        *dep_blocks,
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
