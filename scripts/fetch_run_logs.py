"""Fetch the failed-test log for a GitHub Actions run.
Reads the PAT from the git remote URL (like check_workflow.py). Never prints the token."""
import sys
import urllib.request
import json
import re

m = re.search(r"https://([^@]+)@github\.com", open("/home/z/my-project/.git/config").read())
if not m:
    sys.exit("no token in remote")
creds = m.group(1)
user, token = creds.split(":")
HEADERS = {"Authorization": f"token {token}", "Accept": "application/vnd.github+json"}
RUN = sys.argv[1] if len(sys.argv) > 1 else "1e853fe"

def get(url):
    req = urllib.request.Request(url, headers=HEADERS)
    return urllib.request.urlopen(req, timeout=30)

# 0. resolve head_sha -> numeric run id (pick the failing Tests run)
runs = json.load(get("https://api.github.com/repos/aliattack1/takvps/actions/runs?per_page=20"))
numeric_id = None
for r in runs.get("workflow_runs", []):
    if r["head_sha"].startswith(RUN):
        print(f"  {r['name']:30} id={r['id']} conclusion={r['conclusion']}")
        if r["conclusion"] == "failure":
            numeric_id = r["id"]
if not numeric_id:
    sys.exit(f"no failing run found for {RUN}")
print(f"using failing run id {numeric_id}")

# 1. fetch the whole run's logs (zip of per-step text files)
try:
    req = urllib.request.Request(
        f"https://api.github.com/repos/aliattack1/takvps/actions/runs/{numeric_id}/logs",
        headers=HEADERS)
    data = urllib.request.urlopen(req, timeout=60).read()
except Exception as e:
    print(f"logs fetch failed: {e}")
    sys.exit(0)
import io, zipfile
try:
    zf = zipfile.ZipFile(io.BytesIO(data))
    for name in zf.namelist():
        txt = zf.read(name).decode("utf-8", "replace")
        for line in txt.splitlines():
            if any(k in line for k in ("FAILED", "Error", "assert", "Traceback", "asyncio", "pytest_asyncio", "=====")):
                clean = re.sub(r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d\.\d+Z ", "", line)
                clean = re.sub(r"\x1b\[[0-9;]*m", "", clean)
                print(f"  [{name}] {clean[:300]}")
except Exception as e:
    print(f"unzip failed: {e}")
