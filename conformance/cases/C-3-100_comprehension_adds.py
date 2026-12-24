# clause: C-3-100
# spec: section 3 (expressions: comprehensions of all four kinds) (D-05)
# status: P1
# source: Python/codegen.c (codegen_comprehension_generator: LIST_APPEND, SET_ADD, MAP_ADD at the element's position), Python/bytecodes.c
"""A comprehension adds each item to its own new list, set or dict as CPython's LIST_APPEND, SET_ADD and MAP_ADD do: in a
set, the hashes and comparisons an add makes, the first of two equal items kept and the second let go of at its add; in a
dict, the key evaluated before the value, the first key kept and the value replaced, the old value let go of at the add; an
error an add raises (an unhashable item, a __hash__ or __eq__ that raises) at the line of the item, of the key in a dict, in
a function, at a module's top level and in a class body; and the results exact lists, sets and dicts."""
log: list[str] = []


class Key:
    def __init__(self, name: str, h: int, fail: str = "") -> None:
        self.name, self.h, self.fail = name, h, fail

    def __hash__(self) -> int:
        log.append(f"hash {self.name}")
        if self.fail == "hash":
            raise LookupError(self.name)
        return self.h

    def __eq__(self, other: object) -> bool:
        log.append(f"eq {self.name}")
        if self.fail == "eq":
            raise LookupError(self.name)
        return isinstance(other, Key) and self.h == other.h

    def __del__(self) -> None:
        log.append(f"del {self.name}")

    def __repr__(self) -> str:
        return self.name


class Value:
    def __init__(self, name: str) -> None:
        self.name = name

    def __del__(self) -> None:
        log.append(f"del {self.name}")

    def __repr__(self) -> str:
        return self.name


def made(name: str) -> str:
    log.append(f"made {name}")
    return name


def drain() -> list[str]:
    out = log[:]
    log.clear()
    return out


def line(exc: BaseException) -> int:
    """The line of the add: the traceback's first entry, the frame that made it and caught the error."""
    assert exc.__traceback__ is not None
    return exc.__traceback__.tb_lineno


def errors() -> tuple[list[str], list[str]]:
    """What happened up to an add's error, and what was let go of: the latter sorted, since the traceback holds the frame
    of the method that raised, and with it its arguments, until the handler ends."""
    out = drain()
    return [e for e in out if not e.startswith("del")], sorted(e for e in out if e.startswith("del"))


squares = [made(str(i)) for i in range(3) if i != 1]
print("list:", type(squares) is list, squares, drain())

kept = {Key(n, h) for n, h in (("a", 1), ("a2", 1), ("b", 2))}
print("set:", type(kept) is set, sorted(k.name for k in kept), drain())
del kept
print("set released:", sorted(drain()))

mapped = {Key(k, h): Value(v) for k, h, v in (("k1", 1, "v1"), ("k1b", 1, "v3"), ("k2", 2, "v2"))}
print("dict:", type(mapped) is dict, sorted((k.name, v.name) for k, v in mapped.items()), drain())
del mapped
print("dict released:", sorted(drain()))

ordered = {made("key " + k): made("value " + k) for k in "xy"}
print("key before value:", ordered, drain())


def where_set() -> None:
    try:
        found = {
            Key(n, 7, fail)
            for n, fail in (("p", "eq"), ("q", ""))
        }
        print(found)
    except LookupError as exc:
        print("set's add:", type(exc).__name__, exc.args, line(exc), errors()[0])
    print("released:", errors()[1])


def where_dict() -> None:
    try:
        found = {
            Key(n, 3, "hash"):
                made(n)
            for n in "r"
        }
        print(found)
    except LookupError as exc:
        print("dict's add:", type(exc).__name__, exc.args, line(exc), errors()[0])
    print("released:", errors()[1])


def where_list() -> None:
    rows = {(n,): [n] for n in "st"}
    try:
        grid = {
            tuple(r)
            if r[0] == "s" else
            r   # an unhashable item, the second
            for r in rows.values()
        }
        print(grid)
    except TypeError as exc:
        print("unhashable item:", type(exc).__name__, line(exc))
    nested = [[(i, j) for j in range(i)] for i in range(3)]
    print("nested:", nested, type(nested[1]) is list)


where_set()
where_dict()
where_list()

try:
    {Key("m", 1, "hash") for _ in "u"}
except LookupError as exc:
    print("module:", exc.args, line(exc), errors()[0])
print("released:", errors()[1])


class InClass:
    try:
        table = {Key("c", 1): n for n in "v"}
        names = [n.upper() for n in "wx"]
        clash = {
            Key(n, 5, "eq")
            for n in "yz"
        }
    except LookupError as exc:
        print("class body:", exc.args, line(exc), names, len(table), errors()[0])
    print("released:", errors()[1])

