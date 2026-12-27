# A183 | Review of the third firstiter change

I read CLAUDE.md first and reviewed the uncommitted refmodel diff against 3a167a68. The oracle is local CPython 3.15.2, which reports a JIT available and disabled by default. Scratch space and results are in val/a183/. The private HEAD package takes objects.py directly from git show. I compared the observable events as well as which objects survive each release.

**Verdict — hold this version for the repeated hook lookup.** A scheduled collection can make the model call a different hook, call None or take a reference to a dead counted object. A separate change routes a consistency error in firstiter release to the host unraisable hook. The earlier normalization and caller-link failures are fixed. The kept tests and three selftests pass.

## A1 | A different hook can be called, new in this version

In refmodel/objects.py 3062–3067 there are **three** reads including the None test. The two in the tuple expression straddle construction of _Lent. At val/cpython-src/tree/Python-3.15.2/Objects/genobject.c 1688–1698 one pointer is read, checked, held, called and released. The C does not reread the slot after taking its reference. HEAD similarly calls the local first. Changing the slot from inside the hook is too late to affect which hook that call invokes. Changing it during construction is early enough.

**cycle.py** uses ordinary host hooks, a self-cycle with a destructor that changes the hooks, and a collection threshold set just above the current count. No tracing, frame reads, GC callback, custom hooks container or patched code. Row keys are diagnostic flag, replacement (0 clears, 1 installs new), threshold increment. At +3 the exact outputs were

```text
ref    0 0 3 old-NoneType made-NoneType frame-NoneType cycle-NoneType
head   0 0 3 old-NoneType cycle-NoneType made-NoneType frame-NoneType
model  0 0 3 cycle-NoneType caught-TypeError frame-NoneType
ref    0 1 3 old-NoneType made-NoneType frame-NoneType cycle-NoneType
head   0 1 3 old-NoneType cycle-NoneType made-NoneType frame-NoneType
model  0 1 3 cycle-NoneType new-NoneType made-NoneType frame-NoneType
```

Collection timing varies with allocation and is outside an exact comparison of cycle order (D-04). The TypeError is stronger evidence. There is no ordering of clear versus a single C read in which the unset slot is called. At +1 even HEAD can see the change before its read. The other threshold differences in cycle and automatic are mostly the positions of collection, not independent regressions.

**automatic.py** uses a gc.callbacks setter and repeats with optional location logging. At +3 clearing gives `old-NoneType made-NoneType frame-NoneType` on CPython, `old-NoneType GC-NoneType RefObject.__init__ made-NoneType frame-NoneType` on HEAD, and `GC-NoneType _Lent.__init__ caught-TypeError frame-NoneType` here. Replacing gives new in place of TypeError and a driver. **automatic_counted.py** makes the old hook a counted RefObject. Without any frame access the +3 clear gives

```text
ref    old-NoneType made-NoneType frame-NoneType drop-NoneType
head   old-NoneType GC-NoneType drop-NoneType made-NoneType frame-NoneType
model  GC-NoneType drop-NoneType caught-ModelError unraisable-AttributeError-NoneType frame-NoneType
```

The diagnostic run again localizes this to _Lent.__init__. The argument to that constructor holds a host object. The setter can already drop its last **model** count before incref checks alive (412–416). Construction fails, then __del__ tries to read the unset held slot (3022–3027). Both clear and replace do this. The window for an interruption before a count is acquired is a general model concern. The new constructor and the secondary AttributeError are specific to this version.

**switch.py** isolates the later window independent of GC timing. A RefObject subclass calls the setter just after its count becomes two. This is deliberately model instrumentation. With an original hook that would fail, the reference control gives `original-Caller arg-Caller caught-Caller-Oops`. HEAD, which runs the same setter as this model, gives `switch-Caller original-Caller old-drop-Caller caught-Caller-Oops arg-Caller`. This model gives `switch-Caller new-Caller old-drop-Caller made-Caller` or `switch-Caller old-drop-Caller arg-Caller caught-Caller-TypeError`. instrument.py independently gets the same dispatch change using the return event of incref. The loan is for the old hook, not the new callable. A regression test should force that interleaving and verify the identity of the callable whose count was taken.

