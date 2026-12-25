# A138 review of C-3-128

Independent worktree review with CPython 3.15.2 and hash seed zero. Read CLAUDE.md first. Offline, no nightly lookup. Initial free space 140 GiB. Baseline is HEAD for source inspection and val/base76.zip for emitted text. All evidence paths below are relative to val/a138 unless specified.

## Scope

L1 adds a coroutine-only Await and delegates through host wrappers in the generator walkers. L2 lowers the operand once, ends borrows and generates a host async body for suspending code. The compiled path promises GET_AWAITABLE, direct native delegation, state, resume and cleanup using generator storage, guarded by point, lifetime, control and body validators. Remaining async forms should stop only when executed. The published no-await case is a control.

**Verdict.** Hold the step. The compiled leg accepts a generator-based coroutine that must stop (observation 10). The first evaluator loses suspension state and effects in legal programs. See the ranked findings at the end.

## Observations during testing

### 1. Ordinary yield-from finalization changed in L1, correcting the old result

See controls.py. The essential path is an inner generator with two local objects printing their number on destruction, a yield and a printing finally, delegated to by an outer generator. Advance it and close it. CPython, current L1 and L2 print 11 / inner / del 2 / del 1 / outer / end. HEAD L1 prints del 1 before del 2. On throw, HEAD L1 additionally defers the drops until after done. Used head.py with git show HEAD for each changed module, without touching the index. This contradicts blanket invariance of evaluator behaviour. It is an improvement. The ordinary call in the same row prints ordinary 0 / del 0.

### 2. L1 loses a suspension on close

In statements.py, closeagain catches GeneratorExit and awaits a second token. Closing at the first yield gives RuntimeError on CPython and both evaluators. CPython, L2 and C++ still have cr_suspended true and a delegate, and the next send ends with 3. L1 has cr_suspended false and no delegate. The same problem occurs in a finally. Newly reachable through the bridge in this step. HEAD refused await at its source line.

### 3. L1 refuses legal enclosing expressions

expressions.py e29 reaches the call with starred operands. L1 exits 70 before the first operand and names a yield inside Call at line 113. CPython, L2 and C++ call the function with (1, 2) and ordered keywords z=3, y=4. The restricted L1 generator walker already existed at HEAD. This step introduces its use for await.

### Validator and cost evidence

Both changed validator test modules ran in full (62 tests, tests.log). mutate.py starts with a checked two-await function under try/except. Dropping the second point (pc 3) and independently deleting its enclosing handlers row (pc 1) each raises InvalidControl. Removing the live temporary 5 at field index 7 from generator storage raises InvalidLayout. See mutate.log.

bytes.cpp against the HEAD header extracted by git show and against the worktree gives size 232, alignment 8 both times. loop.py was rebuilt with the current compiler. Its emitted C++ equals val/w76/loop-before.cpp. I reran Callgrind on the supplied pre-change executable and my build. Both print 4999950000. Exclusive Ir in old.cost and now.cost agrees for f_numbers_resume (13100228), resume (8000084), gen_next (3000038) and sum_impl (3300072). Whole-process Ir differs, 102289133 versus 102307696. Only the narrower cost claim holds. Both C-3-127 and C-3-128 agree on all three legs, respectively 15 and 70 stdout lines, status zero and empty stderr (control.log).

### 4. L1 skips code after an await completed by close

The shortest failing **end** row of gen.py is one send followed by the cleanup close. An explicit send/close pair fails identically. The last part of mini.py is the reduced case.

```python
class I:
    def __next__(self): return 1
    def close(self): raise StopIteration(14)
class W:
    def __await__(self): return I()
async def stop():
    print('result', await W())
c = stop()
print(c.send(None), c.close())
```

CPython, L2 and compiled Bella print result 14 / 1 None. L1 prints only 1 None. New await path. CPython's CLEANUP_THROW turns this StopIteration into the awaited value. L1 runs the close through multiple host yield-from frames.

