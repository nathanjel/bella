"""Programs for D-68/D-71. Print the batch with python -m tools.tests.comprehension_scopes.

Each case records the types seen by read(), the value visible in the code that
ran the comprehension, the original outer value and any exception. The two
values matter separately. On 3.15.2 work can see 7 while outer still sees 37.
"""

import re
from collections.abc import Iterator
from dataclasses import dataclass
from textwrap import indent


@dataclass(frozen=True)
class Case:
    name: str
    source: str
    comp: str
    deferred: bool
    beside: bool = False

    def sites(self, types: list[str], after: list[int]) -> list[tuple[str, int, int]]:
        def site(code: str, offset: int) -> tuple[str, int, int]:
            return code, self.source.count("\n", 0, offset) + 1, offset - self.source.rfind("\n", 0, offset)

        sites = []
        # A read before binding can abort the comprehension before the
        # sibling is called. D-68 still flags the nested reader's shape.
        if "cell" in types or after == [7] or self.beside:
            sites.append(site("D-68", self.source.index(self.comp)))
        if "cell" in types or self.deferred:
            sites.append(site("D-71", self.source.index("read(y)") + len("read(")))
        return sites


def program(kind: str, name: str, *, place: str = "body", owner: str = "plain",
            capture: str = "(lambda: y)()", clauses: str = "for i in [1] if read(y) for y in [7]",
            deferred: bool = False) -> Case:
    comp = {"list": f"[{capture} {clauses}]", "set": f"{{{capture} {clauses}}}",
            "dict": f"{{0: {capture} {clauses}}}"}[kind]
    statement = {
        "body": comp,
        "lambda": f"(lambda: ({comp}, after.append(y)))()",
        "default": f"(lambda a={comp}: a)()",
        "keyword": f"(lambda *, a={comp}: a)()",
        "def": f"def f(a={comp}): pass",
        "decorator": f"@({comp}, lambda f: f)[1]\ndef f(): pass",
        "base": f"class C(({comp}, object)[1]): pass",
        "first": f"list(a for a in {comp})",
        "later": f"list(after.append(y) for a in [0] for b in {comp})",
        "gen": f"list(({comp}, after.append(y)) for a in [0])",
        "nested": f"[{comp} for a in [0]]",
        "class": "class C:\n" + indent(f"{comp}\nafter.append(y)", "    "),
        "async": comp,
    }[place]
    pre, post = {
        "plain": ("", "after.append(y)"),
        "nonlocal": ("nonlocal y", "def probe(): return y\nafter.append(probe())"),
        "child": ("def child(): return y", "after.append(child())"),
        "parameter": ("(lambda y: y)(10)", ""),
        "sibling": ("def child():\n    y = 10\n    return y", ""),
        "local": ("y = 37", "after.append(y)"),
        "walrus": ("(lambda: (y := 10))()", ""),
        "absent": ("", ""),
    }[owner]
    if place in {"lambda", "later", "gen", "class"}:
        post = ""  # these scopes make their own observation
    # def is a statement. Exercise a nested def reached through a closure made
    # inside the comprehension, and a def that reads the owner's y directly.
    if capture == "factory(lambda: y)()":
        pre = "def factory(get):\n    def nested(): return get()\n    return nested"
    if capture == "nested()":
        pre = "def nested(): return y"
    body = "\n".join(part for part in (pre, statement, post) if part)
    run = "work()"
    helpers = ""
    if place == "async":
        helpers = ("    async def items(v): yield v\n"
                   "    async def identity(v): return v\n")
        run = "try: work().send(None)\nexcept StopIteration: pass"
    label = f"{kind}_{name}"
    source = f"""def case_{label}():
    y = 37
    seen = []
    after = []
    d = {{}}
    def read(value):
        seen.append(type(value).__name__)
        return value
{helpers}    {'async ' if place == 'async' else ''}def work():
{indent(body, '        ')}
    error = ''
    try:
{indent(run, '        ')}
    except Exception as exc:
        error = type(exc).__name__
    print(('{label}', seen, after, y, error))
case_{label}()
"""
    return Case(label, source, comp, deferred, beside=owner == "child")


