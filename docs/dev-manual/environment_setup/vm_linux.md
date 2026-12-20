# Linux VMs (`ass-agy` and `ass-d13`)

This guide covers preparing Debian 13 (Trixie) Linux VMs for ASS development (`ass-agy`) and clean runtime/GPU verification (`ass-d13`).

## Development and Control VM (`ass-agy`)

`ass-agy` is the primary development environment (and optional AI agent host) from which you run `ass/manage.py` and `ass/remote.py`.

### Base System & User
- **OS**: Debian 13 (Trixie) attached to the `agy100` (`virbr1`) network.
- Create user `agy` (`uid=1001`):
  ```bash
  sudo useradd -m -u 1001 -s /bin/bash agy
  sudo usermod -aG sudo agy
  ```

### Optional: VirtioFS Share from KVM Host
VirtioFS requires shared memory backing in the Libvirt domain XML:
```xml
<memoryBacking>
  <source type='memfd'/>
  <access mode='shared'/>
</memoryBacking>
...
<devices>
  <filesystem type='mount' accessmode='passthrough'>
    <driver type='virtiofs'/>
    <source dir='/path/on/host/ass'/>
    <target dir='ass'/>
  </filesystem>
</devices>
```

Mount in `/etc/fstab` inside the guest:
```text
ass		/mnt/ass	virtiofs	defaults	0	0
```
```bash
sudo mkdir -p /mnt/ass
sudo mount /mnt/ass
```

### Development & Debian Packaging Tools
```bash
sudo apt update
sudo apt install -y build-essential gcc g++ clang pkg-config \
                    meson ninja-build git gdb rsync \
                    libvulkan1 mesa-vulkan-drivers vulkan-tools vulkan-validationlayers \
                    libfreetype-dev libharfbuzz-dev libfribidi-dev libsdl3-dev libsdl3-image-dev \
                    libva-dev libx264-dev libssl-dev \
                    debhelper devscripts quilt
```

Optional Debian packaging environment in `~/.bashrc`:
```bash
# Identity for dch and dpkg
export DEBFULLNAME="Your Name"
export DEBEMAIL="your.email@domain.org"

# dquilt alias for debian/patches
alias dquilt="quilt --quiltrc=${HOME}/.quiltrc-dpkg"
complete -F _quilt_completion $_quilt_complete_opt dquilt
```

`~/.quiltrc-dpkg`:
```bash
d=. ; while [ ! -d "$d/debian" -a $(readlink -e "$d") != / ]; do d="$d/.."; done
if [ -d "$d/debian" ] && [ -z "$QUILT_PATCHES" ]; then
    QUILT_PATCHES="debian/patches"
    QUILT_PATCH_OPTS="--reject-format=unified"
    QUILT_DIFF_ARGS="-p ab --no-timestamps --no-index --color=auto"
    QUILT_REFRESH_ARGS="-p ab --no-timestamps --no-index"
    QUILT_COLORS="diff_hdr=1;32:add=1;34:rem=1;31:part=1;33:brace=1;35:chunk=1;36:elide=1;37"
fi
```

### SSH Key for `remote.py`
Generate an Ed25519 key on `ass-agy` and deploy `~/.ssh/id_ed25519.pub` to `~/.ssh/authorized_keys` on all target machines (`ass-d13`, `ass-macos26`, `ass-w10`):
```bash
ssh-keygen -t ed25519 -N "" -f ~/.ssh/id_ed25519
```

### Optional: Antigravity CLI
```bash
curl -fsSL https://antigravity.google/cli/install.sh | bash
```
Installs `~/.local/bin/agy` and adds `~/.local/bin` to `PATH` in `~/.bashrc`.

## Clean Runtime and GPU Test VM (`ass-d13`)

`ass-d13` is a clean Debian 13 target decoupled from the dev VM, used to:
- Verify native Debian 13 builds, packages (`manage.py package all --debian`), and runtime behavior without hidden dev-machine dependencies.
- Run real-GPU functional tests and screenshots over an active Wayland/DBus session.
- Validate `SteamLinuxRuntime_4` portable bundles (see [Local Containers and SteamRT 4](containers.md#testing-steamrt-4-bundles-with-steam-and-a-physical-gpu-ass-d13)).

### Setup Checklist
1. Install minimal Debian 13 + OpenSSH server + `rsync` + `python3`.
2. Create user `agy` (`uid=1001`) and add `ass-agy`'s public key to `~/.ssh/authorized_keys`.
3. Install build prerequisites if compiling directly on `ass-d13` (see [Building from Source](../building-from-source.md)).
4. Configure `[hosts.ass-d13]` in `ass/meta/remote.toml`:
   ```toml
   [hosts.ass-d13]
   ssh = "ass-d13"
   os = "linux"
   workspace = "/home/agy/ass-remote-ws"
   python = "python3"
   has_gpu = true

   # Active graphical Wayland + DBus session for real-GPU functional tests
   [hosts.ass-d13.env]
   WAYLAND_DISPLAY = "wayland-0"
   XDG_RUNTIME_DIR = "/run/user/1001"
   DBUS_SESSION_BUS_ADDRESS = "unix:path=/run/user/1001/bus"
   ```
5. Verify from `ass-agy`:
   ```bash
   ass/remote.py ass-d13 sync
   ass/remote.py ass-d13 verify
   ass/remote.py ass-d13 package all --debian
   ```
