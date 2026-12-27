# A193 • Native Task repair review

Target 46499397 against 2601c1d3. Read CLAUDE.md first. Local only, so no remote CI query. Pinned CPython 3.15.2 and host GCC 16.2.1. Initial space 115 GiB available. All work was confined to val/a193.

## Setup and first results

Scripts setup and parent-setup unpack git archive HEAD into private trees, copy wrapper scripts and content-keyed build inputs, and link only the interpreter and the shared slot directory. The latter build substitutes git show HEAD~1:runtime/src/asyncio.cpp. env puts temp files here and sets seed 0. Unannotated builds use BELLA_ORACLE=off. compare.py runs .venv/bin/python -P -s and the binary, compares status and both streams, keeps stdout (.ref, .h, .p) and removes the executable copies. Program paths below are local copies of A189 or new probes here. No evaluator was used.

First three HEAD comparisons all exit 0 with empty stderr. These are the common CPython and HEAD outputs.

```
edge.py reentrant
request first
bool True
drop True
request again
waiting False 2
answer 9

edge.py retire
query
drop True True
after True False

edge.py late
inside True
error ['message', 'exception', 'handle'] InvalidStateError
after 8 True
```

A189-1 affects the outcome. C 3250–3275 and 3370–3395 hold the message across lookup, release it before the truth test, then drop the answer before clearing an accepted request. Bella 1043–1050 does that for both exact and protocol paths. Direct Task.cancel (794–807) already releases its scoped answer before setting the fallback flag. A189-2 and A189-3 affect visible membership. C 431–442 and Bella 200–205 now both retire at entry to callback scheduling, even with no callbacks.

The parent run (before.log) reproduced all three. Full parent stdout follows in the same order. No abnormal exits or stderr on either revision.

```
edge.py reentrant
request first
bool True
drop False
request again
waiting True 2
cancelled

edge.py retire
drop True False
after True False

edge.py late
inside True
error ['message', 'exception', 'handle'] InvalidStateError
after 8 False
```

|Finding|Severity and origin|HEAD disposition|
|---|---|---|
|A189-1|High, wrong task outcome on parent, reentrant waiter|Fixed. The second request no longer overrides the accepted delivery|
|A189-2|Moderate, transiently wrong membership on parent, requires reentry and nonstandard done|Fixed. The destructor sees the node before removal|
|A189-3|Moderate, lasting loss of explicit re-registration on parent after base completion|Fixed. The rejected second completion leaves the node intact|

Both kept tests would fail on the old runtime. I ran both fixture bodies under the parent runtime, compared by row and saved the one-based indices and keys in analysis.log. reentry rows 1–6 differ, exactly accepted cancel / answer × all six actions. In row 2 the extra cancel changes the terminal result. retirement differs in 28 rows, all Visible. Rows 85–88 have no prior completion and finish by raised cancellation, all again/fail pairs. The other 24 have prior result/error/cancel × final result/error/cancel/requested × both scheduling outcomes, always with re-registration. Exact Task hides the distinction. No further differing keys.

## Which registry is observable

Pinned Lib/asyncio/tasks.py 37–55, 1083–1154 retains Python implementations as _py_* and binds public all_tasks/current_task to the accelerator. The Python fallback captures eager tasks, chains scheduled then eager, checks loop identity before testing truth of done(), and consults a separate current-task dictionary. _PyTask uses those private Python hooks (122, 285–289). Explicit accelerator registration does not move its execution into the native current-task slot.

C 3906–3989 and 4055–4147 snapshot foreign eager, foreign weak, then borrowed native nodes before filtering. The running loop has a thread-local fast path. For other loops C scans threads. Exact Task uses pending state and loop identity. Every other candidate gets done() first. Only the singleton True excludes it. The answer dies before get_future_loop (319–340) which reads exact Future's loop directly or uses get_loop() then _loop if absent. Set insertion can call hash and equality. current_task reads the matching running loop's current slot independently of completion or registration. Bella 971–1019 follows this order on this single-threaded run. HEAD removed a second retirement rule that ran during snapshot creation.

## Scope of the generated tests

All 33 requested A189 comparisons agree (check.log). Besides the three above, branches 560, life 172, registry 185, sweep 4042 lines. Extra init/raw/actual/closing/cached 61/72/38/13/2. All 21 ordinary modes in compare.py from sleep through agen. These were fresh executions.

