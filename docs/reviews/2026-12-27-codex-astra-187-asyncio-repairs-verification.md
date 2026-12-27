# A187 • Independent conformance review

**Hold.** The original reproductions pass within the allowed exit ordering. A187-4 is a shutdown abort. A187-2 delivers the wrong exception.

31d7c848 over 4c20c79e and 3d905e77. Read CLAUDE.md first. Local only, no nightly query. Pin 3.15.2. First disk check 136 GiB free. Private source copies, build products, caches and temporary files under val/a187, original slot gate via symlink.

## Integration and original programs

Read both reviews, the worker accounts, git show HEAD~1 and HEAD~2 at both resolutions, and the final diff. 3d905e77 deferred both exports in fill and moved the four type constructions and two public dict inserts to exec. 4c20c79e's sole new state insertion at fill's end supplies the entry exec now finds. There is no second construction. The old native-stop expectation stays gone. The extracted _build still compiles the same fixture, native is eighth on loop, and 23 release plus 34 reentry rows follow.

Original sources copied unchanged into p. logs/NAME{.ref,.h,.h.diff} are complete traces and unified differences. logs/originals gives both statuses, reference line count and stderr lengths. All eight comparisons exit 0 with empty stderr.

| A186 | Evidence at HEAD | Result |
|---|---|---|
| 1 | effect debug (2 lines) live False / made False. order (12) includes debug, -debug, truth, -debug-result and the failing truth case. | fixed |
| 2 | effect soon (2) made False / ready True. order drops method then handle, then cb/ctx on transfer and ctx/cb on late call. | fixed |
| 3 | edges closed (3) StopIteration NoneType then two RuntimeError StopIteration. Both empty constructors in drive take the error path. | fixed |
| 4 | edges throw (2) before restore True / True True. drive sees watch False before explicit restoration. | fixed for this case |
| 5 | edges meta (4) check / E True twice. normalize (18) check True for each of result, next and await. Accept keeps identity, reject wraps the original, raising gives LookupError. | fixed |

drive lines 1–140 identical including traceback line lists, all warning categories, ownership tests and tasks [12, 12]. Lines 141–143 CPython del future / del future / del sent, compiled del sent / del future / del future. Also present in A186. Same finalizers for the traceback cycles. Permitted order under D-04 and D-07. Every other file byte-identical.

## Coverage ledger

Numbers are HEAD runtime/src/asyncio.cpp lines. C means calls.txt, D delivery.txt, B binding.txt, R releases.txt, X reenter.txt. A tick means the named kept input actually reaches the operation. A plus marks an independent supplement under p/. Fixed native operations are separated from dispatch to user objects. Task's unimplemented methods and the step wrapper have no Python body on this leg.

