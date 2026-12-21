# AI-Assisted Development Methodology (11 Repos + `manage.py`)

This methodology prevents organic architectural drift while preserving high iteration speed with AI agents across 11 git repositories.

---

## 1. The 4-Step Loop: Spec → Contracts → Vertical Slice → Verification

```mermaid
flowchart LR
    S["1. Spec (ass/specs/)\nREQ-* + Actor + Criteria"] --> C["2. Frozen Contracts\nC Headers / IPC / ECS / ADRs"]
    C --> V["3. Vertical Slice\nCode + Tests linked to REQ-*"]
    V --> G["4. Impact Gate\nmanage.py specs --impact + tests"]
    G -->|"Regression or gap"| S
```

1. **Never code a feature before its `REQ-*`**:
   * Add or update the requirement in `ass/specs/requirements/*.toml` with `actors`, `values`, `paths`, `acceptance_criteria`, and `verifications`.
2. **Contract-First across repositories**:
   * Before implementing in `ass-desktop`, `ass-tx`, or `ass-mod-*`, freeze C headers (`ass-sdk/include/`), IPC protocol (`ass_tx_protocol.h`), and `FLECS_META` components first.
   * Record structural choices (zero-copy policy, DSO visibility, secret isolation, hook ordering) as short **ADRs** in `ass/specs/architecture/adr-index.md` so AI agents do not bypass them later.
3. **Vertical slice + immediate verification**:
   * Every implementation links its `REQ-*` to an automated test or timeline (`test_unit.c`, `test_tx_sim.c`, `tXX_*.txt`, etc.).
4. **Pre-commit / pre-push impact gate**:
   * Run `./manage.py specs all --impact --staged --ai-prompt` to inspect which `REQ-*` and actor values (`VAL-*`) are affected by the diff.

---

## 2. Keeping `AGENTS.md` Concise Across All 11 Repos

In the new iteration (`/mnt/ass/bs/`), keep each repository's `AGENTS.md` **short and prescriptive** (do not duplicate full history):
* Point directly to `../ass/specs/README.md` and list the repo's critical `REQ-*` IDs.
* Explicitly forbid changing an ABI/IPC contract or violating a `VAL-*` invariant without updating `ass/specs/` and passing `./manage.py specs all --check`.
* List the exact local and remote (`remote.py`) verification commands.

### Ready-to-Copy `AGENTS.md` Template

```markdown
# AGENTS.md — <repo-name>

## Source of Truth & Requirements
- Central specs: `../ass/specs/README.md`
- Critical requirements for this repo: `REQ-TECH-001`, `REQ-SEC-001`, ...
- Any API/ABI/IPC or user-facing behavior change must update `../ass/specs/requirements/*.toml` and pass `python3 ../ass/manage.py specs all --check`.

## Non-Negotiable Invariants
- <List 3-5 repo-specific invariants, e.g. pure C11, hidden visibility, zero secret logging, 16 ms budget>

## Pre-Commit / Pre-Push Verification
1. `python3 ../ass/manage.py specs <project> --impact --staged --ai-prompt`
2. `python3 ../ass/manage.py lint <project> --licenses --vulture`
3. `python3 ../ass/manage.py test <project> --without-gpu` (and `remote.py` for Windows/macOS/GPU)
```

---

## 3. Periodic Verification & AI Diff-Impact Analysis

### Periodic Health Check
```bash
# 1. Validate requirement graph and test coverage
./manage.py specs all --check --matrix

# 2. Run local and multi-OS remote suites
./manage.py test all --without-gpu
./remote.py all verify --parallel
```

### Diff-Impact Regression Gate (Before Commit / Push)
```bash
# Generates exact impacted REQ-* context + structured AI review prompt
./manage.py specs all --impact --staged --ai-prompt
```

The AI reviewer receives:
1. All modified files across the 11 repositories.
2. Impacted `REQ-*` specs (`DIRECT` path matches first, then `REPO` matches) with `VAL-*` and `ACT-*`.
3. `acceptance_criteria` and `draft_notes` (known pitfalls) to verify.
4. Explicit regression checks: *does this diff degrade crash survival, zero-copy/16 ms budget, secret isolation, ABI stability, or test determinism?*
