"""Generic reads with a supplied name and with the class itself as the instance."""
import pytest

from refmodel.objects import RefClass, RefObject, Runtime


class Name(str):
    pass


def test_supplied_name() -> None:
    rt = Runtime()
    name = Name("missing")
    cls = RefClass("C")
    obj = RefObject(cls)
    with pytest.raises(AttributeError) as caught:
        rt.getattr(obj, name)
    assert caught.value.name is name and caught.value.obj is obj
    assert obj.exposed
    cls.set_attr("__getattr__", lambda owner, key: key)
    assert rt.getattr(obj, name) is name and rt.optional_getattr(obj, name) is name


def test_class_as_instance() -> None:
    rt = Runtime()
    meta = RefClass("Meta")
    base = RefClass("Base", attrs={"inherited": 3})
    cls = RefClass("C", (base,))
    desc = RefObject(RefClass("D", attrs={"__get__": lambda d, obj, owner: obj}))
    cls.set_attr("x", desc)
    meta.set_attr("x", desc)
    assert rt.generic_class_getattr(cls, meta, "x") is desc
    desc.cls.set_attr("__set__", lambda d, obj, v: None)
    assert rt.generic_class_getattr(cls, meta, "x") is cls
    with pytest.raises(AttributeError):
        rt.generic_class_getattr(cls, meta, "inherited")
    meta.set_attr("__getattr__", lambda owner, key: key)
    name = Name("inherited")
    assert rt.generic_class_getattr(cls, meta, name) is name


def test_field_stores() -> None:
    seen: list[str] = []

    class Error(AttributeError):
        def __setattr__(self, key: str, value: object) -> None:
            seen.append(key)
            if key == "obj":
                raise ValueError
            super().__setattr__(key, value)

    error = Error()
    obj = RefObject(RefClass("C"))
    Runtime.attribute_error_context(error, obj, "x", raw_obj=None)
    assert seen == []
    with pytest.raises(ValueError):
        Runtime.attribute_error_context(error, obj, "x")
    assert seen == ["name", "obj"] and error.name == "x"

def test_supplied_name_with_slot() -> None:
    name = Name("empty")
    obj = RefObject(RefClass("S", slots=("empty", "__dict__")))
    with pytest.raises(AttributeError) as caught:
        Runtime().getattr(obj, name)
    assert caught.value.name is name and caught.value.obj is obj
    assert not obj.exposed


def test_miss_releases_caller() -> None:
    import weakref

    class Marker:
        pass

    def read(obj: RefObject, marker: Marker) -> None:
        try:
            Runtime().getattr(obj, "absent")
        except AttributeError:
            pass

    marker = Marker()
    saved = weakref.ref(marker)
    read(RefObject(RefClass("C")), marker)
    del marker
    assert saved() is None
