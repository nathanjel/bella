# A174 • Async generator hook model review

Reviewed 7d922e83 against acce4729 with CPython 3.15.2. The tracked diff covers only the model, its cleanup tests, the callbacks program and its pipeline registration. Read CLAUDE.md first. Offline throughout, so no remote CI query. All review paths below are relative to val/a174 unless they name repository files.

The wrappers normally write to build/ and val/tmp. To contain those writes I used a git archive of HEAD in tree/ with copies of the supplied wrappers, links to the same interpreter and slot coordinator, a local TMPDIR and bytecode generation disabled. Seeded its private compiler cache with copies of existing runtime archives, members and preludes. The old model is a separate git archive of HEAD~1 refmodel in before/.

## Replaying A172

Ran val/a172/check.py and sample.py on the pinned interpreter, then modelcheck.py and model.py with -P -s and PYTHONPATH set to the repository or before/. Both HEAD comparisons are byte-identical. See check.{ref,head,old} and sample.{ref,head,old}.

| Observation | CPython and HEAD | Parent model |
| --- | --- | --- |
| Hook with raising `__class__` | True True | AssertionError then False True |
| Firstiter clears both and returns a marker | del first, del result | del result, del first |

All three lifetime runs continue with dropping, cached, del last, del frame. The old partial update had already published len. Its isinstance(firstiter, _Unset) could then execute user code. The identity guard and the independent counting change are both necessary. Keeping the successful result through the finally block allows both the model count and host reference to firstiter to go away first.

## Kept callbacks

matrix.py runs the standalone file and the HEAD cleanup test script with each model selected by PYTHONPATH. It splits traces by headers, checks the entire ordered list including repeated headers, and checks that the two CPython test traces concatenate to the standalone output. The same script selects the same rows for the parent model. See matrix.log and the individual traces.

* 312 CPython lines. Four classes (active `__class__`, `__eq__`, `__bool__`, descriptor `__call__`) × five ordered pairs (hook/partner, partner/hook, hook/hook, hook/1, 1/hook) × three forms (positional, mixed, reversed keywords) give 60 setter rows. There are 24 TypeErrors preserving len and abs, 36 drives and 12 descriptor bindings. The headers alone are ambiguous about invalid partners, so the comparison uses position and the installed identity flags too.
* Six more rows cross keep, clear and replace with return and raise. All six run the cached finalizer. There are nine result destructions, three on first use and six on drop. These are six distinct scenarios, replayed with three model ownership arrangements.
* Parent fails 9/60 setter rows (the valid ClassHook pairs). With host hooks and results, clear and replace disagree on both paths (4/6). With counted firstiter and host results only the two successful clear/replace rows disagree. With both counted all six lose result destructor events, and the empty-heap assertion raises AssertionError. HEAD matches all comparisons and passes the heap checks. The pipeline registration alone never imports the model. The regression against the parent is exercised by the cleanup tests.

## Source walk

Line numbers refer to the supplied CPython 3.15.2 tree and the HEAD model.

* Python/sysmodule.c 1439–1467 parses firstiter and finalizer, then validates finalizer first, skipping absent and None, before either write. Lines 1469–1493 save the old finalizer pointer, set finalizer, then firstiter. Omission leaves a slot alone and None clears it. Python/ceval.c 2572–2608 audits and uses Py_XSETREF with Py_XNewRef. Include/cpython/object.h 381–404 publishes before dropping the old reference. Dialect exclusion E-03 covers audit hooks, so I did not exercise the audit failure rollback. AsyncGenHooks.set_hooks at refmodel/objects.py 2993–3008 has the same two validation checks and store order. It drops the explicit count and deletes the host temporary for the old finalizer between stores. runtime/src/call.cpp 1661–1692 also validates both and assigns in that order.
* Python/bltinmodule.c 530 implements callable using PyCallable_Check itself. Objects/object.c 2179–2184 tests the type's tp_call. Neither binds `__call__` when checking. The compiled predicate in runtime/src/call.cpp 2032–2037 checks the class for instances. Include/refcount.h 255–308 and 417–430 operate on object counts without consulting `__class__`.
* Objects/genobject.c 1669–1702 sets the once flag, owns the current finalizer, holds firstiter over CallOneArg, drops it before the NULL check and drops a successful result. Lines 1705–1753 run initialization before making a driver, with the multiargument athrow warning first. RefAsyncGenerator._init_hooks and the driver factories at 3034–3072 follow that order. The finally releases firstiter on either path. A failed call propagates without releasing a result. Compare runtime/src/generator.cpp 492–518 and runtime/src/call.cpp 2020–2031, including unwinding the local firstiter on error.
* In this source the slot is named gen_finalize (Objects/genobject.c 108–135). It skips finished frames, uses the cached hook unless closed, saves and restores the pending exception, reports an unraisable error or decrefs the result and returns. Lines 1651–1656 visit that hook. Lines 206–232 clear weakrefs, finalize, check resurrection and clear the cache before the frame. The model stores those edges in that release order, reports through hooks.report and decrefs a successful result in _run_finalizer (3080–3092). The compiled invoke temporary dies in finalize_body (runtime/src/generator.cpp 378–390).

