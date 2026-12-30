# A222 — RL-1492, independent review of f38bd1f7

**Recommendation — hold.** The ownership transfer fixes the original RL-1492 order. The surrounding exception survived every probe, and no death marker was lost or duplicated relative to CPython. Two successful paths gained an instruction. There is also a release-order mismatch in the changed formatter when its fallback write fails.

| Finding | Evidence |
|---|---|
| A successful descriptor-based `__del__` takes 70 instructions in `call_finalizer` instead of 69. An ordinary Python method still takes 60. A returning weakref callback takes 40 instead of 39 in its wrapper. | [Disassembly](#disassembly) and [quiet.py](quiet.py) |
| The fallback writer's exception dies too early. | [writer.py](writer.py), [none.py](none.py) and 538 comparisons |
| The shutdown fallback omits punctuation, and the collector uses the deallocator's wording for cyclic weakrefs. | [late.py](late.py), [late_mem.py](late_mem.py), [weak.py](weak.py) and 24 comparisons |

[Every differing row](rows.md) is indexed by source and arguments. These are counts of comparisons, including repeats at shutdown, not independent bugs. See [release order](#release-order-with-distinct-writer-and-hook-markers) for the refined markers.

I read CLAUDE.md first, then the review log, patch and w155-REPORT.md. This review was offline. I used the local 3.15.2 interpreter and source, without querying nightly CI. I ran the supplied wrappers in private source copies under val/a222 with their original shared slot manager. This kept test output and build writes here. I disabled core dumps and bytecode writes. No git state, tracked files or expectations changed.

## Source review

CPython paths below are relative to val/cpython-src/tree/Python-3.15.2. Bella line numbers are at HEAD. In Python/errors.c:1672–1781 the raised exception is fetched, normalized and given a traceback where needed before %R. The struct sequence owns references to its fields. A failed call drops that sequence, replaces the message, decrefs type, value and traceback, fetches the new exception and borrows the hook as the object to display. At done the same three fields, message and hook go away, then any pending writer error is cleared. The default hook at 1634 borrows its five fields.

In runtime/src/call.cpp:3844–3910 the private format_unraisable(const std::string*, Obj) becomes (const std::string*, Ref, Obj shown = {}). The public report_unraisable(const std::string&, const PyError&) and (const std::string&, Obj) merge into (const std::string&, Ref). The (Obj) overload becomes (Ref), and (const char*, Obj, const PyError&) becomes (const char*, Obj, Ref). Their only formatter calls are 3905, 3906 and 3909. New take_raised(PyError&) at 3898 moves e.exc after clearing the propagation record only for its owner. PyError's destructor at runtime.hpp:618 sees an empty handle and cannot clear another owner's record. The handler's sys.exception() is separate.

The formatter owns the moved value. It holds the type, traceback and hook independently. It releases the temporary fields tuple before invoking the hook, args before the result on success, and args by unwinding on failure. On failure it releases the original three fields before taking the hook error at 3887. A live frame or an explicit store remains a valid owner. Reverse declaration order gives the C done order for those five handles. Missing/None hooks bypass building the argument. Allocation failures and C audit hooks were not injected. Bella drops the final writer error before these handles die. The probes below show the consequence.

### Complete report_unraisable call inventory

Each listed catch passes take_raised(e) unless noted. The old propagation marker is a borrowed pointer to an independently owned outer exception. No caller reads a moved-from exception.

| Bella runtime/src | CPython source | Ownership and continuation |
|---|---|---|
| call.cpp:4458,4473 | Objects/typeobject.c:11321–43, Objects/weakrefobject.c:1021,1074ff, Python/gc.c:923 | call_finalizer and call_weakref_callback save and restore raising and owner around invocation. The callable survives reporting. Weak callbacks from both object.hpp:3728 and 4593 use one hook despite different C wording. |
| call.cpp:740,5478 | Python/pylifecycle.c:2029,3835 | stdout flush and threading shutdown surrender the failure, leaving status or shutdown work. A failing stderr flush is cleared. |
| call.cpp:4539,4664,4675 | Objects/moduleobject.c:1078,1100 and Python/pylifecycle.c:1774,1840 | Both passes of clear_module_dict and the removal and builtins update loops consume assignment/update errors. Key, module and dict owners are independent. The builtins update is source-only. The cleared destination and private copy captured before user code supply no user hash trigger. |
| gc.cpp:80,172,179 | Python/gc.c:1298,1850,1856 | Callback is held across report, next callback can proceed. A warning failure can be followed by a separate failure formatting garbage. Neither exception is needed later. |
| generator.cpp:124,132,291,420,432,747 | Python/_warnings.c:1630,1639,1587 and Objects/genobject.c:437,126,153 | Helper is released and RuntimeWarning match saved before handing over its error. Fallback warning is separate. Delegate lookup failure consumes its error without calling close. Async finalizer, close and driver warning use generator/driver wrappers at 1249–58 and 755–65 to restore the prior marker. |
| io.cpp:193,1259 | Modules/_io/iobase.c:323, fileio.c:111 | Close hands off directly, no optional PyError copy. File warning reports only Warning. Other errors die in the handler. Enclosing finalizer protects any outer error. |
| socket.cpp:246 | Modules/socketmodule.c:5539 | Warning is handed over before descriptor close. Only a non-Warning is retained in pending through close. |
| asyncio.cpp:281,788 | Modules/_asynciomodule.c:1704,2904 | The loop handler and context survive the report. Handler lookup errors are ignored. The Future's own exception remains separate. Task continues to Future cleanup. These native finalizers also run under the finalizer wrapper. |
| signals.cpp:171,217 | Modules/signalmodule.c:238,1853 | Wakeup constructs OSError from the queued errno and restores the saved raising pair. The C additionally saves/restores errno locally. Bella saves errno in the asynchronous handler at 125–127. The deferred reporter has no local errno guard. This predates the patch. Race OSError is consumed before continuing the handler scan. |
| imports.cpp:1448,1449,1724 | Modules/atexitmodule.c:134 and posixmodule.c:17189 | atexit.py:50,57 leaves the handler with a single-item list. i_unraisable pops the sole entry, then moves it with or without a message. Bound at 1646, also dispatched at 1456 by i_io_call with no prelude user. posix.py:410 now passes self to the private _resource_warning binding at 1731, new i_scandir_warning at 1715. It calls i_resource_warning at 1721, transfers only a Warning after closing the iterator, and recomputes repr for the report. Both native entry points use (Obj, Args), no public Python signature change. |

## Prelude scans

Nine named prelude scans passed in one wtest run (tests.log).

## Differential probes and reductions

cross.py extends the kept fixture with 26 live rows and eight shutdown reports. The latter are threading, a real atexit callback, stdout flush, module removal, GC warning, garbage repr and both passes over the failing sys key. The added live variants include a cyclic finalizer, a live weakref to a cycle, GC stop, async generator close without a finalizer hook, athrow and aclose. A successful hash of the stats key rearms the hook before the GC warning. Each source reinstalls its target hook and stderr. This matters when the hook replaces or deletes itself. The stream marked closed is a closed _io.StringIO. The sink named broken raises on write. Markers use os.write on fd 2.

compare.py uses PYTHONHASHSEED=0, PYTHON_COLORS=0, -P -s, the kept test's address removal and conformance.harness.mask_stderr with no message exemptions. The hook choices are return (returns a finalizable object), number, builtin, hold, drop, store, value, exit, interrupt, memory, replace, delete, nested, default and missing (None). The ordinary rows run both directly and inside an except that checks identity, including via bare raise. Shutdown repeats in each invocation. All 120 pairs completed as designed with empty stdout, exit 120 from the intentional failed shutdown flush, 34 source markers and 26 after markers. An early discarded draft matrix.py shadowed the outer function. Its CPython run exited 1, first stderr line “<frozen site>:84: RuntimeWarning: Unexpected value in sys.prefix, expected .venv, got val/a222/../../.venv”. No abnormal termination in the measured matrix.

The first pass differs in 148/4,080 blocks. See analysis.log for every key and differences.txt for exact diffs. The broken stream initially used the same death marker as the hook. A second version, distinct.py, separates those labels so a swap of two otherwise identical lines is observable. No change to a tracked file.

* weak.py, 7 lines, exit 0. For a live weakref to a self-cycle the C prints “Exception ignored on calling weakref callback” and Bella prints “Exception ignored while calling weakref callback”. Four rows, default and None on regular stderr in both contexts. The C's distinct spelling is in Python/gc.c:923. D-06 does not remove a heading.
* late.py and late_mem.py, 5 lines each. After module removal the C fallback in Python/errors.c:1514–1609 writes colon and space even for an empty str(exc). Bella's regular traceback printer leaves those two characters out. Twenty rows, interrupt and memory on regular stderr in both contexts for remove, stats, garbage, _clear and _clear2. This is report punctuation, with no different exception message.
* With a broken writer and hold or None, 31 sources each in each surrounding context show writer cleanup ahead of original cleanup in Bella. Python/errors.c:1770ff clears the writer error last. At call.cpp:3894 the caught writer error dies on leaving the catch, before value and tb. See writer.py and none.py for reductions.

## Disassembly

I used the supplied GCC 16.2.1 20261029 (Red Hat 16.2.1-3), x86-64, repository flags, oracles off for ad hoc programs. The project image pins vanilla GCC 16.2.0, so these counts are specific to this machine. old/ was a private source copy with all 11 changed runtime files replaced via `git show HEAD~1:path` (3acf5cc3), checked with cmp. The tests in the copied tree are outside the build keys. Immutable cache entries were read by content key. The two selected archives were runtime-8bfa7a97b8b9f3de and runtime-dc1bc1005fa708e8. No runtime patch was applied for this review.

small.py deletes a Quiet instance with a normally returning `__del__`. asm.py saves linked disassemblies and a comparison with address displacements removed. See small-{old,probes}.asm, asm.log and asm.diff. Count zero in f_run leads through detail::dealloc_or_later, dealloc, dies_plainly, `release_attributes<Instance>`, finalizer_called, call_finalizer and invoke to f_Quiet_del. The ordinary route has no extra instruction. The whole call_finalizer symbol is 585 bytes in both binaries. Its ordinary executed branch is 60 instructions on each side including the return, counting each call as one. paths.py selects the basic blocks statically. The other inspected symbols have unchanged instruction counts.

Two no-report paths do gain an instruction. See quiet.py for both triggers.

* A descriptor such as a staticmethod takes the binding branch. The call_finalizer path grows from 69 to 70 instructions. A new mov %rdi,%r12 precedes descr_get and a mov replaces a lea after it. Code alignment elsewhere hides the increase in symbol size. See the .descriptor files.
* A successful weakref callback returning None grows from 39 to 40 instructions in call_weakref_callback. The added movq $0x0,-0x30(%rbp) precedes the outgoing argument stores. The outgoing store to 0x20(%rsp) is still there. The function grows from 171 to 179 bytes. See old.weak.asm and probes.weak.asm from the keyed objects, small-old.weak and cross-now.weak from linked executables.

Both small-old and small-probes each printed once, and their emitted C++ matched byte for byte. weak-old also printed “while”, confirming the cyclic wording predates the patch. paths.py selects branches for an ordinary Python function, a descriptor and a callback returning the None object, using instruction addresses from objdump. There is no sampling or dynamic tracing.

For a short program isolating a single affected source, run the root interpreter in val/a222 on repro.py with the source name and argument key, for example `repro.py scandir hold-broken-plain`. It prints the Python source. reprocheck.log checks all the holding-hook triggers under CPython. Both module-clearing passes run in the same process. The packed programs provide the compiled comparison evidence. D-06 keeps the rendered function name, basename and line number. No D-08 masking was applied.

## Module results

grep -l unraisable pipeline/tests/*.py selected 15 files. The 14 apart from the separately timed kept test passed 337/337 in 23m40.798s wall including the wrapper, 0 failures, errors or skips (modules.xml). Per-module totals are test_compiled 20, test_coroutine_never_awaited 23, test_exit_steps 31, test_io_bases_in_cpp 1, test_posix 20, test_review_2026_11_03b 38, test_review_2026_11_19 41, test_review_2026_11_21 19, test_review_2026_11_22_a32 12, test_review_2026_11_22_a33 29, test_review_2026_11_22_a34 19, test_review_2026_11_23_a43 19, test_signals 27 and test_system_modules 38. tests.sh records the exact scan and module selections. During the multi-build system tests I discarded completed program directories as subsequent programs ran, using the test fixture's own notes.

## Slice

Passed 6/6 in more.log. The Makefile runs pipeline.slice over pipeline/examples/*.py with g++ and c++26. It needs a process pool, whose default forkserver tries to bind a local listener. I used the supplied slot manager to set multiprocessing to spawn in the same interpreter as pipeline.slice.main, with --out pointing here. No make subprocess reset the start method. All six CPython, eval1 and C++ outputs agreed. cmp found collatz, fact_big, fib, loops, mandelbrot and methods identical byte for byte to the committed C++ files. The generated files are in slice/.

## Release order with distinct writer and hook markers

**562 differing source comparisons out of 4,080** using the most discriminating run for each key. I replaced the 1,020 broken-writer comparisons with the same 1,020 comparisons from distinct.py. This retains the other 3,060 comparisons. The full key and source list is [rows.md](rows.md). See distinct-differences.txt for those output diffs and distinct-counts.tsv for the marker counts. The earlier 148 differences are a subset. None of the 4,080 comparisons lost or duplicated a death marker relative to CPython. The mismatch is timing or text.

* 538 broken-writer comparisons. For drop, hold, store, value, replace, delete and nested, all 34 sources in both runs differ (476). For None, 31 in both runs differ (62). Wakeup, race and stats use built-in source errors with no destructor marker. In nested, both the inner and outer writer order are visible. aggregate.py checks removing only writer-dead makes each pair equal and that the multiset of lines agrees. The first-pass counts conflated writer and hook destruction, masking 414 of these differences.
* 20 late empty-message comparisons and 4 cyclic weakref comparisons as above. No other differences. Status, stdout and marker names were compared alongside the D-06 normalized reports. The broken sink received the same number of writes on each side.
* The simple repro writer.py prints hook, source, writer under CPython and writer, hook, source at HEAD. With no hook (none.py sets it to None), source, writer becomes writer, source. The programs exit 0. For the dropping hook the original and the frame token die before write on both sides, then CPython drops the hook error before the writer error and Bella reverses those two. See first-controls.log and final-probes.log.
* In the ordinary matrix there are 31 original releases per process on both legs, 65 for nested (34 extra reports), 30 for store and value where the last _clear error is retained past the last clear of the list. There are 27 token lines, plus 34 for a hook returning a fresh token. Markers distinguish a dying exception from a still-referenced traceback that holds the raising frame. The 26 live rows per process test cleanup explicitly. A held argument postpones original release through the report. A cleared argument allows release before it. With an explicit store, clearing the external list controls release.

## Pending versus handled exceptions

pending.py puts objects on the evaluation stack as the first element of a tuple, then raises in the second element. The exception already being handled is a different object again. Eleven factories and four hooks give 44 cases, with 48 reports as the task and its coroutine both report. The output and masked stderr agree exactly, exit 0 on both legs. Every case caught the same LookupError object, retained its ValueError context, printed the original three traceback line numbers 60, 44, 42, then restored the outside handler and finally None. All 44 ok lines and 48 source release lines were present. The 12 checking hooks saw the prior handler. See pending.refout and pending.referr. This tests a propagating error in addition to the direct sys.exception() and bare re-raise checks in the matrix.

## Cost of the kept test

test_unraisable_hook_order.py makes one build call for one program per run, then nine reference and nine compiled launches including the shutdown rows. Three separate wtest invocations passed, 103.68, 20.56 and 18.99 seconds in the pytest call (start.log). Wrapper wall times were 1m54.561s, 36m35.684s and 25.581s. The middle time includes waiting for a shared slot. The first run filled some local cache entries, and all runs could reuse keyed runtime objects. No regrouping is needed.

## Attribution

The parent reproduced all five reduced semantic failures. See parent-controls.log for writer.py and none.py, final-old.log for late.py and late_mem.py, and after.log for weak.py. I checked the reductions on the parent, not the full matrix. So the 562 differing comparisons are not 562 regressions. The writer order is an existing discrepancy in the very function under review. The two report-text discrepancies are independent of who owns the original error.

The **instruction increases are new**. I repeated the disassembly on both builds of quiet.py, which exercises the descriptor and successful weak callback in one program. Generated C++ matched, and CPython, HEAD and parent all printed bound then weak once each. quietpaths.py gives 69 → 70 and 39 → 40 for these paths on the matched pair of linked executables. See quiet-old.asm.descriptor, quiet-probes.asm.descriptor, quiet-old.weak.weak and quiet-probes.weak.weak. The ordinary method, descriptor and callback counts are for their respective wrappers. They exclude bodies of called functions and untaken branches.

## Compiled conformance cases

Each case was warmed with `.venv/bin/python val/wbuild.py warm conformance/cases/<name>.py` and checked using `.venv/bin/python val/wcase.py <prefix>_`. I left the oracle enabled for these and for the slice. The underscores select exactly one case. See start.log and retry75.log.

* C-7-62_unclosed_file_warning passed 1/1.
* C-7-75_signals_where_the_program_asks passed 1/1 on retry. The ordinary warm-up took 18m19.840s including the slot. The initial check returned 1, harness status −1, first diagnostic “timed out after 120 seconds”. No test program ran in that attempt. wbuild gives build() the basename, while pipeline/build.py:1392–94 uses an absolute filename for --run. This changes the main program unit. I separately warmed that exact filename via the same build() and slot manager (current/val/absolute.py). That warm-up returned 1 with first stderr line “Traceback (most recent call last):” because my cleanup after C-9-28 removed the temporary link directory during os.replace (exact75.log). The compiled unit was complete. A fresh wcase invocation linked and passed.
* C-9-28_coroutine_never_awaited passed 1/1.
* C-3-129_throw_and_close_into_delegation passed 1/1.

All four now pass. After the runs I removed the private executables, compilation and staging caches and redundant source copies. The parent runtime sources, emitted text for comparison, disassemblies, logs, reductions and row data remain. A final `git diff --exit-code HEAD --stat` was clean.

## What would lift the hold

1. **Remove the two new instructions on successful calls.** In call.cpp:4458 and 4473 keep the move into the reporting machinery entirely on the failed-call edge. A concrete approach is an out-of-line cold helper accepting the caught `PyError&` and the displayed object, performing `take_raised` and forwarding the owned `Ref` inside the helper. Check the resulting assembly, since source placement alone did not prevent GCC from changing register use and stack stores. Require at most 60 ordinary, 69 descriptor and 39 weak callback instructions in the same wrappers on this toolchain, with no compensating work in callees. Keep the existing success branches and their restoration behavior.
2. **Finish the formatter cleanup order.** In call.cpp:3892–95 own any final default-writer failure until after type, value, traceback, message and held hook have all been released. For example declare an empty owning Ref before `held` inside format_unraisable and move the caught writer error into it via `take_raised`. Its destructor then runs last, corresponding to the final `_PyErr_Clear`. This is inside the reporting path. Preserve the earlier drop of the original before the failed-hook report. Add distinct hook/source/writer death markers to the existing single-build fixture and verify writer.py, none.py and the 538 rows. The writer discrepancy predates this patch, but it affects the precise ownership sequence being transcribed here.

The two older text findings can be tracked separately from this ownership repair. For cyclic collection use the “on calling” heading only on the collector callback path, retaining “while calling” for ordinary deallocation. For reports after the traceback module becomes unavailable, use the C fallback's formatting including the separator when a value has empty text. The 24 text comparisons remain visible in rows.md. I found no reason to change a deviation or expectation.

hold
