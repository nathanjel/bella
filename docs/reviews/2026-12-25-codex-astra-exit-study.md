# What a Bella process can omit at exit

Worker 68, tree `1f5a69f`, CPython 3.15.2, Valgrind 3.28.1. A study by a codex session; the runtime is unchanged by it. Its probes are kept as rows of `pipeline/tests/test_exit_steps.py` (`pipeline/tests/exit_steps/`); its tables, the allocator trial it withdrew and its scripts (`val/w68/`) stay with the session. The control that made the allocator complain is RL-1446 of the review log, fixed the same day.

Worktree at 1f5a69f1f7f056cca2887f1368cf367900c0859f. The contract is dialect-spec sections 2, 8 and 9. D-07 fixes the set of finalised objects, single-underscore ordering at a module wipe and a lower bound on what each finaliser can still find. D-04 allows differences in cycle timing, order, counts and saved garbage. D-19 covers immortal runtime modules and code, D-36 a particular difference in order for values stored on C modules. None permits deleting an observable finaliser. Even a Bella-specific count must stay unchanged when testing a shortcut against Bella.

**Keep all four collections and the allocator scan.** The six exit intervals total 112.084 M of 1,066.077 M instructions (10.51%). Python-object collection accounts for 85.062 M of exit (75.89%). G2 alone costs 61.631 M. CPython has 126.625 M of exit and 106.423 M in its four collections. Both systems do their largest collection after removing modules. Bella spends 10.396 M more there and 13.809 M less on G1. On Markdown alone, Bella's G2 has 1.654 M self instructions in trial_deletion, 1.044 M in deduce_unreachable and 0.987 M in visit. CPython's G2 has 1.497 M self in _PyObject_Free, 1.150 M in visit_decref and 0.895 M in dict_traverse.

The rejected trial removed the final native page scan. Its cost was 4.710 M instructions. Measured exits fell 4.757 M to 107.327 M and whole processes fell 4.670 M to 1,061.408 M (0.44%). The differences outside that symbol include variation across single samples. The checking build stopped on a separate control where the skip suppressed stderr. No saving is claimed for the delivered tree.

## Measurements in millions of user instructions

Cells rounded individually. A 0.000 can be nonzero. Exact counts and separate steps are in off.csv (baseline), on.csv (rejected trial) and cp.csv. Trial rows are for measurement only.

### Full process and exit

| Step | Empty | Slugs | Check | Sales | TOML | Tokens | Markdown |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Bella whole | 28.168 | 103.846 | 213.810 | 131.258 | 201.357 | 136.425 | 279.380 |
| Bella exit | 3.288 | 14.091 | 17.782 | 16.007 | 24.434 | 15.715 | 24.054 |
| CPython whole | 38.340 | 94.369 | 232.900 | 129.712 | 414.397 | 153.178 | 384.377 |
| CPython exit | 9.523 | 16.195 | 20.689 | 20.230 | 24.583 | 19.397 | 25.532 |
| Trial whole | 27.916 | 103.201 | 212.864 | 130.577 | 200.529 | 135.607 | 278.630 |
| Trial exit | 3.040 | 13.445 | 16.917 | 15.277 | 23.627 | 14.914 | 23.148 |
| Whole saved | 0.252 | 0.645 | 0.947 | 0.681 | 0.829 | 0.818 | 0.750 |
| Exit saved | 0.248 | 0.647 | 0.866 | 0.730 | 0.807 | 0.801 | 0.906 |

### Bella at the original head

