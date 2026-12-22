# A92 · Codec errors at ad7bebc

**Eight behavioral findings.** The 52,038 rows testing codec calls and streams agreed, including cases where the first and last failures differed. The findings concern argument handling, Unicode error construction and formatting.

Compared CPython 3.15.2 and Bella with PYTHONHASHSEED=0. All paths to probes and captures below are relative to val/a92. The `run` script records stdout (.ref and .out), stderr (.err and .stderr), exit status (.status and .exit), and their combined diff. Source line numbers refer to this checkout and val/cpython-src/tree/Python-3.15.2.

I excluded differences confined to generated message wording under D-08 (docs/dialect-spec.md:21–24,223). The raw comparisons retain those messages. CPython files missing from the source tree are under Python-3.15.2 here, extracted from the supplied archive.

## 1. A computed keyword can be rejected even when it spells the parameter name

Both calls below use the same print and catch in keywords.py.

```py
try:
    print(ascii(b'x'.decode(**{'enc oding'.replace(' ', ''): 'ascii'})))
except Exception as e:
    print(type(e).__name__, ascii(str(e)))
```

| Expression | CPython | Bella |
|---|---|---|
| `b'x'.decode(**{'enc oding'.replace(' ', ''): 'ascii'})` | `'x'` | `TypeError "decode() got an unexpected keyword argument 'encoding'"` |
| `bytes(**{'sou rce'.replace(' ', ''): b'x'})` | `b'x'` | `TypeError "bytes() got an unexpected keyword argument 'source'"` |

validation.py also reproduces this with bytearray, bytearray.decode and str.encode on valid calls. CPython Objects/clinic/bytesobject.c.h:1126,1407 goes through Python/getargs.c:2625–2637. It uses a dict lookup or find_keyword (2254–2275), which retries by Unicode value after a pointer miss. runtime/src/bytes.cpp:2008–2011,2034–2036 tests keyword pointers against BELLA_NAME without that fallback.

## 2. A lone surrogate in errors can pass unnoticed

```py
try:
    print(ascii('x'.encode(errors='\ud800')))
except Exception as e:
    print(type(e).__name__, ascii(str(e)))
```

CPython prints `UnicodeEncodeError "'utf-8' codec can't encode character '\\ud800' in position 0: surrogates not allowed"`. Bella prints `b'x'`. Also confirmed for `bytes("x","ascii","\ud800")` and `str(b'x','ascii','\ud800')` in keywords.py, and bytearray(), bytes.decode and bytearray.decode in arguments.py (rows 61 and 43 respectively).

CPython converts the errors argument to UTF-8 before running the codec, even on valid input. See Objects/clinic/unicodeobject.c.h:284, bytesobject.c.h:1157,1444, bytearrayobject.c.h:93,1563 and Objects/unicodeobject.c:13960–13972,4164–4184. runtime/src/bytes.cpp:800–802,1997–2001,2044–2047,2740–2746 checks for a null but passes through a surrogate in the internal string. The prelude's `_c_string` (runtime/prelude/_codecs.py:126–131) encodes the argument and agreed with CPython.

## 3. An invalid byte order hides an exception from signed

```py
class Raising:
    def __bool__(self):
        raise KeyError('flag')

try:
    int.from_bytes(b'a', 'bad', signed=Raising())
except Exception as e:
    print(type(e).__name__, e)
```

CPython prints `KeyError 'flag'`. Bella prints `ValueError byteorder must be either 'little' or 'big'` (validation.py). Both int.from_bytes and `(1).to_bytes(2, 'bad', signed=Raising())` also skip the callback in reductions.py, where it raises ValueError. A logging `__bool__` records one call on CPython and none on Bella (integers.py).

Objects/clinic/longobject.c.h:354–373,454–473 checks the byteorder type and converts signed. Objects/longobject.c:6399–6410,6459–6470 then checks the string value. runtime/src/bigint.cpp:718–723,730–731,769–770 checks both type and value before calling truth.

## 4. UnicodeDecodeError rejects a memoryview

```py
try:
    print(UnicodeDecodeError("c", memoryview(b"a"), 0, 1, "r"))
except Exception as x:
    print(type(x).__name__, str(x))
```

CPython prints `'c' codec can't decode byte 0x61 in position 0: r`. Bella prints `TypeError a bytes-like object is required, not 'memoryview'`.

In construction.py CPython keeps the view in `args[1]` and copies its data to bytes for object. With `memoryview(b"xyz")[::2]` CPython gives `BufferError memoryview: underlying buffer is not C-contiguous`, and with a released view `ValueError operation forbidden on released memoryview object`. Both yield the same TypeError above in Bella. Also reproduced in a subclass.

