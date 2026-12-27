# A192 · Conformance review of 3f6f6cdb and 9b1f60d2

Read CLAUDE.md and A191 first. Local CPython 3.15.2, GCC 16.2.1. No network CI query. Initial free space 122 GiB. See the final verdict and scope below.

## Method and ownership

Paths here are relative to val/a192 unless marked as repository sources. logs/r3 and logs/r4 are git show HEAD~1 and HEAD. Private source trees made from the tracked file contents, shared keyed compilation caches seeded with members, preludes, units and lowered files, no prebuilt programs. Same val wrappers and shared slots.py. h = HEAD, r = round 3 runtime, b = 2601c1d3 runtime, m = h with only core.cpp and call.cpp from b, g = h with only generator.cpp from r. Only tests changed elsewhere. env disables bytecode and core dumps, checks free space, sets PYTHONHASHSEED=0 and directs temporaries here. Reference is .venv/bin/python -P -s, programs built with BELLA_ORACLE=off .venv/bin/python val/wbuild.py TAG. compare.py writes logs/PROGRAM.TAG as JSON lines with row, agreement, reference and compiled (status, stdout, stderr or first error line). Negative status denotes signal. No debugger or process tracing. A191's exit stages, note and restart matrices and SetObject inventory are taken as read.

**A191-1 fixed.** p/owner.py now gives the following on both legs, status 0 and empty stderr.

```
check Temporary False
check Temporary True
make Temporary
detach True
after True
make KeyError
caught KeyError
end True
```

The previous round's abort came after "after False". In runtime/src/generator.cpp:206–252 the argument tuple keeps the original inputs, failure holds the restart value, saved_type takes a count on the replacement class before failure can be dropped, saved_tb keeps the latest non-null replacement traceback, and the return Ref holds the normalized value. All three live across dropping the future and any second construction. An accepted instance itself holds its actual class. The second construction's failure goes straight to the generator or escapes the Future. Compare Objects/genobject.c:546–594 and Modules/_asynciomodule.c:1943–1973. No new count operation for throw(instance). The generator still shares the instance once, the iterator also saves the implicit traceback when needed. Neither enters throw_class. The handling test at gen_raise_pending already existed.

The kept 72 rows are 4 receivers × 3 arities × 6 modes with a fresh process each. Generator, coroutine and async generator are unstarted. Instance uses a local exception with a traceback and optional None and explicit traceback. Constructed has Start return a Payload, also held by Watch for the Future. Type restarts on a local exception, rejects it and returns Payload, value adds a reference from that exception, accepted keeps the failed exception, repeat restarts again from the first check. Failed.__del__ clears the trace and hold. Future detachment releases hold and removes tracebacks. The program collects and observes weak type, replacement and failure at selected restarts, release, detach, second construction, catch and end. It checks identities including membership of the saved traceback in the chain, without printing id. Some checks are vacuous by mode, e.g. constructed has no saved trace identity and no local type weakref.

## Shutdown

The new RestoreCounts scope in runtime/src/asyncio.cpp:1295–1311 reserves storage and snapshots **all** root counts before any discount. Repeated roots therefore get identical originals. The destructor assigns them back even if trial deletion has overwritten the counts as scratch, on normal return before callbacks and on exception. This meets the limited guard claim. It cannot restore non-root trial scratch or GC links if the underlying header walk throws before its cleanup (object.hpp:4413–4509). No fault injection.

**Weakref state, high conformance impact in a substituted registry.** p/exit.py (copy of val/w136/exit.py) uses a replacement WeakSet holding the program's Item strongly. For weak, save and register both start with "add first / end". The next four lines on each are

| CPython | h |
|---|---|
| del first | del first |
| plain live | plain live |
| watched dead | watched live |
| nested zero | nested zero |

Weak ends there. Save adds "saved" on both. No callback prints. D-04 keeps "PEP 442's cyclic sequence (weakrefs cleared, finalisers, resurrection check, clear)". D-07 says "whether a weak reference's callback runs at exit follows the order". Neither grants a live callback-bearing reference at this point. The cache pass goes straight from trial to finalizers, skipping weakref clearing.

**Finalizer set, high.** Register adds "add second / registered" on both. Only h continues with "del second / plain live / watched live / nested zero". A new registry member can be found on the later cache pass. D-07 says "which objects are finalised is CPython's". D-19 specifically calls "An object of the program's that only such a module's state holds" a defect outside the entry. D-04's freedom of order does not cover this extra object.

