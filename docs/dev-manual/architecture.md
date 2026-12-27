# General Architecture

This page explains the architecture specified in [ADR Index](../specs/architecture/adr-index.md) and [DSO and ABI Contracts](../specs/architecture/dso-and-abi-contracts.md).

## Multi-Mode Path Resolution

All binaries except mods are always in the same `<ExecutableFolder>`.

We target Windows 10+, MacOS 15+, various GNU/Linux distro, SteamOS and even USB sticks, that do have divergent needs and best pratices for paths.

- **Portable Mode**: Isolates `assets/`, `mods/`, `config/`... under `<ExecutableFolder>/data/`.
- **System FHS Mode**: Separates read-only system data from user-writable state via `SDL_GetPrefPath` conforming to each OS best-pratices (Filesystem Hierarchy Standard).
- **Workspace Uninstalled Fallback**: is portable mode for devs, right after build from their IDE.

Portable mode is triggered by any of:

- `ass.tag` file present `<ExecutableFolder>`, containing one word: `portable`
- environment variable `ASS_PORTABLE=1`
- cmdline argument `--portable`

## Process and Topology

### Core processes

- [ass-launcher](#ass-launcher): Root supervisor, also routes unified logs and spawns verified mod hosts.
- [ass-broker](#ass-broker): Isolated secret vault and outbound-only HTTPS ingest daemon.
- [ass-remote-gw](#ass-remote-gw): On-demand hardened Remote Helper HTTP gateway and AGPLv3 source endpoint (zero vault secrets).
- [ass-companion-ui](#ass-companion-ui): Password prompting and recovery rescue UI
- [ass-desktop](#ass-desktop): Main studio application hosting the compositor, ECS world, UI, and mods.
    - `libass-engine`: Pure C11 moddable engine and video compositor library.
    - `libass-ui`: C++17 UI library owning the Dear ImGui core UI (`zero libstdc++`).
    - `libforksdl`: cross-OS texture sharing and timestamp queries (from `SDL_GPU`).
    - `mod_something`: Native code plugins (aka `mods`) to extend ass-desktop.
- [ass-tx](#ass-tx): Headless encoder and audio mixer handling live streaming and local recording.
    - `libav`: hardware video/audio encoding and container/protocol muxing.
    - `libforksdl`: here to import zero-copy GPU frames from `ass-desktop`.

### Mods processes

Mods can have a separated process producing video frames for example:

- [ass-browser-host](#ass-browser-host): Out-of-process Chromium Embedded Framework daemon.
- [ass-projectm-host](#ass-projectm-host): OpenGL WinAmp Milkdrop clone daemon for `ass-mod-projectm`.

They publish rendered frames back to `ass-desktop` over a 4-slot exportable GPU ring (GNU/Linux Vulkan DMA-BUF, Windows D3D11/D3D12 Shared `HANDLE`, macOS Metal `IOSurface`). They may produce sound that should be directly routed to `ass-tx`.

It it advised to do so in two cases:

- when it helps to not bloat `ass-desktop` or mix DSO versions or get multiple graphic contexts in the same process
- when it allows to not infringe AGPLv3 ASS software licence (mods DSO loaded from `ass-desktop` must comply licence)

### Dynamic Shared Objects

A **DSO** is a dynamically loaded chunk of compiled code, shipped as a library (`.so` on GNU/Linux, `.dll` on Windows, `.dylib` on macOS).

Loading is done either:

- by the OS for load-time dynamic linking (OS read the program's metadata and resolves)
- by the program at run-time (here with [SDL_LoadObject](https://wiki.libsdl.org/SDL3/SDL_LoadObject)) for mods or libav version tolerance


- `libass-engine`: owns and expose API to the Flecs ECS runtime, SDL3-based video compositor, HLSL sources and filters, pacer, and mod loader.
- `libass-ui`: owns Dear ImGui core desktop UI, `scene_editor`, and projectors. Exposes pure C `dcimgui` Dear Bindings for mod's UI integration.


## ass-launcher

- Spawns `ass-broker` first with private anonymous inherited channels
    - `socketpair` on POSIX / `PROC_THREAD_ATTRIBUTE_HANDLE_LIST` on Windows
- Spawns `ass-desktop` last with only a non-secret supervisor control pipe (zero broker/secret handles)
- Handles logging
- Handles `SPAWN_MOD_HOST` (for mods asking for a separate process)
- Links zero GPU, SDL3, Dear ImGui, FFmpeg, or Flecs libraries (pure C11 + OS primitives)

## ass-broker

- Holds OAuth tokens, stream keys, and in-memory vault material
    - `umask(0077)` on POSIX, `PR_SET_DUMPABLE=0` on GNU/Linux
    - hardened Runtime without `get-task-allow` on macOS
- Communicates exclusively over supervisor-inherited anonymous channels with zero inbound sockets
- Handles authenticated outbound-only HTTPS ingest negotiation
    - like twitch API to ask for multi-resolution negociation
- Scrubs all secrets with non-elidable zeroing (`ass_sup_secure_zero()`).

## ass-remote-gw

- Features remote control for ass-desktop, spawned on-demand only when Remote Helper is enabled
- Holds zero vault secrets or `ass-broker` handles
- Serves `GET /agpl-source` unauthenticated
- Enforces 6-digit PIN, `read` vs `control` capability scopes
- Proxies authorized requests to loopback Flecs REST (which defaults to `127.0.0.1:27750`).

## ass-companion-ui

Shows dialog to user when a prompt is needed or when `ass-tx` see an unexpected `ass-desktop` disconnect while have active outputs (streams or records).

## ass-desktop

- Main studio desktop application that runs on SDL3 using `SDL_MAIN_USE_CALLBACKS`
    - overview of high-level architecture in our `SDL_AppInit()`, `SDL_AppIterate()`
- Native-code mods built against `ass-sdk` are loaded by `ass-desktop`
    - loaded from shadow copies to allow hot-reloading even on Windows
- Manage data and behavior extensibility through an Entity Component System (ECS)
    - embedded Flecs v4.2 (Meta reflection, Units, Metrics, Stats, REST API)
- Implements the core UI in C++17 without using any libstdc++ types or features
    - embedded Dear ImGui v1.93.0-docking, exposes Dear Bindings for mods (C API)
- Does all video compositing with a rendering engine in C (`-std=gnu11`)
    - `SDL_GPU` multi-backend rendering pipeline, build-time precompiled native shaders
    - live HLSL hot-reload is possible via `ass-mod-shader-hotreload`
    - built-in RenderDoc In-Application capture API (Shift+F12 / timeline / CLI)
- Manages automated timeline execution (`timeline.c`) for tests and demo video clips
- Uses monotonic fixed-grid frame pacing (`pacer.c`) allowing `ass-tx` CFR video output
    - implements a stream-first dynamic UI governor
    - degrades UI/preview down to a 15 FPS floor before live streams drop frames
    - features a 150 ms resize-storm shield
    - uses an unconditional non-blocking `FSDL_AcquireGPUSwapchainTexture`

TODO: update per-thread high-level view below once real code integration happens

**Main / UI / Render Thread (`ass_main`)**:
```text
SDL_AppInit()
  ├── ass_ui_register()              # populate AssUiCallbacks seam
  └── ass_host_init()                # SDL GPU, Flecs world, paths, mod discovery

SDL_AppEvent()
  └── ass_host_event()               # ImGui + host shortcut/drop dispatch

SDL_AppIterate()
  └── ass_host_iterate()             # pacer, ecs_progress(), UI callbacks, ass_renderer_iterate_ex()

SDL_AppQuit()
  └── ass_host_quit()                # mod shutdown, Flecs ecs_fini(), GPU teardown
```

**Flecs Worker Pool (`ass_ecs_0..N`)**:
```text
ass_flecs_thread_entry()
  └── flecs_worker_loop()            # parallel ECS stage execution
```
**Async Log Thread (`ass_log`)**:
```text
ass_log_worker_thread()
  └── drain_log_ring_to_sink()       # lock-free ring flush to file/stderr
```
**Mod Shadow-Staging & Archive Extraction Threads (`ass_mod_stage`, `ass_mod_unzip`)**:
```text
ass_mod_staging_worker()
  └── stage_and_hash_mod_copy()      # shadow copy + SHA-256 verification + permission parsing
ass_mod_unzip_thread()
  └── ass_archive_extract_zip_safe() # async in-process miniz extraction (anti-Zip-Slip/symlink)
```
**Per-Source Capture Supervisor Threads (`ass_cap_*`)**:
```text
capture_supervisor_thread_fn()
  └── capture_poll_and_publish()     # V4L2/PipeWire/AVFoundation/MF -> source mailbox
```
**Screenshot Worker (`ass_png_save`, on demand)**:
```text
ren_screenshot_save_worker()
  └── encode_png_and_write()         # async GPU readback unpremultiply + PNG write
```
**Platform Hotkey / Hotplug Threads (`ass_ghk_x11`, `ass_ghk_win32`, `ass_v4l2_plug`)**:
```text
x11_hotkey_thread() / win32_hotkey_thread() / v4l2_hotplug_thread_fn()
  └── poll_os_events_and_queue()     # global hotkeys or device hotplug notifications
```
**Interactive Timeline Shell (`ass_tl_shell`, `--interactive` mode only)**:
```text
interactive_stdin_thread()
  └── read_and_enqueue_actions()     # stdin timeline commands
```

## ass-tx

ass-tx is the headless encoder of our project, receives zero-copy `FSDL_GPUTexture` handles from `ass-desktop`, manage the entire audio workflows and uses ffmpeg libraries to encode Constant-FrameRate (CFR) streams at Constant or Variable BitRate (CBR or VBR) with GPU-accelerated backends: NVENC, VA-API, QSV, AMF, MediaFoundation, VideoToolbox.

**Main / Control and Encode Loop**:
```text
main()
  ├── tx_init_subsystems()           # config, FSDL_GPU external import, FFmpeg, IPC server
  └── tx_main_loop()                 # tx_handle_ipc_messages(), frame pull, avcodec encode/mux
```

## ass-browser-host

Separate process used in `ass-mod-browser-source`.

**CEF Browser Main Thread (`TID_UI`)**:
```text
main()
  ├── cef_initialize()               # Alloy OSR + GPU ring setup
  └── cef_run_message_loop()         # OnAcceleratedPaint -> GPU blit -> MSG_FRAME_READY
```
**IPC Server Thread (`browser_host_ipc`)**:
```text
host_ipc_thread_fn()
  └── ipc_recv_and_dispatch()        # URL/secret/input messages -> CEF TID_UI tasks
```
**In-Process Mod Supervisor (`browser_ipc_sup` inside `ass-desktop`)**:
```text
browser_supervisor_thread_fn()
  └── ipc_recv_frame_ready()         # MSG_FRAME_READY -> ass_source_sink_publish_frame()
```

## ass-projectm-host

Separate process used in `ass-mod-projectm`.

**Main / OpenGL Render and IPC Loop**:
```text
main()
  ├── init_gl_and_projectm()         # OpenGL 3.3 Core context + libprojectM v4 + GPU ring
  └── host_render_and_ipc_loop()     # PCM/IPC poll, projectM render -> FBO blit -> PM_MSG_FRAME_READY
```

