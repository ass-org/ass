# Model-Grouped Execution Plans for `gaps-and-questions.md`

This roadmap partitions all **41 tracked items** in `ass/specs/gaps-and-questions.md` (items `#1` through `#24` plus Batch 5 UI/App audit `#1` through `#17`) into **6 execution plans** grouped by optimal **Antigravity Model and Thinking Effort**, with an explicit **`manage_lib` and `/mnt/ass/bs` release checkpoint** analysis.

```mermaid
flowchart TD
    P2AC["Plan 2A + 2C: Neon High\nSDK Stubs & Mod targets.toml"]
    BS["/mnt/ass/bs Checkpoint\nBackport & Release"]
    P6["Plan 6: Helium Medium\nCLI & Hygiene Sweep"]
    P1AB["Plan 1A + 1B: Carbon High\nSecurity, Lifetime & i18n"]
    P3A["Plan 3A: Neon High\nass-tx Audio & VU SHM"]
    P4["Plan 4: Orchestrator Neon\nUI Vectors & Scene Editor"]
    P3BC["Plan 3B + 3C: Orchestrator Neon\nMulti-OS Video & Audio"]
    P2B["Plan 2B: Carbon High\nHooks & Viewer Events"]
    P1C["Plan 1C: Carbon High/XHigh\nlauncher, broker & remote-gw"]
    P5["Plan 5: Orchestrator Neon\nText, Capture & Wizard"]

    P2AC --> BS
    P6 --> P1AB
    P1AB --> P4
    P1AB --> P1C
    P2AC --> P2B
    P3A --> P3BC
    P4 --> P5
    P2B --> P5
```

## Overview Matrix and `manage_lib` Impact

| Plan | Model and Effort | `manage_lib` / `/mnt/ass/bs` Impact | Covered Items (`gaps-and-questions.md`) |
| --- | --- | --- | --- |
| **Plan 2A + 2C** *(Build System and SDK Spine)* | **`Gemini Neon (High)`** or **`Orchestrator (Neon)`** | **HIGH (Primary Checkpoint)**: extends `manage_lib/builders/` (`load_targets`, `msbuild_gen`, `xcode_gen`, `mac_makefile_gen`, `read_targets_toml`, `mods.py`) to `type = "mod"`, aligns `lint.py --abi`, and migrates `/mnt/ass/bs/ass-sdk/include` to 3 subdirs (`ass/`, `tx/`, `third_party/`) | `#12`, `#15` *(build system)*, `#24` *(`/mnt/ass/bs/ass-sdk` layout)* |
| **Plan 6** *(Fast Hygiene Sweep)* | **`Gemini Helium (Medium)`** | **OPTIONAL / TINY**: zero impact unless adding optional `manage.py debug [--renderdoc]` action (`manage.py`, `manage.py.bash`) | `B5 #11`, `B5 #15`, `B5 #16` *(docs)*, `B5 #17` *(WIP gate)*, `#24` *(discard log spam, `manage.py debug`)* |
| **Plan 1A + 1B** *(Immediate Security and Lifetime)* | **`Gemini Carbon (High)`** | **NONE** (pure C/C++ changes inside `ass-tx` and `ass-desktop`) | `#1`, `#2`, `#3`, `#4`, `#6`, `B5 #1`, `B5 #4`, `B5 #5`, `B5 #12`, `B5 #13`, `B5 #17` *(bootstrap)* |
| **Plan 1C** *(Supervisor, Broker and Remote Gateway)* | **`Gemini Carbon (High)`** *(or **`XHigh`**)* | **TINY (1 helper)**: `manage_lib/ass/ass_runtime.py` `stage_portable_launchers()` switches `bin/ass` to `bin/ass-launcher` (can pre-land a fallback check during Plan 2C!) | `#5`, `#23`, `#24` *(`ass-tx-ingest` -> `ass-broker`)*, `ADR-011` |
| **Plan 2B** *(Composable Hooks and Events)* | **`Gemini Carbon (High)`** | **NONE** (`ass-sdk` headers and `ass-desktop` runtime only) | `#13`, `#14` *(plus IPC/GPU ring C helpers from `#15`)* |
| **Plan 3** *(`ass-tx` Audio, VU SHM and Video)* | **`Orchestrator (Neon)`** or **`Gemini Neon (High)`** | **NONE** (pure C/C++/ObjC inside `ass-tx` and `ass-desktop`) | `#7`, `#8`, `#10`, `#11`, `#22` *(includes [ass-tx-multi-os.md](ass-tx-multi-os.md))* |
| **Plan 4** *(UI Scaling, Scene Editor and Split)* | **`Orchestrator (Neon)`** or **`Gemini Neon (High)`** | **NONE** (pure C/C++ inside `ass-desktop/src/ui/`) | `#9`, `B5 #2`, `B5 #3`, `B5 #6`, `B5 #7`, `B5 #8`, `B5 #9`, `B5 #10`, `B5 #14`, `B5 #16` *(split + timeout)* |
| **Plan 5** *(Core Sources and Upgrade Wizard)* | **`Orchestrator (Neon)`** *(+ `Carbon High` for `5D`)* | **LOW (`5A` only)**: `manage_lib/builders/external_libs.py` and `manage_lib/ass/externals.py` add static `harfbuzz` + `fribidi` builds for Windows/macOS (unused by `/mnt/ass/bs` hello-world) | `#16`, `#17`, `#18`, `#20` ([text-source.md](text-source.md)), `#21` *(`#19 ass-www` deferred)* |

