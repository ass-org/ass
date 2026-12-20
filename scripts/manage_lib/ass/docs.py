# ASS (Advanced Streaming Software) - Doxygen and MkDocs documentation builder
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
import logging
import shutil
from pathlib import Path

from ..core.toml_compat import tomllib

from ..core.model import AppContext
from ..core.utils import (
    create_zip_archive,
    download_file,
    ensure_artifact_destination,
    extract_archive,
    git_exact_tag,
    run_cmd,
)

logger = logging.getLogger(__name__)


def _convert_gfm_alerts_to_admonitions(text: str) -> str:
    """Convert GitHub-style `> [!NOTE]` blockquotes to MkDocs Material `!!! note` admonitions."""
    import re

    alert_re = re.compile(r"^([ \t]*)>[ \t]*\[!(NOTE|TIP|IMPORTANT|WARNING|CAUTION)\][ \t]*(.*)$", re.IGNORECASE)
    fence_re = re.compile(r"^[ \t]*(```|~~~)")
    lines = text.splitlines()
    out: list[str] = []
    in_fence = False
    i = 0
    while i < len(lines):
        line = lines[i]
        if fence_re.match(line):
            in_fence = not in_fence
            out.append(line)
            i += 1
            continue
        if not in_fence:
            m = alert_re.match(line)
            if m:
                indent, kind, title = m.group(1), m.group(2).lower(), m.group(3).strip()
                if out and out[-1].strip():
                    out.append("")
                if title:
                    out.append(f'{indent}!!! {kind} "{title}"')
                else:
                    out.append(f"{indent}!!! {kind}")
                i += 1
                body_prefix_re = re.compile(rf"^{re.escape(indent)}>[ \t]?(.*)$")
                while i < len(lines):
                    bm = body_prefix_re.match(lines[i])
                    if not bm:
                        break
                    body_line = bm.group(1)
                    out.append(f"{indent}    {body_line}" if body_line else "")
                    i += 1
                if i < len(lines) and lines[i].strip():
                    out.append("")
                continue
        out.append(line)
        i += 1
    return "\n".join(out) + ("\n" if text.endswith("\n") else "")


def _render_requirements_toml_to_md(toml_path: Path, title: str) -> str:
    """Render a specs/requirements/*.toml file as a searchable Markdown page."""
    with open(toml_path, "rb") as f:
        data = tomllib.load(f)
    reqs = data.get("req", [])
    lines = [f"# {title}", ""]
    if not reqs:
        lines.append("No requirements defined.")
        return "\n".join(lines) + "\n"

    lines.extend([
        "| ID | Title | Priority | Status | Repos |",
        "| --- | --- | --- | --- | --- |",
    ])
    for r in reqs:
        rid = r.get("id", "")
        rtitle = str(r.get("title", "")).replace("|", "\\|")
        prio = r.get("priority", "")
        status = r.get("status", "")
        repos = ", ".join(r.get("repos", []))
        anchor = rid.lower()
        lines.append(f"| [{rid}](#{anchor}) | {rtitle} | `{prio}` | `{status}` | `{repos}` |")
    lines.append("")

    for r in reqs:
        rid = r.get("id", "")
        rtitle = r.get("title", "")
        lines.extend([f"## {rid}", "", f"**{rtitle}**", ""])
        meta = [
            f"`priority: {r.get('priority', '')}`",
            f"`status: {r.get('status', '')}`",
        ]
        if r.get("repos"):
            meta.append(f"`repos: {', '.join(r['repos'])}`")
        if r.get("actors"):
            meta.append(f"`actors: {', '.join(r['actors'])}`")
        if r.get("values"):
            meta.append(f"`values: {', '.join(r['values'])}`")
        lines.append("- **Metadata**: " + ", ".join(meta))
        if r.get("statement"):
            lines.append(f"- **Statement**: {r['statement']}")
        if r.get("acceptance_criteria"):
            lines.append("- **Acceptance Criteria**:")
            for ac in r["acceptance_criteria"]:
                lines.append(f"  - {ac}")
        if r.get("paths"):
            lines.append("- **Paths**: " + ", ".join(f"`{p}`" for p in r["paths"]))
        if r.get("verifications"):
            lines.append("- **Verifications**:")
            for v in r["verifications"]:
                lines.append(f"  - `{v.get('kind', '')}` (`{v.get('target', '')}`): `{v.get('ref', '')}`")
        if r.get("draft_notes"):
            lines.append(f"- **Notes**: {r['draft_notes']}")
        lines.append("")
    return "\n".join(lines)


