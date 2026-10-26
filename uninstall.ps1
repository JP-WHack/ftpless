param([switch]$Purge)

$ErrorActionPreference = "Stop"
$InstallDir = if ($env:FTPLESS_HOME) { $env:FTPLESS_HOME } else { Join-Path $env:LOCALAPPDATA "ftpless" }
$ConfigDir = if ($env:FTPLESS_CONFIG_DIR) { $env:FTPLESS_CONFIG_DIR } else { Join-Path $env:APPDATA "ftpless" }

$UserPath = [Environment]::GetEnvironmentVariable("Path", "User")
if ($UserPath) {
    $kept = $UserPath.Split(";") | Where-Object { $_ -ne "" -and $_ -ne $InstallDir }
    [Environment]::SetEnvironmentVariable("Path", ($kept -join ";"), "User")
    Write-Host "  [ok] removed $InstallDir from the user PATH" -ForegroundColor Green
}

$Lnk = Join-Path ([Environment]::GetFolderPath("Desktop")) "ftpless.lnk"
if (Test-Path $Lnk) { Remove-Item -Force $Lnk; Write-Host "  [ok] removed $Lnk" -ForegroundColor Green }

if (Test-Path (Join-Path $InstallDir "src\ftpless\__init__.py")) {
    Set-Location $env:USERPROFILE
    Remove-Item -Recurse -Force $InstallDir
    Write-Host "  [ok] removed $InstallDir" -ForegroundColor Green
}

if ($Purge -and (Test-Path $ConfigDir)) {
    Remove-Item -Recurse -Force $ConfigDir
    Write-Host "  [ok] removed $ConfigDir" -ForegroundColor Green
} elseif (Test-Path $ConfigDir) {
    Write-Host "  [i]  kept settings & history: $ConfigDir (use -Purge to delete)"
}

Write-Host ""
Write-Host "ftpless has been uninstalled." -ForegroundColor Green
