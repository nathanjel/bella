"""Generate independent symbol-table inputs. Each executable row resets the module binding,
calls its outer function and prints one trace, from the innermost use back out to the module.
Numbers identify the binding depth. An empty cell, a missing attribute and a deleted global
are distinguishable. Observing a pass-through scope must not introduce a use of x there.
"""
from __future__ import annotations

from collections.abc import Iterator
from textwrap import indent

PREAMBLE = """# mypy: ignore-errors
import annotationlib

trace = []
__classdict__ = {'x': -101}
def formats(fn):
    for fmt in (annotationlib.Format.VALUE, annotationlib.Format.FORWARDREF, annotationlib.Format.STRING):
        try:
            see(annotationlib.get_annotations(fn, format=fmt)['t'])
        except Exception as error:
            see(type(error).__name__)

def see(value):
    trace.append(value if type(value) is int or type(value) is str else type(value).__name__)

def decorate(value):
    see(value)
    return lambda fn: fn

class Manager:
    def __init__(self, value):
        self.value = value
    def __enter__(self):
        return self.value
    def __exit__(self, *exc):
        pass

class Prepared(type):
    @classmethod
    def __prepare__(mcls, name, bases):
        return {'x': 88}
"""

BIND = {
    "local": "x = N",
    "param": "",
    "for": "for x in [N]: pass",
    "import": "import sys as x",
    "with": "with Manager(N) as x: pass",
    "except": "try: raise ValueError()\nexcept ValueError as x: pass",
    "walrus": "[(x := i) for i in [N]]",
    "function": "def x(): pass",
    "type": "class x: pass",
    "deleted": "x = N\ndel x",
    "late": "",
    "after_def": "",
    "dead": "if False: x = N",
}
FUNCTION = {
    **BIND,
    "named": "(x := N)",
    "try_ndel": "nonlocal x\ntry: del x\nexcept Exception: pass",
    "skip": "",
    "global": "global x",
    "gread": "global x\nsee(x)",
    "gwrite": "global x\nx = N",
    "gdel": "global x\ndel x",
    "nread": "nonlocal x\nsee(x)",
    "nwrite": "nonlocal x\nx = N",
    "ndel": "nonlocal x\ndel x",
    "free": "",
}
EXTRA_CLASS = {
    "cdef": "def x(): pass",
    "calias": "type x = int",
    "chint": "x: int",
    "cparen": "(x): int",
    "cparen_value": "(x): int = N",
    "cdead": "if False: x = N",
    "clate": "",
    "cnamed": "(x := N)",
    "cglobal_del": "global x\ndel x",
    "prepared_local": "x = N",
    "prepared_empty": "",
    "prepared_deleted": "x = N\ndel x",
    "prepared_type": "class x: pass",
    "prepared_import": "import sys as x",
}
CLASS = {
    "class": "",
    "clocal": "x = N",
    "cglobal": "global x",
    "cnonlocal": "nonlocal x",
    "cdeleted": "x = N\ndel x",
    "prepared": "nonlocal x",
    "prepared_global": "global x",
    "prepared_add": "nonlocal x\nx += 10",
    "prepared_del": "nonlocal x\ndel x",
}
EXPRESSIONS = ("lambda", "gen", "list", "set", "dict")
ANNOTATIONS = {
    "bound": "def f[T: x](): pass\nsee(f.__type_params__[0].__bound__)",
    "classbound": "class C[T: x]: pass\nsee(C.__type_params__[0].__bound__)\nsee(getattr(C, 'x', '-'))",
    "alias": "type A = x\nsee(A.__value__)",
    "mixed_alias": "type A = x * 100 + (lambda: x)()\nsee(A.__value__)",
    "mixed_bound": "def f[T: x * 100 + (lambda: x)()](): pass\nsee(f.__type_params__[0].__bound__)",
    "generic_alias": "type A[T] = x\nsee(A.__value__)",
    "annotation": "def f(a: x): pass\nsee(annotationlib.get_annotations(f)['a'])",
    "generic_annotation": "def f[T](a: x): pass\nsee(annotationlib.get_annotations(f)['a'])",
}
READS = {
    "def": "def f(): return x\nsee(f())",
    "body": "class C:\n    see(x)\nsee(getattr(C, 'x', '-'))",
    "default": "def f(a=x): return a\nsee(f())",
    "decorator": "@decorate(x)\ndef f(): pass",
    **ANNOTATIONS,
}
OPS = {"assign": "x = 90\nsee(x)", "delete": "del x\nsee('deleted')", "add": "x += 10\nsee(x)"}


