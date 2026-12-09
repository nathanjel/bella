# Bella review A54 (B3, `62e4d53`: `_datetime` in C++): codex, gpt-6.2-astra

- **Date:** 2026-12-09
- **Reviewer:** `codex exec` (codex-cli 0.175.0), model `gpt-6.2-astra`, reasoning effort medium, sandbox `workspace-write`,
  stdin closed; the author's choice for this round while agy's weekly quota is spent
- **Scope:** phase 2's B3 (`62e4d53`): `runtime/src/datetime.cpp` against `Modules/_datetimemodule.c`, its clinic parsers and
  `Python/pytime.c`, and the runtime's dispatch to the new kinds (ops.cpp, core.cpp, types.cpp) and the named capsule, in the
  worktree `bella-r54` at `37393c9` (whose runtime and pipeline are `62e4d53`'s)
- **Reference interpreter:** CPython 3.15.2 (the worktree's `.venv/bin/python`), its C source read from the 3.15.2 tarball

One narrow run, as the cross-check rule asks for a step that changes runtime semantics broadly: about fifteen minutes and
128k tokens, eleven programs through a one-build-at-a-time wrapper (`r54/both`: compiled and CPython, `PYTHONHASHSEED=0`).
The report is as codex wrote it (`r54/A54-codex-review.md`), its headings one level down. Tag A54 in the review log.

## Bella 62e4d53 differential review

Outputs below use the pinned CPython 3.15.2 and this worktree's compiler through `r54/both` with `PYTHONHASHSEED=0`. File and line references use that CPython source tree and this commit.

### 1. An OverflowError raised by a timestamp's __index__ escapes untranslated

```python
from datetime import datetime, UTC

class Index:
    def __index__(self): raise OverflowError('custom')

try: datetime.fromtimestamp(Index(), UTC)
except Exception as e: print(type(e).__name__, str(e))
```

CPython prints `OverflowError timestamp out of range for platform time_t`. Bella prints `OverflowError custom`.

In `Python/pytime.c:215`, `_PyLong_AsTime_t` replaces any OverflowError from PyLong_AsLongLong, including one raised inside __index__. In `runtime/src/datetime.cpp:844`, `long_as_time_t` calls int_index_of before reaching its overflow translation.

### 2. strftime accepts mapping lookup while expanding %Y

```python
from datetime import date

class Date(date):
    def timetuple(self): return {0: 12}

try: Date(1, 1, 1).strftime('%Y')
except Exception as e: print(type(e).__name__, str(e))
```

CPython prints `TypeError dict is not a sequence`. Bella prints `TypeError Tuple or struct_time argument required`.

In `Modules/_datetimemodule.c:1973`, `wrap_strftime` obtains the year with PySequence_GetItem. In `runtime/src/datetime.cpp:708`, ordinary getitem succeeds on the dict, so a later call to time.strftime raises a different error.

### 3. Native arithmetic bypasses reflected methods on the right operand

```python
from datetime import timedelta

class D(timedelta):
    def __rmul__(self, x): return 'rmul'

print(2 * D(1))
```

CPython prints `rmul`. Bella prints `2 days, 0:00:00`.

CPython's `Objects/abstract.c:981` binary_op1 tries the right operand's slot after int multiplication declines. The native timedelta implementation (`Modules/_datetimemodule.c:2579`, delta_multiply) applies when the subclass inherits that slot. In `runtime/src/ops.cpp:129`, native_binary chooses datetime_binary even while dispatching the integer's slot because the right operand has a datetime kind. Native multiplication returns a value before Bella calls the subclass override.

The same dispatch path affects date addition. The left timedelta declines a date in delta_add (`Modules/_datetimemodule.c:2455`), then Bella tries the native date_add inside datetime_binary at `runtime/src/datetime.cpp:2762`.

```python
from datetime import date, timedelta
class D(date):
    def __radd__(self, x): return 'date reflected'

print(timedelta(1) + D(1, 1, 1))
```

CPython prints `date reflected`. Bella prints `0001-01-02`.

### 4. timezone.__repr__ calls the name's __repr__ before the offset's

```python
from datetime import timedelta, timezone

class Offset(timedelta):
    def __repr__(self):
        print('offset')
        return 'offset'

class Name(str):
    def __repr__(self):
        print('name')
        return 'name'

repr(timezone(Offset(hours=1), Name('x')))
```

CPython prints `offset` then `name` on separate lines. Bella prints `name` then `offset`. This also changes which callback gets the first opportunity to raise.

In `Modules/_datetimemodule.c:4427`, timezone_repr formats the two %R arguments in offset-then-name order. In `runtime/src/datetime.cpp:1557`, timezone_repr_of combines two calls to repr_text in one chain of C++ additions. This build evaluates the name first.

### 5. Converting microseconds holds the first divmod tuple across the second divmod call

```python
from datetime import timedelta

events = []
class Trace(tuple):
    def __del__(self): events.append('release')
class Quot(int):
    def __divmod__(self, x):
        events.append('second')
        return (0, 0)
class Micros(int):
    def __divmod__(self, x): return Trace((Quot(0), 0))
class Factor(int):
    def __mul__(self, x): return Micros(1)

timedelta.resolution * Factor(1)
print(events)
```

CPython prints `['release', 'second']`. Bella prints `['second', 'release']`.

In `Modules/_datetimemodule.c:2250`, microseconds_to_delta_ex takes its own reference to the quotient and decrefs the first tuple before dividing the quotient by 86400. In `runtime/src/datetime.cpp:927`, the assignment evaluates checked_divmod with the first tuple still alive.

### 6. Argument errors for inherited methods name the defining type

```python
from datetime import datetime

f = datetime.fromordinal
try: f(bogus=1)
except Exception as e: print(type(e).__name__, str(e))
```

CPython prints `TypeError datetime.fromordinal() takes no keyword arguments`. Bella prints `TypeError date.fromordinal() takes no keyword arguments`.

The Clinic definition for datetime_date_fromordinal in `Modules/clinic/_datetimemodule.c.h:252` receives the bound type. Its METH_O dispatch rejects keywords before the C implementation runs and names the bound method (cfunction_vectorcall_O and cfunction_check_kwargs, `Objects/methodobject.c:515` and `:415`). In `runtime/src/datetime.cpp:1268`, date_fromordinal passes the literal name "date.fromordinal" to onearg. The same issue occurs in positional-count errors and on program-defined subclasses of date, datetime, time and tzinfo.

### 7. timetuple bypasses the program's import hook

```python
from datetime import date
import builtins, time

saved = builtins.__import__
def hook(name, *args, **kw):
    if name == 'time': raise RuntimeError('time import hook')
    return saved(name, *args, **kw)

builtins.__import__ = hook
try: print(date.min.timetuple().tm_year)
except Exception as e: print(type(e).__name__, str(e))
finally: builtins.__import__ = saved
```

CPython prints `RuntimeError time import hook`. Bella prints `1`. Pre-importing time makes this observable even with the module already cached.

In `Modules/_datetimemodule.c:2096`, build_struct_time uses PyImport_ImportModuleAttrString to fetch time.struct_time. In `runtime/src/datetime.cpp:661`, module_attr calls import_module_level directly. The same probe with date.min.strftime('%Y') also bypasses the hook and returns `0001`.

### 8. The class dictionary exposes a different insertion order

```python
from datetime import date
print(list(vars(date))[:2])
```

CPython prints `['__new__', '__repr__']`. Bella prints `['__new__', 'fromtimestamp']`. For timedelta, the second key is likewise __repr__ in CPython and __add__ in Bella.

CPython's type_ready_fill_dict in `Objects/typeobject.c:9241` adds slot wrappers before the entries in `Modules/_datetimemodule.c:4019` (date_methods). In `runtime/src/datetime.cpp:2572`, make_types starts registering the date class methods immediately after __new__, ahead of __repr__.

### Verification

Run `r54/both r54/progs/findings.py` for the eight numbered findings. The second example in finding 3 also appears in `r54/progs/limits.py`. Both sides of each reported comparison exited 0. The worktree was at 37393c9, whose runtime and pipeline are identical to 62e4d53.

Full pickle byte-stream round trips could only run on the reference interpreter. The compiled checks exercised the reduction and reconstruction paths directly.

### Checks that agreed

- The existing differential suite also passed with `.venv/bin/python -m pipeline.tests.test_datetime_in_cpp`.
- Date and datetime constructors and date.replace called __index__ on their fields from left to right. Missing, extra and duplicate constructor arguments produced matching messages in the cases in edge.py.
- Timedelta accepted both signed day limits and rejected the adjacent values. The int-subclass __mul__ callback, float-subclass as_integer_ratio callback, half-even timestamp rounding, and invalid ratio exceptions agreed in the numeric probes.
- UTC timestamps for the first and last representable calendar days, adjacent out-of-range seconds, signed 64-bit limits, huge integers, infinity and NaN produced matching values or exceptions.
- Date, time and datetime used subclass isoformat methods for str. Subclass __eq__, __hash__, __abs__, __bool__, __reduce__, and a datetime __new__ receiving fold from combine agreed in the tested cases. Equality across date, datetime and time, and comparisons and hashes involving a fold-dependent offset, agreed.
- A tzinfo subclass's fromutc return value propagated from datetime.fromtimestamp. Invalid utcoffset and tzname results, a raising dst, and a missing DST offset in fromutc produced the expected exceptions.
- ISO parsing agreed for compact and week dates, unusual Unicode separators, a lone surrogate, embedded NUL, midnight rollover and malformed zone offsets. Formatting year 9 with %Y, %G, %C, %F, %z, %:z, %Z and %f agreed, including an offset with seconds and microseconds and a zone name containing a percent sign.
- Reconstruction from __reduce_ex__ agreed for protocols 0–5 on date, datetime, time, timedelta and UTC, including the protocol-dependent fold bit. Copy and deepcopy agreed on the tested __reduce__ overrides and slotted tzinfo state.
- The capsule type and the name in its repr agreed. The order of public, non-dunder module and class names in names.py also agreed.
