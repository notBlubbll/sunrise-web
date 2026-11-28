using System.Text.Json;

namespace SunriseUpdater;

public sealed record ShaEntry(string Sha, string Subject);

/// Persisted alongside a rebase work-dir's worktree so `update --continue` can
/// pick back up after a human resolves one commit's conflict markers by hand,
/// without re-fetching or re-deriving the commit range (which could shift if
/// either remote moved between runs).
public sealed record RebaseState(string MergeBaseSha, string WebHeadSha, string SunriseSha, List<ShaEntry> Commits, int NextIndex)
{
    public static RebaseState Load(string path) =>
        JsonSerializer.Deserialize<RebaseState>(File.ReadAllText(path))
        ?? throw new InvalidOperationException($"{path}: could not parse rebase state");

    public static void Save(string path, RebaseState state) =>
        File.WriteAllText(path, JsonSerializer.Serialize(state, new JsonSerializerOptions { WriteIndented = true }));

    public static void UpdateNextIndex(string path, int nextIndex)
    {
        var state = Load(path);
        Save(path, state with { NextIndex = nextIndex });
    }
}
