# A196 · B4 conformance review

Independent review of b7aa368 against 3bac08d. The author chose to keep library dispatch and stop at thread creation. I checked that boundary and the standalone semantics introduced to reach it. Pinned interpreter, local machine only. No nightly query under the network constraint.

## Setup and case

I read CLAUDE.md, the HEAD diff (saved as head.diff), decision 1a, the study's argument inventory and increment table, and the worker report. The table's provisional B4 number is 139. This commit uses 140. The lock goes from 306 to 308 modules. It adds queue and _queue and changes concurrent.futures.thread from a shim to compiled Python. No asyncio library rewrite. Private git archives under this directory used existing compiler caches copied into each archive, the worktree venv, and copies of the val wrappers with slots.BASE pointing back to the same machine locks. TMPDIR and mypy cache were local. No changes to the checkout or Git metadata. Source programs beside this report are the reproductions. pair.py runs the pin with -P -s vs the wbuild binary, normally seed 0, and appends status and first stderr line for abnormal runs. Build with BELLA_ORACLE=off. Files ending .ref and .cpp from pair.py contain outputs, not generated code.

seeds.py ran 0..29 twice. seeds.log reads “0 30 81 True” and “8 30 81 True”. All exits 0, empty stderr, identical 81 lines. The eight busy children were alive at the end and terminated and reaped. The host needs usable IPv4 loopback, an available ephemeral binding and the event loop's local facilities. No IPv6 result or preference matters. AF_INET and STREAM constrain both lookups. The reverse query requests numeric host and service. The port checked there is input zero. Only one literal is bound and only serving state and socket count are printed. Neither actual port nor socket iteration order is sampled.

The bytes argument skips the str-to-IDNA host encoding for both direct and submitted getaddrinfo. It still tests submission, the result, and a separate str literal through _ipaddr_info for the server. bridges.txt retains both str calls and compares the lists under a same-thread pool (CPython vs compiled). That does not hold a whole-closure evaluator's codec lookup or non-ASCII conversion. Bytes passed to _ipaddr_info are a separate decode path.

## Reading the matrix

test_asyncio_executor.py expands STARTS and PRECHECK. Both programs wrap threading._start_joinable_thread, after Thread.start has arranged the bootstrap. They read the target, default presence and for workers queue size. This adds output and a frame, and the extra reference argv field selects a marker and AtStart instead of calling the primitive. In these fixtures nothing earlier consults that field, inspects those frames or replaces the inspected queue. The hook cannot check native argument parsing, starts no reference worker, and changes exception unwinding, cleanup and lifetimes after the marker. In particular it restores the transport protocol. The test asserts the exact reference tail separately, including custom shutdown. It compares compiled status 70, exact stderr and the complete printed prefix. A stop before the hook loses start or queued and fails, even with the right words. A stop after the last print but before the primitive with identical words would pass. Prechecks compare the whole tuple including caught class. Changed observable order (e.g. port conversion, seek, argument markers) fails. Swapping silent validations with the same class and no different prints is invisible. The two unwrapped negative rows alone cannot locate a same-name early stop. bridges and pool compare whole successful runs.

## _queue source comparison

I used Modules/_queuemodule.c, Modules/clinic/_queuemodule.c.h and Python/pytime.c in val/cpython-src/tree/Python-3.15.2. The fixed table and signatures in cpython_names.inc are generated with _queue included in the type, module and doc inventories. imports.cpp dispatches to fill_queue. That allocates the Exception subclass and the immutable heap type, retains state in a process-long linked list and exposes only the two names plus module metadata. The C module visits and clears its state and owns a per-module type. C empty_error uses the defining class's module. Queue::take searches for an ancestor in that list. Rebinding the public name should not change the raised class.

