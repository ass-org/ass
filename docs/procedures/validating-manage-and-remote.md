# Validating manage.py and remote.py

Use this campaign after changing `ass/manage.py`, `ass/remote.py`, `ass/scripts/manage_lib/`, any per-project `scripts/manage_hooks.py`, or any `meta/targets.toml`.

Start from a freshly cleaned workspace and exercise as many actions, options, and combinations as practical. For every anomaly (unexpected non-zero exit code, suspicious warning, missing or malformed artifact, divergence between operating systems), write down the exact command and its root cause, fix it, then rerun the failing command before continuing.

## Scope and hosts

- Local host: Linux x86_64 (for example `ass-agy`).
- Remote hosts configured in `ass/meta/remote.toml`, copied from `ass/meta/remote.example.toml`:
    - a Windows host with a GPU (for example `ass-w10`)
    - a macOS host (VM such as `ass-macos14`, or real hardware such as `lud-m2`)
    - a Linux GPU host (for example `ass-d13`)
- Projects: `sdl`, `assets`, `ffmpeg`, `sdk`, `desktop`, `tx`, `mod-skel-source`, `mod-browser-source`, `mod-projectm`, `mod-shader-hotreload`.

Before starting, check that every remote host answers:

```sh
ass/remote.py list
ass/remote.py all cmd -- uname -a
```

If a host is powered off, skip it and note which phases were not covered. Hosts sharing one physical GPU (two VMs) cannot run GPU tests at the same time.

## Phase 1: CLI, introspection, and prerequisites

Run on the local host.

Dynamic completion and host listing:

```sh
ass/manage.py _complete projects
ass/remote.py _complete remotes
ass/remote.py list
```

Diagnostics:

```sh
ass/manage.py doctor
ass/manage.py doctor --dev
ass/manage.py doctor --skip-build-checks
ass/manage.py doctor desktop --dist=distro
```

Utilities:

```sh
ass/manage.py tree desktop
ass/manage.py version all
```

After `version all`, check that `VERSION` and `meta/version.h` (or `meta/mod_version.h` for mods) are regenerated in each project.

Negative tests must fail cleanly, with a readable message and no traceback:

```sh
ass/manage.py build does-not-exist
ass/remote.py ass-w10 sync does-not-exist
ass/manage.py package desktop --fedora
```

The last command must print the documented stub message.

## Phase 2: setup, build, install, bundle (Linux local)

Setup:

```sh
ass/manage.py setup all
ass/manage.py setup desktop --dist=distro
```

Check that downloads go to the shared `download/` directory next to the repositories, that every download is verified against its pinned `sha256`, and that shaders and locales are not compiled twice.

Build:

```sh
ass/manage.py build desktop --configure-only
ass/manage.py build all -j 4
ass/manage.py build desktop --build-type=RelWithDebInfo
ass/manage.py build desktop --dist=distro
```

Install:

```sh
ass/manage.py install all
ass/manage.py install desktop --install-prefix /tmp/ass-test-prefix
```

Inspect the layout under `/tmp/ass-test-prefix`, then remove it.

Bundle:

```sh
ass/manage.py bundle desktop --format=dir --overwrite
ass/manage.py bundle desktop --format=tar.xz --overwrite
ass/manage.py bundle desktop --format=zip --overwrite
ass/manage.py bundle desktop --source-only-bundle --overwrite
ass/manage.py bundle mod-shader-hotreload --overwrite
ass/manage.py bundle mod-skel-source --overwrite
```

Check that each bundle contains `trusted_mods.json`, an `ass.tag` containing `portable` (portable layout only), and no stray architecture folders or unrelated `.so` files.

Verify:

```sh
ass/manage.py verify mod-skel-source
ass/manage.py verify all
```

`verify all` must either succeed or fail with an explicit message about unsupported combinations. It must never end in a Python traceback.

## Phase 3: tests, lint, quality, docs, packaging (Linux local)

Tests:

```sh
ass/manage.py test all --without-gpu
ass/manage.py test desktop --without-gpu --stress
ass/manage.py test desktop --without-gpu --valgrind
ass/manage.py test desktop --without-gpu --sanitize address,undefined
ass/manage.py test tx --without-gpu
```

Valgrind is optional. A sanitized run must use its own build directory.

Lint:

```sh
ass/manage.py lint all --abi --ruff --licenses
ass/manage.py lint all --vulture
ass/manage.py lint desktop --clang-format
ass/manage.py lint desktop --cppcheck
ass/manage.py lint desktop --clang-tidy
```

Quality assurance:

```sh
ass/manage.py qa all --sbom
ass/manage.py qa all --spdx
ass/manage.py qa all --sloccount
ass/manage.py qa desktop --sloccount --wide --details
```

Documentation and specifications:

```sh
ass/manage.py docs all
ass/manage.py specs all --check
```

The documentation build must report zero warnings, and the specification check zero errors. Then test the local server on every operating system you can reach:

```sh
ass/manage.py docs --serve
```

Open `http://localhost:8000/docs/` and `http://localhost:8000/docs/api/`, then stop the server with `Ctrl+C`.

Packaging:

```sh
ass/manage.py package desktop --debian
```

The result must appear under `artifacts/debian*/`.

Debugger shortcut:

```sh
ass/manage.py debug desktop --gdb
ass/manage.py debug desktop --renderdoc
```

## Phase 4: remote orchestration

For each remote host, run the same sequence. Replace `HOST` with the host name.

Synchronize and diagnose:

```sh
ass/remote.py HOST sync
ass/remote.py HOST doctor
ass/remote.py HOST cmd -- python3 --version
```

Set up, build, and test:

```sh
ass/remote.py HOST setup all
ass/remote.py HOST build all
ass/remote.py HOST test all
```

Install and bundle:

```sh
ass/remote.py HOST install desktop
ass/remote.py HOST bundle desktop --overwrite
ass/remote.py HOST bundle mod-shader-hotreload --overwrite
```

Fetch results and check parallel mode:

```sh
ass/remote.py HOST fetch-artifacts
ass/remote.py --parallel all build all
```

With `--parallel`, a host that is offline must be reported without aborting the other hosts.

### Real GPU functional tests

Hosts with `has_gpu = true` run a 13-test suite in a real graphical session. Always run it on each operating system, because rendering, encoding, and windowing differ.

Linux and macOS accept the suite directly over SSH, because the SSH user owns the graphical session (Wayland variables come from `[hosts.NAME.env]`):

```sh
ass/remote.py ass-d13 functional-test
ass/remote.py lud-m2 functional-test
```

Windows needs a process running inside the interactive desktop session. Start `ass/scripts/gui_runner.py` there once, then dispatch through it:

```sh
ass/remote.py ass-w10 test desktop --gui --timeout 300 -- --functional
```

Interpretation rules:

- All 13 tests must pass on Linux and Windows.
- On macOS, tests that record video need the `ass-tx` Metal consumer. A failure there is a known gap, not a regression.
- A hung run must not require a remote login. Use:

```sh
ass/remote.py ass-w10 gui-kill
```

This terminates the whole process tree started by `gui_runner.py`, including GPU programs.

Error dialogs never block automated runs. Set `ASS_NO_MSGBOX=1` (done by `gui_runner.py` and the functional test runner), or pass `--max-frames` or `--timeline-script` to `ass`.

### Host-specific checks

- Windows over SSH (non interactive session): `ass.exe --max-frames 10` must log a swapchain error and exit with a non-zero code. It must never hang.
- macOS: the Metal toolchain is required for building `ass-sdl` from source (see the real hardware setup page). The log must not contain `Color range not set`.
- Linux: after a build, `ass-tx` must find the staged `libav*` next to its binary. Check with `ass/remote.py ass-d13 test tx`.

## Phase 5: report

Write the final report as a table with one row per command and one column per host. Mark each cell as pass, fail with a link to the fix, or not covered. Keep the list of fixes: they feed the release notes and the backport to the minimal workspace described in the release procedure.
