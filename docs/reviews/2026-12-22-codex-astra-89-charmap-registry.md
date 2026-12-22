# Codec differential review of 7f57999

CPython 3.15.2 under `.venv/bin/python -P -s` and Bella built with `BELLA_ORACLE=off .venv/bin/python val/wbuild.py t`, both run with `PYTHONHASHSEED=0`. CPython paths refer to `val/cpython-src/tree/Python-3.15.2` and, for files missing there, the local `val/cpython-src/archive/Python-3.15.2.tar.xz` under the same release prefix. Unless specified, the output shown is stdout, stderr is empty and both processes exit 0. Reduced examples use the observations in the named probes, with common row labels omitted. All probes and comparisons are alongside this report.

## 1. charmap_decode reads stale bytes and lets the mapping resize or release its input

`mutations.py`, reduced to the first row.

```python
import codecs
data = bytearray(b'AB')
class Changing:
    def __getitem__(self, key):
        data[1] = 67
        return key
print(codecs.charmap_decode(data, 'strict', Changing()), data)
```

CPython prints `('AC', 2) bytearray(b'AC')`. Bella prints `('AB', 2) bytearray(b'AC')`. Passing `memoryview(data)` gives the same split.

Change the assignment to `if key == 65: data.append(67)` and catch and print the error.

```python
try:
    print(codecs.charmap_decode(data, 'strict', Changing()), data)
except BufferError as e:
    print(type(e).__name__, str(e), data)
```

CPython prints `BufferError Existing exports of data: object cannot be re-sized bytearray(b'AB')`. Bella prints `('AB', 2) bytearray(b'ABC')`. With `view = memoryview(data)` passed as input and `view.release()` as the callback action instead, CPython prints `BufferError memoryview has 1 exported buffer bytearray(b'AB')` and Bella prints `('AB', 2) bytearray(b'AB')`.

CPython holds the export from `Modules/clinic/_codecsmodule.c.h:1377` through the call at 1406 and releases it at 1410–1412. `Modules/_codecsmodule.c:577–578` passes the original buffer to `Objects/unicodeobject.c:8388–8399,8450–8453`, which reads each byte in turn between mapping calls. Bella's `runtime/prelude/_codecs.py:818–823` obtains bytes from `runtime/src/bytes.cpp:2874` (`bytes_new(buffer_of(...))`). The loop at 1571–1574 therefore reads a snapshot and holds no export of the original object across callbacks. CPython checks for exports at `Objects/bytearrayobject.c:130–134` and `Objects/memoryobject.c:1138–1142`. The reductions are also in `reduced.py`.

## 2. Passing None to charmap_encode reports the wrong argument type

`entry.py`, reduced from the charmap encoder rows.

```python
import codecs
try:
    codecs.charmap_encode(None)
except TypeError as e:
    print(e)
```

CPython prints `charmap_encode() argument 1 must be str, not None`. Bella prints `charmap_encode() argument 1 must be str, not NoneType`. This also reaches callers of `codecs.encode`, `getencoder`, the stream writer and `iterencode` for both charmap and cp1252. The note added by `codecs.encode` agrees.

`Modules/clinic/_codecsmodule.c.h:2402` uses `_PyArg_BadArgument`. In `Python/getargs.c:663–670` the formatter explicitly spells the singleton `None` and limits the type name to 50 bytes. `runtime/prelude/_codecs.py:828,144–146` interpolates the type name directly.

## 3. A library charmap decoder can observe bytes where CPython supplies a memoryview

`callback.py` records the input to the library's call. `reduced.py` returns the observation to the caller.

```python
import codecs
def recording(data, *args):
    return type(data).__name__, len(data)
codecs.charmap_decode = recording
print(b'A'.decode('cp1252'))
```

CPython prints `memoryview`. Bella prints `bytes`. In the full probe, the callback prints `memoryview b'abc'` versus `bytes b'abc'` for bytes.decode, bytearray.decode and str(data, encoding) with either input type, for cp1252, iso8859_2, koi8_r, mac_roman, cp037 and charmap. Explicit codecs.decode and getdecoder calls agree.

