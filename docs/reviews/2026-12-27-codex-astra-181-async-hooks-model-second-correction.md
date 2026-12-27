# A181 | Second review of the async generator hook fix

Independent verification against HEAD `3a167a68` and the uncommitted refmodel changes. I read CLAUDE.md first. The oracle is local CPython 3.15.2. All scratch files and outputs are in val/a181/. Scope is Python reference model only.

**Verdict — hold for a new lifetime regression.** The second fix resolves the two ordinary A179 findings. But a traceback saved *inside* firstiter now loses its link to the caller. Even a successful hook saving a handled exception changes when a caller's local dies and which exception its destructor sees. Separately, StopIteration can still be replaced or reconstructed by a metaclass. Two additional cleanup differences below already exist on HEAD.

## A1 | A saved hook exception loses the caller, new in this version

**saved.py** needs no traceback reads, frame access, tracing, metaclass or reference-count inspection. A successful static firstiter deletes its generator argument, catches Oops, appends that exception to a list and returns normally. The factory caller has an ordinary local with a destructor and a weak reference. After discarding the driver and generator it returns from within a Caller handler. The probe checks the weak reference after the handler, then clears the list. Automatic GC is off. For aclose the exact output is

```text
ref    close True Oops made-Caller RuntimeWarning-Caller return-NoneType Local hook-NoneType local-NoneType cleared-NoneType
model  close True Oops made-Caller RuntimeWarning-Caller local-Caller return-NoneType NoneType hook-NoneType cleared-NoneType
```

The expected warning is for discarding an unstarted driver on both sides. CPython drops the hook local and then the caller local at list clear. In this version the caller local is already dead when its weak reference is checked and its destructor saw Caller. **10/10 successes differ**, Oops and exact StopIteration on all five calls. The ten failures that save the exception and propagate it agree because the same exception acquires the caller's traceback entry.

**back.py** instead appends e.__traceback__ at the catch in firstiter. It optionally bare-raises. Now **20/20 differ**, including the simple failure with no driver

```text
ref    close False Oops caught-Oops return-NoneType Local hook-NoneType local-NoneType cleared-NoneType
model  close False Oops caught-Oops local-Caller return-NoneType NoneType hook-NoneType cleared-NoneType
```

HEAD and the first reconstruction match CPython in all 40 rows of these two programs. In a separate diagnostic run (`back.py SIDE inspect`, inspect.*) the saved hook frame's back chain after return explains the change

```text
ref         first run <module>
head,first  first _init_hooks aclose run <module>
model       first _park
```

At objects.py 3025–3034 and 3113–3123, the generator calls the hook, then suspends. Its frame no longer links back to the invoking stack. An early saved traceback does not gain entries when the error later propagates. This matters even without looking at frames. A test that saves only the finished traceback from the factory misses this direction of the lifetime error. I would keep the saved.py success and back.py failure as regression cases.

**early.py** also saves a traceback in a releasing destructor through a weak reference to the pending error. The 16 ordinary rows (scrub False) show the same new loss on both paths. For example

```text
ref    send arg Oops False first-Caller arg-Caller traceback caught-Oops return-NoneType NoneType hook-local-NoneType caller-local-NoneType clear-NoneType
model  send arg Oops False first-Caller arg-Caller traceback caught-Oops caller-local-Caller return-NoneType NoneType hook-local-NoneType clear-NoneType
```

The first fix matches all 16. HEAD already matches for firstiter but releases temporary arguments too late to make the save (`caught-Oops hook-local-Caller arg-Caller gone`). The 16 scrub True controls remove the traceback before bare raise. An older frame difference then becomes observable even as presence or absence

```text
ref    close first Oops True hook-local-Caller first-Caller NoneType caught-Oops caller-local-Caller return-NoneType NoneType clear-NoneType
model  close first Oops True hook-local-Caller first-Caller traceback caught-Oops caller-local-Caller return-NoneType NoneType clear-NoneType
```

All models add a traceback before firstiter release. CPython still sees None there. At argument release CPython sees None on the throws but a traceback on send. The first fix and current see a traceback on all three. On send the scrubbed saved traceback again loses the caller only in this version. All detailed row pairs are in early.*.

