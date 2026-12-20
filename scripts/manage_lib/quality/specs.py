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
import fnmatch
import logging
import re
import subprocess
from dataclasses import dataclass
from pathlib import Path

from ..core.model import AppContext
from ..core.utils import get_project_dirname

from ..core.toml_compat import tomllib

logger = logging.getLogger(__name__)


_REQ_ID_RE = re.compile(r"^REQ-(FUNC|TECH|SEC|PERF)-\d{3}$")
_REQ_REF_RE = re.compile(r"\bREQ-(?:FUNC|TECH|SEC|PERF)-\d{3}\b")

_ALLOWED_DOMAINS = {"functional", "technical", "security", "performance"}
_ALLOWED_PRIORITIES = {"P0", "P1", "P2"}
_ALLOWED_STATUSES = {"implemented", "partial", "gap", "proposed", "deprecated"}
_ALLOWED_ACTORS = {"ACT-STREAMER", "ACT-MODDER", "ACT-AUTOMATION"}
_ALLOWED_VALUES = {
    "VAL-RESILIENCE",
    "VAL-ECOSYSTEM",
    "VAL-PERFORMANCE",
    "VAL-SECURITY",
    "VAL-PORTABILITY",
    "VAL-AUTOMATION",
}
_ALLOWED_VERIF_KINDS = {
    "unit",
    "functional",
    "e2e",
    "stress",
    "fuzz",
    "static",
    "benchmark",
    "manual",
}


@dataclass(frozen=True)
class Verification:
    kind: str
    target: str
    ref: str

    def is_automated_ready(self) -> bool:
        return self.kind != "manual" and not self.ref.strip().upper().startswith("TODO")


@dataclass(frozen=True)
class Requirement:
    req_id: str
    domain: str
    title: str
    priority: str
    status: str
    actors: tuple[str, ...]
    values: tuple[str, ...]
    repos: tuple[str, ...]
    paths: tuple[str, ...]
    statement: str
    acceptance_criteria: tuple[str, ...]
    verifications: tuple[Verification, ...]
    draft_notes: str
    source_file: str


@dataclass(frozen=True)
class ImpactMatch:
    req: Requirement
    match_kind: str  # "DIRECT" or "REPO"
    matched_files: tuple[str, ...]


def load_specs(specs_dir: Path) -> tuple[list[Requirement], list[str]]:
    """Load requirements from ass/specs/requirements/*.toml."""
    req_dir = specs_dir / "requirements"
    errors: list[str] = []
    reqs: list[Requirement] = []

    if not req_dir.is_dir():
        return reqs, [f"Missing requirements directory: {req_dir}"]

    toml_files = sorted(req_dir.glob("*.toml"))
    if not toml_files:
        return reqs, [f"No .toml files found under: {req_dir}"]

    for toml_path in toml_files:
        try:
            data = tomllib.loads(toml_path.read_text(encoding="utf-8"))
        except (OSError, tomllib.TOMLDecodeError) as exc:
            errors.append(f"{toml_path.name}: failed to parse TOML ({exc})")
            continue

        if data.get("schema_version") != 1:
            errors.append(f"{toml_path.name}: expected schema_version = 1")
        domain = str(data.get("domain", ""))
        if domain not in _ALLOWED_DOMAINS:
            errors.append(f"{toml_path.name}: invalid domain '{domain}'")

        raw_reqs = data.get("req", [])
        if not isinstance(raw_reqs, list):
            errors.append(f"{toml_path.name}: 'req' must be a list of tables")
            continue

        for idx, raw in enumerate(raw_reqs):
            if not isinstance(raw, dict):
                errors.append(f"{toml_path.name}: req[{idx}] is not a table")
                continue
            verifs: list[Verification] = []
            raw_verifs = raw.get("verifications", [])
            if isinstance(raw_verifs, list):
                for v in raw_verifs:
                    if isinstance(v, dict):
                        verifs.append(
                            Verification(
                                kind=str(v.get("kind", "")),
                                target=str(v.get("target", "")),
                                ref=str(v.get("ref", "")),
                            )
                        )
                    else:
                        errors.append(f"{toml_path.name}: req[{idx}] has non-table verification")
            reqs.append(
                Requirement(
                    req_id=str(raw.get("id", "")),
                    domain=domain,
                    title=str(raw.get("title", "")),
                    priority=str(raw.get("priority", "")),
                    status=str(raw.get("status", "")),
                    actors=tuple(str(x) for x in raw.get("actors", ())),
                    values=tuple(str(x) for x in raw.get("values", ())),
                    repos=tuple(str(x) for x in raw.get("repos", ())),
                    paths=tuple(str(x) for x in raw.get("paths", ())),
                    statement=str(raw.get("statement", "")),
                    acceptance_criteria=tuple(str(x) for x in raw.get("acceptance_criteria", ())),
                    verifications=tuple(verifs),
                    draft_notes=str(raw.get("draft_notes", "")),
                    source_file=toml_path.name,
                )
            )
    return reqs, errors