`Objects/unicodeobject.c:3633–3639` wraps the nonempty input in a read-only memoryview before `_PyCodec_DecodeText`. The library passes it on, for example in the pinned interpreter's `Lib/encodings/cp1252.py:14–15`. Bella's `runtime/src/bytes.cpp:1940–1941` copies it to bytes. `runtime/prelude/_codecs.py:259–269` permits this call because the codec is a library entry. That check cannot tell whether a function the entry calls has been replaced. The decoder sees a different object type before the actual table lookup.

## 4. Argument errors print unbounded type names

`arguments.py` compares the messages. This reduction counts the printed letters so the cutoff is visible.

```python
import codecs
value = type('X' * 130, (), {})()
for f in (codecs.charmap_build, codecs.charmap_decode):
    try:
        f(value)
    except TypeError as e:
        print(str(e).count('X'))
```

CPython prints

```
50
100
```

Bella prints

```
130
130
```

The same 50 versus 130 split occurs for charmap_encode's text, either charmap function's errors argument and the registry functions below. `Modules/clinic/_codecsmodule.c.h:1398,2402,2424,2456` uses the 50-byte formatter in `Python/getargs.c:663–670`. The decode data argument is a different path, through `PyObject_GetBuffer` at `Modules/clinic/_codecsmodule.c.h:1377–1379`. The buffer check at `Objects/abstract.c:449–453` uses `%.100s`. Bella inserts the full name on both paths in `runtime/prelude/_codecs.py:140,146,805,818–819,828–829` and `runtime/src/bytes.cpp:2874,180–184`.

The same probe extends finding 2 to charmap_build, lookup, lookup_error, encode and decode's encoding argument, register_error and _normalize_encoding. For example, calling `codecs.lookup(None)` and printing the TypeError gives `lookup() argument must be str, not None` on CPython and `lookup() argument must be str, not NoneType` on Bella. The same formatter is used at `Modules/clinic/_codecsmodule.c.h:55,140,243,2456,2675,2766,2838`. Bella uses the type name directly at `runtime/prelude/_codecs.py:311,319,343,366,392,805`.

## 5. After a successful surrogateescape, UnicodeDecodeError.args has the wrong range

`exceptions.py` found 68 mismatches of this form. A two-byte reduction is in `repeated.py`.

```python
import codecs
try:
    codecs.charmap_decode(b'\x80A', 'surrogateescape', {})
except UnicodeDecodeError as e:
    print(e.args[2:4], e.start, e.end)
```

CPython prints `(0, 1) 1 2`. Bella prints `(1, 2) 1 2`. The message and the named attributes refer to the final failure in both. The tuple on CPython still refers to the first undefined byte. The full probe also shows the split with a string table of U+FFFE values, a dict subclass and a user mapping.

CPython's `Objects/unicodeobject.c:8350–8354,8459–8463` passes the same exception slot throughout the decode. At 4457–4466 and 4286–4297 it creates the exception once, then updates start, end and reason without rebuilding args. `Python/codecs.c:1463–1486` escapes the first byte and raises that same exception for ASCII. Bella handles the first byte without creating an exception at `runtime/src/bytes.cpp:1563,1598,974–978`, then creates one with the final positions at 833–840.

## 6. A second unencodable run also loses the original range in UnicodeEncodeError.args

`repeated.py` exercises the encoder separately.

```python
import codecs
try:
    codecs.charmap_encode('\udc80Ax', 'surrogateescape', {65: 65})
except UnicodeEncodeError as e:
    print(e.args[2:4], e.start, e.end)
```

CPython prints `(0, 1) 2 3`. Bella prints `(2, 3) 2 3`. The surrogate was escaped and A mapped successfully before x failed. The generated rows show this also happens with backslashreplace and namereplace when the first replacement maps successfully and a later replacement cannot be encoded.

