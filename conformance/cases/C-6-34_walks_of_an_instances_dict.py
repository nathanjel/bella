# clause: C-6-34
# spec: section 6
# status: P1
# source: Objects/dictobject.c (_PyDict_Next, dictiter_iternextkey and its kin, dictreviter_iter_lock_held over a split table:
#         get_index_from_order; delete_index_from_values; dict_equal: by the keys' index; dict_dict_merge)
"""Review A68 (RL-1245, RL-1246). The `__dict__` of an object shares its class's keys, so its entries are found by the position in
the order its attributes were stored in, and that order closes up when one is deleted. A loop over `vars(x)` that deletes an
attribute it has passed and stores it again therefore skips the next one and meets the stored one at the end, where a loop over an
ordinary dict with the same entries goes on in place. `==` compares the values in the order of the class's keys, whatever order
the object's attributes were stored in. The same holds of a copy, and of the dict of an object that is gone."""
from collections.abc import Callable, Iterable


class Point:
    def __init__(self) -> None:
        self.a: object = 1
        self.b: object = 2
        self.c: object = 3
        self.d: object = 4


class Back(Point):
    def __init__(self) -> None:
        self.d = 4
        self.c = 3
        self.b = 2
        self.a = 1


Dict = dict[str, object]


def owned() -> tuple[object, Dict]:
    x = Back()
    return x, vars(x)


def copied() -> tuple[object, Dict]:
    return None, vars(Back()).copy()


def left() -> tuple[object, Dict]:
    x = Back()
    d = vars(x)
    del x
    return None, d


def ordinary() -> tuple[object, Dict]:
    return None, {"d": 4, "c": 3, "b": 2, "a": 1}


KINDS: list[Callable[[], tuple[object, Dict]]] = [owned, copied, left, ordinary]


def again(d: Dict, name: str) -> None:
    v = d.pop(name)
    d[name] = v


def later(d: Dict, name: str) -> Callable[[], None]:
    return lambda: again(d, name)


def renamed(d: Dict, name: str) -> None:
    del d[name]
    d["new"] = 0


def keys(d: Dict) -> Iterable[object]:
    return d


def values(d: Dict) -> Iterable[object]:
    return d.values()


def items(d: Dict) -> Iterable[object]:
    return d.items()


def back_keys(d: Dict) -> Iterable[object]:
    return reversed(d)


def back_values(d: Dict) -> Iterable[object]:
    return reversed(d.values())


def back_items(d: Dict) -> Iterable[object]:
    return reversed(d.items())


def loops() -> None:
    for kind in KINDS:
        for way in (keys, values, items, back_keys, back_values, back_items):
            for change in (again, renamed):
                for step, name in ((0, "d"), (1, "d"), (1, "b"), (0, "a"), (3, "a")):
                    keep, d = kind()
                    seen: list[object] = []
                    try:
                        for x in way(d):
                            seen.append(x)
                            if len(seen) == step + 1:
                                change(d, name)
                    except RuntimeError as e:
                        seen.append(type(e).__name__)
                    print(kind.__name__, way.__name__, change.__name__, step, name, seen, list(d))
                    del keep


class Value:
    def __init__(self, name: str, log: list[str], fails: bool = False) -> None:
        self.name = name
        self.log = log
        self.fails = fails

    def __eq__(self, other: object) -> bool:
        self.log.append(self.name)
        if self.fails:
            raise ValueError(self.name)
        return True


class Record:
    def __init__(self, names: str, log: list[str], fails: str = "") -> None:
        for n in names:
            setattr(self, n, Value(n, log, n in fails))

    def __eq__(self, other: object) -> bool:
        return isinstance(other, Record) and self.__dict__ == other.__dict__


def equality() -> None:
    log: list[str] = []
    first = Record("pqrs", log)                 # the class's keys: p, q, r, s
    for names in ("pqrs", "srqp", "qsrp", "rspq"):
        x, y = Record(names, log), Record("sqpr", log)
        log.clear()
        print("equal", names, x == y, log)
        log.clear()
        print("equal, the other way", names, y == x, log)
        log.clear()
        print("a copy", names, vars(x).copy() == vars(y), log)
        log.clear()
        print("an ordinary one", names, dict(vars(x)) == vars(y), log)
        z = Record(names, log, "qr")
        log.clear()
        try:
            print(z == y)
        except ValueError as e:
            print("raised", names, e.args, log)
    del first


class Gone:
    def __init__(self, act: Callable[[], None]) -> None:
        self.act = act

    def __del__(self) -> None:
        self.act()


def updates() -> None:
    for kind in KINDS:
        for name in ("d", "c", "a"):
            keep, d = kind()
            into: Dict = {"d": Gone(later(d, name)), "z": 0}
            into.update(d)
            print("update", kind.__name__, name, into, d)
            del keep


class Shown:
    def __init__(self, act: Callable[[], None]) -> None:
        self.act = act

    def __repr__(self) -> str:
        self.act()
        return "shown"


def shown() -> None:
    for kind in KINDS:
        for name in ("d", "c", "a"):
            keep, d = kind()
            d["c"] = Shown(later(d, name))
            print("repr", kind.__name__, name, repr(d), list(d))
            d.clear()
            del keep


loops()
equality()
updates()
shown()
