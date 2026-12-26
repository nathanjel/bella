# _socket part 3, second review

Scope is the working tree after the repair. Comparing the pinned CPython with compiled programs. L1 and L2 delegate _socket to the host. D-08 wording is recorded separately.

## Setup and source audit

Read CLAUDE.md first. No remote CI check under the local-only constraint. Read git status and the working diff, A142, the orchestrator's rows, the original and repair notes, the deviations register and E-01 through E-08. C lines below refer to the supplied 3.15.2 tree, with S for Modules/socketmodule.c and H for Modules/clinic/socketmodule.c.h. Python IDNA lines are from the pinned interpreter's Lib/encodings/idna.py. D-08 exempts built-in wording. Exception class and structured payload remain observable. D-20 concerns codec availability, D-32 concerns a stale tell estimate, and E-03 excludes audit hooks. No tracing, frame or storage introspection in the test programs.

The differential harness is copied from A142 and regenerated here. The stock slot wrappers use a private build cache seeded from immutable keyed entries. TMPDIR and the additional runners' cache redirection (hook/sitecustomize.py) keep artefacts in this directory. local.c restricts glibc host sources to files and myhostname. Only local database queries and loopback connections. Values from this machine are compared in the children by shape or fingerprint, with the original harness's collision limitation.

### Converter classification

I checked all the cited sites. There are fewer than ten distinct retained functions, even counting the two direct calls. For that side I used every site and counted separate calls via construction and explicit initialization as additional tests.

| Function or slot | C | Conversion |
| --- | --- | --- |
| socketpair family, type, proto | S6578 | three i |
| recv, recvfrom flags | S4005,4189 | n then i |
| recv_into, recvfrom_into flags | S4055,4243 | w* then optional n,i |
| listen, setsockopt, getsockopt | S3915,3368,3408,3497 | i for backlog, levels, names, index value and result size |
| bind and other address consumers | S2035–51,2080–97,2296–2304 | i for INET/RDS and INET6 ports and three packet integers, replacing overflow |
| sendto, recvmsg, recvmsg_into flags | S4805,4463,4540 | i |
| sendmsg control pair, sendmsg_afalg flags | S5032–36,5178–82 | i |
| getservbyport port, inet_pton and inet_ntop families | S6410,6831,6882 | i |
| getaddrinfo family, type, proto, flags | S6945 | four i before converting host and port |
| getnameinfo flags then nested port | S7082,7089 | i in each parse |
| socket and socket.__init__ family, type, proto | H250,259,268 | PyLong_AsInt |
| send, sendall, sendmsg flags | H64,114,180 | PyLong_AsInt |
| shutdown how, sendmsg_afalg assoclen | S5320,5200 | direct PyLong_AsInt. S5178 O! requires an actual int for assoclen. S5190–95 replaces op errors separately |

Python/getargs.c 802–820 calls PyLong_AsLong. Objects/longobject.c 608–616,673–702 takes ints including bool directly, otherwise uses _PyNumber_Index, and distinguishes C long overflow from an in-long result above INT_MAX or below INT_MIN. The three texts are 'Python int too large to convert to C long', 'signed integer is greater than maximum' and 'signed integer is less than minimum'. PyLong_AsInt combines all three as 'Python int too large to convert to C int'. Objects/abstract.c 1410–48 invokes the index slot once, rejecting a missing slot (including plain float) or non-int result with TypeError, passing through a raised exception and warning for a strict subclass result including bool. Compare runtime/src/ops.cpp 1041–56,1071–85. No warning for passing a bool directly.

### Notes and cookies

Objects/typeobject.c 12391–12410 separates lookup and call of __set_name__. Python/codecs.c 410–14 annotates codec failure. Both use Python/errors.c 1271–93 and 717–36, Objects/exceptions.c 4646–57 and 290–317. BaseException's implementation bypasses add_note overrides, looks up __notes__, installs a new empty list when absent, rejects a present non-list, and appends directly. A failure during annotation replaces the error with the original in __context__. Compare types.cpp 1396–1410,3647–60,4262–71 and socket.cpp 686–716.