`Objects/unicodeobject.c:8993–8994,9039–9042,9058–9061,8929–8933` retains one exception for the handler. Lines 7209–7216 and 7152–7164 update its fields on later calls. `Python/codecs.c:1433–1443` raises that instance when surrogateescape fails. A failed replacement goes through `Objects/unicodeobject.c:8957–8967`. Bella handles the successful run without storing its range and raises a new exception for the failed one at `runtime/src/bytes.cpp:1678–1679,1688–1698,826–831`.

## 7. A large Punycode position produces the wrong OverflowError message

`variants.py` found this for two malformed byte strings. `overflow.py` reduces the run of nines to the first length that overflows.

```python
try:
    (b'9' * 18 + b'a').decode('punycode')
except OverflowError as e:
    print(e)
```

CPython prints `Python int too large to convert to C ssize_t`. Bella prints `cannot fit 'int' into an index-sized integer`. This also occurs in codecs.decode, the decoder returned by getdecoder and the incremental decoder.

`Lib/encodings/punycode.py:150–155,167–180` calculates an insertion position, then passes it to UnicodeDecodeError when the character is invalid. The exception constructor at `Objects/exceptions.c:3830–3835` uses format `UOnnU`. The two `n` conversions use `PyLong_AsSsize_t` at `Python/getargs.c:843–855`, with the first message at `Objects/longobject.c:747–750`. Bella's `runtime/src/bytes.cpp:2440–2442,2451–2452,2468` calls `index_value`, which has the second message at `runtime/src/ops.cpp:1044–1049`. The constructor alone reproduces it with positions too large for ssize_t. D-42 concerns overflow in sequence repetition. The repetition here succeeds.

## 8. A Punycode position that fits ssize_t can print as 0--1

`overflow.py`, one digit shorter.

```python
try:
    (b'9' * 17 + b'a').decode('punycode')
except UnicodeDecodeError as e:
    print(e)
```

CPython prints

```
'punycode' codec can't decode bytes in position 4763888888888885384-4763888888888885384: Invalid character U+421cbbb44ba70109
```

Bella prints

```
'punycode' codec can't decode bytes in position 0--1: Invalid character U+421cbbb44ba70109
```

Both have positions 4763888888888885384 and 4763888888888885385 in args. `Lib/encodings/punycode.py:174–180` supplies those numbers. `Objects/exceptions.c:3864–3908` formats start and end minus one as signed sizes. Bella's constructor stores these as large integers (`runtime/src/bytes.cpp:2451–2452,2462–2463`, `runtime/include/bella/runtime.hpp:1174,1195–1196`). The formatter at `runtime/src/bytes.cpp:2519–2526` initializes both to zero and ignores the failed conversions by `as_int` at `runtime/src/ops.cpp:18–33`. The positions exceed the immediate integer limit of 2**62 - 1.

## What agreed and what the tests leave unchecked

There were 27 builds. In the 23 ordinary completed comparisons, **77,937 of 78,259 stdout rows matched**. The other 322 rows include repeated manifestations of the eight differences above and reduced reproductions. All 23 had matching stderr and exit status 0. Counts exclude the three programs that stopped by name and the D-20 program. Environment reruns are counted separately.

| Probes in this directory | Matching rows | Total rows |
| --- | ---: | ---: |
| values, boundaries, mapapi | 4,109 | 4,109 |
| tables, direct | 42,140 | 42,140 |
| registry, cache, searchcases, moduleload | 5,260 | 5,260 |
| fileops, moreio, stateful | 5,408 | 5,408 |
| entry, variants, overflow | 14,158 | 14,286 |
| arguments, exceptions, repeated, mutations, callback, reduced | 6,844 | 7,038 |
| startup, streams with the default environment | 18 | 18 |