## A2 | Firstiter release can lose a model consistency error, new

**release.py** separates a user exception, an explicitly raised ModelError, and a real invariant failure. In the over rows I deliberately consume the model's loan inside firstiter after unsetting the hook. This is fault injection, not a way for a CPython program to manipulate a model count. The subsequent decref at objects.py 419–426 detects the over-release. HEAD propagates ModelError. Here the host calls sys.unraisablehook for the failure of _Lent.__del__. On a successful call a driver still appears, and on failure the original Oops still comes out. The model's hooks.report is bypassed. For example, on failure the relevant events are

```text
ref    drop-first-Caller arg-Caller caught-Caller-Oops ... tracked 0
head   drop-first-Caller caught-Caller-ModelError ... tracked 0
model  drop-first-Caller unraisable-ModelError-NoneType-Caller arg-Caller caught-Caller-Oops ... tracked 0
```

**detection.py** injects that actual over-release on aclose and uses the kept module's own unraisable function, the default host handler, then a discarding handler. Columns after the caught class are whether stdout and stderr were nonempty, whether stderr contained the class name ModelError, and the model heap size. The script captures text internally and emits only flags.

```text
ref    unraisable Oops stdout False stderr False False tracked 0
head   unraisable ModelError stdout False stderr False False tracked 0
model  unraisable Oops stdout False stderr True False tracked 0
model  unraisablehook Oops stdout False stderr True True tracked 0
model  <lambda> Oops stdout False stderr False False tracked 0
```

On ref and HEAD the last two rows repeat their first row apart from the handler name. So a caller checking propagation alone can miss an invariant failure even with an empty heap. The existing subprocess tests have another defense. Both trace and program require zero exit and **empty stderr**, then compare stdout (test_async_generator_cleanup.py 583–592, 623–631). The module's main installs unraisable at 658. The reference side of handled substitutes its own reporter at 490. On the model side the general handler expects a particular generator diagnostic (38–46). In this injection it produces stderr without preserving the class name. That still fails the parent check. The separate text programs run as fresh scripts. hook_destructor_clears, hook_reentry and hook_report_lifetimes install observers on both sides, hook_failure_lives only on ref, and the rest use the default. Extra output or stderr fails those comparisons too. I found no kept expectation that silently went green from this change.

refmodel/selftest.py 20–36 and 50–59 catches propagated ModelError and exits 1. It neither installs an unraisable hook nor checks its own stderr. Its random World in oracle.py does not exercise async generator hooks. A green seed supplies no coverage for this failure.

### What tracked 1 means

For **A181 counted.py** the following two sequences on firstiter failure now differ only at the end. Stop gives the same pair with Stop substituted for Boom.

```text
ref    first Boom drop-first-Caller unraisable-Broken-Caller arg-Caller caught-Caller-Boom hook-error-Boom after-NoneType end-Caller return-NoneType gc-NoneType tracked 0
model  first Boom drop-first-Caller unraisable-Broken-Caller arg-Caller caught-Caller-Boom hook-error-Boom after-NoneType end-Caller return-NoneType gc-NoneType tracked 1
```

When the hook succeeds and firstiter's destructor raises, both now give `drop-first-Caller unraisable-Broken-Caller drop-result-Caller driver-Caller RuntimeWarning-Caller arg-Caller end-Caller`, then tracked 0 versus 1. HEAD and A181 propagated Broken in all three and stranded two objects on success. For a raising **result** destructor the release is still an explicit decref outside _Lent. After the two drops CPython gives `unraisable-Broken-Caller driver-Caller RuntimeWarning-Caller arg-Caller end-Caller tracked 0`, this model `arg-Caller caught-Caller-Broken end-Caller tracked 1`. A181 gives the same. HEAD catches Broken before dropping arg.

