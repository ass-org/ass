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

"""SBOM collection and SPDX 2.3 JSON generation."""
from __future__ import annotations

import json
import re
import shutil
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from ..core.toml_compat import tomllib


def _detect_license_from_dir(tp_dir: Path) -> str:
    lics = sorted(p for p in tp_dir.iterdir() if p.is_file() and "license" in p.name.lower())
    if not lics:
        return "NOASSERTION"
    txt = lics[0].read_text(encoding="utf-8", errors="replace").lower()
    if "mit license" in txt or "permission is hereby granted, free of charge" in txt:
        return "MIT"
    if "unlicense" in txt or "public domain" in txt:
        return "Unlicense"
    if "isc license" in txt:
        return "ISC"
    if "apache license" in txt:
        return "Apache-2.0"
    if "affero general public license" in txt:
        return "AGPL-3.0-only"
    if "gnu general public license" in txt:
        return "GPL-3.0-only"
    if "zlib" in txt:
        return "Zlib"
    if "bsd" in txt or "redistribution and use in source and binary forms" in txt:
        return "BSD-2-Clause"
    return "NOASSERTION"


def collect_sbom(context: Any) -> dict[str, Any]:
    ws: Path = context.paths.workspace_dir
    host_os = {"linux": "linux", "steamrt": "linux", "darwin": "darwin", "win32": "windows"}.get(
        context.host.sys_platform, context.host.sys_platform
    )

    projects: list[dict[str, str]] = []
    manifest_toml = ws / "ass" / "meta" / "manifest.repo.toml"
    if manifest_toml.is_file():
        mdata = tomllib.loads(manifest_toml.read_text(encoding="utf-8"))
        for pname, pinfo in sorted(mdata.get("projects", {}).items()):
            projects.append({
                "name": pname,
                "rev": str(pinfo.get("rev", "?")),
                "license": "AGPL-3.0-only",
                "url": str(pinfo.get("url", "NOASSERTION")),
            })

    externals: list[dict[str, str]] = []
    ext_tomls = [ws / "ass" / "meta" / "externals.toml", *sorted(ws.glob("ass-*/meta/externals.toml"))]
    for ext_toml in ext_tomls:
        if not ext_toml.is_file():
            continue
        edata = tomllib.loads(ext_toml.read_text(encoding="utf-8"))
        for ename, einfo in sorted(edata.items()):
            if isinstance(einfo, dict):
                ver = einfo.get("version") or einfo.get("tag") or einfo.get("rev") or "NOASSERTION"
                os_key = "win32" if host_os == "windows" else host_os
                dl_url = einfo.get(f"{os_key}_url") or einfo.get("download_url") or "NOASSERTION"
                sha = einfo.get(f"{os_key}_sha256") or einfo.get("sha256") or ""
                externals.append({
                    "name": ename,
                    "version": str(ver),
                    "license": str(einfo.get("license", "NOASSERTION")),
                    "url": str(einfo.get("project_home", "NOASSERTION")),
                    "download_url": str(dl_url),
                    "sha256": str(sha),
                })

    third_party: list[dict[str, str]] = []
    tp_meta: dict[str, dict[str, Any]] = {}
    for tp_toml in sorted(ws.glob("ass-*/meta/third_party.toml")):
        tp_meta.update(tomllib.loads(tp_toml.read_text(encoding="utf-8")))
    for tp in sorted(ws.glob("ass-*/third_party/*")):
        if tp.is_dir():
            meta = tp_meta.get(tp.name, {})
            ver_parts = [f"{k}={meta[k]}" for k in ("version", "api", "abi", "rev") if k in meta]
            third_party.append({
                "name": tp.name,
                "path": str(tp.relative_to(ws)).replace("\\", "/"),
                "version": str(meta.get("version") or meta.get("api") or meta.get("abi") or "NOASSERTION"),
                "ver_display": ", ".join(ver_parts),
                "license": str(meta.get("license") or _detect_license_from_dir(tp)),
                "url": str(meta.get("project_home", "NOASSERTION")),
                "download_url": str(meta.get("download_url", "NOASSERTION")),
                "sha256": str(meta.get("sha256", "")),
            })

    inst_root: Path = context.paths.installs_dir
    direct_deps: dict[str, list[str]] = {}
    installed_licenses: dict[str, list[str]] = {}
    target_names = {"ass", "ass.exe", "ass-tx", "ass-tx.exe"}
    if inst_root.is_dir():
        for proj_inst in sorted(inst_root.iterdir()):
            if proj_inst.is_dir():
                lics = []
                if (proj_inst / "LICENSE").is_file():
                    lics.append("LICENSE")
                if (proj_inst / "licenses").is_dir():
                    lics.extend(f"licenses/{p.name}" for p in sorted((proj_inst / "licenses").iterdir()) if p.is_file())
                installed_licenses[proj_inst.name] = lics
        if host_os == "linux":
            readelf_bin = shutil.which("readelf")
            if readelf_bin:
                for p in sorted(inst_root.rglob("*")):
                    if not p.is_file() or p.is_symlink():
                        continue
                    if p.name in target_names or ".so" in p.name:
                        res = subprocess.run([readelf_bin, "-d", str(p)], capture_output=True, text=True, check=False)
                        if res.returncode == 0:
                            libs = sorted({
                                ln.split("[")[-1].rstrip("]")
                                for ln in res.stdout.splitlines()
                                if "(NEEDED)" in ln and "[" in ln
                            })
                            if libs:
                                direct_deps[str(p.relative_to(inst_root)).replace("\\", "/")] = libs
        elif host_os == "darwin":
            otool_bin = shutil.which("otool")
            if otool_bin:
                for p in sorted(inst_root.rglob("*")):
                    if not p.is_file() or p.is_symlink():
                        continue
                    if p.name in target_names or p.suffix == ".dylib":
                        res = subprocess.run([otool_bin, "-L", str(p)], capture_output=True, text=True, check=False)
                        if res.returncode == 0:
                            libs = sorted({
                                ln.strip().split(" (")[0]
                                for ln in res.stdout.splitlines()[1:]
                                if ln.strip()
                            })
                            if libs:
                                direct_deps[str(p.relative_to(inst_root)).replace("\\", "/")] = libs
        elif host_os == "windows":
            objdump_bin = shutil.which("llvm-objdump") or shutil.which("objdump")
            dumpbin_bin = shutil.which("dumpbin")
            for p in sorted(inst_root.rglob("*")):
                if not p.is_file() or p.suffix.lower() not in (".exe", ".dll"):
                    continue
                if dumpbin_bin:
                    res = subprocess.run([dumpbin_bin, "/dependents", str(p)], capture_output=True, text=True, check=False)
                    libs = sorted({ln.strip() for ln in res.stdout.splitlines() if ln.strip().lower().endswith(".dll")})
                elif objdump_bin:
                    res = subprocess.run([objdump_bin, "-p", str(p)], capture_output=True, text=True, check=False)
                    libs = sorted({ln.split(":", 1)[1].strip() for ln in res.stdout.splitlines() if "DLL Name:" in ln})
                else:
                    libs = []
                if libs:
                    direct_deps[str(p.relative_to(inst_root)).replace("\\", "/")] = libs

    runtime_loads: dict[str, dict[str, Any]] = {}
    ann_re = re.compile(r"ASS_SBOM_DYNLIB\s*\((.*)\)")
    kv_re = re.compile(r'(\w+)\s*=\s*(?:"([^"]*)"|([^\s,]+))')
    call_re = re.compile(r"\b(?:dlopen|SDL_LoadObject)\s*\(\s*([^,\)]+)")

    def _os_matches(os_spec: str) -> bool:
        tokens = {t.strip().lower() for t in os_spec.split("|")}
        return "all" in tokens or host_os in tokens

    def _record_ann(attrs: dict[str, str], loc: str) -> None:
        lib = attrs.get("lib", "")
        if not lib:
            return
        extra = [f"{k}={attrs[k]}" for k in ("ver", "api", "abi", "rev") if attrs.get(k)]
        meta_part = f" ({', '.join(extra)})" if extra else ""
        rsn_part = f" [{attrs['reason']}]" if attrs.get("reason") else ""
        label = f"{lib}{meta_part}{rsn_part}"
        entry = runtime_loads.setdefault(label, {"lib": lib, "ver": attrs.get("ver", ""), "reason": attrs.get("reason", ""), "locs": []})
        entry["locs"].append(loc)

    for root_rel in ("ass-desktop/src", "ass-desktop/platform", "ass-tx/src", "ass-tx/platform", "ass-sdl/forksdl/src"):
        root_dir = ws / root_rel
        if not root_dir.is_dir():
            continue
        for src in sorted(root_dir.rglob("*")):
            if src.suffix not in (".c", ".cpp", ".h", ".hpp", ".m") or not src.is_file():
                continue
            rel_str = str(src.relative_to(ws)).replace("\\", "/")
            lines = src.read_text(encoding="utf-8", errors="replace").splitlines()
            pending_ann: tuple[dict[str, str], int] | None = None
            for lineno, raw_line in enumerate(lines, 1):
                if "ASS_SBOM_DYNLIB(ignore)" in raw_line:
                    pending_ann = ({"os": "ignore"}, lineno)
                    continue
                am = ann_re.search(raw_line)
                if am:
                    if pending_ann is not None and _os_matches(pending_ann[0].get("os", "all")):
                        _record_ann(pending_ann[0], f"{rel_str}:{pending_ann[1]}")
                    attrs = {km.group(1): (km.group(2) if km.group(2) is not None else km.group(3)) for km in kv_re.finditer(am.group(1))}
                    pending_ann = (attrs, lineno)
                    continue
                code_line = raw_line.split("//", 1)[0]
                if code_line.lstrip().startswith("*"):
                    continue
                matched_call = False
                for m in call_re.finditer(code_line):
                    if code_line[:m.start()].count('"') % 2 == 1:
                        continue
                    matched_call = True
                    if pending_ann is not None:
                        attrs = pending_ann[0]
                        ann_os = attrs.get("os", "all")
                        if ann_os == "ignore" or not _os_matches(ann_os):
                            continue
                        _record_ann(attrs, f"{rel_str}:{lineno}")
                    else:
                        arg = m.group(1).strip()
                        raw_lib = arg[1:-1] if (arg.startswith('"') and arg.endswith('"') and len(arg) >= 2) else f"<dynamic: {arg}>"
                        low = raw_lib.lower()
                        if host_os != "windows" and (low.endswith(".dll") or "/d3d12/" in rel_str or "d3d12" in low or "dxgi" in low or "winpix" in low):
                            continue
                        if host_os != "linux" and (".so" in low or "/linux/" in rel_str):
                            continue
                        if host_os != "darwin" and (".dylib" in low or "/darwin/" in rel_str):
                            continue
                        entry = runtime_loads.setdefault(raw_lib, {"lib": raw_lib, "ver": "", "reason": "", "locs": []})
                        entry["locs"].append(f"{rel_str}:{lineno}")
                if not matched_call and pending_ann is not None and code_line.strip():
                    if _os_matches(pending_ann[0].get("os", "all")):
                        _record_ann(pending_ann[0], f"{rel_str}:{pending_ann[1]}")
                    pending_ann = None
                elif matched_call:
                    pending_ann = None
            if pending_ann is not None and _os_matches(pending_ann[0].get("os", "all")):
                _record_ann(pending_ann[0], f"{rel_str}:{pending_ann[1]}")

    return {
        "workspace": str(ws),
        "host_os": host_os,
        "projects": projects,
        "externals": externals,
        "third_party": third_party,
        "direct_deps": direct_deps,
        "installed_licenses": installed_licenses,
        "runtime_loads": runtime_loads,
    }


