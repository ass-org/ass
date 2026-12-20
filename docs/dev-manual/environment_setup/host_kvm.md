# Multi-OS KVM / Libvirt Lab Host

This guide describes the reference Linux KVM (Debian 13) hypervisor setup used to host the multi-OS build and test farm orchestrated by `ass/remote.py`.

## Architecture Overview

The lab runs on a Debian 13 KVM host managed by **Libvirt**, connected through a private NAT virtual network (`agy100`, `192.168.100.0/24`):

```text
                                      [ Linux KVM Host (Debian 13) ]
                                           IP: 192.168.100.1
                                           User: agy (uid 1001)
                                           Optional: NFS / VirtioFS
                                                    │
            ┌──────────────────────┬────────────────┴──────────────────┬──────────────────────┐
            │                      │ (Private network 'agy100'         │                      │
            ▼                      ▼  192.168.100.0/24)                ▼                      ▼
    [ VM: ass-agy ]        [ VM: ass-d13 ]                    [ VM: ass-macos26 ]     [ VM: ass-w10 ]
    Debian 13              Debian 13                          macOS (14+)             Windows 10/11
    RAM: 3+ GB             RAM: 4+ GB                         RAM: 4+ GB              RAM: 6+ GB
    Role: Dev & Control    Role: Clean Linux & GPU test       Role: macOS build       Role: Windows build
    manage.py / remote.py  Native Debian 13 & SteamRT 4       Clang / SDL3            MSVC / SDL3
    SSH key holder         SSH target for remote.py           SSH target              SSH target (Git Bash)
```

- **Shared identity**: user `agy` (`uid=1001`, `gid=1001`) exists on the host and on every VM with passwordless SSH key authentication.
- **Control node**: `ass-agy` (or your workstation) holds the SSH private key and runs `ass/remote.py <target> sync` / `verify`. Because `remote.py` handles one-way sync over SSH (`rsync` on Linux/macOS, `tar`-over-SSH on Windows), host-to-guest shared filesystems (VirtioFS / NFS) are **optional** and only needed if you want direct access to shared bare repositories or artifacts.

## Host Packages (Debian 13)

```bash
sudo apt update
sudo apt install -y qemu-system-x86 qemu-utils libvirt-daemon-system \
                    libvirt-clients virt-manager ovmf bridge-utils \
                    nfs-kernel-server
```

## Create the `agy` User

Aligning `uid=1001` across the host and Linux guests avoids permission mismatches on any VirtioFS or NFS mounts:

```bash
sudo useradd -m -u 1001 -s /bin/bash agy
sudo usermod -aG libvirt,kvm agy
```

## Libvirt Private Network (`agy100`)

Create `/tmp/agy100.xml`:
```xml
<network>
  <name>agy100</name>
  <forward mode='nat'/>
  <bridge name='virbr1' stp='on' delay='0'/>
  <ip address='192.168.100.1' netmask='255.255.255.0'>
    <dhcp>
      <range start='192.168.100.100' end='192.168.100.250'/>
    </dhcp>
  </ip>
</network>
```

Define, start, and autostart the network:
```bash
virsh -c qemu:///system net-define /tmp/agy100.xml
virsh -c qemu:///system net-start agy100
virsh -c qemu:///system net-autostart agy100
```

## Optional: NFS Export (for macOS Guests)

If you want to share a host directory (e.g., bare Git repos or caches) with macOS guests (which do not support VirtioFS), export it via NFS with the required `insecure` option.

In `/etc/exports` on the host:
```text
/path/to/host/workspace/ass 192.168.100.0/24(rw,sync,no_subtree_check,insecure,all_squash,anonuid=1001,anongid=1001)
```

Apply:
```bash
sudo exportfs -rav
sudo systemctl restart nfs-kernel-server
```

## Next Steps

- [Linux VMs (`ass-agy` and `ass-d13`)](vm_linux.md)
- [macOS VM (`ass-macos14` / `ass-macos26`)](vm_macos.md)
- [Windows 10/11 VM (`ass-w10`)](vm_windows.md)