**A187-5, high for exit side effects.** p/cyclic.py (val/a187/p/cyclic.py) uses the regular eager registry. After "end / first / last", self gives "A0 / B0" versus "A0", held gives "D / A0" versus "D / A0 / B0". A0 registers a cyclic B0 in its destructor. Both directions change the set. The same D-07 guarantee applies. D-04 permits cycles "collected at a different moment" and members "finalised in a different order among themselves", neither a missing nor an additional finalizer. D-19 does not exempt B0. All five pairs exit 0 with empty stderr.

## Additional exception checks

* I also ran p/owner.py against r. SIGABRT (-6, shell 134) after "after False". First stderr line "terminate called after throwing an instance of 'std::logic_error'".
* p/own.py, 36/36 exact including event order. Four receivers × three arities × release, clear, repeat. Release and repeat alone give 24 distinct cases. A factory raises an instance of a local class during construction. The metaclass rejects it during restart and makes an Out carrying both the local class and the old traceback. A separate Drop destructor empties the remaining list of owners, clears Out's attributes and erases its traceback. The failed exception removes its traceback and releases its attributes too. Clear moves Drop to the Future in those three rows (same trigger as release for the other receivers). Repeat first raises again from the metaclass. Examples from logs/own.h follow. The three flags are weak type, Out, latest failure. Input tests value identity and absence of traceback at restore. Out tests caught identity and presence of the saved traceback after restore.
  
```
gen release 1
check True False True
drop True True True
released True True True
restore True True False
input True True
caught False True False
Out True True
end False False False

future clear 3
check True False True
released True True True
drop True True False
detach True True False
restore True True False
input True True
caught False True False
Out True True
end False False False
```

* p/sweep.py (val/w130/sweep.py) matches exactly, all 220 lines including both redirected paths in absent, true, false, object and error. At Python/_warnings.c:824–862 and runtime/prelude/_warnings.py:595–617 an existing warning contributes its actual type. Otherwise the supplied category is used both to construct and, after filtering, to set. No second category expression. At Modules/_json.c:425–439 the object read from the imported decoder is used for both the three-argument call and SetObject. runtime/prelude/_json.py:90–94 binds the class once too. p/look.py shows one read each. For the warning both sides give "read category / call W 1 str / write registered / check W KeyError / call W 1 KeyError / W". For a shared decoder they give "read registered / call E 3 str / write registered / check E KeyError / call E 1 KeyError / E". Even a write during construction does not prompt a reread. Round 3 ended both after the write with KeyError.
* p/handler.py, 36/36 exact at h. Three receiver kinds × inside/outside × instance/class × true/false/raising. A caller handles KeyError and the injected instance already has OSError as context. Each outside row prints "E True False True", no check, same instance, no handled ValueError attached, old context intact. Inside, every check first prints "check True True True" (actual class, sys.exception() is the suspended ValueError, original context still OSError). Yes then gives "E True True False". No gives "wrap True True / E False True True". Raising gives "LookupError False True True". Thus the check precedes the replacement constructor and context update. Only the delivered exception gets the handler's context. On r the 18 inside rows instead give "E True True False" with no check. Objects/genobject.c:277, Python/errors.c:746–760 and 152–241, generator.cpp:954–970 agree on consulting only the frame's own handler, using the injected object's actual type. No fresh test of handling is added on the outside path.

## Strength of the tests

pipeline/tests/test_raise_metaclass.py uses the same source with an ignore-errors header on each leg. run in test_asyncio_import.py captures the entire status, stdout and stderr. It requires successful reference execution, output, empty stderr and exact equality, including order. No row exclusions, sorting or matching by substring. Both tests skip without g++. The first generates 5 × 2 × (16 named routes + 2 drivers × 3 forms) plus 3 × 2 × 2 handler rows, 232 in one process. The second runs the 72 independent pairs above. A compiled-only change in printed results fails. A source change deleting a row or changing both legs identically is not detected by a separate row count or frozen answers. DeprecationWarnings are suppressed explicitly. Coverage limits include only true inside the kept handler extension, no traceback frame or private-name check, and no assertion about unprinted events. The ownership grid uses class throws with an integer value or instance throws with None for a second argument, no class-plus-instance acceptance at input there (covered separately by triple in the other test). The 220-row grid's gen/coro routes have no async generator counterpart there.

