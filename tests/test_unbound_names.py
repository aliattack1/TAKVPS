"""Regression tests for unbound-name crashes (NameError) in UI code.

The bug class: a method uses a bare `page` / `toast` / `_t` that only exists
in another method's scope (e.g. copied dialog-sizing code from a
module-level factory into a class method). Every such bug crashed a dialog
the moment it opened. Found 16 instances on 2026-12-21 by AST analysis.

This test walks every function in ui/ and fails if a Load of a name can't
be resolved through the closure chain (params/locals/imports/module globals)
— the same analysis, now automated.
"""
from __future__ import annotations

import ast
from pathlib import Path

import pytest

UI_DIR = Path(__file__).resolve().parent.parent / "ui"

# Names that resolve dynamically (flet page attributes, __getattr__ shims)
ALLOWED_DYNAMIC = set()

# Modules whose globals we can't cheaply enumerate here; treat as available
# (they're import-tested elsewhere).
_KNOWN_MODULE_GLOBALS: dict[str, set[str]] = {}


def _module_globals(path: Path) -> set[str]:
    """Top-level bindings + imports of a module."""
    key = str(path)
    if key in _KNOWN_MODULE_GLOBALS:
        return _KNOWN_MODULE_GLOBALS[key]
    try:
        tree = ast.parse(path.read_text())
    except SyntaxError:
        return set()
    g: set[str] = set()
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            g.add(node.name)
        elif isinstance(node, ast.Assign):
            for t in node.targets:
                for n in ast.walk(t):
                    if isinstance(n, ast.Name):
                        g.add(n.id)
        elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
            g.add(node.target.id)
        elif isinstance(node, (ast.Import, ast.ImportFrom)):
            for al in node.names:
                g.add((al.asname or al.name).split(".")[0])
        elif isinstance(node, (ast.If, ast.Try)):
            for sub in ast.walk(node):
                if isinstance(sub, (ast.Import, ast.ImportFrom)):
                    for al in sub.names:
                        g.add((al.asname or al.name).split(".")[0])
                elif isinstance(sub, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                    g.add(sub.name)
                elif isinstance(sub, ast.Assign):
                    for t in sub.targets:
                        for n in ast.walk(t):
                            if isinstance(n, ast.Name):
                                g.add(n.id)
    _KNOWN_MODULE_GLOBALS[key] = g
    return g


def _bound_names(fn: ast.FunctionDef | ast.AsyncFunctionDef) -> set[str]:
    """Names bound by a function: params, locals, imports, comprehension vars."""
    bound = {a.arg for a in fn.args.args + fn.args.kwonlyargs + fn.args.posonlyargs}
    if fn.args.vararg:
        bound.add(fn.args.vararg.arg)
    if fn.args.kwarg:
        bound.add(fn.args.kwarg.arg)
    for node in ast.walk(fn):
        if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Store):
            bound.add(node.id)
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            bound.add(node.name)          # nested def/class BINDS its name
        elif isinstance(node, (ast.Import, ast.ImportFrom)):
            for al in node.names:
                bound.add((al.asname or al.name).split(".")[0])
        elif isinstance(node, ast.ExceptHandler) and node.name:
            bound.add(node.name)
        elif isinstance(node, ast.Global):
            bound |= set(node.names)
        elif isinstance(node, ast.Lambda):  # default-arg trick names
            for d in node.args.defaults + node.args.kw_defaults:
                if isinstance(d, ast.Name) and isinstance(d.ctx, ast.Load):
                    pass                    # loads, not binds — skip
    return bound


import builtins

_BUILTINS = set(dir(builtins))


import builtins

_BUILTINS = set(dir(builtins))


def _params(node) -> set[str]:
    """Parameter names of a function or lambda."""
    a = node.args
    names = {x.arg for x in a.args + a.kwonlyargs + a.posonlyargs}
    if a.vararg:
        names.add(a.vararg.arg)
    if a.kwarg:
        names.add(a.kwarg.arg)
    return names


