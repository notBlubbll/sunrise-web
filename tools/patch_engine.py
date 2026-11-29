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


def apply_all(root: Path) -> None:
    patches = [
        ("narrator-wasm32", patch_narrator),
        ("browser-settings", patch_settings),
        ("mods-page-qol", patch_mods_page),
        ("web-exit", patch_web_exit),
    ]
    for name, fn in patches:
        status = fn(root)
        print(f"patch_engine: {name}: {status}")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("Usage: python tools/patch_engine.py <engine-source-dir>")
    apply_all(Path(sys.argv[1]).resolve())
