# A179 | Async generator hook failures

Independent review against HEAD `3a167a68` and the uncommitted refmodel changes. Local CPython 3.15.2 is the oracle. All review files are under val/a179/. I read CLAUDE.md first, A177 A1 and A2 and their programs, the A174 handled-exception review, the diff and the local C loop.

The C loop in Python/errors.c lines 199–240 cuts at most one edge, by identity, and skips chaining on a self-raise. The ordinary A1 and A2 examples are fixed. I would hold the change for two new ways the helper can replace the original error. It dispatches user-defined context access and repeats exception normalization. A read-only property also leaves a new retention cycle.

## Replays

`compare.py base` runs each side in a fresh process. Both new text files are the A177 programs byte for byte after four comment lines. `failure` (123), `report` (33) and `chain` (4) agree exactly with CPython here and each differs on the private HEAD model. See *.ref, *.model, *.head and *.head.diff for complete traces and each changed line. Inside the handler, CPython and this tree print `chain LookupError KeyError ValueError`, HEAD prints `chain LookupError ValueError NoneType`. `hooks` matches on host and counted (938 lines each). The kept `handled` matches on both variants (30 each). The historical 26 in docs/design.md line 346 describes the earlier test.

## A1 | Ordinary chains restored, new attribute dispatch regression

**New failure in `_pass_on` (objects.py 3015, 3020, 3024, 3029–31).** `contexts.py` calls `g.asend(None)`. A firstiter can simply raise an exception with a property named `__context__` whose getter raises ReadError. The model delivers ReadError instead. CPython's PyException_GetContext and PyException_SetContext access the BaseException field directly (Objects/exceptions.c 557–574). The helper calls user code on the failed value and on the caller's chain, even reading and writing the failed value when there is no active caller exception. Here are all differing rows. The error-link and caller-link fields give the actual links, read via the base descriptor.

| Probe | CPython | Current | HEAD |
|---|---|---|---|
| NoRead raised outside | caught NoRead | caught ReadError | caught NoRead |
| NoWrite raised outside | caught NoWrite | caught WriteError | caught NoWrite |
| Logged outside, setter records sys.exception() | no writes | Logged Logged | no writes |
| Failure in NoRead handler | caught Failure | caught ReadError | caught Failure |
| Hidden handler whose real context is Failure | Failure → KeyError, Hidden → Failure | Failure → KeyError, Hidden → NoneType | Failure → Hidden, Hidden → NoneType |

The last row is a remaining A1 case. The property returns None. C finds and cuts the real link on the model's second raise, but the helper misses it. The access-triggered changes in the first four rows are new. The NoWrite caller with no cut is a matching control. See contexts.{ref,model,head}. Use the unbound BaseException context descriptor for both reading and restoring fields. This also avoids a setter aborting the finally before its local deletions.

**Ordinary fields.** `graphs.py` compares 18 cases × three handler depths × five calls. Each row gives the hook's handled object, caught and active identities, a table at catch and again after catch (name/class, context and cause targets, suppression bit, traceback presence, group children), and the identities on leaving each scope. This encodes disconnected nodes and repeated links without truncation. Outside, the caller and its prelinked chain are available as ordinary objects, with no active handler. At depth two the outer handler also terminates the initial chain. There are direct reuses as well as raises under an inner handler detached from the caller to preserve links through the hook itself. Self, caller, tail, loop and cut cases terminate. An additional 5⁴ × 4 rows set every context graph on four objects or None with each object as the failure, then bare-raise inside the hook. CPython and this tree match 270/270 and 2,500/2,500. HEAD differs on 120 and 1,611 rows respectively. Full sides and differences are in graphs.*.

Python/errors.c 199–240 walks one successor at a time, checking for the target before testing the tortoise. By a repeated node all outgoing edges around the loop have been seen, or the next edge repeats a previously tested one. The first matching predecessor is the only one cleared. The identity list therefore suffices even for a cycle with two incoming edges to the same node. For the handled object itself the C skips the change, and writing back an already present predecessor is redundant with ordinary fields. The C replaces the failure's context only for a different active exception. It does not change the cause or suppression bit. The model's repeated linear scans are quadratic for long chains. The firstiter C path returns directly after decref (Objects/genobject.c 1689–1699).

## Tracebacks

`frames.py` saves just the traceback, removes the caller's link deliberately after catch and checks weak references with automatic GC disabled. While the traceback is still held all three referents (failure, caller, inner) are NoneType, and so is the reported failure in the last row. Every ordinary `_pass_on` frame has empty locals after propagation. It still has the usual frame back link. Model frames retain the host wrapper via self, independently of its explicit count. Here it is dead in the model and the heap is empty.