def _prepare_mkdocs_staging(ws: Path, stage_dir: Path) -> Path:
    """Assemble ass/docs + ass/specs (with GFM alerts converted and TOML rendered) into stage_dir."""
    ass_dir = ws / "ass"
    staged_docs = stage_dir / "docs"
    shutil.copytree(ass_dir / "docs", staged_docs)

    meta_dst = staged_docs / "meta"
    meta_dst.mkdir(parents=True, exist_ok=True)
    for meta_name in ("remote.example.toml", "manifest.repo.toml"):
        meta_src = ass_dir / "meta" / meta_name
        if meta_src.is_file():
            shutil.copy2(meta_src, meta_dst / meta_name)

    specs_src = ass_dir / "specs"
    specs_dst = staged_docs / "specs"
    if specs_src.is_dir():
        for md_file in specs_src.rglob("*.md"):
            rel = md_file.relative_to(specs_src)
            out_md = specs_dst / rel
            out_md.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(md_file, out_md)
        req_titles = {
            "functional": "Functional Requirements (REQ-FUNC)",
            "technical": "Technical Requirements (REQ-TECH)",
            "security": "Security Requirements (REQ-SEC)",
            "performance": "Performance Requirements (REQ-PERF)",
        }
        req_dst = specs_dst / "requirements"
        req_dst.mkdir(parents=True, exist_ok=True)
        for key, title in req_titles.items():
            toml_path = specs_src / "requirements" / f"{key}.toml"
            if toml_path.is_file():
                (req_dst / f"{key}.md").write_text(
                    _render_requirements_toml_to_md(toml_path, title),
                    encoding="utf-8",
                )

    import re

    for md_file in staged_docs.rglob("*.md"):
        raw = md_file.read_text(encoding="utf-8")
        converted = _convert_gfm_alerts_to_admonitions(raw)
        rel = md_file.relative_to(staged_docs)
        if rel.parts[:1] == ("dev-manual",):
            converted = converted.replace("../../../specs/", "../../specs/")
        if rel == Path("specs/README.md"):
            converted = re.sub(
                r"\(requirements/(functional|technical|security|performance)\.toml\)",
                r"(requirements/\1.md)",
                converted,
            )
        if converted != raw:
            md_file.write_text(converted, encoding="utf-8")

    staged_cfg = stage_dir / "mkdocs.yml"
    shutil.copy2(ass_dir / "mkdocs.yml", staged_cfg)
    return staged_cfg


def _serve_docs(mkdocs_root: Path, doxygen_root: Path, port: int = 8000) -> None:
    """Serve generated MkDocs (/docs) and Doxygen (/docs/api) sites in the foreground."""
    if not mkdocs_root.is_dir() and not doxygen_root.is_dir():
        raise FileNotFoundError(
            f"No generated docs found under {mkdocs_root.parent}. Run 'manage.py docs' first."
        )

    from http import HTTPStatus
    from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
    import socket
    from urllib.parse import urlsplit

    class _AssDocsHandler(SimpleHTTPRequestHandler):
        def _maybe_redirect_or_404(self) -> bool:
            req_path = urlsplit(self.path).path
            if req_path in ("", "/", "/docs"):
                self.send_response(HTTPStatus.FOUND)
                self.send_header("Location", "/docs/")
                self.end_headers()
                return True
            if req_path == "/docs/api":
                self.send_response(HTTPStatus.FOUND)
                self.send_header("Location", "/docs/api/")
                self.end_headers()
                return True
            if not req_path.startswith("/docs/"):
                self.send_error(HTTPStatus.NOT_FOUND, "Mounted only at /docs and /docs/api")
                return True
            return False

        def do_GET(self) -> None:
            if self._maybe_redirect_or_404():
                return
            super().do_GET()

        def do_HEAD(self) -> None:
            if self._maybe_redirect_or_404():
                return
            super().do_HEAD()

        def translate_path(self, path: str) -> str:
            req_path = urlsplit(path).path
            if req_path == "/docs/api" or req_path.startswith("/docs/api/"):
                self.directory = str(doxygen_root)
                sub_path = req_path[len("/docs/api"):] or "/"
                return super().translate_path(sub_path)
            self.directory = str(mkdocs_root)
            sub_path = req_path[len("/docs"):] or "/"
            return super().translate_path(sub_path)

    class _DualStackHTTPServer(ThreadingHTTPServer):
        address_family = socket.AF_INET6
        allow_reuse_address = True

        def server_bind(self) -> None:
            if hasattr(socket, "IPPROTO_IPV6") and hasattr(socket, "IPV6_V6ONLY"):
                try:
                    self.socket.setsockopt(socket.IPPROTO_IPV6, socket.IPV6_V6ONLY, 0)
                except OSError:
                    pass
            super().server_bind()

    with _DualStackHTTPServer(("::", port), _AssDocsHandler) as httpd:
        host = socket.getfqdn()
        print(f"Serving ASS documentation on http://{host}:{port}/docs/ (IPv4+IPv6, Ctrl+C to stop):")
        print(f"  MkDocs  (/docs/)     -> {mkdocs_root}")
        print(f"  Doxygen (/docs/api/) -> {doxygen_root}")
        try:
            httpd.serve_forever()
        except KeyboardInterrupt:
            print("\nStopped docs server.")


