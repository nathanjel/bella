"""C-3-127. The await iterator owns the coroutine, which owns its frame slots."""
from refmodel.objects import Heap, RefClass, RefObject, coroutine_classes, decref, incref


def test_wrapper_owns_frame_until_close() -> None:
    heap = Heap()
    coroutine, wrapper = coroutine_classes(heap, ("a", "b"))
    token = RefClass("Token", heap=heap)
    frame, driver = RefObject(coroutine), RefObject(wrapper)
    incref(driver)
    incref(frame)
    driver.state["coroutine"] = frame
    for name in ("a", "b"):
        item = RefObject(token, tag=name)
        incref(item)
        frame.state[name] = item
    assert driver.traverse() == [frame]
    assert frame.traverse() == [frame.state["a"], frame.state["b"]]
    assert not heap.deaths
    decref(driver)
    assert heap.deaths == ["b", "a"]


def test_warning_source_can_keep_unstarted_frame_alive() -> None:
    heap = Heap()
    recorded: list[RefObject] = []

    def warn(source: RefObject) -> None:
        assert not source.finalized
        assert not heap.deaths
        incref(source)
        recorded.append(source)

    coroutine, _ = coroutine_classes(heap, ("arg",), warn)
    frame = RefObject(coroutine)
    incref(frame)
    item = RefObject(RefClass("Token", heap=heap), tag="arg")
    incref(item)
    frame.state["arg"] = item
    decref(frame)
    assert recorded == [frame] and frame.finalized and not heap.deaths
    decref(recorded.pop())
    assert not recorded and heap.deaths == ["arg"]