gen.py writes sweep.py with all 781 strings of length zero through four over n/v/t/i/c. They mean send(None), send of an identity sentinel, throw of a class or instance, and close. A final cleanup close is outside the word. Each of 27 setups gets all words. Full outputs compared as bytes, then compare.py grouped differing rows. Reference 216203 lines, L1 216121 (82 different rows, exclusively end), L2 and C++ identical to reference. All status zero, stderr empty. State, identity, inputs, outwards yields, return identity and exceptions including cause/context are in the traces. Conversion, bad returns and lookup, all four immediate values, native fresh/busy/finished/self, generator and custom iterators including missing and noncallable members are covered. See sweep.py for the exact matrix. CPython source checked in genobject.c (_PyCoro_GetAwaitableIter and _gen_throw), ceval.c (_PyEval_GetAwaitable), bytecodes.c (GET_AWAITABLE, SEND and CLEANUP_THROW).

### 5. L1 imports the driver's exception as context

mini.py g awaits a token inside try and catches KeyError as e. Advance once, then in an IndexError handler call c.throw(KeyError()). Print type(e.__context__).__name__. CPython, L2 and C++ print NoneType. L1 prints IndexError. In statements.py blocks 2, the explicit ZeroDivisionError from ValueError keeps ValueError as cause but L1 replaces its context by IndexError. See gtry in pipeline/l1/eval1.py, which raises the caught instance again to enter a host handler. Newly exposed with await.

statements.py runs 110 rows. The normal route and throw and close at each reachable index exercise with, try/except/else/finally, a pending return, break, continue, loop else, a second await while closing, match subject and guard, closures, nonlocal, global and deleted locals. L1 differs in 25 rows (18 blocks, 6 loop, 1 closeagain). L2 and compiled Bella match all 1393 lines. No false driver identity check. The with exit triple is checked by type and traceback identity, including suppression. All statuses zero.

### 6. L1 holds an argument temporary through exception handling

In owners.py throw, the essential statement is use(O('temp'), await T('token')) in a try/finally. After the first yield throw KeyError(). CPython, L2 and C++ drop temp and run its weak callback before finally. L1 runs finally, reaches the driver's error print and drops inside and token before dropping temp. This is the only difference in this 170-line L1 comparison. New suspension path, not checked before for the corresponding yield expression.

life.py changes just the callback to a nested function in watch(x,n) that uses n. L1 retains x too, losing callbacks and delaying cleanup into shutdown (117 lines). owners.py uses a callable instance carrying just n to isolate this confounder. CPython, L2 and C++ produce the same 170 lines on both. These rows cover argument, local, temporary, token and iterator lifetimes on completion, throw, close, immediate drop, explicit cyclic collection and shutdown, and a five-coroutine chain with the last external reference at top, middle or iterator. In the separate iterator row first dies before the first yield and last before after 8 True. Dropping top closes the chain even when holding middle or iterator. Their weak notifications distinguish closure and release.

## Shared-path audit

archive.py reuses the repository's per-unit emitter with the saved oracle inputs, skips only the new case, checks uniqueness and compares fresh bytes directly to val/base76.zip. archive.log lists each SHA-256 and equality. All 840 keys equal, none missing or extra. This comprises 366 input records, 359 case C++ units, 57 preludes, 51 imported units, 6 examples and 1 refusal. This verifies replay with fixed inputs, not fresh type inference. controls.py also matches all 24 lines on C++. HEAD L2 matched. The following evidence is bounded by the controls and replay.

