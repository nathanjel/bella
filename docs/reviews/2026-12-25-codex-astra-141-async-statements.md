# Independent review, async statements

Pinned CPython 3.15.2, seed zero, uncommitted worktree compared with HEAD. All paths in this report are relative to val/a141 unless qualified. No network or Git writes.

**I would hold this step.** All three Bella legs can reject an iterator that CPython accepts and pass the wrong traceback to a manager. Eval1 also breaks a previously working ordinary generator. The [ranked findings](#findings-in-order-of-importance) distinguish these from older limitations.

## Baseline and controls

HEAD 08d7fddf15e6af99a9b8062630e24f459d9c281f. I read `CLAUDE.md`, status and diff, `val/w82/design.md` and the worker account. Scripts run from repo root with PYTHONDONTWRITEBYTECODE=1, PYTHONHASHSEED=0 and TMPDIR=$PWD/val/a141. Use bash val/a141/build `val/a141/NAME.py` and bash val/a141/run `val/a141/NAME.py`. The build wrapper uses wbuild's slots.held and pipeline.build with the matching existing keyed runtime and read-only object hits, redirecting new cache entries, binaries and C++ here. It checks df before each build. BELLA_ORACLE=off and BELLA_CHECK_LAYOUT=on. The run script stores stdout as .ref (pinned -P -s), .1, .2 and .new (compiled), with separate .err. `head.py` loads changed modules from git show HEAD in memory for h1/h2. HEAD `frontend.py` visit_AsyncWith and visit_AsyncFor install _async_stop before acquisition, and HEAD `build.py` explicitly notes both. Therefore differences after reaching either statement are newly exposed in this step. This distinction does not date a shared underlying implementation bug.

`replay.py` freshly emitted against every original input in `val/base82.zip`, comparing bytes and checking exact membership. `replay.log` has 842/842 identical, including 360 cases, 51 imported units, 57 preludes, 6 examples, 367 input records and one refusal. The two new cases are outside this baseline. This tests emitter stability with the original type facts.

### Plain await host inspection changed

Minimal observation from `old.py` (`T.__await__` yields 1, though no instance is needed here)

    async def plain():
        await T()
    print(plain.__code__.co_varnames)

CPython, compiled and HEAD eval1 print (). Eval1 now prints ('<walker>',). Eval2 both revisions prints ('_l2_t1', '_l2_t2', '_l2_t3', '_l2_pending', '_l2_u', '_l2_saved'). Known from the worker account, caused by eval1.async_code allocating a local when there is no parameter or dead local. This rules out literal host-code invariance.

### Ordinary generator change in the right direction

    def gen():
        try:
            yield 2
            raise StopIteration
        finally:
            print(type(sys.exception()).__name__)

Drive twice and print yield and escaping class. CPython, eval1, eval2 and compiled print 2 / StopIteration / RuntimeError. HEAD eval1 printed 2 / _Carrier / RuntimeError. HEAD eval2 matches CPython. New _Carrier arm of gtry exposes the original exception. `old.py` also checks the plain token and no-await case, with identical 1 / StopIteration / StopIteration across all. No broad equivalence follows from these controls.

### Eval1 now breaks a caught exception in an ordinary generator

Reduced from `sync.py`

    class F(Exception):
        @property
        def __context__(self):
            print('context')
            return None
    def gen():
        yield 1
        try: raise F
        except F: yield 2
    try:
        for x in gen(): print(x)
    except BaseException as e: print(type(e).__name__)

CPython, compiled and HEAD eval1 print 1 / 2. Current eval1 prints 1 / context / AttributeError. Eval2 on both revisions prints 1 / context / context / 2. HEAD `eval1.py`:1276 used raise inner. The new gtry uses _raise_keeping and _restore, which read and assign exception metadata through program-visible attributes. This turns the read-only property into an actual control-flow regression, even without async. See also `sync.py` control below.

Compiled `sync.py` prints sync True / 1 / 2 / wait, then stops at the independent E-02 tb_frame inspection. The generator regression above is confined to eval1. Synchronous with gives sync False on CPython and sync True on both versions of each evaluator and compiled, confirming the older expansion problem.

### Eval1 overwrites context when unwinding async for

`edge.py` is a three-row reduction. Use a self iterator with `__anext__` returning 0 for bad, or T() whose `__await__` yields 'pause' then returns 1. Inside except KeyError, drive a fresh coroutine containing only

    async for x in I(): raise StopAsyncIteration

Print exception, context and cause classes. For bad just start. For next, throw ValueError at pause. For body, send None again.

| Row | CPython, eval2 and compiled | eval1 |
|---|---|---|
| bad | TypeError TypeError TypeError | TypeError KeyError TypeError |
| next | pause / ValueError NoneType NoneType | pause / ValueError KeyError NoneType |
| body | pause / StopAsyncIteration KeyError NoneType | same |

The new eval1.gstmt saves the pending error, releases the iterator, then executes an explicit raise pending in the driver's handled context. The conversion error's explicit cause survives but the implicit context changes. This also happens on a throw into the body. In turn.1.diff 30 E, 30 GeneratorExit, 10 StopAsyncIteration and 30 StopIteration injections differ on this path. Three bad, three raising `__await__` and three delayed StopIteration conversion rows also differ. Five more StopIteration injections in suspended return cleanup have the old plain-await symptom below. All driver identity tests still pass. HEAD stopped at the statement.

### Validator checks

.venv/bin/python -m pytest -p no:cacheprovider -q `validation/tests/test_async_passes.py` passed all 33 instances (`tests.log`). `mutate.py` uses pair to plan real delayed(a,b) with an async manager or loop and b = a + await b in its body. Both unmodified control and unit checks pass. `plan.py` and `plan.log` identify the original fields, rows and steps. Each mutation starts afresh. `mutations.log` records six refusals.

| Construct | Removed field | Removed active exception row | Reordered body |
|---|---|---|---|
| with | saved _exit1 across body await, InvalidControl | row 6 named, active during exceptional exit call, InvalidControl | suppression truth before delegate step, InvalidUnit |
| for | held iterator field 3, InvalidControl | row 1 handlers for anext, InvalidControl | StopAsyncIteration match and input moved past body await, InvalidUnit |

The match already follows anext in the good body. The last mutation delays it through the *next* suspension. These are rejections of modified records against fixed inputs. They do not establish rejection of arbitrary invalid L2 semantics.

### Cost controls

bash val/a141/measure compiled `size.cpp` against git show HEAD:`runtime/include/bella/runtime.hpp` and the working header. Both printed 232 bytes. I reran Callgrind on the worker's saved before/after executables of `val/w82/loop.py`, after cmp of their emitted text. Both sum 100000 yields to 4999950000. `measure.log` and `before.inc`/after.inc show inclusive Ir identical for sum_impl 52,503,719, gen_next 41,402,582, resume 38,002,517 and f_numbers_resume 28,602,253. Whole processes differ at 102,303,687 and 102,311,805 (+8,118). These are fresh counts on the supplied binaries, without rebuilding a second tree.

### Wrong traceback reaches `__aexit__` on all three legs

`mini.py`, first iteration. The property is deliberate and has no setter.

    class E(Exception):
        @property
        def __traceback__(self): return None
    class M:
        def __aenter__(self): return T(0)
        def __aexit__(self,t,e,tb):
            print('exit', t.__name__, tb is None)
            return T()
    async def f(err):
        async with M(): raise err

T(0) completes immediately, T() yields 'wait', both return True. Drive f(E()) with send(None) twice. CPython prints exit E False / wait / StopIteration NoneType. Eval1, eval2 and compiled all print exit E True / wait / StopIteration NoneType. This changes a real parameter, so a manager can make the opposite suppression decision. Python/bytecodes.c WITH_EXCEPT_START uses PyException_GetTraceback directly. The new path in `frontend.py` _expand evaluates `err.__traceback__` in user space. HEAD:`frontend.py`:2130 already has that problem for synchronous with. It is newly applied to async with. A first probe with `__getattribute__` reached a separate compiled P2+ exclusion. The final reproducer and sweep use only a property.

### GeneratorExit and StopIteration through a suspended exit

`mini.py` second iteration raises ValueError instead. Throw GeneratorExit() into the one exit suspension. CPython, eval2 and compiled give exit ValueError False / wait / GeneratorExit ValueError. Eval1 gives the same first two lines then GeneratorExit NoneType, losing the handled error. This accounts for eight manager rows. In 44 other rows injecting StopIteration eval1 chains the driver's Outside to that exception.

`plain.py` isolates both symptoms without these statements. Run under except LookupError, throw GeneratorExit at await T() in except ValueError, then throw StopIteration into a plain await T() in a second coroutine. CPython, eval2, HEAD eval2 and compiled print wait / GeneratorExit ValueError / wait / RuntimeError StopIteration / NoneType. Both versions of eval1 print wait / GeneratorExit NoneType / wait / RuntimeError StopIteration / LookupError. Last line is the cause's context. The new walker did not originate those plain delegation differences.

### Lifetime controls

`life.py` tests two turns with numbered weak references, callbacks that check death and `__del__` printing sys.exception()'s class. All 234 lines match on all legs in 12 runs. Each turn token dies after its last send before the body, the first item when overwritten, the iterator before else on exhaustion or before the outer finally on break, return, error and close. The final local survives the finally. Throws into the turn or body can keep token and item until the driver leaves its except. Close at either suspension on either turn releases the iterator before finally. Callback order and handled state agree, including iterator destruction with NoneType. This uses fresh temporaries without retaining the iterator in a driver local.

### Exclusion boundary

`stops.py` writes the eight `stop_NAME.py` programs. Run each with no argv then ARGO=go. All idle runs print done, exit 0 on all legs and have empty stderr. The standalone `stop_deleg.py` also tests awaiting the decorated generator. These and the async generator probes exercise the excluded constructs themselves. In the table S means the literal printed class StopIteration and D means done. All compiled reached rows stop 70. The columns give stdout up to the stop and the diagnostic subject including whether the runtime gave a source line. Build notes are separate.

| File stem after stop_ | CPython stdout | eval1 and eval2 | Compiled |
|---|---|---|---|
| comp | pause / [3] / S / D | 70, async comprehension line 18 | same |
| expr | pause / S / S / D | 70, async comprehension line 19 | same, no finer generator-expression label |
| ag | before yield / S / D | before yield, 70 at yield line 20 | same |
| over | before loop / before yield / 1 / S / D | before loop, 70 asynchronous generator, no line | same |
| ait | 0 / D | match | empty, aiter, no line |
| ane | pause / S / D | match | empty, anext, no line |
| types | 4 / S / D | match, manually sending to decorated generator | empty, code.replace E-02, no line or types.coroutine |
| warn | D, RuntimeWarning | D, RuntimeWarning | empty, RuntimeWarning for unawaited g, no line |

over stops at the first turn (source line 23) after obtaining the async generator but before its body prints. eval1.async_turn checks AsyncGeneratorType, eval2 calls it, runtime gen_anext checks Kind::AsyncGenerator. HEAD would stop at async for itself. The others are pre-existing paths. HEAD's frontend still has the comprehension and yield stops, `runtime/src/call.cpp` is unchanged (2494–2512 for aiter, anext and code.replace), HEAD `generator.cpp`:108 already has the unawaited stop and HEAD eval1.await_operand the decorated-generator check. Requiring all these diagnostics to identify both the exact construct and its line is stronger than what the tree does.

`stop_deleg.py` idle prints done on all. Reached, CPython prints pause / StopIteration / done. Both evaluators stop 70 naming types.coroutine without a line at the await (line 8), compiled stops 70 earlier during decoration (line 4, code.replace, no line). No stdout on these stops. The direct async generator driver necessarily uses the async generator's native `__anext__` and the decoration probe necessarily uses a decorated generator. The positive sweeps use only program-defined tokens.

### Await in a target is rejected as yield by eval1

`extra.py` and `extra_for.py` put await T('key') inside a subscript store. The one-element iterator returns a token yielding 'next'. The manager's tokens yield 'enter' and 'exit'. All tokens finish with 2. Store prints its arguments and raises StopAsyncIteration.

    async with M() as s[await T('key')]: print('body')
    async for s[await T('key')] in I(): print('body')

Separate branches. CPython, eval2 and compiled agree on all six send, close and throw rows. Send gives enter / key / store 2 2 / exit StopAsyncIteration / exit / tail / StopIteration for with, next / key / store 2 2 / StopAsyncIteration for the loop. The store is protected by with and outside the loop's exhaustion handler. Close at key can suspend the exit, giving RuntimeError, then send completes the cleanup. Eval1 stops 70 after enter or next with a refusal naming yield in assignment target (lines 25 and 27 respectively). HEAD `eval1.py`:1188 already has this refusal. In `control.py`, x[await T()]=2 by itself prints key / 2 / done on CPython, eval2 both versions and compiled. Both eval1 revisions stop 70 on line 7 before yielding. This is a shared assignment restriction exposed by the new desugaring.

### Sweep construction and full comparisons

Run .venv/bin/python `val/a141/gen.py`, build and run `man.py` and `turn.py` as above, then .venv/bin/python `val/a141/compare.py` man turn life extra. Complete traces and grouped .diff files are here. `verify.py` rechecks the totals and key equalities from disk. Row numbers in summary and diff files are zero-based. Every row prints parameters and the driver probes sys.exception() identity inside except Outside between requests and at completion. Driver actions address suspension ordinals. Send values are non-None after startup. On close the driver probes another send even after RuntimeError. The sweeps cross selected axes.

| Program | Rows | CPython lines | Differing rows eval1 | eval2 | compiled |
|---|---:|---:|---:|---:|---:|
| man | 1073 | 22289 | 94 | 42 | 42 |
| turn | 273 | 7913 | 114 | 0 | 0 |
| life | 12 | 234 | 0 | 0 | 0 |

All complete to status 0 with empty stderr. The manager differences split into 42 property rows on every leg, plus the 44 StopIteration and eight GeneratorExit context rows on eval1. The iterator differences are detailed above. For both ordinary and exceptional resumes, a bare raise after two suspensions inside a handler re-raised the original class. There was no driver identity corruption.

* man combines the 7 by 7 placement matrix (descriptor, class, missing, instance, raising lookup, non-callable descriptor result, non-callable class attribute), inheritance and synchronous-only methods, the 6 by 6 acquisition/exit token and failure matrix, and 15 body/target modes by seven suppression results by six exit modes. These include None, bools, integers, printing and raising truth tests, raise from, BaseException, both stop classes, GeneratorExit, return and enclosing-loop transfers. The local E instance is checked by identity. The driver additionally crosses all two-yield enter, body, normal and exceptional exit positions with send, close and four throw classes. Non-awaitable enter gives TypeError and no exit. An invalid target invokes exit with the store error. Normal exit ignores truth. The exceptional path awaits before testing truth.
* First row prints lookup out 1 / lookup in 1 / enter 1 Outside, then after suspension and body, exit 1 Outside ... . Python/codegen.c:5236–5241 emits LOAD_SPECIAL AEXIT then AENTER before CALL. Python/ceval.c:3752 checks both sync methods for the hint. Sync-only still gives TypeError. The multi20/21 and multi30/31 rows match after stripping function labels on every leg for success and second-item lookup, call, token and store failures. Parenthesised three-item and two-item forms acquire left to right and unwind right to left, including item two for its target failure only.
* turn checks missing, instance, raising, invalid, old awaitable-returning, separate and self iterations. It exercises zero to two yields, direct and delayed stops and other errors, non-awaitable and conversion failure, tuple, star and store targets, break, continue, awaited else, exceptional else, nested inner/outer breaks, both manager/loop orders and return through suspending finally. It injects every driver action through both turns and body, cleanup, else and mixed rows. Python/codegen.c:2197–2226 puts GET_AITER outside the protected turn, GET_ANEXT and delegation inside, POP_BLOCK before the target. END_ASYNC_FOR matches StopAsyncIteration only. Throwing that class into advance can run else, throwing into the body escapes. The generated handler agrees on that boundary.

### GET_AITER release order changes program outcome on all three legs

Smallest ordering probe in `acquire.py` (invalid mode, with the print-only destructor)

    class End:
        def __del__(self): print('drop result')
    class Source:
        def __aiter__(self): return End()
        def __del__(self): print('drop source')
    async def run():
        async for x in Source(): pass
    try: run().send(None)
    except BaseException as e: print(type(e).__name__)

CPython prints drop source / drop result / TypeError. Eval1, eval2 and compiled all print drop result / drop source / TypeError. The second row demonstrates why this matters. `Source.__del__` installs `End.__anext__` = step on the class, where step returns a one-yield T() for the first item, then raises StopAsyncIteration. CPython prints drop source / pause / got 0 / drop result / else / StopIteration. All Bella legs again print drop result / drop source / TypeError. No manager, driver exception or weakref needed.

Python/bytecodes.c GET_AITER closes obj immediately after the getter and *before* validating the result slot. New `runtime/src/generator.cpp` async_iter takes a borrowed source and checks the result inside the helper. `acquire-new.cpp`:536–537 explicitly holds t2 across that entire call. Both evaluators also keep the input at the caller despite del source inside async_iter. HEAD refused before acquisition. This is a new issue, distinct from the otherwise matching lifetime traces inside an established loop.

### Lines and signals

`lines.py` selects only user function names. The compiled run stops 70 at tb_frame (E-02), so `lineno.py` walks tb_next using tb_lineno alone. CPython, eval2 and compiled match byte for byte there. The table omits the driver's common send line 41. The separate `lines.py` filter identifies the eval1 host wrapper without mistaking internal line numbers for source lines.

| Error site | CPython, eval2, compiled | eval1 named frame in `lines.py` |
|---|---|---|
| `__aenter__` | test 23, method 9 | test 22 only |
| body | test 25 | test 22 only |
| `__aexit__` | test 23, method 12 | test 22 only |
| `__anext__` | test 20, method 16 | test 22 only |
| signal | driver 44, handler 29 | no handler frame |

The incorrect line on the host entry also changes for plain await. `sync.py` raises at 27. CPython and both eval2 versions show 27, HEAD eval1 shows 26 and working eval1 shows 28, consistent with the new generated entry loop. The absence of source frames is older than this step. I did not compare internal helper traceback entries.

`sig.py` isolates delivery. After each suspension (enter, body, exit) the driver calls raise_signal(SIGUSR1). All four print signal then three repetitions of pause / handler / driver / E and finally done. The exception is caught in the driver before the next send. No interrupt enters the suspended statement. Neither `val/REPORT.md` nor `val/w82/design.md` makes a stack-segment claim.

## Change map and regression evidence

The intended contract is the same on all legs. Acquire and await enter before protecting target and body, await exit on every acquired path, consult its truth only for exceptional cleanup, and restrict iteration exhaustion to the turn. Eval1 walks L1 via a native coroutine entry, eval2 emits host delegation from ANF, compiled uses the existing resumable machine. There is no new L2 statement. The two native builtins and async generators remain outside.

bash val/a141/cases compared the four published inputs with the worker's saved source copies and ran CPython, both evaluators and the worker's after binaries. All four stdout comparisons passed (`cases.log`). I also compared HEAD eval1 and eval2 for C-3-127 and C-3-128. The table gives the static reason for each unchanged path alongside the controls above. Matching emitted text establishes stability for these inputs only. Linked runtime behavior needs separate tests.

| Changed file under pipeline unless qualified | New behavior and check on old paths |
|---|---|
| `l1/frontend.py` | Async with chooses async names, awaits and single-use enter/value slots. Sync chooses the same six temporaries in HEAD order with an empty wait prefix. Async for becomes a marked For with an async_iter call and a separate assignment. Unmarked For still uses iterable location and iterator flag. `sync.py` and replay cover the shared template. |
| `l1/grammar.py` | For.asynchronous defaults false and Await.mode defaults to await. Existing nodes and the two earlier coroutine kinds keep their defaults. |
| `l1/pretty.py`, `l1/wf.py` | Only a marked loop gets the prefix or extra loop checks. Plain mode renders await and remains valid. No change to ordinary generator syntax checks. |
| `l1/eval1.py` | New intrinsics, asynchronous For branch and synthetic pops are gated. Walker delegation, close forwarding, cr_await unwrapping, gtry restoration and carrier handling are shared changes. No-await execution still calls run directly. See `old.py`, `plain.py` and `sync.py` for exceptions to invariance. |
| `l2/grammar.py`, `l2/pretty.py`, `l2/wf.py` | Await has the same default spelling and an explicit four-mode allowlist. No changes to Yield, synchronous loops or no-await code. |
| `l2/lower.py` | New marked case uses Loop.holds, copy, Await(anext), synthetic store and a StopAsyncIteration handler ending the loop. The fallback still uses Iter/ForNext/IfEnd and the same holds. Plain Await passes the default through. |
| `l2/resolve.py` | Moves only three additional synthetic prefixes. The synthetic set check excludes user locals. Existing decorator and loop moves unchanged. |
| `l2/eval2.py` | anext uses eval1.async_turn. Other awaits retain the operand-clear expression and await_operand. Only the two new intrinsics were added to lookup. HEAD/current control comparisons above. |
| `l4/control.py` | install plus mode still gives install-await on ordinary awaits and install on yield-from. Existing clear and delegation routes unchanged. |
| `l4/body.py` | Only the new install cases join the existing action branch. The original operands and yield handling remain. |
| `l4/operations.py` | Two new runtime contracts selected by exact intrinsic name and arity. Old helper paths unchanged. |
| `backend/cpp.py` | New actions emit gen_anext or pass a method name to gen_await. Plain install-await still prints the two-argument call. Replay confirms prior output. |
| `build.py` | Only AsyncWith and AsyncFor notes removed. No change to compilation of ordinary statements. Previously excluded descendants can now be visited. |
| `validation/body.py` | Recomputes the action using mode, leaving ordinary await and yield-from spellings unchanged. |
| `validation/control.py` | Validates mode then reconstructs installation, release and suspension. Same default events. |
| `validation/operations.py` | Independently checks the two helpers and arguments. Other operation checks remain. Mutation results above cover all three validator areas with the supplied tests. |
| `runtime/include/bella/runtime.hpp` | Function declarations plus default null method parameter. No Generator field changes, size tested. The gen_await signature changes at link level. |
| `runtime/src/generator.cpp` | New async_special, async_iter, gen_anext. Plain gen_await shares conversion with gen_anext, uses the null method path and still checks coroutine reuse before assigning the delegate. No changes to ordinary iteration, resume or synchronous with. Measured counts and published coroutine results above. |
| `tests/test_async_define.py`, `tests/test_l1_forms.py`, `validation/tests/test_async_passes.py` | Removed the two obsolete expected stops, changed the uncatchable-stop example to an async comprehension and added mutation tests. These are tests only. New conformance and test rows complement these changes. |

## Findings in order of importance

1. **All three legs check the iterator too soon.** `acquire.py` shows a valid one-item loop replaced by TypeError when releasing the source installs the slot. Even the invalid case reverses finalizers.
2. **All three pass a user property as the traceback.** `mini.py` demonstrates an incorrect exception triple. The step extends an older sync defect to async with.
3. **Eval1 regresses ordinary generators.** `sync.py` now fails a caught read-only exception with AttributeError. This can change control flow outside the feature.
4. **Eval1 replaces exception context on loop unwind.** `edge.py` demonstrates both conversion and throw paths under an outer handler. There are also older delegation-context errors in `plain.py`.
5. **Eval1 rejects await in a store target.** Both statements expose the old assignment limitation. Eval2 and compiled execute the six probes.
6. **Diagnostics and inspection differ.** Some excluded constructs stop 70 without a line, types.coroutine stops in code.replace in compiled code, and the evaluators execute several excluded operations. Eval1 exposes a new walker local and shifted host lines. The ordinary StopIteration finally observation improved.

### Limits

I did not run the full project suites, rebuild HEAD, independently regenerate the oracle facts, or measure stack segments. Prior binaries were reused for Callgrind and published-case checks. I did not compare built-in exception text, expand every cross-product, try arbitrary repeated interrupt sequences or test asynchronous OS delivery during compiled execution. The signal test specifically raises between resumptions. The replay covers the worker's original archive. I made no compiler, tracked-file or Git-state changes.
