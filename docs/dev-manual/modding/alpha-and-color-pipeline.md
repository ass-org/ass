# Alpha, Texture Formats, and Color Spaces in ASS

This guide explains, without assuming any prior 3D or GPU graphics programming background, how transparency (*alpha*), texture formats, and color spaces work in **ASS (Advanced Streaming Software)**, along with the practical pitfalls to avoid when writing a native mod or an HLSL shader filter.

## The Basics: Pixels and Compositing

An image processed by a graphics card (GPU) is a grid of pixels. Each pixel holds 4 numbers between `0.0` (0%) and `1.0` (100%), or in 8-bit integers between `0` and `255`:

- **`R`, `G`, `B`**: amounts of Red, Green, and Blue light.
- **`A` (Alpha)**: opacity of the pixel (`0.0` = completely transparent, `0.5` = 50% semi-transparent, `1.0` = completely opaque).

**Compositing** means stacking several layers (for example: a video game in the background, a webcam on top, and a transparent web overlay with alerts and text) to produce the final frame sent to your stream.

## Straight Alpha vs Premultiplied Alpha

There are two conventions for storing a semi-transparent pixel in memory:

| Example: pure red at **50% opacity** | Stored values `(R, G, B, A)` | Meaning |
|---|---|---|
| **Straight (Unassociated) Alpha** | `(1.0, 0.0, 0.0, 0.5)` | The color stays untouched (`R = 1.0`) and opacity is stored separately (`A = 0.5`). |
| **Premultiplied (Associated) Alpha** | `(0.5, 0.0, 0.0, 0.5)` | The `R, G, B` channels are **already multiplied by `A`**: `(R*A, G*A, B*A, A)`. |

> [!NOTE]
> For a completely opaque pixel (`A = 1.0`), both formats are **strictly identical** (`R * 1.0 = R`). The difference only appears when a pixel has partial transparency (`0 < A < 1`) or is completely empty (`A = 0`).

### Why Straight Alpha Causes Dark Fringes

Imagine a crisp white logo on a transparent background that you resize, rotate, or blur:

- Pixel A (edge of the logo): opaque white -> `(1.0, 1.0, 1.0, 1.0)`
- Pixel B (right next to it, transparent): empty -> `(0.0, 0.0, 0.0, 0.0)`

When the GPU computes an intermediate pixel halfway between A and B (during bilinear filtering or Gaussian blur), it averages all 4 channels:

- **In straight alpha**:
  - The channel average is `(0.5, 0.5, 0.5, 0.5)`.
  - When drawing that pixel onto a white background, the straight-alpha blending formula (`src.rgb * src.a + dst.rgb * (1 - src.a)`) multiplies the gray `0.5` by `0.5` **a second time**, yielding `0.25 + 0.5 = 0.75`.
  - Result: a **dirty dark gray fringe** appears all around the white logo, even though you composited white onto white.
- **In premultiplied alpha**:
  - The channel average is `(0.5, 0.5, 0.5, 0.5)`, which accurately represents **white** premultiplied at 50% opacity.
  - The premultiplied blending formula (`src.rgb * 1.0 + dst.rgb * (1 - src.a)`) gives `0.5 + 1.0 * 0.5 = 1.0`.
  - Result: **pure white, zero fringes, mathematically exact**.

Beyond eliminating dark fringes during scaling, rotation, and blurring, premultiplied alpha provides two additional properties:

- **Associativity**: you can pre-composite a group of layers (or a nested scene) into a transparent intermediate texture, then place that result over a background, and get the exact same output as a flat stack.
- **Division-free ingestion**: converting a straight-alpha source to premultiplied alpha is a single multiplication (`rgb * a`), which is fast and cannot divide by zero. Conversely, unpremultiplying (`rgb / a`) an already premultiplied source loses precision in 8-bit textures.

## Alpha Conventions Across Video Sources

In a modern streaming application, external sources do not all follow the same convention:

| Source Type | Transparent? | Expected Alpha Convention | Practical Notes |
|---|---|---|---|
| **USB UVC Webcam / HDMI Capture Card** | No (opaque) | Opaque (`A = 1.0`) | YUV streams (`NV12`, `YUY2`, `P010`, `MJPEG`). No alpha channel. |
| **Full Display Capture (Monitor)** | No (opaque) | Opaque (`A = 1.0`) | Watch out for `BGRx`/`RGBx` formats where the `x` byte may be `0x00` or undefined depending on the driver; force `A = 1.0`. |
| **Window Capture** | Yes (shadows, rounded corners, transparent apps) | **Premultiplied Alpha** | Standard across all 3 OSes: Wayland/PipeWire (`wl_surface`), Windows WGC/DWM, macOS ScreenCaptureKit (`IOSurface`). |
| **Browser Source (CEF / Chromium)** | Yes (HTML/CSS/WebGL overlays) | **Premultiplied Alpha** | `OnAcceleratedPaint` outputs `BGRA8` premultiplied by Chromium's Skia/Viz compositor. |
| **Standard Video File (H.264, HEVC, AV1, VP9)** | No (opaque) | Opaque (`A = 1.0`) | Classic YUV streams. |
| **Transparent Video (stingers, transitions, animated overlays)** | Yes | **Codec-dependent** | **WebM VP8/VP9 + alpha**: straight alpha. **Apple HEVC with Alpha**: premultiplied alpha. **ProRes 4444 (`.mov`)**: straight or premultiplied depending on the export tool. |
| **Still Images (PNG, WebP, GIF)** | Yes | **Straight Alpha** | Standard PNG/WebP file format specification. |
| **Other 2D Engines / Inter-App Sharing** | Yes | Varies | Skia, Cairo, CoreGraphics, Direct2D, Syphon (macOS), often Spout (Windows) -> **premultiplied**. NDI -> usually **straight**. |

To handle all of these cleanly, ASS uses an **internal premultiplied alpha pipeline** (`REQ-TECH-004`) with an explicit flag (`ASS_SOURCE_FRAME_PREMULTIPLIED_ALPHA`) so every source declares its format on ingestion.

## What a Modder or Shader Author Must Know

In a premultiplied-alpha engine, an external developer encounters alpha conventions in 4 concrete places.

### Writing an HLSL Shader Filter (Code-Less Filters or Mods)

This is the most common case. The input texture `t0` received by the shader is in premultiplied alpha, and the shader output **must preserve the invariant** `0 <= R, G, B <= A <= 1`.

- **Spatial filters (blur, displacement, distortion)**: a weighted average (`accum += tex.Sample(...) * weight`) is **directly exact** in premultiplied alpha. Pitfall: if your filter manually modifies or restores the alpha channel (for example, blurring RGB without blurring alpha), never return a pixel where `rgb > a`, or it will render as an **unintended additive glow** over the scene.
- **Nonlinear or offset color filters (contrast, additive brightness, gamma, 3D LUT, hue/HSV)**: you must **unpremultiply before the math, then premultiply again at the end**:
  ```hlsl
  // Conceptual example using ASS helpers (#include "utils.hlsl")
  float4 src = InputTex.Sample(InputSampler, input.uv);
  float3 rgb = ass_unpremultiply(src); // (src.a > 1e-5) ? (src.rgb / src.a) : 0
  // ... apply contrast, gamma, or 3D LUT on rgb ...
  return float4(saturate(rgb) * src.a, src.a);
  ```
  Without unpremultiplying, a formula such as `(rgb - 0.5) * contrast + 0.5` turns a transparent pixel `(0, 0, 0, 0)` into `(0.25, 0.25, 0.25, 0.0)`, which adds a **luminous gray veil** over the entire scene. Similarly, sampling a 3D LUT with premultiplied semi-transparent pixels produces overly dark colors.
- **Filters that draw graphics on top of the source** (such as a webcam frame like `cam_frame`, a border, or a vignette): instead of a plain `lerp(src.rgb, overlay.rgb, alpha)` (which does not combine transparencies properly), use Porter-Duff Source-Over:
  ```hlsl
  float4 overlay_premul = float4(overlay_rgb * overlay_alpha, overlay_alpha);
  return overlay_premul + src * (1.0 - overlay_premul.a); // ass_blend_over(src, overlay_premul)
  ```
- **Reducing overall pixel opacity**: always multiply **all 4 channels** (`col *= opacity`), never just `col.a *= opacity`.
- **Auxiliary data textures (`@texture` in a filter, such as a LUT image)**: these helper assets are **not** premultiplied by the engine and remain raw data.

### Writing a Custom Source Mod (`ass_source_sink_publish_frame`)

- **Opaque sources** (`A = 1.0` everywhere, such as `ass-mod-projectm`): there is no visual difference; setting `ASS_SOURCE_FRAME_PREMULTIPLIED_ALPHA` simply skips an unnecessary conversion pass.
- **Transparent sources**: by default (flag unset), ASS treats the source as straight alpha and premultiplies it automatically (`rgb *= a`). If your underlying renderer already outputs premultiplied alpha (for example CEF, Skia, or window capture), set `ASS_SOURCE_FRAME_PREMULTIPLIED_ALPHA`.

### Displaying a Transparent Texture in a Mod's Dear ImGui Window

