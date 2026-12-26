# A148 • independent review of the fifth socket increment

Reviewed the uncommitted diff after reading CLAUDE.md. The external CI query is out of bounds. All new programs and scratch space live here. I use the pinned interpreter with seed zero, -P -s, and full builds with BELLA_ORACLE=off and BELLA_CHECK_LAYOUT=on. The local driver redirects pipeline.build.BUILD here so wbuild's content cache and notes stay private. No external traffic. Evaluator results below are host controls only.

## Review log

### C-7-125

`checkcase.py` compared stdout, empty stderr and successful exit with the JSON. Workspace Btrfs 20/20, absolute TMPDIR exactly 150 characters 1/1, private mounted tmpfs 1/1, namespace root on Btrfs 1/1, L1 and L2 1/1 each. Root here means uid zero in a new user namespace, no external image. Relative names after chdir keep the temp root out of sun_path. The existing server inode is intentional even after close (EADDRINUSE), the missing parent gives ENOENT and the overlength name fails before the kernel. Root could bypass an ordinary directory permission denial, which this case never requests. A read-only filesystem, absent loopback or sandbox restriction can still fail it. Abstract autobind is scoped to the network namespace, potentially shared, with a kernel-chosen name tested by shape only. No fixed abstract name collision. Finally removes the ordinary entries and folder on normal Python unwinding. A kill, failed chdir before try, or failed cleanup can leave them behind, but the next run makes a new directory. Abstract names disappear on last close.

### Source walk

References here use the pinned tree, principally Modules/socketmodule.c (C), and runtime/src/socket.cpp (B). I checked the dialect's sections 4, 6 and 7 and the deviation register, particularly D-08 (built-in text), D-15 (UTF-8), D-24/25 (signal checks), D-37 (allocation), D-39 (non-string keyword keys), D-61 (codecs only), and E-02/03/05. No audit, frame or refcount probes. The standard library network milestone is still P2+, so I use the requested increment as the contract.

* **Unix input** (C 1875–1933, B 849–877). C explicitly avoids PyUnicode_FSConverter. Unicode, including a subclass, goes through PyUnicode_EncodeFSDefault. B calls fs_encode (bytes.cpp 2997–3000). Other objects get a temporary strong reference and a simple contiguous read export (y*, Python/getargs.c 1011–1026), with no fspath call. Both keep embedded NULs. C zeros first, tests abstract length ≤108 or regular length <108, explicitly writes the regular terminator, sets length, assigns family and copies. B checks length plus one only for regular names before zeroing the Unix member, uses that zero fill for the terminator, assigns family and copies nonempty data before storing length. Both add the sun_path offset. Zero bytes request autobind. C releases then decrefs, as does B by reverse destruction. The C assertion of nonnegative buffer length is implicit in built-in exports. Valid program-defined exports are deferred.
* **Output** (C 1451–1486, 2752–2758, B 233–249, 257–260, 348–368). Zero address length is None at every caller, e.g. recvfrom from an unnamed sender. Family-only returns the empty str, including unbound getsockname and the unbound client at accept and peer query. Abstract bytes include exactly the leading zero through the final reported byte, regular names stop at NUL and decode with surrogateescape. B checks length above offset before subtracting, C subtracts first. No short nonzero kernel address below that offset observed. B zeros full sockaddr_storage instead of just the selected family size, including at each recvfrom attempt.
* **bind and connect** (C 3562–3583, 3686–3810, B 989–1032). Both convert before testing descriptor validity. B keeps the initial family for its extra supported-family gate. C's bind/connect and sendto audit calls have no equivalent (E-03). Neither retries connect itself. EINTR checks handlers and waits for completion unless now nonblocking. Positive timeout with EINPROGRESS waits too. SO_ERROR decides completion. connect_ex returns the errno except on conversion, handler and poll exceptions. B keeps saved errno as an integer instead of restoring it to thread storage. For IP destinations C 2024–2118 sets the length after resolution and validation and releases the IDNA temporary after resolution. B 898–933 sets length before resolution and retains the local encoding storage until return.
* **listen, names and accept** (C 3046–3155, 3840–3927, B 360–368, 1034–1069). Same default backlog and clamp, direct name calls, accept4 with close-on-exec and ENOSYS fallback. B caches availability without atomics and uses fcntl in the fallback. After a successful accept B closes on any subsequent exception. C closes on failure to make the integer, but its later address and tuple allocation failures drop the Python objects without closing the accepted socket. This is a source difference only, no forced allocator failure. No GIL release in B. IS_SELECTABLE is constant true here (C 681–688).
* **sendto** (C 4766–4843, B 451–504, 1071–1082). No keywords, wrong arity TypeError, two arguments y*O, three y*iO, signed int flags, then destination. B pins the actual data through converters, poll, handlers and syscall. Its destructor releases after the count object is constructed, C releases just before PyLong_FromSsize_t. No user callback between those events in normal operation. B's error path uses stack unwinding. Python/getargs.c 803–821 and 843–857 distinguish i from n.
* **recvfrom** (C 4114–4219, B 506–560). Same size then flags then negative check, storage before address length and syscall, address conversion before checking result size. CPython uses a bytes writer, not always a bytes object (Objects/bytesobject.c 3822–3841, 3865–3917). B reserves a raw array with the 33-byte overflow guard and copies into a fresh bytes result while the array is still live. The writer can instead shrink and reuse its object. Different peak memory and allocation points. MSG_TRUNC beyond requested length raises ValueError even when the writer has spare physical capacity (3877–3880). Connected recv uses the same finish check (C 3972–4030), and unlike recvfrom skips a zero-length receive.
* **recvfrom_into** (C 4231–4277, B 565–636). w* clears export failures and reports TypeError (getargs.c 1346–1369). Pin precedes nbytes then flags. Both release before size errors, substitute buffer length for zero, reject negative or excess with ValueError, release after address conversion before returning the pair, and allow MSG_TRUNC to report more than written. B rebuilds a keyword dict and uses interned lookups, C consults the supplied dict (getargs.c 1824–1856, 1922). B tests excess even after the zero substitution, then necessarily false.
* **Waits** (C 858–911, 969–1103, B 371–449). One absolute monotonic deadline for timed retries, rounded-up poll and cap at INT_MAX, skip poll on closed sockets to reach EBADF. Nonblocking and ordinary blocking calls go directly to the operation. Poll EINTR restarts the outer loop, syscall EINTR the inner loop after handlers, handler exceptions propagate. A live positive timeout and EAGAIN/EWOULDBLOCK return to the outer loop. B uses a zero deadline sentinel, maps negative waits to infinite directly and substitutes zero on clock failure. No different wait policy found on this platform.
* **Options** (C 3355–3468, 3486–3548, B 791–842). Unix now passes the gate after argument conversion. Same integer, None/length and read buffer paths for set, and integer or 1–1024 byte query for get. B uses fixed stack storage for a byte query and copies the returned length, C allocates a writer before the syscall and finishes with its size check. No excess length observed for the tested options.

