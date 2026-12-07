"""Apply Sunrise browser patches to an unpacked Horizon engine source tree.

Run standalone:
    python tools/patch_engine.py <engine-source-dir>

Also called automatically by build.py after unpacking engine-src.tar.gz so
upstream tarball updates never lose our browser fixes and defaults.
"""

from pathlib import Path
import re
import sys


def patch_narrator(root: Path) -> str:
    """Silence unsupported OS thread spawn in horizon-narrator on wasm32."""
    path = root / "crates/horizon-narrator/src/speech.rs"
    text = path.read_text(encoding="utf-8")
    if 'cfg(target_arch = "wasm32")' in text:
        return "already applied"
    old = """impl Thread {
    pub(crate) fn spawn(silent: bool) -> Thread {
        let (commands, receive) = mpsc::channel();
        let (opened, ready) = mpsc::channel();
        let spawned = std::thread::Builder::new()
            .name("Narrator".into())
            .spawn(move || run(silent, &opened, &receive));
        if let Err(e) = spawned {
            log::error!("Error while loading the narrator: {e}");
        }
        Thread {
            commands,
            opened: Some(ready),
            active: false,
        }
    }
}"""
    new = """impl Thread {
    pub(crate) fn spawn(silent: bool) -> Thread {
        #[cfg(target_arch = "wasm32")]
        {
            let _ = silent;
            let (commands, _receive) = mpsc::channel();
            Thread {
                commands,
                opened: None,
                active: false,
            }
        }
        #[cfg(not(target_arch = "wasm32"))]
        {
            let (commands, receive) = mpsc::channel();
            let (opened, ready) = mpsc::channel();
            let spawned = std::thread::Builder::new()
                .name("Narrator".into())
                .spawn(move || run(silent, &opened, &receive));
            if let Err(e) = spawned {
                log::error!("Error while loading the narrator: {e}");
            }
            Thread {
                commands,
                opened: Some(ready),
                active: false,
            }
        }
    }
}"""
    if old not in text:
        return "SKIPPED (upstream anchor changed)"
    path.write_text(text.replace(old, new, 1), encoding="utf-8")
    return "applied"


def patch_settings(root: Path) -> str:
    """Apply browser defaults: Balanced preset, LOD=0, sync culling, caches, packs, QoL extras."""
    path = root / "crates/horizon-client-render/src/settings.rs"
    text = path.read_text(encoding="utf-8")
    if "Classic Faithful 32x.zip" in text and "lod_distance = 0" in text:
        return "already applied"

    pattern = re.compile(
        r'(#\[cfg\(target_arch = "wasm32"\)\]\s*\{).*?(\n\s*\}\n\s*settings\n\s*\})',
        re.DOTALL,
    )
    replacement = r'''#[cfg(target_arch = "wasm32")]
                {
                    // Start with Balanced preset (better visuals than Performance)
                    crate::graphics::apply_preset(crate::graphics::Preset::Balanced, &mut settings);
                    settings.gui_scale = 2;
                    settings
                        .file
                        .set("skipMultiplayerWarning", V::Bool(true));
                    // Accidentally hitting the tab's own close shortcut costs more on the
                    // web than Alt+F4 does natively: nothing to relaunch into.
                    settings.quit_shortcuts = false;

                    // === PERFORMANCE OPTIMIZATIONS ===
                    // Disable LOD - causes Atomics.wait crash on browser main thread
                    settings.horizon.lod_distance = 0;

                    // Culling: skip rendering hidden objects (Synchronous avoids thread issues)
                    settings.horizon.entity_culling = crate::graphics::EntityCullingMode::Synchronous;
                    settings.horizon.particle_culling = crate::graphics::ParticleCullingMode::Synchronous;
                    settings.horizon.leaf_culling = crate::graphics::LeafCullingMode::Solid;
                    settings.horizon.cave_culling = true;

                    // Caching: reuse rendered models
                    settings.horizon.cache_shulker_boxes = true;
                    settings.horizon.cache_decorated_pots = true;
                    settings.horizon.cache_bells = true;
                    settings.horizon.cache_chests = true;
                    settings.horizon.cache_banners = true;
                    settings.horizon.cache_copper_golem_statues = true;

                    // Default resource packs for the browser (Classic Faithful 32x + addons).
                    // Listed bottom-first: later packs override earlier ones.
                    settings.resource_packs = vec![
                        "file/Rainbow XP Bar.zip".to_owned(),
                        "file/Natural Overlays and Variants.zip".to_owned(),
                        "file/FuFu's Wood Planks.zip".to_owned(),
                        "file/FuFu's Varied Dirt.zip".to_owned(),
                        "file/FuFu's Varied Bookshelves.zip".to_owned(),
                        "file/Classic Faithful 32x.zip".to_owned(),
                        "file/Classic Discs.zip".to_owned(),
                    ];

                    // === QoL EXTRAS ===
                    settings.extras.zoom = true;
                    settings.extras.zoom_smooth = true;
                    settings.extras.zoom_sensitivity = true;
                    settings.extras.dynamic_lights = true;
                    settings.extras.fps = true;
                    settings.extras.fps_lows = true;
                    settings.extras.fps_corner = crate::extras::Corner::TopLeft;
                    settings.extras.minimap = true;
                    settings.extras.minimap_corner = crate::extras::Corner::TopRight;
                    settings.extras.mouse_tweaks = true;
                    settings.extras.sort = true;
                    settings.extras.auto_reconnect = true;
                    settings.extras.three_d_skin_layers = true;
                }
                settings
            }'''
    new_text, count = pattern.subn(replacement, text, count=1)
    if count == 0:
        return "SKIPPED (upstream anchor changed)"
    path.write_text(new_text, encoding="utf-8")
    return "applied"


