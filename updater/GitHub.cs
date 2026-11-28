using System.Net.Http.Headers;
using System.Text.Json;

namespace SunriseUpdater;

/// Minimal read-only GitHub REST client. Unauthenticated calls are capped at 60/hour;
/// set the GITHUB_TOKEN environment variable for the usual 5000/hour.
public sealed class GitHub : IDisposable
{
    private readonly HttpClient _http = new() { BaseAddress = new Uri("https://api.github.com") };

    public GitHub()
    {
        _http.DefaultRequestHeaders.UserAgent.Add(new ProductInfoHeaderValue("sunrise-web-updater", "1.0"));
        _http.DefaultRequestHeaders.Accept.Add(new MediaTypeWithQualityHeaderValue("application/vnd.github+json"));
        var token = Environment.GetEnvironmentVariable("GITHUB_TOKEN");
        if (!string.IsNullOrEmpty(token))
            _http.DefaultRequestHeaders.Authorization = new AuthenticationHeaderValue("Bearer", token);
    }

    public async Task<JsonElement> GetAsync(string path)
    {
        using var response = await _http.GetAsync(path);
        var body = await response.Content.ReadAsStringAsync();
        if (!response.IsSuccessStatusCode)
            throw new InvalidOperationException($"GET {path} -> {(int)response.StatusCode}: {body}");
        return JsonDocument.Parse(body).RootElement.Clone();
    }

    public record BranchHead(string Sha, DateTimeOffset Date, string Message);

    public async Task<BranchHead> BranchHeadAsync(string repo, string branch)
    {
        var commit = (await GetAsync($"/repos/{repo}/branches/{branch}")).GetProperty("commit");
        var inner = commit.GetProperty("commit");
        return new BranchHead(
            commit.GetProperty("sha").GetString()!,
            inner.GetProperty("committer").GetProperty("date").GetDateTimeOffset(),
            inner.GetProperty("message").GetString()!.Split('\n')[0]);
    }

    public record Compare(int AheadBy, int BehindBy, string? MergeBaseSha);

    /// The repo whose endpoint answers the question matters: a repo can resolve a commit
    /// that isn't its own ref's history but is reachable in its underlying object network
    /// (as horizon-web's is with sunrise-org/sunrise's, despite being separate repos).
    public async Task<Compare> CompareAsync(string repo, string @base, string head)
    {
        var result = await GetAsync($"/repos/{repo}/compare/{@base}...{head}");
        return new Compare(
            result.GetProperty("ahead_by").GetInt32(),
            result.GetProperty("behind_by").GetInt32(),
            result.TryGetProperty("merge_base_commit", out var mergeBase) ? mergeBase.GetProperty("sha").GetString() : null);
    }

    public async Task<DateTimeOffset> CommitDateAsync(string repo, string sha)
    {
        var commit = (await GetAsync($"/repos/{repo}/commits/{sha}")).GetProperty("commit");
        return commit.GetProperty("committer").GetProperty("date").GetDateTimeOffset();
    }

    public record Release(string Tag, DateTimeOffset PublishedAt);

    public async Task<Release?> LatestNightlyAsync(string repo)
    {
        var releases = await GetAsync($"/repos/{repo}/releases?per_page=100");
        Release? newest = null;
        foreach (var release in releases.EnumerateArray())
        {
            var tag = release.GetProperty("tag_name").GetString()!;
            if (!tag.StartsWith("nightly", StringComparison.Ordinal)) continue;
            var published = release.GetProperty("published_at").GetDateTimeOffset();
            if (newest is null || published > newest.PublishedAt) newest = new Release(tag, published);
        }
        return newest;
    }

    public void Dispose() => _http.Dispose();
}
