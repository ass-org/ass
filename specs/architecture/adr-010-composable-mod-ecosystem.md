# ADR-010: Composable Flecs Mod Ecosystem (3-Tier DX, White-Box Read / Contract-Mediated Write, and Extension Hooks)

- **Status**: Accepted
- **Date**: 2026-12-14
- **Related Requirements**: `REQ-TECH-013`, `REQ-TECH-014`, `REQ-FUNC-019`, `REQ-FUNC-020`, `REQ-SEC-010`

## Context

Writing native mods (`ass-mod-browser-source`, `ass-mod-projectm`, `ass-mod-shader-hotreload`, `ass-mod-skel-source`) revealed two opposing failure modes:

- **High entry friction**: modders had to manually handle undocumented Flecs conventions (`ass.meta.str32/512/1024`), Safe Mode 0-byte tag upgrades (`ecs_remove_all()`), `mod_entity` versus `source_entity` scoping, and `ctor`/`dtor`/`copy` hooks.
- **Exponential O(N^2) inter-mod conflict risk**: uncoordinated Flecs systems or direct mutations of shared host components (`AssLayer.x`, `opacity`, UI windows) create load-order-dependent bugs and flickering when multiple mods coexist.

At the same time, Flecs's `FLECS_META` reflection, queries, and relationships are ASS's core superpower for turning both vanilla features and other mods from a black box into an inspectable, live-hackable white box.

## Decision

Adopt the principle **White-Box Read, Contract-Mediated Write** structured into a **3-Tier Modding Model** in `ass-sdk`:

### The 3-Tier Modding Progression

| Tier | Target Audience | Surface Used | SDK Guarantees |
|---|---|---|---|
| **Tier 1 (Turnkey)** | ~80% of mods (sources, filters, simple tools) | Declarative C descriptors (`ass_source_type_desc_t`, `ass_filter_template_desc_t`, `@meta` HLSL) and zero-boilerplate registration macros (`ASS_SDK_DEFINE_SETTINGS(...)`) | Auto-generates `FLECS_META`, `ctor`/`dtor`/`copy`, profile attachment (`ass.profile.mods.<id>`), and Safe Mode upgrade without requiring Flecs expertise. |
| **Tier 2 (Composable and Interop)** | Creative and in-stream mods interacting with scenes, audio, viewers, and other mods | Public Flecs traits/components (`ass_ecs_traits.h`), standard relationships (`EcsChildOf`, `(AssTransformDelta, target)`, `(AssViewerTrigger, *)`), Before/After/Replace hooks, and targeted UI extension slots | Mods query any entity structurally by trait (Mod A and Mod B interoperate without knowing each other) and emit composable intentions/hooks in O(N) instead of mutating shared state directly. |
| **Tier 3 (Full Hackability)** | Power modders and rapid prototyping | Full `ecs_world_t*`, `ecs_system_init`, `ecs_observer_init`, custom pipelines | Full ECS freedom bounded by three rules: use documented public Flecs phases (`AssPhaseInput`, `AssPhaseSim`, `AssPhasePreRender`), never directly mutate private components owned by another module/mod, and respect frame `ecs_defer` boundaries. |

### Four Concrete Interoperability Guarantees

- **Official public traits header (`ass_ecs_traits.h`)**: explicitly documents all stable Flecs components, tags, and relationships that mods may query (`AssScene`, `AssLayer`, `AssTransform2D`, `AssVisibility`, `AssAudioLevel`, `AssViewerEvent`), keeping all other host ECS internals private.
- **Zero-boilerplate SDK helpers**: encapsulates `ass.meta.str*`, `FLECS_META` registration, profile scoping, and Safe Mode component upgrades inside `ass-sdk` helpers.
- **Deterministic Before / After / Replace hooks**: every vanilla or cooperative mod extension point exposes a symbolic hook ID, explicit numeric priority ordering, and automatic fallback if a `Replace` hook fails or is hot-unloaded.
- **Multi-mod non-interference E2E verification**: automated tests load multiple cooperating or competing mods simultaneously (such as source, transform-modifier, and shader-hotreload) and verify that hot-reloading one mod preserves ECS state and rendering of all others.

## Consequences and Invariants

- **Positive**: beginners get low-friction C11/HLSL authoring, creative mods compose cleanly in O(N) without load-order fragility, and power modders retain full Flecs white-box hackability.
- **Cost**: the host engine must maintain an explicit aggregator step for composable intention/delta relations and clean fallback logic for `Replace` hooks.
- **Invariant**: never add new ad-hoc undocumented Flecs meta types or require mods to copy Safe Mode or profile boilerplate; expose traits and hook points through `ass_ecs_traits.h` and `ass_sdk.h` instead.
