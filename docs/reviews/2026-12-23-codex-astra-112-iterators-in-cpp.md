# Printed behaviour of eight native iterators at f4562a57

Reference CPython 3.15.2, local sources under `val/cpython-src/tree/Python-3.15.2`. Bella line numbers refer to this worktree. Programs and comparisons are alongside this report. `bash check.sh values` from this folder runs one example, using the untyped build wrapper, seed 0, and a ten-second timeout per execution. Each .diff compares stdout, stderr and status in that order. Unless otherwise stated both sides in a finding exit 0 with empty stderr.

## 1. A callable iterator's reduction ignores a replacement for builtins.iter

```python
import builtins
x = iter(int, 0)
saved = iter
builtins.iter = tuple
try:
    print(x.__reduce__()[0] is tuple)
finally:
    builtins.iter = saved
```

CPython prints `True`. Bella prints `False`. See the first row in `short.py` and the live and exhausted cases in `widths.py`. The same lookup controls copying. In the following rows replacing `iter` with a function returning a string makes `copy.copy(x)` return a str in CPython. Bella returns a callable_iterator while live and a tuple_iterator after exhaustion. Deleting the name gives CPython's AttributeError and still succeeds in Bella.

CPython `Objects/iterobject.c:257–269` calls `_PyEval_GetBuiltin` on every reduction before reading the two fields. `Python/ceval.c:2651–2657` looks in the current builtins and raises AttributeError if missing. Bella `runtime/src/iterating.cpp:369–375` uses `builtin("iter")`. That helper in `runtime/src/call.cpp:3449–3453` consults the startup copy made at 5182–5188 ahead of the live dictionary. Replacing an attribute of the builtins module is allowed under spec §4 E-06.

## 2. A saved bound method names the defining class in argument errors

```python
from itertools import product
f = product().__reduce__
try:
    f(1, 2)
except TypeError as e:
    print(str(e))
```

CPython prints `product.__reduce__() takes no arguments (2 given)`. Bella prints `object.__reduce__() takes no arguments (2 given)`. The distinction is the type name. Saving the method matters. CPython can call the descriptor directly in the expression `product().__reduce__(1)`, which names object. See the second and third lines of `bound.py` output for the saved and direct calls. Bella also names `object` for the bound `__sizeof__` of a callable iterator or a reversed object. For subclass methods the saved receiver name can be lost even when the native iterator supplies the method itself. In `methods.py` row 9, a saved `Pages.__length_hint__` bound to an instance reports `Pages.__length_hint__` in CPython and `reversed.__length_hint__` in Bella. This concerns argument errors only, independent of the exempt size values.

CPython `Objects/clinic/typeobject.c.h:159–160` registers a no-argument method. `Objects/methodobject.c:406–419,488–502` formats the bound callable through `Objects/object.c:976–1004`, which reads its qualified name. `Objects/methodobject.c:231–261` uses the actual receiver's type. Bella registers the inherited reducer at `runtime/src/types.cpp:3777` and supplies the literal object name at `runtime/prelude/bootstrap_c.py:1043–1047`. The inherited size method uses the same fixed owner at `runtime/src/types.cpp:4224–4225` and `runtime/src/call.cpp:57–58,70–73`. The reverse methods pass fixed names at `runtime/src/iterating.cpp:444,451,461`, and the three pool size methods do likewise at 1098–1099.

## 3. filterfalse switches to a changed input method partway through one next call

```python
from itertools import chain, filterfalse
class Letters(chain):
    pass
def select(item):
    Letters.__next__ = lambda self: 'c'
    return item == 'a'
print(next(filterfalse(select, Letters('ab'))))
```

CPython prints `b`. Bella prints `c`. Row 2 of `short.py`. The first test in `mutations.py` also prints the predicate's arguments, `a` then `b` in CPython and `a` then `c` in Bella.

CPython `Modules/itertoolsmodule.c:3420–3449` saves the input type's `tp_iternext` once at 3428, before the loop. Letters initially inherits chain's native implementation. Rejecting the first item goes back to the saved function even though the predicate installed a Python method. Bella `runtime/src/iterating.cpp:901–915` calls `iternext` anew each time around the loop. `runtime/src/ops.cpp:2482–2490` checks for an override at each pull, so it switches immediately.

## 4. reversed starts calling `__class_getitem__` after the sequence slot disappears

