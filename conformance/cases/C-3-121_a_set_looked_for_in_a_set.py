# clause: C-3-121
# spec: section 3 (set and frozenset: membership, remove and discard with a key that is a set)
# status: P1
# source: Objects/setobject.c (_PySet_Contains, frozenset___contains___impl, set_remove_impl, set_discard_impl, set_discard_key,
#         set_unhashable_type, frozenset_hash_impl)
"""A set looked for in a set. A set has no hash, and yet `{1, 2} in {frozenset({1, 2})}` is true: where the key's hash raises
a TypeError and the key is a set (or an instance of a subclass of set; a frozenset is not), membership looks for the key
itself under the hash its items would have frozen, and says nothing of the error. So the stored element is compared with
the set, not with a frozenset made of it; a frozenset's own failing hash is an error as any key's is, worded as a set
element's; and a comparison's error ends the search. `remove` and `discard` go another way to the same end: they look the key
up by its own hash first, word a failing hash's error (which asks the exception for its message), and where what comes of
that is a TypeError and the key is a set, look once more under the frozen hash: an element whose comparison raises a
TypeError is then compared twice. `remove` of a set that is not there raises KeyError with the set itself."""
from collections.abc import Callable

LOG: list[str] = []


def outcome(run: Callable[[], object]) -> str:
    try:
        value = run()
    except (TypeError, ValueError, KeyError) as e:
        return type(e).__name__
    return repr(value)


def show(label: str, run: Callable[[], object]) -> None:
    LOG.clear()
    result = outcome(run)
    print(label, "|", result, "|", ", ".join(LOG) if LOG else "-")


class Stored:
    """An element with the hash of an empty frozenset, which says what it is compared with."""

    def __init__(self, equal: bool) -> None:
        self.equal = equal

    def __hash__(self) -> int:
        return hash(frozenset())

    def __eq__(self, other: object) -> bool:
        LOG.append("compared with a " + type(other).__name__)
        return self.equal


class Refusing:
    """An element with the hash of an empty frozenset, whose comparison raises."""

    def __hash__(self) -> int:
        return hash(frozenset())

    def __eq__(self, other: object) -> bool:
        LOG.append("compared with a " + type(other).__name__)
        raise TypeError("no comparison")


class Message:
    def __str__(self) -> str:
        LOG.append("message asked")
        return "no hash"


class Narrower(TypeError):
    pass


class RaisingSet(set[int]):
    """A set whose own hash raises what it is given."""

    def __init__(self, error: BaseException) -> None:
        super().__init__()
        self.error = error

    def __hash__(self) -> int:   # type: ignore[override]
        raise self.error


class HashedSet(set[int]):
    """A set with a hash of its own, an empty frozenset's."""

    def __hash__(self) -> int:   # type: ignore[override]
        return hash(frozenset())


class RaisingFrozen(frozenset[int]):
    """A frozenset whose own hash raises what the class holds."""
    error: BaseException = TypeError(Message())

    def __hash__(self) -> int:
        raise self.error


def plain() -> None:
    print("-- a set as the key")
    members: set[object] = {frozenset({1, 2}), frozenset(), 7}
    frozen: frozenset[object] = frozenset(members)
    keys: list[tuple[str, set[int]]] = [("{1, 2}", {1, 2}), ("set()", set()), ("{3}", {3})]
    for name, key in keys:
        show(name + " in a set", lambda key=key: key in members)   # type: ignore[misc]
        show(name + " in a frozenset", lambda key=key: key in frozen)   # type: ignore[misc]
        show("set.__contains__ of " + name, lambda key=key: members.__contains__(key))   # type: ignore[misc]
        show("frozenset.__contains__ of " + name, lambda key=key: frozen.__contains__(key))   # type: ignore[misc]
    show("a list in a set", lambda: [1] in members)
    show("a dict in a frozenset", lambda: {1: 2} in frozen)


