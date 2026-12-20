# Diagnostics, Testing and Profiling

All unit tests, memory checks, static analysis, and QA reports are orchestrated from the workspace root via `ass/manage.py`.

## Unit Tests

Run unit tests for a project or the entire workspace:

```sh
ass/manage.py test desktop
ass/manage.py test all
```

On Linux, `ass/manage.py test` runs the registered Meson test suites. On Windows and macOS, it executes the built test binaries (`test_*`, `*_test`, `*_tests`, such as `ass_unit_tests` or `ass-tests.exe`).

The `ass-desktop` unit test suite covers:

- Multi-mode path resolution (`Paths.PortableMode`, `Paths.DevModeAutoDetection`)
- Scripted timeline parsing and stepping (`Timeline.LoadAndParseActions`, `Timeline.StepAndQuitTrigger`)
- Flecs reflection and component lifecycle hooks (`Flecs.ModReflectionComponents`, `Flecs.ComponentCopyAndDtorHooks`)
- Custom allocator zero-initialization and dev tracking (`Allocators.FlecsZeroSizeAndDevTracking`)

## Valgrind and Memcheck (Linux)

Run unit tests under Valgrind Memcheck for leak and undefined-access checks:

```sh
ass/manage.py test desktop --valgrind
```

All allocations and reallocations for Flecs are zero-initialized to keep memory semantics clean and avoid false positives (see [Flecs #2391](https://github.com/SanderMertens/flecs/issues/2391)).

## Static Analysis and QA Reports

Run linters, formatting checks, Python ruff checks, ABI header checks, or license checks via `manage.py lint`:

```sh
ass/manage.py lint desktop [--cppcheck] [--clang-tidy] [--clang-format] [--vulture] [--ruff] [--abi] [--licenses]
ass/manage.py lint all --ruff
```

Generate SBOM, SPDX, and source line-count reports via `manage.py qa`:

```sh
ass/manage.py qa all
ass/manage.py qa desktop --sloccount --details
ass/manage.py qa all --spdx
```

## GPU Frame Capture

In-application GPU frame capture is supported across platforms (RenderDoc on Linux and Windows, Xcode Metal on macOS).

- **Launcher shortcut**: `ass/manage.py debug desktop --renderdoc` (or `ass/manage.py debug desktop` for `gdb` / `lldb`).
- **Interactive (GUI)**: start `ass-desktop` with `--gpu-capture` (or `ASS_GPU_CAPTURE=1`), then press **Shift+F12** or click *Tools > Trigger GPU Frame Capture*.
- **CLI / Headless / CI**: capture a single frame automatically and exit:

```sh
ass-desktop --gpu-capture --gpu-capture-after 5 --max-frames 10
```

- **Automated timeline script**:

```text
0.500 gpu_capture capture_frame500
```

Open the generated `.rdc` file in `qrenderdoc` (Linux and Windows) or `.gputrace` in Xcode Instruments (macOS).
