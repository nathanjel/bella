"""One yield, manual drivers, no event loop. Run in an isolated interpreter."""
from __future__ import annotations

import gc
import os
import re
import runpy
import subprocess
import sys
import warnings
import weakref
from collections.abc import Callable
from itertools import product
from pathlib import Path
from typing import Any, cast

from refmodel import objects
from refmodel.collector import collect
from refmodel.objects import (
    AsyncGenHooks, Heap, ModelError, RefAsyncGenerator, RefClass, RefDict, RefObject, decref, incref, weak_ref,
)


class Pause:
    def __await__(self) -> Any:
        yield "pause"


async def stream(box: list[Any], observe: Callable[..., None], pause: bool) -> Any:
    try:
        yield 1
    finally:
        observe("finally", sys._getframe().f_generator)
        if pause:
            await Pause()
            observe("resume", sys._getframe().f_generator)


def unraisable(event: Any) -> None:
    message = re.sub(r"<async_generator object stream at 0x[0-9a-f]+>", "AG", event.err_msg)
    assert "<" not in message
    report(event.exc_value, message, event.exc_type, event.object)


def report(error: BaseException, message: str, kind: type[BaseException] | None = None,
           obj: object = None) -> None:
    print("unraisable", (kind or type(error)).__name__, type(error).__name__,
          type(obj).__name__, message,
          error.args == ("async generator ignored GeneratorExit",))


def warning(message: Any, category: type[Warning], *args: Any, **kwargs: Any) -> None:
    print("warning", category.__name__)


def drive(driver: Any) -> None:
    tick(driver)
    decref(driver)


def tick(driver: Any) -> None:
    try:
        print("out", driver.send(None))
    except BaseException as e:
        print("end", type(e).__name__, getattr(e, "value", None))


def case(model: bool, cycle: bool, hook: str, action: str, refs: str = "both", close: bool = False) -> None:
    print("case", cycle, hook, action, refs, close)
    saved: list[Any] = []
    weak: list[Any] = []
    heap = Heap()
    hooks = AsyncGenHooks(heap, lambda exc, prefix, gen: report(exc, prefix + "AG"))
    box: Any = []

    def observe(label: str, obj: Any) -> None:
        print(label, obj.finalized if model else gc.is_finalized(obj), *(w() is obj for w in weak),
              getattr(obj, "ag_running", "-"), getattr(obj, "ag_state", "-"))

    def callback(w: Any) -> None:
        print("callback", w() is None, *(r() is None for r in weak))

    def final(obj: Any) -> None:
        observe("final", obj)
        if hook == "keep":
            incref(obj)
            saved.append(obj)
        if hook == "raise":
            raise KeyError

    def first(obj: Any) -> None:
        observe("first", obj)
        if hook == "fail":
            raise LookupError
        if hook == "swap":
            set_hooks(None, lambda obj: observe("replacement", obj))

    class Control:
        def __del__(self) -> None:
            final(self)

    def collect_now() -> None:
        if model:
            collect(heap)
        else:
            gc.collect()

    set_hooks = hooks.set_hooks if model else sys.set_asyncgen_hooks
    set_hooks(first if hook != "none" else None, final if hook != "none" else None)
    if model:
        box = RefDict()
        box.heap = heap
        incref(box.made())
        if action == "control":
            cls = RefClass("Control", slots=("box", "__weakref__"), heap=heap,
                           attrs={"__del__": final}, static=True)
            g: Any = RefObject(cls)
            incref(box)
            g.inline["box"] = box
        else:
            g = RefAsyncGenerator(hooks, box, observe, qualname=stream.__qualname__,
                                  pause=action in ("pause", "manual-pause"))
        incref(g)
        if cycle:
            box.store("g", g)
            if action in ("exhausted", "closed"):
                box.store("self", box)
    else:
        if action == "control":
            g = Control()
            g.box = box
        else:
            g = stream(box, observe, action in ("pause", "manual-pause"))
        if cycle:
            box.append(g)
            # Keep a cyclic owner even when exhaustion has already released the frame.
            if action in ("exhausted", "closed"):
                box.append(box)
    ref = weak_ref if model else weakref.ref
    if refs in ("both", "plain"):
        weak.append(ref(g))
    if refs in ("both", "callback"):
        weak.append(ref(g, callback))

    if action.startswith("call-"):
        method = action[5:]
        args: dict[str, tuple[Any, ...]] = {
            "asend": (None,), "__anext__": (), "athrow": (ValueError,), "aclose": (),
            "athrow0": (), "athrow4": (ValueError, None, None, None),
            "athrow3": (ValueError, None, None), "asend0": (), "aclose1": (1,), "__anext__1": (1,),
        }
        try:
            d = getattr(g, method.rstrip("0134"))(*args[method])
        except Exception as e:
            print("call-error", type(e).__name__)
        else:
            observe("called", g)
            if method == "athrow":
                drive(g.asend(None))
            tick(d)
            tick(d)
            decref(d)
            del d
        set_hooks(None, lambda obj: observe("replacement", obj))
        if hook == "fail":
            drive(g.asend(None))
    elif action == "abandon":
        d = g.__anext__()
        observe("called", g)
        decref(d)
        del d
    elif action == "created":
        # Cache the hooks while leaving the frame at its initial instruction.
        try:
            g.athrow()
        except TypeError:
            print("arity")
    elif action not in ("untouched", "control"):
        drive(g.asend(None))
        if action in ("manual", "manual-pause"):
            for _ in range(2):
                if model:
                    g.manual_del()
                else:
                    g.__del__()
        if action == "exhausted":
            drive(g.__anext__())
        if action == "closed":
            drive(g.aclose())
    observe("drop", g)
    decref(g)
    decref(box)
    del g, box
    print("collect")
    collect_now()
    print("after", len(saved), *(w() is None for w in weak))
    if saved:
        g = saved.pop()
        observe("saved", g)
        if refs == "both":
            weak.append(ref(g, callback))
        if close:
            d = g.aclose()
            tick(d)
            observe("closing", g)
            if action == "pause":
                tick(d)
            tick(d)
            decref(d)
            del d
        observe("redrop", g)
        decref(g)
        del g
        collect_now()
        print("after2", len(saved), *(w() is None for w in weak))
    set_hooks(None, None)
    for w in weak:
        decref(w)
    assert not heap.gc.tracked


