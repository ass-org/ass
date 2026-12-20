# Implementation Plan: `ass-tx` Multi-OS Video Completion (`macOS`, `Windows`, `Linux CPU`)

- **Recommended Model and Effort**: `Orchestrator (Neon)` or `Gemini Neon (High)` (with `Gemini Carbon (High)` review on GPU handle/fence lifetime)
- **Related Requirements**: `REQ-FUNC-001`, `REQ-TECH-005`, `REQ-TECH-006`, `REQ-TECH-023`, `REQ-PERF-002`, `ADR-003`, `ADR-011`
- **`manage_lib` Impact**: None (`ass-tx/meta/targets.toml` already drives Windows and macOS builds; retired `ass-tx-ingest` moves into `ass-broker` under Plan 1C)

Note: `ass` is pre-`1.0.0`, so breaking internal ABIs (`tx_platform.h`, `tx_encoder.h`, `ass_tx_protocol.h`, `encoder_*.h`) is acceptable provided all callers and implementations (including `ass-desktop` IPC clients if the protocol changes) are updated together.

## Architecture Overview and Current Status

`ass-tx` is the out-of-process headless GPU capture and encoding daemon (paired with the `ass-tx-ui` / `ass-companion-ui` recovery interface). Under `ADR-011`, the former one-shot `ass-tx-ingest` helper is retired and its HTTPS ingest negotiation moves into `ass-broker`.

| Platform | Video Transport and Consumer | GPU Hardware Encode | Audio Capture and Encode | Build System |
| --- | --- | --- | --- | --- |
| **Linux / SteamRT** | PipeWire (`Video/Sink`, DMA-BUF + Timeline Semaphores) in `ass-tx/platform/linux/pw/pw_sinks.c` and `vk_consumer.c` | CUDA/NVENC (`OPAQUE_FD`) + VA-API (`DMA_BUF`) in `ass-tx/src/tx/encoder.c` | Done: PipeWire `Audio/Sink` + `pw_registry` auto-routing (`default_capture`, `default_monitor`, `process:<name>`) + `shm:<id>` -> N-to-1 float32 mixer + ASRC -> AAC | Meson (`ass-tx/meson.build`) |
| **Windows** | D3D12 shared NT handles -> staging readback -> `sws_scale` in `ass-tx/platform/windows/d3d12_consumer.c` | CPU `sws_scale` -> FFmpeg only (no D3D11VA/D3D12 zero-copy yet) | Done (needs HW verification): WASAPI capture/loopback/process-loopback + `shm:<id>` -> shared N-to-1 float32 mixer + ASRC -> AAC | MSBuild via `ass-tx/meta/targets.toml` |
| **macOS** | `ass-tx/platform/macos/metal_consumer.m` stub (`SDL_Delay(5)` in `ass_tx_platform_tick`) for video | `AV_HWDEVICE_TYPE_VIDEOTOOLBOX` init only; video slot functions are stubs | Done (needs HW verification): CoreAudio AUHAL + `AudioHardwareCreateProcessTap` + `shm:<id>` -> shared N-to-1 float32 mixer + ASRC -> AAC | Makefile / Xcode via `ass-tx/meta/targets.toml` |

### Completed Cross-Platform Foundation

- **Shared N-to-1 Float32 Mixer and Multi-Track AAC Encoding** (`ass-tx/src/tx/encoder.c`): platform-agnostic helpers (`ass_tx_open_audio_tracks()`, `ass_tx_encode_due_audio_tracks()`, `ass_tx_flush_audio_tracks()`) shared across Linux, Windows, and macOS slots using PI-controlled ASRC (`ass-tx/include/tx_audio_asrc.h`).
- **Shared Audio Mixer UI and Telemetry SHM** (`ass-tx/src/shared_ui/ass_audio_mixer_panel.hpp`, `ass_audio_mixer_panel.cpp`, `ass-sdk/include/tx/ass_tx_audio_shm.h`): identical ImGui mixer panel linked into both `ass-desktop` and `ass-tx-ui`, reading RMS/peak VU-meters from lock-free SHM with zero IPC socket traffic.
- **Event-Driven Control-Plane IPC** (`ass-sdk/include/tx/ass_tx_protocol.h`): `config_epoch` and orphan state pushed in `ASS_TX_MSG_STATS`, plus `ASS_TX_MSG_SHARED_VIDEO_SRC = 'V'`.
- **Public Modding and Muxing Hooks** (`ass-sdk/include/ass/ass_sdk.h`, `ass-sdk/include/tx/ass_tx_mod_audio_shm.h`): status/volume/mute/delay getters and setters, lock-free SHM PCM channel (`source = shm:<id>`), chapter markers, and segment splitting.

## Workstream A: macOS (`Metal` / `IOSurface` and `VideoToolbox` Video)

macOS audio capture and AAC encoding are already implemented; this workstream covers the remaining video transport and `VideoToolbox` slot encoder.