| Step | Empty | Slugs | Check | Sales | TOML | Tokens | Markdown |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Script flush | 0.009 | 0.032 | 0.028 | 0.030 | 0.031 | 0.032 | 0.032 |
| Report, main release, threading | 0.001 | 0.005 | 0.005 | 0.024 | 0.005 | 0.005 | 0.005 |
| Pending calls and atexit | 0.001 | 0.001 | 0.001 | 0.001 | 0.001 | 0.001 | 0.001 |
| First flush pair | 0.015 | 0.014 | 0.014 | 0.014 | 0.014 | 0.014 | 0.014 |
| Signals and owner set | 0.005 | 0.010 | 0.011 | 0.012 | 0.012 | 0.014 | 0.012 |
| G1 | 0.108 | 2.051 | 1.799 | 2.128 | 4.031 | 1.444 | 2.543 |
| Removal and restore | 0.104 | 0.165 | 0.190 | 0.199 | 0.207 | 0.207 | 0.243 |
| G2 | 0.201 | 7.037 | 10.450 | 5.409 | 14.577 | 8.715 | 15.443 |
| Warnings and wipe | 0.482 | 0.726 | 0.772 | 0.929 | 0.795 | 0.813 | 0.806 |
| G3 | 0.348 | 0.712 | 0.792 | 2.531 | 0.819 | 0.761 | 0.835 |
| Second flush pair | 0.001 | 0.001 | 0.001 | 0.001 | 0.001 | 0.001 | 0.001 |
| Release state | 0.006 | 0.012 | 0.012 | 0.030 | 0.013 | 0.015 | 0.013 |
| G4 | 0.307 | 0.310 | 0.323 | 1.389 | 0.324 | 0.316 | 0.324 |
| Lists to libc exit | 0.128 | 0.147 | 0.147 | 0.144 | 0.146 | 0.155 | 0.157 |
| Code destructors | 0.510 | 0.856 | 0.910 | 0.958 | 1.041 | 0.918 | 0.968 |
| Intern table | 0.384 | 0.726 | 0.831 | 0.755 | 0.858 | 0.762 | 1.012 |
| Other handlers | 0.428 | 0.636 | 0.655 | 0.708 | 0.749 | 0.767 | 0.721 |
| Allocator page scan | 0.247 | 0.644 | 0.836 | 0.739 | 0.804 | 0.769 | 0.918 |
| Rest through termination | 0.006 | 0.006 | 0.006 | 0.006 | 0.006 | 0.006 | 0.006 |

### Bella steps exceeding 1% of exit on at least one target

The range uses the six individual exit denominators. The combined column uses their sum. Each witness names a standalone probe or a native cause discussed below.

| Step | Range | Combined | What a skip must preserve |
| --- | ---: | ---: | --- |
| G1 | 9.19–16.50% | 12.49% | Callback dispatch, intact globals, counts and scheduling. See early and hash_creates. |
| Removal and restore | 0.85–1.32% | 1.08% | Arbitrary key operations, lost roots, module and weakref state and what later code can import. See new_del and namespace. |
| G2 | 33.79–64.20% | 54.99% | Collection after removal before the surviving globals go, weak liveness, saved garbage and warnings. See wipe_hash, namespace and garbage_repr. |
| Warnings and wipe | 3.25–5.81% | 4.32% | Warning hooks, repr, stores, releases, rebinding, underscore priority and availability of globals. See garbage_repr, wipe_hash and underscore. |
| G3 | 3.35–15.81% | 5.75% | Work exposed by the wipe, effects on the last flush. See wiped and late_flush. |
| G4 | 1.33–8.68% | 2.66% | Work exposed by releasing interpreter roots and observations after GC. See registry and post_gc. |
| Lists to libc exit | 0.60–1.04% | 0.80% | Late releases, stream writes, signal status and the native stack switch. See garbage and post_gc. |
| Code destructors | 4.03–6.07% | 5.04% | Reference releases including any associated weakrefs, plus native heap state. See native/weak_code.py. |
| Intern table | 3.51–5.15% | 4.41% | Heap state seen by later destructors and diagnostics. No direct Python action found in freeing the string storage. |
| Other handlers | 3.00–4.88% | 3.78% | C++ reference pools, library and libc termination actions. No general certificate that they only free private memory. |
| Allocator page scan | 3.29–4.89% | 4.20% | Diagnostics and any deferred hook. See native/weak_code.py and the negative control in check.cpp. |

