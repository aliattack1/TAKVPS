"""Reproduce the installer wizard rendering and inspect the control tree
for the 'gray blank oversized tile' bug."""
import sys
sys.path.insert(0, "/home/z/my-project")

import flet as ft
from services import game_servers
from services.service_installer import InstanceStore
from ui.components.installer_wizard import InstallerWizard


class StubStatus:
    value = "connected"


class StubSSH:
    status = StubStatus()


class StubActive:
    id = "conn-x"
    name = "srv"


class StubStoreData:
    language = "en"


class StubStore:
    data = StubStoreData()


class StubPage:
    def __init__(self):
        self.width = 360
        self.dialogs = []
    def update(self): pass
    def show_dialog(self, d): self.dialogs.append(d)
    def pop_dialog(self):
        if self.dialogs: self.dialogs.pop()
    def run_task(self, fn, *a, **k): pass


class StubCtx:
    def __init__(self):
        self.store = StubStore()
        self.active = StubActive()
        self.ssh = StubSSH()
        self.page = StubPage()
    async def safe_run(self, cmd, timeout=30, sudo=False, input_text=None):
        from core.ssh_client import RunResult
        return RunResult(stdout="active", stderr="", exit_code=0)
    async def safe_confirm(self, title, detail=""): return False
    async def run_privileged(self, cmd, timeout=60, input_text=None, log_as=None):
        from core.ssh_client import RunResult
        return RunResult(stdout="ok", stderr="", exit_code=0)
    async def ask_typed(self, title, body, word): return False
    async def open_url(self, url): pass


def walk(c, depth=0, path="root"):
    """Report each control: type, expand, width/height, bgcolor."""
    indent = "  " * depth
    name = type(c).__name__
    bits = []
    if getattr(c, "expand", None) is not None:
        bits.append(f"expand={c.expand}")
    if getattr(c, "width", None) is not None:
        bits.append(f"width={c.width}")
    if getattr(c, "height", None) is not None:
        bits.append(f"height={c.height}")
    if getattr(c, "bgcolor", None):
        bits.append(f"bgcolor={c.bgcolor}")
    if getattr(c, "max_extent", None) is not None:
        bits.append(f"max_extent={c.max_extent} ratio={getattr(c,'child_aspect_ratio',None)}")
    if getattr(c, "alignment", None) is not None:
        bits.append(f"alignment={c.alignment}")
    print(f"{indent}{name} [{path}] {' '.join(bits)}")
    # Recurse into common container children
    for attr in ("controls", "content", "children"):
        child = getattr(c, attr, None)
        if child is None: continue
        if isinstance(child, (list, tuple)):
            for i, cc in enumerate(child):
                walk(cc, depth+1, f"{path}.{attr}[{i}]")
        else:
            walk(child, depth+1, f"{path}.{attr}")


ctx = StubCtx()
w = InstallerWizard(ctx, "game_servers", "Game Servers",
                    game_servers.CATALOG, game_servers, icon=ft.Icons.SPORTS_ESPORTS)
w.render()

print("=" * 70)
print("WIZARD CONTROL TREE (top-level = self.control)")
print("=" * 70)
walk(w.control)

print()
print("=" * 70)
print("BODY children (what render() produced):")
print("=" * 70)
for i, c in enumerate(w.body.controls):
    print(f"  [{i}] {type(c).__name__}  text={getattr(c,'value',None) or getattr(getattr(c,'content',None),'value',None)}")

print()
print("=" * 70)
print("FIRST GRIDVIEW + its first tile, expanded:")
print("=" * 70)
grids = [c for c in w.body.controls if isinstance(c, ft.GridView)]
if grids:
    g = grids[0]
    print(f"GridView: max_extent={g.max_extent} child_aspect_ratio={g.child_aspect_ratio} "
          f"expand={g.expand} tiles={len(g.controls)}")
    if g.controls:
        walk(g.controls[0], 0, "tile[0]")
else:
    print("NO GridView found in body!")