def cases() -> Iterator[Case]:
    for kind in ("list", "set", "dict"):
        for suffix, clauses in (("early", "for i in [1] if read(y) for y in [7]"), ("late", "for y in [7]")):
            for place in ("body", "lambda", "default", "keyword", "def", "decorator", "base",
                          "first", "later", "gen", "nested", "class", "async"):
                yield program(kind, f"{place}_{suffix}", place=place, clauses=clauses)
            for owner in ("nonlocal", "child", "parameter", "sibling", "local", "walrus", "absent"):
                yield program(kind, f"{owner}_{suffix}", owner=owner, clauses=clauses)
            for name, capture in {
                "nested_def": "factory(lambda: y)()",
                "sibling_def": "nested()",
                "generator": "next(y for a in [1])",
                "parameter_capture": "(lambda y: y)(7)",
                "default_capture": "(lambda y=y: y)()",
                "gen_first": "next(a for a in [y])",
                "walrus_capture": "(lambda: (y := 7))()",
                "walrus_outer": "(v := (lambda: y)())",
                "inlined": "[y for a in [0]][0]",
                "through_lambda": "(lambda: (lambda: y)())()",
                "same_line": "((lambda y: y)(1), (lambda: y)())[1]",
            }.items():
                yield program(kind, f"{name}_{suffix}", capture=capture, clauses=clauses)
        for name, read in {
            "direct": "read(y)",
            "lambda": "(lambda: read(y))()",
            "gen": "next(read(y) for j in [1])",
            "list": "[read(y) for j in [1]][0]",
            "set": "next(iter({read(y) is not None for j in [1]}))",
            "dict": "{0: read(y) for j in [1]}[0]",
            "local": "(lambda: ((y := 1), read(y))[1])()",
            "shadow": "(lambda y: read(y))(1)",
            "default": "(lambda y=read(y): y)()",
            "first": "next(j for j in [read(y)])",
        }.items():
            for position, clauses in {
                "condition": f"for i in [1] if {read} for y in [7]",
                "target": f"for d[{read} is None] in [1] for y in [7]",
                "middle": f"for i in [1] for j in [{read}] for y in [7]",
                "binding": f"for i in [1] for y in [({read}, 7)[1]]",
                "before": f"for d[{read} is None], y in [(1, 7)]",
                "after": f"for y, d[{read} is None] in [(7, 1)]",
                "outside": f"for y in [({read}, 7)[1]]",
            }.items():
                # Assignment expressions cannot occur in a comprehension iterable.
                if name == "local" and position in {"middle", "binding", "outside"}:
                    continue
                yield program(kind, f"{position}_{name}", clauses=clauses)
        yield program(kind, "async_first", place="async", clauses="async for i in items(1) if read(y) for y in [7]")
        yield program(kind, "async_last", place="async", clauses="for i in [1] if read(y) async for y in items(7)")
        yield program(kind, "await", place="async", capture="await identity((lambda: y)())")
        yield program(kind, "deferred_gen", capture="next(g)",
                      clauses="for i in [1] if (g := (read(y) for j in [1])) for y in [7]", deferred=True)
        yield program(kind, "deferred", capture="g()", clauses="for i in [1] if (g := lambda: read(y)) for y in [7]",
                      deferred=True)


@dataclass(frozen=True)
class NestedCase:
    name: str
    source: str
    comp: str
    use: str

    def position(self) -> tuple[int, int]:
        offset = self.source.index(self.comp)
        return self.source.count("\n", 0, offset) + 1, offset - self.source.rfind("\n", 0, offset)


