using System.Diagnostics;

namespace SunriseUpdater;

/// Ports tools/compile.py: compiles the game and wasm-bindgen's glue for the
/// browser, including the Windows MSVC environment bootstrap a cargo build
/// needs for its host build scripts (link.exe, kernel32.lib and friends;
/// Git for Windows ships an unrelated link.exe that must not win on PATH).
public static class Compile
{
    private const string Toolchain = "nightly-2026-10-14";
    private const string Target = "wasm32-unknown-unknown";

    private static readonly string[] Flags =
    [
        "--cfg getrandom_backend=\"wasm_js\"",
        "-C target-feature=+atomics,+bulk-memory,+mutable-globals,+simd128",
        "-C link-arg=--shared-memory", "-C link-arg=--import-memory",
        "-C link-arg=--max-memory=4294967296", "-C link-arg=-zstack-size=8388608",
        "-C link-arg=--export=__wasm_init_tls", "-C link-arg=--export=__tls_size",
        "-C link-arg=--export=__tls_align", "-C link-arg=--export=__tls_base",
    ];

    public static async Task RunAsync(string source, string targetDir, string pkgDir)
    {
        var env = new Dictionary<string, string?>
        {
            ["CARGO_TARGET_DIR"] = targetDir,
            ["CARGO_INCREMENTAL"] = "0",
            ["CARGO_TARGET_WASM32_UNKNOWN_UNKNOWN_RUSTFLAGS"] = string.Join(' ', Flags),
            ["CARGO_PROFILE_FAST_DEBUG"] = "0",
            ["CARGO_PROFILE_FAST_LTO"] = "off",
        };
        if (OperatingSystem.IsWindows() && Environment.GetEnvironmentVariable("VCToolsInstallDir") is null)
            await AddMsvcEnvironmentAsync(source, env);

        await RunAsync("cargo", [
            $"+{Toolchain}", "-Z", "build-std=std,panic_abort", "build", "--locked",
            "--target", Target, "--profile", "fast", "-p", "horizon-client", "--bin", "horizon-client",
            "--no-default-features", "--features", "audio,controllers",
        ], source, env);

        Directory.CreateDirectory(pkgDir);
        var wasmPath = Path.Combine(targetDir, Target, "fast", "horizon-client.wasm");
        await RunAsync("wasm-bindgen", [
            "--target", "web", "--no-typescript", "--remove-name-section", "--out-dir", pkgDir, wasmPath,
        ], source, env: null);
    }

    private static async Task AddMsvcEnvironmentAsync(string workingDirectory, Dictionary<string, string?> env)
    {
        var programFilesX86 = Environment.GetEnvironmentVariable("ProgramFiles(x86)")
            ?? throw new InvalidOperationException("ProgramFiles(x86) is not set; are you on Windows?");
        var vswhere = Path.Combine(programFilesX86, "Microsoft Visual Studio", "Installer", "vswhere.exe");
        var installPath = (await CaptureAsync(vswhere, [
            "-latest", "-prerelease", "-products", "*",
            "-requires", "Microsoft.VisualStudio.Component.VC.Tools.x86.x64",
            "-property", "installationPath",
        ])).Trim();
        var devCmd = Path.Combine(installPath, "Common7", "Tools", "VsDevCmd.bat");
        if (installPath.Length == 0 || !File.Exists(devCmd))
            throw new InvalidOperationException("Install Visual Studio's \"Desktop development with C++\" workload and the Windows SDK.");

        var dump = await CaptureAsync("cmd.exe", [
            "/d", "/u", "/c", "call", $"\"{devCmd}\"", "-no_logo", "-arch=x64", "-host_arch=x64", ">nul", "&&", "set",
        ], workingDirectory, Encoding: System.Text.Encoding.Unicode);
        foreach (var line in dump.Split('\n'))
        {
            var separator = line.IndexOf('=');
            if (separator <= 0) continue;
            env[line[..separator].ToUpperInvariant()] = line[(separator + 1)..].TrimEnd('\r');
        }
    }

    private static async Task<string> CaptureAsync(string file, IReadOnlyList<string> args, string? workingDirectory = null,
        System.Text.Encoding? Encoding = null)
    {
        var info = new ProcessStartInfo(file) { RedirectStandardOutput = true, UseShellExecute = false };
        if (workingDirectory is not null) info.WorkingDirectory = workingDirectory;
        if (Encoding is not null) info.StandardOutputEncoding = Encoding;
        foreach (var arg in args) info.ArgumentList.Add(arg);
        using var process = Process.Start(info) ?? throw new InvalidOperationException($"could not start {file}");
        var output = await process.StandardOutput.ReadToEndAsync();
        await process.WaitForExitAsync();
        if (process.ExitCode != 0) throw new InvalidOperationException($"{file} exited {process.ExitCode}");
        return output;
    }

    private static async Task RunAsync(string file, IReadOnlyList<string> args, string workingDirectory, Dictionary<string, string?>? env)
    {
        var info = new ProcessStartInfo(file) { WorkingDirectory = workingDirectory, UseShellExecute = false };
        foreach (var arg in args) info.ArgumentList.Add(arg);
        if (env is not null) foreach (var (key, value) in env) info.Environment[key] = value;
        Console.WriteLine($"$ {file} {string.Join(' ', args)}");
        using var process = Process.Start(info) ?? throw new InvalidOperationException($"could not start {file}");
        await process.WaitForExitAsync();
        if (process.ExitCode != 0) throw new InvalidOperationException($"{file} exited {process.ExitCode}");
    }
}
