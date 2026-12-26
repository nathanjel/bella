# A142 — Internet addresses and name service

Independent working-tree review against the pinned CPython 3.15.2 on Linux.
All line references to C are to Modules/socketmodule.c unless qualified.
Only loopback and local databases are in scope. Dynamic identifiers are compared in memory.
No successful hostname change is attempted.

## 1. Four accepted byte-order calls still lead to deferred()

```python
import _socket as m
print(type(m.htons(1)).__name__, m.htons(1) == 256)
```

On this machine CPython prints `int True`. Swap in `ntohs` for the same check, or
`htonl` / `ntohl` with expected 16777216. Clinic lines 297–386 convert to uint16_t
or uint32_t. C 6651–54, 6667–70, 6683–86 and 6699–6702 return Python integers.
The definitions at socket.cpp 1299–1303 and registrations 1365–68 still expand
ONE to STOP, so even a successful unsigned_arg has no return path. These rows
were already present before this diff. The new test's parameter list and
C-7-123 do not exercise them.

Each of 40 valid calls in `probe.py order` returned
`int True` on CPython (compared with a byte swap). Bella produced no
stdout and exited 70, for example
`bella: not implemented: _socket.htons (sockets: step 3 or later)`.
The suffix is the same for the other three names. Inputs include both
bools, an index object, an int subclass, 0, 1, 65535, and, for 32 bits,
65536 through 2**32-1 at the selected boundaries. Negative and too-large
integers raised ValueError and OverflowError respectively on both sides.
The earlier order.txt 96, 151–53 only checks rejection.

## 2. ASCII subclass can get an answer after a codec error

```python
import _socket as m
class B(bytes):
    def split(self, sep):
        return iter([b'127', b'0', b'0', b'1'])
class H(str):
    def encode(self, encoding):
        return B(b'127.0.0.1')
try:
    print(type(m.gethostbyname(H('127.0.0.1'))).__name__)
except Exception as e:
    print(type(e).__name__, e.__notes__)
```

CPython prints `TypeError ["encoding with 'idna' codec failed"]`.
Bella prints `str`. In `special 5`, getaddrinfo also returned a list and
the two record lookups returned tuples. A closed bind reached the port
callback and raised OSError EBADF instead of the converter's TypeError.
All 35 rows differed. C 6001, 6208, 6295, 6952–58 and 1836–44 enter
PyUnicode_AsEncodedString (via et for the three legacy calls). The pinned
Lib/encodings/idna.py 194–200 slices labels[:-1] first. An iterator is
not subscriptable. Python/codecs.c 410–14 adds the note. Bella 696–709
materializes a tuple, accepting that iterator and ignoring slicing hooks.

## 3. The encoded object is released before the port is read

```python
import _socket as m
events = []
class B(bytes):
    def __del__(self):
        events.append('del')
class H(str):
    def encode(self, encoding):
        return B(b'127.0.0.1')
class P:
    def __index__(self):
        events.append('index')
        return 0
m.getaddrinfo(H('127.0.0.1'), P(), flags=m.AI_NUMERICHOST)
print(events)
```

CPython prints `['index', 'del']`. Bella prints `['del', 'index']`.
Same reversal with bind, including on a closed socket (`special 6`, 14
differences). C 6952–67 keeps idna until 7042 or 7049. C 1842–50 stores
obj2, with cleanup after resolution at 2051 or 2097 or via parser cleanup
on failure. Bella 718 returns copied octets, dropping its local Ref
before address_host / get_address_info can convert the port. The et
callers performed their copy and cleanup before lookup on both sides.

A change in the exception class follows directly. With B and H as above,
run this in place of the getaddrinfo call, starting with empty events.

```python
import errno
class P:
    def __index__(self):
        return 65536 if events else 0
s = m.socket()
s.close()
try:
    s.bind((H('127.0.0.1'), P()))
except OSError as e:
    print(type(e).__name__, errno.errorcode[e.errno])
except OverflowError as e:
    print(type(e).__name__)
```

