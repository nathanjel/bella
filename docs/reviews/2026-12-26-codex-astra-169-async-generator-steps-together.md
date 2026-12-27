# A169 · Combined asynchronous generator review

Scope is the merged tree at e260671e9758, with HEAD~1 as the diff base. This review uses the local CPython 3.15.2, the two evaluators and one combined compiled program. Kept tests are read only.

**No merge-induced discrepancy found.** Compiled output matched CPython byte for byte on all 217 rows. The two findings below were already visible in A165. The first affects a repository check, the second affects which exception an evaluator program can catch.

| Run | Exit | stdout lines | stdout bytes | stderr bytes | Rows differing from CPython |
|---|---|---|---|---|---|
| CPython 3.15.2 | 0 | 3,068 | 86,733 | 0 | 0 |
| Compiled | 0 | 3,068 | 86,733 | 0 | 0 |
| L1 | 0 | 3,068 | 86,698 | 0 | 4 |
| L2 | 0 | 3,068 | 86,698 | 0 | 4 |

## Missing-names baseline still lists two available builtins

This is an integration issue carried in with step 2, also reported in A165. `conformance/names-baseline.txt` lines 40–41 still say `builtins:aiter` and `builtins:anext` are missing. `runtime/src/call.cpp` lines 2134–2135 install both and the diff removes both absence entries. `tools/missing_names.py` subtracts the module's actual names from those in the generated table. Neither key can remain in that difference. The equality assertion at `pipeline/tests/test_missing_names.py` lines 482–487 will fail when run with the compiler available. This is a source prediction for this revision. Running that check would require another build.

The reduction in `available.py` isolates the two calls from the `invalid next` row.

```python
async def stream():
    yield 1
d = anext(stream())
for f in (aiter, anext):
    try:
        f(d)
    except BaseException as e:
        print(type(e).__name__)
next(d, None)
```

| CPython | Compiled, corresponding calls in `invalid next` | L1 | L2 |
|---|---|---|---|
| TypeError, TypeError | TypeError, TypeError | TypeError, TypeError | TypeError, TypeError |

The two calls reach the builtins and reject a driver as input. The separate `test_excluded_names.py` now allows both names in `READS`. That allowance does not affect the baseline equality assertion. The missing-names tool's own sample list also omits these driver and wrapper instances, so checking their individual members requires a separate inspection.

## Evaluators preserve an AttributeError subclass during async for binding

The minimal control in `all.py`, also saved as `descriptor.py`, uses neither new API.

```python
class Missing(AttributeError): pass
class BadIter:
    @property
    def __aiter__(self): raise Missing
async def loop_control():
    async for x in BadIter(): pass
try:
    loop_control().send(None)
except BaseException as e:
    print(type(e).__name__)
```

| Probe | CPython | Compiled | L1 | L2 |
|---|---|---|---|---|
| Control | AttributeError | AttributeError | Missing | Missing |
| Cleanup, bind `__aiter__` | AttributeError | AttributeError | Missing | Missing |
| Cleanup, bind `__anext__` | AttributeError | AttributeError | Missing | Missing |
| Cleanup, bind `__await__` in loop | TypeError | TypeError | TypeError | TypeError |
| Cause and context of that TypeError | AttributeError, AttributeError | AttributeError, AttributeError | Missing, Missing | Missing, Missing |

For the first two cleanup failures, cause is None and context is GeneratorExit. The control and three cleanup rows account for all four lines on which each evaluator differs from CPython. Direct builtin calls and plain await give the base AttributeError when binding fails. Raising Missing inside the method body instead preserves Missing.

A handler for `Missing` would catch the evaluator error only. A165 reported this control on the parent of step 2 as well. In this merge the same behavior is visible inside a generator's `finally` entered through `aclose()` after the first `anext(g)`. See the `slots` rows of `all.py`.

`pipeline/l1/eval1.py` lines 679–705 and 720–741 call the descriptor getter directly. L2 reuses both helpers at `pipeline/l2/eval2.py` lines 118–119. Their getter exception survives. The merged runtime's `async_slot` replaces a binding failure in the AttributeError family with a fresh AttributeError. A failure from calling the bound method escapes unchanged. The only evaluator edit here removes the old refusal for athrow and aclose from `pipeline/l1/coroutines.py`.

