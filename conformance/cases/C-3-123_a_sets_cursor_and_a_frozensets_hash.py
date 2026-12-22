# clause: C-3-123
# spec: section 3 (set and frozenset: pop's order, equality of two frozensets, membership in a frozenset, what a failed
#       operation lets go of)
# status: P1
# source: Objects/setobject.c (set_pop_impl, set_clear_internal, set_empty_to_minsize, set_swap_bodies, frozenset_hash,
#         set_richcompare, set_lookkey, set_compare_frozenset, frozenset___contains___impl, set_intersection, set_difference,
#         set_update_iterable_lock_held, set_difference_update_internal)
"""What a set remembers beside its elements. `pop` takes the first element at or after a cursor and leaves the cursor behind
it; a set that is emptied (`clear`, `__init__`, `s -= s`, `s ^= s`) keeps its cursor, and a set that takes another's
elements (`&=`) keeps its own. A frozenset keeps its hash once it was asked for, and two frozensets of one size whose kept
hashes differ are unequal without an element compared. An exact frozenset asks whether an element is the key itself before
it compares hashes, so a key whose hash moved is still found in it; a set, and a frozenset subclass asked by `in`, compare
the hashes first. And an operation that a comparison ends lets go of its values in the C's order: the result it was making
before the key in hand, the iterator before the item it gave."""
from collections.abc import Callable, Iterator

LOG: list[str] = []


def show(label: str, run: Callable[[], object]) -> None:
    LOG.clear()
    try:
        result = repr(run())
    except (ValueError, KeyError) as e:
        result = type(e).__name__
    print(label, "|", result, "|", " ".join(LOG) if LOG else "-")


# ---- pop's cursor ----

def pops(s: set[int], count: int) -> list[int]:
    return [s.pop() for _ in range(count)]


def after_clear() -> object:
    s = {0, 1, 2}
    first = s.pop()
    s.clear()
    s.update([0, 1])
    return first, s.pop(), sorted(s)


def after_init() -> object:
    s = {0, 1, 2, 3}
    first = pops(s, 2)
    s.__init__([0, 1, 2, 3])  # type: ignore[misc]
    return first, pops(s, 4)


def after_minus_itself() -> object:
    s = {5, 6, 7, 8}
    first = pops(s, 2)
    s -= s
    s.update([5, 6, 7, 8])
    return first, pops(s, 4)


def after_xor_itself() -> object:
    s = {5, 6, 7, 8}
    first = pops(s, 3)
    s ^= s
    s.update([1, 2, 3, 4, 5])
    return first, pops(s, 5)


def after_difference_update_itself() -> object:
    s = {0, 1, 2, 3, 4}
    first = pops(s, 4)
    s.difference_update(s)
    s.update(range(8))
    return first, pops(s, 8)


def after_taking_anothers() -> object:
    s = {0, 1, 2, 3, 4}
    first = pops(s, 3)
    s.update([0, 1, 2])
    s &= {0, 1, 2, 3, 4, 5, 6}
    other = {0, 1, 2, 3, 4}
    other &= s
    return first, pops(s, len(s)), pops(other, len(other))


def after_growing() -> object:
    s = set(range(5))
    first = pops(s, 4)
    s.update(range(40))
    return first, pops(s, 6)


def after_shrinking() -> object:
    s = set(range(100))
    first = pops(s, 70)[-3:]
    s.clear()
    s.update(range(6))
    return first, pops(s, 6)


def a_copy_starts_again() -> object:
    s = {0, 1, 2, 3}
    first = pops(s, 2)
    return first, pops(s.copy(), 2), pops(set(s), 2), pops(s | set(), 2)


def emptied_by_pops() -> object:
    s = {0, 1, 2}
    first = pops(s, 3)
    s.update([0, 1, 2])
    return first, pops(s, 3)