CPython prints `OSError EBADF`. Bella prints `OverflowError`. The latter
uses the post-finalization port before the range check at C 2054–58.
See `extra.py timing`. The same test with getaddrinfo still returned
a zero port on both sides because libc wrapped 65536 to zero.

## 4. IDNA label lengths have observable callbacks

Reuse H above with this B and call gethostbyname in a try block.

```python
events = []
class Label:
    def __len__(self):
        events.append('part')
        return 64
class B(bytes):
    def split(self, sep):
        return [Label()]
try:
    m.gethostbyname(H('127.0.0.1'))
except UnicodeEncodeError as e:
    print(e.start, e.end, len(events))
```

CPython prints `0 64 2` and Bella `0 64 1` (special 4, callback
counts differed in all 35 rows). Same codec entry points as 2.
Lib/encodings/idna.py 196–204 recomputes prefix lengths on errors and
calls len(label) again for the end of a long label. Bella 700–707 uses
the running sum and a cached length. The two passes also hold different
objects alive since CPython retains the original labels and iterates a
temporary slice, while Bella retains split plus a tuple of all its items.
The subclass UnicodeEncodeError fallback follows a second path. CPython
208–230 splits and calls ToASCII, while Bella 690–95 scans the source
and returns it after len. The ordinary ASCII fallback rows agreed.

In `extra.py timing` replace the length return above by
`return 64 if len(events) == 1 else 65`, starting from an empty list.
CPython prints `0 65 2` and Bella `0 64 1`. Both report a long label
and the codec note. The incorrect end offset is observable even if the
caller never looks at the trace.

## 5. Error arguments have the same shape but different strings

A minimal way to observe these without printing error text is

```python
import _socket as m
for fn, args in [(m.inet_aton, (None,)), (m.inet_pton, (2**31, '127.0.0.1')),
                 (m.getnameinfo, ((None, 0), 0))]:
    try:
        fn(*args)
    except Exception as e:
        print(type(e).__name__, len(e.args), len(e.args[0]))
```

* None in a strict string or et slot. CPython prints `TypeError 1 42`
  for inet_aton, Bella `TypeError 1 46`. C 6717, clinic 410–12,
  Python/getargs.c 663–85 render None specially and cap type names at
  50 bytes. Bella 604–09 and 722–30 use the full type name including
  NoneType. Also seen in inet_pton, all three gethostby* functions,
  getservbyname (both positions), getservbyport's protocol and
  getprotobyname. C 2030, 2075 independently cap the type name of
  a non-tuple address at 500, omitted at Bella 799–803.
* For 2**31, CPython prints `OverflowError 1 38`, Bella
  `OverflowError 1 40`. Python/getargs.c 802–820 uses PyLong_AsLong,
  then distinct upper / lower int checks. Bella runtime/src/ops.cpp
  1071–76 maps all three cases to a single int overflow. C 6831, 6882,
  6410, 6945, 7082 and 7089 use i. Affects both family parsers,
  getservbyport, the four optional getaddrinfo integers, getnameinfo
  flags and nested port. Bind normalizes overflow on both sides.
* For the nested non-string host CPython prints `TypeError 1 40`.
  Bella prints `TypeError 1 44` with a host-specific argument error. C 7089–93 supplies a
  semicolon override to Python/getargs.c 440–79. Bella 1111–15 uses
  that diagnostic only for the wrong tuple length. Existing exceptions
  from UTF-8 conversion or integer callbacks still take priority.

* There is a second codec diagnostic gap. This encoder passes the
  label checks but returns an object of the wrong type.

```python
class Fake:
    def split(self, sep):
        return [b'a']
class F(str):
    def encode(self, enc):
        return Fake()
try:
    m.gethostbyname(F('127.0.0.1'))
except TypeError as e:
    print(type(e).__name__, len(e.args[0]))
```