def patch_mods_page(root: Path) -> str:
    """List built-in browser QoL features on Options > Horizon Settings > Mods."""
    path = root / "crates/horizon-client/src/game/mods.rs"
    text = path.read_text(encoding="utf-8")
    if "List the built-in browser QoL features on the Mods page" in text:
        return "already applied"
    old = """        let native_dir = Self::game_dir().join(mod_list::NATIVE_DIR);
        let unbuilt = not_built(&native_dir, &built, &self.settings.mods.installed);
        self.settings.mods.installed.extend(unbuilt);
        let installed = &self.settings.mods.installed;"""
    new = """        let native_dir = Self::game_dir().join(mod_list::NATIVE_DIR);
        let unbuilt = not_built(&native_dir, &built, &self.settings.mods.installed);
        self.settings.mods.installed.extend(unbuilt);
        #[cfg(target_arch = "wasm32")]
        {
            // List the built-in browser QoL features on the Mods page (grouped by official mod).
            let builtin = [
                (
                    "zoom",
                    "Zoom 3.0",
                    "Hold Z to zoom in, scroll to adjust (up to 10x). Smooth transitions and sensitivity scaling.",
                ),
                (
                    "fps_counter",
                    "FPS Counter 3.0",
                    "Frames per second in the top-left corner, plus 1% low for performance monitoring.",
                ),
                (
                    "minimap",
                    "Minimap 1.0",
                    "Top-right corner minimap showing nearby terrain and your position.",
                ),
                (
                    "dynamic_lights",
                    "Dynamic Lights 1.0",
                    "Held, dropped and burning light sources illuminate their surroundings.",
                ),
                (
                    "mouse_tweaks",
                    "Mouse Tweaks 1.0",
                    "Drag items across inventory slots and scroll to move items one at a time.",
                ),
                (
                    "inventory_sort",
                    "Inventory Sort 1.0",
                    "Sort buttons on inventory and chest containers for quick organization.",
                ),
                (
                    "auto_reconnect",
                    "Auto Reconnect 1.0",
                    "Automatically reconnects to multiplayer servers when disconnected.",
                ),
                (
                    "skin_layers_3d",
                    "3D Skin Layers 1.0",
                    "Renders the outer layer of player skins as 3D geometry.",
                ),
            ];
            for (id, title, description) in builtin {
                if !self.settings.mods.installed.iter().any(|m| m.id == id) {
                    self.settings.mods.installed.push(Installed {
                        id: id.into(),
                        title: title.into(),
                        description: description.into(),
                        problem: None,
                        dev: false,
                        native: Some(mod_list::NativePage::default()),
                    });
                }
            }
        }
        let installed = &self.settings.mods.installed;"""
    if old not in text:
        return "SKIPPED (upstream anchor changed)"
    path.write_text(text.replace(old, new, 1), encoding="utf-8")
    return "applied"


