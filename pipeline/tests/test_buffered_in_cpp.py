"""io.BufferedReader, BufferedWriter, BufferedRandom and BufferedRWPair in C++, as Modules/_io/bufferedio.c has them (D15 (b),
the write path's second step).

What a program sees of them: construction and its checks (the raw stream's abilities, the buffer size, the parsers), reads of
each kind (read with its sizes, read1, peek, readinto and readinto1, readline, iteration), writes (buffered, past the buffer,
flushes), seek, tell and truncate in and out of the buffer, a raw stream that would block (None, BlockingIOError and its
characters_written), one that answers out of range or not a number, one that fails, one that calls back in (the reentrant
call), detach and the uninitialised state, close and its chained errors, the closed state, the repr, the members raw and
_finalizing, the unclosed file's warning, a subclass's readline in iteration, the dict and weak references, each method's
argument checks, BufferedRWPair's forwarding, and the types' attributes. No path, descriptor or block size is printed.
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
from io import BufferedRandom, BufferedReader, BufferedRWPair, BufferedWriter, BytesIO, FileIO


def masked(text):                               # a descriptor's number, an object's address
    return re.sub(r" at 0x[0-9a-f]+", "", re.sub(r"(fd|name)=\d+", r"\1=N", text))


def show(label, f):
    try:
        print(label, "->", masked(repr(f())))
    except Exception as e:
        extra = ""
        if isinstance(e, BlockingIOError):
            extra = " written=%r" % (e.characters_written,)
        cause = "" if e.__cause__ is None else " cause=" + type(e.__cause__).__name__
        context = "" if e.__context__ is None or e.__suppress_context__ else " context=" + type(e.__context__).__name__
        print(label, "->", type(e).__name__, e.errno if isinstance(e, OSError) else "", masked(str(e)) + extra + cause + context)


work = "run-%d" % os.getpid()                   # both runs share the directory: each works in one of its own
os.mkdir(work)
os.chdir(work)
with open("data.bin", "wb") as setup:
    setup.write(b"0123456789" * 10)
with open("lines.bin", "wb") as setup:
    setup.write(b"one\ntwo\n\nthree\nfour")


class Raw(io.RawIOBase):
    """A raw stream that answers as it is told: `reads` and `writes` are what readinto and write return in turn (an int is
    a count it fills or takes, None would block, an exception is raised, anything else is returned as it is)."""
    def __init__(self, data=b"", reads=None, writes=None, seekable=True, tell=None, name=None):
        self.data = bytearray(data)
        self.at = 0
        self.reads = list(reads or [])
        self.writes = list(writes or [])
        self._seekable = seekable
        self._tell = tell
        self.log = []
        if name is not None:
            self.name = name

    def readable(self):
        return True

    def writable(self):
        return True

    def seekable(self):
        return self._seekable

    def readinto(self, b):
        self.log.append("readinto %d" % len(b))
        if self.reads:
            answer = self.reads.pop(0)
            if isinstance(answer, BaseException):
                raise answer
            if not isinstance(answer, int) or isinstance(answer, bool):
                return answer
            n = min(answer, len(b), len(self.data) - self.at)
            if n < 0 or answer > len(b):
                return answer
        else:
            n = min(len(b), len(self.data) - self.at)
        b[:n] = self.data[self.at:self.at + n]
        self.at += n
        return n

    def write(self, b):
        self.log.append("write %d" % len(b))
        if self.writes:
            answer = self.writes.pop(0)
            if isinstance(answer, BaseException):
                raise answer
            if not isinstance(answer, int) or isinstance(answer, bool) or answer > len(b) or answer < 0:
                return answer
            n = answer
        else:
            n = len(b)
        self.data[self.at:self.at + n] = bytes(b[:n])
        self.at += n
        return n

    def tell(self):
        if self._tell is not None:
            return self._tell
        return self.at

    def seek(self, pos, whence=0):
        self.log.append("seek %d %d" % (pos, whence))
        self.at = pos if whence == 0 else self.at + pos if whence == 1 else len(self.data) + pos
        return self.at


class ReadOnly(io.RawIOBase):
    def readable(self):
        return True


class WriteOnly(io.RawIOBase):
    def writable(self):
        return True


# construction
for label, make in (("reader", lambda: BufferedReader(FileIO("data.bin"))), ("reader size", lambda: BufferedReader(FileIO("data.bin"), 16)),
                    ("reader kw", lambda: BufferedReader(raw=FileIO("data.bin"), buffer_size=16)), ("size 0", lambda: BufferedReader(Raw(), 0)),
                    ("size -1", lambda: BufferedReader(Raw(), -1)), ("size str", lambda: BufferedReader(Raw(), "x")),
                    ("size big", lambda: BufferedReader(Raw(), 2**70)), ("size float", lambda: BufferedReader(Raw(), 1.5)),
                    ("not readable", lambda: BufferedReader(WriteOnly())), ("not writable", lambda: BufferedWriter(ReadOnly())),
                    ("not seekable", lambda: BufferedRandom(Raw(seekable=False))), ("random", lambda: BufferedRandom(Raw(b"abc"))),
                    ("writer", lambda: BufferedWriter(Raw())), ("unknown kw", lambda: BufferedReader(Raw(), buffer=3)),
                    ("too many", lambda: BufferedReader(Raw(), 1, 2)), ("none", lambda: BufferedReader()),
                    ("pair", lambda: BufferedRWPair(Raw(), Raw(), 8)), ("pair kw", lambda: BufferedRWPair(Raw(), Raw(), buffer_size=8)),
                    ("pair 1", lambda: BufferedRWPair(Raw())), ("pair 4", lambda: BufferedRWPair(Raw(), Raw(), 8, 9)),
                    ("pair reader", lambda: BufferedRWPair(WriteOnly(), Raw())), ("pair writer", lambda: BufferedRWPair(Raw(), ReadOnly())),
                    ("pair size", lambda: BufferedRWPair(Raw(), Raw(), 0)), ("raw not io", lambda: BufferedReader(5))):
    def made():
        b = make()
        return type(b).__name__, b.closed if not isinstance(b, BufferedRWPair) else b.readable()
    show("new " + label, made)

# reads
b = BufferedReader(FileIO("data.bin"), 16)
print("read", b.read(3), b.read(0), b.peek(2)[:2], b.read1(4), b.read1(0), b.read1(-1), b.tell())
print("read big", b.read(40), b.tell(), b.read(), b.read(), b.read(-1), b.read(None), b.read1(), b.peek())
b.seek(5)
ba = bytearray(7)
print("readinto", b.readinto(ba), ba, b.readinto1(ba), ba, b.readinto(bytearray(0)), b.tell())
print("readinto view", b.readinto(memoryview(ba)[2:5]), ba, b.readinto(bytearray(50)), b.tell())
for label, call in (("read -2", lambda: b.read(-2)), ("read str", lambda: b.read("x")), ("read1 str", lambda: b.read1("x")),
                    ("read1 big", lambda: b.read1(2**70)), ("peek str", lambda: b.peek("x")), ("peek big", lambda: b.peek(2**70)),
                    ("readinto bytes", lambda: b.readinto(b"xx")), ("readinto1 str", lambda: b.readinto1("xx")),
                    ("readline str", lambda: b.readline("x")), ("write", lambda: b.write(b"x")), ("truncate", lambda: b.truncate()),
                    ("writable", lambda: b.writable()), ("flush", lambda: b.flush())):
    show(label, call)
b.close()
b = BufferedReader(FileIO("lines.bin"), 4)
print("readline", b.readline(), b.readline(2), b.readline(None), b.readline(-1), b.readline(0), b.readline(), b.readline(100), b.readline())
b.seek(0)
print("lines", list(b), b.readlines())
b.seek(0)
print("readlines hint", b.readlines(5))
b.close()

# seek and tell
b = BufferedReader(FileIO("data.bin"), 8)
print("seek", b.read(2), b.seek(1, 1), b.tell(), b.seek(-1, 1), b.read(1), b.seek(-3, 2), b.read(), b.seek(0), b.seek(7), b.read(2))
for label, call in (("whence 3", lambda: b.seek(0, 3)), ("whence -1", lambda: b.seek(0, -1)), ("whence str", lambda: b.seek(0, "x")),
                    ("seek str", lambda: b.seek("x")), ("seek big", lambda: b.seek(2**70)), ("seek float", lambda: b.seek(1.5)),
                    ("seek neg", lambda: b.seek(-500)), ("seek none", lambda: b.seek(None))):
    show(label, call)
b.close()
r = Raw(b"abcdef", seekable=False)
nb = BufferedReader(r, 4)
show("unseekable seek", lambda: nb.seek(0))
show("unseekable tell", lambda: nb.tell())
for answer in (-5, "x", 2**70, 1.5):
    show("raw tell %r" % (answer,), lambda: BufferedReader(Raw(b"abc", tell=answer)).tell())

# writes
f = FileIO("out.bin", "w")
w = BufferedWriter(f, 8)
print("write", w.write(b"abc"), w.tell(), w.write(bytearray(b"de")), w.write(memoryview(b"fghij")), w.tell(), w.write(b"x" * 20), w.tell())
print("flushed", open("out.bin", "rb").read())
w.flush()
print("after flush", open("out.bin", "rb").read(), w.seek(2), w.write(b"ZZ"), w.tell(), w.seek(0, 2))
print("truncate", w.truncate(5), w.tell(), w.truncate(), w.seek(0, 1))
for label, call in (("write str", lambda: w.write("x")), ("write int", lambda: w.write(5)), ("write kw", lambda: w.write(buffer=b"x")),
                    ("write none", lambda: w.write()), ("read", lambda: w.read()), ("peek", lambda: w.peek()),
                    ("readline", lambda: w.readline()), ("readable", lambda: w.readable()), ("next", lambda: next(w)),
                    ("truncate str", lambda: w.truncate("x"))):
    show(label, call)
w.close()
print("out", open("out.bin", "rb").read())
for label, call in (("write closed", lambda: w.write(b"x")), ("flush closed", lambda: w.flush()), ("tell closed", lambda: w.tell()),
                    ("seek closed", lambda: w.seek(0)), ("truncate closed", lambda: w.truncate())):
    show(label, call)

# random access
f = FileIO("rnd.bin", "w+")
rw = BufferedRandom(f, 8)
print("random", rw.write(b"hello world"), rw.seek(0), rw.read(5), rw.write(b"!!"), rw.tell(), rw.peek(1)[:1], rw.read(), rw.seek(3),
      rw.read1(2), rw.write(b"__"), rw.seek(0), rw.read(), rw.truncate(4), rw.seek(0), rw.read())
rw.seek(0)
print("random lines", rw.readline(), rw.write(b"\nnext\n"), rw.seek(0), list(rw))
rw.close()

# a raw stream that would block, or answers out of range
for label, raw, call in (("read none", Raw(b"abc", reads=[None]), lambda b: b.read()),
                         ("read 2 none", Raw(b"abcdefghijkl", reads=[None]), lambda b: b.read(2)),
                         ("read some none", Raw(b"abcdefghij", reads=[2, None]), lambda b: b.read(8)),
                         ("read1 none", Raw(b"abc", reads=[None]), lambda b: b.read1(2)),
                         ("peek none", Raw(b"abc", reads=[None]), lambda b: b.peek()),
                         ("readinto none", Raw(b"abc", reads=[None]), lambda b: b.readinto(bytearray(2))),
                         ("readline none", Raw(b"abc", reads=[None]), lambda b: b.readline()),
                         ("invalid big", Raw(b"abc", reads=[999]), lambda b: b.read(2)),
                         ("invalid neg", Raw(b"abc", reads=[-1]), lambda b: b.read(2)),
                         ("invalid str", Raw(b"abc", reads=["x"]), lambda b: b.read(2)),
                         ("invalid huge", Raw(b"abc", reads=[2**70]), lambda b: b.read(2)),
                         ("raises", Raw(b"abc", reads=[KeyError("k")]), lambda b: b.read(2)),
                         ("eintr", Raw(b"abc", reads=[InterruptedError(4, "x")]), lambda b: b.read(2)),
                         ("readall none", Raw(b"", reads=[None]), lambda b: b.read())):
    b = BufferedReader(raw, 8)
    show(label, lambda: call(b))
    print("  log", raw.log)


class AllRaw(Raw):
    def readall(self):
        return b"<all>"


class BadAll(Raw):
    def readall(self):
        return "text"


show("readall", lambda: BufferedReader(AllRaw(b"abc"), 8).read())
b = BufferedReader(AllRaw(b"abcdefgh"), 4)
print("readall after", b.read(2), b.read())
show("readall bad", lambda: BufferedReader(BadAll(b"abc"), 8).read())


class BadRead(io.RawIOBase):
    def readable(self):
        return True

    def read(self, n=-1):
        return "str"


show("read bad", lambda: BufferedReader(BadRead(), 8).read())
for label, writes, data in (("write none", [None], b"x" * 20), ("write none small", [None], b"abc"), ("write partial", [3, None], b"x" * 20),
                            ("write invalid", [999], b"x" * 20), ("write neg", [-1], b"x" * 20), ("write str", ["x"], b"x" * 20),
                            ("write raises", [KeyError("k")], b"x" * 20), ("write eintr", [InterruptedError(4, "x")], b"x" * 20)):
    raw = Raw(writes=writes)
    w = BufferedWriter(raw, 8)
    show(label, lambda: w.write(data))
    show(label + " flush", lambda: w.flush())
    print("  log", raw.log, bytes(raw.data))
raw = Raw(writes=[None])
w = BufferedWriter(raw, 8)
print("buffered then block", w.write(b"abcdef"))
show("then block", lambda: w.write(b"ghijkl"))
print("  log", raw.log, w.tell())

# reentrant calls


class Again(Raw):
    def readinto(self, b):
        return self.owner.read(1)


raw = Again(b"abc")
b = BufferedReader(raw, 8)
raw.owner = b
show("reentrant", lambda: b.read(2))
raw = Again(b"abc", name="again.bin")
b = BufferedReader(raw, 8)
raw.owner = b
show("reentrant named", lambda: b.read(2))

# detach, uninitialised
b = BufferedReader(FileIO("data.bin"), 8)
b.read(2)
raw = b.detach()
print("detached", type(raw).__name__, raw.closed, b.raw, masked(repr(b)))
for name in ("read", "read1", "peek", "readline", "tell", "seek", "flush", "close", "detach", "fileno", "isatty", "readable",
             "seekable", "readinto", "truncate"):
    args = {"seek": (0,), "readinto": (bytearray(1),)}.get(name, ())
    show("detached " + name, lambda: getattr(b, name)(*args))
show("detached closed", lambda: b.closed)
show("detached name", lambda: b.name)
show("detached next", lambda: next(b))
raw.close()
u = BufferedWriter.__new__(BufferedWriter)
print("uninit", masked(repr(u)), u.raw)
for name in ("write", "flush", "tell", "close", "closed", "name", "mode", "_finalizing"):
    show("uninit " + name, lambda: getattr(u, name)(b"x") if name == "write" else getattr(u, name)() if name in ("flush", "tell", "close") else getattr(u, name))
show("uninit object new", lambda: object.__new__(BufferedReader))
show("new extra", lambda: masked(repr(BufferedReader.__new__(BufferedReader, 1, x=2))))

# close
for label, writes, close_error in (("close flush fails", [KeyError("w")], None), ("close raw fails", [], KeyError("c")),
                                   ("close both fail", [KeyError("w")], KeyError("c"))):
    class Closing(Raw):
        def close(self, error=close_error):
            print("  raw close")
            super().close()
            if error is not None:
                raise error
    raw = Closing(writes=writes)
    w = BufferedWriter(raw, 8)
    w.write(b"abc")
    show(label, lambda: w.close())
    print("  after", w.closed, raw.closed)
    show(label + " again", lambda: w.close())
    show(label + " write", lambda: w.write(b"x"))
w = BufferedWriter(FileIO("out.bin", "w"), 8)
w.write(b"abc")
w.close()
w.close()
print("closed", w.closed, w.name, w.mode, w.raw.closed)

# repr, name, mode, members
b = BufferedReader(FileIO("data.bin"))
print("repr", masked(repr(b)), b.name, b.mode, b.raw.name, b.seekable(), b.readable(), b.isatty())
b.raw.name = 5
print("repr fd", masked(repr(b)))
del b.raw.name
print("repr no name", masked(repr(b)))
for value in (True, False, 1):
    show("finalizing " + repr(value), lambda: (setattr(b, "_finalizing", value), b._finalizing)[1])
show("finalizing del", lambda: delattr(b, "_finalizing"))
show("set raw", lambda: setattr(b, "raw", None))
show("del raw", lambda: delattr(b, "raw"))
show("set closed", lambda: setattr(b, "closed", True))
b.close()


class Named(Raw):
    @property
    def name(self):
        raise ValueError("no name")


show("repr name valueerror", lambda: repr(BufferedReader(Named())))


class Named2(Raw):
    @property
    def name(self):
        raise KeyError("no")


show("repr name keyerror", lambda: repr(BufferedReader(Named2())))


class Loop(BufferedReader):
    pass


raw = Raw()
lp = Loop(raw)
raw.name = lp
show("repr loop", lambda: repr(lp))

# the unclosed file's warning, and _dealloc_warn
def warn_rows(make):
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        make()
        gc.collect()
    return [(w.category.__name__, masked(str(w.message))) for w in caught]


def drop_reader():
    BufferedReader(FileIO("data.bin"))


def drop_writer():
    w = BufferedWriter(FileIO("out.bin", "w"))
    w.write(b"kept")


def drop_random():
    BufferedRandom(FileIO("rnd.bin", "r+"))


def drop_pair():
    BufferedRWPair(FileIO("data.bin"), FileIO("out.bin", "w"))


print("unclosed reader", warn_rows(drop_reader))
print("unclosed writer", warn_rows(drop_writer), open("out.bin", "rb").read())
print("unclosed random", warn_rows(drop_random))
print("unclosed pair", sorted(warn_rows(drop_pair)))
b = BufferedReader(FileIO("data.bin"))
print("dealloc warn", warn_rows(lambda: b._dealloc_warn("src")))
show("dealloc warn 0", lambda: b._dealloc_warn())
b.close()
print("dealloc warn closed", warn_rows(lambda: b._dealloc_warn("src")))


class Noisy(BufferedWriter):
    def close(self):
        print("noisy close", self._finalizing)
        super().close()


def drop_noisy():
    Noisy(FileIO("out.bin", "w")).write(b"n")


print("noisy", warn_rows(drop_noisy), open("out.bin", "rb").read())

# argument checks
b = BufferedReader(FileIO("data.bin"))
w = BufferedWriter(FileIO("out.bin", "w"))
for label, call in (("peek 2", lambda: b.peek(1, 2)), ("peek kw", lambda: b.peek(size=1)), ("read 2", lambda: b.read(1, 2)),
                    ("read kw", lambda: b.read(size=1)), ("read1 2", lambda: b.read1(1, 2)), ("readline 2", lambda: b.readline(1, 2)),
                    ("seek 0", lambda: b.seek()), ("seek 3", lambda: b.seek(1, 2, 3)), ("tell 1", lambda: b.tell(1)),
                    ("truncate 2", lambda: w.truncate(1, 2)), ("truncate kw", lambda: w.truncate(pos=1)), ("detach 1", lambda: b.detach(1)),
                    ("close 1", lambda: b.close(1)), ("flush 1", lambda: w.flush(1)), ("fileno 1", lambda: b.fileno(1)),
                    ("readinto 0", lambda: b.readinto()), ("readinto 2", lambda: b.readinto(1, 2)), ("write 0", lambda: w.write()),
                    ("write 2", lambda: w.write(b"x", 2)), ("getstate", lambda: b.__getstate__()), ("getstate 1", lambda: b.__getstate__(1)),
                    ("copy", lambda: copy.copy(w)), ("sizeof 1", lambda: b.__sizeof__(1)), ("sizeof", lambda: b.__sizeof__() > 0),
                    ("unbound", lambda: BufferedReader.read(5)), ("unbound writer", lambda: BufferedWriter.write(b, b"x"))):
    show(label, call)
b.close()
w.close()

# a subclass, the dict, weak references
class Upper(BufferedReader):
    def readline(self, size=-1):
        return super().readline(size).upper()


class BadLine(BufferedReader):
    def readline(self, size=-1):
        return "text"


print("upper lines", list(Upper(FileIO("lines.bin"))))
show("bad line", lambda: list(BadLine(FileIO("lines.bin"))))
s = Upper(FileIO("lines.bin"))
s.note = "n"
wr = weakref.ref(s)
print("sub dict", vars(s), wr() is s)
s.close()
del s
print("weak after", wr())


class Slots(BufferedWriter):
    __slots__ = ("extra",)


sl = Slots(FileIO("out.bin", "w"))
sl.extra = 1
sl.other = 2
print("slots", sl.extra, sorted(vars(sl)), sl.write(b"s"))
sl.close()

# BufferedRWPair
r, wr_ = Raw(b"pair data"), Raw()
p = BufferedRWPair(r, wr_, 4)
print("pair", p.read(4), p.peek(1)[:1], p.read1(2), p.readinto(bytearray(2)), p.readinto1(bytearray(1)), p.write(b"out"), p.flush(),
      bytes(wr_.data), p.readable(), p.writable(), p.isatty(), p.closed, masked(repr(p))[:23])
for label, call in (("pair read 2", lambda: p.read(1, 2)), ("pair read kw", lambda: p.read(size=1)), ("pair flush 1", lambda: p.flush(1)),
                    ("pair seek", lambda: p.seek(0)), ("pair tell", lambda: p.tell()), ("pair seekable", lambda: p.seekable()),
                    ("pair fileno", lambda: p.fileno()), ("pair detach", lambda: p.detach()), ("pair truncate", lambda: p.truncate()),
                    ("pair getstate", lambda: p.__getstate__())):
    show(label, call)
p.close()
print("pair closed", p.closed, r.closed, wr_.closed)


class FailClose(Raw):
    def close(self):
        super().close()
        raise KeyError("closing")


p = BufferedRWPair(FailClose(b"x"), FailClose(), 4)
show("pair close fails", lambda: p.close())
q = BufferedRWPair.__new__(BufferedRWPair)
show("pair uninit read", lambda: q.read())
show("pair uninit closed", lambda: q.closed)
show("pair uninit isatty", lambda: q.isatty())
q.__init__(Raw(b"again"), Raw())
print("pair init", q.read(2))
q.__init__(Raw(b"third"), Raw())
print("pair again", q.read(2))
q.close()

# the types
for cls in (BufferedReader, BufferedWriter, BufferedRandom, BufferedRWPair):
    print(cls.__name__, cls.__mro__[1].__name__, cls.__module__, cls.__flags__ & (1 << 10) != 0,
          sorted((k, type(v).__name__) for k, v in vars(cls).items() if k != "__doc__"), cls.__doc__.splitlines()[0])

# open() and many writes
for mode in ("rb", "wb", "ab", "r+b", "w+b", "xb"):
    name = "x.bin" if mode == "xb" else "data.bin" if mode in ("rb", "r+b", "ab") else "out.bin"
    f = open(name, mode)
    print("open", mode, type(f).__name__, type(f.raw).__name__, masked(repr(f)), f.mode)
    f.close()
w = open("many.bin", "wb")
for i in range(30000):
    w.write(b"%d," % i)
w.close()
with open("many.bin", "rb") as f:
    print("many", len(f.read()), f.tell())
with open("many.bin", "rb", buffering=64) as f:
    print("many lines", sum(1 for _ in f), f.seek(0), len(f.read(100000)))
print("end")
'''


def test_buffered_answers_as_cpython() -> None:
    same(ROWS)


if __name__ == "__main__":
    test_buffered_answers_as_cpython()
    print("ok")
