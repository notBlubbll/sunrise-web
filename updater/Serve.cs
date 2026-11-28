using System.Net;

namespace SunriseUpdater;

/// Ports serve.py: a loopback server with the COOP/COEP headers the game's
/// shared-memory threads need, that maps only the manifest's on-demand
/// resource paths into the player's own prepared-resources folder.
public static class Serve
{
    public static async Task RunAsync(string projectRoot, int port, bool open)
    {
        var dist = Path.Combine(projectRoot, "dist");
        if (!File.Exists(Path.Combine(dist, "build.json")))
            throw new InvalidOperationException("Game not built yet. Run `sunrise-updater build` first.");

        var resourcesStatePath = Path.Combine(projectRoot, ".build", "resources.json");
        if (!File.Exists(resourcesStatePath))
            throw new InvalidOperationException("Local resources are not configured. Run `sunrise-updater bake --resources PATH` first.");
        var resources = System.Text.Json.JsonSerializer.Deserialize<string>(File.ReadAllText(resourcesStatePath))!;
        if (!File.Exists(Path.Combine(resources, "horizon-resources.json")))
            throw new InvalidOperationException($"Prepared resources moved: {resources}. Run bake again with the new path.");

        var lazy = File.ReadAllLines(Path.Combine(dist, "fs", "manifest.txt"))
            .Select(line => line.Split('\t')[0])
            .Where(name => !Path.IsPathRooted(name) && !name.Contains("..") && !name.Contains(':') && !name.Contains('\\'))
            .ToHashSet(StringComparer.Ordinal);

        using var listener = new HttpListener();
        var prefix = $"http://127.0.0.1:{port}/";
        listener.Prefixes.Add(prefix);
        listener.Start();
        Console.WriteLine($"Sunrise browser build: {prefix}");
        if (open) OpenBrowser(prefix);

        while (listener.IsListening)
        {
            HttpListenerContext context;
            try { context = await listener.GetContextAsync(); }
            catch (HttpListenerException) { break; }
            catch (ObjectDisposedException) { break; }
            _ = Task.Run(() => HandleAsync(context, dist, resources, lazy));
        }
    }

    private static async Task HandleAsync(HttpListenerContext context, string dist, string resources, HashSet<string> lazy)
    {
        var response = context.Response;
        response.Headers["Cross-Origin-Opener-Policy"] = "same-origin";
        response.Headers["Cross-Origin-Embedder-Policy"] = "require-corp";
        response.Headers["Cache-Control"] = "no-cache";
        try
        {
            if (context.Request.HttpMethod != "GET")
            {
                response.StatusCode = 405;
                return;
            }
            var requestPath = Uri.UnescapeDataString(context.Request.Url!.AbsolutePath);
            string? filePath = null;
            if (requestPath.StartsWith("/fs/res/", StringComparison.Ordinal))
            {
                var name = requestPath["/fs/res/".Length..];
                if (lazy.Contains(name))
                {
                    var candidate = Path.GetFullPath(Path.Combine(resources, name));
                    if (candidate.StartsWith(Path.GetFullPath(resources), StringComparison.Ordinal)) filePath = candidate;
                }
            }
            else
            {
                var relative = requestPath == "/" ? "index.html" : requestPath.TrimStart('/');
                var candidate = Path.GetFullPath(Path.Combine(dist, relative));
                if (candidate.StartsWith(Path.GetFullPath(dist), StringComparison.Ordinal) && File.Exists(candidate))
                    filePath = candidate;
            }
            if (filePath is null || !File.Exists(filePath) || Directory.Exists(filePath))
            {
                response.StatusCode = 404;
                return;
            }
            response.ContentType = ContentType(filePath);
            await using var fileStream = File.OpenRead(filePath);
            response.ContentLength64 = fileStream.Length;
            await fileStream.CopyToAsync(response.OutputStream);
        }
        catch (Exception e)
        {
            Console.Error.WriteLine($"[serve] {context.Request.Url}: {e.Message}");
            try { response.StatusCode = 500; } catch { /* headers may already be sent */ }
        }
        finally
        {
            response.Close();
        }
    }

    private static string ContentType(string path) => Path.GetExtension(path).ToLowerInvariant() switch
    {
        ".wasm" => "application/wasm",
        ".js" => "text/javascript",
        ".json" => "application/json",
        ".html" => "text/html",
        ".ogg" => "audio/ogg",
        ".png" => "image/png",
        ".gz" => "application/gzip",
        _ => "application/octet-stream",
    };

    private static void OpenBrowser(string url)
    {
        try { System.Diagnostics.Process.Start(new System.Diagnostics.ProcessStartInfo(url) { UseShellExecute = true }); }
        catch (Exception e) { Console.Error.WriteLine($"Could not open a browser automatically: {e.Message}"); }
    }
}
