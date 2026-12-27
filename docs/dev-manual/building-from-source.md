# Building from Source

ASS is organized as a multi-repository workspace orchestrated by `ass/manage.py`. It never needs admin privileges, and you should run it as normal user. You can remote-build and test even uncommited work on various OS with `ass/remote.py`.

After "Everyone: get ass shell", you should run every command with a current directory equals to your created workspace dir, the one that contains a git cloned `ass` subfolder.

## Prerequisites

| Platform | Required Tools |
| --- | --- |
| **All platforms** | **Bash 3.2+**, **Git 2.20+**, **Python 3.9+** (stdlib only, no `pip` dependencies) |
| **GNU/Linux (any 2025+)** | **Meson 1.0+**, **Ninja**, **pkg-config**, GCC 11+ or Clang 14+ |
| **MacOS (15+, arm64 x86_64)** | Command-Line Tools for **Xcode 16+** (`clang`, `hdiutil`, `codesign`) |
| **Windows (10+, x86_64)** | Build Tools for **Visual Studio 2022+**,<br>`C:\Program Files\Git\bin\bash.exe` from [git-scm.org](https://git-scm.com/) |
| **Steam (desktop)** | for linux: **SteamRT4** SDK, for windows: see above |

For SDL3 or forksdl from source build (better to just use pre-builts), you need also: CMake 3.16+

For macOS and Windows: you may prefer using the full IDE, but isn't required (10+ GB). On Windows, ensure the Visual Studio C++ workload is installed and also select the **HLSL Tools** component.

For GNU/Linux system packaging (`--dist=distro`): you need also a hand of headers/libs:

- Debian-like: `libsdl3-dev libsdl3-image-dev libpipewire-0.3-dev libfreetype-dev libharfbuzz-dev libfribidi-dev libvulkan-dev libavcodec-dev libavformat-dev libavutil-dev libswscale-dev libswresample-dev`
- TODO others

For other helpers that aren't strictly for the build itself (`ass/manage.py doctor --dev`):

- `clang-format clang-tidy cppcheck doxygen graphviz mkdocs ruff shellcheck`
- currently only available on linux (please contribute, it deserve it!)

## Everyone: get ass shell

Instructions for GNU/Linux, macOS, Windows.

Create an empty workspace folder in your home directory (for example `ass-git-ws`) and clone `ass` inside it. All sibling repositories and build outputs (`ass-desktop/`, `download/`, `prebuilt/`, `install/`, `artifacts/`) will be placed next to `ass/` inside that folder:

```bash
mkdir ass-git-ws && cd ass-git-ws
git clone https://ass-project.org/git/ass
```
Note: github URL is fine too, but I think they make harm to [Free software](https://www.fsf.org/community/).
Also, don't let people try to limit the scope to "Open Source", please [say "Free software"](https://www.gnu.org/philosophy/free-software-for-freedom.html) (Free as in Freedom).

Then you should start `ass/shell` (Linux) or `ass/shell.command` (Mac) or `ass/shell.cmd` (Windows).
It will give `ass/manage.py` and `ass/remote.py` `<tab><tab>` auto-complete, which **helps a lot**.


## Everyone: system checks


Check your host environment at any time:

```bash
ass/manage.py doctor [--dev]
```

## Modder: build and create a mod

There no need to compile ASS dependencies, nor download or clone anything manually.<br>
`ass/manage.py` reads `ass/meta/manifest.repo.toml` to get everything needed.

```bash
ass/manage.py setup mod-skel-source # it will grab the sdk too
ass/manage.py build mod-skel-source
ass/manage.py test mod-skel-source
```

To create a new mod:

- just copy `ass-git-ws/ass-mod-skel-source`
- to a new name like `ass-git-ws/ass-mod-my-awesome-thing`
- and use `ass-git-ws/ass/meta/manifest.example.toml` to create `manifest.local.toml`
- redo the commands like above, using your mod name
- you can run and leave ASS running and get your mod hot-reloaded at each mod rebuild

## Contributor: build ass-desktop

This uses prebuilt dependencies by default, try this first.<br>

```bash
ass/manage.py setup desktop
ass/manage.py build desktop
ass/manage.py test desktop
```
Other on-demand locally compilable deps are available: (`ass/manage.py setup ffmpeg sdl`).<br>
Alternative: generate an IDE Project Without Compiling (Xcode / Visual Studio), or force building through the IDE:

```bash
ass/manage.py build desktop --configure-only
ass/manage.py build desktop --use-ide
```

By default on macOS, `ass/manage.py build` generates an IDE-free universal `build-mac/Makefile` targeting macOS 15+ (`arm64` and `x86_64`) alongside `ass-desktop/build-mac/ass-desktop.xcodeproj`.

On Windows or macOS: upstream dependencies (`ass-sdk`, `ass-sdl`, `SDL3_image`, etc.) are fetched or built automatically, and `--configure-only` stops after generating `ass-desktop/build-mac/ass-desktop.xcodeproj` (macOS) or `ass-desktop/build-win/ass-desktop.sln` (Windows).

## Core dev: build everything

```bash
ass/manage.py setup all --from-source
ass/manage.py build all --from-source
ass/manage.py test all
```

## Packagers: integrate

We want to make everyone's life easy and we'll miss some points on our multi-OS journey.<br>
Please tell us what we can do on our side to allow you to not maintain quirks or patches.

We provide 2 archives for full source-only offline builds:

- `ass-vX.Y.Z-sources.tar.xz`
- `ass-assets-vX.Y.Z-W.zip`

You should extract them in a way to have `ass-assets` dir at same level as `ass` dir.

```bash
export BUILD_TYPE=RelWithDebInfo
ass/manage.py setup desktop --dist=distro
ass/manage.py build desktop --dist=distro
ass/manage.py test desktop --dist=distro
DESTDIR=/path/to/pkgroot ass/manage.py install desktop --dist=distro
```

Note on distribution Modes (`--dist`):

| `--dist` value | External Libraries | Install Layout | Artifact Kind |
| --- | --- | --- | --- |
| **`portable`** *(default)* | Bundled (`SDL3`, `FFmpeg`; system `SDL3` on SteamRT4; `glslang-tools` build-dep on Linux for `.spv`) | Self-contained directory with `ass.tag` (`portable\n`) (`install/<project>/`) | `-portable.{zip,tar.xz}` |
| **`installer`** | Bundled (`.dll` / `.framework`) | System install layout without `ass.tag` (`%APPDATA%` / `~/Library`) | `-installer.*` |
| **`distro`** | System libraries via `pkg-config` (`ass-sdl`/`ass-ffmpeg`/`externals.toml` skipped) | FHS `/usr` + `DESTDIR` via `meson install` | Handled by distro packager (`deb`/`rpm`/etc.) |


## Core Dev: producing all artifacts

GitHub CI wokflow are maintained and effective, but we want to have opportunity to migrate them without pain or delays if anything itch us there.

### Portable / Installer Bundle

```bash
export BUILD_TYPE=RelWithDebInfo
ass/manage.py build desktop
ass/manage.py test desktop
ass/manage.py codesign desktop
ass/manage.py install desktop
ass/manage.py bundle desktop --overwrite
```

Produced archives are written to `ass/artifacts/`.

### Offline-buildable sourceball

```bash
ass/manage.py setup all --from-source --repos-only
ass/manage.py bundle all --source-only-bundle --overwrite
```

`--repos-only` clones/syncs all git repositories and fetches/patches the managed C/C++ third-party sources declared in `meta/third_party.toml` (leaving `.third_party_stamp` markers in place), while skipping large prebuilt binaries and media packs. The resulting `ass-vX.Y.Z-sources.tar.xz` can be compiled offline on Linux with `--dist=distro`.

## Everyone: our software workflow

For linting, QA reports, API docs generation, headless/CI execution, local containers (`distrobox`/`podman`, SteamRT 4), and multi-OS SSH verification (`ass/remote.py` across Linux, macOS, and Windows VMs), see the **[Development Environment Setup](environment_setup/README.md)** guide.

## Troubleshooting

### Windows specific

- **D3D12 Debug Layer Crash / `D3D Error 887e0003`**: If Debug builds crash on shutdown inside `d3d12SDKLayers.dll` or log `D3D12 SDKLayers dll does not match the D3D12SDKVersion of D3D12 Core dll`, reinstall the **Graphics Tools** optional feature (*Windows Settings → Apps → Optional features → Graphics Tools*) so `d3d12SDKLayers.dll` matches `D3D12Core.dll`.
- **Faster Builds (Windows Defender Exclusion)**: Real-time scanning of `.obj`/`.pdb`/`.pch` files significantly slows down MSBuild. Exclude your workspace folder in an elevated PowerShell prompt:
  ```powershell
  Add-MpPreference -ExclusionPath "C:\Users\YOURUSER\ass-git-ws"
  ```

