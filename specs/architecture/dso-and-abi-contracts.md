# DSO Split, PLT Visibility, `ass-sdk` ABI & Extension Hooks

Related requirements: `REQ-TECH-001`, `REQ-TECH-002`, `REQ-TECH-007`, `REQ-TECH-008`, `REQ-TECH-009`, `REQ-TECH-013`, `REQ-TECH-014`, `REQ-SEC-005`.

---

## 1. Root Supervisor (`ass-launcher`) + 2-DSO GUI Host (`ass-desktop`)

Per **ADR-011**, **`ass-launcher` (`ass-launcher.exe`)** is a minimal-dependency root supervisor that spawns **`ass-companion-ui`**, **`ass-broker`**, **`ass-tx`**, and finally **`ass-desktop`**. Inside `ass-desktop`, the draft evolved from a monolithic `libass-core` into a strict **2-DSO + thin GUI host** layout:

```mermaid
flowchart TB
    SUP["ass-launcher (root supervisor)\nSpawns children, aggregates logs/crashes,\nwires anonymous security handles"]
    EXE["ass-desktop (thin C11 GUI host)\nSDL_AppInit / Event / Iterate / Quit\ncli.c, early_alloc.c, early_crash.c"]
    ENGINE["libass-engine (pure C11)\nFlecs 4.2 ECS, FSDL_GPU renderer,\nmod_loader, tx_client, paths, timeline"]
    UI["libass-ui (C++17, zero libstdc++)\nDear ImGui docking + Dear Bindings C,\nscene_editor, Setup/Sources/Scenes/Live"]
    MODS["Native Mods (.so / .dll / .dylib)\nLoaded via SDL_LoadObject\nLinked against ass-sdk stubs"]

    SUP -->|"spawns last (no secret handles)"| EXE
    EXE -->|"links"| ENGINE
    EXE -->|"links + calls ass_ui_register()"| UI
    UI -->|"links (one-way) + AssUiCallbacks"| ENGINE
    MODS -->|"ASS_ENGINE_API + ASS_UI_API + cImGui"| ENGINE
    MODS -->|"cImGui + ass_ui_* + ass_i18n_*"| UI
```

### Isolation & PLT Avoidance Rules
1. **Default hidden visibility** (`gnu_symbol_visibility: 'hidden'`) on all static and shared targets.
2. **Zero PLT on hot calls**:
   * Inside `libass-engine`, all internal functions remain ELF `hidden`.
   * Inside `libass-ui`, native C++ `ImGui::*` symbols remain `local` (hidden via `src/ui/ass_ui.map`), so the primary studio UI executes zero PLT indirections or C-wrapper thunks.
3. **Filtered exports**:
   * `libass-ui` exports only `ass_ui_register`, `ass_ui_get_active_mode_flag`, `ass_ui_image_premul`, `ass_ui_open_setup_mod`, `ass_i18n_gettext`, `ass_i18n_ngettext`, and Dear Bindings C symbols (`ImGui_*`, `ImDrawList_*`, etc.).
   * Host lifecycle symbols (`ImGui_NewFrame`, `ImGui_Render`, `cImGui_Impl*`) and C++ `ImGui::*` are **never** exported.
4. **Unit tests**: `ass_unit_tests` links internal static archives (`ass_engine_internal`, `ass_ui_internal`) directly so tests can exercise hidden symbols without widening the public ABI.

---

## 2. `ass-sdk` C11 ABI, FFI & Extension Hooks

### Mod Exported Entrypoints (`#ifdef ASS_BUILDING_MOD`)
* `Uint32 ass_mod_get_version(void)` — `ASS_VERSION_NUM(M, m, p)`
* `Uint32 ass_mod_get_abi_version(void)` — `ASS_SDK_ABI_VERSION`
* `Uint32 ass_mod_get_ui_modes(void)` *(optional)* — `ASS_UI_MODE_FLAG_*` bitmask
* `Uint32 ass_mod_init(ecs_world_t *world, ecs_entity_t mod_entity, const char *mod_dir)`
* `void ass_mod_render_menu(ecs_world_t *world)` *(optional)*
* `void ass_mod_render_ui(ecs_world_t *world)`
* `void ass_mod_shutdown(ecs_world_t *world)`

### Mandatory Fixes & Additions for the New Iteration
1. **Stub filtering (`generate-sdk-stubs.py`)**:
   * Currently only strips `ass_core_`, `ass_host_`, `_Z`, `_init`, `_fini`, leaking hundreds of `ASS_ENGINE_INTERNAL_API` symbols (`ass_renderer_*`, `ass_mod_trust_*`, `ass_tx_client_*`, etc.).
   * **Target rule**: stub generation must whitelist only public `ASS_ENGINE_API` / `ASS_UI_API` symbols (never `ASS_ENGINE_INTERNAL_API`).
2. **Missing symbols & versioning**:
   * Include `ass_ai_*` in stubs; sync `include/ass/version.h` with `VERSION`; decouple `ASS_SDK_ABI_VERSION` from patch bumps; install `ass_ui_labels.h` and `version.h` in `ass-sdk/meson.build`.
3. **FFI-friendly pure C11 (`REQ-TECH-013`)**:
   * Keep all public headers plain C11 so Zig, Rust, and scripting-language bindings can bind cleanly alongside Flecs scripts.
4. **Composable Before / After / Replace Hooks & UI Extension Slots (`REQ-TECH-014`)**:
   * Design explicit hook points (with deterministic priority/ordering and unload fallback) plus targeted UI extension slots (menus, inspector, bars) so ASS is maximally hackable without inter-mod collisions.
5. **Reusable out-of-process primitives (`REQ-TECH-008`, `REQ-SEC-005`)**:
   * Enrich `ass_paths_get_dirs()` (`data_dir`, `user_mods_dir`), provide generic IPC + GPU ring helpers, write-only mod secret store, stereo PCM, and declarative `<mod>.json` permissions.