* simplequeue_new checks arguments only on the base or an inherited initializer. make_queue checks tp_init_is(object), queue_new checks the type for explicit __new__, and the instance starts at capacity eight.
* put and put_nowait have the clinic shapes (item, block=True, timeout=None) and (item). Both accept item by name. put converts block for truth, even though no wait follows. No timeout conversion there. Getting the call shape right precedes truth conversion. C hands off to a waiting worker if possible. No such worker exists in this increment.
* get(block=True, timeout=None) converts block, then only a blocking explicit non-None timeout, even before returning an available item. get_nowait, empty, qsize and __sizeof__ reject arguments. take steals the oldest queue-owned reference. C clears the slot without dropping that reference. Empty and length are tests of the live item count. The class subscription operation makes a generic alias of the actual class.
* RingBuf_Init/At/Put/Get/resize_ringbuf use eight slots minimum, double on a full put, halve if strictly below one quarter **before** a get. C ignores shrink allocation failure. queue.cpp emulates capacity in cell 1 and inserts at the beginning of a reversed list in cell 0. A put takes a strong reference, a take pops the back. This gives linear movement per put and quadratic work filling a large backlog. Low performance concern, no observed FIFO error. No allocation failure injection.
* C traverse visits logical items in FIFO order and the type. Fini detaches and zeroes the ring before dropping references from get_idx forward, then dealloc clears weakrefs. Bella traverses via an extra list, relying on reversed list destruction and generic instance teardown. This is a material difference in representation for collection and weakref order.

sweep.py varies 0..4 positional arguments and all subsets of item/block/timeout/unknown for the constructor and seven methods. All 640 rows agree, including 615 TypeErrors. Another 24 block/timeout and error-order probes agree, including raising __bool__. The first 667 lines match, ending “10000 True”. Every item and intermediate size was asserted. Of 258 growth/shrink samples all qsize and __sizeof__ entries agree (136, 200, 328, 584, 1096, 2120 and back). sys.getsizeof is always 16 higher on the pin, e.g. 152 vs 136 at zero. D-66 allows this size difference.

api.py agrees through line 52. Both have module keys Empty, SimpleQueue, __doc__, __loader__, __name__, __package__, __spec__, same module doc and empty package. Empty is _queue.Empty, qualname Empty, base Exception, doc “Exception raised by Queue.get(block=0)/get_nowait().”. The queue is _queue.SimpleQueue, qualname SimpleQueue, base object, flags 22272, basic/item sizes 72/0 and weak/dict offsets 64/0. Mutation raises TypeError. Constructors with positional/keyword extras fail with TypeError on the base, plain and slotted subclasses. A custom initializer can take either. Explicit __new__, wrong receivers, signatures and aliases agree, including multi-argument subscription and __class_getitem__ arity and keyword errors.

Two existing limits encountered in independent probes, low relevance for B4. api.py asks for gc.is_tracked after the descriptor rows. The pin prints “True True True”. Bella stops 70 with “bella: not implemented: gc.is_tracked (the cycle collector: step 3c)”. api2.py omits that call so the later probes run. pick.py prints TypeError for dumps on the pin. Bella stops 70 with “bella: not implemented: importing 'pickle' (the standard library: step 3b)”. The dialect schedules pickle for P2+ and reduction methods for P1.

## Boundary and registrations from source

The pinned thread.py defaults to min(32, (os.process_cpu_count() or 1) + 4), rejects <= 0 before preparing context, and checks initializer callability in WorkerContext.prepare. Prefix truth comes after queue and lock setup. initargs are stored until worker initialization. Unexpected context keywords fail binding prepare_context. A cold constructor has no executor weakref callback. Only _adjust_thread_count after a failed idle take creates the weakref used in the worker arguments. Its callback enqueues None. submit checks broken, local shutdown and global shutdown under both locks before creating a Future, resolving the task and queuing _WorkItem. Thread membership and the _threads_queues entry come after start. start_joinable_thread at runtime/prelude/_thread.py:638–649 unpacks, truth-tests daemon and checks function and handle before the named refusal. No native argument validation is reached by the instrumented reference.

The import registers _python_exit with threading, not directly with atexit. It sets global _shutdown under lock, snapshots _threads_queues, puts None on each queue, then joins each thread. The two os.register_at_fork calls take the global lock before fork, reinitialize in the child, release in the parent and clear the child map. runtime/prelude/posix.py records these. The runtime calls threading._shutdown before ordinary exit hooks in runtime/src/call.cpp. D-07 gives latitude for finalizer order at shutdown, not for skipping this registration.

