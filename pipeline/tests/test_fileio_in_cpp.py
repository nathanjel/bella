"""io.FileIO in C++, as Modules/_io/fileio.c has it (D15 (b), the author's B, 2026-12-07: the write path's first step).

What a program sees of a FileIO: its construction (a path as str, bytes or os.PathLike, a descriptor, a bool's warning, the
mode's letters and their errors, closefd, an opener and what it may return, a directory, a missing file, a second __init__),
read, readall, readinto and write with their sizes and buffers, a non-blocking pipe's None, seek, tell and truncate with their
converters, the states closed and never opened, each method's argument checks in its calling convention, the getters (closed,
closefd, mode, _blksize, which follows the open's stat until a truncate or a close), the _finalizing member, the repr and its
recursion guard, the unclosed file's ResourceWarning, a copy's refusal, a subclass, the object's dict and weak references, and the
type's own attributes. No path, descriptor number or block size is printed: they differ between two runs.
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
from io import FileIO


def show(label, f):
    try:
        print(label, "->", masked(repr(f())))
    except Exception as e:
        shown = e.filename if isinstance(e, OSError) and isinstance(e.filename, str) else None
        print(label, "->", type(e).__name__, e.errno if isinstance(e, OSError) else "", masked(str(e) if shown is None else e.strerror),
              None if shown is None else os.path.basename(shown))


def masked(text):                               # a descriptor's number, an object's address
    return re.sub(r" at 0x[0-9a-f]+", "", re.sub(r"(fd|name)=\d+", r"\1=N", text))


work = "run-%d" % os.getpid()                   # both runs share the directory: each works in one of its own
os.mkdir(work)
os.chdir(work)
with open("data.bin", "wb") as setup:
    setup.write(b"0123456789" * 3)
os.mkdir("adir")


class Path:
    def __init__(self, p):
        self.p = p

    def __fspath__(self):
        return self.p


class BadPath:
    def __fspath__(self):
        return 5


# construction
for args, kwargs in ((("data.bin",), {}), ((b"data.bin",), {}), ((Path("data.bin"),), {}), ((Path(b"data.bin"),), {}),
                     (("data.bin", "rb"), {}), (("new.bin", "w"), {}), (("new.bin", "wb+"), {}), (("new.bin", "r+"), {}),
                     (("data.bin", "a"), {}), (("data.bin", "ab+"), {}), (("fresh.bin", "x"), {}), (("fresh2.bin", "xb+"), {}),
                     (("data.bin", "rw"), {}), (("data.bin", "r++"), {}), (("data.bin", "rz"), {}), (("data.bin", ""), {}),
                     (("data.bin", "b"), {}), (("data.bin", "r\0"), {}), (("data.bin", 5), {}), (("data.bin",), {"mode": "\udc80"}),
                     (("data.bin", "rt"), {}), (("data.bin", "q" * 300), {}), (("nope.bin",), {}), (("adir",), {}), (("adir", "w"), {}),
                     (("data.bin", "x"), {}), (("a\0b",), {}), ((BadPath(),), {}), ((io.BytesIO(),), {}), ((3.5,), {}), ((None,), {}), ((-1,), {}),
                     ((2**40,), {}), (("data.bin",), {"closefd": False}), (("data.bin", "r", True, None, 1), {}),
                     (("data.bin",), {"mod": "r"}), (("data.bin",), {"file": "x"}), ((), {}), ((), {"file": "data.bin"}),
                     (("data.bin",), {"opener": lambda p, fl: os.open(p, fl)}), (("data.bin",), {"opener": lambda p, fl: -1}),
                     (("data.bin",), {"opener": lambda p, fl: "3"}), (("data.bin",), {"opener": lambda p, fl: 1 / 0}),
                     (("data.bin",), {"opener": lambda p, fl: 2**40}), (("data.bin",), {"opener": 5})):
    def make():
        f = FileIO(*args, **kwargs)
        out = (f.mode, f.closed, f.closefd, f.readable(), f.writable(), f.seekable(), f.tell(), type(f.name).__name__)
        f.close()
        return out
    show("new " + masked(repr(args))[:60] + " " + repr(sorted(kwargs)), make)

# a descriptor, closefd, a second __init__
fd = os.open("data.bin", os.O_RDONLY)
f = FileIO(fd, closefd=False)
print("fd", f.fileno() == fd, f.name == fd, f.closefd, masked(repr(f)), f.read(4))
f.close()
print("fd after close", os.read(fd, 3))
os.close(fd)
fd = os.open("data.bin", os.O_RDONLY)
f = FileIO(fd)
f.close()
show("closed fd", lambda: os.fstat(fd))
with warnings.catch_warnings(record=True) as caught:
    warnings.simplefilter("always")
    f = FileIO(True, "w", closefd=False)
    print("bool fd", [(w.category.__name__, str(w.message)) for w in caught], f.fileno(), f.closefd)
    f.close()
f = FileIO("data.bin")
first = f.fileno()
f.__init__("new.bin", "w")
print("again", f.mode, f.name, f.writable())
show("again bad mode", lambda: f.__init__("data.bin", "zz"))
print("after bad again", f.closed, f.mode)
f.close()
f = FileIO("data.bin")
show("again closefd name", lambda: f.__init__("data.bin", closefd=False))
print("after", f.closed)
f.close()

# read, readall, readinto, write
f = FileIO("data.bin")
print("read", f.read(5), f.read(0), f.read(None)[:5], f.read(), f.read(-1), f.read(3))
f.seek(0)
print("readall", len(f.readall()), f.readall())
f.seek(2)
b = bytearray(4)
print("readinto", f.readinto(b), b)
m = memoryview(bytearray(6))
print("readinto view", f.readinto(m), bytes(m))
print("readinto slice", f.readinto(memoryview(b)[1:3]), b)
for label, call in (("read str", lambda: f.read("x")), ("read big", lambda: f.read(2**70)), ("read float", lambda: f.read(1.5)),
                    ("readinto bytes", lambda: f.readinto(b"xx")), ("readinto str", lambda: f.readinto("xx")),
                    ("readinto ro view", lambda: f.readinto(memoryview(b"xx"))), ("write", lambda: f.write(b"x")),
                    ("truncate", lambda: f.truncate())):
    show(label, call)
f.close()
f = FileIO("out.bin", "w")
print("write", f.write(b"abc"), f.write(bytearray(b"de")), f.write(memoryview(b"fgh")[1:]), f.write(b""))
for label, call in (("write str", lambda: f.write("x")), ("write int", lambda: f.write(5)), ("write list", lambda: f.write([1])),
                    ("read", lambda: f.read()), ("readall", lambda: f.readall()), ("readinto", lambda: f.readinto(bytearray(2)))):
    show(label, call)
print("tell", f.tell(), f.seek(1), f.seek(0, 2), f.seek(-2, 1), f.tell())
print("truncate", f.truncate(), f.truncate(10), f.tell(), f.seek(0, 2), f.truncate(2), f.seek(0, 2))
f.close()
print("out", open("out.bin", "rb").read())
f = FileIO("out.bin", "a+")
print("append", f.tell(), f.write(b"zz"), f.tell(), f.seek(0), f.read())
f.close()

# seek, tell and truncate's converters
f = FileIO("out.bin", "r+")
for label, call in (("seek str", lambda: f.seek("x")), ("seek whence str", lambda: f.seek(0, "x")),
                    ("seek whence big", lambda: f.seek(0, 2**40)), ("seek big", lambda: f.seek(2**70)), ("seek neg", lambda: f.seek(-5)),
                    ("seek whence 7", lambda: f.seek(0, 7)), ("seek float", lambda: f.seek(1.5)), ("seek index", lambda: f.seek(True)),
                    ("truncate str", lambda: f.truncate("x")), ("truncate big", lambda: f.truncate(2**70)),
                    ("truncate neg", lambda: f.truncate(-1)), ("truncate none", lambda: f.truncate(None))):
    show(label, call)
f.close()

# a pipe: not seekable, and None where it would block
r, w = os.pipe()
pr, pw = FileIO(r, "r"), FileIO(w, "w")
print("pipe", pr.seekable(), pw.seekable(), pr.isatty(), pr._isatty_open_only())
show("pipe tell", lambda: pr.tell())
show("pipe seek", lambda: pr.seek(0))
os.set_blocking(r, False)
os.set_blocking(w, False)
print("empty", pr.read(5), pr.readall(), pr.readinto(bytearray(3)))
pw.write(b"hello")
print("some", pr.read(2), pr.readall())
total = 0
while True:
    n = pw.write(b"x" * 65536)
    if n is None:
        break
    total += n
print("full", total > 0, n)
got = pr.readall()
print("drained", len(got) == total)
pr.close()
pw.close()

# closed, and never opened
f = FileIO("data.bin")
f.close()
f.close()
for name in ("read", "readall", "write", "seek", "tell", "truncate", "fileno", "isatty", "readable", "writable", "seekable", "readinto",
             "_isatty_open_only"):
    args = {"write": (b"x",), "seek": (0,), "readinto": (bytearray(1),)}.get(name, ())
    show("closed " + name, lambda: getattr(f, name)(*args))
print("closed attrs", f.closed, f.closefd, f.mode, f.name, masked(repr(f)), f._blksize)
u = FileIO.__new__(FileIO)
print("unopened", masked(repr(u)), u.closed, u.closefd, u.mode, hasattr(u, "name"), u._blksize, u._finalizing)
show("unopened read", lambda: u.read())
u.close()
show("object new", lambda: object.__new__(FileIO))
show("new extra", lambda: FileIO.__new__(FileIO, 1, 2, x=3))
show("new not type", lambda: FileIO.__new__(5))
show("new not sub", lambda: FileIO.__new__(int))

# argument checks
f = FileIO("data.bin")
for label, call in (("read 2", lambda: f.read(1, 2)), ("read kw", lambda: f.read(size=1)), ("readall 1", lambda: f.readall(1)),
                    ("readall kw", lambda: f.readall(x=1)), ("close 1", lambda: f.close(1)), ("close kw", lambda: f.close(x=1)),
                    ("write 0", lambda: f.write()), ("write kw", lambda: f.write(b=b"x")), ("readinto 0", lambda: f.readinto()),
                    ("seek 0", lambda: f.seek()), ("seek 3", lambda: f.seek(1, 2, 3)), ("seek kw", lambda: f.seek(pos=0)),
                    ("tell 1", lambda: f.tell(1)), ("truncate 2", lambda: f.truncate(1, 2)), ("fileno 1", lambda: f.fileno(1)),
                    ("readable kw", lambda: f.readable(x=1)), ("isatty 1", lambda: f.isatty(1)), ("open only 1", lambda: f._isatty_open_only(1)),
                    ("dealloc warn 0", lambda: f._dealloc_warn()), ("dealloc warn 2", lambda: f._dealloc_warn(1, 2)),
                    ("getstate 1", lambda: f.__getstate__(1)), ("getstate", lambda: f.__getstate__()), ("copy", lambda: copy.copy(f)),
                    ("unbound", lambda: FileIO.read(5)), ("unbound none", lambda: FileIO.fileno(io.BytesIO()))):
    show(label, call)

# the getters and the member
print("mode", f.mode, type(f.mode).__name__, f.closefd, f.closed, f._blksize > 1, f._finalizing)
for value in (True, False, 1, None):
    show("finalizing " + repr(value), lambda: (setattr(f, "_finalizing", value), f._finalizing)[1])
show("finalizing del", lambda: delattr(f, "_finalizing"))
for name in ("closed", "closefd", "mode", "_blksize"):
    show("set " + name, lambda: setattr(f, name, 1))
f.close()
f = FileIO("out.bin", "r+")
stat_size = f._blksize
f.truncate(1)
print("blksize after truncate", f._blksize)
f.close()
f = FileIO("data.bin")
f.close()
print("blksize after close", f._blksize)

# the repr
for path in ("data.bin", b"data.bin"):
    f = FileIO(path)
    print("repr", masked(repr(f)))
    f.name = 5
    print("repr name 5", masked(repr(f)))
    del f.name
    print("repr no name", masked(repr(f)))
    f.close()


class Loop(FileIO):
    pass


f = Loop("data.bin")
f.name = f
show("repr loop", lambda: repr(f))


class BadName:
    def __repr__(self):
        raise KeyError("no")


f.name = BadName()
show("repr bad name", lambda: repr(f))
f.close()


class NameProp(FileIO):
    @property
    def name(self):
        raise RuntimeError("asked")


show("repr name prop", lambda: repr(NameProp("data.bin")))
show("init name prop", lambda: NameProp.__init__(FileIO.__new__(NameProp), "data.bin"))

# the unclosed file's warning, and _dealloc_warn
def warn_rows(make):
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        make()
        gc.collect()
    return [(w.category.__name__, masked(str(w.message))) for w in caught]


def drop():
    FileIO("data.bin")


print("unclosed", warn_rows(drop))
print("unclosed closefd", warn_rows(lambda: FileIO(os.open("data.bin", os.O_RDONLY), closefd=True)))
keep = os.open("data.bin", os.O_RDONLY)
print("not closefd", warn_rows(lambda: FileIO(keep, closefd=False)))
os.close(keep)
f = FileIO("data.bin")
print("dealloc warn", warn_rows(lambda: f._dealloc_warn("src")))
f.close()
print("dealloc warn closed", warn_rows(lambda: f._dealloc_warn("src")))


class Noisy(FileIO):
    def close(self):
        print("noisy close", self._finalizing)
        super().close()


def drop_noisy():
    Noisy("data.bin")


print("noisy", warn_rows(drop_noisy))

# a subclass, the dict, weak references, the type
class Sub(FileIO):
    def read(self, size=-1):
        return b"<" + super().read(size) + b">"


s = Sub("data.bin")
s.note = "n"
print("sub", s.read(3), list(vars(s)), sorted(vars(s)), masked(repr(s)))
w = weakref.ref(s)
s.close()
del s
print("weak after", w())


class Slots(FileIO):
    __slots__ = ("extra",)


sl = Slots("data.bin")
sl.extra = 1
sl.other = 2
print("slots", sl.extra, sorted(vars(sl)), sl.read(2))
sl.close()
for line in FileIO("data.bin"):
    print("line", line)
    break
print(FileIO.__mro__[1].__name__, FileIO.__module__, FileIO.__qualname__, FileIO.__name__, FileIO.__flags__ & (1 << 10) != 0,
      sorted((k, type(v).__name__) for k, v in vars(FileIO).items() if k != "__doc__"), FileIO.__doc__.splitlines()[0])
print("io", io.FileIO is FileIO, isinstance(FileIO("data.bin"), io.RawIOBase), issubclass(FileIO, io.IOBase))

# many writes and reads
f = FileIO("many.bin", "w")
for i in range(20000):
    f.write(b"%d," % i)
f.close()
f = FileIO("many.bin")
print("many", len(f.readall()), f.tell())
f.close()
print("end")
'''


def test_fileio_answers_as_cpython() -> None:
    same(ROWS)


if __name__ == "__main__":
    test_fileio_answers_as_cpython()
    print("ok")