show("a cursor after clear", after_clear)
show("a cursor after __init__", after_init)
show("a cursor after s -= s", after_minus_itself)
show("a cursor after s ^= s", after_xor_itself)
show("a cursor after difference_update(s)", after_difference_update_itself)
show("a cursor after &=", after_taking_anothers)
show("a cursor in a larger table", after_growing)
show("a cursor past a smaller table", after_shrinking)
show("a copy's cursor", a_copy_starts_again)
show("a cursor after the last pop", emptied_by_pops)


# ---- a frozenset's kept hash ----

class Counted:
    """An element that says when it is compared."""

    def __init__(self, name: str, number: int) -> None:
        self.name = name
        self.number = number

    def __hash__(self) -> int:
        return self.number

    def __eq__(self, other: object) -> bool:
        LOG.append(f"eq:{self.name}")
        return isinstance(other, Counted) and self.number == other.number


def pair() -> tuple[frozenset[object], frozenset[object]]:
    return frozenset([Counted("a1", 1), Counted("a2", 2)]), frozenset([Counted("b1", 1), Counted("b3", 3)])


def neither_hashed() -> object:
    a, b = pair()
    return a == b, a != b


def one_hashed() -> object:
    a, b = pair()
    hash(a)
    return a == b, b == a


def both_hashed() -> object:
    a, b = pair()
    hash(a)
    hash(b)
    return a == b, a != b, b == a


def both_hashed_by_a_dict() -> object:
    a, b = pair()
    kept = {a: "a", b: "b"}
    return a == b, len(kept)


def both_hashed_and_equal() -> object:
    a = frozenset([Counted("a1", 1), Counted("a2", 2)])
    b = frozenset([Counted("b1", 1), Counted("b2", 2)])
    return hash(a) == hash(b), a == b


def hashed_by_its_method() -> object:
    a, b = pair()
    a.__hash__()
    frozenset.__hash__(b)
    return a == b


def a_set_beside_a_hashed_frozenset() -> object:
    a, b = pair()
    hash(a)
    return a == set(b), set(a) == b


def sizes_differ() -> object:
    a, _ = pair()
    hash(a)
    return a == frozenset([Counted("c1", 1)])


def ordered() -> object:
    a, b = pair()
    hash(a)
    hash(b)
    return a <= b, a < b


class Hashed(frozenset[object]):
    pass


class Renumbered(frozenset[object]):
    def __hash__(self) -> int:
        return 7


def subclasses() -> object:
    a = Hashed([Counted("a1", 1), Counted("a2", 2)])
    b = Hashed([Counted("b1", 1), Counted("b3", 3)])
    hash(a)
    hash(b)
    return a == b


def subclasses_with_their_own_hash() -> object:
    a = Renumbered([Counted("a1", 1), Counted("a2", 2)])
    b = Renumbered([Counted("b1", 1), Counted("b3", 3)])
    return hash(a), hash(b), a == b


show("neither frozenset hashed", neither_hashed)
show("one frozenset hashed", one_hashed)
show("both frozensets hashed", both_hashed)
show("both hashed as a dict's keys", both_hashed_by_a_dict)
show("both hashed, and equal", both_hashed_and_equal)
show("hashed by __hash__", hashed_by_its_method)
show("a set beside a hashed frozenset", a_set_beside_a_hashed_frozenset)
show("hashed, of two sizes", sizes_differ)
show("hashed, and ordered", ordered)
show("two of a subclass, hashed", subclasses)
show("two of a subclass with its own hash", subclasses_with_their_own_hash)


# ---- a key whose hash moves ----

class Moving:
    """A key whose hash is eight more at each asking: every one starts at the same place of a small table."""

    def __init__(self) -> None:
        self.asked = 0

    def __hash__(self) -> int:
        self.asked += 1
        LOG.append(f"hash:{self.asked * 8}")
        return self.asked * 8

    def __eq__(self, other: object) -> bool:
        LOG.append("eq")
        return self is other


def in_a_frozenset() -> object:
    key = Moving()
    return key in frozenset([key])


