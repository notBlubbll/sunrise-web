using System.Text.RegularExpressions;

namespace SunriseUpdater;

/// Rewrites one `git format-patch` file from horizon-* naming to sunrise-*
/// naming with Rebrand's rules, so it can be offered to `git am` against a
/// current sunrise-org/sunrise checkout. Only rewrites diff headers and
/// +/-/context content lines; leaves hunk headers, commit metadata and
/// `index <sha>..<sha>` lines untouched (git tolerates a stale index line and
/// falls back from its --3way attempt to plain context matching).
public static partial class PatchRebrander
{
    // `diff --git a/X b/Y` carries two paths on one line (X and Y are identical unless this
    // is a rename, which also gets explicit `rename from`/`rename to` lines); every other
    // path-bearing line carries just one.
    [GeneratedRegex(@"^diff --git a/(\S+) b/(\S+)$")]
    private static partial Regex DiffGitLine();

    [GeneratedRegex(@"^(--- a/|\+\+\+ b/|rename from |rename to )(\S+)(.*)$")]
    private static partial Regex PathLine();

    [GeneratedRegex(@"^([+\- ])(.*)$")]
    private static partial Regex HunkContent();

    public static string Convert(string patchText)
    {
        var output = new System.Text.StringBuilder(patchText.Length);
        bool isRust = false, skipPackage = false, inHunk = false;
        foreach (var rawLine in SplitKeepingNewlines(patchText))
        {
            var hasNewline = rawLine.EndsWith('\n');
            var line = hasNewline ? rawLine[..^1] : rawLine;
            var diffGitMatch = DiffGitLine().Match(line);
            if (diffGitMatch.Success)
            {
                var newA = Rebrand.ConvertPath(diffGitMatch.Groups[1].Value);
                var newB = Rebrand.ConvertPath(diffGitMatch.Groups[2].Value);
                isRust = newB.EndsWith(".rs", StringComparison.Ordinal);
                skipPackage = Rebrand.IsPackageSkipped(diffGitMatch.Groups[2].Value);
                output.Append("diff --git a/").Append(newA).Append(" b/").Append(newB);
                if (hasNewline) output.Append('\n');
                inHunk = false;
                continue;
            }
            var pathMatch = PathLine().Match(line);
            if (pathMatch.Success)
            {
                var prefix = pathMatch.Groups[1].Value;
                var path = pathMatch.Groups[2].Value;
                var rest = pathMatch.Groups[3].Value;
                var newPath = Rebrand.ConvertPath(path);
                isRust = newPath.EndsWith(".rs", StringComparison.Ordinal);
                skipPackage = Rebrand.IsPackageSkipped(path);
                output.Append(prefix).Append(newPath).Append(rest);
                if (hasNewline) output.Append('\n');
                inHunk = false;
                continue;
            }
            if (line.StartsWith("@@", StringComparison.Ordinal))
            {
                inHunk = true;
                output.Append(rawLine);
                continue;
            }
            var contentMatch = inHunk ? HunkContent().Match(line) : null;
            if (contentMatch is { Success: true })
            {
                var marker = contentMatch.Groups[1].Value;
                var content = contentMatch.Groups[2].Value;
                var converted = Rebrand.ConvertLine(content);
                if (isRust) converted = Rebrand.ConvertRust(converted);
                if (!skipPackage) converted = Rebrand.PackageExtensions(converted);
                output.Append(marker).Append(converted);
                if (hasNewline) output.Append('\n');
                continue;
            }
            output.Append(rawLine);
        }
        return output.ToString();
    }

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
}
