# Bella differential review, workers 18 and 20

All CPython line numbers refer to `val/cpython-src/tree/Python-3.15.2/`. Program names are relative to `val/a111/`. Unless stated otherwise both runs exited 0 with empty stderr.

## 1. A metaclass hook and the escaping AttributeError lose the name's str subclass

`names.py`

```python
class Name(str): pass
class Recording(type):
    def __getattr__(cls, name):
        print(type(name).__name__,name)
        raise AttributeError
class Reading(metaclass=Recording):
    pass
try:
    getattr(Reading,Name("x"))
except AttributeError as e:
    print(type(e.name).__name__,e.name,e.obj is Reading)
```

CPython printed

```
Name x
Name x True
```

Bella printed

```
str x
str x True
```

CPython passes the supplied name through `Python/bltinmodule.c:1315–1334`, `Objects/object.c:1311–1342` and `Objects/typeobject.c:11129–11134,11066–11084` to the hook. The outer read uses that same name to augment the exception (`Objects/object.c:1290–1305`). Bella's `runtime/src/call.cpp:899–911` interns the text and passes that exact str into lookup. Both `runtime/src/types.cpp:417–427` and `runtime/src/ops.cpp:1430–1444` consequently see the converted name. This changes a printed type, independent of string identity.

## 2. Capturing a comprehension target changes a same-named nonlocal read in CPython

`nonlocal_cell.py`

```python
def outer():
    i=70
    def inner():
        nonlocal i
        [lambda:i for i in range(3)]
        print(i)
    inner()
    print(i)
outer()
```

CPython printed

```
2
70
```

Bella printed

```
70
70
```

In CPython, `Python/codegen.c:4851–4870,4917–4930` saves and restores a local by its varnames index but makes the captured cell at the freevars index when the outer scope marks the name FREE. The disassembly of this program confirms that these land in different slots. It saves and restores slot 0, makes and writes the new cell at slot 1 and then reads slot 1 with LOAD_DEREF. The enclosing function keeps its original cell.

Bella gives the loop its own helper (`pipeline/l1/frontend.py:2295–2306,2336–2346`). In `nonlocal_cell-on.cpp:93–114` the caller retains its closure cell across the guarded call. Lines 125–148 allocate and update a different cell in the helper. Thus the original binding remains visible in both functions.

This also changes later writes. In `cells.py` rows 13–15, a subsequent walrus in a comprehension condition writes 4 to `i`. Both inner functions see 4, then CPython's outer function prints 70 and Bella's prints 4. The captured cell has separated from the outer one only in CPython.

The same three differing lines appear with `BELLA_COUNTED=off` in `combined-off.diff`. The emitted C++ for that build has no `rt::range_here` or `rt::range_step`. The difference is independent of the counter optimisation.

## 3. Augmenting a hook's AttributeError skips the exception's __setattr__

`fields.py`

```python
class Recording(AttributeError):
    def __setattr__(self,key,value):
        print('set',key)
        super().__setattr__(key,value)
class Raising(type):
    def __getattr__(cls,name):
        raise Recording
class Reader(metaclass=Raising): pass
try: Reader.x
except Recording as e: print(e.name, e.obj is Reader)
```

CPython printed

```
set name
set obj
x True
```

Bella printed

```
x True
```

CPython's outer read calls `_PyObject_SetAttributeErrorContext` (`Objects/object.c:1290–1305,1339–1342`). It assigns both fields with `PyObject_SetAttr`, so the override runs in order. When the metaclass hook raises at `runtime/src/types.cpp:427`, Bella's `runtime/src/ops.cpp:1436–1443` writes both fields with `set_exception_field`. That directly replaces the stored values (`runtime/src/core.cpp:1466–1470`), skipping both calls.

## 4. Deleting absent __abstractmethods__ reports a name and a class

Reduced from `abstract.py` row 1, also seen on repeated deletion through the original getset and an alias on abstract and concrete ABCs in rows 20–21, 46–47, 64–65 and 90–91.

```python
class Blank: pass
try: del Blank.__abstractmethods__
except AttributeError as e: print(e.name, e.obj is Blank)
```

CPython printed

```
None False
```

Bella printed

```
__abstractmethods__ True
```

CPython's `Objects/typeobject.c:1767–1773` raises AttributeError with a positional argument when the dictionary has no entry. There is no outer read to annotate the error. Bella's deleter (`runtime/src/types.cpp:1422–1427`) uses `raise_attribute_error`, which explicitly fills both fields (`runtime/src/core.cpp:1588–1595`).