Most of the lists-to-libc interval is native stack work. In order from Empty through Markdown, the inclusive pthread_getattr_np counts are 114710, 131630, 131319, 127847, 129761, 138444 and 140722. That leaves 13560–16655 instructions per program for all the other operations in this interval. On the six, the query is 799723 of 895266. In runtime/src/core.cpp on_main_stack, after swapcontext returns, measure_native_stack restores the watch on the process stack before unmapping the program stack. Static destructors still use decref and its stack thresholds in object.hpp. The remaining releases would need valid marks for the original stack or proof that no path consults them. The program-stack marks describe a region about to be unmapped. Caching the bounds from entry would require establishing that the bounds and the success of the later query cannot change, including under resource limits. No such invariant is established here. When the alternate stack is unused, the runtime already avoids that second query.

### CPython 3.15.2

| Step | Empty | Slugs | Check | Sales | TOML | Tokens | Markdown |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Pre-finalisation | 0.001 | 0.001 | 0.001 | 0.006 | 0.001 | 0.001 | 0.001 |
| First flush | 0.003 | 0.003 | 0.003 | 0.003 | 0.003 | 0.003 | 0.003 |
| Signal shutdown | 0.002 | 0.002 | 0.002 | 0.002 | 0.002 | 0.002 | 0.002 |
| G1 | 2.047 | 3.505 | 4.578 | 4.021 | 5.721 | 4.036 | 5.944 |
| External imports | 0.064 | 0.076 | 0.066 | 0.072 | 0.072 | 0.075 | 0.089 |
| Removal and restore | 0.051 | 0.085 | 0.088 | 0.093 | 0.098 | 0.094 | 0.107 |
| G2 | 2.507 | 6.643 | 8.485 | 5.667 | 11.236 | 7.449 | 11.755 |
| Warnings and wipe | 0.555 | 0.570 | 0.577 | 0.988 | 0.583 | 0.574 | 0.587 |
| G3 | 1.606 | 1.805 | 2.218 | 2.891 | 2.228 | 2.093 | 2.253 |
| Through second flush | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 |
| Remaining imports and state | 0.031 | 0.033 | 0.041 | 0.044 | 0.042 | 0.041 | 0.041 |
| G4 | 1.022 | 1.196 | 2.158 | 4.283 | 2.158 | 1.921 | 2.179 |
| Interpreter teardown | 1.622 | 2.263 | 2.461 | 2.148 | 2.426 | 2.116 | 2.559 |
| Main return | 0.001 | 0.002 | 0.001 | 0.001 | 0.001 | 0.001 | 0.001 |
| Native | 0.010 | 0.010 | 0.010 | 0.010 | 0.010 | 0.992 | 0.010 |

## Where the measurements start and stop

Valgrind 3.28.1 Callgrind Ir, seed 0, the runner's environment and target argv, cwd targets, CPython 3.15.2 -P -s. Empty is bench/nothing.py. Use the runner's bytecode policy (no writes). One sample per build and input. External streams and status checked against targets/expected, empty against silence and status 0. No wall time or kernel cost inferred. See measure.py, tables.py, raw/ and each system's csv. Whole includes startup. Exit ends at process termination. The function CSVs give each interval's closing event, exclusive Ir, incoming inclusive Ir and call counts. Inclusive columns overlap, and a span open across a boundary can have zero new calls. Only self rows add. The reader asserts their sum against each summary, and the step sum against exit.

