# A137 · Linux socket review, CPython 3.15.2

I compared programs with their compiled binaries, using the working tree including untracked socket sources. All paths below are relative to val/a137 unless stated otherwise. C line numbers refer to Modules/socketmodule.c in val/cpython-src/tree/Python-3.15.2. The sandbox returns EPERM for several socket operations. The outside runner covers those separately.

**Verdict.** The claim of exact answers or a named stop does not hold. Six differences are reproduced below. Start with F2 and F3 for ordinary, sandbox-independent input errors.

## Imports and names

* `measure.sh` used Valgrind 3.28.1 Callgrind once per executable for the one-line `loadsocket.py`. Whole-process Ir including startup and shutdown was 62,399,009 for CPython and 85,904,898 for Bella, about 1.38×. This measures a cold program invocation, with no subtraction of empty-program startup. See `cg.{ref,out}.log`. The 151 KB quoted for an unrelated binary is a size measure. I did not remeasure it.
* `loaduuid.py` printed `False False` on both sides for membership of socket and _socket in sys.modules immediately after importing uuid and sys. This did not trigger either import. The interpreter's uuid.py imports socket locally at line 595.
* `names.py` printed the same 554 lines, with no stderr. All 435 module names and 58 type names matched by sorted dir and actual type on lookup. The 395 integer/boolean constants matched in kind and value. The aliases and hasattr on sendmsg matched. Lib/socket.py's 439-entry `__all__` matched in order, as did `__members__` order, keys, canonical names, values, types and module binding identity for AddressFamily (31), SocketKind (7), MsgFlag (14) and AddressInfo (7). The optional `more` metadata sample also matched. See C 5429–5510, 5857–5880, 7423–7507 and 7627 onward.

## Calls to deferred functions

`checkstops.py` derives the expected callable sets from CPython, then uses `stops.py` in a fresh process for every positional count from zero through one past the maximum. Methods were checked both after two closes and after detach. On Bella all 87 in-range invocations first printed that the lookup succeeded and was callable, then stopped with exit 70 naming `_socket.<name>`. All 106 out-of-range invocations raised catchable TypeError. No stub stopped on read or before its positional count gate. The host was called only for out-of-range counts to avoid name service or other external work. See `stops.results`. In-range here means argument count, with None placeholders. The stubs stop before general conversion or execution. In particular setsockopt does not enforce C 3374–3385's conditional third/fourth argument requirements.

| Positional count | Module functions | Socket methods |
|---|---|---|
| 0 | gethostname, if_nameindex | _accept |
| 1 | gethostbyname, gethostbyname_ex, gethostbyaddr, sethostname, getprotobyname, ntohs, ntohl, htons, htonl, inet_aton, inet_ntoa, if_nametoindex, if_indextoname, CMSG_LEN, CMSG_SPACE | bind, connect, connect_ex |
| 2 | inet_pton, inet_ntop, getnameinfo | |
| 0–1 | | listen, sendmsg_afalg |
| 1–2 | getservbyname, getservbyport | recvfrom |
| 1–3 | | recvfrom_into, recvmsg, recvmsg_into |
| 1–4 | | sendmsg |
| 2–3 | | getsockopt, sendto |
| 2–6 | getaddrinfo | |
| 3–4 | | setsockopt |

The keyword-aware stubs are recvfrom_into, sendmsg_afalg and getaddrinfo. See C 4243, 5170–5183, 6945 and socket.cpp 380–463.

## Reproductions

### F1 · sendmsg_afalg checks arity before testing the family

```python
import _socket as m
s = m.socket(m.AF_UNIX)
s.close()
try:
    s.sendmsg_afalg(None, None)
except Exception as e:
    print(type(e).__name__)
```

CPython prints `OSError`. Bella prints `TypeError`. Both closed and detached rows show this. C 5172–5178 rejects a non-AF_ALG socket before parsing even the count. C++ 420–422 goes straight to unpacking. With zero or one positional argument Bella gives the named stop. This is a wrong catchable answer on a deferred method.

