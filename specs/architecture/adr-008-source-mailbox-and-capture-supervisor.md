# ADR-008: Lock-Free Depth-1 Source Mailbox and Never-Die Capture Supervisor

- **Status**: Accepted (consolidated from `source_mailbox.c` and `capture_supervisor.c`)
- **Date**: 2026-12-14
- **Related Requirements**: `REQ-PERF-003`, `REQ-FUNC-009`

## Context

Real-world capture hardware (HDMI-to-USB UVC capture cards, webcams running at 29.97/59.94 FPS) produces frames asynchronously on independent hardware clocks and can stall or unplug mid-stream.

Calling source update callbacks directly on the render thread or replacing GPU textures without fence synchronization causes frame stalls, CPU YUV conversion overhead, and premature buffer recycling while the GPU is still sampling a frame.

## Decision

Decouple asynchronous video capture and hardware decoding from the compositor through a lock-free GPU mailbox and per-device capture workers:

- **Lock-free depth-1 GPU mailbox (`Drop-Oldest / Sample-and-Hold`)**:
    - Each asynchronous source owns a small pool of 3 to 4 frame slots (`ass_video_frame_slot_t`: per-plane texture handles, format/colorimetry, `frame_seq`, `capture_pts_ns`, timeline semaphore, and release callback).
    - The producer publishes new frames via an atomic exchange on `latest_slot`. Any unconsumed previous slot is recycled immediately (**Drop-Oldest**), capping latency strictly below one source period without frame queues.
    - During `ren_update_source_textures()`, the compositor performs a non-blocking `atomic_exchange(&mb->latest_slot, NULL)`. If a new frame arrived, it waits on `acquire_sem` on the GPU, runs the GPU YUV-to-RGBA pass, and pushes the previous slot onto a fence-backed retire list so `release_frame()` fires only after GPU completion.
    - When no new frame is available (such as a 30 FPS camera inside a 60 FPS scene), the compositor performs zero-cost **Sample-and-Hold** and skips redundant Source Filter re-execution unless `frame_seq`, filter parameters, or time uniforms changed.
- **Zero-copy GPU import and unified YUV-to-RGBA shader**:
    - `forksdl` (`FSDL_gpu_ext.h`) provides symmetric import primitives: Vulkan `VK_EXT_external_memory_dma_buf` with `VK_EXT_image_drm_format_modifier` on GNU/Linux, D3D12 `OpenSharedHandle` on Windows, and Metal `IOSurfaceRef` plane views on macOS.
    - Raw planar surfaces (`NV12`, `YUYV`/`YUY2`, `P010`) are imported as standard texture views (`R8`, `RG8`, `RGBA8`, `R16`, `RG16`) and converted to RGBA in a single cross-OS HLSL shader (`yuv_to_rgba.frag.hlsl`) supporting BT.601, BT.709, BT.2020, and limited/full range.
- **Separation of capture transport and hardware decoding**:
    - USB UVC compressed bitstreams (MJPEG, H.264) are captured on per-OS backends (`platform/{linux,windows,macos}/`) and decoded on the GPU (VA-API/NVDEC on GNU/Linux with `libjpeg-turbo` SIMD fallback for MJPEG; MediaFoundation `IMFDXGIDeviceManager` on Windows; AVFoundation/VideoToolbox `CVPixelBuffer` on macOS).
    - The renderer interacts with capture backends solely through the GPU mailbox, with a persistent mapped staging fallback only when no zero-copy handle exists.
- **Structured ECS source model and telemetry**:
    - Source configuration is split by responsibility (`AssSourceConfig`, `AssImageSourceConfig`, `AssVideoCaptureConfig` with `vid_pid`/`serial`/`bus_path` and rational FPS, `UboProceduralSurface`).
    - Runtime state uses ECS tags (`AssSourceVisible`, `AssSourceConnected`, `AssSourceDisconnected`, `AssSourceStalled`, `AssSourceZeroCopy`) and `AssSourceTelemetry` (native dimensions, measured FPS, `texture_age_ms`, dropped frame counter, active backend).
    - Flecs `EcsOnRemove` observers stop worker threads and release hardware descriptors automatically on entity deletion or profile switch.
    - Resolution solving distinguishes producer-driven sources (camera, capture, image, media) from canvas-driven sources (procedural shaders, mods).
- **Unified monotonic time and per-device concurrency**:
    - Procedural sources read `AssPacer.logical_time_sec` (`double`); asynchronous capture frames carry timestamps normalized to monotonic `SDL_GetTicksNS()` for telemetry and freeze watchdogs (never for temporal buffering).
    - On GNU/Linux, each active V4L2 source runs one event-driven worker blocked in `poll()` on `{ v4l2_fd, wakeup_eventfd }` so a stalled device never blocks another camera or the compositor. Windows (MediaFoundation) and macOS (AVFoundation) feed the same mailbox from native asynchronous callbacks.
    - A single OS hotplug monitor (`udev` netlink, `CM_Register_Notification`, `AVCaptureDeviceWasConnectedNotification`) handles plug/unplug events without active polling.
    - Sources transition across three activity states: `INACTIVE` (device closed), `HOT_STANDBY` (stream kept warm without GPU conversion or filters for instant scene cuts), and `LIVE` (actively consumed by a scene, transition, or clean feed).

## Consequences and Invariants

- **Invariant**: Capture threads must never touch Flecs ECS directly or hold locks across render-thread submission.
- **Invariant**: Producer buffers must never be recycled before the GPU command buffer fence retires.
- **Invariant**: A hung or unplugged capture device must trigger automatic watchdog recovery without stalling the compositor or other sources.
