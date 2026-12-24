"""Compare trial deletion with tracing from outside, independently of the trial counts."""
from refmodel.collector import handle_resurrected_objects, trial_deletion
from refmodel.objects import GcList, GcState, Heap, RefDict, incref


def _trace(roots: list[RefDict], skip: set[RefDict]) -> list[RefDict]:
    order: list[RefDict] = []

    def visit(node: RefDict) -> None:
        if node in skip or node in order:
            return
        order.append(node)
        for child in node.values():
            visit(child)

    for node in roots:
        visit(node)
    return order


def test_three_object_graphs() -> None:
    # Every directed graph, with duplicate references on the diagonal. Includes
    # a ring before an outside owner of it, and shared children in both orders.
    for edges in range(1 << 9):
        for outside in range(8):
            gc = GcState()
            objects = [RefDict() for _ in range(3)]
            held = []
            for i, parent in enumerate(objects):
                gc.link(parent)
                if outside & (1 << i):
                    held.append(parent)
                    incref(parent)
                for j, child in enumerate(objects):
                    if edges & (1 << (3 * i + j)):
                        parent.store(str(j), child)
                        if i == j:
                            parent.store("again", child)
            if not all(o.refs for o in objects):
                continue  # would have died by reference counting
            live = set(_trace(held, set()))
            before = [o.refs for o in objects]
            assert list(trial_deletion(gc, objects)) == _trace(objects, live)
            assert [o.refs for o in objects] == before


def test_permanent_owner() -> None:
    """The interpreter retains its dictionary even through clearing it. Edges out of it can go away."""
    heap = Heap()
    gc = heap.gc
    table, ring, child, lost = (RefDict() for _ in range(4))
    for obj in (table, ring, child, lost):
        obj.heap = heap
        gc.link(obj)
    incref(table)
    table.permanent_root = True
    table.store("ring", ring)
    table.store("child", child)
    ring.store("back", table)
    child.store("self", child)
    lost.store("self", lost)
    lost.store("out", table)
    before = [obj.refs for obj in (table, ring, child, lost)]
    assert list(trial_deletion(gc, [ring, child, table, lost])) == [lost]
    assert [obj.refs for obj in (table, ring, child, lost)] == before
    table.clear_()
    assert not ring.alive
    assert list(trial_deletion(gc, [child, table])) == [child]
    assert table.refs == 2 and child.refs == 1


def test_recheck_order_and_counts() -> None:
    for revived in (False, True):
        gc = GcState()
        first, middle, last = (RefDict() for _ in range(3))
        first.store("back", last)
        last.store("first", first)
        last.store("again", first)
        middle.store("self", middle)
        for obj in (first, middle, last):
            gc.link(obj)
        white = trial_deletion(gc, [first, middle])
        assert list(white) == [first, last, middle]
        if revived:
            incref(last)
        old = GcList("old")
        final = handle_resurrected_objects(gc, white, old)
        assert list(final) == ([middle] if revived else [first, last, middle])
        assert list(old) == ([last, first] if revived else [])
        assert [obj.refs for obj in (first, middle, last)] == [2, 1, 1 + revived]
        assert all(gc.where[id(o)] is final for o in final)
        assert all(gc.where[id(o)] is old for o in old)