Modules/_io/textio.c 1962–90 stores an unchecked flag. Lines 2883 and 2920 then use iO for the snapshot and Oi for the reconstructed decoder state, matching io.cpp 3690 and 3658. Seek reads a packed integer at 2732 via 2506–26 and restores signed flags at 2554–59. An oversized flag shifted into a cookie may spill into the next field, distinct from a decoder returning an oversized integer.

## Kept sweep inspection

* test_socket_review.py 49–59 catches AssertionError per **operation and parameter**, using test_socket_addresses.py 29–39 to compare the complete exit status and streams. A wrong caught answer at value j leaves the next value runnable, but an unexpected stop, uncaught exception or crash loses the remainder of that parameter. Ordinary comparison failures still let the next parameter run. A timeout is not an AssertionError. The deferred program also aborts its group on an unexpected success (deferred_ints.txt 34). test_codec_stops has separate processes but a first failed assertion breaks its loop. test_codec_answers is a single comparison. Neither gives independent failure reporting per row.
* argument_text.txt 50–72 emits the case ordinal, type and full error text or a result type. Even repr, fileno, gethostname and getsockname receive invalid extra arguments. No successful result is printed verbatim. close/dup's test numbers are invalid after the converter. The other programs output type names, errors and controlled notes, trace labels and warning messages. No local identity is needed. OS messages may depend on the platform and locale. An uncaught failure can put a traceback into a test assertion. The broader nameservice.txt separately folds successful local results into fingerprints.
* With AF_INET6 unavailable at socket creation, argument_text.txt 12 fails before all four bind6 groups and address6, and codec_answers.txt 87 fails outside row(). The second socket at 93 is inside the callback caught by row(). Disabling only assignment of an IPv6 loopback address need not prevent socket creation. name6 uses an IPv4 test socket and only parses the IPv6 tuple. The deferred AF_ALG object adopts a Unix descriptor. test_connected_names separately catches IPv6 OSError.
* No /etc/services dependency in this sweep. Each service row replaces a parameter with a wrong type or an out-of-range number before the database call. getaddrinfo and getnameinfo use numeric flags. In the broader nameservice.txt a missing service is an observed error on both legs. Running as root gives no legal sethostname input in argument_text (the long placeholder is always replaced with a non-path type). internet_args.txt uses overlong names or failed conversions, so a change from EPERM to EINVAL with privilege is compared locally. No live low-port bind or raw socket creation is needed. The reinitialization uses datagrams and port zero. These portability conclusions are from source review, without changing credentials, services or network configuration.

## Whole A142 rerun

The original gen.py, probe.py, extra.py, run.py, extra_run.py and local.c are here. The first build with optional layout checking halted in validation/unit.py 397 on an imported module. The ordinary build via the A142 build.py launcher and val/wbuild.py succeeded. Logs in checked and extra.checked. Full run with seed zero, -P -s for the pinned reference and BELLA_ORACLE=off for compilation.

* **30,997 compared stdout rows, zero differences**. All 3,743 ASCII host triples including the direct reference codec assertion, 23,040 resolver rows (five blocks of 4,608), 313 further local database rows, 89 IPv4 and 93 IPv6 bind rows, two bytearray mutation observations, eight peer checks, 392 edge rows, four getfqdn checks and the unnamed Unix row agreed. The ASCII generator retains A142's early NUL protection on valid synthetic legacy names. Of 3,056 sweep rows in 67 groups, 3,052 ran on both sides. Two buffer stops each hide one additional surrogate row. The one warning comparison with different stderr lengths matched from RuntimeWarning onward, including the source line. The location prefix differs.
* 55 expected named stops passed. Of 221 uncompared reference rows, 175 follow from the five newly stopping groups below, 40 from the four separately assigned byte-order functions, two from higher-level connection and server helpers, four from buffer groups. No pass inferred from a missing line.
* Supplement: timing stopped by name before its first answer. args matched its first RuntimeWarning-as-error row then stopped on Fake. All 20 more rows matched. buf and unix still stopped on the buffer protocol and a named Unix address. The original parent's 'unknown' for unix means its classifier does not accept a dotted method name.

