using System.Diagnostics;
using System.Runtime.InteropServices;

namespace SunriseUpdater;

/// Rewrites a whole source tree from horizon-* naming to sunrise-* naming
/// with Rebrand's rules (the same ones PatchRebrander applies to a patch), so
/// a horizon-web checkout can be merged onto today's sunrise-org/sunrise
/// tree. Paths are renamed with `git mv` and file contents rewritten line by
/// line (Rust files also get the hex-escaped identifier spellings Rebrand
/// knows about); binary files keep their bytes.
///
/// Run on a git worktree that holds nothing you can't afford to rewrite:
///     sunrise-updater rebrand --source "path/to/worktree" [--commit MESSAGE]
public static class RebrandTree
{
    public static int Run(string source, string? commitMessage)
    {
        var root = Path.GetFullPath(source);
        if (!Directory.Exists(root)) throw new DirectoryNotFoundException(root);
        var git = new Git(workingDirectory: root);
        var tracked = git.RunAsync("ls-files", "-z").GetAwaiter().GetResult();
        if (!tracked.Ok) throw new InvalidOperationException($"git ls-files failed: {tracked.StdErr}");
        var files = tracked.StdOut.Split('\0', StringSplitOptions.RemoveEmptyEntries | StringSplitOptions.TrimEntries);
        var moved = 0;
        var rewritten = 0;
        foreach (var file in files)
        {
            var path = Path.Combine(root, file.Replace('/', Path.DirectorySeparatorChar));
            if (!File.Exists(path)) continue;
            var info = new FileInfo(path);
            if (info.Length == 0) continue;
            // Binary files (fonts, pictures, wasm) keep their bytes; only the path moves.
            var isBinary = Binary(info);
            if (!isBinary)
            {
                var text = File.ReadAllText(path);
                var isRust = file.EndsWith(".rs", StringComparison.Ordinal);
                var converted = ConvertText(text, isRust);
                if (converted != text)
                {
                    File.WriteAllText(path, converted);
                    rewritten++;
                }
            }
            var newFile = Rebrand.ConvertPath(file);
            if (newFile != file)
            {
                var newPath = Path.Combine(root, newFile.Replace('/', Path.DirectorySeparatorChar));
                Directory.CreateDirectory(Path.GetDirectoryName(newPath)!);
                var mv = git.RunAsync("mv", file, newFile).GetAwaiter().GetResult();
                if (!mv.Ok) throw new InvalidOperationException($"git mv {file} -> {newFile} failed: {mv.StdErr}");
                moved++;
            }
        }
        Console.WriteLine($"rebranded {rewritten} file(s), moved {moved} path(s)");
        if (commitMessage is not null)
        {
            var add = git.RunAsync("add", "-A").GetAwaiter().GetResult();
            if (!add.Ok) throw new InvalidOperationException($"git add failed: {add.StdErr}");
            var commit = git.RunAsync("commit", "-m", commitMessage).GetAwaiter().GetResult();
            if (!commit.Ok) throw new InvalidOperationException($"git commit failed: {commit.StdErr}");
            Console.WriteLine($"committed: {commitMessage}");
        }
        return 0;
    }

    private static string ConvertText(string text, bool isRust)
    {
        var builder = new System.Text.StringBuilder(text.Length);
        foreach (var raw in SplitKeepingNewlines(text))
        {
            var hasNewline = raw.EndsWith('\n');
            var line = hasNewest(raw);
            var converted = Rebrand.ConvertLine(line);
            if (isRust) converted = Rebrand.ConvertRust(converted);
            builder.Append(converted);
            if (hasNewline) builder.Append('\n');
        }
        return builder.ToString();
    }

    private static string hasNewest(string raw) => raw.EndsWith('\n') ? raw[..^1] : raw;

    private static IEnumerable<string> SplitKeepingNewlines(string text)
    {
        var start = 0;
        for (var i = 0; i < text.Length; i++)
        {
            if (text[i] != '\n') continue;
            yield return text[start..(i + 1)];
            start = i + 1;
        }
        if (start < text.Length) yield return text[start..];
    }

    // A file is binary when a NUL byte sits in its first 8 KB, like git's own guess.
    private static bool Binary(FileInfo info)
    {
        using var stream = info.OpenRead();
        var buffer = new byte[Math.Min(8192, (int)info.Length)];
        var read = stream.ReadAtLeast(buffer, buffer.Length);
        return ((ReadOnlySpan<byte>)buffer.AsSpan(0, read)).IndexOf((byte)0) >= 0;
    }
}