# A144 | Second independent review of C-9-28

Base 159e554a and the uncommitted changes. Offline, pinned CPython 3.15.2, seed zero. Read CLAUDE.md first. All paths below are repository relative or relative to this directory. The first review's inputs and drivers are copied here. Replay started before the new probes. Findings 4, 5 and 7 are the main reasons to request changes.

## 1. Uncaught errors still lose whole frames on both evaluators

Use plain.py as supplied.

```py
async def f(): pass
def go():
    c=f()
    raise ValueError
go()
```

All Python runs have empty stdout and status 1. CPython stderr is a traceback header, plain.py:5 in <module> with source and marks, :4 in go with source, ValueError and one RuntimeWarning for f at <sys>:0. L1 and L2 print the header, ValueError and the warning without either frame. crash.py adds import warnings and shifts the two sites to 6 and 5. ending.py uncaught has 60 and 30. Both evaluators now give the right callback boundary and no internal Refused error. The omission predates this repair. D-06 explicitly retains file, line and function in **each** entry. The evaluator substitution in pipeline/tests/test_coroutine_never_awaited.py:test_review removes more than D-06 allows.

Python/pythonrun.c:697–744 stores last_exc and the three legacy values, then calls the hook with traceback. Lines 1135–1174 try the standard traceback printer. Python/pylifecycle.c:2300 and 1683–1693 put callbacks before clearing those references. See ordinary/sites_uncaught.py for the control without any async function. CPython and both changed evaluators print finally, callback True True, del 1, del 2. HEAD on both prints finally, del 1, del 2, callback False False. Neither evaluator version prints the three reference frames. This correction depends on activating sites.

## 2. Operator-created origin still contains implementation frames

orig.py:44 reduces to setting depth 5, defining async f(self), assigning __pos__ = f on a class and closing c = +instance after inspecting its cr_origin. CPython gives only (orig.py,44,<module>). L1 gives eval1.py lines 1780 expr, 1719 arguments, 1833 expr, 1269 stmt and 1239 block. L2 gives the correct triple followed by eval2.py:1352 run_code, :1300 run_in, run.py:182 _run_program and :161 main. Status 0, no stderr. The operand bypasses callee. Objects/genobject.c:1145–1156 and 1541–1569 count available complete frames and build nearest-first triples. D-24 and D-25 concern polls and signals. Neither grants extra origins.

## 3. Raising the error hook still exposes L1

errcase.py raise sets simplefilter('error') and has sys.unraisablehook raise ValueError. CPython and both evaluators print before, weak, hook RuntimeWarning RuntimeWarning True False True True True True True, arg, after 0, collected, done. Status 0. CPython stderr reports the ignored hook with one frame errcase.py:14 inspect and ValueError. L1 substitutes eight eval1.py frames (490, 1514, 1532, 1239, 1289, 1239, 1343, 1463). L2 keeps the frame but adds marks. D-06 permits omission of text and marks in release reports. It does not cover replacing frames or adding a spurious mark. Python/_warnings.c:1619–1644 reports the error and suppresses a second warning after a RuntimeWarning from invocation. The exception report itself uses the traceback path above.

## 4. New regression on both evaluators — indirect depth access

depth.py, reduced to the relevant calls (the file also checks direct and callback controls).

```py
import sys, functools
g=sys.get_coroutine_origin_tracking_depth
s=sys.set_coroutine_origin_tracking_depth
s(5)
print(functools.partial(g)())
functools.partial(s)(2)
print(g())
```

CPython and both HEAD evaluators give 5 then 2. Both changed evaluators give **1 then 5**. All status 0 and stderr empty. The direct read is 5, and a Python callback setting 3 leaves 3 everywhere. No coroutine is needed. Python/sysmodule.c:1395–1415 delegates to Python/ceval.c:2552–2568 which stores and returns the thread setting. It never clips the setting to available frames. Objects/genobject.c:1541–1552 clips only the tuple. pipeline/l1/coroutines.py:callee wraps the partial, temporarily sets depth to one available frame, and restores 5 after the indirect setter. The special getter and setter wrappers only intercept the functions by identity.

