"""io.StringIO in C++, as Modules/_io/stringio.c has it (D15 (b), the author's B, 2026-12-07).

What a program sees of a StringIO: its construction (initial_value and newline, their checks and messages, a second __init__),
each newline mode's translation on write and on read and the decoder's `newlines`, read and readline with their sizes,
iteration (by its own readline, or a subclass's), seek, tell and truncate with their errors, a write past the end, the states
uninitialised and closed, __getstate__ and __setstate__ (and copy), a subclass, the object's dict and weak references, the
type's own attributes, and many writes.
"""

from __future__ import annotations

from pipeline.tests.test_compiled import same

ROWS = r'''
import copy
import io
import sys
import weakref
from io import StringIO


def show(label, f):
    try:
        print(label, "->", repr(f()))
    except Exception as e:
        print(label, "->", type(e).__name__, e)


# construction
for args, kwargs in (((), {}), (("abc",), {}), ((None,), {}), (("a\nb",), {"newline": None}), (("x",), {"newline": ""}),
                     (("x",), {"newline": "\r"}), (("x",), {"newline": "\r\n"}), (("x", "x"), {}), ((1,), {}), (("x", 1), {}),
                     ((), {"newline": "\n\0junk"}), ((), {"initial_value": "kw", "newline": "\n"}), ((), {"newlin": "\n"}),
                     (("a", "\n", 3), {}), ((), {"initial_value": "a", "x": 1}), (("\udc80",), {}), ((), {"newline": "\udc80"})):
    def make():
        s = StringIO(*args, **kwargs)
        return s.getvalue(), s.tell(), s.newlines, s.line_buffering
    show("new " + repr(args) + " " + repr(kwargs), make)

# each newline mode
text = "a\r\nb\rc\nd"
for newline in (None, "", "\n", "\r", "\r\n"):
    s = StringIO(newline=newline)
    s.write(text)
    s.seek(0)
    lines = []
    while True:
        line = s.readline()
        if not line:
            break
        lines.append(line)
    print("mode", repr(newline), repr(s.getvalue()), lines, repr(s.newlines))
    s = StringIO(text, newline=newline)
    print("initial", repr(newline), repr(s.getvalue()), list(s), repr(s.newlines))
s = StringIO(newline=None)
s.write("a\r")
print("split cr", repr(s.getvalue()), repr(s.newlines))
s.write("\nb")
print("then lf", repr(s.getvalue()), repr(s.newlines))
s = StringIO("a\r\nb", newline="")
print("limit at cr", repr(s.readline(2)), repr(s.readline()), repr(s.readline()))
s = StringIO("ab\r\ncd", newline="\r\n")
print("crlf limit", repr(s.readline(3)), repr(s.readline(1)), repr(s.readline()))

# read, readline
s = StringIO("hello\nworld\n")
print("read", repr(s.read(2)), repr(s.read(0)), repr(s.read(None)), repr(s.read()), repr(s.read(5)))
s.seek(0)
print("readline", repr(s.readline(3)), repr(s.readline(-1)), repr(s.readline(None)), repr(s.readline()))
s.seek(0)
print("readlines", s.readlines(), s.readlines())
for name, call in (("read str", lambda: s.read("x")), ("read two", lambda: s.read(1, 2)), ("read keyword", lambda: s.read(size=1)),
                   ("readline str", lambda: s.readline("x")), ("read big", lambda: s.read(2**70)),
                   ("next end", lambda: next(StringIO(""))), ("next", lambda: next(StringIO("x\ny"))),
                   ("next by name", lambda: StringIO("q").__next__()), ("iter", lambda: list(iter(StringIO("1\n2\n3"))))):
    show(name, call)

# seek, tell, truncate, a write past the end
s = StringIO("abcdef")
print("seek", s.seek(2), s.tell(), s.read(1), s.seek(0, 2), s.seek(0, 1), s.tell())
s.seek(10)
s.write("z")
print("past end", repr(s.getvalue()), s.tell())
s.seek(1)
s.write("XY")
print("overwrite", repr(s.getvalue()), s.tell())
for name, call in (("seek negative", lambda: s.seek(-1)), ("seek whence 3", lambda: s.seek(0, 3)), ("seek cur", lambda: s.seek(1, 1)),
                   ("seek end", lambda: s.seek(-1, 2)), ("seek str", lambda: s.seek("x")), ("seek whence str", lambda: s.seek(0, "x")),
                   ("seek big", lambda: s.seek(2**70)), ("seek none", lambda: s.seek()), ("seek keyword", lambda: s.seek(pos=0)),
                   ("truncate", lambda: (s.truncate(3), s.getvalue(), s.tell())), ("truncate none", lambda: s.truncate(None)),
                   ("truncate negative", lambda: s.truncate(-1)), ("truncate str", lambda: s.truncate("x")),
                   ("truncate big", lambda: s.truncate(2**70)), ("truncate default", lambda: (s.seek(1), s.truncate(), s.getvalue())),
                   ("truncate beyond", lambda: (s.truncate(9), s.getvalue()))):
    show(name, call)

# write
s = StringIO()
class Sub(str):
    def __str__(self):
        return "not this"
print("write", s.write("ab"), s.write(""), s.write(Sub("cd")), repr(s.getvalue()), type(s.getvalue()).__name__)
for name, call in (("write int", lambda: s.write(1)), ("write bytes", lambda: s.write(b"x")), ("write none", lambda: s.write()),
                   ("write two", lambda: s.write("a", "b")), ("write keyword", lambda: s.write(s="a"))):
    show(name, call)
many = StringIO()
for i in range(100000):
    many.write("x")
print("many", len(many.getvalue()), many.tell())

# closed
c = StringIO("abc")
c.close()
c.close()
print("closed", c.closed)
for name in ("getvalue", "read", "readline", "tell", "truncate", "readable", "writable", "seekable", "__getstate__", "__next__",
             "isatty", "flush", "__enter__", "readlines"):
    show("closed " + name, lambda: getattr(c, name)())
for name, call in (("closed seek", lambda: c.seek(0)), ("closed write", lambda: c.write("x")),
                   ("closed write int", lambda: c.write(1)), ("closed newlines", lambda: c.newlines),
                   ("closed line_buffering", lambda: c.line_buffering), ("closed setstate", lambda: c.__setstate__(("a", None, 0, None))),
                   ("closed iter", lambda: iter(c))):
    show(name, call)

# not initialised
u = StringIO.__new__(StringIO)
for name in ("getvalue", "read", "tell", "readable", "close"):
    show("uninit " + name, lambda: getattr(u, name)())
for name, call in (("uninit closed", lambda: u.closed), ("uninit write int", lambda: u.write(1)), ("uninit next", lambda: next(u)),
                   ("uninit newlines", lambda: u.newlines)):
    show(name, call)
u.__init__("late")
print("late init", u.getvalue(), u.closed)
r = StringIO("first")
r.read(2)
r.__init__("second", "\r")
print("reinit", repr(r.getvalue()), r.tell(), r.newlines)

# state
s = StringIO("ab\ncd", newline="\r\n")
s.seek(2)
s.extra = 1
state = s.__getstate__()
print("state", state)
t = StringIO.__new__(StringIO)
t.__setstate__(state)
print("setstate", repr(t.getvalue()), t.tell(), vars(t), repr(t.read()))
for name, bad in (("short", ("a", None, 0)), ("list", ["a", None, 0, None]), ("value int", (1, None, 0, None)),
                  ("newline bad", ("a", "x", 0, None)), ("pos str", ("a", None, "0", None)), ("pos negative", ("a", None, -1, None)),
                  ("dict list", ("a", None, 0, [])), ("longer", ("a", None, 1, {"k": 2}, "more")), ("value none", (None, None, 0, None))):
    t = StringIO()
    show("setstate " + name, lambda: (t.__setstate__(bad), t.getvalue(), t.tell(), vars(t)))
c = copy.copy(s)
print("copy", repr(c.getvalue()), c.tell(), vars(c), c is not s)
print("reduce", type(s.__reduce_ex__(2)).__name__)

# a subclass
class Lines(StringIO):
    def __init__(self, value, tag):
        super().__init__(value)
        self.tag = tag
    def readline(self, size=-1):
        line = super().readline(size)
        return line.upper()
print("subclass", list(Lines("a\nb\n", "t")), Lines("x", "t").tag)
class Bad(StringIO):
    def readline(self, size=-1):
        return b"bytes"
show("subclass bad readline", lambda: next(Bad("x")))
class Slots(StringIO):
    __slots__ = ("extra",)
sl = Slots("v")
sl.extra = 1
sl.other = 2
print("slots", sl.extra, vars(sl), sl.getvalue())

# dict, weak references, the type
s = StringIO()
s.note = "n"
w = weakref.ref(s)
print("dict", vars(s), w() is s)
del s
print("weak after", w())
print(StringIO.__mro__[1].__name__, StringIO.__module__, StringIO.__qualname__, StringIO.__flags__ & (1 << 10) != 0,
      sorted(k for k in vars(StringIO) if not k.startswith("__") or k in ("__getstate__", "__setstate__", "__init__", "__new__", "__next__")),
      type(StringIO.getvalue).__name__, type(StringIO.closed).__name__, type(StringIO.__next__).__name__, type(StringIO.__init__).__name__,
      type(StringIO.__new__).__name__, StringIO.__doc__.splitlines()[0])

# print and redirect_stdout
import contextlib
buf = StringIO()
with contextlib.redirect_stdout(buf):
    print("captured", 1, 2)
print("redirected", repr(buf.getvalue()))
print("end")
'''


def test_stringio_answers_as_cpython() -> None:
    same(ROWS)


if __name__ == "__main__":
    test_stringio_answers_as_cpython()
    print("ok")
