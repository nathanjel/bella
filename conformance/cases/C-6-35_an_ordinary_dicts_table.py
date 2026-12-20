# clause: C-6-35
# spec: section 6
# status: P1
# source: Objects/dictobject.c (insert_to_emptydict, insert_combined_dict, insertion_resize, dictresize, dict_new_presized,
#         _PyDict_FromItems, dict_dict_merge, dict_dict_fromkeys, dict_set_fromkeys, copy_lock_held, dict_popitem, PyDict_Clear)
"""RL-1203, RL-1249, RL-1250 (Question 95: D-48 ended). A dict whose keys are all exact strs has a table of their own kind, and is
rebuilt when it gets its first other key; a dict that shares its class's keys gets a table of its own when it ends sharing them.
A rebuilt table has no place of a deleted entry, so it shows in a loop that stores and deletes: which entry comes next, and
whether the loop ends in a RuntimeError. It shows too in how many keys a lookup compares where their hashes are equal. Each
row makes a dict in one of many ways, with and without a key of another type, and walks it while its keys change, or looks
up in it keys that collide in full."""
from collections import Counter, OrderedDict, defaultdict
from collections.abc import Callable, Iterable

Dict = dict[object, object]
Make = Callable[[int, bool], Dict]


def names(n: int, other: bool) -> list[object]:
    """n keys, the middle one an int when `other` says so; the last one of 4 and of 9, where a table sized for all of them at once
    and one that meets the int on its way have other sizes."""
    keys: list[object] = [f"k{i}" for i in range(n)]
    if other and n:
        keys[n - 1 if n in (4, 9) else n // 2] = 7
    return keys


def stored(n: int, other: bool) -> Dict:
    d: Dict = {}
    for k in names(n, other):
        d[k] = 0
    return d


def display(n: int, other: bool) -> Dict:
    if n == 2:
        return {"k0": 0, 7 if other else "k1": 0}
    if n == 4:
        return {"k0": 0, "k1": 0, "k2": 0, 7 if other else "k3": 0}
    if n == 6:
        return {"k0": 0, "k1": 0, "k2": 0, 7 if other else "k3": 0, "k4": 0, "k5": 0}
    if n == 9:
        return {"k0": 0, "k1": 0, "k2": 0, "k3": 0, "k4": 0, "k5": 0, "k6": 0, "k7": 0, 7 if other else "k8": 0}
    return {"k0": 0, "k1": 0, "k2": 0, "k3": 0, "k4": 0, 7 if other else "k5": 0, "k6": 0, "k7": 0, "k8": 0, "k9": 0, "k10": 0}


def comprehension(n: int, other: bool) -> Dict:
    return {k: 0 for k in names(n, other)}


def pairs(n: int, other: bool) -> Dict:
    return dict([(k, 0) for k in names(n, other)])


def from_a_dict(n: int, other: bool) -> Dict:
    return dict(stored(n, other))


def unpacked(n: int, other: bool) -> Dict:
    return {**stored(n, other)}


def copied(n: int, other: bool) -> Dict:
    return stored(n, other).copy()


def copied_with_holes(n: int, other: bool) -> Dict:
    d = stored(n + 1, other)
    del d["k0"]
    return d.copy()


def mostly_deleted(n: int, other: bool) -> Dict:
    d = stored(3 * n, other)
    for i in range(2 * n):
        d.pop(f"k{i}", None)
    return d.copy()


def joined(n: int, other: bool) -> Dict:
    return stored(n // 2, False) | stored(n, other)


def updated(n: int, other: bool) -> Dict:
    d = stored(1, False)
    d.update(stored(n, other))
    return d


def from_keys_list(n: int, other: bool) -> Dict:
    return dict.fromkeys(names(n, other))


def from_keys_dict(n: int, other: bool) -> Dict:
    return dict.fromkeys(stored(n, other))


def from_keys_set(n: int, other: bool) -> Dict:
    made: Dict = {}
    for one in ("k0",):
        made = dict.fromkeys({one})
    for k in names(n, other):
        made[k] = 0
    return made


def was_general(n: int, other: bool) -> Dict:
    d: Dict = {5: 0}
    del d[5]
    d.update(stored(n, other))
    return d


def cleared(n: int, other: bool) -> Dict:
    d: Dict = {5: 0}
    d.clear()
    for k in names(n, other):
        d[k] = 0
    return d


def popped(n: int, other: bool) -> Dict:
    d = stored(n + 2, other)
    d.popitem()
    d.popitem()
    return d


def counted(n: int, other: bool) -> Dict:
    d: Dict = {}
    d.update(Counter(names(n, other)))
    return d


def ordered(n: int, other: bool) -> Dict:
    d: Dict = {}
    d.update(OrderedDict.fromkeys(names(n, other), 0))
    return d


def defaulted(n: int, other: bool) -> Dict:
    d: defaultdict[object, object] = defaultdict(int)
    for k in names(n, other):
        d[k]
    return d


class Holder:
    pass


def shared(n: int) -> Dict:
    x = Holder()
    for i in range(n):
        setattr(x, f"k{i}", 0)
    d: Dict = {}
    d = vars(x)  # type: ignore[assignment]
    return d


def ended_by_popitem(n: int, other: bool) -> Dict:
    d = shared(n + 1)
    d.popitem()
    if other:
        d[7] = 0
    return d


def ended_by_a_key(n: int, other: bool) -> Dict:
    d = shared(n)
    d[7 if other else "outside"] = 0
    return d


def ended_by_names(n: int, other: bool) -> Dict:
    d = shared(n)
    for i in range(40):
        d[f"x{i}"] = 0
    for i in range(40):
        del d[f"x{i}"]
    if other:
        d[7] = 0
    return d


def merged_while_shared(n: int, other: bool) -> Dict:
    class Fresh:
        pass
    x = Fresh()
    d: Dict = {}
    d = vars(x)  # type: ignore[assignment]
    d["k0"] = 0
    d.update(stored(n, other))
    return d


def from_keys_set_alone(n: int, other: bool) -> Dict:
    return dict.fromkeys(set(range(n))) if other else dict.fromkeys({"k0"})


MAKERS: list[Make] = [
    stored, display, comprehension, pairs, from_a_dict, unpacked, copied, copied_with_holes, mostly_deleted, joined, updated,
    from_keys_list, from_keys_dict, from_keys_set, was_general, cleared, popped, counted, ordered, defaulted, ended_by_popitem,
    ended_by_a_key, ended_by_names, merged_while_shared, from_keys_set_alone]


def walk(it: Iterable[object], d: Dict, new: list[object], at: int) -> list[object]:
    """What a loop visits that, from its step `at` on, deletes the first key and stores a new one, as long as there are any."""
    seen: list[object] = []
    fresh = iter(new)
    try:
        for k in it:
            seen.append(k)
            if len(seen) > at:
                for key in fresh:
                    del d[next(iter(d))]
                    d[key] = 1
                    break
    except RuntimeError as e:
        seen.append(type(e).__name__)
    return seen


NEW: list[list[object]] = [[99], ["new"], ["n1", "n2", "n3"], ["n1", 98, "n2", 97]]


def walks() -> None:
    for make in MAKERS:
        for n in (2, 6, 11):
            for other in (False, True):
                row: list[object] = []
                for new in NEW:
                    for at in (0, 1):
                        d = make(n, other)
                        row.append(len(walk(d, d, new, at)))
                        d = make(n, other)
                        seen = walk(reversed(d), d, new, at)
                        row.append((len(seen), seen[-1]))
                d = make(n, other)
                print(make.__name__, n, other, walk(d, d, [99], 0), row)


def rooms() -> None:
    """A loop that deletes a key and stores one at every step goes on until the table is full and built again, the new one with no
    place for what is gone: how long it lasts is how much room the table had, and how much the next one."""
    for make in MAKERS:
        row: list[object] = []
        for n in (4, 6, 9, 11):
            for other in (False, True):
                for first in ("z", 99):
                    d = make(n, other)
                    new: list[object] = [first, *(f"n{i}" for i in range(120))]
                    seen = walk(d, d, new, 0)
                    row.append((len(seen), len(walk(d, d, [f"m{i}" for i in range(120)], 0))))
        print("room", make.__name__, *row)


calls: list[str] = []


class Same:
    """All of one hash, each equal to itself alone; says when it is asked."""
    def __init__(self, label: str) -> None:
        self.label = label

    def __hash__(self) -> int:
        return 1_000_003

    def __eq__(self, other: object) -> bool:
        calls.append(self.label)
        return self is other


def collisions() -> None:
    """The slots keys of one hash take depend on the table's size when each came: the order they are asked in, at a lookup."""
    for make in MAKERS:
        for n in (2, 6, 11):
            d = make(n, False)
            a, b, c, last = Same("a"), Same("b"), Same("c"), Same("d")
            row: list[object] = []
            d[a] = 1
            d[b] = 2
            del d[a]
            for i in range(n):                   # until the table is full, or not: the rebuild drops a's place, which c takes otherwise
                d[f"more{i}"] = 0
            d[c] = 3
            for key in (last, b, c, a):
                calls.clear()
                found = key in d
                row.append(("".join(calls), found))
            print("collide", make.__name__, n, row)


walks()
rooms()
collisions()