Objects/exceptions.c:3832–3857 requests PyBUF_SIMPLE for other buffer providers. runtime/src/bytes.cpp:2512–2517 instead requires is_bytes_like (line 23, only bytes and bytearray). This is direct construction. Codec-raised errors in whole.py on the UTF and charmap paths already received bytes.

## 5. int.from_bytes reads past an invalid item and skips the source's length hint

```py
def failing():
    yield None
    raise RuntimeError("later")

try:
    int.from_bytes(failing())
except Exception as e:
    print(type(e).__name__, e)
```

CPython prints `TypeError 'NoneType' object cannot be interpreted as an integer`. Bella prints `RuntimeError later`. With a 256 followed by a log entry, only Bella reaches the log entry before raising the same range error (sources.py).

```py
class Recording:
    def __iter__(self): return iter([1])
    def __len__(self): raise ValueError("length")

try:
    print(int.from_bytes(Recording()))
except Exception as e:
    print(type(e).__name__, e)
```

CPython prints `ValueError length`. Bella prints `1`. Objects/longobject.c:6487–6495 calls Objects/object.c:871–899, then Objects/bytesobject.c:3148–3153,3063–3105. It gets a length hint from the original source and validates each yielded item before requesting another. runtime/src/bigint.cpp:748–761,772 builds a list of the iterator and only then converts the list to bytes.

## 6. A subclass that skips initialization reads None for both positions

```py
class Decoding(UnicodeDecodeError):
    def __init__(self): pass

e = Decoding()
print(e.start, e.end, repr(str(e)))
```

CPython prints `0 0 ''`. Bella prints `None None ''`. Also seen with UnicodeEncodeError and UnicodeTranslateError in reinit.py. Setting just end leaves start at None in Bella, even though str(e) uses zero once object is assigned.

Objects/exceptions.c:52–67 allocates the instance, Objects/typeobject.c:2582,2597–2603 zeroes its fields, and Objects/exceptions.c:3696–3707 and Python/structmember.c:75–77 expose start and end as Py_ssize_t. runtime/src/types.cpp:2771–2777 only sets args. runtime/src/bytes.cpp:2456–2464,2844–2845,2853–2854 returns None for every unset field, while position_field at 2495–2499 defaults to zero.

## 7. A string returned by `reason.__str__` is released before the error reads its fields

```py
class Clearing(str):
    def __del__(self):
        error.object = None

class Replacing:
    def __str__(self):
        return Clearing("why")

error = UnicodeDecodeError("c", b"a", 0, 1, "r")
error.reason = Replacing()
try:
    print(str(error))
except TypeError as e:
    print(type(e).__name__, e)
```

CPython prints `'c' codec can't decode byte 0x61 in position 0: why`. Bella prints `TypeError UnicodeError 'object' attribute must be a bytes`. In temporary.py a related finalizer sets start to 1. The encoding's `__str__` reads 0 on CPython and 1 on Bella. In changing.py the same lifetime difference moves the position used during formatting for all three classes. There is no reference cycle.

Objects/exceptions.c:3878–3913 keeps the reason and encoding strings alive through validation, reading the positions and formatting. See also 3755–3801 and 3981–4019. In runtime/src/bytes.cpp:2541–2545, text_of copies the text and drops the local Ref on return. A str subclass returned by `__str__` can therefore run its finalizer before the reads at 2562–2567,2575–2580,2589–2593.

## 8. An embedded null can change which argument error is raised

```py
try:
    b'x'.decode('\0', bad=True)
except Exception as e:
    print(type(e).__name__, e)
```

CPython prints `TypeError decode() got an unexpected keyword argument 'bad'`. Bella prints `ValueError embedded null character`. In validation.py, `'x'.encode(errors='\0', encoding=None)` likewise raises TypeError for encoding on CPython and ValueError for errors on Bella. Also reproduced with bytearray.decode, bytes and str subclasses, duplicate keywords and surplus arguments.

Objects/clinic/bytesobject.c.h:1126–1164, bytearrayobject.c.h:1532–1570 and unicodeobject.c.h:253–291 bind the call before converting encoding, then errors. Python/getargs.c:2572–2584,2664–2690 rejects excess, duplicate and unexpected arguments. runtime/src/bytes.cpp:1997–2012 tests the positional count alone, then converts positional values before examining keywords and converts the latter in call order.

## What agreed