def _augment_mkdocs_sitemap_with_doxygen(mkdocs_root: Path, doxygen_root: Path) -> None:
    """Append generated Doxygen top-level URLs (with file mtime lastmod) to MkDocs sitemap.xml and sitemap.xml.gz."""
    sitemap_path = mkdocs_root / "sitemap.xml"
    if not sitemap_path.is_file() or not doxygen_root.is_dir():
        return

    from datetime import date
    import gzip
    import xml.etree.ElementTree as ET

    entries: list[tuple[str, str]] = []
    root_index = doxygen_root / "index.html"
    if root_index.is_file():
        lastmod = date.fromtimestamp(root_index.stat().st_mtime).isoformat()
        entries.append(("https://ass-project.org/docs/api/", lastmod))

    for sub in sorted(doxygen_root.iterdir()):
        if not sub.is_dir():
            continue
        sub_index = sub / "index.html"
        if sub_index.is_file():
            lastmod = date.fromtimestamp(sub_index.stat().st_mtime).isoformat()
            entries.append((f"https://ass-project.org/docs/api/{sub.name}/", lastmod))

    if not entries:
        return

    ns = "http://www.sitemaps.org/schemas/sitemap/0.9"
    ET.register_namespace("", ns)
    tree = ET.parse(sitemap_path)
    urlset = tree.getroot()
    existing_locs = {
        loc.text.strip()
        for loc in urlset.findall(f"{{{ns}}}url/{{{ns}}}loc")
        if loc.text
    }

    added = 0
    for url_loc, lastmod in entries:
        if url_loc in existing_locs:
            continue
        url_el = ET.SubElement(urlset, f"{{{ns}}}url")
        loc_el = ET.SubElement(url_el, f"{{{ns}}}loc")
        loc_el.text = url_loc
        lastmod_el = ET.SubElement(url_el, f"{{{ns}}}lastmod")
        lastmod_el.text = lastmod
        added += 1

    if added == 0:
        return

    ET.indent(tree, space="    ")
    xml_bytes = ET.tostring(urlset, encoding="utf-8", xml_declaration=True)
    sitemap_path.write_bytes(xml_bytes)
    with gzip.open(mkdocs_root / "sitemap.xml.gz", "wb") as gz_f:
        gz_f.write(xml_bytes)
    logger.info(f"[docs] Added {added} Doxygen API URL(s) to {sitemap_path.name} and sitemap.xml.gz")

def _format_doxygen_list(key: str, items: list[str]) -> str:
    if not items:
        return ""
    formatted_items = " ".join(f'"{item}"' for item in items)
    return f"{key} = {formatted_items}\n"

