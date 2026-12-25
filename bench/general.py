"""Phase 2.5's rows: general code, what phase 2's typed path has nothing for, written as the dialect asks (annotated, checked
strict). Each shape is a known one: escape times, n bodies, a spectral norm, a product of matrices, Collatz lengths, a sieve,
a word count by hand. Each row times its own work inside the process, so a program's start is not in it.

    general.py ROW|all REPEATS      prints "ROW<TAB>milliseconds, the best of REPEATS runs<TAB>the row's result"

The phase's baseline (2026-12-20) and its close (2026-12-24, `bench/close-phase2.5-general.json`) are these rows under CPython,
compiled and under Nuitka: `ROW 5` a process, the least of seven interleaved rounds, on a quiet machine.
"""
import sys
import time
from collections.abc import Callable


def mandel() -> object:                          # floats in locals, a while loop with two ways out, two range loops around it
    inside = 0
    total = 0
    for y in range(120):
        ci = y * 2.0 / 119.0 - 1.0
        for x in range(160):
            cr = x * 3.0 / 159.0 - 2.0
            zr = 0.0
            zi = 0.0
            n = 0
            while n < 60:
                zr2 = zr * zr
                zi2 = zi * zi
                if zr2 + zi2 > 4.0:
                    break
                zi = 2.0 * zr * zi + ci
                zr = zr2 - zi2 + cr
                n += 1
            total += n
            if n == 60:
                inside += 1
    return inside, total


class Body:
    def __init__(self, x: float, y: float, vx: float, vy: float, m: float) -> None:
        self.x = x
        self.y = y
        self.vx = vx
        self.vy = vy
        self.m = m


def nbody() -> object:                           # float attributes of a program's objects, a list walked twice
    bodies = [Body(0.0, 0.0, 0.0, 0.0, 39.47), Body(4.84, -1.16, 0.6, 2.81, 0.037), Body(8.34, 4.12, -1.01, 1.82, 0.011),
              Body(12.89, -15.11, 1.08, 0.86, 0.0017), Body(15.37, -25.9, 0.97, 0.59, 0.002)]
    for _ in range(6_000):
        for i in range(5):
            a = bodies[i]
            for j in range(i + 1, 5):
                b = bodies[j]
                dx = a.x - b.x
                dy = a.y - b.y
                d2 = dx * dx + dy * dy
                mag = 0.001 / (d2 * d2 ** 0.5)
                a.vx -= dx * b.m * mag
                a.vy -= dy * b.m * mag
                b.vx += dx * a.m * mag
                b.vy += dy * a.m * mag
        for b in bodies:
            b.x += 0.001 * b.vx
            b.y += 0.001 * b.vy
    return [round(b.x, 9) for b in bodies]


def entry(i: int, j: int) -> float:
    return 1.0 / ((i + j) * (i + j + 1) // 2 + i + 1)


def spectral() -> object:                        # a call that gives a float, in a nested loop over lists of floats
    n = 70
    u = [1.0] * n
    for _ in range(4):
        v = [0.0] * n
        for i in range(n):
            s = 0.0
            for j in range(n):
                s += entry(i, j) * u[j]
            v[i] = s
        for i in range(n):
            s = 0.0
            for j in range(n):
                s += entry(j, i) * v[j]
            u[i] = s
    return round(sum(u), 9)


def matmul() -> object:                          # three nested loops, lists of lists of floats
    n = 48
    a = [[float(i * j % 7) for j in range(n)] for i in range(n)]
    b = [[float((i + j) % 5) for j in range(n)] for i in range(n)]
    c = [[0.0] * n for _ in range(n)]
    for i in range(n):
        ai = a[i]
        ci = c[i]
        for j in range(n):
            s = 0.0
            for k in range(n):
                s += ai[k] * b[k][j]
            ci[j] = s
    return sum(map(sum, c))


def steps(n: int) -> int:
    count = 0
    while n != 1:
        if n % 2 == 0:
            n //= 2
        else:
            n = 3 * n + 1
        count += 1
    return count


def collatz() -> object:                         # a while loop over ints with no known bound, a call in a loop
    longest = 0
    for start in range(1, 6_000):
        s = steps(start)
        if s > longest:
            longest = s
    return longest


def sieve() -> object:                           # a while loop, a list of bools read and stored
    n = 200_000
    flags = [True] * n
    i = 2
    while i * i < n:
        if flags[i]:
            k = i * i
            while k < n:
                flags[k] = False
                k += i
        i += 1
    return sum(flags) - 2


def words() -> object:                           # a for loop over a str, comparisons of strs, `in`, a bool in a local
    text = "the quick brown fox jumps over the lazy dog, and then it sleeps. " * 400
    count = 0
    inside = False
    vowels = 0
    for ch in text:
        if ch in "aeiou":
            vowels += 1
        if ch == " " or ch == "," or ch == ".":
            inside = False
        elif not inside:
            inside = True
            count += 1
    return count, vowels


ROWS: dict[str, Callable[[], object]] = {"mandel": mandel, "nbody": nbody, "spectral": spectral, "matmul": matmul, "collatz": collatz,
                                         "sieve": sieve, "words": words}


def main() -> None:
    names = list(ROWS) if sys.argv[1] == "all" else [sys.argv[1]]
    for name in names:
        best = 1e9
        for _ in range(int(sys.argv[2])):
            start = time.perf_counter()
            result = ROWS[name]()
            best = min(best, time.perf_counter() - start)
        print(f"{name}\t{best * 1000:.2f}\t{result}")


main()