## 5. Evaluator registry versions change which warnings get shown

prime.py in full.

```py
import sys
async def f(): pass
__warningregistry__={'version':0,("coroutine 'f' was never awaited",RuntimeWarning,4):True}
f()
print(__warningregistry__['version'],len(__warningregistry__))
```

CPython prints 0 2 and nothing on stderr. L1 prints 33 2, L2 prints 42 2, both also print RuntimeWarning for f at prime.py:4 with source and allocation hint. All status 0. HEAD L2 already has the same result. HEAD L1 gives 0 2 but warns at eval1.py:1252. The absolute counter depends on the launcher's own prior filter mutations. Python/_warnings.c:168 initializes zero, :613–646 clears on stale versions and returns a hit otherwise, :848–855 skips delivery for a hit. D-27 explicitly preserves registries and counts. Removing warnings and _py_warnings from sys.modules does not reset the host C counter. The same offsets appear in ordinary version reads with no prefill.

## 6. An exit from a finally after a pending return

ordinaryexit.py has a local with a printing destructor and an atexit print. Its body ends in `try: return 1` and `finally: sys.exit("bye")`. CPython and L2 print del then callback. L1 prints callback then del, both before and after the patch. All exit 1 with bye on stderr. The nested test program also shows this for a very large integer exit code. Python/pythonrun.c:642–692 drops the SystemExit (including its traceback) before Py_Exit, then Python/pylifecycle.c:2300 runs callbacks. D-07 concerns objects still alive at exit. This local should already be gone. The finally that supersedes a raised ValueError with exit 7 agrees across the five runs.

## Ordinary programs and runner

syncgen.py wrote 40 pairs with no async definition or coroutine. The plain member starts with pass after importing sys. The sites member calls sys.set_coroutine_origin_tracking_depth(0) on the same line. This matters because pipeline/l1/run.py:143–160, 182–204 gates the early collection, warning module removal, last exception and SystemExit changes. The explicit collection precedes construction of the new main module. No program finalizer can belong to that module yet. Collection counts themselves are D-04. The late activation path in modules.py does not retroactively repeat that collection. L1's deletion of the loop value is unconditional. The new reversed fast-slot release at eval1.py:1514–1520 only runs on normal returns when enabled.

The 400 subprocesses used identical absolute program arguments, -P -s, seed zero. HEAD was extracted with the requested git archive paths into head/, with additional build inputs extracted there for the C++ comparison. Each cell compares the whole (return code, stdout, stderr) to the same pin run. 37 files changed on L1 and 16 of those also changed on L2. Raw differences include object addresses and differing source roots. The stars below separate these. No raw HEAD-only match was lost in this 80-file set. The separate positive-depth partial test above **does** lose a HEAD match.
## All changed ordinary inputs

The raw comparison used status and both byte streams before sanitizing. In this table T means only the tree matched CPython, H means only HEAD matched, = means both matched, N means neither matched, U means unchanged but wrong. An asterisk marks differences that vanish after replacing variable object addresses and the archive/repository roots. All 80 results including unchanged rows are in ordinary.tsv. Per-program JSON retains both streams and status with local prefixes and addresses removed.

| Program in ordinary/ | L1 | L2 |
|---|---|---|
| sites_ret.py | T | = |
| sites_closure.py | T | = |
| plain_loop.py | T | = |
| sites_loop.py | T | = |
| plain_gen.py | T | = |
| sites_gen.py | T | = |
| sites_uncaught.py | N | N |
| sites_chain.py | N | N |
| sites_badexit.py | N | N |
| plain_atexit.py | N | N* |
| sites_atexit.py | N | N* |
| plain_atexit2.py | N | N* |
| sites_atexit2.py | N | N* |
| sites_loaded.py | T | T |
| plain_finalraise.py | N | N* |
| sites_finalraise.py | N | N* |
| sites_localorder.py | T | = |
| plain_warn0.py | N* | = |
| sites_warn0.py | T | = |
| plain_warn1.py | N* | = |
| sites_warn1.py | T | = |
| plain_warn2.py | N | = |
| sites_warn2.py | N | = |
| plain_warn3.py | N | = |
| sites_warn3.py | N | = |
| plain_warn4.py | N | = |
| sites_warn4.py | N | = |
| plain_warn5.py | N | N |
| sites_warn5.py | N | N |
| plain_delwarn1.py | N* | = |
| sites_delwarn1.py | T | = |
| plain_delwarn2.py | N | = |
| sites_delwarn2.py | N | = |
| plain_delwarn3.py | N | N |
| sites_delwarn3.py | N | N |
| plain_delwarn4.py | N | N |
| sites_delwarn4.py | N | N |