def group(model: bool) -> None:
    """Only the async hook saves the pair. Both finalisers must run in that collection."""
    heap = Heap()
    hooks = AsyncGenHooks(heap, lambda exc, prefix, gen: report(exc, prefix + "AG"))
    saved: list[Any] = []
    calls: list[tuple[str, bool, bool, bool]] = []

    def marked(obj: Any) -> bool:
        return bool(obj.finalized) if model else gc.is_finalized(obj)

    def final(obj: Any) -> None:
        calls.append(("async", marked(obj), a() is not None, b() is not None))
        incref(obj)
        saved.append(obj)

    def peer_final(obj: Any) -> None:
        calls.append(("peer", marked(obj), a() is not None, b() is not None))

    class Peer:
        def __del__(self) -> None:
            peer_final(self)

    set_hooks = hooks.set_hooks if model else sys.set_asyncgen_hooks
    set_hooks(None, final)
    if model:
        cls = RefClass("Peer", slots=("owner", "__weakref__"), heap=heap,
                       attrs={"__del__": peer_final}, static=True)
        peer: Any = RefObject(cls)
        incref(peer)
        g: Any = RefAsyncGenerator(hooks, peer, lambda label, obj: print(label), qualname="stream")
        incref(g)  # local
        incref(g)  # peer.owner
        peer.inline["owner"] = g
    else:
        peer = Peer()
        g = stream(peer, lambda label, obj: print(label), False)
        peer.owner = g
    ref = weak_ref if model else weakref.ref
    a, b = ref(g), ref(peer)
    drive(g.asend(None))
    set_hooks(None, None)
    decref(peer)
    decref(g)
    del peer, g
    if model:
        collect(heap)
    else:
        gc.collect()
    for call in sorted(calls):  # D-04 leaves their relative order open.
        print(*call)
    print("kept", a() is saved[0], b() is not None, marked(a()), marked(b()))
    decref(saved.pop())
    if model:
        collect(heap)
    else:
        gc.collect()
    print("gone", a() is None, b() is None, len(calls))
    decref(a)
    decref(b)
    assert not heap.gc.tracked