def nested_program(kind: str, capture: bool, reader: str = "def", binding: str = "local",
                   owner: str = "plain", place: str = "body", call: str = "after") -> NestedCase:
    """Observe the nested read independently of a direct read by work."""
    label = "_".join((kind, "capture" if capture else "bare", reader, binding, owner, place, call))
    child, invoke = {
        "def": ("def child(): return y", "child()"),
        "lambda": ("child = lambda: y", "child()"),
        "generator": ("child = (y for j in [1])", "next(child)"),
        "method": ("class C:\n    y = 81\n    def child(): return y", "C.child()"),
        "deep": ("def child():\n    def inner(): return y\n    return inner()", "child()"),
        "declare": ("def child():\n    nonlocal y", "child()"),
        "store": ("def child():\n    nonlocal y\n    y = 81", "child()"),
        "update": ("def child():\n    nonlocal y\n    y += 1", "child()"),
        "nonlocal": ("def child():\n    nonlocal y\n    return y", "child()"),
        "shadow": ("def child():\n    y = 81\n    return y", "child()"),
    }[reader]
    observe = f"seen.append({invoke})"
    value = "(lambda: y)()" if capture else "y"
    if call == "inside":
        value = f"({value}, {observe})[0]"
    clause = f"{value} for y in [7]"
    comp = {"list": f"[{clause}]", "set": f"{{{clause}}}", "dict": f"{{0: {clause}}}",
            "gen": f"({clause})"}[kind]
    run = f"list{comp}" if kind == "gen" else comp
    statement = {
        "body": run,
        "default": f"(lambda a={run}: a)()",
        "nested": f"[{run} for i in [1]]",
        "gen": f"list({run} for i in [1])",
        "first": f"list(i for i in {run})",
    }[place]
    body = [
        {"plain": "", "read": "", "assign": "y = 63", "param": "", "nonlocal": "nonlocal y"}[owner],
        child if call != "later" else "",
        observe if call == "before" else "",
        statement,
        child if call == "later" else "",
        observe if call in {"after", "later"} else "",
        "direct.append(y)" if owner == "read" else "",
    ]
    work = "def work(" + ("y=63" if owner == "param" else "") + "):\n"
    work += indent("\n".join(filter(None, body)), "    ")
    if binding == "class":
        # Class locals are skipped. A distinct global keeps the read resolvable in L1.
        work = "class Holder:\n    y = 81\n" + indent(work, "    ") + "\nHolder.work()"
    else:
        work += "\nwork()"
    if binding == "nonlocal":
        work = "def middle():\n    nonlocal y\n" + indent(work, "    ") + "\nmiddle()"
    pre = "y = 37" if binding in {"local", "nonlocal"} else ""
    observations = "seen, direct"
    if binding == "builtin":
        observations = "[getattr(v, '__name__', v) for v in seen], [getattr(v, '__name__', v) for v in direct]"
    source = f"""def case_{label}({'y=37' if binding == 'param' else ''}):
    {pre}
    seen = []
    direct = []
    error = ''
    try:
{indent(work, '        ')}
    except Exception as exc:
        error = type(exc).__name__
    print(('{label}', {observations}, error, {'y' if binding in {'local', 'param', 'nonlocal'} else 'None'}))
case_{label}()
"""
    if binding in {"global", "class"}:
        source = "y = 53\n" + source
    if binding == "builtin":
        source, comp = (re.sub(r"\by\b", "len", s) for s in (source, comp))
    return NestedCase(label, source, comp, reader)


def nested_cases() -> Iterator[NestedCase]:
    for kind in ("list", "set", "dict", "gen"):
        for capture in (False, True):
            for reader in ("def", "lambda", "generator", "method", "deep"):
                for binding in ("local", "param", "nonlocal", "global", "builtin", "class"):
                    yield nested_program(kind, capture, reader, binding)
                for place in ("default", "nested", "gen", "first"):
                    yield nested_program(kind, capture, reader, place=place)
                for owner in ("read", "assign", "param"):
                    yield nested_program(kind, capture, reader, owner=owner)
                for call in ("before", "inside"):
                    yield nested_program(kind, capture, reader, call=call)
            for reader in ("declare", "store", "update", "nonlocal", "shadow"):
                yield nested_program(kind, capture, reader)
            yield nested_program(kind, capture, call="later")


@dataclass(frozen=True)
class UseCase(NestedCase):
    binding: str
    owner: str
    capture: bool

    def last(self) -> str:
        return self.name.removesuffix("_first") + "_last" if self.name.endswith("_first") else self.name

    def global_l1(self) -> tuple[str, list[int], list[int], str, int] | None:
        # Recorded on L1 for all 120 global declarations with an enclosing local.
        # Even with the binding comprehension replaced by pass, L1 looks past
        # work's global declaration in these child scopes. CPython reads 53.
        if self.owner == "global" and self.binding in {"outer", "deep"}:
            return self.name, [37], [], "", 37
        return None


_READS = {
    "list": "seen.append([y for i in [2]][0])",
    "set": "seen.append(next(iter({y for i in [2]})))",
    "dict": "seen.append({0: y for i in [2]}[0])",
    "generator": "seen.append(next(y for i in [2]))",
    "def": "def child(): return y\nseen.append(child())",
    "class": "class Child:\n    value = y\nseen.append(Child.value)",
}
_WRITES = {"store": "y = 81", "readback": "y = 81\nreturn y", "update": "y += 1", "delete": "del y"}