def print_sbom_summary(sbom: dict[str, Any]) -> None:
    print(f"[ass] SBOM inventory (workspace: {sbom['workspace']}, os: {sbom['host_os']})")
    for p in sbom["projects"]:
        print(f"  project: {p['name']} (rev={p['rev']}) [{p['license']}]")
    for e in sbom["externals"]:
        purl = _github_purl(e.get("url", ""), e["version"])
        purl_str = f" purl={purl}" if purl else ""
        sha_str = f" sha256={e['sha256'][:12]}..." if e.get("sha256") else ""
        print(f"  external: {e['name']} (version={e['version']}) [{e['license']}]{purl_str}{sha_str}")
    for tp in sbom["third_party"]:
        ver_str = f" ({tp['ver_display']})" if tp["ver_display"] else ""
        purl = _github_purl(tp.get("url", ""), tp["version"])
        purl_str = f" purl={purl}" if purl else ""
        sha_str = f" sha256={tp['sha256'][:12]}..." if tp.get("sha256") else ""
        print(f"  third_party: {tp['path']}{ver_str} [{tp['license']}]{purl_str}{sha_str}")
    for bin_rel, libs in sorted(sbom["direct_deps"].items()):
        print(f"  direct_deps (install/{bin_rel}): {', '.join(libs)}")
    for pname, lics in sorted(sbom.get("installed_licenses", {}).items()):
        lic_txt = f"{len(lics)} file(s)" if lics else "MISSING"
        print(f"  installed_licenses (install/{pname}): {lic_txt}")
    for label, info in sorted(sbom["runtime_loads"].items()):
        print(f"  runtime_load: {label} ({', '.join(info['locs'])})")


