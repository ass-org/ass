# ASS Mod SDK Architecture (`ass-sdk`)

The `ass-sdk` repository defines the official C11 (`-std=gnu11`) ABI contract between the ASS host (`ass-desktop`: `libass-engine` + `libass-ui`) and dynamically loaded native mods.

```mermaid
flowchart LR
    SDK["ass-sdk\nPublic C Headers"]
    HOST["libass-engine / libass-ui\nHost Shared Libraries"]
    MOD["Native Mod\nBuilt against ass-sdk"]

    SDK -->|"C11 ABI contract"| MOD
    MOD -->|"Links stub library"| SDK
    HOST -->|"Loads via SDL_LoadObject"| MOD
```

## Exposed Interfaces

### Mod Lifecycle ABI (`ass/ass_sdk.h`)

Every dynamic mod includes `"ass/ass_sdk.h"` (with `"mod_version.h"` for the generated version macros) and exports standard C functions discovered via `SDL_LoadFunction`:

- `ass_mod_get_abi_version()`: Returns `ASS_SDK_ABI_VERSION` for ABI compatibility checking.
- `ass_mod_get_version()`: Mandatory export returning `ASS_VERSION_NUM(ASS_MOD_VERSION_MAJOR, ASS_MOD_VERSION_MINOR, ASS_MOD_VERSION_PATCH)` as a `Uint32`. Mod metadata (`name`, `description`, `author`) lives in `<mod_name>.json` and is deserialized into `ass.runtime.AssMod`.
- `ass_mod_init(ecs_world_t *world, ecs_entity_t mod_entity, const char *mod_dir)`: Initializes resources, registers shaders/sources/filters, and binds ECS components. Returns `ASS_MOD_SUCCESS`, `ASS_MOD_FAILURE`, or `ASS_MOD_CONTINUE`.
- `ass_mod_shutdown(ecs_world_t *world)`: Cleans up mod allocations and worker threads.
- `ass_mod_render_ui(ecs_world_t *world)`: Draws mod UI during the ImGui render pass:
  - **Global settings (`Setup -> Mods`, `ASS_UI_MODE_FLAG_SETUP`)**: ASS renders Zone 1 (permissions, Enable/Disable, Hot-Reload) in `"###AssModSettings_<mod_id>"` (`ASS_MOD_SETTINGS_WINDOW_ID_LIT("<mod_id>")`). The active mod appends its settings below Zone 1 via `ImGui_Begin(ASS_MOD_SETTINGS_WINDOW_ID_LIT("<mod_id>"), NULL, 0)` ... `ImGui_End()`.
  - **Workspace docks (`ASS_UI_MODE_FLAG_SOURCES` / `ASS_UI_MODE_FLAG_SCENES` / `ASS_UI_MODE_FLAG_LIVE`)**: Mods call `ass_ui_get_active_mode_flag(world)` to branch between global settings and workspace dock windows.
- `ass_mod_render_menu(ecs_world_t *world)`: Optional View menu toggle item (`ImGui_MenuItemBoolPtr`).

### ECS Integration (`flecs.h`), Composable Traits & Hooks (`ass/ass_ecs_traits.h`), Labels (`ass/ass_ui_labels.h`) and Filter Registration

- **Tier-1 Profile Settings (`ASS_SDK_DEFINE_SETTINGS`)**: Declares and registers `FLECS_META`-reflected mod settings on `ass.profile.mods.<mod_id>` with automatic Safe Mode 0-byte tag upgrade.
- **Tier-2 Composable Traits & Deterministic Hooks (`ass/ass_ecs_traits.h`, ADR-010)**:
  - Public queryable traits: `AssScene`, `AssLayer`, `AssTransform2D`, `AssTransformDelta` (attached as `(AssTransformDelta, owner_mod)` pairs and aggregated non-destructively in `ass_layer_resolve_for_stream()`), `AssVisibility`, `AssAudioLevel`, plus Tier-3 phases (`AssPhaseInput`, `AssPhaseSim`, `AssPhasePreRender`).
  - Deterministic `Before / Replace / After` hooks (`ass_hook_register()`, `ass_hook_invoke()`, `ass_hook_unregister_owner()`): ascending `(priority, mod_id)` ordering, `ASS_HOOK_STOP_BEFORE` veto, and automatic `REPLACE` fallback to next-highest `REPLACE` or vanilla on `ASS_HOOK_FALLBACK`, error, or mod hot-unload.
  - Viewer-triggered events (`AssViewerEvent`, `AssViewerTrigger`): thread-safe `ass_viewer_event_push()`, per-second pace limiter, per-trigger cooldowns, and **Mute** / **Flush All** raid controls.
- **Out-of-Process Companion IPC & 4-Slot GPU Ring (`ass/ass_mod_host_ipc.h`)**: Standardized 16-byte wire header (`ass_mod_ipc_hdr_t`), cross-OS endpoint formatter (`ass_mod_ipc_build_endpoint()`), and 4-slot GPU ring lease tracker (`ass_mod_ring_tracker_t`) shared by `ass-mod-browser-source` and `ass-mod-projectm`.
- **Security & Archive Utilities**: Declarative 6-capability mod permissions (`ass_mod_permission_flags_t`: `process_spawn`, `network`, `fs_write`, `audio_inject`, `gpu_interop`, `timeline_exec` in `<mod>.json`), non-elidable `ass_secure_zero()` (`ass/ass_os_utils.h`), and Zip-Slip-safe `ass_archive_extract_zip_safe()` (`ass/ass_archive.h`).
- **Post-Processing Filters**: Mods register reusable filter templates via `ass_filter_register_template()` or ship Shader-Only `@filter` HLSL shaders under `filters/` with direct Flecs ECS parameter binding (`params_component`).

## Declarative Cross-OS Mod Builds (`meta/targets.toml`)

All official mods (`ass-mod-skel-source`, `ass-mod-shader-hotreload`, `ass-mod-browser-source`, `ass-mod-projectm`) declare their targets once in `meta/targets.toml` (`kind = "mod"` for the DSO plus optional `kind = "exe"` companion host targets). `manage.py` and `meson.build` consume `meta/targets.toml` directly to generate Linux Meson, macOS Makefile/Xcode, and Windows MSBuild builds without maintaining duplicate project files.

Modders can replace the build system quite entirely, `scripts/manage_hooks.py` can launch cmake or anything else.

## Linkage Model and Stubs

To let mod developers build on Linux, macOS, and Windows without compiling `ass-desktop`:

- **Linux / macOS**: `ass-sdk` builds `libass-engine` and `libass-ui` stub shared libraries satisfying `-Wl,--no-undefined` and `@rpath` resolution.
- **Windows**: `.def` export files generate import libraries (`ass-engine.lib`, `ass-ui.lib`) for MSVC linking.
- **Runtime**: The mod binds directly to the real host symbols exported by `libass-engine` and `libass-ui`.

See also <a href="/docs/api/sdk/">ASS Public SDK API (Doxygen)</a> and [DSO and ABI Contracts](../../specs/architecture/dso-and-abi-contracts.md).