## Merge audit

### Kinds and registration

I compared the six shared paths against HEAD~1, then followed their callers and consumers including `anext.cpp`, `call.cpp` and `cpython_names.inc`. The read-only cross-check in `audit.py` compares the kind declarations to the size cases, collects the registration keys, checks the class fields and compares CPython's three sample type dictionaries to the recorded member kinds and the method registrations.

* `object.hpp` lines 128–149 end in Coroutine 67, AsyncGenerator 68, CoroutineWrapper 69, AsyncNext 70, AsyncThrow 71, ANextAwaitable 72, KindCount 73. Both additions are after all earlier values. All 73 real kinds have exactly one size case, plus the sentinel. I found no parallel array of kind-name strings. `type_of` uses the object's class. The Python names come from `builtin_type` and the metadata is keyed by name.
* The five zero-initialized arrays bounded by KindCount are destroyer and dealloc_start at lines 238–248, traverser, clearer and finalizer at 4061–4074. The registrations are by enum constant. I counted 61 destroyers, 41 traversers, 10 clearers, 5 finalizers and 3 deallocation starts, including the three pool registrations in `iterating.cpp`. No duplicate assignments to a slot. The 12 kinds without a registered destroyer have direct header handling or are immortal. Traversal also has direct header cases. There is no requirement that all five sets be equal.
* Both additions take the tracked, non-extensible defaults in `object.hpp`. They reach the registered destruction and traversal paths at lines 4033–4051 and 4192–4195. Neither needs a deallocation start or a separate clearer. The generator and coroutine registrations still share `gen_die`, generator traversal including the delegate and pending exception, and `gen_finalize`. The two driver kinds alone share `driver_finalize`. The proxy has no warning finalizer.
* `runtime.hpp` lines 554–569 have 97 class fields. `core.cpp` initializes 83 by name, including a placeholder for memoryview filled by `call.cpp`. The other assignments are union in `types.cpp`, six itertools classes in `iterating.cpp` and seven datetime classes in `datetime.cpp`. The datetime comment above the coroutine fields is misleading but predates this merge. The six coroutine and async fields are assigned at `core.cpp` lines 58–63. Class creation uses named fields, so struct declaration order does not control assignment.

| Kind | Class field and Python type | Size case and destruction | References visited |
|---|---|---|---|
| CoroutineWrapper | coroutine_wrapper → coroutine_wrapper | AsyncDriver, ordinary destruction | owner |
| AsyncNext | async_next → async_generator_asend | AsyncSend, asend_die | owner, value |
| AsyncThrow | async_throw → async_generator_athrow | AsyncThrow, athrow_die | owner, typ, traceback, value |
| ANextAwaitable | anext_awaitable → anext_awaitable | ANextAwaitable, ordinary destruction | wrapped, fallback |

The four sizes return directly at `sizes.cpp` lines 118–121. Compare the constructors at `runtime.hpp` lines 2495–2514 and 2528–2534 and `generator.cpp` line 454 with `core.cpp` lines 439–443 and 641–657. The asend-only cast after visiting the common owner still excludes a coroutine wrapper. Throw and proxy have independent traversers. Both driver destructors release owner first, then the correct derived fields. Reverse member destruction releases typ, traceback, value for throw, and wrapped before fallback for the proxy. This also explains why dropping a proxy can warn through its wrapped asend.

The shared driver method loop at `generator.cpp` lines 1118–1127 binds next, send and throw by class. Only these two drivers enter its shared close, delete and warning paths. The proxy has separate methods at `anext.cpp` lines 93–103. `call.cpp` lines 5121–5122 initialize both sets. All three are nonconstructible and final. The proxy gets finality from `builtin_type` at `core.cpp` line 32 and the generated final entry.

### CPython samples and ordering

