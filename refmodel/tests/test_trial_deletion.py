"""Compare trial deletion with tracing from outside, independently of the trial counts."""
from refmodel.collector import trial_deletion
from refmodel.objects import GcState, RefDict, incref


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
