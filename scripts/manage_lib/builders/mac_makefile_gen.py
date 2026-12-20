# ASS (Advanced Streaming Software) - macOS Command Line Tools Makefile generator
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

"""Generate a standalone build-mac/Makefile runnable with macOS Command Line Tools (no full Xcode)."""

from __future__ import annotations
import shlex
from pathlib import Path
from typing import Any


def _q(val: str) -> str:
    return shlex.quote(val)


def _dedup(items: list[str]) -> list[str]:
    return list(dict.fromkeys(items))


def _make_id(name: str) -> str:
    return "".join(ch if ch.isalnum() else "_" for ch in name).upper()


def _out_filename(name: str, kind: str) -> str:
    if kind in ("shared_lib", "mod"):
        return f"lib{name}.dylib"
    if kind == "static_lib":
        return f"lib{name}.a"
    return name


def _make_esc(val: str) -> str:
    return val.replace(" ", "\\ ")


def generate_mac_makefile(proj_dir: Path, proj_name: str, targets: list[dict[str, Any]]) -> Path:
    """Write a concise build-mac/Makefile producing the same build-mac/build/<BUILD_TYPE>/ outputs as xcodebuild."""
    build_mac = proj_dir / "build-mac"
    build_mac.mkdir(parents=True, exist_ok=True)
    out_path = build_mac / "Makefile"

    header: list[str] = [
        f"# Auto-generated IDE-free macOS Makefile for {proj_name}",
        "BUILD_TYPE ?= Debug",
        "OUT_DIR := build/$(BUILD_TYPE)",
        "OBJ_DIR := obj-make/$(BUILD_TYPE)",
        "CC ?= clang",
        "CXX ?= clang++",
        "AR ?= ar",
        "ifeq ($(BUILD_TYPE),Debug)",
        "  OPT_FLAGS := -O0 -g",
        "else",
        "  OPT_FLAGS := -O2 -g -DNDEBUG",
        "endif",
        "ARCH_FLAGS ?= -arch arm64 -arch x86_64 -mmacosx-version-min=15.0",
        "NATIVE_ARCH_FLAGS ?= -arch $(shell uname -m) -mmacosx-version-min=15.0",
        "BASE_CFLAGS := -std=gnu11 -fno-omit-frame-pointer -MMD -MP $(OPT_FLAGS)",
        "BASE_CXXFLAGS := -std=gnu++17 -fno-omit-frame-pointer -MMD -MP $(OPT_FLAGS)",
        "BASE_OBJCFLAGS := -std=gnu11 -fobjc-arc -fno-omit-frame-pointer -MMD -MP $(OPT_FLAGS)",
        "",
    ]

    all_outputs: list[str] = []
    all_obj_vars: list[str] = []
    body: list[str] = []
    target_by_name = {t["name"]: t for t in targets}

    for tgt in targets:
        name = tgt["name"]
        prod_name = tgt.get("product_name", name)
        tid = _make_id(name)
        kind = tgt.get("kind", "exe")
        out_name = _out_filename(prod_name, kind)
        out_var = f"$(OUT_DIR)/{_make_esc(out_name)}"
        all_outputs.append(out_var)
        arch_var = "$(NATIVE_ARCH_FLAGS)" if tgt.get("native_arch_only") else "$(ARCH_FLAGS)"

        inc_list = _dedup([d if d.startswith("/") else f"../{d}" for d in tgt.get("include_dirs", [])])
        fw_dirs = _dedup([d if d.startswith("/") else f"../{d}" for d in tgt.get("framework_dirs", [])])
        defs = _dedup(tgt.get("defines", []))
        fws = _dedup(tgt.get("frameworks", []))
        lib_dirs = _dedup([d if d.startswith("/") else f"../{d}" for d in tgt.get("lib_dirs", [])])
        libs = _dedup(tgt.get("libs", []))
        extra_cflags = tgt.get("extra_cflags", [])
        extra_cxxflags = tgt.get("extra_cxxflags", [])
        extra_ld = tgt.get("extra_ldflags", [])

        common_parts = [arch_var]
        if kind in ("shared_lib", "static_lib", "mod"):
            common_parts.append("-fPIC")
        if tgt.get("visibility_hidden"):
            common_parts.append("-fvisibility=hidden")
        if defs:
            common_parts.append(f"$(DEF_{tid})")
        if inc_list:
            common_parts.append(f"$(INC_{tid})")
        if fw_dirs:
            common_parts.append(f"$(FW_DIRS_{tid})")

        body.append(f"# === Target: {name} ({kind}) ===")
        if inc_list:
            body.append(f"INC_{tid} := " + " ".join(f"-I{_q(d)}" for d in inc_list))
        if fw_dirs:
            body.append(f"FW_DIRS_{tid} := " + " ".join(f"-F{_q(d)}" for d in fw_dirs))
        if defs:
            body.append(f"DEF_{tid} := " + " ".join(f"-D{_q(d)}" for d in defs))

        c_parts = [*common_parts, *(_q(f) for f in extra_cflags)]
        cxx_parts = [*common_parts, *(_q(f) for f in extra_cxxflags)]
        body.append(f"CFLAGS_{tid} := $(BASE_CFLAGS) " + " ".join(c_parts))
        body.append(f"CXXFLAGS_{tid} := $(BASE_CXXFLAGS) " + " ".join(cxx_parts))
        body.append(f"OBJCFLAGS_{tid} := $(BASE_OBJCFLAGS) " + " ".join(c_parts))

        deps_out: list[str] = []
        ld_parts: list[str] = []
        if fw_dirs:
            ld_parts.append(f"$(FW_DIRS_{tid})")
        if lib_dirs:
            ld_parts.extend(f"-L{_q(d)}" for d in lib_dirs)
        for dep_name in tgt.get("depends_on", []):
            dep = target_by_name.get(dep_name)
            if dep:
                dep_prod = dep.get("product_name", dep["name"])
                dep_kind = dep.get("kind", "exe")
                deps_out.append(f"$(OUT_DIR)/{_make_esc(_out_filename(dep_prod, dep_kind))}")
                if dep_kind in ("shared_lib", "static_lib", "mod"):
                    ld_parts.append(f"-L$(OUT_DIR) -l{_q(dep_prod)}")
        for lib in libs:
            if lib.endswith((".a", ".dylib")) or "/" in lib:
                ld_parts.append(_q(lib))
            else:
                stem = lib[3:] if lib.startswith("lib") else lib
                ld_parts.append(f"-l{_q(stem)}")
        if fws:
            ld_parts.extend(f"-framework {_q(fw)}" for fw in fws)
        if kind in ("exe", "shared_lib", "mod"):
            for rf in ("-Wl,-rpath,@executable_path", "-Wl,-rpath,@loader_path"):
                if rf not in extra_ld:
                    ld_parts.append(rf)
        if extra_ld:
            ld_parts.extend(_q(f) for f in extra_ld)
        if kind != "static_lib":
            body.append(f"LDFLAGS_{tid} := " + " ".join(ld_parts))

        objs: list[str] = []
        compile_rules: list[str] = []
        for src in tgt.get("sources", []):
            src_rel = src if src.startswith("/") else f"../{src}"
            safe_obj = src.replace("../", "_up_/").replace("/", "__")
            obj = f"$(OBJ_DIR)/{name}/{safe_obj}.o"
            objs.append(obj)
            if src.endswith((".cpp", ".cc", ".cxx", ".mm")):
                comp, flg = "$(CXX)", f"$(CXXFLAGS_{tid})"
            elif src.endswith(".m"):
                comp, flg = "$(CC)", f"$(OBJCFLAGS_{tid})"
            else:
                comp, flg = "$(CC)", f"$(CFLAGS_{tid})"
            compile_rules.append(
                f"{obj}: {_q(src_rel)} Makefile\n"
                f"\t@mkdir -p $(dir $@)\n"
                f"\t{comp} {flg} -c $< -o $@"
            )

        body.append(f"OBJS_{tid} := " + " ".join(objs))
        all_obj_vars.append(f"$(OBJS_{tid}:.o=.d)")
        body.append("")
        body.extend(compile_rules)

        prereqs = f"$(OBJS_{tid})" + (" " + " ".join(deps_out) if deps_out else "")
        if kind == "static_lib":
            link = f'$(AR) rcs "$@" $(OBJS_{tid})'
        elif kind in ("shared_lib", "mod"):
            link = f'$(CXX) -dynamiclib {arch_var} -install_name {_q(f"@rpath/{out_name}")} $(OBJS_{tid}) $(LDFLAGS_{tid}) -o "$@"'
        else:
            link = f'$(CXX) {arch_var} $(OBJS_{tid}) $(LDFLAGS_{tid}) -o "$@"'
        body.append(f"\n{out_var}: {prereqs}\n\t@mkdir -p $(OUT_DIR)\n\t{link}\n")

    header.append(f".PHONY: all\nall: {' '.join(all_outputs)}\n")
    if all_obj_vars:
        body.append(f"-include {' '.join(all_obj_vars)}\n")
    out_path.write_text("\n".join(header + body), encoding="utf-8")
    return out_path
