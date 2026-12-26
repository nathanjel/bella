# A149 • S6 independent review

Read CLAUDE.md first and inspected status and the working diff. No remote CI lookup under the local-only instruction. All probes here use the pin with seed zero, or the compiled runtime. Evaluator results are supplementary. Review in progress.

## Source notes

Modules/socketmodule.c 4875–4915 converts to a tuple before the INT_MAX check and drops it before the caller handles failure or converts controls. Lines 5125–35 free the block, release control exports forwards, free their array, drop the control tuple, free the iovec and release data forwards. The declaration order at runtime/src/socket.cpp 1184–1225 and 1239–52 and the explicit reset loops at 1130 and 1188 implement this. The nested conversion in Python/getargs.c 501–603 accepts sequences with three elements (except str, bytes, bytearray), checks length twice across materialization and uses tuple storage directly for tuple subclasses. Audit at 4984/4990 is excluded by E-03.

## Case and additional source review

C-7-126 on CPython repeated the recorded 20 lines with TMPDIR on tmpfs, the repository filesystem and a directory with a 150-character absolute name. Both evaluators agreed. The Unix exchange uses an unnamed socket pair. No file, permission check, privileged port, UID-dependent expectation, name resolution or IPv6 dependency. Container networking policy, a disabled loopback interface or resource limits could prevent setup even as root. The stream counts assume a complete tiny write. MSG_WAITALL can still return short on interruption. No demonstrated dependence on root.

I checked D-04, D-07/08, D-20, D-24/25, D-37 and D-39 and the section 4 exclusions, especially E-02/03/05. S below means Modules/socketmodule.c in the pin and B means runtime/src/socket.cpp. Modules/clinic/socketmodule.c.h 153–189 enforces positional arity then PyLong_AsInt on flags. B1228–52 then snapshots the family even without an address, unlike S4975–4999. B859 onward uses the shared address converter when needed. The extra family gate after empty controls covers deferred families. Neither checks for a usable descriptor before converting buffers and controls. S5113's selectability guard is constant true with poll (S683). B skips it. B uses a separate zeroed msghdr for preparing controls. No kernel call for nonempty controls is intended.

Objects/abstract.c 2005–2078 takes exact tuples by reference, copies exact lists directly and otherwise iterates without length hints. runtime/src/ops.cpp 3246–73 also iterates exact lists and builds a temporary vector, a different allocation path. It models the change in failure cleanup order at eight collected items. B1104 replaces Python iteration exceptions on either outer argument with TypeError as S4875–80,5004–09 do. S4882–4908 and B1114–23 check strictly greater than INT_MAX, allocate iovec then export records only for a nonzero count and take simple contiguous exports in increasing order. B initializes storage for all optional exports and resets even empty slots. The C releases just the successful ones. In either case failure at slot three of five drops the tuple before releasing exports one and two. Temporary items four and five need no export to be alive until the tuple goes.

Python/getargs.c 605–624 drops the nested temporary tuple after the three conversions or on the first failure. Its i at 803–819 goes through C long then signed int, y* at 1011–22,1405–14 requests PyBUF_SIMPLE. Compare B1163–80, format_i and Buffer (449–504). A control export is already owned when space is checked. No Linux one-item restriction (S5013–20). S2918–48,7363–75,7393–406 and Python/getargs.c 843–57 vs B1086–1102 use signed ssize conversion for public inputs and reject negatives. With M = 2147483647 (S676–78), LEN accepts through M−16 = 2147483631, SPACE through M−24 = 2147483623. The next size is rejected even though rounding could fit. Public failures are OverflowError. S5040–53 and B1195–98 first reject a larger single payload with OSError('ancillary data item too large'), then a sum above M with OSError('too much ancillary data'), both without errno. Padded sizes are multiples of eight, last legal total 2147483640, first illegal 2147483648. Subtracting from M before addition also guards wraparound.

S5056–5109 zeroes the block, checks FIRSTHDR/NXTHDR, LEN, minimum space (S2955–89), stores cmsg_len, then checks data space (S2992–3009). B1201–24 checks both spans before storing cmsg_len, skips zero-byte memcpy, and folds the length-field minimum into LEN. No separate negative controllen or null control/data guard. Here controllen is unsigned, allocation throws on failure, LEN already covers the field and the Linux DATA macro adds a fixed offset. The guards use subtraction instead of checked addition. No observable difference expected with these headers. Header failures would be RuntimeError.

