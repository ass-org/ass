# ASS Development Environment Setup

This guide covers setting up local and remote/containerized build & test environments for **ASS (Advanced Streaming Software)** using `./manage.py` and `./remote.py`.

Prerequisite: read [Building from Source](../building-from-source.md), get an `ass-shell` (`ass/shell` / `shell.command` / `shell.cmd`) working on your system and use it for the rest of this documentation: it provides `<tab>` completion for `ass/manage.py` and `ass/remote.py`.

## Detailed Guides

- **[Local Containers (`distrobox` / `podman` and SteamRT 4)](containers.md)**: Setting up `steamrt4` and distro containers for `remote.py`, plus testing SteamRT 4 bundles with `SteamLinuxRuntime_4`.
- **[KVM / Libvirt Lab Host](host_kvm.md)**: Reference multi-OS hypervisor architecture (Debian 13 host, `agy100` private NAT network, shared `agy` identity, optional NFS/VirtioFS).
- **[Linux VMs (`ass-agy` and `ass-d13`)](vm_linux.md)**: Setting up a Debian 13 development/agent VM and a clean runtime/GPU test VM.
- **[macOS VM (`ass-macos14` / `ass-macos26`)](vm_macos.md)**: OSX-KVM and Libvirt XML setup and macOS post-install for `remote.py`.
- **[macOS Real Hardware](real_hardware_macos.md)**: Physical Mac setup (`CMake.app`, `MetalToolchain`, SSH, and Cocoa/Metal tests).
- **[Windows 10/11 VM (`ass-w10`)](vm_windows.md)**: Libvirt/VirtIO setup, OpenSSH and Git Bash, Visual Studio Build Tools, and `remote.py` integration.

## Developer Tooling (`manage.py` and Workspace Helpers)

For standard builds, `--dist` modes, and common `manage.py` flags, see **[Building from Source](../building-from-source.md)**.

All-in-one verification (setup, build, test, install, bundle):
```bash
ass/manage.py verify desktop        # --clean optional
```

### Static Analysis, Formatting and Dead Code (`ass/manage.py lint`)

```bash
ass/manage.py lint desktop [--cppcheck] [--clang-tidy] [--clang-format] [--vulture] [--ruff] [--abi] [--licenses]
ass/manage.py lint --install-hooks   # install git pre-commit hooks across all workspace repos
```

### Quality Assurance Reports (`ass/manage.py qa`)
SBOM inventory, SPDX export, and source line counts (`sloccount`, with exclusions from `ass/meta/sloccount.toml`: `third_party`, generated headers, build/download dirs):
```bash
ass/manage.py qa all                          # --sbom and --sloccount (default)
ass/manage.py qa desktop --sloccount [--details]
ass/manage.py qa all --spdx [artifacts/SBOM.spdx.json]
```

### Native Linux Packages (`ass/manage.py package`)
Builds distro packages from the templates in `ass/packaging/linux/` into `artifacts/<distro>[-<version>]/` (outside `ass/`):
```bash
ass/manage.py package all --debian --distro-version=trixie
ass/manage.py package assets --debian
```
Only `--debian` is implemented; `--ubuntu`, `--fedora`, `--arch`, `--gentoo`, `--opensuse`, and `--alpine` are stubs. Requires `dpkg-dev` and `debhelper`.

### Documentation (`ass/manage.py docs`)

```bash
ass/manage.py docs [all|mkdocs|doxygen|sdk|desktop|tx]   # requires doxygen, mkdocs, mkdocs-material
ass/manage.py docs --serve                               # local HTTP server on :8000 (/docs and /docs/api)
```
Generates the MkDocs Material static site under `artifacts/docs/mkdocs/` and Doxygen API reference under `artifacts/docs/doxygen/`.

### Workspace Code Search
Grep across all `ass*` repositories in the workspace (tracked + untracked non-ignored files only, skipping `build-*`, `prebuilt`, etc.):
```bash
ass/scripts/code_search.sh -E 'SDL_App(Init|Event|Iterate|Quit)'
```

