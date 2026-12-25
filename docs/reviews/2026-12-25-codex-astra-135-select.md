# A135 • Linux select review

Reviewed the uncommitted tree, including the untracked native implementation, three cases and six pipeline programs. Reference is the local CPython 3.15.2, seed 0, -P -s. Native comparisons use val/wbuild.py with BELLA_ORACLE=off. No evaluator results. Working files and build cache additions stay here. No network, including the nightly lookup.

## Scope of the diff

The manifest adds two roots, mapped builtin select and compiled selectors. Closure goes 264 → 266, target summary 1c goes 28 → 30, no individual target lock edits. imports.cpp wires fill_select. Poll and Epoll get non-container Kind entries and destroyers. sizes.cpp charges native object storage and poll vector capacity. The poll registration dict is separately allocated. There is no edit to selectors.py. One related observable moves even before importing select. By inspection, _imp.is_builtin("select") now returns 1 instead of 0 through the registry (runtime/prelude/_imp.py 117–124, imports.cpp 1741–1750). sys.builtin_module_names already included select through the unchanged builtin_module table (call.cpp 2366–2370).

tools/missing_names.py adds only select.poll() to the anonymous sample traversal. The manifest supplies the module and its public epoll class. tools/cpython_names.py adds type(select.poll()) and select.epoll to type and doc sampling, select to builtin function sampling and its module doc. cpython_names.inc has 145 additions exclusively for select, no deletions. 72 name/metadata rows (37 module names, 6 poll, 14 epoll, 15 type properties), 36 docs/signatures and 37 module-order rows. Both types final, solid, state and sequence entries, offsets 0,0, flags 4992/4864 and sizes 48,0 / 24,0 respectively, generic_getattro for epoll. No baseline edit.

gc.py keeps _one validation, removes the private _collector refusal helper, and forwards the value to _gc. gc.cpp adds a primitive returning False only for Poll and Epoll. All other kinds throw the same named NotImplemented for gc.is_tracked (the cycle collector: step 3c). No other primitive changed.

Ran .venv/bin/python tools/missing_names.py (build.sh redirects cache, sets TMPDIR and takes a build slot). Exit 0, names.log ends with

    missing-names: 141 names the runtime lacks; baseline 141. 0 names beyond CPython's; listed 0

## Source comparison

Line references C = Modules/selectmodule.c, H = Modules/clinic/selectmodule.c.h from val/cpython-src/tree/Python-3.15.2. B = runtime/src/select.cpp. Scope is the pinned 64-bit Linux build with ppoll and epoll_create1.

### Shared conversions

* B 19–32 constructs OSError from a supplied number and strerror, with an EINTR signal check. CPython uses PyErr_SetFromErrno and saves errno across the GIL transition. Supplying a number does not itself set the C errno variable. This matters when an operation observes leftover errno. B narrows via a signed 64-bit fit test then C int limits. CPython uses PyLong_AsInt. No rounding of descriptors, sizes or counts.
* B 34–51 follows Objects/fileobject.c 167–216, called at C 168 and H 104,155,192,780,872,956. Actual integer, including a subclass, wins over fileno. Direct bool warns, a bool from fileno does not. Otherwise look up fileno once, call without arguments, release the callable, require int rather than merely __index__, check C int overflow then reject a negative. AttributeError on lookup means no method. A raised call or any other lookup error propagates. No fstat check.
* B 54–102 vs Python/pytime.c 625–700, 1402–1418. Index slot wins over float even on a float subclass. Checked signed 64-bit scaling for integers. Float conversion rejects NaN, scales then rounds away from zero and checks the half-open signed range. C forces double stores with volatile, B uses ordinary double. Both replace conversion TypeError with a timeout-specific TypeError and index OverflowError with timestamp overflow. B directly uses CLOCK_MONOTONIC, returns zero on clock failure, saturates addition for nonnegative waits. C uses the raw monotonic helper and saturating addition. All waits clear errno, handle EINTR by checking pending signals first, keep the same absolute deadline, subtract a fresh clock reading including time spent in the handler, retry at zero and return empty if negative. No deadline for an indefinite wait. C releases/reacquires the GIL around system calls and has Clinic critical sections on poll operations and epoll close. B implements one thread and no such locks.