def _github_purl(url: str, version: str) -> str | None:
    if not url or not version or version == "NOASSERTION":
        return None
    m = re.match(r"https?://github\.com/([^/]+)/([^/#?]+)", url.strip())
    if not m:
        return None
    owner, repo = m.group(1), m.group(2).removesuffix(".git")
    return f"pkg:github/{owner}/{repo}@{version}"


def build_spdx_document(sbom: dict[str, Any], doc_name: str = "ASS") -> dict[str, Any]:
    created = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    ns = f"https://ass-project.org/spdx/{re.sub(r'[^A-Za-z0-9.-]+', '-', doc_name)}-{created}"
    ci_id = "_:creationInfo_0"
    org_id = f"{ns}/agent/ass-project"
    tool_id = f"{ns}/tool/ass-manage"
    doc_id = f"{ns}/document"
    root_id = f"{ns}/pkg/ASS-Root"

    graph: list[dict[str, Any]] = [
        {
            "type": "CreationInfo",
            "@id": ci_id,
            "specVersion": "3.0.1",
            "created": created,
            "createdBy": [org_id],
            "createdUsing": [tool_id],
        },
        {
            "type": "Organization",
            "spdxId": org_id,
            "creationInfo": ci_id,
            "name": "ASS Project",
        },
        {
            "type": "Tool",
            "spdxId": tool_id,
            "creationInfo": ci_id,
            "name": "ass-manage.py",
        },
    ]
    all_element_ids: list[str] = [org_id, tool_id, root_id]
    seen_ids: set[str] = {root_id}
    seen_lics: dict[str, str] = {}
    seen_rels: set[tuple[str, str, str]] = set()
    rel_counter = 0

    def _lic_element(lic_expr: str) -> str:
        if not lic_expr or lic_expr == "NOASSERTION":
            return ""
        if lic_expr in seen_lics:
            return seen_lics[lic_expr]
        lid = f"{ns}/lic/{re.sub(r'[^A-Za-z0-9.-]+', '-', lic_expr).strip('-')}"
        seen_lics[lic_expr] = lid
        graph.append({
            "type": "simplelicensing_LicenseExpression",
            "spdxId": lid,
            "creationInfo": ci_id,
            "simplelicensing_licenseExpression": lic_expr,
        })
        all_element_ids.append(lid)
        return lid

    def _add_rel(src_id: str, rel_type: str, dst_id: str, comment: str = "") -> None:
        nonlocal rel_counter
        key = (src_id, rel_type, dst_id)
        if key in seen_rels:
            return
        seen_rels.add(key)
        rel_counter += 1
        rid = f"{ns}/rel/{rel_counter}"
        rel: dict[str, Any] = {
            "type": "Relationship",
            "spdxId": rid,
            "creationInfo": ci_id,
            "relationshipType": rel_type,
            "from": src_id,
            "to": [dst_id],
        }
        if comment:
            rel["comment"] = comment
        graph.append(rel)
        all_element_ids.append(rid)

    def _add_pkg(
        pkg_id_raw: str,
        name: str,
        version: str,
        lic: str,
        homepage: str = "",
        download_url: str = "",
        sha256: str = "",
        purpose: str = "library",
    ) -> str:
        spdx_id = f"{ns}/pkg/{re.sub(r'[^A-Za-z0-9.-]+', '-', pkg_id_raw).strip('-')}"
        if spdx_id in seen_ids:
            return spdx_id
        seen_ids.add(spdx_id)
        pkg: dict[str, Any] = {
            "type": "software_Package",
            "spdxId": spdx_id,
            "creationInfo": ci_id,
            "name": name,
            "software_primaryPurpose": purpose,
        }
        if version and version != "NOASSERTION":
            pkg["software_packageVersion"] = version
        if homepage and homepage != "NOASSERTION":
            pkg["software_homePage"] = homepage
        if download_url and download_url != "NOASSERTION":
            pkg["software_downloadLocation"] = download_url
        if sha256:
            pkg["verifiedUsing"] = [{
                "type": "Hash",
                "algorithm": "sha256",
                "hashValue": sha256,
            }]
        purl = _github_purl(homepage, version)
        if purl:
            pkg["software_packageUrl"] = purl
        graph.append(pkg)
        all_element_ids.append(spdx_id)
        lic_id = _lic_element(lic)
        if lic_id:
            _add_rel(spdx_id, "hasDeclaredLicense", lic_id)
            _add_rel(spdx_id, "hasConcludedLicense", lic_id)
        return spdx_id

    graph.append({
        "type": "software_Package",
        "spdxId": root_id,
        "creationInfo": ci_id,
        "name": doc_name,
        "software_packageVersion": "0.5.3",
        "software_primaryPurpose": "application",
        "software_homePage": "https://ass-project.org",
        "software_downloadLocation": "https://ass-project.org",
    })
    root_lic = _lic_element("AGPL-3.0-only")
    _add_rel(root_id, "hasDeclaredLicense", root_lic)
    _add_rel(root_id, "hasConcludedLicense", root_lic)

    for p in sbom["projects"]:
        pid = _add_pkg(
            f"proj-{p['name']}",
            p["name"],
            p["rev"],
            p["license"],
            homepage="https://ass-project.org",
            purpose="application" if p["name"] in ("desktop", "tx") else "library",
        )
        _add_rel(root_id, "contains", pid)

    for e in sbom["externals"]:
        eid = _add_pkg(
            f"ext-{e['name']}",
            e["name"],
            e["version"],
            e["license"],
            homepage=e.get("url", ""),
            download_url=e.get("download_url", ""),
            sha256=e.get("sha256", ""),
            purpose="library",
        )
        _add_rel(root_id, "dependsOn", eid)

    for tp in sbom["third_party"]:
        tid = _add_pkg(
            f"tp-{tp['name']}",
            tp["name"],
            tp["version"],
            tp["license"],
            homepage=tp.get("url", ""),
            download_url=tp.get("download_url", ""),
            sha256=tp.get("sha256", ""),
            purpose="library",
        )
        _add_rel(root_id, "dependsOn", tid)

    for bin_rel, libs in sorted(sbom.get("direct_deps", {}).items()):
        bid = _add_pkg(
            f"art-{bin_rel}",
            bin_rel,
            "0.5.3",
            "",
            purpose="application" if Path(bin_rel).name in ("ass", "ass.exe", "ass-tx", "ass-tx.exe") else "library",
        )
        _add_rel(root_id, "contains", bid)
        for lib in libs:
            lid = _add_pkg(f"sys-{lib}", lib, "", "", purpose="library")
            _add_rel(bid, "hasDynamicLink", lid)

    for _, info in sorted(sbom["runtime_loads"].items()):
        did = _add_pkg(
            f"dyn-{info['lib']}",
            info["lib"],
            info.get("ver") or "",
            "",
            purpose="library",
        )
        _add_rel(root_id, "hasOptionalDependency", did, comment=info.get("reason", ""))

    graph.insert(
        2,
        {
            "type": "SpdxDocument",
            "spdxId": doc_id,
            "creationInfo": ci_id,
            "name": f"{doc_name}-SBOM",
            "profileConformance": ["core", "software", "simpleLicensing"],
            "dataLicense": _lic_element("CC0-1.0"),
            "rootElement": [root_id],
            "element": all_element_ids,
        },
    )

    return {
        "@context": "https://spdx.org/rdf/3.0.1/spdx-context.jsonld",
        "@graph": graph,
    }


def write_spdx(sbom: dict[str, Any], out_path: Path, doc_name: str = "ASS") -> Path:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    doc = build_spdx_document(sbom, doc_name=doc_name)
    out_path.write_text(json.dumps(doc, indent=2) + "\n", encoding="utf-8")
    return out_path
