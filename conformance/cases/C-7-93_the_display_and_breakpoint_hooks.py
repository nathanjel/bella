# clause: C-7-93
# spec: section 7 (the sys surface), D-11 (breakpoint)
# status: P1
# source: Python/sysmodule.c (sys_displayhook, sys_displayhook_unencodable, sys_breakpointhook), Python/bltinmodule.c
#         (builtin_breakpoint), Objects/fileobject.c (PyFile_WriteObject)
"""sys.displayhook and sys.breakpointhook (Question 76: A). The display hook shows nothing for None; for anything else it sets
builtins._ to None, writes the repr to sys.stdout (the stream's write looked up before the repr is made) and a newline, then
sets _ to the value. Without a stdout, or with None there, it raises RuntimeError, and so it does, None or not, when
sys.modules has no builtins. A repr the stream cannot encode is made again, encoded with backslashreplace and handed to the
stream's buffer, or decoded and written to the stream where it has none. breakpoint() calls whatever sys.breakpointhook is
with its arguments and gives back what it returns; RuntimeError without one. __displayhook__ and __breakpointhook__ are the
hooks sys started with; the default breakpoint hook does nothing under PYTHONBREAKPOINT=0."""
import builtins
import os
import sys
from collections.abc import Callable

LOG: list[str] = []


class Logged:
    """An object whose repr notes that it was made, and what builtins._ was then."""

    def __init__(self, text: str) -> None:
        self.text = text

    def __repr__(self) -> str:
        LOG.append("repr, _ is " + type(builtins.__dict__.get("_")).__name__)
        return self.text


class Failing:
    def __repr__(self) -> str:
        raise ZeroDivisionError


class Buffer:
    def write(self, data: bytes) -> int:
        LOG.append("buffer.write " + ascii(data))
        return len(data)


class Stream:
    """A text stream that notes its writes; `strict` ones refuse what their encoding cannot hold, as a strict TextIOWrapper does."""

    def __init__(self, encoding: str = "utf-8", buffer: Buffer | None = None, broken: bool = False) -> None:
        self.encoding = encoding
        self.broken = broken
        if buffer is not None:
            self.buffer = buffer

    @property
    def write(self) -> Callable[[str], int]:
        LOG.append("write looked up")
        return self._write

    def _write(self, text: str) -> int:
        if self.broken:
            raise OSError("the write failed")
        text.encode(self.encoding)
        LOG.append("write " + ascii(text))
        return len(text)


def attempt(thunk: Callable[[], object]) -> str:
    try:
        result = thunk()
    except Exception as exc:  # noqa: BLE001  # which exception, by class
        return type(exc).__name__
    return ascii(result)


def shown(value: object, stream: object = None) -> tuple[str, list[str], str]:
    """sys.displayhook(value) with sys.stdout replaced: the result or the exception's class, the log, and builtins._ after."""
    LOG.clear()
    builtins._ = "before"  # type: ignore[attr-defined]
    kept = sys.stdout
    sys.stdout = stream if stream is not None else Stream()
    try:
        result = attempt(lambda: sys.displayhook(value))
    finally:
        sys.stdout = kept
    after = builtins.__dict__.get("_", "unset")
    return result, list(LOG), "the value" if after is value and value is not None else ascii(after)


for name in ("displayhook", "breakpointhook"):
    hook = getattr(sys, name)
    print(name, hook is getattr(sys, "__" + name + "__"), type(hook).__name__, hook.__name__, hook.__qualname__, hook.__module__,
          hook.__self__ is sys)
print("None:", shown(None))
print("an int:", shown(42))
print("a str:", shown("a'b"))
print("a repr that notes:", shown(Logged("<logged>")))
print("a repr that fails:", shown(Failing()))
print("a write that fails:", shown(7, Stream(broken=True)))
print("unencodable, with a buffer:", shown(Logged("café"), Stream("ascii", Buffer())))
print("unencodable, without one:", shown(Logged("café"), Stream("ascii")))
print("unencodable, a str:", shown("é", Stream("ascii", Buffer())))
print("arguments:", attempt(lambda: sys.displayhook()), attempt(lambda: sys.displayhook(1, 2)),  # type: ignore[call-arg]
      attempt(lambda: sys.displayhook(object=1)))  # type: ignore[call-arg]

kept = sys.stdout
del sys.stdout
lost_stdout = attempt(lambda: sys.displayhook(1)), attempt(lambda: sys.displayhook(None))
sys.stdout = None
none_stdout = attempt(lambda: sys.displayhook(1)), attempt(lambda: sys.displayhook(None))
sys.stdout = kept
print("without a stdout:", lost_stdout, "with None there:", none_stdout)
own = sys.modules.pop("builtins")
lost_builtins = attempt(lambda: sys.displayhook(1)), attempt(lambda: sys.displayhook(None))
sys.modules["builtins"] = own
print("without builtins in sys.modules:", lost_builtins)
sys.displayhook = lambda value: LOG.append("the program's display hook")
print("replaced:", sys.displayhook is not sys.__displayhook__)
sys.displayhook = sys.__displayhook__

sys.breakpointhook = lambda *args, **kws: ("the program's hook", args, kws)
print("breakpoint, a hook of the program's:", breakpoint(), breakpoint(1, 2, key=3))  # type: ignore[func-returns-value]
sys.breakpointhook = None  # type: ignore[assignment]
print("breakpoint, None as the hook:", attempt(lambda: breakpoint()))
del sys.breakpointhook
print("breakpoint, no hook:", attempt(lambda: breakpoint()))
sys.breakpointhook = sys.__breakpointhook__
os.environ["PYTHONBREAKPOINT"] = "0"
print("the default hook, switched off:", sys.breakpointhook(), sys.__breakpointhook__(1, key=2), breakpoint())  # type: ignore[func-returns-value]
del os.environ["PYTHONBREAKPOINT"]
