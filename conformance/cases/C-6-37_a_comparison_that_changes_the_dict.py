# clause: C-6-37
# spec: section 6
# status: P1
# source: Objects/dictobject.c (_Py_dict_lookup, do_lookup, insert_combined_dict: find_empty_slot after the lookup;
#         unicodekeys_lookup_generic over a class's shared keys), Objects/setobject.c (set_add_entry_takeref, set_lookkey)
"""Review A71 (RL-1255, RL-1257). A key's `__eq__` that stores or deletes other keys of the dict it is being compared in: the dict
then finds the new key's place as the table is by then, so every key it holds is found again. And an object's `__dict__`, asked by
a key whose hash is that of one of its class's names: the names are compared where the class's own table has them, whether the
object has the attribute or not, and the first that says yes decides. Each row says who was compared with whom, in order."""
from typing import Protocol


class Rows:
    """A fixed sequence of choices."""
    def __init__(self, seed: int) -> None:
        self.at = seed * 7919 + 12345

    def below(self, n: int) -> int:
        self.at = (self.at * 1103515245 + 12345) % 2147483648
        return self.at // 65536 % n


Step = tuple[str, str, int]


class Held(Protocol):
    def do(self, step: Step, key: Key) -> object: ...
    def keys(self) -> list[str]: ...


log: list[str] = []
todo: list[Step] = []
held: list[Held] = []
hashes: dict[str, int] = {}


class Key:
    def __init__(self, label: str) -> None:
        self.label = label

    def __hash__(self) -> int:
        return hashes[self.label]

    def __eq__(self, other: object) -> bool:
        assert isinstance(other, Key)
        log.append(self.label + other.label)
        if todo:
            step = todo.pop(0)
            if step[0] != "pass":
                log.append(f"{step[0]}:{held[0].do(step, Key(step[1]))}")
        return self.label == other.label


class InDict:
    def __init__(self) -> None:
        self.d: dict[Key, int] = {}

    def do(self, step: Step, key: Key) -> object:
        what, _, value = step
        if what == "store":
            self.d[key] = value
        elif what == "del":
            return self.d.pop(key, None)
        elif what == "setdefault":
            return self.d.setdefault(key, value)
        elif what == "update":
            self.d.update({key: value})
        else:
            return self.d.get(key)
        return None

    def keys(self) -> list[str]:
        return [f"{k.label}{v}" for k, v in self.d.items()]


class InSet:
    def __init__(self) -> None:
        self.s: set[Key] = set()

    def do(self, step: Step, key: Key) -> object:
        what = step[0]
        if what in ("store", "setdefault"):
            self.s.add(key)
        elif what == "del":
            self.s.discard(key)
        elif what == "update":
            self.s |= {key}
        else:
            return key in self.s
        return None

    def keys(self) -> list[str]:
        return [k.label for k in self.s]


def changes() -> None:
    groups = ((0,), (0, 8), (0, 1, 8, 64), (5, 13, 37))
    for seed in range(90):
        rows = Rows(seed)
        group = groups[rows.below(4)]
        for label in "abcdefgh":
            hashes[label] = group[rows.below(len(group))]

        def step(deep: bool, rows: Rows = rows) -> Step:
            kinds = ["store", "store", "del", "setdefault", "update", "get"] + ["pass"] * (4 if deep else 0)
            return kinds[rows.below(len(kinds))], "abcdefgh"[rows.below(8)], rows.below(100)

        steps = [(step(False), [step(True) for _ in range(rows.below(4))]) for _ in range(3 + rows.below(9))]
        for kind in (InDict, InSet):
            held[:] = [kind()]
            row: list[object] = []
            for first, then in steps:
                log.clear()
                todo[:] = then
                got = held[0].do(first, Key(first[1]))
                todo.clear()
                row.append((first[0], got, " ".join(log)))
                row.append([held[0].do(("get", label, 0), Key(label)) for label in "abcdefgh"])
            print(kind.__name__, seed, held[0].keys(), row)


class Name(str):
    """A query: the hash of a name, or a hash on its way, and the question it says yes to."""
    of: int
    yes: int
    asked: int

    def __hash__(self) -> int:
        return self.of

    def __eq__(self, other: object) -> bool:
        self.asked += 1
        return self.asked == self.yes


def query(of: int, yes: int) -> Name:
    q = Name("q")
    q.of, q.yes, q.asked = of, yes, 0
    return q


def shared() -> None:
    for seed in range(30):
        class Fresh:
            pass
        rows = Rows(seed)
        names = [f"n{seed}_{i}" for i in range(1 + rows.below(26))]
        first, x = Fresh(), Fresh()
        for name in names:
            setattr(first, name, 0)
        for name in names:
            if rows.below(3):
                setattr(x, name, name)
        d = vars(x)
        row: list[object] = []
        for name in [names[rows.below(len(names))] for _ in range(5)]:
            for yes in (0, 1, 2, 3):
                for of in (hash(name), hash(name) & 63):
                    for asked in (d, d.copy(), dict(d.items())):
                        q = query(of, yes)
                        row.append((asked.get(q), q.asked))
        print("shared", seed, len(d), row)


changes()
shared()
