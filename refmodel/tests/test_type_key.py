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


def test_native_dir_snapshot() -> None:
    for hit in ("early", "late"):
        for change in ("delete", "replace", "reinsert", "keep"):
            _check_merge(hit, change)


def _check_merge(hit: str, change: str) -> None:
    c = RefClass("Native", attrs={"supplied": 3})
    c.register_native_names(("early", "target", "supplied", "late"))
    if change == "reinsert":
        c.del_attr("target")
    if change in ("replace", "reinsert"):
        c.set_attr("target", 2)
    merged: list[str] = []

    def add(name: str) -> None:
        if name == hit:
            c.set_attr("target", 42)
            if change != "keep":
                c.del_attr("target")
            c.set_attr("added", 4)
        merged.append(name)

    try:
        c.merge_dir(add)
    except KeyError as exc:
        assert exc.args == ("target",)
        assert change != "keep" and (hit == "early" or change == "reinsert")
        assert merged == (["early", "supplied", "late"] if change == "reinsert" else ["early"])
    else:
        assert change == "keep" or (hit == "late" and change != "reinsert")
        assert merged == ["early", "target", "supplied", "late"]
    assert "added" in c.dir_names()


def test_supplied_native_dir_key_deleted_before_turn() -> None:
    c = RefClass("Native", attrs={"supplied": 3})
    c.register_native_names(("early", "supplied"))

    def add(name: str) -> None:
        if name == "early":
            c.del_attr("supplied")

    try:
        c.merge_dir(add)
    except KeyError as exc:
        assert exc.args == ("supplied",)
    else:
        raise AssertionError("merged a deleted key")


def test_native_allocator_survives_wrapper_or_deletion() -> None:
    from refmodel.objects import Runtime

    runtime = Runtime()
    base = RefClass("tuple", attrs={"__new__": tuple.__new__})
    for change in ("delete", "wrapper"):
        c = RefClass("Native", (base,), attrs={"__new__": int.__new__})
        c.register_native_names(("__new__",))
        if change == "delete":
            c.del_attr("__new__")
        else:
            c.set_attr("__new__", tuple.__new__)
        assert c.lookup("__new__") == (tuple.__new__, base if change == "delete" else c)
        assert c.allocator() != base.allocator()
        assert runtime.call_class(c, (), lambda f, a: f) is int.__new__
        replacement = object()
        c.set_attr("__new__", replacement)
        assert runtime.call_class(c, (), lambda f, a: f) is replacement
        c.del_attr("__new__")
        assert runtime.call_class(c, (), lambda f, a: f) is tuple.__new__


def test_impostor_wrapper_is_a_replacement() -> None:
    """A callable named `__new__` whose `__class__` property reports the built-in function type is no wrapper: it
    replaces the native allocator, and after its deletion the call follows the lookup (review A289; CPython and a
    compiled program print `replacement`, then the tuple)."""
    from refmodel.objects import Runtime

    class Impostor:
        __name__ = "__new__"

        @property  # type: ignore[misc]
        def __class__(self) -> type:
            return type(tuple.__new__)

        def __call__(self, cls: object, items: object) -> str:
            return "replacement"

    runtime = Runtime()
    base = RefClass("tuple", attrs={"__new__": tuple.__new__})
    c = RefClass("Native", (base,), attrs={"__new__": int.__new__})
    c.register_native_names(("__new__",))
    impostor: object = Impostor()
    assert type(impostor).__name__ == "Impostor"                 # what it is
    assert isinstance(impostor, type(tuple.__new__))             # what its `__class__` reports
    c.set_attr("__new__", impostor)
    assert runtime.call_class(c, (), lambda f, a: f) is impostor
    c.del_attr("__new__")
    assert runtime.call_class(c, (), lambda f, a: f) is tuple.__new__
    for wrapper in (tuple.__new__, int.__new__, object.__new__):        # the real wrappers keep the native allocator
        d = RefClass("Native", (base,), attrs={"__new__": int.__new__})
        d.register_native_names(("__new__",))
        d.set_attr("__new__", wrapper)
        assert runtime.call_class(d, (), lambda f, a: f) is int.__new__
