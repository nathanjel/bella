# A143 · TCP, options and byte order
Independent review of the uncommitted fourth socket step. Reference CPython 3.15.2, Linux, one thread. Only loopback and local name service. No nightly lookup under the network restriction. All review artefacts here. The two evaluators use host sockets, so the differential of interest is the compiled binary against CPython. C line numbers below refer to Modules/socketmodule.c in the pinned source unless qualified.

## Source comparison

I read the socket diff, C-7-124, the TCP test driver and rows, and checked the exclusions and deviations. In particular E-03 excludes audit hooks, D-08 covers wording, D-24–26 distinguish generated signal checks from runtime waits, and the general user buffer protocol is P2+ (dialect §3, §6, v0.29 and v0.57). This review uses exact builds. No frame or refcount inspection.

* **Connect** — C 1815–1862, 2027–2117, 3754–3810 vs C++ 733–745, 811–876, 955–974. Both convert the address before consulting the descriptor, including on closed sockets. Host before port, then optional masked IPv6 fields, resolution before port and flow range checks. Both borrow bytearray contents without pinning. C holds any IDNA bytes until cleanup after resolution. Bella uses C++ string storage and releases the temporary Python encoding earlier. C reads the IPv6 family again after converters (2112), C++ takes it before them and writes the family constant. This matters in principle for reinitialisation from a converter. C++ omits the audit calls at 3766 and 3801 (E-03). C takes the length from conversion, C++ computes it from the saved family. Same lengths on ordinary Internet sockets.
* **Connection state** — C 3653–3749 vs C++ 944–974. One connect syscall. Immediate success gives None or zero. Otherwise save errno. Blocking errors fail directly except EINTR, timed EINPROGRESS waits, nonblocking returns or raises the saved error. EINTR checks signals and re-reads timeout, then waits unless now nonblocking. SO_ERROR zero or EISCONN after readiness is success. Other pending errors become errno. A second connect's direct EISCONN is distinct. C uses a status plus a pending exception, C++ unwinds directly. Signal exceptions and conversion failures escape both methods. No retry of connect.
* **Wait** — C 683, 856–914, 969–1105 vs C++ 362–420. IS_SELECTABLE is constant true here. C++ folds internal_select into the loop and inverts the ready/timeout convention internally. Both skip poll on a closed descriptor, use POLLOUT plus POLLERR for connect, POLLIN for accept, round up to milliseconds and cap at INT_MAX, wait indefinitely on a blocking interrupted connect, use one monotonic deadline for timed retries and recheck signals on both EINTR paths. A false positive with current positive timeout repeats the outer wait. Bella uses a nonzero deadline sentinel instead of a separate flag. Expiry raises TimeoutError with one string argument or returns EWOULDBLOCK for connect_ex. One source difference on an actual non-EINTR poll failure is discussed below.
* **Listen** — C 3907–3927 vs C++ 976–983. Both parse optional signed C int, default min(SOMAXCONN,128), clamp negatives to zero and call once. C releases the interpreter lock for blocking syscalls throughout these functions. This has no counterpart in the one-thread C++ port.
* **Accept** — C 2748ff, 3048–3154, 1451–1470 and 1514–1529 vs C++ 331–344, 985–1010. Same accept4 CLOEXEC, cache on first failure only, ENOSYS fallback and retry via sock_call. C++ uses a plain static instead of an atomic and zeroes the entire storage instead of the family length. Both take the kernel length, return None for zero and dispatch by returned family for nonzero. No additional Internet length check in C. Same port, flow and scope conversions. Fallback uses direct F_SETFD in Bella instead of _Py_set_inheritable (Python/fileutils.c 1525–1629 tries ioctl and can preserve existing flags via F_GETFD). Both close on flag or integer construction failure. C++ also closes on address or pair construction failure. C 3144–3154 only drops Python references then. No allocation failure injected. Lib/socket.py 292–306 wraps the descriptor with listener metadata and forces blocking for a timed listener when the default is None.
* **Set options** — C 3355–3467 and Python/getargs.c 803–843, 1011–1026 vs C++ 424–479, 636–647, 751–785. Same iiO|I order, including conversion of optlen before the None/arity checks. Signed overflow on the int branch does not fall back to bytes. Optional length accepts index, warns beyond the combined signed/unsigned range and masks. None passes NULL. Index wins over buffer. C asks the type slots, C++ checks built-ins and special-method presence. C uses y* and PyBuffer_Release, Bella a scoped Buffer reset after the syscall, before reading errno as in C. Successful general user exports have a deliberate stop in Buffer. Ordinary buffers keep their export through the call.
* **Get options** — C 3486–3547 vs C++ 109–115, 787–804. C writes a signed parse into socklen_t, C++ retains int until validated. Both zero the initial integer for omitted length or zero, refuse negative or above 1024 with one-argument OSError before consulting the descriptor, and return bytes of the returned length otherwise. C allocates a writer before the syscall and discards it on error. Bella uses stack storage and allocates bytes after success. Allocation failure ordering therefore differs. The shared option helper now zeroes the integer for other callers too.
* **Byte order** — C 6642–6702, Modules/clinic/socketmodule.c.h 302,329,356,383 vs C++ 625–632,1392–1394,1452. Four positional-only single-argument functions, index conversion then unsigned width check then platform swap. C++ converts via a signed 64-bit fit test after rejecting negatives and widens the result to signed 64 bits, sufficient for all four results.

