# Review of c79a3b78

CPython 3.15.2 is the reference. I used the local checkout and local C sources, offline. Paths below are relative to the checkout or to this directory. The baseline is the requested archive of HEAD~1.

I found no new compiled mismatch. The ordinary genexpr's eval2 argument count does change, towards CPython. The remaining discrepancies have ordinary controls on the parent revision. See A–E and the ranking at the end.

## Audit of the changed tests

I ran `audit.py` from the HEAD copy. Each of async, later, inner, two, filter, element and iterable printed 630 distinct row markers under CPython. Outer printed 105. That is 4,515 distinct executions across the eight shapes. The missing five placements of outer fail at compile time. The 525 they stand for are 5 × 5 sources × 7 operations × 3 endings, **five** checks of syntax, no executions. This confirms the distinction in w116. No other kept test is part of that count.

* `test_async_define.py` removed the valid generator row from the refusal table. Its old stop belonged to Bella. Both replacements, eager set await and eager dict value await, expect the step's exit 70 and refusal on line 8. Replaying the exact template in CPython gave created, entered False, done, created, entered True and then NameError for each replacement (manager is annotated but unbound). The removed row ended with done. See changed.log.
* `test_await_token.py` s_ge (await in the element) and s_ag (async for) both use CPython's output on run. Independently got entered, done, end on three lines for each and just end without run. The absence of a P2+ build note is Bella's contract. Neither expression is driven.
* `validation/tests/test_async_passes.py` adds one internal plan test, no CPython output expectation. One acquisition in the caller, a private live iterator through both transfers, async yield, exit edge, one public argument and frame names are assertions about the implementation. CPython does acquisition in the helper prologue before returning the object (Python/codegen.c 5025–5052). The test labelled synchronous yield actually removes an action. I used the same plan, checked it intact, then separately changed yield-async to yield and the frame names from ('.0', 'x') to ('it', 'x'). Both reached validation.unit.check and raised InvalidUnit. The validator checks emitter records before the printer produces C++.

## Reference rules

Python/symtable.c 3112–3159 visits the first iterable in the parent and creates a scope with one implicit argument. The first async clause sets ste_coroutine there, later clauses do so at 3084–3095 and await does so at 2594–2613. Lines 3159–3175 propagate async only from eager comprehensions. Thus even a synchronous function can return an async genexpr. Await in just the first iterable suspends the enclosing coroutine and leaves the genexpr synchronous. A nested genexpr likewise passes only the evaluation of its first iterable to its parent. The eager-comprehension and await placement errors are in this symbol table pass. Lines 2573–2592 and 3241–3250 reject yield in the new scope. Lines 2408–2476 choose the walrus binding or reject a class/conflict. Python/codegen.c 4708–4745 acquires an inner async iterator on entry, then protects the turn. Objects/genobject.c 1660–1666, 1792–1804, 1910–1938, 1974–2008 and 2301–2406 cover repr, await/running, wrapped items, competing sends and throw/close.

I used local copies under this directory to confine even temporary files and build caches, with the original slot locks and a copy of the prebuilt runtime. Untyped builds use BELLA_ORACLE=off. The reference runs use seed zero and -P -s. The checks compare stdout in full and check stderr independently. Before submitting builds I checked free space with df -h . (disk.log). I removed my binaries and private build caches. D-04 covers cycles, D-07 shutdown, D-06 and D-28 reports, D-08 built-in wording. E-02 allows the requested code names and counts, leaves nonparameter order open and excludes frame inspection.

## Reduced differences

### A. Failed synchronous acquisition keeps the source in eval1 (older path)

`failed.py` needs no actual suspension. The element never runs.

```python
class D:
    def __del__(self): print("released")
try:
    (await x for x in D())
except TypeError:
    print("caught")
```

CPython, eval2 and compiled print released, caught in that order. Eval1 prints caught, released. This is acyclic cleanup inside the program. The new async-first factory has a finally deleting its arguments. The pre-existing `_genexpr` invoked when the first clause is synchronous retains iterable on its failure traceback. Removing await gives the ordinary control in failedold.py. This also printed caught then released under eval1 at fe3b8293 and released then caught under eval2. Python/codegen.c 5034–5052 emits GET_ITER before RETURN_GENERATOR, Python/bytecodes.c 3736–3741 consumes the iterable and propagates the error, and Python/frame.c 93–103 and 126 clear the incomplete frame's remaining references.

### B. Eval1 reports a synthetic file (older path exposed by this step)

First two lines of names.py, also checked by comparing the filename to __file__ in filename.py.