### Independent controls and reproductions

* `reference.py` runs each unmodified input in its own temporary working directory. Recounted 2 kinds × 5 states × 17 parameter groups = 170. Each of 20 fresh processes per group matched the worker's saved stdout, no stderr or failing exit, 15,770 lines per sweep. Each group combines many calls. The author's matrix omits a listening stream and the IP state matrix.
* `gen.py` writes `sweep.py`, `edge.py` and `suite.py` plus standalone copies of the input rows. The suite dispatches a selected row group at module scope. `compare.py` runs children in disposable directories, captures output, compares normal status, exception class, symbolic errno, positional argument types, hook traces and return relations. It checks named stops separately. Unix files in the new sweep are relative to a fresh directory per attempt. Each protocol uses its own live peer. A listening state makes sense for the stream only. Datagram listen itself is tested in every reachable state. The original socket tests use an anonymous sender, autobind or short names, and a process per parameter group.
* Reruns of ruff on the case and two changed test modules, cold strict mypy on the case and git diff --check passed.
* `cost.sh` used callgrind with --vgdb=no and collection gated to the main module body, then non-inclusive annotation. Rerunning the worker's two existing executables under a common name reproduced 45,428,984 and 45,425,360 bytes, 228 self Ir each. Text 39,134,504 → 39,132,972, data 1,865,568 → 1,865,584, bss 759,184 each.
* Twenty reruns per group also matched the saved outputs for 25 changed/moved groups (811 lines) and the seven behaviour groups (1,494 lines). These comparisons verify reference stability, not the compiled result.

### Cost and case binary

`local.py` invokes val/wbuild.py in the private build cache (reflink copies of content-keyed members, preludes, units, entries and lowered files). `head.py` changes the source list for the baseline alone to use a local copy from git show HEAD:runtime/src/socket.cpp. The compiled case copy matched the JSON as well. The case controls ran again with the same results.

| Program | HEAD bytes | Step bytes | HEAD main self Ir | Step main self Ir |
|---|---:|---:|---:|---:|
| print only | 45,428,984 | 45,425,360 | 228 | 228 |
| import socket only | 78,111,216 | 78,111,696 | 200 | 200 |

