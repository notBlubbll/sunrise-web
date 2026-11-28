using System.Text.Json;
using System.Text.Json.Serialization;

namespace SunriseUpdater;

public sealed record PinnedSource(string Description, string Repo, string Branch, string PinnedCommit, string? PinnedDate);

public sealed class SourcesManifest
{
    public required PinnedSource WebPort { get; init; }
    public required PinnedSource Sunrise { get; init; }
    public required string MergeBase { get; init; }

    public static SourcesManifest Load(string projectRoot)
    {
        var path = Path.Combine(projectRoot, "sources.json");
        using var document = JsonDocument.Parse(File.ReadAllText(path));
        var root = document.RootElement;
        return new SourcesManifest
        {
            WebPort = ReadSource(root.GetProperty("web_port")),
            Sunrise = ReadSource(root.GetProperty("sunrise")),
            MergeBase = root.GetProperty("merge_base").GetProperty("commit").GetString()!,
        };
    }

    private static PinnedSource ReadSource(JsonElement element) => new(
        element.GetProperty("description").GetString()!,
        element.GetProperty("repo").GetString()!,
        element.GetProperty("branch").GetString()!,
        element.GetProperty("pinned_commit").GetString()!,
        element.TryGetProperty("pinned_date", out var date) ? date.GetString() : null);
}
