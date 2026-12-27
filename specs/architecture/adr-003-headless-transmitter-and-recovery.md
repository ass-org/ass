# ADR-003: Out-of-Process Headless Transmitter (`ass-tx`) and Crash-Recovery Companion (`ass-tx-ui`)

- **Status**: Accepted
- **Date**: 2026-12-14
- **Related Requirements**: `REQ-FUNC-001`, `REQ-FUNC-018`, `REQ-TECH-005`

## Context

In live production, a crash or freeze in the GUI compositor, a shader hot-reload fault, or a native mod bug must never terminate an active RTMP/SRT broadcast or corrupt an ongoing local recording.

Running encoders inside the desktop UI process couples broadcast survival to ImGui, GPU preview rendering, and third-party native mods.

## Decision

Isolate encoding, muxing, streaming, and audio mixing inside a headless transmitter daemon paired with a lightweight recovery companion:

- **Headless transmitter (`ass-tx`)**:
    - Runs as an independent process supervised by `ass-launcher` (see [ADR-011](adr-011-supervisor-launcher.md)).
    - Links only SDL3 core utilities (threads, atomics, dynamic loading, logging) and dynamically loaded FFmpeg libraries (`libavcodec`, `libavformat`, `libavutil`, `libswscale`, `libswresample`).
    - Has zero `SDL_GPU`, Dear ImGui, or windowing dependencies.
- **Freeze-frame watchdog and orphan detection**:
    - Maintains a monotonic CFR encoding clock per active sink and repeats the last received GPU texture (`current_tex`) whenever `ass` stalls or disconnects.
    - Clean shutdown of `ass` sends `ASS_TX_MSG_CLIENT_BYE` (`'B'`).
    - If the IPC channel closes without `CLIENT_BYE` while any stream or recording is active, `ass-tx` enters orphan mode, starts an auto-stop countdown (`orphan_auto_stop_sec = 300` by default), and launches `ass-tx-ui`.
    - Audio mixing and capture continue uninterrupted inside `ass-tx` during compositor outages (see [ADR-009](adr-009-resilient-audio-pipeline.md)).
- **Standalone recovery companion (`ass-tx-ui`)**:
    - Lightweight SDL3 and Dear ImGui executable in `ass-tx` that connects to `ass-tx` as a secondary IPC client.
    - Displays the remaining orphan countdown (`+5 min` extension), per-video-sink `Stop` controls, per-audio-sink `Mute`/`Unmute` controls, `Stop All and Quit ass-tx`, and `Relaunch ASS`.
    - Exits automatically once `ass` reconnects and resumes control of the session.

## Consequences and Invariants

- **Invariant**: `ass-tx` must never depend on Dear ImGui, `libass-engine`, `libass-ui`, or windowing toolkits.
- **Invariant**: Disconnecting or crashing `ass` must keep active streams and recordings alive until either `ass` reconnects, the user stops them in `ass-tx-ui`, or the orphan countdown expires.
- **Invariant**: Even a crash before the first delivered frame (`current_tex == NULL`) must still allow the CFR loop to emit a valid fallback frame (`REQ-FUNC-001`).
