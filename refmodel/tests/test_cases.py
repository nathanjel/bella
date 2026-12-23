"""Deterministic cases from the review rounds, run against the reference model.

Each test states the CPython behaviour it encodes (verified by the corresponding conformance
case under conformance/cases) and checks that the model reproduces it. They run under pytest
or directly: python -m refmodel.tests.test_cases
"""
from __future__ import annotations

import gc
import sys
from collections.abc import Callable
import weakref

from refmodel.objects import (
    NO_VERSION,
    UNSET,
    VERSIONS,
    ModelError,
    RefClass,
    RefObject,
    Runtime,
    Site,
    decref,
    incref,
    make_descriptor_class,
)


def _world() -> tuple[Runtime, RefClass, RefClass, RefClass, RefClass]:
    A = RefClass("A", promoted=("x", "y"), attrs={"cv": 10})
    B = RefClass("B", (A,), promoted=("z",))
    S = RefClass("S", (A,), slots=("s",))
    T = RefClass("T", slots=("t",))
    return Runtime(), A, B, S, T


def test_dict_presence_is_inherited_layout_capability() -> None:
    _, A, B, S, T = _world()
    E = RefClass("E", (T,), slots=())            # __slots__ = () under a slotted base
    D = RefClass("D", (T,), slots=("__dict__",))
    assert A.has_dict and B.has_dict and S.has_dict and D.has_dict
    assert not T.has_dict and not E.has_dict     # review round three, finding 2


def test_exposed_dict_has_stable_identity_and_outlives_promotion() -> None:
    rt, A, *_ = _world()
    a = RefObject(A)
    rt.setattr(a, "y", 2)
    rt.setattr(a, "x", 1)
    rt.setattr(a, "w", 3)                        # undeclared: goes to the dict before exposure
    d = rt.expose_dict(a)
    assert d is rt.expose_dict(a)
    assert list(d.items()) == [("y", 2), ("x", 1), ("w", 3)]   # first-assignment order survives promotion
    assert a.inline["x"] is UNSET and a.inline["y"] is UNSET   # inline slots are dead after exposure
    rt.setattr(a, "x", 11)
    assert d["x"] == 11                          # writes go through the dict now
    del a                                        # the dict is an ordinary object: still usable
    assert d["w"] == 3


def test_dict_replacement_and_sharing() -> None:
    rt, A, *_ = _world()
    a, b = RefObject(A), RefObject(A)
    rt.setattr(a, "x", 1)
    old = rt.expose_dict(a)
    incref(old)                                  # a program variable holds the old dict (lifetimes: one count)
    rt.set_dict(a, {"y": 2})
    assert rt.getattr(a, "y") == 2 and old["x"] == 1
    try:
        rt.getattr(a, "x")
    except AttributeError:
        pass
    else:
        raise AssertionError("x should be gone after __dict__ replacement")
    rt.set_dict(b, rt.expose_dict(a))            # second.__dict__ = first.__dict__
    rt.setattr(a, "z", 3)
    assert rt.getattr(b, "z") == 3


def test_a_dropped_dict_leaves_the_object_as_it_was_made() -> None:
    rt, A, *_ = _world()
    a = RefObject(A)
    rt.setattr(a, "y", 2)
    rt.setattr(a, "w", 3)
    rt.drop_dict(a)                              # never exposed: what it held is gone with the dict it would have been
    assert not a.exposed and a.dict is None and a.order == [] and a.inline["y"] is UNSET
    rt.setattr(a, "x", 1)
    assert a.inline["x"] == 1 and a.order == ["x"]            # the class's keys are shared again
    held = rt.expose_dict(a)
    incref(held)                                 # a program variable holds it
    rt.drop_dict(a)                              # exposed: whoever holds the dict keeps it, as it is
    assert not a.exposed and a.dict is None and held.owner is None and list(held.items()) == [("x", 1)]
    fresh = rt.expose_dict(a)
    assert fresh is not held and list(fresh.items()) == []


def _dict_state(o: RefObject) -> tuple[bool, str]:
    """(its dict was deleted and nothing asked since, the dict it has: none, embedded (the object's own values), shared
    (the class's keys, values of its own), plain)."""
    d = o.dict if o.exposed else None
    return o.dropped, "none" if d is None else "plain" if d.split is None else "embedded" if d.owner is o else "shared"


def test_a_deleted_dict_is_settled_by_the_first_thing_asked() -> None:
    """C-3-58, measured on 3.15.2: after `del obj.__dict__` a plain read gives the object an ordinary dict, a write, a
    delete or its __dict__ one that shares the class's keys, and what the class answers alone gives it none."""
    rt, A, *_ = _world()
    data = RefObject(make_descriptor_class("D", lambda d, o, c: 7, lambda d, o, v: None))
    A.set_attr("dd", data)
    a = RefObject(A)
    rt.setattr(a, "x", 1)
    rt.setattr(a, "w", 2)
    rt.del_dict(a)
    assert _dict_state(a) == (True, "none") and a.dict is None and a.order == [] and a.inline["x"] is UNSET
    rt.del_dict(a)                               # again, with none: nothing
    assert rt.getattr(a, "dd") == 7 and _dict_state(a) == (True, "none")     # a data descriptor: the class answers alone
    rt.setattr(a, "dd", 1)
    assert _dict_state(a) == (True, "none")
    site = Site()
    assert rt.getattr(a, "cv", site) == 10       # a plain read reaches the instance: an ordinary dict
    assert _dict_state(a) == (False, "plain")
    rt.setattr(a, "x", 5)
    assert a.inline["x"] is UNSET and rt.expose_dict(a)["x"] == 5
    rt.del_dict(a)
    rt.setattr(a, "x", 6)                        # a write: a dict that shares the class's keys, its values its own
    assert _dict_state(a) == (False, "shared")
    rt.del_dict(a)
    before = list(A.keys)
    try:
        rt.delattr(a, "never")                   # a delete settles it the same way, and the name joins no keys
    except AttributeError:
        pass
    else:
        raise AssertionError("a name it has not")
    assert _dict_state(a) == (False, "shared") and list(A.keys) == before
    rt.del_dict(a)
    d = rt.expose_dict(a)                        # its __dict__: the same
    assert _dict_state(a) == (False, "shared") and rt.expose_dict(a) is d
    rt.del_dict(a)
    rt.set_dict(a, {"k": 1})                     # one given after: that one
    assert _dict_state(a) == (False, "plain") and rt.getattr(a, "k") == 1
    b = RefObject(A)
    rt.del_dict(b)
    assert rt.getattr(b, "cv", site) == 10 and _dict_state(b) == (False, "plain")     # the cached read too


def test_a_finaliser_meets_the_dropped_object() -> None:
    """The object is without its dict before the del releases anything (set_dict_inline_values stores the new dict and
    marks the values invalid first): a finaliser that reads then gives it an ordinary dict (measured on 3.15.2)."""
    rt, A, *_ = _world()
    seen: list[object] = []
    a = RefObject(A)
    incref(a)

    def fin(obj: RefObject) -> None:
        seen.append(_dict_state(a))
        try:
            rt.getattr(a, "w")
        except AttributeError:
            seen.append("no w")

    Looker = RefClass("Looker", attrs={"__del__": fin})
    rt.setattr(a, "x", RefObject(Looker))
    rt.setattr(a, "w", 2)
    rt.del_dict(a)
    assert seen == [(True, "none"), "no w"] and _dict_state(a) == (False, "plain")


def test_the_dict_an_instance_has_is_its_classes() -> None:
    """C-3-59, measured on 3.15.2: a type written in C with its own dict slot, and what derives from it, has an ordinary
    dict; an int's or a tuple's subclass a dict of its own that shares the class's keys; both made at the first write,
    the first delete or when asked for, and never by a read."""
    rt = Runtime()
    X = RefClass("X", dict_kind="plain")
    shared = RefClass("I", dict_kind="shared")
    assert RefClass("E", (X,)).dict_kind == "plain" and RefClass("M", (RefClass("Mixin"), X)).dict_kind == "plain"
    for cls in (X, shared):
        o = RefObject(cls)
        try:
            rt.getattr(o, "a")
        except AttributeError:
            pass
        assert _dict_state(o) == (False, "none")                 # a read asks for none
        rt.setattr(o, "a", 1)
        assert _dict_state(o) == (False, cls.dict_kind) and rt.getattr(o, "a") == 1
        asked = RefObject(cls)
        assert _dict_state(asked) == (False, "none") and rt.expose_dict(asked) is rt.expose_dict(asked)
        assert _dict_state(asked) == (False, cls.dict_kind)
    o = RefObject(shared)
    before = list(shared.keys)
    try:
        rt.delattr(o, "never")                   # the delete that fails makes the dict, and the name joins no keys
    except AttributeError:
        pass
    else:
        raise AssertionError("a name it has not")
    assert _dict_state(o) == (False, "shared") and list(shared.keys) == before
    rt.expose_dict(o).clear_()                   # its values are its own: cleared, it is an ordinary dict
    assert _dict_state(o) == (False, "plain")
    rt.del_dict(o)                               # no values in the object to mark invalid: as when it was made
    assert _dict_state(o) == (False, "none")
    rt.setattr(o, "a", 1)
    assert _dict_state(o) == (False, "shared")
    for refused, error in ((lambda: rt.del_dict(RefObject(X)), TypeError), (lambda: RefClass("Bad", promoted=("x",), dict_kind="plain"), ValueError),
                           (lambda: RefClass("Bad", dict_kind="odd"), ValueError)):
        try:
            refused()
        except error:
            pass
        else:
            raise AssertionError("refused")
    plain = RefObject(X)
    rt.setattr(plain, "a", 1)
    rt.drop_dict(plain)                          # a C type's own Py_CLEAR(self->dict): none again, and an ordinary one next
    assert _dict_state(plain) == (False, "none")
    rt.setattr(plain, "a", 1)
    assert _dict_state(plain) == (False, "plain")


def test_a_class_has_thirty_places_for_its_keys() -> None:
    """C-3-60, measured on 3.15.2 (found by the Hypothesis machine): a key takes one of a class's thirty places, and so
    does each instance made while more than one is left; an instance that stores a name the keys cannot take has an
    ordinary dict from there on, its values in the order they were stored."""
    rt = Runtime()
    K = RefClass("K")
    first = RefObject(K)
    rt.setattr(first, "x", 1)
    rt.setattr(first, "y", 2)
    assert K.keys == ["x", "y"] and K.keys_left == 27          # one instance and two keys
    for _ in range(40):
        RefObject(K)
    assert K.keys_left == 1                                    # the last place is a key's
    o = RefObject(K)
    rt.setattr(o, "x", 1)
    rt.setattr(o, "w", 2)                                      # one more name joins
    assert K.keys == ["x", "y", "w"] and K.keys_left == 0 and _dict_state(o) == (False, "none")
    rt.setattr(o, "v", 3)                                      # and then none
    assert _dict_state(o) == (False, "plain") and list(rt.expose_dict(o)) == ["x", "w", "v"] and K.keys == ["x", "y", "w"]
    rt.setattr(o, "y", 4)                                      # a name the keys hold is one more of the dict's now
    assert list(rt.expose_dict(o)) == ["x", "w", "v", "y"]
    p = RefObject(K)
    rt.setattr(p, "y", 1)
    rt.setattr(p, "x", 2)
    try:
        rt.delattr(p, "never")                                 # a delete that fails changes nothing
    except AttributeError:
        pass
    assert _dict_state(p) == (False, "none") and K.keys == ["x", "y", "w"]
    shared = RefClass("N", dict_kind="shared")                 # no values in the object: an instance takes no place
    for _ in range(40):
        RefObject(shared)
    assert shared.keys_left == 30 and RefClass("S", (K,)).keys_left == 30       # and a subclass has places of its own
    known = RefClass("Known", static_attributes=("b", "a"))
    assert known.keys == ["b", "a"] and known.keys_left == 28   # the tuple's order (RL-1227; the compiler's is sorted)


def test_inline_field_shadows_class_attribute_and_cache_notices() -> None:
    rt, A, *_ = _world()
    A.set_attr("x", 1)
    a = RefObject(A)
    site = Site()
    assert rt.getattr(a, "x", site) == 1         # caches ClassAttr
    rt.setattr(a, "x", 2)                        # stored inline (promoted), dict stays None
    assert rt.getattr(a, "x", site) == 2         # review round three, finding 3
    rt.delattr(a, "x")
    assert rt.getattr(a, "x", site) == 1


def test_descriptor_class_promotion_invalidates_instance_storage_entries() -> None:
    rt, A, *_ = _world()
    a = RefObject(A)
    store: dict[int, object] = {}
    desc_cls = make_descriptor_class("Desc", lambda d, o, c: store.get(id(o), "from-descriptor"))
    A.set_attr("x", RefObject(desc_cls))         # non-data descriptor named like a promoted field
    rt.setattr(a, "x", 5)                        # instance storage wins over a non-data descriptor
    site = Site()
    assert rt.getattr(a, "x", site) == 5
    desc_cls.set_attr("__set__", lambda d, o, v: store.__setitem__(id(o), v))   # now a data descriptor
    assert rt.getattr(a, "x", site) == "from-descriptor"      # finding of 2026-10-31 (see objects.py)
    desc_cls.del_attr("__set__")                 # demotion: instance storage visible again
    assert rt.getattr(a, "x", site) == 5


def test_slots_are_data_descriptors_and_reject_undeclared_names() -> None:
    rt, A, B, S, T = _world()
    t = RefObject(T)
    try:
        rt.setattr(t, "w", 1)
    except AttributeError:
        pass
    else:
        raise AssertionError("T has no __dict__")
    rt.setattr(t, "t", 1)
    assert rt.getattr(t, "t") == 1
    rt.delattr(t, "t")
    try:
        rt.getattr(t, "t")
    except AttributeError:
        pass
    else:
        raise AssertionError("unset slot must raise")
    s = RefObject(S)
    rt.setattr(s, "w", 1)                        # S inherits a __dict__ from A
    assert rt.getattr(s, "w") == 1


def test_unsound_cache_is_reported_not_hidden() -> None:
    rt, A, *_ = _world()
    a = RefObject(A)
    site = Site()
    A.set_attr("x", 1)
    assert rt.getattr(a, "x", site) == 1
    # corrupt the cache on purpose: pretend the class never changed
    A.set_attr("x", 2)
    entry = site.entries[0]
    object.__setattr__(entry, "version", A.version)
    try:
        rt.getattr(a, "x", site)
    except ModelError:
        pass
    else:
        raise AssertionError("a stale entry served silently")



# ---- review 2026-11-01 (docs/reviews/review-log.md): each mirrors a conformance case ---------

def test_getattr_after_attributeerror_c_3_09() -> None:
    """C-3-09: an unset slot and a descriptor whose __get__ raises AttributeError both fall
    through to __getattr__; without a hook the AttributeError propagates."""
    rt = Runtime()
    hook = lambda obj, name: f"fallback:{name}"  # noqa: E731
    Slotted = RefClass("Slotted", slots=("s",), attrs={"__getattr__": hook})
    assert rt.getattr(RefObject(Slotted), "s", Site()) == "fallback:s"

    def raising_get(desc: RefObject, obj: RefObject, owner: RefClass) -> int:
        raise AttributeError("from __get__")
    Raising = make_descriptor_class("Raising", raising_get)
    W = RefClass("W", attrs={"p": RefObject(Raising), "__getattr__": hook})
    site = Site()
    assert [rt.getattr(RefObject(W), "p", site) for _ in range(2)] == ["fallback:p", "fallback:p"]
    NoHook = RefClass("NoHook", slots=("s",))
    try:
        rt.getattr(RefObject(NoHook), "s", Site())
    except AttributeError:
        pass
    else:
        raise AssertionError("an unset slot without __getattr__ must raise AttributeError")


def test_attribute_hooks_run_once_per_read_c_3_10() -> None:
    """C-3-10: the cache check must not execute __get__ or __getattr__ a second time."""
    rt = Runtime()
    calls: list[str] = []

    def counting_get(desc: RefObject, obj: RefObject, owner: RefClass) -> int:
        calls.append("get")
        return len(calls)
    C = RefClass("C", attrs={"p": RefObject(make_descriptor_class("Counting", counting_get))})
    c, site = RefObject(C), Site()
    assert [rt.getattr(c, "p", site) for _ in range(3)] == [1, 2, 3]
    assert calls == ["get", "get", "get"]

    calls.clear()
    Lazy = RefClass("Lazy")

    def lazy(obj: RefObject, name: str) -> int:
        calls.append(f"getattr {name}")
        Lazy.set_attr(name, 2)                  # memoise on the class (bumps its version)
        return 1
    Lazy.set_attr("__getattr__", lazy)
    z, site = RefObject(Lazy), Site()
    assert [rt.getattr(z, "x", site), rt.getattr(z, "x", site), rt.getattr(RefObject(Lazy), "x", site)] == [1, 2, 2]
    assert calls == ["getattr x"]