* CPython has `run first` on all five calls. HEAD has the factory, then two entries for `_init_hooks`. The new asend and athrow traces insert `factory _pass_on factory` in place of that single factory and `_init_hooks _pass_on _init_hooks` in place of the old pair. For next, `__anext__` precedes asend on both models. For close, aclose still occurs just once, with only the inner `_pass_on`. The repeated entries are calls and raises in the same frames.
* CPython reports `last` and both models have `_run_finalizer last`. HEAD's value/args and both finalizer locals disappear. The remaining result and answer are None. See frames.{ref,model,head} for the ordered names and all local keys.
* The extra Python frames predate the change and their number on firstiter failure increases here. I found no hook test or model guarantee requiring identical host traceback depth or frame names (design.md 336, 346 and DECISIONS.md 2627, 2669). The tests do depend on lifetimes through saved tracebacks. The failure text file also checks that `_init_hooks` has no failed local. The keep-alive check above applies to normal restoration. If user code interrupts the helper, the finally can fail too.

## A1 and A2 | A read-only property also defeats cleanup

In `retained.py`, Frozen exposes the actual context through a property without a setter. A static firstiter drops the generator argument, raises Frozen and deletes the local. The caller saves only the traceback from aclose. CPython and HEAD print

```
caught Frozen
with traceback NoneType
released NoneType
collected NoneType
```

This tree prints

```
caught AttributeError
helper locals context cut failed
with traceback Frozen
released Frozen
collected NoneType
```

The assignment at 3029 fails before 3032. The helper's frame still refers to Frozen, whose own traceback includes that frame. Even dropping the saved traceback leaves a cycle. This is new and reproducible with no caller handler, no custom setter and no manual cycle.

## A1 | Another raise can run a metaclass

`normalize.py` gives Failure a metaclass whose `__subclasscheck__` records its calls, returns True, and raises Unexpected above a selected limit. Each printed check is named Failure. Python/ceval.h 603 invokes `_PyErr_SetObject`, which calls PyObject_IsSubclass at errors.c 168 before the chain walk (Objects/abstract.c 2736–2770). CPython raises once in the hook. HEAD raises again in `_init_hooks`. With this fix the asend and athrow catches add a third normalization. `__anext__` delegates to asend. The send rows below also hold verbatim for next, throw and three apart from the method label. Restricting attribute access to the base descriptor alone would leave this behavior.

| Call and check limit | CPython class, original identity, checks | Current | HEAD |
|---|---|---|---|
| close 1 | Failure True 1 | Unexpected False 2 | Unexpected False 2 |
| close 2 or 9 | Failure True 1 | Failure True 2 | Failure True 2 |
| send 1 | Failure True 1 | Unexpected False 2 | Unexpected False 2 |
| send 2 | Failure True 1 | Unexpected False 3 | Failure True 2 |
| send 9 | Failure True 1 | Failure True 3 | Failure True 2 |

Thus a second check is older. The third check and loss of the original failure at limit two are new. See normalize.{ref,model,head}.

## A2 | Lifetimes

`lives.py` gives 172 matching rows. The model uses both host markers and counted firstiter, cached finalizer, frame, inner frame and successful answer. CPython uses ordinary host markers on both passes. Variants run outside and inside OSError. On failure it tries all five factories. A temporary argument's destructor installs hooks, drives a second generator through its first yield, releases it and returns before the catch. Three-argument athrow also supplies a real traceback holding its own marker. Saves include the hook, caller, traceback alone, firstiter destructor and argument destructor through a weak reference, and the error resurrecting itself in `__del__`. On successful first iteration, a failing finalizer runs on automatic release or via explicit `__del__` (model manual_del) followed by automatic release. The reporter can keep the exception or its traceback alone. Automatic GC stays disabled through the timed drops. All explicit count and heap assertions pass, including the generator and driver, cached hook and frame, and empty heap.gc.tracked at generator release and end. The factory borrows the caller's argument. The reentrant temporary is a host marker on both paths.

HEAD differs in 120/172 rows (62 host and 42 counted firstiter failures, 8 host automatic and 8 host manual cases). In the three-argument host row inside OSError with an argument destructor save, CPython and the current model drop tbarg then arg, complete nested first/yield/last/drop, catch Boom, and later drop the saved error. HEAD catches and drops Boom before dropping tbarg and arg, so the weak reference no longer provides the error. In manual report-tb, both reports occur on every side. CPython and current drop last before frame, HEAD drops last only after return and saved2. See lives.{ref,model,head} and lives.head.diff for every ordered event. The shorter kept failures show the same repairs. With asend and no save CPython and current give `del first NoneType / del arg NoneType / caught / del error NoneType`. HEAD gives `del first NoneType / caught / del error NoneType / del arg NoneType`. With a traceback save the cached hook goes before the frame here and on CPython, after saved on HEAD. In report's tb case CPython and current have `drop error NoneType / drop last NoneType / drop frame NoneType`, HEAD defers drop last until after clear.

