"""Break the current APK down by directory/ABI — evidence for the
90MB size question. Reads /tmp/apk_listing.txt (unzip -l output)."""
from collections import defaultdict
from pathlib import Path

listing = Path("/tmp/apk_listing.txt").read_text().splitlines()
by_dir = defaultdict(int)
abi_tot = defaultdict(int)
pkg_tot = defaultdict(int)
total = 0
for ln in listing:
    parts = ln.split()
    if len(parts) >= 4 and parts[0].isdigit():
        size, name = int(parts[0]), parts[3]
        total += size
        top = "/".join(name.split("/")[:2]) if name.startswith(("lib/", "assets/")) else name.split("/")[0]
        by_dir[top] += size
        if "site-packages/" in name:
            seg = name.split("site-packages/")[1].split("/")
            abi_tot[seg[0]] += size
            if len(seg) > 1:
                pkg_tot[seg[1].split("-")[0]] += size

lines = [f"total uncompressed: {total/1e6:.1f} MB"]
lines.append("\n=== by top-level dir ===")
for d, s in sorted(by_dir.items(), key=lambda kv: -kv[1])[:20]:
    lines.append(f"{s/1e6:9.1f} MB  {100*s/total:5.1f}%  {d}")
lines.append("\n=== python site-packages per ABI ===")
for abi, s in sorted(abi_tot.items()):
    lines.append(f"{s/1e6:9.1f} MB  {abi}")
lines.append("\n=== biggest python packages (summed across ABIs) ===")
for pkg, s in sorted(pkg_tot.items(), key=lambda kv: -kv[1])[:15]:
    lines.append(f"{s/1e6:9.1f} MB  {pkg}")
out = "\n".join(lines)
Path("/home/z/my-project/scripts/apk_breakdown.txt").write_text(out)
print(out)
