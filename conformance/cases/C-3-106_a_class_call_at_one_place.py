# clause: C-3-106
# spec: section 3 (D-49)
# status: P1
# source: Objects/typeobject.c (type_call, object_new, object_init, slot_tp_new, slot_tp_init, update_one_slot, type_set_abstractmethods); Python/specialize.c (specialize_class_call); Python/bytecodes.c (CALL_ALLOC_AND_ENTER_INIT, EXIT_INIT_CHECK)
"""A class called at one place, run many times, makes its instances as the first call did only while nothing it depended
on has changed: `__init__` replaced, deleted, or found on a base that changes; a `__new__` added to the class or a base,
returning an instance or something else, and deleted again; `__init__` that is a property, a bound built-in or a static
method; `__abstractmethods__` set and cleared; a metaclass's `__call__` added and removed; a
class whose metaclass gives its MRO; an `__init__` that replaces itself during its first call. An `__init__` that
returns something other than None, or raises, ends the call with an exception, and the instance made dies when nothing
holds it any more. Several classes through one place each get their own `__init__`; keywords, `*args` and an argument
a keyword call passes as a temporary are given to `__init__` as at any call. Each row prints what was made, which
`__init__` ran with what, and what was raised (its type) or what died."""
# ruff: noqa: B009, B010
# (getattr, setattr and delattr with a name written out: methods replaced on classes after they are made)
from __future__ import annotations

from collections.abc import Callable

events: list[str] = []


def show(label: str, made: object) -> None:
    state = vars(made) if hasattr(made, "__dict__") else repr(made)
    print(f"{label}: {type(made).__name__} {state} {events}")
    events.clear()


def logged(label: str) -> None:
    print(f"{label}: {events}")
    events.clear()


def failed(label: str, error: BaseException) -> None:
    print(f"{label}: {type(error).__name__} {events}")
    events.clear()


# a warm place, then __init__ replaced, deleted and given back
class Point:
    def __init__(self, x: int, y: int) -> None:
        events.append(f"init {x} {y}")
        self.x = x
        self.y = y


def make_point(x: int, y: int) -> object:
    return Point(x, y)


def init_other(self: Point, x: int, y: int) -> None:
    events.append(f"other {x} {y}")
    self.x = -x


original_init = Point.__init__
for i in range(4):
    show(f"warm {i}", make_point(i, i + 1))
setattr(Point, "__init__", init_other)
for i in range(3):
    show(f"replaced {i}", make_point(i, 0))
delattr(Point, "__init__")
for i in range(3):
    try:
        show(f"deleted {i}", make_point(i, 0))
    except TypeError as e:
        failed(f"deleted {i}", e)
setattr(Point, "__init__", original_init)
for i in range(3):
    show(f"given back {i}", make_point(i, 2))


# __init__ on a base, replaced there, then one of the subclass's own
class Base:
    def __init__(self, n: int) -> None:
        events.append(f"base {n}")
        self.n = n


class Derived(Base):
    pass


def make_derived(n: int) -> object:
    return Derived(n)


def base_other(self: Base, n: int) -> None:
    events.append(f"base other {n}")
    self.n = n * 10


def derived_own(self: Derived, n: int) -> None:
    events.append(f"derived own {n}")


for i in range(3):
    show(f"base {i}", make_derived(i))
setattr(Base, "__init__", base_other)
for i in range(2):
    show(f"base replaced {i}", make_derived(i))
setattr(Derived, "__init__", derived_own)
for i in range(2):
    show(f"derived's own {i}", make_derived(i))
delattr(Derived, "__init__")
for i in range(2):
    show(f"derived's own gone {i}", make_derived(i))


# a __new__ added to the class: one that makes an instance, one that gives something else, then deleted
class Made:
    def __init__(self, n: int) -> None:
        events.append(f"made init {n}")
        self.n = n


def make_made(n: int) -> object:
    return Made(n)


def new_instance(cls: type[Made], n: int) -> Made:
    events.append(f"new {n}")
    return object.__new__(cls)


def new_other(cls: type[Made], n: int) -> object:
    events.append(f"new other {n}")
    return n * 100


for i in range(3):
    show(f"no __new__ {i}", make_made(i))
setattr(Made, "__new__", new_instance)
for i in range(2):
    show(f"__new__ {i}", make_made(i))
setattr(Made, "__new__", new_other)
for i in range(2):
    show(f"__new__ gives an int {i}", make_made(i))
delattr(Made, "__new__")
for i in range(2):
    try:
        show(f"__new__ deleted {i}", make_made(i))
    except TypeError as e:
        failed(f"__new__ deleted {i}", e)


# a __new__ added to a base
class NewBase:
    pass


class NewDerived(NewBase):
    def __init__(self, n: int) -> None:
        events.append(f"new derived init {n}")
        self.n = n


def make_new_derived(n: int) -> object:
    return NewDerived(n)


def base_new(cls: type[NewBase], n: int) -> NewBase:
    events.append(f"base new {n}")
    return object.__new__(cls)


for i in range(3):
    show(f"before the base's __new__ {i}", make_new_derived(i))
setattr(NewBase, "__new__", base_new)
for i in range(2):
    show(f"the base's __new__ {i}", make_new_derived(i))


# __init__ that is no function: a property, a bound built-in, a static method
class Odd:
    def __init__(self, n: int) -> None:
        events.append(f"odd init {n}")


def make_odd(n: int) -> object:
    return Odd(n)


def odd_getter(self: Odd) -> Callable[[int], None]:
    events.append("getter")
    return lambda n: events.append(f"from the property {n}")


def static_init(n: int) -> None:
    events.append(f"static {n}")


for i in range(3):
    show(f"odd {i}", make_odd(i))
