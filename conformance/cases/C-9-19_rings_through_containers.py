# clause: C-9-19
# spec: section 9 (D-04)
# status: P1
# source: Python/bytecodes.c (BUILD_LIST, BUILD_TUPLE, BUILD_MAP, BUILD_SET, LIST_APPEND, MAP_ADD, SET_ADD: the stack's references
#         moved into the container or let go of after it took its own), Python/gc.c (gc_collect_main)
"""Question 95's H. An object that is in a ring of references, with no other name left, is put in a container by a display, a
comprehension or an append; the container is let go of in one of several ways; a collection then finds the ring. Each row
prints how many objects of the ring were finalised before the collection, while the container held it, and after. The
compiled program lets go of a display's temporaries without telling the collector about them, since the container holds the
object then: whatever lets go of the container must do so."""
import gc
from collections.abc import Callable, Iterator

gone: list[str] = []


class Node:
    def __init__(self, name: str) -> None:
        self.name = name
        self.next: object = None

    def __del__(self) -> None:
        gone.append(self.name)


def ring(size: int) -> Node:
    """The first of `size` nodes, each holding the next and the last the first."""
    first = Node("0")
    last = first
    for i in range(1, size):
        node = Node(str(i))
        last.next = node
        last = node
    last.next = first
    return first


class Equal:
    """Equal to every other: a display of two keeps the first key, a set the first object."""
    def __init__(self, ring_of: Node) -> None:
        self.ring_of = ring_of
        self.me = self

    def __eq__(self, other: object) -> bool:
        return True

    def __hash__(self) -> int:
        return 1

    def __del__(self) -> None:
        gone.append("equal")


Make = Callable[[int], object]


def a_list(n: int) -> object:
    return [ring(n)]


def a_tuple(n: int) -> object:
    return (ring(n), 1)


def a_dict(n: int) -> object:
    return {"a": 1, "b": ring(n)}


def a_dict_twice(n: int) -> object:
    return {"a": ring(n), "b": 1, "a": ring(n)}  # noqa: F601  # the first value is replaced, on purpose


def a_dict_int_keys(n: int) -> object:
    return {1: ring(n), 1.0: ring(n)}  # noqa: F601  # equal keys, on purpose


def a_dict_key(n: int) -> object:
    return {ring(n): 1}


def a_set(n: int) -> object:
    return {ring(n), ring(n)}


def a_set_equal(n: int) -> object:
    return {Equal(ring(n)), Equal(ring(n))}


def nested(n: int) -> object:
    return [{"a": [ring(n)], "b": (ring(n), [])}]


def a_comprehension(n: int) -> object:
    return [ring(n) for _ in range(2)]


def a_dict_comprehension(n: int) -> object:
    return {k: ring(n) for k in ("a", "b", "a")}


def a_set_comprehension(n: int) -> object:
    return {ring(n) for _ in range(2)}


def an_append(n: int) -> object:
    out: list[object] = []
    out.append(ring(n))
    out += [ring(n)]
    return out


def itself(n: int) -> object:
    out: list[object] = [ring(n)]
    out.append(out)
    return [out]


def into_the_ring(n: int) -> object:
    first = ring(n)
    first.next = [first, first.next, {"first": first}]
    return [first]


def a_generator(n: int) -> object:
    def steps() -> Iterator[object]:
        held = [ring(n)]
        yield held
        yield [held, ring(n)]
    it = steps()
    return [it, next(it), next(it)]


def a_closure(n: int) -> object:
    held = {"a": ring(n)}

    def get() -> object:
        return held
    return (get,)


MAKERS: list[Make] = [
    a_list, a_tuple, a_dict, a_dict_twice, a_dict_int_keys, a_dict_key, a_set, a_set_equal, nested, a_comprehension, a_dict_comprehension,
    a_set_comprehension, an_append, itself, into_the_ring, a_generator, a_closure]


def drop(c: object) -> None:
    """Nothing: the caller's name goes."""


def clear(c: object) -> None:
    if isinstance(c, list | dict | set):
        c.clear()


def take(c: object) -> None:
    if isinstance(c, list | set):
        c.pop()
    elif isinstance(c, dict):
        c.popitem()


def put_over(c: object) -> None:
    if isinstance(c, list):
        c[0] = None
    elif isinstance(c, dict):
        for k in list(c):
            c[k] = None


def into_itself(c: object) -> None:
    """The container joins a ring of its own."""
    if isinstance(c, list):
        c.append([c])
    elif isinstance(c, dict):
        c["itself"] = [c]


WAYS: list[Callable[[object], None]] = [drop, clear, take, put_over, into_itself]


def counts() -> str:
    """How many went since the last look, by name."""
    seen = {n: gone.count(n) for n in sorted(set(gone))}
    gone.clear()
    return " ".join(f"{n}:{k}" for n, k in seen.items()) or "none"


def row(make: Make, way: Callable[[object], None], size: int, look_first: bool) -> None:
    gone.clear()
    held = make(size)
    made = counts()
    if look_first:
        gc.collect()                             # nothing of it may go: the container is held
        made += " | " + counts()
    way(held)
    del held
    left = counts()
    gc.collect()
    found = counts()
    gc.collect()
    print(make.__name__, way.__name__, size, look_first, "| made:", made, "| let go:", left, "| collected:", found, "| again:", counts())


def main() -> None:
    gc.collect()
    gc.disable()                                 # the collections are the rows' own
    for make in MAKERS:
        for way in WAYS:
            for size in (1, 2, 3):
                for look_first in (False, True):
                    row(make, way, size, look_first)


main()