```python
g=(await x for x in ())
print(g.ag_code.co_filename.endswith(".py"))
```

CPython True, eval1 False, eval2 True, compiled True. The file is the literal `<generator>` used by eval1.run_genexpr at line 1619. The step sets the first line and retains the older compile filename. The ordinary control in oldname.py also gives False on eval1 and True on eval2 on both trees. Both evaluators at the parent refuse the async form by name on line 1. Python/compile.c 128 and 1513–1524 pass the input filename to assembly, Python/assemble.c 625 and Objects/codeobject.c 522 store it. E-02 includes this field.

### C. Ordinary genexpr metadata (older, partly corrected)

```python
g=(i for i in [3])
print(g.gi_code.co_argcount, g.gi_code.co_varnames, next(g))
```

CPython and compiled print `1 ('.0', 'i') 3`. Eval1 prints `1 ('frame',) 3` on both revisions. Eval2 **changes** from `2 ('i',) 3` to `1 ('i',) 3`. Python/symtable.c 2849–2860 and 3143–3147 bind .0, Python/codegen.c 5025–5032 sets one argument. E-02 promises the leading parameter. The new code_objects.read special case applies to every attached genexpr body. Eval2's _check_slots only prepends .0 for async genexprs. Neither missing name is new. The requested async reads in detail.py have the right .0 and count on both evaluators.

### D. Unstarted ordinary iterator order (older)

Minimal control in cold.py, also the first row of ordlife.py.

```python
class D:
    def __init__(self,x): self.x=x
    def __del__(self): print(self.x)
class Source(D):
    def __iter__(self): return I("it")
class I(D):
    def __next__(self): raise StopIteration
g=(x for x in Source("src"))
del g
print("end")
```

CPython, eval2 and compiled print it, src, end. Eval1 prints src, it, end. The ordlife.py results are identical across revisions, including the matching close and exhaustion rows. Python/codegen.c 5034–5052 puts the iterator above the source local. Objects/genobject.c 167–182 and 206–232 clear the frame, Python/frame.c 93–103 works from the top down. These objects form no cycle. The new async prologue avoids this error on the async rows tested.

### E. Capturing a local in an unstarted expression returned from a coroutine (older)

`leak.py` reduces the early release check to one list read.

```python
seen=[]
class S:
    def __iter__(self): return iter(())
    def __del__(self): seen.append(1)
async def f():
    n=1
    g=(n + await x for x in S())
    return g
try:
    f().send(None)
except StopIteration:
    pass
print(seen)
```

CPython, eval2 and compiled print [1]. Eval1 prints []. In leak2.py the caller saves the result, prints seen, deletes the result and prints again. That gives [], [1] versus [], []. Nothing in the application refers back to g from the one captured integer. D-04 allows timing changes for cycles in the program. Here eval1 itself keeps a scope with a binding to the genexpr. Interpreter.call 1701–1706 discards the parent only without free variables. Python/ceval.c 2001–2012 clears the returning coroutine frame, Python/frame.c 93–103 releases its locals and Objects/genobject.c 167–175, 206–232 clears the discarded generator. Both controls with await removed (leakold, leak2old) already diverge the same way on fe3b8293. In retain.py the corresponding plain function releases on time, and the async generator parent also has the delay.

The async expressions in A, B and E were previously outside the supported path. I classify the underlying defects as older because each is independently reproducible with an ordinary expression in fe3b8293. The step exposes them to new programs.

## Ordinary paths through the diff

The five pairs from ordinary.py used the same filenames and namespace with build.to_cpp on fe3b8293 and c79a3b78. cmp found no different byte. The emitted sizes were 4,798 for sumgen (range and sum), 5,538 for meta (gi_code and next), 7,456 for wal (filter, closure and walrus), 4,824 for multi (dict, set and inner singleton), 6,981 for mix (genexpr inside list comprehension). These compare emitted C++ only. C above is why I would not claim the evaluators are wholly unchanged.