def _use_program(kind: str, binding: str, owner: str, use: str, before: bool, capture: bool) -> UseCase:
    label = "_".join((kind, "capture" if capture else "bare", binding, owner, use, "first" if before else "last"))
    value = "(lambda: y)()" if capture else "y"
    clause = f"{value} for y in [7]"
    comp = {"list": f"[{clause}]", "set": f"{{{clause}}}", "dict": f"{{0: {clause}}}"}[kind]
    if use in _WRITES:
        observe = "def child():\n    nonlocal y\n" + indent(_WRITES[use], "    ") + "\nseen.append(child())"
    else:
        observe = _READS[use]
    pre = {"before": "direct.append(y)", "assign": "y = 63",
           "nonlocal": "nonlocal y", "global": "global y"}.get(owner, "")
    body = (pre, observe if before else "", comp, "direct.append(y)" if owner == "after" else "",
            "" if before else observe)
    work = f"def work({'y=63' if owner == 'param' else ''}):\n"
    work += indent("\n".join(filter(None, body)), "    ")
    if binding == "class":
        work = "class Holder:\n    y = 91\n" + indent(work, "    ") + "\nHolder.work()"
    else:
        work += "\nwork()"
    if binding == "deep":
        work = "def middle():\n" + indent(work, "    ") + "\nmiddle()"
    source = f"""y = 53
def case_{label}():
    {'y = 37' if binding in {'outer', 'deep'} else ''}
    seen = []
    direct = []
    error = ''
    try:
{indent(work, '        ')}
    except Exception as exc:
        error = type(exc).__name__
    try:
        outer = y
    except NameError as exc:
        outer = type(exc).__name__
    print(('{label}', seen, direct, error, outer))
case_{label}()
"""
    return UseCase(label, source, comp, use, binding, owner, capture)


def use_cases() -> Iterator[UseCase]:
    """Keep reading and binding in separate expressions. Observe even a silent write or deletion."""
    for kind in ("list", "set", "dict"):
        for binding in ("outer", "deep", "global", "class"):
            enclosing = binding in {"outer", "deep"}
            for owner in ("plain", "before", "after", "assign", "param", "nonlocal", "global"):
                if owner == "nonlocal" and not enclosing:
                    continue
                # A nonlocal write needs a function binding visible to the child.
                can_write = owner in {"assign", "param"} or (enclosing and owner != "global")
                for use in (*_READS, *_WRITES):
                    if use in _WRITES and not can_write:
                        continue
                    for capture in (False, True):
                        yield _use_program(kind, binding, owner, use, False, capture)
                        if use in {"list", "set", "dict", "generator"}:
                            yield _use_program(kind, binding, owner, use, True, capture)


_ANNOTATIONS = {
    "method": ("def f(a: y): pass", 'C.f.__annotations__["a"]'),
    "return": ("async def f() -> y: pass", 'C.f.__annotations__["return"]'),
    "field": ("b: y", 'C.__annotations__["b"]'),
    "generic": ("def f[T](a: y): pass", 'C.f.__annotations__["a"]'),
    "bound": ("def f[T: y](): pass", "C.f.__type_params__[0].__bound__"),
    "default": ("def f[T = y](): pass", "C.f.__type_params__[0].__default__"),
    "alias": ("type A = y", "C.A.__value__"),
    "mixed": ("type A[T] = y * 100 + (lambda: y)()", "C.A.__value__"),
    "lambda": ("type A = (lambda: y)()", "C.A.__value__"),
    "body": ("def f(): return y", "C.f()"),
}


