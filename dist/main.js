// Loads the game, installs the prepared resources and the player's saved
// files in its virtual filesystem, then starts it and keeps saving the
// player's files in the browser's storage (OPFS). A service worker (sw.js)
// keeps the large files for later visits.
import "./audio.js"; // before the game's glue, which keeps the AudioContext it finds

const ROOT = ".local/horizon-client/26.3";
const status = document.getElementById("status");
// The boot loader: a phase line and one progress bar over the downloads.
const loader = document.getElementById("loader");
const loaderPhase = document.getElementById("loader-phase");
const loaderFill = document.getElementById("loader-fill");
const loaderHint = document.getElementById("loader-hint");
let loadDone = false;
function showLoader(phase, indeterminate) {
    if (loadDone) return;
    loaderPhase.textContent = phase;
    loaderFill.classList.toggle("busy", !!indeterminate);
}
function setProgress(fraction) {
    if (loadDone) return;
    loaderFill.classList.remove("busy");
    loaderFill.style.width = `${Math.max(0, Math.min(1, fraction)) * 100}%`;
}
function hideLoader() {
    loadDone = true;
    loader.hidden = true;
}
// A message that must be read (an error), on its own under the loader's place.
function showStatus(text) {
    status.hidden = false;
    status.textContent = text;
}

// The game's compiled module, compiled once on the page and shared with its
// worker threads: each one otherwise fetched and compiled its own 60 MB copy.
let wasmModule = null;
const wasmChannel = typeof BroadcastChannel === "function"
    ? new BroadcastChannel("sunrise-wasm") : null;
if (wasmChannel) {
    // A worker thread asks for the module; it is compiled before any of them
    // start, so the answer is always ready.
    wasmChannel.onmessage = (event) => {
        if (event.data && event.data.want && wasmModule) wasmChannel.postMessage({ wasm: wasmModule });
    };
}

// Whether this browser can draw the game; says why not on the page.
async function webgpu() {
    if (!navigator.gpu) {
        showStatus("Sunrise needs WebGPU. Open this address in a WebGPU-capable browser such as Chrome or Edge.");
        return false;
    }
    if (!(await navigator.gpu.requestAdapter().catch(() => null))) {
        showStatus("Sunrise needs WebGPU, and this browser offers it but found no GPU to use " +
            `(it may be switched off, or the graphics driver not supported).`);
        return false;
    }
    return true;
}

// Starts the service worker and, on a first visit, waits briefly for it to
// take over the page, so the large files it fetches are kept.
// A host that sends no isolation headers (a static host) gets them from the
// service worker: once it controls the page, a reload makes it isolated.
async function cacheWorker() {
    const workers = navigator.serviceWorker;
    if (!workers) return;
    try {
        await workers.register("sw.js");
        if (!workers.controller) {
            await Promise.race([
                new Promise((resolve) => workers.addEventListener("controllerchange", resolve, { once: true })),
                new Promise((resolve) => setTimeout(resolve, 3000)),
            ]);
        }
    } catch (e) {
        console.warn(`Horizon: no service worker, files won't be kept for later visits: ${e}`);
        return;
    }
    if (!window.crossOriginIsolated && !sessionStorage.getItem("sunrise-isolating")) {
        await Promise.race([workers.ready, new Promise((_, reject) => setTimeout(() => reject(new Error("Isolation service worker did not activate")), 30000))]);
        sessionStorage.setItem("sunrise-isolating", "1");
        location.reload();
        await new Promise(() => {});
    }
    sessionStorage.removeItem("sunrise-isolating");
}