def test_class_attribute_becomes_descriptor_c_3_11() -> None:
    """C-3-11: a ClassAttr entry depends on the found object's class and version too."""
    rt = Runtime()
    D = RefClass("D")
    d = RefObject(D)
    Holder = RefClass("Holder", attrs={"x": d})
    h, site = RefObject(Holder), Site()
    assert rt.getattr(h, "x", site) is d
    D.set_attr("__get__", lambda desc, obj, owner=None: 99)
    assert rt.getattr(h, "x", site) == 99
    D.del_attr("__get__")
    assert rt.getattr(h, "x", site) is d



# ---- review log D-1 (2026-11-01): class versions from one global counter ---------------------

def test_dead_class_entries_never_match_a_new_class_c_3_12() -> None:
    """C-3-12, RL-23: classes that die one after another and are read through one site. Each
    new class misses on its first read, whatever memory it reuses, and no entry keeps a class
    alive."""
    rt, site = Runtime(), Site()
    shapes = [
        ("TwoSlots", {"slots": ("a", "x")}, "second slot"),
        ("OneSlot", {"slots": ("x",)}, "first slot"),
        ("ClassAttribute", {"attrs": {"x": "class attribute"}}, None),
        ("Plain", {"promoted": ("x",)}, "instance dictionary"),
    ]
    versions: list[int] = []
    for _ in range(2):
        for name, layout, stored in shapes:
            K = RefClass(name, **layout)  # type: ignore[arg-type]
            versions.append(K.version)
            o = RefObject(K)
            incref(o)                       # the program's variable; its release below lets the object go
            if stored is not None:
                rt.setattr(o, "x", stored)
            misses = site.misses
            first = rt.getattr(o, "x", site)
            # the first read misses, whatever a dead class left at this address; whether the second
            # hits depends on the allocator (dead classes' entries fill the site unless an address is
            # reused), so it is not asserted: run alone, the seventh class finds the site megamorphic
            assert site.misses == misses + 1, name
            assert first == rt.getattr(o, "x", site) == (stored or "class attribute")
            ref = weakref.ref(K)
            decref(o)
            K.dispose()                     # the program's variable: nothing but its MRO holds the class, which dies
            assert not K.alive, name
            del K, o
            gc.collect()
            assert ref() is None, f"a cache entry kept {name} alive"
    assert len(set(versions)) == len(versions) and NO_VERSION not in versions


def test_a_reissued_version_is_served_stale_d_1() -> None:
    """What per-class versions would do: give a new class a number a dead class's entry still
    carries. The cache then selects the dead class's plan, and the model reports it."""
    rt, site = Runtime(), Site()
    Old = RefClass("Old", attrs={"x": "old"})
    assert rt.getattr(RefObject(Old), "x", site) == "old"
    stale = Old.version
    del Old
    New = RefClass("New", slots=("x",))
    n = RefObject(New)
    rt.setattr(n, "x", "new")
    New.version = stale
    try:
        rt.getattr(n, "x", site)
    except ModelError:
        pass
    else:
        raise AssertionError("a reissued version served a dead class's entry silently")


def test_every_bump_takes_a_new_version_and_exhaustion_stops_caching_d_1() -> None:
    A = RefClass("A")
    B = RefClass("B", (A,), promoted=("x",))
    C = RefClass("C", (A,))
    before = {A.version, B.version, C.version}
    A.set_attr("x", 1)                           # A and both subclasses: three new, distinct versions
    after = {A.version, B.version, C.version}
    assert len(after) == 3 and not after & before
    C.unregister()                               # a dying subclass leaves its bases
    c_version = C.version
    A.set_attr("x", 2)
    assert C.version == c_version and C not in A.subclasses

    rt, site = Runtime(), Site()
    saved = VERSIONS.limit
    VERSIONS.limit = VERSIONS.next               # one version left: A takes it, B gets none
    try:
        A.set_attr("x", 3)
        assert A.version != NO_VERSION and B.version == NO_VERSION
        b = RefObject(B)
        assert [rt.getattr(b, "x", site) for _ in range(3)] == [3, 3, 3]
        assert site.hits == 0 and site.entries == []       # an uncacheable class is always looked up
        rt.setattr(b, "x", 4)
        assert [rt.getattr(b, "x", site) for _ in range(2)] == [4, 4] and site.hits == 0
        a = RefObject(A)
        assert [rt.getattr(a, "x", site) for _ in range(2)] == [3, 3] and site.hits == 1
    finally:
        VERSIONS.limit = saved

# ---- lifetimes (task 3; review log RL-20, RL-49; case C-9-08) ------------------------------------

def _tagged(heap: object, tag: str) -> RefObject:
    """A value whose death the heap logs, held by the caller until it is stored."""
    from refmodel import objects as O
    tracked = RefClass("Tracked")
    v = RefObject(tracked, tag=tag)
    O.incref(v)
    return v


def _store(rt: Runtime, obj: RefObject, name: str, tag: str) -> None:
    from refmodel import objects as O
    v = _tagged(O.HEAP, tag)
    rt.setattr(obj, name, v)
    O.decref(v)                       # the caller's temporary ends


def _fresh_heap() -> object:
    from refmodel import objects as O
    O.HEAP = O.Heap()
    return O.HEAP


def _deaths() -> list[object]:
    from refmodel import objects as O
    out = list(O.HEAP.deaths)
    O.HEAP.deaths.clear()
    return out


def test_attribute_values_die_in_the_class_key_order_c_9_08() -> None:
    from refmodel import objects as O
    _fresh_heap()
    rt = Runtime()
    Plain = RefClass("Plain", promoted=("x", "y"))
    first = RefObject(Plain)
    O.incref(first)
    _store(rt, first, "x", "x1")
    _store(rt, first, "y", "y1")
    O.decref(first)
    assert _deaths() == ["x1", "y1"]
    later = RefObject(Plain)
    O.incref(later)
    for name in ("y", "z", "x"):
        _store(rt, later, name, f"{name}2")
    O.decref(later)
    assert _deaths() == ["x2", "y2", "z2"]          # the class's keys, not this instance's order
    Init = RefClass("Init", static_attributes=("b", "a"))
    init = RefObject(Init)
    O.incref(init)
    _store(rt, init, "a", "a")
    _store(rt, init, "b", "b")
    O.decref(init)
    assert _deaths() == ["b", "a"]                  # __static_attributes__ in the tuple's order (RL-1227: the compiler's is
                                                    # sorted; CPython keeps a metaclass's order, measured)


def test_a_split_dicts_key_given_again_as_a_str_subclass_stays_split_rl_1232() -> None:
    """insertdict on a split table looks a key that is not an exact str up first (RL-1232): one the dict has is replaced
    and the table stays split, so the values die in the class's key order; a new one makes it combined, and the values die
    in insertion order (CPython 3.15.2, measured: `a, b` and `b, old, c`)."""
    from refmodel import objects as O

    class Name(str):
        pass

    for key, tag, expected in (("a", "new", ["new", "b1"]), ("c", "c1", ["b1", "a1", "c1"])):
        _fresh_heap()
        rt = Runtime()
        Pair = RefClass("Pair", static_attributes=("a", "b"))
        pair = RefObject(Pair)
        O.incref(pair)
        _store(rt, pair, "b", "b1")
        _store(rt, pair, "a", "a1")
        d = rt.expose_dict(pair)
        v = _tagged(O.HEAP, tag)
        d.store(Name(key), v)
        O.decref(v)
        assert (d.split is not None) == (key == "a"), key
        assert _deaths() == (["a1"] if key == "a" else []), key
        O.decref(pair)
        assert _deaths() == expected, key


def test_a_class_statements_static_attributes_promoted_are_its_dicts() -> None:
    """RefClass.promote (type_new's layout, phase 2's C4): a class whose static attributes are promoted fields and its twin
    whose attributes are all the dict's give the same reads, the same deaths in the same order and the same exposed dict."""
    from refmodel import objects as O
    _fresh_heap()
    rt = Runtime()
    statics = ("y", "x", "w")
    Kept = RefClass("Kept", static_attributes=statics)
    assert Kept.promote(statics) == statics == Kept.promoted_fields   # those the keys took, in the order given
    Twin = RefClass("Twin", static_attributes=statics)
    assert Twin.promoted_fields == ()

    def run(cls: RefClass, label: str) -> tuple[list[object], list[str], list[object]]:
        o = RefObject(cls)
        O.incref(o)
        for name in ("x", "q", "y"):
            _store(rt, o, name, f"{label}{name}1")
        rt.delattr(o, "x")
        _store(rt, o, "x", f"{label}x2")
        _store(rt, o, "w", f"{label}w1")
        reads = [getattr(rt.getattr(o, n), "tag", None) for n in ("w", "x", "y", "q")]
        gone = RefObject(cls)                            # dies unexposed: the keys' order, then insertion order
        O.incref(gone)
        for name in ("z", "y", "x"):
            _store(rt, gone, name, f"{label}{name}3")
        O.decref(gone)
        d = rt.expose_dict(o)
        O.incref(d)
        order = list(d.keys())
        O.decref(o)
        O.decref(d)
        return reads, order, _deaths()

    _deaths()
    kept, twin = run(Kept, ""), run(Twin, "")
    assert kept == twin, (kept, twin)
    assert kept[1] == ["q", "y", "x", "w"]               # the instance's insertion order, x stored again after its delete
    # a subclass that cannot keep a base's promoted attribute in the object keeps it in the dict, as its twin does
    for kind, slots in (("shared", None), ("plain", None), (None, ("x", "__dict__"))):
        sub = RefClass("SubK", (Kept,), dict_kind=kind, slots=slots)
        sub_twin = RefClass("SubT", (Twin,), dict_kind=kind, slots=slots)
        assert "x" not in sub.promoted_fields and (kind is not None or sub.promoted_fields == ("y", "w"))
        assert run(sub, "") == run(sub_twin, ""), (kind, slots)
    Sub = RefClass("Sub", (Kept,), static_attributes=("v", "w"))
    assert Sub.promote(("v", "w")) == ("v",)             # w is the base's already
    try:                                                 # Kept has a subclass now: its layout is fixed
        Kept.promote(("x",))
    except ValueError:
        pass
    else:
        raise AssertionError("promote after a subclass")
    Slotted = RefClass("Slotted", slots=("a", "__dict__"), static_attributes=("a", "b"))
    assert Slotted.promote(("a", "b")) == ("b",)         # a slot's name keeps its slot
    assert RefClass("Ordinary", static_attributes=("a",), dict_kind="plain").promote(("a",)) == ()


def test_a_dictless_objects_method_comes_with_it_c_3_107() -> None:
    """The method form of an object whose class gives it no dict, as a built-in type's objects have none (a list, a dict, a
    str: CPython's has no dict pointer): _PyObject_GetMethod finds the class's method descriptor, has no dict to ask, and
    gives the descriptor with the object at every run, no bound method made; a plain class attribute, a data descriptor's
    __get__ and a name the class lacks are a plain read's, and the object never gets a dict (C-3-107)."""
    from refmodel import objects as O
    _fresh_heap()
    rt = Runtime()
    function, _ = O.function_classes(O.HEAP)
    f = RefObject(function, tag="append")
    O.incref(f)
    D = O.make_descriptor_class("D", lambda d, obj, owner: "from-get", lambda d, obj, v: None)
    desc = RefObject(D)
    O.incref(desc)
    C = RefClass("C", attrs={"append": f, "cv": 7, "data": desc}, slots=())
    O.decref(f)
    O.decref(desc)
    o = RefObject(C)
    O.incref(o)
    site = Site()
    for _ in range(3):
        assert rt.load_method(o, "append", site) == (f, o)
    assert rt.load_method(o, "cv", site) == (7, None)
    assert rt.load_method(o, "data", site) == ("from-get", None)
    try:
        rt.load_method(o, "missing", site)
        raise AssertionError("a name the class lacks")
    except AttributeError:
        pass
    assert not C.has_dict and o.dict is None and rt.load_method(o, "append") == (f, o)


def test_the_method_form_gives_the_function_and_the_object_c_3_102() -> None:
    """Runtime.load_method (LOAD_ATTR's method form, phase 2's C4): a function the class has comes with the object and no
    bound method; the instance's own value, a data descriptor, a class with __getattr__ and a plain class attribute come
    as getattr gives them, with no object. The site's plans are getattr's, so one site serves both. A bound method getattr
    makes holds the function and the object and lets go of them in that order (method_dealloc)."""
    from refmodel import objects as O
    _fresh_heap()
    rt = Runtime()
    function, method = O.function_classes(O.HEAP)
    f = RefObject(function, tag="f")
    O.incref(f)
    C = RefClass("C", attrs={"m": f, "cv": 7})
    H = RefClass("H", attrs={"m": f, "__getattr__": lambda obj, name: ("hook", name)})
    O.decref(f)
    o, h = RefObject(C), RefObject(H)
    O.incref(o)
    O.incref(h)
    site = Site()
    assert rt.load_method(o, "m", site) == (f, o) and (site.hits, site.misses) == (0, 1)
    assert rt.load_method(o, "m", site) == (f, o) and site.hits == 1
    bound = rt.getattr(o, "m", site)                 # the same site, getattr's way: a bound method
    assert bound.cls is method and bound.state["__func__"] is f and bound.state["__self__"] is o and site.hits == 2
    assert rt.load_method(o, "cv", site) == (7, None)
    _store(rt, o, "m", "own")                        # the instance's own value shadows the function
    own, given = rt.load_method(o, "m", site)
    assert getattr(own, "tag", None) == "own" and given is None
    rt.delattr(o, "m")
    assert rt.load_method(o, "m", site) == (f, o)
    found, given = rt.load_method(h, "m")            # __getattr__: tp_getattro is the hook's, and the read is getattr's
    assert found.cls is method and given is None
    O.incref(found)                                  # the call's reference, let go of when it returns: the method dies
    O.decref(found)
    H.del_attr("m")
    assert rt.load_method(h, "other") == (("hook", "other"), None)
    D = O.make_descriptor_class("D", lambda d, obj, owner: "from-get", lambda d, obj, v: None)
    desc = RefObject(D)
    O.incref(desc)
    C.set_attr("m", desc)                            # a data descriptor of the name: its __get__ answers
    O.decref(desc)
    assert rt.load_method(o, "m", site) == ("from-get", None)
    g = RefObject(function, tag="g")
    O.incref(g)
    C.set_attr("m", g)
    O.decref(g)
    O.incref(bound)                                  # the old bound method keeps f alive after the class lets go of it
    _deaths()
    C.del_attr("m")
    assert _deaths() == ["g"]
    O.decref(bound)                                  # method_dealloc: the function, then the object
    assert _deaths() == ["f"] and o.alive
    try:
        rt.load_method(o, "m", site)
    except AttributeError:
        pass
    else:
        raise AssertionError("a deleted method is missing")


def test_the_type_cache_answers_as_the_mro_does() -> None:
    """_PyType_Lookup's method cache (TypeCache, phase 2's C4): an entry per (version, name), the walk's answer, a miss
    as well as a hit. A base's change gives its subclasses new versions, so a subclass's entry for a name the base
    gained or lost is behind it; a class cleared is modified first; a cache that ignored versions is refused."""
    from refmodel import objects as O
    _fresh_heap()
    cache = O.TYPE_CACHE
    A = RefClass("A", attrs={"x": 1})
    B = RefClass("B", bases=(A,))
    before = (cache.hits, cache.misses)
    assert B.lookup("x") == (1, A) and B.lookup("y") is None
    assert B.lookup("x") == (1, A) and B.lookup("y") is None
    assert (cache.hits - before[0], cache.misses - before[1]) == (2, 2)
    version = B.version
    A.set_attr("y", 2)                               # the base's dict: the subclass is modified too
    assert B.version != version and B.lookup("y") == (2, A)
    A.del_attr("x")
    assert B.lookup("x") is None
    B.set_attr("x", 3)
    assert B.lookup("x") == (3, B) and A.lookup("x") is None
    cache.ignore_versions = True
    try:
        assert B.lookup("x") == (3, B)               # filled under the class's address
        B.set_attr("x", 4)
        try:
            B.lookup("x")
        except ModelError as exc:
            assert "unsound type cache" in str(exc)
        else:
            raise AssertionError("an entry the version did not name went unnoticed")
    finally:
        cache.ignore_versions = False