CPython prints `TypeError 99`, Bella `TypeError 33` (extra.py args).
C 6001 uses Python/getargs.c 1167–75 and Objects/unicodeobject.c
3918–23, which names the encoder and result type and suggests codecs.encode.
Bella 717 substitutes a short generic diagnostic. The same run confirmed
the type-name cap with an 80-character class name, e.g. inet_aton
gave lengths 88 and 118. RuntimeWarning promoted to an error for a
bytearray return matched.

## 6. Existing buffer and Unix boundaries

```python
import _socket as m
class C:
    def __buffer__(self, flags):
        return memoryview(bytes(4))
print(type(m.inet_ntop(m.AF_INET, C())).__name__)
```

CPython prints `str`, Bella exits 70 naming the buffer protocol
and __buffer__. Same boundary for inet_ntoa. Clinic 449–52 and C
6795–6807, 6882–6917 accept a successful simple export. Bella 416–26
deliberately defers the Python-level protocol. Separately, creating
a view with `memoryview(bytes(4)).cast('I')` stops by name at cast,
before either socket function. Ordinary bytes, bytearray, memoryview,
and strided-view rejection matched. The supplemental program reached
both surrogate rows skipped at the buffer stops. They matched.

On an inherited Linux auto-bound abstract Unix socket, CPython
`type(s.getsockname()).__name__` gives `bytes` (C 1473–85). Bella
exits 70 naming `_socket.socket.getsockname` (Bella 357–59).
This is an expected boundary. See extra_run.py, mode unix.

## Method and source review

The build launcher runs val/wbuild.py with pipeline.build.BUILD pointed at a
private copy of the object cache here, and temporary files and outputs here.
The parent runs the pinned interpreter with -P -s and the native executable,
seed zero. local.c restricts glibc's hosts sources for both children to files
and myhostname, keeping DNS and external resolver services out. Protocols
and services already use files. No live lookup of an external name is needed.
The local CPython tree here provided the socket C source. I read the
pinned interpreter's installed idna.py and socket.py for the Python hooks.

### Cost

The new print-only build measures 45,431,624 bytes against 45,407,896
for w87/plain-before. This reproduces the reported +23,728 exactly.
The two generated main C++ files compare equal.
One Callgrind run apiece gave 28,258,760 and 28,267,821 instructions
for the whole process. Both main bodies took 228 self instructions,
with neither fill_socket nor resolver_error in the annotation. The
whole-process counts differ, within the variation in the earlier report.

One Callgrind run apiece of the existing w87/uses-before and uses-after
executables copied to the same path. They import socket and print its AF_INET
constant. Ir was 85,784,862 and 85,789,631 respectively (+4,769). Main body
self cost was 353 in each. One pair cannot establish a stable whole-process
increase. There is a new initialization path for the two saved exception
classes (socket.cpp 250–53, 1382).

Callgrind annotation gives fill_socket self 7,904 → 8,444 (+540) and
resolver_error self absent → 56. This is measurable extra work on import,
distinct from the print-only path. Source copies were the preexisting
before/after binaries for the import measurement, not rebuilt baselines.

### Side-by-side notes

* Conversion APIs. C 6717–42 and clinic 405–423 use strict UTF-8, reject
  embedded NUL and call libc inet_aton. Bella 1228–34 follows this. C 6790–807
  and clinic 444–52 take PyBUF_SIMPLE and release it before inet_ntoa.
  Bella 1236–45 matches the four-byte copy. C 6821–62 checks inet_pton's
  negative result via errno and zero via the illegal-address OSError.
  C 6871–6918 parses the integer then y*, with ValueError for unsupported
  family or length. Bella 1247–67 holds the ntop buffer through creation
  of the result string. CPython releases it just before string allocation.
  The general Buffer helper (416–53) stops on a valid Python-level
  __buffer__ exporter. See also clinic 297–386 for the byte-order issue.