def run_docs(context: AppContext) -> None:
    """Generate Doxygen API documentation and MkDocs Material static site."""
    target = context.options.project
    valid_targets = ("all", "mkdocs", "doxygen", "sdk", "desktop", "tx")
    if target not in valid_targets:
        raise ValueError(f"Unknown docs target '{target}'. Expected one of: {', '.join(valid_targets)}")

    run_doxygen = target in ("all", "doxygen", "sdk", "desktop", "tx")
    run_mkdocs = target in ("all", "mkdocs")

    ws = context.paths.workspace_dir
    docs_root = context.paths.artifacts_dir / "docs"
    doxygen_root = docs_root / "doxygen"
    mkdocs_root = docs_root / "mkdocs"

    if getattr(context.options, "serve", False):
        _serve_docs(mkdocs_root, doxygen_root, port=8000)
        return

    generated_sections: list[tuple[str, str]] = []

    if run_doxygen:
        doxygen_bin = shutil.which("doxygen")
        if not doxygen_bin:
            raise FileNotFoundError("doxygen not found in PATH; install doxygen to generate API docs.")
        import tempfile

        docs_cfg_path = ws / "ass" / "meta" / "docs.toml"
        docs_cfg = {}
        if docs_cfg_path.is_file():
            with open(docs_cfg_path, "rb") as f:
                docs_cfg = tomllib.load(f)
        exclude_patterns: list[str] = docs_cfg.get("exclude_patterns", ["*/third_party/*"])
        exclude_line = _format_doxygen_list("EXCLUDE_PATTERNS", exclude_patterns)
        theme_cfg = docs_cfg.get("doxygen_awesome_css", {})
        dl_dir = ws / "download"
        doxy_ver = theme_cfg.get("version", "2.5.0")
        doxy_theme_dir = dl_dir / f"doxygen-awesome-css-v{doxy_ver}"
        awesome_css = doxy_theme_dir / "doxygen-awesome.css"
        sidebar_css = doxy_theme_dir / "doxygen-awesome-sidebar-only.css"
        if theme_cfg.get("download_url") and not (awesome_css.is_file() and sidebar_css.is_file()):
            archive = dl_dir / f"doxygen-awesome-css-v{doxy_ver}.tar.gz"
            download_file(theme_cfg["download_url"], archive, sha256=theme_cfg.get("sha256", ""))
            extract_archive(archive, doxy_theme_dir, strip_root=True)
        theme_lines = (
            "GENERATE_TREEVIEW = YES\n"
            "DISABLE_INDEX = NO\n"
            "FULL_SIDEBAR = NO\n"
            "HTML_COLORSTYLE = LIGHT\n"
        )
        extra_stylesheets = [str(p) for p in (awesome_css, sidebar_css) if p.is_file()]
        theme_lines += _format_doxygen_list("HTML_EXTRA_STYLESHEET", extra_stylesheets)
        specs: list[tuple[str, str, Path, list[Path]]] = [
            ("sdk", "ASS Public SDK API", doxygen_root / "sdk",
             [ws / "ass-sdk" / "include", ws / "ass-desktop" / "include", ws / "ass-sdl" / "forksdl" / "include"]),
            ("desktop", "ASS Desktop Internal API", doxygen_root / "desktop",
             [ws / "ass-desktop" / "src"]),
            ("tx", "ASS TX Internal API", doxygen_root / "tx",
             [ws / "ass-tx" / "src", ws / "ass-tx" / "platform"]),
        ]
        sdk_tag = doxygen_root / "sdk" / "ass-sdk.tag"
        from .file_classes import collect_excluded_files, load_class_patterns
        for name, title, out_dir, inputs in specs:
            if target not in ("all", "doxygen", name):
                continue
            existing = [str(p) for p in inputs if p.is_dir()]
            excluded_files: list[str] = []
            for inp in inputs:
                if not inp.is_dir():
                    continue
                proj_dir = ws / inp.relative_to(ws).parts[0]
                pats = load_class_patterns(ws, proj_dir, {"third_party", "generated"})
                excluded_files.extend(str(f) for f in collect_excluded_files(inp, pats, base_dir=proj_dir))
            per_target_exclude = _format_doxygen_list("EXCLUDE", excluded_files)
            if not existing:
                continue
            mainpage = ws / f"ass-{name}" / "docs" / "index.md"
            mainpage_lines = ""
            if mainpage.is_file():
                existing.append(str(mainpage))
                mainpage_lines = f"USE_MDFILE_AS_MAINPAGE = \"{mainpage}\"\n"
            input_line = _format_doxygen_list("INPUT", existing)
            tag_lines = ""
            if name == "sdk":
                tag_lines = f"GENERATE_TAGFILE = \"{sdk_tag}\"\n"
            elif sdk_tag.is_file():
                tag_lines = f"TAGFILES = \"{sdk_tag}=../sdk\"\n"
            if out_dir.is_dir():
                shutil.rmtree(out_dir)
            out_dir.mkdir(parents=True, exist_ok=True)
            doxyfile = (
                f"PROJECT_NAME = \"{title}\"\n"
                f"OUTPUT_DIRECTORY = \"{out_dir}\"\n"
                "HTML_OUTPUT = .\n"
                f"{input_line}\n"
                f"{mainpage_lines}"
                f"{tag_lines}"
                "RECURSIVE = YES\n"
                "FILE_PATTERNS = *.h *.hpp *.c *.cpp\n"
                "EXTRACT_ALL = YES\n"
                "EXTRACT_STATIC = YES\n"
                f"{exclude_line}"
                f"{per_target_exclude}"
                "GENERATE_HTML = YES\n"
                f"{theme_lines}"
                "GENERATE_LATEX = NO\n"
                "QUIET = YES\n"
                r'ALIASES += "thread=\par Threading:" "ownership=\par Ownership:" "threadsafety=\par Thread Safety:"'"\n"
            )
            with tempfile.NamedTemporaryFile("w", suffix=".Doxyfile", delete=False, encoding="utf-8") as tf:
                tf.write(doxyfile)
                cfg_path = Path(tf.name)
            try:
                run_cmd(ws / "ass", [doxygen_bin, str(cfg_path)])
                generated_sections.append((name, title))
                logger.info(f"[docs] Generated {title} -> {out_dir / 'index.html'}")
            finally:
                cfg_path.unlink(missing_ok=True)

        if generated_sections:
            ref_proj = context.manifest.projects.get("desktop") or next(iter(context.manifest.projects.values()))
            rev = git_exact_tag(ws / "ass") or ref_proj.rev
            links = "\n".join(
                f'    <li><a href="{name}/index.html">{title}</a></li>'
                for name, title in generated_sections
            )
            (doxygen_root / "index.html").write_text(
                f"<!DOCTYPE html>\n<html lang=\"en\">\n<head>\n"
                f"  <meta charset=\"utf-8\">\n"
                f"  <title>ASS API Documentation ({rev})</title>\n"
                f"  <style>body{{font-family:system-ui,sans-serif;max-width:720px;margin:3rem auto;padding:0 1rem;line-height:1.6}}a{{color:#0969da}}</style>\n"
                f"</head>\n<body>\n"
                f"  <h1>ASS API Documentation ({rev})</h1>\n"
                f"  <ul>\n{links}\n  </ul>\n"
                f"  <p><a href=\"/docs/\">Back to ASS Documentation (/docs/)</a></p>\n"
                f"</body>\n</html>\n",
                encoding="utf-8",
            )

    if run_mkdocs:
        mkdocs_bin = shutil.which("mkdocs")
        if not mkdocs_bin:
            raise FileNotFoundError(
                "mkdocs not found in PATH; install mkdocs and mkdocs-material (e.g. sudo apt install mkdocs mkdocs-material)."
            )
        mkdocs_cfg = ws / "ass" / "mkdocs.yml"
        if not mkdocs_cfg.is_file():
            raise FileNotFoundError(f"MkDocs configuration not found: {mkdocs_cfg}")
        import tempfile

        mkdocs_root.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix="ass-mkdocs-stage-") as stage_tmp:
            staged_cfg = _prepare_mkdocs_staging(ws, Path(stage_tmp))
            run_cmd(ws / "ass", [mkdocs_bin, "build", "-f", str(staged_cfg), "-d", str(mkdocs_root), "--clean"])
        _augment_mkdocs_sitemap_with_doxygen(mkdocs_root, doxygen_root)
        logger.info(f"[docs] Generated MkDocs site -> {mkdocs_root / 'index.html'}")

    if target == "all" and (generated_sections or run_mkdocs):
        ref_proj = context.manifest.projects.get("desktop") or next(iter(context.manifest.projects.values()))
        rev = git_exact_tag(ws / "ass") or ref_proj.rev
        artifact_name = f"ass-{rev}-docs.zip"
        out_zip = context.paths.artifacts_dir / artifact_name
        ensure_artifact_destination(out_zip, overwrite=True)
        create_zip_archive(docs_root, out_zip, include_root=False)
        print(f"ARTIFACT={artifact_name}")