def test_a_store_site_stores_as_the_class_allows_c_3_105() -> None:
    """A store's site (STORE_ATTR_INSTANCE_VALUE, phase 2's C4): after a generic store into a promoted field, the next ones
    go into the field with nothing asked of the class, while its version and its found's own class's version hold. A data
    descriptor on the class or a base, a class attribute whose class gains __set__, an exposed dict, another class, or a
    fresh object of a subclass whose keys are full each take the generic way; a site whose entry the class no longer
    allows is refused."""
    from refmodel import objects as O
    _fresh_heap()
    rt = Runtime()
    A = RefClass("A", promoted=("x",))
    B = RefClass("B", bases=(A,))
    site = O.Site()
    a = RefObject(A)
    for v in (1, 2, 3):
        rt.setattr(a, "x", v, site)
    assert a.inline["x"] == 3 and (site.hits, site.misses) == (2, 1)
    calls: list[object] = []
    D = make_descriptor_class("D", lambda d, o, c: -1, lambda d, o, v: calls.append(v))
    A.set_attr("x", RefObject(D))                    # a data descriptor on the class: the version moves
    rt.setattr(a, "x", 4, site)
    assert calls == [4] and a.inline["x"] == 3
    A.del_attr("x")
    P = RefClass("P")                                # a plain class attribute, whose class then gains __set__
    A.set_attr("x", RefObject(P))
    rt.setattr(a, "x", 5, site)
    rt.setattr(a, "x", 6, site)
    assert a.inline["x"] == 6 and site.hits == 3
    P.set_attr("__set__", lambda d, o, v: calls.append(("P", v)))
    rt.setattr(a, "x", 7, site)
    assert calls[-1] == ("P", 7) and a.inline["x"] == 6
    P.del_attr("__set__")
    A.del_attr("x")
    b = RefObject(B)                                 # another class through the same site
    rt.setattr(b, "x", 8, site)
    rt.setattr(b, "x", 9, site)
    assert b.inline["x"] == 9
    rt.expose_dict(b)                                # an exposed dict: the store goes there
    rt.setattr(b, "x", 10, site)
    assert b.dict is not None and b.dict["x"] == 10
    E = RefClass("E", bases=(A,))                    # E's keys full without x: a fresh E gets an ordinary dict
    for n in range(O.SHARED_KEYS_MAX + 2):
        E.note_key(f"n{n}")
    for v in (11, 12):
        fresh = RefObject(E)
        rt.setattr(fresh, "x", v, site)
        assert "x" not in E.keys and fresh.exposed and fresh.dict is not None and fresh.dict["x"] == v
    rt.setattr(RefObject(A), "x", 12, site)          # A's new version: learnt
    hits = site.hits
    c = RefObject(A)
    rt.setattr(c, "x", 13, site)                     # its entry: a fresh A's empty field
    assert site.hits == hits + 1 and c.order == ["x"] and c.inline["x"] == 13
    assert site.find(A.version, "x") is not None
    site.entries = [O.CacheEntry(A.version, "x", O.STORE_FIELD, RefObject(P), P.version, id(A))]
    try:
        rt.setattr(c, "x", 14, site)
    except ModelError as exc:
        assert "unsound store cache" in str(exc)
    else:
        raise AssertionError("an entry the class does not allow went unnoticed")


def test_a_class_call_enters_init_as_the_class_allows_c_3_106() -> None:
    """A class's calls keep its __init__ while its version holds (CPython's _spec_cache.init, CALL_ALLOC_AND_ENTER_INIT):
    later calls hit; a replaced __init__, one on a base replaced, a __new__ of the program's and an __init__ that is no
    function each take the call; an __init__ that replaces itself during its first call leaves an entry already invalid;
    an __init__ that gives something else ends the call with TypeError and the object made dies; an entry the class does
    not allow, or one whose function died while it was valid, is refused."""
    from refmodel import objects as O
    _fresh_heap()
    rt = Runtime()
    function, _method = O.function_classes(O.HEAP)
    calls: list[tuple[object, ...]] = []

    def call(fn: object, args: tuple[object, ...]) -> object:
        assert isinstance(fn, RefObject)
        calls.append((fn.tag, *args[1:]))
        if fn.tag == "self-replacing":
            C.set_attr("__init__", second)
        return 5 if fn.tag == "returns" else None

    def fn(tag: str) -> RefObject:
        f = RefObject(function, tag=tag)
        O.incref(f)
        return f

    def entry_of(c: RefClass) -> O.InitEntry | None:   # read anew each time: calls change it
        return c.init_entry

    first, second, base_init = fn("first"), fn("second"), fn("base")
    B = RefClass("B", attrs={"__init__": base_init})
    C = RefClass("C", (B,), attrs={"__init__": first})
    D = RefClass("D", (B,))
    for f in (first, base_init):
        O.decref(f)                                  # the classes hold them now; the test keeps its count of `second`
    made = [rt.call_class(C, (v,), call) for v in (1, 2, 3)]
    assert calls == [("first", 1), ("first", 2), ("first", 3)] and (rt.init_hits, rt.init_misses) == (2, 1)
    assert all(m.alive and m.cls is C and m.refs == 1 for m in made)
    for m in made:
        O.decref(m)
    C.set_attr("__init__", second)                   # replaced: the next call misses and takes the new one
    calls.clear()
    for v in (4, 5):
        O.decref(rt.call_class(C, (v,), call))
    assert calls == [("second", 4), ("second", 5)] and (rt.init_hits, rt.init_misses) == (3, 2)
    for v in (6, 7):
        O.decref(rt.call_class(D, (v,), call))       # the base's, through D
    third = fn("third")
    B.set_attr("__init__", third)                    # the base's replaced: D's entry is no longer valid
    O.decref(third)
    calls.clear()
    O.decref(rt.call_class(D, (8,), call))
    d_entry = entry_of(D)
    assert calls == [("third", 8)] and d_entry is not None and d_entry.init is third
    replacing = fn("self-replacing")
    C.set_attr("__init__", replacing)                # one that replaces itself during its first call
    O.decref(replacing)
    calls.clear()
    for v in (9, 10, 11):
        O.decref(rt.call_class(C, (v,), call))
    assert calls == [("self-replacing", 9), ("second", 10), ("second", 11)]
    c_entry = entry_of(C)
    assert c_entry is not None and c_entry.init is second and c_entry.version == C.version
    returns = fn("returns")
    C.set_attr("__init__", returns)                  # one that gives something else: TypeError, the object let go of
    O.decref(returns)
    for _ in range(2):
        try:
            rt.call_class(C, (12,), call)
        except TypeError:
            pass
        else:
            raise AssertionError("an __init__ that gives 5 went unnoticed")
    new = fn("new")
    C.set_attr("__new__", new)                       # a __new__ of the program's: no entry, its result as it is
    O.decref(new)
    assert rt.call_class(C, (13,), lambda f, a: ("from new", len(a))) == ("from new", 2)
    neg = entry_of(C)                                # an entry that names none: the generic path until the version moves
    assert neg is not None and neg.init is None and neg.version == C.version
    C.del_attr("__new__")
    C.set_attr("__init__", second)
    O.decref(rt.call_class(C, (14,), call))
    learnt = entry_of(C)
    assert learnt is not None and learnt.init is second
    C.init_entry = O.InitEntry(C.version, third)     # forged: an __init__ the class does not find (B's)
    try:
        rt.call_class(C, (15,), call)
    except ModelError as exc:
        assert "unsound __init__ entry" in str(exc)
    else:
        raise AssertionError("an entry the class does not allow went unnoticed")
    C.init_entry = None
    O.decref(rt.call_class(C, (16,), call))          # learnt again: then its function dies while the entry is valid
    again = entry_of(C)
    assert again is not None and again.init is second
    C.attrs.pop("__init__")                          # a write that moves no version, as no write of the runtime's does
    O.decref(second)                                 # the class's count
    try:
        O.decref(second)                             # the test's: it dies
    except ModelError as exc:
        assert "names" in str(exc) and "which dies" in str(exc)
    else:
        raise AssertionError("a valid entry's function died unnoticed")


def test_the_method_form_leaves_a_dropped_object_as_it_is_c_3_58() -> None:
    """After `del obj.__dict__` the method form asks nothing of the object, whatever the class answers: a function, a
    plain class attribute or nothing (_PyObject_GetMethod finds the managed dict missing). getattr's read gives it an
    ordinary dict, and so does the method form of a class with __getattr__, which is getattr's (measured on 3.15.2,
    2026-12-10; this ended D-23)."""
    from refmodel import objects as O
    _fresh_heap()
    rt = Runtime()
    function, _method = O.function_classes(O.HEAP)
    f = RefObject(function, tag="f")
    O.incref(f)
    C = RefClass("C", attrs={"m": f, "cv": 7})
    H = RefClass("H", attrs={"m": f, "__getattr__": lambda obj, name: ("hook", name)})
    O.decref(f)
    o, h = RefObject(C), RefObject(H)
    O.incref(o)
    O.incref(h)
    rt.del_dict(o)
    site = Site()
    assert rt.load_method(o, "m", site) == (f, o) and _dict_state(o) == (True, "none")
    assert rt.load_method(o, "m", site) == (f, o) and site.hits == 1 and _dict_state(o) == (True, "none")
    assert rt.load_method(o, "cv", site) == (7, None) and _dict_state(o) == (True, "none")
    try:
        rt.load_method(o, "nope")
    except AttributeError:
        pass
    else:
        raise AssertionError("nothing has it")
    assert _dict_state(o) == (True, "none")
    rt.setattr(o, "z", 1)                            # the write still decides: the dict that shares the class's keys
    assert _dict_state(o) == (False, "shared")
    rt.del_dict(o)
    bound = rt.getattr(o, "m", site)                 # getattr's read: an ordinary one
    assert _dict_state(o) == (False, "plain")
    O.incref(bound)
    O.decref(bound)
    rt.del_dict(h)
    found, given = rt.load_method(h, "m")            # with the hook, getattr's read
    assert given is None and _dict_state(h) == (False, "plain")
    O.incref(found)
    O.decref(found)


def test_rebinding_deleting_and_dicts_c_9_08() -> None:
    from refmodel import objects as O
    _fresh_heap()
    rt = Runtime()
    Plain = RefClass("Plain", promoted=("x",))
    o = RefObject(Plain)
    O.incref(o)
    _store(rt, o, "x", "old")
    _store(rt, o, "x", "new")
    assert _deaths() == ["old"]
    rt.delattr(o, "x")
    assert _deaths() == ["new"]
    _store(rt, o, "y", "y")
    d = rt.expose_dict(o)
    O.incref(d)                                     # a program variable holds the dict
    O.decref(o)
    assert _deaths() == []
    O.decref(d)
    assert _deaths() == ["y"]
    o2 = RefObject(Plain)
    O.incref(o2)
    _store(rt, o2, "y", "y")
    _store(rt, o2, "x", "x")
    q, pv = _tagged(O.HEAP, "q"), _tagged(O.HEAP, "p")
    rt.set_dict(o2, {"q": q, "p": pv})
    O.decref(q)
    O.decref(pv)
    assert _deaths() == ["x", "y"]                  # the old dict was split: key order
    O.decref(o2)
    assert _deaths() == ["q", "p"]                  # an installed dict: insertion order
    a1, a2 = RefObject(Plain), RefObject(Plain)
    O.incref(a1)
    O.incref(a2)
    _store(rt, a1, "x", "shared")
    rt.set_dict(a2, rt.expose_dict(a1))
    O.decref(a1)
    assert _deaths() == []
    O.decref(a2)
    assert _deaths() == ["shared"]


def test_a_failed_delete_moves_the_key_c_9_08() -> None:
    from refmodel import objects as O
    _fresh_heap()
    rt = Runtime()
    Probe = RefClass("Probe")
    probe = RefObject(Probe)
    try:
        rt.delattr(probe, "y")
    except AttributeError:
        pass
    second = RefObject(Probe)
    O.incref(second)
    _store(rt, second, "x", "x")
    _store(rt, second, "y", "y")
    O.decref(second)
    assert _deaths() == ["y", "x"]


def test_slots_die_most_derived_first_then_the_dict_c_9_08() -> None:
    from refmodel import objects as O
    _fresh_heap()
    rt = Runtime()
    Slotted = RefClass("Slotted", slots=("p", "q"))
    Derived = RefClass("Derived", (Slotted,), slots=("r", "__dict__"))
    s = RefObject(Derived)
    O.incref(s)
    for name in ("x", "q", "r", "p"):
        _store(rt, s, name, name)
    O.decref(s)
    assert _deaths() == ["r", "p", "q", "x"]


def test_slots_die_sorted_by_name_not_declared_order_c_9_08() -> None:
    """CPython sorts a class's __slots__ when it makes the class (review 2026-11-02, A8-10)."""
    from refmodel import objects as O
    _fresh_heap()
    rt = Runtime()
    Base = RefClass("Base", slots=("zeta", "alpha"))
    Unsorted = RefClass("Unsorted", (Base,), slots=("mid", "beta"))
    u = RefObject(Unsorted)
    O.incref(u)
    for name in ("zeta", "alpha", "mid", "beta"):
        _store(rt, u, name, name)
    O.decref(u)
    assert _deaths() == ["beta", "mid", "alpha", "zeta"]


def test_a_descriptor_is_owned_while_its_get_runs_a8_1() -> None:
    """A lookup holds the descriptor it found while __get__ runs: one whose __get__ deletes it
    from the class is still alive inside __get__, and dies as __get__ fails, before the
    __getattr__ hook runs (review 2026-11-02, A8-1; measured on 3.15.2,
    runtime/tests/object_reentrancy.py, which also covers the hook's own lifetime on the header)."""
    from refmodel import objects as O
    _fresh_heap()
    rt = Runtime()
    seen: dict[str, list[object]] = {}

    def get(d: object, obj: object, cls: object) -> object:
        C.del_attr("x")
        seen["in get, after the delete"] = list(O.HEAP.deaths)
        raise AttributeError("x")

    def hook(obj: object, name: str) -> object:
        seen["in the hook"] = list(O.HEAP.deaths)
        return "from hook"

    C = RefClass("C", attrs={"__getattr__": hook})
    desc = RefObject(make_descriptor_class("Desc", get), tag="desc")
    O.incref(desc)
    C.set_attr("x", desc)
    O.decref(desc)                                  # only the class holds it now
    obj = RefObject(C)
    O.incref(obj)
    assert rt.getattr(obj, "x", Site()) == "from hook"
    assert seen == {"in get, after the delete": [], "in the hook": ["desc"]}


def test_a_getattr_hook_is_called_as_call_attribute_does() -> None:
    """slot_tp_getattr_hook calls a function hook with the object and the name, binds a descriptor
    hook first, and calls any other callable with the name alone (CPython's call_attribute)."""
    from refmodel import objects as O
    _fresh_heap()
    rt = Runtime()
    calls: list[tuple[object, ...]] = []

    def plain(obj: object, name: str) -> object:
        calls.append(("function", name))
        return 1

    def call(self: object, name: str) -> object:
        calls.append(("__call__", name))
        return 2

    def get(d: object, obj: object, cls: object) -> object:
        def bound(name: str) -> object:
            calls.append(("bound", obj is instance_b, name))
            return 3
        return bound

    A = RefClass("A", attrs={"__getattr__": plain})
    hook_c = RefObject(RefClass("Callable", attrs={"__call__": call}))
    B = RefClass("B", attrs={"__getattr__": RefObject(make_descriptor_class("Binder", get))})
    C = RefClass("C", attrs={"__getattr__": hook_c})
    instance_b = RefObject(B)
    O.incref(instance_b)
    got = [rt.getattr(RefObject(A), "x"), rt.getattr(instance_b, "y"), rt.getattr(RefObject(C), "z")]
    assert got == [1, 3, 2], got
    assert calls == [("function", "x"), ("bound", True, "y"), ("__call__", "z")], calls


