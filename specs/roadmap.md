# Milestone Roadmap (`/mnt/ass/bs/` Reboot → `v1.0.0`)

This roadmap sequences the 93 requirements in `requirements/*.toml` into concrete, verifiable milestones for the clean-slate reboot in `/mnt/ass/bs/`.

---

## M1 — Rock-Solid Core Foundation *(Architecture, Safety & Zero-Drift Baseline)*

**Goal**: Prove the multi-process security & rendering spine on Linux with zero memory leaks and zero secret leaks before building broad UI features.

* **Process & DSO Spine**:
  * Minimal-dependency root supervisor `ass-launcher` (`ADR-011`, `REQ-TECH-001`, `REQ-TECH-021` multi-instance socket/SHM/REST allocation).
  * 2-DSO split (`libass-engine` pure C11 + `libass-ui` C++17 sans `libstdc++`, `ass_ui.map` PLT elimination, `REQ-TECH-002`).
  * World-scoped `AssUiContext`, unbounded scratch containers, strict `cli.c` + bootstrap order, and `ProfileModel` validated ECS command layer (`REQ-TECH-003`, `REQ-TECH-018`).
* **Headless Engine & Secret Isolation**:
  * `ass-tx` headless daemon (Linux DMA-BUF zero-copy + `libx264` CPU fallback `REQ-TECH-023`, PI-ASRC audio `ADR-009`, strict CFR `REQ-TECH-005`).
  * `ass-broker` + `ass-companion-ui` skeleton with anonymous inherited handles, `PR_SET_DUMPABLE=0`, zero secret logging (`REQ-SEC-001`, `REQ-SEC-002`, `REQ-SEC-003`, `REQ-SEC-012`), and zero secret fields in `ass-desktop`.
* **Quality Gate**: Unit tests + Valgrind/ASan/UBSan 0 leaks (`REQ-PERF-006`), `manage.py specs all --check`, `manage.py lint --licenses`.

---

## M2 — Streamer-Usable Alpha *(Core Production Features & Multi-OS Parity)*

**Goal**: A streamer on Linux, Windows, or macOS can run a real live stream end-to-end with crash survival and Day-2..5 reliability.

* **Essential Sources & Composition**:
  * Native Screen/Window Capture (PipeWire Portal, Windows WGC-only, macOS ScreenCaptureKit) & Media source (`REQ-FUNC-010`).
  * Native Text Source (`FreeType` + `HarfBuzz` + `FriBidi`, categorized free fonts, Retro Text FX, `REQ-FUNC-025`).
  * Unified Motion-Design Move Transitions rework (`REQ-FUNC-005`, `animation-and-transition-model.md`) & Scene Editor fixes (`REQ-FUNC-006`).
  * Stream-ready default profile & showcase assets (`REQ-FUNC-037`).
* **Audio, Network & Resilience**:
  * Day-2..5 persistent audio wiring (`REQ-FUNC-026`), native Audio Monitoring + N-guest `vdo.ninja` mix-minus (`REQ-FUNC-033`), Stereo-to-Dual-Mono XLR split (`REQ-FUNC-036`), and live SHM VU meters in `ass-companion-ui` (`REQ-FUNC-002`, `REQ-FUNC-018`).
  * RTMP/SRT auto-reconnect, Live traffic-light health UI (`REQ-FUNC-039`), `ENOSPC` auto-stop isolation (`REQ-FUNC-040`), GPU device-lost rebuild (`REQ-TECH-020`), OS sleep inhibition + wake `dt` clamp (`REQ-FUNC-041`), and UI hang watchdog (`REQ-PERF-009`).
* **Multi-OS Parity**: Windows & macOS `ass-tx` video encoding within 16 ms budget (`REQ-TECH-006`, `REQ-PERF-002`) + portable encoder auto-remapping (`REQ-FUNC-043`).

---

## M3 — Modder Ecosystem Beta *(SDK v2, Hackability & Trust)*