def patch_multiplayer_nopark(root: Path) -> str:
    """Never park the main thread on a std Mutex in multiplayer.rs.

    Browsers forbid Atomics.wait outside workers: a contended Mutex lock on the
    render/main thread raises "Atomics.wait cannot be called in this context"
    and kills the page (hit on the Multiplayer screen and in Lod::observe).
    Writers spin instead of parking on wasm32; render-path readers use
    try_lock and degrade one frame instead of blocking.
    """
    path = root / "crates/horizon-client/src/multiplayer.rs"
    text = path.read_text(encoding="utf-8")
    if "fn lock_no_park" in text:
        return "already applied"

    replacements = [
        # Helper next to the shared-state types.
        (
            "type Pings = Arc<Mutex<HashMap<String, Ping>>>;\n"
            "/// Server icons by address as 64x64 RGBA (FaviconTexture), from servers.dat\n"
            "/// and then from each ping's favicon.\n"
            "type Icons = Arc<Mutex<HashMap<String, Arc<Vec<u8>>>>>;",
            "type Pings = Arc<Mutex<HashMap<String, Ping>>>;\n"
            "/// Server icons by address as 64x64 RGBA (FaviconTexture), from servers.dat\n"
            "/// and then from each ping's favicon.\n"
            "type Icons = Arc<Mutex<HashMap<String, Arc<Vec<u8>>>>>;\n\n"
            "/// Lock without parking. Browsers forbid Atomics.wait outside worker threads,\n"
            "/// so a contended std Mutex would kill the page; every lock here is held only\n"
            "/// briefly (map insert, servers.dat IO). Spin on wasm32, block natively.\n"
            "#[cfg(target_arch = \"wasm32\")]\n"
            "fn lock_no_park<T>(m: &Mutex<T>) -> std::sync::MutexGuard<'_, T> {\n"
            "    loop {\n"
            "        if let Ok(guard) = m.try_lock() {\n"
            "            return guard;\n"
            "        }\n"
            "        std::hint::spin_loop();\n"
            "    }\n"
            "}\n"
            "#[cfg(not(target_arch = \"wasm32\"))]\n"
            "fn lock_no_park<T>(m: &Mutex<T>) -> std::sync::MutexGuard<'_, T> {\n"
            "    m.lock().unwrap()\n"
            "}",
            1,
        ),
        # ping_all inserts on the caller thread.
        (
            "        pings.lock().unwrap().insert(address.clone(), Ping::Pinging);",
            "        lock_no_park(pings).insert(address.clone(), Ping::Pinging);",
            1,
        ),
        (
            "            icons.lock().unwrap().insert(address.clone(), pixels);",
            "            lock_no_park(icons).insert(address.clone(), pixels);",
            1,
        ),
        # Icon result inside the ping worker closure.
        (
            "                                Some(p) => icons.lock().unwrap().insert(address.clone(), p.clone()),\n"
            "                                None => icons.lock().unwrap().remove(&address),",
            "                                Some(p) => lock_no_park(&icons).insert(address.clone(), p.clone()),\n"
            "                                None => lock_no_park(&icons).remove(&address),",
            1,
        ),
        # Ping result inside the worker closure.
        (
            "                pings.lock().unwrap().insert(address, result);",
            "                lock_no_park(&pings).insert(address, result);",
            1,
        ),
        # servers.dat serialization mutex (x4).
        (
            "    let _guard = SAVING.lock();",
            "    let _guard = lock_no_park(&SAVING);",
            4,
        ),
        # draw_tooltip reader.
        (
            "        let pings = pings.lock().unwrap();\n"
            "        let lines = match ping_tooltip(servers, &pings, size, scroll.amount, cursor) {\n"
            "            Some(text) => vec![text],\n"
            "            None => player_list_tooltip(servers, &pings, size, scroll.amount, cursor, |t| {\n"
            "                atlas.font.width_text(t)\n"
            "            })\n"
            "            .unwrap_or_default(),\n"
            "        };",
            "        // Never park the render thread on the ping mutex: degrade to no pings\n"
            "        // for this frame when a ping task holds it.\n"
            "        let empty: HashMap<String, Ping> = HashMap::new();\n"
            "        let guarded = pings.try_lock().ok();\n"
            "        let pings: &HashMap<String, Ping> = guarded.as_deref().unwrap_or(&empty);\n"
            "        let lines = match ping_tooltip(servers, pings, size, scroll.amount, cursor) {\n"
            "            Some(text) => vec![text],\n"
            "            None => player_list_tooltip(servers, pings, size, scroll.amount, cursor, |t| {\n"
            "                atlas.font.width_text(t)\n"
            "            })\n"
            "            .unwrap_or_default(),\n"
            "        };",
            1,
        ),
        # Screen::draw readers.
        (
            "                let pings = pings.lock().unwrap();\n"
            "                let icons = icons.lock().unwrap();",
            "                // Same rule as draw_tooltip: never park the main thread on a\n"
            "                // contended mutex - one frame without fresh pings/icons is\n"
            "                // invisible, an Atomics.wait on the page thread is fatal.\n"
            "                let empty_pings: HashMap<String, Ping> = HashMap::new();\n"
            "                let empty_icons: HashMap<String, Arc<Vec<u8>>> = HashMap::new();\n"
            "                let pings_guard = pings.try_lock().ok();\n"
            "                let icons_guard = icons.try_lock().ok();\n"
            "                let pings: &HashMap<String, Ping> =\n"
            "                    pings_guard.as_deref().unwrap_or(&empty_pings);\n"
            "                let icons: &HashMap<String, Arc<Vec<u8>>> =\n"
            "                    icons_guard.as_deref().unwrap_or(&empty_icons);",
            1,
        ),
    ]

    missing = []
    for old, new, count in replacements:
        found = text.count(old)
        if found != count:
            missing.append(f"{old.splitlines()[0].strip()[:60]!r} found {found}, want {count}")
            continue
        text = text.replace(old, new)
    if missing:
        return "SKIPPED (upstream anchors changed): " + "; ".join(missing)
    path.write_text(text, encoding="utf-8")
    return "applied"


