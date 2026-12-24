"""The direct answers for an immediate int. None means the protocol still has to run."""
from collections.abc import Callable

from refmodel import objects


def test_immediate_instance() -> None:
    class Hook(type):
        def __instancecheck__(cls, instance: object) -> bool:
            raise AssertionError("ran the hook during the guard")

    class WithHook(metaclass=Hook):
        pass

    class Child(int):
        pass

    for n in (-(2**62), -1, 0, 1, 2**62 - 1):
        for cls in (int, object, bool, slice, str, Child, type):
            assert objects.immediate_instance(n, cls) is isinstance(n, cls)
        for other in (WithHook, (int,), int | str, 0):
            assert objects.immediate_instance(n, other) is None
    for value in (True, Child(1), 2**62, -(2**62) - 1, 1.0, "0"):
        assert objects.immediate_instance(value, int) is None


def test_string_index() -> None:
    for s in ("", "ascii", "\x80\xff", "a\u0100\ud800\U0001f600"):
        for i in range(-len(s), len(s)):
            assert s[i] == chr(ord(s[i if i >= 0 else i + len(s)]))
            assert (s[i] is s[i]) == (ord(s[i]) < 256)


def test_unshadowed_method() -> None:
    heap = objects.Heap()
    rt = objects.Runtime()
    function, _ = objects.function_classes(heap)
    f = objects.RefObject(function)
    objects.incref(f)
    base = objects.RefClass("Base", attrs={"m": f}, heap=heap)
    for fields in ((), ("m",)):
        cls = objects.RefClass("Child", (base,), promoted=fields, heap=heap)
        obj = objects.RefObject(cls)
        objects.incref(obj)
        site = objects.Site()
        assert rt.load_method(obj, "m", site) == (f, obj)
        expected = objects.UNSET if fields else f
        assert rt._method_at_site(obj, "m", site) is expected
        assert rt._method_at_site(obj, "other", site) is objects.UNSET
        rt.setattr(obj, "m", 1)
        assert rt._method_at_site(obj, "m", site) is objects.UNSET
        assert rt.load_method(obj, "m", site) == (1, None)
        peer = objects.RefObject(cls)
        objects.incref(peer)
        assert rt.load_method(peer, "m", site) == (f, peer)
        assert site.hits == 2
        objects.decref(peer)
        cls.set_attr("__getattr__", lambda obj, name: 7)
        assert rt._method_at_site(obj, "m", site) is objects.UNSET
        objects.decref(obj)
    objects.decref(f)


def test_unpack_snapshot() -> None:
    data = [1, 2]

    class Sink:
        def __setitem__(self, key: int, value: int) -> None:
            data.clear()

    sink = Sink()
    sink[0], second = data
    assert not data and second == 2


def test_byte_store_with_export() -> None:
    data = bytearray(256)
    with memoryview(data) as view:
        for i in range(len(data)):
            data[i] = i
            assert view[i] == i


def test_keyword_before_arity() -> None:
    builtins: tuple[Callable[..., object], ...] = (len, isinstance, [].append, [].clear, {}.get)
    for fn in builtins:
        try:
            fn(x=1)
        except TypeError as error:
            assert error.args == (fn.__qualname__ + "() takes no keyword arguments",)
        else:
            raise AssertionError(fn)