def annotation_cases() -> Iterator[NestedCase]:
    """Compare with the very same class without the target, including shared class annotations."""
    for kind, comp in (("list", "[y for y in [7]]"), ("set", "{y for y in [7]}"),
                       ("dict", "{y: y for y in [7]}"), ("gen", "(y for y in [7])")):
        for use, (statement, read) in _ANNOTATIONS.items():
            for order, pre in (("before", ""), ("after", ""), ("global", "global y"), ("nonlocal", "nonlocal y"),
                               ("local", "y = 81"), ("read", "y"), ("shared", "a: int"), ("module", ""),
                               ("nested", ""), ("capture", ""), ("previous", "type Earlier = y")):
                # Capturing a class comprehension target also affects nested functions' cells (a separate NameError).
                if order == "capture" and use in {"lambda", "mixed", "body"}:
                    continue
                label = f"{kind}_{use}_{order}"
                target = comp.replace("y for", "(lambda: y)() for") if order == "capture" else comp
                run = f"[{target} for i in [1]]" if order == "nested" else target
                rows = (statement, run) if order == "after" else (run, statement)
                body = "\n".join(filter(None, (pre, *rows)))
                source = f"""y = 53
def case_{label}({'y=37' if order != 'module' else ''}):
    class C:
{indent(body, '        ')}
    print(('{label}', [{read}], [], '', y))
case_{label}()
"""
                yield NestedCase(label, source, target, use)


_CLASS_READERS = {
    "method": ("def f(): return $y", "C.f()"),
    "classmethod": ("@classmethod\ndef f(cls): return $y", "C.f()"),
    "inner": ("class K:\n    def f(): return $y", "C.K.f()"),
    "layer": ("class K:\n    y = 81\n    def f(): return $y", "C.K.f()"),
    "class_read": ("def f():\n    class K: value = $y\n    return K.value", "C.f()"),
    "list": ("def f(): return [$y for i in [1]][0]", "C.f()"),
    "generator": ("def f(): return next($y for i in [1])", "C.f()"),
    "sibling": ("g = ($y for i in [1])", "next(C.g)"),
    "defer": ("g = (lambda: $y for i in [1])", "next(C.g)()"),
    "alias": ("def f():\n    type A = $y\n    return A.__value__", "C.f()"),
    "annotation": ('def f():\n    def g(a: $y): pass\n    return g.__annotations__["a"]', "C.f()"),
    "bound": ("def f():\n    def g[T: $y](): pass\n    return g.__type_params__[0].__bound__", "C.f()"),
    "generic": ("def f[T](): return $y", "C.f()"),
    "nested": ("def f():\n    def child(): return $y\n    return child()", "C.f()"),
    "lambda": ("f = lambda: $y", "C.f()"),
    "property": ("@property\ndef f(self): return $y", "C().f"),
    "shadow": ("def f(y=81): return $y", "C.f()"),
    "global": ("def f():\n    global y\n    return $y", "C.f()"),
}
_PARAMETERS = {
    "alias": ("type A[y] = $y", "C.A", "C.A.__value__"),
    "pack": ("type A[*y] = $y", "C.A", "C.A.__value__"),
    "spec": ("type A[**y] = $y", "C.A", "C.A.__value__"),
    "list": ("type A[y] = [$y for i in [1]][0]", "C.A", "C.A.__value__"),
    "generator": ("type A[y] = next($y for i in [1])", "C.A", "C.A.__value__"),
    "nested_return": ("def f[y]() -> (lambda: $y)(): pass", "C.f", 'C.f.__annotations__["return"]'),
    "constraint": ("class K[y, T: ($y, int)]: pass", "C.K", "C.K.__type_params__[1].__constraints__[0]"),
    "self_bound": ("class K[y: $y]: pass", "C.K", "C.K.__type_params__[0].__bound__"),
    "self_default": ("class K[y = $y]: pass", "C.K", "C.K.__type_params__[0].__default__"),
    "forward": ("class K[T: $y, y]: pass", "C.K", "C.K.__type_params__[0].__bound__"),
    "method_body": ("class K[y]:\n    def f(): return $y", "C.K", "C.K.f()"),
    "lambda": ("type A[y] = (lambda: $y)()", "C.A", "C.A.__value__"),
    "bound": ("type A[y, T: $y] = T", "C.A", "C.A.__type_params__[1].__bound__"),
    "default": ("type A[y, T = $y] = T", "C.A", "C.A.__type_params__[1].__default__"),
    "argument": ("def f[y](a: $y): pass", "C.f", 'C.f.__annotations__["a"]'),
    "return": ("async def f[y]() -> $y: pass", "C.f", 'C.f.__annotations__["return"]'),
    "method_bound": ("def f[y, T: $y](): pass", "C.f", "C.f.__type_params__[1].__bound__"),
    "method_default": ("def f[y, T = $y](): pass", "C.f", "C.f.__type_params__[1].__default__"),
    "value_default": ("def f[y](a=$y): pass", "C.f", "C.f.__defaults__[0]"),
    "class_bound": ("class Inner[y, T: $y]: pass", "C.Inner", "C.Inner.__type_params__[1].__bound__"),
    "class_default": ("class Inner[y, T = $y]: pass", "C.Inner", "C.Inner.__type_params__[1].__default__"),
    "class_base": ("class Inner[y](list[$y]): pass", "C.Inner", "C.Inner.__orig_bases__[0].__args__[0]"),
    "class_body": ("class Inner[y]: z = $y", "C.Inner", "C.Inner.z"),
    "inner": ("class Inner[y]: x: $y", "C.Inner", 'C.Inner.__annotations__["x"]'),
    "class_method": ("class Inner[y]:\n    def m(self, a: $y): pass", "C.Inner", 'C.Inner.m.__annotations__["a"]'),
    "only_bound": ("type A[T: $y] = T", "C.A", "C.A.__type_params__[0].__bound__"),
    "body": ("def f[y](): return $y", "C.f", "C.f()"),
}