> [!TIP]
> **Recommended Pause Point for Releasing `/mnt/ass/bs`**:
> Execute **Plan 2A + the `targets.toml` Mod Build part of Plan 2C** first (optionally adding the 2-line `bin/ass-launcher` fallback in `ass_runtime.py` and `manage.py debug` from Plan 6). At that exact point, **100% of structural `manage_lib` and `/mnt/ass/bs` layout changes are complete**: you can pause immediately, backport to `/mnt/ass/bs`, verify hello-world across OSes, and cut the `/mnt/ass/bs` release without waiting for Plans 1, 3, 4, or 5.

## Locked Architectural Decisions

- **D1 (Workspace Strategy)**: Execute and verify all plans in `~/git` against the full codebase and unit/E2E suites; backport only build-system and `ass-sdk` directory-layout updates to `/mnt/ass/bs`.
- **D2 (`ModTrustModal` UX and 6 Permissions, `REQ-SEC-004`, `REQ-SEC-005`)**: Keep the non-blocking toast notification during normal startup and live streaming; open `###ModTrustModal` on explicit user action (clicking the toast, clicking *Review* in `Setup -> Mods`, or completing a `.zip` mod drop). `<mod>.json` uses `["process_spawn", "network", "fs_write", "audio_inject", "gpu_interop", "timeline_exec"]`.
- **D3 (`ass-remote-gw` Separate Target in `ass-desktop`, `REQ-SEC-010`, `REQ-SEC-011`)**: Isolate inbound LAN HTTP handling out of `ass-broker` into a dedicated lightweight C11 executable target `ass-remote-gw` declared in `ass-desktop/meta/targets.toml` (spawned on-demand only when Remote Helper is enabled, holding zero stream keys or OAuth vault handles). It serves `/agpl-source` unauthenticated (`REQ-SEC-015` canonical `ass-project.org` URL) and gates `/api/*` behind 6-digit PIN -> 256-bit Bearer token pairing (`read` vs `control` scopes) forwarding to loopback Flecs REST (`127.0.0.1:27750`).
- **D4 (Composable `Before / After / Replace` Hooks, `ADR-010`, `REQ-TECH-014`)**: Register hooks via `(hook_point_id, phase, int32_t priority, fn, owner_mod_entity)`. `BEFORE` runs ascending by `(priority, mod_id)`; highest-priority `REPLACE` runs with automatic fallback to the next `REPLACE` or vanilla handler on `ASS_HOOK_FALLBACK`, error, or hot-unload; `AFTER` runs ascending afterward.
- **D5 (Viewer-Triggered Events, `REQ-FUNC-019`)**: Standardize an `AssViewerEvent` queue paired with declarative `(AssViewerTrigger, target_entity)` Flecs relationships and a streamer-visible pace limiter with **Mute** and **Flush All** raid controls.
- **D6 (Single Cross-OS Mod Build, `REQ-TECH-009`)**: Extend `meta/targets.toml` generation to `type = "mod"` so modders declare targets once and stop maintaining hand-edited `.vcxproj` and `.xcodeproj` files.
- **D7 (Dynamic Resolution and Transition Freeze, `REQ-FUNC-024`, `REQ-PERF-008`)**: Expose *Dynamic Downscale Sizing* (on by default) in `Setup -> Video / Performance` and per-transition *Freeze Outgoing Scene During Transition* (off by default).
- **D8 (`ass-www`, `#19`)**: Deferred; `ass-www` remains outside `manifest.repo.toml` and `#19` stays open until `ass-www` matures.

