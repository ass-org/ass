# macOS Real Hardware Setup

This guide covers preparing a physical Mac (for example an Apple Silicon Mac mini) as a remote build and GPU test target for `ass/remote.py`.

## User Account and SSH

- Create a dedicated non-admin `agy` account in **System Settings > Users and Groups**.
- Enable **Remote Login** in **System Settings > General > Sharing**.
- Add `agy` to the list of authorized Remote Login users.
- Install the controller's SSH public key into `~agy/.ssh/authorized_keys`:

```sh
mkdir -p ~/.ssh
chmod 700 ~/.ssh
cat >> ~/.ssh/authorized_keys
chmod 600 ~/.ssh/authorized_keys
```

Unlike Linux Wayland hosts, macOS lets an SSH session belonging to the logged-in desktop user open Cocoa and Metal windows directly in that interactive session.

## Developer Tools

- Install **Xcode** (or Xcode Command Line Tools if you only need `make` and `clang`).
- When building `ass-sdl` (`forksdl`) from source, download the Metal Toolchain component so `Metal_Blit.h` can be compiled:

```sh
xcodebuild -downloadComponent MetalToolchain
```

- Install **CMake** either via Homebrew (`cmake` in `PATH`) or as the system-wide app bundle at `/Applications/CMake.app`.
    - `manage.py` detects `/Applications/CMake.app/Contents/bin/cmake` automatically on macOS.
    - Prefer `brew install cmake` if you also want `cmake` directly in interactive shells.
- Install **Python 3.9+** (the system Python 3 shipped with Xcode Command Line Tools is sufficient).
- Install **ffprobe** (for example via Homebrew `ffmpeg`) if you want full codec/stream checks in functional tests.

## Optional Prebuilt Dependencies

If you want to skip building `ass-sdl` and `ass-ffmpeg` from source on the Mac, populate `prebuilt/` inside the configured `workspace` directory with prebuilt `ass-sdl` and `ass-ffmpeg` trees.

`ass/manage.py` automatically detects prebuilts when the corresponding source repository (`ass-sdl`, `ass-ffmpeg`) is absent from the workspace.

## Remote Configuration

Add a host entry in `ass/meta/remote.toml`:

```toml
[hosts.lud-m2]
ssh = "lud-m2"
os = "darwin"
has_gpu = true
workspace = "/Users/agy/ass-git-ws"
python = "python3"
```

Verify connectivity and run a build or GPU functional test from your workstation:

```sh
ass/remote.py lud-m2 sync
ass/remote.py lud-m2 build all
ass/remote.py lud-m2 test all
ass/remote.py lud-m2 functional-test
```