@dataclass(frozen=True)
class ClassRead(NestedCase):
    offset: int
    target: str

    def position(self) -> tuple[int, int]:
        return self.source.count("\n", 0, self.offset) + 1, self.offset - self.source.rfind("\n", 0, self.offset)


def _class_case(label: str, comp: str, statement: str, read: str, *, pre: str = "", first: bool = False,
                module: bool = False, outer: bool = False, missing: bool = False, between: str = "", post: str = "",
                target: str = "y", generic: str = "", observe_outer: bool = False) -> ClassRead:
    rows = (statement, between, comp) if first else (comp, between, statement)
    body = "\n".join(filter(None, (pre, *rows, post)))
    last = "y" if observe_outer else "None"
    params = f"[{target}]" if generic == "class" else ""
    source = f"""class C{params}:
{indent(body, '    ')}
try:
    seen = [{read}]
except NameError as exc:
    print(('{label}', [], [], type(exc).__name__, {last}))
else:
    print(('{label}', seen, [], '', {last}))
"""
    if not module:
        params = "[y]" if generic == "function" else ""
        source = f"def case_{label}{params}({'y=37' if outer else ''}):\n" + indent(source, "    ") + f"case_{label}()\n"
    source = ("y = 53\ndel y\n" if missing else "y = 53\n") + source
    # Mark the exact read independently of the linter, even on a line
    # with a type parameter or argument of the same name.
    return ClassRead(label, source.replace("$", ""), comp, statement, source.index("$"), target)


def _class_uses() -> Iterator[tuple[str, str, str, str]]:
    """Vary one use before, between or after the two statements."""
    yield "plain", "", "", ""
    for name, extra in (("direct", "z = y"), ("dead", "if False: z = y"),
                        ("assignment", "y = 81"), ("deletion", "y = 81\ndel y"),
                        ("default", "def g(a=y): pass"), ("decorator", "@(y, staticmethod)[1]\ndef g(): pass"),
                        ("base", "class K((y, object)[1]): pass"), ("body", "def g(): return y"),
                        ("other", "[y for i in ()]"), ("first", "[i for i in [j for j in [y]]]"),
                        ("inner", "[[i for i in [y]] for j in ()]"), ("annotation", "z: y")):
        yield name + "_pre", extra, "", ""
        yield name + "_between", "", extra, ""
        yield name + "_post", "", "", extra