| Site | Row or supplement | Order checked |
|---|---|---|
| 28 truth of Task eager_start | + sites, invalid bool return before native stop | bool callable, returned object, flag, coro |
| 200–201 cached policy and dynamic get_event_loop | ✓ C policy, R policy | method then policy then loop for discarded return. Cached getter survives. |
| 232 cached InvalidStateError | ✓ C reenter, + errors invalid_fail, invalid_ok | rejected constructor return dies before invalid state call. String passed to cached class. |
| 241 and 247 cancellation class, delivery | ✓ C cancel_empty, cancel_make, cancel_exception, cancel_wrap, + errors other_yes/no and plain | message retained, no check on manufacture only, otherwise check method before truth before answer, then optional reconstruction |
| 253–255 stored exception delivery | ✓ D yes/no/raise/stop/fail/bad_repr, + errors | instance, checker and constructor, repr and note below |
| 261–285,408 call_soon | ✓ C soon, late, tail, copy | method before handle before first cb and ctx. Late temporaries go ctx then cb. Tail detached as a batch. copy_current_context is native. |
| 307–310 get_debug, truth, cached extract_stack | ✓ C debug, stack | callable before truth before answer, stack result retained by Future |
| 336–340 call_exception_handler, unraisable | ✓ C handler, + order handler, sites hook | ignored result before callable here, context retained through both, hook on failure |
| 354,366 exception class, fixed StopIteration wrapping | ✓ C exception/reenter, + sites invalid and stop | recheck state, drop rejected result, otherwise transfer. RuntimeError constructor fixed. |
| 434–457 callback equality and truth | ✓ C eq, tail_eq, + sites pair (single tail) | comparator before truth before result before matched pair or caller's target |
| 473–489 waiter conversion/add/discard and frozen view | R future_* uses non-native arguments only. + sites one/two/three/frozen/discard | new then existing hash at promotion, method before number, comparison before truth before answer. Single view hashes, set view copies. |
| 505,520,539 iterator | ✓ D empty/object/closed/thrown/finished, throw traces, redirect and C throw_check, + throw, sites warning | fixed StopIteration constructors, warning hook, subclass check, class call and release below |
| 583 cached repr | ✓ C repr | retained helper, result to caller |
| 635,647 blocking and log stores | + sites | bool callable before argument |
| 673–691 conflict formatting | ✓ R each enter/leave/swap wrong and running | loop or requested then current for conflict, method before returned text. Successful swap has no repr. |
| 706–711 eager set, weak add/discard | ✓ R eager-* collisions, add/discard, weak-* | hash and comparison as above. Weak callable, ignored result, argument. |
| 718–720,727–736 all_tasks | ✓ R iterate, effect, weak/eager-owner/fallback/match | eager snapshot then weak iterator, length, next, release iterator. done method then answer (identity only) before get_loop or _loop. Owner held through insertion. Snapshot before loop. |
| 831–869 module entry points | ✓ R getters, current_task, future_*, task transitions, X all four registries/slots and crossovers | remaining transfers by identity, no extra callable. Slot replacement before decref. |
| 884–909 imports and cache-fetching getattr, WeakSet constructor | ✓ C hook and R policy/add/discard/iterate | import hook and descriptor access during initialization. WeakSet method before stored result. R prints each retained helper's final release. Task helpers only cached. |

## Source cross-check of shutdown

call.cpp finalize_at_exit clears running loop then task, then firstiter and finalizer and current context. Later it clears eager tasks before the final collection, then clears asyncio caches before gc lists, warnings and sys. asyncio.cpp 144–161,184–186 uses unions with empty destructors for both static owners. No implicit map or Running destructor releases a program object. 772–816 empties eager once and once more if repopulated. Weak and policy entries are usable through collection. Each node is extracted before dropping package, extract_stack, future_repr, get_event_loop_policy, iscoroutine, task_get_stack, task_print_stack, task_repr, invalid_state_error, cancelled_error, weak registry, coroutine_types and context_kwname. Empty eager set dies with node. Nonempty last-round eager set relinquishes ownership without a decref. A refilled running slot also stays. Four raw class pointers name immortal runtime types. Compare C module_clear 4236–4276, which clears type refs and revisits thread slots too. No unconditional third eager drain is justified by X chain.

