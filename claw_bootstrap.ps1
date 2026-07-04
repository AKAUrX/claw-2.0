param(
    [switch]$SetupOnly
)

$ErrorActionPreference = "Stop"
$ProgressPreference = "SilentlyContinue"
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12

$ProjectRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $ProjectRoot

$StateDir = Join-Path $ProjectRoot ".claw"
$LogDir = Join-Path $StateDir "logs"
$MarkerFile = Join-Path $StateDir "setup_state.json"
$LogFile = Join-Path $LogDir ("setup_" + (Get-Date -Format "yyyyMMdd_HHmmss") + ".log")

New-Item -ItemType Directory -Force -Path $StateDir | Out-Null
New-Item -ItemType Directory -Force -Path $LogDir | Out-Null

function Write-Step([string]$Message) {
    $line = "[Claw] " + $Message
    Write-Host $line
    Add-Content -LiteralPath $LogFile -Value $line -Encoding UTF8
}

function Write-Run([string]$CommandLine) {
    Add-Content -LiteralPath $LogFile -Value ("> " + $CommandLine) -Encoding UTF8
}

function Quote-ProcessArgument([string]$Argument) {
    if ($Argument -match '[\s"]') {
        return '"' + ($Argument -replace '"', '\"') + '"'
    }
    return $Argument
}

function Invoke-NativeChecked([string]$FilePath, [string[]]$Arguments, [string]$Description) {
    Write-Step $Description
    Write-Run ($FilePath + " " + (($Arguments | ForEach-Object { Quote-ProcessArgument $_ }) -join " "))

    $psi = New-Object System.Diagnostics.ProcessStartInfo
    $psi.FileName = $FilePath
    $psi.Arguments = (($Arguments | ForEach-Object { Quote-ProcessArgument $_ }) -join " ")
    $psi.UseShellExecute = $false
    $psi.RedirectStandardOutput = $true
    $psi.RedirectStandardError = $true
    $psi.CreateNoWindow = $true

    $process = New-Object System.Diagnostics.Process
    $process.StartInfo = $psi
    [void]$process.Start()
    $stdout = $process.StandardOutput.ReadToEnd()
    $stderr = $process.StandardError.ReadToEnd()
    $process.WaitForExit()

    foreach ($text in @($stdout, $stderr)) {
        if ($text) {
            $text.TrimEnd() -split "`r?`n" | ForEach-Object {
                if ($_) {
                    Write-Host $_
                    Add-Content -LiteralPath $LogFile -Value $_ -Encoding UTF8
                }
            }
        }
    }

    if ($process.ExitCode -ne 0) {
        throw "$Description failed with exit code $($process.ExitCode)"
    }
}

function Get-UvCommand {
    $candidates = @(
        (Join-Path $env:USERPROFILE ".local\bin\uv.exe"),
        (Join-Path $env:LOCALAPPDATA "Programs\uv\uv.exe")
    )

    foreach ($candidate in $candidates) {
        if ($candidate -and (Test-Path $candidate)) {
            return $candidate
        }
    }

    $cmd = Get-Command "uv" -ErrorAction SilentlyContinue
    if ($cmd) {
        return $cmd.Source
    }

    return $null
}

function Install-Uv {
    Write-Step "uv not found. Installing uv for current user..."
    Invoke-RestMethod "https://astral.sh/uv/install.ps1" | Invoke-Expression
    $uv = Get-UvCommand
    if (-not $uv) {
        throw "uv install finished but uv.exe was not found."
    }
    return $uv
}

function Get-DependencyHash {
    $files = @("pyproject.toml", "uv.lock")
    $parts = @()
    foreach ($file in $files) {
        $path = Join-Path $ProjectRoot $file
        if (Test-Path $path) {
            $hash = (Get-FileHash -Algorithm SHA256 -LiteralPath $path).Hash
            $parts += "$file=$hash"
        }
    }
    return ($parts -join "|")
}

function Read-SetupMarker {
    if (-not (Test-Path $MarkerFile)) {
        return $null
    }
    try {
        return Get-Content -Raw -Encoding UTF8 $MarkerFile | ConvertFrom-Json
    }
    catch {
        return $null
    }
}

function Write-SetupMarker([string]$DependencyHash) {
    $state = [ordered]@{
        dependency_hash = $DependencyHash
        setup_time = (Get-Date).ToString("s")
    }
    $state | ConvertTo-Json -Depth 4 | Set-Content -LiteralPath $MarkerFile -Encoding UTF8
}