- Dear ImGui draws its interface (text, buttons, icons) using straight-alpha blending (`SRC_ALPHA, ONE_MINUS_SRC_ALPHA`).
- If a mod displays a transparent premultiplied source texture (such as a browser-source interaction window) with raw `ImGui_Image()`, the GPU multiplies the color by alpha a **second time** (`rgb * a * a`), darkening all semi-transparent areas.
- Always use the dedicated `ass-sdk` helper `ass_ui_image_premul()`, which temporarily switches ImGui blending to `ONE, ONE_MINUS_SRC_ALPHA` over a transparency checkerboard.

### Writing a Procedural Generator Shader (`procedural_surface`)

- UI color pickers (`ColorEdit4`) provide colors in straight alpha. Premultiply your key colors before interpolating them in a transparent gradient.

## Linear Space (> 8-Bit) vs sRGB: Should ASS Composite in Linear?

A common question when designing a compositing engine is: *"If we use premultiplied alpha for mathematical accuracy, shouldn't we also work in linear light space with more than 8 bits?"*

### What Are Gamma/sRGB and Linear Space?

The human eye distinguishes brightness differences much more finely in **dark tones** than in **bright tones**.

- **Gamma / sRGB**: to avoid wasting the 256 levels of an 8-bit byte, standard images (PNG, JPEG, SDR displays, BT.709 video, the web) apply a nonlinear compression curve called a **gamma curve** (sRGB / BT.709). A stored value of `0.5` does not represent 50% physical light, but roughly **21% physical light** (`0.5^2.2 ≈ 0.21`).
- **Linear space**: `0.5` actually means 50% physical light.

### Why Linear Requires More Than 8 Bits (`RGBA16F`)

Storing linear light in only 8 bits (`0..255`) leaves almost no distinct values for dark tones, causing severe visible **banding** in dark gradients. Working in linear space therefore requires **16-bit floating-point textures (`R16G16B16A16_FLOAT` / `RGBA16F`)**, which:

- **Doubles** VRAM usage and memory bandwidth (8 bytes/pixel instead of 4) on every intermediate texture.
- **Enables HDR**: allows values above `1.0` (needed for HDR and physical highlights) and eliminates banding across multi-pass filter chains.

### Why Linear Complicates Shaders and Breaks Web Overlays

Unlike premultiplied alpha (which is almost purely beneficial), an internal linear `RGBA16F` pipeline has major ergonomic costs for shader authors and streamers:

- **Incompatibility with most existing shaders** (Shadertoy, OBS filters, ReShade, HLSL tutorials): in linear space, perceptual middle gray is `0.18` instead of `0.5`, so a classic contrast formula `(rgb - 0.5) * contrast + 0.5` wrecks the image. Standard 3D LUTs (PNG or `.cube`) are calibrated in sRGB/Rec.709 and would require converting `linear -> sRGB -> LUT -> linear`. UI color pickers (`ColorEdit`) output sRGB and look washed out if written directly as linear. A reflexive `saturate(rgb)` silently clips HDR values above `1.0`.
- **Visual shift on text and web overlays (CEF / CSS / Figma)**: browsers (Chrome/CEF), anti-aliased fonts, Figma, Photoshop, and streaming overlays (StreamElements, Streamlabs) are authored and tested for **sRGB compositing**. Compositing anti-aliased text or a CSS drop shadow at `alpha = 0.5` in linear space makes text visibly thicker on dark backgrounds (and thinner on light backgrounds), because `0.5` in linear corresponds to ~`0.73` in sRGB.

### Case Study: Why OBS Has Duplicate `_linear` Shaders and APIs

In OBS Studio, many shaders and APIs exist in two variants (`Draw` vs `DrawLinear` / `*_linear`, `GS_CS_SRGB` vs `GS_CS_709_EXTENDED` / `GS_CS_709_SCRGB`, `obs_source_process_filter_begin_with_color_space`). This complexity came from three combined causes introduced with HDR support (OBS 28):

- **GPU hardware limit**: 8-bit textures have a hardware format `R8G8B8A8_UNORM_SRGB` that converts `sRGB <-> linear` for free on read/write. By contrast, **`R16G16B16A16_FLOAT` (required for HDR) has no hardware `_SRGB` variant**, so conversions must be written manually in shaders.
- **Mixed HDR + SDR scenes**: an HDR streamer captures a Rec. 2100 PQ game (`RGBA16F` linear) while overlaying a BT.709 webcam and SDR web overlays.
- **Backward compatibility**: OBS had to keep 10 years of existing SDR plugins and filters rendering identically.

### Strategic Direction for ASS

- **Short and medium term (SDR)**: stay on **`R8G8B8A8_UNORM` SDR + Premultiplied Alpha**. This delivers all benefits of premultiplied alpha (zero fringes, clean blurs, native ingestion of CEF and window captures) while keeping VRAM bandwidth low, web/CSS overlays 100% faithful, and Code-Less HLSL filters approachable.
- **Long term (end-to-end HDR)**: moving to linear `R16G16B16A16_FLOAT` only makes sense alongside full HDR support (`ass-desktop` + 10-bit PQ/HLG encoding in `ass-tx` + tone-mapping). Because ASS parses `// @filter` annotations and compiles HLSL into native shader bytecode, the engine can later negotiate formats and inject conversions automatically (`REQ-TECH-015`) instead of forcing shader authors to maintain two manual variants.