## A143-1 · Non-EINTR wait failure in connect_ex

The smallest trigger I used is poll.py. The parent in limit.py waits until both sockets are open and the listener is ready. It then lowers only the child's soft RLIMIT_NOFILE to zero, leaving its existing sockets usable. A poll with one entry now fails with EINVAL. This uses a real Linux syscall, no replacement of connect, poll or SO_ERROR.

```python
import socket
with socket.create_server(('127.0.0.1',0)) as srv, socket.socket() as s:
    target=srv.getsockname()
    s.settimeout(1)
    print("ready",flush=True)
    input()
    try:
        print(s.connect_ex(target))
    except BaseException as e:
        print(type(e).__name__,getattr(e,"errno",None),type(e.__cause__).__name__,getattr(e.__cause__,"errno",None))
```

Run `.venv/bin/python -B val/a143/limit.py ./poll-e`. Each child prints ready, consumed by the parent. The following lines are the remaining stdout (22 is EINVAL). All four exit normally. Eval1 printed the extra 22 prefix in repeated runs with the nested print.

| leg | stdout |
| --- | --- |
| CPython | `SystemError None OSError 22` |
| eval1 | `22SystemError None OSError 22` |
| eval2 | `SystemError None OSError 22` |
| compiled | `OSError 22 NoneType None` |

C 1015–1033 stores errno in *err, sets an exception for a non-EINTR poll failure, and returns -1. At 3744–3746 internal_connect returns that stored errno. At 3805–3810 sock_connect_ex checks for -1 only and hands back an integer with the exception still set. Objects/call.c 48–63 wraps this invalid return in SystemError with the original error as cause. runtime/src/socket.cpp 393–397 immediately calls os_error for a non-EINTR poll failure even when error is supplied. This is separate from poll timeout, SO_ERROR failure and a signal handler raising.

## A143-2 · Optional layout validation prevents a socket import build

```python
import socket
print(42)
```

imports.py prints 42 on CPython, eval1 and eval2. BELLA_ORACLE=off BELLA_CHECK_LAYOUT=on with wbuild.py fails at build time with validation.body.InvalidUnit, entry order and binding. There is no checked executable for this program. Also reproduced with matrix.py and behavior.py. This is a separate, pre-existing compiler check issue. No socket syscall or C rule is involved. layout.py captured both entries from the exception (diag.log). For Lib/socket.py send_fds, pipeline/l4/frames.py 131–143 deliberately puts the unsupported-function stop after module setup, declaration and argument binding. validation/unit.py 302–311 puts that stop immediately after retry, then rejects the actual order at 397. Neither file is in the reviewed diff. The ordinary build does not request this optional check.

