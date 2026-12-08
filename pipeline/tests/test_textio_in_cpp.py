"""io.TextIOWrapper and io.IncrementalNewlineDecoder in C++, as Modules/_io/textio.c has them (D15 (b), the write path's last step).

What a program sees of them: construction and its checks (the encoding, a codec that is not a text encoding, errors, newline,
the buffer's abilities, the parsers), writes (each newline mode's translation, line buffering, write_through, the pending
octets, a non-str), reads (read with its sizes, readline with its limit, iteration, each newline mode, decoders that keep
state: UTF-8 split across chunks, UTF-16's BOM), tell and seek with their cookies and refusals, truncate, detach, the closed
and uninitialised states, close and the finaliser, the attributes (name, mode, buffer, encoding, errors, newlines,
line_buffering, write_through, _CHUNK_SIZE), reconfigure, the repr and its guard, a subclass's readline in iteration, the
dict and weak references, each method's argument checks, the types' attributes, the newline decoder's decode, state,
reset and newlines, and the C's own rules where a codec of the program's reaches them. The default encoding is never printed: CPython run plainly and the compiled program's UTF-8 mode (D-15)
name it differently; and the codecs are the phase-1 set's (D-20: rot13 or cp1252 is an unknown encoding there).
"""

from __future__ import annotations

from pipeline.tests.test_compiled import same