## Plan 2: SDK v2 ABI Hygiene, Cross-OS Mod Build and Composable Ecosystem

- **Recommended Model and Effort**:
    - **Sub-Plans 2A and 2C** (Build System, Stubs, Shared IPC/GPU Ring): `Gemini Neon (High)` or `Orchestrator (Neon)`
    - **Sub-Plan 2B** (Composable Hooks and Traits Contract): `Gemini Carbon (High)`
- **`manage_lib` Impact**: **High** (`manage_lib/builders/*`, `read_targets_toml.py`, `manage_lib/ass/{mods.py,lint.py,ass_runtime.py}`)
- **Repositories**: `ass`, `ass-sdk`, `ass-desktop`, `ass-mod-skel-source`, `ass-mod-browser-source`, `ass-mod-projectm`, `ass-mod-shader-hotreload`, plus `/mnt/ass/bs` backport

### Sub-Plan 2A: `ass-sdk` Stubs, Headers and 3-Subdir Layout (`#12`, `#24`)

- Filter `ass-sdk/scripts/generate-sdk-stubs.py` against public declarations parsed from `ass-sdk/include/{ass,tx,third_party}/*.h` (aligned with `ass/scripts/manage_lib/ass/lint.py` `--abi`) plus public Flecs `FLECS_ID*` / `ecs_*` symbols so zero `ASS_ENGINE_INTERNAL_API` or `ass_ui_host` symbols leak into `stub/ass_engine_stub.c` or `stub/ass-engine.def`.
- Export `ass_ai_*` public symbols, align `ass-sdk/VERSION` (`0.5.3`), and decouple `ASS_SDK_ABI_VERSION` (integer ABI epoch) from `ASS_VERSION_PATCH`.
- Fix `ass-sdk/meson.build` `install_headers` to install per-subdirectory (`subdir: 'ass'` including `ass_ui_labels.h` and `meta/version.h`, `subdir: 'tx'`, `subdir: 'third_party'`) so `#include "ass/ass_sdk.h"` resolves identically in `--dist=distro` and portable builds.
- Migrate `/mnt/ass/bs/ass-sdk/include` from flat headers to `include/{ass,tx,third_party}` and update hello-world `#include "ass/ass_sdk.h"` lines in `/mnt/ass/bs`.

### Sub-Plan 2C: Declarative `meta/targets.toml` Mod Build and Shared Out-of-Process Helpers (`#15`)

- **Build-system part (before `/mnt/ass/bs` release checkpoint)**:
    - Extend `load_targets()`, `prepare_ass_targets()`, `msbuild_gen.py`, `xcode_gen.py`, `mac_makefile_gen.py`, and `read_targets_toml.py` to support `type = "mod"` (`shared_library` with OS-appropriate `libmod_*.so` / `mod_*.dll` / `libmod_*.dylib` naming and automatic post-build `manage.py install <mod>` live-staging hook).
    - Add a 2-line fallback in `ass_runtime.py` `stage_portable_launchers()` preferring `bin/ass-launcher` (or `bin\ass-launcher.exe`) when present and falling back to `bin/ass`, future-proofing `/mnt/ass/bs` for Plan 1C.
    - Migrate `ass-mod-skel-source`, `ass-mod-shader-hotreload`, `ass-mod-browser-source`, and `ass-mod-projectm` (and `/mnt/ass/bs/ass-mod-*`) to `meta/targets.toml`.
- **SDK runtime part (can run before or after `/mnt/ass/bs` checkpoint)**:
    - Extract the duplicated 4-slot exportable GPU ring (`SCM_RIGHTS` DMA-BUF, `DuplicateHandle` NT `HANDLE`, `IOSurfaceID`) and framed binary IPC client/server helpers from `ass-mod-browser-source` and `ass-mod-projectm` into `ass-sdk/include/ass/ass_mod_host_ipc.h`.

### Sub-Plan 2B: `ADR-010` Traits, `Before/After/Replace` Hooks and Viewer Events (`#13`, `#14`)

- Add `ASS_SDK_DEFINE_SETTINGS(CompType, ...)` in `ass_sdk.h` and publish `ass-sdk/include/ass/ass_ecs_traits.h` (`AssScene`, `AssLayer`, `AssTransform2D`, `AssTransformDelta`, `AssVisibility`, `AssAudioLevel`, `AssViewerEvent`, `AssViewerTrigger`).
- Implement `ass_hook_register()` in `ass-desktop/src/engine/runtime/mod_hooks.c` following decision **D4** and the `AssViewerEvent` dispatcher following **D5**.

