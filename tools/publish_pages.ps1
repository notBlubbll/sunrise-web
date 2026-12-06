# Publish dist/ as the pinned online demo on the gh-pages branch.
#
# GitHub Pages serves the gh-pages branch; this replaces it with a single
# commit holding exactly the current dist/ contents (no CI, no history bloat).
# Re-run after any build you want live:  pwsh tools/publish_pages.ps1 [-Message "msg"]
#
# Requires: git authenticated for github.com/notBlubbll/sunrise-web (same as normal pushes).

param(
    [string]$Message = "Publish demo build",
    [string]$Repo = "https://github.com/notBlubbll/sunrise-web.git"
)

$ErrorActionPreference = "Stop"

$root = Split-Path -Parent $PSScriptRoot
$dist = Join-Path $root "dist"
if (-not (Test-Path (Join-Path $dist "index.html"))) {
    throw "dist/index.html not found - run a build first (python build.py or deploy into dist/pkg)."
}

$tmp = Join-Path ([System.IO.Path]::GetTempPath()) ("gh-pages-" + [guid]::NewGuid().ToString("N"))
try {
    git init -b gh-pages $tmp | Out-Null
    git -C $tmp config core.autocrlf false   # serve dist/ byte-for-byte
    Copy-Item (Join-Path $dist "*") $tmp -Recurse
    git -C $tmp add -A
    if ((git -C $tmp diff --cached --name-only | Measure-Object).Count -eq 0) {
        throw "Nothing staged - is dist/ empty?"
    }
    git -C $tmp commit -m $Message | Out-Null
    git -C $tmp remote add origin $Repo
    Write-Host "Pushing gh-pages ($( [math]::Round((Get-ChildItem $dist -Recurse | Measure-Object Length -Sum).Sum / 1MB, 1) ) MB of dist/)..."
    git -C $tmp push --force origin gh-pages
    Write-Host "Live at https://notblubbll.github.io/sunrise-web/ (may take a minute on first publish)"
} finally {
    Remove-Item $tmp -Recurse -Force -ErrorAction SilentlyContinue
}