def caught(code: str) -> str:
    return f"try:\n{indent(code, '    ')}\nexcept Exception as error:\n    see(type(error).__name__)"


def expression(kind: str, inner: str, depth: int) -> str:
    """Force even a generator before leaving its parent. All displays have one member."""
    if kind == "lambda":
        return f"(lambda: {inner})()"
    target = "x" if kind.endswith("_x") else f"i{depth}"
    form = kind.removesuffix("_x")
    if target == "x":
        inner = f"({inner}, see(x))[0]"
    clause = f"for {target} in [{depth}]"
    return {
        "gen": f"next(({inner} {clause}))",
        "list": f"[{inner} {clause}][0]",
        "set": f"next(iter({{{inner} {clause}}}))",
        "dict": f"{{0: {inner} {clause}}}[0]",
    }[form]


def bottom(path: tuple[str, ...], depth: int) -> str:
    end = path[-1]
    form, _, site = end.partition("_")
    if site in ("guard", "type_guard"):
        code = expression(form + "_x", "(lambda: see(x))()", depth)
        guard = "see(type(x).__name__) is None" if site == "type_guard" else "x"
        return caught(code.replace("for x in", f"for j in [1] if {guard} for x in"))
    if end.startswith("formats"):
        return _method(end.removeprefix("formats"))
    if end in ("dictcell", "dictsuper"):
        extra = "see(int(__class__ is super().__thisclass__))\n    " if end == "dictsuper" else ""
        return f"def m(self):\n    {extra}see(__classdict__.get('x', -1))\n    see(x)"
    if end in READS:
        return caught(READS[end])
    if "." in end:
        site, declaration, action = end.split(".")
        directive = "" if declaration == "own" else f"{declaration} x\n"
        body = directive + caught(OPS[action])
        if site == "function":
            return f"def f():\n{indent(body, '    ')}\nf()"
        return f"class C:\n{indent(body, '    ')}\nsee(getattr(C, 'x', '-'))"
    inner = "see(x)"
    for i, kind in reversed(list(enumerate(path, depth))):
        inner = expression(kind, inner, i)
    return caught(inner)


def nested(path: tuple[str, ...], depth: int, name: str) -> str:
    kind = path[0]
    if len(path) == 1 or kind not in (*CLASS, *EXTRA_CLASS, *FUNCTION):
        return bottom(path, depth)
    child = nested(path[1:], depth + 1, f"level{depth + 1}")
    if kind in CLASS or kind in EXTRA_CLASS:
        header = "(metaclass=Prepared)" if kind.startswith("prepared") else ""
        class_body = (CLASS | EXTRA_CLASS)[kind].replace("N", str(depth)) + "\n" + child
        if kind == "clate":
            class_body += "\nx = 2"
        if path[-1] in ("dictcell", "dictsuper"):
            return f"class {name}{header}:\n{indent(class_body, '    ')}\n{name}().m()"
        return f"class {name}{header}:\n{indent(class_body, '    ')}\nsee(getattr({name}, 'x', '-'))"
    before = FUNCTION[kind].replace("N", str(depth))
    if kind == "after_def":
        definition, call = child.rsplit("\n", 1)
        child = f"{definition}\nx = {depth}\n{call}"
    body = [before, child]
    if kind == "late":
        body.append(f"x = {depth}")
    if kind not in ("skip", "global"):
        body.append(caught("see(x)"))
    params = f"x={depth}" if kind == "param" else ""
    contents = indent("\n".join(filter(None, body)), "    ")
    return f"def {name}({params}):\n{contents}\n{name}()"


