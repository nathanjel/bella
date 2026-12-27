# Review of eager asynchronous comprehensions, 99f5998e

Reference CPython 3.15.2, seed 0. Paths to probes are relative to val/a171. I used git archives for the parent and for isolated HEAD build and pytest caches, copying the existing runtime and pointing the copied slot helper at the original slot files. Initial free space was 110 GiB. Offline review, no nightly lookup.

**Two differences come from this step.** An empty captured target changes which exception a program can catch, including on an input that worked before. A failed next operation in a multiline comprehension is attributed to the wrong line. The independent 2,700-row sweep and all 8,000 kept rows agree across the three Bella legs. The targeted reproducers below cover observations those sweeps miss.

## Changed expectations

* test_async_define.py now takes the output, status and stderr from CPython in all seven rows. The list element await, set element await and dict value await each use a new real Manager and print enter. The protected async list, plain async list, set and dict all run the source. These rows formerly checked a Bella refusal. In each CPython run the common lines are created, entered False, done, created, entered True, done. The three Manager rows insert enter before the last done, and the protected list inserts 2 there from finally. The two line 6 notice checks (async comprehension and await) are adjusted to the step, a Bella build expectation.
* test_l1_forms.py compares the invalid source to CPython, which prints ['caught', 'finally'].
* validation/tests/test_async_passes.py adds internal plan requirements for the list element, set filter, dict key/value and lambda cell rows. All four are specific to the implementation. None is a CPython output expectation.

## Ordinary controls

`ordinary` and `ordinary.py` use the same filename, namespace and source on both trees. All five to_cpp results compared byte for byte with cmp. In order, ord0–4 are list shadowing (4720 bytes), filtered two-clause set (6274), dict with nested list (7380), escaping lambdas and a genexpr (11824), then a walrus with locals in the element and after (5329).

Every loop below printed the same stdout on CPython and HEAD eval2. **None** of the ten generated Python texts changed. loop0–9 cover for, while/else, for/continue/else, while/break/else, for/return/else, while/yield/else, nested for with inner break/else, return under try/finally, while/continue in with, and yield/break under finally. The two sets of generated text and individual results are beside the programs. The step's description of removing a finally needs a qualification. The new eval2 stmt branch also requires shadows metadata on the function, even for an unrelated loop without return.

* build._say_exclusions loses only _async_notes. frontend._suspends and async_comprehension separate the first iterable, skip a nested genexpr body and only visit lambda arguments. _Comprehensions.comprehension keeps a plain def and iter for ordinary eager cases, and the genexpr factory still follows the first clause. _ToL1.expr and grammar.Call default suspending to false.
* eval1 suspension_code adds only extra host slots. _Suspensions.block records helpers but skips only coroutine helpers. expr/expression, comprehension, _Frame.comprehension/declare and _scan_yield take the new path for a marked call or its interior. Interpreter.load moves the synthetic iterator only in a coroutine. _host_state_impl **does change** for ordinary comprehensions in async functions too, since its guard tests inlined_at, regardless of suspension.
* In l2.lower._Code the new initialization leaves bindings, extra, private_cells and shadows empty on ordinary code. ref, cell_ref, assign and _expr therefore keep the original paths. make_function and call still use CellOf through closure_cell, and call emits CallInlined outside a flattened body. _Code.build filters inlined names as before. No new operation appears on the ordinary path.
* The new eval2 op arm and _Runtime.make_cell are selected only for the new runtime operation. The capture branch in stmt and _Runtime.capture need a closure supplied by Load. The changes to function and call need shadows to add cell references and pass the new snapshot arguments. _caller_locals otherwise returns the previous copied mapping. L4 frame and validation.unit._frame append no triples without shadows, so function_locals in call.cpp cannot take its new branch (ordinary slot numbers are at least -1). L4 operations and validation.operations._verify only add the zero-argument make_cell case. These guards and finite comparisons do not prove equivalence for all source texts.

