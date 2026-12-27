# ADR-011: Minimal-Dependency Root Supervisor (`ass-launcher`) and Anonymous Security Handle Inheritance

- **Status**: Accepted
- **Date**: 2026-12-14
- **Related Requirements**: `REQ-TECH-001`, `REQ-SEC-012`, `REQ-SEC-003`, `REQ-FUNC-001`, `REQ-FUNC-015`

## Context

Launching the desktop compositor directly as the root process creates four structural problems:

- **Silent startup failures**: if `ass-launcher` links heavy graphics, UI, or engine libraries (`SDL_GPU`, `libass-engine`, `libass-ui`), a missing shared library or broken GPU driver can abort startup before logging or crash reporting is initialized.
- **Secret and Master Password isolation**: splitting secrets and API auth across `ass-tx`, `ass-broker`, and `ass-companion-ui` must prompt for a Master Password at most once per session while preventing `ass-desktop` (and any in-process rogue native mod) from accessing secret IPC sockets or inheriting secret handles.
- **Fragmented multi-process logs**: `ass-desktop`, `ass-tx`, `ass-broker`, `ass-remote-gw`, and `ass-companion-ui` suffer from unsynchronized timestamps and lost crash tails unless supervised by a common parent.
- **Async-signal-unsafe crash handlers**: calling glibc `backtrace()` inside a POSIX signal handler or `LoadLibraryA("dbghelp.dll")` inside Win32 SEH risks deadlocks; delegating crash supervision to an out-of-process parent eliminates this hazard.

## Decision

Make `ass-launcher` (`ass-launcher.exe` / `ass-launcher`) a **minimal-dependency native root supervisor** linking only core OS/libc/Win32 primitives (zero GPU, ImGui, FFmpeg, or Flecs dependencies):

- **Startup and security handle distribution**:
    - `ass-launcher` spawns security-sensitive and headless processes first (`ass-companion-ui`, `ass-broker`, `ass-tx`, `ass-remote-gw`).
    - Anonymous inherited channels (`socketpair(AF_UNIX)` on GNU/Linux and macOS; anonymous pipes via `PROC_THREAD_ATTRIBUTE_HANDLE_LIST` on Windows) connect `ass-companion-ui`, `ass-broker`, and `ass-tx` exclusively, with `PR_SET_DUMPABLE=0` on GNU/Linux daemons.
    - `ass-launcher` spawns `ass-desktop` last (hosting `libass-engine`, `libass-ui`, and native mods) without passing any secret or vault handles.
    - `ass-desktop` contains zero secret-input fields; missing `${secret}` values trigger `ass-tx` or `ass-broker` to prompt via `ass-companion-ui` over their private inherited channel.
- **On-demand verified mod host spawning (`SPAWN_MOD_HOST`)**:
    - When an approved mod in `ass-desktop` requires an out-of-process companion (`ass-browser-host`, `ass-projectm-host`), `ass-desktop` sends `SPAWN_MOD_HOST` to `ass-launcher`.
    - `ass-launcher` verifies the companion binary's SHA-256 against the user-approved hash (`companions_sha256` from `REQ-SEC-004`), using `O_RDONLY` and `fexecve` on GNU/Linux to eliminate TOCTOU races.
    - `ass-launcher` spawns the companion as a direct child, wires a video-frame channel to `ass-desktop`, and wires a separate attested channel to `ass-broker` or `ass-companion-ui` when needed.
- **Unified parent-level system services**:
    - **Never-silent startup**: if `ass-desktop` fails to load a shared library or GPU driver, `ass-launcher` stays alive to log the loader error and surface a native diagnostic.
    - **Single-clock crash-safe logging**: all child processes write logs over inherited pipes to `ass-launcher`, guaranteeing identical monotonic timestamps and lossless flushing even on sudden `SIGSEGV` or `SIGKILL`.
    - **Crash reporting and Safe Mode restart**: `ass-launcher` monitors child exit codes and signals (`waitpid` / `WaitForMultipleObjects`), triggers crash collection, and restarts `ass-desktop` in Safe Mode without disturbing `ass-tx` or `ass-broker`.

## Cross-OS Security Boundaries and Honest Threat Model

- **Barrier 1 (Primary on all OSes, especially Windows)**: explicit mod approval before loading (`REQ-SEC-004`). Because Windows allows same-user `OpenProcess(PROCESS_VM_READ)` and `ReadProcessMemory`, process isolation alone cannot stop a hostile in-process `.dll` on Windows (`SecureZeroMemory` and `VirtualLock` reduce RAM lifetime; AV/EDR heuristics are only a bonus).
- **Barrier 2 (Effective RAM isolation on GNU/Linux and macOS)**:
    - **GNU/Linux**: `PR_SET_DUMPABLE=0` on `ass-broker`, `ass-tx`, and `ass-companion-ui` (and `ass-browser-host` where compatible with CEF) blocks same-UID `ptrace` and `/proc/<pid>/mem`.
    - **macOS**: release builds of `ass-broker`, `ass-tx`, and `ass-companion-ui` use Hardened Runtime without `get-task-allow` and without `disable-library-validation`, blocking same-UID `task_for_pid` memory reads under SIP. Only `ass-desktop` keeps `disable-library-validation` for community `.dylib` mods, and `ass-desktop` holds zero secrets.

## Consequences and Invariants

- **Invariant**: `ass-launcher` must remain ultra-lightweight with zero GPU, UI, FFmpeg, or Flecs dependencies.
- **Invariant**: `ass-desktop` must never receive secret-bearing inherited handles/FDs or host secret-input UI fields.
- **Deprecation (`ass-tx-ingest`)**: the standalone one-shot `ass-tx-ingest` HTTPS ingest negotiation helper (`ass-tx/src/tx-ingest/main.c`) is retired; its secret-bearing HTTPS ingest negotiation responsibilities live in `ass-broker`.