# An exposed dict under the program's dict operations (step 3a.3): which ones keep it split, so
# that its values die in the class's key order, and which make it ordinary (insertion order).
# A scenario is a list of statements: run as a CPython program after SPLIT_PRELUDE, and through
# the model by _SPLIT_STEPS; "|" marks a checkpoint in both.
SPLIT_PRELUDE = """
class V:
    def __init__(s, n): s.n = n
    def __del__(s): print(s.n)
class C: pass
seed = C(); seed.p = 0; seed.q = 0; seed.r = 0
"""
SPLIT_INSTANCE = "o = C(); o.r = V('r'); o.q = V('q'); o.p = V('p')\nd = vars(o)"
SPLIT_SCENARIOS: dict[str, list[str]] = {
    "exposed": ["del o", "|", "del d"],
    "int key": ["d[1] = V('1')", "del o", "del d"],
    "new str key": ["d['s'] = V('s')", "del o", "del d"],
    "delete and reinsert": ["del d['q']", "|", "d['q'] = V('q2')", "del o", "del d"],
    "popitem": ["del o", "x = d.popitem()", "del x", "|", "del d"],
    "clear, owner alive": ["d.clear()", "|", "d['q'] = V('q2')", "d['p'] = V('p2')", "del o", "|", "del d"],
    "clear, owner dead": ["del o", "d.clear()", "|", "d['q'] = V('q2')", "d['p'] = V('p2')", "del d"],
    "clear after replacement": ["o.__dict__ = {}", "d.clear()", "|", "d['q'] = V('q2')", "d['p'] = V('p2')", "del d", "|",
                                "del o"],
    "copy": ["c = d.copy()", "del o", "del d", "|", "del c"],
}


def split_program(scenario: str) -> str:
    steps = ["print('|')" if s == "|" else s for s in SPLIT_SCENARIOS[scenario]]
    return SPLIT_INSTANCE + "\n" + "\n".join(steps) + "\n"


class _SplitWorld:
    def __init__(self) -> None:
        from refmodel import objects as O
        self.O = O
        _fresh_heap()
        self.rt = Runtime()
        C = RefClass("C")
        seed = RefObject(C)
        O.incref(seed)
        for n in ("p", "q", "r"):
            self.rt.setattr(seed, n, 0)
        self.o = RefObject(C)
        O.incref(self.o)
        for n in ("r", "q", "p"):
            _store(self.rt, self.o, n, n)
        self.d = self.rt.expose_dict(self.o)
        O.incref(self.d)
        self.c: object = None

    def put(self, key: object, tag: str) -> None:
        v = _tagged(self.O.HEAP, tag)
        self.d.store(key, v)
        self.O.decref(v)

    def popitem(self) -> None:
        _, v = self.d.popitem_()
        self.O.decref(v)

    def copy(self) -> None:
        self.c = self.d.copy_()
        self.O.incref(self.c)


_SPLIT_STEPS: dict[str, Callable[[_SplitWorld], object]] = {
    "|": lambda w: w.O.HEAP.deaths.append("|"),
    "del o": lambda w: w.O.decref(w.o),
    "del d": lambda w: w.O.decref(w.d),
    "del c": lambda w: w.O.decref(w.c),
    "d[1] = V('1')": lambda w: w.put(1, "1"),
    "d['s'] = V('s')": lambda w: w.put("s", "s"),
    "d['q'] = V('q2')": lambda w: w.put("q", "q2"),
    "d['p'] = V('p2')": lambda w: w.put("p", "p2"),
    "del d['q']": lambda w: w.d.delete("q"),
    "x = d.popitem()": lambda w: w.popitem(),
    "del x": lambda w: None,
    "d.clear()": lambda w: w.d.clear_(),
    "o.__dict__ = {}": lambda w: w.rt.set_dict(w.o, {}),
    "c = d.copy()": lambda w: w.copy(),
}


def _split_model(scenario: str) -> list[object]:
    w = _SplitWorld()
    for step in SPLIT_SCENARIOS[scenario]:
        _SPLIT_STEPS[step](w)
    return _deaths()


def test_an_exposed_dict_stays_split_as_cpythons() -> None:
    """vars(obj) under dict operations: CPython 3.15.2 (run here) and the model agree on the order
    every value dies in, which says whether the dict was split (the class's key order) or ordinary
    (insertion order) at each point."""
    import subprocess
    import sys
    for scenario in SPLIT_SCENARIOS:
        out = subprocess.run([sys.executable, "-c", SPLIT_PRELUDE + split_program(scenario)],
                             capture_output=True, text=True, check=True)
        got = _split_model(scenario)
        assert got == out.stdout.split(), (scenario, got, out.stdout.split())


def test_a_found_object_is_borrowed_and_never_read_dead_rl_20() -> None:
    """A cache entry names its found object without holding it. Replacing the class attribute
    kills the descriptor while the entry still names it; the class took a new version first, so
    the entry is never valid again and never read."""
    from refmodel import objects as O
    _fresh_heap()
    rt = Runtime()
    Desc = make_descriptor_class("Desc", lambda d, o, c: "described")
    A = RefClass("A")
    desc = RefObject(Desc, tag="desc")
    O.incref(desc)
    A.set_attr("x", desc)
    O.decref(desc)                                  # only the class holds it now
    site = Site()
    obj = RefObject(A)
    O.incref(obj)
    assert rt.getattr(obj, "x", site) == "described"
    assert site.entries and site.entries[0].found is desc
    A.set_attr("x", 5)
    assert _deaths() == ["desc"]                    # dead, while the stale entry still names it
    assert rt.getattr(obj, "x", site) == 5          # the entry's version is gone: never dereferenced


def test_releasing_before_the_version_bump_is_caught_rl_20() -> None:
    """Fault injection: a class mutation that released the old value before taking a new version
    would let a finaliser meet an entry that is still valid and names a dead object."""
    from refmodel import objects as O
    _fresh_heap()
    rt = Runtime()
    Desc = make_descriptor_class("Desc", lambda d, o, c: "described")
    A = RefClass("A")
    desc = RefObject(Desc)
    O.incref(desc)
    A.set_attr("x", desc)
    O.decref(desc)
    site = Site()
    obj = RefObject(A)
    O.incref(obj)
    rt.getattr(obj, "x", site)

    def wrong_set_attr(self: RefClass, name: str, value: object) -> None:
        old = self.attrs.get(name)
        O.incref(value)
        self.attrs[name] = value
        O.decref(old)                               # released first ...
        self.bump()                                 # ... versioned after: wrong
    try:
        wrong_set_attr(A, "x", 5)
    except ModelError as exc:
        assert "valid cache entry" in str(exc)
    else:
        raise AssertionError("a valid entry naming a dead object went unnoticed")


BASE_EXCEPTION_FIELDS = ("__dict__", "args", "__traceback__", "__cause__", "__context__")   # BaseException_clear


def test_a_builtin_bases_fields_die_after_the_slots_in_its_clear_order() -> None:
    """An exception's args, cause and context are C fields of BaseException: never in its
    __dict__, released by BaseException_clear after the subclass's __slots__, the dict first.
    Measured on 3.15.2 (review 2026-11-03, A10-3): slot, dict value, args, cause, context."""
    from refmodel import objects as O
    _fresh_heap()
    rt = Runtime()
    base = RefClass("BaseException", native=BASE_EXCEPTION_FIELDS)
    E = RefClass("E", (RefClass("Exception", (base,)),), slots=("s",))
    e = RefObject(E)
    O.incref(e)
    for name, tag in (("args", "arg"), ("s", "slot"), ("x", "dictval"), ("__cause__", "cause"), ("__context__", "context")):
        _store(rt, e, name, tag)
    assert list(rt.expose_dict(e)) == ["x"]
    O.decref(e)
    assert _deaths() == ["slot", "dictval", "arg", "cause", "context"]
    # AttributeError_clear: obj and name, then BaseException_clear
    attribute_error = RefClass("AttributeError", (base,), native=("obj", "name", *BASE_EXCEPTION_FIELDS))
    a = RefObject(attribute_error)
    O.incref(a)
    for name in ("args", "x", "name", "obj"):
        _store(rt, a, name, name)
    O.decref(a)
    assert _deaths() == ["obj", "name", "x", "args"]
    # the solid base decides: a mixin first keeps the exception's layout
    mixed = RefObject(RefClass("Mixed", (RefClass("Mixin"), RefClass("Exception2", (base,)))))
    O.incref(mixed)
    for name in ("args", "x"):
        _store(rt, mixed, name, name)
    O.decref(mixed)
    assert _deaths() == ["x", "args"]


def test_a_dict_subclass_instance_is_a_dict_released_last() -> None:
    """An instance of a dict subclass holds the dict's entries itself, beside its slots and its
    instance dict, and dies as subtype_dealloc then dict_dealloc release it: the slots, the instance
    dict, then the entries in order, each key before its value (decision 2026-11-03; measured on
    3.15.2: slot, attribute, value, key; case C-3-34)."""
    from refmodel import objects as O
    _fresh_heap()
    rt = Runtime()
    builtin_dict = RefClass("dict", native=("__dict__", "__payload__"))
    Slotted = RefClass("Slotted", (builtin_dict,), slots=("s", "__dict__"))
    d = RefObject(Slotted)
    O.incref(d)
    assert d.payload is not None
    value, key = _tagged(O.HEAP, "value"), _tagged(O.HEAP, "key")
    d.payload.put("k", value)
    d.payload.put(key, 1)
    O.decref(value)                                 # the caller's temporaries end
    O.decref(key)
    _store(rt, d, "s", "slot")
    _store(rt, d, "attr", "attribute")
    assert list(rt.expose_dict(d)) == ["attr"]      # the entries are not the instance's attributes
    O.decref(d)
    assert _deaths() == ["slot", "attribute", "value", "key"]


def test_a_store_that_fails_takes_no_count() -> None:
    """d[k] = v whose key comparison raises leaves v's count as it was: insertdict releases the
    value it was given before the error propagates (review 2026-11-03, A10-5)."""
    from refmodel import objects as O
    _fresh_heap()

    class Key:
        def __hash__(self) -> int:
            return 1

        def __eq__(self, other: object) -> bool:
            raise ValueError("eq")

    d = O.RefDict()
    first = _tagged(O.HEAP, "first")
    d.store(Key(), first)
    O.decref(first)
    v = _tagged(O.HEAP, "value")
    try:
        d.store(Key(), v)
    except ValueError:
        pass
    else:
        raise AssertionError("the comparison did not raise")
    assert v.refs == 1 and len(d) == 1
    O.decref(v)
    assert _deaths() == ["value"]


def test_slot_descriptors_stand_in_the_class_dict_sorted() -> None:
    """type_new_slots sorts __slots__, and the class dict takes the member descriptors in that order
    (found by the stateful test: a class's attributes are released in its dict's order)."""
    assert [n for n in RefClass("R", slots=("x", "k", "a")).attrs] == ["a", "k", "x"]

    class R:
        __slots__ = ("x", "k", "a")
    assert [n for n in vars(R) if n in ("x", "k", "a")] == ["a", "k", "x"]


def test_a_finaliser_runs_once_whoever_runs_it_first() -> None:
    """PEP 442: the collector, or at exit the walk that stands for it (RL-281), runs a finaliser on
    a live object; its death then does not run it again. A lone death still runs it."""
    from refmodel import objects as O
    _fresh_heap()
    ran: list[str] = []
    C = RefClass("C", attrs={"__del__": lambda self: ran.append(self.tag)})
    collected, lone = RefObject(C, tag="collected"), RefObject(C, tag="lone")
    O.incref(collected)
    O.incref(lone)
    collected.finalize()
    collected.finalize()
    assert ran == ["collected"]
    alive = [collected.alive]
    O.decref(collected)
    alive.append(collected.alive)
    assert ran == ["collected"] and alive == [True, False]
    O.decref(lone)
    assert ran == ["collected", "lone"] and not lone.alive


def test_a_class_call_d_49_covers_is_not_compared_question_88() -> None:
    """D-49 (Question 88): `__init__` set on a class that the runtime class's metaclass-given MRO lists without reaching it by
    `__bases__` leaves CPython's slots as they were while the model finds the method by name, so the oracle compares that
    class's calls no more, until the class is made again. Before the write its calls are compared and agree."""
    from refmodel.oracle import RUNTIME_CLASS, World
    w = World(cycles=True, buffers=True, modules=True, namespaces=True)
    try:
        w.apply(("recreate_class", 5))                     # R5: mro() gives [R5, B, A], neither a base
        w.apply(("construct", RUNTIME_CLASS, (54, 97)))    # compared: TypeError on both sides (no __init__ anywhere)
        assert RUNTIME_CLASS not in w.d49
        w.apply(("install_init", 1, "init"))               # B.__init__: seen by name, not by CPython's slot
        assert RUNTIME_CLASS in w.d49
        w.apply(("construct", RUNTIME_CLASS, (54, 97)))    # D-49's: neither side calls
        w.apply(("install_init", 0, "init"))               # A is a base of B: B's own slots are updated, R5's are not
        assert RUNTIME_CLASS in w.d49
        w.apply(("recreate_class", 5))                     # made again: its slots from its MRO as it is now
        assert RUNTIME_CLASS not in w.d49
    finally:
        w.close()


def test_a_methods_call_reads_nothing_of_its_object_seed_99991() -> None:
    """Seed 99991: a ring that gives B's shared keys the order x, cv; a method installed on B; then on another instance of B
    `del o.__dict__`, a call of that method and two stores in the order cv, x, whose values die as the object's next dict
    holds them. CPython's side of the call once read `revival` and `tag` of its object to name it (`_norm`), a plain read that
    gives an object whose dict was deleted an ordinary dict, where the model's side read nothing: the values died in the order
    stored under CPython and in the keys' order in the model. The oracle names the program's objects before reading them,
    and the two sides agree; a plain read on both sides still gives the ordinary dict (CPython's own rule, the model's
    _settle)."""
    from refmodel.oracle import World
    probe = ("cv", ("T", "t19"), "x", ("T", "t20"))
    ring = ("ring", (1,), "x", "cv", (("T", "t1"),), (None,), "w", None)
    for then, deaths in (("call", ["t20", "t19"]), ("get", ["t19", "t20"])):
        w = World(cycles=True, buffers=True, modules=True, namespaces=True)
        try:
            w.apply(ring)
            w.apply(("install_method", 1, "y"))
            w.apply(("del_dict", 3, then, "y", 56, probe))     # raises Mismatch if the two sides differ
            assert w.last_deaths == deaths, (then, w.last_deaths)
        finally:
            w.close()


def test_a_metaclass_mro_is_what_lookups_walk() -> None:
    """mro_internal (RL-314): a replaced MRO decides lookups from then on, under a new version, so
    a cache entry of the old order cannot match."""
    _fresh_heap()
    O1 = RefClass("O1", attrs={"x": "O1"})
    O2 = RefClass("O2", attrs={"x": "O2"})
    T = RefClass("T", (O1, O2))
    found = T.lookup("x")
    assert found is not None and found[0] == "O1"
    before = T.version
    T.set_mro([T, O2, O1, *O1.mro[1:]])
    found = T.lookup("x")
    assert found is not None and found[0] == "O2" and T.version != before


def test_a_view_of_a_class_dict_changes_no_death() -> None:
    """The dict behind `C.__dict__.items()` follows the class, in its order, and holds a second
    count that is always dropped first: with or without it a value dies at the same moment, and a
    finaliser reads the class as already changed."""
    from refmodel import objects as O

    def story(with_view: bool) -> list[object]:
        _fresh_heap()
        log: list[object] = []
        K = RefClass("K", attrs={"a": 1})
        V = RefClass("V", attrs={"__del__": lambda self: log.append((self.tag, "dies", sorted(K.attrs)))})
        if with_view:
            assert K.class_dict() == {"a": 1}
        for name in ("x", "y"):
            v = RefObject(V, tag=name)
            O.incref(v)
            K.set_attr(name, v)
            O.decref(v)
            log.append(("set", name))
        K.set_attr("x", 2)
        log.append("replaced x")
        K.del_attr("y")
        log.append("deleted y")
        z = RefObject(V, tag="z")
        O.incref(z)
        K.set_attr("z", z)
        O.decref(z)
        K.dispose()
        log.append("disposed")
        if with_view:
            assert K.dict_view is None
        return log

    assert story(True) == story(False)
    _fresh_heap()
    K = RefClass("K", attrs={"a": 1, "b": 2})
    view = K.class_dict()
    K.del_attr("a")
    K.set_attr("c", 3)
    K.set_attr("a", 4)
    K.set_attr("b", 5)
    assert list(view.items()) == list(K.attrs.items()) == [("b", 5), ("c", 3), ("a", 4)]


def test_a_finaliser_that_keeps_its_object_leaves_it_whole() -> None:
    """Spec section 9, C-9-04: the object lives on with its weak references and its fields, its finaliser
    spent; the second release runs no finaliser, and clears the references before the fields go."""
    from refmodel import objects as O
    _fresh_heap()
    log: list[str] = []
    kept: list[RefObject] = []

    def keep(self: RefObject) -> None:
        log.append("finaliser")
        O.incref(self)
        kept.append(self)

    C = RefClass("C", slots=("v", "__weakref__"), attrs={"__del__": keep})
    V = RefClass("V")
    o, value = RefObject(C), RefObject(V, tag="value")
    O.incref(o)
    O.incref(value)
    Runtime().setattr(o, "v", value)
    O.decref(value)
    plain = O.weak_ref(o)
    with_callback = O.weak_ref(o, lambda w: log.append(f"callback, dead={w() is None}"))
    O.decref(o)
    seen = (o.alive, plain() is o, with_callback() is o, list(log), list(kept), list(O.HEAP.deaths))
    assert seen == (True, True, True, ["finaliser"], [o], [])
    log.clear()
    O.decref(kept.pop())
    assert (o.alive, plain(), with_callback(), log, O.HEAP.deaths) == (False, None, None, ["callback, dead=True"], ["value"])