`tools/cpython_names.py` lines 186–197 take one item through `stream.__anext__()`, close that stream, then take one item through `anext(agen(), None)` on a fresh stream. Each probe is stepped with `next(..., None)`. The first three entries of samples are driver, close, default_driver. Module/type values are added first, then each sample's type at lines 209–213. They contribute 8, 8 and 7 own members respectively, including `__doc__` on all and `__del__` only on the two drivers. Basic and item sizes are (40, 0), (56, 0), (32, 0). All three have flags 20866 and offsets (0, 0). The runtime's own allocation sizes are separate under D-66.

The independent type-doc sample list in `docs()` has no positional relationship to this list. These types have no type docstring or constructor signature to add. The method docs and signatures come from the nested `add` in `type_names()`. It keys by tp_name and checks repeated wrapper signatures. `record()` lines 371–389 sorts names and docs by key. Module order is its own sequence sorted by module, retaining each module's namespace order. Thus anext_awaitable sorts before async_generator_asend and async_generator_athrow. The generated diff adds 13 name rows for the proxy, 14 for throw, and six documentation/signature rows per type. No existing row moved to a different owner. The standalone read-only `tools/cpython_names.py --check` passed on the pin with 13,101 names. The include has 13,101 distinct name keys, 5,722 distinct doc keys and 2,748 module-order entries. This checks CPython metadata independently of the missing-names baseline.

### Driver, lookup and resume paths

I traced calls in both directions. No `athrow_drive` branch directly calls `async_slot`. They meet when a resumed body starts an async iteration or await, and when an existing delegate is a driver or a proxy.

1. `generator.cpp` lines 866–887 look up on the type. A missing slot gives Unset. Direct calls of ordinary functions and native methods hold the callable and pass the receiver. Other descriptors bind first. Only the binding is inside the AttributeError handler. An AttributeError subclass from the method body survives. Missing `__aiter__` or `__anext__` becomes TypeError in the appropriate builtin or loop instruction. Both iterator factories check for the returned object's next slot without binding it. The loop releases its source before checking the result. A missing `__await__` or invalid iterator result gives TypeError. In `gen_anext` only conversion errors are wrapped as TypeError with cause and context. Plain await, the proxy and a failed next-slot call have no such wrapping. Async context-manager lookup remains separate.
2. `anext.cpp` lines 7–60 return the raw slot result or hold it with the default. The proxy uses `await_iterator` afresh at each operation, with an additional `__await__` call for a native coroutine. Conversion precedes the catch. Only StopAsyncIteration during the step becomes StopIteration carrying the fallback. Both generator drivers and the proxy return themselves from `__await__`. This does not claim a drive. `gen_await` checks for an already delegated native coroutine. `gen_anext` uses the conversion helper directly. `gen_delegate_step` lines 951–985 uses native resume for a generator or coroutine, otherwise next for these drivers on None and send for other replies. Delegated StopIteration supplies the expression value. The pending-exception path at lines 812–828 also consumes a delegate's StopIteration and avoids stepping it twice.
3. `async_drive` and `athrow_drive` at lines 513–631 share the generator's running flag. Making an object does not set it. A new competing drive sees the flag, closes only itself and raises RuntimeError. A normal inner suspension keeps the flag set. An item or terminal exception releases it. A throw driver on its first send checks for a finished frame before attempting the drive. A fresh send also checks the separate closed bit and sets it for close. Throwing into the driver bypasses those send-only checks. An asend records the closed bit on StopAsyncIteration or GeneratorExit. That bit does not by itself prohibit a later asend.
4. An initial athrow or aclose send enters `gen_throw_impl` with `close_on_exit=false` at line 603. Native recursion forwards that flag. A non-native delegate gets ordinary optional lookup of `throw`, including the proxy's forwarding method. This lookup is independent of the three async slots. A missing throw injects locally. Driver `throw` uses `throw_m` with the default true, so GeneratorExit selects `close_iter` on this route. Driver `close` throws GeneratorExit using that same drive, consumes termination and rejects a further suspension with RuntimeError. It is distinct from driving `agen.aclose()`, which can suspend. See lines 248–260, 284–352, 369–375 and 645–660.
5. Continuing an athrow by send uses `send_ex`, as does an asend. Its inlining change leaves the resume logic intact. The driver's `async_yield` test separates a source item from a delegated token. Close rejects a source item with RuntimeError and turns GeneratorExit or StopAsyncIteration into empty StopIteration. A delayed athrow send can deliver an item and release the running flag while staying in Iter. Its next send does not reacquire that flag. This is the path used below to actually inject into an outstanding inner await. An immediate item retires the driver. The warning path at lines 664–695 and 1065–1084 examines Init, kind and the absence of the exception type. The proxy never enters the cast to AsyncThrow.