def paths() -> Iterator[tuple[str, ...]]:
    # Each source of a local, across both kinds of declaration and a bypassing class.
    for binding in BIND:
        for middle in ("skip", "global", "cglobal", "clocal", "nwrite"):
            yield binding, middle, "def" if middle != "nwrite" else "function.nonlocal.assign"
    # The same bottom read on both sides of each boundary. Also cross an extra
    # empty level and a fresh binding below a global.
    for middle in (*CLASS, "global", "gread", "gwrite", "gdel", "nread", "nwrite", "ndel", "skip"):
        for end in (*READS, *EXPRESSIONS):
            yield "local", middle, end
        yield "local", middle, "skip", "class", "def"
        yield "local", middle, "param", "lambda"
    for outer in ("local", "deleted", "global", "skip"):
        for middle in ("class", "clocal", "cnonlocal", "cglobal", "global", "skip", "nwrite"):
            for site in ("function", "class"):
                for declaration in ("own", "nonlocal", "global"):
                    for action in OPS:
                        yield outer, middle, f"{site}.{declaration}.{action}"
    # A target that is captured, a target used immediately, and an unrelated target.
    for form in EXPRESSIONS[1:]:
        yield "local", "nread", form + "_guard"
        if form != "gen":
            yield "local", "free", form + "_type_guard"
        for parent in ("free", "nread", "global", "clocal", "cglobal"):
            yield "local", parent, form + "_x", "lambda"
            yield "local", parent, form + "_x"
            yield "local", parent, form, "lambda"
        yield "local", "nread", form + "_x", "gen", "lambda"
        yield "local", "lambda", form, "lambda"
        yield "dead", "skip", form
        yield "dead", form, "list"
    for binding in ("local", "param", "deleted", "dead"):
        for middle in ("cnonlocal", "cglobal", "class"):
            yield binding, middle, "global", "def"
    for kind in ("bound", "alias", "annotation", "generic_annotation"):
        yield "local", "global", "cglobal", kind
        yield "local", "cglobal", "class", kind
        yield "local", "clocal", "class", kind


def invalid() -> Iterator[str]:
    yield "nonlocal x"
    yield "class C:\n    nonlocal x"
    yield "def f[x]():\n    nonlocal x"
    for directive in ("global", "nonlocal"):
        yield f"def f(x):\n    {directive} x"
        for other in ("see(x)", "x = 1", "x: int", "del x", "for x in []: pass",
                      "def x(): pass", "class x: pass", "global x" if directive == "nonlocal" else "nonlocal x"):
            for scope in ("class C:", "def f():"):
                yield f"def outer():\n    x = 1\n    {scope}\n        {other}\n        {directive} x"
        yield f"def f():\n    {directive} x\n    x: int"


def rows() -> Iterator[tuple[str, str]]:
    for index, path in enumerate(dict.fromkeys(paths())):
        label = "/".join(path)
        code = nested(path, 1, f"row{index}")
        # A nonlocal declaration alone takes a cell even when the child below it
        # only reads globals. The class's own code is not directly accessible.
        if path[2:] == ("global", "def"):
            code += f"\nsee(int('x' in row{index}.__code__.co_cellvars))"
        yield label, f"\nx = 0\ntrace.clear()\n{code}\nsee(globals().get('x', '-'))\nprint('{label}', trace)\n"

    for index, (label, code) in enumerate(additional_rows()):
        code = code.replace("ROW", f"extra{index}")
        yield label, f"\nx = 0\ntrace.clear()\n{code}\nprint('{label}', trace)\n"


def _method(params: str) -> str:
    return f"def note{params}(t: x): pass\nformats(note)"