## Current ASS Pipeline Summary

```mermaid
flowchart TD
    subgraph SRC["Incoming Sources"]
        S_IMG["Disk Images (PNG/WebP/GIF)\nSDL_image -> RGBA32 (premultiplied on load)"]
        S_YUV["UVC Capture / Video\nNV12 (R8+R8G8) | YUY2 | P010 (R16+R16G16)\nBT.601 / BT.709 / BT.2020 (Limited/Full)"]
        S_GPU["Custom Sources (e.g. projectM, CEF)\nRGBA8 / BGRA8"]
    end

    subgraph CORE["ASS Internal Pipeline (SDR Gamma-Encoded, Premultiplied Alpha)"]
        ING["yuv_to_rgba.frag.hlsl / CPU upload\nConvert & normalize to R8G8B8A8_UNORM (premul)"]
        FLT["Filters & Scratch Ping/Pong\nR8G8B8A8_UNORM (premul)\n(+ audio R8_UNORM 512x32)"]
        COMP["Scene Compositing (layer_pipeline)\nR8G8B8A8_UNORM, opaque bg a=1.0\nPorter-Duff ONE / ONE_MINUS_SRC_ALPHA"]
    end

    subgraph OUT["Outputs"]
        UI["Window Swapchain & Projectors\nFSDL_GPU_SWAPCHAINCOMPOSITION_SDR\nDear ImGui (ass_ui_image_premul for previews)"]
        TX["Zero-Copy Export to ass-tx\nLinux/Win: R8G8B8A8_UNORM\nmacOS: B8G8R8A8_UNORM (IOSurface)\n-> NV12 / YUV420P / CUDA RGBA Encoding"]
        PNG["Async PNG Screenshots\nUnpremultiply -> SDL_PIXELFORMAT_RGBA32"]
    end

    S_IMG --> ING
    S_YUV --> ING
    S_GPU --> ING
    ING --> FLT --> COMP
    COMP --> UI
    COMP --> TX
    COMP --> PNG
    FLT --> PNG
```

### Summary of Codebase Choices

- **Canonical internal texture format**: `FSDL_GPU_TEXTUREFORMAT_R8G8B8A8_UNORM` everywhere (converted sources, ping/pong filters, scratch pairs, overscan, scene and stream render targets). No `*_UNORM_SRGB` or `R16G16B16A16_FLOAT` textures are used internally.
- **Audio visualization texture (reactive shaders)**: `FSDL_GPU_TEXTUREFORMAT_R8_UNORM` (`512x32`: 16 channels x `[FFT, Waveform]`).
- **Supported video ingestion formats (`ass_source_pixel_format_t`)**: `RGBA8`, `BGRA8`, `NV12` (`R8_UNORM` + `R8G8_UNORM`), `YUY2` (`R8G8B8A8_UNORM` macropixels at `width / 2`), and 10-bit `P010` (`R16_UNORM` + `R16G16_UNORM`, converted on ingestion to `R8G8B8A8_UNORM` SDR).
- **YCbCr to RGB matrices (`data/shaders/yuv_to_rgba.frag.hlsl`)**: color spaces `AUTO` (`>= 1280x720` -> BT.709, otherwise BT.601), `BT.601`, `BT.709`, and `BT.2020` (non-constant luminance, without HDR PQ/HLG tone-mapping yet); ranges `AUTO` (Limited default), `LIMITED` (16-235), and `FULL` (0-255); filter luma weights (`color_grade`, `color_lut`, `conv.hlsl`) use BT.709 / sRGB `(0.2126, 0.7152, 0.0722)`.
- **Swapchain and display**: `FSDL_GPU_SWAPCHAINCOMPOSITION_SDR` on the main window and secondary projectors.
- **Zero-copy transport to `ass-tx`**: `R8G8B8A8_UNORM` on Linux and Windows; `B8G8R8A8_UNORM` (`IOSurface`) on macOS. Stream targets clear with an opaque background (`a = 1.0`) before compositing, and `ass-tx` encodes to `NV12` / `YUV420P` (or CUDA `RGBA`).
- **Alpha convention**: 100% Premultiplied Alpha (`ONE`, `ONE_MINUS_SRC_ALPHA`) in `R8G8B8A8_UNORM` SDR, with automatic straight-to-premul ingestion, `ass_ui_image_premul()` in Dear ImGui, and unpremultiplication on async PNG readback.
