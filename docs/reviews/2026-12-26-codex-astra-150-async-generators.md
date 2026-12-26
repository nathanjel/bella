# A150 review of async generators

Working tree against 776a63bc. Local pin, seed 0, bytecode writes disabled. All scratch including build cache redirected here. No network. First disk check 85G free. The earlier report used f458aaa8. This diff has no call.cpp change.

## Initial checks

* First and second evaluators match the 77 lines from C-3-132. Scanning the cases with the frontend's yield predicate found only stream there and ag in C-3-46. The original source scan was repeated with val/w97/affected.py.
* gen.py writes body.py. Its 30 bodies cross seven endings, 210 rows, 2541 lines. Both evaluators agree byte for byte with seed-zero CPython 3.15.2, exit 0 and no stderr. Each of the 30 bodies gives RuntimeError with identical cause and context of the right class for each stop, as Python/intrinsics.c 141–181 specifies. Falling off and bare return give StopAsyncIteration. See body.ref and early.log.
* mutate.py compares compile with frontend.lower on two unused definitions. SyntaxError on line 3 for both, exact msg equality checked in memory (Python/codegen.c 2273,5473). In delayed(a,b), x = a() + (yield b) followed by await b and raise StopAsyncIteration(x), the result of a() is t2, physical field 4. Removing it from layout.generator fails InvalidLayout (generator stack order). Removing its live index fails InvalidControl (suspended owners). Appending yield-async to the await fails InvalidControl (delegate installation). Removing row zero fails InvalidControl (missing escape). Removing only its uncaught event fails InvalidControl (escaping hidden values and PEP 479). There is one shared escape row, no dedicated StopAsyncIteration catch in the plan. The runtime decides the exception class. See mutate.log. Used the real header preprocessor.

## Finding M. Both evaluator code objects expose new synthetic details

mini_meta.py

```python
async def f():
    yield
c=f().ag_code
print(c.co_nlocals,c.co_flags,c.co_freevars,c.co_cellvars)
```

CPython gives `0 515 () ()`. L1 gives `0 515 ('run',) ('frame',)`. L2 gives `4 531 ('_l2_BE', '_l2_R') ()`. Both HEAD evaluators give `0 515 ('run',) ()`. Compiled output matches CPython exactly. E-02 allows different order of non-parameter locals. These are counts, flags and names. Objects/genobject.c 69–76,975–980,1762–1764 use the generator's own code. Python/compile.c 1429–1441 sets CO_NESTED only for nested definitions. Objects/codeobject.c 528,549,1691–1721 expose the compiled flags and locals, cells and free variables. HEAD pipeline/l1/eval1.py 423–432 used a factory closing over run, also used in HEAD pipeline/l2/eval2.py 281–291. This step adds the frame cell on L1 and switches L2 to its own nested async def (eval2.py 662–688). The old freevar leak predates this change. The new cell, nested flag and local count are changes. This isolates the metadata symptom mentioned for C-3-46 without its unrelated failure.

## Finding I. Indirect athrow and aclose miss the new evaluator stop

indirect.py, each print independent

```python
import warnings
warnings.simplefilter('ignore')
async def g(): yield
print(type(next(map(g().athrow,[KeyError]))).__name__)
print(type(next(map(type(g()).aclose,[g()]))).__name__)
```

CPython and both evaluators print `async_generator_athrow` twice, status 0. Both HEAD evaluators do too. Compiled stops at the first call with status 70 naming async_generator.athrow. Running the second independently (stop.py 17) gives 70 naming async_generator.aclose. Python/bltinmodule.c 1571–1606 calls map's function directly, Objects/genobject.c 1728–1752,2599ff construct these objects. CPython's successful calls are the reason a stop is needed under the requested phase boundary. This is a gap in the new refusal, with inherited host behavior. HEAD pipeline/l1/coroutines.py 114ff had no such guard. This diff checks the immediate callee only, here map and next. Direct bound and unbound calls now stop in both evaluators. See stop.py rows 1,2,14–17 and stop.log.

## Schedules on the evaluators