def patch_wasm_surface_follow(root: Path) -> str:
    """Follow the canvas size in the browser: a hidden tab boots with a 1x1
    surface and no Resized event, which draws the game into one stretched
    pixel (a black canvas). Reconfigure on the event loop's per-iteration
    hook when the window size no longer matches the swapchain.
    """
    path = root / "crates/horizon-client/src/game.rs"
    text = path.read_text(encoding="utf-8")
    if "Only follow a drawable size" in text:
        return "already applied"
    old = """    fn about_to_wait(&mut self, event_loop: &ActiveEventLoop) {
        self.idle(event_loop);
    }"""
    new = """    fn about_to_wait(&mut self, event_loop: &ActiveEventLoop) {
        // The browser gives a hidden tab's canvas 1x1 at boot and its real size
        // on show, with no Resized event: without this the swapchain stays 1x1
        // and the game draws into a single stretched pixel (a black canvas).
        // Only follow a drawable size, and only when it changed: a window that
        // reports a tiny size (a hidden tab) must not suspend or reconfigure
        // the swapchain every iteration, which stalls the renderer.
        #[cfg(target_arch = "wasm32")]
        if let (Some(window), Some(renderer)) = (&self.window, &mut self.renderer) {
            let size = window.inner_size();
            if size.width >= 2
                && size.height >= 2
                && (renderer.config.width != size.width || renderer.config.height != size.height)
            {
                renderer.resize(size.width, size.height);
            }
        }
        self.idle(event_loop);
    }"""
    if "Only follow a drawable size" in text:
        return "already applied"
    if old not in text:
        return "SKIPPED (upstream anchor changed)"
    path.write_text(text.replace(old, new, 1), encoding="utf-8")
    return "applied"


def patch_web_exit(root: Path) -> str:
    """Ensure horizon_os::web::exit handles browser exits cleanly without panicking."""
    path = root / "crates/horizon-os/src/web.rs"
    text = path.read_text(encoding="utf-8")
    if "export function horizon_exit(code)" in text:
        return "already applied"
    old_js = """export function horizon_console(level, message) {
    if (level <= 1) console.error(message);
    else if (level === 2) console.warn(message);
    else console.log(message);
}"""
    new_js = """export function horizon_console(level, message) {
    if (level <= 1) console.error(message);
    else if (level === 2) console.warn(message);
    else console.log(message);
}
export function horizon_alert(message) {
    alert(message);
}
export function horizon_exit(code) {
    console.log("Game exited with code " + code);
    if (code !== 0) {
        alert("The game has stopped (exit code " + code + ")");
    }
    // Stop the game loop by throwing - the event loop will end
    throw new Error("Game exited with code " + code);
}"""
    if old_js not in text:
        return "SKIPPED (upstream anchor changed)"
    text = text.replace(old_js, new_js, 1)
    path.write_text(text, encoding="utf-8")
    return "applied"


def patch_eagler_no_park(root: Path) -> str:
    """Never park the page thread on the Eaglercraft socket's shared state.

    The game's update loop locks the socket's Shared while the connection's
    other side holds it; on wasm32 a contended std Mutex parks with
    Atomics.wait, which browsers forbid on the page thread ("Atomics.wait
    cannot be called in this context" — hit joining an Eaglercraft server).
    horizon_os::sync::lock spins there instead, and still blocks natively.
    """
    path = root / "crates/horizon-protocol/src/eagler.rs"
    text = path.read_text(encoding="utf-8")
    if "horizon_os::sync::lock(&self.shared)" in text:
        return "already applied"
    old = "        self.shared.lock().unwrap_or_else(|e| e.into_inner())"
    new = ("        // The game's update loop locks this while the connection's other\n"
           "        // side holds it: on the page's thread a contended lock parks with\n"
           "        // Atomics.wait, which browsers forbid there. Spin instead.\n"
           "        horizon_os::sync::lock(&self.shared).unwrap_or_else(|e| e.into_inner())")
    if old not in text:
        return "SKIPPED (upstream anchor changed)"
    path.write_text(text.replace(old, new, 1), encoding="utf-8")
    return "applied"


def patch_profile_preview_retry(root: Path) -> str:
    """Keep the Edit Profile preview's skin read working with packs applied.

    The preview caches its first read per (skin, slim), and reads again while
    it is empty: a first draw before the resources settled would otherwise
    keep the panel dark until the skin changes.

    On the web the resources root is the pack overlay when packs apply, and a
    pack that overrides no skin leaves nothing there, so the default skins
    (and packs that do ship one) came up empty and the panel stayed dark.
    Read the overlay first (so a pack's skin wins), then the vanilla install,
    which holds every default skin.
    """
    path = root / "crates/horizon-client/src/title/profile_screen.rs"
    text = path.read_text(encoding="utf-8")
    if "Retry while empty" in text or "mojang_rx" in text:
        return "already applied"
    old_applied = """    // Retry while empty: the first read can come before the resources are
    // in (the sounds pack installs in the background), and caching that
    // would leave the preview dark until the skin choice changes.
    if preview
        .as_ref()
        .is_none_or(|(k, pixels)| *k != key || pixels.is_none())
    {
        let pixels = profile::skin_pixels(&dir(), &title.resources, &state.profile);
        *preview = Some((key, pixels));
    }"""
    old = """    if preview.as_ref().is_none_or(|(k, _)| *k != key) {
        let pixels = profile::skin_pixels(&dir(), &title.resources, &state.profile);
        *preview = Some((key, pixels));
    }"""
    new = """    // Reads again while it is empty: a first draw before the resources settled
    // would otherwise keep the panel dark until the skin changes. The
    // resources root is the pack overlay when packs apply, and a pack that
    // overrides no skin leaves nothing there, so fall back to the vanilla
    // install, which holds every default skin.
    if preview
        .as_ref()
        .is_none_or(|(k, pixels)| *k != key || pixels.is_none())
    {
        let vanilla =
            std::path::Path::new(".local/horizon-client").join(horizon_core::VANILLA_VERSION);
        let pixels = profile::skin_pixels(&dir(), &title.resources, &state.profile)
            .or_else(|| profile::skin_pixels(&dir(), &vanilla, &state.profile));
        *preview = Some((key, pixels));
    }"""
    if old_applied in text:
        path.write_text(text.replace(old_applied, new, 1), encoding="utf-8")
        return "upgraded"
    if old not in text:
        return "SKIPPED (upstream anchor changed)"
    path.write_text(text.replace(old, new, 1), encoding="utf-8")
    return "applied"


