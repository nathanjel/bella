"""CPython's specialised calls in typed bodies (the author's B on Question 90, 2026-12-14): `str` of one argument (CALL_STR_1),
a built-in's call (CALL_BUILTIN_O, CALL_BUILTIN_FAST) and an exact list's `append` (CALL_LIST_APPEND), made directly where
each one's guard holds, as loop regions make them (Question 89's 1 B), and the generic call otherwise.

The row is a program compiled with the oracle on and run beside CPython: its output is CPython's, the kept C++ shows which
functions have a typed body, and each typed body's own part (before the boxed body it resumes) makes the specialised calls,
so a row that passes on the generic calls alone fails. C-3-111 and C-3-112 hold what may change: the names shadowed in the
globals or replaced in builtins, before a call and from inside the body, a list subclass's `append`, arguments that raise or
die at the call.
"""
from __future__ import annotations

from pipeline.tests.test_typed_slice import _HAVE_CXX, same_typed


def _typed_part(cpp: str, name: str) -> str:
    """The typed body of `name` as the kept unit has it: from its opening comment to the boxed body it resumes."""
    lines = cpp.splitlines()
    start = next(i for i, line in enumerate(lines) if f"// typed body of {name} " in line)
    end = next(i for i in range(start, len(lines)) if "// the boxed body:" in lines[i])
    return "\n".join(lines[start:end])


def test_typed_bodies_make_cpythons_specialised_calls() -> None:
    if not _HAVE_CXX:
        return
    kept: list[str] = []
    out = same_typed('''
        def filled(n: int, parts: list[str]) -> int:
            for i in range(n):
                parts.append(str(i) + "-" + hex(i))
            return len(parts)


        def label(i: int) -> str:
            text = str(i)
            for k in range(2):
                text = text + "/" + hex(i + k)
            return text + "/" + str(divmod(i, 3))


        def labelled(n: int, parts: list[str]) -> int:
            total = 0
            for i in range(n):
                parts.append(label(i))
                total += i
            return total


        class Tally:
            def __init__(self) -> None:
                self.count = 0

            def add(self, n: int, parts: list[str]) -> int:
                for i in range(n):
                    parts.append(str(self.count) + ":" + hex(i))
                    self.count = self.count + 1
                return self.count


        class Logged(list[str]):
            def append(self, x: str, /) -> None:
                print("append", x)
                super().append(x)


        parts: list[str] = []
        print(filled(3, parts), labelled(3, parts), Tally().add(2, parts), parts)
        logged = Logged()
        print(filled(2, logged), list(logged))
    ''', {"filled", "label", "labelled", "Tally.add"}, kept_cpp=kept)
    assert out.endswith("2 ['0-0x0', '1-0x1']\n"), out
    made = {name: _typed_part(kept[0], name) for name in ("filled", "label", "labelled", "Tally.add")}
    wanted = {"filled": ("rt::str_call_1", "rt::is_builtin_call", "rt::list_append_call"),
              "label": ("rt::str_call_1", "rt::is_builtin_call"),
              "labelled": ("rt::list_append_call",),
              "Tally.add": ("rt::str_call_1", "rt::is_builtin_call", "rt::list_append_call")}
    for name, calls in wanted.items():
        for call in calls:
            assert call in made[name], f"{name}'s typed body makes no {call}:\n{made[name]}"