## 5. A metaclass selecting object.__getattribute__ still binds class descriptors in Bella

Reduced from `ordinary.py`.

```python
class Ordinary(type):
    __getattribute__ = object.__getattribute__
    def __getattr__(cls, name): return "hook"
class Recording(metaclass=Ordinary):
    @classmethod
    def read(cls): pass
print(type(Recording.read).__name__)
```

CPython printed

```
classmethod
```

Bella printed

```
method
```

Both sides run this explicit selection of the built-in getter. CPython's hook recognises the generic getter and takes the generic lookup branch (`Objects/typeobject.c:11115–11126`). That lookup returns the value in the object's dictionary directly (`Objects/object.c:1954–1971`). Here the object is Recording and its dictionary holds the classmethod.

Bella accepts the built-in getter (`runtime/src/types.cpp:699–705`). It dispatches the class read to `type_getattr` (`runtime/src/ops.cpp:1603`), which uses type lookup even with that getter selected (`runtime/src/types.cpp:417–427`). It binds the value from Recording's namespace (`runtime/src/types.cpp:403–406,626–629`), producing a method (`runtime/prelude/builtins.py:551–560`).

## Agreement and limits

I compared stdout, stderr and status with `PYTHONHASHSEED=0`, a ten-second timeout per execution, the workspace CPython with `-P -s` and binaries built by `val/wbuild.py`. Of 27 builds, 23 completed the comparison with exit 0 and empty stderr on both sides. Four binaries stopped by name with status 70. All five reproductions above were run separately. `verify.py` checks their source and output against the report. The findings describe behaviour on this tree. I did not compare against the parent commits to establish when each difference began.

Counts below are observations, including repeated loop turns, excluding extra trace lines. The two oracle settings and the combined build repeat coverage.

| Program | Matching rows | Coverage |
|---|---:|---|
| typed | 480/480 in each setting | Strict mypy, then oracle off. One to three arguments, all four comprehension forms, signs, empty and zero-step cases, bool and int subclass, boundaries through ±2**100, early exceptions. The 96 argument sets use the same five functions. |
| context | 21/21 | Module, function, class, method, lambda, generator, finally, break, decorator and default, nested clauses, walrus, restoration and generator locals |
| cells | 18/20 | Closures, nesting, empty and exceptional exits. Rows 13 and 15 are finding 2. |
| rebinding | 24/24 | Global replacement, deletion and restoration, globals(), builtins, parameter, local, nonlocal and class shadowing, mutation in arguments, elements and filters, keyword and unpacked calls |
| gen | 11/11 | Deferred iteration, close, nested clauses, replaced range, iterator and iterable release |
| lifetimes | 205/205 | Index calls and failures, temporary arguments, partial list, set and dict cleanup, generator consumption, first, middle and last failures |
| hooks | 256/256 | Two inherited levels, changed hooks during lookup, returned descriptor, exception fields, default and optional reads |
| classreads | 432/432 | Functions, class and static methods, property, slot, getters, setters, precedence, raising and missing descriptors, super(), vars and dir |
| dynamic | 15/15 | Callable and descriptor hooks, binding failure, deletion during lookup, adding and removing a getter, finalisers |
| abstract | 82/91 | Abstract and concrete ABCs, getset alias, setting, deletion, reads and instantiation. The nine differing rows are finding 4. |
| borrowed, getsets, during | 275/275, 2/2, 2/2 | Borrowed slots, member descriptors, properties and getsets, related and unrelated instances, dictionary order including during mro() |
| library, inspection | 78/78, 168/168 | Enum members and misses, typing and built-in generics, static and ordinary lookup |

The single `combined-off` build reran the seven range programs including the reduced cell case, with oracle off. Of 770 output lines including section markers, 767 matched CPython. All 770 matched the corresponding enabled runs. In the emitted C++, `typed-on.cpp:897,1025,1219` guard one-, two- and three-argument comprehensions. The generator at line 1406 advances by `rt::for_next`. The two generator clauses in `gen-on.cpp:634,647` also use ordinary iteration. No counter-specific difference surfaced.

The first list comprehension in `scopes.py` stopped at `locals()`. Its later rows were not reached in that binary. `context.py` tests those surroundings without the declined calls. Custom Python metaclass getters alone and with a hook (`standalone.py`, `custom.py`) and direct `type.__getattribute__` (`explicit.py`) also stopped by name. I did not test the time converter, outside the two requested families.
