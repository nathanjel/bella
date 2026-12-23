"""Type names in descr_check and the no-dictionary store and delete errors (RL-1302)."""
from collections.abc import Callable
from functools import partial

from refmodel.objects import RefClass, RefObject, Runtime


def _error(call: Callable[[], object]) -> tuple[type[Exception], str]:
    try:
        call()
    except (AttributeError, TypeError) as exc:
        return type(exc), str(exc)
    raise AssertionError("expected a descriptor or attribute error")


def test_foreign_member_and_missing_attribute() -> None:
    owner = "A" * 99 + "界"
    name = "B" * 98 + "界"
    model = RefClass(owner, slots=("x",)).lookup("x")
    assert model is not None
    obj = RefObject(RefClass(name, slots=(), attrs={"x": model[0]}))
    runtime = Runtime()
    slot = type(owner, (), {"__slots__": ("x",)}).__dict__["x"]
    actual = type(name, (), {"__slots__": (), "x": slot})()
    assert _error(lambda: runtime.getattr(obj, "x")) == _error(lambda: actual.x)
    for key in ("x", "missing"):
        assert _error(partial(runtime.setattr, obj, key, 1)) == _error(partial(setattr, actual, key, 1))
        assert _error(partial(runtime.delattr, obj, key)) == _error(partial(delattr, actual, key))