- **Files**: `ass-tx/platform/macos/encoder_macos.h`, `ass-tx/platform/macos/metal_consumer.m`, `ass-tx/src/tx/encoder.c` (add `#elif defined(SDL_PLATFORM_MACOS)` branch while keeping `#else` fallback), `ass-sdk/include/tx/ass_tx_protocol.h`, `ass-tx/include/tx_platform.h`.
- **Shared Video Frame Transport (`IOSurface` and Metal)**:
    - Extend `VideoStreamSlot` / `EncoderState` in `encoder_macos.h` with `IOSurfaceRef` / `id<MTLTexture>` / `CVPixelBufferRef` (and `cfr_start_ns` / `cfr_emitted_frames` matching `encoder_win32.h`).
    - Wire `ASS_TX_MSG_SHARED_VIDEO_SRC` to receive `IOSurfaceID` (`IOSurfaceLookup(iosurface_id)`) or Mach port (`IOSurfaceLookupFromMachPort`).
    - Implement video frame polling in `ass_tx_platform_tick()` (`metal_consumer.m`), driving CFR emission cadence matching `win32_cfr_slot_timestamp_ns` / `linux_cfr_slot_timestamp_ns`.
    - Implement `ass_tx_platform_ensure_video_slot()`, `ass_tx_platform_set_sink_active()`, and video slot tracking in `ass_tx_platform_get_stats()`.
- **VideoToolbox Video Encoder Backend (`encoder.c`)**:
    - Implement `ass_tx_slot_encoder_reconfigure`, `destroy`, `encode_current`, `get_elapsed_ms`, `add_marker`, and `split_recording` for `SDL_PLATFORM_MACOS`, calling the shared audio helpers.
    - Open `h264_videotoolbox` / `hevc_videotoolbox` (with `AV_HWDEVICE_TYPE_VIDEOTOOLBOX` `hw_device_ctx` and `AV_PIX_FMT_VIDEOTOOLBOX` `AVHWFramesContext` or `CVPixelBuffer` wrapper / `sws_scale` fallback to `libx264`).
    - Loop over `state->slots[i]` in `ass_tx_gpu_encoder_shutdown()` before unloading `libav*`.

## Workstream B: Windows (`D3D12` / `D3D11VA` Zero-Copy Video)

Windows WASAPI capture/loopback and multi-track AAC muxing are already implemented and need hardware verification (`ass/remote.py ass-w10 verify`). This workstream upgrades video from CPU-readback-only to hardware zero-copy encoding where available.

- **Files**: `ass-tx/platform/windows/encoder_win32.h`, `ass-tx/platform/windows/d3d12_consumer.c`, `ass-tx/src/tx/encoder.c` (`#elif defined(SDL_PLATFORM_WIN32)`).
- **Tasks**:
    - Initialize `state->hw_device_ctx` in Win32 `ass_tx_gpu_encoder_init()` (`AV_HWDEVICE_TYPE_D3D11VA` or `AV_HWDEVICE_TYPE_D3D12VA` / `AV_HWDEVICE_TYPE_CUDA`) and unref it in `ass_tx_gpu_encoder_shutdown()`.
    - When `h264_nvenc` / `hevc_nvenc` / `h264_qsv` / `h264_amf` is selected and `hw_device_ctx` is available, attach `AVHWFramesContext` instead of forcing `sws_scale` CPU upload; keep `d3d12_readback_buf` and `sws_scale` as fallback for `cpu` / `libx264`.
    - Audit `ass_tx_probe_encoders()` in `encoder.c` so probed encoders match what the Win32 `reconfigure` path supports.

## Workstream C: Linux CPU Video Fallback (`libx264` / `libopenh264`, `REQ-TECH-023`)

Support software video encoding on Linux when no NVENC/VA-API GPU encoder is available or when the user selects `cpu`, `libx264`, or `libopenh264` in `VideoSinkConfig::encoder`.

- **Files**: `ass-tx/platform/linux/pw/encoder.h`, `ass-tx/platform/linux/pw/vk_consumer.c`, `ass-tx/src/tx/encoder.c` (Linux section).
- **Tasks**:
    - In `ass_tx_gpu_encoder_init`: if both `CUDA` and `VA-API` `av_hwdevice_ctx_create` fail, keep `libav*` loaded and mark CPU mode available (`state->hw_device_ctx == NULL`).
    - In `ass_tx_slot_encoder_reconfigure`: remove the early rejection for `cpu` / `libx264` / `libopenh264` and relax the `state->hw_device_ctx != NULL` precondition in CPU mode.
    - Create a host-visible, host-cached (`VK_MEMORY_PROPERTY_HOST_VISIBLE_BIT | VK_MEMORY_PROPERTY_HOST_CACHED_BIT`) staging `VkBuffer` sized `w * h * 4` for CPU-mode slots, record `vkCmdCopyImageToBuffer` from `slot->current_tex->image` (`VK_IMAGE_LAYOUT_GENERAL`), invalidate non-coherent ranges, run `sws_scale` (`AV_PIX_FMT_RGBA` -> `AV_PIX_FMT_YUV420P`), and encode via `libx264` / `libopenh264`.

## Verification Checklist

- **Linux**: `python3 ass/manage.py docs tx && python3 ass/manage.py build tx && python3 ass/manage.py test tx --without-gpu --stress`
- **Windows**: `python3 ass/remote.py ass-w10 verify` (`ass-tx.exe`, `ass-tx-ui.exe`, `tx_stress_tests.exe`)
- **macOS**: `python3 ass/remote.py lud-m2 verify` (or `python3 ass/manage.py build tx && python3 ass/manage.py test tx --without-gpu`)