def held_arguments(model: bool) -> None:
    """An unused athrow owns the three operands even if none is valid."""
    heap = Heap()
    hooks = AsyncGenHooks(heap, lambda exc, prefix, gen: report(exc, prefix))

    class Mark:
        def __init__(self, label: str) -> None:
            self.label = label

        def __del__(self) -> None:
            print("drop", self.label)

    def mark(label: str) -> Any:
        if model:
            cls = RefClass("Mark", attrs={"__del__": lambda obj: print("drop", label)}, heap=heap, static=True)
            return RefObject(cls)
        return Mark(label)

    if model:
        g: Any = RefAsyncGenerator(hooks, mark("frame"), lambda label, obj: None, qualname="stream")
        incref(g)
    else:
        g = stream(mark("frame"), print, False)
    d = g.athrow(mark("type"), mark("value"), mark("tb"))
    decref(g)
    del g
    print("held")
    decref(d)
    del d
    print("gone")
    assert not heap.gc.tracked


def hook_owners(model: bool) -> None:
    """Replace both thread roots, then keep the generator through its cached hook."""
    heap = Heap()
    hooks = AsyncGenHooks(heap, lambda exc, prefix, gen: report(exc, prefix))
    set_hooks = hooks.set_hooks if model else sys.set_asyncgen_hooks
    saved: list[Any] = []

    def dropped(label: str) -> None:
        first, final = (hooks.firstiter, hooks.finalizer) if model else sys.get_asyncgen_hooks()
        print("drop", label, first is None, final is None)

    def call(label: str, g: Any) -> None:
        print("hook", label)
        if label == "cached":
            incref(g)
            saved.append(g)

    class Hook:
        def __init__(self, label: str) -> None:
            self.label = label

        def __call__(self, g: Any) -> None:
            call(self.label, g)

        def __del__(self) -> None:
            dropped(self.label)

    class CountedHook(RefObject):
        def __call__(self, g: Any) -> None:
            assert self.alive
            call(self.tag, g)

    cls = RefClass("Hook", attrs={"__del__": lambda obj: dropped(obj.tag)}, heap=heap, static=True)

    def make(label: str) -> Any:
        return CountedHook(cls, label) if model else Hook(label)

    # Plain Python callbacks have only the host references to their roots.
    set_hooks(Hook("host-first"), Hook("host-last"))
    set_hooks(None, None)
    set_hooks(make("first"), make("last"))
    set_hooks(None, None)
    set_hooks(make("start"), make("cached"))
    if model:
        g: Any = RefAsyncGenerator(hooks, None, lambda label, obj: print(label), qualname="stream")
        incref(g)
    else:
        g = stream([], lambda label, obj: print(label), False)
    drive(g.__anext__())
    set_hooks(finalizer=None)
    set_hooks(firstiter=None)
    decref(g)
    del g
    print("kept", len(saved))
    drive(saved[0].aclose())
    print("closed")
    decref(saved.pop())
    assert not heap.gc.tracked


def callbacks(model: bool, program: str) -> None:
    """Run the same setter and lifetime rows as the two evaluators and C++."""
    root = Path(__file__).resolve().parents[2]
    rows = runpy.run_path(str(root / "pipeline/tests/async_generator_hooks/callbacks.txt"))
    heap = Heap()
    hooks = AsyncGenHooks(heap, lambda exc, prefix, gen: report(exc, prefix))

    def create() -> RefAsyncGenerator:
        g = RefAsyncGenerator(hooks, None, lambda label, obj: None, qualname="stream")
        incref(g)
        return g

    def release(obj: RefObject) -> None:
        obj.traverse()  # Visiting the cached hook must also leave it alone.
        decref(obj)

    def first(callback: Callable[[RefAsyncGenerator], object]) -> RefObject:
        class First(RefObject):
            __call__ = staticmethod(callback)

        return First(cls, "first")

    def result() -> RefObject:
        value = RefObject(cls, "result")
        incref(value)  # The call returns an owned reference.
        return value

    cls = RefClass("Mark", attrs={"__del__": lambda obj: print("del", obj.tag)}, heap=heap, static=True)
    setter = hooks.set_hooks if model else sys.set_asyncgen_hooks
    make = create if model else rows["stream"]
    drop = release if model else rows["drop"]
    if program == "setters":
        get = (lambda: (hooks.firstiter, hooks.finalizer)) if model else sys.get_asyncgen_hooks
        rows["setters"](setter, get, make, drop)
    else:
        # Exercise both native Python destructors and the model's explicit counts.
        rows["lifetimes"](setter, make, drop, first if model and program != "host" else rows["make_first"],
                          result if model and program == "counted" else rows["Result"])
    assert not heap.gc.tracked