def test_a_list_of_weak_references_is_in_cpythons_order() -> None:
    """The basic reference is shared and first; the others come newest first, and their callbacks in that
    order; one that dies before its target leaves the list and is never called; a class has room for
    weak references as it has for a dict, unless __slots__ leaves it out."""
    from refmodel import objects as O
    _fresh_heap()
    log: list[str] = []
    C = RefClass("C")
    o = RefObject(C)
    O.incref(o)

    def named(n: str) -> Callable[[object], None]:
        return lambda w: log.append(n)

    first, second, gone = O.weak_ref(o, named("first")), O.weak_ref(o, named("second")), O.weak_ref(o, named("gone"))
    basic = O.weak_ref(o)
    assert O.weak_ref(o) is basic and basic.refs == 2 and o.weakrefs == [basic, gone, second, first]
    O.decref(gone)
    assert list(o.weakrefs) == [basic, second, first]
    O.decref(o)
    assert (log, basic(), first(), o.weakrefs) == (["second", "first"], None, None, [])
    S = RefClass("S", slots=("x",))
    W = RefClass("W", (S,), slots=("__weakref__",))
    try:
        O.weak_ref(RefObject(S))
    except TypeError:
        pass
    else:
        raise AssertionError("a class with __slots__ and no __weakref__ has no room for one")
    w = RefObject(W)
    O.incref(w)
    assert O.weak_ref(w)() is w


# ---- the cycle collector (step 3c): refmodel/collector.py against CPython's ---------------------------------------

def _cpython_cycle(resurrect: bool) -> tuple[list[str], int]:
    """C-9-07's shape on CPython, with its collector off but for the one collection asked."""
    events: list[str] = []
    keep: list[object] = []
    refs: list[weakref.ref[object]] = []

    class Node:
        def __del__(self) -> None:
            events.append(f"del plain={refs[0]() is None} callback={refs[1]() is None}")
            if resurrect:
                keep.append(self)

    was = gc.isenabled()
    gc.disable()
    try:
        gc.collect()
        n = Node()
        n.me = n  # type: ignore[attr-defined]
        refs.append(weakref.ref(n))
        refs.append(weakref.ref(n, lambda _: events.append("callback")))
        del n
        found = gc.collect()
        events.append(f"after plain={refs[0]() is None} callback={refs[1]() is None} kept={len(keep)}")
        keep.clear()
        gc.collect()
        events.append(f"released plain={refs[0]() is None}")
    finally:
        if was:
            gc.enable()
    return events, found


def _model_cycle(resurrect: bool) -> tuple[list[str], int]:
    from refmodel import collector
    from refmodel import objects as O
    from refmodel.objects import weak_ref

    saved = O.HEAP
    heap = O.HEAP = O.Heap()
    try:
        events: list[str] = []
        keep: list[RefObject] = []
        refs: list[O.RefWeak] = []

        def fin(obj: RefObject) -> None:
            events.append(f"del plain={refs[0]() is None} callback={refs[1]() is None}")
            if resurrect:
                incref(obj)
                keep.append(obj)

        rt = Runtime()
        node = RefClass("Node", attrs={"__del__": fin}, heap=heap)
        n = RefObject(node)
        incref(n)
        rt.setattr(n, "me", n)
        refs.append(weak_ref(n))
        refs.append(weak_ref(n, lambda _: events.append("callback")))
        decref(n)
        found = collector.collect(heap)
        events.append(f"after plain={refs[0]() is None} callback={refs[1]() is None} kept={len(keep)}")
        for obj in reversed(keep):
            decref(obj)
        keep.clear()
        collector.collect(heap)
        events.append(f"released plain={refs[0]() is None}")
        return events, found
    finally:
        O.HEAP = saved


def test_the_cyclic_sequence_is_cpythons_c_9_07() -> None:
    """C-9-01, C-9-02, C-9-07 in the model: the callback before the finaliser, a weak reference without a callback
    alive inside it and through a resurrection, and the number a collection finds, as CPython 3.15.2 gives them."""
    for resurrect in (False, True):
        assert _model_cycle(resurrect) == _cpython_cycle(resurrect), resurrect


def test_every_collection_is_a_full_one() -> None:
    """The author's decision of 2026-11-14: no generations. `gc.collect(0)` finds a group that has been through
    collections before it was let go, where CPython's young collection leaves it to an older one; what something
    outside holds lives, what it holds lives too; a group cut off finds its way into the buffer by the release that cut
    it off, and an object the buffer had and that died is not taken."""
    from refmodel import collector
    from refmodel import objects as O

    saved = O.HEAP
    heap = O.HEAP = O.Heap()
    try:
        rt = Runtime()
        K = RefClass("R", heap=heap)
        old, young = RefObject(K, tag="old"), RefObject(K, tag="young")
        held = RefObject(K, tag="held")
        for o in (old, young, held):
            incref(o)
        rt.setattr(old, "peer", old)             # a cycle that lives through collections
        rt.setattr(held, "peer", held)
        holder = RefObject(K)
        incref(holder)
        rt.setattr(holder, "held", held)          # a cycle something outside holds
        decref(held)
        for generation in (0, 1, 2):
            assert collector.collect(heap, generation) == 0
        assert heap.gc.count() == (0, 0, 0)
        rt.setattr(young, "peer", young)
        decref(old)
        decref(young)
        assert heap.gc.count() == (2, 0, 0) and heap.deaths == []
        assert collector.collect(heap, 0) == 2 and sorted(heap.deaths) == ["old", "young"]
        assert rt.getattr(holder, "held", O.Site()) is held and held.alive
        heap.deaths.clear()
        gone = RefObject(K, tag="gone")
        incref(gone)
        incref(gone)
        decref(gone)                              # a candidate
        decref(gone)                              # and dead: it leaves the buffer, and its class, let go of, is one
        assert heap.deaths == ["gone"] and list(heap.gc.candidates.values()) == [K]
        assert (heap.gc.collections, heap.gc.collected) == (4, 2)
    finally:
        O.HEAP = saved


def _cpython_revived_into_a_cycle() -> list[object]:
    events: list[object] = []

    class Node:
        def __del__(self) -> None:
            events.append("del")
            self.me = self                        # a cycle of its own, which nothing outside holds

    was = gc.isenabled()
    gc.disable()
    try:
        gc.collect()
        n = Node()
        ref = weakref.ref(n)
        del n
        events.append(("alive", ref() is not None))
        events.append(("found", gc.collect()))
        events.append(("alive", ref() is not None))
    finally:
        if was:
            gc.enable()
    return events


def _model_revived_into_a_cycle() -> list[object]:
    from refmodel import collector
    from refmodel import objects as O
    from refmodel.objects import weak_ref

    saved = O.HEAP
    heap = O.HEAP = O.Heap()
    try:
        events: list[object] = []
        rt = Runtime()

        def fin(obj: RefObject) -> None:
            events.append("del")
            rt.setattr(obj, "me", obj)

        node = RefClass("Node", attrs={"__del__": fin}, heap=heap)
        n = RefObject(node)
        incref(n)
        ref = weak_ref(n)
        decref(n)
        events.append(("alive", ref() is not None))
        events.append(("found", collector.collect(heap)))
        events.append(("alive", ref() is not None))
        return events
    finally:
        O.HEAP = saved


def test_an_object_revived_into_a_cycle_of_its_own_is_a_candidate() -> None:
    """A finaliser that runs at a release to nought and stores the object in itself: the object lives on in a cycle
    nothing outside holds, and the release of the finaliser's own count is what makes it a candidate, so the next
    collection finds it (its finaliser is spent). The selftest's worlds do not make this one; CPython 3.15.2 gives it."""
    assert _model_revived_into_a_cycle() == _cpython_revived_into_a_cycle()


def test_a_collection_is_scheduled_by_the_buffer_and_runs_at_a_look() -> None:
    """The author's decisions of 2026-11-14: a collection is scheduled when the candidates are more than the first
    threshold and more than a quarter of what was tracked after the last collection, and runs at the next look; making
    objects schedules nothing; a disabled collector and a threshold of 0 schedule none."""
    from refmodel import collector
    from refmodel import objects as O

    saved = O.HEAP
    heap = O.HEAP = O.Heap()
    try:
        K = RefClass("K", heap=heap)

        def scheduled() -> bool:
            return heap.gc.scheduled

        def held_twice() -> RefObject:
            o = RefObject(K)
            incref(o)
            incref(o)
            return o

        made = [held_twice() for _ in range(2001)]
        assert not scheduled()                      # 2001 new objects: nothing
        for o in made[:2000]:
            decref(o)
        assert not scheduled() and heap.gc.count() == (2000, 0, 0)
        decref(made[2000])
        assert scheduled()                          # the 2001st candidate, with nothing tracked after a collection before
        assert collector.look(heap) == 0 and not scheduled() and heap.gc.count() == (0, 0, 0)
        assert heap.gc.alive_after == 2002          # the objects and their class
        more = [held_twice() for _ in range(8000)]
        collector.collect(heap)
        assert heap.gc.alive_after == 10002
        for o in more[:2001]:
            decref(o)
        assert not scheduled()                      # more than the threshold, but not a quarter of the 10002 tracked
        for o in more[2001:2501]:
            decref(o)
        assert scheduled()                          # 2501: a quarter passed
        collector.look(heap)
        heap.gc.enabled = False
        for o in more[2501:5503]:
            decref(o)
        assert not scheduled()                      # disabled: nothing scheduled
        heap.gc.enabled, heap.gc.thresholds[0] = True, 0
        decref(more[5503])
        assert not scheduled()                      # threshold 0: automatic collection off
    finally:
        O.HEAP = saved


def test_a_base_that_keeps_its_own_weak_references_clears_them_after_the_dict() -> None:
    """C-3-63: a subclass of set dies with its finaliser, its slots, its dict, then set_dealloc's weak references and its elements
    (set keeps its own weak reference list); a subclass of list clears the weak references before the slots (subtype_dealloc).
    The model's order against CPython's, measured with a callback and tags."""
    from refmodel import objects as O
    from refmodel.objects import weak_ref

    def cpython(base: type) -> list[str]:
        log: list[str] = []

        class Tag:
            def __init__(self, n: str) -> None:
                self.n = n

            def __del__(self) -> None:
                log.append(self.n)

        K = type("K", (base,), {"__slots__": ("slot", "__dict__", "__weakref__") if base is list else ("slot", "__dict__")})
        o = K([Tag("element")])
        o.slot = Tag("slot")
        o.attr = Tag("dict")
        r = weakref.ref(o, lambda _: log.append("callback"))
        del o
        assert r() is None
        return log

    def model(base_weaklist: bool) -> list[str]:
        saved = O.HEAP
        heap = O.HEAP = O.Heap()
        try:
            rt = Runtime()
            tracked = RefClass("Tag", heap=heap)
            K = RefClass("K", slots=("slot", "__dict__", "__weakref__"), native=("__dict__", "__payload__"), base_weaklist=base_weaklist, heap=heap)
            o = RefObject(K)
            incref(o)
            element = RefObject(tracked, tag="element")
            incref(element)
            assert o.payload is not None
            o.payload.put(element, None)
            decref(element)
            for name, tag in (("slot", "slot"), ("attr", "dict")):
                v = RefObject(tracked, tag=tag)
                incref(v)
                rt.setattr(o, name, v)
                decref(v)
            w = weak_ref(o, lambda _: heap.deaths.append("callback"))
            decref(o)
            assert w() is None
            return list(heap.deaths)
        finally:
            O.HEAP = saved

    assert model(True) == cpython(set)
    assert model(False) == cpython(list)


def test_one_base_inherits_the_whole_diamond_order() -> None:
    """Each step after the merge prepends a class and keeps the base's tuple intact."""
    from refmodel.objects import Heap

    heap = Heap()
    root = RefClass("Root", heap=heap)
    left = RefClass("Left", (root,), heap=heap)
    right = RefClass("Right", (root,), heap=heap)
    base = RefClass("Both", (left, right), heap=heap)
    expected: tuple[RefClass, ...] = (base, left, right, root)
    assert base.mro == expected
    for i in range(12):
        order = base.mro
        child = RefClass(f"Child{i}", (base,), heap=heap)
        expected = (child, *expected)
        assert child.mro == expected
        assert base.mro is order
        base = child


def test_a_class_keeps_one_mro_and_one_bases_object_until_its_bases_are_assigned() -> None:
    """tp_mro and tp_bases are objects: each read gives the same one. `__bases__` is the tuple the class was made with, or
    the one assigned to it; assigning the bases makes the class and every subclass a new MRO tuple, equal to the old one.
    The model's identities against CPython's."""
    from refmodel import objects as O

    A = type("A", (), {})
    given = (A,)
    B = type("B", given, {})
    C = type("C", (B,), {})
    reads = (A.__mro__ is A.__mro__, B.__bases__ is given, B.__mro__ is B.__mro__)
    old_b, old_c, old_a = B.__mro__, C.__mro__, A.__mro__
    assigned = (A,)
    B.__bases__ = assigned
    after = (B.__bases__ is assigned, B.__mro__ is old_b, B.__mro__ == old_b, C.__mro__ is old_c, C.__mro__ == old_c, A.__mro__ is old_a)
    assert reads == (True, True, True) and after == (True, False, True, False, True, True)

    saved = O.HEAP
    heap = O.HEAP = O.Heap()
    try:
        a = RefClass("A", heap=heap)
        made = (a,)
        b = RefClass("B", made, heap=heap)
        c = RefClass("C", (b,), heap=heap)
        model_reads = (a.mro is a.mro, b.bases is made, b.mro is b.mro)
        mb, mc, ma = b.mro, c.mro, a.mro
        put = (a,)
        b.reassign_bases(put)
        model_after = (b.bases is put, b.mro is mb, b.mro == mb, c.mro is mc, c.mro == mc, a.mro is ma)
        assert (model_reads, model_after) == (reads, after), (model_reads, model_after)
    finally:
        O.HEAP = saved


def test_assigning_a_class_its_bases_lets_go_of_the_old_mros() -> None:
    """RL-1042: an MRO holds its classes, and a new one replaces it (Py_XSETREF of tp_mro), so assigning a class the bases it
    has, as typing's NamedTuple does, leaves the count of a class in its MRO and its subclass's as it was: the old tuples die
    and the new ones hold it. The model's count against CPython's."""
    from refmodel import objects as O

    A = type("A", (), {})
    B = type("B", (A,), {})
    C = type("C", (B,), {})
    before = sys.getrefcount(A)
    B.__bases__ = B.__bases__
    cpython = sys.getrefcount(A) - before
    assert C.__mro__ == (C, B, A, object)            # the subclass's MRO, made again, holds A too

    saved = O.HEAP
    heap = O.HEAP = O.Heap()
    try:
        a = RefClass("A", heap=heap)
        b = RefClass("B", (a,), heap=heap)
        c = RefClass("C", (b,), heap=heap)
        held = (a.refs, b.refs)
        b.reassign_bases(b.bases)
        assert (a.refs - held[0], b.refs - held[1]) == (cpython, 0) == (0, 0), (a.refs - held[0], b.refs - held[1], cpython)
        assert c.mro == (c, b, a)
    finally:
        O.HEAP = saved


