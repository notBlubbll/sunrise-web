# Sunrise 26.3 in the browser

A pinned snapshot of `dist/` can be published at any time with `pwsh tools/publish_pages.ps1` (pushes the built demo to the `gh-pages` branch, which GitHub Pages serves; no CI involved). Saves are per-origin, so browser profiles on Pages and on localhost are separate.

**Play on this machine:** double-click **`Play Sunrise.cmd`**, or run `python serve.py --open`. Open **http://localhost:8263/** in Chrome or Edge with WebGPU. Keep the server window open while playing. On first launch, click **Continue** on the accessibility welcome screen, finish **Edit Profile**, then select **Singleplayer** or **Multiplayer**. Use the same browser and address to reopen your saves.

## Download

Get the Horizon launcher from [playhorizon.dev](https://playhorizon.dev) or the launcher releases (Linux x86-64, macOS on Apple Silicon, macOS on Intel from the next Nightly, Windows x64). It installs and updates the game, prepares its files from your copy of Minecraft, and updates itself.

You need a Microsoft account that owns Java Edition (why) and a GPU with Vulkan or OpenGL 3.3 (Linux), Vulkan or DirectX 12 (Windows), or a Mac (Apple Silicon, or Intel from the next Nightly). An existing Minecraft install (official launcher, Prism, MultiMC...) is reused; without one, Play downloads 26.3 from Mojang for your account. Step by step: Install and first launch.

This is a local, unofficial build of the Rust game. It combines the [Sunrise fork at `3c7d5e2`](https://github.com/sunrise-org/sunrise/tree/3c7d5e249ebfcbfbbafa5916c2637757dfb41728) with the [threaded Horizon web client at `01219c1`](https://github.com/nobuildersnotools/horizon-web/tree/01219c178ec148304d1fc78106400ad199330acc). This Sunrise revision predates its rename; `horizon-*` crate names in the source and Wasm glue are intentional. It is not the current desktop Sunrise release and does not include the desktop launcher, Microsoft sign-in, or native mod loading in the browser.

The game runs on the browser's WebGPU device. Rust threads run in Web Workers sharing Wasm memory. The boot resources download alongside the module, world-generation files load in packs, and additional sounds and languages are requested as needed. The loopback server sends the COOP/COEP headers required for shared memory. Profiles, options and saves are stored in this origin's `sunrise` OPFS folder (IndexedDB fallback), separate from any Horizon saves.

## Multiplayer and the Incari comparison

The [Incari 26.3 beta](https://incariclient.org/horizon-26-3-beta/) includes **Carrotcraft** (`wss://eagler.carrot-craft.org`). This is already a featured server in Horizon web's `crates/horizon-client/src/multiplayer.rs`: the game pins it at the top of Multiplayer. Incari's boot archive contains no `servers.dat`, player profile, or options override. The hosted `index.html`, worker, audio wrapper and service worker match the reference branch; its `main.js` matches the [earlier loader](https://github.com/nobuildersnotools/horizon-web/blob/fdc68bfe08475a7de6ba871f9acc3865d7d703ca/web/main.js), which downloads the game before the assets. There is no forced join in the hosted loader. This build keeps the pinned row and leaves the player at the menu.

To change the **running build**, edit `dist/servers.json` and reload. Edit `page/servers.json` to keep the setting on the next rebuild. No Wasm recompilation is required. `featuredServers` is an ordered array of `{ "name": "…", "address": "…" }`; an empty array disables pinning. Changing the pins does not erase the player's saved server list. A previously pinned entry can remain as an ordinary, editable entry.

## Keeping up with Sunrise

`updater/` is a self-contained C# tool (`dotnet build updater`, needs no NuGet packages) that replaces the shell/Python steps above with one executable, plus a new capability neither has: an actual attempt at rebasing our web patches onto today's Sunrise.

```sh
dotnet updater/bin/Debug/net11.0/sunrise-updater.dll check                     # is web_port or Sunrise's Nightly newer than our pin (sources.json)
dotnet updater/bin/Debug/net11.0/sunrise-updater.dll update                    # see "Rebasing onto current Sunrise" below
dotnet updater/bin/Debug/net11.0/sunrise-updater.dll bake --resources PATH     # tools/resources.py, ported
dotnet updater/bin/Debug/net11.0/sunrise-updater.dll build [--source PATH]     # tools/compile.py, ported
dotnet updater/bin/Debug/net11.0/sunrise-updater.dll serve [--open]           # serve.py, ported
```

### Rebasing onto current Sunrise

`sunrise-org/sunrise` is authoritative and moves fast (tens of thousands of commits ahead of our pin); the web/WASM port this build is based on is a third-party fork (`nobuildersnotools/horizon-web`) that Sunrise itself doesn't ship, and it hasn't been rebased past the Horizon→Sunrise rename at all. `update` automates everything mechanical in closing that gap:

1. Finds where `web_port`'s branch last synced with Sunrise (its last "merge upstream" commit's non-first parent) — not guessed, read from `web_port`'s own history, since GitHub's compare API can't bridge two separate repositories.
2. Extracts only `web_port`'s own commits since then (`git format-patch --first-parent --no-merges`), skipping the regular upstream merges it also carries.
3. Rewrites each patch from `horizon-*` to today's `sunrise-*` naming using a C# port of Sunrise's own `tools/rebrand.py` rules (`Rebrand.cs`, `PatchRebrander.cs`) — not reinvented, read from `sunrise-org/sunrise` at update time.
4. Applies the patches one at a time (`git am --3way`) onto a fresh worktree of current `sunrise/main`, stopping at the first one that doesn't apply and reporting exactly which files conflict.

It does **not** promise a clean result, and says so: Sunrise's own "no compatibility shims" policy means real API and engine changes need a real read, not a mechanical patch. What it buys is a repeatable, resumable starting point — rerun it after resolving a conflict by hand in the reported worktree to keep going, instead of redoing the fetch/extract/rebrand steps from scratch each time.

## Browser-only adaptations

A brand-new profile (no `options.txt` yet) in this build also skips the one-time "Caution: Third-Party Online Play" screen and starts at GUI Scale 2 instead of Auto, both in `Settings::load`'s browser-only branch in `crates/horizon-client-render/src/settings.rs` (not the shared `Default for Settings` or the options table, which stay vanilla so native play and engine tests are unaffected). Both remain ordinary options: a returning player's own choice, or a native build, is unaffected.

### Browser-safe exit handling

The native game calls `std::process::exit()` in several places (crash handler, quit button, etc.). In the browser, `process::exit` can't terminate the page, so `horizon-os` provides a browser-safe implementation in `crates/horizon-os/src/lib.rs`:

- For wasm32: `horizon_os::process::exit(code)` logs the exit, shows an alert for non-zero codes, and throws a JavaScript error to stop the event loop
- For native: delegates to `std::process::exit`

The JS function `horizon_exit` is defined inline in `crates/horizon-os/src/web.rs` and exported by wasm-bindgen. Callers should use `horizon_os::process::exit` instead of `std::process::exit` to get cross-platform behavior.

An explicit `wss://` address selects the Eaglercraft protocol; a bare `host:port` selects the Horizon byte-stream protocol over WebSocket. The destination must support the corresponding WebSocket protocol. A TCP-only Java server needs a compatible gateway; HTTPS pages need secure WebSockets. A listed server's availability is independent of this build. To opt into direct join, use `/?args=--server%20wss://eagler.carrot-craft.org`.

## Rebuild

Requires Python 3.12+, Rust via rustup, a host linker (Visual Studio C++ Build Tools **with Windows SDK** on Windows), and prepared **Java Edition 26.3** resources from your own installation. Use the directory containing `horizon-resources.json`, `assets/` and `worldgen/`. The local server reads individual resources directly from that folder. `dist/` alone therefore does not contain a portable copy of the game assets.

### Windows prerequisites

The Rust compiler needs Windows SDK libraries (kernel32.lib, etc.) to compile build scripts for the host. Install them with VS Build Tools:

```powershell
# Download and install VS Build Tools with Windows SDK (required for Rust host builds)
$installer = "$env:TEMP\vs_buildtools.exe"
Invoke-WebRequest -Uri "https://aka.ms/vs/17/release/vs_buildtools.exe" -OutFile $installer
Start-Process -FilePath $installer -ArgumentList `
    "--add Microsoft.VisualStudio.Workload.VCTools",
    "--add Microsoft.VisualStudio.Component.Windows11SDK.22621",
    "--passive", "--norestart", "--wait" -Wait

# Verify kernel32.lib exists
Get-ChildItem "C:\Program Files (x86)\Windows Kits\10\Lib" -Recurse -Filter "kernel32.lib" | Select-Object -First 1
```

### Build commands

```sh
rustup toolchain install nightly-2026-10-14 --profile minimal --component rust-src --component rustfmt --target wasm32-unknown-unknown
cargo install wasm-bindgen-cli --version 0.2.129 --locked
python build.py --resources "path/to/.local/horizon-client/26.3" --work-dir "path/to/local/build-cache"
python serve.py --open
```

### Manual WASM rebuild (without build.py)

For iterating on code changes without the full build script:

```powershell
cd path/to/engine-src  # or extract from engine-src.tar.gz

# Set RUSTFLAGS for atomics/shared-memory
$flags = @(
    '--cfg getrandom_backend="wasm_js"',
    '-C target-feature=+atomics,+bulk-memory,+mutable-globals',
    '-C link-arg=--shared-memory',
    '-C link-arg=--import-memory',
    '-C link-arg=--max-memory=4294967296',
    '-C link-arg=--export=__wasm_init_tls',
    '-C link-arg=--export=__tls_size',
    '-C link-arg=--export=__tls_align',
    '-C link-arg=--export=__tls_base'
)
$env:CARGO_TARGET_WASM32_UNKNOWN_UNKNOWN_RUSTFLAGS = $flags -join ' '

# Build with nightly and rebuilt std
cargo +nightly-2026-10-14 -Z build-std=std,panic_abort build `
    --target wasm32-unknown-unknown --release `
    -p horizon-client --bin horizon-client `
    --no-default-features --features audio

# Generate JS bindings
wasm-bindgen target/wasm32-unknown-unknown/release/horizon-client.wasm `
    --out-dir web/dist --target web --out-name horizon-client

# Copy to dist/pkg
Copy-Item web/dist/horizon-client*.{js,wasm} ../sunrise-web/dist/pkg/ -Force
Copy-Item web/dist/snippets/horizon-os-*/inline*.js ../sunrise-web/dist/pkg/snippets/horizon-os-*/ -Force
```

`engine-src.tar.gz` contains the merged Rust engine sources, locked dependencies and upstream notices. To change the engine, unpack it and pass `--source "path/to/unpacked/engine"` to `build.py`. The browser entry point and worker scripts are in `page/`. `python build.py --resources-only --resources "path/to/26.3"` refreshes the web page and resource pack using the existing `dist/pkg`.

The prepared assets are private local data. They are read from the installed game, not downloaded from Incari or included in the source archive. Not an official Minecraft product.
