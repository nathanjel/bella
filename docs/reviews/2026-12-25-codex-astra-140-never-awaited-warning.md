# A140 independent review of C-9-28

Base 08d7fdd vs working tree. Read CLAUDE.md first. Offline, pinned CPython 3.15.2, seed 0. No baseline edits. All files here are review artifacts.

**Verdict — changes needed.** The binary still stops at shutdown with an exception-held coroutine. Two smaller examples lose live warnings. The evaluators add an internal unraisable error on frame teardown. Start with plain.py, dedup.py, edge.py lookup and localexit.py. The last section ranks the results.

## Contract read from diff and W81

* The binary replaces the fatal Created coroutine path with lookup of the helper, fallback, unraisable reporting, potential resurrection, and saved exception state. It adds two sys functions and a persistent origin on a coroutine subclass. Exact and lean should agree here. D-24 and D-25 concern polls, not permission to remove origins. I use BELLA_FIDELITY=lean alongside BELLA_LEAN=1 because build.py:1396 reads the former.
* Both evaluators use the host coroutine and its finalizer. coroutines.py translates the call chain for origin tracking and interposes on the warnings module for live drops, replaying __del__ at a program site. The native fallback still runs at shutdown. A record should own the original object, at the program release site. The model tests a retained frame, independent of the warning library.
* D-06 covers traceback source text, D-20 the allocation hint, D-18 startup options, D-27 the closure without warnings. D-07 permits exit order variation with a floor on remaining globals and a guarantee about which objects are finalized. None excuses a lost live warning, wrong line, or altered hook argument.

## First observations

* Fresh replay via replay.py over the old archive finished in 108.62 s. 842/842 entries identical including 57 preludes, 6 examples, 360 cases with C++, 51 own modules, 367 input records and one refusal. Only the newly added case was excluded. size.cpp against both headers gives 232 bytes, alignment 8.
* **Host frames in implicit origins.** orig.py:44. Reduce to an async method named __pos__, depth 5, c = +instance, project c.cr_origin then close. CPython sees only orig.py:44 module. L1 sees eval1.py:1764 expr, 1703 arguments, 1817 expr, 1011 stmt, 988 block. L2 sees the program site then eval2.py:1343 run_code, 1291 run_in, run.py:174 _run_program, 154 main. All three status 0, no stderr. No deviation. The bridge misses the operator slot.
* **Raising unraisable hook.** errcase.py raise. Reduce to a hook raising ValueError at line 14, simplefilter('error'), task(A()) dropped. CPython stdout before, weak, hook RuntimeWarning RuntimeWarning True False True True True True True, arg, after 0, collected, done. stderr ignored hook, traceback, inspect at errcase.py:14, source, ValueError. L2 adds marks. L1 replaces the frame with eight eval1.py frames, lines 535,1498,1516,988,1029,988,1083,1451. Both keep stdout and status 0. Already so on HEAD (L1 starts at 520). D-06 does not excuse changed frames.

## Binary drops fallback on lookup failure (new, uncovered)

Small version of edge.py lookup (actual deletion line 102), also sweep.py lookup.

```python
import sys, warnings
async def f(): pass
def report(u): print(u.exc_type.__name__, u.object is None)
sys.unraisablehook = report
class Fake:
    def __getattr__(self, k):
        if k == '_warn_unawaited_coroutine': raise RuntimeWarning
        return getattr(warnings, k)
with warnings.catch_warnings(record=True) as bag:
    warnings.simplefilter('always')
    sys.modules['warnings'] = Fake()
    f()
    print(len(bag))
```

All status 0, stderr empty. CPython prints RuntimeWarning True then 1. Binary prints RuntimeWarning True then **0**. Both evaluators print the pin's counts. In edge.py the record is RuntimeWarning, f, edge.py:102, source identity True. L1 reports eval1.py:963 and L2 eval2.py:180, both True. HEAD already reported host sites 943 and 178. HEAD binary stopped at the first unstarted death. In Python/_warnings.c:1619–1644 only failure **calling** the retrieved helper with a RuntimeWarning sets warned. generator.cpp:109–118 catches lookup and invocation together. All eight distinct live sites lose their fallback in the compiled sweep. The deliberately raised RuntimeWarning inside a successfully retrieved helper correctly gives zero records on all legs.