* Host identity. C 5928–37 and 5965–85 vs Bella 1137–56 use the same
  gethostname bound and filesystem decoding here. CPython borrows a direct
  bytes input to sethostname and retries with FSConverter on a failed S
  parse. Bella branches on kind, takes an extra strong ref even for bytes,
  and uses Buffer. Both release before reporting a failed syscall. All
  inputs which can reach sethostname in this test exceed 64 bytes.
* Address parsing. C 1191–1342 vs Bella 284–329 follow wildcard passive
  datagram, single-result and family checks, broadcast special case,
  numeric shortcuts, then family-filtered libc lookup. Scope syntax skips
  the IPv6 shortcut. The C helper returns size, the C++ helper family.
  C 1815–63 vs Bella 733–48 bypass IDNA on compact ASCII and octets,
  reject embedded NUL, and replace encoding failures with TypeError.
  CPython saves the bytearray's current char pointer, Bella a reference
  to its string and obtains c_str() after integer conversions. Neither
  pins the bytearray. In-place mutation is safe to test. No test
  dereferences a pointer invalidated by a resizing callback.
* C 2024–2117 vs Bella 796–852 check tuple and arity before host, port,
  flow, scope. Conversion OverflowError is normalized to the port error,
  then setipaddr precedes explicit port and flow range checks. Scope gets
  low 32 bits. Both write scope even when omitted, replacing a zone from
  lookup. C 2112 rereads the socket family after conversion, Bella writes
  AF_INET6 unconditionally. Only a reentrant change of family could matter.
  C 3562–83 vs Bella 908–17 bind after parsing and check the syscall.
  C 3840–57, 3874–91 vs Bella 348–60 size the buffer from the declared
  family and use the returned family. Zero length gives None, then
  C 1451–86, 1515–29 vs Bella 331–343 produce a pair or four fields,
  network-order port and flow, native scope. The unnamed Unix case is
  implemented, other Unix names remain deferred.
* Legacy lookup. C 6001–14, 6208–51, 6295–6351 use et and copy the host
  (Python/getargs.c 1154–85, 1260–78). Bella 719–32, 1158–97 copies it too.
  AF_INET for forward and AF_UNSPEC for reverse, reentrant lookups with
  16383 bytes, herror for a missing record, EAFNOSUPPORT on mismatch,
  aliases and addresses in input order. C 6042–6179 checks destination
  lengths and copies the first address back into a caller scratch buffer.
  Bella omits those checks and the unused copy, with fixed-size storage.
  C uses aligned temporary sockaddr structs for the addresses. Bella
  copies possibly unaligned pointers with memcpy then passes each pointed
  address straight to inet_ntop. C 744–797 decodes resolver messages
  with the locale. Bella 255–68 uses UTF-8 with surrogateescape. This
  distinction can matter outside UTF-8 locales. C handles EAI_SYSTEM
  via errno as does Bella. Bella stores two process-static references
  where CPython uses module state.
* C 6369–87, 6405–31, 6449–62 vs Bella 1199–1226 take strict strings,
  validate the optional protocol before the explicit port bound, and
  map database misses to one-string OSError. C 7219–95, 7313–29 and
  7343–53 vs Bella 1269–98 use filesystem conversion and ENODEV / ENXIO
  defaults. Bella omits the additional i < INT_MAX enumeration bound at
  C 7269. No feasible local row reaches it.
* Modern lookup. C 6928–7053 vs Bella 1065–1104 parse the six keyword
  slots with the four C integers first, then host then port. C strings
  truncate at NUL. The returned list contains five-tuples with decoded
  canonical text and an address tuple. CPython keeps its temporary port
  string until cleanup. Bella copies the text and drops the object in
  the assignment statement. C 7068–7162 vs Bella 1106–35 parse flags
  before the nested tuple, then strict str, int and two unsigned fields,
  check flow, use AI_NUMERICHOST / SOCK_DGRAM, reject multiple answers
  and extra IPv4 fields, then call libc getnameinfo. No IDNA is used
  here or in inet_aton / inet_pton. No audit or GIL comparison.

