# ADR-012: Dedicated Remote Helper Gateway (`ass-remote-gw`) Isolated from `ass-broker`

- **Status**: Accepted
- **Date**: 2026-12-20
- **Related Requirements**: `REQ-SEC-010`, `REQ-SEC-011`, `REQ-SEC-012`

## Context

ASS exposes a local HTTP control and status API for companion tools, Stream Deck integrations, mobile remote controllers, and AGPLv3 network source disclosure (`GET /agpl-source`).

Hosting an HTTP server directly inside `ass-broker` would place network request parsing in the same address space as the encrypted secret vault and platform API tokens. Hosting it inside `ass-desktop` would couple remote status and AGPLv3 disclosure to the GUI compositor and untrusted native mods.

## Decision

Isolate remote HTTP serving into a dedicated, minimal-dependency C11 process (`ass-remote-gw`) built as a target in `ass-desktop` and supervised by `ass-launcher`:

- **Strict privilege separation from `ass-broker`**:
    - `ass-remote-gw` holds zero stream keys, zero vault credentials, and zero handles to `ass-broker` secret storage.
    - Network-facing HTTP parsing is isolated in its own process so a parser bug cannot read vault memory.
- **Loopback-by-default binding with explicit LAN opt-in**:
    - Binds exclusively to `127.0.0.1` by default; LAN access requires an explicit `--allow-lan` opt-in.
- **PIN pairing, Bearer tokens, and scoped authorization**:
    - Clients pair via a short-lived 6-digit PIN exchanged for a 256-bit Bearer token.
    - Repeated failed authentication attempts trigger brute-force lockout (`429 Too Many Requests`).
    - Endpoints enforce explicit `read` (status, telemetry) versus `control` (scene switching, transport actions) scopes.
- **AGPLv3 compliance endpoint**:
    - Serves an unauthenticated `GET /agpl-source` endpoint returning the canonical `ASS_AGPL_SOURCE_URL` corresponding source reference (`REQ-SEC-011`), matching the link shown in the desktop About dialog.

## Consequences and Invariants

- **Invariant**: `ass-remote-gw` must never receive secret-bearing handles from `ass-launcher` or share process memory with `ass-broker`.
- **Invariant**: All endpoints other than `GET /agpl-source` and PIN pairing must require a valid Bearer token with the appropriate scope.
- **Invariant**: Default network binding must remain `127.0.0.1` unless `--allow-lan` is explicitly requested by the user.