## Wrapper and syntax results

* .venv/bin/python val/wtest.py pipeline/tests/test_{raise_metaclass,asyncio_future,asyncio_running_loop,asyncio_task,asyncio_import,async_generator_hooks,generators}.py and the same wrapper with pipeline/tests -k "warning or json", both with -o addopts="" --tb=short for result lines. "62 passed, 2 xfailed in 210.39s (0:03:30)" and "190 passed in 278.61s (0:04:38)". The two xfails are the existing strict hosted LATE rows at evaluator levels 1 and 2, test_async_generator_hooks.py:51. Both compiled exit modules passed.
* .venv/bin/python val/wcase.py with each of C-7-131_, C-7-132_, C-7-133_, C-7-134_, C-7-135_, C-9-29_, C-9-30_ gave "1/1 passed" each. logs/cases.
* g++ -std=c++23 -fsyntax-only -Iruntime/include -Iruntime/vendor/mimalloc/include runtime/src/FILE.cpp for asyncio, core, call, imports and generator. All five exit 0 with no diagnostics, logs/syntax.

## Provenance and exit coverage

* logs/exit.r and logs/cyclic.r match h throughout. logs/cyclic.b is identical too. A187-5 is unchanged. The watched reference already resolved on b in all three modes. In weak and save b printed "nested collected" in place of "nested zero", and in weak also "callback" at the end. D-04 allows the count ("what a collection counts") and D-07 covers callback presence. Neither covers the weakref result itself. Register on b ended 70, first stderr "bella: not implemented: _asyncio module state after module_clear". After "watched live" it printed "nested collected / del second / plain live / watched live / nested zero / callback". Thus second already ran on the old error path. **Successful registration followed by a second finalizer** starts in round 3. Round 4's guard doesn't change it. None of the three deviations covers the extra finalizer.
* The new exit tests comprise 33 late rows with exact stream comparisons and 11 import rows. Seven shutdown rows compare exactly, helpers and the three exit_tasks rows compare sorted lines per stream with duplicates. Sorting cannot detect reordering within one stream, including relative to "bye" or "ok". None includes the substituted watched weakref, the registration during this cache trial or the two B0 placements. The older reenter test allows a different order between two weak referents by grouping after "last".
* old.sh used the new test sources and actual b runtime, including b's imports and prelude versions. **28 of 44 fail on b**, 19 late and 9 import. logs/before records the first stderr line and status for each abnormal run. logs/NAME.b has both outputs. Ordinary, latefuture and late_task all aborted (-6, shell 134), first stderr "terminate called after throwing an instance of 'bella::ModelError'". Ordinary stopped at "end / early / late", missing "InvalidStateError / leave". Latefuture stopped at "end / enter", missing "LookupError / leave". Late_task stopped at "end / early / late", missing "registered / InvalidStateError / current / done / result / awaited / registered / InvalidStateError / cancel / done / CancelledError / CancelledError / leave".
* In each of late and late_registry, eight stopped at "enter", exit 70 and first stderr "bella: not implemented: _asyncio module state after module_clear". The reference adds TypeError for get_event_loop, "returned set" for all_tasks, "returned NoneType" for _register_task, _unregister_task, _register_eager_task, _unregister_eager_task, future_add_to_awaited_by and future_discard_from_awaited_by, then "leave". Seven per fixture matched.
* Shutdown control and python matched. On b pending, child, done and failed printed only "bye", missing respectively "marker / pending", "marker / child / pending", "marker", "marker / error". Drop printed "pending / bye", missing "marker". Helpers printed "ok" with all eight stderr names, missing all eight "end NAME" lines on stdout. All three exit_tasks modes printed only "bye", missing two fin, four report and four mark lines. Those missing side effects are older defects fixed by round 3. All 44 pass at h under the stated test rules.

## Tracebacks, visibility and a separate JSON discrepancy

p/frames.py matches exactly on b, r and h using traceback.extract_tb. The full result on each leg is

```
UserWarning
<module> 16
warn_here 8
JSONDecodeError
<module> 16
decode_here 11
loads 371
decode 358
raw_decode 374
_json False False False
_warnings False False False
json False False False
warnings False False False
scanstring False
warn False
json ImportError
warnings ImportError
```