Bella starts at flush_io after main_body, including any report of SystemExit, but excluding raising it and unwinding to run_program. CPython starts at _Py_Finalize, after its script flush and any report, so these are interpreter-specific boundaries. Counts on either side of short inlined steps include the adjacent instructions. Bella uses entry dumps. For a span containing two operations the incoming edge to the first is charged to that function and the balance to the following operation (notably run_collection followed by module removal). CPython uses dumps at _Py_Finalize, gc_collect_main, finalize_modules, flush_std_files, finalize_interp_clear and exit. Split off the first flush by its incoming edge. The second includes the return from finalize_modules and _PyEval_Fini. Shutdown collection intervals end at return or the next named operation. See the trigger column for exact boundaries. These intervals do not measure bytecode imports. The larger CPython native interval on Tokens includes 981,440 instructions in OPENSSL_cleanup called by __run_exit_handlers. That belongs to the reference process and gives no reason to bypass a library’s exit handlers.

## Order and effects

1. **Script end.** The generated main reaches bella::run_main through on_main_stack and run_program (runtime/src/call.cpp 4806ff). Normal return and the PyError branch call flush_io, stderr then stdout, even on a closed replacement, ignoring Python errors. The latter reports the exception. sys.exit raises SystemExit. exit_status reads code (None gives zero, integer converted to C int, otherwise print and return 1). An unhandled exception normally gives 1. __file__ goes and main's extra reference goes. A pending signal can replace status on the ordinary path. CPython has its corresponding script and exception machinery in Python/pythonrun.c and Modules/main.c. A refusal is separate, with Bella's status 70. Python-level cleanup is not promised on _Exit or a fatal signal.
2. **Before finalisation.** call.cpp 5330ff and runtime/prelude/atexit.py mirror Python/pylifecycle.c make_pre_finalization_calls. Invoke threading._shutdown if present, finish pending calls, then invoke a copy of the atexit list newest first. Releasing the registrations can leave another round. The threading shim cannot start a real worker, but its attribute can run code. weakref.finalize arranges its own atexit work even for a still-live referent. Handlers see sys.is_finalizing() false, can read flags, GC state and files, change streams, allocate and resurrect objects. CPython also deals with threads, subinterpreters and interpreter guards. No thread-count argument removes the Python calls.
3. **Streams and signals.** Set finalising, flush stdout then stderr if open. Even looking up closed or flush can call code. Failure here or on the later pair makes status 120 (CPython _Py_Finalize returns -1 to its caller). Remove signal handlers, which may themselves be the last references to objects. A handled signal reverts to default while ignored signals remain ignored. CPython _Py_Finalize 2461–2484. Probe flush distinguishes failure here from the ignored script flush. An exception in __del__ is unraisable and can invoke sys.unraisablehook without replacing the requested status. An unhandled KeyboardInterrupt takes the final signal route after flushing.
4. **G1.** With modules intact and only if enabled, run_collection with start/stop callbacks. CPython Python/gc.c PyGC_Collect 1794, manual full generation, preserving the raised exception. Earliest chance to collect cycles left by the driver or by handlers while imports, sys.argv and streams still exist. Disabled GC skips only G1. Bella builds the set of runtime-owned modules before G1 to keep ownership separate when wiping.
5. **Module removal.** call.cpp finalize_at_exit 4509ff, Python/pylifecycle.c finalize_modules 1893ff. External import state, builtins._ and special sys names are reset, original streams restored. In sys.modules order record weak handles and set each module entry to None. Even the keys may hash or compare using Python code. A release can mutate which modules come next. Empty the mapping, restore builtins. CPython module_dealloc (Objects/moduleobject.c 1140) untracks and clears weakrefs, frees module state and drops the dict and name. Bella keeps its own modules, tracks others by serial, and makes a basic weak reference when _weakref is present. The weak list itself affects weakref counts.
6. **G2.** Reclaim unrooted module namespaces, functions, types and other cycles before wiping surviving dictionaries. A finaliser can still see globals intact and sys.modules empty. Next dump_gc_shutdown_stats may invoke the warnings machinery and, under DEBUG_UNCOLLECTABLE, repr on gc.garbage. DEBUG_SAVEALL can retain arbitrary otherwise dead objects, independently of any __del__. A warning filter, hook or formatting method can allocate more cleanup work.
7. **Wipe.** Process surviving modules in reverse import order. Objects/moduleobject.c _PyModule_ClearDict and Bella clear_module_dict use two passes, single underscores first, leaving __builtins__ alone. A str subclass key may execute Python at a store. A release may run a finaliser or callback, mutate the namespace or resurrect its owner. Drop weak handles, clear sys and builtins last. CPython releases import caches including C module copies. Bella makes separate program views of runtime namespaces and restores original import-system values and class attributes, preserving the runtime's private builtins. Removing a wipe can leave a root to a cycle or file live through every later collection.
8. **G3.** Collect cycles that survived until wiping sys, builtins and other modules. This can install new standard streams. Flush the pair again, even though sys usually holds None. CPython has a disabled #if 0 collection *after* this flush. It does not contribute a fifth GC. Trace allocation, core import, fault and hash state are then finalised there.
9. **State and G4.** CPython finalize_interp_clear and Python/pystate.c interpreter_clear clear thread state, config, codecs, copies, fork handlers and late atexit registrations, then collect at line 900. Bella releases the context, codec registry, at-fork handlers, late uncalled registrations, csv dialects and struct cache before G4. This is the last opportunity for cycles held by those roots. Only afterward do GC lists, warnings and final sys entries go. A cycle made unreachable only then gets no further guaranteed collection. An acyclic observer can still run and see prior collections. CPython clears the remaining interpreter and type state, deletes the interpreter, accounts allocations, runs low-level exit callbacks and finalises runtime state.
10. **Native return.** Bella flushes its original streams, resolves SIGINT, unwinds automatic C++ objects and leaves the main stack. libc exit runs registered destructors. Code records own vectors, a code object reference and an initial doc reference. Native tables and static Ref pools release real references. Blanket _Exit would also bypass libc flushing, dynamic-library finishers and all such decrefs. The interned string table owns Str objects and string storage. Its direct destruction is memory-only, but leaving its allocations live across other handlers changes memory availability, and a header-level ownership change needs independent treatment. Do not equate destructing all globals with deleting only allocator-free pages.