* The map and yielding-generator loops now print del before loop. In sites_ret L1 now drops 2,1 before done instead of 1,2. In sites_closure the unused local now dies before done and in sites_localorder locals die 2,1,0 before done. HEAD printed done then 0,1,2. Python/frame.c:93–103 unwinds from the stack pointer down to locals. The same three cases without activation retain the old L1 discrepancy. Rebind, del, item/attribute replace and delete, clear, cell, discard, caught unwind, nested calls and end all match on both versions. Both L1s still drop keyword arguments in order 1,2 instead of 2,1 in kwargs.
* In sites_uncaught, sites_chain and sites_badexit the callback now sees both sys values and precedes both del lines. CPython's chain includes the original KeyError or SystemExit as well as the final exception. Both runners still print only the final header and exception. The inactive variants retain the old callback behavior. sites_loaded correctly starts with warnings absent. Without activation both hosts start with it present. This also explains why an unused tracking operation can change an ordinary program's outcome.
* warn0 through warn5 use all twelve built-in warning classes, including Warning itself, with an always filter. Pin locations by level are 6,6,7,8,10,<sys>:0. L1 with sites fixes 0 and 1. Its levels 2–5 show eval1.py:1842,1269,1239,1532 vs HEAD 1805,1252,1229,1500. Without sites L1 gives eval1.py:213,213,1844,1271,1239,1532. L2 matches through 4 then gives eval2.py:1352 vs HEAD 1331. For delwarn the four drops are rebind, delete, clear and return. At level 1 L1 with sites fixes all four. Level 2 should give 10,12,14,16 and instead gives 1842 four times. L2 matches 1–2 and leaks a runner frame for the last drop at 3 and all at 4. Python/_warnings.c:1042–1089 walks external frames and uses <sys>:0 past the outermost. These are warning locations, outside D-06.
* In atexit, the failing SystemExit and ValueError callbacks still allow the last print, status 0. In atexit2 the uncaught error sets status 1 before the KeyError callback. finalraise ignores ValueError from __del__ and ends at 0. As in errcase raise, both L1s expose host frames with changed lines and both L2s add a marks line (whitespace here). The raw differences on L2 in these six files disappear after address masking. No changed program status between HEAD and this tree in this sweep.

## First review disposition

W below means one RuntimeWarning for the named unawaited coroutine. H is the optional tracemalloc hint. Each program is here with its original line numbers. data/ holds runner.py's status and projections by program, mode and leg. The ending runs also have .both for ordering across the two streams. Probes with full text are in probes/. Python/_warnings.c:224–256 gates importing the helper on interpreter finalization, :1619–1644 distinguishes a failed lookup from a failed invocation. Objects/genobject.c:107–162 (called gen_finalize in this checkout) checks CO_COROUTINE and FRAME_CREATED and saves/restores the active exception. Deallocation invokes the finalizer before clearing the frame at :210–227. Lib/_py_warnings.py:896–916 supplies the origin suffix, stacklevel 2 and the coroutine as source. I used the pin's installed Python library for files absent from the source subset.

