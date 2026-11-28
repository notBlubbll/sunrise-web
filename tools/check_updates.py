"""Check whether the pinned sources in sources.json have moved.

This does NOT merge anything automatically: Sunrise's own "no compatibility
shims, clean break" policy means API changes need a real read, not a
mechanical patch, and the pinned Sunrise revision is tens of thousands of
commits behind main (see the report). Treat this as a "is it worth looking"
check, not an auto-updater.

Usage: python tools/check_updates.py [--json]
Exit code 0: everything still matches what's pinned. 1: something moved.
Set GITHUB_TOKEN for a higher (5000/hour vs. 60/hour) API rate limit.
"""

import argparse
import json
import os
from pathlib import Path
from urllib.request import Request, urlopen

API = "https://api.github.com"


def get(path):
    headers = {"Accept": "application/vnd.github+json", "User-Agent": "sunrise-web-check-updates"}
    token = os.environ.get("GITHUB_TOKEN")
    if token:
        headers["Authorization"] = f"Bearer {token}"
    with urlopen(Request(f"{API}{path}", headers=headers)) as response:
        return json.loads(response.read())


def branch_head(repo, branch):
    commit = get(f"/repos/{repo}/branches/{branch}")["commit"]
    return commit["sha"], commit["commit"]["committer"]["date"], commit["commit"]["message"].splitlines()[0]


def compare(repo, base, head):
    result = get(f"/repos/{repo}/compare/{base}...{head}")
    return result["ahead_by"], result["behind_by"]


def latest_nightly(repo):
    nightlies = [r for r in get(f"/repos/{repo}/releases?per_page=100") if r["tag_name"].startswith("nightly")]
    if not nightlies:
        return None, None
    newest = max(nightlies, key=lambda r: r["published_at"])
    return newest["tag_name"], newest["published_at"]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--json", action="store_true", help="machine-readable output")
    args = parser.parse_args()
    sources = json.loads((Path(__file__).resolve().parent.parent / "sources.json").read_text())

    web = sources["web_port"]
    web_sha, web_date, web_msg = branch_head(web["repo"], web["branch"])
    web_moved = web_sha != web["pinned_commit"]

    sunrise = sources["sunrise"]
    sunrise_sha, sunrise_date, sunrise_msg = branch_head(sunrise["repo"], sunrise["branch"])
    ahead, behind = compare(sunrise["repo"], sunrise["pinned_commit"], sunrise_sha)
    nightly_tag, nightly_date = latest_nightly(sunrise["repo"])

    report = {
        "web_port": {"pinned": web["pinned_commit"], "head": web_sha, "head_date": web_date,
                      "head_message": web_msg, "moved": web_moved},
        "sunrise": {"pinned": sunrise["pinned_commit"], "main_head": sunrise_sha, "main_date": sunrise_date,
                     "main_message": sunrise_msg, "commits_behind_main": ahead,
                     "latest_nightly": nightly_tag, "latest_nightly_date": nightly_date},
    }
    if args.json:
        print(json.dumps(report, indent=2))
    else:
        print(f"web_port ({web['repo']}@{web['branch']}): "
              f"{'NEW commit available: ' + web_sha[:12] + ' (' + web_date + ') ' + web_msg if web_moved else 'unchanged since pin'}")
        print(f"  Only source of browser/WASM support; a new commit here is the one worth reading first.")
        print(f"sunrise ({sunrise['repo']}@{sunrise['branch']}): {ahead} commits ahead of the pin ({sunrise['pinned_date']})")
        print(f"  Latest Nightly release: {nightly_tag} ({nightly_date})")
        if ahead > 1000:
            print("  This is a large gap. web_port has not been rebased past this either (see above):")
            print("  there is no newer ready-made browser-compatible source to pull yet.")
    return 1 if (web_moved or ahead > 0) else 0


if __name__ == "__main__":
    raise SystemExit(main())
