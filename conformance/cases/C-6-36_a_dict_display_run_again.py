# clause: C-6-36
# spec: section 6
# status: P1
# source: Python/ceval.c (_Py_BuildMap_StackRefSteal), Objects/dictobject.c (_PyDict_FromItems, dict_new_presized)
"""Question 95's K. A dict display with distinct str keys runs many times at one place: every run makes a dict of its own, whose
table is the keys', so what one is changed to shows in no other, its values die when it does, the first run's too, and a key
stored, deleted or looked up later finds the table as if each pair had been inserted. Displays of one to fifteen pairs (one
BUILD_MAP) and of more, of keys that only look alike, in a loop, a function that calls itself, a generator, a class body, a
default, and one whose third value fails the first times."""
import gc
from collections.abc import Callable, Iterator

gone: list[int] = []


class Value:
    def __init__(self, n: int) -> None:
        self.n = n

    def __del__(self) -> None:
        gone.append(self.n)


def one(n: int) -> dict[object, object]:
    return {"a": Value(n)}


def three(n: int) -> dict[object, object]:
    return {"id": Value(n), "name": n, "tags": [n]}


def five(n: int) -> dict[object, object]:
    return {"a": n, "b": Value(n), "c": n, "d": n, "e": n}


def six(n: int) -> dict[object, object]:
    return {"a": n, "b": Value(n), "c": n, "d": n, "e": n, "f": n}


def fifteen(n: int) -> dict[object, object]:
    return {"a": n, "b": n, "c": n, "d": n, "e": n, "f": n, "g": n, "h": n, "i": n, "j": n, "k": n, "l": n, "m": n, "n": n, "o": Value(n)}


def twenty(n: int) -> dict[object, object]:
    return {"a": n, "b": n, "c": n, "d": n, "e": n, "f": n, "g": n, "h": n, "i": n, "j": n, "k": n, "l": n, "m": n, "n": n, "o": n, "p": n,
            "q": n, "r": n, "s": n, "t": Value(n)}


def alike(n: int) -> dict[object, object]:
    return {"": n, "\u00e9": n, "e\u0301": n, "a\x00b": n, "a\x00": n, "\U0001f350": Value(n)}


def twice(n: int) -> dict[object, object]:
    return {"a": n, "b": Value(n), "a": -n}  # noqa: F601  # the same key again, on purpose


def mixed(n: int) -> dict[object, object]:
    return {"a": n, 1: n, "b": Value(n)}


MAKERS: list[Callable[[int], dict[object, object]]] = [one, three, five, six, fifteen, twenty, alike, twice, mixed]


def changed(d: dict[object, object], how: int) -> list[object]:
    """What a walk sees after a change, and what a change during it does."""
    if how == 0:
        del d[next(iter(d))]
        d["later"] = 0
    elif how == 1:
        for i in range(12):
            d[f"more{i}"] = i
    elif how == 2:
        d.popitem()
        d[5] = 0
    elif how == 3:
        d.clear()
        d["z"] = 0
    seen: list[object] = []
    try:
        for k in d:
            seen.append(k)
            if len(seen) == 1:
                del d[k]
                d["walk"] = 0
    except RuntimeError as e:
        seen.append(type(e).__name__)
    return [k if isinstance(k, int) else ascii(k) for k in seen]


def independent() -> None:
    for make in MAKERS:
        gone.clear()
        kept = [make(i) for i in range(6)]
        for how in range(4):
            kept[how][next(iter(kept[how]))] = "changed"
            print(make.__name__, how, changed(kept[how], how))
        print(make.__name__, "left", [len(d) for d in kept], "missing" in kept[5], [ascii(v) if not isinstance(v, Value) else v.n for v in kept[5].values()][:7])
        kept.clear()
        gc.collect()                             # for an interpreter that keeps a handled exception's frame until then
        print(make.__name__, "gone", sorted(gone))


def deep(n: int) -> list[dict[str, object]]:
    here: dict[str, object] = {"depth": n, "below": None, "log": []}
    if n == 0:
        return [here]
    below = deep(n - 1)
    here["below"] = below[0]
    return [here, *below]


def steps() -> Iterator[dict[str, int]]:
    for i in range(5):
        d = {"step": i, "twice": 2 * i}
        yield d
        d["after"] = i


tries = 0


def failing(n: int) -> int:
    global tries
    tries += 1
    if tries < 3:
        raise ValueError(tries)
    return n


def others() -> None:
    levels = deep(40)
    levels[3]["log"] = "other"
    del levels[7]["below"]
    print(len(levels), [sorted(d) for d in levels if len(d) != 3], levels[4], [d["depth"] for d in levels][::9])
    made = list(steps())
    print(made)
    for i in range(5):
        try:
            print({"x": Value(i).n, "y": i, "z": failing(i)})
        except ValueError as e:
            print("failed", e.args)

    for i in range(4):
        class Body:
            table = {"i": i, "j": i + 1}

        def with_default(d: dict[str, int] = {"k": i, "l": 0}) -> dict[str, int]:  # noqa: B006, B008  # one dict a function, on purpose
            d["l"] += 1
            return d
        Body.table["i"] += 10
        with_default()
        print(Body.table, with_default())


independent()
others()
