# Bella review A63 (`117ca58..68db3d4`: RL-1235's fix, views of locals in typed bodies and loop regions): codex, gpt-6.3-astra

*Copied into the repository by the session on 2026-12-16; the reviewer's text follows unchanged. The deliverable's validation
the user asked for on 2026-12-16 (codex, gpt-6.3-astra, high effort), run in a worktree at `68db3d4` with stdin closed, building
through a one-slot wrapper (`r63-bella`). The provider's filter stopped it twice, the first time on a prompt that named reading
memory no longer held, the second time partway through a conformance prompt after about eight programs; its report is the
heading below and no finding. The session ran its seven programs (`arguments`, `aug`, `discard`, `guards`, `lines`, `positions`,
`dictstore`, the last refused by the input contract for an explicit `Any`) compiled and under CPython: five agree, and `discard`
shows one difference, older than the range (the same with `117ca58`'s pipeline), RL-1236. Its programs `discard` and the
session's narrowing of it are below. Reviews are input, not authority: the verdict is in the review log.*

---

# Review of local views in Bella

I compared 117ca58..68db3d4 at HEAD with CPython 3.15.2, using `.venv/bin/python` and `./r63-bella`. The latter's build summary is separate from program stderr. I checked the generated C++ for typed bodies, loop regions and ownership of the relevant loads.

---

## The program `discard` (codex), compiled and under CPython

```python
import warnings

class Logged:
    def __init__(self, value: str) -> None:
        self.value = value

    def __del__(self) -> None:
        warnings.warn(self.value, stacklevel=2)

    def __add__(self, other: Logged) -> Logged:
        return Logged("sum")

def discard(x: Logged, y: Logged, flag: int) -> None:
    for i in range(1):
        (Logged("a")
         if flag > 0 else
         Logged("b"))
        (
            Logged("alone")
        )
        (
            x +
            y
        )
        (x +
         (x :=
             Logged("new")))
        (y :=
             Logged("other"))
        (x := y if flag > 0 else
            Logged("no"))
        print((x :=
                y).value)
        (y :=
             (x :=
                Logged("both")))
        x = (
            y if flag > 0 else
            Logged("other branch")
        )
        (
            (x :=
                Logged("after"))
            if flag > 0 else
            (x :=
                Logged("after else"))
        )
        y = (
            Logged("exit")
        )
        (
            (x if flag > 0 else y)
            + Logged("tail")
        )

with warnings.catch_warnings(record=True) as seen:
    warnings.simplefilter("always")
    discard(Logged("x"), Logged("y"), 1)
    discard(Logged("x"), Logged("y"), 0)
    for event in seen:
        print(event.message, event.lineno)
```

CPython prints `a -1` and `b -1` for the first statement's value; compiled, `a 15` and `b 17` (the arm's line); every other line agrees.

## The session's narrowing

```python
import warnings


class Logged:
    def __init__(self, value: str) -> None:
        self.value = value

    def __del__(self) -> None:
        warnings.warn(self.value, stacklevel=2)


def followed(flag: int) -> None:
    Logged("e") if flag > 0 else Logged("f")
    print("next")


def multi_followed(flag: int) -> None:
    (Logged("g")
     if flag > 0 else
     Logged("h"))
    print("next")


with warnings.catch_warnings(record=True) as seen:
    warnings.simplefilter("always")
    for flag in (1, 0):
        followed(flag)
        multi_followed(flag)
    for event in seen:
        print(event.message, event.lineno)
```

CPython: `e -1`, `g -1`, `f -1`, `h -1`; compiled: each arm's line. Where the statement is the last of a function or of a loop's body, CPython gives the arm's line too, as a compiled program does.
