# Windows 10/11 VM (`ass-w10`)

This guide covers preparing a Windows 10/11 VM (or physical Windows host) as a native MSVC build and test target for `ass/remote.py`.

## Libvirt / `virt-manager` Configuration

- **Storage controller**: `VirtIO` (`virtio-blk` / `viostor`) for best disk I/O.
- **Network**: `virtio` NIC attached to the `agy100` virtual network.
- **Optional — VirtIO-FS**: `remote.py` uses one-way `tar`-over-SSH and does **not** require VirtIO-FS. If you still want a host-to-guest VirtIO-FS share (`Z:\`), enable shared memory backing and add a `virtiofs` filesystem device in Libvirt:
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
  Inside Windows, install `virtio-win-guest-tools.exe` from `virtio-win.iso` (or `winget install --id WinFsp.WinFsp -e --source winget` + `pnputil.exe /add-driver "D:\viofs\w10\amd64\viofs.inf" /install`) and enable the service:
  ```powershell
  sc.exe config VirtioFsSvc start=auto
  sc.exe start VirtioFsSvc
  ```

## Initial Windows Setup (Elevated PowerShell)

### Bootstrap `winget` (Windows 10)
If `winget` is not pre-installed (see [Microsoft WinGet docs](https://learn.microsoft.com/en-us/windows/package-manager/winget/)):
```powershell
$progressPreference = 'silentlyContinue'
Install-PackageProvider -Name NuGet -Force | Out-Null
Install-Module -Name Microsoft.WinGet.Client -Force -Repository PSGallery | Out-Null
Repair-WinGetPackageManager -AllUsers
```

### Create the `agy` Administrator User
```powershell
New-LocalUser -Name "agy" -Password ("YOUR_PASSWORD" | ConvertTo-SecureString -AsPlainText -Force) -FullName "agy"
Add-LocalGroupMember -Group "Administrators" -Member "agy"
```

### Install Git for Windows (Git Bash), Python 3.9+ and Long Paths
See [Building from Source — Prerequisites](../building-from-source.md#prerequisites). `ass/remote.py` drives Windows targets via **Git Bash / MSYS2 bash over OpenSSH** (PowerShell is never used). Enable Windows long paths (`> 260` characters, required by `projectM` presets and deep build trees):

```powershell
winget install --id Git.Git -e --source winget
winget install --id Python.Python.3.12 -e --source winget

# Enable long paths in Windows and Git
Set-ItemProperty -Path "HKLM:\SYSTEM\CurrentControlSet\Control\FileSystem" -Name "LongPathsEnabled" -Type DWord -Value 1
git config --system core.longpaths true
```

### Install Visual Studio 2022 Build Tools (MSVC C++ Workload and HLSL Tools)

Install the C++ build tools workload and the **HLSL Tools** (`Microsoft.VisualStudio.Component.Graphics.Tools`) component:

```powershell
winget install --id Microsoft.VisualStudio.2022.BuildTools --override "--passive --add Microsoft.VisualStudio.Workload.VCTools --add Microsoft.VisualStudio.Component.Graphics.Tools --includeRecommended"
```

### Configure OpenSSH Server with Git Bash as Default Shell
```powershell
# Install and enable OpenSSH Server
Add-WindowsCapability -Online -Name OpenSSH.Server~~~~0.0.1.0
Start-Service sshd
Set-Service -Name sshd -StartupType 'Automatic'

# Set Git Bash as the default OpenSSH shell (required by remote.py shell = "bash")
New-ItemProperty -Path "HKLM:\SOFTWARE\OpenSSH" -Name DefaultShell -Value "C:\Program Files\Git\bin\bash.exe" -PropertyType String -Force

# Authorize the control node's SSH public key (for Administrators)
$pubKey = "PUBLIC_KEY_FROM_CONTROL_NODE"
$authKeysPath = "$env:ProgramData\ssh\administrators_authorized_keys"
Add-Content -Path $authKeysPath -Value $pubKey

# Strict ACLs required by OpenSSH for administrators_authorized_keys
icacls.exe $authKeysPath /inheritance:r /grant "Administrators:F" /grant "SYSTEM:F"
```

## `remote.py` Configuration and Verification

Configure `[hosts.ass-w10]` in `ass/meta/remote.toml`:
```toml
[hosts.ass-w10]
ssh = "ass-w10"
os = "win32"
workspace = "/c/Users/agy/ass-remote-ws"
python = "python"
shell = "bash" # Git Bash / MSYS2 bash over OpenSSH (zero PowerShell)
has_gpu = false

[hosts.ass-w10.env]
MSYS2_ARG_CONV_EXCL = "*"
```

Run from the control node:
```bash
ass/remote.py ass-w10 sync
ass/remote.py ass-w10 verify
```

> [!TIP]
> **Interactive GUI / Real Audio Hardware Testing (`gui_runner.py`)**:
> Non-interactive OpenSSH sessions on Windows run in Session 0 / without an interactive desktop, which can restrict Direct3D 12 swapchains and WASAPI audio devices. To run tests inside an active interactive desktop session on `ass-w10`, start `ass/scripts/gui_runner.py` in the logged-in graphical session.