## Thirty additional rows

extra.py and all4.py use one process per row and a reference-only exception at _start_joinable_thread. Run with row number, adding ref on the pin. The comparison replaces only “boundary” with the exact exit 70 and stderr at the worker or shutdown start, leaving all prior output intact. I independently counted 66 and 68 in the checked-in matrix. In my rows 14 reached the expected stop and 13 complete runs matched, with three differences. p4.log and extra.NUMBER.{ref,cpp} retain each comparison.

| Rows | Probe | Observed agreement |
|---|---|---|
| 0–3 | to_thread with forwarded func keyword, missing positional fn, lazy await after shutdown and splats | worker, TypeError, RuntimeError, worker |
| 4–9 | getaddrinfo and getnameinfo with malformed values, positional and keyword binding | worker, TypeError, worker, worker, TypeError, worker |
| 10–16 | connection, server, datagram, open_connection with localhost and conversion/validation hooks | 10,15,16 convert then worker. 12 ValueError before int. 13 int then LookupError. 14 TypeError on bare bytes server argument. 11 differs |
| 17–20 | sock_sendfile fallback with a readinto property and four counts | seek before lookup and worker for 17,19. 18 lookup raises RuntimeError. 20 ValueError before seek |
| 21–24 | shutdown_default_executor with arbitrary timeout, negative timeout, reinstalled pool after shutdown, excess arguments | return with shutdown flag true, two _do_shutdown starts with flag true, TypeError |
| 25–29 | prebound loopback server and more connection calls | 25 bound 1 False and returned False. 27 service name takes worker. 28 ValueError. 26,29 differ |

**Resolver finding, high impact for bytes hosts.** In Lib/asyncio/base_events.py _ipaddr_info calls host.decode('idna') after numeric port conversion and before checking for percent or calling inet_pton. This is separate from the socket accelerator's ASCII path. With a service name conversion fails first, skips the decode and reaches the thread boundary. The failing rows return status 0 because the probe catches the exception. They fail the required boundary or validation class.

| extra.py | Reference after row label | HEAD after row label |
|---|---|---|
| 11, remote b'localhost' and int-convertible port | int / start _worker False / boundary | int / caught LookupError |
| 26, invalid byte ff | caught UnicodeDecodeError | caught LookupError |
| 29, literal remote and b'localhost' local | start _worker False / boundary | caught LookupError |

The matrix should retain a bytes shortcut row alongside the existing str and direct getaddrinfo probes. The proper dependency is the scheduled IDNA implementation. Forcing all byte hosts to a resolver would change numeric shortcut and error behavior.

## Additional type and lifetime evidence

api2.py matches all 80 lines. type(q) is SimpleQueue and weakref.ref(q)() is q. Neither __weakref__ nor writing an arbitrary base attribute succeeds (AttributeError). Both base and child report TypeError for copy, deepcopy, __reduce__ and __reduce_ex__(0..5). A child with slots named items and capacity prints “42 17 3”, so the native storage did not clobber either. Rebinding _queue.Empty still gives Empty. Truth conversion followed by index conversion can each enqueue during get, giving “truth / index / 10 12”. Negative blocking timeout on an occupied queue gives ValueError and leaves the item, which a nonblocking get with the same timeout takes.

child.py shows matching flags for base/plain child/slotted child 22272/22036/22016, all sizes 72/0 and weak offset 64. Dict offsets 0/-1/0. Redeclaring the weakref slot raises TypeError. The alias constructs the right subclass. The dying subclass itself can re-enter before clear, with “dying 1 / 6 7” on both. Only D-66 sizes differ (152/168/152 vs 136/136/136).