| Changed files | Ordinary, yield-from and no-await paths |
|---|---|
| pipeline/l1/frontend.py | Only a coroutine unit admits Await. The comprehension detector skips its outer iterable and nested generator bodies. Async constructs can occur inside ordinary defs, so refusal coverage is tested separately. |
| pipeline/l1/grammar.py, pretty.py, wf.py | Added node, formatting and scope check. Existing nodes and the no-await path never require this node. |
| pipeline/l1/eval1.py | The bridge is selected by a coroutine with suspension. Plain calls and ordinary generators also see argument deletion and generator locals ordering. See observation 1. C-3-127 checks the old signature path. |
| pipeline/l2/grammar.py, lower.py, pretty.py | One additional operation, matching expression and printer arm. The existing YieldFrom lowering is untouched. |
| pipeline/l2/views.py, wf.py | Await joins existing span barriers and the coroutine check. Without it the old sets apply. |
| pipeline/l2/eval2.py | Selects host async def only with an Await statement in a coroutine. No-await code still goes through the wrapper. Controls exercise ordinary generator forwarding. |
| pipeline/l4/body.py | Adds install-await to the action and suspension matches, leaving install for YieldFrom. |
| pipeline/l4/control.py | Same delegation routes, selects the install event by operation. Existing generators still select install. No-await machines still have no points. |
| pipeline/l4/layout.py | Persistence trigger extended by one op. No storage change for old bodies in replay. |
| pipeline/backend/cpp.py | New action alone prints gen_await. No changes in the old emitted units. |
| pipeline/build.py | Changes exclusion notes for await and comprehension discovery. These diagnostics are outside emitted-text equality. |
| validation/body.py, control.py | Independently reconstruct installation, kind, resume and routing. A coroutine point must be Await. Existing YieldFrom is checked as before. |
| validation/layout.py, operations.py | Adds persistent-owner checks for Await and skips its ordinary operation path. Previous suspension operations remain in both sets. |
| runtime/include/bella/runtime.hpp | Function declaration only. Header size probe above. |
| runtime/src/generator.cpp | New conversion, direct coroutine SEND with reuse guard, and native close/throw branches also admit coroutine receivers. A plain yield from calls iter and cannot acquire a native coroutine directly. Existing generator and ordinary iterator paths still run. Verified controls and cost probe, not proof for every receiver. |

The edits to test_async_define.py and test_l1_forms.py replace obsolete await refusals. The two validator test modules add mutation coverage. Test files are not on the compilation path.

### 7. A raising throw lookup closes the wrong frame in L1

edges.py throw uses an iterator whose __next__ returns 3 and whose throw property raises ValueError. Drive parent(Holder()) with send(None), throw(KeyError), send(None). The property sees running true, suspended false, no visible delegate on all tested paths. CPython, L2 and C++ report ValueError with cr_suspended true and yield 3 again. L1 reports ValueError with cr_suspended false, followed by RuntimeError. The distinction is lookup versus a method that itself raises. See the saved-state restoration on lookup failure in _gen_throw. Newly exposed through the L1 bridge.

### 8. L1 loses a return when handling GeneratorExit

In edges.py parent awaits T() and catches GeneratorExit to return 99. After yielding 1, close returns 99 on CPython, L2 and C++, None on L1. Independently throw(GeneratorExit) finishes with StopIteration.value 99 on CPython, L2 and C++. L1 propagates GeneratorExit. New in the await path. The ordinary generator return in before.py gives 99 on both HEAD and current L1.

### 9. L1 evaluates a suspending handler type synchronously

In edges.py handler raises KeyError and catches it with except await T(), where T yields 1 then returns KeyError. CPython, L2 and C++ print n 1 True / matched KeyError / done 8. L1 reports TypeError with KeyError context before yielding and RuntimeError on reuse. The unchanged _handler uses self.expr to evaluate the type. The step allows this await to reach that path.

### Controls for attribution

before.py compares directly to both HEAD evaluators. The ordinary generator with a handled IndexError in the driver already acquired IndexError as context on HEAD L1, and its second yield during close already left gi_suspended false. The callback capturing only n also retained x on HEAD L1. CPython and both versions of L2 print drop / weak 1 / collected / after / context NoneType / close 99 / RuntimeError True. Both versions of L1 print collected / after / context IndexError / close 99 / RuntimeError False / drop. Thus those mechanisms predate this step, while using them for await is new.

## Stacks and signals

deep.py recurses through 6000 driver frames on one side of the suspension, then on the other, for send, throw and close. segment.py inserts private mark comparisons immediately after the new-segment retry in the two generated resume functions. The compiled run with a 1 MiB main stack aborts on an unchanged mark for parked or no change along chain. No abort. C++ and L2 match all 27 CPython lines including done 7, caught KeyError, exit None and the 3000-deep await chain's done 3007. L1 gives caught RecursionError on each deep driver call and completes the chain. recursion.py reproduces the driver limitation with no await on current and HEAD L1 (CPython prints 7). Reducing the recursion limit to 250 and awaiting 500 levels yields caught RecursionError on all four, verified by comparing the .limit traces.

sig.py gives 14 matching lines across all legs. The SIGUSR1 handler runs synchronously after before, while suspended with the same iterator. On return the driver prints after True, resumes and gets 9. On raising LookupError the driver catches it with the same live suspension, then close runs finally with GeneratorExit. Both end with cr_suspended false and cr_await None.