// The large files' addresses with their content hash (build.json), which the
// service worker keeps them by.
async function versioned() {
    const files = await (await checkedFetch("build.json")).json();
    const at = (path) => {
        if (!files[path]) throw new Error(`Incomplete build.json: missing ${path}`);
        return `${path}?v=${encodeURIComponent(files[path])}`;
    };
    const glue = files["pkg/horizon-client.js"];
    globalThis.sunriseWorkerScript = `${at("worker.js")}&glue=${encodeURIComponent(glue)}`;
    // Resource packs are optional (may not be in build.json)
    const packs = files["fs/resourcepacks.tar.gz"] ? at("fs/resourcepacks.tar.gz") : null;
    // The locales pack, when this build has one: the game reads every locale
    // at startup, and one tar replaces ~140 per-file requests.
    const lang = files["fs/lang.tar.gz"] ? at("fs/lang.tar.gz") : null;
    // The sounds pack's parts, when this build has one.
    const soundsParts = Object.keys(files).filter((k) => k.startsWith("fs/sounds.tar.part"))
        .sort().map(at);
    return { wasm: at("pkg/horizon-client_bg.wasm"), boot: at("fs/boot.tar.gz"),
        glue: `./${at("pkg/horizon-client.js")}`, manifest: at("fs/manifest.txt"), packs,
        lang, soundsParts };
}

// The downloads in flight, so one progress bar tracks them all.
const inFlight = new Map();
function downloadProgress(label) {
    if (loadDone) return;
    for (const job of inFlight.values()) {
        if (job.label === label && job.total > 0) {
            loaderHint.textContent = `${Math.round(job.received / 1048576)} of ${Math.round(job.total / 1048576)} MB`;
            return;
        }
    }
    loaderHint.textContent = "";
}

async function download(url, label) {
    const response = await fetch(url);
    if (!response.ok) throw new Error(`${url}: ${response.status} ${response.statusText}`);
    const total = Number(response.headers.get("Content-Length")) || 0;
    let received = 0;
    const job = { label, received: 0, total };
    inFlight.set(url, job);
    let sum = 0, size = 0;
    for (const other of inFlight.values()) { sum += other.received; size += other.total; }
    showLoader(label);
    if (size > 0) setProgress(sum / size); else setProgress(0.06);
    const counted = response.body.pipeThrough(new TransformStream({
        transform(chunk, controller) {
            received += chunk.length;
            job.received = received;
            sum = 0; size = 0;
            for (const other of inFlight.values()) { sum += other.received; size += other.total; }
            if (size > 0) { setProgress(sum / size); downloadProgress(label); }
            controller.enqueue(chunk);
        },
        flush() {
            inFlight.delete(url);
            sum = 0; size = 0;
            for (const other of inFlight.values()) { sum += other.received; size += other.total; }
            if (size > 0) setProgress(sum / size); else setProgress(1);
            loaderHint.textContent = inFlight.size ? loaderHint.textContent : "";
        },
    }));
    return counted;
}

// The player's files (options, saves) live under this folder of the
// origin's private file system, laid out as in the virtual filesystem. Where
// that is refused, in IndexedDB instead, one record per path.
let rootPromise = null;
function savedRoot() {
    rootPromise ??= (async () => {
        // Ask to keep the pack and the saves for later visits (browsers may
        // evict them under storage pressure otherwise).
        navigator.storage?.persist?.().catch(() => {});
        try {
            return await (await navigator.storage.getDirectory()).getDirectoryHandle("sunrise", { create: true });
        } catch (e) {
            try {
                return await idbOpen();
            } catch (e2) {
                console.warn(`Horizon: no browser storage, nothing will be saved: ${e}; ${e2}`);
                return null;
            }
        }
    })();
    return rootPromise;
}

function idbRequest(request) {
    return new Promise((resolve, reject) => {
        request.onsuccess = () => resolve(request.result);
        request.onerror = () => reject(request.error);
    });
}

function idbOpen() {
    const request = indexedDB.open("sunrise", 1);
    request.onupgradeneeded = () => request.result.createObjectStore("files");
    return idbRequest(request);
}

// A path's record: { data, modified } for a file, { data: null } for a folder.
async function idbLoad(glue, db) {
    const files = db.transaction("files").objectStore("files");
    const [paths, records] = await Promise.all([idbRequest(files.getAllKeys()), idbRequest(files.getAll())]);
    // In key order: a folder before what it holds.
    paths.forEach((path, i) => {
        const { data, modified } = records[i];
        if (data) glue.horizon_install_saved_file(path, data, modified);
        else glue.horizon_install_saved_dir(path);
    });
    return records.filter((r) => r.data).length;
}