## Evaluator interposition

* edge.py proxy replaces Fake's body by delegation alone. Same record locations and identity above, including the host leaks, no error, count 1 on all, status 0. In sweep.py that leak merges default locations (L1 six instead of eight). edge.py none sets the module entry to None. Count 0 all, one RuntimeWarning f on stderr with source, at the same respective locations, no hint. HEAD evaluators lost the warning altogether here. Removing the entry instead gives count 0, one at edge.py:102 on all and a hint except compiled (D-20). These programs hold warnings, so D-27 does not cover bad sites.
* New, uncovered, edge.py inspect. With just an unused async def and import warnings, types, operator, compare type(warnings) to types.ModuleType and operator.attrgetter('_warn_unawaited_coroutine')(warnings) to vars(warnings)['_warn_unawaited_coroutine']. Both True on CPython, HEAD evaluators and binary, both False on current evaluators. Direct equality still True. After del, hasattr False and getattr with None default returns None on all. No stderr, status 0. coroutines.py installs _Warnings, whose special read returns _dispatch even to indirect program reads.
* orig.py implicit was already wrong on HEAD (L1 starts eval1.py:1736, L2 appends eval2.py:1331). Both compiled fidelities match CPython. The raising hook binary matches CPython except for D-06.

## Highest impact — uncaught exception becomes a shutdown import stop

plain.py is the complete reproducer.

```python
async def f(): pass
def go():
    c=f()
    raise ValueError
go()
```

All stdout empty. CPython status 1, stderr traceback, plain.py:5 module with source and marks, :4 go with source, ValueError, one RuntimeWarning f at <sys>:0. Binary 70, same two frames sans source/marks (D-06), ValueError, then a stop importing warnings because sys.path is no list. No warning. **The program never touches sys.path.** Add only import warnings at the top (crash.py) and the same stop now names tokenize, frames 6 and 5. Neither D-07 nor D-27 allows changing exit status or losing a warning. In ending.py uncaught this also loses three finalizer witnesses. HEAD generator.cpp:659 already terminated at an unstarted coroutine. The failed import and failure to deliver the replacement behavior are specific to this step.

The path in call.cpp:4546 clears sys.path before sys.last_exc and last_traceback, then sets shutting_down later. unawaited_hook checks finalizing(), but _warnings.py:497 still asks for _showwarnmsg with import enabled, and :110 tests shutting_down. imports.cpp:393 rejects the cleared path. The tokenizer stop is the variant with the library present.

Both evaluators status 1, stderr traceback header and ValueError without user frames, then RuntimeWarning f at run.py:193 with source and hint. With import warnings, both additionally report an ignored coroutine exception, traceback, coroutines.py:171 _dispatch with source, Refused, before that warning. This extra error **is new**. HEAD warned at run.py:190 in both versions, no Refused. The host drops the exception frame after the evaluated frame is gone. This is outside D-06 and D-07. The same extra report occurs without an uncaught error under sys.exit below.

## Shutdown order and streams

ending.py uses separate pipes plus a second run with stderr and stdout on one pipe. In the following traces only out and cb-out go to stdout, in that order. Everything else goes to stderr. W means one RuntimeWarning for f at <sys>:0 unless a site is given. H is the allocation hint, S source. First, second and arg are independent bound writes to fd 2, so the formatted warning cannot hide the order. The pin uses -P -s. The two run.py launchers use their default program loader. The script adds its directory to reach peer140.py. plain.py proves that this is unnecessary for the failure above.

Normal status 0 starts with err end out callback last cb-out. Table gives the rest unless it shows the full trace. No other output.