## Baselines and replays

`compare.py base` runs each side in its own process. Output is stored as NAME.ref and NAME.model with zero-context unified diffs against the oracle. NAME.head uses the private package under head/ with objects.py from `git show HEAD:refmodel/objects.py`. No other top-level module changed. For the first fix I used A179's saved results and a **behavioral reconstruction** under first/ (`reconstruct.py`, direct attribute reads and writes in the old helper and catches in the two factories). This is not a source snapshot. It reproduces all seven A179 .model files byte for byte including frame locals. New .first results below use that reconstruction. All comparisons are of Python programs, with explicit model ownership where applicable.

The six ordinary A179 comparisons agree including the descriptor traps, retention, metaclass limits, all 2,770 graphs, 172 lifetime and six ownership rows. The A177 hook modes agree on 938 lines each. Both kept handled modes agree on 44 lines, including StopIteration. All eight hook files pass separately as well. See base.log for counts.

### Tracebacks | frames.py

With the traceback held, all three weak references (error, inner and caller) are dead on every side, and so is the reporter's error. Automatic collection is disabled. See frames.{ref,head,first,model} for every local key. For send the frame names are

```text
ref    run first
head   run asend _init_hooks _init_hooks first
first  run asend _pass_on asend _init_hooks _pass_on _init_hooks first
model  run asend _let_go _park _init_hooks _let_go _park first
```

For next insert __anext__ before the first asend on all models. For either throw substitute athrow for asend. For close keep just aclose between run and the first _init_hooks. The finalizer trace is last in CPython and _run_finalizer last on all models. HEAD's finalizer local is gone in both fixes. The extra host frames predate the change. The new shape replaces the first fix's duplicate entries for re-raising with generator and delegation frames. _park has empty locals, _let_go has parked and error (None on this route), and the factory and _init_hooks have parked, raised and self. No first, argument, cached finalizer or failed local remains.

I found no requirement for identical Python helper frames in docs/design.md 336,346 or docs/DECISIONS.md 2627,2669. The 26 lines in design describe an earlier handled test. The kept tests do depend on lifetimes through saved tracebacks, presence of tracebacks in graphs, absence of failed in _init_hooks (hook_failure_lifetimes), and implicitly absence of _pass_on on the Frozen path (hook_error_retained prints a line per such frame). None compares the full stack. The general wording about never asking the class in test_hook_failures needs qualification for StopIteration.

## A2 | StopIteration normalization remains observable

`variants.py` generates stand-alone variants from A179. stop_contexts passes 6/6. stop_retained prints the same caught Frozen and three NoneType rows as the oracle with one insertion, `helper locals` with no keys. The first fix caught AttributeError and kept Frozen through release. HEAD agreed with CPython in this test. stop_frames inserts _pass_on() between each _let_go(parked) and _park() above. The error key is now gone from _let_go. All weak references are dead with the saved traceback. stop_lives and stop_borrow also match.

**The docstring at objects.py 3049–3054 describes one raise, not the whole operation.** stop_normalize.py has a metaclass that returns true up to a limit and then raises Unexpected. Each check records Failure. Below are the caught class, original identity and number of checks. The send rows also apply to next and both throws.

| Method and limit | CPython | HEAD | First fix and current |
|---|---|---|---|
| close 1 | Failure True 1 | Unexpected False 2 | Unexpected False 2 |
| close 2 or 9 | Failure True 1 | Failure True 2 | Failure True 2 |
| send 1 | Failure True 1 | Unexpected False 2 | Unexpected False 2 |
| send 2 | Failure True 1 | Failure True 2 | Unexpected False 3 |
| send 9 | Failure True 1 | Failure True 2 | Failure True 3 |

The second check dates to HEAD. The third dates to the first fix. The inner _init_hooks calls _let_go and the outer asend or athrow does so again if the escaping error remains a StopIteration. An Unexpected escaping the inner call now takes the ordinary bare-raise route. This is a real program-visible failure on the special path. The equivalent ordinary normalize.py now agrees entirely.

`meta.py` shows consequences beyond a callback count, even without a metaclass raising. Each row below gives the class, original identity, class of value, context and cause, suppression, constructor arguments by class and handled exception at each check. Under ValueError, the hook raises Failure(Token()) from a MemoryError while handling KeyError. CPython always gives