## Differential coverage

* `gen.py` generates `probe.py`, `extra.py`, and the print-only input.
  `run.py` uses one process for each group or stop. It compares each
  return recursively by container type, size, order, and scalar type,
  representation length and a rolling fingerprint modulo 2**61-1.
  The same fingerprint check on exception args supplements explicit
  class, errno name, arity, argument types, Unicode fields, notes and
  callback order. This avoids raw machine identifiers even in child
  output. A fingerprint collision is possible. The parent records
  same/differs per database row. herror uses the resolver code in the
  fingerprint, avoiding a misleading translation to a POSIX errno.
* 3,743 ASCII inputs. The CPython-only branch checks direct idna encoding
  against ASCII bytes on success and compares codec failures with both
  lookup APIs. There were 2,590 encoding errors. All three native calls
  (getaddrinfo with AI_NUMERICHOST, inet_aton, gethostbyname) matched
  the corresponding CPython observations on all rows, including the
  Unicode error arguments and notes. For 931 valid synthetic inputs
  that could initiate a lookup, gethostbyname received the same string
  with a NUL appended in both programs. No such adjustment was needed
  on the other two APIs or for the 2,812 other inputs. Coverage includes
  labels up to and past 63, leading, adjacent and trailing dots, long
  names of 253–256, mixed case, decimal and legacy IPv4 spellings,
  valid and malformed ACE labels, all 128 ASCII characters and 257 NUL
  insertion positions. C 6737–42 calls inet_aton without IDNA, so a
  codec error need not be an inet_aton error of the same kind.
* Five non-ASCII inputs (Latin-1, full-width digit, U+3002 separator,
  surrogate and compatibility digits folding to a loopback literal)
  each stopped with exit 70 and the precise IDNA diagnostic on all
  nine consumers. These are getaddrinfo, three gethostby* APIs, bind,
  connect, connect_ex, sendto and sendmsg. The 15 direct string-parser
  controls for inet_aton, inet_pton and getnameinfo instead matched
  CPython. Applying the stop to them would diverge from C 6717,
  6831 and 7089. Ten additional deferred operation checks stopped at
  the expected method, including listen, _accept, both option methods,
  recvfrom and recvmsg.
* All 23,040 matrix rows agreed. Five host choices, three families,
  unspecified / stream / datagram / raw types, unspecified / TCP / UDP
  protocols and all 128 subsets of the seven requested AI flags, with
  fixed service number 80. The 313 additional database rows agreed,
  including the machine's own name, forward and reverse records,
  missing records, alias/address order, protocols, service strings and
  numbers with and without protocols, both loopbacks with all 32 NI
  flag combinations, scoped IPv6 and interface round trips. ENODEV
  and ENXIO for unknown interface name and index. No full matrix for
  every service. C 7118–22 has the multiple-answer guard. The numeric
  datagram lookup did not produce such a result here.
* All 89 IPv4 and 93 IPv6 bind rows matched, as did the two bytearray
  update observations. This includes empty and broadcast inputs, both
  families of literals, closed and detached sockets, ephemeral port
  relations, EADDRINUSE on a second bind, ENOTCONN and EBADF. The
  parent passed both ends of a connected TCP pair in each family.
  All eight local / remote checks using socket.socket(fileno=...)
  agreed. The unbound Unix socket returned an empty string on both.
  Seven overlong sethostname forms gave PermissionError EPERM on
  each side. No legal-length name was attempted.
* socket.getfqdn worked for four local inputs. Against a loopback
  listener socket.create_connection succeeded on CPython and stopped
  at _socket.connect in Bella (Lib/socket.py 868). create_server on
  loopback succeeded on CPython and stopped at _socket.setsockopt
  (950). Both are expected outside this step.