* In frontend._With.visit_AsyncFor the existing transformation is now async_loop with acquired=False. Ordinary for never takes this handler. In _Comprehensions.comprehension a false async_comprehension still bypasses the stop. Only an async clause in a genexpr calls async_loop. The normal inner singleton and loop code, FunctionDef, genexpr intrinsic and eager iter call remain. The desugar_listcomp pass record changes evidence and wording only.
* In eval1.make_function the former flag loop is verbatim in suspension_flags. Interpreter.call still computes the same resolved fast slots for ordinary genexprs. Only async helpers can detach the parent there. run_genexpr still uses the one-argument sync entry with a noncoroutine plan. Interpreter.expr only adds a new intrinsic name. Interpreter.load now pops synthetic _loopit temporaries too. That name is shared, so this deserves testing. The sync path already has a move on use via _take_iterator, which checks that the temporary is still present. ordlife.py exercises never-started, close and exhaustion at both revisions. Generated names are reserved by frontend._tmp.
* Lower._Code.call special-cases only the new intrinsic. The to_l2 changes outside it concern obligations and evidence. Build._async_notes drops GeneratorExp from the unsupported set. A sync one already failed its async predicate. Both still walk child nodes.
* Eval2._Translator.function reserves the same pair of instructions. The old _genexpr_stack moved to code_objects.genexpr_stack with the same bytes and only a changed failure label. _check_slots invokes it for both kinds, with new public names only for async. _Translator.op and code_objects.read change observable ordinary argcount as measured in C. The other Body fields are untouched.

## Coverage and checks

* syntax.py compiles 15 forms × 10 placements under CPython first. 49 errors agree in exact type, msg, line and offset across lower, to_l2(lower(...)) and build.to_cpp. syntax.log keeps the locations without the messages. Both evaluator runners enter the same lower before their paths split. Comparing exceptions there preserves the offsets their CLI summaries omit. Of 101 accepted forms, 95 go into matrix.py (including uncalled def and async def). The six live eager cases are kept out of this success batch. This covers module, def, coroutine, class, lambda, default, decorator, async generator function, invalid yield and walrus rebinding, first/later/mixed clauses, all four await placements and nesting.
* detail.py adds the code and object reads, repr prefix and suffix booleans, class and nested class lookup, a captured loop cell, shadowing, late values, walrus and nested async objects. In the operand trace, mark 1 precedes acquisition and mark 2 follows it. A missing method or return lacking __anext__ raises TypeError before mark 2. A raising method propagates LookupError then. The sync path prints marks 3, 4, iter, 5 before driving. The enclosing coroutine suspends on outer before reporting a generator. An inner genexpr with await only in its first iterable is synchronous inside an asynchronous outer one. A nested await element does the reverse when the outer has no suspension. extra.py adds a suspended assignment target, unreachable await, __class__, nested eager synchronous comprehensions and nonlocal writes.
* drive.py tests athrow cold and at an item (both propagate ValueError), asend before first yield (TypeError for 3) and after it (33 is ignored and item 2 arrives), double close, defaults and exhaustion. With an active turn, filter or element, ag_running is true and ag_await is the token's generator. Concurrent athrow, aclose and next each give RuntimeError. Throwing IndexError into the active driver reaches the delegate. StopIteration and StopAsyncIteration raised directly in either the element or test both become RuntimeError with original cause and context (Python/intrinsics.c 147–176). special.py adds bad and raising turns, unpacking and a target setter raising StopAsyncIteration outside END_ASYNC_FOR (Python/bytecodes.c 1931–1947).
* life.py gives 20 traces of never driving, cold close, dropping after one, closing after one and exhausting across async, sync, nested and captured sources. No warning. On the first async shape an unstarted drop releases iterator then source. After one, the discarded element dies before the one marker, then deletion releases iterator, item 1, source. The last exhaustion turn releases iterator, item 2, source. See life.ref for all turns.
* generate.py builds sweep.py with 6 clause shapes × 4 placements (ordinary factory, suspending coroutine, nested class, lambda) × 5 sources (dual cursor, split iterator, async genexpr, sync genexpr, list) × 6 drives (loop, default, non-None send, throw, break/resume, cold close) × 5 endings (normal, source KeyError, token ValueError, StopIteration, StopAsyncIteration). One batch per leg. All 3,600 row markers are distinct, 2,520 objects reach the consumer, 7,320 token suspensions. A source may reject acquisition or a drive may end before a selected ending. The traces include these paths. Both evaluators and the compiled program match all 37,476 reference lines with empty stderr.


## Eager boundary

I ran eager.py in a new process per argument per leg, using one binary. CPython finishes all nine. Both evaluators and compiled exit 70 with `bella: refused: async comprehension (line N) is [P2+]` for list/set/dict async for at 18/19/20, list/set/dict await at 21/22/23, and the awaited filter at 24. They print only the entry marker before stopping. The same stop at 27 occurs when driving the genexpr containing an eager async list, **after** it reports async_generator. The control on line 25 awaits only in the first iterable. All four runs print enter 7, pause, [3], end and exit 0. No eager stop applies there.