- The basic mapping matrix covered dicts, lists and user lookups, including None, wrong types, integers beyond the allowed ranges, empty and multiple-character replacements, bytes and U+FFFE. The fixed-seed build sweep included duplicate entries, NUL, surrogates, non-BMP characters, sparse trie blocks and lengths through 512. The 43 hidden-type rows included slot visibility, the size method, descriptors, object state and constructor refusal. Of 6,534 detailed error and subclass rows, 6,466 matched. All 68 differences there were the decode args range in finding 5.
- Each table sweep had 17,920 single-byte rows including strict decoding and encoding of the decoded characters. There were 336 undefined byte slots and 17,584 defined slots per sweep. Another 3,150 rows per sweep compared whole inputs, incremental operations and streams with strict, ignore, replace, backslashreplace, xmlcharrefreplace, namereplace, surrogateescape, surrogatepass and an unknown handler. Both the registry and direct module sweeps matter. The spelling `iso8859_1` loads `encodings.latin_1` in both programs, while the direct sweep exercises `encodings.iso8859_1` itself.
- The 4,938 lookup rows covered module names and aliases with case, hyphen, underscore, space, dot and mixed punctuation variants, malformed names, repeated lookup and CodecInfo fields. The 245 registration rows included duplicates, misses, cache invalidation, removal during search, tuples, invalid results and exceptions. The 77 module-loading rows agreed on codec-related imports.
- The five Python-written codecs and their aliases matched all 10,530 of their rows in `entry.py`. This includes str.encode, bytes.decode, constructors, codecs.encode/decode, getencoder/getdecoder, incremental classes, iterators and stream readers/writers. The 48 differences in the rest of that probe were finding 2. File probes covered codecs.open, built-in open, io.open, TextIOWrapper, reconfiguration, seek/tell, newlines, EncodedFile and stream methods. Refusal of non-text codecs agreed wherever required. The additional malformed-input probes exposed findings 7 and 8.
- `outside.py` checked 29 omitted codec modules and 96 aliases across 20 operations each. All 2,500 Bella rows gave LookupError with the requested spelling, as specified by D-20. These are expected differences from the installed CPython.
- `envcheck` ran each of `startup.py` and `streams.py` under 444 PYTHONIOENCODING values. The 76 in-scope module names and six additional spellings each ran bare and with replace, strict and ignore. Per program, 300 successful starts and 28 non-text refusals agreed on output, stderr and status after masking the fatal diagnostic's thread identifier. The other 116 per program gave the expected D-20 unknown-encoding failure. The probes include stdin, stdout and stderr, raw bytes, non-ASCII text and surrogates. Results are in `env.log` and `streams.env`.

The availability claims in `docs/design.md:400`, `docs/DECISIONS.md:2547`, `docs/dialect-spec.md:139,274,544` and `docs/deviations.toml:134` agree with `manifest.toml:183–208` and the observed search and startup behavior for this scope. The manifest contains 89 codec modules. All 70 single-byte table modules in the pinned library call charmap_decode. The exclusions comprise 24 East Asian codecs plus idna, base64_codec, quopri_codec, uu_codec and bz2_codec. I found no additional discrepancy in which codecs are available.

`pipeline/tests/test_codecs_widened.py:90–187,229–258` and C-7-110 exercise generated mappings, names, whole tables and selected streaming paths. They miss changes to an exported input during lookup, the decoder argument seen through a replaced charmap function, distinctions between args and updated exception fields, and these None and long-name messages. The alias-based sweep misses the separate iso8859_1 module. C-7-112 and the Python codec sweep miss the two large Punycode positions and the full file/stream matrix. C-7-109 and C-7-111 concern the separately assigned codecs.

## Limits

`maps.py` and `encodehandler.py` both stopped with status 70 when the built-in codec would invoke the registered handler. Registration, retrieval and a successful encode under that name were checked. Callback returns and subsequent positions could not be compared. `maptype.py` stopped by name on the bound size method's __text_signature__. The separate `mapapi.py` avoids the signature checks and the excluded built-in type assignment. No named stop is counted as a finding. The spelling sweep is finite. File probes suppressed deprecation warnings. I did not review escape codecs, UTF-7, unrelated startup module differences, or the implementation of the omitted codecs.