function Test-PythonEnvironment([string]$UvCommand) {
    try {
        & $UvCommand run python -c "import streamlit, pandas, playwright, whisper; print('ok')" *> $null
        return ($LASTEXITCODE -eq 0)
    }
    catch {
        return $false
    }
}

function Ensure-PythonEnvironment([string]$UvCommand) {
    $dependencyHash = Get-DependencyHash
    $marker = Read-SetupMarker
    $pythonExe = Join-Path $ProjectRoot ".venv\Scripts\python.exe"

    $needsSetup = $true
    if ($marker -and $marker.dependency_hash -eq $dependencyHash -and (Test-Path $pythonExe)) {
        $needsSetup = -not (Test-PythonEnvironment $UvCommand)
    }

    if (-not $needsSetup) {
        Write-Step "Python environment is ready."
        return
    }

    Invoke-NativeChecked $UvCommand @("python", "install", "3.12") "Installing Python 3.12 if needed"
    Invoke-NativeChecked $UvCommand @("sync", "--python", "3.12") "Installing Python packages"
    Invoke-NativeChecked $UvCommand @("run", "playwright", "install", "chromium") "Installing Playwright Chromium"
    Write-SetupMarker $dependencyHash
}

function Test-ExecutablePair([string]$FfmpegPath, [string]$FfprobePath) {
    if (-not $FfmpegPath -or -not $FfprobePath) {
        return $false
    }
    $ffmpegExists = (Test-Path $FfmpegPath) -or [bool](Get-Command $FfmpegPath -ErrorAction SilentlyContinue)
    $ffprobeExists = (Test-Path $FfprobePath) -or [bool](Get-Command $FfprobePath -ErrorAction SilentlyContinue)
    return ($ffmpegExists -and $ffprobeExists)
}

function Get-ExistingFfmpeg {
    $settingsPath = Join-Path $ProjectRoot "claw_settings.json"
    if (Test-Path $settingsPath) {
        try {
            $settings = Get-Content -Raw -Encoding UTF8 $settingsPath | ConvertFrom-Json
            if (Test-ExecutablePair $settings.ffmpeg_path $settings.ffprobe_path) {
                return @{
                    ffmpeg = [string]$settings.ffmpeg_path
                    ffprobe = [string]$settings.ffprobe_path
                    source = "settings"
                }
            }
        }
        catch {
        }
    }

    $localBin = Join-Path $ProjectRoot "tools\ffmpeg\bin"
    $localFfmpeg = Join-Path $localBin "ffmpeg.exe"
    $localFfprobe = Join-Path $localBin "ffprobe.exe"
    if (Test-ExecutablePair $localFfmpeg $localFfprobe) {
        return @{
            ffmpeg = $localFfmpeg
            ffprobe = $localFfprobe
            source = "local"
        }
    }

    $legacyFfmpeg = "C:\ffmpeg\bin\ffmpeg.exe"
    $legacyFfprobe = "C:\ffmpeg\bin\ffprobe.exe"
    if (Test-ExecutablePair $legacyFfmpeg $legacyFfprobe) {
        return @{
            ffmpeg = $legacyFfmpeg
            ffprobe = $legacyFfprobe
            source = "legacy"
        }
    }

    $pathFfmpeg = Get-Command "ffmpeg" -ErrorAction SilentlyContinue
    $pathFfprobe = Get-Command "ffprobe" -ErrorAction SilentlyContinue
    if ($pathFfmpeg -and $pathFfprobe) {
        return @{
            ffmpeg = $pathFfmpeg.Source
            ffprobe = $pathFfprobe.Source
            source = "path"
        }
    }

    return $null
}

function Write-ClawSettings([string]$FfmpegPath, [string]$FfprobePath) {
    $settingsPath = Join-Path $ProjectRoot "claw_settings.json"
    $obsidianDir = Join-Path $ProjectRoot "03_输出\obsidian"

    if (Test-Path $settingsPath) {
        try {
            $current = Get-Content -Raw -Encoding UTF8 $settingsPath | ConvertFrom-Json
            if ($current.obsidian_dir) {
                $obsidianDir = [string]$current.obsidian_dir
            }
        }
        catch {
        }
    }

    $settings = [ordered]@{
        ffmpeg_path = $FfmpegPath
        ffprobe_path = $FfprobePath
        obsidian_dir = $obsidianDir
    }
    $settings | ConvertTo-Json -Depth 4 | Set-Content -LiteralPath $settingsPath -Encoding UTF8
}