def patch_profile_skin_fallback(root: Path) -> str:
    """The Edit Profile preview reads the default skins from the vanilla resources.

    With resource packs on, the resources root is the unpacked packs' cache,
    which holds only the files the packs changed: reading the default skin
    there finds nothing and the preview stays dark. Fall back to the vanilla
    resources beside it (where boot.tar installed them) when this root lacks
    the file, testing with fs_exists so no throw is possible.
    """
    path = root / "crates/horizon-client/src/profile.rs"
    text = path.read_text(encoding="utf-8")
    if "vanilla resources beside it" in text:
        return "already applied"
    old = (
        "pub fn skin_pixels(dir: &Path, resources: &Path, profile: &Profile) -> Option<Vec<u8>> {\n"
        "    let path = match profile.default_texture() {\n"
        "        Some(texture) => resources.join(format!(\"assets/minecraft/textures/{texture}.png\")),\n"
        "        None => dir.join(SKIN_FILE),\n"
        "    };"
    )
    new = (
        "pub fn skin_pixels(dir: &Path, resources: &Path, profile: &Profile) -> Option<Vec<u8>> {\n"
        "    // The resource root can be the unpacked resource packs (their cache), which\n"
        "    // holds only the files the packs changed: the default skins ship in the\n"
        "    // vanilla resources beside it, so read from there when this root lacks them.\n"
        "    let vanilla = Path::new(\".local/horizon-client\").join(horizon_core::VANILLA_VERSION);\n"
        "    let path = match profile.default_texture() {\n"
        "        Some(texture) => {\n"
        "            let relative = format!(\"assets/minecraft/textures/{texture}.png\");\n"
        "            let in_root = resources.join(&relative);\n"
        "            if in_root.fs_exists() { in_root } else { vanilla.join(relative) }\n"
        "        }\n"
        "        None => dir.join(SKIN_FILE),\n"
        "    };"
    )
    if old not in text:
        return "SKIPPED (upstream anchor changed)"
    path.write_text(text.replace(old, new, 1), encoding="utf-8")
    return "applied"



