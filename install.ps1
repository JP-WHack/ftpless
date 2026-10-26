param(
    [switch]$Shortcut,
    [switch]$NoRich,
    [string]$Ref = $(if ($env:FTPLESS_REF) { $env:FTPLESS_REF } else { "main" }),
    [string]$Repo = $(if ($env:FTPLESS_REPO) { $env:FTPLESS_REPO } else { "JP-WHack/ftpless" })
)

$ErrorActionPreference = "Stop"
$ProgressPreference = "SilentlyContinue"
[Net.ServicePointManager]::SecurityProtocol = [Net.ServicePointManager]::SecurityProtocol -bor [Net.SecurityProtocolType]::Tls12

$InstallDir = if ($env:FTPLESS_HOME) { $env:FTPLESS_HOME } else { Join-Path $env:LOCALAPPDATA "ftpless" }

function Step($msg) { Write-Host ""; Write-Host "==> $msg" -ForegroundColor Cyan }
function Ok($msg) { Write-Host "  [ok] $msg" -ForegroundColor Green }
function Warn($msg) { Write-Host "  [!]  $msg" -ForegroundColor Yellow }
function Fail($msg) { Write-Host "  [x]  $msg" -ForegroundColor Red; throw $msg }

Write-Host @"

   __ _         _
  / _| |_ _ __ | | ___  ___ ___
 | |_| __| '_ \| |/ _ \/ __/ __|
 |  _| |_| |_) | |  __/\__ \__ \
 |_|  \__| .__/|_|\___||___/___/
         |_|   deploy over SSH when FTP is down

"@ -ForegroundColor Cyan

Step "Checking requirements"

function Test-Python([string[]]$cmd) {
    try {
        $exe = $cmd[0]
        $rest = @()
        if ($cmd.Length -gt 1) { $rest = $cmd[1..($cmd.Length - 1)] }
        $out = & $exe @rest -c "import sys; print(sys.version_info >= (3, 9))" 2>$null
        return ($LASTEXITCODE -eq 0 -and "$out".Trim() -eq "True")
    } catch { return $false }
}

$Py = $null
if ((Get-Command py -ErrorAction SilentlyContinue) -and (Test-Python @("py", "-3"))) { $Py = @("py", "-3") }
elseif ((Get-Command python -ErrorAction SilentlyContinue) -and (Test-Python @("python"))) { $Py = @("python") }
elseif ((Get-Command python3 -ErrorAction SilentlyContinue) -and (Test-Python @("python3"))) { $Py = @("python3") }
if (-not $Py) {
    Fail "Python 3.9+ is required. Install it with:  winget install Python.Python.3.12  (or https://www.python.org/downloads/windows/)"
}
$PyExe = $Py[0]
$PyArgs = @()
if ($Py.Length -gt 1) { $PyArgs = $Py[1..($Py.Length - 1)] }
$PyVersion = & $PyExe @PyArgs -c "import platform; print(platform.python_version())"
Ok "Python $PyVersion ($($Py -join ' '))"

if (Get-Command ssh -ErrorAction SilentlyContinue) {
    Ok "ssh: $((Get-Command ssh).Source)"
} else {
    Warn "ssh was not found. Add the OpenSSH client:"
    Warn "  Settings > System > Optional features > Add a feature > 'OpenSSH Client'"
    Warn "  (or, as administrator: Add-WindowsCapability -Online -Name OpenSSH.Client~~~~0.0.1.0)"
}
if (Get-Command rsync -ErrorAction SilentlyContinue) {
    Ok "rsync: $((Get-Command rsync).Source)"
} else {
    Warn "rsync not found - scp will be used (this is normal on Windows)"
}