```text
Failure True Token KeyError MemoryError True init Token checks KeyError
```

With the second check made to return false, return false with a rejecting constructor, change the cause, or raise respectively, send gives

```text
Failure False Failure ValueError NoneType False init Token Failure checks KeyError ValueError ValueError
Replacement False NoneType ValueError NoneType False init Token Failure checks KeyError ValueError
Failure True Token KeyError OSError True init Token checks KeyError ValueError ValueError
Replacement False NoneType ValueError NoneType False init Token checks KeyError ValueError
```

The first line is a **new instance wrapping the original as its value**, with a different context, no cause and suppression off. Restoring the original's field cannot fix the replacement. These second-check effects already occur on HEAD (which additionally overwrites KeyError with ValueError on an ordinary re-raise). The third check permits the same effects one step later on all calls except close since the first fix. All 40 current rows match the first reconstruction. These are consequences of renormalization, independent of property access.

### Graph coverage

guard_graphs.py, stop_graphs.py and guardstop_graphs.py each match all 270 named cases and 2,500 four-node graphs plus `traps 0`. These preserve A179's topology, depth, handler and factory choices. The two stop sweeps use distinct StopIteration subclasses for all scalar nodes. Groups stay groups. The guarded sweeps install raising properties on context, cause, suppression and traceback, with a metaclass guarding the same names, __mro__, __bases__ and __class__. Setup and observation use the underlying base descriptors. I saw no access or missed restoration in these sweeps. Graphs compare traceback presence. Separate frame probes above compare entries.

## What is observable while parked

**New transient reference counts, no continuing retention on ordinary propagation.** roots.py disables automatic collection, uses a static firstiter, disconnects the inner exception and deletes the hook's own error variable. In the hook and argument destructors I measured the number of strong references to the error through a weak reference, discounting the getrefcount argument. For send without a save the events are

```text
ref    hook-Caller-1 arg-Caller-1 Fail
head   hook-Caller-1 Fail arg-Caller-0
first  hook-Caller-1 arg-Caller-1 Fail
model  hook-Caller-2 arg-Caller-2 Fail
model  hook-Caller-3 arg-Caller-3 Stop
```

The other sides keep their counts for Stop. The same holds for both throws. Next and close have no argument event. The suspended handler is the only handler holding the error, but its local error is another strong reference, and held is one more for StopIteration. These counts are host observations (E-05 in docs/dialect-spec.md), distinct from model .refs.

Each roots row ends with three pairs, the live named referents and number of live _park objects before dropping the save, after dropping it and after collection. For send with just the traceback CPython gives `local 0 - 0 - 0`, HEAD `local,wrapper,arg 0 - 0 - 0`, first `local,wrapper 0 - 0 - 0` and current `local,wrapper 2 - 0 - 0`. The two closed generators are new (one on close). Each has gi_frame None. Saving only those generators gives `- 2 - 0 - 0` and saving only their empty traceback frames gives `- 0 - 0 - 0`. On the other sides there is no such object to save. Neither alone retains the caller's local, frame marker, hook, caller exception, inner exception, argument, wrapper or error. With the whole traceback the model's self keeps the host wrapper as on HEAD, despite zero model refs, a dead generator and empty tracked heap. The caller local is held on CPython too. All weak references clear before collection on the current model.

### Re-entry, nested handlers and actual raises

nested.py agrees on 638/638 rows. The already initialized generator yields 1 through another __anext__ while firstiter is running, or from the release of firstiter or an argument during suspension. The driver starts at one, generator at two, then driver dies and generator returns to one. No second firstiter runs. A synchronous generator resumed from InHook sees its suspended Nested handler and then InHook. It returns control to InHook. The hook and releases see Caller or NoneType as appropriate. A host __del__ raising Destructor or raising SIGUSR1 whose handler raises Signal gets one matching unraisable report. For example, both sides give

```text
1 send StopIteration hook signal first-Caller enter-Caller pause-Nested back-Caller resumed-Nested leave-InHook throw-InHook hook-Caller signal-Caller report-Signal-Caller-Caller arg-Caller caught-StopIteration StopIteration True InHook OSError True True after-Caller end-Caller
```