In release.py I inspected the tracked values after both host and model collection. The survivor is `First 1 True False` for the firstiter fault or `Result 1 True False` for the result fault (class, refs, alive, finalized). HEAD can leave both. This is the old unfinished _finalize_from_dealloc path (1258–1291). It retracks the object, sets a temporary count of one, runs the RefClass callback directly, then would set finalized and subtract one. An escaping exception skips those steps. The heap still owns a live, unfinalized object with a spurious count. This is independent of the traceback holding a logically dead generator wrapper. CPython's tracked 0 in these probes is a placeholder for the model-only heap. The new behavior is closer for ordinary user failures of firstiter, but the consistency check and leaked count need separate treatment.

## Replay against the pinned interpreter

I ran the A179 and A181 programs from their original paths in fresh processes, including A179's separate A177 chain pair, both A177 hooks modes, A181's generated variants and the optional inspect mode. I used the generated programs themselves, without running generators that overwrite earlier directories. See replay.log and NAME.{ref,model,head}, with zero-context NAME.{model,head}.diff for every differing line. In each diff minus is CPython and plus is the indicated model. This convention also applies to my programs below. These files are part of the evidence for this report.

The seven normal replay differences agree in count with the integrator's list. **The counts hide changes in early and counted.** No new failing family appeared in these replays.

* **early.py** differs on 14/32. All 16 ordinary saves and both scrubbed send argument saves agree. Removing the traceback before a bare raise still exposes a new model frame to firstiter's destructor (all ten) and to the one- and three-argument throw argument destructors (four). Saving it now really keeps the caller alive. For example, after the common `close first Oops True hook-local-Caller first-Caller` the outputs are

```text
ref    NoneType caught-Oops caller-local-Caller return-NoneType NoneType clear-NoneType
model  traceback caught-Oops return-NoneType NoneType caller-local-NoneType clear-NoneType
```

  A181's second version also saw traceback but still dropped caller-local under Caller, because of the detached generator. This version restores the first version's behavior (see val/a181/early.first). For firstiter this is HEAD's behavior too. HEAD released the throw arguments after the catch and saw gone. The throw discrepancy with a live pending error dates to fixing the argument lifetime. The order difference is genuine even though the extra traceback is from the model's own frames.
* **roots.py** differs in the ten traceback saves only, e.g. `Fail send tb hook-Caller-1 arg-Caller-1 Fail` followed by `local 0 - 0 - 0` on CPython and `local,wrapper 0 - 0 - 0` here. HEAD retains wrapper too, plus arg on send/throws. The wrapper is the model frame's self, logically dead with no tracked object. No parked object, extra error owner or late argument remains.
* **frames.py and stop_frames.py** each differ on six of twelve lines. CPython has `run(method) first()` or `report last()`. Insert before first the factory from this table then `_init_hooks(self)`. Insert `_run_finalizer(answer,self)` before last. All weak-reference checks agree.

| Call | Current intervening factory frames |
|---|---|
| next | `__anext__(self) asend(held,self)` |
| send | `asend(held,self)` |
| throw, three | `athrow(count,held,self)` |
| close | `aclose(self)` |

  HEAD had two _init_hooks entries and retained value/args and finalizer. A181 had _park and _let_go, plus _pass_on for stop. The new held is an empty list. The separate **back.py inspect** differs in all 20 diagnostic rows only in f_back names. For close, `first run <module>` becomes `first _init_hooks aclose run <module>`. For others read the table backwards after _init_hooks. This is HEAD's back chain again. Both ordinary back and saved match throughout.
* **factories.py** differs in the same 12/316 driven throws (host/counted, two depths, three successful results). CPython has `sent-ArgError arg-Caller frame-Caller`, model and HEAD have `frame-Caller sent-ArgError arg-Caller` inside Caller. **driven.py** reproduces all three even without hooks. CPython drops frame after leaving-Thrown normally, between caught-Thrown and leaving-Thrown under Thrown when detached, or after return-NoneType when saving the traceback. Both models print frame-NoneType before caught-Thrown in all three. The model finishes the generator before raising the argument. This is older than the patch.
* **counted.py** still differs on all four lines. Three now agree except for the tracked heap. See A2 above.

