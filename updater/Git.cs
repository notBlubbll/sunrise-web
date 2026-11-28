using System.Diagnostics;
using System.Text;

namespace SunriseUpdater;

public sealed record GitResult(int ExitCode, string StdOut, string StdErr)
{
    public bool Ok => ExitCode == 0;
}

/// Like GitResult, but stdout is kept as raw bytes: used for blob content (`git
/// show rev:path`, `git merge-file -p`) so UTF-8 text is decoded explicitly
/// instead of trusting whatever code page Process picks for console output.
public sealed record GitRawResult(int ExitCode, byte[] StdOut, string StdErr)
{
    public bool Ok => ExitCode == 0;
}

/// Thin wrapper over the git CLI (no LibGit2Sharp dependency; git itself is
/// already required to build this project, so this adds nothing new to install).
public sealed class Git(string? gitDir = null, string? workingDirectory = null)
{
    public async Task<GitResult> RunAsync(params IReadOnlyList<string> args)
    {
        var info = new ProcessStartInfo("git") { UseShellExecute = false, RedirectStandardOutput = true, RedirectStandardError = true };
        if (gitDir is not null) { info.ArgumentList.Add("--git-dir"); info.ArgumentList.Add(gitDir); }
        if (workingDirectory is not null) info.WorkingDirectory = workingDirectory;
        foreach (var arg in args) info.ArgumentList.Add(arg);
        using var process = Process.Start(info)!;
        var stdOutTask = process.StandardOutput.ReadToEndAsync();
        var stdErrTask = process.StandardError.ReadToEndAsync();
        await process.WaitForExitAsync();
        return new GitResult(process.ExitCode, await stdOutTask, await stdErrTask);
    }

    public Git ForWorkingDirectory(string path) => new(gitDir, path);

    /// Same as RunAsync, but for commands whose stdout is file content rather
    /// than human-readable status text (`show`, `merge-file -p`).
    public async Task<GitRawResult> RunRawAsync(params IReadOnlyList<string> args)
    {
        var info = new ProcessStartInfo("git") { UseShellExecute = false, RedirectStandardOutput = true, RedirectStandardError = true };
        if (gitDir is not null) { info.ArgumentList.Add("--git-dir"); info.ArgumentList.Add(gitDir); }
        if (workingDirectory is not null) info.WorkingDirectory = workingDirectory;
        foreach (var arg in args) info.ArgumentList.Add(arg);
        using var process = Process.Start(info)!;
        var stdOutTask = ReadAllBytesAsync(process.StandardOutput.BaseStream);
        var stdErrTask = process.StandardError.ReadToEndAsync();
        await process.WaitForExitAsync();
        return new GitRawResult(process.ExitCode, await stdOutTask, await stdErrTask);
    }

    private static async Task<byte[]> ReadAllBytesAsync(Stream stream)
    {
        using var buffer = new MemoryStream();
        await stream.CopyToAsync(buffer);
        return buffer.ToArray();
    }
}
