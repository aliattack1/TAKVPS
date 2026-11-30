"""Recursive folder transfers (Two-Pane Transfer).

The existing transfer queue in `services/transfers.py` only handles single files:
each entry has one `remote` and one `local` path. Folder transfers walk the tree
on one side and create matching directories on the other, then queue each file
as a normal transfer so the existing progress/cancel/history machinery applies.

Pure logic: given a tree description (list of relative paths + sizes), produce
the per-file transfer entries. The actual walking is done over SFTP (for the
remote side) or os.walk (for the local side) by the caller — this module is
testable without a network.
"""
from __future__ import annotations

import os
import posixpath
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath
from typing import Iterator, Optional


@dataclass
class TreeNode:
    rel: str               # path relative to the root, posix-style ("sub/file.txt")
    is_dir: bool
    size: int = 0


@dataclass
class FolderTransferPlan:
    """One folder transfer broken into a list of file transfers + dirs to create."""
    kind: str               # "down" (remote → local) | "up" (local → remote)
    name: str               # display name (the root folder name)
    src_root: str           # absolute path on the source side
    dst_root: str           # absolute path on the destination side
    dirs: list[str] = field(default_factory=list)         # relative posix paths to mkdir
    files: list[TreeNode] = field(default_factory=list)   # one per file
    total_bytes: int = 0

    @property
    def file_count(self) -> int:
        return len(self.files)


def _posix(rel: str) -> str:
    """Normalize a relative path to posix (so `/` even on Windows)."""
    return rel.replace(os.sep, "/").replace("\\", "/").strip("/")


def build_plan_down(remote_entries: list[TreeNode], remote_root: str,
                    local_root: str, name: str) -> FolderTransferPlan:
    """Build a download plan from a remote listing.

    `remote_entries` is the full tree (recursive) under `remote_root`. The plan
    lists every directory to create on the local side, then every file to fetch.
    """
    dirs, files = [], []
    total = 0
    for e in remote_entries:
        rel = _posix(e.rel)
        if e.is_dir:
            dirs.append(rel)
        else:
            files.append(TreeNode(rel=rel, is_dir=False, size=e.size))
            total += e.size
    return FolderTransferPlan("down", name, remote_root, local_root, dirs, files, total)


def build_plan_up(local_root: str, remote_root: str, name: str,
                  walk: Optional[callable] = None) -> FolderTransferPlan:
    """Build an upload plan from a local directory.

    `walk` is `os.walk` by default; pass a fake for tests. Returns a plan with
    the local files (absolute paths) and relative posix paths for the remote side.
    """
    walk = walk or os.walk
    dirs, files = [], []
    total = 0
    root = Path(local_root)
    for dirpath, dirnames, filenames in walk(local_root):
        rel_dir = _posix(str(Path(dirpath).relative_to(root))) if dirpath != local_root else ""
        if rel_dir:
            dirs.append(rel_dir)
        for fn in filenames:
            rel = _posix(f"{rel_dir}/{fn}" if rel_dir else fn)
            abs_p = os.path.join(dirpath, fn)
            try:
                size = os.path.getsize(abs_p)
            except OSError:
                size = 0
            files.append(TreeNode(rel=rel, is_dir=False, size=size))
            total += size
    return FolderTransferPlan("up", name, local_root, remote_root, dirs, files, total)


def plan_entries(plan: FolderTransferPlan) -> Iterator[tuple[str, str, int]]:
    """Yield (src_abs, dst_abs, size) for each file in the plan.

    For downloads: src is remote posix path, dst is local OS path.
    For uploads: src is local OS path, dst is remote posix path.
    """
    for f in plan.files:
        rel = f.rel
        if plan.kind == "down":
            src = posixpath.join(plan.src_root, rel)
            dst = str(Path(plan.dst_root) / PurePosixPath(rel))
            # On Windows, Path joins with `\`; the SFTP put path needs posix.
            # Caller passes the OS path to local file I/O, so this is fine.
        else:
            src = os.path.join(plan.src_root, *rel.split("/"))
            dst = posixpath.join(plan.dst_root, rel)
        yield src, dst, f.size


def make_dirs_command(remote_paths: list[str]) -> str:
    """A single `mkdir -p a b c` for a batch of remote dirs. Empty list → 'true'."""
    paths = [p for p in remote_paths if p]
    if not paths:
        return "true"
    import shlex
    return "mkdir -p -- " + " ".join(shlex.quote(p) for p in paths)


def make_local_dirs(local_root: str, rel_paths: list[str]) -> None:
    """Create the local dirs for a download. Idempotent. No-op for empty list."""
    root = Path(local_root)
    root.mkdir(parents=True, exist_ok=True)
    for rel in rel_paths:
        if not rel:
            continue
        (root / PurePosixPath(rel)).mkdir(parents=True, exist_ok=True)


