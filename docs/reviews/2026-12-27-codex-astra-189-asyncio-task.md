# A189 · Native Task conformance review

Review target 104d58f2 on 4c20c79e, tested after integration at 2601c1d3. Only integration of c7f27142 and 2601c1d3 in scope. Read CLAUDE.md first. Offline throughout, so no remote CI query. Reference interpreter reports 3.15.2. Initial disk check 111 GB available. Evidence below is relative to val/a189/.

**Verdict — changes needed.** Four reproducible compiled differences in the native Task step, including an incorrect cancellation outcome and lost finalizers. A189-2 and A189-3 concern the same choice of when to unregister a task. I found no regression attributable to either hand merge. The normal library programs and conformance cases pass.

|ID|Scope|Observable consequence|Reproduction|
|---|---|---|---|
|A189-1|Step, high impact|A task is cancelled instead of returning 9.|edge.py reentrant|
|A189-2|Step, reentrant observation|A cancellation message's destructor misses the registered subclass.|edge.py retire|
|A189-3|Step, explicit base completion|Failed completion removes a new registration.|edge.py late|
|A189-6|Step, high impact at exit|Even an unrelated global marker can lose its finalizer after one custom coroutine.|shutdown.py drop|
|A189-4|Older compiled and L2 behavior|Explicit raise misses a metaclass call compiled and adds calls on L2.|history.py meta|
|A189-5|Older compiled shutdown|Cached helper finalizers run with normal output unavailable.|history.py helpers|

All probes and their transcripts are in this directory. A .pyout file is the reference, .cpp without the -cc suffix is the compiled program's stdout, .l1 and .l2 are evaluator output, and .old indicates the pre-step revision. The -cc.cpp files are emitted code. Empty .err files indicate silent stderr. The exact commands and limitations are at the end.

## Setup and source checks

Used git archive HEAD into head/ with copies of the five val wrapper/support files, links to the existing interpreter and build slot locks, and private copies of content-keyed build inputs. This confines even build caches, TMPDIR and test binaries to the review directory. See env, build, compare and gates. step.diff captures git diff HEAD~3 HEAD~2. Used the supplied Modules/_asynciomodule.c and Modules/clinic/_asynciomodule.c.h. Lib/asyncio is absent from that source subset. Read tasks.py, base_tasks.py and coroutines.py from the installed 3.15.2 instead.

* Clinic 902–974 parses a single positional-or-keyword coro, four keyword-only options and converts eager_start before entering the body. C 2313–2407 first calls future_init (already-initialised guard at 501), sets the task bit, checks the cached coroutine predicate, copies or checks the exact context, resets cancellation fields, installs coro and name, calls call_soon, then registers. Compared with asyncio.cpp 724–763. The assignments into initially empty context/coro cells are guarded by future_init even if a previous attempt failed after installing the loop. A failed name conversion clears the previous name during init, unlike set_name. Named tasks skip the default counter and get_name formats the counter lazily. imports.cpp retains the original Context identity.
* Compared C 2411–2529, 2592–2679, 2711–2922 and 2986–3019 with the task cells, type builder, cancel and finalize. Cancellation clears traceback logging even on a finished task, increments before calling the waiter, falls back to _must_cancel and the message on refusal, and uncancel rescinds only at zero. Task.result and exception use inherited Future logic. The pending handler is looked up separately, remains live across result disposal and is followed by Future finalization. On death the native registry is borrowed. The hook runs after the opportunity to resurrect. C clears the inherited state then coro, context, name, waiter, visiting context before coro. The Python class has its own field and callback order and uses coroutine.send directly. I used the native C class as the oracle.
* Compared both diffs around generator.cpp 741–815. The native send entry still dispatches to coro_send_ex/send_ex with the returned flag. The adjacent raise_exception_object and future_throw_exception(Args, Obj&) retain separate normalization and iterator detachment. Compared types.cpp 229–242 and asyncio.cpp 879–907, 1223–1246. The release-pointer test was replaced by the binding flag. All twelve task entries carry FutureQuery and all twelve have a corresponding dispatch case after the four Future checks.
* C 3067–3196 and 3198–3443 distinguish return, cancellation, other failures, bare yield, self, the two exact native types, and the attribute protocol. Only protocol errors constructed by task_set_error_soon are sent back on the next step. Failures looking up or installing a callback escape. The native fast wakeup (C 3536–3594) passes stored exceptions straight to the step. The regular path calls result and discards its value. Non-eager Task never calls context.run or coro.close itself. The scheduled handle enters the context. Closure on unsuccessful creation belongs to the library or to coroutine finalization.