### select.select

* H 41–67, C 278–358 vs B 145–162. Three or four positional arguments. Convert timeout before touching any sequence. C converts to normalized timeval with ROUND_TIMEOUT before testing tv_sec. B rejects negative nanoseconds first then rounds up to microseconds. Same rejection even for a tiny negative on this ABI. C uses stack arrays with a sentinel at FD_SETSIZE 1024, heap fallback above that build-time size. B grows vectors on the heap. Convert read, write, exception in that order, then start the deadline.
* C 130–202 vs B 104–124,136–143. Exact list/tuple or exhaust to a fast list. Recheck size each iteration and hold the current item through fileno. Range check before FD_SET, count check **after** it. Entry 1025 can raise from conversion before the count error. Repetitions count separately per input. Closed in-range descriptors reach the syscall only after all conversions. On failure release current item, fast sequence and saved objects in read/write/exception order, forward within each. Vector ownership replaces sentinel and Py_CLEAR.
* C 359–428,204–237 vs B 126–135,163–185. Empty sets passed as null pointers, highest descriptor plus one, original bitsets on retry, remaining microseconds rounded up. On expiry after EINTR both clear all sets, B omits setting the unused return count to zero. C counts ready entries and preallocates each list, transferring refs. B appends and then clears each saved ref. Both preserve order, identity and duplicates. C attempts **all three** conversions before checking for errors, decrefs result lists read first, then reaps saved refs. An exception in B stops at the first failure and unwinds completed lists in reverse order before the saved refs. This difference concerns allocation failure. Neither exposes a partial tuple.

### poll

* C 436–476,790–821,1244–1249,2513–2528 vs B 187–206,301–314. No-argument factory, immutable final private type with direct construction disabled, no GC traversal. C resizes a raw array to the dict length and retains the old allocation on failure. B clears and reserves a vector, can retain excess capacity and zeroes revents. Both rebuild in live insertion order only when stale. C frees array, dict, object and heap type reference, B uses destructors and immortal builtin classes.
* H 100–115,151–163,192, C 493–605 vs B 208–239. Convert descriptor before unsigned short mask, before registration lookup. Default IN|PRI|OUT. Negative mask ValueError, above 65535 OverflowError, index supported. Only integer keys and values retained, B uses immediate integers instead of allocating PyLongs. Register replaces, modify of missing sets errno to ENOENT in C but passes ENOENT directly in B. Unregister of missing uses dict KeyError in C and explicitly constructs KeyError(key) in B. Only successful mutations invalidate the snapshot. No open check, a closed descriptor can return POLLNVAL.
* C 623–744 vs B 246–274. Milliseconds to ns. C computes a timespec even for negative values other than None, B constructs it inside the loop, before each syscall. Only nonnegative values pass a pointer. No 32-bit milliseconds limit on the pinned ppoll path. B omits the non-ppoll fallback. Deadline before reentry guard, guard before snapshot refresh. Running flag spans signal handlers, registration changes wait for next poll, B unwinds the flag by destructor instead of async_err and a shared exit. Retries use remaining ns.
* C 746–788 vs B 241–244,275–282. C preallocates the list, builds tuples item by item, drops unfinished tuple and partial list on failure. B makes pairs from immediate integers and appends to a growing list with scoped cleanup. C advances until it has the kernel count, B also bounds traversal by the vector end. Both mask revents with 0xffff.

### epoll