## Methods and warnings

**methods.py** runs 96 rows with temporary inputs, a saved failure, retry, owner release before driver release, both handler depths, both hook outcomes and three warning filters. The four discrepancies are all present at HEAD. When four arguments reach the arity check after hook success, the reassignment to args at objects.py 3089 leaves the entire tuple in the TypeError traceback. For `four always 0 1`, both start with `warn-True-48-5-Caller first-Caller hook-Caller result-Caller`. The remainder is

```text
ref    d-Caller c-Caller b-Caller a-Caller caught-TypeError retry-made-TypeError owner-Caller RuntimeWarning-Caller last-Caller frame-Caller discard-Caller return-NoneType local-NoneType clear-NoneType
model  caught-TypeError retry-made-TypeError owner-Caller RuntimeWarning-Caller last-Caller frame-Caller discard-Caller return-NoneType d-NoneType c-NoneType b-NoneType a-NoneType local-NoneType clear-NoneType
```

Zero and four run firstiter before TypeError. A failing hook wins. A warning error wins even earlier and leaves the generator uninitialized. Only then does retry call firstiter, under DeprecationWarning. Both show the warning at the program file (True), lines 46, 47, 48, respectively +3, +4, +5 from origin for two, three, four. Ignored and error filters show nothing. With three arguments under Caller the failure order is hook, c b a, catch. Success gives hook, result, driver creation, caller release, RuntimeWarning, last, frame, a c b, disposal, local. The driver warning marks the start of undriven disposal. No driver from a failed factory. Saved warning errors no longer keep the inputs as HEAD did. The earlier factories, borrow and triple programs separately verify explicit counts, held arguments and disposal in either order.

**owners.py** separately holds one caller reference to each counted input and uses counted firstiter and result on the model side. All 60 agree, including the warning and arity paths. A successful driver starts at one, generator and inputs at two, failures leave all caller counts at one. On three-argument success the inputs survive caller release and die a c b when the driver goes. On failure these caller-owned inputs die a b c when explicitly released after the catch. This is compatible with the four-temporary difference. The extra references in a host traceback do not themselves increment model counts.

## What runs at release

**observe.py** records 60 rows using a static call, unsetting the hooks and deleting the generator and error locals, with automatic GC off. Each bracket reads error, firstiter, generator through weak references, followed by the traceback from its head. I subtract the argument of sys.getrefcount. A slash gives the independent model count. A dash means no referent. These are point measurements in this program, including any references required to run the destructor. In particular a host destructor sees its own receiver. The count API is E-05. Here is the relevant part of send inside Caller with a counted firstiter and an ordinary failure.

```text
ref    call-Caller[-,1,2|-] first-Caller[1,2,1|first] arg-Caller[1,-,1|run.first] caught-Oops[2,-,1|run.first]
model  call-Caller[-,4/1,3/1|-] first-Caller[1,4/1,2/1|_init_hooks.first] arg-Caller[1,-,3/1|asend._init_hooks.first] caught-Oops[2,-,4/1|run.asend._init_hooks.first]
```

All 60 rows agree after removing the bracketed observations, checked by audit.py. No transient extra pending-error owner. Both Oops and the StopIteration subclass have one reference at firstiter and at temporary argument release, two at the catch, then disappear. No pending hook error on success. The release sees Caller or NoneType throughout, never the hook's failure as the handled exception. The frame marker, argument, driver warning and caller local agree as well. On successful send with the caller's generator released first, the order is first, result, made, driver warning, frame, arg, end, local. On failed send it is first, arg, catch, frame, end, local. A saved error can delay local until clear, as methods.py shows.

