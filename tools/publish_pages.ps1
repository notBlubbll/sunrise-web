# Publish dist/ plus the lazy-load resource pool as the pinned online demo
# on the gh-pages branch (GitHub Pages, branch source).
#
# The game fetches fs/res/<path> files listed in dist/fs/manifest.txt on
# demand; serve.py serves those locally from the prepared 26.3 folder, but
# GitHub Pages knows nothing of it - so this stages them under fs/res/ too.
# Without them the site loads but world join fails with
# "Resource reload failed: could not fetch fs/res/...".
#
# Re-run after any build you want live:  pwsh tools/publish_pages.ps1 [-Message "msg"]
# Requires: git authenticated for github.com/notBlubbll/sunrise-web.

param(
    [string]$Message = "Publish demo build",
    [string]$Repo = "https://github.com/notBlubbll/sunrise-web.git",
    [switch]$DryRun
)

$ErrorActionPreference = "Stop"

$root = Split-Path -Parent $PSScriptRoot
$dist = Join-Path $root "dist"
if (-not (Test-Path (Join-Path $dist "index.html"))) {
    throw "dist/index.html not found - run a build first (python build.py or deploy into dist/pkg)."
}

# --- Where the lazy-load resources live (written by build.py set_resources) ---
$resState = Join-Path $root ".build/resources.json"
if (-not (Test-Path $resState)) {
    throw ".build/resources.json missing - run: python build.py --resources-only --resources PATH"
}
$resRoot = (Get-Content $resState -Raw | ConvertFrom-Json).Trim()
if (-not (Test-Path (Join-Path $resRoot "horizon-resources.json"))) {
    throw "Prepared resources not at $resRoot - re-run build.py with the current --resources path."
}

# --- Manifest-driven file list (same safety filter as serve.py) ---
$manifestPath = Join-Path $dist "fs/manifest.txt"
if (-not (Test-Path $manifestPath)) {
    throw "dist/fs/manifest.txt missing - cannot stage fs/res."
}
$names = foreach ($line in Get-Content $manifestPath) {
    $name = ($line -split "`t")[0]
    if ($name -and
        -not [System.IO.Path]::IsPathRooted($name) -and
        $name -notmatch '[\\:]' -and
        -not ($name -split '/' | Where-Object { $_ -eq '..' })) {
        $name
    }
}

$tmp = Join-Path ([System.IO.Path]::GetTempPath()) ("gh-pages-" + [guid]::NewGuid().ToString("N"))
try {
    git init -b gh-pages $tmp | Out-Null
    git -C $tmp config core.autocrlf false   # serve byte-for-byte

    Write-Host "Staging dist/ ..."
    Copy-Item (Join-Path $dist "*") $tmp -Recurse

    # Assets live only on this branch. dist/ no longer tracks the resource packs,
    # and the legacy pre-rename wasm stays for clients with an old cached page.
    # A fresh clone has neither, so restore them from the branch being replaced.
    $raw = ($Repo -replace "\.git$", "") -replace "^https://github\.com/", "https://raw.githubusercontent.com/"
    $carried = @(
        "sunrise.js", "sunrise.d.ts", "sunrise_bg.wasm", "sunrise_bg.wasm.d.ts",
        "fs/boot.tar.gz", "fs/lang.tar.gz", "fs/resourcepacks.tar.gz",
        "fs/worldgen.tar.gz", "fs/biome-parameters.tar.gz",
        "fs/sounds.tar.part0", "fs/sounds.tar.part1", "fs/sounds.tar.part2",
        "fs/sounds.tar.part3", "fs/sounds.tar.part4"
    )
    $restored = 0
    foreach ($name in $carried) {
        $dst = Join-Path $tmp ($name -replace '/', '\')
        if (Test-Path -LiteralPath $dst) { continue }
        $dir = Split-Path -Parent $dst
        if (-not (Test-Path -LiteralPath $dir)) {
            New-Item -ItemType Directory -Path $dir -Force | Out-Null
        }
        try {
            Invoke-WebRequest -Uri "$raw/gh-pages/$name" -OutFile $dst -UseBasicParsing -TimeoutSec 900 |
                Out-Null
            Write-Host "  restored $name from gh-pages"
            $restored++
        } catch {
            Write-Host "  $name not on gh-pages yet (skipped)"
        }
    }
    if ($restored -gt 0) { Write-Host ("  {0} file(s) restored from the branch" -f $restored) }

    Write-Host "Staging fs/res/ from $resRoot ..."
    $resDest = Join-Path $tmp "fs/res"
    New-Item -ItemType Directory -Path $resDest -Force | Out-Null
    $copied = 0; $missing = 0; $bytes = [long]0
    foreach ($name in $names) {
        $src = Join-Path $resRoot ($name -replace '/', '\')
        $dst = Join-Path $resDest ($name -replace '/', '\')
        if (Test-Path -LiteralPath $src) {
            $dstDir = Split-Path -Parent $dst
            if (-not (Test-Path $dstDir)) { New-Item -ItemType Directory -Path $dstDir -Force | Out-Null }
            Copy-Item -LiteralPath $src -Destination $dst -Force
            $bytes += (Get-Item -LiteralPath $src).Length
            $copied++
        } else {
            $missing++
        }
    }
    Write-Host ("  {0} files, {1:N1} MB staged ({2} manifest entries missing)" -f $copied, ($bytes / 1MB), $missing)
    if ($copied -eq 0) { throw "No fs/res files staged - refusing to publish a broken demo." }

    git -C $tmp add -A
    $total = [math]::Round(((Get-ChildItem $tmp -Recurse -File | Measure-Object Length -Sum).Sum) / 1MB, 1)
    if ($DryRun) {
        Write-Host ("Dry run: {0:N1} MB staged (limit 1024 MB), nothing pushed." -f $total)
        if ($total -gt 1000) { Write-Warning ("Site is {0:N1} MB of the 1024 MB GitHub Pages limit." -f $total) }
        return
    }
    if ($total -gt 1000) { Write-Warning ("Site is {0:N1} MB of the 1024 MB GitHub Pages limit." -f $total) }
    git -C $tmp commit -m $Message | Out-Null
    git -C $tmp remote add origin $Repo
    Write-Host "Pushing gh-pages (~$total MB total)..."
    git -C $tmp push --force origin gh-pages
    Write-Host "Live at https://notblubbll.github.io/sunrise-web/ (first visit may take a minute)"
} finally {
    Remove-Item $tmp -Recurse -Force -ErrorAction SilentlyContinue
}