In syncloc.py eval1 now handles locals() in an ordinary comprehension in async def, where parent eval1 refused it by name. CPython and both HEAD evaluators give [1] then the outer dictionary with x equal to 9. On this ordinary control both parent and HEAD binaries exit 70 by name for locals in a comprehension. The ordinary emitted files are identical, and syncloc.priorerr and syncloc.cpperr match. The existing named stop is tested by pipeline/tests/test_frame_locals.py:550–553 and is still present in runtime/src/call.cpp:1067–1068. The new flattened path bypasses it.

The additional loopsides.py control puts an unrelated continue loop and a returning loop under try/finally in a coroutine with a suspending comprehension. The first switches from finally to else. The return loop keeps finally. See loopsides.before.txt and loopsides.head.txt. Both evaluators and the compiled program match all 13 reference lines on early return and normal fallthrough.

## Counts and validation

count.py ran each kept generator on CPython and counted distinct marker lines within each shape. count.log has 25 × 320 = 8,000 rows, 400 separate bad-scope checks and no stderr on the runs. Per container there are eight shapes (async, later, inner, two, filter, element, outer, iterable), plus dict_value. Each crosses four scopes, four placements, five source selections and four driver actions. This includes rows that fail before reaching a pause. The seven standalone texts are extra. test_async_comprehensions sends **every** shape through build with layout checking on, as well as both evaluators.

mutate.py checked a good unit for a lambda plus awaited value. Flipping only the private slot's cell bit while retaining its index and swapping the install-await and install-anext actions without deleting either both raised InvalidUnit. Both mutations change the emitter records supplied to the printer. This checks the plan before printing.

## Syntax and scope

syntax.py starts each row with compile and compares type, msg, lineno and offset in memory against L1 lower, L2 through compile_module and the compiled path through to_cpp. syntax.log keeps the class, location and equality indicators, without quoting exception messages. All 247 comparisons agreed on all three paths, 148 rejected and 99 accepted. The 13 expressions cross 19 contexts, including unused declarations. See the ordered forms list and named contexts for each row. This includes an async first or later clause, mixed clauses, conditions, awaits in each requested position, walrus binding and illegal rebinding, and yield in the element.

Python/symtable.c:2594–2614,3084–3096,3114–3176 evaluates the first iterable in the parent and marks the comprehension for async clauses or awaits in its own scope. An async eager child propagates the flag up comprehension scopes. An async generator expression retains it. An await solely in the first iterable suspends the enclosing code even though the body is synchronous. The compiler rejects illegal contexts before execution, including dead functions. A nested def's default, a lambda default and a decorator evaluated in async def work, unlike the lambda body or annotation. Global and nonlocal declarations in the parent are legal. Python/symtable.c:1279–1286 inlines non-generator comprehensions except in a scope that can see the class namespace (an annotation scope in a class). A class body inside async def cannot itself execute an eager async comprehension.

## Reading the evidence

Each named probe is a standalone .py file here. The .ref, .l1, .l2 and .cppout files give the full prints, including all pauses, sent values and traceback entries. The reference ran with -P -s. Use verifyrows.py from this directory to recheck the full sweep against the saved outputs. The independent build directories and executable copies were removed. The source archives and emitted main units remain. The line references below are to the pinned CPython tree unless a Bella file is named.

## Finding A · A read before binding turns into ValueError (step)

`unbound.py` is the small async-for case.

```python
async def src():
    yield 1
async def f():
    try: [lambda: y async for x in src() if y for y in [1]]
    except Exception as e: print(type(e).__name__)
try: f().send(None)
except StopIteration: pass
```

CPython and eval1 print UnboundLocalError. Eval2 and the compiled program print ValueError. HEAD~1 refuses the async comprehension on both evaluators (70). There is also a regression on previously working input, `outerawait.py`. Change the first clause to `for x in await T()` with a token whose __await__ yields "pause" and returns [1], then print each send until completion. CPython and both parent evaluators print pause and UnboundLocalError. The parent compiled program also prints pause and UnboundLocalError. HEAD eval1 agrees with CPython. HEAD eval2 and compiled HEAD both print pause and ValueError. The parent binary for unbound.py stops by name at line 4, exit 70. Removing the await entirely in oldunbound.py gets UnboundLocalError on both evaluators on both revisions, and on compiled HEAD.