### F2 · recv_into reports a later keyword error early

```python
import _socket as m
class N:
    def __index__(self):
        print("converted")
        raise LookupError
s = m.socket(m.AF_UNIX)
try:
    s.recv_into(bytearray(1), N(), oops=0)
except Exception as e:
    print(type(e).__name__)
s.close()
```

CPython prints `converted` then `LookupError`. Bella prints only `TypeError`. Also reproduced with a duplicate nbytes keyword and with buffer and nbytes both passed by name (`sweep-order.diff`). C 4054–4057 uses PyArg_ParseTupleAndKeywords with w*|ni. Python/getargs.c 1824–1854 converts individual arguments before 1915–2007 checks leftover names and duplicates, subject to the overall count limit. C++ 337–341 does the entire keyword check before exporting the buffer or converting sizes and flags. This loses user code and changes the caught exception before any syscall.

A smaller example needs no custom class. With a socket s, the calls below each raise OverflowError on CPython and TypeError on Bella (`edges-args.diff`). No address service is reached.

```python
s.recv_into(bytearray(1), 2**80, oops=1)
s.recvfrom_into(bytearray(1), 2**80, oops=1)
m.getaddrinfo(None, None, 2**80, wrong=0)
```

C 4243–4246 and 6945–6948 use the same style of parser. The last two calls are deferred operations. C++ 411–414 and 457–460 return the later keyword error here instead of stopping or reporting the earlier conversion error.

### F3 · recv loses the bytes object overflow check

```python
import _socket as m, sys
s = m.socket(m.AF_UNIX)
try:
    s.recv(sys.maxsize)
except Exception as e:
    print(type(e).__name__)
s.close()
```

CPython prints `OverflowError`. Bella prints `MemoryError` (`sweep-big.diff`). C 4005–4022 creates a PyBytesWriter before receiving. Objects/bytesobject.c 3822–3827, 3776–3779, 141 and 101–105 reject a size that cannot include the object header and terminator. C++ 332 instead attempts an allocation of exactly the request. Both reject an integer too wide even for ssize_t earlier. No large transfer or actual memory exhaustion is needed.

### F4 · getsockname and getpeername omit family validation

```python
import _socket as m, errno
s = m.socket.__new__(m.socket)
for fn in (s.getsockname, s.getpeername):
    try:
        fn()
    except OSError as e:
        print(type(e).__name__, errno.errorcode.get(e.errno))
```

CPython prints `OSError None` twice, Bella `PermissionError EPERM` twice here. Same difference with an actual pair end adopted as family 0 (`sweep-address.diff`). C 3848–3855 and 3882–3889 call getsockaddrlen before either syscall. Its default arm at 2898–2900 raises OSError without errno. C++ 222–227 unconditionally uses sockaddr_storage, then only tests the returned family and length. On an unrestricted host a real unnamed pair with the wrong declared family may silently return the empty string. See the outside adoption row for that check. The difference here is in whether the kernel is reached at all.

### F5 · failed initialization leaves different descriptor state under EPERM

```python
import _socket as m, errno
s = m.socket.__new__(m.socket)
a,b = m.socketpair()
fd = a.fileno()
a.close()
m.setdefaulttimeout(0)
try:
    s.__init__(m.AF_UNIX, m.SOCK_STREAM, 0, fd)
except OSError as e:
    print(errno.errorcode[e.errno], s.fileno() == fd)
m.setdefaulttimeout(None)
s.close()
b.close()
```

