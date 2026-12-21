# `ass-sdk` Completeness & Friction Stress-Test

This document stress-tests `ass-sdk` and the **ADR-010** 3-tier architecture against **16 classic mod/plugin categories** that modders commonly build for streaming software (OBS, Meld, TouchDesigner, Twitch/YouTube ecosystems).

**Goal**: Identify where modder friction is low (joyful) vs where missing SDK primitives create exponential boilerplate or hard blockers.

---

## Friction Scale

| Rating | Meaning |
|---|---|
| **Low (Tier 1)** | Turnkey SDK descriptors/macros/HLSL; < 150 lines of glue; zero Flecs/IPC expertise needed |
| **Medium (Tier 2)** | Uses public Flecs traits/relationships (`ass_ecs_traits.h`), Before/After/Replace hooks, or SHM audio/AI hub |
| **High (Tier 3)** | Requires deep Flecs pipelines, custom out-of-process IPC/GPU ring, or platform-specific OS APIs |
| **Blocked** | Impossible cleanly today without a new host/SDK/IPC primitive in `ass-desktop` or `ass-tx` |

---

## 1. Stress-Test Matrix (16 Classic Mod Categories)

| # | Classic Mod Idea (Examples) | Feasibility (Draft → Target) | Friction | Primary SDK Surfaces Used | Exposed Gaps & Friction Drivers |
|---|---|---|---|---|---|
| 1 | **Pure GPU Post-Processing Filter** (Kawase blur, CRT, LUT, Retro Text FX) | **Yes** (Draft) | **Low (Tier 1)** | `@filter` / `@meta` HLSL, `ass_filter_register_template()`, `UboFrameGlobals`, `builtin:audio` | Smooth today; needs `REQ-TECH-015` explicit `(in, out)` pixel-format metadata for future HDR. |
| 2 | **Simple Native Video Source** (gradient, countdown, overlay generator) | **Yes** (Draft) | **Low (Tier 1)** | `ass_source_type_desc_t`, `ass_source_sink_publish_frame()`, `ASS_SDK_DEFINE_SETTINGS` | Draft requires manual `FLECS_META` + Safe Mode tag upgrade boilerplate (solved by ADR-010 Tier-1 macros). |
| 3 | **Audio-Reactive Visuals / Beat Detector** (FFT bars, reactive camera pulse) | **Partial → Yes** | **Low–Med (Tier 1–2)** | `ass_source_get_audio_channel_pcm()`, `ass_tx_audio_shm.h` (512-bin FFT), `AssTransformDelta` | Currently mono PCM only (`REQ-TECH-008` needs stereo); needs ADR-010 `AssTransformDelta` so pulsing doesn't fight gizmo/other mods. |
| 4 | **Out-of-Process Heavy Source** (CEF Browser, ProjectM, NDI, Syphon/Spout) | **Yes** (Draft) | **High → Med (Tier 2)** | `ass_gpu_import_shared_texture()`, `ass_tx_mod_audio_shm.h`, `host/<arch>/` | **High friction in draft**: every mod duplicates Win/Unix IPC + 4-slot DMA-BUF/DXGI/IOSurface ring + secret `.ini` (`REQ-TECH-008`). |
| 5 | **AI / Computer Vision Filter or Auto-Framing** (background removal, face-pan) | **Broken → Med (Tier 2)** | **Medium (Tier 2)** | `ass_ai_session_*` (ONNX hub), `ass_filter_register_template()`, `AssTransformDelta` | **Broken in draft stubs**: `ass_ai_*` symbols are missing from `ass_engine_stub.c` and `.def` (`REQ-TECH-007`). |
| 6 | **Core Scene Transition Improvements** (OBS Move-Transition parity) | **Core Feature** | *(Core)* | `AssScene`, `AssLayer`, `AssTransform2D` | **Core feature, not a mod** (`REQ-FUNC-005`): draft has UX issues with fragmented per-scene in/out delays causing hard-to-predict asymmetries. |
| 7 | **Automatic Scene Switcher / Macro Engine** (window-title or hotkey triggers) | **Yes** (Draft) | **Medium (Tier 2)** | `ass_timeline_exec()`, Flecs queries, `ass_mod_render_ui()` | Needs public `AssActiveScene` / `AssWindowFocus` traits; modders shouldn't parse raw timeline text strings for ECS events. |
| 8 | **Soundboard / TTS / Alert Audio Player** (play `.wav`/`.ogg` to stream + monitor) | **Yes** (Draft) | **Low–Med (Tier 1–2)** | `ass_mod_audio_create()`, `ass_mod_audio_push_pcm()`, `ass_tx_add_chapter_marker()` | Works via `shm:<id>` ring, **but** no SDK audio decoder helper (`dr_wav`/FFmpeg) and no automatic "monitor + stream" routing preset. |
| 9 | **In-Stream Interactive Overlays & Mini-Games** (chatbox, stream pet, polls) | **Gap → Yes** | **Medium (Tier 2)** | `ass_source_type_desc_t`, `AssViewerTrigger`, `ass_ui_image_premul()` | Missing unified `AssViewerTrigger` event bus (`REQ-FUNC-019`) and mouse/keyboard hit-testing forwarding to canvas sources. |
| 10 | **Twitch / YouTube / Kick Chat & Event Integration** (alerts, channel points) | **Hard → Med (Tier 2–3)** | **High → Med** | `AssViewerTrigger`, mod secret store, `ass-sdk` HTTP/WS or bundled lib | **Gap**: `ass-sdk` has **no** HTTP/WebSocket client or mod secret store (`REQ-TECH-008`), forcing each mod to bundle libcurl/TLS + custom `.ini` secrets. |
| 11 | **Remote Controller / StreamDeck / Mobile Companion** | **Partial → Yes** | **Low–Med (Tier 2)** | Flecs REST/WebSocket (`REQ-FUNC-020`), `ass_tx_get_status()`, `REQ-SEC-010` | REST exists, **but** needs auth/capability scoping (`REQ-SEC-010`) and stable documented JSON/ECS paths (`ass_ecs_traits.h`). |
| 12 | **Auto-Chaptering / Replay-Buffer Trigger / Multi-Recorder** | **Partial → Yes** | **Low–Med (Tier 1–2)** | `ass_tx_add_chapter_marker()`, `ass_tx_split_recording()`, `ASS_FEED_SOURCE_CLEAN` | Chapter/split work, **but** no SDK API to start/stop individual sinks or trigger a circular **Replay Buffer** in `ass-tx`. |
| 13 | **Local Media / Replay File Player** (MP4/MKV playback with A/V sync) | **Gap** | **High (Tier 3)** | `ass_source_sink_publish_frame()`, `ass_mod_audio_push_pcm()` | Mods cannot reuse `ass-tx`'s dynamically loaded FFmpeg (`tx_libav.c`) without bundling their own FFmpeg; better as native source (`REQ-FUNC-010`). |
| 14 | **Inline Audio DSP / VST-Style Filters** (RNNoise, EQ, compressor, sidechain ducking) | **Intentional Non-Goal** | **N/A (External)** | *(Delegated)* | **Intentional anti-NIH choice** (`REQ-FUNC-028`): delegated to external OS tools (EasyEffects on Linux, etc.) + practical User Guide instead of rebuilding a weak DSP host. |
| 15 | **Virtual Camera Output** (`vdo.ninja`/Zoom/Discord virtual webcam) | **Gap (P2)** | **Low Priority** | *(ass-tx loopback)* | Tracked as low-priority `REQ-FUNC-029` (OS video loopback in `ass-tx` across PipeWire/v4l2loopback, Win, macOS). |
| 16 | **Multi-RTMP / Custom Stream Output / Replay Buffer** | **Native in `ass-tx`** | *(Core / Pipe)* | `ASS_TX_MSG_REPLAY_SAVE`, generic `NUT`/`FFV1` pipe | **Intentionally native in `ass-tx`** (`REQ-FUNC-030`, `REQ-FUNC-032`): encoders/muxers stay rock-solid in `ass-tx`; power users/mods get a generic `FFV1`/`NUT` pipe for external `ffmpeg` and an SDK trigger for Replay Buffer. |