The eight built-in handlers were strict, ignore, replace, backslashreplace, xmlcharrefreplace, namereplace, surrogateescape and surrogatepass. The full set was 89 codecs, counting the 70 single-byte tables individually, both byte orders and the BOM forms separately. The probes use fixed inputs apart from mixed.py, whose seed is 73651.

| Completed probe | Matching stdout rows / compared | Coverage |
|---|---:|---|
| whole.py | 10,560 / 10,560 | All 89, both directions, including codecs.encode/decode, str.encode, bytes and bytearray decode, str with encoding, subclasses, views, and an outer exception |
| again.py | 1,424 / 1,424 | Catch, change the first Unicode error's start and reason, retry inside the handler, compare identities and chaining |
| stateful.py | 8,128 / 8,128 | Both final values, partial input, bytearray and view, UTF-7/8/16/32, explicit byte order and the ex decoders, both escape codecs |
| incremental.py | 10,600 / 10,600 | Each split point, nonfinal calls, flush, repeat, getstate, both directions |
| streams.py | 2,304 / 2,304 | Multiple reads at five sizes and successive writes with retained output |
| completeio.py | 10,590 / 10,590 | All 89 through incremental and stream interfaces, including rejected handlers. Also open reads and writes for the 86 text codecs |
| tables.py | 1,232 / 1,232 | Both directions, str table and subclass, dictionaries, default, EncodingMap including its rejection on decode |
| handling.py | 4,224 / 4,224 | All eight handlers called directly on the three error classes and subclasses, altered, deleted, short and wrong-type objects, reversed and out-of-range positions |
| registry.py | 1,162 / 1,162 | Registry, lookup, helpers and handler call signatures, wrong types, None, null and surrogate names, extra, missing and keyword arguments |
| mixed.py | 7,200 / 7,200 | Seeded malformed UTF inputs interleaved with random bytes, both final values, randomly mixed surrogate runs on encode |
| positions.py | 2,340 / 2,340 | Three classes and subclasses, assigning and deleting fields, shortened or wrong-type objects, index providers and int subclasses |
| construction.py | 32 / 49 | Bytes and bytearray subclasses, memoryviews and position conversion order |
| reinit.py | 97 / 211 | Reinitialization and subclasses with no base initialization, inspecting args and fields after failures |
| changing.py | 366 / 372 | Mutations during formatting, overridden positions and temporary strings |
| arguments.py | 4,523 / 4,572 | All 4,224 rows for the two codec modules agreed. The remainder exercised the constructors, methods and integer conversions |
| integers.py | 228 / 276 | Byte order, signed and conversion side effects |
| sources.py | 99 / 114 | Iterable errors, subclasses, bytes conversion and keyword combinations |
| longnames.py | 621 / 672 | Multi-byte type names and subclass receivers. All differences here are wording alone |
| validation.py | 168 / 217 | Argument order, embedded nulls, computed names, and a raising signed value |
| keywords.py, reductions.py, temporary.py | 1 / 27 | Small reproductions, including controls |

In the eight codec sweeps (whole, again, stateful, incremental, streams, completeio, tables, mixed) I compared results or the exception's repr, str, args, start, end, encoding, reason, object and its type, context, cause and notes. In whole, stateful, tables and mixed respectively, 419, 642, 76 and 452 rows had different positions or reasons in args and the live fields (see `transitions`). All 1,589 agreed. For example, UTF-7 with surrogateescape in whole.py kept 0–1 in args and reported 3–7 in the fields, with a different reason. The same decoder or encoder could be reused across calls without carrying over the earlier record in these tests.

The table covers **66,274 rows in 22 programs, 65,899 byte-for-byte stdout matches**. The 375 raw differences include repeated cases and exempt wording. All 22 pairs exited zero. Stderr matched except for addresses and traceback rendering in changing.py, where a finalizer tried to set read-only properties. The script `counts` reproduces the totals. Run a probe from the repository root with `bash val/a92/run whole`, substituting its stem.

## What I did not reach

Bella declined a str subclass used as the keyword name itself in keytypes.py and precedence.py (exit 70, runtime/src/call.cpp:296). I excluded both runs and reran the argument-order cases with ordinary string keys in validation.py. Subclasses used as values and receivers were tested. Two preliminary stream runs, allstreams.py and allio.py, ended on the same uncaught assertion in zlib's incremental constructor on both sides. completeio.py catches it and continues. I omitted those partial runs and the overlapping files.py rows from the totals.

The full codec matrix uses representative inputs. I did not try every alias or every chunk boundary for every table. The exhaustive split points in incremental.py apply to its selected inputs. File tests cover the text codecs. I did not exercise the known open mutation or substituted-decoder cases, codecs outside section 7, or argument formatters in unrelated modules.
