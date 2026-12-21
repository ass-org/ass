# Out-of-Process Isolated Mods (`browser-source` and `projectm`)

Heavy or runtime-sensitive mods isolate third-party C++ runtimes (Chromium/CEF, OpenGL 3.3 / `libprojectM v4`) inside dedicated out-of-process helper daemons spawned via `ass-launcher` (`SPAWN_MOD_HOST`) while publishing frames to `ass-desktop` over zero-copy GPU rings. Both `ass-mod-browser-source` and `ass-mod-projectm` share the standardized wire header, endpoint builder, and 4-slot ring lease tracker from `ass/ass_mod_host_ipc.h` (`ass_mod_ipc_hdr_t`, `ass_mod_ipc_build_endpoint()`, `ass_mod_ring_tracker_t`) as well as non-elidable `ass_secure_zero()` from `ass/ass_os_utils.h`.

## Browser Source (`ass-mod-browser-source`)

`ass-mod-browser-source` splits browser rendering across two OS processes so Chromium/CEF crashes, memory spikes, and C++ runtime dependencies remain strictly isolated from `ass`:

```mermaid
flowchart TD
    subgraph ASS["ass (Host Process - Pure C11 + ForkSDL GPU)"]
        ECS["Flecs ECS (BrowserSourceSettings)"]
        MOD["mod_browser_source (.so/.dll/.dylib)"]
        UI["Dear ImGui UI (Setup -> Mods / Sources / Interact)"]
        RING_IN["Imported 4-Slot FSDL_GPUTexture Ring"]
        MBOX["ASS Source Mailbox (Premultiplied BGRA8)"]
        ECS --> MOD
        UI --> MOD
        RING_IN --> MBOX
        RING_IN -->|"ass_ui_image_premul()"| UI
    end

    subgraph HOST["ass-browser-host (Out-of-Process Pure C11 CEF Daemon)"]
        IPC_S["IPC Server Thread"]
        SEC["Local Secret Store (browser_secrets.ini)"]
        CEF["libcef (C-API OSR + Alloy Style)"]
        GPU_R["4-Slot Exportable GPU Ring (Vulkan/D3D11/Metal)"]
        IPC_S -->|"TID_UI tasks"| CEF
        SEC -->|"${key} expand"| CEF
        CEF -->|"OnAcceleratedPaint blit"| GPU_R
    end

    GPU_R -.->|"Handles once (SCM_RIGHTS / DuplicateHandle / IOSurfaceID)"| RING_IN
    MBOX -->|"release_fn -> MSG_FRAME_RELEASED"| IPC_S
    MOD <-->|"Binary IPC (AF_UNIX / Named Pipe)"| IPC_S
    GPU_R -->|"MSG_FRAME_READY (slot_idx)"| MOD
```

### 4-Slot GPU Ring Lifecycle

Because CEF's `OnAcceleratedPaint` passes ephemeral pooled textures whose backing memory is reclaimed immediately upon callback return, `ass-browser-host` maintains a persistent **4-slot exportable BGRA8 GPU ring** per view:

```mermaid
sequenceDiagram
    participant CEF as CEF Compositor (TID_UI)
    participant Host as ass-browser-host
    participant Mod as mod_browser_source
    participant ASS as ASS Compositor (ForkSDL)

    CEF->>Host: OnAcceleratedPaint(ephemeral handle)
    Note over Host: First frame or resize -> create 4 exportable BGRA8 slots
    Host->>Mod: MSG_SLOT_POOL_INIT (pool_gen, 4 OS handles)
    Mod->>ASS: ass_gpu_import_shared_texture() x 4 (refcounted pool)
    Host->>Host: GPU-to-GPU blit into free slot N + sync
    Host->>Mod: MSG_FRAME_READY (pool_gen, slot_idx=N)
    Mod->>ASS: ass_source_sink_publish_frame(ZERO_COPY | PREMULTIPLIED | HW_SWIZZLED)
    ASS->>ASS: Sample slot N directly in premultiplied compositor
    ASS->>Mod: release_fn(pool, slot_idx=N)
    Mod->>Host: MSG_FRAME_RELEASED (pool_gen, slot_idx=N)
```