def test_assigning_the_bases_a_class_has_moves_it_last_among_the_subclasses() -> None:
    """typing's NamedTuple assigns each class it makes the bases it has (type_set_bases): the MROs come out as they were,
    the class is last among each base's subclasses, and it and its subclasses get new versions (a cached lookup misses).
    The model's subclass lists against CPython's __subclasses__()."""
    from refmodel import objects as O

    A = type("A", (), {})
    B = type("B", (A,), {})
    C = type("C", (A,), {})
    D = type("D", (B,), {})
    E = type("E", (C,), {})
    mros = [k.__mro__ for k in (A, B, C, D, E)]
    B.__bases__ = (A,)
    C.__bases__ = C.__bases__
    def subclasses(x: type) -> list[str]:
        found: list[type] = x.__subclasses__()
        return [k.__name__ for k in found]

    expected = [subclasses(x) for x in (A, B, C)]
    assert [k.__mro__ for k in (A, B, C, D, E)] == mros

    saved = O.HEAP
    heap = O.HEAP = O.Heap()
    try:
        a = RefClass("A", heap=heap)
        b = RefClass("B", (a,), heap=heap)
        c = RefClass("C", (a,), heap=heap)
        d = RefClass("D", (b,), heap=heap)
        e = RefClass("E", (c,), heap=heap)
        before = {k.name: k.version for k in (a, b, c, d, e)}
        model_mros = [k.mro for k in (a, b, c, d, e)]
        b.reassign_bases((a,))
        c.reassign_bases(c.bases)
        assert [[k.name for k in x.subclasses] for x in (a, b, c)] == expected
        assert [k.mro for k in (a, b, c, d, e)] == model_mros
        assert {n for n, v in before.items() if {k.name: k.version for k in (a, b, c, d, e)}[n] != v} == {"B", "C", "D", "E"}
        try:
            d.reassign_bases((a,))
        except O.ModelError:
            pass
        else:
            raise AssertionError("other bases are not modelled")
    finally:
        O.HEAP = saved


def test_an_object_given_a_class_of_its_layout_keeps_its_fields_and_misses_the_cache() -> None:
    """annotationlib's transmogrify makes each _Stringifier a ForwardRef (`obj.__class__ = ForwardRef`, two classes of one
    __slots__): the slots keep their values, a method is the new class's, and a site that cached the old class's entry
    misses. The model against CPython; a class with an instance dict is not modelled."""
    from refmodel import objects as O
    from refmodel.objects import Site

    slots = ("first", "__weakref__", "second")

    def method(name: str) -> Callable[[object], str]:
        return lambda self: name

    A = type("A", (), {"__slots__": slots, "kind": method("A")})
    B = type("B", (), {"__slots__": slots, "kind": method("B")})
    o = A()
    o.first = 1
    seen = [o.kind()]
    before = (sys.getrefcount(A), sys.getrefcount(B))
    o.__class__ = B
    counts = (sys.getrefcount(A) - before[0], sys.getrefcount(B) - before[1])   # the instance holds its class (RL-1042)
    seen += [o.kind(), o.first]
    try:
        seen.append(o.second)
    except AttributeError:
        seen.append("unset")

    saved = O.HEAP
    heap = O.HEAP = O.Heap()
    try:
        rt = Runtime()
        fa, fb = RefClass("fa", heap=heap), RefClass("fb", heap=heap)
        a = RefClass("A", slots=slots, attrs={"kind": fa}, heap=heap)
        b = RefClass("B", slots=slots, attrs={"kind": fb}, heap=heap)
        m = RefObject(a)
        incref(m)
        rt.setattr(m, "first", 1)
        site = Site(heap)
        got: list[object] = ["A" if rt.getattr(m, "kind", site) is fa else "?"]
        held = (a.refs, b.refs)
        m.set_class(b)
        assert (a.refs - held[0], b.refs - held[1]) == counts == (-1, 1), (a.refs - held[0], b.refs - held[1], counts)
        got += ["B" if rt.getattr(m, "kind", site) is fb else "?", rt.getattr(m, "first")]
        try:
            rt.getattr(m, "second")
        except AttributeError:
            got.append("unset")
        assert got == seen and site.hits == 0 and site.misses == 2
        try:
            m.set_class(RefClass("C", heap=heap))
        except O.ModelError:
            pass
        else:
            raise AssertionError("an object of another layout is not modelled")
    finally:
        O.HEAP = saved


def test_the_state_of_a_built_in_type_has_no_name() -> None:
    """RL-507 (the author's decision of 2026-11-20; case C-3-76): what a built-in type keeps for its own work has no name.
    A class that derives from it uses the name for itself, as an attribute, a slot or a property, and the type's own
    reads and stores go to its field and through no hook. The model against CPython's enumerate, whose count is the
    field."""
    from refmodel import objects as O

    class Page(enumerate[str]):
        def __init__(self, rows: list[str], start: int = 0) -> None:
            self._count = len(rows)

    page = Page(["a", "b"], 1)
    seen: list[object] = [hasattr(enumerate("a"), "_count"), "_count" in vars(enumerate), sorted(vars(page)), page._count, next(page), page._count]
    del page._count
    seen += [sorted(vars(page)), next(page)]

    saved = O.HEAP
    heap = O.HEAP = O.Heap()
    try:
        rt = Runtime()
        asked: list[str] = []

        def missing(obj: RefObject, name: str) -> object:
            asked.append(name)
            raise AttributeError(name)

        E = RefClass("enumerate", slots=("_count", "_it"), hidden=("_count", "_it"), heap=heap)
        P = RefClass("Page", (E,), attrs={"__getattr__": missing}, heap=heap)
        assert E.lookup("_count") is None and E.slot_fields == () and E.hidden_fields == ("_count", "_it") and not E.has_dict
        plain, p = RefObject(E), RefObject(P)
        incref(plain)
        incref(p)
        rt.state_set(plain, "_count", 0)
        rt.state_set(p, "_count", 1)                       # enumerate's own store, when the object is made
        try:
            rt.getattr(plain, "_count")
            raise AssertionError("a field has no name")
        except AttributeError:
            pass
        try:
            rt.setattr(plain, "_count", 5)                 # and an enumerate has no __dict__ to take one
            raise AssertionError("a field has no name")
        except AttributeError:
            pass
        assert rt.state_get(plain, "_count") == 0

        def step(obj: RefObject) -> int:                   # enum_next: the count it stands at, and one more kept
            at = rt.state_get(obj, "_count")
            rt.state_set(obj, "_count", at + 1)
            return int(at)

        got: list[object] = [False, E.lookup("_count") is not None]
        rt.setattr(p, "_count", 2)                         # the program's: self._count = len(rows)
        got += [sorted(rt.expose_dict(p)), rt.getattr(p, "_count"), (step(p), "a"), rt.getattr(p, "_count")]
        rt.delattr(p, "_count")
        got += [sorted(rt.expose_dict(p)), (step(p), "b")]
        assert got == seen, (got, seen)
        assert asked == []                                 # the type's own reads asked nothing of the class
        try:
            rt.getattr(p, "_count")
        except AttributeError:
            pass
        assert asked == ["_count"] and rt.state_get(p, "_count") == 3

        # a slot and a kept attribute of a deriving class under the name: cells of their own (the shape of trio's _IdRef)
        R = RefClass("ref", slots=("_hash",), hidden=("_hash",), heap=heap)
        IR = RefClass("IdRef", (R,), slots=("_hash",), heap=heap)
        K = RefClass("Kept", (R,), promoted=("_hash",), heap=heap)
        for cls in (IR, K):
            o = RefObject(cls)
            incref(o)
            rt.state_set(o, "_hash", 7)
            rt.setattr(o, "_hash", 1000)
            assert (rt.getattr(o, "_hash"), rt.state_get(o, "_hash")) == (1000, 7)
            rt.delattr(o, "_hash")
            assert rt.state_get(o, "_hash") == 7
            rt.state_del(o, "_hash")
            for again in (rt.state_get, rt.state_del):
                try:
                    again(o, "_hash")
                    raise AssertionError("deleted")
                except AttributeError:
                    pass
            decref(o)
        assert IR.slot_fields == ("_hash",) and IR.hidden_fields == ("_hash",) and K.hidden_fields == ("_hash",)

        # lifetimes: a class with hidden fields lets go of its slots in the order it declares them (the C type's clear
        # function), where a class of the program's sorts its own by name; a store keeps the new value before it lets the
        # old one go
        T = RefClass("T", heap=heap)
        M = RefClass("M", slots=("b", "_a", "c"), hidden=("_a", "c"), heap=heap)
        m = RefObject(M)
        incref(m)
        for name, tag in (("c", "c"), ("b", "b"), ("_a", "a")):
            held = RefObject(T, tag=tag)
            if name in M.hidden:
                rt.state_set(m, name, held)
            else:
                rt.setattr(m, name, held)
        assert [getattr(v, "tag", v) for v in m.traverse()] == ["b", "a", "c", M]   # as the class declares them (its clear
        #                                                                                 function's order), then the type
        rt.state_set(m, "c", RefObject(T, tag="c2"))
        assert heap.deaths == ["c"]
        decref(m)
        assert heap.deaths == ["c", "b", "a", "c2"]
        try:
            RefClass("W", slots=("x",), hidden=("y",), heap=heap)
            raise AssertionError("a hidden field is a slot of the class")
        except ValueError:
            pass
        decref(plain)
        decref(p)
    finally:
        O.HEAP = saved


def test_a_member_cpython_shows_reads_the_types_own_field() -> None:
    """RL-507, the members: partial's func, args and keywords are fields of its struct that the type shows. A program
    reads one by its name; a class that derives from partial and has its own `func`, as a class attribute or a slot,
    shadows the member and leaves the call its field. The model against CPython's functools.partial."""
    import functools

    from refmodel import objects as O

    class Shadowed(functools.partial[int]):
        func = str                                                  # type: ignore[assignment]

    class Slotted(functools.partial[int]):
        __slots__ = ("func",)

    shadowed, slotted, plain = Shadowed(abs, -3), Slotted(abs, -4), functools.partial(abs, -5)
    seen: list[object] = [plain.func is abs, shadowed.func is str, shadowed(), functools.partial.func.__get__(shadowed) is abs]
    try:
        seen.append(("the slot holds", slotted.func))
    except AttributeError:
        seen.append("the slot is empty")
    seen.append(slotted())

    saved = O.HEAP
    heap = O.HEAP = O.Heap()
    try:
        rt = Runtime()
        P = RefClass("partial", slots=("func", "_p_phcount"), hidden=("func", "_p_phcount"), members=("func",), heap=heap)
        S = RefClass("Shadowed", (P,), attrs={"func": "str"}, heap=heap)
        Q = RefClass("Slotted", (P,), slots=("func",), heap=heap)
        assert P.lookup("func") is not None and P.lookup("_p_phcount") is None and P.hidden_fields == ("func", "_p_phcount")
        assert Q.slot_fields == ("func",) and P.slot_fields == ()
        objects = {}
        for cls, value in ((P, -5), (S, -3), (Q, -4)):
            o = objects[cls.name] = RefObject(cls)
            incref(o)
            rt.state_set(o, "func", "abs")                          # partial_new's own stores
            rt.state_set(o, "_p_phcount", value)

        def call(o: RefObject) -> int:                              # partial_call: the struct's fields, whatever the class has
            assert rt.state_get(o, "func") == "abs"
            return int(abs(rt.state_get(o, "_p_phcount")))

        site = Site(heap)
        got: list[object] = [rt.getattr(objects["partial"], "func", site) == "abs", rt.getattr(objects["Shadowed"], "func", site) == "str",
                             call(objects["Shadowed"]), rt.state_get(objects["Shadowed"], "func") == "abs"]
        try:
            got.append(("the slot holds", rt.getattr(objects["Slotted"], "func", site)))
        except AttributeError:
            got.append("the slot is empty")
        got.append(call(objects["Slotted"]))
        assert got == seen, (got, seen)
        hits = site.hits
        assert rt.getattr(objects["partial"], "func", site) == "abs" and site.hits == hits + 1       # the member's read is cached
        # a member is a slot of the type to a program: a store and a delete through it reach the field
        rt.setattr(objects["partial"], "func", "other")
        assert rt.state_get(objects["partial"], "func") == "other" and rt.getattr(objects["partial"], "func", site) == "other"
        rt.delattr(objects["partial"], "func")
        for gone in ("the member", "the field"):
            try:
                if gone == "the member":
                    rt.getattr(objects["partial"], "func", site)
                else:
                    rt.state_get(objects["partial"], "func")
                raise AssertionError("deleted")
            except AttributeError:
                pass
        # the slot of the class that derives is its own cell
        rt.setattr(objects["Slotted"], "func", "mine")
        assert rt.getattr(objects["Slotted"], "func") == "mine" and rt.state_get(objects["Slotted"], "func") == "abs"
        try:
            RefClass("W", slots=("x", "y"), hidden=("x",), members=("y",), heap=heap)
            raise AssertionError("a member is a hidden field")
        except ValueError:
            pass
        # a member under a second name reads its own cell (RL-535), and a read-only one refuses a store and a delete
        A = RefClass("Aliased", (P,), attrs={"saved": P.attrs["func"]}, heap=heap)
        a = RefObject(A)
        incref(a)
        rt.state_set(a, "func", "abs")
        assert rt.getattr(a, "saved", site) == "abs" == rt.getattr(a, "saved", site)
        RO = RefClass("ro", slots=("args",), hidden=("args",), members=("args",), readonly=("args",), heap=heap)
        r = RefObject(RO)
        incref(r)
        rt.state_set(r, "args", (1,))
        for refused in ("a store", "a delete"):
            try:
                if refused == "a store":
                    rt.setattr(r, "args", (2,))
                else:
                    rt.delattr(r, "args")
                raise AssertionError("read-only")
            except AttributeError as e:
                assert str(e) == "readonly attribute"
        assert rt.getattr(r, "args") == (1,)
        decref(a)
        decref(r)
        for o in objects.values():
            decref(o)
    finally:
        O.HEAP = saved


def test_a_slot_declared_again_is_a_second_cell() -> None:
    """RL-541 (C-3-78): a class that declares a slot one of its bases declares makes a second member with a cell of its
    own. The name reads the cell of the member the lookup finds; the base's member reads the base's cell under any name;
    an object lets go of the most derived class's cells first. The model against CPython's own classes."""
    from refmodel import objects as O

    class D:
        __slots__ = ("x",)
        x: object

    class F(D):
        __slots__ = ("x",)
        x: object

    class G(F):
        __slots__ = ("x", "y")
        x: object
        y: object
        base_x = vars(D)["x"]
        middle_x = vars(F)["x"]

    g = G()
    g.x = "G's"
    g.base_x = "D's"
    g.middle_x = "F's"
    seen: list[object] = [g.x, g.base_x, g.middle_x]
    kept = vars(G)["x"]
    type.__delattr__(G, "x")                         # the name now finds F's member
    seen.append(g.x)
    g.x = "stored by the name"
    seen += [g.middle_x, g.base_x, kept.__get__(g)]
    del g.x
    try:
        seen.append(g.x)
    except AttributeError:
        seen.append("F's cell is empty")
    seen += [g.base_x, kept.__get__(g)]

    saved = O.HEAP
    heap = O.HEAP = O.Heap()
    try:
        rt = Runtime()
        MD = RefClass("D", slots=("x",), heap=heap)
        MF = RefClass("F", (MD,), slots=("x",), heap=heap)
        MG = RefClass("G", (MF,), slots=("x", "y"), attrs={"base_x": MD.attrs["x"], "middle_x": MF.attrs["x"]}, heap=heap)
        assert MG.slot_fields == ("x", "y") and MG.shadowed_fields == ((MD, "x"), (MF, "x")) and MF.shadowed_fields == ((MD, "x"),)
        assert MD.shadowed_fields == () and MD.attrs["x"] is not MF.attrs["x"]
        o = RefObject(MG)
        incref(o)
        site = Site(heap)
        rt.setattr(o, "x", "G's")
        rt.setattr(o, "base_x", "D's")
        rt.setattr(o, "middle_x", "F's")
        got: list[object] = [rt.getattr(o, "x", site), rt.getattr(o, "base_x", site), rt.getattr(o, "middle_x", site)]
        hits = site.hits
        assert rt.getattr(o, "x", site) == "G's" and site.hits == hits + 1          # the name's own cell is cached,
        assert rt.getattr(o, "base_x", site) == "D's" and site.hits == hits + 1     # a cell behind it never is
        kept_member = MG.attrs["x"]
        incref(kept_member)
        MG.del_attr("x")
        got.append(rt.getattr(o, "x", site))                                        # F's member, found by the name: F's cell
        assert rt.getattr(o, "x", site) == "F's" and site.hits == hits + 1          # which no entry reads by the name
        rt.setattr(o, "x", "stored by the name")
        cells, key = O._member_cells(o, kept_member)
        got += [rt.getattr(o, "middle_x", site), rt.getattr(o, "base_x", site), cells[key]]
        rt.delattr(o, "x")
        try:
            got.append(rt.getattr(o, "x", site))
        except AttributeError:
            got.append("F's cell is empty")
        got += [rt.getattr(o, "base_x", site), cells[key]]
        assert got == seen, (got, seen)
        decref(o)
    finally:
        O.HEAP = saved

    # what goes first: the most derived class's cells, each class's sorted by name, the base's own cell of a name last
    _fresh_heap()
    rt = Runtime()
    Low = RefClass("Low", slots=("a", "x", "z"))
    High = RefClass("High", (Low,), slots=("m", "x"), attrs={"low_x": Low.attrs["x"]})
    h = RefObject(High)
    O.incref(h)
    for name, tag in (("a", "Low.a"), ("low_x", "Low.x"), ("z", "Low.z"), ("m", "High.m"), ("x", "High.x")):
        _store(rt, h, name, tag)
    assert [getattr(v, "tag", v) for v in h.traverse()] == ["High.m", "High.x", "Low.a", "Low.x", "Low.z", High]
    O.decref(h)
    assert _deaths() == ["High.m", "High.x", "Low.a", "Low.x", "Low.z"]
    # slots whose names were sorted as objects, by a str subclass's own __lt__, stand in the order that sort left them:
    # the members in the class's dict and the release follow it, not the names (RL-588)
    _fresh_heap()
    rt = Runtime()
    Sorted = RefClass("Sorted", slots=("c", "b", "a"), slots_ordered=True)
    assert [n for n in Sorted.attrs if n in ("a", "b", "c")] == ["c", "b", "a"]
    s = RefObject(Sorted)
    O.incref(s)
    for name in ("a", "b", "c"):
        _store(rt, s, name, "Sorted." + name)
    assert [getattr(v, "tag", v) for v in s.traverse()] == ["Sorted.c", "Sorted.b", "Sorted.a", Sorted]
    O.decref(s)
    assert _deaths() == ["Sorted.c", "Sorted.b", "Sorted.a"]
    _fresh_heap()
    rt = Runtime()
    ByName = RefClass("ByName", slots=("c", "b", "a"))
    assert [n for n in ByName.attrs if n in ("a", "b", "c")] == ["a", "b", "c"]
    # a store over a value lets go of that cell's alone
    h = RefObject(High)
    O.incref(h)
    _store(rt, h, "x", "first")
    _store(rt, h, "low_x", "kept")
    _store(rt, h, "x", "second")
    assert _deaths() == ["first"]
    rt.delattr(h, "x")
    assert _deaths() == ["second"]
    O.decref(h)
    assert _deaths() == ["kept"]


