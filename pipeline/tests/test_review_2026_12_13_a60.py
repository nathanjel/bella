"""Review A60 (codex gpt-6.3-astra and a Claude panel, `0319f73..701aec9`: RL-1208's order, folding's common constants, loop
regions): the findings fixed, those commits' own and one older, each a program compiled and run beside CPython, with the
regions the kept C++ shows.

* RL-1218: a method call whose object both arms of a conditional give, in a typed body or a region: the method's temporary
  is declared with the object, before the `if`, not in each arm (wf4 refused the build since RL-1208's fix, `0319f73`);
* RL-1219: a local an `except ... as` deleted is read with a check in a region (`UnboundLocalError`, not the old object);
* RL-1220: a region's CALL_LIST_APPEND guard (`list_tvN`) is one of the emitter's names, so a Python name of that spelling is
  escaped (the C++ did not compile);
* RL-1223 (older, `de71c65`): a name narrowed to a program's subclass, as an arm of a conditional or boolean expression,
  builds (wf2 refused it)."""
from __future__ import annotations

from pipeline.tests.test_loop_regions import same_regions
from pipeline.tests.test_typed_slice import _HAVE_CXX


def test_rl_1218_a_conditional_object_of_a_method_call_in_a_region() -> None:
    """`(a if c else b).append(x)` and a nested conditional: L3 hoists the object both arms give, and now its method's
    temporary with it, declared first, so the load after the `if` assigns a declared name and an unwinding call lets go of the
    object before the method (RL-1208)."""
    if not _HAVE_CXX:
        return
    same_regions('''
        def split(n: int) -> None:
            first: list[int] = []
            rest: list[int] = []
            for i in range(n):
                (first if i == 0 else rest).append(i)
            print(first, rest)


        def three(n: int) -> None:
            first: list[int] = []
            second: list[int] = []
            rest: list[int] = []
            for i in range(n):
                (first if i == 0 else (second if i == 1 else rest)).append(i)
            print(first, second, rest)


        class Noisy(list[int]):
            def append(self, item: int) -> None:
                print("append", item)
                super().append(item)


        def chosen(n: int, odd: list[int], even: list[int]) -> None:
            ends: list[int] = []
            for i in range(n):
                (odd if i % 2 == 1 else even).append(i + len(ends))
            print(odd, even)


        split(4)
        three(5)
        chosen(4, Noisy(), [])
        chosen(3, [], Noisy())
    ''', {"split": 1, "three": 1, "chosen": 1})
    # the same in a typed body (RL-1208's declaration is the typed lowering's, so `0319f73` reached typed bodies first)
    same_regions('''
        class Noisy(list[int]):
            def append(self, item: int) -> None:
                print("append", item)
                super().append(item)


        def pick(a: list[int], b: list[int], n: int) -> int:
            for i in range(n):
                (a if i == 0 else b).append(i)
            return n


        x: list[int] = []
        y: list[int] = Noisy()
        print(pick(x, y, 4), x, y)
    ''', {}, typed=frozenset({"pick"}))


def test_rl_1219_a_handlers_name_is_unbound_after_it_in_a_region() -> None:
    """Leaving `except E as err` deletes `err`, a parameter here: a region's read of it after the handler is checked, as the
    boxed loop's, so the second call raises UnboundLocalError at CPython's line (codex's program; mypy refuses a plain read
    of a variable an except clause deleted, not this one)."""
    if not _HAVE_CXX:
        return
    same_regions('''
        import traceback


        def read_after_handler(err: Exception, fail: bool) -> None:
            seen: list[object] = []
            if fail:
                try:
                    raise ValueError
                except ValueError as err:
                    pass
            for i in range(2):
                observed = err if i == 0 else None
                seen.append(i)
            print(seen)


        for fail in (False, True):
            try:
                read_after_handler(Exception("initial"), fail)
            except UnboundLocalError as exc:
                assert exc.__traceback__ is not None
                print("unbound", traceback.extract_tb(exc.__traceback__)[-1].lineno)
    ''', {"read_after_handler": 1})


def test_rl_1220_a_name_spelled_as_a_regions_guard_is_escaped() -> None:
    """Parameters named as the guards a region's `append` declares (`list_tvN`, whatever N the lowering gives) compile and keep
    their values."""
    if not _HAVE_CXX:
        return
    params = ", ".join(f"list_tv{k}: int" for k in range(1, 25))
    args = ", ".join(str(k) for k in range(1, 25))
    same_regions(f'''
        def collect({params}) -> list[int]:
            items: list[int] = []
            for i in range(2):
                items.append({" + ".join(f"list_tv{k}" for k in range(1, 25))} + i)
            return items


        print(collect({args}))
    ''', {"collect": 1})


def test_rl_1223_a_narrowed_name_in_a_conditional_expression() -> None:
    """A name mypy narrows to a program's subclass (by a store or `isinstance`) as an arm of a conditional or boolean
    expression typed as the base class: wf2 takes the load (the arm is within the claim), and an arm mypy finds unreachable,
    of a wider type, leaves the expression's temporary object's, as C1's rule says. The builds stopped in wf2."""
    if not _HAVE_CXX:
        return
    same_regions('''
        from __future__ import annotations


        class Node:
            def label(self) -> str:
                return "node"


        class Sub(Node):
            def label(self) -> str:
                return "sub"


        def stored(flag: bool) -> str:
            w = Node()
            w = Sub()
            return (w if flag else Node()).label()


        def walrus(flag: bool) -> str:
            w = Node()
            (w := Sub()).label()
            return (w if flag else Node()).label()


        def checked(w: Node, flag: bool) -> str:
            if isinstance(w, Sub):
                return (w if flag else Node()).label() + (w or Node()).label()
            return w.label()


        def unreachable(w: Node) -> str:
            chosen = Sub() if w is not None else w
            return chosen.label()


        print(stored(True), stored(False), walrus(True), walrus(False))
        print(checked(Sub(), True), checked(Sub(), False), checked(Node(), True), unreachable(Node()))
    ''', {})