def class_reader_cases() -> Iterator[ClassRead]:
    for kind, template in (("list", "[%s for y in [7]]"), ("set", "{%s for y in [7]}"),
                           ("dict", "{0: %s for y in [7]}"), ("gen", "(%s for y in [7])")):
        for capture, expression in (("lambda", "(lambda: y)()"), ("generator", "next(y for i in [1])"),
                                    ("nested", "[y for i in [1]][0]"), ("deep", "[(lambda: y)() for i in [1]][0]"),
                                    ("bare", "y"), ("default", "(lambda y=y: y)()")):
            comp = template % expression
            for use, (statement, read) in _CLASS_READERS.items():
                for order, pre in (("plain", ""), ("local", "y = 81"), ("read", "y"),
                                   ("nonlocal", "nonlocal y"), ("module", ""), ("earlier", "[y for y in ()]")):
                    for position in ("before", "after"):
                        label = f"{kind}_{capture}_{use}_{order}_{position}"
                        yield _class_case(label, comp, statement, read, pre=pre, outer=order != "module",
                                          first=position == "before")
    for generic in ("class", "function"):
        for first in (True, False):
            label = f"reader_{generic}_{first}"
            owner = "C" if generic == "class" else f"case_{label}"
            read = f"None if (v := C.f()) is {owner}.__type_params__[0] else v"
            yield _class_case(label, "[lambda: y for y in ()]", "def f(): return $y", read,
                              generic=generic, first=first)
    for first in (True, False):
        for name, pre, between, post in _class_uses():
            # A second reader or a field annotation can have its own finding.
            if name.startswith(("body_", "annotation_")):
                continue
            yield _class_case(f"reader_{name}_{first}", "[lambda: y for y in ()]", "def f(): return $y", "C.f()",
                              outer=True, first=first, pre=pre, between=between, post=post)
        yield _class_case(f"reader_iterable_{first}", "[lambda: y for y in [y]]", "def f(): return $y", "C.f()",
                          outer=True, first=first)
        yield _class_case(f"reader_alias_lambda_{first}", "[lambda: y for y in ()]", "type A = (lambda: $y)()",
                          "C.A.__value__", outer=True, first=first)
    yield _class_case("reader_earlier_field", "[lambda: y for y in ()]", "z: $y",
                      'C.__annotations__["z"]', outer=True, first=True)


def class_write_cases() -> Iterator[ClassRead]:
    # Observe the method result and the enclosing variable independently.
    for use, body in (("augment", "$y += 1\nreturn 38"), ("store", "$y = 99\nreturn y"),
                      ("walrus", "return ($y := 99)"), ("expr", "($y := 99)\nreturn y"),
                      ("if", "if ($y := 99): return y"), ("while", "while ($y := 99): return y"),
                      ("compare", "return (0 < ($y := 99), y)[1]"),
                      ("condition", "return y if ($y := 99) else 0"),
                      ("boolean", "return ($y := 99) and y"),
                      ("dict", "return {0: ($y := 99), y: 1}[0]"),
                      ("iterable", "$y = 99\nfor i in [y]: return i"),
                      ("in_list", "return [($y := i) for i in [99]][0]"),
                      ("in_gen", "return next(($y := i) for i in [99])"),
                      ("tuple", "return (($y := 99), y)[1]"), ("loop", "for $y in [99]:\n    return y"),
                      ("unpack", "for _, $y in [(1, 99)]:\n    return y"),
                      ("default", "$y = 99\nreturn (lambda v=y: v)()"),
                      ("keyword", "$y = 99\nreturn (lambda *, v=y: v)()"),
                      ("iter", "$y = 99\nreturn next(i for i in [y])"),
                      ("list", "$y = 99\nreturn [i for i in [y]][0]")):
        statement = "def f():\n    nonlocal y\n" + indent(body, "    ")
        for owner in ("C", "C.K"):
            method = statement if owner == "C" else "class K:\n    y = 81\n" + indent(statement, "    ")
            for first in (True, False):
                for name, pre in (("plain", ""), ("read", "y"), ("local", "y = 81"), ("declare", "nonlocal y"),
                                  ("prior", "[y for i in ()]")):
                    label = f"write_{owner[-1]}_{use}_{name}_{first}"
                    yield _class_case(label, "[lambda: y for y in ()]", method, f"{owner}.f()", outer=True,
                                      first=first, pre=pre, observe_outer=True)


