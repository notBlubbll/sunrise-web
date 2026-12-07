/* tslint:disable */
/* eslint-disable */

/**
 * Lists files under `root` to fetch from `base` when first read (one
 * `path<TAB>length` per line).
 */
export function horizon_install_manifest(root: string, base: string, manifest: string): void;

/**
 * A folder the page kept in the browser's storage.
 */
export function horizon_install_saved_dir(path: string): void;

/**
 * A file the page kept in the browser's storage, back in the virtual
 * filesystem before the game starts (`modified` in ms since 1970).
 */
export function horizon_install_saved_file(path: string, data: Uint8Array, modified: number): void;

/**
 * Adds the files of a tar archive under `root` in the virtual filesystem.
 */
export function horizon_install_tar(root: string, tar: Uint8Array): number;

/**
 * Starts the game registered by [`on_start`] with these arguments (what
 * native takes on its command line).
 */
export function horizon_start(args: string[]): void;

/**
 * The game's last [`set_status`], from the page's console or a script.
 */
export function horizon_status(): string;

/**
 * The player's files changed since the last call, for the page to save:
 * `[path, "file", bytes]`, `[path, "dir" | "cleardir"]` (emptied first) or
 * `[path, "gone"]`, parents before children.
 */
export function horizon_take_changes(): Array<any>;

/**
 * Run by `worker.js` once the module is instantiated on the shared memory.
 */
export function horizon_worker_entry(ptr: number): void;

export type InitInput = RequestInfo | URL | Response | BufferSource | WebAssembly.Module;