## Differential probes and kept tests

* binding.py is generated by genbind.py so each direct call really has method-call syntax. It catches TypeError and extracts only the qualified name. All 96 rows match across CPython, compiled, L1 and L2. For each of result, cancelled, done, set_result, set_exception, cancelling, uncancel, _make_cancelled_error, get_name, set_name, get_coro and get_context, the exact receiver gives Task.method in all four forms. For Sub, t.method(1,2) and Task.method(t,1,2) give Task.method. Saving t.method or Task.method.__get__(t,Sub) gives Sub.method. No binding regression in the merge.
* life.py matches all 172 lines, both processes successful with empty stderr. Fresh properties log lookup by method name and print on destruction. Debug drops the method before testing the result, then drops the result. Both step and wakeup scheduling drop the method before the handle. First scheduling observes an unregistered task and subsequent scheduling a registered one with the same context. The duck waiter drops the get_loop, add_done_callback, cancel and result callables before the caller disposes of their results. The direct cancellation case tests truth before dropping its answer. The send and throw properties die before handling the yield or completing the task. There is no implicit call of the custom close. The pending report has keys message, task in order. The returned object dies before the handler, unlike the method calls. Failure goes to unraisablehook with ValueError and object None. A failing first schedule reports an unregistered task. The callable survives through the failed call's traceback. Quiet disposal suppresses the report.
* Tests through wtest.py completed with 41 passed, 2 xfailed. Both expected failures are test_hosted_exit in test_async_generator_hooks.py, the hosted late callbacks after evaluator module clearing. All four syntax-only g++ invocations exited 0. Six prefixes on both evaluator harnesses gave 12 runs of 1/1 passed.
* Five separate CPython runs apiece of C-7-134 and C-7-135 gave byte-identical streams. The first uses ordered task creation and callback insertion, lengths, set equality, and fixed repr for errors. The second runs one lost task at a time and explicitly collects, prints sorted keys and a fixed loop diagnostic. Its exception arguments come from supplied cancellation strings or the empty KeyError. No clock, address, unordered task dump, exception wording or native coroutine repr in those comparisons.
* The isolated stop rows hold exit 70 and the specific eager-start and native eager-registration names, coroutine.cr_frame for repr and the two stack helpers, and traceback.tb_frame for unrestricted failed custom-coro stack reads on Task and Child. For the latter, limit zero avoids the traceback walk. With a native coroutine even the initial hasattr in _task_get_stack or _format_coroutine can stop. A native task's self/foreign-loop/nonblocking/generator error, invalid entry/leave or already-done step can reach the same boundary through formatting. The shim's isolated unittest runs in debug mode. Handle creation calls sys._getframe and pending reporting during unwinding can format the task. Its held visible stop coroutine.cr_frame passed.

## Confirmed findings

The following three rows ran as separate processes of edge.py generated by combine.py from the short standalone sources. All six processes exited 0 with empty stderr. These are compiled semantic differences in 104d58f2. The touched lines are unchanged in the integration commits. The same native-task programs cannot execute on HEAD~3, whose task constructor explicitly stops at _asyncio.Task.__new__. The findings do not depend on frame access or eager execution.

### A189-1 · High impact · A waiter's cancellation result lives across the flag change

Run edge.py reentrant (standalone reentrant.py). A task cancels itself while running, then awaits a Future subclass. Its cancel accepts the first request with a truthy answer whose destructor makes a second request. The waiter declines that one. Completing the waiter normally gives different task outcomes.

|CPython|Compiled|
|---|---|
|request first|request first|
|bool True|bool True|
|drop True|drop False|
|request again|request again|
|waiting False 2|waiting True 2|
|answer 9|cancelled|

At asyncio.cpp 1042–1045 the Ref named cancelled remains in scope when _must_cancel is cleared. In the C attribute path around 3370–3395, PyObject_IsTrue is followed by Py_DECREF(r), then the accepted request clears task_must_cancel. Both see two requests. In C the outer operation clears the flag left by the destructor. In Bella the destructor sets the flag after the clear and the next step throws CancelledError into the coroutine. A truthy result with a finalizer suffices to observe the bit. The additional request makes this a wrong final result. Direct Task.cancel has its own scope and did not exhibit this error.

