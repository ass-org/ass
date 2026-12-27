# ADR-009: Resilient Audio Pipeline in `ass-tx` (OS Capture, SPSC Rings, PI-ASRC, and SHM Telemetry)

- **Status**: Accepted (formalized from `ass-tx/src/tx/tx_audio_mix.c`)
- **Date**: 2026-12-14
- **Related Requirements**: `REQ-FUNC-002`, `REQ-FUNC-003`, `REQ-PERF-004`

## Context

Audio glitches (pops, clicks, drift-induced underruns, or abrupt silence when the GUI restarts) are immediately noticeable to viewers and often more disruptive than a brief video freeze.

Capturing and mixing audio inside `ass-desktop` would drop audio whenever the compositor crashes or reloads a mod, and mixing multiple unsynchronized hardware audio clocks without drift compensation inevitably causes buffer overflow or underrun over multi-hour broadcasts.

## Decision

Host the entire audio capture, synchronization, mixing, and encoding pipeline inside the headless `ass-tx` process:

- **Out-of-process capture and mixing**:
    - `ass-tx` captures OS audio devices and per-application streams directly (PipeWire on GNU/Linux, WASAPI on Windows, CoreAudio on macOS) and mixes tracks into per-sink stereo `float32` planar streams (`48000 Hz` default).
    - Audio continues uninterrupted even when `ass-desktop` crashes, freezes, or restarts in Safe Mode.
- **Lock-free SPSC ring buffers**:
    - Real-time OS audio callbacks push PCM frames into lock-free single-producer/single-consumer (SPSC) ring buffers with zero heap allocation or mutex contention on the audio callback thread.
- **Per-track PI-ASRC clock-drift controller**:
    - Each mixed track runs a `libswresample` polyphase resampler pre-initialized with compensation support before sample 0 so the first drift adjustment introduces zero transient glitch.
    - A proportional-integral (PI) controller continuously measures ring fill level and applies smooth resampling compensation (bounded to `+-1000 ppm`) to absorb crystal clock skew between microphones, capture cards, and the encoder clock.
- **Click-free 5 ms crossfades**:
    - Mute/unmute transitions, track start/stop, and underrun recovery apply a short 5 ms linear/cosine fade envelope to eliminate audible clicks and DC pops.
- **Low-overhead seqlock SHM telemetry**:
    - `ass-tx` publishes per-track peak/RMS VU levels, clip indicators, and drift metrics into shared memory protected by a lock-free seqlock at roughly 60 Hz.
    - Both `ass-desktop` and `ass-tx-ui` read metering data without blocking the audio mixer or flooding the control IPC socket.

## Consequences and Invariants

- **Invariant**: Real-time OS audio capture callbacks must remain lock-free and allocation-free.
- **Invariant**: Audio capture, mixing, and encoding stay inside `ass-tx` so compositor crashes never interrupt broadcast audio.
- **Invariant**: Metering consumers (`ass-desktop` and `ass-tx-ui`) read VU telemetry from the seqlock SHM segment rather than polling the control IPC channel at 60 Hz.