| A140 program | CPython | L1 | L2 | Compiled |
|---|---|---|---|---|
| plain, crash | 1, two frames then ValueError and W at <sys>:0 | Missing both frames | Missing both frames | D-06 only, both frames and W retained, status 1 |
| ending uncaught | 1, same diagnostic, callback and last before W, arg first second after | Missing both frames | Missing both frames | D-06 only |
| localexit | 0, finally, W at <sys>:0 H | Same | Same | D-20 |
| ending exit | 6, finally, stdout flushed, W H arg before callback | Same | Same | D-20 |
| ending inside, kept | 0, W at :21 inside callback or <sys>:0 after last, H arg | Same | Same | D-20 |
| ending final | 0, first final W at :16 arg second | Same | Same | Same |
| edge lookup | unraisable RuntimeWarning True, 1, RuntimeWarning f edge.py 102 True | Same | Same | Same |
| edge proxy | 1 and same record at 102 | Same | Same | Same |
| edge none, removed | 0 records, W at 102, H only on removed | Same | Same | Same on none, D-20 on removed |
| edge inspect | True, True True, False True | Same | Same | Same |
| edge iter, nested, collect, flag, registry | inside 1 at 29, nested record at 37, kept 1 1 and after 1 at 58, False then True, zero records respectively | Same | Same | Same |
| dedup, nolib | True, two W at :7 for a/b or one at :6 for g with creation lines and H | Same | Same | False, same origins and counts, D-27 and D-20 |
| blocked | True (key exists), single W at :8 without origin | Same | Same | Same |
| orig | depths, exceptions, stable origin across close, implicit + at :44 | Only + wrong | Only + wrong | Same |
| errcase default | ignored coroutine error, _py_warnings.py:915 then RuntimeWarning | Same | Same | D-06 |
| errcase raise | ignored hook with inspect at :14 | Wrong frames | Extra marks | D-06 |
| errcase inspect, revive | object None, weakref dead, revive retains CORO_CREATED then arg before released | Same | Same | Same |
| sync, control loop | del before loop body print | Same, including yielded item | Same | Same |
| control normal, bad, cycle | before weak finally del after, bad inserts ValueError report, cycle has del before finally | Same except cycle swaps del and finally (D-04) | Same | Same |
| edge stop, control fin/callback/genstop | Python completes | Same | Same | E-02 sys._getframe stop 70 |

The old shutdown import stops, the extra ignored Refused, the visible warnings subclass, merged proxy sites, lost lookup fallback, and missing creation suffix/count are repaired. The model.py resurrection control prints del False, kept 1 True True, gone 0 False on HEAD and this tree. The newer base already has the changed flag timing.

### D-07 decision by placement

On the following rows stdout is out then cb-out. In the merged run the prefix is err end out callback last cb-out. Everything in the table follows it on stderr. Status 0. W is at <sys>:0 for f.

| ending.py mode | CPython, L1, L2 | Compiled | Assessment |
|---|---|---|---|
| global | first arg W second | first W arg second | D-07 |
| cell | first arg W second | first W arg second | D-07 |
| default | first arg W second | first W arg second | D-07 |
| cycle | first arg W second | first W arg second | D-07 |
| peer | first arg W second | W first second arg | D-07 |
| gone | first arg W second | first second W arg | D-07 |

I agree for all six observed orders. D-07 explicitly allows order among objects still alive at exit. Even gone still has its uncollected self-cycle with GC disabled. The warning is an effect of the coroutine finalizer and arg has a separate finalizer. All three tokens and the warning survive. No single-underscore global deletion order is involved. Nothing passes across atexit. D-07 keeps the exit steps, which objects run, and the floor on what globals, sys and builtins each finds. The original bound writes alone cannot establish that floor. An additional check is described below. An import stop, disappearing warning or a missing callback would fail these checks.

For the three uncaught errors the exact binary omits only source lines and caret/tilde marks. Each file, line and function is present. D-06 really does cover these. The tests' separate evaluator mask is not authorized by D-06. D-18 concerns launch options such as PYTHONWARNINGS, absent from the primary runs. D-20 explains only H. Neither D-24 nor D-25 changes these verdicts.

### Stops checked without the first review's projection

runner.project shortens diagnostics to names. I also used stops144.py to retain the lines. afor, awith, acomp and agen print defined in idle mode everywhere. When driven CPython prints defined and done, status 0. Both evaluators and the binary print defined then a named P2+ stop at 13 (async for, async with, async comprehension, yield), status 70. legacy and later print defined and 1 when driven on CPython. Both evaluators now print defined and stop 70 naming types.coroutine **with line 6 and line 5 respectively**. All idle evaluator runs agree. Compiled legacy still stops even at definition when executing the decorator. Compiled later prints defined on both paths and stops only when driven. The binary names code.replace without a program line, the E-02 bytecode boundary. This pre-existing limit is distinct from an unawaited native coroutine. See probes/legacy.run.json and probes/later.run.json.