### Verification

- `python3 ass/manage.py lint all --abi --ruff`
- `python3 ass/manage.py build all && python3 ass/manage.py test all`
- Multi-OS check on `lud-m2` and `ass-w10` + backport verification in `/mnt/ass/bs`.

## Plan 6: CLI Hardening, Dead-Code Sweep and Doxygen Hygiene

- **Recommended Model and Effort**: `Gemini Helium (Medium)` (or `Gemini Helium (High)`)
- **`manage_lib` Impact**: None (unless optional `manage.py debug [--renderdoc]` subcommand is included)
- **Repositories**: `ass-desktop` (and `ass` if `manage.py debug` is added)

### Tasks

- **Strict CLI parsing (`Batch 5 #11`, `REQ-TECH-027`)**: Validate `errno`, `*endptr == '\0'`, and numeric/enum ranges for `--rest-port`, `--fps`, `--max-frames`, `--capture-after`, `--gpu-capture-after`, `--timeline-mode`, and `--timeline-mouse` in `ass-desktop/src/app/cli.c`; store owned string copies in `ass_host_config_t`.
- **Dead-helper and JSON cleanup (`Batch 5 #15`, `REQ-TECH-028`)**: Delete unused helpers in `src/ui/scene_editor/{compact_layout.h,preview_panel.cpp,gizmo_draw.cpp}` and `src/ui/profiles.cpp`; unify ad-hoc JSON string scanning in `profiles.cpp` on `ass_json_min`.
- **Doxygen and WIP banner hygiene (`Batch 5 #16` docs, `Batch 5 #17` WIP gate)**: Add the 4 missing `\return` tags in `src/ui/notifications.hpp` and gate unused WIP banner declarations in `src/ui/theme.h` and `src/ui/ui_internal.h`.
- **Quiet rollback teardown (`#24`)**: Suppress noisy lifecycle warnings when tearing down the temporary scratch `ecs_world_t*` during config-discard rollback.

### Verification

- `python3 ass/manage.py build desktop && python3 ass/manage.py test desktop`
- `python3 ass/manage.py docs all` (0 Doxygen warnings)

## Plan 1: Security, Lifetime, Concurrency and Supervisor Spine (`ADR-011`)

- **Recommended Model and Effort**: `Gemini Carbon (High)` (or `Orchestrator (Carbon)`; `Gemini Carbon (XHigh)` optional for `1C` vault/handle protocol design)
- **`manage_lib` Impact**: None for `1A` and `1B`; 2-line `bin/ass-launcher` path in `ass_runtime.py` for `1C` (if not already pre-landed in Plan 2C)
- **Repositories**: `ass-tx`, `ass-desktop`, `ass-sdk`

### Sub-Plan 1A: Immediate Security and Secret Hygiene (`#1, #2, #3, #4, #6`, `B5 #12, #13`)

- **Non-elidable zeroing (`REQ-SEC-003`)**: Add `ass_secure_zero()` (`SecureZeroMemory` / `explicit_bzero` / `memset_s` / volatile fallback) in `ass_os_utils.h` and apply before freeing or leaving scope in `ass-tx/src/tx/tx_async_save.c`, `ass-tx/src/tx_config.c`, and `ass-desktop/src/ui/profiles.cpp`.
- **Log redaction (`REQ-SEC-002`)**: Mask RTMP stream keys, SRT `passphrase`/`streamid`, and URL credentials via `ass_tx_format_redacted_url()` across all 9 `se->resolved_output` log sites in `ass-tx/src/tx/encoder.c`; apply `tx_config_resolve_url()` uniformly on all platforms.
- **URI encoding (`B5 #13`)**: Percent-encode local paths when building `file:///` URIs in `ass-desktop/src/ui/dock.cpp`.
- **Async in-process `.zip` extraction (`REQ-SEC-006`, `REQ-PERF-005`)**: Replace `tar`/`unzip` and synchronous `SDL_WaitProcess()` in `ass-desktop/src/ui/mod_manager.cpp` with an `SDL_Thread` running `miniz`-backed `ass_archive_extract_zip_safe()`, rejecting `..`, leading `/` or `\`, drive letters, leading `-`, symlinks (`S_IFLNK`), and zip bombs.
- **Reachable `ModTrustModal` and `<mod>.json` permissions (`REQ-SEC-004`, `REQ-SEC-005`)**: Implement decision **D2** in `mod_manager.cpp` (removing the unreachable-code `return;` at line 768) and display the 6 declarative capabilities in `ModTrustModal` and `Setup -> Mods` Zone 1.

### Sub-Plan 1B: `ass-desktop` World Lifetime, `i18n` and Crash/Bootstrap Safety (`B5 #1, #4, #5, #17`)