| Observation | CPython | Current | HEAD |
|---|---|---|---|
| Host hook, during call then its destructor | 1, 2 | 2, 2 | 1, 2 |
| Counted firstiter, same points | 1, 2 on host counterpart | 4/1, 4/1 | 3/1, 3/1 |
| Generator during call and first/result release | 2, 1 except next 3, 2 | 3/1, 2/1 | same as current |
| Generator at temporary argument release on failure | 1 | 3/1 | 3/1 after catch |
| Generator at catch | 1 | 4/1 except next 5/1 | same as current |
| Generator after driver creation, then at warning after caller release | 2, 2 | 3/2, 5/1 | same as current |

The extra host owner of firstiter during the call, also visible at counted deallocation, is new relative to HEAD. It does not add a logical count. Generator wrapper differences already existed. During firstiter release CPython's pending traceback is `first`, the model's `_init_hooks.first` as at HEAD. At argument release CPython has `run.first` on send but just `first` on both throws. Here it is `asend._init_hooks.first` or `athrow._init_hooks.first`. At the catch prepend run, with the appropriate factory sequence from the replay table. HEAD had no live error left at temporary argument destruction in this program. Neither _Lent method appears in the original error's traceback.

## Stack temporaries, callbacks and collection

**frames_gc.py** matches all 36 rows. Saving sys._getframe(1), the hook's f_back, or a traceback taken while handling an error in the hook keeps the caller and its local until clear. No saved stack copy keeps the loan, result or temporary input after unwinding. For example, on success both give

```text
getframe 0 0 first-call-Caller first-Caller result-Caller made-Caller RuntimeWarning-Caller arg-Caller frame-Caller done-Caller return-NoneType unset-NoneType local-NoneType clear-NoneType
```

On failure both release first then arg before caught-Caller-Oops. Same for counted callbacks. Explicit gc.collect and, on the model, collect(heap), both inside the call and in firstiter release, agree. Re-entering the same generator yields 1 once without another firstiter. Replacing both hooks, writing the field directly after clearing, and substituting the generator's hooks container from within the hook do not redirect this call. The CPython counterpart uses the thread setter for each. The container substitution is a model-only operation.

**shapes.py** matches 18/18. I used id, len, a bound C method and operator.attrgetter, a bound Python method, partial, class, callable instance, coroutine function and generator function. Neither suspended function body ran. The coroutine result warns before driver creation. A failing ordinary __call__ holding self delays the hook destructor until after the catch on both sides, unlike static dispatch or a method that deletes self.

**visible.py and instrument.py** distinguish observing frames from retaining objects explicitly. Frame inspection, tracing/profiling/monitoring and GC object enumeration are diagnostics (E-02, E-03, E-05). On both exits no observed event passed a _Lent directly as an argument and no _init_hooks local was a _Lent. Trace and profile see self on call and return in both _Lent methods. Monitoring sees it there at PY_START, LINE, INSTRUCTION, CALL and PY_RETURN. CPython and HEAD have no such methods. Monitoring also directly sees H as a CALL argument on both models. Ordinary watch and back rows agree. The table gives the differences in instrument.py, each repeated with trace, profile and monitoring, success and failure (42 rows). Full traces are in instrument.model.diff.

| Action | CPython | Model and origin |
|---|---|---|
| Copy caller locals at hook entry | `lent-local-False`, local and frame at clear | Same flag, frame and local under Caller. The copied locals are those of _init_hooks, not invoke. An older frame difference. HEAD's copy also kept first. |
| Save the _Lent found by gc.get_objects | first before result or arg | first-NoneType only at clear. New object can be retained explicitly. |
| Save constructor frame at return | first and local under Caller | first and local under NoneType at clear. New. The constructor names self and held. |
| Raise Break at constructor start | ordinary hook trace | `arg-Caller caught-Caller-Break unraisable-AttributeError-Caller`, no hook call. New partial construction failure. |
| Raise Break at destructor start | ordinary hook trace | `hook-Caller unraisable-Break-Caller first-Caller` then ordinary result or failure. New. The host hook still drops, but a counted loan can be lost. |
| Switch or clear at incref return | original hook runs | new runs or TypeError as in A1. HEAD also receives the callback and calls original. |

