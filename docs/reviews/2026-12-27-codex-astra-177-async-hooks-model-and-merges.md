# A177 publication review

At HEAD 3a167a68 I reviewed only the model follow-up in bede4bc3, the evaluator guard merges in 2ab57cd2 and 5b9de96b, and READS in bede4bc3. The reference is local CPython 3.15.2. All probes live beside this report. I found one new regression in the hand edits (A1). A2 predates the patch. The warning differences are already documented and the READS resolution is correct.

## A1. New model regression in firstiter exception chaining

In `refmodel/objects.py:3052–3059`, the fresh `raise failed` runs after leaving the hook's handler. It chains the exception again against the caller's active exception, replacing the more immediate exception from inside the hook. CPython's `async_gen_init_hooks` in `Objects/genobject.c:1689–1699` decrefs firstiter and returns on NULL with the existing error pending. No second raise occurs. See the implicit chaining and context store in CPython Python/errors.c:201–231.

Run `chain.py` and `chain_model.py` with the latter's PYTHONPATH set to the repo root. The hook raises LookupError in a KeyError handler. The caller runs outside a handler and then inside a ValueError handler.

| Output | CPython 3.15.2, bede4bc3^, pre-patch model | HEAD model |
| --- | --- | --- |
| Outside | first NoneType / chain LookupError KeyError NoneType | same |
| Inside | first ValueError / chain LookupError KeyError ValueError | first ValueError / chain LookupError ValueError NoneType |

This comes specifically from the hand correction. I reversed the supplied patch on private copies of bede4bc3 and verified the source blob prefixes eaabe34a and feac9c9f. That model and the direct parent both propagate through a finally. The kept test checks sys.exception() and a retry but raises directly, so it cannot detect the lost link.

I also built and ran `compiled/chain.py`. Its four lines matched CPython exactly (`chain.cppout`). The compiled runtime does not re-chain here. `runtime/src/call.cpp:2028–2039` lets the original PyError unwind through its local Ref. `runtime/include/bella/runtime.hpp:608–621,1081–1090` separates this from a Python Handling scope. The context overwrite in `runtime/src/core.cpp:1536–1567` would require a new raise. A regression test should compare the whole three-class chain as well as the handled exception.

## A2. Older model lifetime differences on a failed call

`lifetime.py` uses a static firstiter, clears both roots, deletes the generator argument in the hook and raises Failure. It gives the caller a temporary argument, a cached hook, a frame marker and an ordinary local. It saves nothing, the exception, or only its traceback in a separate list. GC is disabled until after the last explicit release. Compare `lifetime.ref` with `lifetime.tree`. These are host marker lifetimes. The explicit model counts are released separately.

* **Arguments.** In `asend(Mark('arg'))` and `athrow(ValueError(Mark('arg')))`, CPython prints `del first NoneType / del arg NoneType / caught / del error NoneType` with no save. HEAD prints `del first NoneType / caught / del error NoneType / del arg NoneType`. Saving just the traceback leaves the argument alive past the function return until that traceback is dropped. The extra references are `value` at objects.py:3062–3064 and `args` at 3073–3080 in the model's driver factory frames. CPython's C factories leave no such Python frames.
* **Cached finalizer.** Even on `__anext__`, saving the error or traceback gives CPython `final / del cached NoneType / del frame NoneType / return / saved`. HEAD gives `final / del frame NoneType / return / saved`, then `del cached NoneType` when the saved object is dropped. The local `finalizer` at 3038 survives in the traceback after the model clears the cached edge. The analogous local at 3092 delays a static failing finalizer when the reporter saves just the traceback. In `report_life.py`, row `tb`, CPython gives `report Boom NoneType / drop error NoneType / drop last NoneType / drop frame NoneType / return / clear`. HEAD gives `report Boom NoneType / drop error NoneType / drop frame NoneType / return / clear / drop last NoneType`. The hook deletes its generator argument and uses static dispatch to avoid retaining either object itself.

Both effects are present in `lifetime.old` and `report_life.old` (bede4bc3^) and the matching `.pre` traces (immediately before the hand patch). The old destructor context and old firstiter timing are independent of these extra references. The `del failed` itself works. Neither traceback entry for _init_hooks has a failed local left in it. The exception dies before release when only the traceback is saved. The ordinary local dies at return without a save and on dropping the saved object with a save, as on CPython. The analogous `del error` also allows immediate error destruction when the reporter retains only its traceback.

