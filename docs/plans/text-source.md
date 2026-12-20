# Implementation Plan: Native Text Source (`ASS_SOURCE_TEXT`) and Retro Text FX

Related requirement: `REQ-FUNC-025` (with Shader-Only package layout `REQ-TECH-029` and animation pacing `REQ-FUNC-041`).

## Already Completed Foundation

- **Linux dependencies**: `freetype2`, `harfbuzz`, and `fribidi` are wired as required `pkg-config` dependencies in `ass-desktop/meson.build` and documented in `ass/BUILDING.md`, `ass/docs/dev-manual/vm_linux.md`, and `ass/packaging/linux/ass/debian/README.md`.
- **Windows and macOS external tarballs**: `harfbuzz` (`10.2.0`) and `fribidi` (`1.0.16`) are declared in `ass/meta/externals.toml` pointing to `ass-project.org/mirror/libs/`.
- **Categorized bundled fonts**: `ass_text_fonts` (`OFL-1.1`), `permanent_marker` (`Apache-2.0`), and `noto_color_emoji` (`OFL-1.1`) are registered in `ass-assets/meta/fonts_manifest.json`, staged with preserved category subdirectories (`sans/`, `serif/`, `retro_display/`, `script/`, `pixel/`, `emoji/`) and per-font license files (`licenses/`) via `ass-assets/scripts/manage_hooks.py`, and installed into `install/ass-desktop/data/assets/fonts/`.

## Remaining Work

### Windows and macOS Dependency Build Wiring

- Build and stage static `harfbuzz` and `fribidi` artifacts for Windows (`build-win`) and macOS (universal `x86_64` + `arm64`, matching `ass-desktop/external/macos/freetype/`) from the tarballs in `ass/meta/externals.toml`, and link them in the MSBuild and Xcode target generators.

### CPU Typography and Rasterization Engine

- Implement the CPU shaping and rasterization module in `ass-desktop` using `FriBidi` (RTL visual ordering for Arabic/Hebrew), `HarfBuzz` (`hb_ft_font_create_referenced`, `hb_buffer_add_utf8`, `hb_shape`, kerning, ligatures, line breaking, and bounding box metrics), and `FreeType`.
- Support **Hybrid** rasterization by default with an advanced manual override:
  - `FT_RENDER_MODE_NORMAL` (`RGBA8` premultiplied, ~µs/glyph on CPU) for standard text, small font sizes, fast-changing dynamic text, and color emojis (`FT_LOAD_COLOR` `CBDT`/`CBLC` with fallback font lookup and BGRA-to-RGBA swizzle when packing `ASS_SOURCE_PIXFMT_RGBA8`, keeping the output independent of `B8G8R8A8_UNORM` swapchains).
  - `FT_RENDER_MODE_SDF` (`R8` signed distance field, 1 byte/pixel on GPU, ~5 to 20x slower initial CPU rasterization but cached) enabled automatically when outline, bevel, extrusion, or strong deformation presets are active.
- Cache the resulting GPU texture (`SDL_GPUTexture`) so steady-state frames incur zero CPU shaping or rasterization cost unless text, font, or size changes.

### Native Source (`ASS_SOURCE_TEXT`), UI Font Picker, and Drop Router

- Register the native `ASS_SOURCE_TEXT` source type and its Flecs ECS component in `ass-desktop/src/engine/base/components.c` and `data/init/default-profile/profile.json`.
- Support static UTF-8 multi-line text, hot-reloaded `.txt` files, and dynamic tokens (`{time}`, `{date}`, `{fps}`, `{scene}`, `{timecode}`).
- Support both **fixed box with word-wrap** (default for standard text) and **auto-sized bounding box with configurable margin** (adapted for dynamic text and wide shader effects).
- Publish frames to the source mailbox as `ASS_SOURCE_PIXFMT_RGBA8` with `ASS_SOURCE_FRAME_PREMULTIPLIED_ALPHA`.
- Build an ImGui font selector with category tabs (`sans`, `serif`, `retro_display`, `script`, `pixel`) and FreeType-rendered visual previews of each font (no system font scanning).
- Refactor `SDL_EVENT_DROP_FILE` handling in `ass-desktop/src/engine/runtime/sdl_event.c` into an extensible multi-media drop router (keeping `ass-mod*.zip`, creating `ASS_SOURCE_TEXT` directly when dropping a `.txt` file under 512 bytes, and preparing handlers for images, videos, and URLs).

### UV vs Grid-Mesh POC and Static Shader-Only Text FX

- Run a side-by-side visual POC comparing fragment-shader UV deformation against a subdivided vertex grid mesh for strong geometric distortions (arch, circle, perspective) before locking the deformation approach.
- Author annotated HLSL shaders (`@filter` / `@shader` / `@param`, following `ass-desktop/data/shaders/sources/procedural_surface.frag.hlsl`) precompiled at build time into `.spv`, `.dxil`, and `.msl` via `ass/scripts/manage_lib/ass/shaders.py` (with `ass-desktop` loading precompiled bytecode and reading adjacent `.hlsl` metadata via `shader_compiler.c`, and `ass-mod-shader-hotreload` usable for live HLSL iteration).
- Implement effects as generic reusable filters under `data/shaders/filters/` whenever possible (extending filter input metadata/channels if needed for SDF/distance masks): outline, soft/hard drop shadow, 3D extrusion, linear/radial/chrome/rainbow/gold gradients, neon glow, and the chosen geometric deformations.
- Expose curated **Retro Text FX** presets (original creations inspired by 90s/2000s retro styles such as *Retro Chrome*, *Synthwave Neon*, *Rainbow Arch*, *3D Extruded*, *Beveled Gold*, and *Drop Shadow*, avoiding trademarked *WordArt* naming) with simple primary controls and a collapsible advanced section.

### Validation Milestone (Before Animations)

- Add CPU unit tests covering `HarfBuzz` shaping, `FriBidi` RTL runs, UTF-8 edge cases, empty/oversized strings, color emoji fallback, and cache invalidation.
- Validate rendering and visual screenshots across Linux (Vulkan), Windows (D3D12), and macOS (Metal), and tune UX and performance before starting animations.

### GPU Animations and Audio Reactivity

- Implement GPU-only animations driven by `UboFrameGlobals.time` (clamped across OS sleep wake-ups per `REQ-FUNC-041`):
  - Horizontal ticker scroll (continuous loop with configurable separator, or ping-pong) and vertical credits scroll.
  - Animated wave, breathing/zoom, glitch/shake, periodic shine sweep, and typewriter reveal.
  - Audio reactivity via `builtin:audio` (wave amplitude, neon glow, and scale pulse).