## Scope of the counting change

counting.py extracts the old function from before/ with ast and runs it against the same class identities as HEAD. This avoids comparing a value from one package to a class from another. For the type-only sweep it allocates instances with `__new__`, sets static explicitly on RefClass, and checks each class object, an instance and an instance of a fresh subclass. The ordinary section of counting.log has 145 equal pairs. The functional checks below exercise initialized instances.

| Values | Both predicates |
| --- | --- |
| RefObject including tagged instances, RefManagedBuffer, RefAsyncGenerator and _AsyncGenDriver | True |
| RefDict (including RefNamespace), RefWeak, RefModule, RefFunction, nonstatic RefClass | True |
| Static RefClass and Python class objects, even the counted types themselves | False |
| Model bookkeeping, descriptors, code, layout, sites, caches, GC, runtime, hooks, RefTable and RefShared | False |
| Integers including large and derived values, bool, None, UNSET, tag strings and oracle tuples, host containers, functions, types, ordinary instances and host-side Tagged | False |

Each target class uses the ordinary type metaclass. A true subtype already matched isinstance and still matches. For unrelated values the fallback to the instance's apparent class disappears. The nonstatic check still reads static only for a real RefClass after the other five families miss. refmodel/objects.py uses this predicate in incref, decref, release_held and the filtered traversals of RefDict, RefClass and RefObject. RefWeak returns no edges, and RefModule and RefFunction select their namespace edge directly.

There is a qualification to “except for a lie”. A truthful property saw six reads before and zero now with the same False answer. A raising property and a dead weak proxy formerly raised AssertionError and ReferenceError respectively and now give False. A proxy to a live model object, spec mocks and a host object advertising RefDict change from True to False. A live proxy to an ordinary host stays False. A real RefObject advertising an unrelated class stays True. These are intended consequences of counting the actual object. The three release/hold helpers on the host proxies leave the referent's model count alone.

Searched refmodel/ for `__class__`, `__getattribute__`, proxy and mock forms. No class property or Mock dependency there. The sole actual assignment in tests/test_cases.py 1981 changes the CPython control object's real type from A to B. The model changes its own cls field. The new tests load ClassHook and Result from the external callbacks file and require the absence of the old lookup. No preexisting test or self-check dependency found.

## Independent programs

prog.py uses the real sys hooks. runmodel.py imports the same program, supplies the model setter, getter and generator and explicitly releases each owned driver and generator. Its counted mode returns owned model markers from both callbacks. The 28 rows give the same 237 lines on CPython, C++ and both model configurations. prog.ref, prog.model and prog.counted retain the traces.

* Two publication rows start with before and an otherwise unreferenced Old. The destructor sees before and alternate, then the caller sees after and alternate. In the nested variant the destructor sets None and after, then the caller sees after and after. Only the outer firstiter write remains. The four flags in view test firstiter against before and after, then finalizer against alternate and after.
* Bad second argument, bad first argument and both bad give TypeError with before and after intact. A keyword-only update of finalizer preserves before. Clearing just firstiter preserves alternate.
* Each of three `__call__` shapes ran in each slot. A descriptor binds once, upon use. A class entry of None passes callable and installation, then produces TypeError on first use (retry yields 1) or an unraisable TypeError at finalization. An instance-only attribute fails callable and installation with TypeError. Neither predicted callable disagreement occurred.
* Sixteen rows cross static callback and ordinary method, clear/replace/keep/drive, return/raise. For clear and replace, destruction precedes the first result on success. A failing static callback releases the hook before the catch. A method's traceback keeps self through the retry inside the handler. Keep and drive retain the root until explicit reset. The original cached hook runs on suspended drop even after replacement or failure. Its result dies before the cache and before done. Reentry yields 1 inside the callback, then the outer driver or retry sees StopAsyncIteration. The closed generator skips the callback and releases its cache.

### Handled exception during release

A second observation on the failing path exposes a difference that the event order alone cannot show. context.py clears both hooks inside a static callback and reads `type(sys.exception()).__name__` in firstiter's destructor. contextmodel.py tests host and counted destruction. The successful controls and both failure cases run outside and inside a ValueError handler. last.py and lastmodel.py make the corresponding observation in a finalizer result destructor or unraisable reporter. The snapshots before/ and older/ select acce4729 and e260671e (the pre-step model) respectively.

| Observation | CPython and C++ outside / inside | HEAD model outside / inside | Parent and pre-step models |
| --- | --- | --- | --- |
| Firstiter destructor on success | NoneType / ValueError | same | same |
| Firstiter destructor on LookupError, host | NoneType / ValueError before catch | LookupError / LookupError before catch | NoneType / ValueError after catch |
| Firstiter destructor on LookupError, counted | NoneType / ValueError before catch | LookupError / LookupError before catch | same as HEAD |
| Finalizer result destructor | NoneType / ValueError | same | same |
| Reporter for raising finalizer | NoneType / ValueError | LookupError / LookupError | same as HEAD |

