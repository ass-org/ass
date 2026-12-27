# ADR-013: Pull-Based Flecs ECS Demand and Render Graph

- **Status**: Accepted
- **Date**: 2026-12-27
- **Related Requirements**: `REQ-TECH-003`, `REQ-TECH-007`, `REQ-FUNC-004`, `REQ-FUNC-009`, `REQ-PERF-001`, `REQ-PERF-003`

## Context

Source liveness evaluation and render-target scheduling in `ass-desktop` evolved organically around string-keyed lookups and fragmented special cases:

- `ren_update_source_textures()` invoked `ass_renderer_is_source_active_now()` for every `AssSourceConfig` on every frame (60 FPS), executing nested `ecs_each_id()` loops and `SDL_strcmp()` scans (`O(Sources * (Scenes + Layers * Streams * Layouts + Projectors))`) with zero cached `ecs_query_t` queries.
- Graph edges (`AssLayer.source_name`, `AssLayerLayout.stream_id`, `AssVideoStream.feed_target`) were stored as `char[64]` strings instead of native Flecs relationships.
- Demand came from six disconnected mechanisms: active or transitioning scenes, `is_layer_visible_on_any_output()`, clean-feed `AssVideoStream` entities, a static C++ array `s_projectors[8]` hidden in `libass-ui` queried back through `AssUiCallbacks`, `sources_probe_until_ms`, and `scene_probe_until_ms`.
- `ren_render_all_targets()` independently computed which render targets to render, duplicating graph traversal and risking divergence between woken sources and rendered outputs.

As ASS expands toward multi-canvas streaming, nested scenes, output projectors, and external consumer mods (such as NDI or virtual cameras), source activation and render-pass scheduling must share one unified, cache-friendly Flecs dependency graph.

## Options Considered

- **Option A: Local query caching only**
    - Pros: Minimal diff and zero profile schema change.
    - Cons: Keeps six ad-hoc demand paths, preserves string-based graph joins and the UI-to-engine projector callback hack, and leaves source activation decoupled from render-target scheduling.
- **Option B: Runtime Flecs relationships alongside persisted string IDs (`profile.json` v2)**
    - Pros: Zero profile migration cost and tolerates missing targets via retained string names.
    - Cons: Maintains two sources of truth (`source_name` strings plus Flecs pairs) requiring bi-directional synchronization on every rename or delete.
- **Option C: Unified pull-based Demand and Render Graph with pure Flecs relationships (`profile.json` v3 + automatic v2 migration)**
    - Pros: Single source of truth in Flecs, native `OnDeleteTarget` lifecycle semantics, O(1) cached evaluation via observer-driven dirty tracking, first-class ECS consumer entities visible in Flecs REST and Explorer, recursive DAG support for nested scenes, and public SDK consumer hooks.
    - Cons: Requires a schema v2 to v3 auto-migration path in `profile_io.c` and updating default profile fixtures.

## Decision

Adopt **Option C**: unify source activation and render-target scheduling around a single pull-based, observer-driven Flecs ECS Demand and Render Graph.

### Pure Flecs Graph Schema (Profile v3)

Replace duplicated string foreign keys on profile graph edges with native Flecs relationships serialized directly in `profile.json`:

| Relation Pair | Attached To | Target Entity | `OnDeleteTarget` Policy |
|---|---|---|---|
| `(AssUsesSource, target_ent)` | `AssLayer` | `AssSourceConfig` entity or nested `AssScene` entity | `EcsRemove` (layer stays in scene and displays missing-source fallback) |
| `(AssForStream, stream_ent)` | `AssLayerLayout` | `AssVideoStream` entity | `EcsDelete` (orphan per-stream layouts are automatically collected when a stream is deleted) |
| `(AssTargets, target_ent)` | `AssVideoStream` | Specific `AssScene` or `AssSourceConfig` entity (absent pair means dynamic LIVE scene) | `EcsRemove` |

Profile loading in `ass-desktop/src/engine/base/profile_io.c` performs transparent in-memory migration from schema v2 (`source_name`, `scene_name`, `stream_id`, `feed_target`) to schema v3 Flecs pairs on load, and saves canonical v3 JSON afterward.

### First-Class ECS Consumers and Public SDK API

All consumers live as first-class runtime Flecs entities outside the `ass.profile` persistence scope (never written to `profile.json`, yet inspectable through Flecs REST and Explorer):

