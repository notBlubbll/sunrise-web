using System.Text;
using System.Text.RegularExpressions;

namespace SunriseUpdater;

/// A C# port of sunrise-org/sunrise's own tools/rebrand.py (fetched at
/// Update.cs's rebase time so this stays in sync with upstream's rules),
/// adapted to rewrite patch text (diff headers and +/-/context lines) instead
/// of whole files, so a historical horizon-web commit's patch can be replayed
/// against today's sunrise-* tree. See docs/forking semantics in rebrand.py's
/// own comments for why each PROTECT pattern exists; that reasoning isn't
/// duplicated here.
public static partial class Rebrand
{
    private static readonly string[] Protect =
    [
        @"(?:https?://)?(?:www\.)?github\.com/horizon-rust\b[\w./#?=&-]*",
        @"\bhorizon-rust\.github\.io[\w./#-]*",
        @"@?\bhorizon-rust(?:/[\w.-]+)?",
        @"(?:https?://)?(?:www\.)?github\.com/arismoko/horizon[\w./#?=&-]*",
        @"\barismoko/horizon[\w.-]*(?:/(?:issues|pull)/\d+)?(?:#\d+)?",
        @"(?:https?://)?(?:www\.)?github\.com/arismoko/horizon-machine-sample[\w./#?=&-]*",
        @"\barismoko/horizon-machine-sample[\w.-]*",
        @"\b(?:the|The|below|above|at|near|to|over|on|from|toward|towards|under|past|beyond) horizon\b(?![-_:]|\s+(?:client|repo|main|`))",
        @"\bhorizon_height\b|\b[gs]etHorizonHeight\b|\bhorizonHeight\b|\bHorizonHeight\b|\bnear_horizon\b",
        @"target_os\s*=\s*""horizon""",
        @"\bhorizon (?=release\b|native build\b)",
        @"""horizon:biome_region""",
        @"\bhorizon-fork-arismoko[\w/.-]*",
        @"\bdev\.playhorizon\.launcher\b",
        @"(?i:horizon[-_ ]mixin)[\w-]*",
        @"\.horizon-revision\b|\bhorizon_revision\b",
    ];

    private static readonly Regex ProtectRe = new("(?:" + string.Join(")|(?:", Protect) + ")", RegexOptions.Compiled);
    private static readonly Regex Brand = new("horizon(?!tal)", RegexOptions.IgnoreCase | RegexOptions.Compiled);
    private static readonly Regex KeepLine = new(
        "through the rename|Horizon's name, kept|before the Sunrise rename|" +
        "\"playhorizon\\.dev\": \"playsunrise\\.net\"|" +
        "^\\s+\"mods/horizon/src/\", \"mods/horizon-lab/src/\"\\)\\):|" +
        "sunriselab/\" in path or \"/dev/horizonlab/\"",
        RegexOptions.Compiled);
    // Sunrise's package extensions, as a whole word in any spelling (.hmod, "hmod", hmod_path, HMOD; never chmod).
    private static readonly Regex Package = new(@"(?<![A-Za-z0-9])([Hh])(mod|pack|MOD|PACK)(?![A-Za-z0-9])", RegexOptions.Compiled);
    private static readonly Regex PackageSkip = new(@"^roadmap/journal/|^roadmap/roadmap\.json$", RegexOptions.Compiled);

    private static readonly (string Old, string New)[] Spelled = BuildSpelledTable();
    private const string SaltHex = "686f72697a6f6e3a62696f6d655f726567696f6e"; // "horizon:biome_region" as hex, kept as-is like the salt itself.

    private static (string, string)[] BuildSpelledTable()
    {
        var table = new List<(string, string)>
        {
            (string.Join(", ", "horizon".Select(c => $"b'{c}'")), string.Join(", ", "sunrise".Select(c => $"b'{c}'"))),
        };
        foreach (var (oldWord, newWord) in new[] { ("horizon", "sunrise"), ("Horizon", "Sunrise"), ("HORIZON", "SUNRISE") })
        {
            table.Add((HexEscape(oldWord), HexEscape(newWord)));
            table.Add((HexPlain(oldWord), HexPlain(newWord)));
            table.Add((HexPlain(oldWord).ToUpperInvariant(), HexPlain(newWord).ToUpperInvariant()));
        }
        return table.ToArray();
    }

    private static string HexEscape(string word) => string.Concat(Encoding.ASCII.GetBytes(word).Select(b => $"\\x{b:x2}"));
    private static string HexPlain(string word) => Convert.ToHexStringLower(Encoding.ASCII.GetBytes(word));

    private static string Case(Match m)
    {
        var s = m.Value;
        if (s == s.ToUpperInvariant()) return "SUNRISE";
        return char.IsUpper(s[0]) ? "Sunrise" : "sunrise";
    }

    /// Runs `convert` on `text` with every PROTECT match stashed out first, so the
    /// conversion can't touch the real repository names and other exceptions.
    private static string Stashed(string text, Func<string, string> convert)
    {
        var keep = new List<string>();
        var stashedText = ProtectRe.Replace(text, m =>
        {
            keep.Add(m.Value);
            return $"\x00{keep.Count - 1}\x00";
        });
        var converted = convert(stashedText);
        return Regex.Replace(converted, "\x00(\\d+)\x00", m => keep[int.Parse(m.Groups[1].Value)]);
    }

    public static string ConvertLine(string text) => Stashed(text, t =>
    {
        t = Regex.Replace(t, @"\barismoko/horizon(?![\w.-])", "sunrise-org/sunrise");
        t = t.Replace("arismoko.github.io/sunrise", "sunrise-org.github.io/sunrise");
        t = Brand.Replace(t.Replace("playhorizon.dev", "playsunrise.net"), Case);
        t = Regex.Replace(t, @"([Pp]lay[Ss]unrise)\.dev\b", "$1.net");
        return t.Replace("upstream Sunrise", "upstream Horizon").Replace("fork of Sunrise", "fork of Horizon");
    });

    public static string ConvertRust(string text)
    {
        text = text.Replace(SaltHex, "\x03");
        foreach (var (oldText, newText) in Spelled) text = text.Replace(oldText, newText);
        return text.Replace("\x03", SaltHex);
    }

    public static string PackageExtensions(string text) =>
        Package.Replace(text, m => (m.Groups[1].Value == "H" ? "S" : "s") + m.Groups[2].Value);

    public static string ConvertPath(string path)
    {
        if (!PackageSkip.IsMatch(path)) path = PackageExtensions(path);
        var parts = path.Split('/');
        var keepLast = Regex.IsMatch(path, @"(^|/)(LICENSES/[^/]*|[^/]*LICEN[CS]E[^/]*)$");
        return string.Join("/", parts.Select((p, i) =>
            (keepLast && i == parts.Length - 1) || path.StartsWith("LICENSES/") ? p : Brand.Replace(p, Case)));
    }

    public static bool IsPackageSkipped(string path) => PackageSkip.IsMatch(path);
    public static bool KeepsLine(string line) => KeepLine.IsMatch(line);
}
