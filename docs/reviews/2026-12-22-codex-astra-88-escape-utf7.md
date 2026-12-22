# A88 · Escape codecs and UTF-7 at 7f57999

CPython paths below are relative to `val/cpython-src/tree/Python-3.15.2/`. Each output pair shows stdout with empty stderr and status 0 unless stated otherwise. The short programs isolate rows from the differential runs.

## 1. Changes to a bytearray in the truth test of final are lost

```python
import _codecs
data = bytearray(b'a')
class Modifying:
    def __bool__(self):
        data[0] = 90
        return True
print(_codecs.unicode_escape_decode(data, None, Modifying()))
```

CPython prints `('Z', 1)`. Bella prints `('a', 1)`. The same difference occurs for `raw_unicode_escape_decode` and `utf_7_decode` (see `mutate.py`, 15 in-place changes). The return value can even switch from success to a decode exception.

CPython's `Modules/clinic/_codecsmodule.c.h:1116–1155,1194–1233,427–465` acquires a live buffer before testing `final` and releases it after the call. `Modules/_codecsmodule.c:496–504,516–524,262–270` reads that buffer. Bella's `runtime/prelude/_codecs.py:655–661,677–689` calls the buffer primitive before testing `final`. `runtime/src/bytes.cpp:180–184,2874` copies the contents into bytes, so lines 2812–2823 decode the old contents.

## 2. A bytearray can be resized while the decoder should hold an export

```python
import _codecs
data = bytearray(b'a')
class Growing:
    def __bool__(self):
        data.append(90)
        return True
try:
    print(_codecs.utf_7_decode(data, None, Growing()))
except BufferError as e:
    print(e)
```

CPython prints `Existing exports of data: object cannot be re-sized` and the input remains `bytearray(b'a')`. Bella prints `('a', 1)` and the input becomes `bytearray(b'aZ')`. All 15 resize rows in `mutate.py` differ across the same three decoders.

The same clinic and Bella lines as in finding 1 also decide the export lifetime. Bella retains only a copy, so there is no export to prevent resizing during the truth test.

### Warning callback reproducer for finding 2

```python
import _codecs, warnings
data = bytearray(b'\\q')
def grow(*args):
    data.append(90)
warnings.simplefilter('always')
warnings.showwarning = grow
try:
    print(_codecs.escape_decode(data))
except BufferError:
    print('held')
```

CPython prints `held`. Bella prints `(b'\\q', 2)`. See `short.py`. CPython's `Modules/clinic/_codecsmodule.c.h:312–343` holds the bytearray through `Modules/_codecsmodule.c:185–191` and `Objects/bytesobject.c:1308–1317`. Bella's `runtime/prelude/_codecs.py:771–775` uses the copied input from `runtime/src/bytes.cpp:2874`, so no export remains at the call to `warn_invalid_escape` on line 1451.

## 3. UTF-7 loses the first error's positions in UnicodeDecodeError.args

```python
import _codecs
try:
    _codecs.utf_7_decode(b'\xff+!', 'surrogateescape')
except UnicodeDecodeError as e:
    print(e.args[2:4], e.start, e.end)
```

CPython prints `(0, 1) 1 3`. Bella prints `(1, 3) 1 3`. In `repeated.py` 184 of 1,980 rows differ, all under `surrogateescape`, including calls through `bytes.decode` and `codecs.decode`. The named fields and message agree. The first reason in CPython's argument tuple is also preserved.

CPython's `Objects/unicodeobject.c:4753–4768,4778–4787,4457–4466,4286–4297` reuses one exception, updating start, end and reason while keeping its original argument tuple. `Python/codecs.c:1463–1486` consumes the initial high byte and raises that exception on the ASCII plus. Bella's `runtime/src/bytes.cpp:1840–1852,974–978,833–840` consumes the initial byte without constructing an exception. It creates a fresh one with the later positions when the handler cannot continue.

## 4. A capsule for datetime enables Unicode name lookup

```python
import _codecs, datetime, unicodedata
unicodedata._ucnhash_CAPI = datetime.datetime_CAPI
try:
    print(_codecs.unicode_escape_decode(b'\\N{SPACE}'))
except UnicodeError:
    print('unavailable')
```

CPython prints `unavailable`. Bella prints `(' ', 9)`. In `capsule.py`, both reject None and an integer before this call, accept the restored capsule, and continue successfully after the first successful lookup is cached.

CPython's `Objects/unicodeobject.c:6503–6517,6686–6694` calls `PyCapsule_Import` for the Unicode name API and raises UnicodeError if the import fails. Bella's `runtime/src/bytes.cpp:845–858,1241–1246,1256–1259` checks the type name and whether the object has a Python-defined type, then caches success and uses its own table. It accepts a capsule with a different name. CPython creates the two capsules with distinct names in `Modules/unicodedata.c:1650,2381` and `Modules/_datetimemodule.c:7661–7663`. The two capsule names appear in `runtime/src/datetime.cpp:2895` and `runtime/src/unicodedata.cpp:1673`.

## 5. A callback can release the decoder's memoryview input