Syntax run finished. All 42 runtime/src/*.cpp exit 0 individually, one -Wignored-attributes warning at staged.cpp:274. See logs/syntax.

## Error delivery audit

Compare Python/errors.c with generator.cpp 741–771, create_exception at 188, call.cpp 855–873 and core.cpp 1537–1571.

* 152–164. C receives a class at both accelerator SetObject sites. Bella's unset class at asyncio.cpp 255 is shorthand for the actual class of a checked exception instance at C 987. It does not represent a C NULL exception. Cancellation supplies the cached class at 247 (C 750), checks real exception ancestry and uses SystemError for a bad class.
* 165–172. Ordinary exact class with exact type metaclass has a correct fast path. Otherwise instance values go through object_issubclass even for the same class. Failure escapes before any normalization note. A non-boolean answer goes through truth after its bound callable has been released. For a different returned class the hook can accept that object or require a new construction.
* 173–181. No explicit XINCREF in the helper. In the two uses the Future holds its stored exception through the call, or the cancelled_error temporary spans the full expression. The C++ exception travels separately from the active handled exception. create_exception invokes with no args for None, splats a tuple and otherwise uses one argument. It checks BaseException on return.
* 182–195. PyError holds the original failure while repr runs. A repr failure uses the unknown placeholder. add_note goes directly to BaseException like Objects/exceptions.c 4646. Failed note addition is ignored, the original error is rethrown. Check the formatting detail below.
* 196–198 and 199–240. Success uses the replacement, if any. raise_here chains to the handled exception, cutting a back edge. Existing traceback travels with the exception. Before delivery the stored traceback is installed on the original and the Future's saved slot cleared. No copying of that traceback onto a separately constructed replacement.
* Direct uses are Future.result and Future.exception on cancellation, and result on stored error including FutureIter sends and next via result. exception on stored error returns it. _make_cancelled_error only constructs. throw transcribes NormalizeException/Restore, not SetObject. Both explicit PyErr_SetObject sites are represented. The indirect one via PyErr_SetString at errors.c 294–301 matters for a program-supplied InvalidStateError (C 638,660,671,765,970,1013,1026). Future::invalid at 232 bypasses the helper. Fixed builtin errors, detached SetNone and successful public next's StopIteration value use separate fixed constructors.

## Iterator mechanics

FutureIter_am_send 1825–1877 holds the Future during the call. A missing owner sets StopIteration and returns PYGEN_ERROR. Only a successful result is PYGEN_RETURN. In generator.cpp the normal return still passes via returned and g->sent. The added branch is inside the PyError handler. It checks the actual delegate against known exact FutureIter classes, pops it and propagates the error. A StopIteration leaving the generator reaches gen_uncaught. Other delegates retain the value-fetch branch. A previous successful next does not detach this iterator.

FutureIter_throw 1900–1973 compared to generator.cpp 774–807. Reject keyword/count first, warn on 2/3 args, validate traceback before target, reject a separate non-None value for an instance. Failed validation or a warning promoted to error leaves attachment. A class uses the instance's actual type on a positive subclass check, otherwise constructs. For instance input only, save the existing traceback if none supplied. Clear the future before Restore. A different-class constructor result causes a second construction after release (errors.c 69–85). Only a non-null traceback is then installed. On the first construction or check failing, C fetches type/value/traceback with fallback to explicit traceback and restarts normalization (errors.c 398–497). Bella catches and saves the error and traceback once.

## Kept test result

logs/tests shows 68 dots at [100%], logs/suites tests 0. No xfail or skip. A182's programs are absent here. These are the specified kept substitutes, with relevant CPython and HEAD output identical.

| Original | Row | Events on both |
|---|---|---|
| A182-1 | X eager cycle 1 | end / first / last / A0 / B0 |
| A182-2 | X loop plain 1 | end / first / last / A0 |
| A182-3 | R effect | drop method / drop result / present True |
| A182-4 | R add, discard | call add / drop add / drop added / drop argument and call discard / drop discard / drop discarded / drop argument |

All four fixed on those inputs. X only sorts by loop within the trailing region for weak count 2, retaining each loop's order. No normalization on the four comparisons above. Native execution and the eighth loop row passed. I also checked the original cherry-pick f90e847e. Its state insertion in fill replaced the old lookup at the old type-construction site, and it still had the previous native-stop assertion. Both integrations here correctly retain 3d905e77's changes.

B and the 18 C paths and D passed. The two item sweeps passed (801 and 9). wrapper_send checks bad counts or keywords with the wrapper's own qualified name and dispatches a valid call directly to coro_send. I left the supplied fixtures' internal diagnostic comparisons intact. New probes report types, names, order and predicates only.

## Supplemental findings

**A187-1 • Error delivery, HEAD repair incomplete, medium.** p/errors.py, row text. A stored exception's metaclass rejects it. Reconstruction raises the program's ArithmeticError. Its original argument's repr returns a str subclass implementing __str__. After check Failure / drop method / truth / drop answer, CPython prints repr / str / drop text, Bella repr / drop text. Both print ArithmeticError False True False True True True False. The note predicates (present, raw, unknown, override) are True False False True on CPython and True True False False on HEAD. generator.cpp 760 copies the text directly, losing a synchronous Python call and using the wrong note. Python/errors.c 129–148 formats via %S after repr. Preserve the repr object through conversion and honor failures while keeping the original exception. Prior to this repair the stored exception bypassed normalization entirely.

**A187-2 • Iterator throws the wrong exception, high impact for a narrow case.** p/throw.py restart rows for each of 1, 2, 3 arguments. Restart.__new__ raises Inner and enables its metaclass hook in finally, separating the restart from the original raise. CPython prints restart / detach True / AttributeError False False False False True. HEAD prints detach True / Inner False False False False True. Both exit 0. NormalizeException must retry with the fetched exception before detachment, retaining the traceback fallback and recursion limit. HEAD~1 also prints Inner without restart for all three arities. Its exception_of catch already skipped the retry, exposed to FutureIter by the Future step. This is a hole in the rewritten function even though simpler failure cases work.

The other 33 throw rows agree. A single instance or instance with None retains the old traceback over a destructor that clears it. An explicit third traceback wins. A matching instance supplied to a class has no such implicit save. Redirect prints make 0 (or make 2 for the tuple) / detach True / make 1, then KeyError, or ArithmeticError if the second call fails. First-call failure prints fail 0 or fail 1 / detach True / LookupError. A rejecting check constructs E. A raising one delivers OSError. Bad targets, separate values, bad tracebacks and warning errors preserve attachment. See logs/throw.h.diff and the full reference.

**A187-3 • Missing normalization note on invalid state, low, Future step.** p/errors.py row invalid_fail replaces the cached InvalidStateError with a subclass whose constructor raises OSError. CPython and HEAD print invalid / OSError False False False True True True False, followed by note True False False False vs note False False False False. Use SetObject semantics with the message string at Future::invalid (232). The class returning a ValueError instead agrees. The separate p/invalid.py confirms the same missing note at HEAD~2, HEAD~1 and HEAD, all exit 0. This older route did not change in either repair.

Other errors.py modes agree. The accepting check preserves identity and extends the old traceback with context set to the outer RuntimeError. A rejection or failed check leaves the original's restored traceback and prior context intact. A raised check or failed truth gives KeyError or IndexError without a note. Constructor failure and repr failure give the appropriate normal or fallback note, a non-list notes attribute preserves the original failure. A cancellation class returning ValueError can accept it unchanged or construct again with one argument. An initial tuple result causes a second call with two arguments.

**Call-site supplements.** p/sites.py matches 175 lines, exit 0 and no stderr. In particular eager truth releases callable / nonbool / flag / coro before TypeError. Both field setters drop bool then arg. The one-element view hashes once, conversion hashes twice, later collisions drop eq / truth / ans, the frozen set copy uses stored hashes, missing and third arguments die before remaining waiters. Pair target dies after both equality outcomes. A bogus exception-class result dies before TypeError. Handler drops answer then handler. Warning drops answer then Future before the catch. Hook drops answer before hook. All agree.

**Shutdown after cache detachment.** p/exit.py early NAME runs each function from the running loop's destructor. All 15 agree. late NAME uses a substituted WeakSet that retains its argument until cache release. Each process prints end / enter, then the table result and leave on a normal exit. See logs/exits and logs/exit*. Seven late calls use only thread state. Eight look up the extracted node, stop after enter with exit 70 and the precise name _asyncio module state after module_clear. All CPython exits are 0. This is the intended guard added at HEAD~1, a narrow remaining shutdown difference on a strong replacement registry. No undefined read observed.

| Names | Early both | Late CPython | Late HEAD |
|---|---|---|---|
| _get_running_loop, _set_running_loop, current_task | returned NoneType | same | same |
| get_running_loop, _enter_task, _leave_task, _swap_current_task | RuntimeError | same | same |
| get_event_loop | TypeError | TypeError | 70 |
| all_tasks | returned set | returned set | 70 |
| _register_task, _unregister_task | TypeError | returned NoneType | 70 |
| _register_eager_task, _unregister_eager_task, future_add_to_awaited_by, future_discard_from_awaited_by | returned NoneType | returned NoneType | 70 |

## Delegation and binding measurements

p/allroutes.py all 60 rows identical CPython/HEAD, exit 0. Direct await, types.coroutine yield from, await of that bridge, list comprehension and asynchronous generator expression, driven by send and by asyncio.tasks._PyTask. Direct task construction on the generator itself is rejected with TypeError on both. The indirect path exercises that delegation in a task. Empty, close, detached by throw and an attached exception whose check raises StopIteration give RuntimeError StopIteration True on all nine usable routes. A ready Future and one previously consumed by next both give 9 or [9]. HEAD~1 incorrectly returns None or [None] for detached cases and misses the check on the attached error. The initial routes.py run left a generator expression for implicit async closing, reaching the native Task boundary on both compiled revisions after 39 rows. allroutes.py closes explicitly and sets the Python factory.

In addition to wtest I combined the supplied two sweep expressions into p/sweep.py. 810 row markers, 315839 stdout bytes each, raw cmp equal, exits 0 and stderr empty. No other driver regression seen. This also covers the former nine-row wrapper arity split.

runtime.hpp 111 and types.cpp 231–240 give Builtin a default Ordinary tag. The prelude and mark_cmethods select CMethod, preserving builtin_method presentation. Only asyncio.cpp 595,605–606,613 register FutureQuery. bind_future_method 753–758 rewrites exactly those four function pointers for an actual binding, without testing an owner name. The descriptor still uses Future, the bound query uses the receiver qualname. B checks both forms including nested Child. sites.py verifies the four against seven neighboring methods, method types and self, and an unrelated list subclass named Future in _asyncio whose done aliases append. No spillover seen.

Callgrind 3.28.1 Ir, delta divided by N, no wall time inference. p/bind.py N=20000, p/perf.py ready N=2000. Emitted main C++ byte-identical across the compared revisions for each program. Checksums True on all ten runs. Inclusive costs overlap. logs/stats, generated by stats.py from *.cg and *.incl.

| Program | Revision | Ir N | Ir 2N | Ir/turn | Inclusive per turn |
|---|---|---:|---:|---:|---|
| bind | HEAD~2 | 52226727 | 75913773 | 1184.3523 | bind_builtin 197.666 |
| bind | HEAD~1 | 52232385 | 75915539 | 1184.1577 | bind_builtin 197.638 |
| bind | HEAD | 51902685 | 75188750 | 1164.30325 | bind_builtin 179.290 |
| ready | HEAD~1 | 225086196 | 228115736 | 1514.770 | delegate 730.9935, future_iter_send 118 |
| ready | HEAD | 225074042 | 228011296 | 1468.627 | delegate 730.9935, future_iter_send 118 |

HEAD~2 already contains the slower name check. HEAD saves 19.85 whole-loop and 18.35 inclusive instructions vs HEAD~1, consistent with A186's pre-Future 74e7be43 measurement of 1165.97 and 179.01. Ready totals include process startup variation. Both revisions have exactly 1462402 then 2924389 inclusive delegate instructions and 236156 then 472156 for future_iter_send. Incoming __cxa_throw calls 107 at each length on both builds, zero incremental throws. No additional cost measured in that step.

## Shutdown findings beyond the named reproductions

**A187-4 • Process abort, blocking.** p/ordinary.py uses the normal registry. The loop's finalizer stores an object on sys whose finalizer retrieves a pending Future's result. The sys clear after clear_asyncio_caches can run this code. p/latefuture.py instead releases the last owner from a substituted registry while clearing the cache, using LookupError for the invalid state. CPython finishes both programs. HEAD stops in C++ termination with ModelError, shell status 134, in both.

| Program | CPython stdout | HEAD stdout |
|---|---|---|
| ordinary | end / early / late / InvalidStateError / leave | end / early / late |
| latefuture | end / enter / LookupError / leave | end / enter |

Both programs match CPython exactly on HEAD~2 (exit 0). Both abort on HEAD~1 and HEAD (134, identical stdout and ModelError). This regression is from the first repair round, independent of HEAD’s error-delivery changes. See logs/more.

The checked module lookup at 157 is never reached. Future::module at 226–229 scans the live map and throws ModelError on a miss. clear_asyncio_caches has already extracted the node, so a valid Future becomes an internal failure. Preserve usable state while program finalizers can need it or at minimum route this miss through the named shutdown boundary. A named stop would contain the failure, with conformance still open. No evidence of an undefined read is needed to reproduce this termination.

**A187-5 • Finalized object set, medium, rare reentry.** p/cyclic.py is the kept eager cycle 1 row with either an initial self-cycle or a running-loop token sharing the class. These reproduce the design concern in w126. All statuses 0. D-04 and D-07 permit reorderings. D-07 still specifies which objects run. D-19 explicitly excludes program objects owned only by native state.

| Argument | CPython | HEAD~2 | HEAD |
|---|---|---|---|
| self | end / first / last / A0 / B0 | end / first / last / A0 | end / first / last / A0 |
| held | end / first / last / D / A0 | end / first / last / D / A0 | end / first / last / D / A0 / B0 |

Self is an older A182-class residual. A0 only becomes collectible during the last collection and B0 has no further collection. Held is a regression of the HEAD~1 double drain. The running token changes CPython's reachability via class defaults holding accelerator functions. Bella still discards B0's root before the last collection. A constant number of set clears cannot model both cases by itself. Retain the chain controls when revisiting registry reachability.

## Execution record

Paths below relative to val/a187 unless repository paths are given. Local GCC 16.2.1 development host. I used the supplied .venv and unmodified wbuild, wtest, wcase, wrun and spawn_start in an isolated copy with slots.py linked to the shared gate. Private build caches seeded from existing keyed objects, no old program binaries. For r1 and r2 I restored each changed runtime file from git show HEAD~1:PATH or HEAD~2:PATH. No compiler Python code changed in these two revisions. Older builds were only for probes and profiles, with the same test inputs. I used TMPDIR here, PYTHONDONTWRITEBYTECODE=1 and PYTHONHASHSEED=0. df -h . before builds, at least 122 GiB free in the recorded checks. Private build trees and programs removed. p/ retains sources and emitted main units, logs/ retains outputs, diffs, raw profiles, and command results. The small shell drivers document the runs against the temporary trees.

* Reference .venv/bin/python -P -s p/NAME.py [args], compiled BELLA_ORACLE=off .venv/bin/python val/wbuild.py TAG p/NAME.py then p/NAME-TAG [args] from the appropriate paths. h = HEAD, r1 = HEAD~1, r2 = HEAD~2. logs/build and logs/originals for bind, perf, effect debug/soon, order, drive, normalize and edges closed/throw/meta. All eight differential pairs 0/0. Seven exact and one permitted ordering.
* logs/many, sitesbuild, build2, exits, finalchecks, routebuild and routebuild1, baselines and more record the additional programs. sites 175/175, allroutes 60/60 and sweep 810/810 agree at HEAD. throw, errors, invalid, exit, cyclic, ordinary and latefuture differences above. The initial routes run stopped at the native Task boundary, replaced by allroutes. The r1 errors run stopped at the tuple-returning cancellation class after its earlier comparisons (70, sys.excepthook boundary). Hence the separate invalid.py subset. r1 throw and allroutes exited 0 with differences. The combined sweep was checked with cmp on both streams. New comparisons use names and predicates, including the owner prefix for binding. The supplied sweep retains its own full comparison.
* PYTHONHASHSEED=0 valgrind --tool=callgrind --callgrind-out-file=FILE p/bind-TAG N or p/perf-TAG ready N, followed by callgrind_annotate --inclusive=yes --auto=no --threshold=100 and stats.py. logs/old and logs/originals, ten True.
* .venv/bin/python val/wtest.py pipeline/tests/test_{asyncio_future,asyncio_running_loop,asyncio_import,async_item_path,async_generator,aiter_anext,types_coroutine,shims}.py — 68 passed [100%], exit 0.
* .venv/bin/python val/wcase.py PREFIX — logs/suites. C-7-131_asyncio_import.py 1/1 passed, C-7-132_asyncio_running_loop.py 1/1 passed, C-7-133_asyncio_future.py 1/1 passed, C-9-30_asyncio_future_iter.py 1/1 passed, C-9-29_async_generator_hooks.py 1/1 passed.
* g++ -std=c++23 -fsyntax-only -Iruntime/include -Iruntime/vendor/mimalloc/include FILE for every runtime/src/*.cpp — 42/42 exit 0.
* Not run — absent A182 original programs, unrelated excluded findings, hosted evaluator legs, full suites or corpus, lint, targets, sanitizers, remote CI or external queries. No external dependencies installed or fetched. No tracked changes or git state changes.


## Verdict

**Hold.** Fix the new shutdown abort first (A187-4), including the ordinary sys-held finalizer. Ensure late lookups cannot escape as an internal error. Complete the normalization restart before detachment (A187-2), preserve the conversion call and note on failure (A187-1), and use the same normalization semantics for invalid state (A187-3). Resolve the changed finalizer set in A187-5 against D-07, including the new extra B0 in held. Add these probes to the kept coverage. The original nine reproductions, the two integration resolutions, wrapper arity, delegation and binding cost otherwise pass.