def handled(model: bool, counted: bool) -> None:
    """What sys.exception() shows to firstiter's destructor, to the destructor of a finaliser's result and to the report
    of a failing finaliser, outside a handler and inside one: the C releases firstiter and reports the finaliser's
    error with the error pending and in no handler of its own (review A174). And the chain of a hook's error: the C lets
    it pass with the context it was raised with, also where that is not the exception the caller handles (review A177)."""
    heap = Heap()
    state: dict[str, object] = {"fail": False}

    def chain(error: BaseException | None) -> str:
        names = []
        for _ in range(3):
            names.append(type(error).__name__)
            error = error.__context__ if error is not None else None
        return " ".join(names)

    def seen() -> str:
        return type(sys.exception()).__name__

    def reported(error: BaseException | None) -> None:
        print("report", chain(error), "seen", seen())

    hooks = AsyncGenHooks(heap, lambda exc, prefix, gen: reported(exc))

    async def stream() -> Any:
        yield 1

    def create() -> RefAsyncGenerator:
        g = RefAsyncGenerator(hooks, None, lambda label, obj: None, qualname="stream")
        incref(g)
        return g

    def callback(g: Any) -> None:
        setter(None, None)
        if state["fail"] == "old":               # an error that the exception the caller handles has as its context,
            try:                                 # raised where the chain of the handled one does not reach the caller's
                raise KeyError
            except KeyError as inner:
                inner.__context__ = None
                raise cast(BaseException, state["old"])  # noqa: B904 (the implicit chain is what is observed)
        if state["fail"]:
            try:
                raise KeyError
            except KeyError:
                raise StopIteration if state["fail"] == "stop" else LookupError  # noqa: B904 (the implicit chain is what is observed)

    class First:
        __call__ = staticmethod(callback)

        def __del__(self) -> None:
            print("first destroyed", seen())

    cls = RefClass("First", attrs={"__del__": lambda obj: print("first destroyed", seen())}, heap=heap, static=True)

    class Counted(RefObject):
        __call__ = staticmethod(callback)

    class Result:
        def __del__(self) -> None:
            print("result destroyed", seen())

    def last(g: Any) -> Any:
        print("last", seen())
        if state["fail"]:
            try:
                raise KeyError
            except KeyError:
                raise StopIteration if state["fail"] == "stop" else LookupError  # noqa: B904 (the implicit chain is what is observed)
        return Result()

    setter = hooks.set_hooks if model else sys.set_asyncgen_hooks
    make: Callable[[], Any] = create if model else stream
    release: Callable[[Any], None] = decref if model else (lambda obj: None)
    if not model:
        sys.unraisablehook = lambda event: reported(event.exc_value)

    def first_use() -> None:
        setter(Counted(cls) if model and counted else First(), None)
        g = make()
        try:
            d = g.__anext__()
        except (LookupError, StopIteration) as error:
            print("caught", seen(), "chain", chain(error))
            del error
            d = g.__anext__()
        try:
            d.send(None)
        except StopIteration:
            pass
        release(d)
        release(g)

    def finalised() -> None:
        setter(None, last)
        g = make()
        d = g.__anext__()
        try:
            d.send(None)
        except StopIteration:
            pass
        release(d)
        del d
        setter(None, None)
        release(g)
        del g
        print("after", seen())

    for attempt in (first_use, finalised):
        for state["fail"] in (False, True, "stop"):   # a StopIteration cannot go the way other errors go in the model
            print(attempt.__name__, "outside", state["fail"])
            attempt()
            try:
                raise ValueError
            except ValueError:
                print(attempt.__name__, "inside", state["fail"])
                attempt()
    old = LookupError()
    state["fail"], state["old"] = "old", old
    try:
        try:
            raise old
        except LookupError:
            raise ValueError  # noqa: B904 (the implicit chain is what is observed)
    except ValueError as outer:
        print("first_use inside old")
        first_use()
        print("outer", type(outer.__context__).__name__, outer.__context__ is old)
    del old
    state["old"] = None
    assert not heap.gc.tracked


