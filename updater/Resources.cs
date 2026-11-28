using System.Formats.Tar;
using System.IO.Compression;
using System.Security.Cryptography;
using System.Text.Json;

namespace SunriseUpdater;

/// Ports tools/resources.py: packs the player's own prepared 26.3 resources
/// (never redistributed; read from their local install) into dist/fs for the
/// browser build to fetch. See bundle()'s boot/lazy/pack split for why.
public static class Resources
{
    private static readonly HashSet<string> Packs = ["biome-parameters", "worldgen"];

    public static string Digest(string path)
    {
        using var stream = File.OpenRead(path);
        return Convert.ToHexStringLower(SHA256.HashData(stream))[..16];
    }

    private static void PackTar(string outputPath, IReadOnlyList<(string Name, string Path)> files)
    {
        using var fileStream = File.Create(outputPath);
        using var gzip = new GZipStream(fileStream, CompressionLevel.Optimal);
        using var writer = new TarWriter(gzip, TarEntryFormat.Gnu, leaveOpen: true);
        foreach (var (name, path) in files)
            writer.WriteEntry(path, name);
    }

    public static void Bundle(string resourcesDir, string destDir)
    {
        var marker = Path.Combine(resourcesDir, "horizon-resources.json");
        if (!File.Exists(marker) ||
            JsonDocument.Parse(File.ReadAllText(marker)).RootElement.GetProperty("minecraft").GetString() != "26.3")
            throw new InvalidOperationException($"Expected prepared 26.3 resources in {resourcesDir}");

        Directory.CreateDirectory(destDir);
        var boot = new List<(string Name, string Path)>();
        var lazy = new List<(string Name, string Path)>();
        var groups = new Dictionary<string, List<(string Name, string Path)>>();

        var allFiles = Directory.EnumerateFiles(resourcesDir, "*", SearchOption.AllDirectories)
            .Select(path => (Path: path, Name: Path.GetRelativePath(resourcesDir, path).Replace('\\', '/')))
            .OrderBy(f => f.Name, StringComparer.Ordinal);
        foreach (var (path, name) in allFiles)
        {
            var parts = name.Split('/');
            var head = parts[0];
            var suffix = Path.GetExtension(name);
            var isTopLevelDataFile = parts.Length == 1 && (suffix is ".nbt" or ".json" or ".cache" or ".png") && head != "horizon-prepare.json";
            if (head != "assets" && head != "data" && !Packs.Contains(head) && !isTopLevelDataFile)
                continue;

            var item = (name, path);
            if (Packs.Contains(head))
            {
                if (!groups.TryGetValue(head, out var list)) groups[head] = list = [];
                list.Add(item);
            }
            else if ((parts.Length >= 3 && parts[0] == "assets" && parts[1] == "minecraft" && parts[2] == "sounds") ||
                     (parts.Length >= 3 && parts[0] == "assets" && parts[1] == "minecraft" && parts[2] == "lang" &&
                      parts[^1] is not ("en_us.json" or "deprecated.json")) ||
                     head == "horizon-sprites.cache")
            {
                lazy.Add(item);
            }
            else
            {
                boot.Add(item);
            }
        }

        PackTar(Path.Combine(destDir, "boot.tar.gz"), boot);
        var manifest = new List<string>();
        foreach (var (group, files) in groups)
        {
            var archive = Path.Combine(destDir, $"{group}.tar.gz");
            PackTar(archive, files);
            var url = $"../{group}.tar.gz?v={Digest(archive)}";
            manifest.AddRange(files.Select(f => $"{f.Name}\t{new FileInfo(f.Path).Length}\t{url}"));
        }
        // The local dev server (serve.py / sunrise-updater serve) maps only these manifest
        // entries into the player's own installation; it does not publish the launcher
        // directory or saves.
        manifest.AddRange(lazy.Select(f => $"{f.Name}\t{new FileInfo(f.Path).Length}"));
        manifest.Sort(StringComparer.Ordinal);
        File.WriteAllText(Path.Combine(destDir, "manifest.txt"), string.Join('\n', manifest) + "\n");
        Console.WriteLine($"Packed {boot.Count} startup files; indexed {manifest.Count} on-demand files.");
    }
}