The identity checks cover GeneratorExit, StopAsyncIteration, KeyboardInterrupt, SystemExit, ExceptionGroup, BaseExceptionGroup, plain StopIteration, two subclasses (one traps value, __class__, __context__ and metaclass reads), RuntimeError and a real RuntimeError explicitly raised from StopIteration. The value token survives by identity. Every RuntimeError is the hook's own instance. No tested StopIteration turned into RuntimeError. The C-level MRO test routes the stop instances to a yield and close before they could leave the generator by a raise. The ordinary route propagates the actual RuntimeError without guessing from its cause.

### Interrupted propagation

interrupt.py uses a line trace solely to deliver SIGUSR1 after deleting first or value but before propagation. The handler raises Interrupt. This is a deterministic model interruption test. CPython has no such Python line, so its control receives no injected signal. This is distinct from the same-stimulus signal rows in nested.py. For the inner Oops case, the essential results are

```text
ref    hook-Caller caught-Inner-Oops       caught Oops Inner LookupError 0 after NoneType - - 0
head   hook-Caller signal-Caller caught-Caller-Interrupt caught Oops Inner LookupError 0 after Oops Inner LookupError 0
first  hook-Caller signal-Caller caught-Caller-Interrupt caught Oops Inner LookupError 0 after Oops Inner LookupError 0
model  hook-Caller signal-Caller caught-Caller-Interrupt caught Oops Inner LookupError 1 after NoneType - - 0
```

The last number counts live parked generators. The interrupt traceback initially holds the interrupted frame. On dropping it without resuming, generator and error both disappear before GC. In both historical models the inner failure survives to collection. The outer window dates to the first fix. HEAD has no equivalent after deleting value. In both current windows explicit close with the failure held for inspection gives `close NoneType True True` (return class, traceback/context/cause/suppression unchanged, gi_frame gone). After dropping the inspecting reference the regular failure dies immediately. Stop remains until the interrupted frame releases held. **No warning or unraisable report** from either kind of close, implicit or explicit, in any row.

**New, requiring frame introspection.** clear.py exercises a destructor that has access to the pending error. Detaching its traceback and traceback.clear_frames both agree with CPython. Explicitly walking the traceback and closing its suspended f_generator changes the ordinary error on all five calls from firstiter's destructor and all three argument releases. For example

```text
ref    close first Oops close first-Caller done-Caller caught-Oops True Caller token-NoneType
model  close first Oops close first-Caller done-Caller caught-StopIteration False Caller token-NoneType
```

The exhausted iterator's next in _let_go (3039–3041) raises a fresh StopIteration. This differs from abandoning propagation entirely. A genuine Stop still propagates intact via held. Neither historical model has this generator. HEAD additionally postpones the argument destructor until after the probe deletes its error global, so those rows record an unraisable NameError there (A177 A2). The explicit interference requires frame attributes, excluded by E-02, and the timing instrumentation of interrupt.py is E-03. I would separate these implementation observations from failures of ordinary hook code.

## Factory and driver lifetimes

factories.py checks host and counted ownership, both handler depths, immediate temporary and caller-owned arguments, success, failure and StopIteration, dropping either owner first and driving supported forms. An owned return of the generator itself increments the model count before returning it. For a successful callback the driver owns one generator reference after release of that result. The driver starts at one, generator and caller-owned counted argument at two. Failed first use leaves them at one and produces no driver. All count, weak reference and empty heap assertions pass. 304/316 event lines agree, including **all construction and unstarted disposal rows**. A host result destructor raising DropError produces exactly one matching report. For example, both sides give

```text
host 1 three noisy owner False first-Caller first-drop-Caller answer-Caller reported-DropError-Caller driver-Caller owner-release-Caller RuntimeWarning-Caller gone-Caller last-Caller last-drop-Caller frame-Caller tbarg-Caller arg-Caller driver-release-Caller return-NoneType cleared-NoneType
host 1 three stop owner False first-Caller first-drop-Caller tbarg-Caller arg-Caller caught-Stop gone-Caller last-Caller last-drop-Caller frame-Caller owner-release-Caller return-NoneType cleared-NoneType
```