### Inside the collectors

Python/gc.c gc_collect_main 1429ff starts with a reentrancy guard. A full oldest-generation collection merges generations, deduces unreachable objects, deals with legacy finalisers and callback weakrefs, runs finalisers, recomputes reachability for resurrection, clears residual weakrefs and collects or saves the remainder. The last three calls use _PyGC_CollectNoFail (1818) with shutdown reason, independent of enabled and without Python GC callbacks. The four calls are separate because each preceding release can cut the last outside edge.

Bella's gc.cpp run_collection and object.hpp collect_cycles_held 4718ff use full trial deletion starting with buffered positive-count candidates. Free tombstones, reset scheduling, subtract internal edges, restore reachable nodes, then clear weakrefs with callbacks and invoke eligible callbacks, finalise once, check resurrection, clear remaining weakrefs, clear and decref or save. The callback-less reference still resolves during finalisation. All four update statistics and alive_after. Only run_collection times the walk and dispatches GC callbacks. DEBUG_STATS on this path and DEBUG_COLLECTABLE with unreachable objects can stop by name. Losing a stop is observable too. A later automatic or explicit collection can see different candidates, scheduling, weakref state and finaliser order.

### External resources

runtime/src/io.cpp 173ff calls close through Python dispatch on an open stream. Text encoding, buffered writes and FileIO's descriptor close (1269) may warn, fail or invoke Python. Zero pending bytes is insufficient. A pending write may follow atexit output. A finaliser writing to a closed stream can trigger unraisable handling. Directory iterators have prelude/posix.py ScandirIterator.__del__ calling p_closedir in src/posix.cpp (including rewind for a duplicated descriptor). The tokenizer's FILE cleanup is private. gen_finalize and gen_die in generator.cpp cover suspended generators including delegated close, finally, context exit, a new exception or resurrection. No running coroutine or daemon thread is required. Prelude deallocation helpers marked __bella_dealloc__ (memoryview, _struct, _sre, _decimal, _contextvars, _tokenize and zlib) run on release outside the GC finaliser pass. They can free native handles, release exported buffers or release more references. No independent C++ temporary-name or lock-file remover was found. Name removal by a Python cleanup callback is observable even when the kernel would close the descriptor.