def _repo_dir_for_project(workspace_dir: Path, project: str) -> Path:
    if project == "ass":
        return workspace_dir / "ass"
    if project == "www":
        return workspace_dir / "ass-www"
    return workspace_dir / get_project_dirname(project)


def _target_repos(context: AppContext, project: str) -> list[tuple[str, Path]]:
    ws = context.paths.workspace_dir
    if project == "all":
        repos: list[tuple[str, Path]] = [("ass", ws / "ass")]
        for p in context.manifest.resolve_order("all", build_only=False):
            repos.append((p.name, ws / get_project_dirname(p.name)))
        if (ws / "ass-www").is_dir():
            repos.append(("www", ws / "ass-www"))
        return [(name, path) for name, path in repos if path.is_dir()]
    if project == "ass":
        return [("ass", ws / "ass")] if (ws / "ass").is_dir() else []
    if project == "www":
        return [("www", ws / "ass-www")] if (ws / "ass-www").is_dir() else []
    repo_dir = _repo_dir_for_project(ws, project)
    return [(project, repo_dir)] if repo_dir.is_dir() else []


def _scan_dangling_req_refs(context: AppContext, known_ids: set[str]) -> list[str]:
    errors: list[str] = []
    ws = context.paths.workspace_dir
    specs_prefix = "specs/"

    for name, repo_dir in _target_repos(context, "all"):
        if not (repo_dir / ".git").exists():
            continue
        try:
            res = subprocess.run(
                ["git", "-C", str(repo_dir), "ls-files"],
                capture_output=True,
                text=True,
                check=False,
            )
        except OSError:
            continue
        if res.returncode != 0:
            continue
        for rel in res.stdout.splitlines():
            if name == "ass" and rel.startswith(specs_prefix):
                continue
            if not rel.endswith((".c", ".h", ".cpp", ".hpp", ".py", ".md", ".txt", ".toml", ".sh")):
                continue
            fpath = repo_dir / rel
            try:
                content = fpath.read_text(encoding="utf-8", errors="ignore")
            except OSError:
                continue
            for match in _REQ_REF_RE.findall(content):
                if match not in known_ids:
                    ws_rel = fpath.relative_to(ws).as_posix()
                    errors.append(f"Dangling requirement reference {match} in {ws_rel}")
    return errors