## Whole traces

| Program | Reference lines | eval1 | eval2 | compiled |
| --- | ---: | --- | --- | --- |
| matrix | 473 | same | same | same |
| detail | 302 | same | same | same |
| drive | 215 | same | same | same |
| special | 16 | same | same | same |
| life | 328 | same | same | same |
| sweep | 37,476 | same | same | same |

These rows exited zero with empty stderr. The broader probes are deliberately separated from this table. In extra.py the only difference is the test of co_filename equality with __file__. CPython and eval2 True, eval1 and compiled False. For compiled this is an artifact of wbuild.py passing p.name to build while main_file defaults to the full program path (pipeline/build.py 1102–1106). The emitted code record contains extra.py. The path-independent check in B separates this from eval1's synthetic filename. acquire.py agrees on all the async acquisition rows, with only A on the ordinary control. reportline.py prints just the two module sites on all legs after filtering traceback summaries to the program. No built-in wording was used as evidence. I did not count the known indirect evaluator routes, replaced bare built-ins or descriptor AttributeError subclass behavior as findings.

## Callgrind and conformance

perf.sh built sumgen.py on the two trees with the same program path and name. The kept main units match to_cpp and each other. Both executables had the same SHA-256 digest. Under `valgrind --tool=callgrind --vgdb=no` with a common executable name and clean environment, `print(sum(i for i in range(200000)))` gave 19999900000 every time.

| Ir | fe3b8293 | c79a3b78 |
| --- | ---: | ---: |
| Whole process | 120,135,226 | 120,145,462 |
| Genexpr resume, exclusive | 31,600,168 | 31,600,168 |
| Genexpr factory, exclusive | 79 | 79 |
| Module body, exclusive | 479 | 479 |
| Whole process, repeat 1 | 120,136,345 | 120,147,714 |
| Whole process, repeat 2 | 120,144,608 | 120,141,940 |

The last four runs used before, HEAD, HEAD, before. The whole-process delta changes sign with byte-identical binaries. The first pair's differing counts include allocator and libc routines. I see no evidence of extra work in the generated genexpr. Case C-3-134 matched reference output on both evaluators with empty stderr, and `val/wcase.py C-3-134_` passed 1/1 compiled.

## Neighbour tests

I ran val/wtest.py with the seven requested pipeline test paths (test_async_genexpr, test_async_define, test_await_token, test_async_generator, test_async_for, test_l1_forms and test_frontend_eval1). 84 passed, one timed out. The timeout was test_await_token.py::test_review_a138[sweep] on eval1, an unchanged neighbour. All 18 tests in test_async_genexpr passed. For the timeout I reused the exact pytest input as a138.py with no subprocess deadline. CPython, eval1 and eval2 each exited zero with 21,087 markers, 216,203 identical output lines and empty stderr. Eval1 took 328 seconds elapsed, 88 seconds user CPU, against the test's 300-second limit. Eval2 took 33 seconds elapsed.

The compiled replay of the same A138 text also matched all 216,203 lines and had no stderr. The isolated retry with `val/wtest.py 'pipeline/tests/test_await_token.py::test_review_a138[sweep]'` passed with its original timeout. Thus all 85 have passed across two invocations. The initial combined run did have that timeout.

`val/wtest.py validation/tests` passed all 242 tests, exit zero. The count excludes test_pass_evidence.py, included separately in the worker's larger run.

## Findings in order of importance

1. **Older, E.** Eval1 can keep an acyclic source alive after the last user reference to a genexpr is gone when it captures a local of a coroutine. This can delay resource release past the caller's next statement.
2. **Older, A.** Eval1 releases a temporary source too late when synchronous acquisition fails. The TypeError handler sees the wrong state.
3. **Older, B.** Eval1 exposes a synthetic source filename on ag_code.
4. **Older, D.** Eval1 reverses source and iterator release for an unstarted ordinary genexpr. The tested async cases have the right order.
5. **Older, C.** Both evaluators omit .0 from ordinary gi_code.co_varnames. **Step change** — eval2 corrects ordinary co_argcount from two to one. That change is an improvement, with no change in the five emitted units.

I found no new defect unique to this step in the tested rows.

## What I did not get to

No requested group was skipped. The syntax comparisons use the exceptions at the compiler entry points, since the command-line summaries omit offsets. I did not compare built-in runtime message wording, exercise the excluded hooks or compiled frames, or rerun the worker's wider corpus, targets or CI. The emitter mutations cover the records consumed by the printer. They give no assurance about arbitrary edits to printed C++.
