# clause: C-7-99
# spec: section 7 (Development: logging)
# status: P1
# source: Lib/logging/__init__.py (Formatter, PercentStyle, StrFormatStyle, StringTemplateStyle, BufferingFormatter, Filter,
#         Filterer, Handler, StreamHandler, FileHandler, NullHandler, LoggerAdapter, lastResort, basicConfig)
"""logging's handlers and formatters. A Formatter in each of its three styles, with its validation, its defaults, a date
format and a converter (records made with a fixed time, so the time printed is the same at every run), an exception and the
cache of its text, and a BufferingFormatter's header and footer; filters by name and by callable, one that hands back a new
record; a handler's level, its formatter, a StreamHandler's terminator and setStream, a FileHandler writing a file (and one
that waits for its first record), a NullHandler; the hierarchy's levels and propagation, a LoggerAdapter's extra, the last
resort when no handler exists, and basicConfig. What a traceback says of files and lines differs by where the case runs:
the case keeps its last line."""
import io
import logging
import os
import sys
import tempfile
import time
from collections.abc import Callable


def attempt(thunk: Callable[[], object]) -> str:
    try:
        result = thunk()
    except Exception as exc:  # noqa: BLE001  # which exception, by class
        return type(exc).__name__
    return ascii(result)


def record(msg: str = "the message %s", args: tuple[object, ...] = ("arg",), level: int = logging.WARNING, **extra: object) -> logging.LogRecord:
    """A record as a call at line 7 of module mod would make it, at a fixed time."""
    made = logging.LogRecord("app.part", level, "/somewhere/mod.py", 7, msg, args, None, func="fn")
    made.created, made.msecs, made.relativeCreated = 86400.25, 250.0, 1000.0
    for key, value in extra.items():
        setattr(made, key, value)
    return made


def fmt(formatter: logging.Formatter, rec: logging.LogRecord | None = None) -> str:
    return formatter.format(rec if rec is not None else record())


fields = "%(name)s|%(levelname)s|%(levelno)d|%(pathname)s|%(filename)s|%(module)s|%(lineno)d|%(funcName)s|%(message)s|%(msecs)d"
print("percent:", fmt(logging.Formatter(fields)))
print("brace:", fmt(logging.Formatter("{levelname:>8}:{name}:{message!r}", style="{")))
print("dollar:", fmt(logging.Formatter("$levelname/$name/${message}", style="$")))
print("default:", fmt(logging.Formatter()), logging.Formatter.default_time_format, logging.Formatter.default_msec_format)
gmt = logging.Formatter("%(asctime)s %(message)s", datefmt="%Y-%m-%d %H:%M:%S")
gmt.converter = time.gmtime
plain_gmt = logging.Formatter("%(asctime)s")
plain_gmt.converter = time.gmtime
print("times:", fmt(gmt), fmt(plain_gmt), gmt.formatTime(record(), "%H:%M"), gmt.usesTime(), logging.Formatter("%(message)s").usesTime())
print("validation:", attempt(lambda: logging.Formatter("%(message)")), attempt(lambda: logging.Formatter("{message", style="{")),
      attempt(lambda: logging.Formatter("no fields", style="{")), attempt(lambda: logging.Formatter("x", style="!")),  # type: ignore[arg-type]
      attempt(lambda: fmt(logging.Formatter("%(message)", validate=False))))
print("defaults:", fmt(logging.Formatter("%(message)s [%(user)s]", defaults={"user": "nobody"})),
      fmt(logging.Formatter("%(message)s [%(user)s]", defaults={"user": "nobody"}), record(user="ann")),
      attempt(lambda: fmt(logging.Formatter("%(message)s [%(user)s]"))))
try:
    raise ValueError("the program's own")
except ValueError:
    with_exc = record(exc_info=sys.exc_info())
plain = logging.Formatter("%(levelname)s %(message)s")
text = plain.format(with_exc)
print("exception:", text.splitlines()[0], text.splitlines()[-1], with_exc.exc_text is not None and with_exc.exc_text.splitlines()[-1],
      plain.format(with_exc) == text)
print("message args:", fmt(plain, record("%d of %d", (1, 2))), fmt(plain, record("%(a)s", ({"a": "mapped"},))),
      fmt(plain, record("no args", ())), attempt(lambda: fmt(plain, record("%d", ("x",)))))