## Expression reductions

expressions_gen.py and calls_gen.py write 48 and 22 rows respectively. CPython, L2 and C++ agree on 491 and 171 lines, including all binary and comparison operators, the false middle comparison, boolean and conditional skips, call evaluation, slices, displays, f-string, walrus, starred assignment and return. The legal double await is await (await x). Await in only a comprehension's outer iterable also succeeds. Each p call prints its label. L1's whole stdout agrees up to e29 and c10, then exits 70. split.py and splitcalls.py continue every remaining row alone to distinguish separate failures. Use this common fixture for the reductions below.

```python
class T:
    def __init__(self,x): self.x=x
    def __await__(self):
        yield 1
        return self.x
def f(*a,**kw): return a, list(kw.items())
async def test():
    # insert one row
    pass
c=test()
try:
    while True: print(c.send(None))
except StopIteration as e: print(e.value)
```

| Row or file | CPython, L2 and C++ after the yields | L1 stop before completion |
|---|---|---|
| return f(*await T([1])) | ((1,), []) | Call |
| return f(**await T(dict(y=2))) | ((), [('y', 2)]) | Call |
| e35 starred list | [1, 2, 3] | ListLit |
| return {1:await T(2)} | {1: 2} | DictLit |
| return {await T(1)} | {1} | SetLit |
| e43 store through awaited object | 2 | assignment target |
| row_aug.py, subscript += await T(2) | [3], with obj, index, rhs each once before pausing | ItemTarget |
| e44, both left operands also awaited | [7] | ItemTarget |
| row_default.py, nested def with default await T(3) | 3 | FunctionDef |
| e47, lambda with default await T(2) | 2 | Lambda |

All these L1 stops name yield. All plain positional and explicit keyword rows passed. A decorator alone passed on L1 (row_decorate.py), the combination with a default did not (e46). The split logs also show the passing rows.

## Execution boundaries under review

stops.py writes the s_ programs except s_proxy.py. A no-argument invocation defines and skips the construct, printing end. The same source with argument run executes it (.hot files). CPython enters and finishes the async syntax rows, printing entered / done / end. For async for, async with, list/set/dict async comprehensions, async generator expressions and async yield, the two hosts stop after entered at line 10. C++ gives the same stops, status 70, naming the syntax at line 10. The two forms whose body contains an await but no async for also stop as async comprehension, now by explicit frontend detection. The generator expression diagnostics do not distinguish generator expressions from other comprehensions.

s_deco.py only applies types.coroutine to an ordinary generator at line 10. Both evaluators run it and print end as CPython does, on HEAD too. The compiled stop is code.replace, exit 70 without the construct or source line. The unchanged bytecode exclusion in runtime/src/call.cpp predates the step. s_old.py also awaits the generator at line 12. CPython prints 1 / end. Both evaluators now stop naming types.coroutine but omit the line. HEAD refused await at line 12. s_proxy.py returns a plain generator from a decorated factory, avoiding code replacement. CPython prints 11 / end. The evaluator stop again lacks a line (HEAD stopped at await line 7).

Compiled mini.py agrees with CPython's eight lines, including 3 after the failed close, NoneType for the context and result 14. Both life.py and owners.py agree in full on C++. s_old.py stops at code.replace just like s_deco.py before reaching the await. The C-3-127 reference trace also equals both evaluators run with HEAD modules.

### Repeating the checks

Use the repository root, PYTHONHASHSEED=0, PYTHONDONTWRITEBYTECODE=1, TMPDIR under val/a138/tmp, BELLA_ORACLE=off and BELLA_CHECK_LAYOUT=on. The pinned interpreter is .venv/bin/python. build.py in this directory redirects build and staging caches and runs val/wbuild.py, retaining the shared build-slot protocol. I seeded its cache from the local content-keyed build cache. Disk checks appear in build0.log through build7.log. Each build batch started above 70 GiB. segment.py is the instrumented variant for deep.py. run is a shell script using -P -s for CPython, pipeline/l1/run.py and pipeline/l2/run.py for the evaluators and the -r binary. Files .ref, .1, .2 and .r store stdout. Corresponding .err and .status files store diagnostics and exit codes. ARGS=run S=.hot selects the active boundary rows. The stack run uses the limits in watch.py. Recheck the archive with archive.py and inspect the row differences with compare.py sweep statements. I removed the private scratch cache after all comparisons. The compiler tests used pytest with cacheprovider disabled on validation/tests/test_async_passes.py and validation/tests/test_unit_plan.py.

