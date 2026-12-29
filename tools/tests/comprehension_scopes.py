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


if __name__ == "__main__":
    print("".join(case.source for case in cases()), end="")
    print("".join(case.source for case in nested_cases()), end="")
    print("".join(case.source for case in use_cases()), end="")
