# ADR-004: Pragmatic Multi-OS GPU Video Transport via `forksdl` and Strict CFR Metadata

- **Status**: Accepted (updated from strict 100% zero-copy on all OSes to pragmatic multi-OS policy)
- **Date**: 2026-12-14
- **Related Requirements**: `REQ-TECH-006`, `REQ-PERF-002`

## Context

Passing high-resolution 60 FPS video frames from `ass` to the out-of-process `ass-tx` encoder must keep frame latency well within the 16.6 ms budget without saturating memory bandwidth.

Upstream `SDL_gpu` does not expose cross-process GPU texture or timeline semaphore sharing. At the same time, cross-OS driver quirks on Windows and macOS make a pragmatic staging fallback preferable to blocking delivery when hardware interop is unavailable on a specific adapter.

## Decision

Extend `SDL_gpu` minimally via `forksdl` (`FSDL_GPU`) and enforce a pragmatic per-OS transport policy plus strict CFR container metadata:

- **Minimally invasive `forksdl` extensions**:
    - `ass-sdl` tracks upstream `SDL_gpu` with `SDL_` GPU symbols renamed to `FSDL_`.
    - External texture and semaphore sharing is strictly opt-in via `FSDL_PROP_GPU_DEVICE_CREATE_EXTERNAL_SHARING_BOOLEAN` and isolated in dedicated extension files (`FSDL_gpu_ext.h`, `FSDL_gpu_d3d12_ext.c`, `FSDL_gpu_metal_ext.m`).
- **Per-OS GPU transport and hardware encoders**:
    - **GNU/Linux (zero-copy mandatory)**: `ass` exports Vulkan `VK_EXTERNAL_MEMORY_HANDLE_TYPE_DMA_BUF_BIT_EXT` (`VK_IMAGE_TILING_LINEAR`) textures and `OPAQUE_FD` timeline semaphores over PipeWire nodes (`ass.v.<sink_id>`). `ass-tx` imports them into headless Vulkan for NVENC (CUDA interop) or VA-API (`DRM_PRIME_2`).
    - **Windows (zero-copy preferred, staging tolerated)**: `ass` exports D3D12 `D3D12_HEAP_FLAG_SHARED` textures and shared `ID3D12Fence` NT handles via `DuplicateHandle` over Named Pipe (`\\.\pipe\ass-tx-0`) for NVENC, Intel QSV, AMD AMF, or MediaFoundation (`h264_mf`, `hevc_mf`). A staging fallback is tolerated only if total frame time stays within the 16 ms budget.
    - **macOS (zero-copy preferred, staging tolerated)**: `ass` exports Metal `IOSurfaceRef` and `MTLSharedEvent` over Unix Domain Socket. `ass-tx` wraps `IOSurface` via `CVPixelBufferCreateWithIOSurface` for VideoToolbox (`h264_videotoolbox`, `hevc_videotoolbox`), with staging fallback tolerated within the 16 ms budget.
- **Strict CFR container metadata**:
    - `ass-tx` explicitly sets `stream->avg_frame_rate` and `stream->r_frame_rate` from `codec_ctx->framerate`, sets `frame->duration = 1`, and clamps `pkt->duration` to at least `1` before `av_packet_rescale_ts()`.
    - This prevents hardware encoders (such as Windows `hevc_mf`) from writing zero-duration trailing packets in MP4 `stts` atoms, guaranteeing strict CFR detection in NLEs such as Shotcut.

## Consequences and Invariants

- **Invariant**: GNU/Linux video transport between `ass` and `ass-tx` must remain zero-copy DMA-BUF with no CPU readback on the steady-state path.
- **Invariant**: Any Windows or macOS staging fallback must remain bounded inside the 16 ms frame budget (`REQ-PERF-002`).
- **Invariant**: Recorded `.mp4` and `.mkv` files must always carry valid strict CFR packet durations and stream frame rates.