async function idbApply(db, path, kind, data) {
    const transaction = db.transaction("files", "readwrite");
    const files = transaction.objectStore("files");
    if (kind !== "dir") files.delete(IDBKeyRange.bound(`${path}/`, `${path}/\uffff`));
    if (kind === "gone") files.delete(path);
    else files.put(kind === "file" ? { data, modified: Date.now() } : { data: null }, path);
    await new Promise((resolve, reject) => {
        transaction.oncomplete = resolve;
        transaction.onerror = transaction.onabort = () => reject(transaction.error);
    });
}

async function loadSaved(glue, dir, path) {
    if (dir instanceof IDBDatabase) return idbLoad(glue, dir);
    let files = 0;
    for await (const [name, handle] of dir.entries()) {
        const at = `${path}/${name}`;
        // Never load or keep disposable caches/tmp in OPFS (unpacked resource packs can be thousands of files)
        if (at === "/.horizon-cache" || at === "/tmp") {
            dir.removeEntry(name, { recursive: true }).catch(() => {});
            continue;
        }
        // The sounds pack is kept here but is not a saved file.
        if (at === "/packs") continue;
        if (handle.kind === "directory") {
            glue.horizon_install_saved_dir(at);
            files += await loadSaved(glue, handle, at);
        } else {
            const file = await handle.getFile();
            glue.horizon_install_saved_file(at, new Uint8Array(await file.arrayBuffer()), file.lastModified);
            files += 1;
        }
    }
    return files;
}

// The folder holding `parts`, made when `create`; null when it's missing.
async function folder(root, parts, create) {
    let dir = root;
    for (const part of parts) {
        try {
            dir = await dir.getDirectoryHandle(part, { create });
        } catch (e) {
            if (create && e.name === "TypeMismatchError") {
                // A file where a folder goes now.
                await dir.removeEntry(part);
                dir = await dir.getDirectoryHandle(part, { create });
            } else if (e.name === "NotFoundError") {
                return null;
            } else {
                throw e;
            }
        }
    }
    return dir;
}

async function apply(root, path, kind, data) {
    if (root instanceof IDBDatabase) return idbApply(root, path, kind, data);
    const parts = path.split("/").filter(Boolean);
    if (kind === "gone") {
        const dir = await folder(root, parts.slice(0, -1), false);
        await dir?.removeEntry(parts.at(-1), { recursive: true }).catch((e) => {
            if (e.name !== "NotFoundError") throw e;
        });
    } else if (kind === "file") {
        const dir = await folder(root, parts.slice(0, -1), true);
        const name = parts.at(-1);
        let handle;
        try {
            handle = await dir.getFileHandle(name, { create: true });
        } catch (e) {
            if (e.name !== "TypeMismatchError") throw e;
            // A folder where a file goes now.
            await dir.removeEntry(name, { recursive: true });
            handle = await dir.getFileHandle(name, { create: true });
        }
        // Written to a scratch file and swapped in on close: never half a file.
        const writable = await handle.createWritable();
        await writable.write(data);
        await writable.close();
    } else {
        if (kind === "cleardir") {
            const dir = await folder(root, parts.slice(0, -1), false);
            await dir?.removeEntry(parts.at(-1), { recursive: true }).catch(() => {});
        }
        await folder(root, parts, true);
    }
}

// A path's bytes from the browser's storage, or null.
async function storedFile(root, path) {
    if (!root) return null;
    if (root instanceof IDBDatabase) {
        const files = root.transaction("files").objectStore("files");
        const record = await idbRequest(files.get(path));
        return record ? record.data : null;
    }
    const parts = path.split("/").filter(Boolean);
    const dir = await folder(root, parts.slice(0, -1), false);
    if (!dir) return null;
    try {
        const file = await dir.getFileHandle(parts.at(-1));
        return new Uint8Array(await (await file.getFile()).arrayBuffer());
    } catch (e) {
        return null;
    }
}