def test_a_built_in_types_dealloc_has_its_own_order() -> None:
    """RL-565 and the sweep of what a built-in type lets go of: a type written in C clears its weak references and its dict
    where its dealloc does, and an object of a class that derives from it lets go of that class's slots and of a dict
    the class added before the type's dealloc runs. The model, told each type's order, against CPython's deque (weak
    references, then the items), partial (weak references, the function, the arguments, the keywords, its dict) and
    BytesIO (its dict, then the weak references)."""
    import collections
    import functools
    import io

    from refmodel import objects as O

    def cpython(base: type, slots: tuple[str, ...] | None, make: Callable[[type, Callable[[str], object]], object]) -> list[str]:
        log: list[str] = []

        class Tag:
            def __init__(self, n: str) -> None:
                self.n = n

            def __call__(self) -> None:
                return None

            def __del__(self) -> None:
                log.append(self.n)

        K = type("K", (base,), {} if slots is None else {"__slots__": slots})
        o = make(K, Tag)
        names = ("x",) if slots is None else tuple(sorted(slots))
        for name in names:
            setattr(o, name, Tag("." + name))
        r = weakref.ref(o, lambda _: log.append("weak"))
        del o
        assert r() is None
        return log

    def model(fields: tuple[str, ...], release: tuple[str, ...], own_dict: bool, slots: tuple[str, ...] | None) -> list[str]:
        saved = O.HEAP
        heap = O.HEAP = O.Heap()
        try:
            rt = Runtime()
            tracked = RefClass("Tag", heap=heap)
            base_slots = fields + (("__dict__",) if own_dict else ()) + ("__weakref__",)
            B = RefClass("B", slots=base_slots, hidden=fields, release=release, heap=heap)
            K = RefClass("K", (B,), slots=slots, heap=heap)
            o = RefObject(K)
            incref(o)
            for field in fields:
                v = RefObject(tracked, tag=field)
                incref(v)
                rt.state_set(o, field, v)
                decref(v)
            for name in (("x",) if slots is None else tuple(sorted(slots))):
                v = RefObject(tracked, tag="." + name)
                incref(v)
                rt.setattr(o, name, v)
                decref(v)
            w = O.weak_ref(o, lambda _: heap.deaths.append("weak"))
            decref(o)
            assert w() is None
            return list(heap.deaths)
        finally:
            O.HEAP = saved

    def a_deque(K: type, tag: Callable[[str], object]) -> object:
        return K([tag("items")])

    def a_partial(K: type, tag: Callable[[str], object]) -> object:
        return K(tag("func"), tag("args"), kw=tag("keywords"))

    def a_stream(K: type, tag: Callable[[str], object]) -> object:
        return K(b"ab")

    for slots in (None, ("b", "a")):
        assert model(("items",), ("__weakref__", "items"), False, slots) == cpython(collections.deque, slots, a_deque), slots
        assert (model(("func", "args", "keywords"), ("__weakref__", "func", "args", "keywords", "__dict__"), True, slots)
                == cpython(functools.partial, slots, a_partial)), slots
        assert model((), ("__dict__", "__weakref__"), True, slots) == cpython(io.BytesIO, slots, a_stream), slots
    try:
        RefClass("short", slots=("a", "b"), hidden=("a", "b"), release=("a",))
        raise AssertionError("a dealloc that names one field of two")
    except ValueError:
        pass
    # a dealloc of its own over a base with fields would leave the base's held: refused. The class the C makes by calling
    # type has none, and its objects let go of the base's fields as any class's do (io.UnsupportedOperation leaked its
    # traceback while the runtime gave it one, review A35's saved outputs)
    base = RefClass("BaseException", native=BASE_EXCEPTION_FIELDS)
    try:
        RefClass("OwnDealloc", (base,), release=("__weakref__",))
        raise AssertionError("a dealloc of its own over a base with fields")
    except ValueError:
        pass
    _fresh_heap()
    rt = Runtime()
    made = RefObject(RefClass("UnsupportedOperation", (RefClass("OSError", (base,)), RefClass("ValueError", (base,)))))
    O.incref(made)
    for name in ("args", "__traceback__"):
        _store(rt, made, name, name)
    O.decref(made)
    assert _deaths() == ["args", "__traceback__"]


def test_a_built_in_types_dealloc_that_calls_no_finaliser() -> None:
    """RL-1150, RL-1151 (review G52): bytesio_dealloc and stringio_dealloc call no finaliser, though iobase_finalize is their
    type's. An exact one dies without it, at its last count and inside a finaliser the collection runs; a class that derives
    from it dies by subtype_dealloc, which calls it; the collection's own pass calls it for both. The model, its class told
    so, against CPython's BytesIO and StringIO, the finaliser seen through an instance's `close` (iobase_finalize calls it)."""
    import io

    from refmodel import collector
    from refmodel import objects as O

    def cpython_one(cls: type) -> list[list[str]]:
        log: list[str] = []
        o = cls()
        o.close = lambda: log.append("close")
        del o
        log2: list[str] = []
        o = cls()
        o.close = lambda: log2.append("close")
        o.me = o
        del o
        gc.collect()
        log3: list[str] = []

        class Holder:
            def __del__(self) -> None:
                s = cls()
                s.close = lambda: log3.append("close")
                del s
                log3.append("after")

        h = Holder()
        h.me = h  # type: ignore[attr-defined]
        del h
        gc.collect()
        return [log, log2, log3]

    def cpython(base: type) -> list[list[str]]:
        was = gc.isenabled()
        gc.disable()
        try:
            return [*cpython_one(base), *cpython_one(type("Derived", (base,), {}))]
        finally:
            if was:
                gc.enable()

    def model() -> list[list[str]]:
        saved = O.HEAP
        heap = O.HEAP = O.Heap()
        try:
            rt = Runtime()
            log: list[str] = []
            base = RefClass("Stream", slots=("__dict__", "__weakref__"), release=("__dict__", "__weakref__"), dealloc_finalizes=False,
                            attrs={"__del__": lambda self: log.append("close")}, heap=heap)
            derived = RefClass("Derived", (base,), heap=heap)
            out: list[list[str]] = []
            for cls in (base, derived):
                log.clear()
                o = RefObject(cls)
                incref(o)
                decref(o)
                out.append(list(log))
                log.clear()
                o = RefObject(cls)
                incref(o)
                rt.setattr(o, "me", o)
                decref(o)
                collector.collect(heap)
                out.append(list(log))
                log.clear()

                def holder_del(self: RefObject, cls: RefClass = cls) -> None:
                    s = RefObject(cls)
                    incref(s)
                    decref(s)
                    log.append("after")

                holder_class = RefClass("Holder", attrs={"__del__": holder_del}, heap=heap)
                h = RefObject(holder_class)
                incref(h)
                rt.setattr(h, "me", h)
                decref(h)
                collector.collect(heap)
                out.append(list(log))
            return out
        finally:
            O.HEAP = saved

    want = model()
    assert want == [[], ["close"], ["after"], ["close"], ["close"], ["close", "after"]], want
    for base in (io.BytesIO, io.StringIO):
        assert cpython(base) == want, base
    try:
        RefClass("NoDealloc", dealloc_finalizes=False)
        raise AssertionError("a dealloc that calls no finaliser, on a class with no dealloc of its own")
    except ValueError:
        pass



def test_a_chain_longer_than_the_native_stack() -> None:
    """RL-624: an object dies inside the dealloc of what held it, so a chain of objects is a chain of deallocs on the
    native stack. CPython's _Py_Dealloc looks at the stack (3.14 and later): where its margin is nearly used the object is
    put off, and a dealloc that ends with room again lets everything put off go, the last first. Below that depth the
    order is the nesting's, whatever the length; past it every object still dies once, in the order the two tests of
    _Py_Dealloc give (a margin of less than 2 puts off, one of 4 or more lets go)."""
    from refmodel import objects as O

    def chain(length: int, names: tuple[str, str], room: int | None) -> list[object]:
        """`names`: the slot of the next node and the slot of the node's own value; slots go in the order of their names."""
        heap = _fresh_heap()
        rt = Runtime()
        Node = RefClass("Node", slots=names)
        head: RefObject | None = None
        for i in reversed(range(length)):                # node i holds node i + 1 and a value of its own
            node = RefObject(Node, tag=f"n{i}")
            O.incref(node)
            if head is not None:
                rt.setattr(node, names[0], head)
                O.decref(head)
            _store(rt, node, names[1], f"p{i}")
            head = node
        assert head is not None
        O.HEAP.stack_room = room                         # the stack is short from here on
        O.decref(head)
        assert O.HEAP.dealloc_depth == 0 and heap is O.HEAP
        if room is None or room >= 4:                    # the outermost dealloc ended with room: nothing is left put off
            assert O.HEAP.delete_later == []
        return _deaths()

    nodes, values = [f"n{i}" for i in range(6)], [f"p{i}" for i in range(6)]
    # room for any chain: each node, then what it holds, the next node before its own value or after
    next_first, value_first = ("a_nxt", "b_pay"), ("b_nxt", "a_pay")
    assert chain(6, next_first, None) == nodes + values[::-1]
    assert chain(6, value_first, None) == [x for pair in zip(nodes, values, strict=True) for x in pair]
    assert chain(6, next_first, 100) == nodes + values[::-1]
    # room for four: n3 is put off when n2 lets go of it, and p2 after it; p1 and p0 go where they are; n0's dealloc
    # ends with a margin of 4 and lets go of p2, then of n3, whose own chain puts p5 off
    assert chain(6, next_first, 4) == ["n0", "n1", "n2", "p1", "p0", "p2", "n3", "n4", "n5", "p4", "p3", "p5"]
    # where even the outermost dealloc has no room (a program deep in its own calls), what was put off waits for the
    # first dealloc that ends with room, whatever object that is
    waiting = chain(6, next_first, 3)
    assert waiting == ["n0", "n1", "p0"] and len(O.HEAP.delete_later) == 2, (waiting, O.HEAP.delete_later)
    O.HEAP.stack_room = None
    O.decref(_tagged(O.HEAP, "another"))
    assert _deaths() == ["another", "p1", "n2", "n3", "n4", "n5", "p5", "p4", "p3", "p2"] and O.HEAP.delete_later == []
    for room in (4, 5, 7, 50):
        for order in (next_first, value_first):
            deaths = chain(300, order, room)
            assert sorted(map(str, deaths)) == sorted([f"n{i}" for i in range(300)] + [f"p{i}" for i in range(300)]), (room, order)
            assert [d for d in deaths if str(d).startswith("n")] == [f"n{i}" for i in range(300)], (room, order)   # a node before the one it held


def test_a_class_is_a_counted_object_c_3_12() -> None:
    """C-3-12 and spec section 9 (2026-11-24; D-19 then): a class is held by its creator and by each of its objects, and holds itself through
    its MRO, so it dies in a collection only, once nothing outside holds it. A weak reference to it is cleared there and
    its callback runs before the finalisers of what it held, its base's subclasses forget it, and a class whose dict
    holds an object of its own goes with that object. The same story under CPython."""
    from refmodel import collector
    from refmodel import objects as O

    def real() -> list[object]:
        log: list[object] = []

        class Base:
            pass

        class K(Base):
            pass

        class Fin:
            def __del__(self) -> None:
                log.append(("dies", "held"))

        K.held = Fin()                                       # type: ignore[attr-defined]
        r = weakref.ref(K, lambda w: log.append("K's callback"))
        o = K()
        del K
        gc.collect()
        log.append(("after the class's name", r() is not None))
        del o
        log.append(("after its object", r() is not None))
        gc.collect()
        log.append(("after a collection", r() is None, len(Base.__subclasses__())))

        class Selfish:
            pass

        Selfish.me = Selfish()                              # type: ignore[attr-defined]
        r2 = weakref.ref(Selfish)
        del Selfish
        gc.collect()
        log.append(("a class and its object in its dict", r2() is None))
        return log

    def model() -> list[object]:
        log: list[object] = []
        saved = O.HEAP
        heap = O.HEAP = O.Heap()
        try:
            Base = RefClass("Base", heap=heap)
            K = RefClass("K", (Base,), heap=heap)
            Fin = RefClass("Fin", attrs={"__del__": lambda self: log.append(("dies", "held"))}, heap=heap)
            held = RefObject(Fin)
            incref(held)
            K.set_attr("held", held)
            decref(held)
            r = O.weak_ref(K, lambda w: log.append("K's callback"))
            o = RefObject(K)
            incref(o)
            K.dispose()                                     # del K: its object holds it
            collector.collect(heap)
            log.append(("after the class's name", r() is not None))
            decref(o)
            log.append(("after its object", r() is not None))
            collector.collect(heap)
            log.append(("after a collection", r() is None, len(Base.subclasses)))
            assert not K.alive and not held.alive and Base.alive

            Selfish = RefClass("Selfish", heap=heap)
            me = RefObject(Selfish)
            incref(me)
            Selfish.set_attr("me", me)
            decref(me)
            r2 = O.weak_ref(Selfish)
            Selfish.dispose()
            collector.collect(heap)
            log.append(("a class and its object in its dict", r2() is None))
            assert not me.alive
            return log
        finally:
            O.HEAP = saved

    want = real()
    assert want[-1] == ("a class and its object in its dict", True) and "K's callback" in want, want
    assert model() == want


def test_a_class_dict_outlives_its_class_c_3_82() -> None:
    """C-3-82 (2026-11-24): a mappingproxy of a class's dict holds the dict, not the class, so a class whose dict names
    nothing of it dies in a collection while the dict is held, and the dict is left empty (type_clear's PyDict_Clear);
    what only the dict held dies there. The same story under CPython."""
    from refmodel import collector
    from refmodel import objects as O

    def real() -> list[object]:
        log: list[object] = []

        class Fin:
            def __del__(self) -> None:
                log.append("held dies")

        class Base:
            pass

        class K(Base):
            held = Fin()

        view = K.__dict__
        r = weakref.ref(K)
        del K
        gc.collect()
        log.append(("after a collection", r() is None, "held" in view, len(view)))
        return log

    def model() -> list[object]:
        log: list[object] = []
        saved = O.HEAP
        heap = O.HEAP = O.Heap()
        try:
            Fin = RefClass("Fin", attrs={"__del__": lambda self: log.append("held dies")}, heap=heap)
            Base = RefClass("Base", heap=heap)
            K = RefClass("K", (Base,), heap=heap)
            held = RefObject(Fin)
            incref(held)
            K.set_attr("held", held)
            decref(held)
            view = K.class_dict()
            r = O.weak_ref(K)
            K.dispose()
            collector.collect(heap)
            log.append(("after a collection", r() is None, "held" in view, len(view)))
            assert not K.alive and not held.alive
            return log
        finally:
            O.HEAP = saved

    want = real()
    assert want == ["held dies", ("after a collection", True, False, 0)], want
    assert model() == want