### Warning machinery checks

private.py imports only sys and _warnings, setting the first filter directly. late.py first drops before its explicit warnings import and then crosses six actions, six module/hook choices and depths 0 and 2. Compare probes/*.json with checkprobe.py. All 84 Python-side comparisons on each evaluator differ only by the registry version offsets in finding 5. No direct import of warnings is needed on the pin for the helper to load it, even with ignore. The late rows go False to True on first drop. The default record row gives two triples at 14 and 15 and two records. Once and module give one record at zero depth and one shared pair key alongside both triples. With distinct creation text they give two records and two pair keys. The global once registry stays empty. The ignore reset removes the old keys. The pin's version sequence is 0,2,3 in that run. error produces unraisables with object None. The lookup proxy raises RuntimeWarning, the missing proxy raises AttributeError, and the blocked entry is None. An incompatible showwarning in late.py also exercises the TypeError report. The six-positional-argument positive controls are phases.py show and sweep.py show.

Python/_warnings.c:652–665, 848–906 supplies both once and module with add_zero=0 for these registries. The C accelerator is decisive here, including when a comment mentions a triple with zero. Lib/_py_warnings.py:217–233 calls a replaced showwarning with six arguments, and :709–735 controls recording. The runtime's matching paths are runtime/prelude/_warnings.py:110–133, 348–364, 593–635. The origin suffix is part of the text before registry lookup. On the interpreter the helper uses linecache and traceback, on the private path the new source reader and compression loop construct it before warn.

### Independent check of the D-07 floor

phases.py substitutes destructors that also read sys.is_finalizing(), whether path and meta_path are None, and whether a marker global and builtins.print remain. On all six placements all three finalizers returned five True values on all four legs. The callback was first and there was one W, status 0. Instrumentation changed the binary's gone suffix to first second arg W, also allowed. This checks representative globals and the observed phase, not every possible global. The positive showwarning control prints show RuntimeWarning 35 then 0 on all four legs.

### Whole replay

review.py drives the copied runner over all 288 distinct first-review invocations by reading the original data filenames as input names. It adds three benchmark controls, with merged reruns for all eleven ending modes. gen.py regenerates the sweeps. The 23 live configurations cover 6 states by 8 releases twice (2,208 creations). whole.py compared both streams and status directly, removing the local prefix and applying only D-20 and D-27 for the binary. All 69 comparisons passed. In particular lookup gives 16 unraisables and eight fallback records, warned gives 16 reports and no fallback, proxy gives eight records. Only fresh coroutines warn. The joint exit runs give end 0 24 and only the module warning. Across 92 isolated hook-installed placements only the 23 module placements give a warning. Without the retained hook all 92 give one, at <sys>:0 for the corresponding fresh object. All statuses zero. Exact and both evaluators agree with the pin for each of these exit sweeps. comparison.txt gives the live and joint projections, ends.txt the isolated counts. Question marks in the old comparator's last two columns denote unused HEAD sweep slots.

### The shutdown path finder

window.py live imports fractions normally. In late, the only End instance is placed in sys.last_traceback. In error, an exception-held f() invokes a replacement helper. The same import is attempted on release. stderr events on the pin, L1, L2 and the exact binary are:

| Mode | Status | Events on stderr |
|---|---|---|
| live | 0 | live False False False, loaded, callback False False False |
| late | 0 | callback False False False, end True True False, TypeError |
| error | 1 | traceback, ValueError, callback False False False, warn True True False, TypeError |

No stdout. The error traceback has window.py:22 and :20 on CPython and the binary (D-06), neither on the evaluators. The booleans test finalization, path is None and meta_path is None. Python/pylifecycle.c:1683–1693 sets path before last_traceback and meta_path afterwards. Lib/importlib/_bootstrap_external.py:1238–1243 iterates the path. Python/_warnings.c:224–256 does lookup only once finalizing, but an existing helper can still import. Lib/_py_warnings.py:153–177 catches exceptions from linecache and tracemalloc. runtime/src/call.cpp:4543–4555 and imports.cpp:386–393 now give that TypeError inside the interval. These rows use ordinary import statements without changing either finder or path (E-04).

### Additional control details

E-02 leaves the order of local values going out on a returning frame open. The local-order observations in the sweep describe exact agreement and do not by themselves establish defects. Keeping a non-cell value until after the calling scope continues, or crossing the atexit boundary, is different from permuting the locals. The model flag and object sizes refer to Bella. For the native layout I compiled size.cpp against each runtime header, then compiled tracked.cpp to assembly including the changed implementation. sizeof(Generator) is 232 bytes with alignment 8 on both, which is also the depth-zero coroutine allocation. A positive tracking depth chooses the 240-byte TrackedCoroutine with a Ref to a separately allocated tuple. See sizes.sh and sizes.log.

## 7. Compiled warning-as-error gives the hook the wrong traceback without warnings

privateerr.py, reduced to its first failing drop for the default reporter:

```py
import _warnings
async def f(): pass
_warnings.filters.insert(0,('error',None,RuntimeWarning,None,0))
f()
```

The full file first drops at line 9, then installs a hook printing each tb_lineno and drops again at 11. All four exit 0. CPython, L1 and L2 print **915** on stdout. Their stderr reports an exception ignored while finalizing coroutine f, the one frame _py_warnings.py:915 in _warn_unawaited_coroutine with its source and marks, then RuntimeWarning: coroutine 'f' was never awaited. The binary prints **11** on stdout. Its default report has the same heading and RuntimeWarning but a single **privateerr.py:9 in <module>** frame. See probes/privateerr.x.json. The simpler werr.py check of whether a traceback exists passes everywhere. errcase.py default imports warnings and has the right frame on the binary.

Python/_warnings.c:1619–1637 calls the retrieved helper, treats RuntimeWarning as already delivered, and reports the raised exception. The error action at :861–864 sets the exception while Lib/_py_warnings.py:915 is calling warn. runtime/prelude/_warnings.py:125–130 substitutes _warn_without_library, whose own prelude frame is invisible. D-27 allows the missing import and enumerates printing differences. It gives no allowance for changing a hook argument. D-06 keeps the frame, D-28 keeps everything above the last line apart from D-06, and E-02 concerns tb_frame and bytecode introspection. This uses only tb_lineno and tb_next.

### Other probe verdicts

The exact binary matched the pin on depth.py, prime.py and ordinaryexit.py. Those discrepancies are confined to the evaluators. The extra twelve shows.py rows use a compatible six-argument showwarning at both depths for all actions. Across private, late and shows, 96/96 exact comparisons passed after D-20 and D-27. Each evaluator matched 96/96 with only its version offset removed. The error checks in that matrix print exception type and object identity. Finding 7 explains why those checks alone are insufficient.

## Verification and reproducibility

* To keep all writes local, buildlocal.py routes the supplied wbuild.py through its normal slot and redirects the two build directories here. The seeded artifacts are read inputs from the worktree's content-addressed cache. env.sh sets the hash seed and temp directory. build.sh runs the copied first-review inputs with BELLA_ORACLE=off, BELLA_CHECK_LAYOUT=on and explicit exact or lean fidelity, including BELLA_LEAN=1 for lean. Space checks used df -h . before builds with a 70 GiB floor. No network access or git state changes. The three case prefixes used conformance/harness.py check with each evaluator's absolute runner path. My initial relative runner path failed because the harness changes directory. All six passed with the corrected path.
* tests.sh runs the requested wtest.py selection and each wcase.py in tree/, a copy of the current source, test suite and wrappers using the original slot manager, interpreter and local build cache. This isolates their writes. All 61 tests passed together including test_review_a138[sweep]. No failing test to isolate. C-9-28_coroutine_never_awaited, C-3-127_async_define and C-3-128_await_a_token all passed compiled, L1 and L2. No timeout or test change was needed.
* All 302 paired exact/lean projections in matrix.tsv agree with one another, including merged streams. The lean rerun of the full live comparison also passed all 69 checks. verify.py passed on 1,518 saved projections including controls, and finish.py checked both whole-run logs and every paired binary projection. The original filenames in matrix.tsv identify the CPython data files. Equals means exact projected agreement, D06 and D20/27 identify masks, diff(n) carries the actual status for rows explained above. privateerr.py also gives the wrong 11 on lean. The first review's A140 case copy agreed everywhere.
* The five typed C-2 inputs 01 evaluation order, 02 chained comparison rich results, 03 ids in reprs, 04 a condition tests each truth once and 05 a comparison decides a branch all have byte-identical emitted main C++ against archived HEAD. extra.sh restored the normal oracle for these. bench, control and sync main C++ also matched. No inference about linked binary equality follows.

## Cost

count.sh runs valgrind --tool=callgrind --vgdb=no on bench.py, seed zero, exact builds. The zero mode leaves the initial depth at 0. For each binary I subtracted the 0 run from the 100,000 run and divided by 100,000. The loop prints the iteration count. counts holds the totals. countdiff.py sums exclusive costs from the profiles, excluding call edges, and compares to the repair worker's saved profiles. Its sums reconcile to the net totals.

| Revision | Ir at 0 | Ir at 100,000 | Net Ir | Ir per iteration |
|---|---:|---:|---:|---:|
| HEAD | 28,310,287 | 245,241,189 | 216,930,902 | 2169.30902 |
| Tree | 28,350,262 | 246,345,441 | 217,995,179 | 2179.95179 |

The increase in this pair is 10.64277 instructions per iteration, about 0.49%. I did not reproduce the quoted totals. In val/REPORT.md the table assigns 2183.44511 to HEAD and 2183.72009 to the repaired tree. The saved W85 profiles confirm those numbers, and its emitted benchmark C++ matches mine. Both reviews get 38 exclusive instructions in make_coroutine and 18 in gen_close per iteration on both revisions, with gen_die going from 38 to 39. In this pair the largest net change was +1,498,613 in refuse_shadowed (call.cpp:2732 checks the class attribute table), with −209,836 in _mi_malloc_generic and −200,000 in Generator::Generator. Relative to W85 the two _mi_malloc_generic counts fell by 847,008 and 1,126,355, and the repaired refuse_shadowed count rose by 1,497,042. See diffcounts. The loop delta mixes lookup and allocator behavior with the coroutine operations. One pair is insufficient to attribute that delta to depth tracking alone. The extra depth-one control gives 3390.95790 Ir per iteration.

## Findings in priority order and limits

1. **Both evaluators lose depth updates made through partial and expose a clipped depth** (4). HEAD was right. This can change future origins and warning keys.
2. **The private compiled helper exposes the wrong traceback on the error action** (7). Exact and lean both substitute the release site. The Python hook observes it directly.
3. **Both evaluators can warn despite a matching registry entry** (5). The compiler's host filter history leaks into program state. HEAD already warned too.
4. **Existing diagnostic and origin differences** (1–3 and ordinary warning levels). Both runners drop uncaught frames and leak host frames in implicit origins. L1 also replaces hook frames. A correct warning count alone does not establish a correct site.
5. **Existing L1 exit timing difference** (6). A return interrupted by sys.exit in finally can keep a local through atexit. The plain and activated controls agree on the failure.

The main A140 binary shutdown and dropped-warning failures are fixed. The six remaining order differences are covered. The combined tests and all nine case checks passed. The cost difference warrants reporting separately from correctness.

I did not run network CI, the repository-wide suites, evaluator closure mode, every implicit operator or import callback, or a full emitted-text archive comparison. The first review's replay.py depends on an older archive, outside the five current HEAD comparisons. The additional 96-row filter matrix ran on exact and both evaluators, with lean checked separately for the new traceback defect and all first-review programs. The ordinary controls use both evaluator versions, with the reduced exit example also compiled. I did not instrument invisible finalizers after stream teardown or attempt a statistical benchmark. The raw comparison includes process-varying text. The persisted observations redact local prefixes and addresses.