* H 588–624, C 1344–1380,1401–1419 vs B 330–363. Unpack keywords, convert sizehint then flags before either semantic check. Invalid flags conversion beats zero hint, invalid hint beats invalid numeric flags. C substitutes FD_SETSIZE−1 for −1, B simply accepts −1 or a positive hint since create1 ignores size. Only 0 or EPOLL_CLOEXEC accepted, else OSError without errno. Always create CLOEXEC. B uses new instead of tp_alloc, omits the old epoll_create and inheritable fallback.
* H 704, C 1494–1499,1355–1371 vs B 364–367. fromfd takes positional C int via index, no fileno call or validation, no duplication. −1 creates, below −1 reads ambient errno without a syscall. Positive descriptors are owned even for a pipe or a closed descriptor. C 1322–1342,1423–1480,1730–1761 vs B 317–328,368–391. Mark closed before close, preserve failure, no retry. Destruction ignores close errors. closed tests the stored number, fileno and enter reject closed, exit accepts up to three positional arguments and dynamically calls close. C stores an interned name in module state, B uses BELLA_NAME.
* H 775–804,867–897,951–960, C 1502–1595 vs B 393–423. Parse keywords then descriptor then mask before checking open. Default IN|PRI|OUT. C uses PyLong_AsNativeBytes with ALLOW_INDEX and unsigned buffer, B extracts magnitude words, warns outside [−2³¹,2³²−1] and takes the low 32 bits. B prepares a zero-initialized event before checking open, C checks open before filling the event and leaves it uninitialized for DEL. Both pass a non-null pointer. B has no unreachable unknown-operation branch. Kernel decides existence and validity.
* H 1028–1047, C 1612–1673 vs B 425–447. maxevents C int conversion, open guard, timeout conversion, deadline, maxevents range, allocation. A timeout callback can close the object, with no second guard. Seconds rounded away from zero to ns then toward positive infinity to ms, check signed int before mapping negative ms to −1. A small negative fraction can become zero. None blocks. −1 count becomes 1023, other counts below one fail. Positive counts have no explicit upper bound beyond C int before allocation. C checks PyMem_New for NULL. B uses throwing make_unique_for_overwrite.
* C 1675–1720 vs B 448–465. Retry reads the current control descriptor each time, rounds remaining ns up to ms. B rechecks int fit on retry, redundant for a decreasing nonnegative interval. C preallocates list and builds signed fd/unsigned events pairs, clears partial list and frees array on failure. B appends immediate pairs in kernel order and unwinds list and array through ownership objects.
* C 2548–2576,2616–2799 vs B 285–309,469–539. Immutable final epoll with public constructor, classmethod fromfd, read-only closed. B installs descriptors and uses name metadata instead of type slots. Module state traversal/clear/free and conditional non-Linux facilities omitted. C installs methods before module execution, error then PIPE_BUF, poll type and constants, epoll type and constants. B creates both types before constants and installs error before functions. imports.cpp 1754–1767 adopts functions and reorders by the CPython table. B hardcodes the pin's constant set, including EPOLLWAKEUP and excluding the source's conditional EPOLLEXCLUSIVE which this interpreter lacks. Native module lifetime and repeat creation follow D-19 and E-04.

## Whole-program comparisons

Run from the root with PYTHONDONTWRITEBYTECODE=1. prepare.py links existing content-keyed build objects into the private cache. settings/sitecustomize.py redirects pipeline.build.BUILD only for builds and also takes a slot for missing_names. For example, `bash val/a135/build.sh val/wbuild.py b val/a135/gen.py` then `bash val/a135/compare.sh gen`. The latter runs `PYTHONHASHSEED=0 .venv/bin/python -P -s val/a135/gen.py` and the adjacent gen-b under the same seed. The logs show df before builds with 91–94 GiB available. The private cache was discarded after testing. Recreate it with `.venv/bin/python val/a135/prepare.py` before rebuilding. The binaries and main units remain beside the programs. Output files use .ref/.referr and .out/.err, with unified differences in .diff. Inputs generating rows are in the programs. Numeric indices in row labels refer to zero-based input positions. Pipe ends have logical labels, event bits and counts are retained, object addresses omitted.

### Generated sweep