// The sounds pack kept in the browser's storage, when it matches this
// build's parts (each part is a complete tar the game installs on its own).
async function keptPack(root, parts) {
    const marker = await storedFile(root, "/packs/sounds.json");
    if (!marker || new TextDecoder().decode(marker) !== JSON.stringify(parts)) return null;
    const tars = [];
    for (let i = 0; ; i++) {
        const tar = await storedFile(root, `/packs/sounds.tar.part${i}`);
        if (!tar) break;
        tars.push(tar);
    }
    return tars.length ? tars : null;
}

// Keeps the pack's tars and their version, and drops parts an older build
// left behind. A half-kept pack has no version, so the next visit gets it
// again rather than using it half-written.
async function keepPack(root, parts, tars) {
    for (let i = 0; i < tars.length; i++) {
        await apply(root, `/packs/sounds.tar.part${i}`, "file", tars[i]);
    }
    await apply(root, "/packs/sounds.json", "file",
        new TextEncoder().encode(JSON.stringify(parts)));
    for (let i = tars.length; await storedFile(root, `/packs/sounds.tar.part${i}`); i++) {
        await apply(root, `/packs/sounds.tar.part${i}`, "gone");
    }
}

// The sounds pack: its parts download together, one line tracks their shared
// progress, and what arrived is kept for later visits. Progress shows until
// the game has booted (then its own loader takes over) or the pack is in.
async function downloadPack(root, parts) {
    const buffers = await Promise.all(parts.map(async (url) => {
        const stream = await download(url, "Sounds");
        return new Response(stream).arrayBuffer();
    }));
    const tars = buffers.map((buffer) => new Uint8Array(buffer));
    if (root) {
        keepPack(root, parts, tars).catch((e) =>
            console.warn(`Horizon: could not keep the sounds pack: ${e}`));
    }
    return tars;
}

// A kept single-file pack's bytes, when it matches this build's version.
async function keptBlob(root, name, version) {
    const marker = await storedFile(root, `/packs/${name}.json`);
    if (!marker || new TextDecoder().decode(marker) !== version) return null;
    return await storedFile(root, `/packs/${name}.tar.gz`);
}

// Keeps a single-file pack and its version for later visits.
async function keepBlob(root, name, version, bytes) {
    await apply(root, `/packs/${name}.tar.gz`, "file", bytes);
    await apply(root, `/packs/${name}.json`, "file", new TextEncoder().encode(version));
}

// Saves what the game changed since the last time, one batch at a time.
let saving = null;
function saveChanges(glue, root) {
    saving ??= (async () => {
        for (const [path, kind, data] of glue.horizon_take_changes()) {
            // Skip disposable caches, temp files and the kept sounds pack so OPFS stays fast
            if (path.startsWith("/.horizon-cache") || path.startsWith("/tmp") || path.startsWith("/packs")) continue;
            try {
                await apply(root, path, kind, data);
            } catch (e) {
                console.error(`Horizon: could not save ${path}: ${e}`);
            }
        }
    })().finally(() => {
        saving = null;
    });
    return saving;
}