### 10. C++ runs an excluded generator-based coroutine

Reduced from s_proxy.py, whose optional driver executes with argument run.

```python
import types
def plain():
    yield 11
def factory(): return plain()
async def f():
    return await types.coroutine(factory)()
c=f()
print(c.send(None))
c.close()
print('end')
```

CPython prints 11 / end with status 0. Both evaluators exit 70 without stdout and name await of a generator-based coroutine (types.coroutine), missing line 7 in s_proxy.py. C++ prints 11 / end and exits 0. This agrees with Python's result but violates the required stop. The factory path returns a _GeneratorWrapper whose __await__ returns a generator. runtime/src/generator.cpp gen_await tests the generator flag on the operand, then takes the ordinary special-method path for this wrapper. L1 await_operand explicitly tests both. The new generated call is at s_proxy-r.cpp line 207. At HEAD the frontend emitted an unconditional await stop before evaluating this operand. The missing boundary is new.

s_wrap.py is a separate negative control for the decorator itself. A factory returning iter([1]) passes through types.coroutine without becoming a coroutine. Awaiting that result gives TypeError / end, status 0 on all four. That does not enforce a blanket stop on executing types.coroutine. The HEAD evaluators refused await before the call. s_warn.py discards yes() on line 10. CPython and L2 print end, with RuntimeWarning at line 10. L1 prints end but attributes RuntimeWarning to eval1.py line 991, also an evaluator location at HEAD. C++ exits 70 before end and names the unawaited coroutine and RuntimeWarning without a source line. This terminal path is unchanged in HEAD generator.cpp. The compiled edges.py results for observations 7–9 match CPython, as do the other 36-line trace checks including a public coroutine wrapper, list iterator, argument binding and StopIteration conversion.

## Findings in order of importance

[Whole-program results](matrix.md) records each exit status, line count, comparison and diagnostic category. All 14 dormant programs matched on every leg. The tracked diff at the end compared byte for byte equal to the initial diff.

1. **Compiled execution crosses an explicit exclusion.** s_proxy.py runs a wrapped generator through await. This is new and silent. s_wrap.py also shows that the decorator itself is not guarded.
2. **L1 changes control flow.** A second suspension during close disappears, close and throw can lose a return, an iterator's close can complete the await without executing subsequent code, and a failed throw lookup can close the coroutine. Observations 2, 4, 7 and 8. The 82 differing protocol words are one failure family.
3. **L1 refuses supported expressions or raises the wrong exception.** Observations 3 and 9. Isolating rows found 10 refusals in 48 expression rows and 11 in 22 call and related rows. The handler type case raises TypeError. L2 and C++ matched both full expression traces and the handler case.
4. **L1 changes context and lifetime.** Observations 5 and 6. The driver still has its own handled exception. The inner exception's context can change. One argument temporary dies late even with a noncapturing callback. Separate closure retention and deep recursion limits reproduce on HEAD.
5. **Exclusion diagnostics are incomplete.** Decoration alone succeeds on the evaluators. Compiled decoration stops at code.replace. Evaluator generator-based await stops lost the source line. The unstarted warning stop still lacks a line in C++ and the L1 warning points into evaluator code. Async generator expressions are labelled generically as async comprehensions.
6. **Invariance has limits.** The L1 generator order change improves agreement. Emitted archive bytes, object size and the measured loop functions agree. Total process instructions do not.

## What I did not get to

I did not exhaust arbitrary nests or combine every statement with every expression, callback and driver word. The exhaustive word sweep is for the 27 protocol setups. Statement tests inject once per index on the normal paths, with selected exceptional paths and follow-up resumes. The stack probe detects segment changes without counting every segment. The signal test uses synchronous raise_signal only. I did not test a separately timed OS delivery. I did not rebuild the entire HEAD runtime, rerun type inference for the archive, or run the entire corpus, switch matrix or nightly jobs. Before attribution uses git show HEAD, the evaluator controls and the supplied old loop binary. No scheduler or asyncio was exercised.
