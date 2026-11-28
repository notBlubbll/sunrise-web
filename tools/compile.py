"""Compile the game and its thread-capable Rust standard library for WebGPU."""

import os
from pathlib import Path
import subprocess
import sys


TOOLCHAIN = "nightly-2026-10-14"
TARGET = "wasm32-unknown-unknown"
FLAGS = [
    '--cfg getrandom_backend="wasm_js"',
    "-C target-feature=+atomics,+bulk-memory,+mutable-globals,+simd128",
    "-C link-arg=--shared-memory", "-C link-arg=--import-memory",
    "-C link-arg=--max-memory=4294967296", "-C link-arg=-zstack-size=8388608",
    *(f"-C link-arg=--export={name}" for name in (
        "__wasm_init_tls", "__tls_size", "__tls_align", "__tls_base",
    )),
]


def compile_game(source, target_dir, pkg):
    env = dict(os.environ, CARGO_TARGET_DIR=str(target_dir), CARGO_INCREMENTAL="0",
               CARGO_TARGET_WASM32_UNKNOWN_UNKNOWN_RUSTFLAGS=" ".join(FLAGS),
               CARGO_PROFILE_FAST_DEBUG="0", CARGO_PROFILE_FAST_LTO="off")
    if os.name == "nt" and not os.environ.get("VCToolsInstallDir"):
        # Cargo also links host build scripts. Git for Windows ships an unrelated link.exe.
        finder = Path(os.environ["ProgramFiles(x86)"]) / "Microsoft Visual Studio/Installer/vswhere.exe"
        install = subprocess.check_output([str(finder), "-latest", "-prerelease", "-products", "*",
            "-requires", "Microsoft.VisualStudio.Component.VC.Tools.x86.x64", "-property", "installationPath"],
            text=True).strip()
        dev = Path(install) / "Common7/Tools/VsDevCmd.bat"
        if not install or not dev.is_file():
            raise SystemExit("Install Visual Studio C++ Build Tools and the Windows SDK.")
        command = f'cmd.exe /d /u /c call "{dev}" -no_logo -arch=x64 -host_arch=x64 >nul && set'
        values = subprocess.check_output(command, env=env, cwd=source).decode("utf-16le").splitlines()
        for line in values:
            key, sep, value = line.partition("=")
            if key and sep:
                env[key.upper()] = value
    subprocess.run([
        "cargo", f"+{TOOLCHAIN}", "-Z", "build-std=std,panic_abort", "build", "--locked",
        "--target", TARGET, "--profile", "fast", "-p", "horizon-client", "--bin", "horizon-client",
        "--no-default-features", "--features", "audio,controllers",
    ], cwd=source, env=env, check=True)
    pkg.mkdir(parents=True, exist_ok=True)
    subprocess.run([
        "wasm-bindgen", "--target", "web", "--no-typescript", "--remove-name-section",
        "--out-dir", str(pkg), str(target_dir / TARGET / "fast" / "horizon-client.wasm"),
    ], check=True)


if __name__ == "__main__":
    compile_game(*(Path(p).absolute() for p in sys.argv[1:]))