def probes(model: bool) -> None:
    hook_owners(model)
    held_arguments(model)
    for cycle in (False, True):
        for action in ("untouched", "suspended", "pause"):
            case(model, cycle, "none", action)
        for hook in ("record", "keep", "raise"):
            case(model, cycle, hook, "suspended")
        case(model, cycle, "keep", "suspended", close=True)
        case(model, cycle, "keep", "pause", close=True)
        for hook in ("record", "keep"):
            case(model, cycle, hook, "control")
    for method in ("asend", "__anext__", "athrow", "aclose", "athrow0", "athrow4",
                   "athrow3", "asend0", "aclose1", "__anext__1"):
        case(model, False, "record", "call-" + method)
    case(model, False, "fail", "call-asend")
    case(model, False, "record", "manual")
    case(model, False, "record", "abandon")
    case(model, False, "none", "manual-pause")
    case(model, False, "swap", "suspended")
    case(model, False, "record", "untouched")
    case(model, False, "none", "call-asend")
    with warnings.catch_warnings():
        warnings.simplefilter("error", RuntimeWarning)
        case(model, False, "record", "abandon")
    group(model)


def sweep(model: bool) -> None:
    for args in product((False, True), ("none", "record", "keep", "raise"),
                        ("created", "suspended", "exhausted", "closed"),
                        ("none", "plain", "callback"), (False, True)):
        case(model, *args)


def trace(program: str, engine: str) -> list[str]:
    # Isolate the thread hooks, warning filters, automatic GC and tracebacks from pytest.
    root = Path(__file__).resolve().parents[2]
    result = subprocess.run(
        [sys.executable, "-P", "-s", "-m", "refmodel.tests.test_async_generator_cleanup", program, engine],
        cwd=root, env=dict(os.environ, PYTHONHASHSEED="0", PYTHONPATH=str(root)),
        capture_output=True, text=True,
    )
    assert result.returncode == 0 and not result.stderr, result.stderr
    return result.stdout.splitlines()


def test_cleanup() -> None:
    assert trace("probes", "cpython") == trace("probes", "model")


def test_cleanup_sweep() -> None:
    assert trace("sweep", "cpython") == trace("sweep", "model")


def test_hook_setters() -> None:
    assert trace("setters", "cpython") == trace("setters", "model")


def test_hook_results() -> None:
    expected = trace("lifetimes", "cpython")
    assert expected == trace("host", "model")
    assert expected == trace("lifetimes", "model")
    assert expected == trace("counted", "model")


def test_handled_exception() -> None:
    expected = trace("handled", "cpython")
    assert len(expected) == 44 and "report LookupError KeyError ValueError seen ValueError" in expected, expected
    assert "caught LookupError chain LookupError KeyError ValueError" in expected and "outer LookupError True" in expected
    assert "caught StopIteration chain StopIteration KeyError ValueError" in expected
    assert expected == trace("handled", "model")
    assert expected == trace("handled-counted", "model")


def program(name: str, engine: str) -> list[str]:
    root = Path(__file__).resolve().parents[2]
    result = subprocess.run(
        [sys.executable, "-P", "-s", str(Path(__file__).with_name(name)), engine],
        cwd=root, env=dict(os.environ, PYTHONHASHSEED="0", PYTHONPATH=str(root)),
        capture_output=True, text=True,
    )
    assert result.returncode == 0 and not result.stderr, result.stderr
    return result.stdout.splitlines()


HOOK_FAILURES = (
    ("hook_failure_lifetimes.txt", 123), ("hook_report_lifetimes.txt", 33), ("hook_error_contexts.txt", 6),
    ("hook_error_retained.txt", 4), ("hook_error_normalize.txt", 15), ("hook_error_graphs.txt", 2770),
    ("hook_failure_lives.txt", 172), ("hook_argument_ownership.txt", 6), ("hook_saved_exception.txt", 20),
    ("hook_saved_traceback.txt", 20), ("hook_stop_normalize.txt", 15), ("hook_error_remade.txt", 40),
    ("hook_reentry.txt", 638), ("hook_throw_arguments.txt", 12), ("hook_destructor_clears.txt", 48),
    ("hook_destructor_saves.txt", 16), ("hook_throw_warning.txt", 2), ("hook_throw_methods.txt", 96),
    ("hook_argument_owners.txt", 60), ("hook_saved_frames.txt", 36), ("hook_callable_shapes.txt", 18),
)


