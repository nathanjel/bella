# A180 | Review of 77d11de6 against e5d6ffff

Read CLAUDE.md first. Offline review, no nightly lookup. Reference is the worktree’s CPython 3.15.2, local GCC 16.2.1, non-image measurements. Initial disk check showed 82 GiB available. All work stayed under val/a180. Temporary archives and build caches were removed after verification.

**Verdict.** I found one observable change, covered by D-04. With that qualification I would accept this step. The internal item path saves one throw per item, and the proxy also saves a rethrow. Across 13,915 generated rows I found no change to the Python protocol. The new tests cover behaviour only. The cost claim needs the separate measurement below.

## A180-1 | Cycle collection moves, including callback output

**Introduced here. Low severity, registered under D-04.** The literal claim that nothing observable changes is too broad. This is permitted under Bella's stated equivalence. There is no indication of lost finalisation. An explicit collection makes the outputs agree.

Reproduction in [collection.py](collection.py). Disable GC, set the first threshold to 100 and collect. Create a self-cycle with a `__del__` and weak callback. Enable GC, then keep 5,000 freshly yielded empty lists in a comprehension with await anext(g, None). Disable GC again and inspect the weak reference and event sequence before and after explicit collection. All three legs produced identical results to their own first run in three additional repetitions.

| Leg | After comprehension | After explicit collect |
|---|---|---|
| CPython | `5000 True ['weak', 'del']` | `True ['weak', 'del']` |
| HEAD~1 | `5000 True ['weak', 'del']` | `True ['weak', 'del']` |
| HEAD | `5000 False []` | `True ['weak', 'del']` |

The isolated count experiment at the start of [edge.py](edge.py) also repeated three times. For two runs of `[await anext(g, 9) for _ in range(50)]`, the increases in gc.get_count()[0] are 55,55 on CPython, 56,55 on HEAD~1 and 6,5 on HEAD. The neighbouring `[x async for x in g]` gives 56,56 on each leg. HEAD~1 already differed in the first proxy count. HEAD reduces both by exactly 50. The 157 remaining lines of edge.py agree across all legs.

Why this happens follows from runtime/include/bella/object.hpp:325–385,450 and runtime/src/gc.cpp:117–120. A decref that leaves a tracked object alive can put it in Bella's candidate buffer. The old stop held the payload as an argument and value, then released those references while the list was still alive. At 560 and 1072–73 the new code moves the sole item reference through to the consumer instead. In edge.py the proxy comprehension can move the list straight into the result. The async-for comprehension also binds a loop variable, so releasing that binding can still buffer the list. The candidate threshold can therefore be crossed later. D-04 assigns the runtime its own counts and timing for cycles. I would qualify the claim and keep this probe for explaining the boundary. Recreating the discarded stop just to match collection timing would undo the optimization.

A smaller observation of the same effect is [roots.py](roots.py). Immediately after gc.collect() in the producer and a single yield of a fresh list, the consumer prints the count and payload. CPython prints `3 []`, HEAD~1 `7 []`, HEAD `6 []`. The one-count fall is new. Neither count is required to match CPython. These numbers describe these runs only.

## Source review

I read the commit stat and both parts of the diff. The only production file is runtime/src/generator.cpp. Numbers below refer to HEAD. I compared against the local 3.15.2 Objects/genobject.c, Objects/iterobject.c, Objects/abstract.c, Python/ceval.c and Python/bytecodes.c.

