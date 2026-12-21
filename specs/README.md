# `ass/specs/` — Single Source of Truth for Needs, Requirements & Contracts

This directory is the **centralized Single Source of Truth** for the **11 git repositories** of ASS (plus the `ass-www` showcase).  
It links **actors** and their **values** to **typed requirements (`REQ-*`)**, **technical/ABI/IPC contracts**, and **automated verifications** orchestrated by `ass/manage.py`.

---

## Directory Layout

| File / Directory | Purpose |
|---|---|
| [`actors-and-values.md`](actors-and-values.md) | Actor profiles (`ACT-*`), explicit non-actors, core values (`VAL-*`), and mapping |
| [`ux-principles-and-journeys.md`](ux-principles-and-journeys.md) | Unified philosophy, UX principles & 5 core end-to-end user journeys |
| [`design-system.md`](design-system.md) | Broadcast Operations Console design system shared by `ass-desktop` and `ass-www` |
| [`requirements/functional.toml`](requirements/functional.toml) | Functional requirements (`REQ-FUNC-*`) |
| [`requirements/technical.toml`](requirements/technical.toml) | Technical & architectural requirements (`REQ-TECH-*`) |
| [`requirements/security.toml`](requirements/security.toml) | Security & trust model requirements (`REQ-SEC-*`) |
| [`requirements/performance.toml`](requirements/performance.toml) | Performance & real-time requirements (`REQ-PERF-*`) |
| [`architecture/repo-topology.md`](architecture/repo-topology.md) | Topology of the 11 git repositories + `ass-www` and dependency graph |
| [`architecture/dso-and-abi-contracts.md`](architecture/dso-and-abi-contracts.md) | 2-DSO split (`libass-engine` / `libass-ui`), hidden visibility/PLT, `ass-sdk` ABI & extension hooks |
| [`architecture/ipc-and-shm-contracts.md`](architecture/ipc-and-shm-contracts.md) | IPC v3 `"ASTX"` protocol, audio/telemetry SHMs, multi-OS GPU transport, `ass-tx.ini` |
| [`architecture/sdk-completeness-stress-test.md`](architecture/sdk-completeness-stress-test.md) | Stress-test of `ass-sdk` completeness & friction across 16 classic mod ideas |
| [`architecture/data-model-and-project-format.md`](architecture/data-model-and-project-format.md) | Canonical Flecs ECS data model, serialization rules & disk project layout |
| [`architecture/state-machine.md`](architecture/state-machine.md) | Global multi-process lifecycle state machine & coarse UI lock matrix |
| [`architecture/animation-and-transition-model.md`](architecture/animation-and-transition-model.md) | Unified motion-design transition & animation model (`REQ-FUNC-005`) |
| [`roadmap.md`](roadmap.md) | Sequenced milestone roadmap (`M1` → `M2` → `M3` → `v1.0.0` → Post-1.0) |
| [`release-and-community.md`](release-and-community.md) | Pre-release verification gate, release runbook, static docs ecosystem, promotion & FOSS community |
| [`i18n-and-l10n.md`](i18n-and-l10n.md) | Internationalization (`i18n`/`l10n`) `.po`/`.mo` pipeline, OS locale auto-detection, font fallback & Weblate |
| [`ai-methodology.md`](ai-methodology.md) | AI-assisted development methodology, `AGENTS.md` template, and diff-impact gate |

---

## `REQ-*` ID Taxonomy

Strict format: `REQ-(FUNC|TECH|SEC|PERF)-\d{3}`

* **`REQ-FUNC-NNN`**: Actor-observable behavior (streaming, audio, scenes, mods, live-hacking, CLI/timelines, showcase).
* **`REQ-TECH-NNN`**: Structural constraints, DSO/PLT, ABI/FFI, extension hooks, IPC, multi-OS, build & orchestration.
* **`REQ-SEC-NNN`**: Secret isolation, mod trust & permissions, remote-helper auth, input/archive hardening.
* **`REQ-PERF-NNN`**: Real-time pacing, zero-copy GPU, lock-free audio, >100 µs usage-aligned wins, memory hygiene.

### Status Values

| Status | Meaning |
|---|---|
| `implemented` | Implemented and verified in the reference draft |
| `partial` | Partially present, but incomplete (missing OS, active bug, or partial coverage) |
| `gap` | Missing or stubbed in the draft (to be designed/implemented in the new iteration) |
| `proposed` | Newly proposed for the new iteration, pending design/implementation |
| `deprecated` | Obsolete, kept for historical traceability only |

---

## Quick Commands (`./manage.py specs`)

```bash
# Validate TOML schema, target repos, and detect dangling REQ-* references
ass/manage.py specs all --check

# Print the full traceability and verification coverage matrix
ass/manage.py specs all --matrix

# Analyze local working-tree changes against impacted requirements
ass/manage.py specs all --impact

# Analyze staged changes only (pre-commit) and emit an AI review prompt
ass/manage.py specs all --impact --staged --ai-prompt

# Compare against a branch/commit and export Markdown report
ass/manage.py specs all --impact origin/main --out artifacts/impact-report.md
```
