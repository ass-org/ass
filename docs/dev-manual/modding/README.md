# ASS Modding Guide

This guide describes the workspace layout, build, test, staging, and live-reload mechanics for native ASS mods, using [`ass-mod-skel-source`](https://ass-project.org/git/ass-mod-skel-source) as the reference template.

## Further Reading

- **Alpha, texture formats, and color spaces**: see [`alpha-and-color-pipeline.md`](alpha-and-color-pipeline.md) before writing custom sources or HLSL filters.
- **UI, Dear ImGui, Localization (`_()`), and Flecs ECS patterns**: see [`ui-imgui-i18n-and-ecs.md`](ui-imgui-i18n-and-ecs.md) for immediate-mode widget IDs, `.mo` pointer lifetimes, and safe ECS iteration.
- **Mod ecosystem architecture (White-Box Read, Contract-Mediated Write)**: see [`ADR-010`](../../../specs/architecture/adr-010-composable-mod-ecosystem.md).
- **DSO boundaries and pure C11 ABI contracts**: see [`dso-and-abi-contracts.md`](../../../specs/architecture/dso-and-abi-contracts.md).

## Workspace Layout

Place your mod repository alongside `ass/` in the same parent workspace directory:

```text
workspace/
├── ass/                      # Build & orchestration tool (manage.py)
├── ass-sdk/                  # ASS C11 SDK headers & stub libraries (or prebuilt/ass-sdk)
├── prebuilt/ass-sdl/         # Prebuilt SDL3 (downloaded automatically by manage.py setup)
├── install/ass-desktop/      # Local ASS desktop install (for live dev testing)
└── ass-mod-<name>/           # Your mod repository
    ├── meta/
    │   ├── mod_<name>.json   # Mod manifest (name, id, version, entrypoints)
    │   ├── mod_metadata.h    # Metadata macros (ASS_MOD_ID, ASS_MOD_NAME, ...)
    │   └── mod_version.h     # Auto-generated ASS_MOD_VERSION_* macros (git-ignored)
    ├── src/                  # Pure C11 mod sources (SDL3 + ASS SDK only)
    ├── shaders/              # Optional .hlsl shaders (auto-compiled on build/install)
    ├── tests/                # Unit tests (auto-discovered by manage.py test)
    ├── ide/                  # Committed Visual Studio (.sln/.vcxproj) & Xcode (.xcodeproj)
    ├── meson.build           # Linux build definition
    └── scripts/manage_hooks.py
```

## Standard Commands

Run `manage.py` from `ass/` (or `../ass/manage.py` from your mod directory):

```bash
python3 ../ass/manage.py doctor mod-<name>
python3 ../ass/manage.py setup mod-<name>
python3 ../ass/manage.py build mod-<name>
python3 ../ass/manage.py test mod-<name>
python3 ../ass/manage.py install mod-<name>
python3 ../ass/manage.py bundle mod-<name> --format=zip --overwrite
```

- **Build type**: set `BUILD_TYPE=RelWithDebInfo` (default is `Debug`) for release-with-debug-info builds.
- **Version generation**: `configure` automatically generates `VERSION` and `meta/mod_version.h` (`ASS_MOD_VERSION_MAJOR`, `ASS_MOD_VERSION_MINOR`, `ASS_MOD_VERSION_PATCH`) on all OSes (no PowerShell or custom shell version scripts needed).

## Build Systems per OS

- **Linux**: `meson.build` (Meson and Ninja). Output goes to `build-lin/<BuildType>/`.
- **Windows**: committed `ide/*.sln` and `ide/*.vcxproj` (MSBuild / Visual Studio), supporting `Debug|x64` and `RelWithDebInfo|x64`. Output goes to `build-win/out/$(Configuration)/`.
- **macOS**: IDE-free universal `build-mac/Makefile` targeting macOS 15+ (`arm64` and `x86_64`) by default, plus committed `ide/*.xcodeproj` (usable via `--use-ide` or directly in Xcode). Both build `libmod_<name>.dylib` under `build-mac/build/<Configuration>/`.

## Live Dev Staging & Hot-Reload

When `install/ass-desktop/data/mods/` exists in your workspace (meaning you have installed `ass-desktop` locally to run ASS during development):

- **CLI builds (`manage.py build <mod>` or `manage.py install <mod>`)**: automatically stage the mod into `install/ass-mod-<name>/` and incrementally sync changed files or symlinks into `install/ass-desktop/data/mods/<mod_id>/`.
- **IDE builds (Visual Studio / Xcode)**: each mod's `.vcxproj` `<PostBuildEvent>` and `.xcodeproj` `Stage` script phase runs `manage.py install <mod>` automatically when `../../ass/manage.py` is present (and `ASS_IN_MANAGE_BUILD` is not set). Pressing **Build** in Visual Studio or Xcode updates `install/ass-desktop/data/mods/<mod_id>/` so a running `ass-desktop` instance reloads your mod live via shadow-copying.

## Automated Verification & Unit Tests

`manage.py test <mod>` automatically runs `verify_mod_package()` (mods do not need a custom `do_test` hook unless they have extra integration steps):

- **Shared library check**: verifies the built shared library (`libmod_<name>.so`, `mod_<name>.dll`, or `libmod_<name>.dylib`) exists and is non-empty.
- **Manifest validation**: validates `meta/mod_<name>.json`.
- **Symbol export check**: verifies required exported symbols (`ass_mod_get_version`, `ass_mod_init`, `ass_mod_shutdown`).
- **Unit test discovery**: on Linux, runs all tests registered via `test(...)` in `meson.build` (`meson test`); on Windows and macOS, runs any `test_*`, `*_test`, or `*_tests` executable in the build output directory.

## Shaders and Distribution

- **Shaders**: any `.hlsl` shader placed under `shaders/` is automatically compiled by `manage_lib.ass.shaders` during `build`/`install` (SPIR-V on Linux, DXIL on Windows, MSL on macOS). All shaders must follow the premultiplied-alpha invariant documented in [`alpha-and-color-pipeline.md`](alpha-and-color-pipeline.md).
- **Bundling**: `manage.py bundle <mod> --format=zip` creates a distributable `ass-mod-*.zip` archive in `artifacts/`. Users can drag-and-drop that `.zip` directly onto the running ASS desktop window to install and trust the mod.

## Licensing and Third-Party Dependencies

ASS (`ass-desktop` and `ass-sdk`) is licensed under **AGPLv3** without a proprietary linking exception, keeping the core mod ecosystem open source:

- **In-process mod DSOs (`SDL_LoadObject`)**: native mods loaded directly into `ass-desktop` must be distributed under an **AGPLv3-compatible license**. Permissive third-party libraries (**MIT**, **BSD-2/3**, **ISC**, **Zlib**, **Apache-2.0**) are one-way compatible with AGPLv3 and can be linked directly inside an AGPLv3 mod without any special exception.
- **AGPLv3-incompatible dependencies (out-of-process isolation)**: if a mod relies on a library or SDK whose license is incompatible with AGPLv3 (for example GPLv2-only, CDDL, or an external runtime), keep the in-process mod DSO minimal and AGPLv3-compatible, and run the incompatible component inside a **separate companion host process** spawned via `ADR-011` (`SPAWN_MOD_HOST`) communicating over documented IPC and shared memory (`ass_shm.h`), following the same pattern as `ass-browser-host` (CEF) and `ass-projectm-host`.

*(Engineering guidance only; consult qualified legal counsel for specific licensing questions.)*