`borrow.py` separately passes caller-owned arguments directly in asend and in each athrow form, keeping the error throughout. The generator and argument counts both remain one after failure. Retrying gives a single owned driver, two references each to the generator and argument, and no new firstiter call. Discarding the unstarted driver prints the warning class then drops the last argument reference. Without the retry, the argument dies at caller release. All six rows match on both models and all heaps empty. These check ownership at construction only. No driver is sent a three-argument throw.

## Runs and result lines

From the repository root, `source val/a179/env.sh` sets PYTHONHASHSEED=0, disables bytecode writes and confines scratch and Hypothesis storage to the review directory. I copied the package's top-level Python files under `val/a179/head/refmodel/` and used `git show HEAD:refmodel/objects.py` for its objects.py. No other top-level module changed. For the individual comparisons the launcher uses `.venv/bin/python -P -s PROG SIDE` with PYTHONPATH set to the repository root, or the private head directory for the baseline. chain_model.py also needs val/a177 for its sibling import. The kept handled runs use the test module with -m. For hooks.py the sides are ref, host and counted. For both hook_*_lifetimes.txt files they are ref and model. All completed with status zero and empty stderr. The columns in comparisons.log are program, comparison side, CPython lines, comparison lines and byte equality. Each .diff is against CPython.

```text
.venv/bin/python -P -s val/a179/compare.py base graphs lives borrow contexts retained normalize frames
failure model 123 123 equal
failure head 123 123 different
report model 33 33 equal
report head 33 33 different
chain model 4 4 equal
chain head 4 4 different
hooks host 938 938 equal
hooks counted 938 938 equal
handled handled 30 30 equal
handled handled-counted 30 30 equal
graphs model 2770 2770 equal
graphs head 2770 2770 different
lives model 172 172 equal
lives head 172 172 different
borrow model 6 6 equal
borrow head 6 6 equal
contexts model 6 6 different
contexts head 6 6 different
retained model 4 5 different
retained head 4 4 equal
normalize model 15 15 different
normalize head 15 15 different
frames model 12 12 different
frames head 12 12 different

.venv/bin/python -m pytest -q -p no:cacheprovider -n 2 refmodel/tests
bringing up nodes...
bringing up nodes...

........................................................................ [ 59%]
.................................................                        [100%]
```

Pytest exited zero, 121 passes (72 + 49). I ran `.venv/bin/python -m refmodel.selftest --seed N` for 179, 3152 and 2712. Results from seeds.log follow.

```text
refmodel selftest: 5040 operations over 84 worlds, seed 179: model == CPython; inline caches: 118629 hits, 11886 misses; store sites: 66 hits, 737 misses; class calls: 34 hits, 78 misses; type cache: 1339649 hits, 19286 misses; 1287 deaths in CPython's order (a collection's as a multiset)
refmodel selftest: 5040 operations over 84 worlds, seed 3152: model == CPython; inline caches: 120699 hits, 10346 misses; store sites: 82 hits, 706 misses; class calls: 73 hits, 94 misses; type cache: 1363236 hits, 20596 misses; 1312 deaths in CPython's order (a collection's as a multiset)
refmodel selftest: 5040 operations over 84 worlds, seed 2712: model == CPython; inline caches: 120506 hits, 10323 misses; store sites: 58 hits, 713 misses; class calls: 78 hits, 85 misses; type cache: 1347860 hits, 18796 misses; 1295 deaths in CPython's order (a collection's as a multiset)
```

## What I did not run

No network, remote CI, build, make, C++ tools, pipeline or conformance runs, wider suite, lint or sanitizer. I only reviewed the Python model. The extra traceback comparison concerns the host interpreter, and the results say nothing about compiled traceback contents. I did not change tracked files, either new text file or Git state.

## Checked and correct

* A177's ordinary firstiter chain survives, including the caller's links, reused exceptions, explicit causes and suppression, groups and BaseException, nested handlers and cycles. The caller regains the expected handled object. There is no missed deeper cut with ordinary fields.
* Normal propagation clears the helper's locals. The A177 temporary arguments and cached and reporting hooks die in CPython order, including with saved errors, saved tracebacks, reentry and manual finalization. The explicit counts and empty heaps agree with ownership on these paths.
* The kept tests and all three seeds pass. The passing comparisons leave the two user-code dispatch problems above open.