- **World-scoped `AssUiContext` (`B5 #1`, `REQ-TECH-025`)**: Eliminate all file-scope `static ecs_query_t*` and `static ecs_world_t*` across `changes.cpp`, `sources.cpp`, `live_panels.cpp`, `notifications.cpp`, `root.cpp`, and `scene_editor/{gizmo_overlay.cpp,preview_panel.cpp}` by moving them into a Flecs singleton `AssUiContext` with a `dtor` hook.
- **`i18n.c` hardening (`B5 #4`, `REQ-SEC-008`, `REQ-FUNC-013`)**: Enforce `[A-Za-z0-9_@-]{1,32}` locale allowlist, validate sorted `.mo` keys and string bounds at load time, back `_()` pointers with frame-deferred refcounted `AssI18nSnapshot`s, and parse `Plural-Forms` safely.
- **Bootstrap order, signal safety, and non-blocking GPU retirement (`B5 #5, #17`)**: Parse CLI (`--portable`) and `AssPaths` in `src/app/main.c` *before* `ass_log_async_init()` and `ass_early_crash_install()`; make `early_alloc.c` swaps atomic; remove `malloc`/`dlopen`/`backtrace()`/`LoadLibraryA` from `early_crash.c` signal/SEH handlers; use `SDL_InitState` for file-dialog mutexes; replace synchronous `FSDL_WaitForGPUIdle()` on projector close (`projector.cpp:148`) with frame-queued retirement and share the read-only font atlas across projector `ImGuiContext`s.

### Sub-Plan 1C: `ADR-011` `ass-launcher`, `ass-broker` and `ass-remote-gw` (`#5, #23`, `#24`)

- Add `ass-launcher` (minimal root supervisor with anonymous inherited secret channels, unified monotonic pipe logger, crash collector, and SHA-256 `SPAWN_MOD_HOST` with Linux `fexecve`), `ass-broker` (outbound-only HTTPS vault daemon absorbing and deleting `ass-tx/src/tx-ingest/`), and `ass-remote-gw` (on-demand LAN HTTP gateway per decision **D3**) as lightweight C11 executable targets in `ass-desktop/meta/targets.toml` and `meson.build`.

### Verification

- `python3 ass/manage.py build all && python3 ass/manage.py test desktop --valgrind && python3 ass/manage.py test tx`
- Unit tests covering URL redaction, Zip-Slip/symlink rejection, corrupt `.mo` / traversal locale rejection, and multi-world `AssUiContext` teardown.

## Plan 3: `ass-tx` Audio Bugs, Live SHM VU Meters and Multi-OS Video

- **Recommended Model and Effort**: `Orchestrator (Neon)` or `Gemini Neon (High)`
- **`manage_lib` Impact**: None
- **Repositories**: `ass-tx`, `ass-desktop`

### Tasks

- **Sub-Plan 3A (`#8, #10, #11`)**:
    - Attach `ass_tx_audio_shm_t` in `ass-tx/src/tx-ui/ui/root.cpp` and pass `shm_connected = true` so live RMS/peak VU meters animate in `ass-tx-ui`.
    - Honor `is_audio` in `ASS_TX_MSG_SINK_DELETE` (`tx_ipc_dispatch.c`), support negative `sync_offset_ms` (`tx_audio_mix.c`), add PipeWire `.param_changed` / `.state_changed` callbacks (`pw_sinks.c`), synchronize `shm:a -> shm:b` and `channels`/`sample_rate` hot-updates, and pre-allocate a `"No Signal"` fallback frame so Linux CFR encoding survives a 0-frame `ass-desktop` crash (`#8`).
- **Sub-Plan 3B (`#7`)**: Execute Workstreams A, B, and C of [ass-tx-multi-os.md](ass-tx-multi-os.md) (macOS `IOSurface` + `VideoToolbox`, Windows `D3D11VA`/`D3D12VA` zero-copy, Linux `libx264` CPU fallback).
- **Sub-Plan 3C (`#22`, `REQ-FUNC-026`)**: Persistent multi-attribute audio device matching and hotplug auto-rewiring across PipeWire, WASAPI, and CoreAudio.

### Verification