## Can a count certify the rest of the exit?

An exact **sufficient** test at a boundary is a proof that every remaining transition capable of observing a difference is absent or identical. One way to implement a conservative certificate would be to count a superset of every remaining entry to Python **and every native effect**, maintain it under mutations, and prove that the remaining native transitions preserve zero. With those last two obligations, zero at one moment really would suffice, by induction to termination. It need not be necessary. There is no general computable necessary-and-sufficient test on arbitrary Python callbacks. A callback can compute an arbitrary program before deciding whether to observe the changed state. Merely moving a test after atexit does not give the inductive property.

In particular, for a whole collection with nonempty candidates the certificate must cover:

* Immediate effects. No callback dispatch, debug output, stop, warning, finaliser, buffer release to user code, close of a suspended generator, weak callback or native resource action on the paths being skipped, including cascaded releases outside the candidate set.
* Later effects. No remaining operation can distinguish saved objects, counts, timing, scheduling thresholds, order, weakref resolution, a changed module or dictionary, a different release or available memory. Include later lookups, comparisons and hooks on the native path itself. Exclude new allocations that could fail as a consequence of the omitted reclamation, or prove equal success. Preserving the final set of dead objects alone is insufficient.
* Closure. Include the transitions between collections, the post-G4 list and warning releases, late stream replacements, stack unwinding and native destructors. Creation-time counters need invalidation for changing __del__ on a class or a base, changing inheritance or __class__, rebinds and aliases, callback mutation, starts and resumptions of generators, changes to wrappers and encoders, registration/removal of hooks and module keys. Absence of a new source-level call site does not close these transitions.

The runtime already knows to omit G1 when disabled and reject nested collection. An empty candidate buffer permits an empty trial, which is already what the loops do. Even with no roots the wrapper can run callbacks, refuse debug flags, reset scheduled, change alive_after, roots and stats and influence the next collection. Removing the wrapper is a different claim. At G1 there are still sys.modules stores, warnings and module wipes. At G2 there are still warnings, survivor wipes and the sys and builtins stores. At G3 there is a second flush (including descriptors), interpreter state and list release. At G4 there are still garbage and callback lists, warnings, sys entries and C++ holders. Today's runtime has no such closed certificate at any of the four points. In particular its own open standard streams, prelude helpers and weak registrations are real objects. Counting every potential invoker literally would be conservative but would block many of the desired skips. No new public GC schedule is assumed.

