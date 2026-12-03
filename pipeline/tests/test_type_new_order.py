"""Review A51 (RL-1124, RL-1127, RL-1128): type_new's steps in CPython's order, swept. CPython's type_new checks the metaclass and
the bases (best_base), then copies the namespace and takes __slots__ (its iteration, its items' checks), then sets the class's
attributes in order (the name's NUL and UTF-8, __module__, __qualname__'s type, the doc's UTF-8, __classcell__'s type), and only
then readies the type (the MRO: a duplicate base, a conflict, a metaclass's mro()), sets the names (__set_name__) and calls
__init_subclass__ (Objects/typeobject.c: type_new, type_new_impl, type_new_init, type_new_set_attrs, type_ready). A program sees
the order when two of these fail, or when one fails after a hook that prints has run, or when a hook changes what a later step
reads (the namespace the slots' iterator mutates, the doc a metaclass's mro() replaces).

Generated: every fault of FAULTS with every hook of HOOKS on, under type() and under a metaclass of the program's; and every two
faults of different exception types together. A row prints what ran and the exception's type.

Run under pytest or directly: python3 -m pipeline.tests.test_type_new_order
"""
from __future__ import annotations

from pipeline.tests.test_compiled_imports import same

PROGRAM = '''\
import itertools

events = []


class Seen(Exception):
    pass


class Slots:
    """A __slots__ value whose iteration is seen, and may mutate the namespace it came from."""

    def __init__(self, names, ns=None):
        self.names = names
        self.ns = ns

    def __iter__(self):
        events.append("slots")
        if self.ns is not None:
            self.ns["late"] = 1
        return iter(self.names)


class Named:
    def __set_name__(self, owner, name):
        events.append("set_name")


class Base:
    def __init_subclass__(cls, **kw):
        events.append("init_subclass")


class Meta(type):
    def mro(cls):
        events.append("mro " + str(cls.__text_signature__))
        cls.__doc__ = "replaced"
        return type.mro(cls)


class Left:
    pass


class Right(Left):
    pass


class Slotted:
    __slots__ = ("a",)


class Slotted2:
    __slots__ = ("b",)


FAULTS = {
    "name_nul": ValueError, "name_surrogate": UnicodeEncodeError, "qualname": TypeError, "doc_surrogate": UnicodeEncodeError,
    "classcell": TypeError, "duplicate_base": TypeError, "mro_conflict": TypeError, "slot_not_identifier": TypeError,
    "slot_conflict": ValueError, "layout": TypeError, "slots_raise": LookupError, "late_slot": ValueError,
}


def build(faults, hooks, meta):
    name = "C"
    bases = [Base] if "init_subclass" in hooks else []
    ns = {"__doc__": "C(x)\\n--\\n\\nthe class"}
    slot_names = ["s"]
    if "name_nul" in faults:
        name = "C\\0"
    if "name_surrogate" in faults:
        name = "C\\ud800"
    if "qualname" in faults:
        ns["__qualname__"] = 42
    if "doc_surrogate" in faults:
        ns["__doc__"] = "C(x)\\n--\\n\\n\\ud800"
    if "classcell" in faults:
        ns["__classcell__"] = 42
    if "duplicate_base" in faults:
        bases += [Left, Left]
    if "mro_conflict" in faults:
        bases += [Left, Right]
    if "slot_not_identifier" in faults:
        slot_names = ["not an identifier"]
    if "slot_conflict" in faults:
        ns["s"] = 1
    if "layout" in faults:
        bases += [Slotted, Slotted2]
    if "set_name" in hooks:
        ns["named"] = Named()
    slots = Slots(slot_names, ns if "late_slot" in faults else None)
    if "late_slot" in faults:
        slots.names = ["late"]
    if "slots_raise" in faults:
        def broken():
            events.append("slots")
            raise LookupError("slots")
            yield
        slots = type("Broken", (), {"__iter__": lambda self: broken()})()
    if "slots" in hooks or "slots_raise" in faults or "late_slot" in faults:
        ns["__slots__"] = slots
    return (meta or type)(name, tuple(bases), ns)


HOOKS = ("slots", "set_name", "init_subclass")
rows = []
for fault in FAULTS:
    for meta in (None, Meta):
        rows.append(((fault,), HOOKS, meta))
for a, b in itertools.combinations(FAULTS, 2):
    if FAULTS[a] is not FAULTS[b]:
        for meta in (None, Meta):
            rows.append(((a, b), (), meta))
for meta in (None, Meta):
    rows.append(((), HOOKS, meta))
for faults, hooks, meta in rows:
    events.clear()
    try:
        c = build(faults, hooks, meta)
        outcome = "made " + str(c.__text_signature__) + " " + repr(c.__doc__)
    except Exception as e:
        outcome = type(e).__name__
    print("+".join(faults) or "-", "meta" if meta else "type", events, outcome)
'''


def test_type_new_steps_in_cpythons_order() -> None:
    same({"main.py": PROGRAM})


if __name__ == "__main__":
    test_type_new_steps_in_cpythons_order()
    print("ok")
