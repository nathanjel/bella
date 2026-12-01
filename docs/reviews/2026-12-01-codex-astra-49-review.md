Codex `gpt-6.2-astra` at low reasoning effort, 2026-12-01. Verbatim. Tag A49 in the review log. Range `f4ba545..f31e301`:
everything since review F48's range ended, asked for after queue item 5 (a call hands its temporaries over, Question 30, and
a starred call's tuple as itself, Question 29), a step that changes what programs do broadly (the author's rule of
2026-11-22), with the day's other steps riding along (frame slots, json's walks in C++, the thin invoke, names interned once,
the %T/%N sweep) and the earlier ones of the range. Run non-interactively (standard input closed) in its own worktree
(`bella-r49`) with a two-slot build wrapper, the prompt worded as conformance and ordered by the steps' breadth. The session
ran each of the seven programs again on both sides, on the reviewed head, before any verdict (all seven reproduced), and
pinned the classes behind them in C-9-15 (a temporary receiver, three failed bindings with two parameters bound, two wide
calls) and in `pipeline/tests/test_review_2026_12_01_a49.py`.

---

# Bella R49 differential review

Reviewed `f4ba545..f31e301`. Each program below ran with `.venv/bin/python` (3.15.2) and `./r49-bella`. The two output blocks are stdout from those runs. CPython paths are relative to the local pinned source tree at `/home/nathan/workspaces/nth/bella-r48/review/q40/cpython-tree/cpython-3.15.2`.

## Argument 65 survives deletion of the sole parameter holding it

```python
class X:
    def __del__(self):
        print("del")

def f(*args):
    del args
    print("body")

f(X())
f(0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, X())
```

CPython 3.15.2

```text
del
body
del
body
```

Bella

```text
del
body
body
del
```

High confidence. The first call controls for the varargs tuple. In the second, pipeline/l2/lifetimes.py:109–110 excludes index 64 from the handover and runtime/src/call.cpp:350–355 shares it when building the varargs tuple at lines 373–377. The caller therefore keeps the final argument through the body. CPython Python/ceval.c:1775–1790 packs all surplus arguments, and _PyEvalFramePushAndInit_Ex at line 2074 releases the input containers after frame initialization.


## A temporary method receiver survives del self

```python
import sys

class X:
    def __init__(self, name):
        self.name = name
    def __del__(self):
        print(self.name, type(sys.exception()).__name__)
    def method(self, x):
        del self, x
        print("body")

def f(a):
    pass

X("receiver").method(X("argument"))
try:
    f(X("bound"), extra=X("unexpected"), tail=X("tail"))
except TypeError:
    print("caught")
```

CPython 3.15.2

```text
receiver NoneType
argument NoneType
body
unexpected NoneType
tail NoneType
bound NoneType
caught
```

Bella

```text
argument NoneType
body
receiver NoneType
unexpected NoneType
tail NoneType
bound NoneType
caught
```

High confidence. Bella runtime/src/call.cpp:129–142 prepends the receiver borrowed from the bound method and shifts only the explicit arguments into the handover mask. The caller still holds the method and thus its receiver. CPython Python/bytecodes.c:4242–4252 passes the owner as self, and lines 4615–4647 transfer the arguments into the frame. Deleting self runs its finalizer before the next deletion. The failed-binding row in the same run is a control.


## A bound method loses the reference to explicit argument 64

```python
class X:
    def __del__(self):
        print("drop")
class C:
    def m(self, *args):
        del args
        print("body")

c = C()
c.m(0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, X())
print("after call")
```

CPython 3.15.2

```text
body
drop
after call
```

Bella

```text
body
after call
```

High confidence. Bella runtime/src/call.cpp:137–142 shifts a 64-bit mask left to insert self. Bit 63 falls off, and the right shift in Back cannot restore it. The callee shares the argument, while the caller’s cleanup at runtime/include/bella/runtime.hpp:1171 sees a cleared bit. The last reference is lost and the finalizer never runs. CPython Python/codegen.c:4096 and 4389–4478 lower this wide method call through CALL_FUNCTION_EX. Python/bytecodes.c:5778–5798 releases the argument containers after calling the method.


## Failed binding of a wide positional call reverses two finalizers

```python
class X:
    def __init__(self, n):
        self.n = n
    def __del__(self):
        print(self.n)

def f():
    pass

try:
    f(0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, X(1), X(2))
except TypeError:
    print("caught")
```

CPython 3.15.2

```text
2
1
caught
```

Bella

```text
1
2
caught
```

High confidence. CPython Python/codegen.c:4389–4478 emits CALL_FUNCTION_EX for this argument count even though the source has no star. Python/ceval.c:2114–2133 retains the input tuple across binding failure and then decrefs it. Objects/tupleobject.c:255–278 (tuple_dealloc) clears its elements from the end. Bella hands the arguments directly to runtime/src/call.cpp:378–379, which drops excess positionals from the beginning. Both deaths occur before the handler without any garbage collection.


