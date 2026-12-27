# ADR-007: Portable `data/` Layout, First-Run Seeding, and Deterministic Timeline Automation

- **Status**: Accepted
- **Date**: 2026-12-14
- **Related Requirements**: `REQ-TECH-010`, `REQ-FUNC-016`, `REQ-FUNC-017`

## Context

Creators frequently run multiple versions of streaming software side by side before migrating production setups, and AI-assisted development requires deterministic, token-efficient UI verification without fragile external GUI automation frameworks.

## Decision

Standardize a self-contained portable directory layout, read-only first-run seeding, and built-in timeline scripting:

- **Runtime path resolution and portable mode (`paths.c`)**:
    - When `--portable` is passed or `ass.tag` exists beside the executable, all runtime and user directories resolve under `<exe_dir>/data/` (`assets/`, `shaders/`, `mods/`, `config/`, `captures/`, `cache/`, `init/`).
    - System-installed builds fall back to standard OS user configuration and cache directories.
- **First-run seeding (`data/init/`)**:
    - `data/init/` holds read-only default templates shipped with the application.
    - On first startup, `data/init/imgui.ini` is copied to `data/config/local/imgui.ini` if missing, establishing the default 4-pane dock layout backed by the programmatic fallback `setup_default_dock_layout()`.
    - `data/init/default-profile/{profile.json,ass-tx.ini}` is copied to `data/config/profiles/default/` when no user profiles exist yet.
- **Deterministic timeline automation (`timeline.c`)**:
    - `--timeline <script>` drives deterministic frame-by-frame execution using logical time (`AssPacer.logical_time_sec`) instead of wall-clock jitter.
    - Commands include `ui_open <id>`, `ui_close <id>`, `ecs_add`, `ecs_remove`, `ecs_set`, `ui_dump_layout` (reporting window bounds and `clipped_items_count` in plain text), and `screenshot <file.png>`.
    - Enables repeatable regression verification and automated release showcase captures.
- **Cross-OS build introspection and hardware verification**:
    - On GNU/Linux, Meson and Ninja support target and dependency introspection (`ninja -C build -t graph`, `meson introspect build --targets`).
    - On macOS, Metal GPU execution requires real Metal-capable hardware (such as Apple Silicon or supported AMD/Intel passthrough); emulated SVGA virtual machines are limited to headless compilation and CPU unit tests.

## Consequences and Invariants

- **Invariant**: Portable installations must never write configuration, cache, or capture files outside `<exe_dir>/data/`.
- **Invariant**: `data/init/` is strictly read-only at runtime; user edits always target `data/config/`.
- **Invariant**: Deterministic `--timeline` runs must never depend on wall-clock `SDL_GetTicks()` for animation or shader timing.
