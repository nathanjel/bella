"""Review A62 (codex gpt-6.3-astra, high effort: the validation of the `methods` plan of 2026-12-16 at `117ca58`): the finding
of the code as it stands, fixed.

* RL-1235 (older, `9b31b27`, the integer-loop slice's views): a typed body reads a frame local's exact int as a view (an `Obj`
  the local's own reference keeps); a store to the local before the view's last use (`x + (x := 7)`) let go of a big int the
  view still named, and `+` read freed memory. L3 now gives such a load a count of its own, and wf4 refuses a view read after
  what it views was assigned, moved or let go of, on every path.
* Its point on the plan's wf4 (the views of every local, `68db3d4`): wf4 also refuses a view handed where the callee takes a
  reference (`Ref::steal`, a body entered directly, a generic call's argument marked as handed over)."""
from __future__ import annotations

import pytest

from pipeline.l4 import grammar as C
from pipeline.l4.wf import WellFormednessError, check
from pipeline.tests.test_loop_regions import same_regions
from pipeline.tests.test_typed_slice import _HAVE_CXX


def test_rl_1235_a_local_stored_while_a_view_of_it_is_pending() -> None:
    """A big int that only the parameter holds (the call hands the argument over), stored over by a walrus before `+` or `-` reads
    the view of it: in the right operand itself, past a third operand, in an arm of a conditional, and a range loop whose body
    rebinds its bound's local (an immediate's: nothing to free, the row holds the loop's reading of it). CPython loads each
    with LOAD_FAST (owned)."""
    if not _HAVE_CXX:
        return
    same_regions('''
        def walrus(x: int) -> int:
            for i in range(1):
                return x + (x := 7)
            return 0


        def past(x: int, y: int) -> int:
            for i in range(1):
                return x + ((y - 1) + (x := 7)) + x
            return 0


        def arm(x: int, k: int) -> int:
            for i in range(1):
                return x - (((x := 5) if k > 1 else 6) + 1) + x
            return 0


        def bound(n: int) -> int:
            total = 0
            for i in range(n):
                n = n + i
                total = total + n
            return total + n


        for k in range(4):
            print(walrus((1 << 100) + k), past((1 << (100 + k)) + 3, 1 << 200), arm((1 << 90) + k, k), bound(5 + k))
    ''', {}, typed=frozenset({"walrus", "past", "arm", "bound"}))


def _wf(body: list[C.CStmt]) -> None:
    check(tuple(body), {"x", "c", "y"}, {"boxed_1"})


VIEW = C.CDecl("Obj", "v", C.CMethod(C.CName("x"), "get"), const=True)
READ_V = C.CExprStmt(C.CCall("rt::add_fast", (C.CName("v"), C.CCall("Obj::small", (C.CInt(1),)))))
GIVE_X = C.CAssign("x", C.CCall("rt::None", ()))


def _loop(*body: C.CStmt) -> C.CFor:
    return C.CFor(C.CDecl("std::int64_t", "k", C.CInt(0)), (C.CStep("k", 1),), tuple(body))


@pytest.mark.parametrize("label, body", [
    ("assigned, then read", [VIEW, GIVE_X, READ_V]),
    ("moved, then read", [VIEW, C.CExprStmt(C.CCall("std::move", (C.CName("x"),))), READ_V]),
    ("released, then read", [VIEW, C.CExprStmt(C.CMethod(C.CName("x"), "release")), READ_V]),
    ("reset, then read", [VIEW, C.CExprStmt(C.CMethod(C.CName("x"), "reset")), READ_V]),
    ("let go of, then read", [VIEW, C.CRelease("x"), READ_V]),
    ("assigned in an if's arm, read after the if", [VIEW, C.CIf(C.CName("c"), (GIVE_X,), ()), READ_V]),
    ("assigned at a turn's end, read at the next turn", [VIEW, _loop(C.CIf(C.CName("c"), (C.CBreak(),), ()), READ_V, GIVE_X)]),
    ("assigned in a loop, read after it", [VIEW, _loop(GIVE_X, C.CBreak()), READ_V]),
])
def test_rl_1235_wf4_refuses_a_view_read_after_its_value_goes(label: str, body: list[C.CStmt]) -> None:
    with pytest.raises(WellFormednessError, match="v is read after x, whose value it views, was assigned or let go of"):
        _wf(body)