triple.py separately supplies three distinct disposable objects as athrow inputs so that even its first argument's release is visible. This probes only factory construction and disposal. All 12 match. On failure temporary inputs go tb, value, type before the catch. On successful disposal with the caller's generator reference gone, RuntimeWarning and the cached last hook precede type, tb, value. The three borrowed arguments' counts match the generator's after construction and failure. This complements the real traceback and exception in factories.py and lives.py. The independent borrow rows also check retry after a failed first use.

### Older difference | driving a one-argument throw

All 12 differences in factories.py are the driven single-argument throw into a fresh generator, across three successful hook results, both styles and both depths. For instance, the differing portion of `host 1 throw self drive False` is

```text
ref               driver-Caller sent-ArgError arg-Caller frame-Caller driver-release-Caller
head,first,model  driver-Caller frame-Caller sent-ArgError arg-Caller driver-release-Caller
```

driven.py removes hooks entirely and varies only retention of the thrown error's traceback. Output through the last relevant event is

```text
ref normal  caught-Thrown leaving-Thrown frame-NoneType discarded-NoneType
ref detach  caught-Thrown frame-Thrown leaving-Thrown discarded-NoneType
ref tb      caught-Thrown leaving-Thrown discarded-NoneType return-NoneType frame-NoneType clear-NoneType
models all  frame-NoneType caught-Thrown leaving-Thrown discarded-NoneType return-NoneType clear-NoneType
```

The real generator frame is kept by the thrown exception's traceback, including when saved past driver release. Removing that traceback in the handler releases the marker there. The model calls gen._finish() before raising the argument (3298–3304) and drops the marker immediately. This predates both fixes.

### Older difference | a counted destructor raises

counted.py puts a raising __del__ in a RefClass, following the kept tests' counted callback convention. This differs from a host destructor, which runs under CPython's unraisable handling even on the model side. In RefObject._run_finalizer and _finalize_from_dealloc (1258–1279) the callback is called directly. Broken escapes before the temporary count and deallocation are finished. The following are the exact current and CPython event sequences for firstiter raising Boom and the successful result destructor raising Broken. The final tracked count on the CPython side is a zero placeholder for the model-only heap.

```text
ref    first Boom drop-first-Caller unraisable-Broken-Caller arg-Caller caught-Caller-Boom hook-error-Boom after-NoneType end-Caller return-NoneType gc-NoneType tracked 0
model  first Boom drop-first-Caller arg-Caller caught-Caller-Broken hook-error-Boom after-NoneType end-Caller return-NoneType gc-NoneType tracked 1
ref    result ok drop-first-Caller drop-result-Caller unraisable-Broken-Caller driver-Caller RuntimeWarning-Caller arg-Caller end-Caller tracked 0
model  result ok drop-first-Caller drop-result-Caller arg-Caller caught-Caller-Broken end-Caller tracked 1
```

Stop gives the same first pair with Stop substituted for Boom. When firstiter succeeds and its own destructor raises, CPython reports Broken before drop-result and makes the driver. This model gives `drop-first-Caller arg-Caller caught-Caller-Broken end-Caller tracked 2`. HEAD and first also propagate Broken on all four rows with the same residual counts. On failures the old models additionally hold Boom or Stop until GC and HEAD drops the argument late. The new parked failure disappears with the interrupt traceback here too. This is a general limitation of the counted callback implementation and does not arise with a normal host __del__.

## Runs and result lines

I ran from the repository root with `source val/a181/env.sh`, disabling bytecode writes and directing temporary and Hypothesis storage under this review. `bash val/a181/run.sh` repeats the probe matrix. Each program runs with `PYTHONHASHSEED=0 .venv/bin/python -P -s PROG SIDE`. The current model uses PYTHONPATH set to the repo root, the baselines use their private package directories, and the new CPython probes use an empty PYTHONPATH. A177 hooks, the two kept lifetimes programs and the handled module also import the repository on their oracle side. The handled invocation uses `-m refmodel.tests.test_async_generator_cleanup`. The optional inspect runs are separate. All final probe processes exited zero with empty stderr. all.log includes historical comparisons and the individual .diff files give every differing line. The final column counts unequal corresponding lines for equal-length files. Different rows include deliberate instrumentation and reference counts.