* drive.py crosses four behaviors on GeneratorExit, seven starting situations, three factories and eight operations. All 672 schedules, 17944 lines, match on both. The state trace includes the frame while executing, the inner iterator, item suspensions, and closure. An unused competitor can be made. Driving it while busy closes that competitor with RuntimeError. The first can still deliver 42. Discarding an active driver leaves the owner busy. Both factories return a self-iterating, self-awaiting async_generator_asend. A wrapped None gives a one-element StopIteration.args. Objects/genobject.c 1706–1723,1770–1805,1912–1938,1974–2100 and 783–800.
* consume.py, 168 schedules, 5441 lines identical on both. Every normal token index is retried with throw or close, including source, outer, body and manager entry/exit. Includes await twice on both drivers and distinct OSError, TypeError and IndexError handler contexts. Python/bytecodes.c 428–434,1643–1650,1676ff,1801–1830,1851–1888,1931–1948 and Objects/genobject.c 260–303. Source yields use Python/codegen.c 3280 and Python/intrinsics.c 214, Objects/genobject.c 2246–2263. The wrap is separate from YIELD_VALUE in this pin.
* drop.py matches on both evaluators, 408 lines. GC disabled between explicit collections. Driver INIT alone warns on death (both factories), RuntimeWarning with the generator as source. The token can outlive the driver if the owner stays alive. The generator is released before the asend argument. See Objects/genobject.c 1945–1971,2094–2100. Unstarted frames do not enter the body, while a break or collection of a suspended generator runs finally. Without hooks a yield or await there produces unraisable RuntimeError and a raise produces KeyError, object NoneType. See Objects/genobject.c 109–163,464–540. D-04, D-07, D-65 reviewed for collection timing, shutdown and sys.exception() in finalisers.

## Shared paths, by file

I read git diff against 776a63bc and used a local git archive of HEAD for before runs (base/). That HEAD already has a single interpreter_finalizing. No repair applied. emit.py ran to_cpp from each tree with layout checking, same filenames and namespaces, untyped. old.emitted and new.emitted compare equal for all 55 SHA-256 digests and lengths, 3,369,376 characters in total. This covers 51 existing units including C-3-127 through 131, generator state, throw and close, async definition, with and for cases, plus four review inputs. It does not imply the entire corpus is identical.

| File | Review of common path |
|---|---|
| pipeline/build.py | Only notes change. ast.walk still finds async comprehensions, including awaits within them. Traversal order can differ. The former yield note was specific to async generators. |
| pipeline/l1/grammar.py | Comment only. |
| pipeline/l1/frontend.py | The old coroutine test and new AsyncFunctionDef test coincide outside async generators. Ordinary Yield stays Yield. Other hunks update pass text and evidence. |
| pipeline/l1/coroutines.py | needs_sites newly triggers on an async generator definition. callee checks exact host async generator methods. The ordinary origin and warning paths remain. See I for indirect calls. |
| pipeline/l1/eval1.py | In the enclosing two-kind guard, a coroutine still selects the body with any(_has_yield(...)). The dead yield is specific to async generators. async_turn drops the exact async generator refusal, leaving class slot lookup unchanged. |
| pipeline/l1/wf.py | Old coroutine boolean becomes a nonempty kind for the two asynchronous scopes. Checks for valued returns are async generator only. Rejects malformed coroutine Yield or YieldFrom earlier. |
| pipeline/l2/eval2.py | Same coroutine suspension predicate and wrapping for nonsuspenders, same dead yield for ordinary generators. New bare return and native host body target the async generator kind. |
| pipeline/l2/wf.py | Same allowed Yield, YieldFrom and Await for valid ordinary generators and coroutines. Errors are split by operation. New return check restricted to async generators. |
| pipeline/l4/control.py | Entry edges, returned event and source suspension change only for async generators. Delegate and class iterator routes intact. |
| pipeline/l4/body.py | New action uses the same operand handoff. Existing action names pass through. |
| pipeline/backend/cpp.py | New yield-async branch only. Existing output checked above. |
| validation/body.py | Removes async generator ban and expects wrap only for this kind's Yield. |
| validation/layout.py | Adds operation and frame kind checks, same yielded operand ownership. |
| validation/control.py | Distinct async terminal and yield routes. _hot_with_exit is a shared change. It checks hidden flag initialization, protected stores, handler fallthrough, both cleanup tests and slot resets before discarding a possible owner on normal continuation. It changes acceptance of plans with sibling loops, not generated executable actions. |
| runtime/include/bella/runtime.hpp | Three bits in place of has_origin. Generator still stores all old slots, handlers and delegate references. AsyncSend holds its own state and argument. Removing closed from AsyncDriver also changes the coroutine wrapper layout. |
| runtime/src/core.cpp | Only AsyncNext takes the new destructor and extra traversal edge. Wrapper still visits its owner, ordinary generators still use gen_die. |
| runtime/src/generator.cpp | New methods target async generators and drivers. gen_anext no longer rejects the exact type. The handled stack fast paths omit zero-length transfers. On entry handling was zeroed on suspension and on exit restore had emptied the vector. gen_uncaught uses rethrow(e) for unchanged propagation (restores the runtime raising pointer), still converts only StopIteration for ordinary generators and coroutines. |
| runtime/src/sizes.cpp | Same own_size formula for generators and coroutines. Wrapper still measures AsyncDriver, whose record changed. |