- `AssVideoStream`: active consumer when `enabled` is true or `ass-tx` reports an active sink (`ass_tx_client_is_sink_active`).
- `AssProjector`: replaces the static `s_projectors[8]` array in `libass-ui` and removes `AssUiCallbacks::projector_is_source_active`. Carries `(AssTargets, source_or_stream_ent)`.
- `AssViewportConsumer`: represents visible UI preview viewports (Scenes preview canvas, Live confidence monitors, Sources Wall). Active only while the main window is visible and not minimized. In the Scenes workspace, the viewport always consumes the LIVE scene when visible; a non-LIVE scene selected for editing remains inactive by default and is consumed only while an explicit 15-second probe is active.
- `AssProbeDemand`: TTL-based runtime demand entity replacing `sources_probe_until_ms` and `scene_probe_until_ms`.
- **Public Mod SDK (`ass-sdk`)**: expose `ass_demand_create()` and `ass_demand_destroy()` (accompanied by an `ASS_SDK_ABI_VERSION` bump and `.def`/`.map` export updates) so external mods (such as future NDI or virtual-camera outputs) can declare pull-based consumers on any source, scene, or stream.

### Pull-Based Semantics, Hybrid Evaluation, and Hysteresis

```mermaid
flowchart TD
    C["ECS Consumers (AssVideoStream, AssProjector, AssViewportConsumer, AssProbeDemand, Mod Demand)"] --> G["Demand and Render DAG Evaluator (Dirty-Flag + Cached ecs_query_t)"]
    G --> RT["Scheduled Render Targets and Filter Stacks"]
    G --> SL["Source Liveness State (LIVE / HOT_STANDBY / INACTIVE)"]
    SL --> SW["Staggered Wakeup (max 1/frame on global probe)"]
    SL --> HY["Deactivation Grace Period (~1s hysteresis)"]
```

- **Strictly pull-based**: a source is `LIVE` if and only if at least one active consumer reaches it through the evaluated DAG (visible layer with `opacity > 0` and non-hidden layout on the consumed stream, direct source target, or active probe). When the main window is minimized with no active stream, projector, or mod demand, sources transition cleanly to `HOT_STANDBY` (if `Warm`) or `INACTIVE` (if `Stop`).
- **Observer-driven dirty flag**: Flecs observers (`EcsOnAdd`, `EcsOnRemove`, `EcsOnSet`) on `AssScene`, `AssLayer`, `AssLayerLayout`, `AssVideoStream`, `AssProjector`, `AssViewportConsumer`, `AssProbeDemand`, `AssUsesSource`, `AssForStream`, `AssTargets`, and scene transitions set `demand_graph_dirty = true`.
- **At most one evaluation per frame**: the renderer evaluates the graph once per frame only when `demand_graph_dirty` is true or a probe/hysteresis deadline expires, using pre-initialized cached `ecs_query_t` handles and recursive DFS with explicit cycle detection so nested scenes (`Scene -> Layer -> Scene -> Layer -> Source`) are supported safely.
- **Wakeup and teardown discipline**:
    - Preserve staggered wakeup (at most one newly woken dormant source per frame during global probes) to avoid single-frame allocation hitches.
    - Apply a configurable deactivation grace period (default approximately 1.0 s) before transitioning a source from `LIVE` to `INACTIVE` so brief UI clicks, rapid scene toggles, or window minimize/restore events do not tear down and respawn cameras or out-of-process mod hosts. Explicit application shutdown and explicit user-initiated stop bypass hysteresis immediately.

## Consequences and Invariants

- **Single evaluation path**: renderer source activation and render-target execution must both consume the output of the unified Demand and Render Graph. Adding a new consumer type (UI panel, projector, mod output) requires only creating an ECS consumer entity, never patching `resources.c` or `iterate.c`.
- **No per-frame string joins**: hot render loops must not scan entities with `SDL_strcmp()` over source IDs, scene names, or stream IDs.
- **Cycle safety**: any nested-scene cycle detected during DAG traversal must terminate safely without infinite recursion and log a diagnostic warning.
- **Schema backward compatibility**: `profile_io.c` must keep loading existing v2 `profile.json` files cleanly and migrate them in memory to v3 relationships, covered by unit tests in `ass-desktop/tests/unit/test_unit.c`.
- **SDK ABI discipline**: exposing `ass_demand_create()` and `ass_demand_destroy()` must bump `ASS_SDK_ABI_VERSION`, update symbol export maps, and pass `manage.py lint all --abi`.