The new print-only build reproduced the author's final size and sections exactly. Both pairs of emitted main units compare equal. The import build grows 480 file bytes despite text shrinking 1,596 and data growing 16. Lib/socket.py module_body itself took 3,281 Ir on both. Native fill_socket self took 8,062 → 8,051. Inclusive main totals for import were 49,258,347 → 49,246,464, so importing does substantial work compared with just printing, but there is no evidence this step adds startup work. Inclusive counts vary even across runs of the same executable. I use self counts for the comparison. See base.out, cost.out and the callgrind files.

### New differential sweep

`fixed.out` records 21 matching state/family groups. Unix stream (6) and Unix datagram (5) each gave 1,650 calls per state, IPv4 and IPv6 datagram (5 each) 1,735 per state, **35,500 matching calls**. Hooks print in-line before the result. The first run (`sweep.out`) had two differing lengths when the decimal process ID in an abstract test name grew by one digit across children. That group matched on repetition. I zero-padded the identifier in gen.py, regenerated, rebuilt and reran all groups. The IPv6 out-of-range bitfield warning was compared without the source location.

The sweep includes both sendto forms, sizes and flags in conversion order, each argument alone and competing with a bad next converter, missing/extra/named/duplicate slots and sparse recvfrom_into keywords. It tests numeric limits, ordinary wrong types, path-like objects, bytes and str subclasses, sliced/reversed/readonly/released and single-byte cast views, invalid filesystem octets and surrogate strings, embedded zeros, byte limits for regular and abstract names, raising and invalid buffer hooks, mutating and raising index hooks and nested IP tuple errors. Nonblocking sockets keep empty reads finite. The eight separate valid program-export rows stopped by name with exit 70 as requested. Failing hooks are observable before a usable view would require that stop.

### A148-1 • inherited keyword restriction before recvfrom_into

The step can be bypassed by an otherwise valid str subclass as keyword name. This is a general call limitation outside the socket diff. D-39 covers a key that is **not** a str. E-04 concerns imports. Neither describes this case.

`key.py` adds a logging hash hook that would raise on a second hash. CPython, L1 and L2 each print `hash` then `OSError`, exit 0. Compiled prints `hash` then stops with status 70 naming a subclass of str as a keyword's name. See key.out. No second hash was observed.

C 5466–5473 registers METH_VARARGS | METH_KEYWORDS, Objects/methodobject.c 551–566 passes kwargs through, C 4243–4246 calls PyArg_ParseTupleAndKeywords, Python/getargs.c 1824–1854 looks up the key in the supplied dict and converts its value. C 4266 and 4167 reach recvfrom on the closed socket. Bella's runtime/src/call.cpp 303–315 stops at 309 before invocation. This matters when extending the keyword parser because reconstructing the dictionary could itself repeat a user hash.

### Extra checks

`edge.out` matched buffer holds and releases on failed flags, Unicode error fields for invalid surrogate sequences and round trips for each nonzero single byte except slash, zero-length and truncated datagrams including writer boundary sizes, and a handler that turns a blocked receiver nonblocking (BlockingIOError/EAGAIN after return). Eight direct sendto error texts matched. The isolated non-ASCII host containing NUL stopped by name, without any lookup.

#### Reduced reproduction for A148-1

`minimal.py` removes the hook entirely.

```python
import _socket as m
class K(str): pass
s = m.socket(m.AF_UNIX, m.SOCK_DGRAM)
s.close()
try:
    s.recvfrom_into(**{K('buffer'): bytearray(1)})
except OSError:
    print('closed')
```

CPython, L1 and L2 print `closed` and exit 0. Compiled stdout is empty, the same named refusal on stderr, exit 70 (minimal.out). The call path is the one cited above.

### Behaviour and library

For the second build of the behaviour tests gen.py writes runner.py. Each original input is a separate, unchanged imported compilation unit dispatched by name, still one binary. The parent uses the matching suite.py branch as CPython control. All seven original behaviour branches were also checked against the standalone scripts' saved stdout. See units-corrected.out (`USE_UNITS=1 .venv/bin/python val/a148/compare.py suite`). The first parent checked for “msg” in both fd-helper refusals. Inspection showed that the refusals correctly name send_fds and recv_fds directly, so I corrected that check and reran. The only other differing row here is A148-1.