- `python3 ass/manage.py build tx && python3 ass/manage.py test tx --without-gpu --stress`
- `ass-desktop/tests/e2e/test_stream_crash_survival.py` (including 0-frame crash) and `ass/remote.py {lud-m2,ass-w10} verify`.

## Plan 4: `ass-desktop` UI Scaling, Validation, Scene Editor and WASM-Ready Split

- **Recommended Model and Effort**: `Orchestrator (Neon)` or `Gemini Neon (High)`
- **`manage_lib` Impact**: None
- **Prerequisites**: Plan 1B (`AssUiContext`)
- **Repository**: `ass-desktop`

### Tasks

- **Sub-Plan 4A (`B5 #2, #3, #10`)**: Replace fixed stack arrays (`16`/`32`/`64`/`320`/`1024`) with `SDL_realloc`-backed `AssVec<T>` scratch buffers in `AssUiContext` (fixing `Discard All > 64` data loss in `changes.cpp`); replace per-frame $O(N^2)$ bubble sorts with cached Flecs `order_by` queries; centralize UI entity mutations/validation/cascade-delete/Undo boundaries in `profile_model_*`; change `ass_imgui_backend_begin_frame()` to return `bool` and guard `ass_ui_root()`.
- **Sub-Plan 4B (`B5 #6, #7, #8, #9`, `#9`)**: Fix auto-sized layer hit-testing (`width/height <= 0 -> canvas_w/h`) and crop intersection in `src/ui/scene_editor/{gizmo_draw.cpp,gizmo_overlay.cpp}`; restrict construction-guide hover in `preview_panel.cpp` so gizmos/pan/zoom/nudge/context-menu stay active; model infinite guides as 1D X/Y snap lines in `snap.c` with consistent 9-slice borders and rotated-quad distance guides; track `overscan_owner_stream_id` and `AssVideoStream` FPS in `preview_panel.cpp`; expose the **D7** Dynamic Resolution and Transition Freeze checkboxes.
- **Sub-Plan 4C (`B5 #14, #16`, `REQ-TECH-028`, `REQ-SEC-009`)**: Split `ui_internal.h` into domain headers preserving WASM `<emscripten.h>` + mock-Flecs UI compilation compatibility; decompose 700–960-line UI functions; move V4L2/camera and 9-slice scanning off the render thread; wire and persist `Modal Safety Timeout` in `AssUiContext`.

### Verification

- `python3 ass/manage.py build desktop && python3 ass/manage.py test desktop --valgrind`

## Plan 5: Native Core Sources and Portable Upgrade Wizard

- **Recommended Model and Effort**: `Orchestrator (Neon)` or `Gemini Neon (High)` (`Gemini Carbon (High)` for post-1.0 Sub-Plan `5D`)
- **`manage_lib` Impact**: **Low (`5A` only)**, adds static `harfbuzz` and `fribidi` builders for Windows and macOS in `manage_lib/builders/external_libs.py` and `manage_lib/ass/externals.py`
- **Repositories**: `ass-desktop`, `ass-assets`, `ass`

### Tasks

- **Sub-Plan 5A (`#20`, `REQ-FUNC-025`)**: Execute [text-source.md](text-source.md) (Windows/macOS `harfbuzz` + `fribidi` static build -> CPU `FriBidi` + `HarfBuzz` + `FreeType` hybrid `RGBA8`/SDF with GPU cache -> `ASS_SOURCE_TEXT`, categorized visual font picker, and `sdl_event.c` multi-media drop router -> UV vs grid-mesh POC and generic Retro Text FX filters -> test/UX break -> GPU animations and audio reactivity).
- **Sub-Plan 5B (`#16`, `REQ-FUNC-010`)**: Native Screen/Window Capture (PipeWire Desktop Portal, Windows WGC, macOS ScreenCaptureKit) and FFmpeg Media Source (including straight/premul alpha WebM VP9 and ProRes 4444), removing `"WIP"` pills in `source_modals.cpp`.
- **Sub-Plan 5C (`#17, #18`)**: First-run side-by-side portable upgrade wizard (`REQ-FUNC-021`), `Ctrl+K` Command Palette (`REQ-FUNC-022`), and `vdo.ninja` quick-setup helpers (`REQ-FUNC-023`).
- **Sub-Plan 5D (`#21`, `REQ-TECH-015`, Post-1.0)**: Reserve optional `@input_format` / `@output_format` shader metadata keys in `filter_meta.c` ahead of the P2 linear `RGBA16F` HDR render-graph solver.

### Verification

- `ass/remote.py {ass-d13,lud-m2,ass-w10} verify`
