# Actors, Non-Actors & Core Values

This document defines **who** ASS is built for, **what is out of scope**, and **which non-negotiable values** guide every requirement and code-change review.

---

## 1. Target Actors

### `ACT-MODDER` — Native & Multi-Language Mod Developer
* **Role in the ecosystem**: The primary engine of ASS adoption. Streamer adoption depends on a rich, hackable, and reliable mod ecosystem.
* **Technical profile**: C/C++ or HLSL shader author, or developer targeting FFI bindings (Zig, scripting languages, Flecs scripts) across Windows, macOS, and Linux.
* **Core needs**:
  * A standalone `ass-sdk` compilable without checking out or building `ass-desktop`.
  * A clean, FFI-friendly pure C11 ABI without internal symbol leaks or patch-level ABI breakage.
  * Fast iteration (shadow-copy hot-reload preserving ECS state, off-main-thread shader hot-reload).
  * Composable extension hooks (**Before / After / Replace** + targeted UI extension slots) so ASS is maximally hackable without creating inter-mod conflicts.
  * Reusable SDK primitives (out-of-process IPC, GPU texture ring, host paths, stereo PCM, mod secret store) and a unified cross-OS mod build.

### `ACT-STREAMER` — Desktop Streamer & Content Creator
* **Role in the ecosystem**: End-user on Windows, macOS, and Linux, seeking an intuitive, "all batteries included", Photoshop-like and game-like creative tool.
* **Key differentiating value**:
  > *"I can take risks with video, mods, or shaders: my stream and audio will never drop."*
* **Core needs**:
  * Uninterrupted video (CFR freeze-frame) and audio (OS capture + mixing isolated in `ass-tx`) when `ass-desktop` crashes, with smooth recovery via `ass-companion-ui` and Safe Mode.
  * "All batteries included" out-of-the-box experience: native screen/window/media/camera capture, multi-canvas (16:9 + 9:16), HLSL filters, and built-in multi-streamer / remote guest helpers (e.g., `vdo.ninja` / WebRTC).
  * Live-hackable streams: in-stream mod overlays (chatboxes, mini-games), viewer-triggered scene alterations, and optional live assistance from a trusted remote helper over REST/WebSocket.
  * Effortless portability (USB-stick / leased computer / LAN events) and a safe side-by-side duplication upgrade wizard.
  * Strict protection of stream keys (never exposed in logs, profiles, ECS, or mods).

### `ACT-AUTOMATION` — Power-User, Release Maintainer & `ass-www` Showcase
* **Role in the ecosystem**: Advanced user and project maintainer automating QA and release communications.
* **Core needs**:
  * Deterministic timelines, CLI/env flags, Flecs REST API, and named-widget UI automation.
  * Automated release showcase pipeline for `ass-www`:
    * **workspace screenshots** (`ws-setup.webp`, `ws-sources.webp`, `ws-scenes.webp`, `ws-live.webp`).
    * **short feature clips (5–10 s)** (`dual-canvases`, `sources-wall`, `isolated-daemon`, other power features).
    * demo clip of any custom filter or transition (a curated searchable page may exist, every thumbnail have to be painless)
    * Up-to-date package/version/SHA-256 release manifest (replacing placeholders).
  * Multi-OS automated verification before commit/push via `manage.py` and `remote.py`.

---

## 2. Explicit Non-Actors / Out of Scope

* **Multi-operator broadcast studio / TV control room**:
  * No multi-operator tally/intercom, no heavy SDI/NDI broadcast-desk workflows, no multi-machine hardware failover.
  * Any architectural complexity justified solely by broadcast control-room workflows is rejected.

---

## 3. Core Values (`VAL-*`)

| Value ID | Name | Primary Actors | Operational Meaning (What a Diff Must Never Degrade) | Primary `REQ-*` Domains |
|---|---|---|---|---|
| `VAL-RESILIENCE` | Crash Survival & Continuity | `ACT-STREAMER` | A crash in `ass` (UI/mod/shader) never drops video encoding, audio capture/mixing, or RTMP/SRT/file muxing; clean recovery & Safe Mode are preserved. | `REQ-FUNC`, `REQ-TECH` |
| `VAL-ECOSYSTEM` | Modder DX, Hackability & Clean ABI | `ACT-MODDER`, `ACT-STREAMER` | `ass-sdk` stays standalone, FFI-clean, documented, and composable (Before/After/Replace hooks, in-stream UI, hot-reload) without boilerplate duplication. | `REQ-FUNC`, `REQ-TECH`, `REQ-SEC` |
| `VAL-PERFORMANCE` | Real-Time & Pragmatic Zero-Copy | `ACT-STREAMER`, `ACT-MODDER` | Stay within 16 ms budget (60 FPS); zero-copy on Linux nominal path; prioritize >100 µs usage-aligned wins (dynamic resolution, dual-PC laptop) over fragile micro-optimizations; never stall main thread. | `REQ-PERF`, `REQ-TECH` |
| `VAL-SECURITY` | Secret Isolation & Trust Hygiene | `ACT-STREAMER`, `ACT-MODDER` | Zero stream-key leaks (ECS, JSON, logs, IPC), safe archive extraction, explicit mod trust/permissions, authenticated remote helper. | `REQ-SEC` |
| `VAL-PORTABILITY` | Multi-OS Parity & USB Portability | `ACT-STREAMER`, `ACT-MODDER` | Consistent behavior across Linux/Windows/macOS, unzip-and-run USB portability, side-by-side safe config duplication. | `REQ-TECH`, `REQ-FUNC`, `REQ-PERF` |
| `VAL-AUTOMATION` | Determinism & Reproducibility | `ACT-AUTOMATION` | Headless/GPU tests, scripted timelines, `ass-www` showcase generation, and `manage.py` checks remain 100% automatable. | `REQ-FUNC`, `REQ-TECH` |