**Goal**: Third-party developers can build, hot-reload, and distribute cross-OS mods with low friction and clear security boundaries.

* **Clean `ass-sdk` v2**:
  * Zero internal symbol leaks in stubs, `ass_ai_*` exported, decoupled `ASS_SDK_ABI_VERSION`, FFI-friendly pure C11 (`REQ-TECH-007`, `REQ-TECH-013`).
  * Standardized out-of-process IPC + GPU ring primitives (`REQ-TECH-008`), unified cross-OS mod build (`REQ-TECH-009`), OS context sensors (`REQ-TECH-017`).
  * **ADR-010** 3-tier DX (`ass_ecs_traits.h`, `ASS_SDK_DEFINE_SETTINGS`, deterministic `Before/After/Replace` hooks, targeted UI extension slots, `REQ-TECH-014`).
  * `ass-mod-api-demos` bank + refreshed `ass-mod-skel-source` with CI template.
* **Mod Security & Power Features**:
  * Async in-process `.zip` extraction anti-Zip-Slip (`REQ-SEC-006`), declarative `<mod>.json` permissions (`REQ-SEC-005`), complete approval UI + `SPAWN_MOD_HOST` (`REQ-SEC-004`, `REQ-FUNC-047`), wired `Modal Safety Timeout` (`REQ-SEC-009`).
  * Native Replay Buffer (`REQ-FUNC-032`), Downstream Keyer & Regulatory Disclosure (`REQ-FUNC-034`), 3-option Safe Canvas Resize (`REQ-FUNC-048`), in-stream overlays & viewer events (`REQ-FUNC-019`).

---

## `v1.0.0` — Production Release *(Polish, Docs, Showcase & Community)*

**Goal**: Repeatable, trustworthy FOSS release ready for wide streamer & modder adoption.

* **Data Safety & Diagnostics**:
  * `schema_version` migrations (`REQ-TECH-022`), side-by-side USB upgrade wizard (`REQ-FUNC-021`), rolling profile backups + startup corruption modal (`REQ-FUNC-045`), broken-link relocate & orphan asset cleanup UI (`REQ-FUNC-046`), 1-click sanitized Diagnostic Bundle `.zip` (`REQ-FUNC-042`).
* **Docs, Showcase & Compliance**:
  * Static documentation site (`ass-project.org`) + 0-warning Doxygen API reference (`REQ-TECH-019`, `release-and-community.md`), per-OS External Audio DSP User Guide (`REQ-FUNC-028`), AGPLv3 source endpoint & hardened HTTP/Remote Helper auth (`REQ-SEC-010`, `REQ-SEC-011`).
  * Automated `ass-www` `.webp` + `@clip <name>` showcase pipeline & Asset+Profile packs (`REQ-FUNC-017`, `REQ-FUNC-038`).
* **Full Release Gate**: Multi-OS CI/remote verification (`remote.py all verify --parallel`), Valgrind, GPU functional suite, SPDX SBOM, sourceball + portable + distro packages.

---

## Post-1.0 / P2 Backlog *(High-Leverage Extensions)*

* Hybrid SDR/HDR shader `@meta` & render-graph solver (`REQ-TECH-015`).
* Instant Montage clean-feed + NLE/Blender project export (`REQ-FUNC-031`), Stream Delay (`REQ-FUNC-049`), Multi-RTMP / generic `FFV1`/`NUT` pipe (`REQ-FUNC-030`).
* Non-NN Smart Adaptive Green Screen (`REQ-FUNC-035`), Compute-Shader Particles & non-flattening layer groups (`REQ-FUNC-027`).
* Command Palette (`REQ-FUNC-022`), System Tray (`REQ-FUNC-044`), OS Video Loopback / Virtual Camera (`REQ-FUNC-029`), `vdo.ninja` Director polish (`REQ-FUNC-023`), WHIP/WebRTC, native `ass-broker` event/data widgets.