### A189-2 · Compiled behavior · The task disappears during disposal of its cancellation message

Run edge.py retire (retire.py). An overriding done prints query and returns False. The task calls cancel with a fresh message, then raises CancelledError. Its message destructor asks whether the cancelled task is still registered.

|CPython|Compiled|
|---|---|
|query|no line|
|drop True True|drop True False|
|after True False|after True False|

C future_cancel 862–880 changes the state, replaces the message, then calls future_schedule_callbacks which unregisters at 437–442. A subclass is still submitted to done during message disposal, even though its actual status is already cancelled. asyncio.cpp 1137 unregisters before future_cancel. The lazy completed() filter at 625 and 653 would also hide the task during that interval even without the explicit removal. A correct boundary must account for completion via the base Future descriptors too. No GC or shutdown is involved.

### A189-3 · Compiled behavior · A failed second completion removes an explicit registration

Run edge.py late (late.py). While executing, a subclass completes itself with Future.set_result, explicitly registers again, checks membership and returns. Its done override returns False. Both loops report InvalidStateError from the already completed task.

|CPython|Compiled|
|---|---|
|inside True|inside True|
|error ['message', 'exception', 'handle'] InvalidStateError|error ['message', 'exception', 'handle'] InvalidStateError|
|after 8 True|after 8 False|

C future_set_result rejects the second completion before scheduling and therefore leaves the new registration in place. asyncio.cpp 1152 removes it before the state check in complete. The same premature removal is present on the exception branch at 1140. This is a second consequence of choosing the step as the removal point. It occurs even with no finalizers. Explicit re-registration is also exercised by the kept lifetime test, but there the step never runs again.

## Interpreting lifetime differences