Python/codegen.c:4852–4873 creates the cell on entry. The first filter precedes the second target store (4732–4746). Python/bytecodes.c:2424–2435 uses LOAD_DEREF and Python/ceval.c:3478–3491 selects UnboundLocalError for an empty local cell. L2 lower.py:543–548 uses the public cell_contents attribute instead. The descriptor's empty-cell error is different. In outerawait.head.cpp:251,266,280 the cell is created, read via getattr, then assigned. The parent emits no such read. A handler for UnboundLocalError therefore misses the error.

## Finding B · A failing next operation points to the wrong line (step)

`source.py` catches the exception inside the coroutine to keep the driver out of the traceback.

```python
import traceback
class I:
    def __aiter__(self): return self
    def __anext__(self): raise KeyError
async def f():
    try:
        [x
         async for x in I()]
    except KeyError as e:
        print([(t.name,t.lineno) for t in traceback.extract_tb(e.__traceback__)])
try: f().send(None)
except StopIteration: pass
```

CPython prints [('f', 7), ('__anext__', 4)]. Eval2 and compiled HEAD print [('f', 8), ('__anext__', 4)]. Eval1 prints [('f', 7), ('__anext__', 841), ('async_turn', 718), ('__bella_l1__', 512), ('call', 1801), ('execute_body', 1819), ('block', 1494), ('stmt', 1603), ('_raise', 1740)]. Both parent evaluators refused this expression. The parent frontend inserted its named stop in place of the first iterable. Python/codegen.c:5013–5019,5065–5066 passes LOC(e) for the whole comprehension. Lines 4715–4733 use LOC(gen->iter) for GET_AITER but loc for GET_ANEXT and delegation. Bella frontend.py:2480–2484 positions the generated AsyncFor at the iterable. In source-rev.cpp:224–235 the frame advances from 7 to 8 and stays there through gen_anext. Both legs also misplace the async generator line in errors.py. D-06 and D-28 leave the extracted line number observable.

## Finding C · Evaluator traceback entries (older mechanism)

In `trace.py`, inside async def f, catch the failure of `[x async for x in s() if 1//x]` on line 6 where s yields zero, and print name and line pairs as above. CPython, eval2 and the compiled program print [('f', 6)]. Eval1 prints [('f', 6), ('expr', 863), ('expr', 2068), ('expr', 2064)]. Python/codegen.c:4734–4739,5065–5074 emits the condition in the same frame. The direct element arithmetic in the kept trace row avoids this wrapper. The first evaluator's extra frames predate the change. On the ordinary version oldtrace.py the parent eval1 already shows try_stmt, block and expr among others, with the full sequence in oldtrace.before. Parent and HEAD eval2 both show an extra _comp0 on the ordinary version. CPython and compiled HEAD give only [('f', 4)]. In errors.py CPython gives [('<module>', 51), ('C', 52)] for the synchronous class-body control. Compiled HEAD agrees with CPython. Eval2 adds ('_comp11', 52). This is separate from rejecting an async comprehension in a class body.

## Finding D · Public closure inspection on the evaluators (older)

In cells.py, src yields 1 then 2. Run `a,b=[lambda:x async for x in src()]` and `print(a(),b(),a.__closure__[0] is b.__closure__[0])` inside a coroutine. CPython and eval2 print 2 2 True, eval1 prints 2 2 False. The same happens for oldcell.py with `for x in [1,2]`, including False on parent eval1. The ordinary function wrapper at eval1.py:510–521 exposes its own closure. In more.py a guard on the first cell's contents sees a wrapper on **both** evaluators where CPython can assign 37 to that cell and read 37 through the other lambda. No wrapper was changed. Python/codegen.c:985–1005 loads the shared closure cell. Lines 4862–4872 and 5017–5067 allocate it once before all iterations. Calling the lambdas normally gives the last item on all runs. names.py also tests two evaluations of the same expression and nested recursive invocations.