* Ordinary Unix streams agree on the listener, both client names, both accepted names and the address returned by accept. Also matched on a maximal abstract listener and a named abstract client with trailing NUL, invalid filesystem bytes and paths with an interior NUL. The credential triple matched the running process, and the pass-credentials flag toggled both ways. A second bind gave EADDRINUSE, missing parent or target ENOENT, regular file and bound but non-listening stream ECONNREFUSED, stream to datagram EPROTOTYPE. With a full listen queue, nonblocking connect_ex returned EAGAIN and connect raised BlockingIOError/EAGAIN.
* Both directions and origin relations agreed over Unix and both loopback IP families with ephemeral ports, including explicit alternate destination on a connected sender. None in either form gives TypeError. Connected send/recv worked. Closing the UDP peer gave ConnectionRefusedError/ECONNREFUSED on receive. Unix autobind gave bytes of length six, and recvfrom from an unbound sender returned None as origin. Empty datagrams and zero-capacity reads, MSG_PEEK, truncation with and without MSG_TRUNC and MSG_DONTWAIT on empty queues agreed. Plain recvfrom with an oversized MSG_TRUNC count gives ValueError, recvfrom_into gives the whole count and the prefix in storage.
* Flag and port conversion saw held buffers. A byte mutation during port conversion reached the receiver, resizing failed until release. SIGALRM interrupted blocking calls and timed waits. Raising handlers propagated in all six cases. Returning handlers supplied a reply on both receive methods, blocking sendto sent after one queue entry was drained, and timed sendto still timed out. All three empty/full timeout controls timed out. Eight attempted resizes during interrupted sendto or recvfrom_into were refused, and clearing afterwards succeeded.
* The expanded socketpair grid covered default, Unix, IPv4 and IPv6 with stream, datagram, raw, seqpacket and RDM, with neither flag, nonblocking, close-on-exec and both. All 80 outcomes matched (32 working pairs, 24 ESOCKTNOSUPPORT, 16 ENOTSUP and 8 EPROTONOSUPPORT). The Unix and default successes included raw and seqpacket. Checked pair names, mode and traffic.
* With the path string used here, create_connection raises ValueError while unpacking it (pinned Lib/socket.py 841–860). It has no Unix family parameter. Default create_server raises TypeError, but **create_server with family=AF_UNIX succeeds** because it constructs that family and delegates bind and listen (910–977). Tested a real connection through it. Context managers, binary and text makefile, and repr with descriptor and both names masked by the row agreed. sendfile sent the selected five bytes and left position seven for a regular file and the BytesIO fallback (483–505). DefaultSelector echoed messages including an empty one for three clients each on Unix datagrams and IPv4. The Unix selector stream also matched.
* The four message methods, both library fd helpers, the isolated non-ASCII host and successful user exports stopped by name with status 70.

### Repeating the checks

From the repository root, use `.venv/bin/python val/a148/gen.py` and the saved binaries or recreate the discarded scratch cache with `bash val/a148/cache-setup.sh` and use `bash val/a148/build.sh val/a148/sweep.py` (similarly for suite, runner, edge, minimal, key, plain, imp and case). The build driver checks disk space and takes a slot. The original scripts are the inputs for the reference repeats. Run each job through the same parent.

```sh
export PYTHONDONTWRITEBYTECODE=1 PYTHONHASHSEED=0 TMPDIR="$PWD/val/a148/tmp"
.venv/bin/python val/a148/checkcase.py
.venv/bin/python val/a148/reference.py
for job in sweep suite old edge; do
    .venv/bin/python val/a148/compare.py "$job"
done
USE_UNITS=1 .venv/bin/python val/a148/compare.py suite
USE_UNITS=1 .venv/bin/python val/a148/compare.py old
.venv/bin/python val/a148/legs.py key minimal
bash val/a148/measure.sh
```

The private build cache and duplicate measurement executable were removed after use. The main sources, emitted units, binaries, Callgrind data and comparison summaries remain.

Both compiled arrangements produced identical comparison summaries (suite.out vs units-corrected.out and old.out vs groups.out). Each passed all 170 original argument groups, 15,770 lines, and the 25 moved or edited groups including ten unsupported-family stop checks. The eight successful export stops skipped Python finally and left the test peer entry in each child-created temporary directory in both sweep runs. I removed those 16 entries and changed the parent to assign TMPDIR inside the directory it owns per child. Repeating all eight stops left no residue. The case itself had no such leftovers.

## Findings in priority order

1. **A148-1, low impact, inherited.** A str subclass as keyword name causes a named exit 70 before recvfrom_into can run. This affects otherwise valid calls, but belongs to the generic starred-call dispatcher. No new in-scope observable defect confirmed in the changed socket code.
2. **Source-only differences to keep in view.** The extra allocation and copy for recvfrom can raise peak memory. Sendto holds its export through integer construction. The accept failure cleanup differs after the integer has been created. I found no user-visible consequence under the conditions exercised.

## Limits

I did not induce allocation failure after a successful accept, force clock failure or the obsolete accept fallback, test an actual privileged container, exhaust the abstract namespace, or simulate a machine without IPv6. Root and tmpfs used local Linux namespaces. No genuine datagram listening state exists here. I used finite representatives of wrong types and did not enumerate all possible user classes, all platform families or all kernel option combinations. I did not repeat the full repository gates, nightly query, full corpora, standalone targets or lean builds. No network beyond local sockets and loopback. No tracked changes or git state changes made.