* 451–477. The old coroutine checks moved into coro_send_ex. The public wrapper still calls coro_send, which translates a return to a stop. A native coroutine delegated to directly was already on send_ex. A coroutine_wrapper returned by a user's `__await__`, iterated by yield from or created inside a default proxy can now finish via the flag. The wrapper itself has no `__await__`. As in coro_wrapper_iternext/send and gen_iternext/gen_set_stop_iteration, a plain return of None gives empty stop args to a manual driver, unlike an async yield. Reuse still raises RuntimeError. The public wrapper's arity check still goes through coroutine.send.
* 537–584. The old repeated running store on first send had no intervening call. Init checks for a competing drive, closes the loser, substitutes the saved argument for None, sets Iter and running. Subsequent sends set running, subsequent throws do not reassert it. An inner await token leaves the drive open. A wrapped item clears running and closes the driver before success escapes. Frame return still raises StopAsyncIteration. That or GeneratorExit marks async_closed, and all Python errors reset running and close the driver. This follows async_gen_asend_send/throw and async_gen_unwrap_value (1912–2064). Only SEND takes the item directly. Hand send/next/throw still construct a stop with one argument, including None, a whole tuple or a StopIteration instance. The latter is data. Raising a stop in the body instead reaches gen_uncaught, with the original as cause.
* 586–696. A send to an already finished frame closes the throw driver, with empty completion. A closed driver fails first. Initial send checks running, async_closed and non-None input. Closing marks async_closed before injection. Throw can replace the injection. In async_gen_athrow_send (2301–2422) a resumed non-closing send returns directly through unwrap_value. Bella's finish predicate preserves that unusual Iter state even on a stop. Initial, closing and throw paths finish the driver on termination. An illegal item on close is released before clearing running on send, after clearing on throw, as in the two C paths. Both still raise RuntimeError. Successful close converts GeneratorExit/StopAsyncIteration to empty completion. The public path uses set_stop_iteration(None()), which builds a zero-argument stop. The helper is safe with a null pointer because that function never returns. Close and initial throw can still incur the cost of the injected exception itself.
* 903–907, 947–952. The exact async generator still calls anext_slot including first_method and the allocation boundary. The three self-awaiting final kinds skip identity binding. User slots still go through descriptor binding and validation. Compare _PyEval_GetANext and GET_ANEXT. GET_AWAITABLE's already-awaited check remains specific to native coroutines.
* 997–1044. driver_step is internal. It selects asend, athrow or coroutine wrapper by kind. The fourth case is the default proxy. Like anextawaitable_getiter, it converts afresh on each step, outside its own catch. A native coroutine gets a fresh wrapper. Each proxy unpacks one tuple layer on send. Unset represents next, and is distinct from an explicit None inside a singleton tuple. Only a single argument takes the recursive driver or generator shortcut. Other arities still check the bound method. User code still runs iternext or send. A temporary is released before examining the error. Only StopAsyncIteration from the step selects this default. A conversion error may still reach an enclosing proxy. The public proxy in anext.cpp retains exception transport, including a one-argument stop for the default. Native iterator exhaustion without an exception gives None internally.
* 1048–1089. Compiled await, the implicit await in async for, list/set/dict comprehensions, async generator expressions and a marked generator's yield from can all reach this SEND. A false flag forwards the suspension token and keeps the receiver. A true flag releases the sent reference, installs the owned value, then pops the delegate. The old catch got the stop value after unwinding the local sent reference. No new Python call separates those state writes. The executing frame hides the delegate from ag_await, cr_await and gi_yieldfrom. The suspended frame exposes it. Compare PyIter_Send, _SEND and END_SEND. Real Python stops still reach the catch, other errors pop and propagate, and END_ASYNC_FOR handles only StopAsyncIteration. Outer throw and close use gen_throw_impl/close_iter, public methods and gen_raise_pending (CLEANUP_THROW). A driver's own close still swallows the prescribed stops and GeneratorExit and rejects an await token. No signal poll was moved in this diff.

## Experiment log

I used git archive of both revisions with the requested paths plus docs and targets. Only the new test files and generator.cpp differ in the source inputs. In each copy val/slots.py points BASE at the original shared lock directory for read-only locking. TMPDIR and caches are private, bytecode writes disabled. The wrappers are copied from this worktree. I seeded both with the worktree's same keyed object and prelude caches, omitting generator objects, and used BELLA_ORACLE=off for probes. See setup.sh, env.sh and logs. The syntax-only check passed.