## Cost measurements

I ran cost.sh on the four retained w89 binaries and on my new plain-cost. PYTHONHASHSEED=0, valgrind --tool=callgrind --vgdb=no, callgrind_annotate --inclusive=no --threshold=100 --auto=no. Only the module_body function's own instructions count in the two self columns.

| program | bytes | main self | socket self | process instructions |
| --- | ---: | ---: | ---: | ---: |
| w89 plain before | 45,431,624 | 228 | — | 28,259,155 |
| w89 plain after | 45,435,872 | 228 | — | 28,270,799 |
| new print(42) | 45,435,872 | 228 | — | 28,263,574 |
| w89 import socket then print before | 78,118,016 | 288 | 3,281 | 85,771,673 |
| w89 import socket then print after | 78,118,168 | 288 | 3,281 | 85,785,793 |
| new import socket then print | 78,118,168 | 288 | 3,281 | 85,737,667 |

Sizes agree with val/REPORT.md (+4,248 plain, +152 importing), as does main self for plain. Both pairs gained 2,959 text and 72 data bytes, same BSS. Importing socket adds work at start compared with just printing (+60 in main itself and about 57.5 million across the process). No increase in the measured self counts from this step. Process totals vary even for my same plain binary (another run 28,267,969), so the small before/after differences there do not establish a regression.

## Differential evidence

All wbuild.py runs used BELLA_ORACLE=off, with the disk check above the requested floor. Layout checking was enabled for plain-cost and the failed -cost, -m and -b import builds. Subsequent -n, -e and -r builds use normal exact settings. My imports-n prints 42 too. Its main C++ matches w89/imports-after.cpp (measurements in cost-import.out and imports-n.cg).

gen.py writes matrix.py, behavior.py and a local copy of C-7-124. run.py invokes CPython with -P -s and the binary from this directory, seed zero, compares stdout, status and presence of stderr, and saves .ref and .compiled pairs. Re-run with `.venv/bin/python -B val/a143/run.py matrix n` or replace matrix with behavior or case. The parent compares the printed results of callbacks, including order. In the matrix callbacks append to a list printed with each row. Errnos are mapped via errno.errorcode (EWOULDBLOCK prints EAGAIN). Error args are compared by ordered element type, including empty and one-string tuples.