S865–912,969–1103,4919–24 vs B398–445,1252–53 use the same positive-timeout poll with upward millisecond rounding and clamp, skip polling an invalid descriptor, and call sendmsg directly for zero or blocking timeout. Poll EINTR checks signals and recomputes remaining time on the original deadline. Syscall EINTR checks signals and retries with the current descriptor. A handler exception unwinds the exports. Would-block retries poll only if the socket's current timeout is positive. Both return the first nonnegative count, including zero and partial writes. No simulated sendall. The C releases the GIL around poll and sendmsg. This review is single-threaded. D-25 permits different signal checkpoints outside these waits.

## Replication while waiting for the build slots

Reran val/w98/repeat.py on args, case, signals, limits, io, transport, release, stops and text with temporary storage here. All 137 groups passed 20 reference runs each. Summing the 120 argument outputs gives 45,493 lines, including hook traces and row markers. That is not the number of calls. Checked the retained I/O and transport source copies byte-for-byte against the test rows and ran both binaries against fresh reference processes. The 45-line I/O result and the single selector result agree. See repeat.log, repeat-text.log and retained.py.

count.sh reran the retained print programs with the same invocation name and valgrind --tool=callgrind --vgdb=no, toggled on main's module_body. Both printed 42. File sizes 45,425,360 and 45,429,112 bytes (+3,752). Text 39,132,760 and 39,134,950, data 1,865,584 and 1,865,592, BSS 759,184 both. Main self 228 Ir each. Inclusive costs here were 8,648 and 7,615, versus 7,503 and 8,118 in W98. Even the sign changes, so inclusive costs cannot establish a startup regression. See cost.txt.

The acquisition side of S1876–1930 uses y* on a filesystem-encoded path for Unicode or the buffer itself, releases before the data conversion and counts a terminating NUL only on a regular Unix path. B861–76 uses a scoped Buffer. S2024–2117 and B898–934 parse host then port then IPv6 flow and scope, resolve before range checks and take the IPv6 family from the socket. For ASCII host subclasses B778–88 keeps an encoded string instead of the temporary Python bytes object of S1800–62 (the prior address reviews discuss IDNA). The tests use numeric loopback only. No live DNS dependency.

## Differential design

gen.py writes sweep.py and suite.py. compare.py launches each side inside a fresh directory here and removes it. Each argument attempt uses a new sender, accepts its own stream peer and removes its Unix bind name. The batch shares the destination. IP ports come only from bind with port zero. Seven states per stream and six per datagram, since attempts to listen on all three datagram families raise OSError ENOTSUP. The shutdown state uses SHUT_WR on a connected socket. The closed and detached states no longer own a descriptor. Public CMSG rows repeat within each batch as controls independent of socket state. Error comparison records class, errno name and the type of each argument. The sweep compares printed hook traces, success counts and received bytes. It runs valid nonempty controls in their own processes, checking the complete prefix before the result and the exact missing-feature name and exit code. The comparison separates errors in outer ancillary iteration and nested conversion from empty control sequences. The parent records no peer addresses. Diagnostic warning locations are discarded.

behavior.py drives suite.py. The allocation probe waits for a ready line, caps that child at its current virtual size plus 8 MiB and unblocks it. One test needs a contiguous block for 96 references to the same MiB. Two others use a bounded repeat that would have to grow a tuple beyond the allowance. No large payload allocation. S5060–64 explicitly calls PyErr_NoMemory for the block. The ordinary C++ allocation at B1201 throws std::bad_alloc, caught by runtime/src/types.cpp 213 and runtime/include/bella/runtime.hpp 655–666 as a Python MemoryError. B1104–10 only catches a PyError during outer tuple construction. The distinction matters when the underlying vector itself cannot grow. CPython and both evaluators give the same three results in legs.log.

## Completed comparison • argument sweep

The full run in `sweep-full.log` supersedes the partial `sweep.log` and the reference-only estimate in `ref.log`. I used `finish.py` to count individual rows around `compare.py`, comparing each complete process result as well. The original reference log skipped the 13 IPv6 groups. All 13 ran successfully here. Both sides emitted `DeprecationWarning integer value out of range` in each, with warning locations stripped by the driver.

All **39 of 39** groups printed `same`. Each family had seven stream states and six datagram states. Each group included 113 calls per CMSG function, the ordinary sendmsg attempts (321 Unix, 326 IPv4 or 331 IPv6), and four isolated control cases. A hook trace belongs to its call. A repeated input in a new state counts again.