```python
import _codecs
view = memoryview(bytearray(b'a'))
class Releasing:
    def __bool__(self):
        view.release()
        return True
try:
    print(_codecs.raw_unicode_escape_decode(view, None, Releasing()))
except BufferError:
    print('held')
```

CPython prints `held` and the view remains readable. Bella prints `('a', 1)` and the view is released. This also happens when a warning callback calls `release()` during `escape_decode` or `unicode_escape_decode`. In `views.py`, 168 of 252 rows differ across bytearray views, slices and BytesIO views, including in-place changes as in finding 1.

CPython's `Modules/clinic/_codecsmodule.c.h:1194–1233,1116–1155,427–465,312–343` holds the input export through the truth test and the decode, including the warning at `Objects/bytesobject.c:1297–1318` or `Objects/unicodeobject.c:6785–6805`. Bella's `runtime/prelude/_codecs.py:655–661,677–689,771–775` and `runtime/src/bytes.cpp:54–62,180–184,2874` take a copy without holding the view's export. The check in `runtime/prelude/memoryview.py:261–265` therefore allows release.


## What agreed

I ran the programs with `PYTHONHASHSEED=0 .venv/bin/python -P -s` and compared stdout, stderr and status with the binaries built by `BELLA_ORACLE=off .venv/bin/python val/wbuild.py t`. The scripts `run` and `modes` in this directory keep the outputs and statuses beside the sources. The counts below are exact stdout row matches. Every completed comparison in the table had empty stderr and status 0 on both sides. A row can include several calls.

| Program | Matching rows / compared | Coverage |
| --- | ---: | --- |
| `matrix.py` | 3,380 / 3,380 | All eight built-in handler names, unknown and None, both final flags, consumed counts, messages and Unicode error fields, empty input, partial escapes, boundary values and surrogates |
| `generated.py` | 16,000 / 16,000 | Seed 880712, mixed escape fragments, UTF-7 shift data and mixed-width text |
| `points.py` | 3,264 / 3,264 | All code points from zero through U+10FFFF in blocks of 1,024 for each text codec, encoded bytes, counts and round-trip checks |
| `shift.py` | 5,632 / 5,632 | Every byte after selected UTF-7 shift prefixes, padding, surrogate pairs and ASCII transitions |
| `names.py` | 7,168 / 7,168 | Sampled Unicode names, aliases, named sequences, case, malformed and incomplete names, non-ASCII and NUL bytes |
| `warn.py` | 3,264 / 3,264 | Every escaped byte plus octal and mixed cases, first warning, category, exact text, source basename and line, always and error filters |
| `incremental.py` | 8,649 / 8,649 | Every split of the listed inputs, incremental encoders and decoders, final flush, getstate, setstate, reset |
| `state.py` | 5,040 / 5,040 | Manually restored decoder buffers and flags, including incomplete sequences |
| `streams.py` | 2,730 / 2,730 | StreamReader and StreamWriter, read sizes, lines, split writes, reset and positioning |
| `wrapper.py` | 4,356 / 4,365 | TextIOWrapper with chunk sizes 1, 3 and 8192, read, write, tell and seek. Only finding 3 differed |
| `repeated.py` | 1,796 / 1,980 | Repeated UTF-7 errors via three entry points. Only finding 3 differed |
| `context.py` | 398 / 401 | Exception context, cause, notes, warnings as errors, unavailable name database and retry. Only finding 3 differed |
| `arguments.py` | 2,140 / 2,184 | Subclasses, bytearray, memoryview, invalid arguments and raising truth tests. All 44 remaining rows differ only in D-08 wording |
| `registered.py` | 11 / 11 | Bytes escape decoding rejects the registered name for malformed hex without invoking it |
| `capsule.py` | 4 / 5 | Name API validation and reuse, finding 4 |
| `mutate.py`, `warnbuffer.py`, `views.py` | 84 / 290 | Callback mutation, resizing and release, findings 1, 2 and 5 |
| `pairs.py` | 65,536 / 65,536 | Every two-byte suffix after hex escape prefixes, plus non-final Unicode escape tests |

Across 22 builds, 129,452 of 129,899 rows in the table agreed exactly. Of the 447 other rows, 403 show the five behaviors above and 44 fall under D-08. The totals exclude the five repeated checks in `short.py` and runs stopped by name.

## What I could not verify

Each of the three text decoders stopped with status 70 on each of the 11 separately selected callbacks in `handler_modes.py`. The 33 CPython runs completed. Bella declined dispatch at `runtime/prelude/_codecs.py:275–278`, reached from `runtime/src/bytes.cpp:1004,802–805`. Thus I could not compare restart before or beyond the error, negative or out-of-range positions, invalid result types, changing the exception's object or raising inside the callback. CPython's handling is in `Objects/unicodeobject.c:4457–4495`.

The initial `forms.py` run stopped by name at a two-byte memoryview cast. I reran the matrix with an octet cast in `arguments.py`. I tested splits of the listed samples and sampled Unicode names. I did not enumerate every possible chunking or every Unicode name.
