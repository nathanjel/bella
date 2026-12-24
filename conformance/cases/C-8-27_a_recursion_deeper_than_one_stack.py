# clause: C-8-27
# spec: section 8 (Resources), D-17 (D-21)
# status: P1
# source: Python/ceval.c (_Py_CheckRecursiveCall: a Python call's frame is on the heap, and the limit a program sets is
#         what bounds a recursion of Python calls), Python/traceback.c (an entry for each frame an exception leaves)
"""A recursion of Python calls far deeper than one native stack holds. It reaches the limit the program set, raised to a
million: a plain function, a method, a recursion that returns a value through every level, one whose exception from the
bottom is caught at the top (a traceback entry and a `finally` for each level it leaves), and one that makes a generator at
each level for the top to resume. The program starts itself again under a stack of 1 MiB, where the same depths are
reached as they are under CPython, whose Python frames do not take that stack."""
import os
import sys
from collections.abc import Generator

SHOW = "BELLA_CASE_SHOW"


def depth(n: int) -> int:
    try:
        return depth(n + 1)
    except RecursionError:
        return n


class Walker:
    def down(self, n: int) -> int:
        try:
            return self.down(n + 1)
        except RecursionError:
            return n


def total(n: int) -> int:
    return 0 if n == 0 else n + total(n - 1)


finallies = [0]


def fall(n: int) -> None:
    try:
        if n == 0:
            raise ValueError("bottom")
        fall(n - 1)
    finally:
        finallies[0] += 1


def entries(levels: int) -> tuple[int, int]:
    finallies[0] = 0
    try:
        fall(levels)
    except ValueError as e:
        tb = e.__traceback__
        count = 0
        while tb is not None:
            count += 1
            tb = tb.tb_next
        return count, finallies[0]
    return -1, -1


def one(k: int) -> Generator[int]:
    yield k


def make(n: int, out: list[Generator[int]]) -> None:
    out.append(one(n))
    if n > 0:
        make(n - 1, out)


def rows(limit: int, levels: int) -> None:
    sys.setrecursionlimit(limit)
    print("the limit raised to", limit, "| a function reaches:", depth(0))
    print("a method reaches:", Walker().down(0))
    print("a value returned through", levels, "levels:", total(levels))
    print("an exception from", levels, "levels down: entries and finallies:", entries(levels))
    made: list[Generator[int]] = []
    make(levels, made)
    print("generators made at each of", levels + 1, "levels, resumed at the top:", len(made), sum(next(g) for g in made))
    sys.setrecursionlimit(1000)
    print("and back at 1000 | reached:", depth(0))


def again() -> None:
    """Start this program again under a stack of 1 MiB, both outputs in one pipe; print its status and what it wrote."""
    here, there = os.pipe()
    command = 'ulimit -s 1024 && exec "$0" "$@"'
    child = os.posix_spawn("/bin/sh", ["sh", "-c", command, sys.executable, *sys.orig_argv[1:]], {"PYTHONHASHSEED": "0", SHOW: "yes"},
                           file_actions=[(os.POSIX_SPAWN_OPEN, 0, "/dev/null", os.O_RDONLY, 0), (os.POSIX_SPAWN_DUP2, there, 1),
                                         (os.POSIX_SPAWN_DUP2, there, 2), (os.POSIX_SPAWN_CLOSE, here)])
    os.close(there)
    wrote = b""
    while chunk := os.read(here, 65536):
        wrote += chunk
    os.close(here)
    status = os.waitstatus_to_exitcode(os.waitpid(child, 0)[1])
    print("under a stack of 1 MiB -> status", status)
    for line in wrote.decode().splitlines():
        print("   ", line)


if SHOW in os.environ:
    rows(250_000, 200_000)
else:
    print("---- under the stack the program was given")
    rows(1_000_000, 400_000)
    print("---- and under a small one")
    again()
