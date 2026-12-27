# ADR-005: Stream Secret Isolation (`[secrets]`, `${var}` Templates, and Zero-Log Redaction)

- **Status**: Accepted (extended with `ass-broker` and zero-log redaction)
- **Date**: 2026-12-14
- **Related Requirements**: `REQ-SEC-001`, `REQ-SEC-002`, `REQ-SEC-003`, `REQ-SEC-012`

## Context

Stream keys, ingest tokens, and platform API credentials are high-value secrets. Storing them in `profile.json`, Flecs ECS, or desktop UI memory exposes them to accidental screen sharing, profile exports, log files, or untrusted in-process native mods.

## Decision

Keep all secret material strictly out of `ass-desktop`, profile files, and log output:

- **Public templates in `ass-desktop`**:
    - Stream destinations in `profile.json` and Flecs ECS use public placeholder templates such as `rtmp://live.twitch.tv/app/${twitch_streamkey}`.
    - `ass-desktop` never reads or writes `ass-tx.ini`, never receives secret values back over IPC (`LIST_SINKS` and `SINK_INFO` never return expanded URLs), and contains no secret-input fields.
- **Isolated secret storage and expansion**:
    - Secrets live exclusively in `ass-tx` (`[secrets]` in `ass-tx.ini` with `umask(0077)`) and `ass-broker` (for HTTPS ingest negotiation and platform API tokens; the legacy `ass-tx-ingest` helper is retired per [ADR-011](adr-011-supervisor-launcher.md)).
    - On `ASS_TX_MSG_SINK_START`, `ass-tx` expands `${var}` against `[secrets]` and returns an explicit IPC error (without leaking values) if any referenced secret is missing or empty.
    - Missing secrets are prompted through `ass-companion-ui` over anonymous inherited supervisor channels, never through `ass-desktop`.
- **Zero-log redaction and RAM wiping**:
    - Every log site handling output URLs or credentials passes through `tx_config_redact_url()` (`REQ-SEC-002`), masking stream keys and query tokens before formatting.
    - Temporary secret buffers are scrubbed immediately after use with non-elidable `ass_secure_zero()` / `ass_sup_secure_zero()` (`REQ-SEC-003`).
    - On GNU/Linux, `ass-tx` and `ass-broker` set `PR_SET_DUMPABLE=0` to block same-UID `ptrace` and `/proc/<pid>/mem` reads.

## Consequences and Invariants

- **Invariant**: Plaintext stream keys or tokens must never appear in `profile.json`, Flecs ECS, `ass-desktop` RAM, IPC responses, or any log file.
- **Invariant**: All URL logging in `ass-tx` and `ass-broker` must route through redaction helpers covered by automated tests (`test_url_redaction_and_secure_zero`).
- **Invariant**: Every temporary buffer holding a secret must be wiped with `ass_secure_zero()` before leaving scope.