@pytest.mark.parametrize("label, body", [
    ("read, then assigned", [VIEW, READ_V, GIVE_X]),
    ("an arm that assigns leaves by goto", [VIEW, C.CIf(C.CName("c"), (GIVE_X, C.CGoto("boxed_1")), ()), READ_V]),
    ("a view made at each turn after the assignment", [_loop(C.CIf(C.CName("c"), (C.CBreak(),), ()), GIVE_X, VIEW, READ_V)]),
    ("a view of another name", [VIEW, C.CAssign("y", C.CCall("rt::None", ())), READ_V]),
])
def test_rl_1235_wf4_accepts_a_view_read_while_its_value_is_held(label: str, body: list[C.CStmt]) -> None:
    _wf(body)


def _wf_own(body: list[C.CStmt]) -> None:
    check(tuple(body), {"x", "c", "y", "fn"}, {"boxed_1"}, functions={"f_body": 2})


def _generic(mask: int) -> C.CStmt:
    return C.CExprStmt(C.CCall("rt::invoke_moving", (C.CMethod(C.CName("y"), "get"),
                                                     C.CBraced((C.CName("v"), C.CCall("Obj::small", (C.CInt(1),)))), C.CInt(mask))))


@pytest.mark.parametrize("label, body, to", [
    ("stolen", [VIEW, C.CExprStmt(C.CCall("Ref::steal", (C.CName("v"),)))], "Ref::steal"),
    ("a body entered directly", [VIEW, C.CExprStmt(C.CCall("f_body", (C.CName("fn"), C.CName("v"))))], "f_body"),
    ("a generic call's handed argument", [VIEW, _generic(1)], "rt::invoke_moving"),
])
def test_wf4_refuses_a_view_handed_where_a_reference_is_taken(label: str, body: list[C.CStmt], to: str) -> None:
    with pytest.raises(WellFormednessError, match=f"v, a view of x, is handed to {to}"):
        _wf_own(body)


@pytest.mark.parametrize("label, body", [
    ("a generic call's argument not handed", [VIEW, _generic(2)]),
    ("shared for a body entered directly", [VIEW, C.CExprStmt(C.CCall("f_body", (C.CName("fn"), C.CMethod(
        C.CCall("rt::Owned::share", (C.CName("v"),)), "release"))))]),
])
def test_wf4_accepts_a_view_lent_or_shared(label: str, body: list[C.CStmt]) -> None:
    _wf_own(body)


def test_a62_programs_through_the_views() -> None:
    """Review A62's programs that it could not build (its sandbox refused the build), compiled at the views' head: a getter,
    `__getattr__` and `__setattr__` that drop every other reference and collect, a raising getter with the traceback's lines and
    the deaths as it is cleared, warnings' lines from finalisers (events); a local that may be unbound read after an empty loop,
    a parameter rebound by a range loop's variable, a guard failing on a bound past 63 bits (paths)."""
    if not _HAVE_CXX:
        return
    same_regions('''
        import warnings
        import gc

        def shown(message, category, filename, lineno, file=None, line=None):  # type: ignore[no-untyped-def]
            print(message, lineno)

        warnings.showwarning = shown
        warnings.simplefilter("always")
        keep: list[object] = []

        class Item:
            def __init__(self, value: str) -> None:
                self.value = value
            def __del__(self) -> None:
                warnings.warn("drop " + self.value, stacklevel=2)

        class Box:
            peer: Item
            def __init__(self, v: Item) -> None:
                self.peer = v
            def __setattr__(self, name: str, value: object) -> None:
                keep.clear()
                gc.collect()
                print("store")
            @property
            def bad(self) -> int:
                keep.clear()
                gc.collect()
                print("raise")
                raise ValueError
            def __getattr__(self, name: str) -> int:
                keep.clear()
                warnings.warn("get", stacklevel=2)
                return 9
            def __del__(self) -> None:
                print("drop box")
            def test(self, x: Item, n: int) -> int:
                self.peer = x
                x = Item("local")
                if n > 0:
                    return self.bad
                return self.missing

        def call(v: Item, n: int) -> int:
            b = Box(v)
            keep.append(b)
            return b.test(v, n)

        def go() -> None:
            print(call(Item("ok"), 0))
            try:
                call(Item("err"), 1)
            except ValueError as e:
                tb = e.__traceback__
                while tb is not None:
                    print("tb", tb.tb_lineno)
                    tb = tb.tb_next
                e.__traceback__ = None
                print("cleared")
        go()
    ''', {}, typed=frozenset({"Item.__init__", "Box.__init__", "Box.test", "call"}))
    same_regions('''
        class Node:
            def __init__(self, value: int) -> None:
                self.value = value
            def __del__(self) -> None:
                print("drop", self.value)

        def read(n: int, v: Node) -> int:
            for i in range(n):
                tmp = v
            return tmp.value

        def rebind(n: int, x: object) -> object:
            y = x
            for x in range(n):
                y = x
            return y

        def guard(n: int, v: Node) -> int:
            a = v.value
            for i in range(n):
                a = a + 1
            return a

        try:
            read(0, Node(9))
        except UnboundLocalError as err:
            t = err.__traceback__
            while t:
                print(t.tb_lineno)
                t = t.tb_next
        print(rebind(2, Node(2)))
        print(guard(-(1 << 100),Node(5)))
    ''', {}, typed=frozenset({"read", "rebind", "guard"}))