Compiled cells.py and oldcell.py both print 2 2 True. The independent oldmut.py confirms that **both** parent evaluators expose wrapper cells at index 0 where CPython sees the target. It guards writes by checking for an integer. Both parent and HEAD evaluators print wrapper, CPython and compiled HEAD print mut 37 37. In names.py the compiled program and eval2 reproduce all 37 lines of the reference (including the ordered locals), and eval1 differs only on identity.

## Finding E · A returned frame holds an acyclic result longer on eval1 (older)

In life.py, class A prints drop in __del__, src yields 1, and f has the following body.

```python
    def see(): return x
    x=1
    v=[A() async for x in src()]
    print(see())
```

Print end when f().send(None) raises StopIteration. CPython, eval2 and compiled HEAD print 1, drop, end on separate lines. Eval1 prints 1, end, drop. With the synchronous substitution in oldlife.py the parent eval1 already does the same. Python/frame.c:93–105,107–128 closes the locals on ordinary frame teardown. Only x is captured, and the Python program has no reference cycle through v. Eval1's closure keeps the entire scope. D-04 allows timing variation for actual cycles. The precise later point at which the evaluator's internal cycle is collected varies, so this is not a claim about a fixed later row.

## Driving and names

* drive.py suspends on the first, second and exhausting next calls, and at each filter, later iterable and element. It sends a point-specific string, raises in the token, injects LookupError, closes or drops the suspended coroutine. There are 37 runs and 883 trace lines. At source pauses the await delegate is a coroutine, at the other pauses a generator. Running is false and suspended true, then both false with no delegate after completion. The outer cell reads 99 again directly, via the outside reader and via locals. scopeexit.py repeats these exits with local, global, nonlocal, parameter and cell targets. Both sets of traces agree across the compiled program and evaluators except for E's delayed release of the completed result on eval1.
* extraexit.py runs the same 37 endings on an implicit free variable, a deleted local, a never-bound local and a free variable with a separate walrus cell. Compiled HEAD and eval2 reproduce all 3,606 lines. After restoration the deleted and never-bound names are absent and read as UnboundLocalError. The walrus reader agrees with the last completed assignment. Eval1 differs only by E's delayed release of 12 and 11 in the row with the reader.
* The ordinary completion order in drive.ref is source at acquisition, first target when replaced, iterator at exhaustion, second target before done, then 12 and 11 after finally. On a failure in the body the partial result is discarded before restoring the names. The failing next coroutine can keep the iterator through its traceback. Compare Python/codegen.c:4913–4956 and Python/frame.c:107–128. No refcount inspection. names.py checks a never-bound local and one deleted before entering, each absent afterwards with UnboundLocalError on read. It also checks outer-cell and walrus readers, shadowing through nested comprehension elements and ordered snapshots in a filter, the element and both sides of the expression.
* agdrive.py has 20 rows. After a yield, asend(4) enters a second yield whose operand includes the comprehension. A competing asend, athrow or aclose while the driver awaits raises RuntimeError. The original driver can still receive a value. Direct throw and close on that driver are separate rows. The 240 lines agree on all three legs.
* errors.py distinguishes GET_AITER, GET_ANEXT, condition and element. Only StopAsyncIteration from the next operation is exhaustion. An escaping StopIteration becomes RuntimeError in either enclosing body. An escaping StopAsyncIteration remains itself in the coroutine and becomes RuntimeError in the async generator. This includes cause and context checks. Python/codegen.c:4725–4739,4820–4825 protects only the turn, Python/bytecodes.c:1931–1946 handles exhaustion and Python/intrinsics.c:147–174 handles escaping exceptions. A missing __aiter__, missing __anext__ or non-awaitable turn gives TypeError. All three legs match the classes and chaining. The traceback differences are detailed above, with full outputs saved as errors.ref, errors.l1, errors.l2 and errors.cppout.
* targets.py covers nested/list/tuple unpacking, all star positions, attribute, subscript, combined and awaiting subscript targets. It checks unpack failures, two consumers in sequence on the same exhausted generator, comprehension over genexpr, and eager inside both implicitly and explicitly async genexprs. All three legs match.