---

## 2. Key Takeaways: Highest-ROI Improvements Exposed by This Stress-Test

1. **Fix the silent Tier-1/Tier-2 blockers first**:
   * Export `ass_ai_*` in SDK stubs (`REQ-TECH-007`).
   * Ship `ASS_SDK_DEFINE_SETTINGS` + `ass_ecs_traits.h` so Tier-1/Tier-2 mods stop duplicating Flecs/Safe Mode boilerplate (ADR-010).
   * Add generic out-of-process **IPC + GPU ring + mod secret store** helpers (`REQ-TECH-008`)—this single step cuts `browser-source`-class mod complexity by ~70%.
2. **Decide explicitly on the remaining "Blocked" / low-priority items**:
   * **Inline Audio DSP**: Intentionally **not** built into `ass-tx` (`REQ-FUNC-028` documents external tools like EasyEffects instead).
   * **Virtual Camera / Video Loopback**: Tracked as low-priority `REQ-FUNC-029` in `ass-tx`.
   * **Replay Buffer / Multi-RTMP**: Decide whether `ass-tx` should expose `REPLAY_SAVE` / custom sink hooks or handle Multi-RTMP natively.
3. **Connectivity for interactive mods (Chat / Twitch / Webhooks)**:
   * Providing a small async HTTP/WebSocket helper (or recommending a blessed C library) + host mod secret store removes the biggest barrier to Twitch/YouTube/overlay mods.