# RL-1235's class, swept (one program, a function per pair): a local's load pending while the same statement stores the local,
# each form of store (the walrus as the right operand, in an arm of a conditional, nested in both arms) against each consumer
# of the pending load (+ and -, an attribute store's value, a subscript store's value, a method's argument), for a big int the
# parameter alone holds and for an instance with a finaliser. Before the fix the program read freed memory and aborted.
_STORES = {
    "operand": "(x := {new})",
    "arm": "((x := {new}) if k > 0 else {other})",
    "nested": "((x := {new}) if k > 0 else ((x := {other}) if k > -1 else {other}))",
}
_CONSUMERS = {      # {L}: the pending load of x; {R}: the right part, which stores x
    "add": "r = {L} + {R}",
    "sub": "r = {L} - {R}",
    "attr": "{R}.peer = {L}",
    "item": "{R}.items[0] = {L}",
    "arg": "r = b.take({L}, {R})",
}
_KINDS = {"int": ("int", "k + 7", "k + 3"), "obj": ("Item", "Item(\"new\")", "Item(\"other\")")}


def _sweep() -> tuple[str, list[str]]:
    out = ['''from __future__ import annotations


class Item:
    def __init__(self, tag: str) -> None:
        self.tag = tag
        self.peer: object = None
        self.items: list[object] = [None]

    def __add__(self, other: object) -> int:
        return len(self.tag) * 100 + len(str(other))

    def __sub__(self, other: object) -> int:
        return len(self.tag) - len(str(other))

    def __radd__(self, other: object) -> int:
        return 7

    def __rsub__(self, other: object) -> int:
        return 8

    def __repr__(self) -> str:
        return f"Item({self.tag})"

    def __del__(self) -> None:
        print("  dies", self.tag)


class Taker:
    def take(self, a: object, b: object) -> str:
        return f"{a!r}|{b!r}"


''']
    names = []
    for kind, (ann, new, other) in _KINDS.items():
        for sname, store in _STORES.items():
            for cname, consumer in _CONSUMERS.items():
                if kind == "int" and cname in ("attr", "item"):
                    continue                       # an int has no attribute to store into
                name = f"{kind}_{sname}_{cname}"
                names.append(name)
                right = store.format(new=new, other=other)
                stmt = consumer.format(L="x", R=right)
                result = "x" if cname in ("attr", "item") else "r"
                returns = "Item" if cname in ("attr", "item") else "object"
                out.append(f'''
def {name}(x: {ann}, k: int, b: Taker) -> {returns}:
    r: object = None
    for i in range(1):
        {stmt}
    return {result}
''')
    calls = []
    for name in names:
        arg = "(1 << 100) + len(name)" if name.startswith("int") else 'Item("arg")'
        for k in (1, 0, -1):
            show = "  ->" if not name.endswith(("attr", "item")) else "  -> made"
            got = f"{name}({arg}, {k}, Taker())"
            shown = f"{got}" if not name.endswith(("attr", "item")) else f"(lambda m: (m, m.peer, m.items))({got})"
            calls.append(f'    name = "{name}"\n    print(name, {k})\n    print("{show}", {shown})')
    out.append("\n\ndef main() -> None:\n    name = ''\n" + "\n".join(calls) + "\n\n\nmain()\n")
    return "".join(out), names




def test_rl_1235_swept_store_forms_against_consumers() -> None:
    if not _HAVE_CXX:
        return
    text, names = _sweep()
    same_regions(text, {}, typed=frozenset(names))