There are two new test inputs. test_asyncio_task.py appends retirement.txt to common.txt for its native leg and runs reentry.txt independently. The reentry loop pairs 59 site/part combinations with observe, cancel, uncancel, register, unregister, complete. It asserts the drop fired. That is 354 rows. The other 152 are 2 classes × (4 first routes × 4 last routes + 3 raw) × 2 registration choices × 2 scheduling outcomes. These 152 rows exercise retirement.

Inventory from runtime/src/asyncio.cpp. M = transient callable, R = result, A = argument or indirect lifetime marker. These describe which releases trigger the selected action.

|Path|Reentry fixture|Limits|
|---|---|---|
|get_event_loop / future_init 133–137, 229–252|cached policy factory R, policy.get_event_loop M, get_debug M R, cached extract_stack R|successful loop is retained, no policy loop R, no failing debug or stack call|
|task_init, is_coroutine 707–761|cached iscoroutine R A, name conversion M R A, initial call_soon M R A|A for the wrapper is inferred via another task's context. No failing conversion, replacement via a new converted name, eager_start truth object or type cache hash/equality probe|
|Task.__repr__, get_stack, print_stack 864–900|cached _task_repr R, _task_get_stack R A(limit), _task_print_stack R A(file)|no per-call M for cached helpers, no print limit A or last self. _future_repr is the inherited base alternative|
|task_finalize and future_finalize 260–284, 770–791|pending call_exception_handler M R A via context marker|no failed Future handler or handler raising through unraisablehook|
|task_resume 1096–1113|send M R, throw M R A|send(None) has no disposable value argument. No tp_iternext path, ordinary return value disposal, or exceptional result() feeding throw|
|task_handle_result and task_suspend 1026–1092|blocking read and write M R via methods within properties, wrong get_loop M R, add_done_callback M R A by weakref|no _loop fallback, exceptional truth, setter or callback, or independent context drop. The setter gets False. The read/write M markers are created by the property bodies|
|task_cancel and suspension 794–808, 1043–1051|waiter.cancel M R A for accepted, refused and direct|direct acceptance only. No raising cancel or bool. Exact native suspension also reaches the cancellation code, with builtin bool answer|
|task_wakeup 1186–1210|waiter.result M R|no args, no exceptional disposal|
|task_call_step_soon and Future.soon/schedule 198–227, 693–705|bare call_soon M R, wakeup call_soon M R A|no error reschedule, completion callback zero or batch disposal, scheduling exception lifetimes|
|registration and all_tasks 971–1019|done and owner get_loop M R both for Task subclass and unrelated object|no disposable args here. WeakSet.add/discard, set hashing/equality and alternate _loop lookup unarmed|

The fixture does not cover every call and lifetime. Additional program dispatch includes error-path formatting (loop, requested/current tasks, invalid coroutine, waiter, bad yield, already-done step and exception), cached InvalidStateError and CancelledError construction, optional attribute descriptors, truth tests, exception class construction on base completion, inherited Future callback comparisons and unraisable reporting. Ordinary caching (module setup 1366–1400) keeps a helper itself live across calls. A per-call destructor there would be artificial. Calling with None or False likewise cannot supply a disposable user argument. Some armed drops occur much later than the call, e.g. the name text on replacement and send's waiter on release. The fixture tests one armed drop per row. It does not measure the relative order of all simultaneous releases.

analyze.py confirms 354 distinct keys with exactly one recorded drop each and 152 distinct retirement keys. Both HEAD streams match CPython. See analysis.log for the actual drop states. In particular normal send/answer fires in FINISHED after leaving the task. This fixture retains the waiter in its queue. The add_done_callback releases occur before waiter installation. result's callable and answer die outside the step with the waiter still installed.

I added disposal.py. Each event carries state, must-cancel, waiter present, current, visible. The finalizers inspect the live task and call uncancel when no delivery is pending. The 16 paths exercise (1) __next__ and its yielded temporary, (2) throw yielding a bad object with transient repr callable and str result, (3) _loop property returning a temporary wrong loop, (4) set_name followed by replacement, (5) handler throwing with a custom unraisablehook, (6) failed task's inherited handler, (7) first completion callback and its context, (8) subsequent callback batch and contexts, (9) stale scheduled step as a control, (10) result method raising before throw, (11) read answer with failing truth, (12) failing write, (13) failing add_done_callback with weak wakeup observation, (14) cancel answer with failing truth, (15) cancel method raising, (16) simultaneous method/message/answer disposal on success. A context variable holds each context's marker. sys.unraisablehook records the exception class only.

