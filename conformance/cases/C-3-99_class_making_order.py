# clause: C-3-99
# spec: section 3 (D-49)
# status: P1
# source: Objects/typeobject.c (type_new, type_new_init: _PyDict_CopyAsDict, type_new_get_slots; type_new_set_attrs:
#         type_new_set_name, type_new_set_ht_name, type_new_set_doc, type_new_set_classcell; type_ready), Python/codegen.c
#         (codegen_class_body: LOAD_NAME __name__; codegen_annotations: __conditional_annotations__, a cell of a class body)
"""Review R51 (RL-1124, RL-1127, RL-1128, RL-1130, RL-1142): what making a class does, in CPython's order. type() copies the
namespace before it takes `__slots__`, so a slots iterable that changes the program's dict is not read; it takes the slots before
it checks `__qualname__`; the doc a class is made with is its `__text_signature__`'s source before a metaclass's `mro()` runs.
A class's `__module__` is LOAD_NAME `__name__`: never an enclosing function's local of that name. An annotation inside a block of
a class body is conditional: the set of those that ran is a cell of the body, which `__annotate__` reads in every format."""
import annotationlib
import dataclasses
import sys
from collections.abc import Callable, Iterator


def show(label: str, f: Callable[[], object]) -> None:
    try:
        print(label, f())
    except Exception as e:  # noqa: BLE001  # the row shows what any raise is
        print(label, type(e).__name__)


events: list[str] = []


class Name(str):
    pass


class MutatingSlots:
    def __init__(self, ns: dict[str, object]) -> None:
        self.ns = ns

    def __iter__(self) -> Iterator[str]:
        events.append("slots")
        self.ns["field"] = 42
        return iter([Name("field")])


def mutated_namespace() -> object:
    ns: dict[str, object] = {}
    ns["__slots__"] = MutatingSlots(ns)
    cls = type("C", (), ns)
    c = cls()
    c.field = 7
    return ns["field"], c.field


class RaisingSlots:
    def __iter__(self) -> Iterator[str]:
        events.append("slots")
        raise LookupError("slots")


def qualname_after_slots() -> object:
    events.clear()
    try:
        type("A", (), {"__qualname__": 42, "__slots__": RaisingSlots()})
    except Exception as e:  # noqa: BLE001
        return type(e).__name__, list(events)
    return "made"


def name_after_slots() -> object:
    events.clear()
    try:
        type("A\0", (), {"__slots__": RaisingSlots()})
    except Exception as e:  # noqa: BLE001
        return type(e).__name__, list(events)
    return "made"


class Meta(type):
    def mro(cls) -> list[type]:
        events.append("mro " + str(cls.__text_signature__))
        cls.__doc__ = "replaced"
        return type.mro(cls)


def doc_before_mro() -> object:
    events.clear()

    class A(metaclass=Meta):
        "A(x)\n--\n\noriginal"

    return list(events), A.__text_signature__, A.__doc__


def cell_before_mro() -> object:
    events.clear()
    try:
        Meta("B", (), {"__classcell__": 42})
    except Exception as e:  # noqa: BLE001
        return type(e).__name__, list(events)
    return "made"


class Left:
    pass


def duplicate_with_mro() -> object:
    events.clear()
    try:
        Meta("D", (Left, Left), {})
    except Exception as e:  # noqa: BLE001
        return type(e).__name__, list(events)
    return "made"


def duplicate_after_qualname() -> object:
    try:
        type("D", (Left, Left), {"__qualname__": 42})
    except Exception as e:  # noqa: BLE001
        return type(e).__name__
    return "made"


show("mutated namespace", mutated_namespace)
show("qualname after slots", qualname_after_slots)
show("name after slots", name_after_slots)
show("doc before mro", doc_before_mro)
show("cell before mro", cell_before_mro)
show("duplicate with mro", duplicate_with_mro)
show("duplicate after qualname", duplicate_after_qualname)


def local_name() -> str:
    __name__ = "fakemod"  # noqa: F841

    class A:
        pass

    return A.__module__


def param_name(__name__: str) -> str:
    class A:
        pass

    return A.__module__


def closure_name() -> str:
    __name__ = "closure"

    def inner() -> str:
        class A:
            pass

        return A.__module__ + __name__

    return inner()


show("module of local", local_name)
show("module of parameter", lambda: param_name("p"))
show("module of closure", closure_name)
flag = len(sys.argv) < 100


class E:
    if sys.version_info >= (3, 10):  # noqa: UP036  # a block: the annotation in it is conditional
        p: int
    for _i in range(1):
        q: str
    try:
        r: float
    finally:
        pass
    if not flag:
        never: bytes
    plain: list[int]


show("conditional value", lambda: E.__annotations__)
show("conditional string", lambda: annotationlib.get_annotations(E, format=annotationlib.Format.STRING))
show("conditional forwardref", lambda: annotationlib.get_annotations(E, format=annotationlib.Format.FORWARDREF))
show("conditional names", lambda: (sorted(vars(E)), getattr(E.__annotate__, "__code__").co_freevars))  # noqa: B009  # it may be None


@dataclasses.dataclass
class Row:
    x: int = 1
    if flag:
        y: int = 2
    else:
        z: str = "s"


show("conditional dataclass", lambda: (Row(), [f.name for f in dataclasses.fields(Row)]))


def in_function() -> object:
    class Inner:
        if flag:
            a: Missing  # type: ignore[name-defined]  # noqa: F821

    return annotationlib.get_annotations(Inner, format=annotationlib.Format.FORWARDREF)


show("conditional in a function", in_function)