| Weaker test or omitted operation | Witness in probes/ and what CPython did |
| --- | --- |
| Test once when main ends | lifecycle.py and atexit_creates.py. Thread shutdown and both handlers precede finalising. An exit function can create a cycle with a finaliser. |
| No live finaliser when G1 starts | callback_creates.py creates one in a stop callback. hash_creates.py has no GC callback either. Removal hashes a key, observes G1 in stats and creates the cycle. |
| Count only objects born with a finaliser | new_del.py adds __del__ to a class after G1, on a class with a live cyclic instance. It writes through a default argument. |
| No weak callbacks | wipe_hash.py hashes a sys key during the first pass. An ordinary ref is dead and statistics show two collections. saveall.py observes a saved marker without any finaliser. |
| Only count instances defining __del__ | weak.py prints from a callback, finalize.py from a live object's atexit registration. generator.py runs finally and __exit__ with GeneratorExit. |
| No pending bytes | descriptor.py sees EBADF via fstat after an unbuffered file dies. scandir.py observes a ResourceWarning. temporary.py removes a marker through weakref.finalize. |
| Kernel close suffices | file_order.py leaves main, atexit, buffered in that order. streams.py sees output and ValueError on a closed stream through the unraisable hook. |
| No GC callbacks means no GC observers | stats.py removes the callback at stop, then the finaliser observes the changed count. garbage_repr.py invokes user repr. post_gc.py sees four collections from a garbage-list release. |
| Earlier collection will suffice | early.py sees argv intact at G1. namespace.py sees modules empty and globals intact with GC disabled. wiped.py needs a cycle through sys. registry.py needs the codec release. revive.py keeps a weak reference through resurrection. |
| Nothing can run after sys is cleared | late_flush.py installs a new stdout during G3 whose flush writes. garbage.py and post_gc.py run on release after G4. |
| Exceptions in cleanup can be ignored without reporting | unraisable.py reports a ValueError and preserves status 7. flush.py distinguishes the two failed flushes and replaces status 5 with 120. |
| Wiping in any order suffices | underscore.py creates the ordinary name first and the single-underscore one dies first. |

## Native teardown experiment and its rejection

The shipped build links mimalloc 3.7.2 statically, NDEBUG, MI_MALLOC_OVERRIDE, MI_NO_GETENV=1 (pipeline/build.py). On the pinned GCC target, src/prim/prim.c installs mi_process_detach at priority 101. It reaches _mi_auto_process_done, mi_process_done_once and mi_process_unwind_once in src/heap/process.c. After profiler, thread heap and TLS work, a static build forces mi_theap_collect on the default heap. Tracking, optional statistics, remaining TLS and process cleanup follow. The forced collection in src/heap/theap.c advances the heartbeat, calls any deferred free hook, visits retired and other pages, processes delayed frees and purges arenas. It does not itself close a Python file. QSBR callbacks are off in this build. No Bella code registers a deferred free hook and normal environment configuration cannot request allocator statistics.

**Tested hypothesis.** Once all Python and static releases have happened, assume a consistent heap, no listeners, no allocator diagnostics, private arenas only and no later work depending on reclamation. Then skipping this scan affects only private free space. The allocator already offers MI_SKIP_COLLECT_ON_EXIT. The production tree retains its original setting. For the experiment only, allocator.cpp includes unmodified static.c and selects that macro, BELLA_FULL_ALLOCATOR_EXIT restores the scan, BELLA_CHECK_ALLOCATOR_EXIT uses a priority-102 destructor before allocator detach. It rejects a deferred hook or diagnostics, counts live blocks, snapshots addresses and sizes into independent mapped storage and compares them with the same heap after a forced scan. Output or errors during checking abort. This checks live allocation identity, plus the paired processes check external effects. It cannot certify arbitrary heap consistency, including in the visitor itself. runner.py substitutes the study unit only for experimental builds.

**Counterexample.** native/weak_code.py leaves a callback weakref to a deleted function's code in a cycle on gc.garbage. In the reference run stdout is script then code cleared. In an unmodified build the status is 0 and stdout is script. Stderr includes two allocator diagnostics about a corrupted local-free list (block sizes 8 and 48 here). The same occurred in the full-scan control. In the omitted-scan version status and stdout are unchanged and stderr is empty. The checking build stopped with SIGABRT. No addresses are needed to distinguish these observations. This refutes the proposed reduction even if the original diagnostics are a separate defect. D-19 explains absence of the callback, not diagnostic output. The allocator's util/options.c mi_error_message_va handles serious errors even when show_errors is off. Counting hooks and checking the output options fail to rule that out. Certifying every page by traversing the same free lists would retain the expensive step. There is no such cheaper certificate in this runtime. No root cause is asserted.