def test_a_metaclass_mro_sees_a_class_with_no_mro_rl_940() -> None:
    """RL-940 (review A44, 2026-11-24): type_ready calls a metaclass's mro() with tp_mro still NULL and adds the class to its
    bases' subclasses only after it. So the hook sees no `__mro__` and a class not yet among the subclasses; a class it
    fails for holds no MRO, and its creator's letting go frees it at once; and the hook may give an order C3 refuses. The
    same story under CPython."""
    from refmodel import objects as O

    def real() -> list[object]:
        log: list[object] = []
        refs: list[weakref.ref[type]] = []

        class Base:
            pass

        class X:
            pass

        class Y:
            pass

        class A(X, Y):
            pass

        class B(Y, X):
            pass

        class M(type):
            def mro(cls) -> list[type]:
                log.append(("hook", cls.__name__, cls.__mro__ is None, cls in Base.__subclasses__()))
                if cls.__name__ == "Bad":
                    refs.append(weakref.ref(cls))
                    raise ValueError
                if cls.__name__ == "Crossed":
                    return [cls, A, B, X, Y, object]
                return super().mro()

        class Good(Base, metaclass=M):
            pass
        log.append(("made", Good in Base.__subclasses__(), [c.__name__ for c in Good.__mro__ if c is not object]))
        try:
            class Bad(Base, metaclass=M):
                pass
        except ValueError:
            pass
        log.append(("failed", refs[0]() is None, len(Base.__subclasses__())))

        class Crossed(A, B, metaclass=M):  # type: ignore[misc]   # C3 has no order: the hook gives one
            pass
        log.append(("crossed", [c.__name__ for c in Crossed.__mro__ if c is not object]))
        return log

    def model() -> list[object]:
        log: list[object] = []
        saved = O.HEAP
        heap = O.HEAP = O.Heap()
        try:
            Base = RefClass("Base", heap=heap)
            X = RefClass("X", heap=heap)
            Y = RefClass("Y", heap=heap)
            A = RefClass("A", (X, Y), heap=heap)
            B = RefClass("B", (Y, X), heap=heap)
            Good = RefClass("Good", (Base,), heap=heap, mro_hook=True)
            log.append(("hook", "Good", Good.mro == (), Good in Base.subclasses))
            Good.set_mro([Good, Base])
            log.append(("made", Good in Base.subclasses, [c.name for c in Good.mro]))
            Bad = RefClass("Bad", (Base,), heap=heap, mro_hook=True)
            log.append(("hook", "Bad", Bad.mro == (), Bad in Base.subclasses))
            r = O.weak_ref(Bad)
            Bad.dispose()                         # type_new's error path lets go of the class
            log.append(("failed", r() is None, len(Base.subclasses)))
            Crossed = RefClass("Crossed", (A, B), heap=heap, mro_hook=True)
            log.append(("hook", "Crossed", Crossed.mro == (), Crossed in A.subclasses))
            Crossed.set_mro([Crossed, A, B, X, Y])
            log.append(("crossed", [c.name for c in Crossed.mro]))
            assert not Bad.alive and Good.refs == 2 and Crossed in A.subclasses and Crossed in B.subclasses
            return log
        finally:
            O.HEAP = saved

    want = real()
    assert want[-1] == ("crossed", ["Crossed", "A", "B", "X", "Y"]) and ("failed", True, 1) in want, want
    assert model() == want


def test_a_module_is_a_counted_object() -> None:
    """The author's decision of 2026-11-24 (Question 36, RL-933): a module of the program's is counted. What runs in it
    holds its namespace, not the module, so the module dies when the program lets go of it, its weak references' callbacks
    first, and its namespace with it when nothing else holds that; a function kept from it keeps the namespace, reads it,
    and makes new functions there, after the module has died; a namespace that holds such a function, or the module
    itself, goes in a collection. The same story under CPython."""
    import types

    from refmodel import collector
    from refmodel import objects as O

    class Fin:
        def __init__(self, tag: str, log: list[object]) -> None:
            self.tag, self.log = tag, log

        def __del__(self) -> None:
            self.log.append(("dies", self.tag))

    def real() -> list[object]:
        log: list[object] = []
        # a module and nothing that runs in it
        m = types.ModuleType("plain")
        m.x = Fin("plain.x", log)                            # type: ignore[attr-defined]
        r = weakref.ref(m, lambda w: log.append(("callback", "plain")))
        del m
        log.append("plain dropped")
        # a function kept from it: the module dies, the namespace lives with the function
        m = types.ModuleType("kept")
        exec("def f():\n    def g():\n        return x\n    return g\n", m.__dict__)  # noqa: S102 -- CPython's side: a def run in a module's namespace
        m.x = Fin("kept.x", log)                             # type: ignore[attr-defined]
        f = m.__dict__.pop("f")
        r = weakref.ref(m, lambda w: log.append(("callback", "kept")))
        del m
        log.append(("kept dropped", r() is None, f.__globals__["x"].tag))
        g = f()                                              # a function made there after the module died
        del f
        log.append(("f dropped", g.__globals__["x"].tag))
        del g
        log.append("g dropped")
        # the namespace holds its function: a cycle that a collection takes
        m = types.ModuleType("cycle")
        exec("def f():\n    return x\n", m.__dict__)  # noqa: S102 -- CPython's side: a def run in a module's namespace
        m.x = Fin("cycle.x", log)                            # type: ignore[attr-defined]
        r = weakref.ref(m, lambda w: log.append(("callback", "cycle")))
        del m
        log.append(("cycle dropped", r() is None))
        gc.collect()
        log.append("cycle collected")
        # the namespace holds the module
        m = types.ModuleType("selfish")
        m.me = m                                             # type: ignore[attr-defined]
        m.x = Fin("selfish.x", log)                          # type: ignore[attr-defined]
        r = weakref.ref(m, lambda w: log.append(("callback", "selfish")))
        del m
        log.append(("selfish dropped", r() is None))
        gc.collect()
        log.append(("selfish collected", r() is None))
        return log

    def model() -> list[object]:
        log: list[object] = []
        saved = O.HEAP
        heap = O.HEAP = O.Heap()
        try:
            Fin_m = RefClass("Fin", attrs={"__del__": lambda self: log.append(("dies", self.label))}, heap=heap)

            def fin(tag: str) -> RefObject:
                o = RefObject(Fin_m)
                o.label = tag                                # type: ignore[attr-defined]
                return o

            def store(m: O.RefModule, name: str, value: object) -> None:
                assert m.namespace is not None
                m.namespace.store(name, value)
                decref(value)                                # the statement's temporary

            def made(o: RefObject | O.RefModule) -> RefObject | O.RefModule:
                incref(o)
                return o

            m = O.RefModule("plain", heap)
            incref(m)
            store(m, "x", made(fin("plain.x")))
            r = O.weak_ref(m, lambda w: log.append(("callback", "plain")))
            decref(m)
            log.append("plain dropped")

            m = O.RefModule("kept", heap)
            incref(m)
            f = O.RefFunction(m)
            incref(f)                                        # exec's def, then the pop: the program's f holds it
            store(m, "x", made(fin("kept.x")))
            r = O.weak_ref(m, lambda w: log.append(("callback", "kept")))
            decref(m)
            log.append(("kept dropped", r() is None, f.globals()["x"].label))
            assert not m.alive and m.namespace is not None and m.holders == 1
            g = O.RefFunction(f.module)                      # type: ignore[arg-type]
            incref(g)
            decref(f)
            log.append(("f dropped", g.globals()["x"].label))
            decref(g)
            log.append("g dropped")
            gone: object = m.namespace                       # what was left of the module went with g
            assert gone is None and m.holders == 0

            m = O.RefModule("cycle", heap)
            incref(m)
            f = O.RefFunction(m)
            incref(f)
            store(m, "f", f)                                 # exec's def: the name holds it
            store(m, "x", made(fin("cycle.x")))
            r = O.weak_ref(m, lambda w: log.append(("callback", "cycle")))
            decref(m)
            log.append(("cycle dropped", r() is None))
            collector.collect(heap)
            log.append("cycle collected")
            assert (f.alive, m.namespace) == (False, None)

            m = O.RefModule("selfish", heap)
            incref(m)
            store(m, "me", made(m))
            store(m, "x", made(fin("selfish.x")))
            r = O.weak_ref(m, lambda w: log.append(("callback", "selfish")))
            decref(m)
            log.append(("selfish dropped", r() is None))
            collector.collect(heap)
            log.append(("selfish collected", r() is None))
            assert not m.alive
            return log
        finally:
            O.HEAP = saved

    want = real()
    assert want[:3] == [("callback", "plain"), ("dies", "plain.x"), "plain dropped"], want
    assert ("kept dropped", True, "kept.x") in want and want[-1] == ("selfish collected", True), want
    assert model() == want


def test_a_subclass_garbage_in_a_collection_keeps_no_valid_entry_rl_20() -> None:
    """RL-20's rule in a collection (2026-11-29, found by the lockstep test's teardown with cycles): a collection that finds
    a class and its subclass garbage clears the weak references its bases' lists of subclasses hold before it clears the
    base, so the base's new version no longer reaches the subclass, and the subclass's entry for a descriptor of the base
    stayed valid while the base's clear let the descriptor die. CPython's PyType_Modified skips a dead weak reference as
    well, and no lookup reads a garbage class's entries after that point; a class that leaves its bases' lists in a
    collection is modified there, so none is valid for it. The same deaths under CPython."""
    from refmodel import collector
    from refmodel import objects as O

    def real() -> list[str]:
        log: list[str] = []

        class Desc:
            def __get__(self, obj: object, cls: type) -> int:
                return 5

            def __del__(self) -> None:
                log.append("descriptor dies")

        class A:
            z = Desc()

        class B(A):
            pass

        b1, b2 = B(), B()
        b1.x, b2.s = b2, b1                      # type: ignore[attr-defined]
        log.append(f"read {b1.z}")
        del A, B, Desc, b1, b2
        gc.collect()
        return log

    def model() -> list[str]:
        log: list[str] = []
        saved = O.HEAP
        heap = O.HEAP = O.Heap()
        try:
            Desc = RefClass("Desc", attrs={"__get__": lambda d, o, c: 5, "__del__": lambda self: log.append("descriptor dies")},
                            heap=heap)
            A = RefClass("A", heap=heap)
            B = RefClass("B", (A,), heap=heap)
            d = RefObject(Desc)
            incref(d)
            A.set_attr("z", d)
            decref(d)
            rt = Runtime()
            site = Site(heap)
            b1, b2 = RefObject(B), RefObject(B)
            incref(b1)
            incref(b2)
            rt.setattr(b1, "x", b2)
            rt.setattr(b2, "s", b1)
            log.append(f"read {rt.getattr(b1, 'z', site)}")
            assert site.entries and site.entries[0].found is d   # B's entry names A's descriptor
            A.dispose()                              # the base a candidate first: the collection clears it before B
            B.dispose()
            Desc.dispose()
            decref(b1)
            decref(b2)
            collector.collect(heap)                  # RL-20 raised here: B's entry was valid as the descriptor died
            assert not (A.alive or B.alive or d.alive)
            return log
        finally:
            O.HEAP = saved

    gc.disable()
    try:
        want = real()
    finally:
        gc.enable()
    assert want == ["read 5", "descriptor dies"], want
    assert model() == want


def test_a_class_a_collection_takes_apart_has_no_version_rl_1243() -> None:
    """RL-20's rule once more (2026-12-19, found by the lockstep's operation that gives a class a finaliser): a class that
    leaves its bases' lists in a collection had a new version, under which the deaths that follow, asking it for its
    finaliser, made an entry that a base's clear no longer reached. It has no version from there on, so a lookup walks its
    bases and nothing is kept for it."""
    from refmodel import collector
    from refmodel import objects as O
    from refmodel.objects import NO_VERSION
    saved = O.HEAP
    heap = O.HEAP = O.Heap()
    try:
        log: list[str] = []
        A = RefClass("A", attrs={"__del__": lambda self: log.append("gone")}, heap=heap)
        B = RefClass("B", (A,), heap=heap)
        rt = Runtime()
        for _ in range(2):
            b = RefObject(B)
            incref(b)
            rt.setattr(b, "me", b)
            decref(b)
        assert B.version != NO_VERSION
        decref(B)
        decref(A)
        collector.collect(heap)
        assert log == ["gone", "gone"] and not B.alive
        assert B.unversioned and B.version == NO_VERSION
    finally:
        O.HEAP = saved


def test_a_failed_deletion_leaves_a_split_dict_split_rl_1244() -> None:
    """Deleting a name an exposed object lacks, with the class's keys full (review A67): the deletion goes through the dict
    and finds nothing (store_instance_attr_lock_held: insert_split_key has no place, then PyDict_DelItem), so the dict stays
    split and its values go in the keys' order. The model made it an ordinary one, whose values go in insertion order. The
    operations of the lockstep driver's fixed world, against CPython."""
    from refmodel.oracle import World

    def t(n: int) -> tuple[str, str]:
        return ("T", f"t{n}")

    world = World(cycles=True, namespaces=True)
    world.apply(("attribute_run", 0, 0, (("x", t(1)), ("y", t(2))), "drop"))
    assert world.last_deaths == ["t1", "t2"]
    world.apply(("attribute_run", 0, 30, (("y", t(3)), ("x", t(4)), ("=", None), ("k", None), ("w", None), ("s", None)), "drop"))
    assert world.last_deaths == ["t4", "t3"]


def _pair(order: str) -> tuple[RefObject, object]:
    """An object of the model and one of CPython's, their classes' keys in the order a, b, c, d, their attributes stored in
    `order` (each value its own name)."""
    rt = Runtime()
    R = RefClass("R", promoted=("a", "b", "c", "d"))
    real = type("R", (), {})
    for names in ("abcd", order):
        x, y = RefObject(R), real()
        for n in names:
            rt.setattr(x, n, n)
            setattr(y, n, n)
    rt.expose_dict(x)
    return x, y


def test_a_walk_of_a_split_dict_goes_by_the_order_as_it_is_rl_1245() -> None:
    """Review A68: a walk of an object's __dict__ is at a position of its order, which closes up when an attribute is
    deleted; every place of a deletion (the name stored again) against every step of the walk, against CPython's iterator."""
    for order in ("abcd", "dcba", "bdac"):
        for step in range(4):
            for name in "abcd":
                x, y = _pair(order)
                d = x.dict
                assert d is not None
                seen: list[str] = []
                pos = 0
                while (entry := d.next_(pos)) is not None and pos < 4:
                    seen.append(entry[0])
                    if pos == step:
                        d.delete(name)
                        d.store(name, name)
                    pos += 1
                theirs: list[str] = []
                for k in vars(y):
                    theirs.append(k)
                    if len(theirs) == step + 1:
                        delattr(y, name)
                        setattr(y, name, name)
                assert (seen, list(d)) == (theirs, list(vars(y))), (order, step, name)


def test_equality_compares_a_split_dict_by_its_keys_rl_1246() -> None:
    """Review A68: dict_equal walks a split table by its class's keys, whatever order the attributes were stored in."""
    class Noted:
        def __init__(self, name: str) -> None:
            self.name = name

        def __eq__(self, other: object) -> bool:
            log.append(self.name)
            return True

    for order in ("abcd", "dcba", "bdac"):
        x, y = _pair(order)
        for n in order:
            setattr(y, n, Noted(n))
        log: list[str] = []
        assert vars(y) == {"d": 0, "a": 0, "c": 0, "b": 0}
        assert x.dict is not None and x.dict.equal_order() == log == list("abcd"), (order, log)


def test_a_split_dict_compares_with_its_classes_keys_rl_1248() -> None:
    """Review A68's sweep: a str subclass's object looked up in an object's __dict__ is compared with the class's key of its
    text, also where the object has no such attribute; a copy that is an ordinary dict compares with the keys it has."""
    class Sly(str):
        def __eq__(self, other: object) -> bool:
            log.append(str(other))
            return str.__eq__(self, other) is True

        __hash__ = str.__hash__

    x, y = _pair("dcba")
    d = x.dict
    assert d is not None
    d.delete("b")
    del vars(y)["b"]
    log: list[str] = []
    for theirs in (vars(y), dict(vars(y))):
        for n in "abce":
            log.clear()
            assert (Sly(n) in theirs) == (n in "acd")
            assert bool(log) == d.asked(n), (n, log)
        d.split = None                           # the second: an ordinary dict


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)