The C++ runtime matched CPython in both lifetime probes. `compiled/retained.py` prints `del arg / caught` on both argument paths even when saving the error, and `del cached / del frame / return` on every path. In `compiled/report.py` all three rows print `report LookupError NoneType / drop last NoneType / drop frame NoneType / return / clear`. The native factories hold no Python traceback frame of their own. The generator owns the cached Ref (runtime.hpp:2495–2499), and generator.cpp:1080–1081 clears it before the frame. The generic object header contains no equivalent of the model's extra Python locals.

## B. Warning guards survived both merges

At 2ab57cd2, `eval1.py` loses the warnings import and gains quiet_compile. The imports of weakref, the captured builtins, code_objects, coroutines and the other L1 helpers survive. At 5b9de96b the extension of run_genexpr keeps both ast.parse branches (1710, 1717) in the same guard at 1706 and the compile (1726) in its own at 1725. It runs the resulting module code after leaving the guard. The import block agrees with 5b9de96b^. The guard uses the accelerator context and resets the token in a finally (`quiet.py:87–111`). It does not call simplefilter on the program's list. The hooks of an actual program still run under its own filters in these tests.

### Accounting for the scanner

`sites.log` has 30 rows, **18 quiet and 12 BARE**. Six is the number of bare exec calls, not the total of bare lines. None of the bare eval or exec calls receives text.

* Six exec calls consume code objects in `eval1.py:288,295,444,1727,2498` and `frontend.py:1157`. Their producers are guarded at 285, 265, 443, 1726, 2489 and 1156 respectively. The two eval calls at 311 and 2294 use a code object with replaced constants and the compiled display lambda (299 and 2293).
* At `frontend.py:1752` literal_eval gets an AST after an explicit Constant, UnaryOp or BinOp check. At 3236 the ONLY_AST compile deliberately sees program filters for main and imports. Other paths into the same parser include staged texts and the runtime prelude, under guards at `staged.py:95` and `eval1.py:383`.
* The scanner includes two extra files. The bare `closed_world.py:384,391` parses discover modules outside the evaluator. The `typevocab.py:54` parse reached by L2 is quiet. No source sites occur in quiet.py or omissions.py.

I also searched names, aliases, builtin captures and indirect callers. Both evaluators intercept the program's compile, eval and exec for staging. The disassembly helpers take code objects. No other direct compile of synthetic evaluator text surfaced. In a separate audit run (`audit_sites.py`, files `sites.[12].*`) all five forms on each evaluator showed two bare program parses, main and side. The three run_genexpr sites and L2's generated parse and compile at 1318/1320 all showed _CompileContext when reached. The lexical scanner **does miss indirect library compiles** during initialization. For example, the dataclass at `l1/code_objects.py:19` runs the host's `dataclasses.py:499` exec, and the inspect import at `l1/coroutines.py:9` reaches `collections/__init__.py:447` eval through namedtuple. These operate on library-generated definitions before the test program sets its filters. They predate the merges. No leakage from these sites appeared.

### Existing differences in the requested comparisons

`wmatrix.py` makes separate programs for gen, agen, list, set and dict with error, always, once and ignore. The first element imports side.py. Separate helpers exercise an invalid escape (`parse`), `1 is 1` (`code`) and a clean control (`plain`). The caller records before, during and after the expression, then checks restoration after catch_warnings. Each helper also emits an explicit UserWarning with its own registry. See `warning_cases/<form>-<action>-<helper>/{prog.py,side.py,ref,tree-l1,tree-l2}`. The following differences repeat on **all five forms**.

