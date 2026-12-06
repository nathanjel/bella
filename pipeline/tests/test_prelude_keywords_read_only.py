"""No prelude adds to its `**kwds` or lets it outlive the call (D10, the author's A of 2026-12-06).

A prelude function stands for a C function, which CPython calls with no dictionary of keywords when none is given; the
runtime gives every prelude function called with no keyword one shared empty dictionary for its `**kwds` (call.cpp's
`bind`), where a Python function gets a new one at each call. That is exact while no prelude code can tell the two apart:
none adds an entry to the dictionary or keeps it past the call. On an empty dictionary the operations that take entries away
(`pop`, `popitem`, `clear`, `del`) change nothing and raise what they raise on any empty dictionary, so they are allowed.

The test follows each `**kwds` through the prelude's own code: every use must read it (a truth test, `len`, a subscript, a
membership test, iteration, `items`/`keys`/`values`/`get`/`copy`, a copy by `dict`, `list` and the like, `**kwds` in a
call, the source of another dictionary's `update`, `dict.get(kwds, ...)` and the other reads through `dict`), take entries
away, rebind its name, or hand it positionally to a function of the same file or a method of the same class whose parameter there is held to
the same rules, to a function another prelude passes in under a parameter's name (structseq's `parse=`), held the same way,
or to one of the runtime's primitives that only read it (`READERS`). A local it is assigned to is held to the same rules. A
use under `if kwds:`, or in `kwds if kwds else ...`, may be anything: the dictionary there is not empty, so it is the call's
own. Anything else is a finding: a store into it, an `update` of it or `|=`, a store of it anywhere, a return or yield of it, a
capture by a nested function or a generator expression, a call of anything else with it.

Run under pytest or directly: python3 -m pipeline.tests.test_prelude_keywords_read_only
"""
from __future__ import annotations

import ast
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PRELUDE = ROOT / "runtime" / "prelude"

# the runtime's primitives (C++) that a prelude hands its keywords to, each of which only reads them
READERS = frozenset({"_unpack_keywords", "_cfunction_o", "_cfunction_fastcall"})
READ_CALLS = frozenset({"len", "bool", "list", "tuple", "sorted", "dict", "iter", "set", "frozenset", "isinstance", "type",
                        "id", "repr", "str", "any", "all", "next", "enumerate", "zip", "map", "filter", "reversed"})
READ_METHODS = frozenset({"items", "keys", "values", "get", "copy", "pop", "popitem", "clear", "__contains__", "__len__",
                          "__iter__", "__getitem__"})

Function = ast.FunctionDef | ast.AsyncFunctionDef | ast.Lambda


def _params(fn: Function) -> list[str]:
    a = fn.args
    return [p.arg for p in (*a.posonlyargs, *a.args)]


class _File:
    passed: dict[str, list[tuple[_File, Function]]] = {}   # a parameter's name -> the functions preludes pass under it

    def __init__(self, path: Path) -> None:
        self.path = path
        self.tree = ast.parse(path.read_text(encoding="utf-8"))
        self.parent: dict[ast.AST, ast.AST] = {}
        for node in ast.walk(self.tree):
            for child in ast.iter_child_nodes(node):
                self.parent[child] = node
        self.top: dict[str, Function] = {}
        for node in self.tree.body:
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                self.top[node.name] = node

    def enclosing(self, node: ast.AST, kinds: tuple[type, ...]) -> ast.AST | None:
        while node in self.parent:
            node = self.parent[node]
            if isinstance(node, kinds):
                return node
        return None

    def by_keyword(self) -> None:
        """The functions of this file another one is given as a keyword argument (`parse=_sched_param_new`)."""
        for node in ast.walk(self.tree):
            if isinstance(node, ast.Call):
                for k in node.keywords:
                    if k.arg is not None and isinstance(k.value, ast.Name) and k.value.id in self.top:
                        _File.passed.setdefault(k.arg, []).append((self, self.top[k.value.id]))

    def callee(self, call: ast.Call, at: Function) -> Function | None:
        """The prelude function a call names: one of the file's, one nested in a function around the call, or a method of
        the class around it called through `self` or the class's name."""
        f = call.func
        if isinstance(f, ast.Name):
            scope: ast.AST | None = at
            while scope is not None:
                body = getattr(scope, "body", [])
                for node in body if isinstance(body, list) else []:
                    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == f.id:
                        return node
                scope = self.enclosing(scope, (ast.FunctionDef, ast.AsyncFunctionDef))
            return self.top.get(f.id)
        if isinstance(f, ast.Attribute) and isinstance(f.value, ast.Name):
            cls = self.enclosing(at, (ast.ClassDef,))
            if isinstance(cls, ast.ClassDef) and f.value.id in ("self", "cls", cls.name):
                for node in cls.body:
                    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == f.attr:
                        return node
        return None