def patch_mojang_skin_lookup(root: Path) -> str:
    """Show the player's Mojang skin in the Edit Profile preview.

    Adds `profile::mojang_skin_pixels(name)`, which looks the name up on
    playerdb.co (the only mirror open to pages: it sends
    `Access-Control-Allow-Origin: *`) and falls back to Mojang's own session
    server endpoints if that ever stops working. It must run on a worker
    thread, because browsers bar the main thread from synchronous XHR. The
    profile screen calls it after the local defaults fail and caches the
    result per (skin, slim, username), so it re-fetches when the name changes.

    Any earlier revision of the function is swapped out whole (doc comment
    through the native stub), so trees patched by older versions of this file
    converge on the current one instead of keeping stale code.
    """
    p_profile = root / "crates/horizon-client/src/profile.rs"
    text = p_profile.read_text(encoding="utf-8")
    orig_profile = text
    if "playerdb.co/api/player" not in text:
        old_cape = (
            "/// The cape's pixels as the game's skin slots lay it out (64\u00d764, the cape\n"
            "/// in the top half)."
        )
        if old_cape not in text:
            return "SKIPPED (upstream anchor changed)"
        new_mojang = (
            "/// Fetches the `name` player's skin and returns its 64×64 RGBA pixels.\n"
            "/// Must be called from a worker thread (the browser bars the main thread from\n"
            "/// synchronous XHR). Returns `None` on any failure.\n"
            "///\n"
            "/// Mojang's own API sends no CORS headers, so a page can never read it\n"
            "/// directly. playerdb.co mirrors the same profile (id, signed textures\n"
            "/// property, skin texture URL) with `Access-Control-Allow-Origin: *`, and\n"
            "/// the texture itself lives on textures.minecraft.net, which is also open.\n"
            "/// Direct Mojang endpoints stay as a fallback in case that ever changes.\n"
            "#[cfg(target_arch = \"wasm32\")]\n"
            "pub fn mojang_skin_pixels(name: &str) -> Option<Vec<u8>> {\n"
            "    use horizon_client_render::skins::services_profile_textures;\n"
            "    // CORS-open mirror first: one request for id + signed textures + skin URL.\n"
            "    if let Some(body) = horizon_os::net::http_get(\n"
            "        &format!(\"https://playerdb.co/api/player/minecraft/{name}\"),\n"
            "    ) {\n"
            "        if let Ok(v) = serde_json::from_slice::<serde_json::Value>(&body) {\n"
            "            let skin_url = v\n"
            "                .get(\"data\")?\n"
            "                .get(\"player\")?\n"
            "                .get(\"skin_texture\")?\n"
            "                .as_str()?;\n"
            "            if let Some(png) = horizon_os::net::http_get(skin_url) {\n"
            "                if let Ok((w, h, rgba)) = horizon_client_render::hud::decode_bytes(&png) {\n"
            "                    if let Some(px) = horizon_client_render::skins::process_legacy_skin(w, h, &rgba) {\n"
            "                        return Some(px);\n"
            "                    }\n"
            "                }\n"
            "            }\n"
            "        }\n"
            "    }\n"
            "    // Fallback: Mojang's session server directly (needs open CORS to work).\n"
            "    // `auth::discovery` is crate-private; fetch the discovery doc ourselves.\n"
            "    let disc_body = horizon_os::net::http_get(&horizon_client_render::auth::discovery_url())?;\n"
            "    let doc: serde_json::Value = serde_json::from_slice(&disc_body).ok()?;\n"
            "    // resolve_profile is package-private; replicate its two-step lookup.\n"
            "    let url_by_name = horizon_client_render::auth::endpoint(&doc, \"profiles\", \"getByName\")?\n"
            "        .replace(\"{name}\", &name.to_lowercase());\n"
            "    let id_body = horizon_os::net::http_get(&url_by_name)?;\n"
            "    let id_val: serde_json::Value = serde_json::from_slice(&id_body).ok()?;\n"
            "    let id_hex = id_val.get(\"id\")?.as_str()?;\n"
            "    let id = horizon_client_render::auth::parse_uuid(id_hex)?;\n"
            "    let profile_base = horizon_client_render::auth::endpoint(&doc, \"session\", \"getProfileById\")?\n"
            "        .replace(\"{profileId}\", &format!(\"{id:032x}\"));\n"
            "    let sep = if profile_base.contains('?') { '&' } else { '?' };\n"
            "    let profile_body = horizon_os::net::http_get(&format!(\"{profile_base}{sep}unsigned=false\"))?;\n"
            "    let profile_val: serde_json::Value = serde_json::from_slice(&profile_body).ok()?;\n"
            "    // Pull the textures property and find the skin URL.\n"
            "    let textures = services_profile_textures(&profile_val);\n"
            "    let skin_url = textures.skin.as_ref()?;\n"
            "    let png = horizon_os::net::http_get(skin_url)?;\n"
            "    let (w, h, rgba) = horizon_client_render::hud::decode_bytes(&png).ok()?;\n"
            "    horizon_client_render::skins::process_legacy_skin(w, h, &rgba)\n"
            "}\n"
            "\n"
            "#[cfg(not(target_arch = \"wasm32\"))]\n"
            "pub fn mojang_skin_pixels(_name: &str) -> Option<Vec<u8>> {\n"
            "    None // native builds fetch skins through the multiplayer skin manager instead\n"
            "}\n"
            "\n"
            "/// The cape's pixels as the game's skin slots lay it out (64\u00d764, the cape\n"
            "/// in the top half)."
        )
        # An earlier revision of the lookup may already be present. Swap the
        # whole function out (doc comment through the native stub) instead of
        # patching its text: piecemeal repairs depend on line order and drift.
        start = text.find("/// Fetches the") if "fn mojang_skin_pixels" in text else -1
        end = -1
        if start != -1:
            stub = text.find("    None // native builds", start)
            brace = text.find("}", stub) if stub != -1 else -1
            end = brace + 1 if brace != -1 else -1
        if start != -1:
            if end == -1:
                return "SKIPPED (existing lookup block has no recognizable end)"
            block = new_mojang.rsplit("\n\n/// The cape", 1)[0]
            text = text[:start] + block + text[end:]
        else:
            text = text.replace(old_cape, new_mojang, 1)
        p_profile.write_text(text, encoding="utf-8")
    profile_changed = text != orig_profile

    p_screen = root / "crates/horizon-client/src/title/profile_screen.rs"
    text = p_screen.read_text(encoding="utf-8")
    orig_screen = text
    # State fields for the async lookup (Arc keeps the derived Clone working).
    if "mojang_rx" not in text:
        old_state = (
            "    /// The drawn skin's pixels, for the look they were read for.\n"
            "    preview: RefCell<Option<((Skin, bool), Option<Vec<u8>>)>>,"
        )
        new_state = (
            "    /// In-flight Mojang skin lookup for the current username.\n"
            "    // Arc makes Receiver Clone-able (cloning shares the receiver; unused clone() is never called on Receiver itself).\n"
            "    mojang_rx: RefCell<std::sync::Arc<std::sync::Mutex<Option<(String, std::sync::mpsc::Receiver<Option<Vec<u8>>>)>>>>,\n"
            "    /// Cached Mojang skin pixels per username.\n"
            "    mojang_cache: RefCell<Option<(String, Vec<u8>)>>,\n"
            "    /// The drawn skin's pixels, for the look they were read for.\n"
            "    preview: RefCell<Option<((Skin, bool, String), Option<Vec<u8>>)>>,"
        )
        if old_state not in text:
            return "SKIPPED (upstream anchor changed)"
        text = text.replace(old_state, new_state, 1)
        old_init = "            preview: RefCell::new(None),"
        new_init = (
            "            mojang_rx: RefCell::new(std::sync::Arc::new(std::sync::Mutex::new(None))),\n"
            "            mojang_cache: RefCell::new(None),\n"
            "            preview: RefCell::new(None),"
        )
        if old_init not in text:
            return "SKIPPED (upstream anchor changed)"
        text = text.replace(old_init, new_init, 1)
    # Key includes the username so the preview refreshes when it changes.
    text = text.replace(
        "    let key = (state.profile.skin.clone(), state.profile.slim);",
        "    let key = (state.profile.skin.clone(), state.profile.slim, state.profile.name.clone());",
        1,
    )
    # Final draw: poll outside the preview borrow (no RefCell double-borrow),
    # try_recv never blocks (a CORS-blocked lookup just stays empty).
    if "Poll the Mojang lookup first" not in text:
        # Drop the old 1ms-timeout block if present.
        old_mid = (
            "            .or_else(|| {\n"
            "                let name = state.profile.name.clone();\n"
            "                let (tx, rx) = std::sync::mpsc::channel();\n"
            "                let _ = horizon_os::thread::Builder::new()\n"
            "                    .name(\"profile-skin-lookup\".into())\n"
            "                    .spawn(move || { let _ = tx.send(profile::mojang_skin_pixels(&name)); });\n"
            "                rx.recv_timeout(std::time::Duration::from_millis(1)).ok().flatten()\n"
            "            });"
        )
        if old_mid in text:
            text = text.replace(old_mid, "", 1)
        old_draw = (
            "    // The player, four GUI pixels a skin pixel, left of the controls.\n"
            "    let key = (state.profile.skin.clone(), state.profile.slim, state.profile.name.clone());\n"
            "    let mut preview = state.preview.borrow_mut();"
        )
        new_draw = (
            "    // The player, four GUI pixels a skin pixel, left of the controls.\n"
            "    // Poll the Mojang lookup first (no preview borrow held): when the\n"
            "    // username changes, spawn a worker; when it lands, cache it and clear\n"
            "    // the preview so the next check re-reads with the Mojang pixels.\n"
            "    // try_recv never blocks, so a CORS-blocked localhost lookup just stays\n"
            "    // empty and the panel keeps the default skin - no crash, no hang.\n"
            "    if !matches!(state.profile.skin, Skin::Custom) {\n"
            "        let name = state.profile.name.clone();\n"
            "        let should_spawn = {\n"
            "            let arc = state.mojang_rx.borrow().clone();\n"
            "            let guard = arc.lock().unwrap();\n"
            "            guard.as_ref().map_or(true, |(n, _)| *n != name)\n"
            "        };\n"
            "        if should_spawn {\n"
            "            let (tx, rx) = std::sync::mpsc::channel();\n"
            "            let n2 = name.clone();\n"
            "            let _ = horizon_os::thread::Builder::new()\n"
            "                .name(\"profile-skin-lookup\".into())\n"
            "                .spawn(move || { let _ = tx.send(profile::mojang_skin_pixels(&n2)); });\n"
            "            {\n"
            "                let arc = state.mojang_rx.borrow().clone();\n"
            "                *arc.lock().unwrap() = Some((name.clone(), rx));\n"
            "            }\n"
            "            *state.mojang_cache.borrow_mut() = None;\n"
            "            *state.preview.borrow_mut() = None;\n"
            "        }\n"
            "        let arrived = {\n"
            "            let arc = state.mojang_rx.borrow().clone();\n"
            "            let guard = arc.lock().unwrap();\n"
            "            guard.as_ref().and_then(|(n, rx)| {\n"
            "                if *n == name { rx.try_recv().ok() } else { None }\n"
            "            })\n"
            "        };\n"
            "        if let Some(result) = arrived {\n"
            "            if let Some(px) = result {\n"
            "                *state.mojang_cache.borrow_mut() = Some((state.profile.name.clone(), px));\n"
            "            }\n"
            "            *state.preview.borrow_mut() = None;\n"
            "        }\n"
            "    }\n"
            "    let key = (state.profile.skin.clone(), state.profile.slim, state.profile.name.clone());\n"
            "    let mut preview = state.preview.borrow_mut();"
        )
        if old_draw not in text:
            return "SKIPPED (upstream anchor changed)"
        text = text.replace(old_draw, new_draw, 1)
    # Pixels: prefer the Mojang cache, then the local defaults, then vanilla.
    # Hoisted out of the block above so a tree patched by an older revision of
    # this script still converges on the final draw, not just a fresh one.
    new_px = (
        "        let vanilla =\n"
        "            std::path::Path::new(\".local/horizon-client\").join(horizon_core::VANILLA_VERSION);\n"
        "        let mojang_px = state.mojang_cache.borrow()\n"
        "            .as_ref()\n"
        "            .filter(|(n, _)| *n == state.profile.name)\n"
        "            .map(|(_, px)| px.clone());\n"
        "        let pixels = mojang_px\n"
        "            .or_else(|| profile::skin_pixels(&dir(), &title.resources, &state.profile))\n"
        "            .or_else(|| profile::skin_pixels(&dir(), &vanilla, &state.profile));"
    )
    for old_px in (
        "        let pixels = profile::skin_pixels(&dir(), &title.resources, &state.profile)\n"
        "            .or_else(|| profile::skin_pixels(&dir(), &vanilla, &state.profile));",
        "        let pixels = profile::skin_pixels(&dir(), &title.resources, &state.profile);",
    ):
        if old_px in text:
            text = text.replace(old_px, new_px, 1)
            break
    # Drop the stale retry comment: the poll block above owns the story now.
    for old_comment in (
        "    // Retry while empty: the first read can come before the resources are\n"
        "    // in (the sounds pack installs in the background), and caching that\n"
        "    // would leave the preview dark until the skin choice changes.\n",
        "    // Reads again while it is empty: a first draw before the resources settled\n"
        "    // would otherwise keep the panel dark until the skin changes. The\n"
        "    // resources root is the pack overlay when packs apply, and a pack that\n"
        "    // overrides no skin leaves nothing there, so fall back to the vanilla\n"
        "    // install, which holds every default skin.\n",
    ):
        if old_comment in text:
            text = text.replace(
                old_comment,
                "    // Reads again while it is empty: a first draw before the resources settled\n"
                "    // would otherwise keep the panel dark until the skin changes. The\n"
                "    // resources root is the pack overlay when packs apply, and a pack that\n"
                "    // overrides no skin leaves nothing there, so fall back to the vanilla\n"
                "    // install, which holds every default skin.\n",
                1,
            )
            break
    p_screen.write_text(text, encoding="utf-8")
    return "applied" if (profile_changed or text != orig_screen) else "already applied"


