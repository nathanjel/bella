"""Phase 2's benchmark rows (design section 11, the gate; A1 and A3 of docs/phase2-work-list.md): the seven work rows of the
Gate 0 report, section 5, the same work, written as the dialect asks (annotated, checked strict). Each row times its own
work inside the process, so a program's start is not in it; `tools/bench.py` runs one row a process.

    rows.py ROW [REPEATS]      prints "ROW<TAB>milliseconds, the best of REPEATS runs" and the row's result
"""
import json
import sys
import time
from collections.abc import Callable


def fib(n: int) -> int:
    return n if n < 2 else fib(n - 1) + fib(n - 2)


class Point:
    def __init__(self, x: int, y: int) -> None:
        self.x = x
        self.y = y

    def moved(self, d: int) -> Point:
        return Point(self.x + d, self.y - d)


def fib27() -> int:
    return fib(27)


def loops() -> int:
    total = 0
    for i in range(3_000_000):
        total += i % 7
    return total


def methods() -> int:
    p = Point(0, 0)
    for _ in range(300_000):
        p = p.moved(1)
    return p.x


def strings() -> int:
    parts: list[str] = []
    for i in range(300_000):
        parts.append(str(i) + "-" + hex(i))
    return len("".join(parts))


def dicts() -> int:
    d: dict[str, int] = {}
    for i in range(300_000):
        d["k" + str(i % 5000)] = d.get("k" + str(i % 3000), 0) + i
    return len(d)


def sorting() -> int:
    data = [(i * 7919) % 100_003 for i in range(300_000)]
    return sorted(data)[1000]


def dumping() -> int:
    doc = [{"id": i, "name": "n" + str(i), "tags": ["a", "b", str(i)]} for i in range(20_000)]
    return len(json.dumps(doc))


ROWS: dict[str, Callable[[], int]] = {"fib": fib27, "loop": loops, "methods": methods, "strings": strings, "dicts": dicts,
                                      "sort": sorting, "json": dumping}


def main(argv: list[str]) -> int:
    if not argv or argv[0] not in ROWS:
        print("rows.py ROW [REPEATS]; ROW is one of " + ", ".join(ROWS), file=sys.stderr)
        return 2
    work = ROWS[argv[0]]
    repeats = int(argv[1]) if len(argv) > 1 else 5
    best = float("inf")
    result = 0
    for _ in range(repeats):
        start = time.perf_counter()
        result = work()
        best = min(best, time.perf_counter() - start)
    print(f"{argv[0]}\t{best * 1000:.2f}\t{result}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