### Developer Prerequisites (Debian/Ubuntu)
For linting (`manage.py lint`), packaging (`manage.py package`), and API documentation (`manage.py docs`):

```bash
sudo apt install doxygen graphviz mkdocs mkdocs-material clang-tidy clang-format cppcheck shellcheck sloccount dpkg-dev debhelper pipx
pipx install ruff
```

Verify all developer tools are available in `PATH`:
```bash
python3 ass/manage.py doctor --dev --skip-build-checks
```

## Multi-OS and Container Orchestration (`remote.py`)

`ass/remote.py` orchestrates builds, tests, and packaging across both **SSH hosts** and **local containers** (`distrobox` / `podman`), configured in `ass/meta/remote.toml` (copied from [ass/meta/remote.example.toml](../../meta/remote.example.toml)).

### Supported Transports
- `transport = "ssh"` (default): one-way sync (`rsync` on Linux/macOS, symlink-free `tar`-over-SSH on Windows) + remote execution.
- `transport = "distrobox"` / `transport = "podman"`: executes commands inside a local container (`distrobox enter <container>` or `podman exec <container>`). If `workspace` matches the local workspace, sync is skipped automatically.

Run verification or commands on any target:
```bash
ass/remote.py steamrt4 sync [<project> ...] [--exclude-projects ...]   # no project: host's sync_projects default; 'all': everything
ass/remote.py steamrt4 verify
ass/remote.py fedora doctor desktop --dist=distro
ass/remote.py ass-macos26 verify
ass/remote.py ass-w10 verify
ass/remote.py ass-d13 qa all
ass/remote.py ass-d13 package all --debian
```

> [!NOTE]
> `sync` only sends the projects you name (plus `ass`). List the dependencies of what you build (for example `sync sdk mod-projectm`), or use the default `sync_projects` list in `meta/remote.toml`.

## Headless / CI Execution and SDL3 Environment Variables

`ass-desktop` supports fully headless execution (without an active X11/Wayland display server or interactive desktop session). `--help` exits without initializing any video driver.

### Linux (Debian 13, Steam Linux Runtime, Headless VM / CI)
- **Offscreen video driver**:
  ```bash
  export SDL_VIDEODRIVER=offscreen   # or SDL_VIDEODRIVER=dummy
  ```
- **Software Vulkan renderer (Mesa Lavapipe)** for running `SDL_GPU` shaders, pipelines, and offscreen captures on CPU without a physical GPU:
  ```bash
  export VK_ICD_FILENAMES=/usr/share/vulkan/icd.d/lvp_icd.json
  ```
- **Example**:
  ```bash
  SDL_VIDEODRIVER=offscreen VK_ICD_FILENAMES=/usr/share/vulkan/icd.d/lvp_icd.json \
    ./ass-desktop --portable --fps 60 --timeline-script data/scripts/timeline/demo_blur.txt
  ```

### Windows 10/11 (Remote OpenSSH Session, Service, CI)
- **Offscreen video driver**:
  ```bash
  export SDL_VIDEODRIVER=offscreen   # Git Bash / MSYS2
  ```
- **GPU backend selection**: in a non-interactive Windows OpenSSH session, Direct3D 12 may fail swapchain presentation with `DXGI_ERROR_NOT_CURRENTLY_AVAILABLE (0x887A0022)`. Force Vulkan or let `ass-desktop` fall back automatically:
  ```bash
  export SDL_GPU_DRIVER=vulkan
  ```

### macOS (CI / Offscreen)
- **Offscreen video driver**:
  ```bash
  export SDL_VIDEODRIVER=offscreen   # or SDL_VIDEODRIVER=dummy
  ```
- **GPU backend**: macOS uses Metal (`SDL_GPU_DRIVER=metal`), which requires Metal-capable hardware (physical Mac, Apple Silicon runner, or PCIe GPU passthrough).

### General SDL3 Debugging & Validation
```bash
export SDL_HINT_LOGGING="*=verbose"   # or "*=info"
export SDL_GPU_DEBUG=1                # enable GPU validation / debug layers
```