export interface InitOutput {
    readonly main: (a: number, b: number) => number;
    readonly horizon_install_manifest: (a: number, b: number, c: number, d: number, e: number, f: number) => void;
    readonly horizon_install_saved_dir: (a: number, b: number) => void;
    readonly horizon_install_saved_file: (a: number, b: number, c: number, d: number, e: number) => void;
    readonly horizon_install_tar: (a: number, b: number, c: number, d: number) => [number, number, number];
    readonly horizon_start: (a: number, b: number) => void;
    readonly horizon_status: () => [number, number];
    readonly horizon_take_changes: () => any;
    readonly horizon_worker_entry: (a: number) => void;
    readonly ring_core_0_17_14__bn_mul_mont: (a: number, b: number, c: number, d: number, e: number, f: number) => void;
    readonly wasm_bindgen_5d0ca9421daffcbd___convert__closures_____invoke___u32__u32__wasm_bindgen_5d0ca9421daffcbd___JsValue__alloc_b79b4842c2a92bf8___string__String______true_: (a: number, b: number, c: number, d: number, e: any, f: number, g: number) => void;
    readonly wasm_bindgen_5d0ca9421daffcbd___convert__closures_____invoke___u32__u32__alloc_b79b4842c2a92bf8___string__String__u32__true_: (a: number, b: number, c: number, d: number, e: number, f: number) => number;
    readonly wasm_bindgen_5d0ca9421daffcbd___convert__closures_____invoke___js_sys_d46f540d61288e47___Array__web_sys_efeb0a9631d8a0c1___features__gen_ResizeObserver__ResizeObserver______true_: (a: number, b: number, c: any, d: any) => void;
    readonly wasm_bindgen_5d0ca9421daffcbd___convert__closures_____invoke___js_sys_d46f540d61288e47___Function_fn_wasm_bindgen_5d0ca9421daffcbd___JsValue_____wasm_bindgen_5d0ca9421daffcbd___sys__Undefined___js_sys_d46f540d61288e47___Function_fn_wasm_bindgen_5d0ca9421daffcbd___JsValue_____wasm_bindgen_5d0ca9421daffcbd___sys__Undefined_______true_: (a: number, b: number, c: any, d: any) => void;
    readonly wasm_bindgen_5d0ca9421daffcbd___convert__closures_____invoke___wasm_bindgen_5d0ca9421daffcbd___JsValue__core_557da21147612f1e___result__Result_____wasm_bindgen_5d0ca9421daffcbd___JsError___true_: (a: number, b: number, c: any) => [number, number];
    readonly wasm_bindgen_5d0ca9421daffcbd___convert__closures_____invoke___wasm_bindgen_5d0ca9421daffcbd___sys__JsNullable_wgpu_3560aac1e1e0dec6___backend__webgpu__webgpu_sys__gen_GpuError__GpuError___core_557da21147612f1e___result__Result_____wasm_bindgen_5d0ca9421daffcbd___JsError___true_: (a: number, b: number, c: any) => [number, number];
    readonly wasm_bindgen_5d0ca9421daffcbd___convert__closures_____invoke___wasm_bindgen_5d0ca9421daffcbd___sys__JsNullable_wgpu_3560aac1e1e0dec6___backend__webgpu__webgpu_sys__gen_GpuError__GpuError___core_557da21147612f1e___result__Result_____wasm_bindgen_5d0ca9421daffcbd___JsError___true__23: (a: number, b: number, c: any) => [number, number];
    readonly wasm_bindgen_5d0ca9421daffcbd___convert__closures_____invoke___wasm_bindgen_5d0ca9421daffcbd___sys__JsNullable_wgpu_3560aac1e1e0dec6___backend__webgpu__webgpu_sys__gen_GpuError__GpuError___core_557da21147612f1e___result__Result_____wasm_bindgen_5d0ca9421daffcbd___JsError___true__24: (a: number, b: number, c: any) => [number, number];
    readonly wasm_bindgen_5d0ca9421daffcbd___convert__closures_____invoke___u32__wasm_bindgen_5d0ca9421daffcbd___JsValue__true_: (a: number, b: number, c: number) => any;
    readonly wasm_bindgen_5d0ca9421daffcbd___convert__closures_____invoke___js_sys_d46f540d61288e47___futures__task__wait_async_polyfill__MessageEvent______true_: (a: number, b: number, c: any) => void;
    readonly wasm_bindgen_5d0ca9421daffcbd___convert__closures_____invoke___wasm_bindgen_5d0ca9421daffcbd___JsValue______true_: (a: number, b: number, c: any) => void;
    readonly wasm_bindgen_5d0ca9421daffcbd___convert__closures_____invoke___wasm_bindgen_5d0ca9421daffcbd___JsValue______true__18: (a: number, b: number, c: any) => void;
    readonly wasm_bindgen_5d0ca9421daffcbd___convert__closures_____invoke___wasm_bindgen_5d0ca9421daffcbd___JsValue______true__1_: (a: number, b: number, c: any) => void;
    readonly wasm_bindgen_5d0ca9421daffcbd___convert__closures_____invoke___wasm_bindgen_5d0ca9421daffcbd___JsValue______true__1__14: (a: number, b: number, c: any) => void;
    readonly wasm_bindgen_5d0ca9421daffcbd___convert__closures_____invoke___wasm_bindgen_5d0ca9421daffcbd___JsValue______true__1__15: (a: number, b: number, c: any) => void;
    readonly wasm_bindgen_5d0ca9421daffcbd___convert__closures_____invoke___wasm_bindgen_5d0ca9421daffcbd___JsValue______true__1__16: (a: number, b: number, c: any) => void;
    readonly wasm_bindgen_5d0ca9421daffcbd___convert__closures_____invoke___wasm_bindgen_5d0ca9421daffcbd___JsValue______true__1__19: (a: number, b: number, c: any) => void;
    readonly wasm_bindgen_5d0ca9421daffcbd___convert__closures_____invoke___wasm_bindgen_5d0ca9421daffcbd___JsValue______true__1__20: (a: number, b: number, c: any) => void;
    readonly wasm_bindgen_5d0ca9421daffcbd___convert__closures_____invoke___wasm_bindgen_5d0ca9421daffcbd___JsValue______true__1__21: (a: number, b: number, c: any) => void;
    readonly wasm_bindgen_5d0ca9421daffcbd___convert__closures_____invoke___wasm_bindgen_5d0ca9421daffcbd___JsValue______true__1__22: (a: number, b: number, c: any) => void;
    readonly wasm_bindgen_5d0ca9421daffcbd___convert__closures_____invoke_______true_: (a: number, b: number) => void;
    readonly memory: WebAssembly.Memory;
    readonly __wbindgen_malloc: (a: number, b: number) => number;
    readonly __wbindgen_realloc: (a: number, b: number, c: number, d: number) => number;
    readonly __externref_table_alloc: () => number;
    readonly __wbindgen_externrefs: WebAssembly.Table;
    readonly __wbindgen_exn_store: (a: number) => void;
    readonly __wbindgen_destroy_closure: (a: number, b: number) => void;
    readonly __externref_table_dealloc: (a: number) => void;
    readonly __wbindgen_free: (a: number, b: number, c: number) => void;
    readonly __wbindgen_thread_destroy: (a?: number, b?: number, c?: number) => void;
    readonly __wbindgen_start: (a: number) => void;
}

export type SyncInitInput = BufferSource | WebAssembly.Module;

/**
 * Instantiates the given `module`, which can either be bytes or
 * a precompiled `WebAssembly.Module`.
 *
 * @param {{ module: SyncInitInput, memory?: WebAssembly.Memory, thread_stack_size?: number }} module - Passing `SyncInitInput` directly is deprecated.
 * @param {WebAssembly.Memory} memory - Deprecated.
 *
 * @returns {InitOutput}
 */
export function initSync(module: { module: SyncInitInput, memory?: WebAssembly.Memory, thread_stack_size?: number } | SyncInitInput, memory?: WebAssembly.Memory): InitOutput;

/**
 * If `module_or_path` is {RequestInfo} or {URL}, makes a request and
 * for everything else, calls `WebAssembly.instantiate` directly.
 *
 * @param {{ module_or_path: InitInput | Promise<InitInput>, memory?: WebAssembly.Memory, thread_stack_size?: number }} module_or_path - Passing `InitInput` directly is deprecated.
 * @param {WebAssembly.Memory} memory - Deprecated.
 *
 * @returns {Promise<InitOutput>}
 */
export default function __wbg_init (module_or_path?: { module_or_path: InitInput | Promise<InitInput>, memory?: WebAssembly.Memory, thread_stack_size?: number } | InitInput | Promise<InitInput>, memory?: WebAssembly.Memory): Promise<InitOutput>;