All 16 lines agree (disposal.ref and disposal.h). In order, add method → wakeup weak callback → add answer precede waiter installation. Then cancel method → message → bool → accepted answer all see the waiter and pending flag. Only the subsequent after snapshot sees the cleared flag. In cancel-bool the ValueError escapes and the answer dies outside the step with the flag still set. The callback batch drops callback zero then context zero, then context two, callback two, context one, callback one.

## Completion, membership and lifetime

C 636–719, 862–880, 3130–3182 and Bella 286–338, 1134–1164 route normal return to set_result, an ordinary exception to set_exception, cancellation raised by the coroutine to future_cancel with the caught exception retained, and return after a late cancellation request to future_cancel with the task's own message. SystemExit/KeyboardInterrupt are stored then propagated. The three explicit Future operations take the same common path. On a second attempt the setters reject with InvalidStateError and cancellation returns False. An exception-class constructor can finish the task first, so set_exception checks again. Errors scheduling callbacks occur after retirement.

The size check at 656–662 is a negative shortcut. Future declares 16 hidden cells (516–519), Task seven more (857–858), with storage allocated by field_count at new_instance, independent of __init__ (object.hpp 1578, 2196). A one-slot Future and the seven-slot Seven pass the >16 check. Seven has the same 23 fields as Task. Neither acquires a native node. Only initialization of Task and registration of native Tasks or their subtypes insert such nodes (760, 974–978). A lookup miss in remove is inert, including for a Future already in the foreign WeakSet. Conversely even an uninitialized Task has space for all fields. Checking the resettable IsTask bit instead would miss a raw Task initialized through Future.__init__. There is no positive classification by cell count here.

C 2986–3004 lets finalization resurrect before removal and weakref clearing. Bella's heap notification is after the resurrection test (object.hpp 3763–3776). A cyclic collection can clear weakrefs before finalization. Both paths matter for a registry of borrowed objects.

routes.py • all 511 output lines match (routes.ref and routes.h). A snapshot prints state, visible to public all_tasks, public current is this object, private Python current is this object. Loop.call_soon records scheduling and queues the real callback separately. Job overrides done (returns integer 1), cancel and cancelled. It logs the two override calls. Only explicit calls route through the cancel/cancelled overrides.

|Object and route|Before / during|After / again|
|---|---|---|
|Exact Task and Job by step, result or exception|Pending visible, current inside send. FINISHED at scheduling, invisible but current|Invisible and no longer current at actual callback. Re-registering shows only Job|
|Same, raised cancellation|Message destructor sees CANCELLED and current. Exact hidden by state, Job still visible. Registration in destructor is idempotent and then retired|At scheduling both absent, still current. Later both absent and not current|
|Return after cancel request|Message retained, no replacement drop. CANCELLED and absent at scheduling, still current|As for raised cancellation|
|Future.set_result / set_exception / cancel on either native task outside step|Visible before. No current throughout. During cancellation Job visible at message drop. Both gone by scheduling|Register again between scheduling and callback. Callback sees Job only. Failed setter and False cancellation keep that view. Two removals leave neither|
|Raw Task and Job registered before Future.__init__|Raw _state raises RuntimeError. Exact filtered by loop, Job's inherited get_loop raises RuntimeError. Both visible after init|All three explicit routes as above. Completion works with IsTask reset|
|_PyTask, explicitly registered|Initially absent, then visible. Native current false even during send, Python current true there and at scheduling|Hidden by done() once finished, including at the cancellation message drop and after explicit re-registration. Neither current at callback|
|Plain Future|Absent then visible after registration. Never current|Hidden from message drop onward by done(), including after registration again|
|Small and Seven Future subtypes with done returning 1|Registered and visible, never current|Still visible on all three routes, even during scheduling and callback. Gone only on explicit removal here|
|Other with done returning 1 and _loop, then Missing with no done|First appears, including in its nested query. Second makes public enumeration raise AttributeError|Neither current, both removable twice|

Example taken from both outputs for Seven on cancellation, omitting only the repeated query lines.