```text
contexts model 6 6 equal 0
retained model 4 4 equal 0
normalize model 15 15 equal 0
graphs model 2770 2770 equal 0
lives model 172 172 equal 0
borrow model 6 6 equal 0
frames model 12 12 different 6
hooks host 938 938 equal 0
hooks counted 938 938 equal 0
handled handled 44 44 equal 0
handled handled-counted 44 44 equal 0
hook_argument_ownership model 6 6 equal 0
hook_error_contexts model 6 6 equal 0
hook_error_graphs model 2770 2770 equal 0
hook_error_normalize model 15 15 equal 0
hook_error_retained model 4 4 equal 0
hook_failure_lifetimes model 123 123 equal 0
hook_failure_lives model 172 172 equal 0
hook_report_lifetimes model 33 33 equal 0
stop_contexts model 6 6 equal 0
stop_retained model 4 5 different -
stop_normalize model 15 15 different 15
stop_frames model 12 12 different 6
stop_lives model 172 172 equal 0
stop_borrow model 6 6 equal 0
guard_graphs model 2771 2771 equal 0
stop_graphs model 2771 2771 equal 0
guardstop_graphs model 2771 2771 equal 0
meta model 40 40 different 40
nested model 638 638 equal 0
factories model 316 316 different 12
roots model 40 40 different 40
interrupt model 8 8 different 8
counted model 4 4 different 4
clear model 48 48 different 8
triple model 12 12 equal 0
driven model 3 3 different 3
early model 32 32 different 32
back model 20 20 different 20
saved model 20 20 different 10

.venv/bin/python -m pytest -q -p no:cacheprovider -n 2 refmodel/tests
bringing up nodes...
bringing up nodes...

........................................................................ [ 59%]
.................................................                        [100%]

.venv/bin/python -m refmodel.selftest --seed N
refmodel selftest: 5040 operations over 84 worlds, seed 181: model == CPython; inline caches: 122529 hits, 12809 misses; store sites: 56 hits, 731 misses; class calls: 42 hits, 104 misses; type cache: 1358876 hits, 16922 misses; 1257 deaths in CPython's order (a collection's as a multiset)
refmodel selftest: 5040 operations over 84 worlds, seed 3152: model == CPython; inline caches: 120699 hits, 10346 misses; store sites: 82 hits, 706 misses; class calls: 73 hits, 94 misses; type cache: 1363236 hits, 20596 misses; 1312 deaths in CPython's order (a collection's as a multiset)
refmodel selftest: 5040 operations over 84 worlds, seed 2718: model == CPython; inline caches: 119000 hits, 11309 misses; store sites: 76 hits, 695 misses; class calls: 111 hits, 69 misses; type cache: 1350139 hits, 19070 misses; 1307 deaths in CPython's order (a collection's as a multiset)
```

Pytest exited zero, 121 tests passed (72 + 49). All three selftests exited zero. I checked the private HEAD objects.py against git show again after the runs.

## What I did not run

No network, remote CI, make, builds, C++ tools, pipeline, conformance, wider pytest suite or lint. I did not send a three-argument throw with a value or traceback into the model. That operation explicitly raises ModelError outside the cleanup experiment (3278–3279). I tested the requested factory, ownership and discard on both sides. The signal tests exercise chosen windows, not every possible instruction boundary. I did not change tracked files, the new hook files or Git state.

## Checked and correct

* The ordinary A177 chain and A179 class-access and renormalization failures are fixed. The named and exhaustive graph sweeps, including guarded descriptors and StopIteration variants, preserve the measured identities, links, causes, suppression and traceback presence.
* The original saved-error and completed-traceback lifetime probes, all five factory ownership paths, cached and reporting hooks, and re-entry and nested handler checks agree. No tested StopIteration was converted to RuntimeError. The parked generators close without extra diagnostics on interruption.
* Both 44-line handled comparisons, the eight kept files, the reference-model tests and three selftests pass. Those checks miss the new early-save lifetime regression and the remaining StopIteration metaclass behavior above.
