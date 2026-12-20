"""Paired worlds: the reference model next to real CPython classes with the same definitions.

Every operation is applied to both sides and the outcomes compared. Promotion (which
attributes the compiler keeps inline) exists only on the model side; that it is invisible
from the CPython side is exactly the property under test.

One class slot holds a class created while the program runs: ``recreate_class`` drops it with
its two instances and creates another variant (a different layout or lookup kind), so the
sites hold entries for a dead class when the new one is read through them (review log D-1).

Lifetimes (task 3): a value may be a *tagged* object, whose death both sides log (a model
finaliser, a CPython ``__del__``); descriptors are tagged too and are held only by the classes
they are installed in, so replacing one kills it while cache entries may still name it (RL-20).
``drop`` lets an object die and puts a fresh one of the same class in its place. After every
operation the two death logs must be equal, in order.

Cycles (step 3c, ``World(cycles=True)``): a value may also be one of the program's objects, so
objects hold each other and a dropped object can live on in a cycle; ``collect`` runs a collection
of one generation on both sides (CPython's automatic collector is off while such a world lives,
and both sides start with a full collection, so each object is in the same generation on both).
The deaths a collection causes are compared as a multiset: the specification leaves the order of
a group's finalisers unspecified (section 9, D-04). A value that is one of the program's objects
reads back as its place in the program's list, or "elsewhere" once dropped.
"""
from __future__ import annotations

import builtins
import functools
import io
import gc
import random
import types
import weakref
from dataclasses import dataclass, field
from typing import Any

from refmodel import collector
from refmodel import objects as O
from refmodel.table import KEYS_HEADER, SPLIT_SIZE, RefTable, usable_fraction
from refmodel.objects import UNSET, ModelError, RefClass, RefObject, RefWeak, Runtime, Site, decref, incref, make_descriptor_class, release_held, weak_ref

ABSENT = "<absent>"                 # what getattr with a default answers for a name nothing provides (op_optget)

NAMES: tuple[str, ...] = ("x", "y", "z", "s", "t", "w", "cv", "g1", "attr", "k")
RUNTIME_CLASS = 8                     # index in World.classes of the class recreate_class replaces
RUNTIME_OBJECTS = (10, 11)            # indices in World.objects of its instances
CONSTRUCTIBLE = (0, 1, 2, 3, 4, 5, RUNTIME_CLASS)   # the classes whose __new__ is object's, which call_class models (C-3-106)
HEAPTYPE = 1 << 9                     # Py_TPFLAGS_HEAPTYPE
BUFFER_SLOTS = 3                      # the exporters a world with buffers keeps, and its views
VIEW_SLOTS = 4
MODULE_SLOTS = 2                      # the modules a world with modules keeps, and the functions made in them
NS_SLOTS = 2                          # the namespaces with cells a world with namespaces keeps (B2)
NS_LAYOUT = ("a", "b", "c", "abs", "__name__")   # the layout of their module: abs and __name__ are also the builtins'
NS_KEYS = (*NS_LAYOUT, "d")           # d: a name no code of the module's names, bound only through the dict
FUNCTION_SLOTS = 3
RUNTIME_VARIANTS = 6

Outcome = tuple[str, Any]   # ("value", v) | ("error", "AttributeError") | ("dict", [(k, v), ...])


class NsKey(str):
    """A str subclass's object as a namespace's key: CPython's table becomes a general one."""


_NS_CODES: dict[tuple[str, str], types.CodeType] = {}


def _ns_code(kind: str, name: str) -> types.CodeType:
    """The code of a function that reads, stores or deletes the global `name` (LOAD_GLOBAL, STORE_GLOBAL, DELETE_GLOBAL),
    run on CPython's side with a namespace as its globals; one code object a name, so CPython's specialising applies."""
    key = (kind, name)
    if key not in _NS_CODES:
        text = {"read": f"def f():\n    return {name}\n",
                "store": f"def f(v):\n    global {name}\n    {name} = v\n",
                "delete": f"def f():\n    global {name}\n    del {name}\n"}[kind]
        scratch: dict[str, Any] = {}
        exec(compile(text, "<namespace>", "exec"), scratch)  # noqa: S102 -- the oracle's own text
        _NS_CODES[key] = scratch["f"].__code__
    return _NS_CODES[key]


_CALLS: dict[str, Any] = {}


def _call_function(name: str) -> Any:
    """A function that calls `o.name()` as a program does (LOAD_ATTR's method form, then CALL), run on CPython's side; one a
    name, so CPython's specialising applies."""
    if name not in _CALLS:
        scratch: dict[str, Any] = {}
        exec(compile(f"def f(o):\n    return o.{name}()\n", "<call>", "exec"), scratch)  # noqa: S102 -- the oracle's own text
        _CALLS[name] = scratch["f"]
    return _CALLS[name]


def _real_function(tag: str) -> Any:
    """CPython's side of a model function: it says which it is and what it was given."""
    def fn(*args: Any) -> Any:
        return ("M", tag, tuple(_norm(a) for a in args))
    fn.bella_tag = tag  # type: ignore[attr-defined]
    return fn


def _real_init(tag: str, log: list[Any]) -> Any:
    """CPython's side of a model __init__ (C-3-106): it says it ran and with what, and gives None."""
    def fn(*args: Any) -> None:
        log.append(("I", tag, tuple(_norm(a) for a in args)))
    fn.bella_tag = tag  # type: ignore[attr-defined]
    return fn


def _bare(rc: type) -> Any:
    """An instance of a CPython class made as the model makes one (RefObject(cls)): by the first C type's __new__ of its
    MRO, with no __new__ or __init__ the program gave a class run (C-3-106 installs both)."""
    for b in rc.__mro__:
        if not b.__flags__ & HEAPTYPE and "__new__" in vars(b):
            return vars(b)["__new__"](rc)
    raise AssertionError(f"no C type's __new__ in {rc!r}'s MRO")


def _reachable_by_bases(c: RefClass) -> set[RefClass]:
    """The classes reached from a class by following its bases, and theirs: where CPython's slot updates come down from."""
    seen: set[RefClass] = set()
    todo = list(c.bases)
    while todo:
        b = todo.pop()
        if b not in seen:
            seen.add(b)
            todo.extend(b.bases)
    return seen


def _init_tag(mc: RefClass) -> str:
    """The tag of the function a model class's MRO has under __init__ ("" for none, or for anything else), read without a
    lookup, so that choosing an operation leaves the type cache as it was."""
    for c in mc.mro:
        if "__init__" in c.attrs:
            found = c.attrs["__init__"]
            return found.tag if isinstance(found, RefObject) and isinstance(found.tag, str) else ""
    return ""


def _settled(v: Any) -> None:
    """A model object a read made and nothing holds (a bound method getattr made) dies as the read ends, as CPython's does."""
    if isinstance(v, RefObject) and v.alive and v.refs == 0:
        incref(v)
        decref(v)


def _read(fn: Any) -> Any:
    """A model read as the program makes it: its value normalised, then let go of (_settled)."""
    def run() -> Any:
        v = fn()
        out = _norm(v)
        _settled(v)
        return out
    return run


class Mismatch(AssertionError):
    pass


class TaggedOctets(bytearray):
    """A bytearray whose death is logged: an exporter of the buffer operations."""

    def __init__(self, tag: str, log: list[Any]) -> None:
        super().__init__(b"ab")
        self.tag = tag
        self._log = log

    def __del__(self) -> None:
        self._log.append(self.tag)


class TaggedBytes(bytes):
    """A bytes object whose death is logged: an exporter that has no count of exports."""

    tag: str
    _log: list[Any]

    def __del__(self) -> None:
        self._log.append(self.tag)


class TaggedStream(io.BytesIO):
    """A BytesIO whose death is logged: an exporter through its buffer object (getbuffer)."""

    def __init__(self, tag: str, log: list[Any]) -> None:
        super().__init__(b"ab")
        self.tag = tag
        self._log = log

    def __del__(self) -> None:
        self._log.append(self.tag)


class Tagged:
    """A CPython value whose death is logged, the counterpart of a tagged model object."""

    def __init__(self, tag: str, log: list[Any]) -> None:
        self.tag = tag
        self._log = log

    def __del__(self) -> None:
        self._log.append(self.tag)


CURRENT: World | None = None             # the world whose program objects _norm names


def _table_of(d: dict[Any, Any]) -> tuple[int, bool]:
    """The slots and the kind of an ordinary dict's table, by its size (_PyDict_KeysSize)."""
    extra = d.__sizeof__() - {}.__sizeof__()
    if extra == 0:
        return 0, False
    size = 8
    while True:
        width = 1 if size < 1 << 8 else 2
        for general in (False, True):
            if extra == KEYS_HEADER + size * width + usable_fraction(size) * (24 if general else 16):
                return size, general
        size <<= 1


def _walked(t: RefTable, d: dict[Any, Any], step: int, key: Any, new: Any) -> tuple[Any, Any]:
    """dictiter_iternextkey over both, `key` deleted and `new` stored at `step` if the one is there and the other not."""
    theirs: list[Any] = []
    try:
        for k in d:
            theirs.append(_norm(k))
            if len(theirs) == step + 1 and key in d and new not in d:
                del d[key]
                d[new] = 3
    except RuntimeError:
        theirs.append("changed")
    ours: list[Any] = []
    left, pos = t.used, 0
    while (found := t.next_(pos)) is not None:
        if left == 0:
            ours.append("changed")
            break
        pos, k, _ = found
        left -= 1
        ours.append(_norm(k))
        if len(ours) == step + 1 and t.find(key) >= 0 and t.find(new) < 0:
            t.delete(key)
            t.store(new, 3)
    return ours, theirs


def _norm(v: Any) -> Any:
    """Tagged values compare by tag on both sides, an object that revives by its number, and one of the
    program's objects by its place in the program's list. One of CPython's objects of the program is named before anything
    is read of it: a read is a plain one of its instance storage, which gives an object whose dict was deleted an ordinary
    dict (the model's _settle), and the model's side of a call reads nothing of its arguments (seed 99991's deaths)."""
    if CURRENT is not None and not isinstance(v, RefObject) and type(v) in CURRENT.real_classes:
        return ("O", CURRENT.which(v))
    if hasattr(v, "revival"):
        return ("R", v.revival)
    if isinstance(v, (RefObject, Tagged)) and getattr(v, "tag", None) is not None:
        return ("T", v.tag)
    if isinstance(v, RefObject) and v.cls.static and v.cls.name == "method":      # a bound method: its function and object
        return ("BM", _norm(v.state["__func__"]), _norm(v.state["__self__"]))
    if isinstance(v, types.MethodType):
        return ("BM", _norm(v.__func__), _norm(v.__self__))
    if isinstance(v, types.FunctionType) and hasattr(v, "bella_tag"):
        return ("T", v.bella_tag)
    if CURRENT is not None and (isinstance(v, RefObject) or type(v) in CURRENT.real_classes):
        return ("O", CURRENT.which(v))
    if CURRENT is not None and (isinstance(v, RefClass) or (isinstance(v, type) and v in CURRENT.real_classes)):
        return ("C", CURRENT.which_class(v))
    if CURRENT is not None and isinstance(v, (O.RefModule, types.ModuleType)):
        return ("M", CURRENT.which_module(v))
    if isinstance(v, NsKey):
        return ("S", str.__str__(v))
    if v is abs or v is len:                       # the builtins' functions a namespace's read finds
        return ("B", v.__name__)
    if isinstance(v, (list, tuple)):
        return type(v)(_norm(x) for x in v)
    return v