sweep.py generated 8,349 CPython rows, 170,291 lines, empty stderr. Eleven drivers/adapters by eleven callers by three depths. Depth counts the original awaitable and zero to two surrounding anext proxies. Nine endings run both immediately and after a pause. The value rows also run injection, GeneratorExit, close and singleton/multiple tuple sends. Hand throw/close start directly, so some combinations terminate before reaching the chosen producer ending. A close that yields is a rejection test. Each row prints state at reached checkpoints, exception classes, traceback names and lines, causes, stop data, and payload finalisers and weak callback order where a payload is made. The code maps the stop marker and payload to stable labels.

## Test strength

test_async_item_path.py compares the complete (exit status, stdout, stderr) to a fresh CPython run. It requires the reference to succeed with empty stderr, checks 801 + 9 row headers in the two sweep partitions, and turns only six exact method-name differences in the latter into an xfail. The fixture prints built-in diagnostics there, which I did not repeat in my probes. D-08 exempts generated wording, never the stop payload. The other four programs check weak references and destruction, handled/raising SIGUSR1 between items, exception chains and traceback lines, nested proxies with argument forwarding, conversion and temporary release. The suite has no cost, allocation, instruction, throw-count or source assertion. I copied the new tests into the parent archive after the original source comparison and ran them there. Result on both sides was five passes and the same xfail. The reproducer for this older, low-severity wording difference is the wrapper_arity partition in pipeline/tests/async_item_path/sweep.txt expanded by the test. On a two-item tuple sent to the proxy, CPython identifies coroutine_wrapper.send, both runtimes identify coroutine.send, and all report TypeError. The six affected callers are await, loop, list, delegate, next and send. The test would still pass if the speedup disappeared.

## Additional checks

The first version of sweep.py (first/) tried to read tb_frame directly. That run stopped at the E-02 frame exclusion. The retained script uses traceback.extract_tb and regenerated the reference with the same row and line counts. An initial binary comparison of the 124 member inputs to each runtime archive found all 123 common objects byte-identical. Only generator-cb272b62a44c796c.o became generator-c93a4e3e82fd17ea.o (initial-verify.log).

edge.py's ten cases re-enter the executing coroutine and attempt a competing asend from the destruction of sent arguments, unused defaults, returned items and rejected yields. They install a signal handler that reads state and can raise, plus weak callbacks. All those lines match the reference at HEAD. The five native type subclass attempts give TypeError. The separate gc.get_count rows differ. collection.py tests whether that reaches a cyclic finaliser. In the HEAD run the cycle survived the item loop and was collected by gc.collect(). CPython ran the callback and finaliser by the end of the loop. D-04 explicitly covers collection timing and the runtime's own counters.

## Differential result

sweep.py ran to completion with 8,349 rows on all three legs, zero stderr, all 170,291 lines identical. Both comparisons in sweep.compare say `different 0`. There were 623 payload finalisers and 623 weak callbacks on each leg. No outstanding weak referent was observed in the row-end checks. The hand drive of a None item prints a stop value of None with one None in the args tuple. Reuse then gives RuntimeError. The resumed athrow rows also check the C implementation's unusual continued Iter state. This sweep normalises payload identity to a marker, and omits built-in wording. See sweep.{py,before,head}.out for every row including the frames and line numbers.

I generated a second program, layers.py, with more.py. It replaces the surrounding default proxies with coroutine wrappers whose coroutines await the previous layer, observing entry and finally. All 5,566 additional rows at depths two and three matched on all legs, 125,488 lines, empty stderr, 404 payload destructors and 404 callbacks per leg. The retained .out files include every row. Both matrices cover all 11 underlying kinds. The nesting variants used the same endings and actions. Some injected operations end before entering a deeper layer.