def enclosing_parameter_cases() -> Iterator[ClassRead]:
    """Direct reads can switch to global lookup. Deferred bodies can instead see an empty cell."""
    for generic in ("class", "function"):
        for use, (statement, read) in {
            "field": ("a: $y", 'C.__annotations__["a"]'),
            "alias": ("type A = $y", "C.A.__value__"),
            "argument": ("def f(a: $y): pass", 'C.f.__annotations__["a"]'),
            "return": ("def f() -> $y: pass", 'C.f.__annotations__["return"]'),
            "bound": ("type A[T: $y] = T", "C.A.__type_params__[0].__bound__"),
            "default": ("def f[T = $y](): pass", "C.f.__type_params__[0].__default__"),
            "constraint": ("class K[T: ($y, int)]: pass", "C.K.__type_params__[0].__constraints__[0]"),
            "body": ("def f(): return $y", "C.f()"),
            "lambda": ("type A = (lambda: $y)()", "C.A.__value__"),
            "direct": ("a = $y", "C.a"),
        }.items():
            for kind, comp in (("list", "[y for y in ()]"), ("set", "{y for y in ()}"),
                               ("dict", "{y: y for y in ()}"), ("gen", "(y for y in ())"),
                               ("capture", "[lambda: y for y in ()]"), ("guard", "[y for y in ()]")):
                for first in (True, False):
                    label = f"enclosing_{generic}_{use}_{kind}_{first}"
                    owner = "C" if generic == "class" else f"case_{label}"
                    observe = f"None if (v := {read}) is {owner}.__type_params__[0] else v"
                    yield _class_case(label, comp, statement, observe, generic=generic, first=first,
                                      module=generic == "class", pre="z = y" if kind == "guard" else "")
    yield _class_case("missing_field", "[y for y in ()]", "a: $y",
                      'None if (v := C.__annotations__["a"]) is C.__type_params__[0] else v',
                      generic="class", module=True, missing=True)
    yield _class_case("builtin_field", "[len for len in ()]", "a: $len",
                      'None if (v := C.__annotations__["a"]) is C.__type_params__[0] else "builtin" if v is len else v',
                      generic="class", module=True, target="len")


def type_parameter_cases() -> Iterator[ClassRead]:
    for kind, comp in (("list", "[y for y in ()]"), ("set", "{y for y in ()}"),
                       ("dict", "{y: y for y in ()}"), ("gen", "(y for y in ())"),
                       ("capture", "[(lambda: y)() for y in ()]"), ("local", "None")):
        for use, (statement, owner, read) in _PARAMETERS.items():
            for order in ("module", "function", "before", "missing", "outer"):
                if order == "outer" and use == "only_bound":
                    continue  # the previous class annotation clause
                if order == "missing" and use == "value_default":
                    continue  # evaluated at definition time, before the observation
                label = f"{kind}_{use}_{order}"
                index = 1 if use == "forward" else 0
                observe = f"None if (v := {read}) is {owner}.__type_params__[{index}] else v"
                yield _class_case(label, comp, statement, observe, pre="y = 1" if kind == "local" else "",
                                  first=order == "before", outer=order == "outer",
                                  module=order not in {"function", "outer"}, missing=order == "missing")

    # Keep the observed declaration fixed. A use elsewhere in the class
    # can change its binding, even when that use follows the declaration.
    comp = "[y for y in ()]"
    for use in ("alias", "argument"):
        statement, owner, read = _PARAMETERS[use]
        observe = f"None if (v := {read}) is {owner}.__type_params__[0] else v"
        for name, pre, between, post in _class_uses():
            yield _class_case(f"pair_{use}_{name}", comp, statement, observe, module=True,
                              pre=pre, between=between, post=post)
        for name, pre in (("plain", ""), ("declaration", "nonlocal y")):
            yield _class_case(f"pair_{use}_outer_{name}", comp, statement, observe, outer=True, pre=pre)
        if use == "argument":
            yield _class_case("own_default", comp, "def f[y](a: $y = y): pass", observe, module=True)

    for first in (True, False):
        yield _class_case(f"builtin_{first}", "[len for len in ()]", "type A[len] = $len",
                          "None if (v := C.A.__value__) is C.A.__type_params__[0] else 'builtin' if v is len else v",
                          module=True, target="len", first=first)
        for name in ("_K__x", "__x"):
            yield _class_case(f"private_{name}_{first}", f"[{name} for {name} in ()]", "class K[__x, T: $__x]: pass",
                              "None if (v := C.K.__type_params__[1].__bound__) is C.K.__type_params__[0] else v",
                              module=True, target="_K__x", first=first)


if __name__ == "__main__":
    print("".join(case.source for case in cases()), end="")
    print("".join(case.source for case in nested_cases()), end="")
    print("".join(case.source for case in use_cases()), end="")
    print("".join(case.source for case in annotation_cases()), end="")
    print("".join(case.source for case in class_reader_cases()), end="")
    print("".join(case.source for case in class_write_cases()), end="")
    print("".join(case.source for case in enclosing_parameter_cases()), end="")
    print("".join(case.source for case in type_parameter_cases()), end="")