```python
class Meta(type):
    def __len__(cls):
        return 1
    def __getitem__(cls, i):
        return i
class Page(metaclass=Meta):
    def __class_getitem__(cls, i):
        return 42
r = reversed(Page)
del Meta.__getitem__
try:
    print(next(r))
except Exception as e:
    print(type(e).__name__)
```

CPython prints `TypeError`. Bella prints `42`. Row 3 of `short.py`. With length two in `mutations.py`, CPython raises TypeError then StopIteration. Bella returns the class subscription result twice.

CPython `Objects/enumobject.c:389–405,443–463` checks for a sequence at construction and uses `PySequence_GetItem` on every pull. `Objects/abstract.c:1841–1867` requires the sequence's `sq_item` and fails once it is removed. Bella `runtime/src/iterating.cpp:396–402,422–440` also checks at construction, then uses general `getitem` at 429. `runtime/src/ops.cpp:2109–2117` falls back to the class subscription hook after the missing item method.

## 5. chain.from_iterable reports the base name for a subclass call

```python
from itertools import chain
class Rows(chain):
    pass
try:
    Rows.from_iterable()
except TypeError as e:
    print('Rows' in str(e), 'chain' in str(e))
```

CPython prints `True False`. Bella prints `False True`. Row 4 of `short.py`. The two-argument calls through both a subclass and an instance in `mutations.py` also name chain in place of Pages, although both sides print `Pages.from_iterable` for the method's own qualified name.

CPython `Modules/clinic/itertoolsmodule.c.h:495–506` registers a one-argument class method. `Objects/methodobject.c:515–531,231–261` and `Objects/object.c:976–1004` obtain the bound class's qualified name to build the error. Bella `runtime/src/iterating.cpp:783–786,1327` binds to the right class but supplies the constant `chain.from_iterable` to `onearg` in `runtime/src/call.cpp:74–77`. This shares the argument checking issue in finding 2 and occurs on an ordinary direct call.

The same lookup omission changes the **exception class** in the last row of `bound.py`.

```python
from itertools import chain
class Name(str):
    def __str__(self):
        raise LookupError("name")
class Book(chain):
    pass
Book.__qualname__ = Name("Book")
try:
    Book.from_iterable()
except Exception as e:
    print(type(e).__name__)
```

CPython prints `LookupError`. Bella prints `TypeError`. CPython's formatting of the qualified name at `Objects/methodobject.c:249–261` uses `%S` and runs the supplied string conversion (`Objects/unicodeobject.c:3001–3008`). Bella's fixed method name skips it.

## 6. The duplicate-base error adds a module prefix

```python
from itertools import chain
try:
    class View(chain, chain):
        pass
except TypeError as e:
    print(e)
```

CPython prints `duplicate base class chain`. Bella prints `duplicate base class itertools.chain`. The same extra module name appears for all six itertools classes. In `inherit.py` these are rows `i i 0` and `i i 1` for i from 1 through 6, using a starred pair of bases. Both sides reject the class.

CPython `Objects/typeobject.c:3299–3306,3316–3325,3516` reads the repeated base's `__name__`. Bella `runtime/src/types.cpp:1071,1219` uses the internal name. For these six classes `runtime/src/iterating.cpp:1319–1323,1338–1343` retains the module prefix there and separately records where the public name starts.

## 7. The six itertools classes lack their annotation attributes

```python
from itertools import product
for name in ('__annotations__', '__annotate__'):
    try:
        print(getattr(product, name))
    except AttributeError as e:
        print(type(e).__name__)
```

CPython prints

```text
{}
None
```

Bella prints

```text
AttributeError
AttributeError
```

See `bound.py`, types 2–7. All six itertools classes give this difference. The two builtins agree.

CPython `Modules/itertoolsmodule.c:4171–4174,4188–4201` constructs these classes with `PyType_FromModuleAndSpec`. `Objects/typeobject.c:5683` sets the heap-type flag. The annotation getters at 2129–2165 and 2208–2275 accept these heap types and supply None and an empty dictionary when no annotation function is present. Bella builds all six via `builtin_type` at `runtime/src/iterating.cpp:1319–1323,1338–1343` and `runtime/src/core.cpp:29–40`. That path leaves the internal `heap_type` flag false (`runtime/include/bella/object.hpp:1453`). Both getters reject such types at `runtime/src/types.cpp:2011–2013,2028–2030`.

