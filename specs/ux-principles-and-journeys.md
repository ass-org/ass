# Philosophy, UX Principles & Core User Journeys

Related requirements: `REQ-FUNC-001`, `REQ-FUNC-002`, `REQ-FUNC-005`, `REQ-FUNC-008`, `REQ-FUNC-012`, `REQ-FUNC-014`, `REQ-FUNC-015`, `REQ-FUNC-021`, `REQ-FUNC-026`, `REQ-FUNC-037`, `REQ-FUNC-039`, `REQ-FUNC-040`, `REQ-FUNC-041`, `REQ-FUNC-043`, `REQ-FUNC-045`, `REQ-FUNC-048`, `REQ-SEC-004`, `REQ-SEC-009`.

---

## 1. Project Philosophy

1. **Collaborative, Non-Predatory Free Software**: ASS exists to expand plurality in libre streaming software and inspire peers (including OBS). We build in the open (AGPLv3) with honest engineering disclaimers rather than trying to "kill" or steal from other FOSS projects.
2. **A Creative Sandbox & Game for Streamers**: Streaming software should feel playful, hackable, and Photoshop-like—never fragile or intimidating. Streamers should feel safe taking visual/mod risks live because `ass-tx` keeps video and audio alive.
3. **Pragmatic Anti-NIH**: Do not rebuild inferior versions of mature external ecosystems (e.g., VST/audio DSP chains → EasyEffects User Guide `REQ-FUNC-028`; signed anti-cheat DLL injection → WGC + capture cards `REQ-FUNC-010`).
4. **Usage-Aligned Performance (>100 µs Wins)**: Prioritize architectural wins that save watts, PCIe bandwidth, and real frame time (`REQ-PERF-002`, `REQ-PERF-008`) over fragile micro-optimizations that break multi-OS maintainability.
5. **White-Box Data, Contract-Mediated Writes**: Flecs ECS makes the whole application inspectable and live-hackable while `ADR-010` keeps multi-mod composition conflict-free.

---

## 2. Core UX Principles

* **Broadcast Operations Console Language**: Align studio UI density, dark slate hierarchy, typography (`Plus Jakarta Sans` + `JetBrains Mono` + `Lucide`), color-blindness safeguards, mode-aware layout flexibility, and zero-shadow crispness with [`design-system.md`](design-system.md).
* **Traffic-Light Clarity + Technical Drill-Down**: Surface simple, color-blind-safe health indicators (green/yellow/red + shape/label, `REQ-FUNC-039`, `REQ-FUNC-041`) in Live mode; hide raw bitrate/RTT/queue/GPU scope telemetry behind 1-click detail popups.
* **Live-Safe by Default**: Editing a non-live scene never alters live output (`REQ-FUNC-008`). Destructive/structural actions (profile switch, canvas resize, unsaved exit, critical modals) are guarded by coarse locks, automatic rolling backups (`REQ-FUNC-045`, `REQ-FUNC-048`), and `Modal Safety Timeout` (`REQ-SEC-009`).
* **Zero Parameter Explosion**: Prefer motion-design presets and symmetric defaults over N×M per-layer/per-scene knobs (`REQ-FUNC-005`).
* **Focus Without Context Loss**: Right-click any mode button to borrow a dock from another workspace; `F10` hides side dockspaces; `F9` maximizes `ass-mod-browser-source` for live web controls (`backlog.md`).
* **Zero Secret Entry in `ass-desktop`**: All stream keys, OAuth flows, and Master Passwords are prompted strictly in `ass-companion-ui` (`ADR-011`).

---

## 3. Core End-to-End User Journeys

### Journey 1 — Minute-1 First Launch (`ACT-STREAMER`)
1. User unzips portable archive (or installs package) and launches `ass-launcher` (`ADR-011` root supervisor).
2. `ass-launcher` seeds the **stream-ready default profile & showcase assets** (`REQ-FUNC-037`) and starts `ass-tx`, `ass-broker`, and `ass-desktop`.
3. User enters `Setup`, picks camera/mic, configures stream destination (`rtmp://.../${twitch_key}`), and clicks **GO LIVE**; `ass-tx` detects the missing `${twitch_key}` and prompts once via **`ass-companion-ui`** (`REQ-SEC-012`).
4. Stream starts cleanly in minutes with a polished layout.

### Journey 2 — Day-2..5 Routine Stream (`ACT-STREAMER`)
1. User launches `ass-launcher`; audio devices and external DSP virtual outputs (e.g., EasyEffects) reconnect automatically with zero manual rewiring (`REQ-FUNC-026`, `REQ-FUNC-028`).
2. User switches to **Live** workspace (`REQ-FUNC-008`), monitors traffic-light health (`REQ-FUNC-039`), and streams while OS sleep is inhibited (`REQ-FUNC-041`).
3. If disk space drops critically during recording, a clickable notification opens the Record Stop popup and `ass-tx` auto-stops only the local file sink without touching the live stream (`REQ-FUNC-040`).

### Journey 3 — Mid-Stream Crash & Uninterrupted Recovery (`ACT-STREAMER`)
1. A buggy shader or experimental mod crashes (or freezes >5 s, `REQ-PERF-009`) `ass-desktop`.
2. **`ass-tx` never drops the stream or audio**: video holds CFR freeze-frame (`REQ-FUNC-001`) while mic/game/guest audio continues uninterrupted (`REQ-FUNC-002`).
3. Root supervisor `ass-launcher` captures the crash/logs cleanly (`ADR-011`) and surfaces **`ass-companion-ui`** showing the auto-stop countdown, live SHM VU meters, per-sink Stop/Mute, and **Relaunch ASS** (`REQ-FUNC-018`).
4. `ass-desktop` restarts in **Safe Mode** with third-party mods disabled (`REQ-FUNC-015`), lets the user review/disable the offending mod, and then reattaches seamlessly to the surviving `ass-tx` session.

### Journey 4 — Mod Installation, Approval & Hot-Reload (`ACT-STREAMER` & `ACT-MODDER`)
1. User drags a `.zip` mod archive onto `ass-desktop`; an async in-process extractor validates all paths against Zip-Slip (`REQ-SEC-006`, `REQ-PERF-005`).
2. Mod Manager opens `Pending Approval` displaying `NEW`/`MODIFIED`, binary + `companions_sha256`, and declarative `<mod>.json` permissions (`REQ-SEC-004`, `REQ-SEC-005`).
3. On approval, any companion daemon (`ass-browser-host`, `ass-projectm-host`) is SHA-256-verified and spawned by `ass-launcher` (`SPAWN_MOD_HOST`, `ADR-011`).
4. For `ACT-MODDER`, recompiling the mod triggers shadow-copy hot-reload generation N+1 while preserving live Flecs ECS state (`REQ-FUNC-014`).

### Journey 5 — Portable USB-Stick Upgrade & Cross-Machine Move (`ACT-STREAMER`)
1. User unzips a new ASS version alongside the working older version on a USB stick; the first-run wizard **duplicates** the old profile side-by-side (`REQ-FUNC-021`) and runs `schema_version` migrations (`REQ-TECH-022`), keeping the old installation untouched.
2. When plugged into a different PC (e.g., NVIDIA desktop → Intel/AMD/Mac laptop), `ass-tx` auto-remaps unavailable hardware encoders gracefully (`REQ-FUNC-043`).
3. If `profile.json` is ever corrupted, a startup recovery modal lets the user restore any rolling snapshot from `backups/` (`REQ-FUNC-045`).