| Row | CPython | L1 | L2 | Compiled | Verdict |
|---|---|---|---|---|---|
| global | first arg W second | same | same | first W arg second | D-07 |
| cell | first arg W second | same | same | first W arg second | D-07 |
| default | first arg W second | same | same | first W arg second | D-07 |
| peer | first arg W second | same | same | W first second arg | D-07 |
| cycle, reachable | first arg W second | same | same | first W arg second | D-07 |
| gone, unreachable, collection disabled | first arg W second | same | same | first second W arg | D-07 |
| kept as callback argument | err end out callback last W H arg cb-out first second | same | same | same less H | D-20, order exact |
| inside callback | err end out callback W ending.py:21 S H arg last cb-out first second | same | same | same less H | D-20, order exact |
| finalizer creates | first final W ending.py:16 arg second | W at eval1.py:1011 instead | same | same | L1 location outside D-07 |

HEAD evaluators missed W on global, cell, default, peer, cycle, gone and final. They matched kept, and L1 had eval1.py:991 for inside. The changed placeholder warning filter in eval1.py explains why late warnings can now surface. sys.is_finalizing() bypasses relocation during final.

* exit (try/finally around go, sys.exit(6)). Status 6 all. CPython err finally out W H arg callback last cb-out first second. Binary same less H (D-20). L1 and L2 err finally, the extra ignored coroutine / Refused traceback above, W run.py:178 S H arg out callback last cb-out first second. HEAD run.py:175 with the same early drop, no ignored report. This runs before the first stdout flush. Beyond D-07.
* uncaught. CPython status 1, err finally out traceback ending.py:60 module S marks, :30 go S, ValueError callback last cb-out W arg first second. Binary status 70, same through cb-out minus source and marks, then tokenize stop, no W, arg, first or second. Both evaluators status 1, err finally out traceback ValueError, extra ignored report, W run.py:193 S H arg callback last cb-out first second. HEAD as above. The callback boundary, missing finalizers, site and status are not permitted order variation.

## Error filters and resurrection

errcase.py has four modes, all status 0. No user exception escapes. All four legs agree on the following stdout. A means before weak, B means arg after 0 collected done. U is hook RuntimeWarning RuntimeWarning True False True True True True True. The booleans test object is None, object has the coroutine identity, finalization prefix, coroutine name in the context, closing delimiter, traceback identity and dead weak reference. Thus the hook object is **None**.

| Mode | stdout | stderr |
|---|---|---|
| default | A B | ignored coroutine, trace, _py_warnings.py:915 _warn_unawaited_coroutine, three source and mark pairs, RuntimeWarning. Binary omits the pairs (D-06) |
| inspect | A U B | empty |
| raise | A U B | ignored hook, frame differences described above |
| revive | A U after 1 collected revived True CORO_CREATED arg released done | empty |

For revive the warning helper passes the source through a temporary list before calling the real helper. The error hook moves it to saved. Argument destruction occurs during saved.clear(), with no second warning. With no rescue the weak reference dies before the hook and the argument before del returns. HEAD evaluator behavior already followed this order. The binary used to stop before releasing the argument.

## Whole sweep and individual probes

gen.py emits sweep.py and the genuinely no-warnings-import bare.py. Six states × eight live paths × 23 listener configurations = 1,104 combinations, each twice (2,208 creations). Fresh, suspended by send(None), thrown into before start, suspended via __await__().__next__(), closed before start and completed by send(None). The eight paths in order are del, rebind, return, expression, call argument, dying list, explicitly collected self-cycle, then an owner's __del__ saving the coroutine for a later drop. Same directory on all legs so source is available. See data/PROGRAM.LISTENER,live.LEG for the entire stream and status per run. ref is CPython, 1 and 2 evaluators, now compiled, h1 and h2 HEAD evaluators, old HEAD binary where run. comparison.txt gives counts in order record/show/helper/error/stderr followed by 1, 2, now, h1, h2. Equals means identical, D means identical after applicable D-20/D-27 omissions.

All live status 0. Only fresh warns. Every nonsuppressed record has RuntimeWarning, C.work and the creating object's identity (id compared live, never printed). Sites in sweep.py order 72,74,139,53,55,58,68,62. In bare.py only the return site changes to 113. Each stdout row names the state and path and lists two event sequences with returned record counts. End marker loaded True except compiled bare False. No stderr except where specified. Counts below are totals over both repetitions. All current legs match these reference counts except the previously identified proxy and lookup rows.

