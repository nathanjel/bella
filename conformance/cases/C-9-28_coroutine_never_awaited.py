# clause: C-9-28
# spec: section 9 (D-01)
# status: P1
# source: Objects/genobject.c, Python/_warnings.c and Lib/_py_warnings.py, RL-1447 and RL-1467
import gc
import sys
import types
import warnings
from collections.abc import Coroutine


async def f() -> None:
    pass


class C:
    async def method(self) -> None:
        pass


def local() -> None:
    async def nested() -> None:
        pass
    _held = nested()


def report(rows: list[warnings.WarningMessage]) -> None:
    print("count", len(rows))
    for row in rows:
        source = row.source
        assert isinstance(source, types.CoroutineType)
        print(type(row.message).__name__, row.category is RuntimeWarning, str(row.message).split("'")[1],
              row.filename.rsplit("/", 1)[-1], row.lineno, source.__qualname__, source.cr_state)


def hook(u: sys.UnraisableHookArgs) -> None:
    assert u.exc_value is not None
    print("error", u.exc_type.__name__, type(u.exc_value) is u.exc_type,
          type(u.exc_traceback).__name__, u.exc_value.__traceback__ is u.exc_traceback,
          u.object is None, (u.err_msg or "").startswith("Exception ignored while finalizing coroutine "))


def show(message: Warning | str, category: type[Warning], filename: str, lineno: int,
         file: object = None, line: str | None = None) -> None:
    print("shown", str(message).split("'")[1], category.__name__, filename.rsplit("/", 1)[-1], lineno, line)


saved: list[object] = []


def keep(coro: object) -> None:
    saved.append(coro)


def fail(coro: object) -> None:
    raise LookupError


def warned(coro: object) -> None:
    raise RuntimeWarning


def inner() -> Coroutine[object, object, None]:
    return f()


def outer() -> Coroutine[object, object, None]:
    return inner()


with warnings.catch_warnings(record=True) as rows:
    warnings.simplefilter("always")
    discard: object = f()
    identity = id(discard)
    discard = None
    print("same", id(rows[0].source) == identity)
    method = C().method()
    del method
    local()
    box: list[object] = [f()]
    box.append(box)
    del box
    gc.collect()
    wrapper = f().__await__()
    print("before wrapper", len(rows))
    del wrapper
    f().close()
    try:
        f().send(None)
    except StopIteration:
        pass
    try:
        next(f().__await__())
    except StopIteration:
        pass
    try:
        f().throw(ValueError())
    except ValueError:
        pass
    report(rows)

old_hook = sys.unraisablehook
sys.unraisablehook = hook
with warnings.catch_warnings(record=True) as rows:
    warnings.simplefilter("error")
    del_error = f()
    del del_error
    warnings.simplefilter("ignore")
    del_ignore = f()
    del del_ignore
    report(rows)

with warnings.catch_warnings(record=True) as rows:
    warnings.simplefilter("default")
    for _ in range(2):
        repeated = f()
        del repeated
    first = f()
    del first
    second = f()
    del second
    report(rows)

with warnings.catch_warnings():
    warnings.simplefilter("always")
    warnings.showwarning = show
    shown = f()
    del shown

with warnings.catch_warnings(record=True) as rows:
    warnings.simplefilter("always")
    original = vars(warnings)["_warn_unawaited_coroutine"]
    vars(warnings)["_warn_unawaited_coroutine"] = keep
    held = f()
    identity = id(held)
    del held
    print("kept", len(saved), id(saved[0]) == identity)
    saved.clear()
    del vars(warnings)["_warn_unawaited_coroutine"]
    fallback = f()
    del fallback
    vars(warnings)["_warn_unawaited_coroutine"] = fail
    broken = f()
    del broken
    vars(warnings)["_warn_unawaited_coroutine"] = warned
    done = f()
    del done
    vars(warnings)["_warn_unawaited_coroutine"] = original
    report(rows)
sys.unraisablehook = old_hook

for depth in (0, 1, 3):
    sys.set_coroutine_origin_tracking_depth(depth)
    print("depth", sys.get_coroutine_origin_tracking_depth())
    with warnings.catch_warnings(record=True) as rows:
        warnings.simplefilter("always")
        created = outer()
        assert isinstance(created, types.CoroutineType)
        sys.set_coroutine_origin_tracking_depth(0)
        origin = created.cr_origin
        print("origin", type(origin).__name__, origin is created.cr_origin)
        if origin is not None:
            for filename, lineno, name in origin:
                print(filename.rsplit("/", 1)[-1], lineno, name)
        del created
        report(rows)
        parts = str(rows[0].message).splitlines()
        print("creation", "Coroutine created at (most recent call last)" in parts, len(parts[2:]))
        for part in parts[2:]:
            if part.startswith("  File "):
                print(part.rsplit(", in ", 1)[-1])
try:
    sys.set_coroutine_origin_tracking_depth(-1)
except ValueError as exc:
    print(type(exc).__name__, sys.get_coroutine_origin_tracking_depth())

with warnings.catch_warnings(record=True) as rows:
    warnings.simplefilter("always")
    live = f()
    finalizer_name = "__del__"
    getattr(live, finalizer_name)()
    print("explicit", len(rows), rows[0].source is live)
    live.close()