| Sweep | Compared | Same output and status¹ | Exact expected stop |
| --- | ---: | ---: | ---: |
| CMSG_LEN and CMSG_SPACE | 8,814 | 8,814 | 0 |
| Ordinary sendmsg | 12,714 | 12,714 | 0 |
| Nonempty controls reaching the syscall boundary | 156 | 0 | 156 |
| Total | 21,684 | 21,528 | 156 |

¹ Includes the warning normalization above. All ordinary batches completed. No malformed or empty control row produced the ancillary stop. In particular a raising exporter or one returning an invalid object still failed during conversion.

For each isolated case Bella printed exactly the preceding CPython trace, then exited 70 with just this stderr line.

```text
bella: not implemented: _socket.sendmsg ancillary data
```

CPython sent data in 24 cases. The other 132 produced errors with errno, comprising 48 EBADF, 38 EPIPE, 31 EINVAL, 9 ENOTSUP and 6 EISCONN. Even a closed socket can reach this boundary. In Modules/socketmodule.c, S4995–5011 acquires the data and materializes the controls, S5027–5053 parses and sizes the items, S5056–5109 constructs the block, and S5112–5123 dispatches through S4919–4924 and returns the count on success. A descriptor error at the syscall comes after this processing. Bella stops at B1225, before the call, for these cases.

## Completed comparison • behaviour and totals

`behavior.py` ran all **26** remaining rows against `suite-check`. **16** printed `same` and **10** differed. `behavior.log` records the comparison. A second pass (`audit_behavior.py`, `audit.log`) checked the exact stdout, stderr and status of every stop as well. The 16 matching groups printed 661 reference lines, the other ten printed 12. A behaviour row is one invocation in the driver's list, even when it performs many operations.

**Overall, 21,710 rows compared, 21,544 with the same results and 166 named stops.** Of the latter, 157 were the exact ancillary stop, two were successful user buffer exports, two were unsupported library helpers, two were imports and three were keyword names. In the drivers' own group accounting **55 of 65** printed `same`, since the sweep checks its 156 isolated stops against the required stop instead of CPython's last line. Rechecks and reductions do not add to the counts.

The matching groups were `listen`, `signals`, `partial`, `extra`, `transport`, `io`, `release`, `limits`, `boundary`, `types` and all six `behave` combinations. Checks included the following.

* All six delivered the five-byte mixed vector intact. Empty vectors and empty parts, the vector-count limit and one beyond it, connected destinations and unconnected datagram destinations agreed. Separate datagrams arrived as `b'one!'` and `b'two'`. The sweep also covered unconnected streams.
* The nonblocking stream returned a partial count of 8,064 here, then EAGAIN. The peer received exactly the prefix of that length. The selector writer printed `True 0 0 True`, observing a split part, no pending bytes or parts and an exact payload. This is the writer extracted from the pinned selector transport.
* Both blocking and timed calls kept the exports pinned. Returning after draining the peer let the call send `3 b'abc'`. Raising propagated `Alarm`. The separate mutation probe delivered `5 b'Zbc12'` on resume, propagated `LookupError` on raise, timed out with `TimeoutError` and reported EBADF on close. The release checks completed.
* At the aggregate control boundary the legal padded total reached the trailing malformed item and raised TypeError. All four larger totals failed first with OSError and no errno. Neither path reached the ancillary stop.

## Findings in order of importance

**No new sendmsg or CMSG defect found in the exercised paths.** The ten raw differences group as follows. `reduced.py` selects one reduction at a time. `check_reduced.py` verified them against the pin and the compiled suite, including byte-for-byte identity of the compiled results (`reduced.log`). In every case CPython exited normally with empty stderr. Bella exited 70, with empty stdout unless indicated and exactly the indicated stderr line plus a newline. S refers to the pinned Modules/socketmodule.c.

### 1. Three keyword calls lose a catchable TypeError (known general limitation)

For `edge 0`, `edge 1` and `edge 2`, respectively, substitute `s.sendmsg`, `socket.CMSG_LEN` or `socket.CMSG_SPACE` for `f`. Only the first needs a socket, which can be closed.

```python
class K(str): pass
try:
    f(**{K('x'): 0})
except Exception as e:
    print(type(e).__name__)
```

CPython prints `TypeError` in each reduction. All three original rows print `('TypeError', None, ('str',))`. Bella stops before entering the socket function.

```text
bella: not implemented: a subclass of str as a keyword's name (CPython has it; the runtime does not yet)
```