def in_a_set() -> object:
    key = Moving()
    return key in {key}


def in_a_subclass() -> object:
    key = Moving()
    return key in Hashed([key])


def by_the_method() -> object:
    key = Moving()
    return frozenset([key]).__contains__(key), Hashed([key]).__contains__(key), {key}.__contains__(key)


def by_frozensets_method_on_a_subclass() -> object:
    key = Moving()
    return frozenset.__contains__(Hashed([key]), key)


def a_frozenset_below_another() -> object:
    key = Moving()
    inner = frozenset([key])
    return frozenset([key]) <= inner, {key} <= inner, inner <= {key}


def a_frozenset_below_a_subclass() -> object:
    key = Moving()
    return frozenset([key]) <= Hashed([key]), Hashed([key]) <= frozenset([key]), Hashed([key]) == frozenset([key])


def a_frozenset_met_by_another() -> object:
    key = Moving()
    inner = frozenset([key])
    return sorted(len(x) for x in (inner & frozenset([key]), inner & {key}, {key} & inner, inner - frozenset([key])))


def one_of_two() -> object:
    key = Moving()
    other = Moving()
    return key in frozenset([other, key]), other in frozenset([other, key])


show("a moved key in a frozenset", in_a_frozenset)
show("a moved key in a set", in_a_set)
show("a moved key in a frozenset subclass", in_a_subclass)
show("a moved key by __contains__", by_the_method)
show("a moved key by frozenset.__contains__ on a subclass", by_frozensets_method_on_a_subclass)
show("a moved key's frozenset below another", a_frozenset_below_another)
show("a moved key's frozenset below a subclass's", a_frozenset_below_a_subclass)
show("a moved key's frozenset met by another", a_frozenset_met_by_another)
show("one moved key of two", one_of_two)


# ---- what an operation a comparison ends lets go of ----

class Ending:
    """An element that says when it dies, and is equal to another of its number."""

    def __init__(self, name: str, number: int) -> None:
        self.name = name
        self.number = number

    def __hash__(self) -> int:
        return self.number

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, Ending):
            return NotImplemented
        return self.number == other.number

    def __del__(self) -> None:
        LOG.append(f"-{self.name}")


class Refusing:
    """An element of the given hash whose comparison empties the sets it was told of, lets go of its argument and raises."""

    def __init__(self, number: int, emptied: list[set[object]]) -> None:
        self.number = number
        self.emptied = emptied

    def __hash__(self) -> int:
        return self.number

    def __eq__(self, other: object) -> bool:
        LOG.append("refused")
        for s in self.emptied:
            s.clear()
        self.emptied.clear()
        del other
        raise ValueError


class Giving:
    """An iterator that makes its items as they are asked for, and says when it dies."""

    def __init__(self, numbers: list[int]) -> None:
        self.numbers = numbers

    def __iter__(self) -> Giving:
        return self

    def __next__(self) -> object:
        if not self.numbers:
            raise StopIteration
        number = self.numbers.pop(0)
        return Ending(f"item{number}", number)

    def __del__(self) -> None:
        LOG.append("-iterator")


class Source:
    """An iterable whose iterator is an object of its own."""

    def __init__(self, numbers: list[int]) -> None:
        self.numbers = numbers

    def __iter__(self) -> Iterator[object]:
        return Giving(list(self.numbers))


def size(value: object) -> object:
    return len(value) if isinstance(value, (set, frozenset)) else value


def ended(run: Callable[[set[object], set[object]], object], left_numbers: list[int], right_numbers: list[int]) -> Callable[[], object]:
    """`run` on two sets: the left one has an element that refuses to be compared, of hash 2, and the right one an element of
    that hash."""
    def body() -> object:
        emptied: list[set[object]] = []
        left: set[object] = {Ending(f"l{n}", n) for n in left_numbers}
        right: set[object] = {Ending(f"r{n}", n) for n in right_numbers}
        left.add(Refusing(2, emptied))
        emptied += [left, right]
        try:
            return size(run(left, right))
        finally:
            LOG.append("ended")
    return body


