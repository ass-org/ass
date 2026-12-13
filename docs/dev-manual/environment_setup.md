# ASS Development Environment Setup

This guide covers setting up local and remote/containerized build & test environments for **ASS (Advanced Streaming Software)** using `./manage.py` and `./remote.py`.

Prerequisite: read [BUILDING.md](../../BUILDING.md), get an `ass-shell` (`ass-shell.sh` / `.command` / `.cmd`) working on your system and use it for the rest of this documentation: it gives `<tab>` completion to `ass/manage.py` and `ass/remote.py`.

## Local Workspace (`manage.py`)

```bash
ass/manage.py doctor desktop
ass/manage.py setup desktop
ass/manage.py build desktop
ass/manage.py test desktop          # --valgrind (Linux) or --functional
ass/manage.py install desktop
ass/manage.py bundle desktop
```

Or all in one command for setup, build, test, install, bundle:
```bash
ass/manage.py verify desktop # --clean optional
```

### Distribution Modes (`--dist`)
See [BUILDING.md, Distribution Modes](../../BUILDING.md#3-distribution-modes---dist): `portable` (default), `installer`, `distro`.

### Static Analysis, Formatting & Dead Code (`ass/manage.py lint`)
Optional tools on Debian/Ubuntu (`sudo apt install cppcheck clang-tidy clang-format vulture`):
```bash
ass/manage.py lint desktop [--cppcheck] [--clang-tidy] [--clang-format] [--vulture] [--licenses]
ass/manage.py lint --install-hooks   # install git pre-commit hooks across all workspace repos
```

### Quality Assurance Reports (`ass/manage.py qa`)
SBOM inventory, SPDX export and source line counts (`sloccount`, with exclusions from `ass/meta/sloccount.toml`: `third_party`, generated headers, build/download dirs):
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
TODO: not yet implemented.

### API Documentation (`ass/manage.py docs`)
```bash
ass/manage.py docs [all|sdk|desktop|tx]       # needs doxygen
```

## Instructions for native OS VMs

### macOS VM (libvirt)

For local macOS testing via libvirt/QEMU, see the reference domain XML in:
- `docs/files/macos-vm/ass-macos14.xml`

And take a look at https://github.com/kholia/osx-kvm

### Windows VM
TODO

### GNU/Linux Debian 13 VM
TODO

### Developer Prerequisites

For linting (`manage.py lint`) and API documentation (`manage.py docs`):

```bash
sudo apt install clang-tidy clang-format cppcheck doxygen shellcheck sloccount pipx
pipx install ruff
```

Verify all developer tools are available in `PATH`:

```bash
python3 ass/manage.py doctor --dev --skip-build-checks
```

## Instructions for native containers
TODO

## Multi-OS & Container Orchestration (`remote.py`)

`ass/remote.py` orchestrates builds, tests, and packaging across both **SSH hosts** and **local containers** (`distrobox` / `podman`), configured in `ass/meta/remote.toml` (copied from `ass/meta/remote.example.toml`).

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

Note: `sync` only sends the projects you name (plus `ass`). List the dependencies of what you build (for example `sync sdk mod-projectm`), or use the default list of `meta/remote.toml`.