| A142 | CPython | Compiled after repair |
| --- | --- | --- |
| 2, iterator from split | TypeError with IDNA note in the legacy lookup | special 5 stops by name before any printed answer |
| 3, temporary bytes subclass | index then del in getaddrinfo | Named stop, **still a difference** in callback order. See A below |
| 4, stateful label length | UnicodeEncodeError with end 65 and two calls in extra timing | special 4 stops by name before label processing |
| 5, argument diagnostics | None, type-name caps, three range errors and nested getnameinfo diagnostic | All 200 old sweep discrepancies gone. The separate fake codec result now stops by name |

I checked the exact stderr and exit 70 for special 3 (fallback), 4, 5, 6 and 10 (wrong result), each with zero stdout. The name is "the idna codec for a host name whose encode is the program's own". The other seven groups each completed all 35 rows. The old groups do not print their trace until after the call, so zero stdout alone does not establish correct callback order.

S6001,6208,6295 use et and Python/getargs.c 1154–85. S6952–70 converts the host then an index port, S1834–61 borrows compact ASCII or converts a subclass and rejects NULs before the port parse. Lib/encodings/idna.py 185–205 tests truth, calls encode, checks empty labels before long ones and finally takes len(input). Only UnicodeEncodeError in the try at 188–191 selects fallback. Objects/unicodeobject.c 3895–3915 warns before copying a bytearray. Python/getargs.c 440–479,663–685 distinguish existing exceptions, the semicolon override, None and the 50-byte cap. S7082–93 supplies the getnameinfo override.

## Finding A. A142 #3 still runs a finalizer out of order before exit 70

```python
import _socket as m
class B(bytes):
    def __del__(self): print('del')
class H(str):
    def encode(self, enc): return B(b'127.0.0.1')
class P:
    def __index__(self):
        print('index')
        return 0
m.getaddrinfo(H('x'), P(), flags=m.AI_NUMERICHOST)
```

CPython, L1 and L2 print `index` then `del` on separate lines, exit 0. Compiled (hosts.py minimal) prints **del** alone, then the custom IDNA diagnostic above on stderr and exits 70. This is not a prefix of the reference trace. S6952–70 holds idna while converting the port, dropping it only at 7042 or 7049. Lib/encodings/idna.py 189–205 must even call split before returning the bytes subclass. In the variant with an observable split, CPython calls split, index, del after encode. Bella jumps from encode to del. S1840–50,2035–51 similarly retain the converted host over bind's index callback.

In runtime/src/socket.cpp 683–709 the local Ref encoded owns the only reference. Throwing NotImplemented for a non-exact type unwinds it before call.cpp 5381–89 reports the stop. This is a temporary created during the call, outside D-04 cycle and D-07 shutdown ordering. A stop needs to preserve this object until program execution has ceased. codec_stops.txt only appends to a list in __del__, and the port which would report the change is never called. Printing the callback would expose it.

## Finding B. Failed descriptor lookup can replace the original exception

```python
err = ValueError()
err.__notes__ = 1
class Lookup:
    @property
    def __set_name__(self):
        raise err
try:
    class C:
        f = Lookup()
except Exception as e:
    print(type(e).__name__, type(e.__context__).__name__)
```

CPython, L1 and L2 give `ValueError NoneType`. Compiled gives `TypeError ValueError`. See notes.py lookup 1. With an ordinary KeyError, edges.py gives `KeyError None` for the exception and notes on CPython and the evaluators, against `KeyError ["Error calling __set_name__ on 'Desc' instance 'x' in 'C'"]` compiled. A raising __notes__ getter or setter also runs spuriously and replaces the exception. A getter raising the same exception even makes that exception its own context.

Objects/typeobject.c 12392–99 goes straight to error on lookup failure. Only the failed call at 12401–09 adds a note. types.cpp 1396–1410 catches errors binding the descriptor in call_as_method as well as errors from the call. The wide catch predates this repair. The new note helper makes this case change class when the notes are malformed. Separate binding from the call before deciding to annotate.

The seven actual __set_name__ call failures matched, as did their seven host-encoder counterparts. That includes a normal note, malformed notes, failing lookup and assignment, an add_note override, a list subclass overriding append, and a getter raising the same exception. The setter saw an empty list and the old list kept its first entry.