## Additional checks

* forms0–2 are the accepted rows packaged for full execution. The three compiled runs and both evaluators agree with all 254 lines including token yields. The unused functions are defined only. The accepted contexts for each valid expression were async def, async generator, nested ordinary and async comprehensions, a genexpr body, def and lambda defaults inside async def, a decorator inside async def, and a never-invoked nested async def. extras.py extends the syntax comparison to 20 targets, with 14 accepted, including both awaited target locations, and six SyntaxErrors, including a bare star and double stars. Each matches through offset. Across both matrices D-08 produced no wording difference. No exception message is used as a runtime observable.
* The isolated layout check accepted all 22 programs in layout.log, including the empty cell and multiline traceback reproducers. Successful validation does not test CPython exception semantics.
* Independently reran conformance/harness.py verify on C-3-135_ (2/2 expectations reproduced), then check for eval1 and eval2 (1/1 passed each). The prior worker's existing.log has 15 distinct lines, including 13 shapes (async, filter, inner and outer for all containers, plus dict_value) representing 4,160 compiled rows, and two individual texts. The fresh full run below covers all 25 shapes.
* RL-1583–1587, indirect generator method calls, descriptor AttributeError subclasses and bare calls to replaced builtins are treated as existing evaluator limitations. No finding here rests on one of those calls. Hooks and ag_frame/cr_frame are outside the step. The tests use public delegate state and extract_tb, with no direct frame access.

## Independent sweep

sweeps.py emits sw0 through sw8. verifyrows.py parses the actual reference markers, checks the Cartesian product per file and compares complete stdout and stderr. All 2,700 distinct rows matched on all three legs, 21,570 lines per leg, no stderr. Each batch executes as a whole in one process per leg. rows.log gives the per-batch counts. No per-row normalization was used.

The nine batches cross list, sorted set or insertion-ordered dict with three clause shapes. The first uses async then sync with a suspending filter. The second filters before a later async clause. The third awaits both the source and a later iterable. Each also awaits its element or value, plus the key for dicts. Inside each batch are three placements (return, inside an ordinary outer list, yield), five name forms (parameter, local, declared global, cell and declared nonlocal), four sources (protocol-only iterator, that iterator failing on turn two, async generator, async genexpr), and five driver endings (run to completion, throw on the first token, close on the second, drop on the first, throw on the third). Driver inputs count up, and the token logs what was sent. The source logs the enclosing name. The finally logs the restored name even on an injected exit. A source error can preempt a selected ending.

scopeexit.py also matched the compiled reference for all 4,415 lines. more.py matched compiled including the shared-cell update, escaping nested function, nested lambdas, walruses, unbound uncaptured names and repeated snapshots. The only evaluator difference in more.py was the first cell guard in D above. oldmut.py on compiled HEAD also printed mut 37 37.

## Requested runs

The results below are from this review. For the untyped probes I set BELLA_ORACLE=off. I used val/wbuild.py and batches calling the same pipeline.build.build under the shared slot helper. I checked df before builds and removed test binaries afterwards. The extra quiet option in pyproject.toml suppresses pytest's numerical summary. I counted the result characters and checked the focused collection separately (colfocus.log). The focused log has one F. I reran that node alone with the same wrapper and timeout. The conformance cases were built in the private cache before the harness run because its timeout includes compilation.

