# ADR-006: Multi-Canvas Streams (`AssVideoStream`), Shader-Only HLSL Filters, and Pixel-Space Scene Graph

- **Status**: Accepted
- **Date**: 2026-12-14
- **Related Requirements**: `REQ-FUNC-004`, `REQ-FUNC-005`, `REQ-FUNC-006`, `REQ-FUNC-007`, `REQ-TECH-029`

## Context

Modern multi-platform streaming requires outputting multiple aspect ratios (such as 16:9 desktop and 9:16 mobile) and clean ISO source feeds simultaneously, while allowing creators to author visual effects without compiling native binaries.

Storing layer transforms in normalized `[0, 1]` coordinates introduces resolution-dependent rounding jitter during UI drags, and scattering shader metadata in C code prevents rapid shader authoring.

## Decision

Standardize multi-canvas routing, Shader-Only HLSL filters, and pixel-space scene geometry:

- **Multi-format and clean-feed routing (`AssVideoStream`)**:
    - Each `AssVideoStream` defines `width`, `height`, `fps`, `feed_kind`, `feed_target`, and output node name (`ass.v.<id>`).
    - `ASS_FEED_SCENE (0)` composites a specific `AssScene` (for example `Default` 16:9 or `Mobile_9x16` 9:16) or follows the active live scene.
    - `ASS_FEED_SOURCE_CLEAN (1)` outputs a clean feed of a single `AssSourceConfig` with its Source Filters applied and no scene overlays, enabling post-production ISO recording.
    - Offscreen render targets are deduplicated per frame by `(feed_kind, feed_target, width, height)`.
- **Shader-Only HLSL filters (`data/shaders/filters/*.frag.hlsl`)**:
    - Filters are discovered from disk and reflected at runtime via `@filter` and `@meta` annotations in HLSL comments (`filter_meta.c`) and compiled via `SDL_shadercross` (`shader_compiler.c`).
    - Shaders support `#include "utils.hlsl"` and fall back automatically to `error.hlsl` on compilation errors so live output never breaks.
    - `AssFilterConfig` entities attach as children of `AssSourceConfig` (Source Filters, evaluated once per source) or `AssLayer` (Instance Filters, evaluated per layer).
    - Documentation and specs use the canonical term **Shader-Only** rather than "Code-Less" (`REQ-TECH-029`).
- **Pixel-space coordinates, continuous `z_order`, and 3-mode gizmos**:
    - `AssLayer` geometry (`x`, `y`, `width`, `height`, `pivot_x`, `pivot_y`, `crop_left`, `crop_top`, `crop_right`, `crop_bottom`) is stored in canvas pixels, snapped via `SDL_roundf` during drags, and converted to UV/NDC matrices only in the GPU renderer.
    - `z_order` is a continuous `float` (integer at rest, smoothly interpolated during geometric scene transitions).
    - The preview canvas (`gizmo_overlay.cpp`) provides a 3-mode cyclic gizmo (`GIZMO_RESIZE` 8 handles, `GIZMO_ROTATE` pivot and angle arm, `GIZMO_CROP` dashed green rectangle) that cycles on click without drag (`< 3 px`), shows live integer-pixel distance guides, and pairs with the Transform Properties inspector.

## Consequences and Invariants

- **Invariant**: Layer coordinates remain in canvas pixels; never store normalized `[0, 1]` layout coordinates in `AssLayer`.
- **Invariant**: Broken user shaders must fall back cleanly to `error.hlsl` without crashing or halting the render loop.
- **Invariant**: Use **Shader-Only** consistently across UI, specs, and documentation (`REQ-TECH-029`).