def validate_specs(reqs: list[Requirement], context: AppContext) -> tuple[list[str], list[str]]:
    """Validate requirement schemas, IDs, paths, and dangling codebase references."""
    errors: list[str] = []
    warnings: list[str] = []
    seen_ids: set[str] = set()
    valid_repos = {"ass", "www"} | set(context.manifest.projects.keys())
    ws = context.paths.workspace_dir

    for r in reqs:
        if not _REQ_ID_RE.match(r.req_id):
            errors.append(f"{r.source_file}: invalid requirement ID '{r.req_id}'")
        elif r.req_id in seen_ids:
            errors.append(f"{r.source_file}: duplicate requirement ID '{r.req_id}'")
        seen_ids.add(r.req_id)

        if r.priority not in _ALLOWED_PRIORITIES:
            errors.append(f"{r.req_id}: invalid priority '{r.priority}'")
        if r.status not in _ALLOWED_STATUSES:
            errors.append(f"{r.req_id}: invalid status '{r.status}'")
        if not r.title.strip():
            errors.append(f"{r.req_id}: missing title")
        if not r.statement.strip():
            errors.append(f"{r.req_id}: missing statement")
        if not r.acceptance_criteria:
            errors.append(f"{r.req_id}: acceptance_criteria must not be empty")

        if not r.actors:
            errors.append(f"{r.req_id}: actors must not be empty")
        for act in r.actors:
            if act not in _ALLOWED_ACTORS:
                errors.append(f"{r.req_id}: invalid actor '{act}'")

        if not r.values:
            errors.append(f"{r.req_id}: values must not be empty")
        for val in r.values:
            if val not in _ALLOWED_VALUES:
                errors.append(f"{r.req_id}: invalid value '{val}'")

        if not r.repos:
            errors.append(f"{r.req_id}: repos must not be empty")
        for repo in r.repos:
            if repo not in valid_repos:
                errors.append(f"{r.req_id}: unknown repo '{repo}'")

        for p in r.paths:
            if any(ch in p for ch in "*?["):
                continue
            if not (ws / p).exists():
                warnings.append(f"{r.req_id}: path does not exist in workspace: {p}")

        for v in r.verifications:
            if v.kind not in _ALLOWED_VERIF_KINDS:
                errors.append(f"{r.req_id}: invalid verification kind '{v.kind}'")
            if v.target and v.target not in valid_repos:
                errors.append(f"{r.req_id}: invalid verification target '{v.target}'")
            if not v.ref.strip():
                errors.append(f"{r.req_id}: verification missing 'ref'")
            elif not v.is_automated_ready():
                warnings.append(f"{r.req_id}: verification pending ({v.kind}: {v.ref})")

        if r.status == "implemented" and not any(v.is_automated_ready() for v in r.verifications):
            warnings.append(f"{r.req_id}: status is 'implemented' but has no automated verification")

    errors.extend(_scan_dangling_req_refs(context, seen_ids))
    return errors, warnings


def render_matrix(
    reqs: list[Requirement],
    errors: list[str],
    warnings: list[str],
    *,
    markdown: bool = False,
) -> str:
    """Render a summary and traceability matrix across all loaded requirements."""
    lines: list[str] = []
    total = len(reqs)
    by_status: dict[str, int] = {}
    by_domain: dict[str, int] = {}
    auto_covered = 0

    for r in reqs:
        by_status[r.status] = by_status.get(r.status, 0) + 1
        by_domain[r.domain] = by_domain.get(r.domain, 0) + 1
        if any(v.is_automated_ready() for v in r.verifications):
            auto_covered += 1

    cov_pct = (100.0 * auto_covered / total) if total else 0.0
    if markdown:
        lines.append("# ASS Requirements Traceability Matrix")
        lines.append("")
    else:
        lines.append("=== ASS Requirements Traceability Matrix ===")

    lines.append(
        f"Total: {total} | Automated verification coverage: {auto_covered}/{total} ({cov_pct:.1f}%)"
    )
    lines.append(
        "By status: " + ", ".join(f"{k}={by_status.get(k, 0)}" for k in ("implemented", "partial", "gap", "proposed", "deprecated") if by_status.get(k, 0))
    )
    lines.append(
        "By domain: " + ", ".join(f"{k}={by_domain.get(k, 0)}" for k in ("functional", "technical", "security", "performance"))
    )
    lines.append(f"Validation: {len(errors)} error(s), {len(warnings)} warning(s)")
    lines.append("")

    if markdown:
        lines.append("| ID | Prio | Status | Actors | Verifs | Title |")
        lines.append("|---|---|---|---|---|---|")
        for r in reqs:
            actors = ",".join(a.removeprefix("ACT-") for a in r.actors)
            verifs = ",".join(v.kind for v in r.verifications) or "-"
            lines.append(f"| `{r.req_id}` | {r.priority} | {r.status} | {actors} | {verifs} | {r.title} |")
    else:
        lines.append(f"{'ID':<14} {'Prio':<4} {'Status':<11} {'Actors':<22} {'Verifs':<16} Title")
        lines.append("-" * 100)
        for r in reqs:
            actors = ",".join(a.removeprefix("ACT-") for a in r.actors)
            verifs = ",".join(v.kind for v in r.verifications) or "-"
            lines.append(f"{r.req_id:<14} {r.priority:<4} {r.status:<11} {actors:<22} {verifs:<16} {r.title}")

    if errors:
        lines.append("")
        lines.append("Errors:")
        for err in errors:
            lines.append(f"  [ERR] {err}")
    if warnings:
        lines.append("")
        lines.append(f"Warnings ({len(warnings)}):")
        for warn in warnings:
            lines.append(f"  [WARN] {warn}")

    return "\n".join(lines) + "\n"


