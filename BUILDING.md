# Building ASS (Advanced Streaming Software)

ASS is organized as a multi-repository workspace orchestrated by `./manage.py` in the `ass` repository (`python manage.py` on Windows).

`manage.py` never need admin privileges, and should ran as normal user. You can remote-build even uncommited work on various OS with `./remote.py`.

---

## Prerequisites

| Platform | Required Tools |
| --- | --- |
| **All platforms** | **Python 3.11+** (stdlib only, no `pip` dependencies), **Git 2.20+**, **CMake 3.16+**, **Bash 3.2+** |
| **Linux / SteamRT4** | **Meson 1.0+**, **Ninja**, **pkg-config**, GCC 11+ or Clang 14+ (C11 / C++17). For `--dist=distro`: `libsdl3-dev`, `libsdl3-image-dev`, `libpipewire-0.3-dev`, `libfreetype-dev`, `libvulkan-dev`, `libavcodec-dev`, `libavformat-dev`, `libavutil-dev`, `libswscale-dev`, `libswresample-dev`. |
| **macOS (15+, arm64)** | **Xcode 16+** (`xcodebuild`, `hdiutil`, `codesign`), **Python 3.11+** (Homebrew or python.org - Apple's `/usr/bin/python3` is 3.9). |
| **Windows (10+ x64)** | **Visual Studio 2022+** (Desktop C++ workload / MSBuild / `vswhere.exe`), **Git for Windows** (`C:\Program Files\Git\bin\bash.exe` - PowerShell is never used), **Python 3.11+**. |


## Quick Start by Use Case

Instructions for Linux, macOS, Windows.

Create an empty workspace folder in your home directory (for example ass-workspace) and clone ass inside it. All sibling repositories and build outputs (ass-desktop, prebuilt/, install/, artifacts/) will be placed next to ass/ inside that folder:

```bash
mkdir ass-workspace && cd ass-workspace
git clone https://ass-project.org/git/ass
```
Note: github URL is fine too, but I think they make harm to [Free software](https://www.fsf.org/community/).
Please [say "Free software"](https://www.gnu.org/philosophy/free-software-for-freedom.html) as in Freedom and don't let people try to limit it to "Open Source".

Then you should start `ass/shell` (Linux) or `ass/shell.command` (Mac) or `ass/shell.cmd` (Windows).
It will give `ass/manage.py` and `ass/remote.py` `<tab><tab>` auto-complete, which **helps a lot**.

Check your host environment at any time:

```bash
ass/manage.py doctor [--dev]
```

### Build a Mod (Modder, no need to compile ASS Desktop or FFmpeg)

```bash
ass/manage.py setup mod-skel-source
ass/manage.py build mod-skel-source
ass/manage.py test mod-skel-source
```

To create a new mod:
- just copy `ass-workspace/mod-skel-source` to a new name like `ass-workspace/mod-my-awesome-thing`
- and use `ass-workspace/ass/meta/manifest.example.toml` to create `manifest.local.toml`
- redo the commands as above with your mod name
- you can leave ASS running and get your mod hot-reloaded

### Build ASS Desktop (Contributor, uses prebuilt dependencies)

```bash
cd ass
ass/manage.py setup desktop
ass/manage.py build desktop
ass/manage.py test desktop
```

### Generate an IDE Project Without Compiling (Xcode / Visual Studio)

```bash
ass/manage.py build desktop --configure-only
```

Upstream dependencies (`ass-sdk`, `ass-sdl`, etc.) are still built if needed, and `manage.py` stops after generating `ass-desktop/build-mac/ass-desktop.xcodeproj` (macOS) or `ass-desktop/build-win/ass-desktop.sln` (Windows).

### Build Everything from Source (Core Developer)

```bash
ass/manage.py setup all --from-source
ass/manage.py build all --from-source
ass/manage.py test all
```

### Linux Distribution Packaging (`--dist=distro`, system libraries + FHS)

```bash
ass/manage.py setup desktop --dist=distro
ass/manage.py build desktop --dist=distro --build-type=RelWithDebInfo
ass/manage.py test desktop --dist=distro --build-type=RelWithDebInfo
DESTDIR=/path/to/pkgroot ass/manage.py install desktop --dist=distro --build-type=RelWithDebInfo
```

## 3. Distribution Modes (`--dist`)

| `--dist` value | External Libraries | Install Layout | Artifact Kind |
| --- | --- | --- | --- |
| **`portable`** *(default)* | Bundled (`SDL3`, `FFmpeg`; system `SDL3` on SteamRT4; `glslang-tools` build-dep on Linux for `.spv`) | Self-contained directory with `portable.txt` (`install/<project>/`) | `-portable.{zip,tar.xz}` |
| **`installer`** | Bundled (`.dll` / `.framework`) | System install layout without `portable.txt` (`%APPDATA%` / `~/Library`) | `-installer.*` |
| **`distro`** | System libraries via `pkg-config` (`ass-sdl`/`ass-ffmpeg`/`externals.toml` skipped) | FHS `/usr` + `DESTDIR` via `meson install` | Handled by distro packager (`deb`/`rpm`/etc.) |

---

## 4. Packaging & Offline Sourceballs

### Portable / Installer Bundle

```bash
ass/manage.py build desktop --build-type=RelWithDebInfo
ass/manage.py test desktop --build-type=RelWithDebInfo
ass/manage.py codesign desktop --build-type=RelWithDebInfo
ass/manage.py install desktop --build-type=RelWithDebInfo
ass/manage.py bundle desktop --build-type=RelWithDebInfo --overwrite
```

Produced archives are written to `../artifacts/` (relative to `ass/`).

### Offline-Buildable Sourceball (`--source-only-bundle`)

```bash
ass/manage.py setup all --from-source --repos-only
ass/manage.py bundle all --source-only-bundle --overwrite
```

`--repos-only` clones/syncs all git repositories and fetches/patches the managed C/C++ third-party sources declared in `meta/third_party.toml` (leaving `.third_party_stamp` markers in place), while skipping large prebuilt binaries and media packs. The resulting `ass-all-*-sources.tar.xz` can be compiled offline on Linux with `--dist=distro`.

---

## 5. Common Flags & Environment Variables

| Option / Variable | Scope | Description |
| --- | --- | --- |
| `--dist {portable,installer,distro}` | all actions | Distribution layout/packaging mode (default: `portable`). |
| `--from-source` | `setup`, `build` | Ignore prebuilt archives and build all dependencies from source. |
| `--build-type {Debug,RelWithDebInfo}` | `setup`, `build`, `test`, `codesign`, `install`, `bundle` | Build configuration (fallback: `$BUILD_TYPE`, default: `Debug`). |
| `-j N` / `--jobs N` | `build` | Number of parallel compiler jobs. |
| `--configure-only` | `build` | Run configure / IDE generation on the target project without compiling it. |
| `--sync` | `setup` | Explicitly checkout and fast-forward pull existing local git repos to manifest revisions. |
| `--repos-only` | `setup` | Clone/sync repos and prepare `meta/third_party.toml` sources only; skip external/asset downloads. |
| `--without-gpu` | `test` | Run only headless / CPU tests (CI runners without GPU). |
| `--overwrite` | `bundle` | Replace an existing artifact without prompting (required in CI / non-interactive runs). |
| `-v` / `--verbose` (or `VERBOSE=1`) | all actions | Print executed commands and detailed progress logs. |
| `MANIFEST_DIR=/path` | env | Override `ass/meta/` when testing custom manifests. |

---

## 6. Remote Multi-OS Verification (`remote.py`)

For multi-OS development over SSH (Linux, macOS, Windows), copy `meta/remote.example.toml` to `meta/remote.toml` (git-ignored), then run:

```bash
ass/remote.py -v ass-d13 sync
ass/remote.py -v ass-d13 verify desktop
ass/remote.py -v ass-d13 build desktop --dist=distro
ass/remote.py -v ass-d13 test desktop --valgrind
```

## Workspace Code Search

To grep across all `ass*` repositories in the workspace (tracked + untracked non-ignored files only, skipping `build-*`, `prebuilt`, etc.):

```bash
ass/scripts/code_search.sh -E 'SDL_App(Init|Event|Iterate|Quit)'
```