Step "Fetching ftpless"
$SrcDir = $null
$Tmp = $null
if ($PSScriptRoot -and (Test-Path (Join-Path $PSScriptRoot "src\ftpless\__init__.py"))) {
    $SrcDir = $PSScriptRoot
    Ok "using local checkout: $SrcDir"
} else {
    $Tmp = Join-Path ([IO.Path]::GetTempPath()) ("ftpless-" + [guid]::NewGuid().ToString("N"))
    New-Item -ItemType Directory -Path $Tmp | Out-Null
    $Zip = Join-Path $Tmp "src.zip"
    $Url = "https://github.com/$Repo/archive/$Ref.zip"
    try { Invoke-WebRequest -Uri $Url -OutFile $Zip -UseBasicParsing } catch { Fail "download failed: $Url" }
    Expand-Archive -Path $Zip -DestinationPath $Tmp -Force
    $SrcDir = Get-ChildItem -Path $Tmp -Directory |
        Where-Object { Test-Path (Join-Path $_.FullName "src\ftpless\__init__.py") } |
        Select-Object -First 1 -ExpandProperty FullName
    if (-not $SrcDir) { Fail "ftpless was not found in the downloaded archive" }
    Ok "downloaded $Repo@$Ref"
}

Step "Installing to $InstallDir"
New-Item -ItemType Directory -Force -Path $InstallDir | Out-Null
$same = (Resolve-Path $SrcDir).Path.TrimEnd('\') -eq (Resolve-Path $InstallDir).Path.TrimEnd('\')
if (-not $same) {
    foreach ($d in @("src", "launchers")) {
        $target = Join-Path $InstallDir $d
        if (Test-Path $target) { Remove-Item -Recurse -Force $target }
    }
    foreach ($item in @("src", "launchers", "ftpless.cmd", "uninstall.ps1", "LICENSE")) {
        $p = Join-Path $SrcDir $item
        if (Test-Path $p) { Copy-Item -Recurse -Force $p $InstallDir }
    }
}
$Version = (Select-String -Path (Join-Path $InstallDir "src\ftpless\__init__.py") -Pattern '__version__ = "(.*)"').Matches[0].Groups[1].Value
Ok "ftpless $Version"

if (-not $NoRich) {
    Step "Optional color support (rich)"
    $VenvPy = Join-Path $InstallDir ".venv\Scripts\python.exe"
    try {
        if (-not (Test-Path $VenvPy)) { & $PyExe @PyArgs -m venv (Join-Path $InstallDir ".venv") | Out-Null }
        & $VenvPy -m pip install -q --disable-pip-version-check --upgrade "rich>=13" 2>$null | Out-Null
        if ($LASTEXITCODE -eq 0) { Ok "rich installed" } else { Warn "could not install rich - plain output will be used" }
    } catch {
        Warn "could not create a virtual environment - plain output will be used"
    }
}

Step "Adding ftpless to your PATH"
$UserPath = [Environment]::GetEnvironmentVariable("Path", "User")
if (-not $UserPath) { $UserPath = "" }
$parts = $UserPath.Split(";") | Where-Object { $_ -ne "" }
if ($parts -notcontains $InstallDir) {
    $newPath = (@($parts) + $InstallDir) -join ";"
    [Environment]::SetEnvironmentVariable("Path", $newPath, "User")
    Ok "added $InstallDir to the user PATH"
} else {
    Ok "already on PATH"
}
if (($env:Path.Split(";")) -notcontains $InstallDir) { $env:Path = "$env:Path;$InstallDir" }

if ($Shortcut) {
    Step "Creating Desktop shortcut"
    $Desktop = [Environment]::GetFolderPath("Desktop")
    $Lnk = Join-Path $Desktop "ftpless.lnk"
    $Shell = New-Object -ComObject WScript.Shell
    $sc = $Shell.CreateShortcut($Lnk)
    $sc.TargetPath = Join-Path $InstallDir "launchers\windows\ftpless-launcher.cmd"
    $sc.WorkingDirectory = $env:USERPROFILE
    $sc.Description = "ftpless - upload files over SSH when FTP is down"
    $sc.Save()
    Ok $Lnk
}

if ($Tmp -and (Test-Path $Tmp)) { Remove-Item -Recurse -Force $Tmp }

Write-Host ""
Write-Host "  Installed! " -ForegroundColor Green
Write-Host ""
Write-Host "  ftpless            start the interactive menu"
Write-Host "  ftpless --help     command-line usage"
Write-Host "  $InstallDir\uninstall.ps1   uninstall"
Write-Host ""
Write-Host "  Open a new terminal window if 'ftpless' is not found yet." -ForegroundColor DarkGray
Write-Host ""