def _findings(file: _File, fn: Function, name: str, seen: set[tuple[int, str]]) -> list[str]:
    """Where `name`, a parameter of `fn` that holds a `**kwds` or was handed one, is used otherwise than the rules allow."""
    if (id(fn), name) in seen:
        return []
    seen.add((id(fn), name))
    out: list[str] = []
    where = f"{file.path.name}:{getattr(fn, 'lineno', 0)}"
    for node in ast.walk(fn):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda, ast.GeneratorExp)) and node is not fn:
            if any(isinstance(n, ast.Name) and n.id == name for n in ast.walk(node)) and not _rebinds(node, name):
                out.append(f"{where}: {name} captured at line {node.lineno}")
        if not (isinstance(node, ast.Name) and node.id == name) or _inner(file, node, fn):
            continue
        line = f"{file.path.name}:{node.lineno}"
        if _guarded(file, node, name, fn):
            continue                                     # not empty there, so not the shared dictionary
        if isinstance(node.ctx, ast.Store):
            if isinstance(file.parent[node], ast.AugAssign):
                out.append(f"{line}: {name} changed in place")   # kwds |= ...: dict.__ior__ writes it
            continue                                     # the name rebound: what it held is not touched
        if isinstance(node.ctx, ast.Del):
            continue
        par = file.parent[node]
        if isinstance(par, ast.keyword) and par.arg is None:
            continue                                     # **name: the callee gets a dictionary of its own
        if isinstance(par, ast.Attribute):
            call = file.parent.get(par)
            if par.attr in READ_METHODS and isinstance(call, ast.Call) and call.func is par:
                continue
            out.append(f"{line}: {name}.{par.attr}")
            continue
        if isinstance(par, ast.Subscript) and par.value is node:
            if isinstance(par.ctx, (ast.Load, ast.Del)):
                continue
            out.append(f"{line}: {name}[...] stored")
            continue
        if isinstance(par, ast.Assign) and par.value is node and len(par.targets) == 1 and isinstance(par.targets[0], ast.Name) \
                and par.targets[0].id not in _declared(fn):
            out += _findings(file, fn, par.targets[0].id, seen)   # a local that holds it: held the same way
            continue
        if isinstance(par, ast.IfExp) and par.test is not node:
            out.append(f"{line}: {name} as the value of a conditional expression")
            continue
        if isinstance(par, (ast.Compare, ast.UnaryOp, ast.BoolOp, ast.IfExp, ast.If, ast.While, ast.Assert)):
            if isinstance(par, ast.BoolOp) and not _tested(file, par):
                out.append(f"{line}: {name} as the value of `and`/`or`")
            continue
        if isinstance(par, (ast.For, ast.comprehension)) and par.iter is node:
            continue
        if isinstance(par, ast.Call) and node in par.args:
            f, i = par.func, par.args.index(node)
            if isinstance(f, ast.Name) and (f.id in READ_CALLS or f.id in READERS):
                continue
            if isinstance(f, ast.Attribute) and isinstance(f.value, ast.Name) and f.value.id == "dict" and f.attr in READ_METHODS \
                    and i == 0:
                continue                                 # dict.get(kwds, ...): a read through the type
            if isinstance(f, ast.Name) and f.id in _File.passed and f.id in _enclosing_params(file, fn):
                for other, given in _File.passed[f.id]:  # a function a prelude passes in under the parameter's name
                    params = _params(given)
                    if i < len(params):
                        out += _findings(other, given, params[i], seen)
                    else:
                        out.append(f"{line}: {name} handed to {f.id}, which {other.path.name} gives fewer parameters")
                continue
            if isinstance(f, ast.Attribute) and f.attr == "update" and (f.value is not node) and not (
                    isinstance(f.value, ast.Name) and f.value.id == "dict" and i == 0):
                continue                                 # another dictionary's update from it
            callee = file.callee(par, fn)
            if callee is not None and not any(isinstance(a, ast.Starred) for a in par.args[:i + 1]):
                params = _params(callee)
                if isinstance(f, ast.Attribute) and f.value.id in ("self", "cls") and params:   # type: ignore[attr-defined]
                    params = params[1:]
                if i < len(params):
                    out += _findings(file, callee, params[i], seen)
                    continue
            out.append(f"{line}: {name} handed to {ast.unparse(f)}")
            continue
        out.append(f"{line}: {name} in {type(par).__name__}")
    return out


def _guarded(file: _File, node: ast.AST, name: str, fn: Function) -> bool:
    """A use under `if name:` (in the body) or in `name if name else ...`: the dictionary there is not empty."""
    child, scope = node, file.parent.get(node)
    while scope is not None and scope is not fn:
        test = getattr(scope, "test", None)
        if isinstance(scope, ast.IfExp) and child is scope.body or isinstance(scope, ast.If) and child in scope.body:
            if isinstance(test, ast.Name) and test.id == name:
                return True
        child, scope = scope, file.parent.get(scope)
    return False


def _declared(fn: Function) -> set[str]:
    """The names a function declares global or nonlocal: a store there keeps the value past the call."""
    return {n for node in ast.walk(fn) if isinstance(node, (ast.Global, ast.Nonlocal)) for n in node.names}