CPython prints `EBADF True`, Bella `EBADF False`. In `sweep-initfail.diff` I also opened another socket that reused the descriptor before s.close(). That close invalidated the new socket on CPython (OSError EBADF on inspection) and left it open on Bella (get_inheritable returned False). C 5734–5751 ignores EPERM for an explicit family. With type and protocol supplied, C 1113–1145 assigns the fd then fails the nonblocking ioctl. C 5845–5847 closes the fd without clearing the field. C++ 128–130 exchanges it for the invalid sentinel first. Bella's behavior avoids a stale descriptor but differs. On normal Linux a closed descriptor should fail earlier with EBADF at getsockname, so this reproduction depends on the filter or another way for initialization to fail after assignment.

### F6 · the socket finalizer keeps a temporary repr alive through warning delivery

```python
import _socket as m, warnings
class Text(str):
    def __del__(self):
        print('text released')
class S(m.socket):
    def __repr__(self):
        return Text('S')
def show(*args, **kw):
    print('warning')
with warnings.catch_warnings():
    warnings.simplefilter('always', ResourceWarning)
    warnings.showwarning = show
    s = S(m.AF_UNIX)
    s.__del__()
    print('closed', s.fileno() < 0)
```

`lifetime.py` printed the following in order.

| CPython | Bella |
|---|---|
| text released | warning |
| warning | text released |
| closed True | closed True |

C 5534–5553 sends the socket to PyErr_ResourceWarning with %R. Python/_warnings.c 1442–1452 and 1399–1412 finish formatting before delivering the warning. Objects/unicodeobject.c 3017–3030 decrefs the temporary repr during formatting. C++ 204–208 keeps `shown` alive across i_resource_warning. Code run by the temporary's destructor can affect what the warning hook sees.

## Additional measured differences within existing exclusions

* `sweep-identity` wrote two identical octets, read one with recv(1), then one with recv(8192), and printed `x == y, x is y`. CPython printed `True False` and Bella `True True`. With two small requests both printed `True True`. C 4015–4029 finishes a bytes writer. Objects/bytesobject.c 3883–3909 can resize and return the original allocation for a short read, whereas C++ 332–334 always copies through bytes_new (bytes.cpp 2665), which shares singletons. Equal immutable identity falls under D-03.
* `sweep-reimport` deletes sys.modules['_socket'] after setting a nonblocking default. CPython made a distinct module, socket type and gaierror, with a fresh blocking default (C 7627–7667). Bella stopped with exit 70 naming a second built-in _socket module (E-04). This matters when comparing state storage below.
* `pickling.py` printed TypeError on CPython for both raw and library socket objects at protocols 0 through 5. Bella stopped at import of pickle with exit 70, as expected for the P2+ module. Direct __reduce_ex__ for the same protocols, copy.copy and copy.deepcopy all raised TypeError on both sides for five classes. See `sweep-life`.
* One-dimensional B, b, c and their @ forms transferred the expected bytes into bytearray and BytesIO views. In 15 isolated `sweep view` runs for ?, h, H, i, I, l, L, q, Q, n, N, P, e, f and d, CPython read four bytes correctly and Bella named the unsupported format at cast, exit 70, before socket code. F and D were invalid cast formats on both sides (ValueError). The byte-view boundary is in dialect-spec §6. An initial optional gc.is_tracked probe stopped by name. I left that call out of the final life sweep to exercise all remaining rows.

## Function-by-function audit

The comparisons below use the poll, FIONBIO, SOCK_CLOEXEC, SO_PROTOCOL and F_DUPFD_CLOEXEC paths of this Linux build. C++ references are to runtime/src/socket.cpp unless qualified. CPython releases the GIL around many syscalls and uses thread-state assertions and some atomic loads. The one-thread C++ implementation does neither. No concurrent descriptor race was tested.

