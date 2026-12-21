# Repository Topology (11 Git Repositories + `ass-www`)

Dependency graph source of truth: [`ass/meta/manifest.repo.toml`](../../meta/manifest.repo.toml).

---

## 1. Repository Inventory

| # | Directory | Manifest Name | Type | Dependencies (`kind`) | Role |
|---|---|---|---|---|---|
| 1 | `ass` | *(orchestrator)* | orchestrator | — | `manage.py`, `remote.py`, `manage_lib/`, `meta/`, `specs/`, packaging, containers |
| 2 | `ass-sdl` | `sdl` | `lib` | — | SDL3 + SDL3_image + `forksdl` (`FSDL_GPU` with zero-copy extensions) |
| 3 | `ass-assets` | `assets` | `assets` | — | Fonts (Plus Jakarta Sans, JetBrains Mono, Lucide, etc.) & CC0 9-slice packs |
| 4 | `ass-ffmpeg` | `ffmpeg` | `lib` | — | Minimal LGPL FFmpeg build (`swresample`, `swscale`, muxers, HW codecs) |
| 5 | `ass-sdk` | `sdk` | `sdk` | — | Public C11 headers (`ass/`, `tx/`, `third_party/`) & link stubs (`ass-engine`, `ass-ui`) |
| 6 | `ass-tx` | `tx` | `companion` | `sdk` (`headers`), `sdl` (`binary`), `ffmpeg` (`binary`) | Isolated encoder/audio daemon (`ass-tx`), recovery UI (`ass-tx-ui`), sim (`ass-tx-sim`) |
| 7 | `ass-desktop` | `desktop` | `app` | `sdk` (`headers`), `sdl` (`binary`), `tx` (`binary`), `assets` (`binary`) | Host `ass`, `libass-engine`, `libass-ui`, in-tree mods, shaders, tests |
| 8 | `ass-mod-skel-source` | `mod-skel-source` | `mod` | `sdk` (`binary`), `sdl` (`binary`), `desktop` (`runtime`) | Reference template mod for third-party developers |
| 9 | `ass-mod-browser-source` | `mod-browser-source` | `mod` | `sdk` (`binary`), `sdl` (`binary`), `desktop` (`runtime`) | Out-of-process browser source mod (CEF C-API) |
| 10 | `ass-mod-projectm` | `mod-projectm` | `mod` | `sdk` (`binary`), `sdl` (`binary`), `desktop` (`runtime`) | Out-of-process audio-reactive visualizer mod (`libprojectM`) |
| 11 | `ass-mod-shader-hotreload` | `mod-shader-hotreload` | `mod` | `sdk` (`binary`), `sdl` (`binary`), `desktop` (`runtime`) | Developer live HLSL shader hot-reload mod (`sdl3_shadercross`) |
| *12* | `ass-www` | `www` *(not in manifest)* | showcase | — | Static showcase website (`flat1/public/`), design system, release screenshots & clips |

---

## 2. Dependency Graph

```mermaid
flowchart LR
    SDL["ass-sdl (forksdl + SDL3)"]
    FFMPEG["ass-ffmpeg"]
    ASSETS["ass-assets"]
    SDK["ass-sdk (headers + stubs)"]
    TX["ass-tx (ass-tx + ass-tx-ui)"]
    DESKTOP["ass-desktop (ass + libass-engine + libass-ui)"]
    MODS["ass-mod-* (4 mods)"]
    ASS["ass (orchestrator + specs)"]

    SDK -->|"headers"| TX
    SDL -->|"binary"| TX
    FFMPEG -->|"binary"| TX

    SDK -->|"headers"| DESKTOP
    SDL -->|"binary"| DESKTOP
    TX -->|"binary"| DESKTOP
    ASSETS -->|"binary"| DESKTOP

    SDK -->|"binary (stubs)"| MODS
    SDL -->|"binary"| MODS
    DESKTOP -->|"runtime"| MODS

    ASS -.->|"orchestrates & verifies"| SDL
    ASS -.->|"orchestrates & verifies"| TX
    ASS -.->|"orchestrates & verifies"| DESKTOP
    ASS -.->|"orchestrates & verifies"| MODS
```
