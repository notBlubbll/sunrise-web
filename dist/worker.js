// One of the game's threads (horizon-os's `workers`): instantiates the game's
// module on the page's shared memory, then runs the thread it was handed.

// The page compiled the game's module once and shares it here (each worker
// would otherwise fetch and compile its own 60 MB copy); falls back to the
// URL when the page does not answer in time.
function sharedWasm(url) {
    if (typeof BroadcastChannel !== "function") return Promise.resolve(url);
    return new Promise((resolve) => {
        const channel = new BroadcastChannel("sunrise-wasm");
        const timer = setTimeout(() => {
            channel.close();
            resolve(url);
        }, 5000);
        channel.onmessage = (event) => {
            if (!(event.data && event.data.wasm)) return;
            clearTimeout(timer);
            channel.close();
            resolve(event.data.wasm);
        };
        channel.postMessage({ want: true });
    });
}

self.onmessage = async ({ data }) => {
    self.onmessage = null;
    const hash = new URL(self.location.href).searchParams.get("glue");
    const { default: init, horizon_worker_entry } = await import(`./pkg/horizon-client.js?v=${hash}`);
    await init({ module_or_path: await sharedWasm(data.module), memory: data.memory, thread_stack_size: data.stack });
    horizon_worker_entry(data.ptr);
    self.close();
};