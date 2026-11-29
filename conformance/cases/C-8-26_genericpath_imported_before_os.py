# clause: C-8-26
# spec: section 8
# status: P1
# source: the author's decision of 2026-11-29 (Question 77; review log RL-1109): Lib/genericpath.py:6, Lib/posixpath.py:29-30
#         and 127, Lib/os.py:66, and the os CPython's site imports at start
"""genericpath imported before os. Its body imports os, whose body imports posixpath, which reads genericpath._splitext
at its module level, so genericpath imported first meets a circular import, as under python -S. CPython's start has
imported os (through site), so a program's own first import of genericpath finds it whole: the module works, os and
posixpath are there, and os.path's functions are genericpath's. A module the program removes from sys.modules and imports
again runs its body afresh, as CPython's does: genericpath, posixpath and os all removed, genericpath's import meets the
circular import again, the error naming the module and the attribute."""
import sys

import genericpath

space = vars(genericpath)
print("imported:", genericpath.__name__, sorted(genericpath.__all__)[:4], genericpath.samefile(".", "."), genericpath.exists("."),
      genericpath.isdir("."), callable(space["_splitext"]))
print("os is there:", [name in sys.modules for name in ("genericpath", "os", "posixpath", "os.path", "stat", "abc")],
      space["os"] is sys.modules["os"], sys.modules["posixpath"].splitext.__doc__ == space["_splitext"].__doc__)

import os  # noqa: E402  -- after genericpath's import, which the case is about
import posixpath  # noqa: E402

print("the same modules:", os is space["os"], os.path is posixpath, os.path.exists is genericpath.exists,
      vars(posixpath)["genericpath"] is genericpath, os.path.splitext("a/b.txt"))

del sys.modules["genericpath"]
again = __import__("genericpath")
print("imported again:", again is not genericpath, vars(again)["os"] is os, again.exists("."), sys.modules["genericpath"] is again)

for name in ("genericpath", "posixpath", "os"):
    del sys.modules[name]
try:
    __import__("genericpath")
except AttributeError as error:
    print("all three removed:", type(error).__name__, error.name, type(error.obj).__name__, error.obj.__name__,  # type: ignore[attr-defined]
          [name in sys.modules for name in ("genericpath", "posixpath", "os")])