## Failed binding clears already-bound parameters in the opposite order

```python
class X:
    def __init__(self, n):
        self.n = n
    def __del__(self):
        print(self.n)

def f(a, b, *, c):
    pass

try:
    f(X(1), X(2))
except TypeError:
    print("caught")
```

CPython 3.15.2

```text
2
1
caught
```

Bella

```text
1
2
caught
```

High confidence. Bella runtime/src/call.cpp:467–474 detects the missing keyword-only argument and clears params from the first slot to the last. CPython Python/ceval.c:2046–2051 discards the unfinished frame; Python/frame.c:93–103 closes its local slots from the end. The same reversal occurred in the larger probe for a duplicate argument and for excess positionals combined with a bound keyword-only argument.


## JSON encoding releases a removed dict value before its key

```python
import json
class Key(str):
    def __del__(self):
        print("key")
class Value:
    def __del__(self):
        print("value")
def replace(obj):
    data.clear()
    return 1
data = {Key("k"): Value()}
print(json.dumps(data, default=replace))
```

CPython 3.15.2

```text
key
value
{"k": 1}
```

Bella

```text
value
key
{"k": 1}
```

High confidence. The default callback clears the exact dict while the encoder holds the current pair. CPython Modules/_json.c:1779–1793 holds both references across the callback and explicitly decrefs key and then value. Bella runtime/src/json.cpp:683–690 declares key before value in the loop. C++ destroys those locals in reverse declaration order. The JSON text agrees while the two synchronous finalizers run in opposite orders.


## An empty module name loses its separator in a user exception’s JSON note

```python
import json

class Rows(list):
    __module__ = ""

class Problem(Exception):
    pass

def fail(obj):
    raise Problem

try:
    json.dumps(Rows([object()]), default=fail)
except Problem as error:
    print(error.__notes__)
```

CPython 3.15.2

```text
['when serializing .Rows item 0']
```

Bella

```text
['when serializing Rows item 0']
```

High confidence. Bella runtime/src/json.cpp:56–57 builds the list-item note with fully_qualified_name. In runtime/src/core.cpp:1148–1152 that function tests module.empty() and returns the bare qualname. CPython Modules/_json.c:1906 formats the note with %T. Objects/typeobject.c:1711–1720 includes the separator for every Unicode module name except builtins and __main__, including the empty string. The program reads the notes list of its own exception.


## Checked and found to agree

- For ordinary Python calls, deleting a one-element `*args` parameter and deleting a `**kwargs` parameter both finalized their temporary before the following print. A starred call with a fresh tuple and keywords finalized its positional argument on rebinding and its keyword argument on deletion.
- The generator finalized its temporary before its first yield. A class constructor and a callable instance kept the temporary through their Python bodies. A starred bound method on a named receiver also kept the temporary through the body.
- The missing-positional, missing-keyword-only, excess-positional, positional-only conflict, duplicate-value and unexpected-keyword probes raised the same TypeErrors with the same messages. The positional-only and unexpected-keyword cases also agreed on finalizer order.
- Starred construction of BaseException, Exception, a Python exception subclass, StopIteration, KeyError, AttributeError, ImportError, SystemExit, RuntimeError and OSError agreed on argument count and the lifetime of a temporary argument. Starred itemgetter agreed on the retrieved values and on release of its two keys. Two equal starred lru_cache calls ran the wrapped function once. Partial agreed on the result and lifetime of a starred temporary.
- The JSON scanner and scanstring produced identical output on 1,040 calls using 130 short inputs and four index choices. The comparisons included successful results and end offsets, exception types, arguments and error positions. Inputs combined quotes, backslashes, Unicode escape fragments, a non-BMP character, a control character, container delimiters and number fragments.
- JSON encoding agreed for control characters, DEL, non-ASCII characters, a non-BMP character and a lone surrogate under both ensure_ascii settings. Numeric decoding and re-encoding agreed for overflow to infinity, signed underflow, a subnormal, negative zero and the maximum finite double tested. Numeric parse hooks, a custom string encoder, sorted dict-subclass items and nested list/dict error notes also agreed in the tested cases.
- Both branches of a conditional argument expression followed by a raising argument released the newer temporary before the older one, then entered the handler and finally block. This exercised frame-slot reuse and unwinding in a nested region.
- Reversed strided memoryview reads, hex output and writes agreed, as did equality across signed/unsigned byte formats. BytesIO refused to close while an exported view was live and reflected a write after release. genericpath and os.path exposed the same tested function, and rebinding builtins.abs affected the next direct call in both runs.