// The game's glue, its module and the resources, from the server.
async function served() {
    await cacheWorker();
    // The game's threads share memory, which browsers allow only on a
    // cross-origin isolated page.
    if (!window.crossOriginIsolated) throw new Error("the page can't share memory with the game's threads");
const files = await versioned();
    showLoader("Loading the game");
    // The sounds pack kept in the browser's storage, when it matches this
    // build; otherwise it downloads in the background once the game's own
    // files are in.
    const root = await savedRoot();
    const sounds = files.soundsParts.length ? await keptPack(root, files.soundsParts) : null;
    // The locales pack: kept in the browser's storage when it matches this
    // build, else one download now — either way the game installs it whole
    // instead of fetching every locale per file.
    let lang = null;
    if (files.lang) {
        let gz = await keptBlob(root, "lang", files.lang);
        if (!gz) {
            gz = await download(files.lang, "Downloading locales").then((stream) =>
                new Response(stream).arrayBuffer()).then((buffer) => {
                const bytes = new Uint8Array(buffer);
                if (root) {
                    keepBlob(root, "lang", files.lang, bytes).catch((e) =>
                        console.warn(`Horizon: could not keep the locales pack: ${e}`));
                }
                return bytes;
            });
        }
        lang = new Uint8Array(await new Response(new Response(gz).body
            .pipeThrough(new DecompressionStream("gzip"))).arrayBuffer());
    }
    const promises = [
        import(files.glue),
        download(files.wasm, "Downloading the game").then((stream) =>
            new Response(stream).arrayBuffer()),
        download(files.boot, "Downloading resources").then((stream) =>
            new Response(stream.pipeThrough(new DecompressionStream("gzip"))).arrayBuffer()),
        checkedFetch(files.manifest).then(response => response.text()),
        featuredServers(),
    ];
    // Resource packs are optional
    if (files.packs) {
        promises.push(
            download(files.packs, "Downloading packs").then((stream) =>
                new Response(stream.pipeThrough(new DecompressionStream("gzip"))).arrayBuffer())
        );
    }
    const [glue, wasm, archive, manifest, featured, packArchive] = await Promise.all(promises);
    // One compiled module for the page and every worker thread; announce it
    // before the game starts spawning them.
    showLoader("Compiling the game", true);
    const tWasm = performance.now();
    wasmModule = await WebAssembly.compile(wasm);
    wasmChannel?.postMessage({ wasm: wasmModule });
    console.log(`Horizon: wasm compiled once in ${Math.round(performance.now() - tWasm)} ms`);
    await glue.default({ module_or_path: wasmModule });
    return { 
        glue, 
        tar: new Uint8Array(archive), 
        manifest, 
        featured, 
        base: "fs/res/",
        packs: packArchive ? new Uint8Array(packArchive) : null,
        root, soundsParts: files.soundsParts, sounds, lang
    };
}

async function checkedFetch(path) {
    const response = await fetch(path, { cache: "no-cache" });
    if (!response.ok) throw new Error(`${path}: HTTP ${response.status}`);
    return response;
}

