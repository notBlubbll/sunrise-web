namespace SunriseUpdater;

/// A C# port of tools/check_updates.py: not an auto-updater by itself, just
/// "is it worth running `update`". See Update.cs for the part that actually
/// moves anything.
public static class CheckUpdates
{
    public static async Task<bool> RunAsync(string projectRoot)
    {
        var sources = SourcesManifest.Load(projectRoot);
        using var hub = new GitHub();

        var webHead = await hub.BranchHeadAsync(sources.WebPort.Repo, sources.WebPort.Branch);
        var webMoved = webHead.Sha != sources.WebPort.PinnedCommit;
        Console.WriteLine($"web_port ({sources.WebPort.Repo}@{sources.WebPort.Branch}): " +
            (webMoved
                ? $"NEW commit available: {webHead.Sha[..12]} ({webHead.Date:yyyy-MM-dd}) {webHead.Message}"
                : "unchanged since pin"));
        Console.WriteLine("  Only source of browser/WASM support; a new commit here is the one worth reading first.");

        var sunriseHead = await hub.BranchHeadAsync(sources.Sunrise.Repo, sources.Sunrise.Branch);
        var compare = await hub.CompareAsync(sources.Sunrise.Repo, sources.Sunrise.PinnedCommit, sunriseHead.Sha);
        var nightly = await hub.LatestNightlyAsync(sources.Sunrise.Repo);
        Console.WriteLine($"sunrise ({sources.Sunrise.Repo}@{sources.Sunrise.Branch}): {compare.AheadBy} commits ahead of the pin ({sources.Sunrise.PinnedDate})");
        Console.WriteLine($"  Latest Nightly release: {(nightly is null ? "none found" : $"{nightly.Tag} ({nightly.PublishedAt:yyyy-MM-dd})")}");
        if (compare.AheadBy > 1000)
        {
            Console.WriteLine("  This is a large gap. Run `sunrise-updater update` to see how far an automated");
            Console.WriteLine("  rebase of our web patches gets before it needs a human to resolve a conflict.");
        }
        return webMoved || compare.AheadBy > 0;
    }
}
