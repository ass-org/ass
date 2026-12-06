# ASS Development Environment Setup

This guide covers setting up local and remote/containerized build & test environments for **ASS (Advanced Streaming Software)** using `./manage.py` and `./remote.py`.

## Local Workspace

Clone the main orchestration repository (`ass`) and run `manage.py` from `ass/`:

```bash
cd ass
./manage.py doctor desktop
./manage.py setup desktop
./manage.py build desktop
./manage.py test desktop          # --valgrind (Linux) or --functional
./manage.py install desktop
./manage.py bundle desktop
./manage.py verify desktop        # setup -> build -> test -> install -> bundle (--clean optional)
```

### Distribution Modes (`--dist`)
- `portable` (default): self-contained portable bundle with local dependencies/prebuilts.
- `installer`: platform installer artifacts.
- `distro`: system-integrated FHS layout (`/usr/bin`, `/usr/share/ass/...`) using system libraries (`--from-source` / offline-friendly).

## Multi-OS and Container Orchestration (`remote.py`)

`ass/remote.py` orchestrates builds, tests, and packaging across both **SSH hosts** and **local containers** (`distrobox` / `podman`), configured in `ass/meta/remote.toml` (copied from `ass/meta/remote.example.toml`).

### Supported Transports
- `transport = "ssh"` (default): one-way sync (`rsync` on Linux/macOS, symlink-free `tar`-over-SSH on Windows) + remote execution.
- `transport = "distrobox"` / `transport = "podman"`: executes commands inside a local container (`distrobox enter <container>` or `podman exec <container>`). If `workspace` matches the local workspace, sync is skipped automatically.

See `meta/remote.example.toml` to create your `meta/remote.toml` then run verification or commands on any target:

```bash
./remote.py sync steamrt4 [--only-projects ...]
./remote.py verify steamrt4
./remote.py doctor fedora desktop --dist=distro
./remote.py doctor ass-w10 desktop --dist=distro
./remote.py setup debian13 desktop --dist=distro
```

## Native Linux Packaging (`ass-packaging/linux/`)

- **Debian 13 (Trixie)**: `ass-packaging/linux/ass/package-from-source.sh <version>` (plus `ass-assets` and `sdl3-shadercross`).
- **Fedora**: upcoming under `ass-packaging/linux/fedora/`.

## macOS VM (libvirt)

For linux-hosted local macOS VM via libvirt/QEMU:
- take a look at https://github.com/kholia/osx-kvm
- use the reference domain XML in `docs/files/macos-vm/ass-macos14.xml`