* **Module and type.** C 5509–5519, 5857–5877 and 7627–7699 create a GC-aware immutable heap type, read-only members, timeout getter, exception types and an API capsule holding actual references. C++ 395–481 builds a permanent builtin type, installs descriptors and a named capsule, with traversal of subclasses left to Extensible. The native C API itself is outside these Python tests. CPython sets the default to minus one second per module. C++ 20 starts at minus one nanosecond globally. The public getters map either negative sentinel to None. setdefaulttimeout parses before storing on both sides (C 7174–7205, C++ 42–60).
* **Allocation and adoption.** C 5608–5621, 5648–5785 and clinic/socketmodule.c.h 241–278 versus C++ 22–26, 93–118. Both start invalid, zero the three integer fields and give a blocking timeout. Both convert family, type and protocol in order. C++ creates an owning bound list where Clinic borrows the arguments. C++ omits the socket.__new__ audit event before fd conversion (C 5669, E-03). Both use a C long narrowed to the descriptor type (socketmodule.h 266), then reject a negative result. Both probe getsockname even with explicit family, reject EBADF/ENOTSOCK or any failure when family is absent, then probe only missing SO_TYPE and SO_PROTOCOL in that order. C++ uses sockaddr_storage in place of the zeroed sock_addr_t union. Same explicit adoption, narrowing through an index and ownership here. Reinitialization overwrites the old field without closing the old fd on both sides. The test cleans up both.
* **Creation, flags and socketpair.** C 5787–5849, 1110–1171 and 6560–6628 versus C++ 85–92, 119–132 and 143–164. CPython remembers whether atomic CLOEXEC works, can retry EINVAL without it and calls _Py_set_inheritable on newly created ends before wrapping. C++ always requests the flag with no fallback or subsequent check. No inheritable fd escaped in the creation or duplication rows. Both mask the two creation bits from .type, preserve proto and let NONBLOCK override the default without a separate ioctl. Both leave an adopted fd's kernel mode alone for a negative default. See F5 on failure. C releases a partially initialized object by decref and closes still-unowned ends, so finalization can warn or close as part of failure cleanup. Bella invalidates allocated wrappers and closes both ends explicitly on failure, including tuple creation. This lifetime difference was found by inspection only.
* **Modes and conversion.** C 804–852, 3172–3208, 3218–3253, 3265–3299, 3314–3335 versus C++ 42–83 and select.cpp 62–80. Truth conversion first for setblocking. For timeout, None, then index before float, checked signed nanosecond multiplication, NaN and overflow checks, rounding away from zero and rejection of negatives. Compare Python/pytime.c 626–692 and 704–719. Python uses volatile floating intermediates. Bella uses ordinary double. No rounding mismatch observed. No extra timeval or select limit applies with poll on Linux. Both store the new timeout before ioctl even on failure. Zero is nonblocking, positive is logically blocking with a nonblocking kernel fd. A failed conversion keeps the earlier state.
* **Waits and retries.** C 856–911 and 969–1104 versus C++ 230–274. Both wait only with a positive timeout for these operations. Zero goes straight to the syscall and EAGAIN is surfaced. Monotonic deadlines saturate, the first interval is the full timeout, negative remaining time expires, zero may still poll, milliseconds round up and cap at INT_MAX. An invalid fd skips the poll. Interrupted poll checks signals and recomputes the remaining time. Interrupted I/O checks signals and retries the operation directly. False readiness retries only if the socket's current timeout is positive. Bella uses end != 0 as the initialization flag and omits the connect and optional errno-result branches. Neither is used by these operations. C 725–736 uses PyErr_SetFromErrno, C++ 29–34 checks EINTR and constructs OSError from strerror. I compared classes and symbolic errno, not localized messages.
* **Ownership.** C 3609–3642, 3824, 6472–6488 and 6501–6542 versus C++ 165–192. Both invalidate before closing, ignore ECONNRESET on both close paths, never retry close and detach without closing. The module close attempts even an invalid fd. Both use fcntl for duplication (Python/fileutils.c 2715–2724). C closes a successful duplicate if allocating the result integer fails. C++ directly returns a representable immediate fd. No allocation failure injected.
* **Finalization.** C 5526–5571 and 5575–5602 versus C++ 193–215. C saves and restores a raised exception and uses the type finalizer and resurrection-aware deallocation. Bella uses its generic __del__ machinery and PyError handling. Both render before warning, deliver the source object, report warnings made errors through unraisablehook, reread the fd after the warning, invalidate it and ignore close errors. Bella's buffer for the rendered repr is a local Ref. See also the separate lifetime test. The warning helper in imports.cpp 809 skips delivery late at shutdown if _warnings is gone.
* **Receive and buffers.** C 3972–4029 and 4044–4091 versus C++ 278–346. IS_SELECTABLE is constant true (C 683). Both convert flags before validating negative sizes, make a zero-length receive a no-op, use the whole target for nbytes=0 and reject oversize requests. F2 and F3 cover parser order and allocation. C uses a bytes writer, Bella a scratch allocation plus an output copy, so Bella can need both allocations live after consuming data. For recv_into CPython releases the export before constructing a size error or result integer. Bella unwinds the RAII buffer after constructing either, and retains the bound list until after that. C++ tracks export counts on the bytearray or view and holds it through index conversion, waiting and callbacks. The view keeps its underlying exporter. Unsupported custom buffer providers can stop before these operations. The destructor suppresses errors from dropping the export count. Resizing and view release were blocked during the tested conversions and interruptions, then allowed afterward.
* **Send, sendall and shutdown.** C 4627–4673, 4692–4751, 5313–5328 and clinic/socketmodule.c.h 49–76, 99–126 versus C++ 348–375. Same count-before-buffer-before-flags sequence, same single send versus repeated sends, including a syscall for empty data, with an export until return or unwind. Both advance over actual progress and check signals after each successful sendall chunk, including the last. Bella starts its total deadline just before the loop and recomputes after checking signals if bytes remain. CPython starts it on the first iteration and recomputes at the top of the next. Both fail a remaining sendall interval of zero, unlike the inner poll loop. Bella skips pointer arithmetic for zero progress. Shutdown takes an index as C int and performs one direct call with no readiness wait or retry. Actual successful writes and shutdown remain for the outside runner.
* **Address queries and future operations.** C 1473–1486 decodes the unnamed Unix path as an empty string. C++ 217–228 recognizes only that successful result, otherwise stops by query name after a successful syscall, and propagates syscall failures. See F4 for the missing precondition. All other deferred operations use the gates above. Argument counts are not full parsing. Even arity text can differ, e.g. C 4810–4814 has a special sendto count diagnostic while C++ 135–142 uses generic bounds.

