# Unified Motion-Design Animation & Transition Model

Related requirements: `REQ-FUNC-005`, `REQ-FUNC-007`, `REQ-FUNC-024`, `REQ-FUNC-025`, `REQ-FUNC-027`, `REQ-FUNC-031`, `REQ-TECH-014`, `ADR-010`.

---

## 1. Design Problem (Lessons from Draft)

In the draft, scene transitions accumulated too many uncoordinated knobs (per-scene duration + per-layer easing + asymmetric per-scene in/out delays, plus mismatched easing lists between `scenes.cpp` and `transform_panel.cpp`). This made transitions hard to predict and tedious to tune.

**Goal**: Deliver **OBS Move-Transition-grade** visual fluidity as a **core feature** using a clean, motion-design-inspired model with predictable symmetry and minimal user configuration.

---

## 2. Three-Layer Motion Architecture

### Layer 1 — Symmetric Transition Presets (Zero Parameter Explosion)
* Instead of configuring independent per-scene in/out delays and per-layer easings by default, transitions are driven by **named motion presets** (e.g., *Instant*, *Snappy*, *Smooth*, *Spring*) defining:
  * A single canonical duration (e.g., `0.35 s` / `0.50 s`) and a unified easing/spring curve.
  * Symmetric enter/exit choreography (e.g., *Fade*, *Slide*, *Scale Pop*) applied consistently across scenes.
  * A single unified easing enum shared across engine, Scenes panel, Inspector, and offline NLE export (`REQ-FUNC-031`).
  * Optional per-transition-pair override (`Scene A -> Scene B`) only when explicitly requested by power users.

### Layer 2 — Shared Source-Set Morphing & Non-Flattening Groups
* Because all scenes share one source pool (`AssSourceConfig`), switching `Scene A -> Scene B` classifies every layer into 3 deterministic buckets:
  1. **Matched layers** (same `source_id` / layer identity in both scenes): smoothly interpolate `x, y, width, height, angle, pivot, crop, opacity, z_order` (continuous float) and filter enable weights.
  2. **Exiting layers** (only in `Scene A`): play the transition's symmetric exit choreography.
  3. **Entering layers** (only in `Scene B`): play the transition's symmetric enter choreography.
* **Non-flattening layer groups (`REQ-FUNC-027`)**: Linked/grouped layers transform cohesively without baking into an intermediate render texture, so individual member layers still morph cleanly across scenes.
* **Interruptible retargeting**: Triggering `Scene C` mid-transition smoothly retargets from current interpolated positions (never snapping abruptly).

### Layer 3 — Composable Modifiers & GPU Animations
* **Composable ECS Modifiers (`ADR-010`)**: Mods (audio-reactive pulse, viewer-triggered shake, ONNX auto-framing pan) emit `(AssTransformDelta, layer)` intentions combined deterministically *after* base transition interpolation—never fighting gizmos or scene transitions.
* **GPU & Text Animations**:
  * `@filter` HLSL enable/disable uses eased weight transitions (`REQ-FUNC-007`).
  * `ASS_SOURCE_TEXT` animations (ticker scroll, wave, shine sweep, typewriter, audio-reactive glow, `REQ-FUNC-025`) and compute-shader particles run on GPU synced to monotonic `UboFrameGlobals.time` (clamped on OS sleep wake-up, `REQ-FUNC-041`).
  * **Dynamic Resolution aesthetic freeze (`REQ-FUNC-024`)**: Optional stylized transition effect masking brief hardware camera mode renegotiation (e.g., *Just Chatting* 1080p ↔ *Gaming* 360p).
* **Mod Hookability (`REQ-TECH-014`)**: Expose a `Replace` / `Before` / `After` hook on the transition solver so mods can add Stinger transitions (alpha video + cut-point) without reimplementing scene state management.