Raising Break at the common hook entry or return agrees. Entry prevents the body, so first survives until unset. A successful return aborted by the trace/profile callback gives `hook-Caller first-Caller arg-Caller caught-Caller-Break result-Caller` on both sides. A return callback has the result as an argument. A trace/profile return also occurs on exceptional exit, where Break replaces Oops on both sides. Monitoring PY_RETURN does not run on exceptional exit, so Oops survives. Injecting SIGUSR1 with a raising handler at those same return events also agrees. A181 interrupt.py no longer fires on this code because its conditions require removed locals. Its equality alone would say little about interruptions.

### Signal after return, before release

**signals.py** uses a monitoring instruction callback and a real SIGUSR1 handler raising Break. The first instruction back in _init_hooks after firstiter returns is before tuple disposal. On send the outputs are

```text
ref    hook-Caller first-Caller result-Caller made-Caller RuntimeWarning-Caller arg-Caller frame-Caller tracked 0
head   hook-Caller signal-Caller result-Caller first-Caller caught-Break arg-Caller frame-Caller tracked 0
model  hook-Caller signal-Caller result-Caller first-Caller arg-Caller caught-Break frame-Caller tracked 0
```

The CPython control has no such Python instruction and therefore receives no signal here. The result above the loan on the evaluation stack goes first in this interrupted expression. HEAD already had the order reversal on interruption. Both retain normal first-before-result order when interrupted one level out in asend/athrow. On three-argument throw the model drops tb, value, arg before catch on interruption, HEAD after catch. At the common drive instruction after the factory returns, both get the signal. CPython prints `signal-Caller RuntimeWarning-Caller arg-Caller caught-Break frame-Caller tracked 0` on send. HEAD and this model give `signal-Caller caught-Break tracked 2`. A returned model driver whose caller never gets to take ownership keeps the generator too. This predates the fix. Each row uses a fresh heap.

**loans.py** repeats with counted objects. The normal CPython control gives `hook-Caller first-Caller result-Caller made-Caller` and tracked 0. Interrupting immediately after the hook leaves `Result 1 tracked 1` on both models because explicit result decref is skipped. Interrupting after _init_hooks in asend leaves zero. **New** at the first instruction of _Lent.__del__ is `hook-Caller signal-Caller unraisable-Break-Caller result-Caller made-Caller` ending in `First 1 tracked 1`. No first destructor runs. This last injection and the model-only callback targets above establish possible interleavings, not their frequency with naturally timed signals.

## Specialization and JIT

**warm.py** uses one process per side per mode, the same code for 30 rows, 5,001 calls per row (150,030 per process). Five factories, host and counted, success, Boom and StopIteration. It checks specialized instruction names with dis on the model, and records the first, last and **every different sequence** with its first zero-based index and frequency. The build reports `JIT True False` by default and `JIT True True` with PYTHON_JIT=1. The first and last were identical within every row on all sides. In the default interpreter all 30 current rows match CPython throughout. The 12 HEAD differences are the known late arguments.

With JIT enabled, the CPython oracle had one sequence per row. On five calls across three host-success rows the model dropped the result before firstiter. The common CPython order is `first-Caller result-Caller made-Caller`. The table gives changed portions only.

| Row | Current, first index and number of occurrences | HEAD |
|---|---|---|
| throw | `result-Caller made-Caller first-Caller` 1505 × 2 | same 1505 × 1, also `result-Caller first-Caller made-Caller` 3190 × 1 |
| three | `result-Caller first-Caller made-Caller` 3190 × 1 | same |
| close | `result-Caller first-Caller made-Caller` 811 × 2 | same |