| Listener | CPython observations |
|---|---|
| startup, removed, bare | 8 stderr warnings, each with source and hint. Binary omits hint (D-20), bare omits import (D-27) |
| always | 16 records |
| default, record, registry, deleted, proxy | 8 records each, one per site |
| module, once | 1 record each at 72 |
| ignore, category, message, bymodule | 0. Matching category, case-insensitive pattern and module filters exercised separately |
| error | 16 unraisables, no records |
| show | 8 calls, RuntimeWarning C.work with those sites |
| helper, replaced | 16 helper calls each, identity True, no records |
| broken | 16 helper calls, 16 KeyError reports then 8 fallback records |
| warned | 16 helper calls, 16 RuntimeWarning reports, no fallback |
| none | 16 TypeError reports then 8 records |
| lookup | 16 RuntimeWarning reports plus 8 records. Binary 16 and 0 |

The registry row reuses the first occurrence's key. edge.py:76–81 separately primes a registry, adds the exact key for line 80 before first use and prints 0 all legs (HEAD L1 printed 1). In the two proxy rows L1's distinct sites are eval1.py:983,949,1503,1011,1823,274. The container and rescue warnings disappear into repeated host keys. Both current L2 sweep streams match the pin, although edge.py:102 exposes a host slot release in L2. No case of a wrong source identity among delivered sweep records.

Normal fresh drop is weak, helper/show, arg, leave. Return moves leave before weak. Recording delays arg until the record is released after return. Collection instead gives collect, weak, arg, helper, leave even when the record survives. Rescue gives save, back, weak, helper, arg, leave. Suspended send and next normally give weak, local, arg, but weak, arg, local under collection. Throw and close give arg before weak. Completion gives local, arg before weak. Never a second warning after rescue. With edge.py collect a cyclic owner's destructor and a record both retain the same source, counts kept 1 1 then after 1, site 58. edge.py flag gives False on last release and True in collection. Nested helper switches back to the original and drops another f at 37. Outer identity True, one record with different identity, correct everywhere. All status 0 empty stderr. edge.py iter del inside map now reports inside 1 at 29 on every leg. HEAD L1 had inside 0 and eval1.py:968, L2 inside 1 and eval2.py:178. Source was still correct.

## Origin tracking

orig.py, status 0, no stderr on all current legs. Exact and lean byte-identical to reference. L1 and L2 differ only in implicit + as above. Each row printed type, tuple identity, site tuple type and length, basename, line and function. Identity also persists across close. Depth sequence and getter after the operation, including exceptions, follows.

| Input | Resulting depth |
|---|---|
| 0, 1, 2, 5 | respectively 0, 1, 2, 5 |
| 2**90, -1, 1.5 | OverflowError, ValueError, TypeError respectively, all leave 5 |
| Index returning 2, True, False | 2, 1, 0 |
| 2147483647 | 2147483647, bounded by available frames in origin |
| 2147483648, -2**90 | both OverflowError, leave 2147483647 |

Zero gives None. Otherwise tuples of triples in nearest-first order clipped to depth. All orig.py, lambda 10, nested 10, method 11, multi 19, module 36. Separate module, partial and comprehension all one module frame at 38,39,40 respectively. Generator produce 17 then module 41. Finalizer __del__ 13 then module 42. Mapping module 45. For depths 0,1,2,5 changed to 5,4,3,0 before del, one RuntimeWarning each at :52, creation heading absent at zero, then present. 0,2,4,10 following lines, functions in reverse of the retained origin (module, multi, method, nested, lambda for five). D-24 and D-25 permit no origin omission. HEAD binary lacked the sys functions (call.cpp:2526 and following) and cr_origin was hardwired to None.

