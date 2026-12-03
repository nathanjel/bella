# clause: C-7-104
# spec: section 7
# status: P1
# source: Modules/_io/textio.c (_io_TextIOWrapper_reconfigure_impl, textiowrapper_change_encoding, set_newline,
#         convert_optional_bool, _textiowrapper_fix_encoder_state; textiowrapper_read_chunk's size hint)
"""Review R51 (RL-1147, the author's decision of 2026-12-03 to do `reconfigure` now; RL-1136): TextIOWrapper.reconfigure as
CPython's: the arguments' types, the refusal to change the encoding or newline once something was read, line_buffering and
write_through, a flush first, the newline and the encoding set anew (the encoder's state after the start of the stream);
sys.stdout reconfigured. And a text file read with read(sys.maxsize) reads it all, as CPython does on x86-64 (its size hint's
cast past the range is negative there, and the chunk size is used) when what is left rounds to 2**63, and a longer
file asks the buffer for that many bytes, a MemoryError (RL-1136)."""
import io
import os
import sys
import tempfile
from collections.abc import Callable


def show(label: str, f: Callable[[], object]) -> None:
    try:
        print(label, f())
    except Exception as e:  # noqa: BLE001  # the row shows what any raise is
        print(label, type(e).__name__)


def wrapper(data: bytes = b"") -> io.TextIOWrapper:
    return io.TextIOWrapper(io.BytesIO(data), encoding="utf-8")


def encoding_change() -> object:
    t = wrapper()
    t.write("é")
    t.reconfigure(encoding="latin-1")
    t.write("é")
    t.flush()
    buffer = t.buffer
    assert isinstance(buffer, io.BytesIO)
    return t.encoding, t.errors, buffer.getvalue()


def errors_change() -> object:
    t = wrapper()
    t.reconfigure(encoding="ascii", errors="replace")
    t.write("aé")
    t.flush()
    buffer = t.buffer
    assert isinstance(buffer, io.BytesIO)
    return t.encoding, t.errors, buffer.getvalue()


def newline_change() -> object:
    t = wrapper()
    t.reconfigure(newline="\r\n")
    t.write("a\nb\n")
    t.flush()
    buffer = t.buffer
    assert isinstance(buffer, io.BytesIO)
    return buffer.getvalue()


def after_read() -> object:
    t = wrapper(b"abc\ndef\n")
    t.readline()
    out: list[object] = []
    for kwds in ({"encoding": "latin-1"}, {"newline": None}, {"errors": "strict"}):
        try:
            t.reconfigure(**kwds)
            out.append("ok")
        except io.UnsupportedOperation as e:
            out.append(type(e).__name__)
    t.reconfigure(line_buffering=True, write_through=1)  # type: ignore[arg-type]  # an int, as the C takes it
    out.append((t.line_buffering, t.write_through))
    return out


def bad_arguments() -> object:
    t = wrapper()
    out: list[str] = []
    for kwds in ({"encoding": 1}, {"errors": b"x"}, {"newline": 2}, {"newline": "x"}, {"line_buffering": "yes"},
                 {"line_buffering": 1.5}, {"encoding": "no-such-codec"}, {"other": 1}):
        try:
            t.reconfigure(**kwds)
            out.append("ok")
        except Exception as e:  # noqa: BLE001
            out.append(type(e).__name__)
    try:
        t.reconfigure("utf-8")  # type: ignore[call-arg]
    except TypeError as e:
        out.append(type(e).__name__)
    return out, t.encoding


def utf16_after_start() -> object:
    t = io.TextIOWrapper(io.BytesIO(), encoding="utf-8")
    t.write("a")
    t.reconfigure(encoding="utf-16")
    t.write("b")
    t.flush()
    buffer = t.buffer
    assert isinstance(buffer, io.BytesIO)
    return buffer.getvalue()


show("encoding", encoding_change)
show("errors", errors_change)
show("newline", newline_change)
show("after a read", after_read)
show("bad arguments", bad_arguments)
show("utf-16 after the start", utf16_after_start)
stdout = sys.stdout
assert isinstance(stdout, io.TextIOWrapper)
stdout.reconfigure(line_buffering=True)
print("stdout", stdout.line_buffering, stdout.encoding)
stdout.reconfigure(line_buffering=False)


def whole_read(lines: int) -> object:
    with tempfile.TemporaryDirectory() as tmp:
        path = os.path.join(tmp, "t.txt")
        with open(path, "w", encoding="utf-8") as f:
            f.write("abc\n" * lines)
        with open(path, "rb") as f:
            data = f.read(-1)
        with open(path, encoding="utf-8") as f:
            try:
                text = f.read(sys.maxsize)
            except MemoryError:
                return "MemoryError", len(data)
        return len(text), text[:4], len(data)


show("whole read, short", lambda: whole_read(50))
show("whole read, long", lambda: whole_read(3000))