| Probe and location | CPython | L1 and L2 | History and compiled effect |
| --- | --- | --- | --- |
| `gen-error-parse`, `l1/modules.py:116–129` | caught SyntaxError, result [3, 4], restored True 5 True, exit 0 | stop at the import, SyntaxError, exit 70 | RL-1620. Both parents already refuse it. A compiled program has no runtime parse of the imported module and no such refusal. |
| `gen-always-code`, `l1/frontend.py:3250–3251` | seen UserWarning, SyntaxWarning, UserWarning, UserWarning, UserWarning | seen UserWarning four times, no SyntaxWarning | RL-1618. The warnings step quieted check_compile, separately from the hand merge. Compiled programs also omit this import diagnostic by design. |
| `gen-once-code`, same location | seen UserWarning, SyntaxWarning, UserWarning. Once registry version 2 with SyntaxWarning | seen UserWarning, UserWarning. Empty once registry | Same RL-1618. No compiler warning key is expected in a compiled import. |
| `gen-error-code`, same location | caught SyntaxError, result [3, 4] | module caught UserWarning, side registry version 2, result [3, 4] | Same RL-1618. The compiled import likewise reaches the module body. |

For the ordinary generator, `base-*` in each directory runs 2ab57cd2^ and `prior-*` runs 5b9de96b^. On the code warning, base agrees with CPython for always and once, and exits 70 for error. Prior agrees with HEAD for all actions. The parser refusal path is unchanged in both parents. The applicable compiled rule is C-8-19, dialect spec section 8 and revision v0.26 at line 399. D-29 separately concerns the main program switch. None of these behaviors arises in the merged lines.

### Ordinary warning calls while importing

`issued.py` changes the helper to issue SyntaxWarning explicitly at runtime. Both warn_explicit with a registry and warn with its automatic location agree in all 40 rows per evaluator. Here even the synchronous generator is driven from an async def. A second control, `top.py`, puts only the synchronous generator at module level and removes all coroutine definitions.

That control also reproduces **RL-1621**, an older L1 difference. In `sync/warning_cases/gen-once-implicit`, side.py calls `warnings.warn('side', SyntaxWarning)`. CPython and L2 record `SyntaxWarning side.py 7` and register the line key at 7. L1 records `SyntaxWarning eval1.py 207` and registers the key at 207. With always the same record location differs. Both parents give the same L1 result. Without coroutine site placement, `__bella_call__` at eval1.py:207 runs with the module's globals but with the evaluator's filename and line. No change to the filters causes this. Compiled programs use their own caller frame in `runtime/prelude/_warnings.py:653–686` and never pass through that helper.

## C. READS is complete for this test

The parent no longer exercised four already-readable names and treated both sys hooks as stops. The resolution adds back all four and moves both hooks into READS. None overlaps the 63 scoped baseline rows at HEAD. The test extends the rows before launch. The 62 named exclusions and the one remaining `frame:__repr__` stop as expected. None of the six belongs in that set.

* `frame:__doc__` reads NoneType. The test reads the frame type itself.
* `code:replace` reads builtin_function_or_method. The method is installed in `runtime/src/types.cpp:4543`. The restriction at 2521 is on invoking it. The separate `code:__replace__` read still stops.
* `builtins:aiter`, `builtins:anext`, `sys:get_asyncgen_hooks` and `sys:set_asyncgen_hooks` read builtin_function_or_method. See `runtime/src/call.cpp:2205–2206,2383–2384`, the absent-name paths at 2610–2619 and 2830–2841, and driver initialization at `generator.cpp:492–518`. The separate generator frame read at 491 is outside this test's scopes.

The test builds one binary, invokes it and CPython for each of the 69 rows, and checks the value type or the named stop and exit status. It passed.

## Runs and results

I read CLAUDE.md first and used the local log, stats and parent sources for the three published commits. I used the pinned .venv interpreter (3.15.2) throughout. The system python3 identifies as 3.14.11. Probe names below are relative to val/a177. PYTHONDONTWRITEBYTECODE=1 and a private TMPDIR kept scratch writes here. The private tree is from git archive HEAD, with the supplied wrappers, the same .venv and slot coordinator, and copies of existing build cache entries. No worktree or index operation was needed.