The input is an unterminated quoted string, reaching the native scanner. No prelude or primitive frame. The first attempt, p/pre.py, uses direct tb_frame. CPython gives the same output as above. Both r and h printed only UserWarning then exited 70, first stderr "bella: not implemented: traceback.tb_frame (frame introspection: a compiled program has no frame objects of CPython's, E-02)". Explicit exclusion, no finding.

runtime/src/imports.cpp:1506–1516 and 1611–1616 register i_raise_exception_object in both _json and _warnings prelude environments. fill_in_python at 992, 1050–1061 and 1080–1101 makes a separate forgotten module ns, binds the primitives in its dict, runs the body and copies the __all__ names to m. The primitive is absent from both export lists. The booleans test dir, vars and hasattr on both modules and their Python facades, then membership via any exposed function globals. Both explicit from-imports fail as in CPython. No public name found.

**A192 JSON lookup, medium impact on programs replacing package attributes, older than both rounds.** In p/look.py split, CPython prints "read registered" and h "read package" once each, otherwise the same sequence. p/split.py reduces this to replacing only json.decoder on the package with a property-bearing decoy, leaving sys.modules alone. CPython prints "JSONDecodeError". All of b, r and h print "package read / LookupError", status 0, no stderr. Python/import.c:4901–4910 imports the named module and reads the attribute there. The prelude's import followed by json.decoder.JSONDecodeError traverses the package attribute. That traversal predates the new local binding. This can change the class even though SetObject now receives exactly the object read. Use the imported submodule as the lookup receiver and keep the single class binding.

## Instruction counts

Callgrind 3.28.1, --vgdb=no --tool=callgrind, N = 10,000, 2N = 20,000, Ir per turn = (second minus first) / N. No timing inference. Each printed its input count and exited 0. profile.py saves raw profiles and callgrind_annotate --auto=no --threshold=100 with both inclusive settings. summary.py tabulates the counts, cost.py and delta.py read caller edges. Main C++ identical by cmp within each pair.

### Local raise

p/raisebench.py is the ValueError(i) loop of val/w130/bench.py. Both builds use h except m takes the two exact files core.cpp and call.cpp from HEAD~2. That combination initially failed linking because old call.cpp refers to clear_asyncio_caches, renamed in round 3. compat/g++ supplies a linker-only --defsym alias to finalize_asyncio_caches for m. No source changes and no asyncio state in this benchmark. The old exit call site is outside the loop. Private tree setup also initially lacked validation and conformance, supplied before measuring.

| Ir | m N | m 2N | m per turn | h N | h 2N | h per turn |
|---|---:|---:|---:|---:|---:|---:|
| Process | 84821870 | 140676694 | 5585.4824 | 84757691 | 140891846 | 5613.4155 |
| LocalRaise::raise_type inclusive | 4630000 | 9260000 | 463 | 4660000 | 9320000 | 466 |
| normalize_raise inclusive | 3370000 | 6740000 | 337 | 3390000 | 6780000 | 339 |
| intern inclusive | 8498968 | 13774385 | 527.5417 | 8492538 | 13771598 | 527.9060 |

LocalRaise includes normalization. Self costs 18 → 19 and 37 → 39 respectively. The ordinary instance route compares its class's metaclass with the cached type pointer once (core.cpp:1733–1739). No new call on that path. The raise adds **3**. The process delta here is +27.9331. Of that, +24.0004 is on the separate exception_class → string hash table → __memcmp_avx2_movbe path (three BaseException lookups, two via is_exception_instance and one via check_except_type_valid). No increase in those call counts. Intern self is 200 on both. These inclusive costs overlap.

### Why the earlier +16

Four intern lookups per turn. types.cpp:3012–3027 exception_new and exception_init via set_args each store "args". core.cpp:1792–1796 add_entry reads "__traceback__" via traceback_of and exception_field, then writes it via set_exception_field. Both field helpers use intern(name) at 1516–1519. object.hpp:662–685 hashes and compares the text even on hits. Four comparisons under intern. The earlier saved val/w130/{base,done} profiles show identical 199 and 393 for the two args writes on both builds. logs/raw and logs/prior-cost isolate the change.