Test-only diffs in pipeline/tests/test_async_define.py and test_async_for.py remove the yield note and replace the old refusal with a successful iteration. validation/tests/test_async_passes.py adds ordinary and async with variants plus mutations. New files are the case and expected JSON, test_async_generator.py and its eleven templates. None is a compiler path.

## Finding V. Two new folded-exit tests are red before mutation

`PYTHONDONTWRITEBYTECODE=1 .venv/bin/python -m pytest -p no:cacheprovider --basetemp=val/a150/v2 validation/tests/test_async_passes.py` gives 39 passed and 2 failed (v2.log). Both failures are AssertionError at line 318 of the new test_async_generator_folded_exit. Independently, the run including test_suspension.py, test_control_shapes.py and the two SyntaxError tests failed only these two of 55 (validate.log).

Reduced plan producer in fold.py, for either manager spelling

```python
async def delayed(a, b):
    for item in a:
        with item:
            yield item
    for item in a:
        with item:
            yield item
    return
```

This is a compiler-test failure. No runtime difference is asserted. An unused definition like this prints nothing on CPython. Python/codegen.c 5173ff,5293–5298,5394–5395 calls the manager exit and tests its result. CPython prescribes no Bella flag layout. HEAD and current pipeline/l1/frontend.py 2136–2149 store False **before** the test and reset the exit unconditionally in the final else. L2 ends the handler with If at index 17 or 19. The flag store is at index 1. validation/control.py 1093ff requires a final Store and a second conditional in the else. As fold.log shows, control.check accepts the original plan but _hot_with_exit returns None on the intact plan and on both variants mutating the real store. Merely changing the test index would still fail its positive check. HEAD lacks both this helper and the test. The step introduced the inconsistent assumptions. The three independent requested mutations above are unaffected.

## Measurements and repeats so far

* size.sh emits assembly with GCC C++26, BELLA_FLOAT_WORDS=1, on both runtime headers. Generator is 232 bytes in each, also the untracked coroutine record (runtime/src/generator.cpp 614ff). AsyncDriver, used for a coroutine's __await__ wrapper, drops from 32 to 24 bytes. This is a real observable change outside async generators. D-66 permits reporting the runtime's own sizes. The formerly shared closed flag is gone and the new state is confined to AsyncSend. See size.log.
* again.py replays all eleven templates on CPython and both evaluators, including the 720-row sweep (13324 lines). All 33 runs exited 0, with matching stdout and stderr per template. To avoid reporting built-in messages, driver and arguments only show args on StopIteration, finalize and warning show the unraisable type in place of its text. The sweep itself is unchanged. r_default uses the standard RuntimeWarning path. The pin's tracemalloc hint is D-20.
* prior.py ran both evaluator trees directly against the pin. The eleven C-3-12 prefix cases and C-3-130 and 131 all match on both. C-3-13_annotations_at_runtime differs the same way before and after (L1 exits 1, L2 exits 0 with differing output). C-3-46 exits 1 on each evaluator in both trees with changed output, see M. Both evaluators here **pass** w97's 1394-line unwind probe at HEAD and in the working tree, unlike the earlier report. See prior.log. No network CI checks.

## Finding S. Compiled driver slots have the wrong descriptor and bound types

Reduced from surface.py

```python
async def f(): yield 1
d=f().__anext__()
print(type(type(d).__await__).__name__,type(d.__await__).__name__)
try: next(d)
except StopIteration: pass
```

CPython, L1 and L2 print `wrapper_descriptor method-wrapper`. Compiled prints `method_descriptor builtin_function_or_method`. Same discrepancy for __del__, __next__, __iter__. The ordinary send, throw and close method types agree. Objects/genobject.c 2102–2113,2126,2143–2145,2156 install only send, throw, close as methods and fill slots for the other four. Objects/typeobject.c 11720–11723,11739,11750,12562–12597 turn these into wrapper descriptors. Objects/descrobject.c 204ff,868–870,1473ff give the corresponding types. No frame or bytecode access. The new runtime/src/generator.cpp 977–984 uses method() for all of them and the runtime's CPython names table has no async_generator_asend entries to reclassify them. HEAD 840–842 already used method() for __iter__ and __next__. This step adds __await__ and __del__ with this mismatch.