def test_hook_failures() -> None:
    """A failing hook, as programs four reviews wrote (A177, A179, A181, A183): what the saved error or its traceback alone
    keeps alive (the model's own frames held the argument, the cached finaliser and a failing finaliser, where the C has
    no frame), that the error goes on as it was raised (its chain, its class never asked, an attribute named
    `__context__` on its class never read, a StopIteration like any other), and that an exception or a traceback the
    hook itself saves keeps the caller's frame as long as it does under CPython, also when the hook succeeds."""
    for name, lines in HOOK_FAILURES:
        expected = program(name, "ref")
        assert len(expected) == lines, (name, len(expected))
        assert expected == program(name, "model"), name


def switched(replace: bool) -> None:
    heap = Heap()
    hooks = AsyncGenHooks(heap, lambda exc, prefix, gen: report(exc, prefix))
    calls: list[str] = []

    def old(gen: RefAsyncGenerator) -> None:
        calls.append("old")

    def new(gen: RefAsyncGenerator) -> None:
        calls.append("new")

    def switching(v: Any) -> None:
        taken(v)
        if v is old:
            hooks.set_hooks(new if replace else None, None)

    hooks.set_hooks(old, None)
    gen = RefAsyncGenerator(hooks, None, cast(Any, None), qualname="stream")
    incref(gen)
    taken = objects.incref
    objects.incref = switching
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            decref(gen.aclose())
    finally:
        objects.incref = taken
    assert calls == ["old"], (replace, calls)
    assert hooks.firstiter is (new if replace else None)
    decref(gen)
    hooks.set_hooks(None, None)
    assert not heap.gc.tracked


def test_hook_is_read_once() -> None:
    """The C reads firstiter once and holds it: hooks set between that read and the call do not change which hook runs
    (review A183). They are set here at the first moment a program's code could run after the read, when the count
    of the call has just been taken."""
    switched(False)
    switched(True)


def test_release_error_is_reported() -> None:
    """A consistency error of the model's met when the reference of firstiter's call is given back cannot be raised
    there, in a destructor of the host: the host reports it, once, as an error ignored in a destructor, and the tests
    that run a program take anything on stderr for a failure (reviews A183 and A184). The fault is made here by a hook
    that gives the call's reference back itself."""
    heap = Heap()
    hooks = AsyncGenHooks(heap, lambda exc, prefix, gen: report(exc, prefix))

    class Consumed(RefObject):
        def __call__(self, gen: RefAsyncGenerator) -> None:
            hooks.set_hooks(None, None)
            decref(self)

    hook = Consumed(RefClass("First", heap=heap, static=True))
    incref(hook)
    hooks.set_hooks(cast(Any, hook), None)
    decref(hook)
    gen = RefAsyncGenerator(hooks, None, cast(Any, None), qualname="stream")
    incref(gen)
    seen: list[object] = []
    reporter, sys.unraisablehook = sys.unraisablehook, lambda event: seen.append(event.exc_type)
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            decref(gen.aclose())
    finally:
        sys.unraisablehook = reporter
    assert seen == [ModelError], seen


if __name__ == "__main__":
    gc.disable()
    sys.unraisablehook = unraisable
    warnings.simplefilter("always")
    warnings.showwarning = warning
    if len(sys.argv) == 1:
        test_cleanup()
        test_cleanup_sweep()
        test_hook_setters()
        test_hook_results()
        test_handled_exception()
        test_hook_failures()
        test_hook_is_read_once()
        test_release_error_is_reported()
    elif sys.argv[1] in ("setters", "lifetimes", "host", "counted"):
        callbacks(sys.argv[2] == "model", sys.argv[1])
    elif sys.argv[1] in ("handled", "handled-counted"):
        handled(sys.argv[2] == "model", sys.argv[1] == "handled-counted")
    else:
        (probes if sys.argv[1] == "probes" else sweep)(sys.argv[2] == "model")