def collect_changed_files(context: AppContext, project: str, base_ref: str | None, staged: bool) -> list[str]:
    """Collect workspace-relative POSIX paths of modified files across target git repos."""
    ws = context.paths.workspace_dir
    changed: list[str] = []

    for _, repo_dir in _target_repos(context, project):
        if not (repo_dir / ".git").exists():
            continue
        rel_files: set[str] = set()
        if staged:
            cmd = ["git", "-C", str(repo_dir), "diff", "--name-only", "--cached"]
            res = subprocess.run(cmd, capture_output=True, text=True, check=False)
            if res.returncode == 0:
                rel_files.update(line.strip() for line in res.stdout.splitlines() if line.strip())
        elif base_ref and base_ref != "WORKTREE":
            cmd = ["git", "-C", str(repo_dir), "diff", "--name-only", base_ref]
            res = subprocess.run(cmd, capture_output=True, text=True, check=False)
            if res.returncode == 0:
                rel_files.update(line.strip() for line in res.stdout.splitlines() if line.strip())
        else:
            cmd = ["git", "-C", str(repo_dir), "status", "--porcelain"]
            res = subprocess.run(cmd, capture_output=True, text=True, check=False)
            if res.returncode == 0:
                for line in res.stdout.splitlines():
                    if len(line) < 4:
                        continue
                    path_part = line[3:].strip()
                    if " -> " in path_part:
                        path_part = path_part.split(" -> ", 1)[1].strip()
                    if path_part:
                        rel_files.add(path_part)

        for rel in sorted(rel_files):
            ws_rel = (repo_dir / rel).relative_to(ws).as_posix()
            changed.append(ws_rel)

    return sorted(set(changed))


def _path_matches(pattern: str, file_path: str) -> bool:
    if pattern.endswith("/"):
        return file_path.startswith(pattern)
    if any(ch in pattern for ch in "*?["):
        return fnmatch.fnmatch(file_path, pattern)
    return file_path == pattern


def _repo_for_changed_file(file_path: str) -> str:
    top = file_path.split("/", 1)[0]
    if top == "ass":
        return "ass"
    if top == "ass-www":
        return "www"
    if top.startswith("ass-"):
        return top.removeprefix("ass-")
    return top


def compute_impact(reqs: list[Requirement], changed_files: list[str]) -> list[ImpactMatch]:
    """Match changed workspace files against requirement paths and repo scopes."""
    matches: list[ImpactMatch] = []
    for r in reqs:
        direct_hits = [f for f in changed_files if any(_path_matches(p, f) for p in r.paths)]
        if direct_hits:
            matches.append(ImpactMatch(req=r, match_kind="DIRECT", matched_files=tuple(direct_hits)))
            continue
        repo_hits = [f for f in changed_files if _repo_for_changed_file(f) in r.repos]
        if repo_hits:
            matches.append(ImpactMatch(req=r, match_kind="REPO", matched_files=tuple(repo_hits)))

    matches.sort(key=lambda m: (0 if m.match_kind == "DIRECT" else 1, m.req.priority, m.req.req_id))
    return matches