function Install-LocalFfmpeg {
    Write-Step "FFmpeg not found. Downloading portable FFmpeg..."

    $url = "https://www.gyan.dev/ffmpeg/builds/ffmpeg-release-essentials.zip"
    $toolsDir = Join-Path $ProjectRoot "tools"
    $downloadsDir = Join-Path $toolsDir "downloads"
    $extractDir = Join-Path $toolsDir "ffmpeg_extract"
    $targetDir = Join-Path $toolsDir "ffmpeg"
    $targetBin = Join-Path $targetDir "bin"
    $zipPath = Join-Path $downloadsDir "ffmpeg-release-essentials.zip"

    New-Item -ItemType Directory -Force -Path $downloadsDir | Out-Null
    New-Item -ItemType Directory -Force -Path $toolsDir | Out-Null

    Invoke-WebRequest -Uri $url -OutFile $zipPath

    if (Test-Path $extractDir) {
        $toolsFull = [System.IO.Path]::GetFullPath($toolsDir)
        $extractFull = [System.IO.Path]::GetFullPath($extractDir)
        if (-not $extractFull.StartsWith($toolsFull, [System.StringComparison]::OrdinalIgnoreCase)) {
            throw "Refusing to remove unsafe extract directory: $extractFull"
        }
        Remove-Item -LiteralPath $extractDir -Recurse -Force
    }
    New-Item -ItemType Directory -Force -Path $extractDir | Out-Null

    Expand-Archive -LiteralPath $zipPath -DestinationPath $extractDir -Force

    $ffmpegExe = Get-ChildItem -LiteralPath $extractDir -Recurse -Filter "ffmpeg.exe" | Select-Object -First 1
    if (-not $ffmpegExe) {
        throw "Downloaded FFmpeg archive did not contain ffmpeg.exe."
    }

    $sourceBin = Split-Path -Parent $ffmpegExe.FullName

    if (Test-Path $targetDir) {
        $toolsFull = [System.IO.Path]::GetFullPath($toolsDir)
        $targetFull = [System.IO.Path]::GetFullPath($targetDir)
        if (-not $targetFull.StartsWith($toolsFull, [System.StringComparison]::OrdinalIgnoreCase)) {
            throw "Refusing to remove unsafe FFmpeg directory: $targetFull"
        }
        Remove-Item -LiteralPath $targetDir -Recurse -Force
    }

    New-Item -ItemType Directory -Force -Path $targetBin | Out-Null
    Copy-Item -LiteralPath (Join-Path $sourceBin "*") -Destination $targetBin -Recurse -Force

    $targetFfmpeg = Join-Path $targetBin "ffmpeg.exe"
    $targetFfprobe = Join-Path $targetBin "ffprobe.exe"
    if (-not (Test-ExecutablePair $targetFfmpeg $targetFfprobe)) {
        throw "Local FFmpeg install is incomplete."
    }

    Remove-Item -LiteralPath $extractDir -Recurse -Force
    Write-ClawSettings $targetFfmpeg $targetFfprobe

    return @{
        ffmpeg = $targetFfmpeg
        ffprobe = $targetFfprobe
        source = "download"
    }
}

function Ensure-Ffmpeg {
    $existing = Get-ExistingFfmpeg
    if ($existing) {
        Write-Step ("FFmpeg is ready: " + $existing.source)
        return
    }

    $installed = Install-LocalFfmpeg
    Write-Step ("FFmpeg installed: " + $installed.ffmpeg)
}

function Start-Claw([string]$UvCommand) {
    Write-Step "Starting Claw 2.0 GUI..."
    Start-Process "http://localhost:8501"
    & $UvCommand run streamlit run claw_gui.py
}

try {
    Write-Step "Bootstrap started."

    if (-not $IsWindows -and $PSVersionTable.PSEdition -eq "Core") {
        Write-Step "Warning: this package is designed for Windows."
    }

    $uv = Get-UvCommand
    if (-not $uv) {
        $uv = Install-Uv
    }
    Write-Step ("uv ready: " + $uv)

    Ensure-PythonEnvironment $uv
    Ensure-Ffmpeg

    Write-Step "Environment check finished."

    if ($SetupOnly) {
        Write-Step "Setup only mode finished."
        exit 0
    }

    Start-Claw $uv
}
catch {
    Write-Host ""
    Write-Host "[Claw] Setup failed."
    Write-Host ("[Claw] " + $_.Exception.Message)
    Write-Host ("[Claw] Log file: " + $LogFile)
    Add-Content -LiteralPath $LogFile -Value ("ERROR: " + $_.Exception.ToString()) -Encoding UTF8
    exit 1
}
