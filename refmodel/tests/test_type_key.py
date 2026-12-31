"""Names of the program's choosing are independent of a native type's identity."""
from refmodel.objects import RefClass, RefObject


def test_native_type_key() -> None:
    base = RefClass("ast.AST", static=True)
    before = RefClass("First", (base,))
    for name in ("Elsewhere", "AST", "list"):
        base.name = name
        after = RefClass("Second", (base,))
        assert base.name == name
        assert before.mro[1].table_key == after.mro[1].table_key == "ast.AST"


def test_writable_native_names() -> None:
    base = RefClass("Base", attrs={"inherited": 1})
    c = RefClass("Native", (base,), attrs={"inherited": 2, "gone": 3})
    c.register_native_names({"inherited", "gone", "missing"})
    assert c.writable_native and not base.writable_native
    c.name = "list"
    c.del_attr("inherited")
    c.del_attr("gone")
    c.set_attr("added", 4)
    assert c.lookup("inherited") == (1, base)
    assert c.lookup("gone") is None
    assert c.lookup("added") == (4, c)
    assert c.native_omissions == {"missing"}
    assert c.dir_names() == {"inherited", "added", "missing"}
    c.name = "dict"
    c.set_attr("gone", 5)
    assert c.table_key == "Native"
    assert c.lookup("gone") == (5, c)
    assert "gone" in c.dir_names()


def _check_stop(c: RefClass, name: str, scope: str = "_thread._ExceptHookArgs") -> None:
    try:
        c.lookup(name)
    except NotImplementedError as exc:
        assert exc.args == (scope + "." + name,)
    else:
        raise AssertionError(name)


def test_retire_native_omissions() -> None:
    root = RefClass("object", attrs={"__reduce__": object.__reduce__, "__repr__": object.__repr__})
    sequence = RefClass("tuple", (root,), attrs={"__repr__": tuple.__repr__})
    for phase in range(3):
        for replace in (True, False):
            c = RefClass("_thread._ExceptHookArgs", (sequence,))
            c.register_native_names({"thread", "__repr__", "__reduce__", "exc_type"})
            view = c.class_dict()
            for name in ("Elsewhere", "_ExceptHookArgs")[:phase]:
                c.name = name
            for field in ("thread", "__repr__", "__reduce__"):
                assert field in c.dir_names()
                _check_stop(c, field)
                if replace:
                    c.set_attr(field, 42)
                    assert c.lookup(field) == (42, c)
                    assert view[field] == 42 and field in c.dir_names()
                    assert field not in c.native_omissions
                c.del_attr(field)
                assert field not in view
                try:
                    c.del_attr(field)
                except AttributeError:
                    pass
                else:
                    raise AssertionError(field)
            for name in (c.name, "Elsewhere", "_ExceptHookArgs"):
                c.name = name
                assert c.dir_names() == {"__repr__", "__reduce__", "exc_type"}
                assert c.lookup("thread") is None
                found = c.lookup("__repr__")
                assert found is not None and found[0] is tuple.__repr__ and found[1] is sequence
                found = c.lookup("__reduce__")
                assert found is not None and found[0] is object.__reduce__ and found[1] is root
                _check_stop(c, "exc_type")


def test_subclass_over_omission() -> None:
    base = RefClass("Native")
    base.register_native_names({"thread"})
    child = RefClass("Child", (base,))
    child.set_attr("thread", 13)
    assert child.lookup("thread") == (13, child)
    child.del_attr("thread")
    _check_stop(child, "thread", "Native")
    before = base.version, child.version
    base.del_attr("thread")
    assert base.version != before[0] and child.version != before[1]
    assert child.lookup("thread") is None and "thread" not in child.dir_names()


def test_failed_replacement_preserves_omission() -> None:
    class FailingView(dict[str, object]):
        def __setitem__(self, key: str, value: object) -> None:
            raise MemoryError

    c = RefClass("_thread._ExceptHookArgs")
    c.register_native_names({"thread"})
    c.dict_view = FailingView()
    try:
        c.set_attr("thread", 1)
    except MemoryError:
        pass
    else:
        raise AssertionError("store succeeded")
    assert "thread" not in c.attrs and "thread" in c.dir_names()
    _check_stop(c, "thread")


def test_finalizer_deletes_replacement() -> None:
    c = RefClass("_thread._ExceptHookArgs")
    c.register_native_names({"thread"})
    view = c.class_dict()

    def remove(obj: RefObject) -> None:
        assert view["thread"] == 42
        c.del_attr("thread")
        assert c.lookup("thread") is None and "thread" not in c.dir_names()

    c.set_attr("thread", RefObject(RefClass("Observer", attrs={"__del__": remove})))
    c.set_attr("thread", 42)
    assert "thread" not in view