```
Seven cancel
created PENDING False False False
registered PENDING True False False
message CANCELLED True False False
message again CANCELLED True False False
schedule CANCELLED True False False
after CANCELLED True False False
callback CANCELLED True False False
cancelled True
again CANCELLED True False False
unreg CANCELLED False False False
twice CANCELLED False False False
```

All four Final combinations see visible PENDING in __del__, never current. Without a cycle, the weak callback sees zero tasks and follows finalization, delayed until saved.clear() on resurrection. With a cycle, the weak callback sees one task before finalization. Resurrection retains membership even with a dead weak reference. All four end with a dead weak reference, zero tasks, no current. registry.py independently exercises exact/subclass, mixed Python/native, duplicate registration, other loop and collection.

inside.py • 128 lines equal (inside.ref and inside.h). A guarded done() makes another public query. During send it sees visible and current. During cancellation message release it sees the same with CANCELLED state. Callback scheduling sees absent and current, then an explicit registration at that point persists into the callback after leave. Registration in the message destructor precedes retirement and does not persist. When set_exception constructs Again, that constructor sets the result and registers again. Both the outer setter and the later step completion raise InvalidStateError without removing it. In flip, done unregisters itself. The nested query immediately sees absence, the outer snapshot still includes it, and the next query sees absence.

## Step entry and exit

C 2236–2275 and 3445–3473 invoke internal enter_task/leave_task. In Bella 937–969 and 1167–1184 the public wrappers parse arguments then call the same primitive as the step. The previous internal call also bypassed module attribute lookup but constructed and unpacked an argument list. Both checks compare loop identity first. Enter requires the empty current slot. Leave requires this exact task, clearing only on success. A rejected enter never reaches the step body or leave. C takes the active error out before leave and chains it if leave fails. Bella catches PyError, attempts leave and sets the new exception's context on double failure. The direct calls now take the live loop field at both points, as C does. There is no Python assignment to the native loop field and a second initialization is guarded.

step.py • 28 modes, 270 lines equal (step.ref, step.h). A trace records current is Job / other / None, state and visibility. Control, replacement of asyncio.tasks hooks and replacement of _asyncio hooks all give the same order. Neither replacement hook ran.

* Occupied (including itself) produces requested then current formatting side effects and RuntimeError without send. Wrong loop on entry formats the loop only. Neither disturbs the slot. On a stale step the InvalidStateError formatting sees the task already entered, and leave clears it.
* Normal return, stored error and cancellation call send or throw while current, schedule with terminal state and current still installed, then leave before the queued callback. SystemExit schedules, leaves and propagates. Bare yield, bad yield and self-await reschedule before leave. The latter two deliver RuntimeError through throw on the next entry.
* A waiter is handled inside the step in read, owner, write, add order. The wakeup's result runs outside it. An OSError from result reaches throw inside it. If result installed a different task the new enter fails before resume.
* Clearing, swapping or changing loop during send, or swapping in read, add or completion scheduling, lets processing reach the leave check. The error leaves the replacement in place. A loop mismatch takes precedence. A lone read failure propagates KeyError after successful leave. A concurrent failed leave gives RuntimeError with KeyError, OSError or SystemExit as context in the three tested paths. A raising formatting hook gives LookupError with KeyError context. No cause in those probes.

No observable difference in these paths. The implementation uses static dispatch like C. This does not claim that every possible exception chain or user hook was exhaustively generated.

## Callgrind

bench.py copied unchanged. Valgrind 3.28.1 with --vgdb=no --tool=callgrind and separate --callgrind-out-file per revision, workload and count. N = 300. For each column of costs I used (count at 600 − count at 300) / 300. measure.py reads summary Ir and sums incoming calls to __cxa_throw and __cxa_rethrow. The generated benchmark C++ is byte-identical across builds. The two ar member lists differ only at asyncio.o (head.members, parent.members). This isolates the runtime source change as a whole. It does not isolate the enter/leave optimization from the two repairs.