I checked docs/deviations.toml, including D-04 (cycles and counters), D-06 (traceback source text), D-07 (exit order), D-08 (generated diagnostic prose), D-17 (depth), D-25 (signal look points), D-40 (comprehension locals), D-65 (sys.exception in some cleanup paths) and D-67 (yielding lambda). None excuses a changed stop payload, driver state or a changed traceback entry in these rows. There is no set-order comparison with multiple distinct elements. The signal probes deliver SIGUSR1 explicitly, so they do not prove equivalence at every possible asynchronous delivery time.

## Performance

I measured fresh builds of the six loop inputs from val/w123 and my plain generator loop, plus the unchanged cli_easy_slugs driver. I verified the pairing two ways. After bringing the same tests into the parent copy, verify.py compared the source trees, emitted program text and library members (verify.log). Only generator.cpp differed in the runtime and only its object differed in the 124 members. Then same.sh used the HEAD compiler and HEAD sources for a second baseline build, replacing only generator.cpp in pipeline.build.SOURCES. All nine executables, including controls.py, compared byte for byte equal to the measured baseline executables (same.log). All HEAD and paired main C++ units compared equal too. The binaries therefore represent a single set of code inputs varied only in generator.cpp.

Callgrind Ir, seed 0, N = 20,000, 2N = 40,000. For slugs the inputs repeat the eight-line fixture 100 and 200 times and N = 800 lines. Each entry is (Ir(2N) − Ir(N)) / N. Counts are incoming calls to `__cxa_throw` and `__cxa_rethrow`, given as N/2N. The small fixed counts include setup, the manual drive of the outer coroutine and any loop termination. Each loop's arithmetic result was checked. The target outputs matched CPython at both sizes and on the official input. The official CPython output matched the recording.

| Workload | Parent Ir/item | HEAD Ir/item | Parent throws | HEAD throws | Parent rethrows | HEAD rethrows |
|---|---:|---:|---:|---:|---:|---:|
| async for | 51996.08 | 1269.63 | 20011/40011 | 11/11 | 10/10 | 10/10 |
| await g.asend(None) | 52906.13 | 2304.66 | 20010/40010 | 10/10 | 8/8 | 8/8 |
| await anext(g) | 52389.81 | 1651.20 | 20010/40010 | 10/10 | 8/8 | 8/8 |
| await anext(g, None) | 104832.89 | 2112.38 | 20010/40010 | 10/10 | 20008/40008 | 8/8 |
| await coro(i) | 1869.06 | 1860.50 | 9/9 | 9/9 | 8/8 | 8/8 |
| async list then sum | 52017.55 | 1294.65 | 20011/40011 | 11/11 | 10/10 | 10/10 |
| plain generator | 445.16 | 445.32 | 8/8 | 8/8 | 8/8 | 8/8 |
| cli_easy_slugs per line | 111604.63 | 111206.18 | 50/50 | 50/50 | 28/28 | 28/28 |

On the official target input, whole-process Ir was 103,558,738 before and 103,528,497 after (−0.029%), 50 throws and 28 rethrows on both sides. The plain loop moved +0.036%, the scaled target −0.36%. I see no material movement in the controls. Plain coroutine delegation was already cheap. The throw slopes and the reported ~97.56% reduction for async for reproduce. My asend rate was 2.5% below the reported 2363.89 at these sizes. Repeating HEAD asend at the author's sizes gave 291,207,875 and 531,366,605 Ir, or 2401.59 per item, 1.6% above. I reproduce the scale of that result, with some variability. The other five HEAD rates are within 0.1% of the account. These are instructions, with no claim about elapsed time.

### What can still throw

I also measured [controls.py](controls.py) at 100 and 200 operations. The table gives the change in call counts divided by 100. Its loops include all operations listed. The manual send and close loops differ only in how they obtain the first item.

| Operation per iteration | Parent throws | HEAD throws | Rethrows on both |
|---|---:|---:|---:|
| await aclose on a finished frame | 1 | 0 | 0 |
| await a custom wrapper around an immediate coroutine | 1 | 0 | 0 |
| await anext on a finished generator with default None | 2 | 1 | 1 |
| await first item, athrow caught to yield, then exhausted default | 5 | 2 | 1 |
| await first item then aclose | 5 | 3 | 2 |
| hand-send first item then await aclose | 5 | 4 | 2 |

