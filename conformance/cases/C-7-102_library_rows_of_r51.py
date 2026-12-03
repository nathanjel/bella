# clause: C-7-102
# spec: section 7
# status: P1
# source: Lib/collections/__init__.py (namedtuple's checks of the type name), Modules/itertoolsmodule.c (itertools_count_impl:
#         PyNumber_Check), Modules/_struct.c (init_endian_tables: nu_float for '<' and '='), Modules/_io/stringio.c (write_str,
#         STATE_ACCUMULATING, realize), Lib/logging/__init__.py (Handler.handleError)
"""Review R51 (RL-1138, RL-1145, RL-1146, RL-1144, RL-1149). A literal namedtuple whose type name is no identifier, or is a
keyword, raises its ValueError when the program runs, where the program can catch it. itertools.count takes a complex start
and step. struct's native and little-endian float conversion quiets a signalling NaN; big-endian keeps it. A StringIO that
is written to at its end a great many times stays fast and keeps its text through reads, seeks, overwrites and truncations.
A logging call whose message fails to format is reported, and the program goes on."""
import io
import itertools
import logging
import os
import struct
import sys
from collections import namedtuple
from collections.abc import Callable


def show(label: str, f: Callable[[], object]) -> None:
    try:
        print(label, f())
    except Exception as e:  # noqa: BLE001  # the row shows what any raise is
        print(label, type(e).__name__)


def bad_type_name() -> object:
    try:
        namedtuple("1Q", "a b")  # noqa: PYI024
    except ValueError as e:
        return type(e).__name__
    return "made"


def keyword_type_name() -> object:
    try:
        namedtuple("class", "a")  # noqa: PYI024
    except ValueError as e:
        return type(e).__name__
    return "made"


Good = namedtuple("Good", "a b")  # noqa: PYI024
show("bad type name", bad_type_name)
show("keyword type name", keyword_type_name)
show("good", lambda: Good(1, 2))
show("count complex", lambda: (list(itertools.islice(itertools.count(1 + 2j, 1j), 3)), repr(itertools.count(1 + 2j, 1j))))
show("count complex start", lambda: list(itertools.islice(itertools.count(2j), 2)))
signalling = bytes.fromhex("0100807f")
for fmt in ("<f", "=f", "@f"):
    value = struct.unpack(fmt, signalling)[0]
    show(fmt, lambda: (struct.pack("<d", value).hex(), struct.pack("<f", value).hex()))  # noqa: B023
big = struct.unpack(">f", signalling[::-1])[0]
show(">f", lambda: (struct.pack("<d", big).hex(), struct.pack("<f", big).hex()))
show("unpack_from", lambda: struct.pack("<f", struct.unpack_from("<f", b"x" + signalling, 1)[0]).hex())


def many_writes() -> object:
    s = io.StringIO()
    for i in range(200000):
        s.write(f"line {i}\n")
    text = s.getvalue()
    return len(text), text[:14], text[-12:], s.tell()


def mixed_stream() -> object:
    s = io.StringIO("start\n")
    out: list[object] = []
    s.seek(0, 2)
    for word in ("one ", "two ", "three\n"):
        s.write(word)
    out.append(s.tell())
    s.seek(0)
    out.append(s.readline())
    out.append(s.read(4))
    s.seek(0, 2)
    s.write("tail")
    s.seek(6)
    s.write("ONE")
    out.append(s.getvalue())
    s.seek(0, 2)
    s.write("more")
    out.append(s.truncate(10))
    out.append(s.getvalue())
    s.write("end")
    s.seek(20)
    s.write("x")
    out.append(repr(s.getvalue()))
    copy = io.StringIO()
    copy.__setstate__(s.__getstate__())  # type: ignore[attr-defined]
    copy.write("!")
    out.append(repr(copy.getvalue()))
    lines = io.StringIO()
    for i in range(3):
        print("row", i, file=lines)
    lines.seek(0)
    out.append([line for line in lines])
    return out


show("many writes", many_writes)
show("mixed stream", mixed_stream)


def logging_error() -> object:
    captured = io.StringIO()
    held = sys.stderr
    sys.stderr = captured
    try:
        logging.warning("value %d", "not a number")
    finally:
        sys.stderr = held
    text = captured.getvalue()
    calls = [line.split('"')[1] for line in text.splitlines() if line.startswith('  File "')]
    stack = text.split("Call stack:\n", 1)[1] if "Call stack:\n" in text else ""
    callers = [os.path.basename(line.split('"')[1]) + ":" + line.split(", in ")[-1]
               for line in stack.splitlines() if line.startswith('  File "')]
    return (text.startswith("--- Logging error ---\n"), len(calls) > 0, callers[-2:],
            [line for line in text.splitlines() if line.startswith(("Message:", "Arguments:"))])


show("logging error", logging_error)
print("went on")