## Refusals

stopcheck.py and stopbin.py invoke stop.py separately for each argument. With no argument, the definition is unused and every leg prints idle, status 0. See stop.log and stops.out. When selected, CPython prints ok then StopIteration except row 1 (ValueError), with exit 0. E-02 permits ag_frame in the host evaluators only.

| Row | Use | L1 and L2 | Compiled |
|---|---|---|---|
| 1, 2 | athrow, aclose | 70 by method | 70 by method |
| 3, 4 | aiter, anext | CPython | 70 by builtin name |
| 5 | sys.set_asyncgen_hooks | CPython | 70 by name |
| 6, 10, 11, 12 | list, set, dict, await in comprehension | 70 async comprehension | same |
| 7, 13 | async iteration or await in generator expression | 70 async generator expression | same |
| 8 | types.coroutine(gen) | CPython at decoration | 70 code.replace (E-02) |
| 9 | ag_frame | CPython | 70 async_generator.ag_frame (E-02) |
| 14, 17 | map calls athrow or aclose | CPython, see I | 70 by method |
| 15, 16 | unbound aclose, athrow | 70 by method | 70 by method |

Row 8 does stop, but the diagnostic names the underlying code.replace instead of types.coroutine. This is the existing E-02 path accepted by HEAD pipeline/tests/test_await_token.py 77–86. tc.py also drives the decorated function. The pin prints start, decorated, park. Both evaluators print start, decorated then stop 70 naming types.coroutine on await. Compiled prints start then stops 70 at code.replace. No changes to that implementation in the diff.

## Compiled results

All builds used BELLA_ORACLE=off, BELLA_CHECK_LAYOUT=on and val/wbuild.py via local wrappers setting the compiled cache location. Disk guards in build.sh, fast.sh and old.sh. The baseline uses HEAD's own pipeline and runtime from base/. The first baseline attempt needed conformance/harness.py in the archive, added from HEAD with simulate and the register before retry. The runtime rebuild for case.py used a fresh cache. Additional runs reused matching compiler content keys, including objects copied into the private caches from build/compiled. The direct programs use the same seed as the evaluators. Compare .ref, .l1, .l2 and .cppout. compiled.py checks both streams.

* C-3-132 (77 lines), original sweep (13324), drive (17944), consume (5441), extra (210), end (2), exitcase (1) all match the pin on every leg, status 0 and no stderr. extra.py exercises reentry, saved send values, nested handlers, a throwing token that suspends again and methods accessing __class__. end.py really leaves a suspended generator to shutdown, printing end then fin. With the module held via sys.unraisablehook the four pending forms in exitcase.py print only end on the pin and all three implementations.
* The 34 drop.py schedules give the same four unraisable KeyError and eight RuntimeError callbacks with object NoneType, and ten RuntimeWarning records with async_generator sources. The compiled trace differs around collection when finally ignores GeneratorExit by yielding or awaiting. Detailed check below.

### Benchmark

bench.sh ran valgrind --tool=callgrind --vgdb=no with a separate output per binary and seed zero. These are whole-process instruction references. All three pairs of generated main units also pass cmp. The output values were 19999900000, done and 1 respectively.

| Probe | HEAD | Step |
|---|---:|---:|
| sum of 200000 ordinary generator values | 131712175 | 121932951 |
| 200000 token awaits | 822653305 | 796979399 |
| print(1) | 28300901 | 28306511 |
| print module_body own Ir, callgrind_annotate --threshold=100 | 228 | 228 |
| print executable, bytes | 45488704 | 45499336 |

The loop used 9,779,224 fewer instructions (7.42%). The print binary grew 10,632 bytes. See bench.log, loop-{a,b}.out, tokens-{a,b}.out and small-{a,b}.out. The report's exact counts do not transfer to this HEAD and these filenames.

### Lifetime follow-up

