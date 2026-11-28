namespace SunriseUpdater;

/// Automates the mechanical half of rebasing our web patches onto current
/// Sunrise: fetching both sources, finding where they actually share history,
/// turning the web branch's own commits (not the upstream merges it also
/// carries) into an ordered commit list, and replaying each one's changes onto
/// a fresh worktree of current sunrise main with a real three-way content
/// merge per file (Merge3.cs) — rebranded from horizon-* to today's sunrise-*
/// naming with Sunrise's own tools/rebrand.py rules (ported in Rebrand.cs) as
/// it goes, rather than literally reapplying a frozen patch's context lines.
///
/// Finding the shared commit is local, not a GitHub API call: web_port and
/// sunrise are separate repositories, so GitHub's compare endpoint can't
/// bridge them (it only resolves refs within one repo's own object graph,
/// even when two repos happen to share commits historically). Instead this
/// reads web_port's own history for its last "Merge ... upstream/main ...
/// into web"-style commit and takes that merge's non-first parent: the exact
/// sunrise commit it last synced from, and everything after it on the
/// first-parent chain is web_port's own unique work.
///
/// It does NOT promise a clean result: Sunrise's "no compatibility shims"
/// policy means real API changes need a real read. On the first commit whose
/// files don't all merge cleanly, it stops and reports exactly where, with
/// conflict markers already written into the worktree for a human (or a
/// future agent) to resolve with plain git; `update --continue` picks the
/// remaining commits back up from there afterwards.
public static class Update
{
    public static async Task RunAsync(string projectRoot, string workDir, bool resume)
    {
        var bareRepo = Path.Combine(workDir, "history.git");
        var bareGit = new Git(bareRepo);
        var statePath = Path.Combine(workDir, "rebase-state.json");
        var worktree = Path.Combine(workDir, "worktree");

        if (resume)
        {
            if (!File.Exists(statePath))
                throw new InvalidOperationException($"No rebase in progress at {workDir} (missing {statePath}); run `update` without --continue first.");
            var state = RebaseState.Load(statePath);
            var resumeCommits = state.Commits.Select(c => (c.Sha, c.Subject)).ToList();
            Console.WriteLine($"Resuming at commit {state.NextIndex + 1} of {resumeCommits.Count}...");
            await ReplayLoopAsync(bareGit, worktree, statePath, resumeCommits, state.NextIndex);
            return;
        }

        var sources = SourcesManifest.Load(projectRoot);
        using var hub = new GitHub();

        Console.WriteLine($"Checking {sources.Sunrise.Repo}@{sources.Sunrise.Branch} and {sources.WebPort.Repo}@{sources.WebPort.Branch}...");
        var sunriseHead = await hub.BranchHeadAsync(sources.Sunrise.Repo, sources.Sunrise.Branch);
        var webHead = await hub.BranchHeadAsync(sources.WebPort.Repo, sources.WebPort.Branch);
        Console.WriteLine($"  sunrise main:  {sunriseHead.Sha[..12]} ({sunriseHead.Date:yyyy-MM-dd}) {sunriseHead.Message}");
        Console.WriteLine($"  web_port web:  {webHead.Sha[..12]} ({webHead.Date:yyyy-MM-dd}) {webHead.Message}");

        Directory.CreateDirectory(workDir);
        if (!Directory.Exists(bareRepo))
        {
            Console.WriteLine("Setting up a local history mirror (first run only; later runs reuse it)...");
            Check(await bareGit.RunAsync("init", "--bare", bareRepo), "git init");
            Check(await bareGit.RunAsync("remote", "add", "sunrise", $"https://github.com/{sources.Sunrise.Repo}.git"), "remote add sunrise");
            Check(await bareGit.RunAsync("remote", "add", "web", $"https://github.com/{sources.WebPort.Repo}.git"), "remote add web");
        }

        Console.WriteLine("Fetching current sunrise main...");
        Check(await bareGit.RunAsync("fetch", "--depth=1", "sunrise", sources.Sunrise.Branch), "fetch sunrise");

        // Deep enough to reach web_port's last sync with upstream without pulling years of
        // history; widened and retried if that guess turns out too shallow.
        var sinceDays = 200;
        string mergeBaseSha;
        while (true)
        {
            var shallowSince = DateTimeOffset.UtcNow.AddDays(-sinceDays).ToString("yyyy-MM-dd");
            Console.WriteLine($"Fetching web_port's branch since {shallowSince}...");
            Check(await bareGit.RunAsync("fetch", $"--shallow-since={shallowSince}", "web", sources.WebPort.Branch), "fetch web");

            var lastSync = await bareGit.RunAsync("log", "--first-parent", "--merges", "-1", "--format=%H %P", "web/" + sources.WebPort.Branch);
            var fields = lastSync.StdOut.Trim().Split(' ');
            if (lastSync.Ok && fields.Length >= 3) { mergeBaseSha = fields[2]; break; }
            if (sinceDays > 1500) throw new InvalidOperationException(
                "Could not find a \"merge upstream\" commit in web_port's history at all. " +
                "It may not follow the usual sync pattern; this needs a human to re-derive the range.");
            sinceDays *= 2;
            Console.WriteLine($"  No sync merge found yet; widening to {sinceDays} days and retrying...");
        }
        var mergeBaseDate = await hub.CommitDateAsync(sources.WebPort.Repo, mergeBaseSha);
        Console.WriteLine($"  web_port's last sync with upstream was at: {mergeBaseSha[..12]} ({mergeBaseDate:yyyy-MM-dd})");

        var patchesDir = Path.Combine(workDir, "patches");
        if (Directory.Exists(patchesDir)) Directory.Delete(patchesDir, recursive: true);
        Directory.CreateDirectory(patchesDir);
        Console.WriteLine("Listing the web branch's own commits (not the upstream merges it also carries)...");
        var formatPatch = await bareGit.RunAsync("format-patch", "--first-parent", "--no-merges", "-o", patchesDir,
            $"{mergeBaseSha}..{webHead.Sha}");
        Check(formatPatch, "format-patch");
        var patchFiles = Directory.GetFiles(patchesDir, "*.patch").OrderBy(p => p, StringComparer.Ordinal).ToList();
        var commits = patchFiles.Select(ParsePatchHeader).ToList();
        Console.WriteLine($"  {commits.Count} commits to replay.");

        if (Directory.Exists(worktree))
        {
            Console.WriteLine("Removing the previous attempt's worktree...");
            await bareGit.RunAsync("worktree", "remove", "--force", worktree);
            if (Directory.Exists(worktree)) Directory.Delete(worktree, recursive: true);
        }
        Check(await bareGit.RunAsync("worktree", "add", worktree, "sunrise/" + sources.Sunrise.Branch), "worktree add");
        var worktreeGit = new Git(workingDirectory: worktree);
        await worktreeGit.RunAsync("config", "user.email", "sunrise-updater@local");
        await worktreeGit.RunAsync("config", "user.name", "Sunrise Updater");

        RebaseState.Save(statePath, new RebaseState(mergeBaseSha, webHead.Sha, sunriseHead.Sha,
            commits.Select(c => new ShaEntry(c.Sha, c.Subject)).ToList(), 0));

        Console.WriteLine($"Replaying {commits.Count} commits onto {worktree} with a real 3-way content merge per file...");
        await ReplayLoopAsync(bareGit, worktree, statePath, commits, 0);
    }