### Kept tests, read only

No silently obsolete expectation found in either requested module. Both use `test_async_define.py`'s helpers to get a fresh reference, require exit zero there, then compare status, stdout and stderr on both evaluators and the compiled program. A new stop at exit 70 would fail. Neither asserts a fixed kind count, a names count or a literal type repr.

* `test_async_generator_close.py` generates 864 combinations per shape, five shapes, plus seven named programs. The for shape exercises the changed async slots with an ordinary async generator. The await paths include tokens, a custom delegate and the two generator drivers. `holds.txt` prints the throw type's name, basic and item sizes and descriptor classes. `indirect.txt` prints driver identities. `warning.txt` observes warnings directly. Only the compiled `default.txt` comparison removes the tracemalloc hint from reference stderr under D-20. The hint cannot mask a changed class or a lost warning.
* `test_aiter_anext.py` generates 1,008 combinations plus surface, slots, proxy and release. `surface.txt` prints the proxy type and descriptor metadata. The agen rows use the shared asend code and `release.txt` checks the warning through the proxy. The sweep suppresses RuntimeWarning explicitly. The slots program uses a plain AttributeError and calls the builtins, so it cannot detect the evaluator subclass difference in async for.
* The close templates use `__anext__` directly and the builtin templates do not start an athrow or aclose. Neither sweep pits a default-bearing proxy against a live close driver. This is a coverage gap, independent of the stale baseline above. The older `test_async_generator.py` dropped its method stops and retains the compiled `ag_frame` stop.

## Combined experiment

The program is `all.py`. In the emitted `all-a169.cpp`, the loop at lines 2638–2657 calls aiter, async_iter, gen_anext and gen_delegate_step. The explicit await at lines 2710–2724 calls anext, gen_await and gen_delegate_step. The two copies of the outer cleanup await at lines 2791 and 2819. Each row is guarded, and `step` labels the operation that received an error. `drain` repeatedly sends None until completion or error. StopIteration arguments distinguish empty completion from an item. Other error columns give class, cause class and context class. No asyncio. All executions use seed 0. I used the pinned interpreter with `-P -s` for the reference, the two `pipeline/l1/run.py` and `pipeline/l2/run.py` entry points and one invocation of `.venv/bin/python val/wbuild.py a169 val/a169/all.py`. I set `BELLA_ORACLE=off` for the untyped probes as in both kept modules, disabled bytecode writes and placed temporary files in this review directory. Disk available before the build was 111 GiB.

The 217 rows comprise 80 live overlaps, 8 undriven pairs, 8 warning captures, 72 nested schedules, 8 caught injections, 10 proxies wrapping an actual throw/close driver, 5 invalid inputs, 25 lookup probes during close and 1 independent control. Full traces are in `cp.out`, `compiled.out`, `l1.out` and `l2.out`, with matching `.err` files. `compare.py` checks both streams and compares the rows by label. The short programs in the findings were also run separately on CPython, L1 and L2. All compiled observations come from the corresponding rows of the single build.

### What the operations returned on all four runs