## Coverage and agreement

26 untyped builds ran with the local wrapper. Of the 19 programs that finished normally on both sides, 14 had identical stdout, stderr and status. The other five were `short.py`, `widths.py`, `mutations.py`, `inherit.py` and `bound.py`. Together they reproduce all seven findings. The programs use loops for sweeps. The short reproductions use individual calls. Counts below are cases or numbered checks within each file, so a case can print many lines.

| Program | Matching cases | Checks |
| --- | ---: | --- |
| values | 714 | 484 products of mixed pool sizes including zero, 126 permutations and combinations, 40 stream and reverse cases, 64 input and consumer pairings of the eight types. Full lists and repeated next with a default. |
| arguments | 606 | Positional and keyword arity, argument conversions, bool, int subclass, index hooks, negative and huge integers, floats, invalid inputs, eager and lazy reads and errors. |
| widths | 18 | Large positive and negative argument boundaries, including MemoryError and OverflowError. |
| reverse | 57 | Special methods and descriptors, length lies, length changes, missing or replaced methods, item errors, hints, state and exhaustion. |
| truth | 72 | Callable failures, sentinel comparison, truth errors, non-bool results, false predicates and malformed chain inputs. |
| consume | 510 | 192 ordinary and 312 failing cases across 24 forms, plus six pool construction errors. For eager types the consumer failures use a subclass override after the native pull. Checked exception class, args, traceback function names via `traceback.extract_tb`, context and cause. |
| protocol | 344 | Numbered checks including repeated pulls, reductions, hints, copying, weak references and assignment. Also 24 type and instance output lines covering ordered namespace keys, dir, repr without addresses, ABCs, equality and hash stability. |
| hints | 142 | 65 reverse state and copy cases and 77 subclass estimate cases. |
| derive | 88 | Final class refusal, overrides, super calls, slots, dictionaries, weakrefs, finalisers, and different construction signatures. |
| inherit | 191 of 203 | Multiple inheritance, abstract and slotted bases, diamonds and layout conflicts. The other 12 are finding 6. |
| reentry | 156 | Calls from callbacks and input methods, inner pulls and exhaustion, dropping the external reference, and generators. Included 60 matching reports of generator already executing, including where the error was caught. |
| release | 316 | Weak callbacks and finaliser order for inputs, callable, sentinel, predicate, pools and results, with failures, held first results and early drops. |
| unwind | 88 | Cleanup of partly read pools at ten lengths and subclass teardown, including resurrection. |
| state | 65 | Shallow and deep copies, StopIteration subclass payloads, active exception context and yield from. |
| pairs | 20 | Kept tuples remained distinct. After dropping a tuple, the diagnostic comparison of successive ids was true for all four producers on both sides. Hashes matched freshly built tuples. No finding relies on an id. |
| cycles | 54 | All 54 weak references cleared and the printed finaliser traces matched. All count lines in rows `(i, sub, steps)` are D-04, including i = 0 and 8 for callable and sentinel and i = 9 for chain.from_iterable. Counts happened to match. Order among cycle members is also D-04. |

## Limits

Seven programs ended at a named Bella stop with status 70. None of the stops count as findings.

- `pickle_rows.py` ran 144 CPython cases across protocols 0–5. Bella declined the pickle import, so no pickle round trip was compared. Pickle is P2+ in spec §§3 and 7.
- `construct.py` and `lookup.py` reached a str subclass used as a keyword name. The ordinary arguments and width cases were rerun in `arguments.py` and `widths.py`.
- `names.py` reached an implicit copyreg import. With an explicit import, `methods.py` reached the later metaclass override of `__getattribute__`, also declined in `descriptors.py`. `metadata.py` reached `wrapper_descriptor.__text_signature__`. The descriptor checks in `bound.py` omitted text signatures and the metaclass override.

An initial CPython-only preview of generator re-entry ended with signal 11 when the consumer could release the running generator's last reference. The compared generator rows keep a separate reference. I did not compare that crashing form. I tested callback re-entry during iteration and separate input failures during eager pool reads. I did not find a way for a pool being read to re-enter its own as-yet unallocated native iterator. All tests used the untyped build. No claim is made about typed optimisation or other itertools types.
