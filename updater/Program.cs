using SunriseUpdater;

var projectRoot = FindProjectRoot();

try
{
    switch (args.ElementAtOrDefault(0))
    {
        case "check":
            var updatesAvailable = await CheckUpdates.RunAsync(projectRoot);
            return updatesAvailable ? 1 : 0;

        case "update":
        {
            var workDir = OptionValue(args, "--work-dir")
                ?? Path.Combine(Path.GetTempPath(), "sunrise-rebase");
            await Update.RunAsync(projectRoot, workDir, resume: args.Contains("--continue"));
            return 0;
        }

        case "build":
        {
            var source = OptionValue(args, "--source") ?? Path.Combine(projectRoot, ".build", "engine-src");
            if (!Directory.Exists(source) || !File.Exists(Path.Combine(source, "crates", "horizon-client", "Cargo.toml")))
            {
                Extract(Path.Combine(projectRoot, "engine-src.tar.gz"), source);
            }
            var workDir = OptionValue(args, "--work-dir") ?? Path.Combine(Path.GetTempPath(), "sunrise-build");
            var pkgDir = Path.Combine(workDir, "pkg");
            await Compile.RunAsync(source, Path.Combine(workDir, "target"), pkgDir);
            PublishPage(projectRoot, pkgDir);
            Console.WriteLine("Built. Run `sunrise-updater serve --open` to play.");
            return 0;
        }

        case "rebrand":
        {
            var source = OptionValue(args, "--source")
                ?? throw new ArgumentException("rebrand needs --source \"path/to/a/horizon-named/worktree\"");
            return RebrandTree.Run(source, OptionValue(args, "--commit"));
        }

        case "bake":
        {
            var resources = OptionValue(args, "--resources")
                ?? throw new ArgumentException("bake needs --resources \"path\\to\\.local\\horizon-client\\26.3\"");
            Resources.Bundle(resources, Path.Combine(projectRoot, "dist", "fs"));
            var stateDir = Path.Combine(projectRoot, ".build");
            Directory.CreateDirectory(stateDir);
            File.WriteAllText(Path.Combine(stateDir, "resources.json"),
                System.Text.Json.JsonSerializer.Serialize(Path.GetFullPath(resources)));
            return 0;
        }

        case "serve":
        {
            var port = int.TryParse(OptionValue(args, "--port"), out var p) ? p : 8263;
            await Serve.RunAsync(projectRoot, port, args.Contains("--open"));
            return 0;
        }

        default:
            Console.WriteLine("""
                sunrise-updater: builder, updater and resource baker for the browser build.

                Commands:
                  check                         Is a newer web_port commit or Sunrise Nightly available.
                  update [--work-dir DIR]        Rebase our web patches onto current Sunrise main as far
                                                  as it goes automatically; stops and reports the first
                                                  commit that needs a human.
                  update --continue [--work-dir DIR]
                                                  Resume a rebase after resolving one commit's conflict
                                                  markers and committing by hand.
                  bake --resources PATH          Pack your prepared 26.3 resources into dist/fs.
                  build [--source DIR]           Compile the engine (unpacks engine-src.tar.gz by default).
                  serve [--port N] [--open]      Run the local dev server.
                """);
            return args.Length == 0 ? 0 : 2;
    }
}
catch (Exception e)
{
    Console.Error.WriteLine($"error: {e.Message}");
    return 1;
}

static string? OptionValue(string[] args, string name)
{
    var index = Array.IndexOf(args, name);
    return index >= 0 && index + 1 < args.Length ? args[index + 1] : null;
}

static string FindProjectRoot()
{
    var dir = new DirectoryInfo(AppContext.BaseDirectory);
    while (dir is not null && !File.Exists(Path.Combine(dir.FullName, "sources.json"))) dir = dir.Parent;
    return dir?.FullName ?? throw new InvalidOperationException("Could not find sources.json above " + AppContext.BaseDirectory);
}

static void Extract(string archive, string destination)
{
    Directory.CreateDirectory(destination);
    using var fileStream = File.OpenRead(archive);
    using var gzip = new System.IO.Compression.GZipStream(fileStream, System.IO.Compression.CompressionMode.Decompress);
    System.Formats.Tar.TarFile.ExtractToDirectory(gzip, destination, overwriteFiles: true);
}

static void PublishPage(string projectRoot, string pkgDir)
{
    var dist = Path.Combine(projectRoot, "dist");
    Directory.CreateDirectory(dist);
    CopyDirectory(pkgDir, Path.Combine(dist, "pkg"));

    // The glue imports its inline-js snippets by content hash too, so a cache holding an
    // older snippet can't pair it with this build's module (matches web/build.sh).
    var glue = Path.Combine(dist, "pkg", "horizon-client.js");
    var glueText = File.ReadAllText(glue);
    glueText = System.Text.RegularExpressions.Regex.Replace(glueText,
        @"(\bfrom\s*)(['""])(\./snippets/[^'""?]+\.js)\2",
        m =>
        {
            var snippetPath = Path.Combine(Path.GetDirectoryName(glue)!, m.Groups[3].Value);
            var hash = Convert.ToHexStringLower(System.Security.Cryptography.SHA256.HashData(File.ReadAllBytes(snippetPath)))[..16];
            return $"{m.Groups[1].Value}{m.Groups[2].Value}{m.Groups[3].Value}?v={hash}{m.Groups[2].Value}";
        });
    File.WriteAllText(glue, glueText);

    foreach (var name in new[] { "index.html", "main.js", "worker.js", "sw.js", "audio.js", "servers.json" })
        File.Copy(Path.Combine(projectRoot, "page", name), Path.Combine(dist, name), overwrite: true);

    var hashes = new[] { "main.js", "worker.js", "pkg/horizon-client.js", "pkg/horizon-client_bg.wasm", "fs/boot.tar.gz", "fs/manifest.txt" }
        .ToDictionary(name => name, name => Convert.ToHexStringLower(
            System.Security.Cryptography.SHA256.HashData(File.ReadAllBytes(Path.Combine(dist, name.Replace('/', Path.DirectorySeparatorChar))))
        )[..16]);
    var json = System.Text.Json.JsonSerializer.Serialize(hashes, new System.Text.Json.JsonSerializerOptions { WriteIndented = true });
    var temp = Path.Combine(dist, "build.json.tmp");
    File.WriteAllText(temp, json + "\n");
    File.Move(temp, Path.Combine(dist, "build.json"), overwrite: true);
}

static void CopyDirectory(string source, string destination)
{
    Directory.CreateDirectory(destination);
    foreach (var file in Directory.GetFiles(source, "*", SearchOption.AllDirectories))
    {
        var relative = Path.GetRelativePath(source, file);
        var target = Path.Combine(destination, relative);
        Directory.CreateDirectory(Path.GetDirectoryName(target)!);
        File.Copy(file, target, overwrite: true);
    }
}