def patch_caution_suppress(root: Path) -> str:
    """Never show the multiplayer caution screen in the browser.

    Title::new defaults the flag on for wasm32, startup_menu forces it, and
    both mode branches skip the warning when the flag OR wasm32 is set, so an
    old options.txt can never bring the screen back.
    """
    changed = False
    p_title = root / "crates/horizon-client/src/title.rs"
    text = p_title.read_text(encoding="utf-8")
    if "skip_multiplayer_warning: cfg!(target_arch = " in text:
        pass
    elif "skip_multiplayer_warning: false," in text:
        text = text.replace(
            "skip_multiplayer_warning: false,",
            'skip_multiplayer_warning: cfg!(target_arch = "wasm32"),',
            1,
        )
        changed = True
    else:
        return "SKIPPED (upstream anchor changed)"
    old_branch = "self.mode = if self.skip_multiplayer_warning {"
    new_branch = 'self.mode = if self.skip_multiplayer_warning || cfg!(target_arch = "wasm32") {'
    if old_branch in text:
        text = text.replace(old_branch, new_branch)
        changed = True
    p_title.write_text(text, encoding="utf-8")

    p_menu = root / "crates/horizon-client/src/game/startup_menu.rs"
    text = p_menu.read_text(encoding="utf-8")
    if 'let skip_mp = true;' not in text:
        old = '            title.skip_multiplayer_warning = settings.file.bool("skipMultiplayerWarning");'
        new = (
            "            // The browser has no native multiplayer warning: always skip.\n"
            '            #[cfg(target_arch = "wasm32")]\n'
            "            let skip_mp = true;\n"
            '            #[cfg(not(target_arch = "wasm32"))]\n'
            '            let skip_mp = settings.file.bool("skipMultiplayerWarning");\n'
            "            title.skip_multiplayer_warning = skip_mp;"
        )
        if old not in text:
            return "SKIPPED (upstream anchor changed)"
        text = text.replace(old, new, 1)
        p_menu.write_text(text, encoding="utf-8")
        changed = True
    return "applied" if changed else "already applied"


def apply_all(root: Path) -> None:
    patches = [
        ("narrator-wasm32", patch_narrator),
        ("browser-settings", patch_settings),
        ("mods-page-qol", patch_mods_page),
        ("multiplayer-no-park", patch_multiplayer_nopark),
        ("eagler-no-park", patch_eagler_no_park),
        ("wasm-surface-follow", patch_wasm_surface_follow),
        ("profile-preview-retry", patch_profile_preview_retry),
        ("profile-skin-fallback", patch_profile_skin_fallback),
        ("profile-mojang-skin", patch_mojang_skin_lookup),
        ("caution-suppress", patch_caution_suppress),
        ("web-exit", patch_web_exit),
    ]
    for name, fn in patches:
        status = fn(root)
        print(f"patch_engine: {name}: {status}")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("Usage: python tools/patch_engine.py <engine-source-dir>")
    apply_all(Path(sys.argv[1]).resolve())