|Workload|Parent Ir 300 / 600|HEAD Ir 300 / 600|Parent Ir/iter|HEAD Ir/iter|Reduction|Throws/iter parent / HEAD|
|---|---:|---:|---:|---:|---:|---:|
|sleep(0, 1)|249362988 / 276487979|247305378 / 271954892|90416.64|82165.05|9.13%|0 / 0|
|Future via call_soon|275201876 / 328462247|272943100 / 324385276|177534.57|171473.92|3.41%|0 / 0|
|immediate child|281796265 / 341295064|277151687 / 332062112|198329.33|183034.75|7.71%|0 / 0|
|gather ten|658878564 / 1098040116|634645565 / 1047666599|1463871.84|1376736.78|5.95%|0 / 0|

Every process recorded 106 throws and 36 rethrows, so rethrows also have zero slope. Steps per iteration were 1, 1, 2 and 11 on each build. All 16 processes exited 0 with checksums 300 / 600 for the first three and 3000 / 6000 for gather. See h/perf.log, p/perf.log, h/measures, p/measures and perf-summary. HEAD ran serially (perf-serial), parent workloads concurrently (perf). These are instruction counts from one pair each. Allocation, cache and layout effects can affect the differences. No elapsed-time claim.

## Run record and verdict

From the checkout, bash val/a193/setup and bash val/a193/parent-setup prepared the private builds. Each used the wrapper from its private root. For the added programs I used bash val/a193/probe h with routes step, disposal and inside. The env script keeps temporary output local. A first parent setup attempt stopped before extraction because its destination directory was missing. The corrected script created it. Commands and results follow.

```text
BELLA_ORACLE=off .venv/bin/python val/wbuild.py h "$A"/{bench,edge,branches,life,registry,sweep,extra,ordinary,reentry,retirement}.py
built h
BELLA_ORACLE=off .venv/bin/python val/wbuild.py p "$A"/{bench,edge,reentry,retirement}.py
built p
BELLA_ORACLE=off .venv/bin/python val/wbuild.py h "$A/PROGRAM.py"
built h  (each of routes, step, disposal, inside)

PYTHONHASHSEED=0 .venv/bin/python -P -s PROGRAM.py [MODE]
PYTHONHASHSEED=0 PROGRAM-TAG [MODE]
check.log       33/33 A189 equal, reentry h 354 equal, retirement.native h 152 equal
before.log      edge modes 3 DIFF, reentry p 354 DIFF, retirement.native p 152 DIFF
analysis.log    6/354 and 28/152 different on parent, zero on HEAD
probe-h.log     routes h 511 equal, step h 270 equal
drop-h.log      disposal h 16 equal
inside-h.log    inside h 128 equal

.venv/bin/python val/wtest.py pipeline/tests/test_asyncio_{task,future,running_loop,import}.py
.................................                                        [100%]
tests 0  (33 passed)

.venv/bin/python val/wcase.py PREFIX
PASS  C-7-132_asyncio_running_loop.py    1/1 passed
PASS  C-7-133_asyncio_future.py          1/1 passed
PASS  C-7-134_asyncio_task.py            1/1 passed
PASS  C-7-135_asyncio_task_cancel.py     1/1 passed
PASS  C-9-30_asyncio_future_iter.py      1/1 passed

g++ -std=c++23 -fsyntax-only -Iruntime/include -Iruntime/vendor/mimalloc/include runtime/src/asyncio.cpp
syntax 0
```

gates.log contains the full wrapper output. The 39 HEAD comparisons all exited normally with empty stderr, 6,672 stdout lines in total. I rechecked byte equality of each .h against its .ref, the eight copied A189 inputs against their originals, all four pairs of emitted C++ and the benchmark statuses and checksums. No unexpected abnormal compiled process to record. The wrapper tests include deliberate unsupported-feature exits checked by their own assertions. Private trees, temp files, executables and raw Callgrind profiles were removed. The scripts, generated sources, both legs' output, logs and extracted counts remain here.

I did not run remote CI, full suite or corpus, targets, evaluator legs, cross-thread or free-threaded schedules, eager execution beyond the wrapper's expected stops, or a fresh investigation of the older A189-4 through A189-6 findings. The parent comparison was confined to the three original failures, both new fixtures and the benchmark. The added probes test selected gaps in lifecycle coverage. They do not exhaust arbitrary combinations of callbacks and finalizers.

**Verdict — accept.** All three parent failures are repaired. No new behavioral difference found in this review. The cell-count shortcut is safe for the registry paths examined. The direct step calls preserve the observed order and exception chains, and instructions per iteration decreased on all four workloads.