* `-m refmodel.selftest --seed N`, N = 1, 177, 2026. Each reported `5040 operations over 84 worlds` and `model == CPython`. Death counts were 1364, 1306, 1193 respectively. See seeds.log.
* `-m pytest -q -p no:cacheprovider refmodel/tests/test_async_generator_cleanup.py` gave `..... [100%]`, five passed, including the 26-line handled comparison. I read the patch and A174 and compared the two old source snapshots and HEAD.
* With PYTHONPATH set to the repo root, `hooks.py ref`, `hooks.py host` and `hooks.py counted` gave identical 938-line traces, 52/52 runs in each model configuration. For `chain_model.py`, `lifetime.py model` and `report_life.py model` I also selected old, pre and tree via PYTHONPATH. The corresponding CPython programs are `chain.py`, `lifetime.py ref` and `report_life.py ref`. A1 and A2 above give the differences.
* `.venv/bin/python val/a177/unwrapped-sites.py .` gave 30 rows in sites.log. Separately I ran audit_sites.py in tree for both levels on the five always-parse programs. The audit was separate from all warning comparisons.
* `wmatrix.py`, `issued.py`, `top.py`, then `check.py` gave the following results. Each program ran with PYTHONHASHSEED=0, PYTHONPATH set to its own directory for -P imports, and fresh CPython processes using `-P -s prog.py`, `pipeline/l1/run.py prog.py` and `pipeline/l2/run.py prog.py`. I compared recorded categories, file names and lines, filter list identity, contents and lengths, registry keys and versions, result, status and error class. Built-in diagnostic text is omitted. The ordinary generator ran on both parent trees too.

| Exact against CPython | L1 | L2 |
| --- | ---: | ---: |
| matrix.log, compiler diagnostics and clean controls | 40/60 | 40/60 |
| issued.log, runtime SyntaxWarning | 40/40 | 40/40 |
| top.log, synchronous program with no coroutine definitions | 10/16 | 12/16 |

* `.venv/bin/python val/wtest.py pipeline/tests/test_excluded_names.py` gave `. [100%]`, one passed. See excluded.log and names.log.
* `.venv/bin/python -m pytest -q -p no:cacheprovider pipeline/tests/test_evaluator_warnings.py pipeline/tests/test_staged_warnings.py` gave 156 passes (72 + 72 + 12 dots, final `............ [100%]`, warnings.log). I held a slot with val.slots and loaded val.spawn_start. The staged module builds sweep, effects and plain when g++ is present. The first 151 cases exercised the evaluator warning suite.

* For each of chain, retained and report I used `BELLA_ORACLE=off .venv/bin/python val/wbuild.py a177 ../compiled/NAME.py` from tree. Each gave `built a177`. The three binaries exited 0 and matched the reference traces byte for byte (4, 58 and 21 lines). Disk checks before the excluded, staged and three probe launches showed 116, 116, 116, 112 and 112 GB available, respectively. I removed the private build and test scratch caches after validation.
* HEAD remained 3a167a68. Both staged and unstaged tracked diffs were empty.

## What I did not run

No network or remote CI, full suite, corpus, sanitizer or unrelated build. I did not compile the custom evaluator warning matrix. Its compiled implications above come from the runtime and C-8-19. I used the local CPython source and executable. No requested test module was skipped.

## Checked and correct

* The three A174 observations now match. Firstiter itself, its host or counted destructor, the successful result destructor and the failing finalizer's reporter see NoneType outside and ValueError inside the caller's handler. A failed hook still reaches the catch or reporter as its actual class, including KeyboardInterrupt, GeneratorExit and SystemExit. The caller regains its prior handled exception.
* Success drops firstiter before its result. On a direct failure the static firstiter goes before the catch. A retry drives the generator without a second firstiter. Weakref clearing precedes the cached finalizer, then its successful answer, hook and frame are released in order without a saved traceback. Replacing hooks and starting another generator inside firstiter, the finalizer and the reporter leaves the outer cached hook intact. The model heaps finish empty.
* The CPython slot in this source is named gen_finalize (Objects/genobject.c:108–135). It saves the pending error and reports the failing call before restoring it. Python/errors.c:1681,1747 fetches the error and calls the reporter. The model reports after leaving its except. C++ generator.cpp:378–390 uses a C++ catch without pushing a Python Handling scope. The failing hook and caller see the expected handled exception throughout the direct cases.
* The merged generator templates are guarded. All clean controls matched. In the completed warning comparisons the original filters list was restored with its original contents and length (5 here), the active list remained the same object with length 6, and neither synthetic records nor unexpected version changes appeared. The imported diagnostics and the older synchronous L1 site difference above account for every differing row.
* All six READS names, their value classes and all 63 scoped stops agree with the runtime test.