def _outcome(fn: Any) -> Outcome:
    try:
        return ("value", _norm(fn()))
    except ModelError:
        raise
    except Exception as exc:  # noqa: BLE001 -- the exception class is the observable
        return ("error", type(exc).__name__)


@dataclass
class DescriptorPair:
    """A descriptor's two classes and stores. The descriptor objects themselves are held only by
    the classes they are installed in, so they die when replaced."""
    index: int
    data: bool
    model_cls: RefClass
    real_cls: type
    store_m: dict[int, Any] = field(default_factory=dict)
    store_r: dict[int, Any] = field(default_factory=dict)


class World:
    """A model world and a CPython world built from the same class definitions."""

    def __init__(self, cycles: bool = False, buffers: bool = False, modules: bool = False, namespaces: bool = False) -> None:
        global CURRENT
        CURRENT = self
        self.d49: set[int] = set()               # classes whose calls D-49 covers (_special_written)
        self.cycles = cycles
        self.namespaces = namespaces              # module namespaces with cells and the code that runs in them (B2)
        self.buffers = buffers                    # memoryviews and their exporters too (the header has no buffers yet)
        self.modules = modules                    # module objects and functions made in them (the runtime's, not the header's)
        self.module_slots: list[tuple[O.RefModule, Any] | None] = [None] * MODULE_SLOTS
        self.function_slots: list[tuple[O.RefFunction, Any] | None] = [None] * FUNCTION_SLOTS
        self.module_weaks: list[tuple[RefWeak, Any]] = []
        self.module_table: list[tuple[O.RefModule, Any]] = []   # the interpreter's table (sys.modules): a root that holds modules
        if cycles:
            gc.disable()                          # collections on CPython's side only when an operation asks
        O.HEAP = self.heap = O.Heap()
        self.real_deaths: list[Any] = []
        self.deaths_compared = 0
        self.last: tuple[Outcome, Outcome] | None = None
        self.last_deaths: list[Any] = []
        self.tags = 0
        self.tracked_m = RefClass("Tracked")
        self.weaks: list[tuple[RefWeak, Any]] = []
        self.weaks_m: list[RefWeak] = []
        self.weaks_r: list[Any] = []
        self.weak_numbers = 0
        self.revivals = 0
        self.kept_m: list[RefObject] = []
        self.kept_r: list[Any] = []
        self.reviver_weaks: list[tuple[RefWeak, Any]] = []
        self.rt = Runtime()
        self.function_m, self.method_m = O.function_classes(self.heap)   # functions in classes, and their bound methods
        self.functions = 0
        self.function_weaks: list[Any] = []    # CPython's side logs a function's death by a weak reference's callback
        self.method_names: list[str] = []      # the names a function was installed under, which calls favour
        self.init_log_m: list[Any] = []        # what the model's __init__ functions were called with (C-3-106)
        self.init_log_r: list[Any] = []
        # ---- model classes -----------------------------------------------------------------
        A = RefClass("A", promoted=("x", "y"), attrs={"cv": 10})
        B = RefClass("B", (A,), promoted=("z",))
        S = RefClass("S", (A,), slots=("s",))          # inherits __dict__ from A
        T = RefClass("T", slots=("t",))                # no __dict__ at all
        E = RefClass("E", (T,), slots=())              # __slots__ = () under a slotted base: still no __dict__

        def model_getattr_hook(obj: RefObject, name: str) -> Any:
            if name.startswith("g"):
                return ("G", name)
            raise AttributeError(name)

        G = RefClass("G", attrs={"__getattr__": model_getattr_hook})
        X = RefClass("X", dict_kind="plain")           # a C type's own dict slot, and what derives from it: an ordinary dict
        N = RefClass("I", dict_kind="shared")          # no values in the object: a dict of its own that shares the keys
        N.has_weakref = False                          # nor room for a weak reference (tp_itemsize)

        # ---- real classes ------------------------------------------------------------------
        class RA:
            cv = 10

        class RB(RA):
            pass

        class RS(RA):
            __slots__ = ("s",)

        class RT:
            __slots__ = ("t",)

        class RE(RT):
            __slots__ = ()

        class RG:
            def __getattr__(self, name: str) -> Any:
                if name.startswith("g"):
                    return ("G", name)
                raise AttributeError(name)

        class RX(Exception):
            pass

        class RI(int):
            pass

        self.classes: list[tuple[RefClass, type]] = [(A, RA), (B, RB), (S, RS), (T, RT), (E, RE), (G, RG), (X, RX), (N, RI)]
        self.classes.append(self._make_runtime_class(0))
        R, RR = self.classes[RUNTIME_CLASS]
        self.objects: list[tuple[RefObject, Any]] = [
            (RefObject(A), RA()), (RefObject(A), RA()),
            (RefObject(B), RB()), (RefObject(B), RB()),
            (RefObject(S), RS()), (RefObject(T), RT()), (RefObject(E), RE()), (RefObject(G), RG()),
            (RefObject(X), RX()), (RefObject(N), RI()),
            (RefObject(R), RR()), (RefObject(R), RR()),
        ]
        for m, _ in self.objects:
            incref(m)                                  # the program's variables hold them
        self.real_classes: weakref.WeakSet[type] = weakref.WeakSet(rc for _, rc in self.classes)
        if cycles:                                     # nothing left over from the set-up on either side
            collector.collect(self.heap, 2)
            gc.collect()
        # one inline cache per literal-name call site, plus one computed-name site
        self.sites: dict[str, Site] = {name: Site() for name in NAMES}
        self.sites["<computed>"] = Site()
        # one store site per literal-name store (`o.name = v`), apart from the reads' (C-3-105)
        self.store_sites: dict[str, Site] = {name: Site() for name in NAMES}
        self.descriptors: list[DescriptorPair] = []
        self.log: list[tuple[Any, ...]] = []
        # ---- buffers: a few exporters and views, in slots the program's variables stand for -------------------------
        self.buffer_classes = O.buffer_classes(self.heap)
        self.exporter_m = RefClass("Exporter")
        self.exporters: list[tuple[RefObject, Any, str] | None] = [None] * BUFFER_SLOTS
        self.views: list[tuple[RefObject, Any] | None] = [None] * VIEW_SLOTS
        # ---- namespaces with cells: the builtins' (a layout that grows) and the program's, in slots ---------------------
        self.ns_layout = O.RefLayout(NS_LAYOUT)
        self.ns_builtins = O.RefNamespace(O.RefLayout(grows=True), (("abs", abs), ("len", len), ("__name__", "builtins")))
        self.ns_slots: list[tuple[O.RefNamespace, dict[str, Any]] | None] = [None] * NS_SLOTS
        self.ns_modules: list[types.ModuleType | None] = [None] * NS_SLOTS   # CPython's module of each slot's namespace
        self.ns_sites = {name: O.RefModuleSite() for name in NS_KEYS}       # a place reading `module.name`, one a name
        if buffers:                                # a world starts with its exporters, so that its few operations meet them
            for b, kind in enumerate(("bytearray", "bytearray", "bytes")[:BUFFER_SLOTS]):
                self.op_buffer_new(b, kind, ("T", f"x{b}"))

    # ---- runtime-created classes (review log D-1) ------------------------------------------
    def which(self, v: Any) -> Any:
        """One of the program's objects as its place in the program's list, from either side."""
        for i, pair in enumerate(self.objects):
            if v is pair[0] or v is pair[1]:
                return i
        return "elsewhere"

    def which_class(self, v: Any) -> Any:
        """One of the program's classes as its place in the program's list, from either side."""
        for i, pair in enumerate(self.classes):
            if v is pair[0] or v is pair[1]:
                return i
        return "elsewhere"

    def which_module(self, v: Any) -> Any:
        """A module of the program's as its slot, from either side."""
        for i, pair in enumerate(self.module_slots):
            if pair is not None and (v is pair[0] or v is pair[1]):
                return i
        return "elsewhere"

    def close(self) -> None:
        """CPython's automatic collector back on after a world with cycles."""
        if self.cycles:
            gc.enable()

    def _make_runtime_class(self, variant: int) -> tuple[RefClass, type]:
        """A new model class and a new CPython class on every call, in one of six shapes."""
        A, RA = self.classes[0]
        if variant == 0:
            class R0:
                __slots__ = ("x", "k")                  # unsorted: CPython releases k first (A8-10)
            return RefClass("R0", slots=("x", "k")), R0
        if variant == 1:
            class R1:
                __slots__ = ("x",)
            return RefClass("R1", slots=("x",)), R1
        if variant == 2:
            class R2:
                x = 7
            return RefClass("R2", promoted=("y",), attrs={"x": 7}), R2
        if variant == 3:
            class R3(RA):                                  # type: ignore[misc,valid-type]  # a runtime subclass
                pass
            return RefClass("R3", (A,), promoted=("k",)), R3
        if variant == 5:
            # a metaclass's mro() puts B and A after the class, neither of them a base: what they have is read through
            # the MRO, and a change to them is seen at once (C-3-103; CPython gives the class no version tag)
            B, RB = self.classes[1]

            class Meta(type):
                def mro(cls) -> list[type]:
                    return [cls, RB, RA, object]

            class R5(metaclass=Meta):
                pass
            m = RefClass("R5", mro_hook=True)
            m.set_mro([m, B, A])
            return m, R5

        def model_hook(obj: RefObject, name: str) -> Any:
            if name in ("x", "k"):
                return ("R4", name)
            raise AttributeError(name)

        class R4:
            def __getattr__(self, name: str) -> Any:
                if name in ("x", "k"):
                    return ("R4", name)
                raise AttributeError(name)
        return RefClass("R4", attrs={"__getattr__": model_hook}), R4

    # ---- descriptor factory ----------------------------------------------------------------
    # ---- values ------------------------------------------------------------------------------
    def value(self, v: Any) -> tuple[Any, Any]:
        """An operation's value on both sides: an int, or a fresh tagged object for ("T", tag),
        held by the caller (one count on the model side) until the operation returns."""
        if isinstance(v, tuple) and v[0] == "T":
            vm = RefObject(self.tracked_m, tag=v[1])
            incref(vm)
            return vm, Tagged(v[1], self.real_deaths)
        if isinstance(v, tuple) and v[0] == "O":           # one of the program's objects
            m, r = self.objects[v[1]]
            incref(m)
            return m, r
        if isinstance(v, tuple) and v[0] == "M":           # one of the program's modules, or None for an empty slot
            held = self.module_slots[v[1]]
            if held is None:
                return None, None
            incref(held[0])
            return held[0], held[1]
        return v, v

    def new_tag(self) -> tuple[str, str]:
        self.tags += 1
        return ("T", f"t{self.tags}")

    @staticmethod
    def _store_m(store: dict[int, Any], key: int, value: Any) -> None:
        old = store.get(key)
        incref(value)
        store[key] = value
        decref(old)

    def make_descriptor(self, data: bool) -> tuple[DescriptorPair, RefObject, Any]:
        idx = len(self.descriptors)
        store_m: dict[int, Any] = {}
        store_r: dict[int, Any] = {}

        def get_m(desc: RefObject, obj: RefObject, owner: RefClass) -> Any:
            return store_m.get(id(obj), ("DESC", idx))

        def set_m(desc: RefObject, obj: RefObject, value: Any) -> None:
            self._store_m(store_m, id(obj), value)

        model_cls = make_descriptor_class(f"Desc{idx}", get_m, set_m if data else None)
        model = RefObject(model_cls, tag=f"d{idx}")
        deaths = self.real_deaths

        class DescR:
            def __get__(self, obj: Any, owner: Any = None) -> Any:
                if obj is None:
                    return ("DESC-CLASS", idx)
                return store_r.get(id(obj), ("DESC", idx))

            def __del__(self) -> None:
                deaths.append(f"d{idx}")

        if data:
            def __set__(self: Any, obj: Any, value: Any) -> None:
                store_r[id(obj)] = value
            DescR.__set__ = __set__  # type: ignore[attr-defined]

        pair = DescriptorPair(idx, data, model_cls, DescR, store_m, store_r)
        self.descriptors.append(pair)
        return pair, model, DescR()

    # ---- operations ------------------------------------------------------------------------
    def op_get(self, obj_i: int, name: str, computed: bool = False) -> tuple[Outcome, Outcome]:
        m, r = self.objects[obj_i]
        site = self.sites["<computed>" if computed else name]
        return _outcome(_read(lambda: self.rt.getattr(m, name, site))), _outcome(lambda: getattr(r, name))

    def op_optget(self, obj_i: int, name: str) -> tuple[Outcome, Outcome]:
        """getattr with a default: the model's lookup that reports absence without an error (RL-1082)."""
        m, r = self.objects[obj_i]
        return (_outcome(_read(lambda: ABSENT if (v := self.rt.optional_getattr(m, name)) is UNSET else v)),
                _outcome(lambda: getattr(r, name, ABSENT)))

    def op_set(self, obj_i: int, name: str, value: Any) -> tuple[Outcome, Outcome]:
        m, r = self.objects[obj_i]
        vm, vr = self.value(value)
        out = _outcome(lambda: self.rt.setattr(m, name, vm, self.store_sites[name])), _outcome(lambda: setattr(r, name, vr))
        decref(vm)                                     # the caller's temporary ends with the operation
        return out

    def op_store_run(self, obj_i: int, name: str, values: tuple[int, ...]) -> tuple[Outcome, Outcome]:
        """One name stored several times at its site, as a loop's body stores it: after the first store the site's entry
        stores while the class allows it, into a field that holds a value (C-3-105)."""
        m, r = self.objects[obj_i]
        om = [_outcome(functools.partial(self.rt.setattr, m, name, v, self.store_sites[name])) for v in values]
        orr = [_outcome(functools.partial(setattr, r, name, v)) for v in values]
        return ("value", om), ("value", orr)

    def op_table(self, steps: tuple[tuple[Any, ...], ...]) -> tuple[Outcome, Outcome]:
        """A fresh ordinary dict through a run of steps (refmodel/table.py): its table's slots and kind and its keys after each.
        CPython's slots and kind are read from its size. A walk ("walk", step, key, new) deletes `key` and stores `new` at its
        step, if the one is there and the other not, and says what it visited. ("shared", n, gone, last) starts again with the
        dict of a fresh object of n attributes, less one, which `last` ends the sharing of: popitem, or a key that is no exact
        str (RL-1250)."""
        t = RefTable()
        d: dict[Any, Any] = {}
        om: list[Any] = []
        orr: list[Any] = []
        for what, *args in steps:
            seen: tuple[Any, Any] = (None, None)
            if what == "store":
                t.store(self._ns_key(args[0]), 1)
                d[self._ns_key(args[0])] = 1
            elif what == "setdefault":
                t.setdefault(self._ns_key(args[0]), 2)
                d.setdefault(self._ns_key(args[0]), 2)
            elif what == "del":
                if t.find(self._ns_key(args[0])) >= 0:
                    t.delete(self._ns_key(args[0]))
                d.pop(self._ns_key(args[0]), None)
            elif what == "popitem":
                if d:
                    t.popitem()
                    d.popitem()
            elif what == "shared":
                n, gone, last = args
                x = type("C", (), {})()
                for i in range(n):
                    setattr(x, f"a{i}", 1)
                d = vars(x)
                d.pop(f"a{gone}", None)
                live = [(k, v) for k, v in d.items()]
                if last == "popitem":
                    t = RefTable.from_split(live, SPLIT_SIZE)
                    t.popitem()
                    d.popitem()
                else:
                    t = RefTable.from_split(live, general=True)
                    t.store(self._ns_key(last), 1)
                    d[self._ns_key(last)] = 1
            elif what == "clear":
                t.clear()
                d.clear()
            elif what == "clone":
                if d:
                    t2 = RefTable()
                    t2._clone(t)
                    if len(t.entries) * 2 // 3 <= t.used:       # dict.copy() clones; below, it merges, which is not the header's
                        t, d = t2, d.copy()
            else:
                seen = _walked(t, d, args[0], self._ns_key(args[1]), self._ns_key(args[2]))
            om.append((what, seen[0], t.size, t.general, [_norm(k) for k, _ in t.items()]))
            orr.append((what, seen[1], *_table_of(d), [_norm(k) for k in d]))
        return ("value", om), ("value", orr)

    def op_attribute_run(self, obj_i: int, fill: int, steps: tuple[tuple[str, Any], ...], then: str) -> tuple[Outcome, Outcome]:
        """A fresh object of its class given and losing tagged values in a run (None: a deletion; the name "=": its dict asked
        for), then its dict asked for, or let go of as it is, or left: the order it keeps through any of them (C-9-18). `fill`
        objects are made and let go of first: after some thirty the class shares no new name (RL-1244)."""
        self.op_churn(obj_i, fill + 1)
        om: list[Outcome] = []
        orr: list[Outcome] = []
        for name, tagged in steps:
            if name == "=":
                a, b = self.op_expose(obj_i)
            elif tagged is None:
                a, b = self.op_del(obj_i, name)
            else:
                a, b = self._store_tagged(obj_i, ((name, tagged),))
            om.append(a)
            orr.append(b)
        if then == "expose":
            a, b = self.op_expose(obj_i)
            om.append(a)
            orr.append(b)
        if then != "leave":
            self.op_drop(obj_i)
        return ("value", om), ("value", orr)

    def op_drop(self, obj_i: int) -> tuple[Outcome, Outcome]:
        """The program drops its object: it dies, with what it holds; a fresh instance of the same
        class takes its place. The descriptor stores forget it first, on both sides alike."""
        m, r = self.objects[obj_i]
        self._forget(m, r)
        self.objects[obj_i] = (RefObject(m.cls), _bare(type(r)))
        incref(self.objects[obj_i][0])
        decref(m)
        del m, r
        return ("value", None), ("value", None)

    def op_churn(self, obj_i: int, times: int) -> tuple[Outcome, Outcome]:
        """The object dropped and replaced that many times: each instance a class makes takes one of the places its
        shared keys have, so that after some thirty the class takes no new name (C-3-60)."""
        for _ in range(times):
            self.op_drop(obj_i)
        return ("value", None), ("value", None)

    def op_weak_new(self, obj_i: int, with_callback: bool) -> tuple[Outcome, Outcome]:
        """A weak reference to an object of the program's, kept by the program: which one it is, since
        a reference with no callback is shared, or that this class has no room for one."""
        m, r = self.objects[obj_i]
        number = self.weak_numbers
        self.weak_numbers += 1
        log_m, log_r = self.heap.deaths, self.real_deaths

        def callback_m(w: RefWeak) -> None:
            log_m.append(("cb", number, w() is None))

        def callback_r(w: Any) -> None:
            log_r.append(("cb", number, w() is None))

        def known(found: Any, side: int) -> int:
            for i, pair in enumerate(self.weaks):
                if pair[side] is found:
                    return i
            return -1

        def model() -> int:
            w = weak_ref(m, callback_m if with_callback else None)
            i = known(w, 0)
            if i >= 0:
                decref(w)
                return i
            self.weaks_m.append(w)
            return -1

        def real() -> int:
            w = weakref.ref(r, callback_r if with_callback else None)
            i = known(w, 1)
            if i >= 0:
                return i
            self.weaks_r.append(w)
            return -1

        om, orr = _outcome(model), _outcome(real)
        if om == ("value", -1) and orr == ("value", -1):
            self.weaks.append((self.weaks_m.pop(), self.weaks_r.pop()))
        return om, orr

    def op_weak_call(self, weak_i: int) -> tuple[Outcome, Outcome]:
        """What it resolves to: which of the program's objects, or nothing."""
        if weak_i >= len(self.weaks):
            return ("value", None), ("value", None)
        wm, wr = self.weaks[weak_i]

        def which(found: Any, side: int) -> Any:
            if found is None:
                return "dead"
            for i, pair in enumerate(self.objects):
                if pair[side] is found:
                    return i
            return "elsewhere"
        return ("value", which(wm(), 0)), ("value", which(wr(), 1))

    def op_weak_drop(self, weak_i: int) -> tuple[Outcome, Outcome]:
        """The program drops it: a reference that dies never has its callback called."""
        if weak_i >= len(self.weaks):
            return ("value", None), ("value", None)
        wm, wr = self.weaks.pop(weak_i)
        decref(wm)
        del wm, wr
        return ("value", None), ("value", None)

    def op_revive(self, obj_i: int, name: str, tagged: tuple[str, str]) -> tuple[Outcome, Outcome]:
        """An attribute holds a new object whose finaliser keeps it, with a tagged value of its own. Its
        finaliser runs once; its weak reference, its value and its death wait for the second release."""
        m, r = self.objects[obj_i]
        tag = tagged[1]
        number = self.revivals
        self.revivals += 1
        log_m, log_r, kept_m, kept_r = self.heap.deaths, self.real_deaths, self.kept_m, self.kept_r

        def fin_m(obj: RefObject) -> None:
            log_m.append(("fin", number))
            incref(obj)
            kept_m.append(obj)

        class Real:
            __slots__ = ("value", "__weakref__")
            revival = number

            def __del__(self) -> None:
                log_r.append(("fin", number))
                kept_r.append(self)

        cm = RefClass("Reviver", slots=("value", "__weakref__"), attrs={"__del__": fin_m})
        vm = RefObject(cm)
        vm.revival = number  # type: ignore[attr-defined]
        incref(vm)
        held = RefObject(self.tracked_m, tag=tag)
        incref(held)
        vr = Real()
        vr.value = Tagged(tag, self.real_deaths)  # type: ignore[attr-defined]
        self.rt.setattr(vm, "value", held)
        decref(held)
        self.reviver_weaks.append((weak_ref(vm), weakref.ref(vr)))
        om = _outcome(functools.partial(self.rt.setattr, m, name, vm))
        decref(vm)
        orr = _outcome(functools.partial(setattr, r, name, vr))
        del vr
        return om, orr

    def op_release_kept(self) -> tuple[Outcome, Outcome]:
        """The second release: no finaliser now, and the weak reference goes before the value."""
        kept_m, self.kept_m[:] = list(self.kept_m), []
        for v in reversed(kept_m):                 # list_clear: last to first
            decref(v)
        del kept_m
        self.kept_r.clear()
        return (("value", [w[0]() is None for w in self.reviver_weaks]),
                ("value", [w[1]() is None for w in self.reviver_weaks]))

    def _forget(self, m: RefObject, r: Any) -> None:
        for pair in self.descriptors:
            decref(pair.store_m.pop(id(m), None))
            pair.store_r.pop(id(r), None)

    def op_del(self, obj_i: int, name: str) -> tuple[Outcome, Outcome]:
        m, r = self.objects[obj_i]
        return _outcome(lambda: self.rt.delattr(m, name)), _outcome(lambda: delattr(r, name))

    def op_expose(self, obj_i: int) -> tuple[Outcome, Outcome]:
        m, r = self.objects[obj_i]

        def model() -> Any:
            d1 = self.rt.expose_dict(m)
            d2 = self.rt.expose_dict(m)
            return ("stable", d1 is d2, list(d1.items()))

        def real() -> Any:
            d1 = r.__dict__
            d2 = r.__dict__
            return ("stable", d1 is d2, list(d1.items()))

        return _outcome(model), _outcome(real)

    def op_replace_dict(self, obj_i: int, src_i: int | None) -> tuple[Outcome, Outcome]:
        m, r = self.objects[obj_i]

        def model() -> Any:
            if src_i is None:
                self.rt.set_dict(m, {})
            else:
                sm, _ = self.objects[src_i]
                self.rt.set_dict(m, self.rt.expose_dict(sm))
            return None

        def real() -> Any:
            if src_i is None:
                r.__dict__ = {}
            else:
                _, sr = self.objects[src_i]
                r.__dict__ = sr.__dict__
            return None

        return _outcome(model), _outcome(real)

    def op_del_dict(self, obj_i: int, then: str, name: str, value: Any, probe: Any) -> tuple[Outcome, Outcome]:
        """del obj.__dict__, and the first thing asked of the object after it, as one operation: the sweep that follows
        every operation is a plain read, which would settle every dropped object the same way. `then` is "none" (the
        next thing decides), "get", "set", "del", "expose" or "call" (`o.name()`, which leaves it as it is). With a probe (name, tag, name, tag) two tagged values are
        then stored under the two names and the dict is deleted again, so that the order in which they die says which
        dict the object had: the one that shares the class's keys, or an ordinary one."""
        m, r = self.objects[obj_i]
        vm, vr = self.value(value)

        def model() -> Any:
            self.rt.del_dict(m)
            if then == "get":
                first = _outcome(_read(lambda: self.rt.getattr(m, name, self.sites[name])))
            elif then == "set":
                first = _outcome(lambda: self.rt.setattr(m, name, vm))
            elif then == "del":
                first = _outcome(lambda: self.rt.delattr(m, name))
            elif then == "expose":
                first = _outcome(lambda: len(self.rt.expose_dict(m)))
            elif then == "call":
                first = _outcome(lambda: self._call_method_m(m, name))
            else:
                first = ("value", None)
            if probe is not None:
                for n, tag in (probe[:2], probe[2:]):
                    v = RefObject(self.tracked_m, tag=tag[1])
                    incref(v)
                    try:
                        self.rt.setattr(m, n, v)
                    finally:
                        decref(v)
                self.rt.del_dict(m)
            return first

        def real() -> Any:
            del r.__dict__
            if then == "get":
                first = _outcome(lambda: getattr(r, name))
            elif then == "set":
                first = _outcome(lambda: setattr(r, name, vr))
            elif then == "del":
                first = _outcome(lambda: delattr(r, name))
            elif then == "expose":
                first = _outcome(lambda: len(r.__dict__))
            elif then == "call":
                first = _outcome(lambda: _call_function(name)(r))
            else:
                first = ("value", None)
            if probe is not None:
                for n, tag in (probe[:2], probe[2:]):
                    setattr(r, n, Tagged(tag[1], self.real_deaths))
                del r.__dict__
            return first

        out = _outcome(model), _outcome(real)
        decref(vm)
        return out

    def op_probe(self, obj_i: int, delete_first: bool, probe: Any) -> tuple[Outcome, Outcome]:
        """Which kind of dict the class's instances have, asked of fresh ones (name, name, four tags). The object is
        dropped; on the one that takes its place two tagged values are stored under the two names, and it is dropped;
        on the next the same names are stored in the other order, and it is dropped too. An ordinary dict lets the
        values go in the order they were stored both times; one that shares the class's keys lets them go in the keys'
        order, which is not the stored order one of the two times. With `delete_first` the second name is deleted from
        the first fresh instance before anything is stored: a delete that fails joins the class's keys where the values
        are kept in the object, and joins none where the dict is the object's own."""
        n1, n2, t1, t2, t3, t4 = probe
        self.op_drop(obj_i)
        outcomes_m: list[Outcome] = []
        outcomes_r: list[Outcome] = []
        if delete_first:
            om, orr = self.op_del(obj_i, n2)
            outcomes_m.append(om)
            outcomes_r.append(orr)
        for stores in (((n1, t1), (n2, t2)), ((n2, t3), (n1, t4))):
            om, orr = self._store_tagged(obj_i, stores)
            outcomes_m.append(om)
            outcomes_r.append(orr)
            self.op_drop(obj_i)
        return ("value", outcomes_m), ("value", outcomes_r)

    def _store_tagged(self, obj_i: int, stores: Any) -> tuple[Outcome, Outcome]:
        """Fresh tagged values stored under names, each held by the object alone once it is stored."""
        m, r = self.objects[obj_i]

        def model() -> None:
            for n, tag in stores:
                v = RefObject(self.tracked_m, tag=tag[1])
                incref(v)
                try:
                    self.rt.setattr(m, n, v, self.store_sites[n])
                finally:
                    decref(v)

        def real() -> None:
            for n, tag in stores:
                setattr(r, n, Tagged(tag[1], self.real_deaths))

        return _outcome(model), _outcome(real)

    def probe_names(self, rng: random.Random, obj_i: int) -> tuple[Any, ...]:
        """Two names and two tags for a probe: names the class's keys already hold, the later one stored first, when
        there are two (only then do the two kinds of dict release them in different orders); any two otherwise."""
        known = [k for k in self.objects[obj_i][0].cls.keys if k in NAMES]
        first, second = rng.choice(NAMES), rng.choice(NAMES)
        if len(known) >= 2 and rng.random() < 0.8:
            a, b = sorted(rng.sample(range(len(known)), 2))
            first, second = known[b], known[a]
        return (first, self.new_tag(), second, self.new_tag())

    def op_set_class_attr(self, cls_i: int, name: str, value: Any) -> tuple[Outcome, Outcome]:
        mc, rc = self.classes[cls_i]
        vm, vr = self.value(value)
        out = _outcome(lambda: mc.set_attr(name, vm)), _outcome(lambda: setattr(rc, name, vr))
        decref(vm)
        return out

    def op_del_class_attr(self, cls_i: int, name: str) -> tuple[Outcome, Outcome]:
        mc, rc = self.classes[cls_i]
        return _outcome(lambda: mc.del_attr(name)), _outcome(lambda: delattr(rc, name))

    def op_finaliser(self, cls_i: int, kind: str, obj_i: int, name: str, tagged: tuple[str, str]) -> tuple[Outcome, Outcome]:
        """An object of the program's dies; its class, or one of its MRO, gets a finaliser that logs the class's place ("give")
        or loses its own ("take"); then the object that took its place, given a tagged value, dies too (C-9-17: what a death does
        is asked of the class as it is then, not as it was at an earlier death)."""
        mc, rc = self.classes[cls_i]
        if any(mc in mh.mro and mc not in _reachable_by_bases(mh) for mh, _ in self.classes if mh is not mc):
            return ("value", "D-49"), ("value", "D-49")      # such a class's objects would die with another finaliser; neither side does it
        self.op_drop(obj_i)
        if kind == "take":
            out = _outcome(lambda: mc.del_attr("__del__")), _outcome(lambda: delattr(rc, "__del__"))
        else:
            log_m, log_r = self.heap.deaths, self.real_deaths

            def fin_m(_obj: RefObject) -> None:
                log_m.append(("gone", cls_i))

            def fin_r(_self: Any) -> None:
                log_r.append(("gone", cls_i))

            out = _outcome(lambda: mc.set_attr("__del__", fin_m)), _outcome(lambda: setattr(rc, "__del__", fin_r))
        om, orr = self._store_tagged(obj_i, ((name, tagged),))
        self.op_drop(obj_i)
        return ("value", (out[0], om)), ("value", (out[1], orr))

    def op_install_descriptor(self, cls_i: int, name: str, data: bool) -> tuple[Outcome, Outcome]:
        mc, rc = self.classes[cls_i]
        _, model, real = self.make_descriptor(data)
        incref(model)                                  # the caller's reference, until the operation returns
        out = _outcome(lambda: mc.set_attr(name, model)), _outcome(lambda: setattr(rc, name, real))
        decref(model)                                  # the classes hold them now
        return out

    def op_install_method(self, cls_i: int, name: str) -> tuple[Outcome, Outcome]:
        """A function in a class (C-3-102): the model's a method descriptor of its function type, CPython's a function that
        says which it is and what it was given. Its death is logged on both sides (CPython's by a weak reference's
        callback, which runs as it dies)."""
        mc, rc = self.classes[cls_i]
        self.functions += 1
        tag = f"f{self.functions}"
        model = RefObject(self.function_m, tag=tag)
        incref(model)                                  # the caller's reference, until the operation returns
        real = _real_function(tag)
        deaths = self.real_deaths
        self.function_weaks.append(weakref.ref(real, lambda _w: deaths.append(tag)))
        if name not in self.method_names:
            self.method_names.append(name)
        out = _outcome(lambda: mc.set_attr(name, model)), _outcome(lambda: setattr(rc, name, real))
        decref(model)                                  # the classes hold them now
        return out

    def op_install_init(self, cls_i: int, kind: str) -> tuple[Outcome, Outcome]:
        """__init__ in a class (C-3-106): a function that says it ran and gives None ("init"), one of install_method's,
        which gives something else ("returns"), a data or non-data descriptor ("data", "nondata"), or the class's own
        deleted ("delete"). A function's death is logged on both sides, as install_method's."""
        mc, rc = self.classes[cls_i]
        self._special_written(cls_i)
        if kind == "delete":
            return _outcome(lambda: mc.del_attr("__init__")), _outcome(lambda: delattr(rc, "__init__"))
        if kind in ("data", "nondata"):
            return self.op_install_descriptor(cls_i, "__init__", kind == "data")
        self.functions += 1
        tag = f"i{self.functions}" if kind == "init" else f"f{self.functions}"
        model = RefObject(self.function_m, tag=tag)
        incref(model)                                  # the caller's reference, until the operation returns
        real = _real_init(tag, self.init_log_r) if kind == "init" else _real_function(tag)
        deaths = self.real_deaths
        self.function_weaks.append(weakref.ref(real, lambda _w: deaths.append(tag)))
        out = _outcome(lambda: mc.set_attr("__init__", model)), _outcome(lambda: setattr(rc, "__init__", real))
        decref(model)                                  # the class holds it now
        return out

    def op_install_new(self, cls_i: int) -> tuple[Outcome, Outcome]:
        """A __new__ of the program's in a class, for good (C-3-106): one of install_method's functions, which gives what
        says it ran and never an instance, so the class's calls give that and run no __init__."""
        mc, rc = self.classes[cls_i]
        self._special_written(cls_i)
        self.functions += 1
        tag = f"f{self.functions}"
        model = RefObject(self.function_m, tag=tag)
        incref(model)
        real = _real_function(tag)
        deaths = self.real_deaths
        self.function_weaks.append(weakref.ref(real, lambda _w: deaths.append(tag)))
        out = _outcome(lambda: mc.set_attr("__new__", model)), _outcome(lambda: setattr(rc, "__new__", real))
        decref(model)
        return out

    def op_construct(self, cls_i: int, values: tuple[int, ...]) -> tuple[Outcome, Outcome]:
        """A class called at one place, once a value (C-3-106): the model's call_class and CPython's call of the class.
        What each call gave (an object made, which the program lets go of at once, what __new__ gave, or the error) and
        which __init__ ran with what, on both sides."""
        mc, rc = self.classes[cls_i]
        if cls_i in self.d49:                    # D-49: CPython's slots do not see what the model finds by name; neither side calls
            return ("value", "D-49"), ("value", "D-49")
        out_m = tuple(_outcome(functools.partial(self._construct_m, mc, v)) for v in values)
        out_r = tuple(_outcome(functools.partial(rc, v)) for v in values)
        log_m, log_r = tuple(self.init_log_m), tuple(self.init_log_r)
        self.init_log_m.clear()
        self.init_log_r.clear()
        return ("value", (out_m, log_m)), ("value", (out_r, log_r))

    def _special_written(self, cls_i: int) -> None:
        """A special method (`__init__`, `__new__`) set on or deleted from a class: every class whose MRO lists it but cannot reach
        it by following `__bases__` (a metaclass's `mro()`, the runtime class's sixth shape) keeps its slots as they were under
        CPython while the model finds the method by name, so its calls are D-49's from now on (Question 88)."""
        written = self.classes[cls_i][0]
        for h, (mh, _) in enumerate(self.classes):
            if mh is not written and written in mh.mro and written not in _reachable_by_bases(mh):
                self.d49.add(h)

    def _construct_m(self, mc: RefClass, v: int) -> Any:
        """`C(v)` on the model's side (op_construct): the object made is the program's until the statement ends."""
        made = self.rt.call_class(mc, (v,), self._call_m)
        out = _norm(made)
        if isinstance(made, RefObject):
            decref(made)
        return out

    def _call_m(self, fn: Any, args: tuple[Any, ...]) -> Any:
        """A call on the model's side: a function says which it is and what it was given, a bound method calls its function
        with its object first; nothing else of the world's is callable (ints, tags, tuples, its objects and modules)."""
        if isinstance(fn, RefObject) and fn.cls is self.function_m:
            if fn.tag.startswith("i"):             # an __init__ of install_init's: it says it ran, and gives None
                self.init_log_m.append(("I", fn.tag, tuple(_norm(a) for a in args)))
                return None
            return ("M", fn.tag, tuple(_norm(a) for a in args))
        if isinstance(fn, RefObject) and fn.cls is self.method_m:
            return self._call_m(fn.state["__func__"], (fn.state["__self__"], *args))
        raise TypeError("not callable")

    def op_call(self, obj_i: int, name: str) -> tuple[Outcome, Outcome]:
        """`o.name()` (C-3-102): the model's method form (Runtime.load_method) and a call of what it found, CPython's
        LOAD_ATTR and CALL. What the load gives is the caller's until the call returns (CALL lets go of the object, then
        the callable); a bound method getattr made dies there."""
        m, r = self.objects[obj_i]
        return _outcome(lambda: self._call_method_m(m, name)), _outcome(lambda: _call_function(name)(r))

    def _call_method_m(self, m: RefObject, name: str) -> Any:
        """`m.name()` on the model's side (op_call)."""
        fn, owner = self.rt.load_method(m, name, self.sites[name])
        incref(fn)
        incref(owner)
        try:
            return self._call_m(fn, () if owner is None else (owner,))
        finally:
            decref(owner)
            decref(fn)

    def op_promote_descriptor(self, desc_i: int) -> tuple[Outcome, Outcome]:
        """Add __set__ to a descriptor's *class*: it becomes a data descriptor without any
        change to the classes that hold it (review round three, finding 3)."""
        pair = self.descriptors[desc_i]

        def set_m(desc: RefObject, obj: RefObject, value: Any) -> None:
            self._store_m(pair.store_m, id(obj), value)

        def set_r(self_: Any, obj: Any, value: Any) -> None:
            pair.store_r[id(obj)] = value

        def model() -> None:
            pair.model_cls.set_attr("__set__", set_m)

        def real() -> None:
            pair.real_cls.__set__ = set_r  # type: ignore[attr-defined]

        return _outcome(model), _outcome(real)

    def op_recreate_class(self, variant: int) -> tuple[Outcome, Outcome]:
        """Drop the runtime-created class and its instances, then create a new class (review log
        D-1). The old model class dies before the new one exists: no cache entry refers to it and
        its bases forget it. Its only cycle is its own MRO, which this method clears in place of
        the cycle collector (a full collection per operation makes the Hypothesis run five times
        slower), so reference counting frees it at once and the new class usually takes its
        memory and its id, as C-3-12 shows CPython does. The descriptor stores forget the dropped
        instances, whose ids the new instances may take as well."""
        assert RUNTIME_CLASS == len(self.classes) - 1 and RUNTIME_OBJECTS == (len(self.objects) - 2, len(self.objects) - 1)
        old, old_r = self.classes.pop()
        self.d49.discard(RUNTIME_CLASS)          # the new class's slots are made from its MRO as it is now
        for _ in RUNTIME_OBJECTS:
            m, r = self.objects.pop()
            self._forget(m, r)
            decref(m)
            del m, r
        # the class is cyclic garbage in CPython (D-04: collected at an unspecified time): both
        # sides release its attributes now, in its dictionary's order, and drop it (RefClass.dispose:
        # what the collector does to it, in place, once nothing but its MRO holds it)
        for name in [n for n in vars(old_r) if n in old.attrs]:
            delattr(old_r, name)
        for name in list(old.attrs):
            old.del_attr(name)
        old.dispose()
        del old, old_r
        mc, rc = self._make_runtime_class(variant)
        self.classes.append((mc, rc))
        self.real_classes.add(rc)                      # _norm names its objects (a bound method's __self__ is one)
        self.objects += [(RefObject(mc), _bare(rc)) for _ in RUNTIME_OBJECTS]
        for m, _ in self.objects[-len(RUNTIME_OBJECTS):]:
            incref(m)
        return ("value", mc.name), ("value", rc.__name__)

    def op_ring(self, classes: tuple[int, ...], name: str, extra: str, tags: tuple[Any, ...], weaks: tuple[Any, ...],
                reviver: str | None, hold: int | None) -> tuple[Outcome, Outcome]:
        """A cycle the program lets go of (step 3c): new objects of the given classes, each holding the next through
        `name` and its tag through `extra`; a weak reference to each where `weaks` says (True: with a callback, False:
        without), kept by the program; if `reviver` names an attribute, the first object holds there an object whose
        finaliser keeps it and which holds the second object, so that a collection finalises the group and finds it
        resurrected; if `hold` is an object of the program's, that object holds the first through `name`, so that the
        ring lives until it lets go, and the program's own reference to the first is let go of as a display's temporary is
        (release_held). Each assignment's outcome, on both sides."""
        n = len(classes)
        ms: list[RefObject] = []
        rs: list[Any] = []
        for c in classes:
            mc, rc = self.classes[c]
            ms.append(RefObject(mc))
            incref(ms[-1])
            rs.append(_bare(rc))
        out_m: list[Outcome] = []
        out_r: list[Outcome] = []

        def both(fm: Any, fr: Any) -> None:
            out_m.append(_outcome(fm))
            out_r.append(_outcome(fr))

        def stored(m: RefObject, attr: str) -> bool:
            """Not through one of the world's data descriptors: their stores are keyed by id() and forget only the
            program's objects, while these die in a collection and their ids are taken again."""
            found = m.cls.lookup(attr)
            if found is not None and isinstance(found[0], RefObject) and O.is_data_descriptor(found[0]):
                out_m.append(("skipped", attr))
                out_r.append(("skipped", attr))
                return False
            return True

        for k in range(n):
            if stored(ms[k], name):
                both(functools.partial(self.rt.setattr, ms[k], name, ms[(k + 1) % n]), functools.partial(setattr, rs[k], name, rs[(k + 1) % n]))
        for k, tag in enumerate(tags):
            if not stored(ms[k], extra):
                continue
            vm, vr = self.value(tag)
            both(functools.partial(self.rt.setattr, ms[k], extra, vm), functools.partial(setattr, rs[k], extra, vr))
            decref(vm)
            del vm, vr
        for k, kind in enumerate(weaks):
            if kind is not None:
                self._ring_weak(ms[k], rs[k], kind, both)
        if reviver is not None:
            number = self.revivals
            self.revivals += 1
            log_m, log_r, kept_m, kept_r = self.heap.deaths, self.real_deaths, self.kept_m, self.kept_r

            def fin_m(obj: RefObject) -> None:
                log_m.append(("fin", number))
                incref(obj)
                kept_m.append(obj)

            class Real:
                __slots__ = ("value", "__weakref__")
                revival = number

                def __del__(self) -> None:
                    log_r.append(("fin", number))
                    kept_r.append(self)

            cm = RefClass("Reviver", slots=("value", "__weakref__"), attrs={"__del__": fin_m})
            vm = RefObject(cm)
            vm.revival = number  # type: ignore[attr-defined]
            incref(vm)
            vr = Real()
            self.rt.setattr(vm, "value", ms[1 % n])
            vr.value = rs[1 % n]  # type: ignore[attr-defined]
            self.reviver_weaks.append((weak_ref(vm), weakref.ref(vr)))
            if stored(ms[0], reviver):
                both(functools.partial(self.rt.setattr, ms[0], reviver, vm), functools.partial(setattr, rs[0], reviver, vr))
            decref(vm)
            del vm, vr
        held = False
        if hold is not None:
            hm, hr = self.objects[hold]
            before = ms[0].refs
            both(functools.partial(self.rt.setattr, hm, name, ms[0]), functools.partial(setattr, hr, name, rs[0]))
            held = ms[0].refs == before + 1        # a store that failed, or put it nowhere, holds nothing
        for m in reversed(ms):                     # CPython's side lets go of its list last to first (list_dealloc)
            if held and m is ms[0]:
                release_held(m)
            else:
                decref(m)
        del ms, rs
        return ("value", out_m), ("value", out_r)

    def _ring_weak(self, m: RefObject, r: Any, with_callback: bool, both: Any) -> None:
        """A weak reference to a ring's object on each side, kept by the program; its callback logs its number."""
        number = self.weak_numbers
        self.weak_numbers += 1
        log_m, log_r = self.heap.deaths, self.real_deaths

        def callback_m(w: RefWeak) -> None:
            log_m.append(("cb", number, w() is None))

        def callback_r(w: Any) -> None:
            log_r.append(("cb", number, w() is None))

        got: list[Any] = []

        def model() -> None:
            got.append(weak_ref(m, callback_m if with_callback else None))

        def real() -> None:
            got.append(weakref.ref(r, callback_r if with_callback else None))

        both(model, real)
        if len(got) == 2:
            self.weaks.append((got[0], got[1]))
        elif got and isinstance(got[0], RefWeak):
            decref(got[0])

    def op_collect(self, generation: int) -> tuple[Outcome, Outcome]:
        """gc.collect(generation): the model's is a full collection whatever the generation (the author's decision of
        2026-11-14), so CPython's side is a full one too; what dies is compared as a multiset (apply). The number found
        is not compared: CPython's includes the oracle's own garbage (the classes op_revive makes)."""
        collector.collect(self.heap, generation)
        gc.collect()
        return ("value", None), ("value", None)

    def op_demote_descriptor(self, desc_i: int) -> tuple[Outcome, Outcome]:
        """Remove __set__ from a descriptor's class: a data descriptor becomes non-data, so
        instance storage it used to hide becomes visible again."""
        pair = self.descriptors[desc_i]
        return (_outcome(lambda: pair.model_cls.del_attr("__set__")),
                _outcome(lambda: delattr(pair.real_cls, "__set__")))

    # ---- comparison ------------------------------------------------------------------------
    # ---- modules (refmodel/objects.py, "Modules, and what runs in them") --------------------------------------------------
    def _set_module(self, s: int, new: tuple[O.RefModule, Any] | None) -> None:
        """The slot's assignment: the new value stored, then the old one let go of."""
        old = self.module_slots[s]
        self.module_slots[s] = new
        if old is not None:
            m, r = old
            del old
            decref(m)
            del m, r

    def _set_function(self, f: int, new: tuple[O.RefFunction, Any] | None) -> None:
        old = self.function_slots[f]
        self.function_slots[f] = new
        if old is not None:
            m, r = old
            del old
            decref(m)
            del m, r

    def op_module_new(self, s: int, tag: tuple[str, str]) -> tuple[Outcome, Outcome]:
        """types.ModuleType(name), with a tagged object as its `x`, in the slot (the old module let go of)."""
        m = O.RefModule(f"m{s}", self.heap)
        incref(m)
        r = types.ModuleType(f"m{s}")
        vm, vr = self.value(tag)
        assert m.namespace is not None
        m.namespace.store("x", vm)
        decref(vm)
        r.x = vr                                       # type: ignore[attr-defined]
        del vr
        self._set_module(s, (m, r))
        del m, r
        return ("value", None), ("value", None)

    def op_module_def(self, f: int, s: int, named: bool) -> tuple[Outcome, Outcome]:
        """A function defined in the module (exec of a def in its namespace) into the function slot; `named`: the
        namespace keeps its name too, so the namespace and the function hold each other."""
        held = self.module_slots[s]
        if held is None:
            return ("value", "empty"), ("value", "empty")
        m, r = held
        fm = O.RefFunction(m)
        incref(fm)
        assert m.namespace is not None
        if named:
            m.namespace.store("f", fm)
        exec("def _made():\n    return x\n", r.__dict__)  # noqa: S102 -- CPython's side: a def run in a module's namespace
        fr = r.__dict__.pop("_made")                   # a def under a name of its own, so that only `named` binds f
        if named:
            r.f = fr
        del m, r, held
        self._set_function(f, (fm, fr))
        del fm, fr
        return ("value", None), ("value", None)

    def op_module_inner(self, f: int, g: int) -> tuple[Outcome, Outcome]:
        """The function in slot f makes one more there (its g), into slot g: its module may be gone."""
        held = self.function_slots[f]
        if held is None:
            return ("value", "empty"), ("value", "empty")
        assert held[0].module is not None
        gm = O.RefFunction(held[0].module)
        incref(gm)
        exec("def g():\n    return x\n", held[1].__globals__)  # noqa: S102 -- a def run in its globals, the new function's
        gr = held[1].__globals__.pop("g")
        del held
        self._set_function(g, (gm, gr))
        del gm, gr
        return ("value", None), ("value", None)

    def op_module_store(self, s: int, value: Any) -> tuple[Outcome, Outcome]:
        """The module's `y` set: a tag, one of the program's objects, or a module (itself, or the other)."""
        held = self.module_slots[s]
        if held is None:
            return ("value", "empty"), ("value", "empty")
        m, r = held
        vm, vr = self.value(value)
        assert m.namespace is not None
        m.namespace.store("y", vm)
        decref(vm)
        r.y = vr
        return ("value", None), ("value", None)

    def op_module_read(self, f: int) -> tuple[Outcome, Outcome]:
        """What the function finds in its globals: `x` and `y`, through the module on the model's side."""
        held = self.function_slots[f]
        if held is None:
            return ("value", "empty"), ("value", "empty")
        fm, fr = held
        return (_outcome(lambda: (fm.globals().get("x"), fm.globals().get("y"))),
                _outcome(lambda: (fr.__globals__.get("x"), fr.__globals__.get("y"))))

    def op_module_drop(self, s: int) -> tuple[Outcome, Outcome]:
        self._set_module(s, None)
        return ("value", None), ("value", None)

    def op_function_drop(self, f: int) -> tuple[Outcome, Outcome]:
        self._set_function(f, None)
        return ("value", None), ("value", None)

    def op_module_weak(self, s: int) -> tuple[Outcome, Outcome]:
        """A weak reference to the module with a callback, kept by the program: the callback's run is a death."""
        held = self.module_slots[s]
        if held is None:
            return ("value", "empty"), ("value", "empty")
        number = len(self.module_weaks)
        log_m, log_r = self.heap.deaths, self.real_deaths
        wm = O.weak_ref(held[0], lambda w: log_m.append(("module callback", number, w() is None)))
        wr = weakref.ref(held[1], lambda w: log_r.append(("module callback", number, w() is None)))
        del held
        self.module_weaks.append((wm, wr))
        return ("value", None), ("value", None)

    def op_module_table(self, s: int, put: bool) -> tuple[Outcome, Outcome]:
        """The interpreter's table takes the module (the import system's sys.modules[name] = module), or lets go of the one it
        took first. CPython's side is a plain holder: what the table changes is only what the model's collector walks."""
        if put:
            held = self.module_slots[s]
            if held is None or held[0].in_table:
                return ("value", "empty"), ("value", "empty")
            incref(held[0])
            held[0].in_table = True
            self.module_table.append(held)
            del held
            return ("value", None), ("value", None)
        if not self.module_table:
            return ("value", "empty"), ("value", "empty")
        m, r = self.module_table.pop(0)
        m.in_table = False
        decref(m)
        del m, r
        return ("value", None), ("value", None)

    def random_module_op(self, rng: random.Random) -> tuple[Any, ...]:
        roll = rng.random()
        if roll < 0.18:
            return ("module_new", rng.randrange(MODULE_SLOTS), self.new_tag())
        if roll < 0.36:
            return ("module_def", rng.randrange(FUNCTION_SLOTS), rng.randrange(MODULE_SLOTS), rng.random() < 0.5)
        if roll < 0.44:
            return ("module_inner", rng.randrange(FUNCTION_SLOTS), rng.randrange(FUNCTION_SLOTS))
        if roll < 0.58:
            pick = rng.random()
            value = (self.new_tag() if pick < 0.4 else ("M", rng.randrange(MODULE_SLOTS)) if pick < 0.7
                     else ("O", rng.randrange(RUNTIME_OBJECTS[0])))
            return ("module_store", rng.randrange(MODULE_SLOTS), value)
        if roll < 0.66:
            return ("module_read", rng.randrange(FUNCTION_SLOTS))
        if roll < 0.78:
            return ("module_drop", rng.randrange(MODULE_SLOTS))
        if roll < 0.86:
            return ("function_drop", rng.randrange(FUNCTION_SLOTS))
        if roll < 0.94:
            return ("module_table", rng.randrange(MODULE_SLOTS), rng.random() < 0.6)
        return ("module_weak", rng.randrange(MODULE_SLOTS))

    # ---- namespaces with cells (refmodel/objects.py, "A module's globals in cells") -----------------------------------
    def _set_ns(self, s: int, new: tuple[O.RefNamespace, dict[str, Any]] | None, module: types.ModuleType | None = None) -> None:
        old = self.ns_slots[s]
        self.ns_slots[s] = new
        self.ns_modules[s] = module                # CPython's namespace dies with the last of the module and the dict
        if old is not None:
            m, r = old
            del old
            decref(m)
            del m, r

    def _ns(self, s: int) -> tuple[O.RefNamespace, dict[str, Any]] | None:
        return self.ns_slots[s]

    def check_namespaces(self) -> None:
        self.ns_builtins.check_cells()
        for held in self.ns_slots:
            if held is not None:
                held[0].check_cells()

    def op_ns_new(self, s: int) -> tuple[Outcome, Outcome]:
        """A module's namespace (types.ModuleType's: __name__ and the rest), in the slot; the old one let go of."""
        module = types.ModuleType(f"n{s}")
        r = module.__dict__
        m = O.RefNamespace(self.ns_layout, tuple(r.items()))
        m.made()
        incref(m)
        self._set_ns(s, (m, r), module)
        del m, r, module
        return ("value", None), ("value", None)

    def op_ns_drop(self, s: int) -> tuple[Outcome, Outcome]:
        self._set_ns(s, None)
        return ("value", None), ("value", None)

    def op_ns_read(self, s: int, i: int) -> tuple[Outcome, Outcome]:
        """The module's code reads a global (LOAD_GLOBAL): its value, the builtins', or NameError."""
        held = self._ns(s)
        if held is None:
            return ("value", "empty"), ("value", "empty")
        m, r = held

        def model() -> Any:
            v = O.global_load(m, i, self.ns_builtins)
            out = _norm(v)
            decref(v)
            return out

        return _outcome(model), _outcome(lambda: types.FunctionType(_ns_code("read", NS_LAYOUT[i]), r)())

    def op_ns_attr(self, s: int, name: str) -> tuple[Outcome, Outcome]:
        """Code elsewhere reads `module.name` at the name's site (B2's point 4): the module of a slot, or, for slot -1,
        the builtins module."""
        site = self.ns_sites[name]
        module: types.ModuleType | None = builtins
        m = self.ns_builtins
        if s >= 0:
            held = self._ns(s)
            if held is None:
                return ("value", "empty"), ("value", "empty")
            m, module = held[0], self.ns_modules[s]

        def model() -> Any:
            v = O.module_attr_load(site, m, name)
            out = _norm(v)
            decref(v)
            return out

        return _outcome(model), _outcome(lambda: getattr(module, name))

    def op_ns_store(self, s: int, i: int, value: Any) -> tuple[Outcome, Outcome]:
        """The module's code binds a global (STORE_GLOBAL)."""
        held = self._ns(s)
        if held is None:
            return ("value", "empty"), ("value", "empty")
        m, r = held
        vm, vr = self.value(value)
        out = (_outcome(lambda: O.global_store(m, i, vm)),
               _outcome(lambda: types.FunctionType(_ns_code("store", NS_LAYOUT[i]), r)(vr)))
        decref(vm)
        return out

    def op_ns_delete(self, s: int, i: int) -> tuple[Outcome, Outcome]:
        """The module's code deletes a global (DELETE_GLOBAL): NameError when it is not bound."""
        held = self._ns(s)
        if held is None:
            return ("value", "empty"), ("value", "empty")
        m, r = held
        return (_outcome(lambda: O.global_delete(m, i)),
                _outcome(lambda: types.FunctionType(_ns_code("delete", NS_LAYOUT[i]), r)()))

    @staticmethod
    def _ns_key(key: Any) -> Any:
        return NsKey(key[1]) if isinstance(key, tuple) else key

    def op_ns_set(self, s: int, key: Any, value: Any) -> tuple[Outcome, Outcome]:
        """globals()[key] = value: a name, a str subclass's object (("S", name)) or an int."""
        held = self._ns(s)
        if held is None:
            return ("value", "empty"), ("value", "empty")
        m, r = held
        vm, vr = self.value(value)
        out = (_outcome(lambda: m.store(self._ns_key(key), vm)), _outcome(lambda: r.__setitem__(self._ns_key(key), vr)))
        decref(vm)
        return out

    def op_ns_del(self, s: int, key: Any) -> tuple[Outcome, Outcome]:
        """del globals()[key]: KeyError when absent."""
        held = self._ns(s)
        if held is None:
            return ("value", "empty"), ("value", "empty")
        m, r = held
        return _outcome(lambda: m.delete(self._ns_key(key))), _outcome(lambda: r.__delitem__(self._ns_key(key)))

    def op_ns_setdefault(self, s: int, key: Any, value: Any) -> tuple[Outcome, Outcome]:
        held = self._ns(s)
        if held is None:
            return ("value", "empty"), ("value", "empty")
        m, r = held
        vm, vr = self.value(value)
        k = self._ns_key(key)

        def model() -> Any:
            if k in m:
                return _norm(m[k])
            m.store(k, vm)
            return _norm(vm)

        out = _outcome(model), _outcome(lambda: _norm(r.setdefault(self._ns_key(key), vr)))
        decref(vm)
        return out

    def op_ns_update(self, s: int, keys: tuple[Any, ...], values: tuple[Any, ...]) -> tuple[Outcome, Outcome]:
        """globals().update({...}): each key in the other dict's order, its old value let go of as it goes."""
        held = self._ns(s)
        if held is None:
            return ("value", "empty"), ("value", "empty")
        m, r = held
        pairs = [self.value(v) for v in values]

        def model() -> None:
            for k, (vm, _) in zip(keys, pairs, strict=True):
                m.store(self._ns_key(k), vm)

        other = {self._ns_key(k): vr for k, (_, vr) in zip(keys, pairs, strict=True)}
        out = _outcome(model), _outcome(lambda: r.update(other))
        other.clear()
        for vm, _ in pairs:                        # the values the program held, let go of first to last on both sides (a
            decref(vm)                             # list's own release is last to first): those a repeated key replaced die
        while pairs:
            pairs.pop(0)
        return out

    def op_ns_popitem(self, s: int) -> tuple[Outcome, Outcome]:
        """globals().popitem(): the last entry's key; the value the caller took is let go of after."""
        held = self._ns(s)
        if held is None:
            return ("value", "empty"), ("value", "empty")
        m, r = held
        got: list[Any] = []

        def model() -> Any:
            k, v = m.popitem_()
            got.append(v)
            return _norm(k)

        def real() -> Any:
            k, v = r.popitem()
            got.append(v)
            return _norm(k)

        out = _outcome(model), _outcome(real)
        if len(got) == 2:
            decref(got[0])
        got.clear()
        return out

    def op_ns_clear(self, s: int) -> tuple[Outcome, Outcome]:
        held = self._ns(s)
        if held is None:
            return ("value", "empty"), ("value", "empty")
        m, r = held
        return _outcome(m.clear_), _outcome(r.clear)

    def op_ns_items(self, s: int) -> tuple[Outcome, Outcome]:
        """The namespace as the program sees it: its keys and values in order, and its size."""
        held = self._ns(s)
        if held is None:
            return ("value", "empty"), ("value", "empty")
        m, r = held
        return (_outcome(lambda: (len(m), [(_norm(k), _norm(v)) for k, v in dict.items(m)])),
                _outcome(lambda: (len(r), [(_norm(k), _norm(v)) for k, v in r.items()])))

    def op_ns_iter_store(self, s: int, i: int, value: Any) -> tuple[Outcome, Outcome]:
        """The namespace iterated while the module's code binds a global at its first key: RuntimeError when that makes
        a new entry (the size changes), else the keys."""
        held = self._ns(s)
        if held is None:
            return ("value", "empty"), ("value", "empty")
        m, r = held
        vm, vr = self.value(value)

        def model() -> Any:
            seen: list[Any] = []
            for k in dict.__iter__(m):
                if not seen:
                    O.global_store(m, i, vm)
                seen.append(_norm(k))
            return seen

        def real() -> Any:
            seen: list[Any] = []
            for k in r:
                if not seen:
                    types.FunctionType(_ns_code("store", NS_LAYOUT[i]), r)(vr)
                seen.append(_norm(k))
            return seen

        out = _outcome(model), _outcome(real)
        decref(vm)
        return out

    def random_table_op(self, rng: random.Random) -> tuple[Any, ...]:
        other = rng.choice((0.0, 0.05, 0.3))

        def key() -> Any:
            return f"a{rng.randrange(24)}" if rng.random() >= other else ("S", f"a{rng.randrange(24)}") if rng.random() < 0.4 else rng.randrange(12)

        steps: list[tuple[Any, ...]] = []
        for _ in range(rng.randrange(4, 40)):
            pick = rng.random()
            steps.append(("store", key()) if pick < 0.45 else ("del", key()) if pick < 0.68 else ("popitem",) if pick < 0.74
                         else ("setdefault", key()) if pick < 0.82 else ("clone",) if pick < 0.86 else ("clear",) if pick < 0.88
                         else ("walk", rng.randrange(4), key(), key()))
        if rng.random() < 0.3:
            n = rng.randrange(2, 24)
            last = "popitem" if rng.random() < 0.5 else ("S", f"a{rng.randrange(n, 24)}") if rng.random() < 0.5 else rng.randrange(12)
            steps.insert(rng.randrange(len(steps)), ("shared", n, rng.randrange(n + 4), last))
        return ("table", tuple(steps))

    def random_ns_op(self, rng: random.Random) -> tuple[Any, ...]:
        s = rng.randrange(NS_SLOTS)
        if self.ns_slots[s] is None or rng.random() < 0.04:
            return ("ns_new", s)

        def value() -> Any:
            pick = rng.random()
            return self.new_tag() if pick < 0.55 else ("O", rng.randrange(RUNTIME_OBJECTS[0])) if pick < 0.65 else rng.randrange(100)

        def key() -> Any:
            pick = rng.random()
            return ("S", rng.choice(NS_KEYS)) if pick < 0.03 else 7 if pick < 0.05 else rng.choice(NS_KEYS)

        i = rng.randrange(len(NS_LAYOUT))
        roll = rng.random()
        if roll < 0.22:
            return ("ns_read", s, i)
        if roll < 0.42:
            return ("ns_store", s, i, value())
        if roll < 0.52:
            return ("ns_delete", s, i)
        if roll < 0.62:
            return ("ns_set", s, key(), value())
        if roll < 0.69:
            return ("ns_del", s, key())
        if roll < 0.73:
            return ("ns_setdefault", s, key(), value())
        if roll < 0.77:
            k = rng.randrange(1, 4)
            return ("ns_update", s, tuple(key() for _ in range(k)), tuple(value() for _ in range(k)))
        if roll < 0.81:
            return ("ns_popitem", s)
        if roll < 0.83:
            return ("ns_clear", s)
        if roll < 0.86:
            return ("ns_items", s)
        if roll < 0.90:
            return ("ns_attr", -1 if rng.random() < 0.15 else s, rng.choice(NS_KEYS))
        if roll < 0.96:
            return ("ns_iter_store", s, i, value())
        return ("ns_drop", s)

    # ---- buffers (refmodel/objects.py, "Buffers") ---------------------------------------------------------------------
    def _set_exporter(self, b: int, new: tuple[RefObject, Any, str] | None) -> None:
        """The slot's assignment: the new value stored, then the old one let go of, as CPython's store does."""
        old = self.exporters[b]
        self.exporters[b] = new
        if old is not None:
            m, r, _ = old
            del old
            decref(m)
            del m, r

    def _set_view(self, v: int, new: tuple[RefObject, Any] | None) -> None:
        old = self.views[v]
        self.views[v] = new
        if old is not None:
            m, r = old
            del old
            decref(m)
            del m, r

    def op_buffer_new(self, b: int, kind: str, tag: tuple[str, str]) -> tuple[Outcome, Outcome]:
        m = RefObject(self.exporter_m, tag=tag[1])
        incref(m)
        if kind == "bytearray":
            r: Any = TaggedOctets(tag[1], self.real_deaths)
        elif kind == "bytesio":
            r = TaggedStream(tag[1], self.real_deaths)
        else:
            r = TaggedBytes(b"ab")
            r.tag, r._log = tag[1], self.real_deaths
        self._set_exporter(b, (m, r, kind))
        del m, r
        return ("value", None), ("value", None)

    def op_buffer_drop(self, b: int) -> tuple[Outcome, Outcome]:
        self._set_exporter(b, None)
        return ("value", None), ("value", None)

    def op_view_new(self, v: int, b: int) -> tuple[Outcome, Outcome]:
        """memoryview(exporter), or a BytesIO's getbuffer(), kept in a view slot."""
        source = self.exporters[b]
        if source is None:
            return ("value", "empty"), ("value", "empty")
        if source[2] == "bytesio":
            m = O.bytesio_getbuffer(self.buffer_classes, source[0])
            incref(m)
            r = source[1].getbuffer()
        else:
            m = O.view_new(self.buffer_classes, source[0], is_view=False)
            incref(m)
            r = memoryview(source[1])
        del source
        self._set_view(v, (m, r))
        del m, r
        return ("value", None), ("value", None)

    def op_view_of(self, v: int, w: int, sliced: bool) -> tuple[Outcome, Outcome]:
        """memoryview(view) or a slice of it: one more view of the same managed buffer, or ValueError if it is released."""
        source = self.views[w]
        if source is None:
            return ("value", "empty"), ("value", "empty")
        made: list[Any] = []

        def model() -> None:
            made.append(O.view_new(self.buffer_classes, source[0], is_view=True))

        def real() -> None:
            made.append(source[1][0:1] if sliced else memoryview(source[1]))

        out = _outcome(model), _outcome(real)
        if len(made) == 2:
            incref(made[0])
            self._set_view(v, (made[0], made[1]))
        made.clear()
        return out

    def op_view_export(self, v: int, w: int) -> tuple[Outcome, Outcome]:
        """view.__buffer__(0): a view of a new managed buffer that holds the view, which cannot be released while it lasts."""
        source = self.views[w]
        if source is None:
            return ("value", "empty"), ("value", "empty")
        made: list[Any] = []

        def model() -> None:
            made.append(O.view_export(self.buffer_classes, source[0]))

        def real() -> None:
            made.append(source[1].__buffer__(0))

        out = _outcome(model), _outcome(real)
        if len(made) == 2:
            incref(made[0])
            self._set_view(v, (made[0], made[1]))
        made.clear()
        return out

    def op_view_release(self, v: int) -> tuple[Outcome, Outcome]:
        held = self.views[v]
        if held is None:
            return ("value", "empty"), ("value", "empty")
        m, r = held
        return _outcome(lambda: O.view_release(m)), _outcome(lambda: r.release())   # the locals end with the operation

    def op_view_drop(self, v: int) -> tuple[Outcome, Outcome]:
        self._set_view(v, None)
        return ("value", None), ("value", None)

    def op_resize(self, b: int) -> tuple[Outcome, Outcome]:
        """A bytearray grown by one and shrunk again, or a BytesIO written past its end and truncated: BufferError while
        anything holds an export of it."""
        held = self.exporters[b]
        if held is None or held[2] == "bytes":
            return ("value", "no bytearray"), ("value", "no bytearray")
        m, r, kind = held

        def model() -> None:
            O.resize_check(m)

        def real() -> None:
            if kind == "bytesio":
                r.seek(2)
                r.write(b"x")
                r.truncate(2)
            else:
                r.append(1)
                r.pop()

        return _outcome(model), _outcome(real)

    def random_buffer_op(self, rng: random.Random) -> tuple[Any, ...]:
        roll = rng.random()
        if roll < 0.15:
            return ("buffer_new", rng.randrange(BUFFER_SLOTS), rng.choice(("bytearray", "bytearray", "bytes", "bytesio")), self.new_tag())
        if roll < 0.22:
            return ("buffer_drop", rng.randrange(BUFFER_SLOTS))
        if roll < 0.42:
            return ("view_new", rng.randrange(VIEW_SLOTS), rng.randrange(BUFFER_SLOTS))
        if roll < 0.52:
            return ("view_of", rng.randrange(VIEW_SLOTS), rng.randrange(VIEW_SLOTS), rng.random() < 0.5)
        if roll < 0.58:
            return ("view_export", rng.randrange(VIEW_SLOTS), rng.randrange(VIEW_SLOTS))
        if roll < 0.72:
            return ("view_release", rng.randrange(VIEW_SLOTS))
        if roll < 0.84:
            return ("view_drop", rng.randrange(VIEW_SLOTS))
        return ("resize", rng.randrange(BUFFER_SLOTS))

    def apply(self, op: tuple[Any, ...]) -> None:
        self.log.append(op)
        kind, *args = op
        m, r = getattr(self, f"op_{kind}")(*args)
        if m != r:
            raise Mismatch(f"{op}: model {m!r} != cpython {r!r}\nlog:\n" + "\n".join(map(repr, self.log)))
        if kind == "collect":                      # a group's order is unspecified (D-04): the same deaths, any order
            self.heap.deaths.sort(key=repr)
            self.real_deaths.sort(key=repr)
        if self.heap.deaths != self.real_deaths:
            raise Mismatch(f"{op}: deaths in the model {self.heap.deaths} != in cpython {self.real_deaths}\nlog:\n"
                           + "\n".join(map(repr, self.log)))
        self.deaths_compared += len(self.real_deaths)
        if self.namespaces:
            self.check_namespaces()
        self.last = (m, r)                         # for a third implementation run in lockstep
        self.last_deaths = list(self.real_deaths)
        self.heap.deaths.clear()
        self.real_deaths.clear()

    def sweep(self) -> None:
        """Compare every attribute of every object, through that name's inline cache."""
        for i, (m, r) in enumerate(self.objects):
            for name in NAMES:
                site = self.sites[name]
                om = _outcome(_read(functools.partial(self.rt.getattr, m, name, site)))
                orr = _outcome(functools.partial(getattr, r, name))
                if om != orr:
                    raise Mismatch(f"sweep obj{i}.{name}: model {om!r} != cpython {orr!r}\nlog:\n"
                                   + "\n".join(map(repr, self.log)))
                if name in self.method_names:          # the call through the same site, where a function may answer
                    om, orr = self.op_call(i, name)
                    if om != orr:
                        raise Mismatch(f"sweep obj{i}.{name}(): model {om!r} != cpython {orr!r}\nlog:\n"
                                       + "\n".join(map(repr, self.log)))

    def real_sweep(self) -> list[Outcome]:
        """CPython's side of a sweep, in its order: every object, every name."""
        return [_outcome(functools.partial(getattr, r, name)) for _, r in self.objects for name in NAMES]

    # ---- random operation source --------------------------------------------------------
    def random_class_call_op(self, rng: random.Random) -> tuple[Any, ...]:
        """A class's calls and what they depend on (C-3-106), for the classes whose __new__ is object's: a run of calls at
        one place, an __init__ installed (mostly one that gives None), replaced or deleted, or a __new__ for good."""
        cls_i = rng.choice(CONSTRUCTIBLE)
        ready = [c for c in CONSTRUCTIBLE if _init_tag(self.classes[c][0]).startswith("i")]
        if not ready and rng.random() < 0.7:            # a world's calls want a class whose __init__ is one of install_init's
            return ("install_init", cls_i, "init")
        r = rng.random()
        if r < 0.55:
            if ready and rng.random() < 0.75:           # mostly such a class: runs that hit
                cls_i = rng.choice(ready)
            return ("construct", cls_i, tuple(rng.randrange(100) for _ in range(rng.randint(2, 5))))
        if r < 0.80:
            return ("install_init", cls_i, "init")
        if r < 0.86:
            return ("install_init", cls_i, "returns")
        if r < 0.90:
            return ("install_init", cls_i, rng.choice(("data", "nondata")))
        if r < 0.98:
            return ("install_init", cls_i, "delete")
        return ("install_new", cls_i)

    def random_op(self, rng: random.Random) -> tuple[Any, ...]:
        n_obj = len(self.objects)
        if self.buffers and rng.random() < 0.3:
            return self.random_buffer_op(rng)
        if self.modules and rng.random() < 0.25:
            return self.random_module_op(rng)
        if self.namespaces and rng.random() < 0.04:
            return self.random_table_op(rng)
        if self.namespaces and rng.random() < 0.3:
            return self.random_ns_op(rng)
        if self.cycles:
            roll = rng.random()
            if roll < 0.06:
                return ("collect", rng.choice((0, 0, 1, 2)))
            if roll < 0.10:
                return ("drop", rng.randrange(n_obj))     # what a cycle holds lives on
            if roll < 0.16:
                k = rng.choice((1, 1, 2, 3, 4))
                classes = tuple(rng.choice([c for c in range(len(self.classes)) if c != RUNTIME_CLASS]) for _ in range(k))
                tags = tuple(self.new_tag() for _ in range(k))
                weaks = tuple(rng.choice((None, None, True, False)) for _ in range(k))
                reviver = rng.choice(NAMES) if rng.random() < 0.25 else None
                hold = rng.randrange(RUNTIME_OBJECTS[0]) if rng.random() < 0.3 else None
                return ("ring", classes, rng.choice(NAMES), rng.choice(NAMES), tags, weaks, reviver, hold)
        if rng.random() < 0.10:
            return self.random_class_call_op(rng)
        if rng.random() < 0.05:
            obj_i = rng.randrange(n_obj)                # a class of the object's own MRO, so that its death has the answer to show
            its = [c for c, (mc, _) in enumerate(self.classes) if mc in self.objects[obj_i][0].cls.mro]
            return ("finaliser", rng.choice(its), rng.choice(("give", "take")), obj_i, rng.choice(NAMES), self.new_tag())
        if rng.random() < 0.05:
            # mostly an object whose class keeps names in it, and those names: the order its block holds
            keeps = [i for i, (m, _) in enumerate(self.objects) if m.cls.promoted_fields]
            obj_i = rng.choice(keeps) if keeps and rng.random() < 0.8 else rng.randrange(n_obj)
            kept = self.objects[obj_i][0].cls.promoted_fields or NAMES
            steps = [(rng.choice(kept if rng.random() < 0.8 else NAMES), None if rng.random() < 0.35 else self.new_tag())
                     for _ in range(rng.randint(3, 9))]
            fill = rng.randrange(24, 34) if rng.random() < 0.4 else 0
            if rng.random() < 0.5:                      # each kept name in an order of the object's own, then its dict, then the run
                gone = [(rng.choice(NAMES), None) for _ in range(rng.randrange(3))]      # some of them names it does not have
                steps = [(n, self.new_tag()) for n in rng.sample(kept, len(kept))] + [("=", None), *gone, *steps[:3]]
            elif rng.random() < 0.3:
                steps.insert(rng.randrange(len(steps)), ("=", None))
            return ("attribute_run", obj_i, fill, tuple(steps), rng.choice(("expose", "drop", "drop", "leave")))
        roll = rng.random()
        if roll < 0.03:
            return ("recreate_class", rng.randrange(RUNTIME_VARIANTS))
        if roll < 0.035:
            return ("drop", rng.randrange(n_obj))
        if roll < 0.05:
            return ("churn", rng.randrange(n_obj), rng.randrange(12, 36))
        if roll < 0.09:
            return ("weak_new", rng.randrange(n_obj), rng.random() < 0.6)
        if roll < 0.11:
            return ("weak_call", rng.randrange(8))
        if roll < 0.12:
            return ("weak_drop", rng.randrange(8))
        if roll < 0.135:
            return ("revive", rng.randrange(n_obj), rng.choice(NAMES), self.new_tag())
        if roll < 0.15:
            return ("release_kept",)
        if roll < 0.18:
            obj_i = rng.randrange(n_obj)
            then = rng.choice(("none", "none", "get", "get", "get", "set", "set", "del", "expose", "call", "call"))
            value = self.new_tag() if then == "set" and rng.random() < 0.6 else rng.randrange(100)
            probe = self.probe_names(rng, obj_i) if rng.random() < 0.7 else None
            pool = self.method_names if then == "call" and self.method_names and rng.random() < 0.7 else NAMES
            return ("del_dict", obj_i, then, rng.choice(pool), value, probe)
        if roll < 0.215:
            first, second = rng.sample(NAMES, 2)
            return ("probe", rng.randrange(n_obj), rng.random() < 0.5, (first, second, self.new_tag(), self.new_tag(), self.new_tag(), self.new_tag()))
        if roll < 0.25:
            return ("get", rng.randrange(n_obj), rng.choice(NAMES), rng.random() < 0.2)
        if roll < 0.27:
            names = self.method_names if self.method_names and rng.random() < 0.7 else NAMES
            return ("call", rng.randrange(n_obj), rng.choice(names))
        if roll < 0.30:
            return ("optget", rng.randrange(n_obj), rng.choice(NAMES))
        if roll < 0.58:
            if rng.random() < 0.15:                    # a loop's store: one name, several times, at its site
                return ("store_run", rng.randrange(n_obj), rng.choice(NAMES), tuple(rng.randrange(100) for _ in range(rng.randint(2, 4))))
            value = self.new_tag() if rng.random() < 0.4 else rng.randrange(100)
            if self.cycles and rng.random() < 0.3:
                # one of the program's objects: objects hold each other; not one of the runtime-created class's,
                # which recreate_class drops with its class (the oracle stands in for the collector there)
                return ("set", rng.randrange(n_obj), rng.choice(NAMES), ("O", rng.randrange(RUNTIME_OBJECTS[0])))
            return ("set", rng.randrange(n_obj), rng.choice(NAMES), value)
        if roll < 0.68:
            return ("del", rng.randrange(n_obj), rng.choice(NAMES))
        if roll < 0.76:
            return ("expose", rng.randrange(n_obj))
        if roll < 0.80:
            src = rng.randrange(n_obj) if rng.random() < 0.6 else None
            return ("replace_dict", rng.randrange(n_obj), src)
        if roll < 0.86:
            value = self.new_tag() if rng.random() < 0.4 else rng.randrange(100)
            return ("set_class_attr", rng.randrange(len(self.classes)), rng.choice(NAMES), value)
        if roll < 0.89:
            return ("del_class_attr", rng.randrange(len(self.classes)), rng.choice(NAMES))
        if roll < 0.92:
            return ("install_descriptor", rng.randrange(len(self.classes)), rng.choice(NAMES), rng.random() < 0.5)
        if roll < 0.94:
            return ("install_method", rng.randrange(len(self.classes)), rng.choice(NAMES))
        if self.descriptors and roll < 0.97:
            return ("promote_descriptor", rng.randrange(len(self.descriptors)))
        if self.descriptors:
            return ("demote_descriptor", rng.randrange(len(self.descriptors)))
        return ("get", rng.randrange(n_obj), rng.choice(NAMES), False)
