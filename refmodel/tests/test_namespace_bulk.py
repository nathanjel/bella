"""A module's cells across a whole-table update, against the same operations on CPython."""
from refmodel.oracle import NS_LAYOUT, World


def test_namespace_bulk() -> None:
    world = World(namespaces=True)
    try:
        for extra in ((), (42,), (("S", "abs"),)):
            world.apply(("ns_new", 0))
            world.apply(("ns_set", 0, "a", 1))
            world.apply(("ns_set", 0, "c", 2))
            world.apply(("ns_del", 0, "c"))
            for keys in ((*extra, "b", "a", "c", "abs"), ("abs", "a", "d", "b", "c")):
                for name in ("a", "abs", "b", "c"):
                    world.apply(("ns_read", 0, NS_LAYOUT.index(name)))
                world.apply(("ns_clear", 0))
                world.apply(("ns_update", 0, keys, tuple(range(7, 7 + len(keys)))))
                world.apply(("ns_items", 0))
                for name in ("a", "abs", "b", "c"):
                    world.apply(("ns_read", 0, NS_LAYOUT.index(name)))
                    world.apply(("ns_attr", 0, name))
                world.apply(("ns_delete", 0, NS_LAYOUT.index("abs")))
                world.apply(("ns_read", 0, NS_LAYOUT.index("abs")))
                world.apply(("ns_iter_store", 0, NS_LAYOUT.index("abs"), 19))
                world.apply(("ns_read", 0, NS_LAYOUT.index("abs")))
                world.apply(("ns_popitem", 0))
                world.apply(("ns_setdefault", 0, "abs", 23))
                world.apply(("ns_read", 0, NS_LAYOUT.index("abs")))
    finally:
        world.close()


def test_clone_uses_own_layout() -> None:
    from refmodel.objects import RefLayout, RefNamespace, global_load

    builtins = RefNamespace(RefLayout(grows=True), (("str", str),))
    ns = RefNamespace(RefLayout(("str", "value")), (("value", 1),))
    other = RefNamespace(RefLayout(("value",)), (("value", 7), ("str", lambda n: "changed")))
    assert global_load(ns, 0, builtins)(3) == "3"
    ns.clear_()
    ns.update_(other)
    ns.check_cells()
    assert global_load(ns, 1, builtins) == 7
    assert global_load(ns, 0, builtins)(3) == "changed"
    ns.delete("str")
    assert global_load(ns, 0, builtins)(3) == "3"
    ns.clear_()
    ns.update_({42: 1, "value": 8})
    assert ns.general
    ns.clear_()
    ns.update_(other)
    assert ns.general
    ns.check_cells()
    assert global_load(ns, 0, builtins)(3) == "changed"