## Finding C. sendmsg ancillary item type can give the wrong error class

```python
import _socket as m
s = m.socket()
s.close()
X = type('A' * 49 + 'é', (), {})
try:
    s.sendmsg([], [X()])
except Exception as e:
    print(type(e).__name__)
```

CPython, L1 and L2 print `UnicodeDecodeError`. Compiled prints `TypeError`. The conversion fails before the deferred operation. S5032–37 parses each control item with (iiy*). Python/getargs.c 562–570 builds the non-sequence error with %.50s. That byte boundary splits the last UTF-8 character. Lines 440–479 send the result to PyErr_SetString, which decodes as UTF-8 (Python/errors.c 293–300, Objects/unicodeobject.c 2043–50). CPython reports start 119 and end 120. socket.cpp 991–995 uses the entire type name instead. The level/type integers at 1004–05 are correctly classified, but this preceding check misses the getargs diagnostic helper. This is an adjacent pre-existing case. D-08 does not waive exception class.

edges.py also varied the prefix length across 48, 49, 50, 99, 199 and 499 ASCII bytes. The other ten operations at these boundaries agreed, including the distinction between Clinic inet_aton and getargs inet_pton, the getnameinfo override and the writable buffer check.

## Supplemental comparisons

* The orchestrator's unmodified rows.py gave 65 reference lines, 47 identical compiled lines before the first stop. The repair's rows_check.py, copied with the build tag adjusted, gave 52 identical lines and matching stderr for the supported split. All nine isolated unsupported cases exited 70 with the requested diagnostic. **e5 and e5.name each also printed del once**. Neither printed index. The driver's final assertion only excludes the answer tag. In e5 the extra line is already out of order against the port callback. See Finding A.
* ints.py covers 46 call/slot combinations, including closed sockets for the deferred methods, packet/RDS/algorithm families declared on local adopted descriptors, and both forms of initialization. 715 rows (1,790 lines) exactly matched the reference including traces, all overflow texts and raised warnings. Inputs include the four boundary overflows, bool, plain float and float with an index slot, int subclass overriding index, an index property raising AttributeError, a disabled slot, raising or non-int returns and bool or strict-subclass returns with DeprecationWarning promoted to error. The 21 separately driven valid bool conversions in deferred calls reached their method-specific exit 70 without an intervening answer. A valid conversion there is not a request for the deferred syscall.
* cookies.py matched all 28 traces, 10 each at the snapshot and reconstructed-state checks, plus eight seek cookies. Out-of-int flags inside a long give the signed maximum/minimum errors and out-of-long flags give the C long error. Both restore saved state after a failed reconstruction. Signed flags, bit spill into adjacent fields, an unrestorable position and two cookies too large to pack agree. These probes are independent of D-32.

## Compiled cases and kept tests

* val/wcase.py C-7-12 passed all seven matches, including C-7-121, C-7-122 and C-7-123. The broader prefix also selected 120, 127, 128 and 12.
* val/wtest.py with the four requested modules gave 31 passes and a stdout mismatch in test_name_service[nameservice] on the first run. Both processes exited 0 with empty stderr. Pytest truncated the differing data. Eight direct repetitions of the same binary against the same source (four with and four without the cache-redirection hook) matched all 114 lines every time. A complete repeat of the four modules passed **32/32**. The first failure remains unexplained. It was outside test_socket_review.py. The independent database sweep matched. I would retain the first differing row index on a failure of this test.
* val/wtest.py pipeline/tests/test_textio_in_cpp.py passed.
* D-08 wording only — no residual differences in the answered A142 argument sweep or the kept full-message tests.

## Separate build limitation

A file containing only `import socket` (layout_probe.py) builds with the ordinary settings in the larger probes, but enabling BELLA_CHECK_LAYOUT on this import raises `validation.body.InvalidUnit: entry order and binding` before an executable runs. layout.py captured both action sequences in layout.log. For socket.send_fds (listed in closure.lock.json), pipeline/l4/frames.py 135–142 binds the arguments before stopping. validation/unit.py 302–311,397 expects the stop before module initialization, declaration and binding. Neither file is in the reviewed diff. This is a separate validator mismatch, not a CPython socket result.