**No warnings closure at positive depth.** nolib.py uses only sys, depth 2, g returns f(), drop on line 6. CPython and evaluators print True for warnings loaded. Stderr W nolib.py:6 RuntimeWarning f, creation heading and four following origin lines (module 6, g 4, with source), drop source and hint. Binary prints False, W at 6 and drop source, status 0 all. D-20 covers hint. D-27 explicitly chooses C fallback, explaining both False and the absence of the Python helper. Its enumeration does not explicitly mention losing creation detail. The separate dedup.py probe below shows a change in count, which the entry explicitly excludes. HEAD L1 exposed host frames here, HEAD L2 matched.

## Ordinary paths and cost

* runtime.hpp:2479 adds declarations only. call.cpp:2310 registers the names in make_sys on every startup, removes their stops, and adds the lookup used only on the warning path. The stdout-preserving terminal routine and ordinary finalizer and callback catches at 741,4365,4379 are unchanged. generator.cpp:700–736 shares del_m for ordinary close and coroutine warning. Both paths save raising state. Finalized now goes on after the refcount call, still before the GC call. The new catch routes NotImplemented through the terminal routine. There is a kind test on teardown even for generators.
* control.py on HEAD and current binaries agrees exactly in seven modes. Ordinary normal stdout before weak finally del after. Bad inserts error ValueError True after finally. Cycle gives before weak del finally after. Pin and evaluators identical, status 0 empty stderr. For fin, callback, genstop, CPython and evaluators finish at 0, before del weak after (first two), before weak finally del after (third). Both binaries stop 70, one sys._getframe line (E-02), stdout before del, before del weak, before weak finally del respectively. edge.py stop in a warning helper prints refuse then same 70, where the three Python runs print refuse after and finish 0. No other terminal stop was removed.
* run.py:151 gates activation by needs_sites. modules.py:74 handles an imported first definition and :147 a reimport of warnings. eval2.py registers code weakly even when disabled but gates call redirects. eval1.py now limits the placeholder filter to SyntaxWarning, releases fast slots on normal return when active, and drops the for item temporary in both interpreters of statements even when inactive. Consequently ordinary behavior **did change**. sync.py uses map(T,[1]) then del item inside the loop, repeated inside a generator. CPython, current L1, L2 and binary print del 1 False, weak True, outer, del 2 False, weak True, inner, [1], weak True, del 3 True. HEAD L1 printed outer and inner before their respective del/weak pairs. This is a fix. control.py loop over a yielding generator still prints before inside del after at L1 vs before del inside after elsewhere, also on HEAD. No stderr, status 0, no deviation covers live timing.
* refmodel/objects.py:1245–1276 changes all last-reference finalizers. model.py with an ordinary __del__ retaining self shows del True on HEAD, del False now, then kept 1 True True and gone 0 False on both. This brings flag timing in line with CPython sync.py. The optional coroutine finalizer is separately modeled. No claim that all these files are observationally unchanged.

Callgrind Ir, seed 0, bench.py exact, same emitted text on both builds (also control.py). HEAD extracted under base from git archive and checked against git show HEAD for each production diff. count.sh measures a separate zero-iteration launch for each mode.

| Build and mode | 0 | 100,000 | Difference |
|---|---:|---:|---:|
| HEAD generator | 28,300,668 | 80,718,353 | 52,417,685 |
| Current generator | 28,329,582 | 80,726,812 | 52,397,230 |
| HEAD create and close | 28,303,631 | 259,402,270 | 231,098,639 |
| Current depth 0 | 28,302,744 | 247,889,149 | 219,586,405 |
| Current depth 1 | 28,297,439 | 368,270,352 | 339,972,913 |

Generator sum 4999950000. Exclusive counts on both 3,300,072 sum_impl, 3,000,038 gen_next, 8,000,084 resume, 15,900,226 generated resume. Its single gen_die went 38 to 42. Coroutine loop printed 100000. Depth zero does not walk the stack, but literal zero overhead is not supported. Exclusive make_coroutine goes 3.8M to 4.5M at zero and 16.5M at one. gen_die goes 3.8M to 5.5M, gen_close stays 1.8M. Total Ir actually fell at zero, with _mi_malloc_generic alone falling from 9,182,950 to 723,781. These are counts for this allocation pattern. No wall-clock speed claim.

