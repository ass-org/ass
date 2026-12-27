# ADR Index (Architecture Decision Records)

ADRs freeze the **why** behind structural choices so developers and AI agents do not accidentally bypass key invariants.

## Architecture Decision Records

| ID | Title | Status | Linked `REQ-*` |
|---|---|---|---|
| **ADR-001** | [Thin Host (`ass`), Two-DSO Core (`libass-engine` and `libass-ui`), and C ABI Mods (`ass-sdk`)](adr-001-dso-host-and-mod-abi.md) | Accepted (updated from `libass-core`) | `REQ-TECH-001`, `REQ-TECH-002`, `REQ-TECH-007`, `REQ-FUNC-015` |
| **ADR-002** | [Flecs 4.2 ECS as Single Source of Truth, Reflection, and Coarse UI Locks](adr-002-flecs-ecs-single-source-of-truth.md) | Accepted | `REQ-TECH-003`, `REQ-TECH-025`, `REQ-FUNC-012` |
| **ADR-003** | [Out-of-Process Headless Transmitter (`ass-tx`) and Crash-Recovery Companion (`ass-tx-ui`)](adr-003-headless-transmitter-and-recovery.md) | Accepted | `REQ-FUNC-001`, `REQ-FUNC-018`, `REQ-TECH-005` |
| **ADR-004** | [Pragmatic Multi-OS GPU Video Transport via `forksdl` and Strict CFR Metadata](adr-004-pragmatic-gpu-video-transport-and-cfr.md) | Accepted (GNU/Linux zero-copy mandatory) | `REQ-TECH-006`, `REQ-PERF-002` |
| **ADR-005** | [Stream Secret Isolation (`[secrets]`, `${var}` Templates, and Zero-Log Redaction)](adr-005-stream-secret-isolation.md) | Accepted | `REQ-SEC-001`, `REQ-SEC-002`, `REQ-SEC-003`, `REQ-SEC-012` |
| **ADR-006** | [Multi-Canvas Streams (`AssVideoStream`), Shader-Only HLSL Filters, and Pixel-Space Scene Graph](adr-006-multi-canvas-shader-only-filters-and-scene-graph.md) | Accepted | `REQ-FUNC-004`, `REQ-FUNC-005`, `REQ-FUNC-006`, `REQ-FUNC-007`, `REQ-TECH-029` |
| **ADR-007** | [Portable `data/` Layout, First-Run Seeding, and Deterministic Timeline Automation](adr-007-portable-layout-seeding-and-timeline-automation.md) | Accepted | `REQ-TECH-010`, `REQ-FUNC-016`, `REQ-FUNC-017` |
| **ADR-008** | [Lock-Free Depth-1 Source Mailbox and Never-Die Capture Supervisor](adr-008-source-mailbox-and-capture-supervisor.md) | Accepted | `REQ-PERF-003`, `REQ-FUNC-009` |
| **ADR-009** | [Resilient Audio Pipeline in `ass-tx` (OS Capture, SPSC Rings, PI-ASRC, and SHM Telemetry)](adr-009-resilient-audio-pipeline.md) | Accepted | `REQ-FUNC-002`, `REQ-FUNC-003`, `REQ-PERF-004` |
| **ADR-010** | [Composable Flecs Mod Ecosystem (3-Tier DX, White-Box Read / Contract-Mediated Write, and Extension Hooks)](adr-010-composable-mod-ecosystem.md) | Accepted | `REQ-TECH-013`, `REQ-TECH-014`, `REQ-FUNC-019`, `REQ-FUNC-020`, `REQ-SEC-010` |
| **ADR-011** | [Minimal-Dependency Root Supervisor (`ass-launcher`) and Anonymous Security Handle Inheritance](adr-011-supervisor-launcher.md) | Accepted | `REQ-TECH-001`, `REQ-SEC-012`, `REQ-SEC-003`, `REQ-FUNC-001`, `REQ-FUNC-015` |
| **ADR-012** | [Dedicated Remote Helper Gateway (`ass-remote-gw`) Isolated from `ass-broker`](adr-012-remote-helper-gateway.md) | Accepted | `REQ-SEC-010`, `REQ-SEC-011`, `REQ-SEC-012` |
| **ADR-013** | [Pull-Based Flecs ECS Demand and Render Graph](adr-013-ecs-demand-and-render-graph.md) | Accepted | `REQ-TECH-003`, `REQ-TECH-007`, `REQ-FUNC-004`, `REQ-FUNC-009`, `REQ-PERF-001`, `REQ-PERF-003` |

## Template for New ADRs

```markdown
# ADR-NNN: <Short Decision Title>

- **Status**: Proposed | Accepted | Superseded by ADR-XXX
- **Date**: YYYY-MM-DD
- **Related Requirements**: REQ-XXX-NNN

## Context

What architectural problem or actor value (`VAL-*`) motivates this decision?

## Options Considered

- **Option A**: pros and cons
- **Option B**: pros and cons

## Decision

Chosen approach and rationale.

## Consequences and Invariants

- What AI agents and developers must never violate.
- Associated checks in `manage.py`.
```
