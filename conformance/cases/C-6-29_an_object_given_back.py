# clause: C-6-29
# spec: section 2 (identity of equal immutable values, D-03); RL-973 (review F48): where CPython gives the object back
# status: P1
# source: Objects/longobject.c (long_long: an exact int as it is; long_abs, long_round, int___floor__ and the rest),
#         Objects/typeobject.c (type_name: a heap type's ht_name), Modules/_io/bytesio.c (the shared buffer: getvalue,
#         read_bytes)
"""An operation that gives back the object it was given, where CPython's does. An int's operations that are the int itself
(`+x`, `abs(x)` of one not negative, `x.real`, `int(x)`, `x.__index__()`, `round(x)`, `math.floor(x)` and the rest) give an
exact int back as it is; a subclass's instance is an exact copy. A class's `__name__` and `__qualname__` are the objects it was given (by its statement, `type()` or an
assignment), the same at every read; a static built-in type's are made at each read. A BytesIO
made of a bytes object gives that object back from getvalue, from a read of all of it from the start and from its state,
until it is written to; then getvalue gives one new object, again at every call."""
import io
import math


class Sub(int):
    pass


class Named:
    pass


x = 10 ** 30
s = Sub(10 ** 30)
print("int", +x is x, abs(x) is x, abs(-x) is x, x.real is x, x.numerator is x, x.conjugate() is x, x.__index__() is x,
      int(x) is x, x.__int__() is x, x.__trunc__() is x, x.__floor__() is x, x.__ceil__() is x, round(x) is x,
      round(x, 0) is x, math.floor(x) is x, math.trunc(x) is x, x.as_integer_ratio()[0] is x)
print("subclass", type(+s).__name__, +s is s, int(s) is s, s.__index__() is s, type(abs(s)).__name__)
print("bool", type(+True).__name__, +True is True, int(True) is True, True.real is True, type(abs(False)).__name__)
print("name", Named.__name__ is Named.__name__, Named.__qualname__ is Named.__qualname__)
made = "".join(["Ma", "de"])
qual = "".join(["Outer.", "Made"])
M = type(made, (), {"__qualname__": qual})
print("type()", M.__name__ is made, M.__qualname__ is qual, type(made, (), {}).__qualname__ is made)
renamed = "".join(["Re", "named"])
M.__name__ = renamed
M.__qualname__ = renamed
print("set", M.__name__ is renamed, M.__qualname__ is renamed, M.__name__ is M.__name__)
print("types", int.__name__ is int.__name__, int.__name__ == "int", io.BytesIO.__name__ is io.BytesIO.__name__,
      io.BytesIO.__qualname__ is io.BytesIO.__qualname__)

data = b"one line, no newline"
b = io.BytesIO(data)
print("bytesio", b.getvalue() is data, b.read() is data, b.tell())
b.seek(0)
print("readline", b.readline() is data, b.__getstate__()[0] is data)  # type: ignore[index]
b.seek(0)
print("part", b.read(3) is data, b.read() is data)
b.seek(0)
b.write(b"ONE")
v = b.getvalue()
print("written", v is data, v == data, b.getvalue() is v, v[:3])
b.seek(0)
print("read after", b.read() is v)
view = b.getbuffer()
print("exported", b.getvalue() is v, b.getvalue() == v)
view.release()
small = io.BytesIO(b"a")
print("one byte", small.getvalue() == b"a")

# a stream made of a bytes object reads it in place, and its first write, resize or export copies it: the object stays
lazy = io.BytesIO(b"first\nsecond\nthird")
print("lines", lazy.readline(), lazy.readlines(), [line for line in io.BytesIO(b"a\nb")])
lazy.seek(2)
target = bytearray(4)
print("readinto", lazy.readinto(target), bytes(target), lazy.read1(3), lazy.read(2))
lazy.seek(1)
lazy.write(b"X")
print("written in the middle", lazy.getvalue())
source = "".join(["ab", "cdef"]).encode()
cut = io.BytesIO(source)
cut.truncate(3)
print("truncated", cut.getvalue(), source)
viewed = io.BytesIO(source)
with viewed.getbuffer() as m:
    m[0] = 65
print("through a view", viewed.getvalue(), source)
beyond = io.BytesIO(source)
beyond.seek(8)
beyond.write(b"z")
print("beyond the end", beyond.getvalue(), source)
again = io.BytesIO(source)
again.__init__(b"other")  # type: ignore[misc]
print("made again", again.getvalue(), again.read())
state = io.BytesIO()
state.__setstate__((source, 2, None))  # type: ignore[attr-defined]
print("state", state.getvalue() is source, state.read())