def _ordered() -> Iterator[tuple[str, str]]:
    # PEP 709 and D-68. Keep the enclosing cell tuple on the very same line:
    # in the mixed alias the lambda needs x even when the direct read does not.
    uses = {
        "alias": ANNOTATIONS["alias"],
        "generic": ANNOTATIONS["generic_alias"],
        "bound": ANNOTATIONS["bound"],
        "default": "def f[T = x](): pass\nsee(f.__type_params__[0].__default__)",
        "method": _method(""),
        "mixed": "type A[T] = x * 100 + (lambda: x)()\nsee(A.__value__)",
    }
    for form in EXPRESSIONS[1:]:
        comp = expression(form + "_x", "x", 3)
        for site, use in uses.items():
            for kind, body in (
                ("before", [comp, use]),
                ("after", [use, comp]),
                ("global", ["global x", comp, use]),
                ("nonlocal", ["nonlocal x", comp, use]),
                ("read_first", ["see(x)", comp, use]),
                ("read_last", [comp, use, "see(x)"]),
            ):
                yield f"order/{form}/{kind}/{site}", "\n".join(body)
        yield f"order/{form}/nested/method", f"[{comp} for i in [0]]\n{uses['method']}"
        yield f"order/{form}/deferred", f"{comp}\nb: x"
        yield f"order/{form}/shared", f"a: x\n{comp}\nb: x"
        yield f"order/{form}/both", f"type B = x\nsee(B.__value__)\n{comp}\n{uses['mixed']}"


def _staged() -> Iterator[tuple[str, str]]:
    # Ordinary, generic and shadowing method annotations. Cross deleted cells
    # with deleted class bindings and exercise every form of class definition.
    for outer in ("local", "deleted", "global", "skip"):
        for cls in ("clocal", "cdeleted"):
            for name, params in (("plain", ""), ("generic", "[T]"), ("shadow", "[x]")):
                yield f"stage/{outer}/{cls}/{name}", nested((outer, cls, "formats" + params), 1, "ROW")
    for path in (
        ("local", "prepared_import", "formats[T]"),
        ("named", "cnamed", "formats[T]"),
        ("type", "local", "clocal", "formats[T]"),
        ("param", "prepared_type", "formats[T]"),
        ("param", "import", "clocal", "formats"),
        ("local", "cglobal_del", "deleted", "try_ndel", "prepared_import", "formats[x]"),
    ):
        yield "stage/" + "/".join(path), nested(path, 1, "ROW")
    for cls in ("cdef", "calias", "clate", "chint", "cparen", "cparen_value", "cdead", "cglobal", "cnonlocal",
                "prepared_add", "prepared_global"):
        yield f"stage/{cls}", nested(("local", cls, "formats"), 1, "ROW")


def _layout() -> Iterator[tuple[str, str]]:
    for form in EXPRESSIONS[1:]:
        comp = expression(form, "(x := z)", 1)
        yield f"layout/{form}/walrus", (
            f"def ROW():\n    z: int\n    {comp}\n    y = 0\ntrace.append(ROW.__code__.co_varnames)")
        for place, binding in (("hint", "x: int"), ("later", ""), ("cell", "def read(): return x")):
            for site, expr in (("item", "x"), ("filter", "x"), ("nested", "[x for u in ()]")):
                comp = expression(form, expr, 1)
                if site == "filter":
                    comp = comp.replace("in [1]", "in [1] if x for u in ()")
                body = f"{binding}\n{comp}\ny = 0\nx = 2"
                yield f"layout/{form}/{place}/{site}", (
                    f"def ROW():\n{indent(body, '    ')}\ntrace.append(ROW.__code__.co_varnames)")


def additional_rows() -> Iterator[tuple[str, str]]:
    for label, body in _ordered():
        code = f"def ROW():\n    x = 1\n    class C:\n{indent(body, '        ')}\n"
        if label.endswith(("/deferred", "/shared")):
            code += "    trace.append(C.__annotations__)\n"
        yield label, code + "ROW()\ntrace.append(ROW.__code__.co_cellvars)"
    yield from _staged()
    yield from _layout()
    for cls in ("clocal", "cglobal", "cnonlocal", "class", "cdeleted",
                "prepared_local", "prepared_global", "prepared", "prepared_empty", "prepared_deleted"):
        for mode in ("dictcell", "dictsuper"):
            yield f"implicit/{cls}/{mode}", nested(("local", cls, mode), 1, "ROW")
