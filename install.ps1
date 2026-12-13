# fp-trackpad installer for Windows.
#
#   irm https://raw.githubusercontent.com/seros-cimenstein/fp-trackpad/main/install.ps1 | iex
#
# Or from a clone:  powershell -ExecutionPolicy Bypass -File install.ps1 [-Startup] [-Uninstall]
#   -Startup    also start it (without a window) every time you log in
#   -Uninstall  remove everything again
param([switch]$Startup, [switch]$Uninstall)
$ErrorActionPreference = 'Stop'

$Raw = 'https://raw.githubusercontent.com/seros-cimenstein/fp-trackpad/main'
$Zadig = 'https://github.com/pbatard/libwdi/releases/download/v1.5.1/zadig-2.9.exe'
$Dir = Join-Path $env:LOCALAPPDATA 'fp-trackpad'
$Link = Join-Path ([Environment]::GetFolderPath('Startup')) 'Fingerprint Trackpad.lnk'
$Readers = 'VID_06CB&PID_009A|VID_138A&PID_0097|VID_138A&PID_009D|VID_138A&PID_0090'

function Set-UserPath([string]$Add, [string]$Remove) {
    $parts = @([Environment]::GetEnvironmentVariable('Path', 'User') -split ';' |
        Where-Object { $_ -and $_ -ne $Remove -and $_ -ne $Add })
    if ($Add) { $parts += $Add }
    [Environment]::SetEnvironmentVariable('Path', ($parts -join ';'), 'User')
}

if ($Uninstall) {
    Remove-Item -Recurse -Force $Dir, $Link -ErrorAction SilentlyContinue
    Set-UserPath -Remove $Dir
    Write-Host 'Removed fp-trackpad.'
    Write-Host 'To give the reader back to Windows Hello: Device Manager > the fingerprint'
    Write-Host 'reader > Uninstall device, tick "delete the driver", then Action > Scan for'
    Write-Host 'hardware changes.'
    return
}

New-Item -ItemType Directory -Force $Dir | Out-Null

# 1. Python
if (-not (Get-Command py -ErrorAction SilentlyContinue)) {
    Write-Host 'Installing Python...'
    winget install -e --id Python.Python.3.12 --scope user `
        --accept-package-agreements --accept-source-agreements
    $env:Path = [Environment]::GetEnvironmentVariable('Path', 'User') + ';' +
        [Environment]::GetEnvironmentVariable('Path', 'Machine')
    if (-not (Get-Command py -ErrorAction SilentlyContinue)) {
        throw 'Python did not install. Get it from python.org, then run this again.'
    }
}

# 2. Python packages (python-validity is the reader driver, from GitHub)
Write-Host 'Installing Python packages...'
py -3 -m pip install --user --upgrade --quiet numpy pyusb libusb-package `
    cryptography pyyaml `
    https://github.com/uunicorn/python-validity/archive/refs/heads/master.zip
if ($LASTEXITCODE) { throw 'pip install failed (see above).' }

# 3. The script and an fp-trackpad command
$Script = Join-Path $Dir 'fp_trackpad.py'
$Local = if ($PSScriptRoot) { Join-Path $PSScriptRoot 'fp_trackpad.py' }
if ($Local -and (Test-Path $Local)) {
    Copy-Item $Local $Script -Force
} else {
    Invoke-WebRequest "$Raw/fp_trackpad.py" -OutFile $Script -UseBasicParsing
}
Set-Content (Join-Path $Dir 'fp-trackpad.cmd') '@py -3 "%~dp0fp_trackpad.py" %*' -Encoding Ascii
Set-UserPath -Add $Dir
$env:Path += ";$Dir"

if ($Startup) {
    $shell = New-Object -ComObject WScript.Shell
    $lnk = $shell.CreateShortcut($Link)
    $lnk.TargetPath = (Get-Command pyw).Source
    $lnk.Arguments = "-3 `"$Script`""
    $lnk.Save()
    Write-Host 'It will start by itself when you log in.'
}

# 4. The reader needs the WinUSB driver
function Get-ReaderService {
    $dev = Get-PnpDevice -PresentOnly -ErrorAction SilentlyContinue |
        Where-Object { $_.InstanceId -match $Readers } | Select-Object -First 1
    if (-not $dev) { return $null }
    (Get-PnpDeviceProperty -InstanceId $dev.InstanceId -KeyName DEVPKEY_Device_Service).Data
}

$service = Get-ReaderService
if ($null -eq $service) {
    Write-Warning 'No supported fingerprint reader found (USB IDs: 06CB:009A, 138A:0097, 138A:009D, 138A:0090).'
} elseif ($service -ne 'WinUSB') {
    $zadigExe = Join-Path $Dir 'zadig.exe'
    if (-not (Test-Path $zadigExe)) {
        Invoke-WebRequest $Zadig -OutFile $zadigExe -UseBasicParsing
    }
    Write-Host ''
    Write-Host 'Now switch the reader to the WinUSB driver. Zadig opens next:'
    Write-Host '  1. Options > List All Devices'
    Write-Host '  2. In the list pick the fingerprint reader (USB ID 06CB 009A or 138A ...)'
    Write-Host '  3. Driver on the right: WinUSB'
    Write-Host '  4. Click "Replace Driver", wait for it, close Zadig'
    Write-Host 'This turns off Windows Hello fingerprint (uninstall explains how to undo).'
    Read-Host 'Press Enter to open Zadig'
    Start-Process $zadigExe -Wait
    $service = Get-ReaderService
    if ($service -ne 'WinUSB') {
        Write-Warning "The reader still uses '$service'. Run Zadig again: $zadigExe"
    }
}

Write-Host ''
Write-Host 'Done. Open a new terminal and run:  fp-trackpad'
