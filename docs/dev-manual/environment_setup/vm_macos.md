# macOS VM (`ass-macos14` / `ass-macos26`)

This guide covers setting up a local macOS KVM/Libvirt VM and preparing it as a remote build & test target for `ass/remote.py`.

## Preparation with OSX-KVM

1. Clone [kholia/OSX-KVM](https://github.com/kholia/OSX-KVM) on the KVM host.
2. Download the macOS recovery image (e.g., Sonoma or newer):
   ```bash
   ./fetch-macOS-v2.py --shortname=sonoma
   qemu-img convert BaseSystem.dmg -O raw BaseSystem.img
   ```
3. Create the main APFS virtual disk:
   ```bash
   qemu-img create -f qcow2 ass-macos14.qcow2 128G
   ```
   > [!NOTE]
   > Upstream `OSX-KVM` names the disk `mac_hdd_ng.img` (which is actually `qcow2`). Using an explicit `.qcow2` extension avoids confusion.
4. Move `OpenCore.qcow2`, `BaseSystem.img`, and `ass-macos14.qcow2` into `/var/lib/libvirt/images/macos/`.

## Libvirt Domain Configuration (`virsh define`)

A reference Libvirt domain XML is provided in [ass/docs/files/macos-vm/ass-macos14.xml](../../files/macos-vm/ass-macos14.xml).

### Critical Settings
1. **CPU emulation**: `Skylake-Client` with compatible Intel flags (`+invtsc`, `vmware-cpuid-freq=on`, `+ssse3`, `+sse4.2`, `+avx`, `+aes`).
2. **AppleSMC device**: requires the standard OSK string.
3. **Intel ICH9 USB controllers (EHCI + 3 UHCI)**:
   > [!IMPORTANT]
   > OpenCore's `USBPorts.kext` maps `iMacPro1,1` strictly to `8086:293a` and `8086:2934..2936` on slot `00:07.*`. Using a standard `qemu-xhci` USB 3 controller causes complete loss of keyboard and mouse at macOS boot. Always declare the ICH9 EHCI/UHCI bus.
4. **Disable PS/2**: set `<ps2 state='off'/>` under `<features>` so QEMU does not route SPICE input to a nonexistent PS/2 controller.
5. **Disable ACPI PCI hotplug on the bridge**: `-global ICH9-LPC.acpi-pci-hotplug-with-bridge-support=off`.

Define and start the VM:
```bash
virsh -c qemu:///system define ass/docs/files/macos-vm/ass-macos14.xml
virsh -c qemu:///system start ass-macos14
```

## Post-Installation Setup Inside macOS

### Create the `agy` Account & Enable SSH

- System Settings > Users & Groups
    - create an agy non-admin account, choose a password we'll use only once
- System Settings > General > Sharing
    - switch Remote Login to "on"
    - click on the info icon to add agy to authorized remote users

### Authorize SSH Key for agy user

```
agy@ass-agy:~$ ls .ssh/
id_ed25519   id_ed25519.pub   authorized_keys
agy@ass-agy:~$ cat .ssh/id_ed25519.pub
ssh-ed25519 AAAA**************************************************************** agy
agy@ass-agy:~$ ssh agy@192.168.XXX.YYY
(agy@192.168.XXX.YYY) Password:
agy@iMac ~ % mkdir .ssh
agy@iMac ~ % cd .ssh
agy@iMac .ssh % cat > authorized_keys
ssh-ed25519 AAAA**************************************************************** agy
<Ctrl+D>
agy@iMac .ssh %
<Ctrl+D>
Connection to 192.168.XXX.YYY closed.
```

Then try an auth by ssh-key:
```
agy@ass-agy:~$ ssh agy@192.168.XXX.YYY
Last login: Sat Dec 19 12:42:05 2026 from 192.168.XXX.ZZZ
agy@iMac ~ %
```

### Set Default OpenCore Startup Disk
To avoid manually selecting `Mac HDD` in the OpenCore boot menu on every reboot:
- Open **System Settings → General → Startup Disk** and select `Macintosh HD`.
- This writes the `efi-boot-device` NVRAM variable so OpenCore boots macOS automatically.

### Optional: Non-Blocking NFS Mount (`/mnt/ass`)

Only needed if you want direct access to a host NFS share (not required for `ass/remote.py sync`):

Create `/mnt` via APFS synthetic link (since `/` is read-only):
```sh
sudo mkdir -p /System/Volumes/Data/mnt
printf "mnt\tSystem/Volumes/Data/mnt\n" | sudo tee -a /etc/synthetic.conf
sudo /System/Library/Filesystems/apfs.fs/Contents/Resources/apfs.util -t
sudo mkdir -p /mnt/ass
```

Mount method for MacOS 14:
```sh
sudo vim /etc/fstab
```
Add a line like
```
192.168.XXX.YYY:/mnt/ass /mnt/ass nfs rw,locallocks,bg,soft,intr,timeo=30,retrans=2 0 0
```
- `bg`: falls back to background mounting if the host is unreachable at boot.
- `soft,intr,timeo=30,retrans=2`: prevents process hangs on network drops.
- `locallocks`: significantly speeds up builds on NFS.
Then activate it:
```sh
sudo mount /mnt/ass
```
MacOS 26 method:
```sh
sudo vim /etc/auto_master
```
Add a line like:
```
/-              auto_nfs        -nobrowse,nosuid
```
```sh
sudo vim /etc/auto_nfs
```
Add a line like:
```
/mnt/ass -fstype=nfs,resvport 192.168.XXX.WWW:/mnt/ass
```
Then activate it:
```sh
sudo automount -vc
```

### Install Build Tools
See [Building from Source — Prerequisites](../building-from-source.md#prerequisites) for exact minimum versions:
- **Xcode 16+** (`xcodebuild`, `hdiutil`, `codesign`) and Command Line Tools:
  ```bash
  xcode-select --install
  ```
- **CMake 3.16+** manually from <https://cmake.org/> system-wide.

## `ass/remote.py` Configuration

Configure `[hosts.ass-macos26]` (or `ass-macos14`) in `ass/meta/remote.toml`:
```toml
[hosts.ass-macos26]
ssh = "ass-macos26"
os = "darwin"
workspace = "/Users/agy/ass-remote-ws"
python = "python3"
has_gpu = false
[hosts.ass-macos26.env]
PATH = "/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin"
```
Note: You shouldn't need the env section, default PATH should be fine.

Run from the control node:
```bash
ass/remote.py ass-macos26 sync
ass/remote.py ass-macos26 verify
```

> [!NOTE]
> Compilation and headless unit/stress tests run 100% inside the macOS VM. Interactive GPU rendering requires Apple Metal hardware.
