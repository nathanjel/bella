# clause: C-8-28
# spec: section 8
# status: P1
# source: Objects/obmalloc.c and Python/errors.c (PyErr_NoMemory), Objects/unicodeobject.c (PyUnicode_New, pad, unicode_zfill),
#         Objects/bytesobject.c (_PyBytes_FromSize), Objects/bytearrayobject.c (PyByteArray_Resize), Python/formatter_unicode.c
"""Review R51 (RL-1136; the author's decision of 2026-12-03, A): an allocation of a size the program chose that no host can give
(2**62 bytes) raises MemoryError the program can catch, where the compiled program used to end by SIGABRT. Section 8: allocation
failure raises MemoryError where the runtime can detect it. The program goes on after each."""
from collections.abc import Callable

HUGE = 2**62


def show(label: str, f: Callable[[], object]) -> None:
    try:
        print(label, repr(f())[:40])
    except MemoryError as e:
        print(label, "MemoryError", e.args)
    except Exception as e:  # noqa: BLE001  # the row shows what any other raise is
        print(label, type(e).__name__)


show("zfill", lambda: "a".zfill(HUGE))
show("bytes zfill", lambda: b"a".zfill(HUGE))
show("bytearray zfill", lambda: bytearray(b"a").zfill(HUGE))
show("bytes center", lambda: b"a".center(HUGE))
show("percent width", lambda: "%*d" % (HUGE, 1))  # noqa: UP031  # the row is %-formatting
show("format width", lambda: format(1, str(HUGE) + "d"))
show("format str width", lambda: format("a", ">" + str(HUGE)))
show("bytes", lambda: bytes(HUGE))
show("bytearray", lambda: bytearray(HUGE))
show("str join", lambda: "".join(["a"]) * 1)
print("went on")