buffered = logging.BufferingFormatter(logging.Formatter("<%(message)s>"))
buffered.formatHeader = lambda records: f"[{len(records)}]"  # type: ignore[method-assign]
print("buffering:", buffered.format([record("a", ()), record("b", ())]), ascii(logging.BufferingFormatter().format([])))

name_filter = logging.Filter("app")
print("filter by name:", [bool(name_filter.filter(record())), bool(logging.Filter("app.part").filter(record())),
                          bool(logging.Filter("ap").filter(record())), bool(logging.Filter("").filter(record()))])
stream = io.StringIO()
handler = logging.StreamHandler(stream)
handler.setFormatter(logging.Formatter("%(levelname)s:%(message)s"))
handler.addFilter(lambda rec: rec.levelno != logging.INFO)
handler.addFilter(lambda rec: logging.makeLogRecord({**rec.__dict__, "msg": rec.msg.upper(), "args": ()}) if "swap" in rec.msg else True)
log = logging.getLogger("case")
log.propagate = False
log.setLevel(logging.DEBUG)
log.addHandler(handler)
log.debug("debug %s", 1)
log.info("info is filtered")
log.warning("swap me")
handler.setLevel(logging.ERROR)
log.warning("below the handler")
log.error("error")
handler.terminator = " | "
log.critical("joined")
old = handler.setStream(io.StringIO())
print("stream:", ascii(stream.getvalue()), old is stream, handler.setStream(handler.stream) is None)
print("levels:", log.getEffectiveLevel(), log.isEnabledFor(logging.DEBUG), logging.getLevelName(logging.WARNING), logging.getLevelName(15),
      logging.getLevelName("ERROR"), sorted(logging.getLevelNamesMapping().items())[:3])
with tempfile.TemporaryDirectory() as tmp:
    path = os.path.join(tmp, "out.log")
    waiting = logging.FileHandler(path, mode="w", encoding="utf-8", delay=True)
    print("file, before a record:", os.path.exists(path), waiting.stream)
    waiting.setFormatter(logging.Formatter("%(name)s %(message)s"))
    child = log.getChild("file")
    child.addHandler(waiting)
    child.warning("café written")
    waiting.close()
    with open(path, encoding="utf-8") as f:
        print("file, after:", ascii(f.read()), os.path.basename(waiting.baseFilename), waiting.mode, waiting.encoding)
    child.removeHandler(waiting)
null = logging.getLogger("null")
null.addHandler(logging.NullHandler())
null.propagate = False
null.error("nowhere")
print("hierarchy:", logging.getLogger("a.b").parent is logging.getLogger("a"), logging.getLogger("a").getChild("b") is logging.getLogger("a.b"),
      logging.getLogger().name, logging.getLogger("a.b.c").getEffectiveLevel(), [h.name for h in log.handlers])
adapter_stream = io.StringIO()
adapted = logging.getLogger("adapted")
adapted.propagate = False
adapter_handler = logging.StreamHandler(adapter_stream)
adapter_handler.setFormatter(logging.Formatter("%(user)s %(message)s"))
adapted.addHandler(adapter_handler)
adapter = logging.LoggerAdapter(adapted, {"user": "ann"})
adapter.warning("via the adapter")
merging = logging.LoggerAdapter(adapted, {"user": "bob"}, merge_extra=True)
merging.warning("merged", extra={"user": "carl"})
print("adapter:", ascii(adapter_stream.getvalue()), adapter.process("m", {}), merging.process("m", {"extra": {"x": 1}}))
saved = sys.stderr
sys.stderr = io.StringIO()
logging.getLogger("unhandled").warning("to the last resort")
logging.getLogger("unhandled").info("below it")
caught = sys.stderr.getvalue()
sys.stderr = saved
print("last resort:", ascii(caught), logging.lastResort.level)  # type: ignore[union-attr]
root_stream = io.StringIO()
logging.basicConfig(stream=root_stream, format="%(levelname)s %(name)s %(message)s", level=logging.INFO, force=True)
logging.getLogger("configured").info("through the root")
logging.info("the module's own function")
print("basicConfig:", ascii(root_stream.getvalue()), len(logging.getLogger().handlers), attempt(lambda: logging.basicConfig(stream=root_stream, filename="x")))  # type: ignore[call-overload]
