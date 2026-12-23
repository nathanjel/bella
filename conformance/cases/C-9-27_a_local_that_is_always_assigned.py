# clause: C-9-27
# spec: section 9 (lifetimes of a frame's locals)
# status: P1
# source: Python/flowgraph.c (fast locals), Python/bytecodes.c (LOAD_FAST_CHECK and LOAD_FAST)
"""A read after assignment, on a path that missed it, or after the last binding went away.
The site identifies the read. UnboundLocalError.name itself is None on the reference interpreter.
"""
from collections.abc import Generator


def missing(site: str, exc: UnboundLocalError) -> None:
    print(site, type(exc).__name__, exc.name)


class Manager:
    def __init__(self, fail: bool) -> None:
        self.fail = fail

    def __enter__(self) -> int:
        if self.fail:
            raise ValueError
        return 12

    def __exit__(self, typ: object, value: object, tb: object) -> None:
        pass


def paths(flag: bool, p: int) -> None:
    print("paths", flag)
    if flag:
        branch = 1
    try:
        print("branch", branch + 1)
    except UnboundLocalError as exc:
        missing("branch", exc)

    for target in range(int(flag)):
        body = target + 3
    try:
        print("body", body)
    except UnboundLocalError as exc:
        missing("body", exc)
    try:
        print("target", target)
    except UnboundLocalError as exc:
        missing("target", exc)

    x = 4
    print("before", x)
    del x
    try:
        print("deleted", x)  # type: ignore[misc]  # noqa: F821
    except UnboundLocalError as exc:
        missing("deleted", exc)
    x = 5
    if flag:
        del x
    try:
        print("joined", x)
    except UnboundLocalError as exc:
        missing("joined", exc)

    try:
        raise ValueError
    except ValueError as e:
        print("caught", type(e).__name__)
    try:
        print("cleaned", type(e).__name__)  # type: ignore[misc]  # noqa: F821
    except UnboundLocalError as exc:
        missing("cleaned", exc)

    try:
        with Manager(flag) as entered:
            print("inside", entered)
    except ValueError:
        print("enter failed")
    try:
        print("entered", entered)
    except UnboundLocalError as exc:
        missing("entered", exc)

    if flag and (condition := 6):
        print("taken", condition)
    try:
        print("condition", condition)
    except UnboundLocalError as exc:
        missing("condition", exc)
    match [int(flag), 7]:
        case [1, capture]:
            print("matched", capture)
    try:
        print("capture", capture)
    except UnboundLocalError as exc:
        missing("capture", exc)
    if flag:
        shadow = 8
    print("inner", [shadow for shadow in (9, 10)])
    try:
        print("outer", shadow)
    except UnboundLocalError as exc:
        missing("outer", exc)

    del p
    try:
        print("parameter", p)  # type: ignore[misc]  # noqa: F821
    except UnboundLocalError as exc:
        missing("parameter", exc)
    if flag:
        total = 10
    try:
        total += 1
        print("augmented", total)
    except UnboundLocalError as exc:
        missing("augmented", exc)


def regions(fail: bool) -> None:
    try:
        if fail:
            raise ValueError
        value = 13
    except ValueError:
        try:
            print("handler", value)
        except UnboundLocalError as exc:
            missing("handler", exc)
    else:
        print("else", value)
    finally:
        try:
            print("finally", value)
        except UnboundLocalError as exc:
            missing("finally", exc)
    try:
        print("after", value)
    except UnboundLocalError as exc:
        missing("after", exc)


def suspended() -> Generator[int]:
    try:
        yield 14
        resumed = 15
    except ValueError:
        print("thrown")
    try:
        print("resumed", resumed)
    except UnboundLocalError as exc:
        missing("resumed", exc)
    yield 16


def nested(flag: bool) -> None:
    cell = 17

    def clear() -> None:
        nonlocal cell
        del cell

    if flag:
        clear()
    try:
        print("cell", cell)
    except UnboundLocalError as exc:
        missing("cell", exc)


def turns() -> None:
    previous = 18
    for i in range(2):
        try:
            print("turn", i, previous)
            del previous
        except UnboundLocalError as exc:
            missing("next turn", exc)


for enabled in (False, True):
    paths(enabled, 2)
    regions(enabled)
    g = suspended()
    print("yield", next(g))
    print("yield", g.throw(ValueError()) if enabled else next(g))
    g.close()
    nested(enabled)
turns()