    private static async Task ReplayLoopAsync(Git bareGit, string worktree, string statePath,
        List<(string Sha, string Subject)> commits, int startIndex)
    {
        var worktreeGit = new Git(workingDirectory: worktree);
        var applied = startIndex;
        for (var i = startIndex; i < commits.Count; i++)
        {
            var (sha, subject) = commits[i];
            var info = await Merge3.ReadCommitAsync(bareGit, sha);
            var result = await Merge3.ApplyCommitAsync(bareGit, worktree, sha);
            if (result.Conflicted.Count == 0)
            {
                await worktreeGit.RunAsync("add", "-A");
                var message = string.IsNullOrWhiteSpace(info.Body) ? info.Subject : $"{info.Subject}\n\n{info.Body}";
                var messageFile = Path.Combine(Path.GetTempPath(), "sunrise-rebase-msg-" + Guid.NewGuid().ToString("N") + ".txt");
                await File.WriteAllTextAsync(messageFile, message, new System.Text.UTF8Encoding(false));
                try
                {
                    var commit = await worktreeGit.RunAsync("commit", "--allow-empty",
                        "--author", $"{info.Author} <{info.Email}>", "--date", info.DateIso, "-F", messageFile);
                    if (!commit.Ok) throw new InvalidOperationException($"git commit failed for {subject}: {commit.StdErr}");
                }
                finally { File.Delete(messageFile); }
                applied++;
                RebaseState.UpdateNextIndex(statePath, applied);
                var skipNote = result.Skipped.Count > 0 ? $"  ({result.Skipped.Count} example/test/bench paths skipped)" : "";
                Console.WriteLine($"  [{applied}/{commits.Count}] {subject}{skipNote}");
                continue;
            }

            RebaseState.UpdateNextIndex(statePath, i); // leave nextIndex pointing at the still-unapplied commit
            Console.WriteLine();
            Console.WriteLine($"Applied {applied} of {commits.Count} commits cleanly.");
            Console.WriteLine($"Stopped at commit {i + 1}: {subject} ({sha[..12]})");
            Console.WriteLine("Conflicted files (conflict markers already written into the worktree):");
            foreach (var path in result.Conflicted) Console.WriteLine("  " + path);
            Console.WriteLine();
            Console.WriteLine($"Worktree: {worktree}");
            Console.WriteLine("Resolve the <<<<<<< markers in those files by hand, then:");
            Console.WriteLine($"  cd \"{worktree}\"");
            Console.WriteLine("  git add -A");
            Console.WriteLine($"  git commit --author \"{info.Author} <{info.Email}>\" --date \"{info.DateIso}\" -m \"{info.Subject.Replace("\"", "'")}\"");
            Console.WriteLine($"Then resume with: sunrise-updater update --continue --work-dir \"{Path.GetDirectoryName(statePath)}\"");
            return;
        }
        Console.WriteLine($"All {commits.Count} commits replayed cleanly onto {worktree}.");
        Console.WriteLine("Build from there with: sunrise-updater build --source \"" + worktree + "\" ...");
    }

    private static (string Sha, string Subject) ParsePatchHeader(string patchFile)
    {
        using var reader = new StreamReader(patchFile);
        var fromLine = reader.ReadLine() ?? throw new InvalidOperationException($"{patchFile}: empty patch file");
        var sha = fromLine.Split(' ')[1];
        string? subjectLine = null;
        string? line;
        while ((line = reader.ReadLine()) is not null)
        {
            if (!line.StartsWith("Subject: ", StringComparison.Ordinal)) continue;
            subjectLine = line["Subject: ".Length..];
            break;
        }
        subjectLine ??= Path.GetFileNameWithoutExtension(patchFile);
        subjectLine = System.Text.RegularExpressions.Regex.Replace(subjectLine, @"^\[PATCH\s+\d+/\d+\]\s*", "");
        return (sha, subjectLine);
    }

    private static void Check(GitResult result, string step)
    {
        if (!result.Ok) throw new InvalidOperationException($"{step} failed ({result.ExitCode}): {result.StdErr}");
    }
}