gen.py generates products at run time, so one binary covers the whole sweep. Both exit 0. **2,868 lines, 162,054 bytes each, identical, stderr empty**. Compared entire streams including constant values, names and order. The three select positions include raw values and wrapped descriptors, invalid sequences, generators, sets, tuples, repeated objects, failed conversion at entry 1025 and closed pipes. Repeated ready objects retain identity. A failed fileno on entry 1025 wins over the count limit. A later conversion error wins over an earlier closed descriptor. The observed outputs of gen.py, library.py and waits.py on each runtime were stable over three additional full comparisons (repeats.log).

The timeout rows for all three APIs include Fraction, Decimal, special floats, subnormals, integer boundaries, bad protocols and combined failures. Ready pipe ends make indefinite calls safe. poll tests register/modify for every POLL constant plus invalid masks and indices, event order after replacement and reinsertion, closed registration (POLLNVAL), double unregister, and reuse. Missing modify gives FileNotFoundError ENOENT, missing unregister KeyError. epoll crosses 24 hints with 24 flags and 47 timeout inputs with 19 maxevents inputs, exercises every EPOLL mask, fromfd with index, bool, integer, −1, wrong types, pipe and real duplicate, control methods, repeated close, all methods on closed objects and context exception propagation. Duplicate add gives FileExistsError EEXIST, missing modify/delete FileNotFoundError ENOENT.

Both types agree on names, dir, own keys, signatures, construction, rejecting subclassing, weak references, copy and deepcopy, reductions for protocols 0–5, repr prefix, truth, equality, ordering error, hash stability and dict lookup. gc.is_tracked and gc.is_finalized return False for both instances, including is_tracked after epoll close. Bad is_tracked call shapes give TypeError. The removed _collector helper is absent from both public gc namespaces. D-66 permits different actual allocation sizes, while the basicsize and itemsize metadata agree. No change to unrelated names found in the diff or names check.

### Finding A135-1 • missing poll.modify leaves different errno for epoll.fromfd

The only changed lines in library.diff were all three repetitions of this sequence. The standalone repro.py below gives the same difference with both exits 0 and stderr empty (repro.diff).

```python
import errno, os, select
r, w = os.pipe()
p = select.poll()
p.poll(0)
try:
    p.modify(r, 1)
except OSError:
    pass
try:
    select.epoll.fromfd(-2)
except OSError as e:
    print(type(e).__name__, errno.errorcode.get(e.errno))
```

CPython prints `FileNotFoundError ENOENT`. Compiled prints `OSError None` (the lookup found no errno name). C 701–705 clears errno for the empty wait, C 551–555 explicitly sets errno to ENOENT before raising on a missing registration. B 222 calls os_error(ENOENT) directly and B 19–25 does not store it in errno. C 1494–1499,1355–1371 and B 330–335,364–367 then use the ambient errno for fd below −1. The first exception itself agrees. The second can change which except clause runs. This is a narrow Linux observation for this sequence. There is no fixed errno promised for arbitrary calls with fd below −1.

### selectors and boundaries

library.py exercises all three classes in the pinned selectors.py. Both exit 0 with empty stderr. Of 135 lines, 132 agree. The first 112 lines agree, including DefaultSelector is EpollSelector, keys with both data and mask changes, ordered map iteration, conversion to dict, missing entries, readiness with None/zero/negative/fractional timeouts, file and fileno wrapper, unregister after close, repeated close, reuse and both context exits. An unknown valid file object gives KeyError, a bare object gives ValueError. An already registered closed file is found by identity until unregistered, then gives ValueError. After selector close get_key raises RuntimeError. SelectSelector and PollSelector still allow register, EpollSelector rejects it with ValueError. See Lib/selectors.py 25–43,60–81,219–277,289–327,340–409,426–467.

Also matched 1,025 distinct readable duplicates of a pipe end. Default epoll count gives 1,023, explicit limit and poll give 1,025. Descriptor FD_SETSIZE−1 is selectable, FD_SETSIZE fails. Reentrant conversions changing registrations or closing epoll, warning-as-error precedence, and recorded finalizer order for success and mid-sequence failure in each position agree.