D-04 allows “reference cycles are collected at a different moment and their members are finalised in a different order among themselves, and the callbacks of weak references to them are called in a different order”. Its note retains “weakrefs cleared, finalisers, resurrection check, clear”. D-07 covers “the order in which objects still alive at exit are finalised, and the step of the exit at which each finaliser runs (what it finds of its module's globals, sys and the builtins), never earlier than CPython's: a finaliser finds at least what CPython's finds” and specifies “which objects are finalised is CPython's”. It reserves the single-underscore rule and says “whether a weak reference's callback runs at exit follows the order”. D-19 says “the runtime's own module objects are immortal” but explicitly says “An object of the program's that only such a module's state holds ... is not this entry but a defect”. I compare exit membership separately from ordering and use an os.write bound as a default argument so that loss of sys.stdout cannot hide a finalizer. None of these provisions excuses differences during reference-counted cancellation or task completion.

## Step matrix

branches.py matched exactly (560 lines, exit 0 on both, no stderr). Thirty rows run twice, once requesting cancellation from inside the step. The script prints sorted membership and context in the coroutine and after each callback, pending waiter and flag state, wrapper return or escape, task result or exception class, context, cause and suppression, cancellation count, post-step cancel response, context identity and reports. The small loop's turn function explicitly forwards ordinary callback failures to its handler and records SystemExit and KeyboardInterrupt separately. Its context keys are chosen by the driver. extra.py actual independently checks the library handle's own reporting. Results include the following.

* Return 7 becomes cancellation with an outstanding request. A chained KeyError retains LookupError and ValueError as context and cause. An escaping StopIteration subclass becomes RuntimeError with that subclass as both links in a native coroutine. A non-native send ending with StopIteration instead returns its value. CancelledError cancels and the wrapper returns True. KeyboardInterrupt and SystemExit both escape and remain stored. A BaseExceptionGroup containing KeyboardInterrupt remains stored without escaping. Self-cancel followed by a non-cancellation failure leaves the request flag set.
* Bare yield via types.coroutine, self, this and another loop's futures, exact child Task, Future subclass, _PyFuture, waiter success, error, cancellation, refusal, acceptance and failure all agree. The tests include no blocking attribute, None, false and true, a generator and an integer. A fixed Task repr isolates errors needing %R. Protocol errors on the next step can be displaced by cancellation. A failing add leaves the task pending. A refusing scheduler can prevent wakeup even after successful future completion. A callback raising ArithmeticError does not prevent the separately scheduled wakeup. The kept errors fixture adds exceptions from reading, truth testing and setting the blocking attribute and looking up the loop.
* A custom coroutine has send and throw. Plain send/throw alone do not automatically make an object a coroutine. The kept step fixture additionally checks __next__ precedence and the native StopIteration field rather than an overridden property. C-7-135 covers repeated early cancellation with a message, undoing zero, one or both requests, propagation to a task waiting on a Future, cancellation during a step, a waiter refusing or raising and cancellation after completion.

## Registry

registry.py matched all 185 lines. It explicitly enumerates both native, both _PyTask, and both mixed orderings over two loops. _PyTask uses its Python-side registration by default. Explicit native registration of a Python task adds it to the accelerator's weak set. Duplicate registration and removal are idempotent. Wrong loop, double entry and wrong leave raise RuntimeError without changing the owner. Swap returns the old task. The snapshots before and after each operation agree. Finished and cancelled tasks leave the snapshots. A Python cancel override is reached. The kept test also verifies registration from the loop exception handler on resurrection and direct completion via Future's descriptors.

The exact Task, a subclass with a fixed repr and a subclass resurrecting itself were each tested with and without a self-cycle and with and without pending logging. Reference-counted destruction without resurrection calls the weak callback after deregistration. With resurrection in __del__, membership is visible there and the original weak reference still works until the saved object is dropped. A cycle's weak callback sees one task before finalization. The saved task still appears in all_tasks after collection, even though its old weakref is dead. Dropping the saved reference and collecting removes it. No extra weak reference from the native registry was observed.

## Cost

Own Callgrind runs, bench.py and cost, counts in measures generated by measure.py. One native main task under run_until_complete. Used a checksum of N (10N for gather). Paired processes at 300 and 600 iterations, subtract small from large and divide by 300. For calls, summed Callgrind incoming edge counts for the named functions. For inclusive Ir, summed costs of those same edges. The columns overlap. The step includes coroutine execution and scheduling, the loop turn includes the handles and their steps. Self counts exclude callees and reflect inlining.

|Operation|Ir 300|Ir 600|Ir/iteration|Turns|_run_once inclusive|Steps|task_step inclusive|step self|task_send inclusive|throw / rethrow per iteration|
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
|sleep(0, 1)|249161487|276445995|90948|1|90037|1|31307|128|5884|0 / 0|
|call_soon completes Future|275162083|328705463|178478|2|176823|1|38143|237|25587|0 / 0|
|create and await immediate child|281707276|341370987|198879|2|197415|2|76858|384|37975|0 / 0|
|gather ten immediate children|658929747|1095714667|1455950|3|1453994|11|807801|1750|537489|0 / 0|

Each process has 106 calls to __cxa_throw and 36 to __cxa_rethrow. The differences are zero. About 49k Ir per turn is inside _run_once outside Handle._run for the first three workloads. The Future case has two handles, one for completion and one for wakeup. The child case also has two handles but two steps. Gather uses 21 handles per iteration. Its ten completion callbacks and one parent wakeup contribute alongside the child steps. About 537k of the 808k step instructions are under task_send. The step is a minority of total Ir on the first three workloads and about 55% on gather. No optimization changes.

## Construction, public surface and real loop

sweep.py creates fresh objects for every row, an exact Task via __new__ and Sub whose __init__ skips the base. Seven states (raw, pending, cancelling, waiting, result, error, cancelled), 25 method names, 11 positional and keyword shapes, 14 fields each read, assigned, reread and deleted. The four unrestricted stack reads on failures are isolated in the kept tests instead. Total 4,042 rows. CPython, L1, L2, compiled each exited 0 with empty stderr and all streams compare equal. Repr results are reduced to a type, stack output goes to a private stream and exceptions are reduced to classes and chaining. The separate extra.py raw probe compared all names returned by dir(Task) on an uninitialised Sub, missing dict/weakref, state and reduction, a weak reference and explicit __new__ with extra arguments, 72 equal lines. The three finding rows in edge.py also agree on both evaluators.

extra.py init matched 61 lines including default loop resolution and no-loop failure, rejected integers, None, await-only, bare send/throw, generator and Future, a raising repr, a full structural coroutine, and a Coroutine subclass. A replacement public Context class did not fool the identity test. Tested failed get_debug, call_soon and name conversion, explicit and default names, a false eager argument with a side effect, a second init and subclass overrides. The explicit context is retained. The name counter advances even when first scheduling fails. A second init with an installed loop raises RuntimeError even after first-init failure. The truth conversion runs before the duplicate-init check.

extra.py actual matched 38 lines on the library loop. Ten tasks enter, suspend, then finish in creation order. The two joiners wait on task 0, all ten on one future. The incoming edges match before wakeup and clear afterwards. The failing callback gives the real handler message, exception and handle in that order, with an unchained KeyError. Current task, sorted task names and context match within and between turns. extra.py closing matched 13 lines for failed ensure_future creation, an inactive TaskGroup and Handle._run. Each fresh close or run callable dies before the returned object. Task only accepts an exact Context, so the custom run probe is attached to a Handle. extra.py cached confirms the originally loaded helpers survive rebinding. edge.py helper exercises callables substituted before native module execution. The first 33 lines agree, including one truth conversion and release of the iscoroutine result before its positive type is cached, both subsequent repr and stack calls and the file argument dying before the print_stack return. See exit comparison below.

## Older differences and the exception paths

### A189-4 · Older compiled behavior and a separate L2-only excess · Explicit raise with a custom metaclass

history.py meta uses no Task. It sends once into an async function whose body raises an existing E, with a logging __subclasscheck__ on the metaclass. The outputs at HEAD~3 and HEAD are identical for each leg, including the evaluator differences.

|Leg|Output in order|
|---|---|
|CPython and L1|check E E, got E True|
|Compiled|got E True|
|L2|check E E, check E E, check E E, got E True|

do_raise in Python/ceval.h 603 calls _PyErr_SetObject, whose subclass check is at Python/errors.c 168. The general compiled raise path in core.cpp 1705–1727 takes an existing instance then chains and throws without asking. These are observable calls into the program. L2 overcalls by two on this reduction. Full transcripts of extra.py meta are extra.meta.{pyout,cpp,l1,l2}. Totals of check E E there are 7, 4, 7 and 22 respectively. The three missing compiled calls are at the original raise inside task, child and direct send. The extra L2 checks reproduce with the pre-step evaluator too.

The merged helper does work at the Task delivery boundaries. After storage, exception() returns the same instance without a check. Task.result and next(iter(task)) each ask once. A direct Future.result and a completed Future awaited by the coroutine each ask once. FutureIter.throw(instance) preserves identity without a new check. The wakeup of a native-task waiter delivers the stored instance to throw without first raising it in result. The metaclass check is therefore correctly absent at wakeup. These paths exercise both sides of the generator merge.

### A189-5 · Older compiled behavior · Cached program callables lose stdout at shutdown

edge.py helper has six end lines on CPython and none after the last after line compiled. Reduced to history.py helpers, substituting callable objects at import without constructing any task. history.helpers.pyout has ok followed by end for _get_event_loop_policy, _future_repr, InvalidStateError, CancelledError, _task_repr, _task_get_stack, _task_print_stack and iscoroutine in that order. Both history.helpers.cpp and history.helpers.old have only ok. A finally in each destructor separately writes to descriptor 2. CPython has all eight names in the order above. Both compiled runs have all eight in this order — _future_repr, _get_event_loop_policy, iscoroutine, _task_get_stack, _task_print_stack, _task_repr, InvalidStateError, CancelledError. See corresponding .err files. Thus the destructors do run. The different order is D-07. The loss of normal output is a finding under its “a finaliser finds at least what CPython's finds” condition. call.cpp 4700–4727 clears sys and builtins before clear_asyncio_caches drops these program-owned references. D-19 covers the native module's lifetime. Its exception for program-owned objects matters here. No regression in either merge resolution.

### Baseline procedure

Used a private git archive of 4c20c79e, no worktree changes. The first history.py link failed on an undefined bind_task_method in types-260d7100c01a17ef.o even though that revision of types.cpp does not call it. Discarded the privately copied archive and privately copied objects for asyncio, types, call, generator and imports, rebuilt with the same wbuild.py, then ran helpers, meta and exit. All three ran successfully. stdout and stderr separately match HEAD for each compiled control. The exit control (only Python iscoroutine) gives True and drop on every tested compiled revision and CPython. Both old evaluators also reran history.py meta, extra.py meta and extra.py exitgc and matched their respective current streams.

## Shutdown with custom coroutines

### A189-6 · Compiled behavior · Lost shutdown finalizers after accepting a custom coroutine

Run extra.py exitgc. CPython prints the following. Both compiled and the two evaluators print only the initial bye, with exit status 0 and no stderr.

```
bye
fin FE
report FE ['message', 'exception', 'future']
report E ['message', 'exception', 'future']
fin FP
report FP ['message', 'task']
report P ['message', 'task']
mark FE
mark E
mark FP
mark P
```

The same compiled difference occurs with automatic GC disabled (exit) and self-links on the tasks (exitcycle). The code binds os.write, str, list and the reporting function in defaults. In contrast with A189-5, this does not depend on sys.stdout. D-07 requires the same finalizers. D-04 allows reordering but not losing them, and D-19 explicitly excludes objects of the program held by module state. The evaluator failures are older. Both run the host Task and emitted the same single line in the HEAD~3 evaluator checkout. On the compiled leg this use of Task was unavailable at HEAD~3.

For comparison, exitlost creates the cycles without a surviving global list. Both give all ten events after bye. CPython gives report P, mark P, fin FP, report FP, mark FP, report E, mark E, fin FE, report FE, mark FE. Compiled gives mark P, report P, mark FP, fin FP, report FP, report E, mark E, fin FE, report FE, mark FE. This ordering of finalizers at exit falls under D-07. With native suspended coroutines, native_exit, native_cycle and native_lost all give bye, report one, fin two, report two on both legs with keys message and task. native_failed gives the same order with keys message, exception, future for each unretrieved error.

The smaller shutdown.py isolates this further. Each cell below gives successive lines separated by commas. Compiled and CPython stdout were stable in four runs apiece. All exited 0.

|Mode|CPython|Compiled|L1 and L2|
|---|---|---|---|
|control|bye, marker|bye, marker|bye, marker|
|python (iscoroutine only)|bye, marker|bye, marker|bye|
|pending|bye, marker, pending|bye|bye|
|child|bye, marker, child, pending|bye|bye|
|done|bye, marker|bye|bye|
|failed|bye, marker, error|bye|bye|
|drop|pending, bye, marker|pending, bye|pending, bye|

In drop the pending report precedes bye on both sides, so the task has already died. The global marker has no task reference. The step's positive type cache is the likely root. is_coroutine at asyncio.cpp 708–716 adds the program class to s.coroutine_types. Its methods reach the program globals. clear_asyncio_tasks drops eager tasks but the type set is released only by clear_asyncio_caches at 1299, after the last collect_at_exit in call.cpp 4726. The native coroutine fast path bypasses this cache. C traverses and clears iscoroutine_typecache as module state (C 4229, 4259). This diagnosis is based on the control and source order, without patching the runtime. In particular a fix only to registry removal would not explain drop.

The two evaluators also lose the marker in the python control without creating a Task. In failed, both additionally report two unraisable TypeErrors on stderr at Marker.__del__ and Loop.call_exception_handler. The L1 traceback reaches eval1.py _local_names and L2 reaches eval2.py strip after clearing. The pre-step evaluators give the same outputs on all seven modes. These are separate hosted shutdown failures. The four evaluator stderr transcripts retain only the class and sites, omitting addresses and exception wording.

## Ordinary library programs

ordinary.py with one mode per process via ordrun. Both legs exited 0 with empty stderr for all 21. No frame read is required in these non-debug paths. Each failure is caught, and the handler avoids repr of a task. Debug handles and formatting an offending task in an error or in the default handler would change that.

|Modes|Compiled versus CPython|
|---|---|
|sleep, delay|Equal. Zero delay returned 7. A ready callback preceded the positive-delay timer.|
|later, cancel|Equal. Awaiting a previously created task gave 10. Cancelling during sleep delivered the supplied argument, one request and cancelled state.|
|gather, gatherfail, gatherret|Equal. Ordered 4, 2, 3, a propagated KeyError and 4, KeyError, 3 with return_exceptions.|
|wf, wfexpired, timeout|Equal. Non-expiring wait_for returned 8. Expiry in wait_for and rescheduling an asyncio.timeout into the past each ran cleanup, then raised TimeoutError with CancelledError as context and cause.|
|shield|Equal. The wrapper was cancelled and its protected child completed with 7.|
|tg, tgfail, tgcancel|Equal. Two successes, a one-member ExceptionGroup after sibling cleanup, and outside cancellation after sibling cleanup.|
|queue, event|Equal. FIFO 0, 1, 2 and join. An Event waiter initially pending returned True.|
|lock, semaphore|Equal. Three contending workers acquired and exited in the same order, locked inside.|
|as, wait|Equal. Async iteration of as_completed preserved task identity in controlled completion order. FIRST_COMPLETED gave the correct done and pending sets.|
|agen|Equal. A retained generator yielded 1, then main done, closing, closed, end. Its finally ran through an await during runner shutdown.|

## Run record and limits

Ran from the shared checkout or from a private archive of the same files using the pinned interpreter. setup reproduces the private trees. Source env from the repository root before using the wrappers in the copy. A is the absolute review directory. The private source trees, copied caches, build products, temporary directories and lock links were removed after use. No tracked changes, staging, commits, external queries, installs or downloads.

* git show --stat HEAD~2, git diff HEAD~3 HEAD~2, integration diffs against HEAD~2 and source comparisons with HEAD~3. Read val/w129-REPORT.md and checked the claims independently.
* PYTHONHASHSEED=0 .venv/bin/python -P -s PROGRAM [mode], .venv/bin/python pipeline/l1/run.py PROGRAM [mode] and the corresponding l2 command. BELLA_ORACLE=off .venv/bin/python val/wbuild.py cc PROGRAM for untyped probes, then PROGRAM-STEM-cc [mode] with the same seed. The pre-step control used tag old. Checked df -h . before builds. All checks had more than 60 GB available.
* bash val/a189/build NAME and bash val/a189/compare NAME [mode] from the checkout reproduce individual comparisons after setup. Set EVAL=y on compare for evaluator rows. genbind.py and combine.py generate binding.py and edge.py. All six edge finding comparisons on the evaluators matched. sweep and binding gave exact matches, respectively 4042 and 96 rows per leg. branches 560, life 172, registry 185, extra init 61, raw 72, actual 38, cached 2 and closing 13 lines all matched compiled. See edge.log, remaining.log, extra.log, control.log, shutdown.log and individual streams for the differences. The ordinary driver ordrun gave 21/21 equal (ord.log), plus two further compiled passes with no differences.
* .venv/bin/python val/wtest.py pipeline/tests/test_asyncio_{task,future,running_loop,import}.py pipeline/tests/test_shims.py pipeline/tests/test_async_generator_hooks.py -o addopts="" --tb=short -rx gave **41 passed, 2 xfailed** (tests.log). The merged tree includes additional Future tests. The two xfails were expected.
* .venv/bin/python val/wcase.py PREFIX and .venv/bin/python conformance/harness.py check --filter PREFIX --runner "$PWD/.venv/bin/python $PWD/pipeline/LEVEL/run.py {case}" for LEVEL l1 and l2. C-7-131_, C-7-132_, C-7-133_, C-7-134_, C-7-135_ and C-9-30_ each gave **1/1 passed** on each leg, **18/18** total (gates.log). The two new cases also passed the five-run stability comparison.
* g++ -std=c++23 -fsyntax-only -Iruntime/include -Iruntime/vendor/mimalloc/include runtime/src/FILE.cpp for asyncio, generator, imports and types gave **syntax asyncio 0, syntax generator 0, syntax imports 0, syntax types 0** (gates.log).
* PYTHONHASHSEED=0 valgrind --vgdb=no --tool=callgrind --callgrind-out-file=FILE bench-cc MODE N via cost, then measure.py. Eight successful runs with checksums 300/600 for sleep, future and child, 3000/6000 for gather. See cost.log, cg.* and measures.

I did not run remote CI, full repository gates, unrelated cases, or rebuild the native-task programs on a revision that stops at construction. I used the two later changes only to review integration. I did not try to continue beyond the named eager or frame boundaries or invoke a raw uninitialized private step wrapper with no task. The surface sweep covers Task and Future methods and fields, with inherited object operations sampled separately. It is not an exhaustive enumeration of user-defined descriptors, GC topologies or interleavings. No optimization or implementation changes.

**Checked and correct in these runs** — the two merge resolutions, method binding and error names, initialization and argument checks, ordinary cancellation and undo, scheduled step and wakeup branches, context and callback order, handler keys, weak references and resurrection, the two recordings and stop rows, and all 21 library scenarios. The confirmed differences above remain outside those passing rows.