def estimated_file_count(plan: FolderTransferPlan) -> int:
    """Cheap progress denominator: file count + dir count (mkdirs add a small fixed cost)."""
    return plan.file_count + len(plan.dirs)


def truncate_for_display(plan: FolderTransferPlan, max_files: int = 200) -> str:
    """One-line summary for the transfer dialog ('42 files, 1.2 MB in 8 folders')."""
    n = plan.file_count
    mb = plan.total_bytes / (1024 * 1024)
    dirs = len(plan.dirs)
    if mb >= 1:
        size = f"{mb:.1f} MB"
    elif plan.total_bytes >= 1024:
        size = f"{plan.total_bytes / 1024:.0f} KB"
    else:
        size = f"{plan.total_bytes} B"
    return f"{n} files · {size} · {dirs} folder{'s' if dirs != 1 else ''}"


# ---------------------------------------------------------------------------
# Folder sync (mirror)
# ---------------------------------------------------------------------------
@dataclass
class SyncPlan:
    """Diff between a local and a remote folder tree.

    Each field is a list of TreeNode (rel + size). ``mirror`` controls whether
    files that exist on only one side are deleted from the other (True) or
    left alone (False, the default — one-way merge without deletions).
    """
    to_upload: list = field(default_factory=list)      # local-only or size differs → push up
    to_download: list = field(default_factory=list)    # remote-only or size differs → pull down
    delete_remote: list = field(default_factory=list)  # local doesn't have → remove from server
    delete_local: list = field(default_factory=list)   # remote doesn't have → remove locally
    identical: list = field(default_factory=list)      # same path + same size

    @property
    def total_changes(self) -> int:
        return len(self.to_upload) + len(self.to_download) + len(self.delete_remote) + len(self.delete_local)


def build_sync_plan(local_root: str, remote_entries: list[TreeNode],
                    remote_root: str, walk: Optional[callable] = None,
                    mirror: bool = False) -> SyncPlan:
    """Compare a local folder with a remote tree and produce a sync plan.

    Files are matched by relative path; a size mismatch counts as "changed"
    (uploaded — the local copy wins, matching rsync's default without --update).
    Set ``mirror=True`` to also populate the delete lists (true mirror); with
    ``mirror=False`` deletions are skipped (one-way merge).
    """
    walk = walk or os.walk
    root = Path(local_root)
    # Build local index: rel posix path → size.
    local: dict[str, int] = {}
    for dirpath, _dirnames, filenames in walk(local_root):
        for fn in filenames:
            abs_p = os.path.join(dirpath, fn)
            rel = _posix(str(Path(abs_p).relative_to(root)))
            try:
                local[rel] = os.path.getsize(abs_p)
            except OSError:
                local[rel] = 0
    # Build remote index: rel posix path → size (files only).
    remote: dict[str, int] = {}
    for e in remote_entries:
        if not e.is_dir:
            remote[e.rel] = e.size

    plan = SyncPlan()
    all_rels = set(local) | set(remote)
    for rel in sorted(all_rels):
        l_size = local.get(rel)
        r_size = remote.get(rel)
        if l_size is not None and r_size is not None:
            if l_size == r_size:
                plan.identical.append(TreeNode(rel=rel, is_dir=False, size=l_size))
            else:
                # Size differs → re-upload (local wins).
                plan.to_upload.append(TreeNode(rel=rel, is_dir=False, size=l_size))
        elif l_size is not None:
            # Local only → upload.
            plan.to_upload.append(TreeNode(rel=rel, is_dir=False, size=l_size))
            if mirror:
                # (local only means remote doesn't have it; nothing to delete remote)
                pass
        else:
            # Remote only → download (or delete remote in mirror mode if you
            # want local to be the source of truth; here we download so the
            # local side gains the file, which is the safer default).
            plan.to_download.append(TreeNode(rel=rel, is_dir=False, size=r_size))
            if mirror:
                plan.delete_local.append(TreeNode(rel=rel, is_dir=False, size=r_size))
    return plan


def sync_summary(plan: SyncPlan) -> str:
    """One-line human summary of a sync plan for the preview dialog."""
    parts = []
    if plan.to_upload:
        parts.append(f"↑ {len(plan.to_upload)} to upload")
    if plan.to_download:
        parts.append(f"↓ {len(plan.to_download)} to download")
    if plan.delete_remote:
        parts.append(f"✕ {len(plan.delete_remote)} delete on server")
    if plan.delete_local:
        parts.append(f"✕ {len(plan.delete_local)} delete locally")
    if plan.identical:
        parts.append(f"= {len(plan.identical)} unchanged")
    return " · ".join(parts) if parts else "No changes — folders are in sync."
