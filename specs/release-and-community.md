# Release Engineering, Documentation, Promotion & FOSS Community

This specification extends `ass/specs/` beyond source code to cover **repeatable software production, pre-release verification, documentation, promotion, and community operations**.

Related requirements: `REQ-FUNC-017`, `REQ-FUNC-028`, `REQ-FUNC-037`, `REQ-TECH-011`, `REQ-TECH-019`, `REQ-SEC-011`.

---

## 1. Pre-Release Verification Gate (Repeatable, Zero-Guesswork)

Every release candidate must pass a deterministic checklist driven by `manage.py` and `remote.py` before tagging:

1. **Specs, Hygiene & Compliance**:
   - `python3 manage.py specs all --check --matrix` (`0` schema/reference errors).
   - `python3 manage.py lint all --licenses --abi` (AGPLv3 headers, DCO `Signed-off-by`, clean `ass-sdk` ABI stubs).
   - `python3 manage.py qa all --sbom --spdx artifacts/SBOM.spdx.json` (supply-chain & license inventory).
2. **Headless & Memory Safety**:
   - `python3 manage.py test all --without-gpu` across Linux, Windows (`ass-w10`), macOS (`ass-macos14`), and `steamrt4`.
   - `python3 manage.py test desktop --valgrind` + ASan/UBSan run (`0` leaks, `0` UB).
3. **Real-GPU Functional & E2E**:
   - `python3 remote.py ass-d13 functional-test` & `ass-w10` GPU suite (`t01`–`t13`, `test_mod_hotreload.py`, `test_stream_crash_survival.py`).
   - Verify `ass-tx` / `ass-broker` / `ass-companion-ui` crash recovery and secret isolation (`0` secrets in logs).
4. **Documentation & Showcase**:
   - `python3 manage.py docs all` (`0` warnings on project files).
   - Automated `ass-www` capture run (`4` workspace screenshots + `3` 5–10 s feature clips + real version/SHA-256 manifest, `REQ-FUNC-017`).

---

## 2. Release Cutting, Packaging & Distribution Runbook

1. **Multi-Repo Tagging**:
   - Update `VERSION` across repos, lock `ass/meta/manifest.repo.toml` revisions, and tag all 11 repositories consistently.
2. **Artifacts Matrix**:
   - **Offline Sourceball**: `manage.py bundle all --source-only-bundle` (AGPLv3 Complete Corresponding Source).
   - **Portable Archives**: Linux, Windows, macOS (`--dist=portable` — unzip-and-run USB-stick ready).
   - **Installers & Distro Packages**: Windows installer, macOS `.dmg` (signed/notarized when applicable), Linux packages (`manage.py package all --debian/--fedora/--arch/...`), SteamRT4 verification.
3. **Checksums & Publication**:
   - Generate SHA-256 checksums for all release artifacts and publish alongside release notes and updated `ass-www` downloads.

---

## 3. Documentation Ecosystem (`ass-project.org` Static Docs)

Consolidated from `documentation_ecosystem_plan.md` — prefer a **zero-DB static site generator** (e.g., MkDocs Material / VitePress / Starlight) + Doxygen HTML (`/docs/api/`) built in CI and synced statically to `ass-project.org` rather than self-hosting a heavy Read the Docs stack:

1. **Modder Docs *(Priority #1 — Ecosystem Engine)***:
   - `MODDING_QUICKSTART.md` ("Your first mod in 5 minutes" with `ass-mod-skel-source` + live hot-reload).
   - `MOD_ABI.md` (`ass-sdk` C11 ABI, `libass-engine` vs `libass-ui`, `ass_ecs_traits.h`, Before/After/Replace hooks).
   - `MOD_ECS_AND_UI.md` (Tier-1 `ASS_SDK_DEFINE_SETTINGS`, `FLECS_META`, `dcimgui.h`, `.po`/`.mo` l10n).
   - `MOD_GPU_AND_ISOLATION.md` (`@filter` HLSL, `FSDL_GPU`, out-of-process daemon pattern with `ass-broker` / `SPAWN_MOD_HOST`).
   - `MOD_PACKAGING.md` + ready-to-fork GitHub Actions CI template in `ass-mod-skel-source`.
   - Generated Doxygen C API Reference (`/docs/api/sdk/`, `/docs/api/desktop/`, `/docs/api/tx/`).
2. **End-User Docs**:
   - Getting Started (Windows/macOS/Linux/Steam Deck), out-of-the-box default showcase profile (`REQ-FUNC-037`).
   - Portable / USB-stick mode & side-by-side duplication upgrade wizard (`REQ-FUNC-021`).
   - **Practical per-OS External Audio DSP Guide** (`REQ-FUNC-028`: EasyEffects on Linux + Windows/macOS equivalents).
   - Mod management, approval/trust model (`REQ-SEC-004`), crash recovery (`ass-companion-ui`), and diagnostics (`Shift+F12` RenderDoc, `cache/crashes`).
3. **Core Contributor & Maintainer Docs**:
   - `BUILDING.md` (existing), `CONTRIBUTING.md` (DCO `Signed-off-by`, commit style, running unit/functional/Valgrind tests), `ARCHITECTURE.md`, `RELEASE.md`, `SECURITY.md` (vulnerability disclosure, mod threat model, `ass-broker` / `PR_SET_DUMPABLE=0`).

---

## 4. Promotion, Community & Living FOSS Loop

1. **Positioning & Tone**:
   - Collaborative, non-predatory FOSS ethos: build plurality, inspire peers (including OBS and other libre tools), and ship honest disclaimers (human-led sysadmin/engineering project using AI as a tool, no perfection claims).
2. **Showcase & "Aha!" Onboarding**:
   - Stream-ready default profile + assets (`REQ-FUNC-037`) so new users can go live cleanly on minute 1.
   - Up-to-date `ass-www` website with real release screenshots & 5–10 s feature reels (`REQ-FUNC-017`).
   - Demo profiles specifically crafted to record showcase videos (multi-canvas 16:9+9:16, crash-survival audio/video continuity, hot-reload mod demo, Retro Text FX).
3. **Community & Modder Feedback Loop**:
   - Keep `ass-mod-skel-source` frictionless to fork (single cross-OS build + CI template).
   - Maintain clear `good first issue` / mod-idea lists, public changelog per release, and opt-in crash-report triage (`backlog.md`).