| Call from add_entry, Ir per call | base N | base 2N | done N | done 2N | m N | m 2N | h N | h 2N |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| read |201|201|201|205|205|201|205|201|
| write |219|219|219|223|223|219|223|219|

For the 13-byte equal comparison, libc's AVX2 short path tests whether the bitwise OR of the two offsets within a 4096-byte page exceeds 4064. If so it avoids a potentially page-crossing vector read. Static instruction inspection (memread.py) and separate equal-buffer controls p/comparecost.cpp and p/layout.cpp under the same Callgrind show 19 Ir on the normal path and 23 on that fallback, even when only the OR trips the guard. On **the same h executable with the same 10000 input** repeat0 and repeat1 give 205/223 and 201/219. Layout changes between processes. No runtime address needed.

In done only the 2N leg paid four extra instructions twice per iteration, giving 2 × 2 × 4 = 16 in the slope, including a tiny fixed-count correction for eight other entries. This explains the earlier roughly +16 in overlapping intern and memcmp totals. In my pair both builds paid it at N and neither at 2N. A similar change of comparison path in the BaseException table accounts for this run's +24 (logs/raw). Those differences cannot be charged as recurring work added by the metaclass change.

### Throw outside a handler

p/plain.py suspends at yield in a try, handles E and loops back out to yield. Each turn calls g.throw(E()). One initial next and one final close. g takes only generator.cpp from HEAD~1. Each raw pair in logs/plain printed 10000 and 20000, status 0.

| Ir | g N | g 2N | g per turn | h N | h 2N | h per turn |
|---|---:|---:|---:|---:|---:|---:|
| Process |237147382|445519818|20837.2436|241150246|453193982|21204.3736|
| throw_m inclusive |167773023|335545116|16777.2093|171633733|343206451|17157.2718|
| exception_of inclusive |3640000|7280000|364|3430000|6860000|343|
| gen_raise_pending inclusive |142284654|284550377|14226.5723|146355065|292637917|14628.2852|
| gen_raise_pending self |230039|460039|23|270047|540047|27|
| its cold part self |240024|480024|24|250025|500025|25|

**No added comparison** outside. The branch on handling is in both versions and bypasses the changed call. In logs/gen-g.txt and gen-h.txt the old memory compare became a load, register moves and a test. GCC saves another register. There are two entries into gen_raise_pending per turn, one taking the pending exception. Self work rises by 4 + 1 in those two machine-code parts while exception_of drops 17 self and 21 inclusive, including one fewer empty Ref destructor. No new class ownership work there.

The whole process nevertheless measured **+367.13 Ir per turn** (about 1.76%). The cold part's edges into __cxa_throw and _Unwind_Resume change from 9095 to 9351 and 5025 to 5171, respectively. Their combined +402 dominates here. The other moving costs include allocation. The companion p/throwbench.py with ValueError(i) has the same +256 and +146 on those edges and the same 364 → 343 for exception_of. Its process counts are 244159767 / 459664294 on g and 249548378 / 467382817 on h (21550.4527 → 21783.4439). A compiler-generated unwind cost is measurable even though the Python check never runs. I did not isolate individual unwinder table entries or treat either slope as a general timing result.

## Scope and verdict

The runs above used the requested wrappers, local sources and Callgrind. Raw outputs, status and first stderr lines are under logs, including before, rbuild, tests, wj, syntax, cases, perf, plain, summary, raw and delta. p holds the program sources. The temporary source copies, build caches and executable programs were removed. setup.sh describes how to recreate private trees for the scripts from the repository root. No tracked edits, commits or git state changes. No full corpus or full pytest suite, hosted CI query, remote services, allocation failure injection, debugger, core analysis or process tracing. No repeat of A191's 450 stage rows, note/restart work or broad inventory. Older builds were targeted at provenance and costs, without rerunning whole suites there.

**Hold.** Keep the exception ownership, metaclass, handler and guard repairs. The exit behavior still violates the specified weakref sequence and finalizer set. Before accepting the exit repair, clear callback-bearing weakrefs as required before the cache finalizers and make the cache passes deliver the CPython finalizer set when a destructor registers a new object. Keep exact weak, save and register regressions. Resolve the older eager-cycle B0 discrepancies under the same guarantee, with both placements tested. A different contract would require an explicit decision. The separate older JSON package lookup issue should be recorded and fixed independently.
