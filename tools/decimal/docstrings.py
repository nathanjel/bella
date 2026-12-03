#!/usr/bin/env python3
"""The docstrings of runtime/prelude/_decimal.py, from the C module of the CPython running this script (the pin, 3.15.2): the
module's functions, the methods, class methods and getsets of Decimal, Context, SignalDictMixin and ContextManager. A slot's
wrapper and __new__ are the runtime's to present, and the types' own docs come from the names table; neither is written here.

    python3 -I tools/decimal/docstrings.py            write them into the prelude
    python3 -I tools/decimal/docstrings.py --check    compile the prelude and compare every such __doc__ with the C module's

A docstring is written flush left after its first line, as CPython's are, so that the compiler's dedent leaves it as it is.
"""
from __future__ import annotations

import ast
import sys
from pathlib import Path
from typing import TYPE_CHECKING, Any

sys.path.insert(0, str(Path(__file__).resolve().parent))

if TYPE_CHECKING:                                # mypy reads this directory as the package tools.decimal
    from tools.decimal import harness
else:
    import harness

DOCUMENTED = ("method_descriptor", "classmethod_descriptor", "getset_descriptor")
CLASSES = ("Decimal", "Context", "SignalDictMixin", "ContextManager")


def c_classes() -> dict[str, type]:
    import _decimal
    context = _decimal.Context()
    return {"Decimal": _decimal.Decimal, "Context": _decimal.Context, "SignalDictMixin": type(context.flags).__mro__[1],
            "ContextManager": type(_decimal.localcontext())}


def wanted() -> dict[tuple[str, str], str | None]:
    """(class or "", name) -> CPython's docstring, for every documented function the prelude defines."""
    import _decimal
    out: dict[tuple[str, str], str | None] = {}
    tree = ast.parse(harness.PRELUDE.read_text())
    classes = c_classes()
    for node in tree.body:
        if isinstance(node, ast.FunctionDef) and not node.name.startswith("_") or (
                isinstance(node, ast.FunctionDef) and node.name == "__getattr__"):
            out[("", node.name)] = getattr(_decimal, node.name).__doc__
        if isinstance(node, ast.ClassDef) and node.name in CLASSES:
            own = vars(classes[node.name])
            for item in node.body:
                if not isinstance(item, ast.FunctionDef) or item.name not in own:
                    continue
                if type(own[item.name]).__name__ not in DOCUMENTED:
                    continue
                if any(isinstance(d, ast.Attribute) and d.attr == "setter" for d in item.decorator_list):
                    continue                     # a property's doc is its getter's
                out[(node.name, item.name)] = own[item.name].__doc__
    return out


def dedented(doc: str) -> bool:
    """Whether the compiler's dedent of a docstring (lines after the first, blank ones aside) would change it."""
    rest = [line for line in doc.split("\n")[1:] if line.strip()]
    return bool(rest) and all(line[0] in " \t" for line in rest)


def assigned(body: list[ast.stmt], name: str) -> ast.Assign | None:   # `name.__doc__ = "..."` in the same body
    for stmt in body:
        if (isinstance(stmt, ast.Assign) and len(stmt.targets) == 1 and isinstance(stmt.targets[0], ast.Attribute)
                and stmt.targets[0].attr == "__doc__" and isinstance(stmt.targets[0].value, ast.Name)
                and stmt.targets[0].value.id == name):
            return stmt
    return None


def literal(doc: str, indent: str) -> list[str]:
    text = doc.replace("\\", "\\\\").replace('"""', '\\"\\"\\"')
    lines = text.split("\n")
    lines[0] = indent + '"""' + lines[0]
    lines[-1] += '"""'
    return [line + "\n" for line in lines]


def write() -> None:
    source = harness.PRELUDE.read_text()
    lines = source.splitlines(keepends=True)
    docs = wanted()
    edits: list[tuple[int, int, list[str]]] = []   # (first line, past the last line, new lines), 0-based
    tree = ast.parse(source)
    for node in tree.body:
        functions: list[tuple[str, ast.FunctionDef, list[ast.stmt]]] = []
        if isinstance(node, ast.FunctionDef):
            functions.append(("", node, tree.body))
        elif isinstance(node, ast.ClassDef):
            functions += [(node.name, f, node.body) for f in node.body if isinstance(f, ast.FunctionDef)]
        for owner, f, body in functions:
            if (owner, f.name) not in docs:
                continue
            doc = docs[(owner, f.name)]
            first = f.body[0]
            if doc is not None and dedented(doc):   # given by assignment after the def, which the file must have
                target = assigned(body, f.name)
                if target is None:
                    raise SystemExit(f"{owner}.{f.name}: its docstring needs `{f.name}.__doc__ = ...` after the def")
                assert target.value.end_lineno is not None
                value = literal(doc, "")
                prefix = lines[target.value.lineno - 1][:target.value.col_offset]
                suffix = lines[target.value.end_lineno - 1][target.value.end_col_offset:]
                value[0] = prefix + value[0]
                value[-1] = value[-1].rstrip("\n") + suffix
                edits.append((target.value.lineno - 1, target.value.end_lineno, value))
                doc = None
            indent = " " * first.col_offset
            has_doc = (isinstance(first, ast.Expr) and isinstance(first.value, ast.Constant)
                       and isinstance(first.value.value, str))
            new = literal(doc, indent) if doc is not None else []
            if has_doc:
                assert first.end_lineno is not None
                edits.append((first.lineno - 1, first.end_lineno, new))
            elif new:
                edits.append((first.lineno - 1, first.lineno - 1, new))
    for start, end, new in sorted(edits, reverse=True):
        lines[start:end] = new
    harness.PRELUDE.write_text("".join(lines))
    print(f"{len(edits)} docstrings written")


def check() -> int:
    prelude = harness.load_prelude()
    docs = wanted()
    ns: dict[str, Any] = {name: getattr(prelude, name) for name in dir(prelude)}
    ns["SignalDictMixin"] = type(prelude.Context().flags).__mro__[1]
    ns["ContextManager"] = type(prelude.localcontext())
    bad = 0
    for (owner, name), want in sorted(docs.items()):
        obj = vars(ns[owner])[name] if owner else ns[name]
        got = obj.__doc__
        if got != want:
            bad += 1
            print(f"{owner}.{name}: {got!r:.80} != {want!r:.80}")
    print(f"docstrings: {len(docs)}, differences: {bad}")
    return 1 if bad else 0


if __name__ == "__main__":
    if sys.argv[1:] == ["--check"]:
        sys.exit(check())
    write()
    sys.exit(0)