def _find_problems(path: Path) -> list[str]:
    """Walk the scope tree; flag Load of a name no enclosing scope binds."""
    tree = ast.parse(path.read_text())
    mg = _module_globals(path)
    problems: list[str] = []

    def check_scope(node, visible: set[str], where: str) -> None:
        """`node` is a FunctionDef/AsyncFunctionDef/Lambda: check its body
        with `visible` + its own bindings, then recurse into children."""
        scope = set(visible)
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            scope |= _params(node)
            scope.add(node.name)
            # collect local stores + imports (excluding nested scopes)
            for child in ast.iter_child_nodes(node):
                _collect_stores(child, scope)
            my_where = where + "." + node.name if where else node.name
        else:  # Lambda
            scope |= _params(node)
            my_where = where + ".<lambda>"
        # check loads in THIS scope's direct statements (not nested scopes)
        for child in ast.iter_child_nodes(node):
            _check_loads(child, scope, my_where, node)
        # recurse into nested scopes
        for child in ast.walk(node):
            if child is node:
                continue
            if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)):
                # only visit scopes whose parent chain is under node
                pass
        _recurse_scopes(node, scope, my_where)

    def _collect_stores(node, scope: set[str]) -> None:
        """Collect bound names WITHOUT descending into nested scopes."""
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef,
                             ast.ClassDef, ast.Lambda)):
            scope.add(getattr(node, "name", None) or "<lambda>")
            return
        if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Store):
            scope.add(node.id)
        elif isinstance(node, (ast.Import, ast.ImportFrom)):
            for al in node.names:
                scope.add((al.asname or al.name).split(".")[0])
        elif isinstance(node, ast.ExceptHandler) and node.name:
            scope.add(node.name)
        elif isinstance(node, ast.Global):
            scope |= set(node.names)
        for child in ast.iter_child_nodes(node):
            _collect_stores(child, scope)

    def _check_loads(node, scope: set[str], where: str, owner) -> None:
        """Flag unbound loads, WITHOUT descending into nested scopes
        (their own params shadow ours). Comprehension targets count as
        bound for the comprehension body."""
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef,
                             ast.ClassDef, ast.Lambda)):
            return
        if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Load):
            if node.id not in scope and node.id not in mg \
                    and node.id not in _BUILTINS and node.id not in ALLOWED_DYNAMIC:
                problems.append(f"{path}:{node.lineno} in {where}(): unbound name {node.id!r}")
            return
        if isinstance(node, (ast.ListComp, ast.SetComp, ast.DictComp, ast.GeneratorExp)):
            # comprehension target binds within the expression
            inner = set(scope)
            for gen in node.generators:
                _collect_stores(gen.target, inner)
            for child in ast.iter_child_nodes(node):
                _check_loads(child, inner, where, owner)
            return
        for child in ast.iter_child_nodes(node):
            _check_loads(child, scope, where, owner)

    def _recurse_scopes(node, scope: set[str], where: str) -> None:
        for child in ast.iter_child_nodes(node):
            _find_and_descend(child, scope, where)

    def _find_and_descend(node, scope: set[str], where: str) -> None:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)):
            check_scope(node, scope, where)
            return
        if isinstance(node, ast.ClassDef):
            where = where + "." + node.name if where else node.name
        for child in ast.iter_child_nodes(node):
            _find_and_descend(child, scope, where)

    for child in tree.body:
        _find_and_descend(child, set(), "")
    return problems


def test_no_unbound_names_in_ui():
    problems: list[str] = []
    for f in sorted(UI_DIR.rglob("*.py")):
        if "__pycache__" in f.parts:
            continue
        problems.extend(_find_problems(f))
    # Show every problem if failing
    assert not problems, "unbound-name bugs (NameError at runtime):\n" + "\n".join(problems)


def test_no_bare_page_in_methods():
    """Belt-and-braces for the exact original bug: `page` used where no
    enclosing scope binds it. The AST test above is the precise check;
    this one catches new raw copies even when someone widens ALLOWED."""
    import re
    bad = []
    for f in sorted(UI_DIR.rglob("*.py")):
        if "__pycache__" in f.parts:
            continue
        src = f.read_text()
        # only flag lines the precise test also flags (page not bound anywhere)
        for i, line in enumerate(src.splitlines(), 1):
            if re.search(r'[^.\w]page\.(width|height)\s+or', line):
                # precise check: is `page` bound in an enclosing scope here?
                if not _page_is_bound(f, i):
                    bad.append(f"{f}:{i}: {line.strip()[:80]}")
    assert not bad, "bare `page.` with no enclosing binding:\n" + "\n".join(bad)


def _page_is_bound(path: Path, line: int) -> bool:
    import ast as _ast
    tree = _ast.parse(path.read_text())
    fns = [n for n in _ast.walk(tree)
           if isinstance(n, (_ast.FunctionDef, _ast.AsyncFunctionDef))
           and n.end_lineno and n.lineno <= line <= n.end_lineno]
    if not fns:
        return False
    bound: set[str] = set()
    for f in fns:
        bound |= _bound_names(f)
    return "page" in bound or "page" in _module_globals(path)


def test_checker_catches_the_original_bugs(tmp_path):
    """Self-test: the AST analysis must catch the two bug shapes we shipped
    on 2026-12-21, and must NOT flag the legit closure pattern."""
    import textwrap

    # 1. cross-method NameError (monitor.py use_lines shape)
    f1 = tmp_path / "a.py"
    f1.write_text(textwrap.dedent("""
        import flet as ft
        class V:
            def __init__(self):
                use_lines = True
                self.x = use_lines
            def update(self):
                y = use_lines        # BUG: only in __init__ scope
    """))
    probs = _find_problems(f1)
    assert any("use_lines" in x for x in probs), probs

    # 2. bare page in a method (the 13 dialog bugs)
    f2 = tmp_path / "b.py"
    f2.write_text(textwrap.dedent("""
        import flet as ft
        class V:
            def __init__(self, ctx):
                self.page = ctx.page
            def show(self):
                c = ft.Container(width=min(380, (page.width or 400) - 32))
    """))
    probs2 = _find_problems(f2)
    assert any("'page'" in x for x in probs2), probs2

    # 3. legit closure — no false positive
    f3 = tmp_path / "c.py"
    f3.write_text(textwrap.dedent("""
        import flet as ft
        def factory(ctx):
            page = ctx.page
            def on_click(_):
                c = ft.Container(width=min(380, (page.width or 400) - 32))
            return on_click
    """))
    assert _find_problems(f3) == []