Other native cells also need a complete suffix argument. The compiler emits Code records with vector storage and real Ref fields for the initial doc (call.cpp 331ff) and lazily created code object (types.cpp 2501). The latter can have weak references. A program ending with a live callback weakref is exactly the case above. The intern table's Str values are immortal during the program, but the table destructor frees slots, string buffers and objects. Even skipping a memory-only free earlier changes the page lists which subsequent native work visits. There is no established guarantee that the rest of the native exit is unobservable. libc's __run_exit_handlers alone uses 377,956 to 443,677 self instructions across the six inputs and invokes 11,272 to 13,239 Code destructors per target, as well as native containers and library shutdown. It cannot be bypassed as a unit.

## Census and questions

census.py scans the pinned interpreter's stdlib and venv purelib *.py without importing them. stdlib excludes any nested site-packages. One source file counts once per column. A module-level class defining __del__ is counted by a directly defined method. Module-level registrations include decorators and syntactic calls outside functions or class bodies, including under conditionals. Direct imports and import aliases are recognised. This is a static screen. It does not establish that the call ran, inspect C extensions, track assignments of aliases or see calls reached indirectly through constructors. See stdlib.json and purelib.json for module lists.

| Source | Files | Module class with __del__ | Module atexit.register | Module weak callback | Module weakref.finalize | Anywhere in file, same four |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| Standard library | 694 | 37 | 3 | 0 | 0 | 38, 8, 8, 2 |
| Environment | 993 | 5 | 1 | 0 | 0 | 5, 4, 0, 1 |

The module registrations are logging/__init__.py, multiprocessing/util.py, rlcompleter.py and z3/z3core.py. Two additional standard modules use threading._register_atexit at module level. No direct callback weak reference to an attribute named __code__ was found in either source tree.

No evidence calls for changing D-04 or D-36 here. Is the code-object case an implementation defect to fix under D-19, or does the author want a different contract for native exit? No new deviation assumed. No order choice was made for D-07. Treating unobserved callback statistics as permission to delete a callback or ignoring allocator output would need an explicit decision. Neither is used.

## Reproduction and data checks

Run from the root using the worktree interpreter. Use df -h . before builds and the supplied slot wrappers. The three systems' summaries and function data are cp.csv, off.csv, on.csv and the corresponding *-functions.csv. The target runner command in REPORT.md builds the six input binaries. The off/ links are the six baseline binaries and bench/nothing.py linked by the supplied wrappers. The on/ links are the experimental versions from the local runner. The tables scripts are self-contained given the dumps, with no need to recompile.

* `.venv/bin/python -m val.w68.measure cp off on` runs the profiled children and compares outputs. Raw dumps are in raw/. Fresh profiles need a fresh dump directory, since Callgrind numbers additional files by trigger. Pilot dumps pre, pre2, pilot and bpilot were used to check the event boundaries only.
* `.venv/bin/python -m val.w68.tables cp off on` verifies self and total sums and writes all six CSV files. The CPython stages start at _Py_Finalize. Bella's first collection uses run_collection, the three static clones are collect_cycles_held.isra.0. The clone names are compiler-specific. The first stdout/stderr flush pair, the second pair and the main-script flush have separate rows. G2 and G4 include the few instructions up to the following dump. The G1 interval's function file also contains the removal code following the run_collection return. The summary subtracts the incoming GC edge. The native handler row is the residual through mi_process_done_once entry after subtracting the Code and intern destructor edges. The page scan is the mi_theap_collect_ex edge inside detach only.
* `.venv/bin/python val/w68/probe.py original` runs all 28 dual probes from separate fresh directories. The two sides use hash seed 0. For a test with no trace file, absence is distinct from an empty file. Kept .txt sources and standalone copies are byte-checked by inventory.py. The independent native control in native/ is intentionally outside these passing rows.
* `.venv/bin/python val/w68/census.py` reproduces the source lists. No network or imports of scanned files.