## Exit sweep, controls and reproducibility

* whole.py repeats the live sweep, comparing the entire two streams in memory after removing only the local directory prefix, the binary hint difference and the bare module-presence difference. whole.log has 23 results. All 69 status and stderr comparisons pass. Three stdout comparisons differ, L1 proxy and lookup and compiled lookup. L1 and L2 run on native coroutine objects, so the warning can genuinely come from host release machinery, even though its source object remains correct.
* The remaining four placements use one process per listener and placement, six distinct names in each, with two lifetimes for the reporting hook. 552 combinations per lifetime. cleanrun.py leaves sys.unraisablehook alone on exit runs. For all 92 invocations per leg stdout end 0 6, status 0, stderr exactly one RuntimeWarning at <sys>:0 for new.global, new.module (on atexit), new.cell or new.default, never a started coroutine. Even ignore has the pin's late behavior. alone.py leaves a Python hook installed on sys, retaining the main namespace. Same stdout and status, but only the 23 module placements still print a warning, on every leg. See ends.txt. The joint 24-object end runs with the hook likewise show end 0 24 and only new.module, unlike HEAD evaluators which show no warning. Absence of stderr by itself does not prove absence of finalization. The separate ending.py witnesses avoid that inference.
* The generator size experiment and control programs used g++ -std=c++26 and the pinned interpreter. For Python runs, from val/a140 use the root .venv/bin/python with -P -s on the program, or the same interpreter with the absolute pipeline/l1/run.py or pipeline/l2/run.py before the program. PYTHONHASHSEED=0 and bytecode writes disabled throughout. buildlocal.py wraps val/wbuild.py and keeps its build-slot acquisition. It redirects compiled and staging output under this directory, uses existing content-addressed cache entries as read inputs, BELLA_ORACLE=off, explicit fidelity and local TMPDIR. df -h . before builds, 70 GiB minimum enforced. git show verified the extracted HEAD production files. No network. The supplied CPython tree has the two C sources, but not Lib/_py_warnings.py here. I used the pinned interpreter's copy, helper at 896, warn at 915. The two refmodel coroutine tests passed.

## Constructs still out of scope for implementation

afor.py, awith.py, acomp.py and agen.py each define a runnable operation on line 13. Defined-only mode gives defined, empty stderr, 0 on all legs. Run gives defined done, empty stderr, 0 on the pin. L1, L2, both HEAD evaluators and the binary print defined then a single refusal naming async for, async with, async comprehension or yield respectively, line 13, status 70. This is the intended P-1 boundary. No asynchronous generator warning implementation was assumed.

**types.coroutine differs.** legacy.py uses @types.coroutine on g at :2. CPython prints defined when idle, defined then 1 when driven, status 0 and no stderr. Both evaluators including HEAD match idle and print defined then stop 70 on the await at :6 naming types.coroutine without a line. The binary stops 70 even in idle mode with empty stdout and a code.replace stop, no user line. Executing a decorator already runs code. later.py therefore moves types.coroutine(g) into the async body at :5. Now idle matches on every leg. On run the pin prints defined then 1, the three others print defined then stop 70, same names as above, still no lines. E-02 explains the compiled bytecode stop. It does not supply the requested construct and location. The pre-existing test_await_token.py:83 accepts either name. No change in this step to the generator-based await path.

## Reduced controls on attribution

* localexit.py puts c=f() and sys.exit() inside a single try, printing finally from its finally block. All stdout finally, status 0. Pin stderr W <sys>:0 H. Binary W <sys>:0. Both evaluators ignored coroutine, trace coroutines.py:171 _dispatch with source, Refused, W run.py:178 S H. HEAD evaluators only W run.py:175 S H. This requires neither a second module nor a user hook.
* Built HEAD plain.py and crash.py both end 70 with the same ValueError frames as the current binaries and the original RuntimeWarning f stop in place of the import stop. Both current lean binaries repeat their exact counterparts' import stops. All eleven edge.py modes agree between compiled fidelities. HEAD legacy.py confirmed the same early code.replace stop, HEAD sync.py matched current binary, and the two emitted sync.py files compare equal.