* **Undriven pairs.** Creation in either order leaves `ag_running` false. Driving close to completion ahead of a held next gives StopAsyncIteration to the raw next or StopIteration with END to the proxy. A throw driven first gets item 3 after its catch awaits, leaving item 4 for the held next. Driving next first gets item 2 and leaves the held throw or close free to proceed.
* **Live overlaps.** Each rival fails on its first operation, including send, close and throw of KeyError, GeneratorExit or StopAsyncIteration. In 40 rows the rival is a throw/close driver. In 20 each it is a raw next or a proxy. All 80 failures are RuntimeError, as are all 80 subsequent send retries on the losing object. The first drive stays running until resumed. It gets item 2 in 40 rows, item 3 in 20, and empty StopIteration in 20. This includes a proxy made before close started and one made during its suspended cleanup. Its own close and throw cannot take over that cleanup. A fresh wrapped next after successful close gets END.
* **A proxy around the close driver itself.** `Supply.__anext__` returns the actual driver, so the proxy can also be the owner. After cleanup suspends, its close returns None. Its throw of GeneratorExit ends with empty StopIteration, KeyError escapes with GeneratorExit as context, and StopAsyncIteration becomes RuntimeError with StopAsyncIteration as cause and context. Neither raw driver nor proxy can send again after that close completes. With a delayed athrow instead, two successive proxy sends after the token can receive items 3 and 4.
* **A caught throw.** With or without an intervening await, the athrow caller gets the caught item. A fresh wrapped next gets the following item and the next gets END. Retrying the original driver after that gives RuntimeError for an immediate catch and empty StopIteration for a delayed one. A yield in response to aclose gives RuntimeError and still permits a fresh next to get the following item.
* **Undriven drops.** With the always filter in `warnings.catch_warnings(record=True)` there is one warning after the first deletion and two after both, in either deletion order. Both are RuntimeWarning with the generator as source. The proxy accounts for one asend warning, the close driver for one aclose warning. No separate proxy warning.
* **Invalid inputs.** `aiter(d)`, `anext(d)` and `anext(d, 99)` each give TypeError for asend, raw next, default-bearing next, aclose and athrow. The object can still be awaited directly. Each is its own iterator and await iterator.

### Nested injection and defaults

With a normal wrapped next suspended at the inner token, all 36 competing attempts get RuntimeError. The owner still gets 11. To reach the delegation code, the other 36 rows first prime the outer generator, throw ValueError, wait one token, take item 2 and send again on that same throw driver. At the inner token the outer frame is suspended with running false, the inner with running true. A fresh driver can now enter. This exercises an actual injection during `async for x in aiter(i)`, during `await anext(i, "INNER")`, and through an extra native coroutine awaiting that proxy.

| Inner reaction during the default-bearing await | athrow(StopAsyncIteration) | athrow(GeneratorExit) | aclose() |
|---|---|---|---|
| Reraise | RuntimeError with StopAsyncIteration as cause and context | GeneratorExit | empty StopIteration |
| Catch and finish, including after a cleanup await | StopIteration with INNER | StopIteration with INNER | RuntimeError |
| Catch and yield 12 | StopIteration with 12 | StopIteration with 12 | RuntimeError |

The direct await and extra coroutine agree. When the inner generator ends normally, its proxy delivers INNER to the outer body. The body yields that value to the injecting driver. An aclose rejects the yield. A leaked StopAsyncIteration is already RuntimeError at the inner generator boundary, so it cannot select a default. Only a later wrapped next on the exhausted outer generator gets OUTER.

In the loop variant normal inner completion ends the loop. After the outer finally awaits, both forms of athrow get StopAsyncIteration and aclose gets empty StopIteration. In the delayed inner cleanup case aclose sees both cleanup tokens in order. With an inner rethrow, all three routes run the outer cleanup before the first row's outcomes above. When aclose rejects an item, the original driver's subsequent send reaches the outer cleanup. Separately, in six busy rows the inner generator catches its own later cleanup request and yields 12. It is still suspended after that rejected close and prints its final cleanup on release.

## Findings in order of importance

1. **Stale missing-names baseline.** The two newly installed builtins remain listed as absent. The separate equality check should fail on this tree. This was present in step 2 alone.
2. **Existing L1 and L2 exception-class difference.** Descriptor binding during async for preserves the AttributeError subclass on both evaluators. It also affects cause and context during await conversion. Compiled output agrees with CPython.

**Findings attributable to combining the two steps** — none.

## What I did not get to

All requested row families and the six shared paths were covered. I did not rebuild the parents or run the missing-names measurement, kept tests, suites, make targets or conformance corpus. Attribution to an earlier revision uses the two local review reports and the merged diff. This is one combined program with selected schedules. It does not exhaust all interleavings or test cyclic collection of the combined drivers. The warning rows use explicit deletion with the generator still live.