The saved throw is the one transporting successful completion. In particular, the fallback branch still catches a real StopAsyncIteration and an open aclose still injects GeneratorExit. A hand call still pays for the public stop. The distinction matters for interpreting “no longer cost a C++ throw”. I found no construction of the transport StopIteration on the successful internal flag branches. User code may still raise one. All 24 control outputs matched CPython. [results.txt](results.txt) gives the measured totals in order of case, build, Ir(N), Ir(2N), Ir/item, throws at the two sizes and rethrows at the two sizes. The two fixed-size target rows give Ir, throws and rethrows. counts.py and fast.py independently parsed the profiles. Raw profiles are under prof/.

## Runs and checks

All paths below are relative to the worktree or to val/a180. The scripts use the absolute path of the worktree's .venv/bin/python from within each private source copy. I checked disk space before launching builds, always above 60 GiB. No tracked edits, commits, worktree operations or network requests.

* `git show --stat HEAD` and `git diff HEAD~1` split by production and test paths. Seven files, 531 insertions, 14 deletions. The only changed runtime source passed `g++ -std=c++23 -fsyntax-only -Iruntime/include -Iruntime/vendor/mimalloc/include runtime/src/generator.cpp`, exit 0.
* `PYTHONHASHSEED=0 .venv/bin/python -P -s PROGRAM.py`, `BELLA_ORACLE=off .venv/bin/python val/wbuild.py TAG PROGRAM.py`, then the executable with the same seed. run.sh for sweep, layers, edge and collection, checkcontrols.sh for roots and the supplemental costs. Both matrix comparisons give `different 0` against CPython and `different 0` across the builds. The separate GC differences are listed above. The initial E-02 stop was exit 70 and superseded by the successful rerun.
* setup.sh, profile.sh, target.sh, scale.sh, checkcontrols.sh, same.sh and verify.py. Callgrind with `--tool=callgrind --vgdb=no`. All 28 main sums, six target outputs and 24 supplementary outputs checked, plus two longer HEAD asend sums. I retained the sources, emitted main units, logs, raw counts and outputs. I removed my executables and private build caches.
* `.venv/bin/python val/wtest.py pipeline/tests/test_{async_item_path,async_generator,async_generator_close,aiter_anext,async_generator_hooks,async_comprehensions,async_genexpr,review_a171}.py` at HEAD. Exit 0, **126 passed, 3 xfailed** from the quiet progress markers in focused.log. One known arity diagnostic and two strict hosted late-exit hook cases. Against the parent with the new tests copied in, `.venv/bin/python val/wtest.py -o addopts= pipeline/tests/test_async_item_path.py` printed `5 passed, 1 xfailed in 44.23s` (extra.log). arity.py also isolates the six affected reference callers using a boolean in place of the diagnostic.
* `.venv/bin/python val/wcase.py PREFIX` at HEAD, one invocation each with a trailing underscore. C-3-128, C-3-129, C-3-130, C-3-131, C-3-132, C-3-133, C-3-134, C-3-135, C-7-115, C-7-116, C-9-28 and C-9-29 each printed `1/1 passed` on the first attempt (cases.log). Total **12/12**.

### Not run

No requested leg was skipped. I did not run the full suite, full corpus, other five targets, image build, nightly query, or a separate evaluator review. I did not force allocator exhaustion or try to schedule signals at every instruction. The kept tests run their own evaluator legs where applicable. The measurements are local Callgrind instruction counts at the stated sizes.

### Checked and found correct

I found the successful internal flag path, the continued public stop convention, tuple and exception values, nested proxy conversion, competing drives, reuse and cancellation consistent with the C protocol in the cases exercised. The state, ordering of acyclic finalisers and callbacks, and exception frames and lines agreed. A180-1 is the only observed change between builds in my Python output. The public arity wording predates this step. I found no unregistered regression.