## Depth affects which warnings are shown (new, outside D-27)

dedup.py reduces the difference to the following program.

```python
import sys
async def f(): pass
def a(): return f()
def b(): return f()
sys.set_coroutine_origin_tracking_depth(2)
for make in (a,b,a):
    make()
print('warnings' in sys.modules)
```

All status 0. CPython, L1 and L2 print True. Stderr has **two** RuntimeWarning f entries at dedup.py:7. Each has a creation heading and four origin lines, module 7 then a 3 or b 4, followed by drop source and hint. The repeated a is suppressed. Compiled prints False and **one** RuntimeWarning f at dedup.py:7 with drop source. The fallback in generator.cpp uses just the qualified name. It therefore supplies the same registry key for a and b. D-27 covers the unavailable module and D-20 the hint. D-27's observable explicitly preserves which warnings are shown and the registries. The missing second warning goes beyond that allowance. D-06 does not cover this. HEAD compiled stopped on the depth API. HEAD L2 matched, HEAD L1 had one warning at eval1.py:991 with host origin. As a Python-only diagnostic, explicitly blocking the import with sys.modules['warnings']=None in blocked.py also reduces the pin to one warning, consistent with the C fallback.

Built HEAD edge.py confirmed the old status 70 RuntimeWarning f stop on all ten dying-coroutine modes with no stdout. Inspection alone on HEAD compiled agrees with the pin. The new warning dispatch and both observable module-subclass differences are isolated from those older results.

## Final comparison and priorities

The unmodified C-9-28 source copied to case140.py matched CPython on both evaluators and the binary. Status 0, empty stderr, the first five records at 75, 78, 79, 83 and 86, all structured output equal, including the final explicit-source identity. The independent reductions above find failures outside that case. verify.py passed over the saved results (1,448 projected stream files including merged reruns and controls). The lean dedup.py output is identical to exact, including the missing second warning. See reproduction.md for the commands. I removed the temporary cache, staging directory and extracted HEAD copy after verification. The program sources, binaries, emitted main units and observations remain here.

1. **Compiled shutdown changes the process result.** plain.py and crash.py should exit 1. Both fidelities exit 70 and lose the warning. ending.py uncaught additionally loses the argument and both other finalizers. The old explicit stop has been replaced by an import stop.
2. **Compiled live warnings disappear.** dedup.py shows one of two warnings at positive origin depth without the library. edge.py lookup records zero instead of one after a RuntimeWarning during attribute lookup. Both reproduce in exact and lean. These are new behaviors of the replacement path.
3. **Both evaluators emit an internal error.** localexit.py and crash.py surface Refused from _dispatch. Host release sites and early teardown predate the change. The additional error is new.
4. **Evaluator visibility and sites.** The changed warnings type and indirect helper identity are new. Host locations, merged records with proxies, implicit operator origins, L1 finalizer sites and hook traceback frames remain outside the registered allowances. I found no substituted source among the records delivered.
5. **Existing boundaries.** types.coroutine has the early decorator stop and missing location described above. L1 still holds a generator's yielded value too long in control.py loop. Neither is a regression here. The ordinary map-loop timing change is a correction. Ordinary generator size and hot loop counts held. The literal zero-cost claim for creating and destroying coroutines did not.

### Limits

This was a focused offline review. I did not run CI, the full repository test suites or target corpora, evaluator closure mode, or a full lean Cartesian sweep. Lean covered all origin probes, the edge modes and both minimal uncaught cases. I used the archived types for the emitted-text comparison and the requested untyped build mode for review programs. The exit sweep observes what reaches the streams, with independent argument/finalizer witnesses in ending.py. It cannot count invisible callbacks after stream teardown. I did not enumerate every implicit C callback, test multiple interpreter threads or measure wall-clock performance. No tracked changes or git state changes were made.
