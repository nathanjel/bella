"""print in C++, as bltinmodule.c's builtin_print has it (D15, the author's A, 2026-12-07).

The clinic's parser first: the objects by position, sep, end, file and flush by keyword only, an unknown keyword named with
its suggestion, and flush's truth taken there, before the file is looked up or anything is written. Then builtin_print_impl:
the file (sys.stdout read from sys's dict: "lost sys.stdout" when it has none, nothing at all when it is None), sep and end
checked (a str or a subclass's instance; the message has the type's tp_name), and each object written as PyFile_WriteObject
writes it: the file's write looked up again each time, before str() of the object, then called with that text; a separator
and an end not given are " " and "\n"; then the file's flush when asked. And print's own attributes.
"""

from __future__ import annotations

from pipeline.tests.test_compiled import same

ROWS = r'''
import collections
import io
import sys


class Log:
    """A file that says what print asks of it."""
    def __init__(self, label="f"):
        self.label, self.got = label, []
    @property
    def write(self):
        print("lookup", self.label, file=sys.stderr)
        def write(text):
            self.got.append((type(text).__name__, text))
            return len(text)
        return write
    def flush(self):
        self.got.append(("flush", None))


class Loud:
    def __init__(self, label):
        self.label = label
    def __str__(self):
        print("str of", self.label, file=sys.stderr)
        return self.label


def show(label, f):
    try:
        print(label, "->", f())
    except Exception as e:
        print(label, "->", type(e).__name__, e)


f = Log()
print(1, "a", None, 2.5, file=f)
print(file=f)
print(1, 2, sep=None, end=None, file=f)
print(1, 2, sep="--", end="!\n", file=f)
print(*[], sep="x", file=f)
print("x", file=f, flush=True)
print("y", file=f, flush=0)
print(f.got)

# what is looked up, made and written, and in which order (stderr carries the lookups; stdout what the file got)
order = []
class Ordered:
    @property
    def write(self):
        order.append("lookup")
        return lambda text: order.append(("write", text))
class S:
    def __init__(self, s):
        self.s = s
    def __str__(self):
        order.append("str " + self.s)
        return self.s
print(S("a"), S("b"), file=Ordered())
print(order)

# a str subclass: str() of it, its own __str__ when it has one
class Sub(str):
    pass
class SubStr(str):
    def __str__(self):
        return "own"
f = Log()
print(Sub("v"), SubStr("w"), sep=Sub("|"), end=SubStr("e"), file=f)
print(f.got)
sep = "::"
seen = []
class Identity:
    def write(self, text):
        seen.append(text is sep)
print(1, 2, sep=sep, file=Identity())
print("the separator itself", seen)

# flush's truth comes first, before the file or any write
class B:
    def __bool__(self):
        raise KeyError("bool")
f = Log()
show("flush raises", lambda: print("not written", file=f, flush=B()))
print(f.got)
show("flush raises, no stdout", lambda: print("x", file=None, flush=B()))

# the checks of sep and end, after the file
show("sep int", lambda: print(1, sep=3, file=Log("s")))
show("end list", lambda: print(1, end=[], file=Log("e")))
show("sep dotted", lambda: print(1, sep=collections.OrderedDict(), file=Log("d")))
show("no write", lambda: print(1, file=object()))
show("write raises", lambda: print(1, 2, file=io.BytesIO()))
class BadStr:
    def __str__(self):
        return 5
f = Log()
show("str not a str", lambda: print("first", BadStr(), file=f))
print(f.got)
class NoFlush:
    def write(self, text):
        pass
show("no flush", lambda: print(1, file=NoFlush(), flush=True))

# keywords
show("unknown", lambda: print(1, x=1))
show("near", lambda: print(1, sepp=1))
show("five", lambda: print(1, sep="", end="", file=Log("k"), flush=False, extra=1))
show("by mapping", lambda: print(1, 2, **{"sep": "+", "file": Log("m")}))

# sys.stdout: read from sys's dict each time, None, gone
saved = sys.stdout
buf = io.StringIO()
sys.stdout = buf
print("to the buffer", 1)
sys.stdout = None
print("to nowhere")
del sys.stdout
try:
    print("lost")
except RuntimeError as e:
    lost = str(e)
sys.stdout = saved
print("buffer", repr(buf.getvalue()), lost)
print("many", *range(30))

# print itself
print(type(print).__name__, print.__module__, print.__qualname__, print.__self__ is __builtins__ or print.__self__.__name__,
      print.__doc__.splitlines()[0])
'''


def test_print_answers_as_cpython() -> None:
    same(ROWS)


if __name__ == "__main__":
    test_print_answers_as_cpython()
    print("ok")