The model repeat matched byte for byte. **jitwatch.py** adds a conditional GC census in the result destructor when first has yet to drop. The exceptional sequences were reproduced with `lent0 hook1` on every affected call. Thus the delay in these runs was a remaining host reference to the hook despite the absence of a tracked _Lent. I did not establish the owner of that reference. The phenomenon exists on HEAD, with one different transient order on throw. I saw no such delay for a counted callback or on a failure. The first draft asserted constant order and stopped on the JIT variation. The final sweep records all variations through the end.

## Published wording

* docs/design.md 346, “The hooks of an asynchronous generator”, still says 26 lines for handled. That was true at HEAD. The current program gives **44** in each of the three runs and test_hook_failures adds 17 comparisons. The paragraph's ordering of the arity check is correct. The deprecation warning can stop the call before initialization, as in the local C at 1738–1752. The earlier cleanup paragraph at 336 is broad about what is kept. Only the cached finalizer persists as the generator's hook.
* docs/DECISIONS.md 2627, 2663 and 2669 describe the experiment, undriven throw arguments and four prior model corrections. No new contradiction in the normal setter, cached finalizer, initialized bit, or handled exception rules. The firstiter-before-result statement at 2669 still holds on the normal default path. It needs qualification if read as unconditional for the Python model, given explicit retention of the new constructor frame, interruption and the older JIT observation. The description of calling the installed firstiter in design cannot be relied on across the new lookup window in A1. I found no promise of identical Python helper frames or of swallowing ModelError. These findings do not establish anything new about compiled behavior.

## Runs and result lines

I ran from the repository root using the commands collected in run.sh. The scripts set PYTHONDONTWRITEBYTECODE=1, PYTHONHASHSEED=0, GIT_OPTIONAL_LOCKS=0 and review-local temporary storage. compare.py runs each program with `.venv/bin/python -P -s PROG ref` or `model`. PYTHONPATH is empty for standalone oracle programs, the repository root for the current model, and the private head directory for the baseline. Programs importing the repository in their reference branch also get the root. The chain pair gets the sibling import path. The private package uses unchanged top-level Python modules and `git show HEAD:refmodel/objects.py`, verified by byte comparison. detection imports a copy of the current test handler in that package too, isolating the change of objects.py. No earlier fix was rebuilt. The early comparison to A181's .first uses its recorded behavioral reconstruction, not a source snapshot.

All final comparison subprocesses exited zero with empty external stderr. release and detection capture intentional diagnostics internally. The initial re-entry harness needed a callable observer for the model's synchronous close. I corrected the harness and reran the group. In the logs the columns are probe, variant, oracle and variant line counts, comparison, and number of unequal lines. That number includes diagnostic-only differences. Here are the current comparisons. The corresponding historical rows are in the same logs.