S4927–4934 declares the positional-only slash and S5496 installs the method defined with METH_FASTCALL alone in Modules/clinic/socketmodule.c.h 152–153. S7498–7503 registers each CMSG function with METH_VARARGS alone. None accepts keywords. Objects/methodobject.c 407–418, 436–442 and 563–575 raise TypeError before argument conversion. Bella's generic keyword processing refuses the subclass (runtime/src/call.cpp 309 and runtime/src/ops.cpp 3156). This stop is recorded in RL-1147. Ordinary keyword names were rejected correctly in the sweep.

### 2. Two imports prevent exercising additional exporters

For `optional array` the minimal program is `import array`. For `optional mmap` it is `import mmap`. CPython prints nothing in both reductions. In the full rows its send count and peer data are `2 b'AB'` and `2 b'xy'`, respectively. Bella stops even inside the original ImportError guard, one line per program.

```text
bella: not implemented: importing 'array' (the standard library: step 3b)
bella: not implemented: importing 'mmap' (the standard library: step 3b)
```

No line in socketmodule.c decides imports. Neither module is in the lock's module set. See runtime/src/imports.cpp 479–491 and RL-1143 on unbuilt standard-library names. The guard never prints `absent`. Where the imports succeed, S4995–4999 and S4903–4909 request PyBUF_SIMPLE from each part without a bytes-only type check. S4919–4924 and S5118–5123 send and return the count. The compiled rows give no evidence about accepting these two objects as buffers.

### 3. Five planned stops

In the following reductions use `import socket` and `a, b = socket.socketpair()` in each fresh program.

**User exporters, fd buffer and fd control.** Share this class.

```python
class X:
    def __buffer__(self, flags):
        print('export', flags)
        return memoryview(b'x')
```

* For `buffer`, run `print(a.sendmsg([X()]))`. CPython prints `export 0` then `1`. The original includes another byte and prints `export 0` then `2`.
* For `control`, run the following. Both the original and reduction print `export 0` then `OSError 22` on CPython.

```python
try:
    print(a.sendmsg([], [(1, 2, X())]))
except OSError as e:
    print(type(e).__name__, e.errno)
```

In both cases Bella prints `export 0` on stdout and stops with

```text
bella: not implemented: [P2+] the buffer protocol (__buffer__)
```

S4903–4909 takes the data export. S5030–5038 obtains the control payload through `y*`. CPython proceeds to S4923 via S5120 after successful conversion. The kernel supplies EINVAL for this control on this system. Bella stops when the hook returns a view (B458–465), before it can finish preparing the control.

**Multiple controls, fd multiple.** A single item suffices. `print(a.sendmsg([b'x'], [(0, 0, b'')]))` prints `1` on CPython, as did the two-item row. Bella emits the exact ancillary line quoted in the sweep section. S5027–5053 and S5056–5109 process all items, including an empty payload. S5112–5123 and S4919–4924 give the kernel the message and return the data count. This was the only ancillary stop in the behaviour suite.

**Library helpers, fd send_fds and fd recv_fds.** These are separate programs.

* `print(socket.send_fds(a, [b'x'], []))` prints `1` on CPython. Lib/socket.py 567–575 constructs one SCM_RIGHTS item even for the empty list. S5032–5038, S5056–5109 and S5118–5123 handle it through sendmsg.
* `b.send(b'x')` followed by `print(socket.recv_fds(a, 1, 1))` prints `(b'x', [], 0, None)` on CPython. Lib/socket.py 579–597 calls recvmsg and collects rights. S4483–4485, S4361–4367 and S4296–4301 perform the receive. S4448–4453 and S4405–4412 construct the bytes and result tuple.

Bella stops at helper entry in both cases, as specified by `closure.lock.json` 99–120 and dialect spec §7. The helpers never reach the native methods. Their respective stderr lines are

```text
bella: not implemented: [P2+] socket:send_fds is not supported in phase 1 (closure.lock.json unsupported_functions)
bella: not implemented: [P2+] socket:recv_fds is not supported in phase 1 (closure.lock.json unsupported_functions)
```

D-08 covers built-in exception wording. No wording-only difference surfaced in the compared output.

## Scope left out

All child memory-limit work described in the earlier notes was excluded from this completion and its counts. Those notes are historical only. No such child was run. No remote CI, external traffic, real descriptor transfer or additional families were used. The generator has no direct recvmsg, recvmsg_into or sendmsg_afalg rows. The recv_fds stop cannot verify a direct recvmsg stop. No claim is made for those direct calls, other families, concurrent access or allocation failure. No tracked changes or git operations were needed.