The C releases firstiter with an error pending at genobject.c 1694. That error has not entered a Python handler. The model runs `decref(first)` and now `del first` inside a Python `finally` (3046–3050) where the propagating LookupError is the handled exception. The host timing is fixed but the handled exception has changed. At 3087–3088 the reporter similarly runs inside an except. All reporters receive LookupError as the error being reported and all callers recover their prior exception state afterward.

handlers.log contains the relevant dis instructions from the pinned interpreter. The failure path pushes exception info before both firstiter releases. The finalizer handler pushes before report and pops afterward. Compare Python/bytecodes.c 4213–4226 (PUSH_EXC_INFO writes exc_info), Python/sysmodule.c 847–854 (sys.exception reads that stack) and Python/errors.c 1681,1747 (the unraisable path fetches the pending error and calls the hook with its details).

### Replaying the independent probes

From the repository root, use `PYTHONDONTWRITEBYTECODE=1` and the pinned interpreter. Run each of `prog.py`, `context.py` and `last.py` from val/a174 for the CPython control. For the corresponding model runs use `runmodel.py` (also with argument `counted`), `contextmodel.py` and `lastmodel.py`, setting PYTHONPATH to the repository root. For historical comparisons replace that search path with val/a174/before or val/a174/older. The context script emits host and counted blocks. The last script uses the report callback in place of sys.unraisablehook.

## Checks

All commands use .venv/bin/python. Before each build I checked df -h . and saw 98–99 GB available, above 60 GB. In addition to the private runtime cache I copied existing content-keyed standard library units into the private build while it warmed up. The new programs and test mains are built in tree/.

* -m refmodel.selftest --seed N passed on 174, 491, 773, 2026 and 9231. Each compared 5,040 operations across 84 worlds, with 1,273, 1,219, 1,249, 1,193 and 1,164 deaths respectively. Collection deaths are compared as a multiset. See seeds.log.
* conformance/harness.py verify --filter C-9-29_ reproduced 2/2 expectations on CPython 3.15.2 (verify.log).
* val/wmake.py object-test PY=.venv/bin/python matched the header, model and CPython in lockstep for 3,000 operations and 3,022 with cycles (objects.log).
* val/wtest.py refmodel/tests passed all 119 (ref.log). val/wtest.py pipeline/tests/test_async_generator_hooks.py refmodel/tests/test_async_generator_cleanup.py exited 0 with 13 passes and two xfails (hooks.log). Both x markers correspond to the only strict xfail parameters, LATE on L1 and L2, at evaluator shutdown. The callbacks test compares the exit status and both output streams on L1, L2 and C++ with CPython.
* The first val/wcase.py C-9-29_ run timed out during the cold build at 120 seconds (case.log). I added cached standard library lowerings to the private cache and requested a separate typed warm build before retrying the unchanged harness.
* After val/wbuild.py warm on the case, val/wcase.py C-9-29_ passed 1/1 (warm.log and case2.log).
* I copied prog.py, context.py and last.py into tree/ and used BELLA_ORACLE=off .venv/bin/python val/wbuild.py a174 for each. compare.py runs the binaries, checks status and stderr and compares the output to the pinned interpreter. For prog.py all 28 row comparisons and the complete 237-line trace match on C++, the host model and the model with counted results. For context.py and last.py the compiled traces match all eight CPython rows (compare.log). All three binaries exited 0 with empty stderr.
* object-test finished with status 0. ASan/UBSan lockstep matched on 1,020 operations without cycles and 1,042 with cycles. Both additional diffs were clean under the sanitizers, reentrancy against CPython and hidden state against the model. The working tree and index showed no tracked changes.

## Findings in order of importance

1. **Fix's • Host firstiter destructor sees the wrong handled exception.** When a static firstiter clears the roots and raises LookupError, the new `del first` at refmodel/objects.py 3050 runs the host destructor at the right point but exposes LookupError via `sys.exception()`. CPython and C++ expose None or the surrounding ValueError. Both older models destroyed the host hook too late but exposed the right exception. See context.py, contextmodel.py and context.{ref,compiled,head,before,older}.
2. **Older • Counted firstiter destructor has the same exception-state error.** The explicit release at 3049 already ran inside the failing finally in e260671e. The counted block of the same probe reproduces it on all three model revisions. The kept test observes timing alone.
3. **Older • Reporting a failed finalizer changes the reporter's handled exception.** The report callback at 3088 sees the finalizer's LookupError as active. CPython and C++ pass that error to the reporter while preserving None or the outer ValueError as active. See last.py, lastmodel.py and last.{ref,compiled,head,before,older}.

No step-specific finding. Both A172 defects are fixed. No compiled mismatch in the 36 independent rows.

## What I did not get to

Nothing outstanding in the requested checks. Remote CI was excluded by the offline instruction. I did not investigate the two known evaluator shutdown xfails or exercise audit hooks excluded by E-03.
