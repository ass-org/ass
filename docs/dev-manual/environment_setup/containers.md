# Local Containers (`distrobox` / `podman`) and Steam Runtime 4

`ass/remote.py` supports `transport = "distrobox"` and `transport = "podman"` to build, test, and package ASS inside local Linux containers without maintaining separate VMs.

## Steam Runtime 4 SDK (`steamrt4` via Distrobox)

Official Valve documentation for the Steam Runtime 4 SDK:
<https://gitlab.steamos.cloud/steamrt/steamrt4/sdk/-/blob/steamrt/steamrt4/README.md>

### Container Creation
1. Install `distrobox` (and `podman`) on your Linux host/dev VM:
   ```bash
   sudo apt install -y distrobox podman
   ```
2. Create the Steam Runtime 4 SDK container (x86_64 OCI image based on Debian 13 with GCC 14, Clang 19, Meson, Ninja, SDL3, SDL3_image, FreeType, PipeWire, and Vulkan):
   ```bash
   distrobox create -i registry.gitlab.steamos.cloud/steamrt/steamrt4/sdk steamrt4
   ```
3. Verify interactive access:
   ```bash
   LANG=C distrobox enter steamrt4
   ```

> [!NOTE]
> - `LANG=C` avoids locale warnings inside the SteamRT 4 image.
> - Because Distrobox inherits the host `PATH`, place `/usr/bin` ahead of any host virtualenv so the container's `/usr/bin/python3` is used.

### `meta/remote.toml` Configuration
Add a `steamrt4` host entry in `ass/meta/remote.toml`:
```toml
[hosts.steamrt4]
transport = "distrobox"
container = "steamrt4"
os = "linux"
workspace = "/home/YOURUSER/git"    # matches local workspace -> sync is skipped automatically
python = "/usr/bin/python3"
has_gpu = false

[hosts.steamrt4.env]
LANG = "C"
PATH = "/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin"
```

Run builds and verification via `remote.py`:
```bash
ass/remote.py steamrt4 doctor desktop
ass/remote.py steamrt4 verify
```

## Other Linux Distro Containers (`distrobox` / `podman`)

You can add any Linux distribution container (e.g., Fedora, Arch, Ubuntu) to test `--dist=distro` dependency resolution and builds:

```bash
distrobox create -i registry.fedoraproject.org/fedora:latest fedora
```

Example `meta/remote.toml` entry:
```toml
[hosts.fedora]
transport = "distrobox"
container = "fedora"
os = "linux"
workspace = "/home/YOURUSER/git"
python = "/usr/bin/python3"
has_gpu = false
```

```bash
ass/remote.py fedora doctor desktop --dist=distro
ass/remote.py fedora build desktop --dist=distro
```

## Testing SteamRT 4 Bundles with Steam and a Physical GPU (`ass-d13`)

> [!TIP]
> **Personal Steam account vs. dedicated project account**:
> To test ASS inside the real Steam + GPU runtime on a Linux test machine (`ass-d13`), you do **not** need a Steamworks Partner account or a published AppID. Your personal Steam account can install `Steam Linux Runtime 4.0` and add a local binary as a **Non-Steam Game** (strictly local to the machine).

### Recommended Steps
1. **Build the portable `steamrt4` bundle**:
   ```bash
   ass/remote.py steamrt4 verify
   ```
2. **Install `Steam Linux Runtime 4.0` on the target machine (once)**:
   With the Steam client running on `ass-d13`:
   ```bash
   steam steam://install/4183110
   ```
   This downloads the official `pressure-vessel` runtime into `~/.local/share/Steam/steamapps/common/SteamLinuxRuntime_4` (or `~/.steam/root/steamapps/common/SteamLinuxRuntime_4`).
3. **Deploy the bundle under `$HOME` on `ass-d13`**:
   > [!IMPORTANT]
   > `pressure-vessel` exposes `$HOME` by default, but not necessarily `/mnt/...` (unless `PRESSURE_VESSEL_FILESYSTEMS_RO` is set). Copying the bundle under `~/` avoids missing shaders, captures, or mods inside the Steam container.
   ```bash
   rsync -av --delete ~/git/artifacts/steamrt4-bundle/ ass-d13:~/ass-steamrt4-bundle/
   ```
4. **Level 1 — Direct CLI test inside `SteamLinuxRuntime_4` Platform**:
   The `steamrt4` SDK includes `-dev` packages that are absent from the end-user **Platform** runtime. Always validate against the Platform runtime on an active graphical session:
   ```bash
   SLR4="$HOME/.local/share/Steam/steamapps/common/SteamLinuxRuntime_4"
   [ -d "$SLR4" ] || SLR4="$HOME/.steam/root/steamapps/common/SteamLinuxRuntime_4"

   # Verify zero missing shared libraries in the SteamRT 4 Platform
   "$SLR4/run" -- ldd ~/ass-steamrt4-bundle/ass-desktop
   "$SLR4/run" -- ldd ~/ass-steamrt4-bundle/libass-engine.so.0

   # Run an automated timeline or interactive session on the physical GPU
   "$SLR4/run" -- ~/ass-steamrt4-bundle/ass-desktop --portable
   ```
5. **Level 2 — Test via the Steam Client ("Non-Steam Game")**:
   - In Steam: **Games → Add a Non-Steam Game to My Library… → Browse…** → select `~/ass-steamrt4-bundle/ass-desktop`.
   - Right-click the entry → **Properties…**:
     - **Launch Options**: `--portable`
     - **Compatibility** → check **Force the use of a specific Steam Play compatibility tool** → select **Steam Linux Runtime 4.0**.
   - **Diagnostics if an issue occurs under Steam**:
     - Capture container logs in `~/slr-non-steam-game-*.log`:
       ```text
       PRESSURE_VESSEL_VERBOSE=1 %command% --portable
       ```
     - Open an interactive shell in the exact Steam launch environment:
       ```text
       steam-runtime-launch-options -- %command% --portable
       ```

### Official Valve References
- Steam Linux Runtime developer guide: <https://gitlab.steamos.cloud/steamrt/steam-runtime-tools/-/blob/main/docs/slr-for-game-developers.md>
- SteamRT 4 SDK README: <https://gitlab.steamos.cloud/steamrt/steamrt4/sdk/-/blob/steamrt/steamrt4/README.md>
- SteamRT 4 Platform OCI image (useful for strict Platform CI/headless testing): <https://gitlab.steamos.cloud/steamrt/steamrt4/platform>
- Non-Steam Games FAQ: <https://help.steampowered.com/en/faqs/view/4B8B-9697-2338-40EC>