## Host matrix and stop traces

property.py completed 150/150 identical rows. Five APIs (getaddrinfo, closed bind and all three legacy lookups) each took 30 host variants. The property for encode raises AttributeError so that __getattr__ supplies the callable. A separate hosts.py approach overriding __getattribute__ reached the documented P2+ limit (dialect spec sections 3 and 5). singles.py drove all rows independently, matching the other 145/145. No host comparison depends on printing a name or address.

* Slots, a slot called encode, an instance attribute, StrEnum, false truth, invalid or raising truth, inherited truth via len, failing first and second length calls, zero, negative, oversized, fractional and unrelated positive lengths, UnicodeEncodeError from truth or length, and ordinary encode failure agreed. On normal getaddrinfo the callback order was family, truth, encode, length, port. With no __bool__, the first length is the truth test. False skips encode and the second length. Empty and long labels fail before that second length.
* Empty bytes, NUL-containing bytes, non-ASCII bytes and the retained exact bytearray agreed. The NUL suffix is ignored by getaddrinfo but rejected before port conversion by bind. A bytearray change at len or during the warning changed the lookup target, and a later port change did not. A warning promoted to an error preceded port conversion. These results concern an encoder's return value. The original harness separately checks an in-place mutation of a directly supplied bytearray.
* diff.py exercised 55 isolated stopping inputs. Of 45 reaching the codec, all stopped by the requested name and 25 matched the reference prefix through encode. The other 20 ran del early (Finding A). Ten stopped at the P2+ override itself. propcheck.py repeated the missing-attribute path without the override, giving another ten clean custom stops and five with premature del. Across those 60 codec stops, no extra port or label call and no returned answer. The 25 calls of del are observable even though all 60 exit with the exact same diagnostic. finalizer.py reproduces the reduced case on all four legs.

## Reproduction notes

Run at repository root with PYTHONDONTWRITEBYTECODE=1 and PYTHONHASHSEED=0. Use the private TMPDIR under this directory. The private object and staging caches are expendable. For a fresh rerun, seed cache/ with the preludes, members, lowered, entries and units subdirectories of build/compiled, make build/compiled here point to ../cache, and copy build/staging to this directory's build/staging. Use the local.so built from local.c for all network children. The wrappers take their usual machine slots. Check df -h . before building and skip if less than 70 GB is available.

* gen.py regenerates the first review inputs. The copied build.py invokes val/wbuild.py with the private cache. Use tag check with probe.py, extra.py and plain.py, then run run.py and extra_run.py.
* For supplemental builds use bash val/a146/check.sh with the input files under val/a146 (hosts, notes, edges, cookies, ints, rows, split, property and finalizer, with .py extensions). Leave BELLA_CHECK_LAYOUT unset except for the isolated layout check. The comparison scripts are rows_check.py, diff.py, singles.py and propcheck.py. Set LD_PRELOAD to this directory's local.so for rows_check.py. The check.sh modes case, tests and io invoke the specified case and test wrappers.
* Logs checked, extra.checked, rows.log, diff.log, singles.log, propcheck.log and layout.log contain the comparisons. The unmodified original review and the working diff remain in place.

## Priority and remaining limits

1. **A — early finalizer at the custom IDNA stop.** A program callback still runs out of order on the very path the repair fenced off.
2. **B — __set_name__ lookup failure.** An extra note, a new exception class or a new callback can result. Actual call failures match.
3. **C — sendmsg wrong exception class.** An uncommon but reproducible multibyte boundary in the ancillary item check.
4. **Separate validation and test issues.** Optional layout checking rejects import socket, the kept sweep can mask remaining values, and two test inputs assume IPv6 socket creation. The first nameservice failure did not recur.

No external resolver or network, successful hostname change, actual root/no-services/no-IPv6 environment change, codec-registry replacement, non-UTF-8 locale, memory exhaustion, resolver races or resizing a borrowed address buffer. I did not implement or test success past the deferred byte-order, buffer, named Unix address or later networking boundaries. No full repository suite. I could not identify the differing row in the first truncated nameservice assertion or complete a layout-checked build of the socket import.