setattr(Odd, "__init__", property(odd_getter))
for i in range(2):
    show(f"a property {i}", make_odd(i))
setattr(Odd, "__init__", events.append)
for i in range(2):
    show(f"a bound built-in {i}", make_odd(i))
setattr(Odd, "__init__", staticmethod(static_init))
for i in range(2):
    show(f"a static method {i}", make_odd(i))


# an __init__ that returns something, one that raises: the instance made dies when nothing holds it
class Returns:
    def __init__(self, n: int) -> None:
        events.append(f"returns init {n}")

    def __del__(self) -> None:
        events.append("returns dies")


def make_returns(n: int) -> object:
    return Returns(n)


def init_returning(self: Returns, n: int) -> int:
    events.append(f"returning {n}")
    return n


for i in range(3):
    made = make_returns(i)
    del made
    logged(f"returns None {i}")
setattr(Returns, "__init__", init_returning)
for i in range(3):
    try:
        show(f"returns an int {i}", make_returns(i))
    except TypeError as e:
        failed(f"returns an int {i}", e)


class Raises:
    def __init__(self, n: int) -> None:
        events.append(f"raises init {n}")
        if n > 1:
            raise ValueError(n)

    def __del__(self) -> None:
        events.append("raises dies")


def make_raises(n: int) -> object:
    return Raises(n)


for i in range(4):
    try:
        made = make_raises(i)
        del made
        events.append("made")
    except ValueError as e:
        events.append("handler")
        del e
    events.append("after")
    logged(f"raises {i}")


# __abstractmethods__ set and cleared
class Abstract:
    def __init__(self, n: int) -> None:
        events.append(f"abstract init {n}")


def make_abstract(n: int) -> object:
    return Abstract(n)


for i in range(3):
    show(f"not abstract {i}", make_abstract(i))
setattr(Abstract, "__abstractmethods__", frozenset({"m"}))
for i in range(2):
    try:
        show(f"abstract {i}", make_abstract(i))
    except TypeError as e:
        failed(f"abstract {i}", e)
setattr(Abstract, "__abstractmethods__", frozenset())
for i in range(2):
    show(f"cleared {i}", make_abstract(i))
setattr(Abstract, "__abstractmethods__", frozenset({"m"}))
delattr(Abstract, "__abstractmethods__")
for i in range(2):
    show(f"deleted {i}", make_abstract(i))


# a metaclass's __call__ added and removed
class Meta(type):
    pass


class Metered(metaclass=Meta):
    def __init__(self, n: int) -> None:
        events.append(f"metered init {n}")


def make_metered(n: int) -> object:
    return Metered(n)


def meta_call(cls: type, n: int) -> object:
    events.append(f"meta call {n}")
    return type.__call__(cls, n + 100)


for i in range(3):
    show(f"metaclass {i}", make_metered(i))
setattr(Meta, "__call__", meta_call)
for i in range(2):
    show(f"metaclass __call__ {i}", make_metered(i))
delattr(Meta, "__call__")
for i in range(2):
    show(f"metaclass __call__ gone {i}", make_metered(i))


# a class whose metaclass gives its MRO
class MroMeta(type):
    def mro(cls) -> list[type]:
        return [cls, *cls.__bases__[0].__mro__]


class Ordered(Base, metaclass=MroMeta):
    pass


def make_ordered(n: int) -> object:
    return Ordered(n)


for i in range(3):
    show(f"metaclass mro {i}", make_ordered(i))
setattr(Ordered, "__init__", derived_own)
for i in range(2):
    show(f"metaclass mro, own __init__ {i}", make_ordered(i))


# an __init__ that replaces itself during its first call
class Changing:
    def __init__(self, n: int) -> None:
        events.append(f"first init {n}")
        setattr(Changing, "__init__", changed_init)


def changed_init(self: Changing, n: int) -> None:
    events.append(f"changed init {n}")


def make_changing(n: int) -> object:
    return Changing(n)


for i in range(3):
    show(f"changing {i}", make_changing(i))


# several classes through one place
class Slotted:
    __slots__ = ("n",)

    def __init__(self, n: int) -> None:
        events.append(f"slotted {n}")
        self.n = n


class Listed(list[int]):
    def __init__(self, n: int) -> None:
        events.append(f"listed {n}")
        super().__init__([n])


class Plain:
    pass


def make_any(cls: Callable[[int], object], n: int) -> object:
    return cls(n)


kinds: list[Callable[[int], object]] = [Base, Derived, NewDerived, Slotted, Listed]
for round_ in range(2):
    for k in kinds:
        made = make_any(k, round_)
        print(f"any {round_}: {type(made).__name__} {made if isinstance(made, list) else getattr(made, 'n', '-')} {events}")
        events.clear()
for i in range(2):
    try:
        make_any(Plain, i)  # type: ignore[arg-type]  # the TypeError this row shows
    except TypeError as e:
        failed(f"a class without __init__ {i}", e)


# keywords, *args, and a temporary that a keyword call passes
class Temp:
    def __init__(self, n: int) -> None:
        self.n = n

    def __del__(self) -> None:
        events.append(f"temp {self.n} dies")


class Keywords:
    def __init__(self, t: Temp, *, k: int = 0) -> None:
        events.append(f"keywords {t.n} {k}")
        del t
        events.append("after del")


def make_keywords(n: int) -> object:
    return Keywords(Temp(n), k=n)


def make_starred(args: tuple[int, int]) -> object:
    return Point(*args)


for i in range(3):
    made = make_keywords(i)
    events.append("returned")
    show(f"keywords {i}", made)
for i in range(3):
    show(f"starred {i}", make_starred((i, -i)))
