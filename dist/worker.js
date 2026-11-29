// One of the game's threads (horizon-os's `workers`): instantiates the game's
// module on the page's shared memory, then runs the thread it was handed.

self.onmessage = async ({ data }) => {
    self.onmessage = null;
    const hash = new URL(self.location.href).searchParams.get("glue");
    const { default: init, horizon_worker_entry } = await import(`./pkg/horizon-client.js?v=${hash}`);
    await init({ module_or_path: data.module, memory: data.memory, thread_stack_size: data.stack });
    horizon_worker_entry(data.ptr);
    self.close();
};