def render_impact_report(
    changed_files: list[str],
    matches: list[ImpactMatch],
    *,
    ai_prompt: bool = False,
) -> str:
    """Render either a human-readable impact report or a structured AI regression-review prompt."""
    lines: list[str] = []
    if ai_prompt:
        lines.append("# AI Diff Impact & Regression Review Prompt")
        lines.append("")
        lines.append(
            "Analyze the current git diff against the impacted `ass/specs/` requirements below. "
            "For each `DIRECT` requirement (then `REPO`), state whether the changes risk degrading "
            "any actor value (`VAL-*`), acceptance criterion, or known watchpoint (`draft_notes`)."
        )
        lines.append("")
    else:
        lines.append("=== ASS Diff Impact Report ===")

    lines.append(f"Changed files ({len(changed_files)}):")
    if not changed_files:
        lines.append("  (none)")
    else:
        for f in changed_files:
            lines.append(f"  - {f}")
    lines.append("")

    if not matches:
        lines.append("No requirements impacted.")
        return "\n".join(lines) + "\n"

    actors = sorted({a for m in matches for a in m.req.actors})
    values = sorted({v for m in matches for v in m.req.values})
    lines.append(f"Impacted requirements: {len(matches)} | Actors: {', '.join(actors)} | Values: {', '.join(values)}")
    lines.append("")

    for m in matches:
        r = m.req
        lines.append(f"[{m.match_kind}] {r.req_id} ({r.priority}, {r.status}) - {r.title}")
        lines.append(f"  Actors: {', '.join(r.actors)} | Values: {', '.join(r.values)}")
        lines.append(f"  Files: {', '.join(m.matched_files[:6])}" + (" ..." if len(m.matched_files) > 6 else ""))
        lines.append(f"  Statement: {r.statement}")
        lines.append("  Acceptance criteria to verify:")
        for ac in r.acceptance_criteria:
            lines.append(f"    * {ac}")
        if r.draft_notes:
            lines.append(f"  Watchpoints: {r.draft_notes}")
        if r.verifications:
            verif_str = "; ".join(f"{v.kind}:{v.ref}" for v in r.verifications)
            lines.append(f"  Verifications: {verif_str}")
        lines.append("")

    if ai_prompt:
        lines.append("## Mandatory Review Questions")
        lines.append("1. Does this diff degrade any actor value (`VAL-RESILIENCE`, `VAL-ECOSYSTEM`, `VAL-PERFORMANCE`, "
                     "`VAL-SECURITY`, `VAL-PORTABILITY`, `VAL-AUTOMATION`)?")
        lines.append("2. Does this diff introduce a secret leak, main-thread stall, unintended CPU readback, or ABI break?")
        lines.append("3. Which listed verifications must be executed before commit/push?")

    return "\n".join(lines) + "\n"


def run_specs(context: AppContext) -> int:
    """Entrypoint for `manage.py specs`."""
    opts = context.options
    specs_dir = context.paths.workspace_dir / "ass" / "specs"
    reqs, load_errors = load_specs(specs_dir)

    do_check = bool(getattr(opts, "check", False))
    do_matrix = bool(getattr(opts, "matrix", False))
    impact_arg = getattr(opts, "impact", None)
    staged = bool(getattr(opts, "staged", False))
    ai_prompt = bool(getattr(opts, "ai_prompt", False))
    out_arg = getattr(opts, "out", None)

    if not any((do_check, do_matrix, impact_arg is not None)):
        do_check = True
        do_matrix = True

    val_errors: list[str] = []
    warnings: list[str] = []
    if do_check or do_matrix:
        val_errors, warnings = validate_specs(reqs, context)

    all_errors = load_errors + val_errors
    outputs: list[str] = []

    if do_matrix:
        outputs.append(render_matrix(reqs, all_errors, warnings, markdown=bool(out_arg)))
    elif do_check:
        outputs.append(
            f"[specs] Checked {len(reqs)} requirement(s): {len(all_errors)} error(s), {len(warnings)} warning(s).\n"
        )
        for err in all_errors:
            outputs.append(f"  [ERR] {err}\n")

    if impact_arg is not None:
        base_ref = None if impact_arg == "WORKTREE" else str(impact_arg)
        changed = collect_changed_files(context, opts.project, base_ref, staged)
        matches = compute_impact(reqs, changed)
        outputs.append(render_impact_report(changed, matches, ai_prompt=ai_prompt))

    rendered = "".join(outputs)
    if out_arg:
        out_path = Path(out_arg)
        if not out_path.is_absolute():
            out_path = context.paths.workspace_dir / out_path
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(rendered, encoding="utf-8")
        print(f"[ass] Specs report written: {out_path}")
    else:
        print(rendered, end="")

    if all_errors and (do_check or do_matrix):
        logger.error("Specs validation failed with %d error(s).", len(all_errors))
        return 1
    return 0
