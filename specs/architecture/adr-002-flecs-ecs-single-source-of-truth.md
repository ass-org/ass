# ADR-002: Flecs 4.2 ECS as Single Source of Truth, Reflection, and Coarse UI Locks

- **Status**: Accepted
- **Date**: 2026-12-14
- **Related Requirements**: `REQ-TECH-003`, `REQ-TECH-025`, `REQ-FUNC-012`

## Context

Early drafts duplicated runtime state across ad-hoc C arrays (`mods[32]`, `filters[16]`, parallel GPU handles, and wrapper structs), causing synchronization bugs, leak-prone teardown, and opaque state that mods and debugging tools could not inspect.

ASS needs a single authoritative runtime database with runtime reflection, deterministic destruction, and coarse UI locking that never drifts out of sync with background processes.

## Decision

Adopt **Flecs 4.2** as the single source of truth for runtime and profile state:

- **Direct world ownership**:
    - `ecs_world_t*` is passed directly as SDL3's `appstate`, eliminating outer wrapper structs and parallel shadow arrays.
    - UI cached queries and transient UI state live inside a world-scoped `AssUiContext` singleton whose Flecs `dtor` finalizes all queries before world teardown.
- **Component lifecycle hooks**:
    - Every ECS component owning heap allocations or OS handles (`AssMod`, `AssModRuntime`, `AssAppInfo`, `AssUiContext`) implements Flecs `ctor`, `dtor`, and `copy` hooks.
    - Lifecycle correctness is verified under ASan and UBSan (`Flecs.ComponentCopyAndDtorHooks`).
- **Custom build and import ordering**:
    - Flecs is compiled with `FLECS_CUSTOM_BUILD` synchronized with `ass-sdk/include/third_party/flecs.h`.
    - `FLECS_UNITS` is enabled for `EcsWorldSummary` reflection in Flecs Explorer, and `FLECS_SCRIPT` plus `FLECS_SCRIPT_SHELL` enable interactive `/shell/session` inspection.
    - `world.c` imports `FlecsUnits`, `FlecsMetrics`, and `FlecsAlerts` strictly before `FlecsStats` and `FlecsRest`.
- **Coarse UI lock tags and `AssUnsaved`**:
    - World tags (`AssAppStateStreaming`, `AssAppStateRecording`, `AssAppStateTxPending`, `AssAppStateTransitioning`) lock functional UI groups instead of scattered per-button flags.
    - Transport locks clear only upon receiving IPC confirmation (`SINK_END` or `STATS`) from `ass-tx`, never optimistically on button click.
    - Modified profile, scene, layer, and source entities carry the `AssUnsaved` tag to drive the unified `Changes (N)` popup and exit confirmation modal (`Save`, `Discard`, `Restore`).

## Consequences and Invariants

- **Invariant**: Do not introduce parallel global arrays or static `ecs_query_t*` caches outside `AssUiContext` or ECS components.
- **Invariant**: Every component owning dynamic memory or handles must register `ctor`, `dtor`, and `copy` hooks.
- **Invariant**: Transport UI locks must always be driven by authoritative `ass-tx` state rather than optimistic UI toggles.
