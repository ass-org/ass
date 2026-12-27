# ADR-001: Thin Host (`ass`), Two-DSO Core (`libass-engine` and `libass-ui`), and C ABI Mods (`ass-sdk`)

- **Status**: Accepted (updated from legacy single-DSO `libass-core` design)
- **Date**: 2026-12-14
- **Related Requirements**: `REQ-TECH-001`, `REQ-TECH-002`, `REQ-TECH-007`, `REQ-FUNC-015`

## Context

ASS must support dynamic native mods written in C or C++ without ABI fragility across compilers or C++ standard libraries, while keeping the main executable lightweight and recoverable after a mod crash.

Early prototypes placed both the headless engine and the Dear ImGui frontend inside a single `libass-core` shared library. Separating the pure C11 runtime from the C++17 UI layer avoids leaking C++ runtime symbols into the engine and enforces a clean C ABI boundary for mods.

## Decision

Split the desktop application into a thin host binary and two dedicated shared libraries backed by a strict C ABI SDK:

- **Thin host (`ass`)**:
    - Implements SDL3 main callbacks (`SDL_AppInit`, `SDL_AppEvent`, `SDL_AppIterate`, `SDL_AppQuit`) and parses CLI flags into `ass_host_config_t`.
    - Installs early process hooks (`early_alloc`, `early_crash`, `early_log`) and delegates all runtime execution to the engine and UI libraries.
- **Pure C11 engine (`libass-engine`)**:
    - Houses the Flecs 4.2 ECS world, `forksdl` (`FSDL_GPU`) rendering pipeline, `SDL_shadercross` runtime HLSL compiler, profile persistence, and runtime services.
    - Contains zero C++ code and zero `libstdc++` or `libc++` dependency.
- **C++17 UI (`libass-ui`)**:
    - Houses Dear ImGui, Dear Bindings C API (`cImGui_*`), docking layout, modals, and canvas gizmos.
    - Links C++ internally with hidden symbols (`-fvisibility=hidden`) and zero exported `libstdc++` runtime ABI dependency across the mod boundary.
- **Symbol visibility and export filtering**:
    - All internal symbols are hidden by default using version scripts on GNU/Linux (`*.map`), module definition files on Windows (`*.def`), and exported symbol lists on macOS.
    - Only `ass_host_*`, public SDK helpers (`ass_sdk.h`, `ass_ecs_traits.h`), Flecs C APIs, and Dear Bindings widget functions (`cImGui_*`) are exported.
    - Host-only ImGui lifecycle symbols (`ImGui_NewFrame`, `ImGui_Render`, `ImFontAtlas_*`, `cImGui_Impl*`) are stripped at link time.
- **Shadow-copy hot-reloading and Safe Mode**:
    - `mod_loader.c` watches `mods/` via `dmon.h` and stages each binary into `cache/mods_shadow/gen<N>_<modname>` on a background thread before calling `SDL_LoadObject()`, avoiding write locks on Windows and GNU/Linux during rebuilds.
    - Mod state lives in Flecs ECS components (`ctx->ecs_world`), allowing hot-reload to swap code pointers at a frame boundary while preserving live data.
    - When `early_crash` leaves a crash marker, `ass` starts in **Safe Mode** with native mods disabled and prompts the user to review mods before resuming any surviving `ass-tx` stream.
- **macOS Hardened Runtime**:
    - `ASS.app` sets `com.apple.security.cs.disable-library-validation` in `entitlements.plist` so `ass-desktop` can load ad-hoc signed community `.dylib` mods without requiring an Apple Developer certificate.
    - Secret-bearing processes (`ass-broker`, `ass-tx`, `ass-companion-ui`) do not enable this entitlement (see [ADR-011](adr-011-supervisor-launcher.md)).

## Consequences and Invariants

- **Invariant**: `libass-engine` must remain pure C11 with no C++ headers or runtime linkage.
- **Invariant**: Public symbols exported for mods must pass `manage.py lint all --abi` with zero leaked internal symbols.
- **Invariant**: Native mods must never be loaded directly from `mods/` without shadow-copy staging and explicit user approval (`REQ-SEC-004`).
