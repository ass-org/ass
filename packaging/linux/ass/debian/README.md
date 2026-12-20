# Debian Packaging for ASS (`packaging/linux/ass/debian/`)

## Why this packaging is currently **binary-only** (`-b`)

The `ass/manage.py package <project> --debian` command produces **binary** Debian packages (`dpkg-buildpackage -b -us -uc`) rather than a full Debian source package ready for upload to official Debian repositories.

`ass-desktop` no longer links against or ships **`SDL3_shadercross`** (`dxcompiler`, `spirv-cross`, `vkd3d`): it loads precompiled native shaders directly (`.spv`, `.dxil`, `.msl`) and parses lightweight metadata annotations from `.hlsl` sources. Live HLSL recompilation is now isolated in the optional **`ass-mod-shader-hotreload`** mod.

Remaining blockers for a pure 100% from-source official Debian package are:

- **Vendored dependencies** in `third_party/` that would need to be un-vendored or packaged separately under Debian Policy:
  - `forksdl` (local SDL3 GPU fork with ASS-specific patches)
  - `dear_bindings` (C bindings for Dear ImGui)
  - `imgui` (`v1.93.0-docking`, not available as a standard `-dev` package at this version with the `fsdlgpu3` backend)
  - `flecs` (`v4.2.0` with local patch)
  - `dmon` (header-only file watcher)
  - `miniz` (ZIP reader in `archive.c`, replaceable by system `libzip` in distro builds)
  - `utest` (header-only unit test runner)
  - `renderdoc` (API header)
- **Multi-repository workspace components**:
  - `ass-sdk` (`include/ass/...`, `libass-engine` + `libass-ui` ABI)
  - `ass-tx` / `ass-tx-ui` (companion daemon + FFmpeg LGPL)
  - Optional external mods (`ass-mod-projectm`, `ass-mod-browser-source`, `ass-mod-shader-hotreload`)
- **Recent system package versions required**:
  - `libsdl3-dev` (>= 3.4), `libsdl3-image-dev` (>= 3.4), `libpipewire-0.3-dev`, `libfreetype-dev`, `libharfbuzz-dev`, `libfribidi-dev`, `libvulkan-dev`.

## Path toward a Debian Salsa source package

A true **Debian source package** can be maintained on **Salsa** (`https://salsa.debian.org/multimedia-team/ass.git`) once:
1. Remaining vendored libraries (`flecs`, `dear_bindings`, `imgui`, `dmon`) are packaged in Debian or documented via `Built-Using` / DFSG exceptions, and `archive.c` uses system `libzip`.
2. `install_rpath` in `meson.build` is disabled (`-Dportable_rpath=false`) for FHS `/usr` `lintian` compliance.

## Usage

```bash
ass/manage.py package all --debian
```

Generated `.deb` packages are placed under `artifacts/debian[-<version>]/` at the workspace root.