ROWS = r'''
import copy
import gc
import io
import os
import re
import warnings
import weakref
from io import BufferedRandom, BufferedReader, BufferedWriter, BytesIO, FileIO, IncrementalNewlineDecoder, TextIOWrapper


def masked(text):                               # a descriptor's number, an object's address
    return re.sub(r" at 0x[0-9a-f]+", "", re.sub(r"(fd|name)=\d+", r"\1=N", text))


def show(label, f):
    try:
        print(label, "->", masked(repr(f())))
    except Exception as e:
        context = "" if e.__context__ is None or e.__suppress_context__ else " context=" + type(e.__context__).__name__
        print(label, "->", type(e).__name__, masked(str(e)) + context)


work = "run-%d" % os.getpid()                   # both runs share the directory: each works in one of its own
os.mkdir(work)
os.chdir(work)


def text(data=b"", **kw):
    return TextIOWrapper(BytesIO(data), **{"encoding": "utf-8", **kw})


# construction
for label, make in (("utf-8", lambda: text()), ("latin-1", lambda: text(encoding="latin-1")), ("ascii", lambda: text(encoding="ascii")),
                    ("utf-16", lambda: text(encoding="utf-16")), ("utf-32", lambda: text(encoding="utf-32")),
                    ("unknown", lambda: text(encoding="nope")), ("encoding int", lambda: text(encoding=5)),
                    ("encoding nul", lambda: text(encoding="utf\0-8")), ("errors", lambda: text(errors="replace")),
                    ("errors int", lambda: text(errors=5)), ("errors unknown", lambda: text(errors="nope")),
                    ("errors nul", lambda: text(errors="st\0rict")), ("newline none", lambda: text(newline=None)),
                    ("newline empty", lambda: text(newline="")), ("newline cr", lambda: text(newline="\r")),
                    ("newline crlf", lambda: text(newline="\r\n")), ("newline bad", lambda: text(newline="x")),
                    ("newline int", lambda: text(newline=5)), ("newline nul", lambda: text(newline="\n\0")),
                    ("line buffering", lambda: text(line_buffering=True)), ("write through", lambda: text(write_through=1)),
                    ("positional", lambda: TextIOWrapper(BytesIO(), "utf-8", "strict", None, True, False)),
                    ("too many", lambda: TextIOWrapper(BytesIO(), "utf-8", "strict", None, True, False, 1)),
                    ("unknown kw", lambda: TextIOWrapper(BytesIO(), encodin="utf-8")), ("no buffer", lambda: TextIOWrapper()),
                    ("buffer not io", lambda: TextIOWrapper(5, encoding="utf-8")),
                    ("reader", lambda: TextIOWrapper(BufferedReader(FileIO(__file__ if False else os.devnull)), encoding="utf-8")),
                    ("writer", lambda: TextIOWrapper(BufferedWriter(FileIO(os.devnull, "w")), encoding="utf-8"))):
    def made():
        t = make()
        return (type(t).__name__, t.encoding, t.errors, t.line_buffering, t.write_through, t.newlines, t.readable(), t.writable(),
                t.seekable(), t._CHUNK_SIZE > 0)
    show("new " + label, made)

# writes and each newline mode
for newline in (None, "", "\n", "\r", "\r\n"):
    b = BytesIO()
    t = TextIOWrapper(b, encoding="utf-8", newline=newline)
    t.write("a\nb\r\nc\rd")
    t.flush()
    print("write", repr(newline), b.getvalue())
b = BytesIO()
t = TextIOWrapper(b, encoding="utf-8", line_buffering=True)
print("line buffered", t.write("abc"), b.getvalue(), t.write("d\ne"), b.getvalue(), t.write("\r"), b.getvalue())
b = BytesIO()
t = TextIOWrapper(b, encoding="utf-8", write_through=True)
print("write through", t.write("xy"), b.getvalue())
b = BytesIO()
t = TextIOWrapper(b, encoding="latin-1")
print("latin", t.write("é"), t.write("x" * 9000) > 0, len(b.getvalue()))
t.flush()
print("latin flushed", len(b.getvalue()), b.getvalue()[:3])
for label, call in (("write bytes", lambda: t.write(b"x")), ("write int", lambda: t.write(5)), ("write none", lambda: t.write()),
                    ("write kw", lambda: t.write(text="x")), ("write 2", lambda: t.write("a", "b")),
                    ("encode error", lambda: t.write("€")), ("surrogate", lambda: text().write("\udc80"))):
    show(label, call)
t = text(errors="replace")
t.write("€\udc80")
t.flush()
print("replaced", t.buffer.getvalue())
t = TextIOWrapper(BytesIO(), encoding="utf-16")
t.write("ab")
t.write("c")
t.flush()
print("utf-16 bom once", t.buffer.getvalue())

# reads
data = "line one\nline two\r\nthree\rfour\n€uro\n".encode("utf-8")
for newline in (None, "", "\n", "\r", "\r\n"):
    t = TextIOWrapper(BytesIO(data), encoding="utf-8", newline=newline)
    print("read", repr(newline), repr(t.read()), repr(t.newlines))
    t.seek(0)
    print("lines", repr(newline), list(t))
t = TextIOWrapper(BytesIO(data), encoding="utf-8")
print("sizes", repr(t.read(3)), repr(t.read(0)), repr(t.read(None)[:5]), repr(t.read(-1)), repr(t.read()))
t.seek(0)
print("readline", repr(t.readline()), repr(t.readline(4)), repr(t.readline(-1)), repr(t.readline(0)), t.readlines())
for label, call in (("read str", lambda: t.read("x")), ("read big", lambda: t.read(2**70)), ("readline str", lambda: t.readline("x")), ("readline none", lambda: t.readline(None)),
                    ("read 2", lambda: t.read(1, 2)), ("read kw", lambda: t.read(size=1))):
    show(label, call)
t = TextIOWrapper(BytesIO("é€😀".encode("utf-8") * 3), encoding="utf-8")
t._CHUNK_SIZE = 1
print("split chunks", [t.read(1) for _ in range(10)], t.tell())
t = TextIOWrapper(BytesIO("ab\ncd".encode("utf-16")), encoding="utf-16")
print("utf-16 read", repr(t.read(2)), t.tell() > 0, repr(t.read()))
t = TextIOWrapper(BytesIO(b"ab\xffcd"), encoding="utf-8")
show("decode error", lambda: t.read())
t = TextIOWrapper(BytesIO(b"ab\xffcd"), encoding="utf-8", errors="surrogateescape")
print("surrogateescape", ascii(t.read()))

# tell and seek
t = TextIOWrapper(BytesIO("héllo\nwörld\n".encode("utf-8")), encoding="utf-8")
print("tell", t.tell(), repr(t.read(2)), t.tell(), repr(t.readline()), t.tell())
pos = t.tell()
print("seek back", repr(t.read(3)), t.seek(pos), repr(t.read(3)), t.seek(0, 2), t.seek(0, 1), t.seek(0))
for label, call in (("seek cur", lambda: t.seek(1, 1)), ("seek end", lambda: t.seek(1, 2)), ("seek whence", lambda: t.seek(0, 3)),
                    ("seek neg", lambda: t.seek(-1)), ("seek str", lambda: t.seek("x")), ("seek float", lambda: t.seek(1.5)),
                    ("seek huge", lambda: t.seek(2**200)), ("seek 0", lambda: t.seek()), ("seek 3", lambda: t.seek(0, 1, 2)),
                    ("tell 1", lambda: t.tell(1))):
    show(label, call)
t.seek(0)
it = iter(t)
next(it)
show("tell after next", lambda: t.tell())
show("seek after next", lambda: t.seek(0))
t = TextIOWrapper(BytesIO("ab\ncd\n".encode("utf-16")), encoding="utf-16")
t.readline()
p = t.tell()
print("utf-16 tell", repr(t.readline()), t.seek(p), repr(t.readline()))
r, w = os.pipe()
t = TextIOWrapper(FileIO(r, "r"), encoding="utf-8")
show("unseekable tell", lambda: t.tell())
show("unseekable seek", lambda: t.seek(0))
t.close()
os.close(w)
t = text()
t.write("abc")
print("tell pending", t.tell(), t.seek(0), repr(t.read()))
print("truncate", t.truncate(1), t.seek(0), repr(t.read()), t.truncate(), t.tell())
show("truncate str", lambda: t.truncate("x"))

# detach, uninitialised, closed
t = text(b"abc")
buf = t.detach()
print("detached", type(buf).__name__, masked(repr(t)))
for name in ("read", "readline", "write", "tell", "seek", "flush", "close", "detach", "fileno", "isatty", "readable", "writable",
             "seekable", "truncate"):
    args = {"write": ("x",), "seek": (0,)}.get(name, ())
    show("detached " + name, lambda: getattr(t, name)(*args))
for name in ("closed", "name", "encoding", "errors", "newlines", "buffer", "line_buffering", "_CHUNK_SIZE"):
    show("detached " + name, lambda: getattr(t, name))
u = TextIOWrapper.__new__(TextIOWrapper)
show("uninit repr", lambda: repr(u))
for name in ("read", "write", "tell", "close", "closed", "encoding", "buffer", "_CHUNK_SIZE", "line_buffering"):
    show("uninit " + name, lambda: getattr(u, name)("x") if name == "write" else getattr(u, name)() if name in ("read", "tell", "close") else getattr(u, name))
t = text(b"abc")
t.close()
t.close()
for name in ("read", "readline", "write", "tell", "seek", "flush", "truncate", "fileno", "readable"):
    args = {"write": ("x",), "seek": (0,)}.get(name, ())
    show("closed " + name, lambda: getattr(t, name)(*args))
print("closed attrs", t.closed, t.encoding, t.line_buffering)
show("closed next", lambda: next(t))


class FailFlush(BytesIO):
    def flush(self):
        raise KeyError("flush")


class FailClose(BytesIO):
    def close(self):
        super().close()
        raise KeyError("close")


for label, make in (("close flush fails", lambda: TextIOWrapper(FailFlush(), encoding="utf-8")),
                    ("close raw fails", lambda: TextIOWrapper(FailClose(), encoding="utf-8"))):
    t = make()
    show(label, lambda: t.close())
    print("  after", t.buffer.closed)

# attributes, the repr, reconfigure
f = open("named.txt", "w", encoding="utf-8")
print("repr", masked(repr(f)), f.name, f.mode, type(f.buffer).__name__, f.encoding, f.errors, f.line_buffering, f.write_through)
f.mode = "custom"
print("repr mode", masked(repr(f)))
f.close()
t = text()
print("repr plain", masked(repr(t)))
t.buffer.name = 7
print("repr fd", masked(repr(t)))
for name, value in (("_CHUNK_SIZE", 0), ("_CHUNK_SIZE", -1), ("_CHUNK_SIZE", "x"), ("_CHUNK_SIZE", 2**70), ("_CHUNK_SIZE", 16),
                    ("encoding", "x"), ("newlines", "x"), ("buffer", None), ("line_buffering", True), ("closed", True)):
    show("set " + name + " " + repr(value), lambda: (setattr(t, name, value), getattr(t, name))[1])
show("del chunk", lambda: delattr(t, "_CHUNK_SIZE"))


class Loop(TextIOWrapper):
    pass


lp = Loop(BytesIO(), encoding="utf-8")
lp.buffer.name = lp
show("repr loop", lambda: repr(lp))


class BadName(BytesIO):
    @property
    def name(self):
        raise KeyError("no")


show("repr bad name", lambda: repr(TextIOWrapper(BadName(), encoding="utf-8")))
t = text()
t.write("abc\n")
print("reconfigure", t.reconfigure(encoding="latin-1"), t.encoding, t.write("é\n"), t.buffer.getvalue())
print("reconfigure nl", t.reconfigure(newline="\r\n"), t.write("x\n"), t.reconfigure(line_buffering=True), t.line_buffering,
      t.write("y\n"), t.buffer.getvalue(), t.reconfigure(write_through=True), t.write_through)
for label, call in (("reconfigure pos", lambda: t.reconfigure("utf-8")), ("reconfigure kw", lambda: t.reconfigure(encodin="x")),
                    ("reconfigure int", lambda: t.reconfigure(encoding=5)), ("reconfigure bad nl", lambda: t.reconfigure(newline="x")),
                    ("reconfigure lb str", lambda: t.reconfigure(line_buffering="x")), ("reconfigure none", lambda: t.reconfigure())):
    show(label, call)
t = TextIOWrapper(BytesIO(b"abc\ndef"), encoding="utf-8")
t.read(1)
show("reconfigure after read", lambda: t.reconfigure(encoding="latin-1"))
show("reconfigure newline after read", lambda: (t.reconfigure(newline=""), repr(t.read()))[1])

# the unclosed file's warning, the finaliser
def warn_rows(make):
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        make()
        gc.collect()
    return [(w.category.__name__, masked(str(w.message))) for w in caught]


def drop():
    f = open("drop.txt", "w", encoding="utf-8")
    f.write("kept")


print("unclosed", warn_rows(drop), open("drop.txt", encoding="utf-8").read())
t = open("drop.txt", encoding="utf-8")
print("dealloc warn", warn_rows(lambda: t.buffer._dealloc_warn("src")))
t.close()

# argument checks and the types
t = text(b"abc")
for label, call in (("readline 2", lambda: t.readline(1, 2)), ("detach 1", lambda: t.detach(1)), ("close 1", lambda: t.close(1)),
                    ("flush 1", lambda: t.flush(1)), ("fileno", lambda: t.fileno()), ("isatty", lambda: t.isatty()),
                    ("truncate 2", lambda: t.truncate(1, 2)), ("getstate", lambda: t.__getstate__()), ("copy", lambda: copy.copy(t)),
                    ("unbound", lambda: TextIOWrapper.read(5))):
    show(label, call)


class Upper(TextIOWrapper):
    def readline(self, size=-1):
        return super().readline(size).upper()


class BadLine(TextIOWrapper):
    def readline(self, size=-1):
        return b"bytes"


print("upper lines", list(Upper(BytesIO(b"a\nb\n"), encoding="utf-8")))
show("bad line", lambda: list(BadLine(BytesIO(b"a\n"), encoding="utf-8")))
s = Upper(BytesIO(b"x"), encoding="utf-8")
s.note = "n"
wr = weakref.ref(s)
print("sub dict", vars(s), wr() is s)
del s
print("weak after", wr())
for cls in (TextIOWrapper, IncrementalNewlineDecoder):
    print(cls.__name__, cls.__mro__[1].__name__, cls.__module__, cls.__flags__ & (1 << 10) != 0,
          sorted((k, type(v).__name__) for k, v in vars(cls).items() if k != "__doc__"), cls.__doc__.splitlines()[0])

# the newline decoder
import codecs
for translate in (False, True):
    d = IncrementalNewlineDecoder(codecs.getincrementaldecoder("utf-8")(), translate)
    out = [d.decode(b"a\r"), d.decode(b"\nb\r"), d.decode(b"c\n"), d.decode(b"", final=True), d.newlines, d.getstate()]
    d.reset()
    print("decoder", translate, out, d.newlines, d.getstate())
d = IncrementalNewlineDecoder(None, True)
print("no decoder", repr(d.decode("x\r\ny\r")), d.getstate(), repr(d.decode("", True)), d.newlines)
d.setstate((b"", 1))
print("setstate", d.getstate(), repr(d.decode("\nz")))
for label, call in (("decode bytes", lambda: IncrementalNewlineDecoder(None, False).decode(b"x")),
                    ("decode int", lambda: IncrementalNewlineDecoder(None, False).decode(5)),
                    ("decode kw", lambda: IncrementalNewlineDecoder(None, False).decode(input="x", final=True)),
                    ("init 1", lambda: IncrementalNewlineDecoder(None)), ("init kw", lambda: IncrementalNewlineDecoder(decoder=None, translate=1, errors="x")),
                    ("setstate bad", lambda: IncrementalNewlineDecoder(None, False).setstate(5)),
                    ("setstate tuple", lambda: IncrementalNewlineDecoder(None, False).setstate((b"", "x"))),
                    ("uninit", lambda: IncrementalNewlineDecoder.__new__(IncrementalNewlineDecoder).decode("x")),
                    ("uninit newlines", lambda: IncrementalNewlineDecoder.__new__(IncrementalNewlineDecoder).newlines),
                    ("bad decoder", lambda: IncrementalNewlineDecoder(5, False).decode(b"x")),
                    ("decoder str", lambda: IncrementalNewlineDecoder(type("D", (), {"decode": lambda s, i, final=False: 5})(), False).decode(b"x"))):
    show(label, call)

# the C's own rules where a codec of the program's reaches them: an encoder that returns its text (the C copies the string's
# code units, its length of them), any decoder's newlines, a decoder's state read as C integers ("i", "K")
class SameEncoder(codecs.IncrementalEncoder):
    def encode(self, s, final=False):
        return s


class FlagDecoder(codecs.IncrementalDecoder):
    newlines = "custom"

    def decode(self, b, final=False):
        return bytes(b).decode("latin-1")

    def getstate(self):
        return (b"", FLAG)

    def setstate(self, state):
        pass


def search(name):
    utf8 = codecs.lookup("utf-8")
    if name == "same_text":
        return codecs.CodecInfo(utf8.encode, utf8.decode, incrementalencoder=SameEncoder, incrementaldecoder=utf8.incrementaldecoder,
                                name="same_text")
    if name == "flag_state":
        return codecs.CodecInfo(utf8.encode, utf8.decode, incrementalencoder=utf8.incrementalencoder, incrementaldecoder=FlagDecoder,
                                name="flag_state")
    return None


codecs.register(search)
FLAG = 0
for value in ("plain", "é", "aé€", "€", "a😀b"):
    b = BytesIO()
    t = TextIOWrapper(b, encoding="same_text")
    t.write(value)
    t.write("-")
    t.flush()
    print("same text", ascii(value), b.getvalue())
t = TextIOWrapper(BytesIO(b"a\nb"), encoding="flag_state", newline="\n")
print("decoder newlines", t.newlines, repr(t.read(1)))
for flag in (5, 2**31, -2**31 - 1, 2**63, "x"):
    FLAG = flag
    t = TextIOWrapper(BytesIO(b"abc\ndef\n"), encoding="flag_state", newline="\n")
    show("tell flag " + repr(flag), lambda: (t.read(1), t.tell())[1] >= 0)
for flag in (1, 2**63, 2**64, -1, -2**63 - 1, 2**70):
    FLAG = flag
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        d = IncrementalNewlineDecoder(FlagDecoder(), False)
        state = d.getstate()
    print("K flag", flag, state, [str(w.message) for w in caught])
for value in ("x", "č", "\u0d00", "a\nb", "\u0a0d"):
    for translate in (False, True):
        d = IncrementalNewlineDecoder(None, translate)
        out = d.decode(value, True)
        print("same object", ascii(value), translate, out is value, ascii(out), repr(d.newlines))
t = text()
show("reconfigure nl nul", lambda: (t.reconfigure(newline="\r\0x"), t.write("a\nb"), t.flush(), t.buffer.getvalue())[3])
show("reconfigure enc nul", lambda: (t.reconfigure(encoding="latin-1\0x"), t.encoding == "latin-1\0x", t.write("é"), t.flush(), t.buffer.getvalue())[1:])
show("reconfigure errors nul", lambda: (t.reconfigure(errors="replace\0x"), t.write("€"), t.flush(), t.buffer.getvalue())[2:])

# print, and many writes
with open("many.txt", "w", encoding="utf-8") as f:
    for i in range(30000):
        print(i, "é", file=f)
with open("many.txt", encoding="utf-8") as f:
    lines = f.readlines()
    print("many", len(lines), lines[-1], f.tell())
print("end")
'''


def test_textio_answers_as_cpython() -> None:
    same(ROWS)


if __name__ == "__main__":
    test_textio_answers_as_cpython()
    print("ok")
