# Building from Source

ASS is organized as a multi-repository workspace orchestrated by `ass/manage.py`. It never needs admin privileges, and you should run it as normal user. You can remote-build and test even uncommited work on various OS with `ass/remote.py`.

After "Everyone: get ass shell", you should run every command with a current directory equals to your created workspace dir, the one that contains a git cloned `ass` subfolder.

## Prerequisites

| Platform | Required Tools |
| --- | --- |
| **All platforms** | **Bash 3.2+**, **Git 2.20+**, **Python 3.9+** (stdlib only, no `pip` dependencies) |
| **Linux** | **Meson 1.0+**, **Ninja**, **pkg-config**, GCC 11+ or Clang 14+ (C11 / C++17) |
| **macOS (15+, arm64)** | **Xcode 16+** (`xcodebuild`, `hdiutil`, `codesign`) |
| **Windows (10+ x64)** | **Visual Studio 2022+** with "Desktop C++ workload",<br>[git-scm.org](https://git-scm.com/) `C:\Program Files\Git\bin\bash.exe` |
| **Steam** | **SteamRT4** SDK |

For SDL3 or forksdl from source build (better to just use pre-builts), you need also: CMake 3.16+

For linux system packaging (`--dist=distro`) you need also: `libsdl3-dev libsdl3-image-dev libpipewire-0.3-dev libfreetype-dev libharfbuzz-dev libfribidi-dev libvulkan-dev libavcodec-dev libavformat-dev libavutil-dev libswscale-dev libswresample-dev`


## Everyone: get ass shell

Instructions for Linux, macOS, Windows.

Create an empty workspace folder in your home directory (for example `git`) and clone `ass` inside it. All sibling repositories and build outputs (`ass-desktop/`, `download/`, `prebuilt/`, `install/`, `artifacts/`) will be placed next to `ass/` inside that folder:

```bash
mkdir git && cd git
git clone https://ass-project.org/git/ass
```
Note: github URL is fine too, but I think they make harm to [Free software](https://www.fsf.org/community/).
Please [say "Free software"](https://www.gnu.org/philosophy/free-software-for-freedom.html) as in Freedom and don't let people try to limit it to "Open Source".

Then you should start `ass/shell` (Linux) or `ass/shell.command` (Mac) or `ass/shell.cmd` (Windows).
It will give `ass/manage.py` and `ass/remote.py` `<tab><tab>` auto-complete, which **helps a lot**.


## Everyone: system checks


Check your host environment at any time:

```bash
ass/manage.py doctor [--dev]
```

## Modder: build and create a mod

There no need to compile ASS dependencies, nor download or clone anything manually. `ass/manage.py` reads `ass/meta/manifest.repo.toml` to get everything needed.

```bash
ass/manage.py setup mod-skel-source # it will grab the sdk too
ass/manage.py build mod-skel-source
ass/manage.py test mod-skel-source
```

To create a new mod:

- just copy `git/mod-skel-source` to a new name like `git/mod-my-awesome-thing`
- and use `git/ass/meta/manifest.example.toml` to create `manifest.local.toml`
- redo the commands as above with your mod name
- you can leave ASS running and get your mod hot-reloaded

## Contributor: build ass-desktop

This uses prebuilt dependencies by default, try this first, and if needed you can call setup for other wanted locally compiled dependencies.

```bash
ass/manage.py setup desktop
ass/manage.py build desktop
ass/manage.py test desktop
```

Alternative: generate an IDE Project Without Compiling (Xcode / Visual Studio), or force building through the IDE on macOS:

```bash
ass/manage.py build desktop --configure-only
ass/manage.py build desktop --use-ide
```

By default on macOS, `ass/manage.py build` generates an IDE-free universal `build-mac/Makefile` targeting macOS 15+ (`arm64` and `x86_64`) alongside `ass-desktop/build-mac/ass-desktop.xcodeproj`. Upstream dependencies (`ass-sdk`, `ass-sdl`, `SDL3_image`, etc.) are fetched or built automatically, and `--configure-only` stops after generating `ass-desktop/build-mac/ass-desktop.xcodeproj` (macOS) or `ass-desktop/build-win/ass-desktop.sln` (Windows).

## Core dev: build everything

```bash
ass/manage.py setup all --from-source
ass/manage.py build all --from-source
ass/manage.py test all
```

## Packagers: integrate

We want to make everyone's life easy and will miss some points at first try in our multi-OS constraints, please say us what we can improve on our side to not maintain intregration quirks or patches on your side before writing them.

We provide 2 archives for full source-only offline builds:

- `ass-vX.Y.Z-sources.tar.xz`
- `ass-assets-vX.Y.Z-W.zip`

You should extract them in a way to have `ass-assets` dir at same level as `ass` dir.

```bash
ass/manage.py setup desktop --dist=distro
ass/manage.py build desktop --dist=distro --build-type=RelWithDebInfo
ass/manage.py test desktop --dist=distro --build-type=RelWithDebInfo
DESTDIR=/path/to/pkgroot ass/manage.py install desktop --dist=distro --build-type=RelWithDebInfo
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
ass/manage.py build desktop --build-type=RelWithDebInfo
ass/manage.py test desktop --build-type=RelWithDebInfo
ass/manage.py codesign desktop --build-type=RelWithDebInfo
ass/manage.py install desktop --build-type=RelWithDebInfo
ass/manage.py bundle desktop --build-type=RelWithDebInfo --overwrite
```

Produced archives are written to `ass/artifacts/`.

### Offline-buildable sourceball

```bash
ass/manage.py setup all --from-source --repos-only
ass/manage.py bundle all --source-only-bundle --overwrite
```

`--repos-only` clones/syncs all git repositories and fetches/patches the managed C/C++ third-party sources declared in `meta/third_party.toml` (leaving `.third_party_stamp` markers in place), while skipping large prebuilt binaries and media packs. The resulting `ass-all-*-sources.tar.xz` can be compiled offline on Linux with `--dist=distro`.

## Everyone: our software workflow

For linting, QA reports, API docs generation, headless/CI execution, local containers (`distrobox`/`podman`, SteamRT 4), and multi-OS SSH verification (`ass/remote.py` across Linux, macOS, and Windows VMs), see the **[Development Environment Setup](environment_setup/README.md)** guide.

## Troubleshooting

### Windows specific

- **D3D12 Debug Layer Crash / `D3D Error 887e0003`**: If Debug builds crash on shutdown inside `d3d12SDKLayers.dll` or log `D3D12 SDKLayers dll does not match the D3D12SDKVersion of D3D12 Core dll`, reinstall the **Graphics Tools** optional feature (*Settings → Apps → Optional features → Graphics Tools*) so `d3d12SDKLayers.dll` matches `D3D12Core.dll`.
- **Faster Builds (Windows Defender Exclusion)**: Real-time scanning of `.obj`/`.pdb`/`.pch` files significantly slows down MSBuild. Exclude your workspace folder in an elevated PowerShell prompt:
  ```powershell
  Add-MpPreference -ExclusionPath "C:\Users\agy\git"
  ```

