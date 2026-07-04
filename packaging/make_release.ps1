param(
    [string]$Version = (Get-Date -Format "yyyyMMdd")
)

$ErrorActionPreference = "Stop"

$ProjectRoot = Resolve-Path (Join-Path $PSScriptRoot "..")
$ReleaseRoot = Join-Path $ProjectRoot "release"
$PackageName = "claw-2.0-$Version"
$Stage = Join-Path $ReleaseRoot $PackageName
$ZipPath = Join-Path $ReleaseRoot "$PackageName.zip"
$ProductManualName = ([char]0x4EA7) + ([char]0x54C1) + ([char]0x8BF4) + ([char]0x660E) + ([char]0x4E66) + ".md"

New-Item -ItemType Directory -Force -Path $ReleaseRoot | Out-Null

if (Test-Path $Stage) {
    $releaseFull = [System.IO.Path]::GetFullPath($ReleaseRoot)
    $stageFull = [System.IO.Path]::GetFullPath($Stage)
    if (-not $stageFull.StartsWith($releaseFull, [System.StringComparison]::OrdinalIgnoreCase)) {
        throw "Refusing to delete path outside release folder: $stageFull"
    }
    Remove-Item -LiteralPath $Stage -Recurse -Force
}

if (Test-Path $ZipPath) {
    Remove-Item -LiteralPath $ZipPath -Force
}

New-Item -ItemType Directory -Force -Path $Stage | Out-Null

$rootFiles = @(
    "claw.py",
    "claw_analyze.py",
    "claw_bootstrap.ps1",
    "claw_config.py",
    "claw_extract.py",
    "claw_fetch.py",
    "claw_gui.py",
    "claw_search_playwright.py",
    "claw_subtitle.py",
    "claw_tag.py",
    "claw_settings.example.json",
    "cookie_help.txt",
    "DISTRIBUTION.md",
    "download_medium.py",
    "pyproject.toml",
    "README.md",
    "setup_user.bat",
    "start.bat",
    "uv.lock",
    $ProductManualName
)

$rootDirs = @(
    ".streamlit",
    "packaging",
    "prompts",
    "TikTokDownloader"
)

function Convert-ToRelativePath([string]$FullPath) {
    $root = [System.IO.Path]::GetFullPath($ProjectRoot)
    $path = [System.IO.Path]::GetFullPath($FullPath)
    return $path.Substring($root.Length).TrimStart("\", "/")
}

function Should-SkipDirectory([string]$RelativePath) {
    $name = Split-Path -Leaf $RelativePath
    if ($name -in @(".git", ".github", ".venv", "__pycache__", "Volume")) {
        return $true
    }
    return $false
}

function Should-SkipFile([string]$RelativePath) {
    $name = Split-Path -Leaf $RelativePath
    if ($name -in @("cookie.txt", "kimi_api_key.txt", "kimi_api_base.txt", "debug_search.png")) {
        return $true
    }
    if ($name.EndsWith(".pyc", [System.StringComparison]::OrdinalIgnoreCase)) {
        return $true
    }
    return $false
}

foreach ($file in $rootFiles) {
    $source = Join-Path $ProjectRoot $file
    if (-not (Test-Path $source)) {
        continue
    }
    Copy-Item -LiteralPath $source -Destination (Join-Path $Stage $file) -Force
}

foreach ($dir in $rootDirs) {
    $sourceDir = Join-Path $ProjectRoot $dir
    if (-not (Test-Path $sourceDir)) {
        continue
    }

    Get-ChildItem -LiteralPath $sourceDir -Recurse -File -Force | ForEach-Object {
        $relative = Convert-ToRelativePath $_.FullName

        $skip = $false
        $parent = Split-Path -Parent $relative
        while ($parent) {
            if (Should-SkipDirectory $parent) {
                $skip = $true
                break
            }
            $nextParent = Split-Path -Parent $parent
            if ($nextParent -eq $parent) {
                break
            }
            $parent = $nextParent
        }
        if ($skip -or (Should-SkipFile $relative)) {
            return
        }

        $target = Join-Path $Stage $relative
        $targetDir = Split-Path -Parent $target
        New-Item -ItemType Directory -Force -Path $targetDir | Out-Null
        Copy-Item -LiteralPath $_.FullName -Destination $target -Force
    }
}

Compress-Archive -Path (Join-Path $Stage "*") -DestinationPath $ZipPath -Force

Write-Host "[Done] Release zip created:"
Write-Host $ZipPath
