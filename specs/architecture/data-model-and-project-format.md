# Canonical Flecs ECS Data Model, Serialization & Project Format

Related requirements: `REQ-TECH-003`, `REQ-TECH-010`, `REQ-TECH-022`, `REQ-FUNC-012`, `REQ-FUNC-021`, `REQ-FUNC-034`, `REQ-FUNC-038`, `REQ-FUNC-045`, `REQ-FUNC-046`, `ADR-002`, `ADR-007`, `ADR-010`.

---

## 1. Canonical Flecs ECS Entity Hierarchy

`ecs_world_t*` is the Single Source of Truth for all inspectable and persistable state (`ADR-002`).

```mermaid
flowchart TB
    ROOT["ass.profile (AssProfile, AssProfileGuide[])"]
    STREAMS["ass.profile.streams\nAssVideoStream (16:9, 9:16, clean)\nAssAudioStream (sinks, dual-mono, mix-minus)"]
    SOURCES["ass.profile.sources\nAssSourceConfig + kind component:\nAssImageSourceConfig | AssVideoCaptureConfig |\nAssUiCaptureConfig | UboProceduralSurface | Text | Media | Mod"]
    SCENES["ass.profile.scenes\nAssScene (normal scenes)"]
    DSK["ass.profile.dsk\nAlways-on-top DSK AssScene (REQ-FUNC-034)"]
    LAYERS["Child AssLayer entities\n(AssLayer, AssLayerLayout[per-stream],\nAssLayerStyle, AssFilterConfig[])"]
    MODS["ass.profile.mods.<mod_id>\nMod-owned reflected FLECS_META settings"]

    ROOT --> STREAMS
    ROOT --> SOURCES
    ROOT --> SCENES
    ROOT --> DSK
    ROOT --> MODS
    SOURCES -->|"Source Filters"| SF["AssFilterConfig[]"]
    SCENES --> LAYERS
    DSK --> LAYERS
```

---

## 2. Component Ownership & Serialization Classification

| Category | Examples | Persisted in `profile.json`? | Accessible to Mods? |
|---|---|---|---|
| **Persisted Profile & Scene Graph** | `AssProfile`, `AssProfileGuide`, `AssVideoStream`, `AssAudioStream`, `AssSourceConfig`, `AssImageSourceConfig`, `AssVideoCaptureConfig`, `AssUiCaptureConfig`, `UboProceduralSurface`, `AssScene`, `AssLayer`, `AssLayerLayout`, `AssLayerStyle`, `AssFilterConfig`, mod components under `ass.profile.mods.<id>` | **Yes** (via `FLECS_META` + explicit `schema_version`) | **Read**: Yes (`ass_ecs_traits.h`); **Write**: via validated `ProfileModel` / ADR-010 intentions |
| **Ephemeral Runtime ECS** | `AssPacer`, `AssPaths`, `AssCaptureRequest`, `AssSourceTelemetry`, `AssResolvedLayer`, `AssMod`, `AssModRuntime`, `AssModPendingReload`, `AssUnsaved`, `AssAppState*`, `AssSourceVisible/HotStandby/Connected/Stalled/ZeroCopy` | **No** (explicitly excluded from serializer) | **Read**: public subset only (`ass_ecs_traits.h`) |
| **Opaque Engine / UI Handles** | `ass_engine_resources_t` (window, `FSDL_GPUDevice`, `ass_renderer_t*`, `tx_client`, `mod_trust`, `gpu_profiler`), `AssUiContext` (fonts, notifications, drag/view state, cached queries) | **No** | **No** (opaque behind C SDK functions) |
| **Isolated Secrets** | Stream keys, OAuth tokens, Master Password key material | **NEVER** (lives only in `ass-tx.ini` / `vault.enc` inside `ass-tx` & `ass-broker`) | **No** (`${var}` placeholders only) |

---

## 3. Serialization, Versioning & Migration Rules

* **Explicit `schema_version`** (`REQ-TECH-022`): Every persisted JSON/INI file (`profile.json`, `ass-tx.ini`, `<mod>.json`, `trusted_mods.json`) stores an integer `schema_version`.
  * Older versions pass through deterministic up-migrations (paired with automatic side-by-side duplication on upgrade, `REQ-FUNC-021`).
  * Newer versions opened by an older ASS binary fail cleanly with an explicit version-mismatch message.
* **Atomic Writes & Rolling Backups** (`REQ-TECH-010`, `REQ-FUNC-045`):
  * All saves write to `<file>.tmp`, flush, and atomically rename.
  * Before destructive saves, deletes, or canvas resizes (`REQ-FUNC-048`), a bounded rolling snapshot is copied to `backups/profile_<timestamp>.json`.
* **Lifecycle Hooks**: Every ECS component holding heap memory or handles implements Flecs `ctor`, `dtor`, and `copy` hooks (`REQ-TECH-003`).

---

## 4. Unified Disk Project Layout (Portable `data/` & FHS/Bundle Mapping)

```text
<portable_root>/data/                 # (FHS/Bundle splits read-only app data vs SDL_GetPrefPath user data)
├── assets/                           # Bundled fonts, 9-slice packs, default showcase assets
├── shaders/                          # Precompiled .spv/.dxil/.msl + @filter .hlsl (+ @clip .timeline)
├── init/                             # Read-only first-run templates (imgui.ini, default-profile/, trusted_mods.json)
├── mods/                             # Installed native mods (<mod_id>/<arch>/ + <mod_id>.json + optional host/<arch>/)
├── config/
│   ├── local/                        # Machine-local settings (imgui.ini, locale.ini, user_trusted_mods.json)
│   ├── vault.enc                     # Optional Argon2id+AEAD encrypted secret vault (ass-broker/ass-tx only, 0600)
│   └── profiles/<profile_name>/
│       ├── profile.json              # Unified profile + scenes + mod settings (schema_version, zero secrets)
│       ├── ass-tx.ini                # Owned exclusively by ass-tx (sinks, audio routing, [secrets] 0600)
│       ├── assets/                   # Profile-imported assets (<=50 MB images, packs; managed by REQ-FUNC-046)
│       └── backups/                  # Rolling timestamped snapshots (profile_<ts>.json, REQ-FUNC-045)
├── captures/                         # Local recordings, replays, screenshots, clean feeds
└── cache/
    ├── mods_shadow/                  # Shadow-copied mod binaries for lock-free hot-reload
    └── crashes/                      # Supervisor-collected crash logs/dumps & diagnostic bundles
```