With gc disabled, drop.py rows (1,0), (1,5), (1,6), (2,0), (2,5), (2,6) release the argument at the explicit collection on CPython, L1 and L2, earlier in the compiled trace. A parked final await also releases its token sooner. In (1,1) the token's end and destruction occur at different points relative to the first and second collections. No missing callback. The injected GeneratorExit carries its traceback back to the suspended frame which still holds the exception. Objects/genobject.c 167–175,226–232 and Python/frame.c 107–127 show how the referenced frame takes ownership before the handled state is cleared.

retained.py tests reachability independently. Save sys.exception() in a global from that finally, then ignore GeneratorExit, once by yielding and once by awaiting. With the exception saved, even an explicit collection leaves the argument alive on all four legs. After clearing the list, CPython and L2 print drop 2 then token end, L1 and compiled reverse these at collection. The synchronous control holds its argument until clear too. With no saved reference the CPython cycle can wait until collection. I classify the observed differences as D-04 timing and ordering of unreachable cycles. No D-65 claim.

The entire compiled body.py trace matches as well (2541 lines). The state, driver and consumer traces check exit statuses, stderr and whole output. No built-in wording difference identified in those class-only comparisons (D-08).

### Confirmation of S and a pre-existing size stop

slots_check.py uses an unreachable yield and exhausts __anext__ before inspecting the driver. This lets HEAD finish the drive. The HEAD binary reports method_descriptor and builtin_function_or_method for __iter__ and __next__, and absent for __await__ and __del__. The current binary reports the same incorrect types for all four. The pin and both evaluators give wrapper_descriptor and method-wrapper for all four.

A separate, inherited gap follows those four reads. The smallest relevant operation is

```python
async def f():
    if False: yield
d=f().__anext__()
try: next(d)
except StopAsyncIteration: pass
print(type(d).__basicsize__)
```

CPython, L1 and L2 give 40. Both binaries stop 70 naming __basicsize__ and __itemsize__ of async_generator_asend. See slots_check.* (the full program prefixes the number with the field name). Objects/genobject.c 1608–1617 and 2115–2121 set tp_basicsize from PyAsyncGenASend. Objects/typeobject.c 1505 exposes it. D-66 permits sys.getsizeof variation but explicitly retains CPython's type sizes. HEAD runtime/src/types.cpp 2392–2398 stops if no entry exists and 4384 supplies the async generator only. This file is unchanged. The later reads in that probe did not run compiled.

### Ordinary code with the two runtimes

shared.py exercises an ordinary generator in a KeyError handler, a coroutine in an IndexError handler, a class iterator, async with, the never-awaited warning and token delegation. The emitted main units pass cmp. Runtime sys.getsizeof, in bytes before first resume, in generator / coroutine / coroutine wrapper order

| Pin | L1 | L2 | HEAD compiled | Current compiled |
|---|---|---|---|---|
| 208 / 280 / 40 | 224 / 288 / 40 | 464 / 1008 / 40 | 336 / 824 / 32 | 336 / 824 / 24 |

All five traces agree after removing only the size line, including one RuntimeWarning and return value 17. The dynamic frame storage in runtime/src/sizes.cpp 121–123 explains why the first two compiled numbers exceed the 232-byte record. The wrapper shrink is the only observed ordinary-code behavior change, covered by D-66. No changed results on the previously implemented suspension protocols in these checks.

## Findings in priority order

1. **V — failing validation tests.** Both new folded-exit tests fail before mutation. The helper's positive shape does not match the integrated frontend. I would resolve this before accepting the step.
2. **S — compiled driver reflection.** __await__ and __del__ expose the wrong types, extending the pre-existing __iter__ and __next__ mismatch. The ordinary driver calls themselves pass the generated schedules.
3. **I — incomplete evaluator refusal.** map reaches athrow and aclose in both evaluators. Direct calls and compiled indirect calls stop correctly.
4. **M — evaluator metadata.** New implementation names and extra locals, cells and flags are observable through ag_code. Compiled output is correct on the reduced program.
5. **Inherited only.** Driver type size stops by name at HEAD and here. The types.coroutine diagnostic names code.replace, as already accepted by the existing test.

## Limits

This is a focused review. I did not run full CI, all conformance programs, the target builds, all lint gates, the unrelated stop suite or the earlier 216203-line token sweep. The supplied case was compiled untyped in this review. The eleven templates ran on both evaluators, with the original 720-row sweep also compiled. I did not build each of the other templates separately. Generated rows exercise the positions and schedules described above, not every syntactically possible combination, specialization or reentrant finaliser. No hook-enabled execution beyond the explicit stop test. No network, commits, index updates or tracked edits.
