# Global Lifecycle & State Machine

Related requirements: `REQ-FUNC-001`, `REQ-FUNC-002`, `REQ-FUNC-012`, `REQ-FUNC-015`, `REQ-FUNC-045`, `REQ-TECH-018`, `REQ-PERF-009`, `ADR-002`, `ADR-011`.

---

## 1. Multi-Process Lifecycle State Machine

```mermaid
stateDiagram-v2
    [*] --> SupervisorBoot: Launch ass (ADR-011)
    SupervisorBoot --> DaemonsReady: Spawn ass-broker & ass-tx (anonymous handles)
    DaemonsReady --> ProfileLoad: Spawn ass-desktop (no secret handles)

    ProfileLoad --> CorruptionRecovery: profile.json invalid
    CorruptionRecovery --> ProfileLoad: Restore backup (REQ-FUNC-045)

    ProfileLoad --> SafeMode: Previous crash / hang marker
    SafeMode --> Idle: User reviews/disables mods

    ProfileLoad --> Idle: Clean boot (no surviving ass-tx sinks)
    ProfileLoad --> ReattachPrompt: Surviving ass-tx active sinks
    SafeMode --> ReattachPrompt: Safe Mode acknowledged + active sinks
    ReattachPrompt --> LiveOrRecording: Reattach session
    ReattachPrompt --> Idle: Stop & finalize (BYE)

    Idle --> TxPending: Start Stream / Record
    TxPending --> LiveOrRecording: IPC SINK_START / STATS confirm
    TxPending --> Idle: IPC error / cancelled

    LiveOrRecording --> TxPending: Stop all sinks
    LiveOrRecording --> OrphanRecovery: ass-desktop crash or >5s hang (REQ-PERF-009)
    OrphanRecovery --> ReattachPrompt: Relaunch ass-desktop (Safe Mode)
    OrphanRecovery --> Shutdown: Auto-stop countdown expires or Stop All in ass-companion-ui

    Idle --> UnsavedExitGuard: Quit requested with AssUnsaved > 0
    UnsavedExitGuard --> Idle: Cancel
    UnsavedExitGuard --> Shutdown: Save / Discard All verified (remaining == 0)
    Idle --> Shutdown: Clean Quit (ASS_TX_MSG_BYE)
    Shutdown --> [*]
```

---

## 2. Coarse UI Lock & Validation Gate Matrix

All mutations—whether triggered by ImGui panels, hotkeys, timelines, REST, or mods—pass through the **unified validation gate** (`REQ-TECH-018`) governed by world-level state tags (`ADR-002`):

| State Tag | Trigger / Release Condition | Locked Operations | Allowed Operations |
|---|---|---|---|
| `AssAppStateTxPending` | Set on Start/Stop click; cleared **only** on `ass-tx` IPC `STATS`/`SINK_END` confirmation | Start/Stop buttons, profile switch, sink CRUD | Scene viewing, audio mute/gain |
| `AssAppStateStreaming` / `AssAppStateRecording` | Active while `active_sinks_mask != 0` in `ass-tx` `STATS` | Profile switch/delete, base FPS, canvas/stream topology changes, audio track matrix edits, record dir/format | Live-safe editing of non-live scenes, scene switching, live audio mute/gain/delay, `MUX_MARKER`, `MUX_SPLIT`, `REPLAY_SAVE`, DSK toggle |
| `AssAppStateTransitioning` | Active while scene transition interpolates | Conflicting transition start (or smoothly retargets per animation spec) | Live monitoring, audio controls |
| `AssAppStateSafeMode` | Active when previous crash/hang marker detected | Automatic loading of third-party native mods | Mod Manager inspection/disable, profile backup/restore, `ass-tx` reattach |
| `AssUnsaved` (per entity) | Added on validated profile/scene/layer/source mutation; cleared on Save/Discard/Restore | Immediate silent exit (intercepted by Save/Discard/Restore modal) | Per-entity or bulk Save/Discard/Restore |