* **Matrix** — 14,568 rows identical, separately constructed sockets for each row under both families in all six states. Every position for connect, connect_ex, listen, _accept, accept, both setters (including NULL), getter and four byte-order functions. Includes omitted, excess and named arguments, competing conversions, invalid outer addresses, host/port/flow/scope conversion, boundary values, bad indices, invalid or raising exports, both protocols together, released and non-contiguous views. matrix-sweep.ref and matrix-sweep.compiled match byte for byte.
* **User buffer boundary** — in six isolated matrix valid runs, CPython prints export 0, release and success or EBADF. The binary prints export 0 then stops at [P2+] the buffer protocol (__buffer__) with status 70 on the first family in each run. A bytes subclass with a Python release hook stops at class definition as well (edge.py), so follow-up probes put those classes inside the selected branch. This falls under §6. C 3435–3454, Objects/abstract.c 817–829 and Objects/typeobject.c 11516–11567,11586–11590 describe successful export and release. A valid user export is distinct from the ordinary bytes, bytearray and memoryview forms tested above.
* **Loopback** — IPv4 and IPv6 available. connect and connect_ex matched on listeners, bound nonlisteners and second calls in blocking, timed and nonblocking modes. For nonblocking starts, EINPROGRESS, writable select and SO_ERROR (refusal or zero, then zero). Second blocking connect gives EISCONN, while a second after timed or nonblocking completion can succeed. Raw accepted descriptors non-inheritable and blocking with the right address length and peer identity. Public accept matched in all 18 combinations of family, listener mode and default timeout, including Python vs kernel blocking state, family, type and protocol. Empty queue gives BlockingIOError/EAGAIN or TimeoutError, bound nonlistener EINVAL. UDP connect, connect_ex and unsupported listen/accept matched too. The flags row includes both half-closes and reset by zero linger, followed by ConnectionResetError/ECONNRESET on read and BrokenPipeError/EPIPE on write.
* **Options** — SO_REUSEADDR, SO_REUSEPORT, SO_KEEPALIVE, TCP_NODELAY and IPV6_V6ONLY changed and read back. Receive and send buffers checked by monotonic relation and lower bound. Linger and receive timeout structures checked by unpacking and prefixes. SO_TYPE by integer and truncated or oversized bytes, SO_ERROR, SO_ACCEPTCONN across listen, unknown levels/options, NULL and closed errors all matched.
* **Library** — create_server defaults and family, backlog, reuse_port and dualstack_ipv6, including a rejected dual stack request. create_connection with timeout and source_address, duplicated socket still usable after original close with fromfd. Two actual local name service results for localhost, with the first bound and refusing. Both refusing gave the last ConnectionRefusedError or an ExceptionGroup of two, then enabling only the second listener gave successful fallback for either all_errors value. Matched sendfile counts, final positions and payload, and 26 makefile cases covering all distinct non-repeating permutations of r/w/b and unbuffered binary variants, including socket close while wrapper lives. The flags and sendfile rows come from the changed tests, the selector loops adapt tcp_echo.txt. In addition to small slices, the stress row saw real short sends on all three clients with constrained send buffers and checked all 1,572,864 echoed bytes over DefaultSelector. The program imports the library as supplied.
* **Deferred libraries** — CPython printed TCPServer and HTTPConnection. The compiled processes each stopped with exit 70 at import, naming socketserver and the top-level http respectively (standard library step 3b).
* **D-08** — listen(x=1) says `socket.listen() takes no keyword arguments` on CPython and `listen() takes no keyword arguments` compiled.
* **Signals** — all 24 alarm comparisons agreed. Returning handlers made connections available to accept, sent a byte for recv, or drained the single queued connection for a blocked connect and connect_ex. Raising handlers propagated Tick both while blocked and in timed waits. Closing the connecting socket in the handler produced EBADF. Switching it to nonblocking produced EINTR. Letting the wait expire after an interruption gave TimeoutError vs EAGAIN for connect_ex. The switch and close rows distinguish the raising and errno-returning APIs.
* **Fallback** — fallback.py uses a process-local noaccept4.so built from noaccept4.c, returning ENOSYS and counting invocations via a fixed marker. CPython and compiled each attempted accept4 once per process, then matched the ordinary accept and connect observations, including noninheritability and peer comparisons on both families.
* **Case** — C-7-124 matched CPython on both evaluators and the compiled leg.
* **Additional conversion and lifetime checks** — more.py with tag r isolated the branches that the top-level class definitions in edge.py had blocked. values, buf and close matched. These include index returning an int subclass with a visible finaliser, warning order for masked lengths, an ASCII str subclass with its own length, signed and character views, empty and singleton strided views, and closing in __index__. The view branch hit the documented class stop. The array branch stopped at import array (standard library step 3b) before reaching setsockopt. On CPython an array of one native int was accepted.

## Findings in priority order and limits

1. **A143-1, runtime** — connect_ex exposes the wrong exception class and cause when poll itself fails with a non-EINTR error. Narrow trigger, verified with a real EINVAL. This is the one confirmed in-step semantic defect.
2. **A143-2, independent build check** — the layout validator rejects even a socket import due to the order of the send_fds refusal. It blocks checked builds of the step. The ordinary builds and their differential results stand separately.

No full repository suite, lean run, external networking, other platform, multithreaded case or out-of-scope socket family was attempted. I did not force allocator failure, flag-setting failure, spurious readiness, malformed kernel addresses or an IPv6 family change during conversion. I checked the kernel-backed ENOSYS fallback by overriding only accept4. I did not try every kernel-specific option, every Python class or every possible stride. The successful user-export stop was observed on IPv4 before the IPv6 pass in those six processes. I did not pursue the independent eval1 print prefix or the missing library modules beyond the observations above.