| OS | IPC Transport | Handle Transfer | Host Ring API | ASS Import API |
| :--- | :--- | :--- | :--- | :--- |
| **Linux** | `AF_UNIX` (`SOCK_STREAM`, `0600`) | `SCM_RIGHTS` DMA-BUF FDs | Vulkan (`VK_EXT_external_memory_dma_buf`, linear `B8G8R8A8_UNORM`) | `FSDL_ImportGPUTextureDmaBuf` |
| **Windows** | Overlapped Named Pipe + Job Object | `DuplicateHandle` NT `HANDLE` | D3D11/DXGI (`SHARED_NTHANDLE \| SHARED`, `B8G8R8A8_UNORM`) | `FSDL_ImportGPUTextureHandle` (`ID3D12Device::OpenSharedHandle`) |
| **macOS** | `AF_UNIX` (`SOCK_STREAM`, `0600`) | `IOSurfaceID` (`uint32_t`) | Metal + global `IOSurface` (`MTLPixelFormatBGRA8Unorm`) | `FSDL_ImportGPUTextureHandle` (`IOSurfaceLookup`) |

### Local Secret Isolation (`${key}`)

- `BrowserSourceSettings.url` in Flecs ECS stores only template strings (e.g. `https://example.com/overlay?token=${se_jwt}`).
- `Setup -> Mods -> Browser Source` sends write-only `MSG_SECRET_SET` / `MSG_SECRET_DELETE` messages to `ass-browser-host` and zeroes its input buffer immediately; only key names return via `MSG_SECRET_LIST_RESP`.
- `ass-browser-host` persists secrets in `<local_config_dir>/browser_secrets.ini` (`chmod 0600` on POSIX), expands `${key}` right before `cef_frame_t::load_url()`, and wipes stack buffers immediately. Missing keys abort navigation to `about:blank` and report only the key name.

## ProjectM Visualizer (`ass-mod-projectm`)

`ass-mod-projectm` isolates **libprojectM v4** and its **OpenGL 3.3 Core** context inside a singleton helper daemon (`ass-projectm-host`), so `ass` never loads OpenGL drivers or `libprojectM-4` into its own address space:

```mermaid
flowchart TD
    subgraph ASS["ass (Host Process - Pure C11, Zero OpenGL / Zero libprojectM)"]
        PROF["ass.profile.mods.mod_projectm\n(ProjectMSettings in profile.json)"]
        SETUP["Setup -> Mods (Fixed Panel)\nPreset Browser & Profile Options"]
        MOD["mod_projectm (.so/.dll/.dylib)\nSingleton Client + Fan-Out"]
        RING_IN["Imported 4-Slot FSDL_GPUTexture Ring"]
        MBOX["ASS Source Mailbox"]
        PROF <--> SETUP
        PROF --> MOD
        RING_IN --> MBOX
    end

    subgraph HOST["ass-projectm-host (Out-of-Process Singleton Daemon)"]
        IPC_S["IPC Server (AF_UNIX / Named Pipe)"]
        GL["Single OpenGL 3.3 Core Context"]
        PM4["libprojectM v4 (C API)"]
        GPU_R["4-Slot Exportable GPU Ring\n(Vulkan DMA-BUF / D3D11 DXGI / IOSurface)"]
        IPC_S --> PM4
        PM4 --> GL
        GL -->|"Y-flip FBO Blit + Sync"| GPU_R
    end

    GPU_R -.->|"Handles once (SCM_RIGHTS / DuplicateHandle / IOSurfaceID)"| RING_IN
    MBOX -->|"release_fn -> PM_MSG_FRAME_RELEASED"| IPC_S
    MOD <-->|"Binary IPC (PCM + .milk + Config)"| IPC_S
    GPU_R -->|"PM_MSG_FRAME_READY"| MOD
```

- **Singleton Source & Per-Profile Options**: Registers `"mod.projectm"` (`ASS_SOURCE_TYPE_SINGLETON`), storing `ProjectMSettings` on `ass.profile.mods.mod_projectm` via `ass_profile_get_mod_entity()`.
- **Platform Zero-Copy Rings**:
  - **Linux**: Vulkan linear `RGBA8` DMA-BUF <-> EGLImage (`GL_EXT_EGL_image_storage` / `glEGLImageTargetTexture2DOES`), exported via `SCM_RIGHTS`.
  - **Windows**: D3D11/DXGI `SHARED_NTHANDLE` `RGBA8` <-> `WGL_NV_DX_interop2`, exported via `DuplicateHandle`.
  - **macOS**: Global `IOSurface` `BGRA8` <-> CGL (`CGLTexImageIOSurface2D`), exported via `IOSurfaceID`.

## Companion Packaging Layout (`host/<arch>/`)

To prevent `ass`'s hot-reload shadow-copier (`mod_staging_copy_companions`) from copying large companion runtimes (CEF, `libprojectM-4`) on every startup or reload, helper binaries live in `host/<arch>/`:

- `data/mods/<mod_id>/<mod_id>.json`
- `data/mods/<mod_id>/<arch>/<mod_id>.{so,dll,dylib}`
- `data/mods/<mod_id>/host/<arch>/ass-*-host` (plus runtime shared libraries/assets)