## Local evidence and replay

`gen.py` generates `sweep.py` plus `sections`. `bash val/a137/local.sh` replays the saved binaries from the repository root. See `local.log` for exit pairs from 44 comparisons, plus the 193 positional probes in `stops.results`. Each local comparison preserves stdout, stderr and unified differences. I used the pinned .venv interpreter with -P -s, PYTHONHASHSEED=0 and bytecode file writes disabled. `build.sh` checks free space before each build and sets BELLA_ORACLE=off. `build.py` runs the repository's val/wbuild.py with its normal slot locks and redirects the compilation and staging caches under this directory. I seeded those private caches from existing build products and removed the temporary copies afterward. The adjacent binaries and emitted main C++ files remain. No evaluator results were used.

* Identical comparisons included 89 constructor rows, 93 mode rows, 956 receive and invalid-argument rows, 69 closed/detached rows, 80 object lifetime and copy rows, 24 warning rows, 13 duplication rows and all 555 library socketpair matrix rows. `edges types` also matched for uninitialized fields, wrong receivers, mutability, weak references, subclass allocation and member descriptors.
* `sweep modes` checks logical timeout by equality relations, its type, getblocking, the timeout member, descriptor blocking and inheritability. It includes Fraction, Decimal, both numeric hooks on one object, exceptions in truth and index conversion, nan, infinities, small signed fractions, negative zero and integer boundaries. New sockets and both ends of a pair were compared to the default. `sweep dup` also distinguishes the per-object timeout from shared descriptor flags for dup and fromfd.
* `sweep recv` uses os.write for payloads, with read-only, empty, writable, sliced, strided, released and cast views, invalid buffers, size and flag combinations, peeking, EOF and nonblocking errors. `sweep signal` and `edges signals` matched on exceptions from a handler with a view held, resume with data, handler close and interrupted timeout. Deliberate invalid count and conversion tests exercised send, sendall and shutdown before the blocked syscall.
* `sweep warn` confirmed a recorded WarningMessage.source kept the closed socket alive even for a collected cycle. Promoting ResourceWarning to an error called sys.unraisablehook and left no recorded warning. `sweep final` and `edges final` matched for ignored warnings, a failing repr, a program-defined destructor, resurrection, manual double finalization and preservation of the active exception. F6 isolates the temporary object's lifetime.