def given(method: str, numbers: list[int]) -> Callable[[], object]:
    """A method of a set whose one element refuses, given an iterable whose iterator makes its items."""
    def body() -> object:
        emptied: list[set[object]] = []
        target: set[object] = {Refusing(2, emptied)}
        emptied.append(target)
        source = Source(numbers)
        try:
            if method == "update":
                target.update(source)
            elif method == "difference_update":
                target.difference_update(source)
            elif method == "intersection":
                return size(target.intersection(source))
            elif method == "intersection_update":
                target.intersection_update(source)
            elif method == "symmetric_difference_update":
                target.symmetric_difference_update(source)
            elif method == "symmetric_difference":
                return size(target.symmetric_difference(source))
            elif method == "union":
                return size(target.union(source))
            elif method == "issuperset":
                return target.issuperset(source)
            elif method == "issubset":
                return target.issubset(source)
            elif method == "isdisjoint":
                return target.isdisjoint(source)
            else:
                return size(target.difference(source))
            return len(target)
        finally:
            LOG.append("ended")
    return body


show("a & b ended by a comparison", ended(lambda a, b: a & b, [1], [1, 2]))
show("b & a ended by a comparison", ended(lambda a, b: b & a, [1], [1, 2]))
show("a & b ended, three and two", ended(lambda a, b: a & b, [1, 3], [1, 2]))
show("b - a ended at the first key", ended(lambda a, b: b - a, [], [1, 2]))
show("b - a ended at the second key", ended(lambda a, b: b - a, [7], [1, 2, 3]))
show("a - b ended by a comparison", ended(lambda a, b: a - b, [1], [1, 2]))
show("a ^ b ended by a comparison", ended(lambda a, b: a ^ b, [1], [1, 2]))
show("b ^ a ended by a comparison", ended(lambda a, b: b ^ a, [1], [1, 2]))
show("a | b ended by a comparison", ended(lambda a, b: a | b, [1], [1, 2]))
show("b | a ended by a comparison", ended(lambda a, b: b | a, [1], [1, 2]))
show("b <= a ended by a comparison", ended(lambda a, b: b <= a, [1], [1, 2]))
show("a >= b ended by a comparison", ended(lambda a, b: a >= b, [1], [1, 2]))
show("a == b ended by a comparison", ended(lambda a, b: a == b, [1], [1, 2]))
show("isdisjoint ended by a comparison", ended(lambda a, b: b.isdisjoint(a), [7], [1, 2]))
show("a &= b ended by a comparison", ended(lambda a, b: a.intersection_update(b), [1], [1, 2]))
show("b &= a ended by a comparison", ended(lambda a, b: b.intersection_update(a), [1], [1, 2]))
show("b -= a ended by a comparison", ended(lambda a, b: b.difference_update(a), [7], [1, 2]))
show("a -= b ended by a comparison", ended(lambda a, b: a.difference_update(b), [7], [1, 2]))
show("b ^= a ended by a comparison", ended(lambda a, b: b.symmetric_difference_update(a), [1], [1, 2]))
show("a ^= b ended by a comparison", ended(lambda a, b: a.symmetric_difference_update(b), [1], [1, 2]))
show("b |= a ended by a comparison", ended(lambda a, b: b.update(a), [1], [1, 2]))
show("a |= b ended by a comparison", ended(lambda a, b: a.update(b), [1], [1, 2]))
for name in ("update", "difference_update", "intersection", "intersection_update", "symmetric_difference_update",
             "symmetric_difference", "union", "issuperset", "issubset", "isdisjoint", "difference"):
    show(f"{name} of an iterable, ended at its first item", given(name, [2, 3]))
    show(f"{name} of an iterable, ended at its second item", given(name, [5, 2, 3]))