```text
borrow model 6 6 equal 0
contexts model 6 6 equal 0
frames model 12 12 different 6
graphs model 2770 2770 equal 0
lives model 172 172 equal 0
normalize model 15 15 equal 0
retained model 4 4 equal 0
back model 20 20 equal 0
clear model 48 48 equal 0
counted model 4 4 different 4
driven model 3 3 different 3
early model 32 32 different 14
factories model 316 316 different 12
guard_graphs model 2771 2771 equal 0
guardstop_graphs model 2771 2771 equal 0
interrupt model 8 8 equal 0
meta model 40 40 equal 0
nested model 638 638 equal 0
roots model 40 40 different 10
saved model 20 20 equal 0
stop_borrow model 6 6 equal 0
stop_contexts model 6 6 equal 0
stop_frames model 12 12 different 6
stop_graphs model 2771 2771 equal 0
stop_lives model 172 172 equal 0
stop_normalize model 15 15 equal 0
stop_retained model 4 4 equal 0
triple model 12 12 equal 0
inspect model 20 20 different 20
chain model 4 4 equal 0
hooks host 938 938 equal 0
hooks counted 938 938 equal 0
handled handled 44 44 equal 0
handled handled-counted 44 44 equal 0
hook_argument_ownership model 6 6 equal 0
hook_destructor_clears model 48 48 equal 0
hook_destructor_saves model 16 16 equal 0
hook_error_contexts model 6 6 equal 0
hook_error_graphs model 2770 2770 equal 0
hook_error_normalize model 15 15 equal 0
hook_error_remade model 40 40 equal 0
hook_error_retained model 4 4 equal 0
hook_failure_lifetimes model 123 123 equal 0
hook_failure_lives model 172 172 equal 0
hook_reentry model 638 638 equal 0
hook_report_lifetimes model 33 33 equal 0
hook_saved_exception model 20 20 equal 0
hook_saved_traceback model 20 20 equal 0
hook_stop_normalize model 15 15 equal 0
hook_throw_arguments model 12 12 equal 0
hook_throw_warning model 2 2 equal 0
observe model 60 60 different 60
methods model 96 96 different 4
owners model 60 60 equal 0
loans model 3 3 different 3
signals model 6 6 different 6
instrument model 72 72 different 42
release model 10 10 different 10
frames_gc model 36 36 equal 0
shapes model 18 18 equal 0
switch model 4 4 different 4
visible model 6 6 different 6
automatic model 48 48 different 48
automatic_counted model 48 48 different 48
cycle model 10 10 different 10
detection model 3 3 different 2
jit model 31 31 different 3
warm model 31 31 equal 0
jitwatch model 31 31 different 3

.venv/bin/python -m pytest -o addopts= -q -p no:cacheprovider -n 0 refmodel/tests/test_async_generator_cleanup.py
......                                                                   [100%]
6 passed in 21.63s

.venv/bin/python -m refmodel.selftest --seed N
refmodel selftest: 5040 operations over 84 worlds, seed 183: model == CPython; inline caches: 119888 hits, 9966 misses; store sites: 55 hits, 732 misses; class calls: 68 hits, 102 misses; type cache: 1363943 hits, 18458 misses; 1324 deaths in CPython's order (a collection's as a multiset)
refmodel selftest: 5040 operations over 84 worlds, seed 3152: model == CPython; inline caches: 120699 hits, 10346 misses; store sites: 82 hits, 706 misses; class calls: 73 hits, 94 misses; type cache: 1363236 hits, 20596 misses; 1312 deaths in CPython's order (a collection's as a multiset)
refmodel selftest: 5040 operations over 84 worlds, seed 2718: model == CPython; inline caches: 119000 hits, 11309 misses; store sites: 76 hits, 695 misses; class calls: 111 hits, 69 misses; type cache: 1350139 hits, 19070 misses; 1307 deaths in CPython's order (a collection's as a multiset)
```

All three selftests exited zero. audit.log records the HEAD and historical byte checks, normalized event orders, first vs last checks, identical JIT repeat and identical reruns of all three threshold sweeps on all three sides.

## What I did not run

No network, nightly lookup, build, make, C++ tools, pipeline, conformance, lint, sanitizers or wider pytest suite. I tested construction and release of three-argument throws. The cleanup model expressly refuses to drive a throw with a value or traceback. I tested selected, reproducible signal and callback boundaries, without attempting exhaustive asynchronous delivery or identifying JIT internals. No tracked files, new hook files or Git state were changed.

## Checked and correct

* The A177 chain and ordinary lifetime fixes, A179 class and normalization probes, A181 caller-link cases and StopIteration variants all pass. This includes the guarded graphs and nested re-entry. No additional handler or fresh raise changed the measured chains.
* Normal host and counted releases see the caller's handled exception or None. Saving the caller frame alone does not save the temporary. Ownership, release before the result, failure without a driver, retry, warning location and the supported factory paths agree in the ordinary default runs, subject to the older invalid-arity and driven-throw differences above.
* Both 44-line handled modes and all 17 kept programs agree. The focused module passed six tests. All three seeds passed. These checks do not cover the interleaving in A1 or directly enforce propagation of the consistency error in A2.