async function featuredServers() {
    const { featuredServers } = await (await checkedFetch("servers.json")).json();
    if (!Array.isArray(featuredServers)) throw new Error("servers.json: expected a featuredServers list");
    return featuredServers.map(({ name, address }) => {
        if (typeof name !== "string" || !name.trim()) throw new Error("servers.json: missing server name");
        if (typeof address !== "string" || !address.trim()) throw new Error(`servers.json: missing address for ${name}`);
        const endpoint = address.trim();
        if (/^wss?:\/\//i.test(endpoint)) {
            const url = new URL(endpoint);
            if (url.username || url.password || url.hash) throw new Error(`Invalid WebSocket address for ${name}`);
            if (location.protocol === "https:" && url.protocol === "ws:") throw new Error(`${name} needs wss: on HTTPS`);
        } else {
            // A bare host[:port] uses the game's byte-stream WebSocket protocol.
            // ws(s):// URLs select the Eaglercraft packet protocol instead.
            if (/[\s/\\@?#]/.test(endpoint)) throw new Error(`Invalid server address for ${name}`);
            new URL(`ws://${endpoint}`);
        }
        return [name.trim(), endpoint];
    });
}

async function main() {
    if (!(await webgpu())) return;
    const { glue, tar, manifest, base, featured, packs, root, soundsParts, sounds, lang } = await served();
    showLoader("Installing resources", true);
    const t0 = performance.now();
    const installed = glue.horizon_install_tar(ROOT, tar);
    glue.horizon_install_manifest(ROOT, base, manifest);
    // Install bundled resource packs into the virtual FS root (/resourcepacks/)
    if (packs) {
        const packFiles = glue.horizon_install_tar("/", packs);
        console.log(`Horizon: ${packFiles} resource pack files installed`);
    }
    // The locales pack: one tar installs every locale, so the game's reads
    // never fetch them per file.
    if (lang) {
        showLoader("Installing locales", true);
        const langFiles = glue.horizon_install_tar(ROOT, lang);
        console.log(`Horizon: ${langFiles} locale files installed from the pack`);
    }
    console.log(`Horizon: ${installed} files installed in ${Math.round(performance.now() - t0)} ms`);

    // The sounds pack: the game starts without it, and it installs as soon
    // as its parts are in — kept ones at once, downloaded ones when they
    // land (and are then kept in the browser's storage for later visits).
    // Until then the game's reads fall back to fetching each file it needs.
    const packTars = sounds ? Promise.resolve(sounds)
        : (soundsParts.length ? downloadPack(root, soundsParts) : null);
    if (packTars) {
        if (sounds) showLoader("Installing sounds", true);
        packTars.then((tars) => {
            const t2 = performance.now();
            let soundFiles = 0;
            for (const bytes of tars) soundFiles += glue.horizon_install_tar(ROOT, bytes);
            console.log(`Horizon: ${soundFiles} sound files installed from the pack in ${Math.round(performance.now() - t2)} ms`);
        }).catch((e) => console.warn(`Horizon: no sounds pack, sounds are fetched per file: ${e}`));
    }

    if (root) {
        const t1 = performance.now();
        const saved = await loadSaved(glue, root, "");
        console.log(`Horizon: ${saved} saved files loaded in ${Math.round(performance.now() - t1)} ms`);
        setInterval(() => saveChanges(glue, root), 2000);
        document.addEventListener("visibilitychange", () => {
            if (document.hidden) saveChanges(glue, root);
        });
        addEventListener("pagehide", () => saveChanges(glue, root));
    }

    const config = new TextEncoder().encode(JSON.stringify(featured));
    glue.horizon_install_saved_file("/tmp/sunrise-featured.json", config, Date.now());
    showLoader("Loading resources");
    setProgress(1);
    // Let the loader paint before the game blocks the page while it loads.
    await new Promise((resolve) => requestAnimationFrame(() => setTimeout(resolve, 0)));
    // The game's command-line arguments, from the address: ?args=--world%20T
    const args = (new URLSearchParams(location.search).get("args") ?? "").split(" ").filter(Boolean);
    try {
        glue.horizon_start(args);
    } catch (e) {
        // winit leaves Rust's stack by throwing once its event loop is set up.
        if (!String(e).includes("Using exceptions for control flow")) throw e;
    }
    // Keep the loader up while the game loads behind a black canvas, tracking
    // the game's own logged phases, and hand over when the engine reports it
    // drew its title screen. A hidden tab boots a 1x1 canvas, so it waits for
    // the player to bring the tab forward; no deadline, since a black canvas
    // means the game is still loading.
    const milestone = (pattern) => (window.__gameLogs || [])
        .some((line) => pattern.test(line));
    const ready = () => milestone(/first frame after/i);
    const phase = () => {
        if (ready() && !document.hidden) return null;
        if (ready()) return "Ready — click this tab to play";
        if (milestone(/world renderer ready|audio output/i)) return "Launching the game";
        if (milestone(/resources loaded/i)) return "Preparing the game";
        if (milestone(/core-ready/i)) return "Loading assets";
        if (milestone(/loading screen shown/i)) return "Starting the game";
        return "Loading the game";
    };
    const handOver = () => {
        if (ready() && !document.hidden) hideLoader();
    };
    document.addEventListener("visibilitychange", handOver);
    await new Promise((resolve) => {
        const tick = () => {
            const current = phase();
            if (current) {
                showLoader(current, true);
                loaderHint.textContent = "";
                setTimeout(tick, 400);
                return;
            }
            handOver();
            resolve();
        };
        tick();
    });
}

main().catch((e) => {
    console.error(e);
    // The game's workers share memory, which browsers allow only on a
    // cross-origin isolated page.
    const isolation = window.crossOriginIsolated ? "" :
        "\n\nThe page isn't cross-origin isolated: its server must send " +
        "Cross-Origin-Opener-Policy: same-origin and Cross-Origin-Embedder-Policy: require-corp.";
    hideLoader();
    showStatus(`Sunrise could not start:\n${e}${isolation}`);
});