state.py removes _queue from sys.modules, lets it go and collects twice. The pin prints “token / dead [True, True, True, True] / fresh False”. Bella prints “dead [False, False, False, False]”, exits 70 on reimport with “bella: not implemented: a second module object of the built-in module '_queue' (a compiled program's built-in module is one object: import-system customisation, E-04)”. D-19 covers the built-in module and its classes, E-04 the second object. This is the older import boundary. exit_token.py separately checks ordinary exit without altering sys.modules.

The separate HEAD~1 build in bench/ produces exactly the same three caught LookupErrors, exit 0, empty stderr (extra.11.old, extra.26.old, extra.29.old). This gap predates B4. The study's section 3 already calls out the missing codec on this path.

## Findings introduced with B4

### 1. Untimed SimpleQueue waits incorrectly stop, high

Run wait.py forever. SIGALRM's handler only puts 17. There is one thread. CPython prints

    waiting forever
    result 17
    1 0

The binary prints

    waiting forever

and exits 70 with

    bella: not implemented: _queue.SimpleQueue.get on an empty queue (the threads milestone, [P2+])

wait.py lock uses the handler to release the lock instead. Both print “waiting lock / result True / 1 0”. _DEADLOCK is used for an RLock restoration corner, not ordinary acquisition. _thread._wait explicitly waits for a signal and retries an untimed lock acquisition. The C queue loops after Py_PARK_INTR and Py_MakePendingCalls. queue.cpp:get throws immediately in the untimed branch. No thread is requested. Implement a signal-interruptible untimed wait with a queue recheck and propagate handler exceptions. The existing test_uninstrumented_stops wait row positively requires this wrong refusal. Replace that assumption with a bounded signal-driven comparison. Keep the actual thread stop.

wait.py times matches all 30 lines. Both get(timeout=t) and get(True,t) give Empty at zero, a tiny positive and 0.05, with both positive lower-bound checks True. Negative one and minus one nanosecond give ValueError. A negative fraction of one nanosecond gives Empty. Huge integer and infinity give OverflowError, NaN ValueError, text and object TypeError. The pin's _PyTime_FromSecondsObject checks index first, else converts to float and rounds up after scaling to nanoseconds, then checks negativity. The mixed index/float probe logs only index, the float-only one logs float. The explicit timeout branch in queue.cpp uses a saturated monotonic deadline and handles EINTR. With the counting alarm both give “Empty True / 1 0”, with a put both give “result 17 / 1 0”, with the timer raising SIGINT using the default interrupt handler both give “KeyboardInterrupt False / 1 0”. The boolean in the last row says the deadline was not reached.

### 2. Queue weakref callback precedes item destruction, high

life.py fifo fills 16, removes 11, wraps and grows by adding 14. Before deletion both show 0..10 finalized and size 19. On ordinary del q the reference gives 0..29 then 'weak'. Compiled gives 0..10, 'weak', 11..29. All elements die in FIFO order but the callback crosses the entire live batch. gc.collect makes no further change. This is acyclic and before exit, outside D-07 and the cycle deviation.

Smaller reproductions life.py dropget and dropput try to reach the dying queue from its first item's __del__ via weakref. CPython prints “during [True] / del [True, 'weak'] True”. Bella prints “during ['weak', True] / del ['weak', True] True”. The reference already returns None during teardown on both, so neither method can actually be invoked through it. Holding the queue strongly creates the cycle tested separately below. The visible difference is when the callback fires. Modules/_queuemodule.c simplequeue_dealloc calls simplequeue_clear before FT_CLEAR_WEAKREFS. runtime/src/queue.cpp:127 sets the intended order. Line 128 calls note_prelude_class, whose default in runtime/src/call.cpp:2734–2760 puts __weakref__ first and calls set_release again. Apply the queue-specific order after that setup and test the combined event sequence.

Other life.py modes agree. owned prints “[] True / [] True True / ['item'] True”, showing retention by put, identity after transfer to the caller, and prompt destruction after dropping the result. getget discards that result and its destructor takes the next item, giving “['inside', 1, 32] 0”. getput gives “['inside', 1, 2] 2”. The cyclic forms both have “del [] False”, then “gc ['weak', 'inside', 2, 'X'] True” for get (the item takes itself) or “gc ['weak', 'inside', 2, 3] True” for put. These finalizers run on the intact queue before cyclic clearing. An exploratory CPython print of the object in cycleget produced a default repr. I changed the probe to emit the class name before the differential runs. No such repr is used for comparison.

### 3. Mutable Empty class keeps user finalizers from running at exit, high

finalize.py uses os.write captured by default argument to avoid Python stream shutdown or buffering. With argument class it assigns a user token to _queue.Empty.custom. CPython prints “ready / class”, compiled “ready”. With both it also enqueues another token. CPython prints “ready / item / class”, compiled only “ready”. With item alone both print “ready / item”, module alone “ready / module”, list control “ready / item”, explicit deletion “item / ready”. All return 0. The independent exit_token.py has “ready / final module / final item / final class” vs “ready / final module”. This loses finalizers, beyond D-07's ordering freedom. D-19 covers the built-in objects themselves. Its note explicitly distinguishes user objects held by module state. queue.cpp fill_queue keeps a strong Ref to the mutable exception in a permanent State with no corresponding module clear/free. The holding path can also keep globals alive through the user's class and methods. Ensure shutdown releases the program-owned state, with a regression checking which finalizers run without fixing their relative order.

## Python queues and executor results

high.py sweep matched 1,225 lines, including both identity checks True. The three bounded queues vary occupancy 0..2, running/graceful/immediate shutdown, method, positional errors, blocking flag, timeout (including invalid, negative, zero and short positive), task accounting and repeated shutdown. Both traces include 15 Empty, 15 Full, 210 ShutDown, 753 TypeError, 39 ValueError. Input 3,1,2 returns 3,1,2 FIFO, 2,1,3 LIFO, 1,2,3 priority. Graceful shutdown allows draining. Immediate shutdown removes the remaining queued work and adjusts unfinished_tasks, leaving a taken item outstanding until task_done.

**There is no named stop on an ordinary full put, empty get or unfinished join** for any of the three. Condition.wait releases the mutex and acquires the waiter lock, which uses _thread._wait. With no wakeup the untimed path keeps waiting. block.py (class then method) bounds all nine with a raising alarm. Each prints the method, “interrupted”, “caught” on both. high.py (method then class) uses an alarm to put, take or mark done instead. Each get returns 9, put and join return None on both. The distinction from native SimpleQueue is observable on a single thread.

pool.py cold matches all 60 lines. It crosses None, zero, negative, booleans, positive fraction, NaN, str, raising comparison and positive integer with initializer None, noncallable and callable, then checks prefix, initargs, positional excess, duplicate argument and unknown context keywords. The raising comparison runs first even with a bad initializer. The bad prefix is only converted with valid initialization. All four combinations of wait and cancel_futures leave a shut-down pool with one None in the queue, reject submit with RuntimeError and accept repeated shutdown. The context manager switches False to True on exit. Empty map returns [], invalid buffersizes give ValueError, ValueError, TypeError. A cold pool dies without a sentinel (“cold True 0”). For collected, the probe replaces Thread.start with a recorder retaining the worker weakref, simulating a registered worker without creating one. Losing the executor then gives “True 2 True True” on both (weakref dead, queued work with original future then sentinel). This tests the real callback separately from the real stop.

pool.py submit and map with ref appended on the pin stop the reference by SystemExit at the primitive wrapper, status 0. Both sides print, respectively,

    _worker True 1 0 0 _WorkItem Future False (42,) {'b': 1}
    _worker True 1 0 0 _WorkItem Future False (42,) {}

The worker sees the same queue, one item, zero idle permits, zero registered threads and a pending future. Compiled then exits 70 with this exact first and only stderr line, also the required start in the successful negative matrix rows.

    bella: not implemented: creating a thread (the threads milestone, [P2+])

hooks.py wraps registrations before import, without constructing a pool. Eight lines agree. The first fork triple belongs to logging. Then “register _python_exit”, lock acquire/_at_fork_reinit/release and child clear, “imported False / enter _python_exit False / leave True 0 / atexit True”. There is nothing to wake or join. No fork was performed. test_futures_import and test_manifest_sweep keep both old import refusals, exact exit 70 and stderr

    bella: not implemented: importing 'concurrent.futures.process' (the standard library: step 3b)
    bella: not implemented: importing 'concurrent.futures.interpreter' (the standard library: step 3b)

## Startup cost

Private builds of imp.py and run.py, untyped, oracle off, seed 0. Bytes from stat, Ir from Callgrind through process exit, one complete run per cell, all four exit 0. No module printing in those binaries. These are counts from these runs, no speed claim.

| Program | Parent bytes | HEAD bytes | Parent Ir | HEAD Ir | Change in Ir |
|---|---:|---:|---:|---:|---:|
| import asyncio | 91,697,824 | 92,131,816 | 220,289,889 | 220,204,435 | −85,454 |
| asyncio.run(nothing()) | 91,702,576 | 92,136,576 | 222,873,794 | 222,926,016 | +52,222 |

Both binaries grow about 434 kB. Instruction differences are under 0.04%. mod.py records sorted sys.modules at import, after run and after forcing ThreadPoolExecutor. See mod.ref, mod.old, bench/mod.new and modules.log. In the first two snapshots both compiled versions have the same 139 names, all among CPython's 148. Reference-only names are _sitebuiltins, _ssl, base64, binascii, fcntl, marshal, site, ssl, zipimport. Both load concurrent.futures and concurrent.futures._base immediately. Only on the force do the pin and HEAD add exactly _queue, concurrent.futures.thread and queue, giving 151 and 142. Parent mod.py instead exits 70 at the force with “bella: not implemented: importing 'concurrent.futures.thread' (the standard library: step 3b)”.

Measurement correction. An exit probe originally named token.py shadowed the standard library token while compiling the first HEAD cost programs and first parent extra probe. I renamed it exit_token.py, isolated these builds in bench/ and used only the successful reruns (redo.log, bench/extra.*.old). The discarded HEAD imp/run/mod attempts each exited 1, first stderr “Traceback (most recent call last):”. The contaminated parent rows each exited 70, “bella: not implemented: importing '_queue' (the standard library: step 3b)”. The successful parent cost and HEAD extra builds preceded that filename. The isolated finalizer check uses finalize.py.

## Checks and verdict

* .venv/bin/python val/wtest.py pipeline/tests/test_{asyncio_executor,futures_import,manifest_sweep,asyncio_runner,shims}.py — 29 passed, [100%], exit 0 (tests). This includes the 66 + 68 matrix, two whole-run positives and two uninstrumented refusals. The green result includes the incorrect empty wait assumption.
* .venv/bin/python val/wcase.py separately on C-7-127_, C-7-131_, C-7-132_, C-7-133_, C-7-134_, C-7-135_, C-7-137_, C-7-140_, C-9-30_ — each “1/1 passed”, exit 0 (cases.log). Disk checks stayed above 60 GB.
* C-7-140_ through conformance/harness.py check with pipeline/l1/run.py and pipeline/l2/run.py — “1/1 passed” each. Additional --modules closure runs both exit 0, byte-identical to case.out. verify --filter C-7-140_ — “verify: 2/2 expectations reproduced by CPython 3.15.2”.
* Python 3.15.2, -m mypy --cache-dir=/dev/null --no-incremental --strict on C-7-140 — “Success: no issues found in 1 source file”. -m tools.bella_lint on the case exit 0. tools/cpython_names.py --check — “cpython_names: 13297 names agree with CPython 3.15.2”. g++ -std=c++23 -fsyntax-only -Iruntime/include -Iruntime/vendor/mimalloc/include on runtime/src/queue.cpp and imports.cpp — both exit 0 (static.log).
* Repeated five more times per leg (repeats.log) — finalize class and both, life dropget and fifo, wait forever, lock, put and interrupt each reproduced 5/5. No debugger. No external traffic. No tracked changes, no commits. Private archives, executables, emitted mains, caches and raw profiles removed. Scripts, comparisons and summary logs remain here.
* I did not run the nightly query, full suites, corpus, target builds, allocation-failure injection, real worker startup, fork or off-machine DNS. No unbounded deadlock was left running. Timers bounded the waits. The weakref returned None during acyclic clear, so actual re-entry through that route was impossible on the pin. The cycle and discarded-return probes exercise live re-entry.

**Verdict — hold.** Keep the library dispatch and worker boundary. Fix the untimed signal path and its negative test, preserve FIFO release before the weakref callback, and release user state retained through Empty at interpreter shutdown. Record the older IDNA dependency with the three connection rows. The thread interception and successful same-thread paths tested here otherwise meet decision 1a.