### Signals, allocation failure and the gc boundary

waits.py pairs a periodic returning handler and a one-shot raising handler with select, poll, epoll, SelectSelector, PollSelector and EpollSelector. No pipe writes during a wait. The periodic case requires multiple deliveries and an empty result, so returning empty on the first interrupt would fail. In the raising case the long timeout is only a watchdog. All 12 lines agree, both exits 0. For every API the returning case printed `False 0 True 1 True 0` after the API name and the raising case printed `True Raised True 1 True 0`. These fields give handler mode, ready count or exception, sufficient deliveries, then readiness after writing, successful read and readiness after draining. C 359–390,700–744,1675–1697. Lib/selectors.py 313–316,397–400,451–454 catches InterruptedError specifically, so the test uses its own exception.

`bash val/a135/compare.sh waits alloc` sets a per-process address-space limit of 512 MiB and requests 100,000,000 events. Both catch MemoryError before the syscall and print `caught` then `reuse []`, exit 0. C 1669–1673 has an explicit NULL check. The runtime's no_memory_as_error wrapper (runtime/include/bella/runtime.hpp 629–640) translates the failed C++ allocation.

The gc, int and class modes separately call gc.is_tracked on [], 1 and select.epoll itself. CPython prints True, False and True respectively. Bella in each case exits 70 with empty stdout and `bella: not implemented: gc.is_tracked (the cycle collector: step 3c)` on stderr. This is the intended remaining stop. The new False answers are for instances only. C 794 and 1349–1353 use PyObject_New for poll and the type allocator for epoll respectively. Neither type spec (2519–2528,2571–2576) sets HAVE_GC. The new comment in gc.cpp describing both as PyObject_New is imprecise.

### Pickling limitation outside this step

```python
import select, pickle
try:
    pickle.dumps(select.poll())
except Exception as e:
    print(type(e).__name__)
```

CPython prints `TypeError`. The compiled program stops at import, no stdout, exit 70 and `bella: not implemented: importing 'pickle' (the standard library: step 3b)`. pickling.py tests all protocols separately from gen.py so the missing module cannot mask native results. CPython gives PicklingError for poll with protocols 0 and 1, TypeError with 2–5 and TypeError for epoll with 0–5. C 2505–2528 and 2548–2576 define no custom reduction or pickle method. C 2616–2621,2707–2711,2748–2757 publishes the poll factory and epoll type, leaving the poll type private. The old poll reduction returns a tuple referring to that private type. The pickle module itself decides whether it can serialize the result. Builtin reductions tested directly in gen.py match, including that tuple vs TypeError distinction. docs/dialect-spec.md lines 60 and 147 put pickle at P2+.

## Findings in order of importance

1. **A135-1, low impact but reproducible.** Missing poll.modify followed by epoll.fromfd below −1 changes the exception class. The controlled preceding failure distinguishes this from varying errno on an isolated call. This was the only native behavioral mismatch found. A narrowly targeted change would set errno at B 222 as C 552 does and rerun repro.py.
2. **Existing coverage boundary.** Pickle import stops before serialization. The public reduction and copy behavior tested here agrees. The named gc stops on other kinds are intentional for this step.
3. **Source note only.** gc.cpp describes both allocation paths as PyObject_New. The epoll path goes through tp_alloc. Both are untracked.

## What I did not get to

I did not inject allocation failures partway through assembling result lists or force a monotonic clock failure. The allocation test covers the event buffer. I checked readiness and interrupt behavior without measuring elapsed time. I did not exercise true multithreaded access, sockets, non-Linux variants or arbitrary ambient errno histories. The full pickle comparison is blocked at import. I read the supplied cases and tests and ran independent compiled probes, without rerunning the repository-wide suites, CI or the original test harness. No tracked changes, git state changes or network use.
