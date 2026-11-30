#!/usr/bin/env python3
"""Check the latest GitHub Actions workflow runs for the takvps repo.
Reads the PAT from the git remote URL — never prints the token."""
import json
import re
import subprocess
import urllib.request

# Get the remote URL (contains the PAT) without printing it.
remote = subprocess.check_output(
    ["git", "config", "--get", "remote.origin.url"], text=True
).strip()
m = re.search(r"://([^:]+):([^@]+)@", remote)
if not m:
    raise SystemExit("No token found in remote URL")
user, token = m.group(1), m.group(2)

req = urllib.request.Request(
    "https://api.github.com/repos/aliattack1/takvps/actions/runs?per_page=5",
    headers={
        "Authorization": f"token {token}",
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
    },
)
with urllib.request.urlopen(req, timeout=15) as resp:
    data = json.load(resp)

print(f"Total runs (recent): {data.get('total_count', '?')}")
for run in data.get("workflow_runs", [])[:5]:
    print(
        f"  {run['head_sha'][:7]} | {run['name']:28s} | "
        f"{run['status']:12s} | {run['conclusion'] or '-':12s} | "
        f"{run['head_commit']['message'].splitlines()[0][:40]}"
    )