| Command after the pinned interpreter | Result or final output line | Status |
| --- | --- | --- |
| val/wtest.py pipeline/tests/test_{async_comprehensions,async_genexpr,async_define,await_token,async_for,async_generator,l1_forms,frontend_eval1}.py | FAILED pipeline/tests/test_await_token.py::test_review_a138[sweep] - subproce... | exit 1, 122 passed, 1 TimeoutExpired on eval1 after 300 s |
| val/wtest.py pipeline/tests/test_await_token.py::test_review_a138[sweep] | . [100%] | exit 0, 1 passed |
| val/wtest.py validation/tests pipeline/tests/test_pass_evidence.py | ............................... [100%] | exit 0, 247 passed |
| val/wtest.py pipeline/tests -k switches | . [100%] | exit 0, 1 passed |
| val/wtest.py pipeline/tests -k eval2 | .............. [100%] | exit 0, 86 passed |
| val/wcase.py C-3-12 | 11/11 passed | exit 0 |
| val/wcase.py C-3-135_ | 1/1 passed | exit 0 |

All 38 items in test_async_comprehensions.py passed, including every compiled kept shape (8,000 dynamic rows), the seven standalone texts and the six syntax checks. The only timeout was in the neighboring token suite. It did not establish a semantic difference.

## Finding F · The compiled program drops the coroutine from the traceback for an invalid turn (older)

`badnext.py` uses an iterator whose next method returns a plain integer. The catch is outside f.

```python
import traceback
class I:
    def __aiter__(self): return self
    def __anext__(self): return 1
async def f():
    [x
     async for x in I()]
try: f().send(None)
except Exception as e:
    print(type(e).__name__,[(t.name,t.lineno) for t in traceback.extract_tb(e.__traceback__)])
```

| Leg | Output |
| --- | --- |
| CPython | TypeError [('<module>', 8), ('f', 6)] |
| eval1 | TypeError [('try_stmt', 1638), ('block', 1494), ('stmt', 1525), ('expr', 2129), ('<module>', 8), ('f', 6), ('__anext__', 841), ('async_turn', 736)] |
| eval2 | TypeError [('<module>', 8), ('f', 7)] |
| compiled | TypeError [('<module>', 8)] |

This separates B's wrong line on eval2 from the missing entry on the compiled leg. Python/ceval.c:3558–3594 converts a failed awaitable check to TypeError. Python/bytecodes.c:1643–1648,6473–6483 follows the ordinary error path and adds the current frame. The method returned successfully, so there is no __anext__ entry. In runtime/src/generator.cpp:934–948 gen_anext constructs a replacement exception and uses reraise_as_is. The generator code did not change in this step. In oldnext.py the same driver runs `async for x in I(): pass` at line 6. CPython and eval2 give TypeError [('<module>', 7), ('f', 6)], the compiled program gives TypeError [('<module>', 7)] and eval1 has the same extra frames as above with module line 7. The compiled parent gives the identical one-entry traceback on oldnext.py (oldnext.priorout). The method-frame issue on eval1 is also described in RL-1506.

## Findings in order of importance

1. **Step · A.** Eval2 and compiled HEAD raise ValueError on an empty captured target. CPython raises UnboundLocalError. Awaiting just the first iterable regresses from a working parent program.
2. **Step · B.** Eval2 and compiled HEAD attribute a failing next operation to the iterable instead of the opening line of the comprehension.
3. **Older · F.** Compiled code loses the coroutine traceback entry on an invalid __anext__ return, also with a plain async for in the parent.
4. **Older · D.** The evaluators expose implementation closure cells. The first also reports distinct identities within one run.
5. **Older · E.** Eval1 retains an acyclic result past completion when an inner reader captures another local.
6. **Older · C.** Evaluator implementation frames appear in extracted tracebacks, including a failed condition on eval1.

## What I did not get to

I did not exhaust the full Cartesian product of the handwritten edge cases. The generated sweep does not take tracebacks or read uninitialized captured targets. I did not rerun the entire focused group together after the one timeout, only the affected node. No hook or direct frame-object behavior was judged, and no network or full repository run was attempted.