def removal() -> None:
    print("-- remove and discard")
    members: set[object] = {frozenset({1, 2}), frozenset(), 7}
    pair: set[int] = {1, 2}
    show("discard {1, 2}", lambda: members.discard(pair))
    print(sorted(repr(member) for member in members))
    show("discard it again", lambda: members.discard(pair))
    show("remove set()", lambda: members.remove(set()))
    print(sorted(repr(member) for member in members))
    show("remove set() again", lambda: members.remove(set()))
    missing: set[int] = {9}
    try:
        members.remove(missing)
    except KeyError as e:
        print("remove of a set that is not there: KeyError with the set itself:", e.args[0] is missing)
    show("discard a list", lambda: members.discard([1]))
    show("remove a list", lambda: members.remove([1]))


def what_is_compared() -> None:
    print("-- what the stored element is compared with")
    empty: set[int] = set()
    for equal in (True, False):
        members: set[object] = {Stored(equal)}
        frozen: frozenset[object] = frozenset(members)
        show(f"equal {equal}: in a set", lambda members=members: empty in members)   # type: ignore[misc]
        show(f"equal {equal}: in a frozenset", lambda frozen=frozen: empty in frozen)   # type: ignore[misc]
        show(f"equal {equal}: a frozenset in the set", lambda members=members: frozenset() in members)   # type: ignore[misc]
        show(f"equal {equal}: discard", lambda members=members: members.discard(empty))   # type: ignore[misc]
        print("left:", len(members))
        members.add(Stored(equal))
        show(f"equal {equal}: remove", lambda members=members: members.remove(empty))   # type: ignore[misc]
        print("left:", len(members))


def a_hash_that_raises() -> None:
    print("-- a key whose own hash raises")
    errors: list[tuple[str, BaseException]] = [("a TypeError", TypeError(Message())), ("a subclass of TypeError", Narrower(Message())),
                                               ("a ValueError", ValueError(Message()))]
    for name, error in errors:
        key = RaisingSet(error)
        members: set[object] = {frozenset(), 7}
        show(f"a set raising {name}: in", lambda key=key, members=members: key in members)   # type: ignore[misc]
        show(f"a set raising {name}: discard", lambda key=key, members=members: members.discard(key))   # type: ignore[misc]
        print("left:", len(members))
        members.add(frozenset())
        show(f"a set raising {name}: remove", lambda key=key, members=members: members.remove(key))   # type: ignore[misc]
        print("left:", len(members))
    for name, error in errors:
        RaisingFrozen.error = error
        frozen_key = RaisingFrozen()
        members = {frozenset(), 7}
        show(f"a frozenset raising {name}: in", lambda frozen_key=frozen_key, members=members: frozen_key in members)   # type: ignore[misc]
        show(f"a frozenset raising {name}: discard", lambda frozen_key=frozen_key, members=members: members.discard(frozen_key))   # type: ignore[misc]
        show(f"a frozenset raising {name}: remove", lambda frozen_key=frozen_key, members=members: members.remove(frozen_key))   # type: ignore[misc]
        print("left:", len(members))


def a_comparison_that_raises() -> None:
    print("-- an element whose comparison raises")
    keys: list[tuple[str, object]] = [("a frozenset", frozenset()), ("a set", set()), ("a set with a hash", HashedSet())]
    for name, key in keys:
        members: set[object] = {Refusing()}
        frozen: frozenset[object] = frozenset(members)
        show(f"{name}: in a set", lambda key=key, members=members: key in members)   # type: ignore[misc]
        show(f"{name}: in a frozenset", lambda key=key, frozen=frozen: key in frozen)   # type: ignore[misc]
        show(f"{name}: discard", lambda key=key, members=members: members.discard(key))   # type: ignore[misc]
        show(f"{name}: remove", lambda key=key, members=members: members.remove(key))   # type: ignore[misc]
        print("left:", len(members))


plain()
removal()
what_is_compared()
a_hash_that_raises()
a_comparison_that_raises()
