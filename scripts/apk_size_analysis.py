"""APK size analysis: correlate signed-APK artifact sizes with commits over
time, and break the current APK contents down by directory/ABI.
Writes a report to /home/z/my-project/scripts/apk_size_report.txt.
"""
import json
import subprocess
import sys
import urllib.request
from collections import defaultdict
from pathlib import Path

REPO = Path("/home/z/my-project")
OUT = REPO / "scripts" / "apk_size_report.txt"


def gh(url: str, pat: str):
    req = urllib.request.Request(url, headers={
        "Authorization": f"token {pat}",
        "Accept": "application/vnd.github+json",
        "User-Agent": "apk-size-analysis",
    })
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.load(r)


def main() -> int:
    pat_file = REPO / ".github_pat"
    if not pat_file.is_file():
        remote = subprocess.check_output(
            ["git", "remote", "get-url", "origin"], cwd=REPO, text=True).strip()
        import re
        m = re.search(r"https://[^:]+:([^@]+)@", remote)
        if not m:
            print("no PAT available", file=sys.stderr)
            return 1
        pat = m.group(1)
    else:
        pat = pat_file.read_text().strip()

    lines = []

    # --- part 1: artifact sizes over time -------------------------------
    runs = gh("https://api.github.com/repos/aliattack1/takvps/actions/workflows/android-apk.yml/runs?per_page=100", pat)
    signed = [r for r in runs["workflow_runs"] if r["conclusion"] == "success"]
    signed.sort(key=lambda r: r["run_number"])
    lines.append("=== Signed APK artifact size over time (android-apk.yml) ===")
    for r in signed:
        arts = gh(f"https://api.github.com/repos/aliattack1/takvps/actions/runs/{r['id']}/artifacts", pat)
        for a in arts.get("artifacts", []):
            mb = a["size_in_bytes"] / 1e6
            lines.append(f"run #{r['run_number']:>4}  {r['created_at'][:10]}  {r['head_sha'][:7]}  {mb:8.1f} MB  {a['name']}")

    # --- part 2: what is inside the current APK --------------------------
    apk = None
    for cand in Path("/tmp").glob("v223-apk/apk/*.apk"):
        apk = cand
    if apk is None:
        lines.append("\n(no current APK found in /tmp/v223-apk — skipping breakdown)")
    else:
        lines.append(f"\n=== Contents breakdown of {apk.name} ({apk.stat().st_size/1e6:.1f} MB) ===")
        listing = subprocess.check_output(["unzip", "-l", str(apk)], text=True)
        by_dir = defaultdict(int)
        total = 0
        for ln in listing.splitlines():
            parts = ln.split()
            if len(parts) >= 4 and parts[0].isdigit():
                size = int(parts[0])
                name = parts[3]
                total += size
                top = "/".join(name.split("/")[:2]) if name.startswith(("lib/", "assets/")) else name.split("/")[0]
                by_dir[top] += size
        for d, s in sorted(by_dir.items(), key=lambda kv: -kv[1])[:25]:
            lines.append(f"{s/1e6:9.1f} MB  {100*s/total:5.1f}%  {d}")
        lines.append(f"{total/1e6:9.1f} MB  total (uncompressed)")

        # python payload per ABI
        lines.append("\n=== Python site-packages payload per ABI (assets) ===")
        for ln in listing.splitlines():
            parts = ln.split()
            if len(parts) >= 4 and parts[0].isdigit():
                name = parts[3]
                if "site-packages" in name and name.count("/") >= 3:
                    abi = name.split("/")[2] if name.startswith("assets") else "?"
                    by_dir[f"site-packages/{abi}"] = by_dir.get(f"site-packages/{abi}", 0) + int(parts[0])
        # recompute cleanly: aggregate per abi over assets dir
        abi_tot = defaultdict(int)
        pkg_tot = defaultdict(int)
        for ln in listing.splitlines():
            parts = ln.split()
            if len(parts) >= 4 and parts[0].isdigit():
                size, name = int(parts[0]), parts[3]
                if "site-packages/" in name:
                    seg = name.split("site-packages/")[1].split("/")
                    abi = seg[0]
                    abi_tot[abi] += size
                    if len(seg) > 1:
                        pkg = seg[1].split("-")[0]
                        pkg_tot[(abi, pkg)] += size
        for abi, s in sorted(abi_tot.items()):
            lines.append(f"{s/1e6:9.1f} MB  site-packages/{abi}")
        lines.append("\n=== Biggest Python packages inside the APK (per ABI) ===")
        # aggregate across ABIs per package for ranking
        agg = defaultdict(int)
        for (abi, pkg), s in pkg_tot.items():
            agg[pkg] += s
        for pkg, s in sorted(agg.items(), key=lambda kv: -kv[1])[:15]:
            lines.append(f"{s/1e6:9.1f} MB  {pkg}")

    OUT.write_text("\n".join(lines), encoding="utf-8")
    print("\n".join(lines))
    return 0


if __name__ == "__main__":
    sys.exit(main())