## Findings in priority order

1. **F2, argument order.** An ordinary oversized integer together with a bad keyword changes the exception. A custom index also loses its side effects. One implemented and two deferred calls are affected.
2. **F3, recv overflow.** A legal ssize_t above the largest possible bytes length gets the wrong exception on an implemented operation.
3. **F4, query family validation.** Missing local validation changes the exception and may allow a result for a family CPython rejects. Check the outside family-zero rows.
4. **F5, stale fd after initialization fails.** Reuse can change ownership of a different resource. The reproducer relies on the sandbox, and CPython is the side that retains the stale number.
5. **F6, temporary repr lifetime.** User callbacks run in a different order during a ResourceWarning.
6. **F1, sendmsg_afalg.** A deferred operation returns the wrong catchable error on a Unix socket when called with excess arguments.

## Kind 2 for the orchestrator

Run `val/a137/outside.sh` outside the filter. It uses the three built binaries, runs the same sources under CPython, records combined output and exit status under `outside/<name>.ref` and `outside/<name>.out`, and writes `outside/<name>.diff`. Individual timeouts and differences do not prevent the next comparison. Check exit status even for empty diffs.

| Output name | Program and purpose |
|---|---|
| wire | `wire.py` exercises send and sendall across buffer forms, recv and recv_into, PEEK, DONTWAIT, WAITALL, EOF, EPIPE, unread-data reset, each shutdown direction, and close or detach followed by writes, shutdown and queries. Also all eight fd probing combinations, a pipe and a closed fd, inheritability, unnamed pair queries, normalized connected repr, family zero and the family/type matrix. |
| wire-<format> | `wire.py FORMAT` isolates the 15 additional cast formats, with bool for ?. Expect a named Bella cast stop, keeping those stops out of the byte-format run. |
| files | `files.py` checks makefile text and binary read, write and duplex modes, invalid forms, default, raw and small buffering, flush, pending writes on close, both close orders and two simultaneous file wrappers. |
| pressure | `pressure.py full` fills the queue to EAGAIN, retries send and sendall in nonblocking and timed modes, and checks a short write against the bytes read. |
| drain | `pressure.py drain` fills the queue, then a periodic setitimer handler drains the peer during sendall. Checks the resize hold, progress, full prefix and payload, and release. |
| interrupt | `pressure.py interrupt` raises from a handler during blocking and timed recv, recv_into, full-queue sendall and partial sendall. Checks view release and whether partial data reached the peer. |

## What remains unverified

The outside script passed shell syntax checks and the three binaries were built here. I did not run unrestricted operations. Successful descriptor inference, address returns, real sends, shutdown, write-side file behavior, signal-interrupted writes and actual queue pressure await that run. Local matrix results can reflect the sandbox's family restrictions. I did not force ECONNRESET from close itself, allocation failure during pair construction, a kernel lacking atomic CLOEXEC, clock failure, a false readiness notification after poll, or late interpreter teardown. The signal and queue cases depend on host scheduling and available queue capacity. No Internet endpoints, name service, network services, CI, full corpus or repository-wide gates were used.