* The wrong-argument generator produced 3,056 reference rows across
  67 arity / slot groups. Of 3,052 compared directly, 200 had unequal
  argument text (104 TypeError, 96 OverflowError). All 200 agreed on
  class, errno, args shape, Unicode metadata and callbacks. The original
  program stopped twice at the general buffer protocol. Each stop
  prevented one subsequent surrogate row from running, included again
  in extra.py. All 392 edge and competing-error rows agreed. Examples
  include libc shorthand, hex, octal, whitespace and junk in inet_aton,
  wrong buffer lengths and noncontiguous views, bad families, competing
  port and host errors, named arguments and scope warnings as errors.
  The bytearray-returning encoder emitted the same RuntimeWarning text
  with different source path lengths. That comparison used an absolute
  reference path and a basename as the emitted module filename.

The final main run counted 30,888 identical and 284 unequal printed
rows, plus 55 explicitly expected named stops. The 284 consist of the
200 diagnostic strings above and 84 subclass observations (35 label
callback traces, 35 iterator cases and 14 lifetime traces). Forty-four
other child processes stopped as described separately. Counts include
repeated competing-error rows. The supplemental runs are in extra.checked.

## Reproduction

Run at repository root with PYTHONDONTWRITEBYTECODE=1, PYTHONHASHSEED=0,
BELLA_ORACLE=off and TMPDIR set to the absolute val/a142/tmp directory.
The launcher preserves the build-slot protocol. The private cache was removed after testing. It may be seeded
by copying build/compiled/{preludes,members,lowered,entries,units} into
val/a142/cache. Only run builds with at least 70 GB available.

```sh
gcc -shared -fPIC -o val/a142/local.so val/a142/local.c
.venv/bin/python val/a142/gen.py
df -h .
.venv/bin/python val/a142/build.py check val/a142/probe.py val/a142/extra.py val/a142/plain.py
.venv/bin/python val/a142/run.py
.venv/bin/python val/a142/extra_run.py
```

The relevant row summaries are in `checked`. The 46 rows classified
as not reached consist of the 40 byte-order stops, two high-level
helpers and the two pairs of buffer / surrogate rows. Each matrix host
index selects a block of 4,608 rows, then family, type and protocol
are ordered as in `matrix()`, with flags varying fastest.

**Privacy incident.** During Callgrind, Valgrind automatically created
temporary control files with the machine hostname in their filenames.
I exposed those names in a directory listing in the tool transcript.
The files disappeared on exit. A count-only check then found zero
filenames or retained outputs containing the hostname. Further Callgrind
runs should use `--vgdb=no` to avoid those files.


## Findings in priority order

1. **Missing functionality.** All four byte-order functions stop on
   valid calls. This predates the diff but leaves the requested step
   incomplete. Successful conversions need a regression case.
2. **Incorrect acceptance.** The subclass split iterator can turn a
   CPython codec error into a successful lookup or a call to bind.
3. **Early release.** Destruction of the encoded bytes before port
   conversion changes callback order and can change the exception class.
4. **Incorrect Unicode error.** Reusing label lengths changes callbacks
   and can give the wrong UnicodeEncodeError.end.
5. **Diagnostic differences.** C integer range messages, nested
   getnameinfo parsing, None, long type names and the codec result
   type check produce different args despite matching shapes.
6. **Named limits.** The general buffer protocol and cast boundaries
   precede the new conversions. Non-ASCII IDNA, deferred networking
   methods and a named Unix address stopped as expected.

## What I did not establish

No external name service, successful sethostname, connection outside
loopback, forced EAI_SYSTEM, injected multiple-result getnameinfo,
non-UTF-8 locale, codec registry replacement, concurrent resolver races,
allocation failures, signal injection, address-buffer invalidation,
or reentrant change of socket family. The cast stop prevented the six
supplementary cast, toreadonly and released-view conversion checks.
The NI and AI sweeps used the Linux flags specified above. The
synthetic-name adjustment is detailed under coverage. Startup totals
are single comparisons. No full CI or repository-wide suite was run.