def _enclosing_params(file: _File, fn: Function) -> set[str]:
    """The parameters of the function and of the functions around it, whose values a call there may name."""
    names: set[str] = set()
    scope: ast.AST | None = fn
    while isinstance(scope, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)):
        names.update(_params(scope))
        scope = file.enclosing(scope, (ast.FunctionDef, ast.AsyncFunctionDef))
    return names


def _rebinds(fn: ast.AST, name: str) -> bool:
    """A nested function whose own parameter has the name: the name there is not the dictionary."""
    return isinstance(fn, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)) and name in (
        [p.arg for p in (*fn.args.posonlyargs, *fn.args.args, *fn.args.kwonlyargs)]
        + [x.arg for x in (fn.args.vararg, fn.args.kwarg) if x is not None])


def _inner(file: _File, node: ast.AST, fn: Function) -> bool:
    """A use inside a nested function, reported as a capture or belonging to the nested function's own name."""
    scope = file.enclosing(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda, ast.GeneratorExp))
    return scope is not fn


def _tested(file: _File, boolop: ast.BoolOp) -> bool:
    """An `and`/`or` whose value is only tested for truth, so the dictionary itself goes nowhere."""
    par = file.parent[boolop]
    return isinstance(par, (ast.If, ast.While, ast.Assert, ast.UnaryOp, ast.IfExp)) and getattr(par, "test", par) is boolop \
        or isinstance(par, ast.UnaryOp) or (isinstance(par, ast.BoolOp) and _tested(file, par))


def findings(prelude: Path = PRELUDE) -> tuple[int, list[str]]:
    count, out = 0, []
    _File.passed = {}
    files = [_File(path) for path in sorted(prelude.glob("*.py"))]
    for file in files:
        file.by_keyword()
    seen: set[tuple[int, str]] = set()
    for file in files:
        for fn in ast.walk(file.tree):
            if isinstance(fn, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)) and fn.args.kwarg is not None:
                count += 1
                out += _findings(file, fn, fn.args.kwarg.arg, seen)
    return count, sorted(set(out))


def test_no_prelude_adds_to_its_keywords_or_keeps_them() -> None:
    count, found = findings()
    assert count > 1000, count                           # the preludes were read
    assert not found, "\n".join(found)


# each forbidden shape once, and each allowed one, so that the audit is seen to look
FORBIDDEN = {
    "set": "def f(*args, **kwds):\n    kwds['x'] = 1\n",
    "update": "def f(*args, **kwds):\n    kwds.update(a=1)\n",
    "setdefault": "def f(*args, **kwds):\n    kwds.setdefault('a', 1)\n",
    "ior": "def f(*args, **kwds):\n    kwds |= {'a': 1}\n",
    "kept": "def f(self, **kwds):\n    self.kw = kwds\n",
    "returned": "def f(**kwds):\n    return kwds\n",
    "in a tuple": "def f(**kwds):\n    return (kwds,)\n",
    "captured": "def f(**kwds):\n    return lambda: kwds\n",
    "generator expression": "def f(**kwds):\n    return (k for k in kwds)\n",
    "handed on": "def f(g, **kwds):\n    g(kwds)\n",
    "a helper keeps it": "def keep(d):\n    global K\n    K = d\n\ndef f(**kwds):\n    keep(kwds)\n",
    "an alias written": "def f(**kwds):\n    d = kwds\n    d['x'] = 1\n",
    "the value of a conditional": "def f(self, **kwds):\n    self.kw = kwds if self else {}\n",
    "the value of or": "def f(self, **kwds):\n    self.kw = kwds or None\n",
}
ALLOWED = {
    "reads": "def f(*args, **kwds):\n    if kwds and len(kwds) == 1 and 'x' in kwds:\n        return kwds['x'], kwds.get('y'), list(kwds)\n",
    "taken away": "def f(**kwds):\n    kwds.pop('x', None)\n    del kwds['y']\n",
    "splatted": "def f(g, **kwds):\n    return g(**kwds)\n",
    "a source": "def f(**kwds):\n    d = {}\n    d.update(kwds)\n    dict.update(d, kwds)\n    return dict.get(kwds, 'x')\n",
    "a reading helper": "def read(d):\n    return len(d)\n\ndef f(**kwds):\n    return read(kwds)\n",
    "not empty there": "def f(self, **kwds):\n    if kwds:\n        self.kw = kwds\n    self.other = kwds if kwds else {}\n",
    "rebound": "def f(g, **kwds):\n    kwds = dict(kwds)\n    return g(**kwds)\n",
}
# the audit does not follow the order of statements: a write through the name after it is rebound is a finding too (the
# rule's price; no prelude needs it)


def test_the_audit_finds_each_forbidden_use() -> None:
    import tempfile
    for label, text in (*FORBIDDEN.items(), *ALLOWED.items()):
        with tempfile.TemporaryDirectory() as tmp:
            Path(tmp, "p.py").write_text(text, encoding="utf-8")
            _, found = findings(Path(tmp))
        assert bool(found) == (label in FORBIDDEN), (label, found)


if __name__ == "__main__":
    test_the_audit_finds_each_forbidden_use()
    n, f = findings()
    print(n, "functions with **kwds;", len(f), "findings")
    print("\n".join(f))
