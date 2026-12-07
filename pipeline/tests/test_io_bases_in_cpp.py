"""_io's four base classes in C++, as iobase.c, textio.c and bufferedio.c have them (D15 (b), the author's B, 2026-12-07).

What a program sees of _IOBase, _RawIOBase, _BufferedIOBase and _TextIOBase: an object of each and of a class of the
program's that derives from each (the io module's ABCs among them), their methods' answers and messages, the closed state kept
as __IOBase_closed in the object's dict, the derived `closed` that other methods read, iteration by readline, readline by peek
and read, readlines with a hint, writelines, the context manager, the finaliser (close at the object's death, an error in it
reported as unraisable, `_finalizing` set first; none for an exact StringIO or BytesIO), the object's dict and weak references,
and the types' own attributes.
"""

from __future__ import annotations

from pipeline.tests.test_compiled import same

ROWS = r'''
import _io
import gc
import io
import sys
import weakref


def show(label, f):
    try:
        print(label, "->", f())
    except Exception as e:
        print(label, "->", type(e).__name__, e)


def hook(u):
    print("unraisable", type(u.exc_value).__name__, u.exc_value, u.err_msg is not None and u.err_msg.split(" while ")[0])
sys.unraisablehook = hook


class D:
    def __init__(self, label):
        self.label = label
    def __del__(self):
        print("del", self.label)


# the types
for t in (_io._IOBase, _io._RawIOBase, _io._BufferedIOBase, _io._TextIOBase):
    print(t.__name__, t.__module__, t.__qualname__, [b.__name__ for b in t.__mro__], t.__flags__ & (1 << 10) != 0,
          sorted(k for k in vars(t) if not k.startswith("__") or k in ("__del__", "__dict__", "__iter__", "__next__", "__enter__", "__exit__")),
          t.__doc__.splitlines()[0])
print(type(_io._IOBase.close).__name__, type(_io._IOBase.closed).__name__, type(_io._IOBase.__iter__).__name__,
      type(_io._IOBase.__next__).__name__, type(_io._IOBase.__del__).__name__, type(_io._IOBase.__dict__["__dict__"]).__name__,
      type(_io._TextIOBase.encoding).__name__)
print(io.IOBase.__mro__[1] is _io._IOBase, issubclass(io.RawIOBase, _io._RawIOBase), isinstance(io.StringIO(), _io._TextIOBase),
      isinstance(io.BytesIO(), _io._BufferedIOBase), isinstance(io.FileIO(0, closefd=False), _io._RawIOBase))

# an object of _IOBase itself
b = _io._IOBase()
print("new", type(b).__name__, b.closed, vars(b), b.readable(), b.writable(), b.seekable(), b.isatty(), b.flush())
for name, call in (("seek", lambda: b.seek(0)), ("seek whence", lambda: b.seek(0, 2)), ("seek str", lambda: b.seek("x")),
                   ("tell", lambda: b.tell()), ("truncate", lambda: b.truncate()), ("truncate size", lambda: b.truncate(3)),
                   ("fileno", lambda: b.fileno()), ("checkSeekable", lambda: b._checkSeekable()),
                   ("checkReadable", lambda: b._checkReadable()), ("checkWritable", lambda: b._checkWritable()),
                   ("checkClosed", lambda: b._checkClosed()), ("readline", lambda: b.readline()), ("next", lambda: next(b)),
                   ("readlines", lambda: b.readlines()), ("writelines", lambda: b.writelines(["a"])),
                   ("enter", lambda: b.__enter__() is b), ("iter", lambda: iter(b) is b),
                   ("seek keyword", lambda: b.seek(offset=0)), ("flush arg", lambda: b.flush(1)),
                   ("close arg", lambda: b.close(1)), ("readline two", lambda: b.readline(1, 2)),
                   ("readline str", lambda: b.readline("x")), ("writelines none", lambda: b.writelines()),
                   ("new arg", lambda: _io._IOBase(1)), ("new kw", lambda: _io._IOBase(x=1))):
    show(name, call)
b.x = 5
r = weakref.ref(b)
print("dict", vars(b), r() is b)
b.close()
print("closed", b.closed, vars(b))
for name, call in (("flush", lambda: b.flush()), ("isatty", lambda: b.isatty()), ("enter", lambda: b.__enter__()),
                   ("iter", lambda: iter(b)), ("checkClosed", lambda: b._checkClosed()), ("close again", lambda: b.close()),
                   ("writelines", lambda: b.writelines([]))):
    show("closed " + name, call)
def set_dict():
    b.__dict__ = {"y": 1}
show("dict set", set_dict)
del b
print("r after", r())

# a raw stream of the program's
class Raw(io.RawIOBase):
    def __init__(self, data, label="raw"):
        self.data, self.label = bytearray(data), label
    def readable(self):
        return True
    def readinto(self, buf):
        n = min(len(buf), len(self.data))
        buf[:n] = self.data[:n]
        del self.data[:n]
        return n
    def close(self):
        print("close", self.label)
        super().close()

f = Raw(b"ab\ncd\nef")
print("read", f.read(2), f.read(1), f.read(), f.read(), f.read(-1))
f = Raw(b"ab\ncd\nef")
print("lines", f.readline(), f.readline(1), f.readline(-1), f.readline(None), f.readline())
f = Raw(b"ab\ncd\nef\ngh\n")
print("readlines", f.readlines(3))
print("rest", list(f))
f = Raw(b"x\ny\n")
print("next", next(f), next(f))
show("next end", lambda: next(f))
with Raw(b"z", "with") as g:
    print("in with", g.read())
print("after with", g.closed)
f = Raw(b"", "dropped")
f.extra = D("held")
del f
print("after drop")

class Weird(io.RawIOBase):
    def __init__(self, result):
        self.result = result
    def readinto(self, buf):
        return self.result
for result in (None, -1, 9, "x", 1.5):
    show("readinto " + repr(result), lambda: Weird(result).read(3))

class ReadAll(io.RawIOBase):
    def __init__(self, chunks):
        self.chunks = list(chunks)
    def read(self, n=-1):
        if n < 0:
            return super().read(n)
        print("read", n == io.DEFAULT_BUFFER_SIZE)
        return self.chunks.pop(0)
show("readall", lambda: ReadAll([b"a", b"b", b""]).readall())
show("readall none first", lambda: ReadAll([None]).readall())
show("readall none later", lambda: ReadAll([b"a", None]).readall())
show("readall str", lambda: ReadAll(["a"]).readall())
show("readinto base", lambda: io.RawIOBase().readinto(bytearray(1)))
show("write base", lambda: io.RawIOBase().write(b""))
show("readinto keyword", lambda: _io._RawIOBase().readinto(b=1))

class Peek(io.RawIOBase):
    def __init__(self, data, peeked):
        self.data, self.peeked = data, peeked
    def peek(self, n):
        print("peek", n)
        return self.peeked
    def read(self, n=-1):
        print("read", n)
        out, self.data = self.data[:n], self.data[n:]
        return out
show("peek line", lambda: Peek(b"abc\ndef", b"abc\nd").readline())
show("peek limited", lambda: Peek(b"abc\ndef", b"abc\nd").readline(2))
show("peek str", lambda: Peek(b"abc", "abc").readline())
class BadRead(io.RawIOBase):
    def read(self, n=-1):
        return "s"
show("read str", lambda: BadRead().readline())

class Lines(io.RawIOBase):
    def __init__(self):
        self.got = []
    def write(self, line):
        if line == "stop":
            raise KeyError("stop")
        self.got.append(line)
w = Lines()
w.writelines(["a", "b"])
print("writelines", w.got)
show("writelines fails", lambda: w.writelines(iter([D("first"), "stop", D("never")])))
show("writelines not iterable", lambda: w.writelines(5))

# a derived `closed`, and what reads it
class Closed(io.IOBase):
    closed = True
c = Closed()
show("derived flush", lambda: c.flush())
show("derived isatty", lambda: c.isatty())
show("derived enter", lambda: c.__enter__())
show("derived iter", lambda: iter(c))
class BadClosed(io.IOBase):
    @property
    def closed(self):
        raise KeyError("closed")
show("closed raises, isatty", lambda: BadClosed().isatty())
x = BadClosed()
del x
print("bad closed dropped")

# the finaliser
class Fin(io.IOBase):
    def close(self):
        print("closing, finalizing:", getattr(self, "_finalizing", None))
        raise ValueError("close failed")
f = Fin()
del f
print("after fin")
class Twice(io.IOBase):
    count = 0
    def close(self):
        Twice.count += 1
        print("close", Twice.count)
        super().close()
t = Twice()
t.close()
del t
print("twice done")
class Cycle(io.IOBase):
    def close(self):
        print("cycle close")
        super().close()
c = Cycle()
c.me = c
del c
print("collected", gc.collect() > 0)
class SIO(io.StringIO):
    def close(self):
        print("stringio subclass close")
        super().close()
s = SIO()
del s
class BIO(io.BytesIO):
    def close(self):
        print("bytesio subclass close")
        super().close()
s = BIO()
del s
print("exact ones", io.StringIO("a").getvalue(), io.BytesIO(b"b").getvalue())

# _BufferedIOBase
class Buf(io.BufferedIOBase):
    def __init__(self, data):
        self.data = data
    def read(self, n=-1):
        out, self.data = self.data[:n], self.data[n:]
        return out
    def read1(self, n=-1):
        return self.read(min(n, 1))
bb = Buf(b"hello")
a = bytearray(3)
print("readinto", bb.readinto(a), a, bb.readinto1(a), a)
show("readinto bytes", lambda: Buf(b"x").readinto(b"abc"))
show("readinto memoryview", lambda: Buf(b"xy").readinto(memoryview(bytearray(2))))
class TooMuch(io.BufferedIOBase):
    def read(self, n=-1):
        return b"xxxx"
show("too much", lambda: TooMuch().readinto(bytearray(2)))
class NotBytes(io.BufferedIOBase):
    def read(self, n=-1):
        return "x"
show("not bytes", lambda: NotBytes().readinto(bytearray(2)))
base = _io._BufferedIOBase()
for name, call in (("detach", lambda: base.detach()), ("read", lambda: base.read()), ("read size", lambda: base.read(2)),
                   ("read str", lambda: base.read("x")), ("read1", lambda: base.read1()), ("write", lambda: base.write(b"")),
                   ("write none", lambda: base.write()), ("readinto none", lambda: base.readinto())):
    show("buffered " + name, call)

# _TextIOBase
text = _io._TextIOBase()
for name, call in (("detach", lambda: text.detach()), ("read", lambda: text.read()), ("read size", lambda: text.read(1)),
                   ("read str", lambda: text.read("x")), ("readline", lambda: text.readline()), ("write", lambda: text.write("s")),
                   ("write int", lambda: text.write(1)), ("write nul", lambda: text.write("a\0b")),
                   ("write surrogate", lambda: text.write("\udc80")), ("encoding", lambda: text.encoding),
                   ("newlines", lambda: text.newlines), ("errors", lambda: text.errors)):
    show("text " + name, call)
class T(io.TextIOBase):
    def __init__(self):
        self.parts = []
    def write(self, s):
        self.parts.append(s)
        return len(s)
t = T()
print(t.write("a"), t.encoding, t.closed, t.parts)
print("end")
'''


def test_the_io_bases_answer_as_cpython() -> None:
    same(ROWS)


if __name__ == "__main__":
    test_the_io_bases_answer_as_cpython()
    print("ok")
