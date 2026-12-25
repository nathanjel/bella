# Opening phase 4 on one thread

Worker 65, tree `1f5a69f`, CPython 3.15.2. A study and a proposal by a codex session; no source changed. Its probes and scripts (`val/w65/`) stay with the session. Reviewed the same day by a session that wrote none of it ([2026-12-25-codex-astra-130-async-plan-validation.md](2026-12-25-codex-astra-130-async-plan-validation.md), A130), which asks for revisions before the steps are scheduled: read the two together.

**Decision proposed.** Land the language with a hand-driven scheduler first. In parallel prepare Linux descriptors and imports. Then transcribe the native Future and Task, run the pinned Python event loop, and measure two applications. A loop that only sleeps already opens a selector and a socket pair. Even importing its task helpers needs generator-based coroutines. Starting with an asyncio shim that drives a few examples would miss both boundaries.

**Scale and critical choices.** The base proposal is 43 assignments totaling 67.5 engineer-days before integration (sum of the §4 rows, calculated by appendices.py). Language 23, selectors 3.5, sockets 10.5, imports 6, accelerator 10.5, loop integration 11.5 and targets 2.5. This is a work breakdown, not a calendar prediction. It assumes scoped import surfaces for TLS and children and a narrow frame policy. The first decisions that could change the schedule are E-02/E-07, native accelerator versus fallback, optional module scope and whether Q100 includes explicitly supplied executors.

This is a proposal for the async part of Question 100, following the phase 2.5 close (design §§10.3, 11, DECISIONS 2026-12-21 and 2026-12-25). It makes no decision about real threads, the island, the performance bar or the four object protocols. The current text still marks Statements, async and Concurrency [P2+] (dialect-spec lines 52, 145). Section 5 below separates author choices from reference behavior.

**Reading the evidence.** Paths here are repository relative. Study files are in `val/w65/`. Short probe names mean `probes/NAME.py` and its captured `.out`. Run `bash val/w65/replay.sh` from the root with the pinned environment. These are exploratory observations, including error strings and disassembly, never proposed expectation files. No downloads or external connections. C citations start at `val/cpython-src/tree/Python-3.15.2/`. For Python library citations use the pinned interpreter's stdlib (the source cache contains only a few Lib files). Below G means Objects/genobject.c, B Python/bytecodes.c, C Python/codegen.c, E Python/ceval.c, A Modules/_asynciomodule.c. Library filenames without a directory in §3 refer to Lib/asyncio.

## 1. Language inventory

### Count and current boundary

`census.py` parsed 798 installed stdlib and 1,193 environment package .py files via sysconfig stdlib and purelib, excluding nested site-packages. No skipped parses in this run. Pairs below mean stdlib / packages. Appendix A carries the count for **each** spelling, including zeroes. Counts of uses are AST Name and Attribute occurrences, including stores and unrelated receivers. Special definitions are counted separately. Async comprehension counts are per enclosing expression with an async clause or a descendant await, overlapping by design. Async generator classification searches for yield outside nested bodies. The scanner skips nested declarations wholesale, so a yield in a nested default or decorator could evade that heuristic. The scan does not infer a runtime type, a particular exception, warning, finalizer, implicit wrapper allocation, execution frequency or adaptive tier. For these the relevant count is the enclosing syntax or method, never an inferred number of failures. The distribution is sparse in async applications. Zero is weak evidence.

The following anchors describe where each row stops today.

* **F** `pipeline/l1/frontend.py` function (2901–2924) classifies via _yields but sets the async body to (). expr handles Yield and YieldFrom at 3062–65. stmt lacks AsyncFor and AsyncWith lowering. _With._expand handles sync exit first, _Comprehensions.comprehension refuses async clauses at 2380 even during rewriting. L1 grammar FunctionDef.kind (380) and L2 grammar CODE_KINDS (502) have both kinds. L4 unit.py builds flags (447). Definitions can exist without executable bodies.
* **R** `pipeline/l1/eval1.py` call selects _refused_coroutine or _refused_async_generator (1336, 2048). `pipeline/l2/eval2.py` function emits host async def with a refusal and a dead yield for the generator (613–642). Both create an object then stop on send in stage.py (stage.out, exit 70). **Compiled is earlier** by inspection. `pipeline/l4/frames.py` entries adds Setup("stop") at 148 in the ordinary function entry. control.py _Native selects a machine only for "generator" (701). Expect a stop on calling, before any async object exists. No extra compiled probe of this was run.
* **G0** `runtime/src/generator.cpp` send_ex, gen_throw_impl, gen_close, gen_delegate_to, gen_delegate_step, gen_uncaught, gen_finalize implement ordinary generators only. `runtime/src/imports.cpp` 752–759 exports no_instances_yet types. types.cpp 4379–82, 4495 has sizes and gi_code. The names table already knows cr_* and ag_* descriptors. There is no wrapper, async method driver or warning path here. `types` and `inspect` compile, but calling code.replace hits E-02 and there is no native object to inspect.
* **S** `runtime/src/call.cpp` 2473–2517 names the stops for aiter, anext and the four sys hooks. _collections_abc is the P-2 adaptation in runtime/shims, importing _types and registering them. It too has async bodies.

### Protocols observed

| Surface and frequency | CPython source | Probe and contract | Today |
|---|---|---|---|
| async def, 178/2 coroutine definitions, 5/1 async generators | Python/compile.c 1434–52, C 1400, 2272, 3279, G 1096–1164 | coro, agen, syntax. Bind arguments at call. Flags 0x80 or 0x200. A yield in the function changes the object made. A valued return in an async generator and yield from inside async def are SyntaxErrors even before invocation. | F R |
| Coroutine identity and reflection, cr_frame 8/0, cr_code 6/0 | G 837–985, 1287–1382, 1541–72, Lib/inspect.py 330–381, 1852–1909 | coro. Writable string __name__ and __qualname__, repr uses qualname in `<coroutine object qual at …>`. cr_code is the function code, cr_frame becomes None. cr_await exposes the actual delegated object, None outside delegation. cr_running and cr_suspended are distinct. cr_state and inspect.getcoroutinestate give CORO_CREATED, RUNNING, SUSPENDED, CLOSED with the CORO_ prefix. Locals expose a until closed. | R G0 |
| send 61/44, throw 6/1, close 545/94 | G 242–414, 425–545, 546–759 | coro. First non-None send TypeError, executing reentry ValueError. Yield passes through. Return becomes StopIteration(value). send or throw after completion raises RuntimeError "cannot reuse already awaited coroutine". close on fresh clears, finished returns None, a GeneratorExit handler returning 42 gives 42 to close. Legacy throw triple warns. | G0 |
| coroutine_wrapper 0/0 explicit, __await__ definitions 2/0 | G 1295, 1446–1540 | coro, life. Every c.__await__() makes a distinct iterator, iter(w) is w. c itself fails iter, w fails isawaitable. next, send, throw and close forward to the same coroutine. No independent execution state. | G0 |
| await 156/10 | C 493–514, 5480–85, B 1651–1745, G 1226–86, E 3646–67 | coro. Accept exact coroutine and flagged generator directly. Else invoke type am_await. Reject missing slot, non-iterator or either coroutine kind returned by __await__ with distinct TypeErrors, even when that result can be awaited directly. Propagate lookup/call exceptions. A native coroutine already suspended in delegation gives RuntimeError "coroutine is being awaited already". A fresh wrapper is not the test. | F G0 |
| types.coroutine spelling 5/0, CO_ITERABLE_COROUTINE 2/0 | Lib/types.py 259–354, Python/specialize.c 46–60, E 1130–63 | coro, edges. The decorator replaces a generator function's code with a new object with 0x100 set, preserving function identity and old generators' code. It leaves already flagged functions alone, wraps other callables and adapts generator-like results. edges sees _GeneratorWrapper proxy CORO_CREATED/SUSPENDED/CLOSED and expose the underlying generator as its await iterator. Its close runs the inner finally. inspect.isawaitable true, iscoroutine false for the flagged generator. Regular yield from native coroutine fails, flagged succeeds. | F G0 |
| never awaited, RuntimeWarning 19/1 | G 108–165, 178–239, Python/_warnings.c 1578–1641 | life, edges, exit. At finalization of a still-created native coroutine, before its argument drops. A wrapper delays it to wrapper destruction. A cycle delays it until collection. A recorded warning's source can hold the coroutine alive. close suppresses it. Preserve warning filters, location, source object and unraisable path. | R G0 |
| origin tracking, setter 2/0, getter 1/0 | Python/sysmodule.c 1382–1415, E 2550–68, G 1118–63, 1541–72 | coro, edges. Negative depth ValueError. At creation copy up to depth complete callers, innermost first, (filename, line, co_name). Zero gives None. Reset does not mutate prior tuples. Warnings use that origin. | S G0 |
| async for 2/1, __aiter__ and __anext__ definitions each 5/0 | C 2190–2230, B 1607–49, 1931–58, E 3558–93 | syntax, edges. GET_AITER calls the type slot, checks am_anext, never awaits __aiter__. Re-read next slot each time. Exact async generator has a direct path. Otherwise convert next result with G 1246, chain TypeError on bad result. Missing aiter, bad iterator, lost anext and non-awaitable next have four different diagnostics. END_ASYNC_FOR absorbs StopAsyncIteration from getting/awaiting the item only. Body errors escape, break skips else. | F G0 |
| async with 10/1, enter/exit definitions each 10/0 | C 605–618, 5232–5305, B 4131–51, E 400–422, 3495–3512, 3742–69 | syntax, holds. LOAD_SPECIAL on type binds __aexit__ before __aenter__, ignoring an instance shadow. Missing method named, with sync suggestion when both opposite descriptors exist. CALL enter, GET_AWAITABLE 1, SEND to completion, then protect target and body. On normal and nonlocal exits call saved exit with three Nones. On exception WITH_EXCEPT_START passes the triple, await with mode 2, test truth for suppression. No exit on failed entry. Bad missing-slot results name the specific method. | F |
| async list/set/dict and genexpr, await inside each 0/0 | Python/symtable.c 3090–3176, C 4691–4824, 5033–5105 | syntax, hot. Mixed clauses, await in an element of a synchronous loop, nested implicit async work, dict key before value. The outer iterator of a generator expression is acquired before the expression returns. Async genexpr can be created outside async def. Eager async comprehension outside is rejected. | F |
| async generator, ag_frame and ag_code each 3/0 | G 1651–1668, 1756–1806, Lib/inspect.py 338–351, 1885–1909 | agen, holds. Self aiter, mutable names, repr identifies async_generator. ag_state and inspect.getasyncgenstate use AGEN_ prefix, ag_suspended follows frame state. ag_running follows an outstanding drive and remains true over an inner await even while AGEN_SUSPENDED. ag_await is then the inner iterator. ag_frame clears, ag_code stays. | F R G0 |
| asend 1/0 and anext 2/0 | G 1706–28, 1912–2182, 2184–2260, C 3278–82 | agen, life, holds. __anext__ and asend create self-awaiting self-iterating async_generator_asend. First None substitutes stored value. Only a source yield is boxed in async_generator_wrapped_value. Unwrap to StopIteration(payload), propagating inner suspension unboxed. Exhaustion raises StopAsyncIteration. Closed driver reuse RuntimeError. INIT destruction warns even for __anext__ (names asend). | G0 S |
| athrow 2/0 and aclose 5/0 | G 1728–55, 2272–2600 | agen, edges. Both return async_generator_athrow. Initial throw injects with close_on_genexit false. Close may suspend in finally, translates GeneratorExit or StopAsyncIteration to completion, rejects a user yield with RuntimeError. A finished frame answers the first athrow send with StopIteration. INIT overlap errors name anext(), athrow() or aclose() plus "asynchronous generator is already running". Closed reuse has a different error. Preserve the continuation exception below. | G0 |
| StopIteration 79/16, StopAsyncIteration 11/0 | Python/intrinsics.c 141–175, C 1400, G 311–321 | coro, agen. A leaked StopIteration becomes RuntimeError with original cause and context in either body. A leaked StopAsyncIteration gets this treatment in an async generator. Distinguish from protocol completion outside the body. | G0 gen_uncaught |
| aiter 0/0, anext 2/0 | Python/bltinmodule.c 1927–84, Objects/abstract.c 2837–64, Objects/iterobject.c 310–490 | syntax, agen, edges. aiter has its own error words. anext without default returns the raw slot result, even 5. With default it creates anext_awaitable, proxies next/send/throw/close via conversion and turns asynchronous exhaustion into StopIteration(default). | S |
| asyncgen hook getter 1/0, setter 2/0 | Python/sysmodule.c 1419–1525, E 2572–2610, G 108–137, 1669–1755 | life, holds, edges. Named pair, omitted argument preserves, None resets. Validate finalizer before firstiter. Mark initialized, cache finalizer then call firstiter at the first **method call**, including aclose, before any send. A raising firstiter is not retried. Cached finalizer survives replacing sys hooks, may resurrect or fail unraisably. | S G0 |

**Continuation trap.** In G 2377–2383 the already-iterating athrow branch returns async_gen_unwrap_value directly. After a delayed catch, the *same* driver's successive sends in agen.out give park, StopIteration(2), StopIteration(3), StopAsyncIteration, StopIteration. A generic terminal rule on every StopIteration loses the third item. Similarly, dropping an active asend driver in holds does not reset ag_running. matrix compares send, throw and close then reuse across all five ways of obtaining a driver. Translate the per-method state transitions, including driver.throw and driver.close (G 2032–2093, 2425–2527).

### Destruction is observable

G 82–239, Python/frame.c 93–129 and E 2001–2016 are the ownership specification. Compare life, holds, edges, exit, futures. These orders describe the concrete declarations used in the probes. E-02 already qualifies local order where numbering differs.

* Native coroutine and async generator own the suspended stack and locals. Unstarted close drops the argument without entering finally. In the started coroutine, delegated inner dies before outer finally, then y, x, arg, before StopIteration reaches the driver. The stream prints finally then y, x, arg before StopAsyncIteration or completion of aclose. On errors a retained traceback defers y, x, arg to dropping the exception. An externally held frame similarly defers them beyond normal return. A callable's code and names outlive frame clearing. Copy the frame on escape, otherwise clear stack top first then locals backwards, function and exception state at their source points.
* The wrapper owns a coroutine, no extra user frame. Unawaited method drivers warn before releasing the generator, then sent value or exception arguments. The default proxy releases wrapped driver then default. Even a completed driver can keep the generator alive. The private box owns the item only to handoff. holds shows the item going with the caught StopIteration, before generator cleanup. In async with a temporary awaitable can die before the first tick of its returned iterator. The manager in holds dies on the exit call before the exit await completes.
* In cyclic collection weakrefs can already be dead when the hook resurrects the object. In life's cycle the argument finalizer runs before the coroutine's inner and finally. In the resurrected stream cycle even x and y finalize before the later explicit close runs finally. Do not prescribe a universal order between unrelated garbage objects. Preserve resurrection checks and the currently raised exception across callbacks. A configured asyncgen finalizer substitutes for synchronous close when eligible. A hook failure in holds goes to unraisablehook.
* FutureIter (A 1802–1905) holds its Future after next reports completion until iterator release. The fallback generator lets it go before the receiving handler. futures records weakref and payload order. An eager Task drops the coroutine's local before returning the completed Task, retains the result until Task release. A traceback, an outstanding callback or a saved result is a separate owner.

### Adaptive behavior to review

hot prints adaptive opnames after invocations 1, 2 and 40, plus a class/property control. The whole SEND family is in B 1658–1850 and Python/specialize.c 2777–2797. Exact coroutine and legacy generator switch to SEND_GEN, anext to SEND_ASYNC_GEN, plain yield from [] to SEND_VIRTUAL. A comprehension may already be hot by its first return because it sends again for exhaustion. GET_AWAITABLE, GET_AITER, GET_ANEXT, END_ASYNC_FOR and LOAD_SPECIAL showed no such variants. Calls around them specialize independently. The exit-on-error branch still cold in context is a separate site.

Candidates for new differences are ownership and recursion on inlined SEND_GEN, asend value/error conversion on SEND_ASYNC_GEN, and virtual receiver identity for yield from. The first two share the relevant generic mechanism (B 1676–1718, G 2011 and 2111, Objects/abstract.c 2931–62). No changed user event in these probes or repeated recursion in risks. Virtual iteration belongs to GET_ITER, never blanket-optimize await that way. Python/specialize.c 46–60 fixes GET_ITER from flags when quickening code, tested across code replacement in edges. Bad await error text stayed fixed. **Observed overlap** in hot's final control is D-45 and D-60. First init, drop, property, factory gone becomes drop, init, factory gone, property as CALL_ALLOC_AND_ENTER_INIT and LOAD_ATTR_PROPERTY appear. The existing D-42–D-60 rules on ordinary operations still apply inside async code. No new deviation inferred from an opcode change. Compare cold/hot release, callback exceptions, invalidation and limit edges at each new site in kept tests.

## 2. Pipeline design

Use the generator state machine of design §10.3 and emitter.md §2. The "later" pass in l2.md §7 describes an older plan. Today the machine is constructed in L4. No C++ coroutine or runtime scheduler is necessary to implement await.

### Lower top down, test bottom up

1. Preserve check_compile and CPython symbol restrictions before rewriting. Update the frontend pass declarations and PassSpec obligations, transform children in evaluation order and keep P-1 refusals at execution for unfinished forms. Traverse async functions for decorators, defaults, annotations, global/nonlocal, zero-arg super and captures just like functions. Determine kind from the original suspension scope, excluding nested bodies but visiting evaluated headers. Retain dead yields for kind. Lower real bodies in function. Add Await beside YieldFrom to l1/grammar.py and l2/grammar.py, plus pretty, wf, resolve, lower._expr, typevocab and source positions. Reuse Yield for user yield in an async generator, with kind-directed boxing. Reject it in a native coroutine, reject YieldFrom in either, value return in async generators and invalid await contexts. Distinguish inferred "result when called" from "value on completion" in type facts.
2. Proposed operand modes of Await are expression, enter, exit and next. First three carry GET_AWAITABLE reason 0/1/2. Next takes the iterator and acquires its next await iterator exactly once using E 3558, with the original iterator still owned by the loop. Never run GET_AWAITABLE twice. Alternative separate GetANext and delegate-ready op is in §5. Keep acquisition exceptions at the source expression. Use ordinary Let/Do, names, Loop, If, Try and existing transfer edges. Desugar before ANF, each pass with a semantic differential test and wf check, per l2.md §§2,7.
3. For AsyncFor acquire via a dedicated type-slot intrinsic once, outside the protected region. In the loop protect just acquisition of next and completion of that delegation. On StopAsyncIteration release the iterator, take the natural end edge (including else), on another exception propagate. Bind/unpack outside. A user break/return/raise releases at block unwind. Distinguish a synthetic normal end from break. No implicit aclose. Avoid an exposed except variable, extra sys.exception() window, extra line or spurious signal poll. If ordinary Try cannot model END_ASYNC_FOR's lifetime cut, represent natural end explicitly and validate that edge before accepting it.
4. Parameterize _With._expand over the pair of special names, enter/exit modes and awaited results. Preserve special lookup including suggestions and repeated evaluation under descriptors. Release enter callable on call, operand on conversion, retain saved exit across suspension, drop the normal callable with its call, keep exceptional exit through truth. Await cleanup on fallthrough, break, continue, return, exception and cancellation. Nest multiple items left to right. Keep exception state across suspension and handle failure of target assignment. Regression sweep includes manager death and an exit replacing an exception.
5. _Comprehensions.comprehension must propagate async from element, key/value, filters, inner clauses and nested inlined comprehensions to the right scope. An await in the outer iterable alone belongs to the enclosing scope (syntax prints outer only True for a synchronous generator). Inlined eager comprehensions need saved shadow bindings and partial container in the enclosing machine, including error cleanup. Extend CallInlined expansion to flatten suspending fragments before layout or emit the loops directly with private names and save/restore. Do not invent a visible coroutine, hook, traceback frame or extra recursion charge. For genexpr keep .0 and initial iterator separately, eagerly acquire exactly once at construction with the genexpr source frame (C 5033), then suspend. Preserve walrus cell and class-scope behavior. Keep unrelated PEP 798 refusals.
6. L2 lifetimes._consumed moves a plain Yield operand. Await installation behaves like YieldFrom with a split success/failure edge. Conversion borrows the evaluated operand until the conversion ends. Transfer ownership to the delegate, drop operand before SEND, and keep the result slot empty until completion. Do not kill the loop's iterator. Recompute backward liveness and exceptional cuts through finally copies. Add Await to views.SPAN_ENDS, wf._NO_VIEW_SPANS and every suspension walk. Recheck bound, move, inlining, joins, direct calls, hidden owners and typed selection assumptions currently guarded by kind == "generator". Initially exclude all resuming bodies from borrowing and unproved optimizations. Validator must refute any certificate that moves a drop across suspension.

### What gets emitted

The only machine built here is gen.py. The generated gen-study.cpp factory and resume contain these excerpts (distinct locations).

```cpp
Ref made = rt::make_generator(fn, code_relay, f_relay_resume, 4, 1, 3);
auto* gen1 = static_cast<rt::Generator*>(made.get().object());
Ref& it = gen1->slots[0];
rt::bind(fn, args, {&it});   // before the frame, as for a function (RL-482)
```

```cpp
t1 = Ref::share(it.get());
rt::gen_delegate_to(gen1, t1.get());
t1 = Ref{};
gen1->pc = 2; gen1->line = frame.line;
case 2:;
{
    Ref step = rt::gen_delegate_step(gen1);
    if (!rt::is_end(step)) return step;
}
t2 = std::move(gen1->sent);
```

For `async def relay(it)` with `return await it` under the same finally, the following is a **proposed** substitution, assuming unchanged layout. The resume signature, stack segment retry, FrameGuard.resume, gen_raise_pending, cur1, fin1, saved return, cold handler and gen_uncaught call survive.

```cpp
// factory, flags supplied by code_relay
Ref made = rt::make_coroutine(fn, code_relay, f_relay_resume, 4, 1, 3);
// resume, after the load
rt::install_await(gen1, t1.get(), rt::AwaitMode::Expression);
t1 = Ref{};
gen1->pc = 2; gen1->line = frame.line;
case 2:;
{
    Ref step = rt::gen_delegate_step(gen1);
    if (!rt::is_end(step)) return step;
}
t2 = std::move(gen1->sent);
```

Capture origin only on successful creation with the caller visible. Avoid warning from an unpublished object when binding fails. For an async generator a plain yield returns a private wrapper owning the moved value. A delegated step returns the raw suspension. The driver consumes the wrapper. Keep this distinction even when a user yields another awaitable.

### Control plan and independent checks

* In pipeline/l4/layout.py, frames.py, control.py (_Native and _Generator.build/point), use one suspending-kind predicate. Machine carries kind, fields (frame bindings, pending ret and persistent temps), integers, error rows and reverse release. factory includes kind and construction metadata. start validates first input and throw-before-entry. finished must distinguish closed coroutine reuse, ordinary generator exhaustion and async driver translation. resume restores handled state, line and pending exception. Keep close_result distinct from normal return. A close of a fresh native coroutine clears without executing.
* Label keeps pc, parents, handling and scopes. Point keeps line, bindings, flags, live fields, pending returns and send/throw/close entries. Add suspension flavor and acquisition reason to the existing records. Delegate.install distinguishes GET_ITER with code flags from await conversion and next acquisition. repeat retains delegate, end pops before delivering value, failure pops before routing to Row. forwarded yields without reentering. pending_stop implements CLEANUP_THROW, exit closes then injects, lookup_error remains suspended. Flat and Row must span awaits in both final copies, restore parent and handled errors, clear only the live suffix, route replacement exceptions, cancel superseded pending returns. Keep row zero escaping. Add wrapped-yield event and preserve any failure before handoff.
* In validation/control.py check, _Simulation and _Resume reconstruct kind, point cover, case numbering, line, field order, release order, handler nesting, both exits and empty result from L2 independently. Check installation failure sees the operand, step failure sees no delegate, next retains iterator, no double wrapping, no poll on a delegated repeat, no jump into a C++ initialized scope and no stack-only value live across a case. Validate entry flags and metadata separately in validation/layout.py and operations.py. Mutate each mode, ownership flag, live set, wrap bit, close edge and case target in validation/tests/test_control_plan.py. Route checked records through l4/body.py install/step, grammar/printer and backend/cpp.py (528–550). No new semantic inference in the printer.
* G 625–730 and B 1960–78 are critical. Normal SEND uses am_send if present, next for None on an iterator, otherwise send(arg). Return through END_SEND (B 428). Delegated throw links the outer frame while executing the inner throw. Exact generator **and coroutine** recurse internally. Foreign missing throw injects locally. Failed throw lookup escapes in the caller without advancing. A forwarded value returns directly. StopIteration through throw contributes its value to the suspended expression. GeneratorExit normally closes the delegate first. G 2350–2370 switches this off for the initial async athrow/aclose injection, permitting cleanup awaits. Implement the parameter through recursive calls. Preserve unraisable lookup errors on close.

### Runtime and evaluators

Start lifetime and slot changes in refmodel/objects.py. Share runtime.hpp Generator storage (2422–2458) and generator.cpp resume, LinkedFrame, handled stack and reverse clear. Add distinct Kind and public types in object.hpp, core.cpp, types.cpp, imports.cpp and sizes.cpp. Keep the four frame states plus a delegated-suspension predicate, origin or cached finalizer, hooks-initialized, closed and driver-running bits. New driver objects own their generator and arguments, INIT/ITER/CLOSED, separate throw/close mode. Implement hooks in thread-state-compatible runtime state on today's sole thread. Add every owning edge to traversal, clearing, weakref, resurrection and deallocation. Maintain active errors during warnings. ops.cpp fast next (2643, 2686) must stay generator-only. Add async type-slot lookup and invalidation on type mutation, class subscription, descriptors and pickling failures. Export actual types through _types, keep ABC identity. Replace only delivered call.cpp stops. tools/cpython_names.py type_names should sample the wrapper, default proxy, both drivers, FutureIter, Future/Task and native types with proper cleanup. Regenerate runtime/src/cpython_names.inc, test flags, signatures, docs, slots, weakrefs, sizes and missing-name diagnostics.

* **eval1.** Keep L1 interpretation independent of ANF. Extend _has_yield to a scope-aware suspension test, call/run_generator/gblock/gstmt/gexpr (1033–1218, 1316). Have the interpreter suspend for two distinct requests, await operand and user yield. A real host async def driver awaits the operand, sends the value or throws the exception into the interpreter. A real host async generator driver additionally yields the user value and forwards asend, athrow and close. Pop and restore the logical frame on every transition, including errors, keep handled exceptions and _Carrier across internal generators, distinguish source stop exceptions from evaluator completion. Prefer native host async syntax at protocol boundaries where possible. A driver that delegates to a helper coroutine changes cr_await, so await the original operand in the actual driver.
* **eval2.** Remove function's refusal only where the full body lowers. Generate native async def, yield and await at the operation site. Emit bare return in async generators, preserve unreachable yield and nonlocals. Extend _genexpr_stack and _check_slots (1150–81) to include async kinds. Hand over a temporary before suspension (existing move machinery), verify refcounts with finalizers. A temporary left until the line after await is too late. For modes whose errors and cleanup depend on bytecode, recover native async with/for regions from checked provenance, or use exact protocol operations implementing those errors and drops. Do not re-execute original source as the test oracle.
* Host objects give real protocols, never-awaited hooks and native SEND. Host evaluator frames, carrier exceptions, helper temporaries, source locations, stack depth, scheduling hooks and cyclic GC roots can leak into cr_code, origins, warning sources, traceback chains, inspect locals and lifetimes. Supply logical metadata and source mapping, test internal and escaped observers, refuse uncovered cases by name and count them as open. Neither evaluator proves C++ GC, signal polling or native layout. For library tests lower the whole Python closure, identify reference native bindings explicitly and test native parity separately. Do not let a host asyncio import satisfy a closure gate.

## 3. Library inventory on Linux

### Import and native surface

inventory.py snapshots sys.modules before and immediately after import asyncio under -P -s, before loading the scanner. Appendix B lists each module and lock comparison. The 32 startup entries are separate (D-30). The 116 additions are 48 compiled, 17 mapped, 5 core, 5 shims and 41 absent. The five shims are annotationlib, codeop, asyncio, socket and subprocess. The first two already serve other consumers. The last three stop on name reads. Current threading is compiled over runtime/prelude/_thread.py, contextvars over mapped _contextvars. queue and _queue were **not** imported. The process did load _interpreters.

A second experiment changes only an in-memory Manifest, roots = [asyncio], moving asyncio, socket and subprocess from shim to compiled. tools/closure.py compute_closure (1022–1143) follows classified edges and observed imports. Result in closure.txt is 302 modules, 173 diagnostics including orphaned policies for other roots. This is a workload for reconciliation, not 173 defects. Examples:

* asyncio/__init__.py 45–49 picks unix_events here, yet the trial also follows asyncio.windows_events, _overlapped, _winapi and msvcrt. Prove the sys.platform guard for the pinned target, including the scanner's star-import invalidation rules, or use a reviewed Linux-specific adaptation. Never delete all guarded edges.
* concurrent/futures/__init__.py 8–48 imports _base eagerly, probes _interpreters and binds three lazy pool imports. First-use edges pull multiprocessing, pickle, _interpqueues and their dynamic sites. Keep the _interpreters presence and InterpreterPoolExecutor export. Stage an exact lazy binding that stops on actual unavailable use. Distinguish an unavailable export from a missing module. _base, cancellation exceptions, Future and wrap_future have uses without a worker.
* The existing shims cannot meet import. asyncio/subprocess.py 12–14 reads PIPE, STDOUT, DEVNULL, base_events.py 1759–62 uses defaults, sslproto.py 9–20 reads exception classes. Importing socket requires a subclassable _socket.socket and enum constants (Lib/socket.py 52–59, 219). socket's descriptor passing helpers import array lazily (572, 586). Reconcile optional ssl, fcntl, _asyncio guards deliberately. Re-run with all normal roots and update manifest, reviewed dynamic/omission/replacement sites, tools/shim_names.py, runtime/src/imports.cpp 708–709 and lock together when implementing.
* imports.py built successfully. gen-study ran identically ("done", "[1]"). imports-study.cpp 46 then 49 imports logging then concurrent.futures. CPython prints `logging concurrent.futures`. Compiled gets through logging then exits 70 with `bella: not implemented: importing 'concurrent' (the standard library: step 3b)`. See check-build.txt. No inference that loading _base would succeed once concurrent exists.

Appendix C lists native public names and physical lines of the C translation unit on the pin, including the startup builtins. Private hooks and key class dictionaries are in native.txt. Counts include comments and conditionals, exclude headers and linked libraries. Shared files such as math.integer and _math_integer must not be summed. _io counts its module initializer file, _string the containing unicodeobject.c. These sizes describe source, not a porting rate.

| Missing C facility | Lines, public names | Provision and first requirement |
|---|---|---|
| _asyncio | 4441, 8 | Native extensible Future and Task, FutureIter, callbacks, running loop and registries. See comparison below. |
| select | 2938, 32 | Transcribe Modules/selectmodule.c select_select_impl 279, poll 624, epoll 1613 and construction, mapping, fd close/context management. Preserve timeout conversion, maxevents, errno, interrupted retry and result ordering. Compile Lib/selectors.py. |
| _socket | 9381, 430 | Pin Linux constants, exceptions and subclassable native socket. Split address parsing, fd ownership, calls and buffer handoff. Compile Lib/socket.py including SocketIO over _io. Start with socketpair 6560. Use sock_call_ex 969–1103, accept 3048, connect 3653, recv 3947, send 4627, getaddrinfo 6928. Keep timeout state, conversion before syscalls, noninheritability, detach, ResourceWarning and cleanup on failure. |
| _ssl | 7566, 119 | Full option requires author-approved library, matching runtime version/features, _SSLContext, _SSLSocket, SSLSession, MemoryBIO, error mapping and constants before Lib/ssl.py 103–150. Deferred option needs exact import-time surface or an approved omission. |
| _posixsubprocess | 1364, 1 | fork_exec from the C module, including error pipe, descriptors, signal state and wait semantics. Reuse existing posix_spawn only where Lib/subprocess.py selects it. A constants-only subprocess seam can defer execution. |
| fcntl | 858, 83 | Transcribe constants, descriptor converters, fcntl buffer behavior and ioctl/locks as delivered. subprocess uses F_SETPIPE_SZ for positive pipesize (1903–33). |
| _interpreters | 1687, 28 | Import and names required for pool advertisement. Preserve real values where read. Stop unavailable interpreter operations by name. No subinterpreter needed to run one loop. |
| _queue | 642, 2 | Later pool path. If admitted, native SimpleQueue and Empty, reentrancy, weakrefs, nonblocking and timeout behavior. A wait requiring another thread stops. asyncio.Queue itself uses deque. |

Reuse every other mapped/core row in the appendices subject to differential tests. In particular _heapq (813 lines) already has runtime/prelude/_heapq.py. _signal (2078) already has runtime/prelude/_signal.py and src/signals.cpp 103–125, 386, 490 with ordered wakeup writes. posix.cpp already includes interruptible syscall handling, sendfile (245), spawn and wait (385–477), pidfd_open (687), pipe and blocking (895–910). Test their *Python entry points* with the new users. No second implementations. The C++ placement follows DECISIONS 2026-12-06 lines 2436–38. posix.cpp with prelude/posix.py separates OS primitives and conversions. io.cpp and datetime.cpp model native extensible types, subclasses, exact-type paths and traversal. decimal.cpp and decimal_core.hpp isolate licensed library operations under a prelude. Keep CPython's Python code compiled wherever possible. A prelude exposing a native builtin still owes its descriptors, signatures, errors, GC, tracebacks and type identity.

### Path map

paths.out gives per-phase c_call sets for a real loop, timing, synchronization, socketpair EOF, Unix stream EOF, a pipe, resolver interception and shutdown. It includes probe helpers and timing-dependent poll operations. Profiling cannot enumerate internal C-to-C calls. risks observes SIGALRM and loop shutdown. child profiles actual local process execution under the pidfd watcher and checks all three selectors on a pipe. The TCP, alternative child watcher, encrypted and blocked send branches below are source traces, **not exercised end to end**. No network used. The local sandbox refused a socket send, so the retained socket runs use EOF.

| Path | C calls or slots to cover beyond ordinary Python operations |
|---|---|
| run, Runner, tasks | runners.py 66–154, 170–205, base_events.py 465, 641–724, 1990–2074, selector_events.py 59–149, unix_events.py 60–68. sys hook swap, _asyncio running-loop getters/setter, Task creation/step/wakeup, current/all tasks, contextvars.copy_context and Context.run, _thread.get_ident/locks, signal handlers, pidfd_open probe and close, select.epoll/register/poll/unregister/close, socketpair, detach, fileno, setblocking, recv/send, close. Each turn processes a snapshot of ready handles. Preserve the wakeup socket even on one thread. |
| sleep, gather, wait_for and timeout | tasks.py 449–496, 545, 698–731, 796 onward, timeouts.py 25–170. sleep(0) uses @types.coroutine and bare yield. Positive delay uses Future, time.monotonic/get_clock_info, math.ulp/isnan, _heapq push/pop/heapify and selector timeout. gather uses callbacks, Future subclass, result/exception/cancel and future_add_to_awaited_by/discard. wait_for with nonpositive timeout cancels and waits separately. Timeouts use current_task, cancelling, cancel, uncancel and translate only the matching cancellation. |
| Queues, locks, events, TaskGroup | queues.py 33–310, locks.py 23–227, taskgroups.py. deque, heap operations for priority, _asyncio.get_running_loop, Future creation, set_result, done, cancelled, waiter removal, task cancel counts and exception groups. Exercise contention, cancellation during wakeup and QueueShutDown. No executor. |
| TCP streams, local literal | streams.py 26–89, 180–423, base_events.py 1025–1245, 1540–1680, selector_events.py 160–266, 778–1200. inet_pton, socket, setblocking, setsockopt (including TCP_NODELAY), bind/listen/_accept/connect, getsockopt(SO_ERROR), getpeername/getsockname, fileno, selector register/modify/unregister, recv/recv_into, send, buffered sendmsg, shutdown, close. Transport selects sendmsg by hasattr and os.sysconf at import (33–40). Cover partial writes and drain, cancellation, EOF, backpressure, fd reuse. |
| Unix streams | streams.py 90–115, unix_events.py 223–354. AF_UNIX, path or supplied socket, stat/unlink and bound-path cleanup, same selector and transport. No pool. |
| loop.sock_* | selector_events.py 371–728. sock_recv, recv_into, recvfrom, recvfrom_into use corresponding socket methods. sock_sendall retries send with memoryview slices. sock_sendto calls sendto. sock_connect uses connect then SO_ERROR. sock_accept uses accept and setblocking. Register only pending work, unregister on cancellation. sock_sendfile uses fileno/fstat, posix.sendfile and position repair (unix_events.py 355–458). |
| pipes and children | unix_events.py 190–221, 489–871, 884–959, Lib/subprocess.py 1903–2089. fstat, set_blocking, read/write, close, selector readiness, pipe, dup, fcntl, posix_spawn or _posixsubprocess.fork_exec, pidfd_open plus waitpid/status conversion, kill. child observed fork_exec, pidfd_open, epoll registration, waitpid and waitstatus_to_exitcode for a local interpreter printing one line, with one active thread after completion. Process watcher choice below. |
| signals | unix_events.py 84–180, Modules/signalmodule.c 264–343, 720 onward. set_wakeup_fd, signal, siginterrupt, byte in socket, recv, queued handle. epoll_wait EINTR calls PyErr_CheckSignals then retries with remaining deadline (selectmodule.c 1678–95). Separate Python signal handler from later loop callback. |
| TLS | base_events.py 204–207, 1085–1113, 1227, 1326–38, 1569–81, 1693–1701, unix_events.py 223–292, streams.py 399, sslproto.py 9–58. Client ssl=True or context, server context, accepted socket with TLS, start_tls and StreamWriter.start_tls need SSLContext, wrap_bio, MemoryBIO, handshake/read/write/unwrap, SSL errors, certificate and peer operations. Even plaintext checks ssl.SSLSocket if ssl imported. Keep argument errors before the unavailable operation. Never downgrade. |

### Which arguments reach threads

The boundary is the actual executor operation. Preserve preceding validation and argument evaluation. paths intercepts before submit, including direct numeric getaddrinfo.

* base_events.py 889–946 and threads.py 26. run_in_executor(None, f, ...) obtains or constructs the default ThreadPoolExecutor and submits. to_thread(f, ...) copies context and reaches this when awaited. A supplied executor uses its submit, which need not create a thread. Question 100 says the executor stops by name. Decide the explicit custom-executor case in §5. set_default_executor checks type. shutdown_default_executor returns immediately with no default, otherwise starts a joining thread (600–615). call_soon_threadsafe itself uses a lock and wakeup, including calls by the asyncgen hook. It must work on one thread. run_coroutine_threadsafe schedules using concurrent.futures.Future, it does not itself start a worker.
* loop.getaddrinfo(host, port, ...) and getnameinfo(sockaddr, flags) always take this path, even numeric. Other callers go via _ensure_resolved (1520–1537) and _ipaddr_info (102–157). Shortcut requires inet_pton, host other than None, proto 0/TCP/UDP, STREAM or DGRAM, family accepting the literal (UNSPEC tries IPv4 then available IPv6). None or empty text/bytes port maps to zero, otherwise int(port) must work. Bytes host uses IDNA decode. Even the ASCII bytes literal in paths added encodings.idna, stringprep and unicodedata. The first two are absent from this manifest. Lib/encodings/idna.py 3–4 uses ucd_3_2_0 which runtime/prelude/unicodedata.py already exports. A zone '%' goes to resolver. Flags alone do not force resolution. Invalid input may fail during decoding/conversion first.
* open_connection/create_connection when host or port supplied resolves remote then optional local_addr. start_server/create_server does so per host, including wildcard None with a port and empty string converted to None. A supplied valid connected/listening sock without host/port skips it. A list containing one unresolved host still reaches the pool. Literal 127.0.0.1 with numeric port passes. "localhost", service "http" and ::1%lo go to the pool. Happy Eyeballs uses the resulting records.
* create_datagram_endpoint (1386–1475) checks local_addr and remote_addr separately for IP pairs. Supplied socket, addressless explicit family and AF_UNIX use separate branches. sock_connect resolves AF_INET/AF_INET6 only (626–649). Unix stream paths, numeric connections, accept and existing fd I/O need no worker. sock_sendto does not call loop.getaddrinfo. A socket API that parses a hostname itself can do synchronous libc resolution (socketmodule.c 1177–1318). Do not turn that into an executor call or vice versa.
* sock_sendfile and transport sendfile fallback readinto goes to the default executor (base_events.py 970–986, 1301–15), including transports unable to use native sendfile. Preserve native success and fallback=False errors. unix_events.py 1012 probes pidfd support. The probe loop chose _PidfdChildWatcher. On failure _ThreadedChildWatcher starts a thread per child (934). Stop any unsupported child path before creating a child. Do not select a different watcher silently.

### _asyncio routes and cost

tasks compares public C classes and private Python classes in the same accelerator-enabled process. pure runs the same script with sys.modules["_asyncio"] = None before import. debug sets PYTHONASYNCIODEBUG=1 separately.

* C classes report _asyncio. Fallback classes report asyncio.futures and asyncio.tasks. Both admit subclasses. In the mixed run the Python Task does not derive from the public C Future. Instances of the base C Future lacked a visible __dict__ in this probe. A Python Future had one. Pending Future and the eager completed Task repr agreed (`<Future pending>`, `<Task finished name='fast' result=17>`). Subclass result override ran. Check callback repr and source locations separately.
* Future.__await__ yields FutureIter versus generator. futures shows different release timing. Eager tasks execute in a copied context before returning, finished eager get_coro() is None. A pure or C child sees itself, while mixing _PyTask with C current_task sees the parent on eager entry and None on deferred entry. tasks.py 256–273 uses _py_swap_current_task while 1139 installs native queries. Never mix those registries as a shortcut.
* A suspended get_stack showed only child. On exception the C traceback was run, child, result. Pure added __await__, __wakeup, result and __step_run_and_handle_result frames, also visible in get_stack. A 2682–2735 delegates stack handling to base_tasks.py 34–67. A saved traceback changes object lifetimes too.
* **Recommended C++** (roughly 9–14 engineer-days for accelerator work and focused tests, excluding loop integration). Transcribe A 500–905, 1802–2069, 2313–2650, 3067–3609, 3610–4055. Include pending callback storage and context capture, FutureIter, exact fast paths versus subclass dispatch, CancelledError chaining, awaited-by edges, enter/leave/swap, weak scheduled and eager task registration, task wakeup and GC. Preserve import cycles and public/private aliases.
* **Prelude transcription** (estimate 7–11 days for algorithms, then 4–8 for native support). A C++ shell still has to own types, slots, iteration, references and frame boundaries. Pure prelude frames alter observable exceptions. Accept only with those gaps closed or registered.
* **Pinned Python classes** (estimate 2–4 days for wiring and difference tests). Use the entire fallback consistently. Requires explicit decisions covering module/type, iterators, state, callbacks, traceback, lifetime and private names, not merely a different repr. Low initial cost does not meet the current exactness requirement alone. Estimates are planning judgments, not timings.

## 4. Increments and gate

Proposed IDs follow the current C-3-126, C-7-114 and C-9-27 tails. Reserve them with the integrator before landing. Days are focused engineer-day estimates per row including its tests, excluding slot waits, review, third-party approval and the threaded milestone. A row is one work assignment. For multi-leg rows land intermediate implementations behind the existing refusal until all applicable paths work.

**Common acceptance for every row.** First write the named typed case in conformance/cases and record only its exact prefix on the pin. Use ASCII structured events, returned data, exception classes, cause/context, states and finalizer order. Keep diagnostics that depend on built-in exception text in separate differential unit tests. Early async cases define a tiny scheduler in the case. Its ready deque holds (driver, action, payload), advances send(None) first, records yielded tokens, requeues sends or throws from a fixed script, takes StopIteration.value as result and closes outstanding drivers in finally. Use an object whose __await__ yields a token and receives a reply. Drive async generator method awaitables the same way. No asyncio import in language or descriptor cases.

For each row X add pipeline/tests/test_async_X.py and sibling .txt programs comparing entire reference and compiled runs (stdout, stderr and status), with generated permutations for repeated patterns. The last column names additional assertions. Run the exact case against the same recorded reference on **eval1, eval2 and compiled** with the harness and pipeline/l1/run.py, pipeline/l2/run.py, val/wcase.py respectively. Run checked layout on the compiled leg and mutation tests for plan changes. Preserve expected named refusals in separate negative tests, never as positive passes. A pending leg stays explicitly red until its dependency lands. For library rows use whole-closure evaluator mode and prove loaded modules' provenance. Run strict cold case mypy, lint, focused wtest including nearby generators/control and verify names/closure when touched. Check disk before builds. Corpus and target checks belong to integration.

Path key used in the table (all proposed new files follow neighboring modules):

* F = pipeline/l1/{frontend,grammar,pretty,wf,eval1}.py and pipeline/passes/spec.py declarations where needed. N = pipeline/l2/{grammar,lower,resolve,lifetimes,views,wf,pretty,eval2}.py and pipeline/typevocab.py.
* M = pipeline/l4/{layout,control,frames,body,operations,unit}.py, pipeline/backend/cpp.py and validation/{layout,control,operations}.py plus validation/tests. G = runtime/include/bella/{object,runtime}.hpp, runtime/src/{generator,core,types,ops,imports,sizes}.cpp. Apply refmodel/objects.py first for lifetime, lookup or GC changes.
* R(name) = runtime/src/name.cpp and its runtime.hpp declarations, core registration and build list. For each new native surface include tools/cpython_names.py and generated runtime/src/cpython_names.inc. P = manifest.toml, closure.lock.json, tools/{closure,shim_names}.py and corresponding runtime/shims, imports.cpp and runtime/src/call.cpp stops. H = existing or new runtime/prelude module named in the row. When a library needs no adaptation the case and tests are the changes. No edits to the pinned library.

| X | Case first and scope | Needs | Files | Days | Specific tests |
|---|---|---|---|---:|---|
| L1 | C-3-127 coroutine definition, call, return and reuse without await | author kind choice | F N M G | 2 | flags, argument failures, dead returns, send/close/throw states, mutation of finished edges |
| L2 | C-3-128 await a custom token and native child | L1 | F N M G | 2 | nested results, identity, conversion failures, ownership at first SEND |
| L3 | C-3-129 throw and close into delegation | L2 | G M, eval1.py | 1.5 | generated delegate × throw/lookup/close × nested finally, traceback, recursion |
| L4 | C-7-115 types.coroutine and legacy yield from | L2, E-02 route | G P, types adaptation, eval1.py | 1.5 | decorator before/after old instance, non-function wrapper and code flags |
| L5 | C-9-28 unawaited warning and origin | L1 | G, call.cpp, warning path, both evaluators | 1.5 | saved source, gc cycle, warning-as-error, creation stack and depth reset |
| L6 | C-3-130 async with | L3 | F N M, ops.cpp | 1.5 | descriptor order, missing method, exception triple, suppression, target failure, nested exits |
| L7 | C-3-131 async for over a user iterator | L3 | F N M, ops.cpp | 1.5 | lost slot, wrapped cause, else and every abrupt edge, exception-state observations |
| L8 | C-3-132 async generator and asend | L3 | F N M G | 2 | wrap bit, asend value, running versus suspended, stop translation |
| L9 | C-3-133 athrow and aclose | L8 | G, eval1.py | 1.5 | delayed reuse, cleanup await, overlap, malformed triples, driver close/throw |
| L10 | C-7-116 aiter and anext | L8 | G, call.cpp | 1 | default, raw bad result, next/send/throw/close, proxy release |
| L11 | C-9-29 hooks, warnings, cycles and exit | L5 L9 L10 | G, call.cpp, warning and shutdown paths | 2 | firstiter failure, cached finalizer, resurrection, abandoned driver, subprocess capture of interpreter exit |
| L12 | C-3-134 async genexpr | L7 L9 | F N M | 1.5 | eager outer side effect, .0, walrus, await in sync clauses, unstarted close |
| L13 | C-3-135 eager async comprehensions | L12 | F N M | 2 | list/set/dict matrix, awaits in filters/key/value, shadow restoration, no extra visible frame |
| L14 | C-7-117 inspect state, code and approved frame views | L11 L13 | G, inspect adaptation, both evaluators | 1.5 | state transitions, held frames, locals, trace, origin and repr |
| D1 | C-7-118 select.select | independent | R(select), P | 1 | pipe ready/error/timeout, duplicate fds, fileno exceptions, EINTR |
| D2 | C-7-119 poll | D1 | R(select) | 1 | register/modify/unregister, invalid fd, cancellation, timeout rounding |
| D3 | C-7-120 epoll and selectors | D2 | R(select), P | 1.5 | masks/maxevents, fromfd, close, fallback choice, raising and returning signals |
| S1 | C-7-121 socket type, constants and pair | independent | R(socket), P | 2 | subclass, defaults, timeout, fd adoption, detach, weakref, noninheritability |
| S2 | C-7-122 socket byte operations | S1 | R(socket) | 2 | recv/into, send/all, buffers, partial progress, shutdown, EINTR and timeout |
| S3 | C-7-123 INET address conversion | S1 | R(socket_address), P | 1.5 | IPv4/v6, flow and scope, inet_pton/ntop, service/port, IDNA gate |
| S4 | C-7-124 TCP listener and connect | S2 S3 | R(socket) | 2 | accept, connect_ex, SO_ERROR, sockopts, races, interrupted cleanup |
| S5 | C-7-125 Unix and datagram addresses | S2 S3 | R(socket_address), R(socket) | 1.5 | abstract vs pathname bytes, recvfrom/into, sendto, path cleanup |
| S6 | C-7-126 vectored transport output | S5 | R(socket), P | 1.5 | sendmsg iov limits and release, unsupported ancillary data, SocketIO and makefile |
| I1 | C-7-127 concurrent.futures import and Future | independent | P, _interpreters import surface | 1.5 | logging first, lazy pool names, cancellation and no worker |
| I2 | C-7-128 subprocess constants and fcntl | independent | P, R(fcntl) | 1 | values and descriptor conversion, named spawn stops before effects |
| I3 | C-7-129 approved ssl import boundary | author SSL choice | P, approved ssl surface | 1.5 | plaintext type checks and TLS stop without downgrade |
| I4 | C-7-130 asyncio import and Linux closure | I1–3 D3 S6 L4 L6–11 | P, tools/tests/test_closure.py | 2 | guard proofs, dynamic edges, construction without pool, accelerator stops until provided |
| A1 | C-7-131 running loop, contexts and registry | I4 | R(asyncio), P | 1.5 | no-loop, nesting, pid reset, weak task collection, enter/leave mismatches |
| A2 | C-7-132 Future state and callbacks | A1 | R(asyncio_future) | 2 | ordering, errors, cancelled, pending finalizer, subclass, contexts |
| A3 | C-9-30 FutureIter and awaited-by | A2 | R(asyncio_future) | 1.5 | double await, blocking bit, invalid transitions, weakrefs, saved exception |
| A4 | C-7-133 Task step and wakeup | A3 | R(asyncio_task) | 2 | first scheduling, foreign loop, bad yields, self-await, result and error chains |
| A5 | C-7-134 cancellation and task state | A4 | R(asyncio_task) | 1.5 | multiple cancels, uncancel, waiter failure, GC, destructor diagnostics |
| A6 | C-7-135 eager tasks and stacks | A5 L14 | R(asyncio_task), P | 2 | nested swaps, repr, subclass, graph and approved stack boundary |
| B1 | C-7-136 Runner and sleep | A6 | P, R(asyncio), H(_contextvars) if needed | 1.5 | zero delay, timers, repeated runs, loop shutdown, SIGINT, debug toggles |
| B2 | C-7-137 gather, wait_for, timeouts and TaskGroup | B1 | R(asyncio_task), tests | 1.5 | fixed ready order, timeout None/zero, cancellation races, ExceptionGroup |
| B3 | C-7-138 queues, events, locks and semaphore | B1 | tests, H(_heapq) if needed | 1 | FIFO wake/cancel, shutdown and priority, barrier/condition cancellation |
| B4 | C-7-139 pool and resolver boundary | B1 | P, base_events adaptation | 1 | literal and prebound success plus negative exit-70 argument matrix, sendfile fallback |
| B5 | C-7-140 low-level loop sockets | B4 | R(socket), R(select) | 1.5 | full sock_* matrix, cancellation, UDP, fd reuse, native sendfile |
| B6 | C-7-141 TCP and Unix streams | B5 | R(socket), H(_io) if needed | 2 | half-close, pressure, split frames, server lifetime, cleanup on cancel |
| B7 | C-7-142 pipes and signal wakeup | B1 | R(select), R(signals), R(posix) | 1.5 | pipe pause/resume, handler replacement, wakeup under EINTR, fd cleanup |
| B8 | C-9-31 runner shutdown and debug origins | B1 L11 | R(asyncio), G, diagnostic adapters | 1.5 | pending generator finally awaits, hook restoration, weak set, errors at shutdown |
| T1 | C-7-143 deterministic easy driver kernel | B2 B3 | targets/ new driver, targets.toml | 1 | both seeds, closure, exact bytes and zero leaked tasks |
| T2 | C-7-144 tricky driver kernel | T1 B4–8 | targets/ second driver and lock | 1.5 | backpressure and cancellation transcripts, no worker, closure diff |

**Dependency cautions.** I4 is a staging checkpoint. Predeclare exactly the required accelerator classes and names with stopped operations for A1–A6, or keep I4 red until A6. Do not ship a fallback import as parity. Include reviewed scanner support for entry points before lifting shims. Stub-free integration must not import inaccessible SSL classes or unsupported subprocess names on successful plaintext paths. Early L1 needs basic wrappers and a named stop for unimplemented warning paths. L2/L3 in the step table must work with a hand driver before B1. If a syntactic form appears in the closure before its row, keep P-1 and advance that dependency.

Parallel tracks after agreeing headers are F/N, generator runtime, select, socket address conversion and scanner fixtures. Respect file ownership within a row. One integrator owns public headers, kind tables, PassSpecs in shared files, build registration, names, shims and locks. D1–3 and S1–6 work in separate new .cpp files. S3 can follow S1 beside S2. Reserve the shared S3 and S5 address unit for the same owner. I1–3 can prepare separate fixtures while a single session serializes P. L6/L7/L12/L13 share frontend and must serialize. A rows can prepare independent oracle tests but share registration and need ordered integration. B2/B3/B4/B7/B8 can run in separate worktrees against B1 with one owner per runtime fix. Tests can be authored concurrently, builds still obey the slot.

**Optional scope needs separate rows before claiming it.** If the author includes subprocesses, first C-7-145 spawn selection and fd maps (I2, R(posix), P, 2 days), C-7-146 fork_exec and error pipe (145, R(posixsubprocess), 2), C-7-147 watcher and communicate/cancel (146 and B7, P, 2). Test child failure, reaping, descriptor leaks and the no-pidfd stop. TLS needs licence clearance first. Then C-7-148 version/constants and errors (R(ssl), P, 2), C-7-149 MemoryBIO (148, R(ssl_bio), 2), C-7-150 contexts and certificate policy (149, R(ssl_context), 2), C-7-151 handshake/read/write and shutdown (150, R(ssl_socket), 2), C-7-152 transport integration (151 and B6, P, 2). These are initial slices, not estimates of complete ssl parity. Verify both successful and failing offline fixtures and keep remaining operations named. Additional address families, an unrestricted queue or full frame access each require a new scope estimate.

### Gate to measure

1. Freeze the accepted surface and list of case IDs, record individually, then require zero diffs and zero applicable refusals in every row on all three legs against pinned stdout, stderr, status and structured effects. Count expected negative stops separately by exact name and exit 70, including attempts inside except BaseException. Re-run the generator/cleanup/control suites and ordinary baselines in integration. Report checked-layout and mutation results. No baseline deletion.
2. Compare the 95 distinct asyncio.__all__ names in Appendix B, attributes, import-star identities, public class dictionaries, descriptors, exception ancestry, method signatures and dir (including deprecated dynamic lookups and policy behavior). closure.txt includes submodule namespace and locally defined type snapshots. Require a disposition for every name including private acceleration hooks and a positive behavior test or exact agreed stop for each public operation. Zero unexplained names, dynamic imports, closure errors or shim accesses. Test both direct and re-exported calls. Report optional exclusions separately. Existing runtime name verification alone cannot certify Python re-exports.
3. Choose one easy and one tricky pure-Python application. Run whole closures in isolated processes with two seeds, fixed input, controlled cancellation and timeouts only as watchdogs. Compare complete output and exit, sorted by input key where order is unconstrained. Check all tasks accounted for, no pending callbacks holding data after close, no leaked fds, no unraisables or unexpected warnings and zero executor entries. Record closure additions, counts of compiled lines and any reached refusals. Use targets/run_targets.py conventions and target closure tooling. No speed threshold invented. Measure wall time separately on a quiet machine.
4. Integration owner runs the existing full checks, corpus and targets before any gate claim. CPython test_asyncio is a later option only with the author's permission. This study ran no such suite.

| Candidate | Reproducible work | Predicted incremental imports over asyncio |
|---|---|---|
| Easy A, recommended | JSON lines through bounded worker queues, TaskGroup, per-request ContextVar and ordered results, fixed malformed row | json, json.decoder, json.encoder, json.scanner, _json |
| Easy B | CSV batch with duplicate groups, Event start, Lock counters and gather, deterministic totals | csv, _csv |
| Tricky A, recommended | Length-framed echo service on 127.0.0.1 port zero, split reads and drain, two clients, explicit cancellation after an Event, digest by request index with simple integer checksum | struct, _struct |
| Tricky B | Unix socketpair stream multiplexer with async generator, contextlib.aclosing, one peer ending early, error propagation and finally that awaits | contextlib already present, no additional direct import |

targets.py measures the extra import statements only, in sequence. These disjoint additions are already in the manifest. They are hypotheses for finished driver closures. Runtime lazy paths, including codecs, must still be measured. No third-party dependency or external service is needed.

## 5. Questions for the author

The table gives source fragments and the relevant use counts from Appendix A. These are decisions requested, not edits to the spec or the register. A narrower surface needs explicit wording and named stops. A different observable requires the author's deviation and lint disposition before acceptance.

| Decision | Mechanism and evidence | Options and recommendation |
|---|---|---|
| Milestone wording | Spec lines 52, 144–146 and 161 still say [P2+] including the P-1 sentence about running a coroutine. 178/2 coroutine defs and 156/10 awaits. | Split the language, single-thread concurrency, network and process rows with explicit sublimits, or wait to promote each entire row. Recommend splitting. Keep real threading, pools, os.fork, multiprocessing and wider networking separate. Review P-2's four-type adaptation independently because frame-locals proxy remains excluded. |
| L2 shape and machine | C 5482 `GET_AWAITABLE, 0` versus 2204 `GET_ANEXT`. 156/10 awaits against 2/1 async for. G 1118 `_Py_MakeCoro` creates related but distinct types. | One Await with reason and special next acquisition or explicit GetANext plus ready-iterator delegation. Prefer the former, with one validated conversion per site. Use separate public kinds over shared Generator storage, or a common base with specialized tails if ordinary generator size matters. Measure ordinary generator allocations before selecting the layout. |
| Suspending comprehensions and natural end | C 2226 `END_ASYNC_FOR`, 5048 `outermost->is_async ? GET_AITER : GET_ITER`. No async comprehension hits here. | Expand to existing structured loops with a checked end edge or add a new loop-end op. Prefer reuse when handler state and lifetime cuts can be proved. Inline eager forms, retain the genexpr factory. Avoid synthetic frames. |
| Evaluator fidelity | eval1.py 1215 `yield from inner`, 1337 refused driver. cr_await 2/0, cr_origin 2/0. | Interpreter requests plus host async drivers, or a separate host code generator for L1. Prefer requests for independent checks. Require mapped origins, warnings and traces. If an observer still exposes a helper, keep the leg explicitly open or decide a documented evaluator limitation. |
| Legacy generator decoration | Lib/types.py 326 `func.__code__ = co.replace(co_flags=co.co_flags \| 0x100)`. E-02 excludes replace, runtime/src/types.cpp 2512 refuses assignment under E-07. tasks.py 698 uses @types.coroutine at import. coroutine 5/0, CO_ITERABLE_COROUTINE 2/0. | Private adaptation restricted to this stdlib operation or broader code replacement. Recommend the private route, minting a new immutable metadata record with identical entry and changed flags for this function only. edges proves prior objects retain old code. No general bytecode API. |
| Frames, stacks, graph and diagnostics | base_tasks.py 38 `f = task._coro.cr_frame`, 54 walks f_back. coroutines.py 110 reads f_lineno even for repr. graph.py 155 uses sys._getframe. cr_frame 8/0, ag_frame 3/0, get_stack 6/1. E-02 excludes frame attributes and already documents lifetime differences. | Extend opaque identity-preserving frame handles plus trusted internal snapshots for repr/debug, or admit a defined public frame subset and native traversal, or stop stack/graph operations explicitly. Prefer opaque stable handles and internal source-map reads, with explicit public attribute/graph limits. Do not return an empty stack for an active task. A held handle must retain locals. |
| Accelerator | futures.py 478 `Future = _CFuture = _asyncio.Future`. Task 8/0, Future 21/2, current_task 23/0. tasks, pure and futures show mixed identity and different traceback and death points. | C++, a native-backed prelude, or fallback with registered differences. Recommend C++ as costed in §3. No partial mixing of registries. |
| Select and socket scope | Lib/selectors.py 596 `_can_use('epoll')`, selector_events.py 33 `hasattr(socket.socket, 'sendmsg')`. select 105/4, poll 38/0, epoll 1/0, AF_INET 20/4, AF_INET6 14/0, AF_UNIX 18/2, AF_PACKET and AF_NETLINK 0/0. | Full Linux mapping or explicitly staged operation/family matrix. Recommend all three Linux selectors, socketpair, INET/INET6/UNIX stream and datagram paths, nonblocking buffers and vectored writes, named stops for unimplemented families, raw protocols and ancillary paths. Preserve constants and actual attribute tests. Never pretend epoll is unavailable merely to select a simpler loop. |
| Resolver and explicit executors | base_events.py 941 `return await self.run_in_executor(`, 903 `executor.submit(func, *args)`. getaddrinfo 8/0, getnameinfo 1/0, run_in_executor 5/0. paths intercepts even numeric direct resolution. boundary demonstrates a custom submit on this very thread with no default created. | Stop the whole executor API as Q100 suggests or permit explicit synchronous custom executors until an operation needs threads. Recommend the stated stop for this increment unless narrowed by the author. Preserve literal-IP and already-open socket paths. A synchronous substitute for default DNS changes cancellation, ordering and context. Defer that path to threads. |
| IDNA and D-20 | base_events.py 136–143 `host.decode('idna')` even for numeric bytes, seen in paths. getaddrinfo 8/0, AF_INET 20/4. The phase-1 codec list excludes IDNA. | Widen section 7 and D-20 for encodings.idna and stringprep or retain the existing missing-codec behavior and qualify byte-host support. Recommend admitting the pinned codec and its dependencies in S3, with cases for non-ASCII, bytes, decoding failures and numeric shortcuts. |
| SSL | sslproto.py 20 `SSLAgainErrors = (ssl.SSLWantReadError, ssl.SSLSyscallError)`. ssl 57/0, SSLContext 20/0, start_tls 1/0. _ssl loaded on this pin. docs/licences L-07 concerns _hashlib, no general SSL clearance. | Approve exact backend and version, an explicit import-only subset with real consulted classes and named construction stops, or a D-20-style omission that changes imports and errors. Recommend the subset now if exact for approved paths. Otherwise ask for an omission or bring TLS forward. Never link an unapproved provider or silently use plaintext. |
| Children, fcntl and watcher | unix_events.py 65 `if can_use_pidfd()`, 934 `threading.Thread`. create_subprocess_exec and shell each 0/0, but import immediately needs constants. tasks saw pidfd. | Constants and named stops or pidfd-supported spawn/exec with fork_exec mapping. Recommend constants first, pipes now, process creation separately authorized. Stop before child creation where the watcher requires threads. |
| Import closure and pools | concurrent/futures/__init__.py 20 `lazy from .process import ProcessPoolExecutor`, 41 `import _interpreters`. 41 new missing imports, 302 trial modules, ThreadPoolExecutor 3/1 and _interpreters 23/0. tools/closure.py 596–597 forgets public bindings under unknown relative stars. | Strengthen export proof and model lazy stopped bindings or use narrow reviewed source adaptations. Prefer proof for Linux, an explicit stopped pool surface for first-use bindings, preserving dir and the InterpreterPoolExecutor export. No global weakening of closure validation. |
| Debug and environment | coroutines.py 12–13 `bool(os.environ.get('PYTHONASYNCIODEBUG'))` under flag tests. Literal 1/0, get_debug 37/0. tasks/debug show default False/True and explicit False wins. boundary debug=True gives depth 10 then restores 0. Changing the live setting from empty to "0" to "1" gives False, True, True. | D-18 speaks of startup variables. This is a library read. Recommend honor the live environment including nonempty "0", keep dev_mode under D-18, implement debug stack capture internally, decide whether to clarify wording. Alternative ignoring the library variable requires explicit difference. |
| Collection and exit | G 118–126 `PyObject_CallOneArg(finalizer, self)`, base_events.py 564 `self.call_soon_threadsafe(self.create_task, agen.aclose())`. set_asyncgen_hooks 2/0, shutdown_asyncgens 1/0. life, exit and risks distinguish GC, process exit and Runner. | Preserve explicit Runner close, synchronous fallback and cached callbacks at process exit using existing shutdown stages. No automatic new loop or draining a closed loop. If independent garbage order or warning attribution differs, decide a narrow deviation only after repeated observations. No general exemption requested. |
| Specialization and recursion | Python/specialize.c 2785 `specialize(instr, SEND_GEN)`. Same 156/10 await sites, D-17, D-25, D-45 and D-60 already relevant. | Use semantic operations with measured polls and frame charges. No new deviation on present evidence. If the differential sweep finds a repeat-dependent observable, bring its cold/hot transcript to the author before registering or emulating it. |
| Measurement and priority | __all__ has 95 distinct entries, four driver import deltas in targets.out. open_connection 0/0 by spelling and start_server 5/3. | Approve the surface, assignment order and gate or choose different drivers, scope and performance measurements. Recommend Easy A and Tricky A plus a Unix case. Keep any unrelated phase-4 speed bar with the author. |

## 6. Risks to retire before closing

| Risk | Reproduction and failure criterion |
|---|---|
| Close and exception ownership | life and holds. Check delegated value dies before outer finally, retained trace/frame defers locals, completed driver owns generator, default proxy order, no duplicate cleanup. Repeat generated combinations of return, exceptional exit, injected error, cancellation and nested finally. |
| Unawaited warnings | life, edges, exit. Count warnings at the deletion statement versus after collect. Capture source and origin separately, since recording changes lifetime. Check closed fresh, wrapper, failed bind, method INIT, warning filters and teardown with stderr merged. |
| Hook during collection | life caches a hook then replaces sys hooks, keeps the object in the hook, observes weakref death and drives aclose later. holds raises from the finalizer. A second firstiter, retained weakref or lost unraisable is a failure. Compare acyclic and cyclic runs separately. |
| Runner vs interpreter exit | risks prints start close, end close and AGEN_CLOSED even with a strong owner. exit uses saved os.write so late callbacks still report. Here main, atexit, exit hook, finally, then a sys-line-zero warning. Python/pylifecycle.c 1938, 2480–2519 separates module clearing from collections. Do not require an invented ordering across arbitrary independent objects. Repeat in fresh processes. |
| Throw linkage and traceback | delegate directly sees a failed foreign throw lookup leave the leaf CORO_SUSPENDED. Through outer the outer frame unwinds, its last reference can close the leaf, and traceback names are module, outer, throw. risks gives module plus three branch frames and leaf. tasks and pure expose extra fallback frames. Test cause/context and lines before and after resumption. |
| Recursion and segmented stack | risks at limits 60 and 150 counted exactly 60 and 150 traceback entries for depth 200 on both calls. Sweep smaller depths around each boundary, native, legacy and custom await, deep throw and close. A helper frame must not consume a Python entry or change the traceback. |
| Interrupted waits | risks arms ITIMER_REAL while EpollSelector waits, with wait_for watchdog. Require callback completion and descriptor restoration, no assertions on elapsed time. Add blocked epoll/poll/select tests where handlers raise, return, or fill the wakeup socket. Recompute remaining time on retry. Account for D-24/25 and require exact build checks. |
| Thread escapes | paths intercepts before submit and boundary uses an explicit same-thread executor. Test positive numeric shortcuts and negative hostname, wildcard, service, direct resolver, fallback sendfile and shutdown paths. A silent blocking lookup on a pool path, even if it gives the same answer, fails. |
| Lifetime differences hidden by passing results | hot, futures and agen. Compare sequences, weakref callbacks and reusable continuation after await. A matching final scalar alone misses each failure. |

### Reproduction notes

Run from the root with PYTHONHASHSEED=0. Use `.venv/bin/python -P -s val/w65/census.py` for counts.txt and the same invocation of inventory.py for closure.txt and native.txt. inventory.py only changes an in-memory manifest. replay.sh refreshes the probe transcripts, including the pure and debug variants. paths profiling is illustrative, its exact set can depend on timer progress. After updating counts and inventory run `.venv/bin/python -P -s val/w65/appendices.py` to validate totals and regenerate the appendices. The two evaluator commands are `.venv/bin/python pipeline/l1/run.py val/w65/stage.py` and the L2 equivalent. For the only compiled experiments check free space first, then `BELLA_ORACLE=off .venv/bin/python val/wbuild.py study val/w65/gen.py val/w65/imports.py`. Run each .py on the reference and the matching -study binary. All estimates and IDs above are proposals. The gate is unrun. For focused tests keep the existing pipeline/tests/test_generators.py, test_generator_close_order.py, test_control_compiled.py and validation/tests/test_control_shapes.py beside the new modules.

## Appendix A. Installed source counts

The columns are site, stdlib and packages. Spelling counts are proxies as explained in §1.

```text
site stdlib packages
files 798 1193
coroutine def 178 2
async generator 5 1
Await 156 10
AsyncFor 2 1
AsyncWith 10 1
async ListComp 0 0
async SetComp 0 0
async DictComp 0 0
async GeneratorExp 0 0
await in ListComp 0 0
await in SetComp 0 0
await in DictComp 0 0
await in GeneratorExp 0 0
def __await__ 2 0
def __aiter__ 5 0
def __anext__ 5 0
def __aenter__ 10 0
def __aexit__ 10 0
send 61 44
throw 6 1
close 545 94
__await__ 2 0
__aiter__ 2 0
__anext__ 0 0
__aenter__ 2 0
__aexit__ 3 0
cr_await 2 0
cr_frame 8 0
cr_running 2 0
cr_code 6 0
cr_origin 2 0
cr_suspended 1 0
cr_state 1 0
__name__ 813 503
__qualname__ 97 35
coroutine_wrapper 0 0
CoroutineType 6 0
AsyncGeneratorType 3 0
coroutine 5 0
CO_ITERABLE_COROUTINE 2 0
asend 1 0
athrow 2 0
aclose 5 0
ag_await 1 0
ag_frame 3 0
ag_running 0 0
ag_code 3 0
ag_suspended 0 0
ag_state 1 0
aiter 0 0
anext 2 0
get_asyncgen_hooks 1 0
set_asyncgen_hooks 2 0
get_coroutine_origin_tracking_depth 1 0
set_coroutine_origin_tracking_depth 2 0
isawaitable 4 0
iscoroutine 12 0
iscoroutinefunction 14 11
isasyncgen 1 0
isasyncgenfunction 2 7
getcoroutinestate 0 0
getasyncgenstate 0 0
getcoroutinelocals 0 0
getasyncgenlocals 0 0
StopAsyncIteration 11 0
StopIteration 79 16
RuntimeWarning 19 1
repr 283 201
RuntimeError 231 63
GeneratorExit 11 1
asyncio 12 2
Task 8 0
Future 21 2
_asyncio 4 0
_PyTask 1 0
_PyFuture 6 0
eager_start 2 0
current_task 23 0
get_stack 6 1
print_stack 3 0
run 92 62
sleep 34 15
gather 5 0
wait_for 4 0
timeout 348 55
Queue 31 27
Lock 40 10
Event 56 12
create_task 11 0
TaskGroup 0 0
shutdown_asyncgens 1 0
open_connection 0 0
start_server 5 3
open_unix_connection 0 0
start_unix_server 0 0
create_connection 13 0
create_server 3 0
create_datagram_endpoint 0 0
getaddrinfo 8 0
getnameinfo 1 0
to_thread 0 0
run_in_executor 5 0
sock_connect 3 0
sock_sendto 0 0
sendfile 11 0
sock_sendfile 2 0
create_subprocess_exec 0 0
create_subprocess_shell 0 0
add_signal_handler 0 0
ssl 57 0
SSLContext 20 0
start_tls 1 0
select 105 4
poll 38 0
epoll 1 0
AF_INET 20 4
AF_INET6 14 0
AF_UNIX 18 2
AF_PACKET 0 0
AF_NETLINK 0 0
set_debug 2 0
get_debug 37 0
PYTHONASYNCIODEBUG 1 0
capture_call_graph 1 0
format_call_graph 1 0
print_call_graph 0 0
SimpleQueue 13 0
ThreadPoolExecutor 3 1
InterpreterPoolExecutor 0 0
ProcessPoolExecutor 3 0
_interpreters 23 0
pidfd_open 4 0
set_wakeup_fd 10 0
sendmsg 3 0
get_event_loop 10 0
connect_read_pipe 2 0
connect_write_pipe 1 0
async_generator_asend 0 0
async_generator_athrow 0 0
async_generator_wrapped_value 0 0
anext_awaitable 0 0
FutureIter 0 0
```

## Appendix B. Import ledger

Each row gives phase, module, manifest status and lock status. Plus means observed addition. A dash means no lock entry. Startup is context only. Later means a path to investigate beyond import.

```text
+ __future__ compiled compiled
startup __main__ missing-from-manifest -
startup _abc core core
+ _ast core core
+ _asyncio missing-from-manifest -
startup _codecs core core
+ _collections mapped mapped
startup _collections_abc shim shim
+ _contextvars mapped mapped
startup _frozen_importlib core core
startup _frozen_importlib_external core core
+ _functools mapped mapped
+ _heapq mapped mapped
startup _imp core core
+ _interpreters missing-from-manifest -
startup _io core core
+ _locale mapped mapped
+ _math_integer mapped mapped
+ _missing_stdlib_info compiled compiled
+ _opcode mapped mapped
+ _opcode_metadata compiled compiled
+ _operator mapped mapped
+ _posixsubprocess missing-from-manifest -
+ _py_warnings compiled compiled
later _queue missing-from-manifest -
startup _signal core core
startup _sitebuiltins missing-from-manifest -
+ _socket missing-from-manifest -
+ _sre mapped mapped
+ _ssl missing-from-manifest -
startup _stat mapped mapped
+ _string mapped mapped
startup _thread shim shim
+ _tokenize core core
+ _types core core
startup _warnings core core
startup _weakref core core
+ _weakrefset compiled compiled
startup abc compiled compiled
+ annotationlib shim shim
+ ast compiled compiled
+ asyncio shim shim
+ asyncio.base_events missing-from-manifest -
+ asyncio.base_futures missing-from-manifest -
+ asyncio.base_subprocess missing-from-manifest -
+ asyncio.base_tasks missing-from-manifest -
+ asyncio.constants missing-from-manifest -
+ asyncio.coroutines missing-from-manifest -
+ asyncio.events missing-from-manifest -
+ asyncio.exceptions missing-from-manifest -
+ asyncio.format_helpers missing-from-manifest -
+ asyncio.futures missing-from-manifest -
+ asyncio.graph missing-from-manifest -
+ asyncio.locks missing-from-manifest -
+ asyncio.log missing-from-manifest -
+ asyncio.mixins missing-from-manifest -
+ asyncio.protocols missing-from-manifest -
+ asyncio.queues missing-from-manifest -
+ asyncio.runners missing-from-manifest -
+ asyncio.selector_events missing-from-manifest -
+ asyncio.sslproto missing-from-manifest -
+ asyncio.staggered missing-from-manifest -
+ asyncio.streams missing-from-manifest -
+ asyncio.subprocess missing-from-manifest -
+ asyncio.taskgroups missing-from-manifest -
+ asyncio.tasks missing-from-manifest -
+ asyncio.threads missing-from-manifest -
+ asyncio.timeouts missing-from-manifest -
+ asyncio.transports missing-from-manifest -
+ asyncio.trsock missing-from-manifest -
+ asyncio.unix_events missing-from-manifest -
+ atexit mapped mapped
+ base64 compiled compiled
+ binascii mapped mapped
startup builtins core core
startup codecs compiled compiled
+ codeop shim shim
+ collections compiled compiled
+ collections.abc compiled compiled
+ concurrent missing-from-manifest -
+ concurrent.futures missing-from-manifest -
+ concurrent.futures._base missing-from-manifest -
later concurrent.futures.thread missing-from-manifest -
+ contextlib compiled compiled
+ contextvars compiled compiled
+ copyreg compiled compiled
+ dataclasses compiled compiled
+ dis compiled compiled
startup encodings compiled compiled
startup encodings.aliases compiled compiled
startup encodings.utf_8 compiled compiled
+ enum compiled compiled
startup errno mapped mapped
+ fcntl missing-from-manifest -
+ functools compiled compiled
startup genericpath compiled compiled
+ grp mapped mapped
+ heapq compiled compiled
+ importlib compiled compiled
+ importlib._abc compiled compiled
+ importlib._bootstrap core core
+ importlib._bootstrap_external core core
+ importlib.machinery compiled compiled
+ importlib.util compiled compiled
+ inspect compiled compiled
+ io compiled compiled
+ itertools mapped mapped
+ keyword compiled compiled
+ linecache compiled compiled
+ locale compiled compiled
+ logging compiled compiled
startup marshal core -
+ math mapped mapped
+ math.integer mapped mapped
+ ntpath compiled compiled
+ opcode compiled compiled
+ operator compiled compiled
startup os compiled compiled
startup os.path compiled compiled
+ pathlib compiled compiled
+ pathlib._os compiled compiled
startup posix core core
startup posixpath compiled compiled
+ pwd mapped mapped
later queue missing-from-manifest -
+ re compiled compiled
+ re._casefix compiled compiled
+ re._compiler compiled compiled
+ re._constants compiled compiled
+ re._parser compiled compiled
+ reprlib compiled compiled
+ select missing-from-manifest -
+ selectors missing-from-manifest -
+ signal compiled compiled
startup site missing-from-manifest -
+ socket shim shim
+ ssl missing-from-manifest -
startup stat compiled compiled
+ string compiled compiled
+ subprocess shim shim
startup sys core core
+ textwrap compiled compiled
+ threading compiled compiled
startup time mapped mapped
+ token compiled compiled
+ tokenize compiled compiled
+ traceback compiled compiled
+ types compiled compiled
+ warnings compiled compiled
+ weakref compiled compiled
startup zipimport core -
```

The 95 distinct exports on this pin include underscore names.

```text
ALL_COMPLETED AbstractEventLoop AbstractServer Barrier BaseEventLoop BaseProtocol BaseTransport
BoundedSemaphore BrokenBarrierError BufferedProtocol CancelledError Condition DatagramProtocol
DatagramTransport Event EventLoop FIRST_COMPLETED FIRST_EXCEPTION FrameCallGraphEntry Future
FutureCallGraph Handle IncompleteReadError InvalidStateError LifoQueue LimitOverrunError Lock
PriorityQueue Protocol Queue QueueEmpty QueueFull QueueShutDown ReadTransport Runner
SelectorEventLoop Semaphore SendfileNotAvailableError Server StreamReader StreamReaderProtocol
StreamWriter SubprocessProtocol SubprocessTransport Task TaskGroup Timeout TimeoutError TimerHandle
Transport WriteTransport _enter_task _get_running_loop _leave_task _register_task _set_running_loop
_unregister_task all_tasks as_completed capture_call_graph create_eager_task_factory
create_subprocess_exec create_subprocess_shell create_task current_task eager_task_factory
ensure_future format_call_graph future_add_to_awaited_by future_discard_from_awaited_by gather
get_event_loop get_event_loop_policy get_running_loop iscoroutine iscoroutinefunction isfuture
new_event_loop open_connection open_unix_connection print_call_graph run run_coroutine_threadsafe
set_event_loop set_event_loop_policy shield sleep start_server start_unix_server timeout timeout_at
to_thread wait wait_for wrap_future
```

## Appendix C. Native module names

Each heading gives the module, manifest status, source file, physical lines and count of public names (no leading underscore). See native.txt for the additional private names and type surfaces.

```text
_abc core Modules/_abc.c 1010 public 1
  get_cache_token

_ast core Python/Python-ast.c 18527 public 130
  AST Add And AnnAssign Assert Assign AsyncFor AsyncFunctionDef AsyncWith Attribute AugAssign Await
  BinOp BitAnd BitOr BitXor BoolOp Break Call ClassDef Compare Constant Continue Del Delete Dict
  DictComp Div Eq ExceptHandler Expr Expression FloorDiv For FormattedValue FunctionDef FunctionType
  GeneratorExp Global Gt GtE If IfExp Import ImportFrom In Interactive Interpolation Invert Is IsNot
  JoinedStr LShift Lambda List ListComp Load Lt LtE MatMult Match MatchAs MatchClass MatchMapping
  MatchOr MatchSequence MatchSingleton MatchStar MatchValue Mod Module Mult Name NamedExpr Nonlocal
  Not NotEq NotIn Or ParamSpec Pass Pow PyCF_ALLOW_TOP_LEVEL_AWAIT PyCF_ONLY_AST PyCF_OPTIMIZED_AST
  PyCF_TYPE_COMMENTS RShift Raise Return Set SetComp Slice Starred Store Sub Subscript TemplateStr
  Try TryStar Tuple TypeAlias TypeIgnore TypeVar TypeVarTuple UAdd USub UnaryOp While With Yield
  YieldFrom alias arg arguments boolop cmpop comprehension excepthandler expr expr_context keyword
  match_case mod operator pattern stmt type_ignore type_param unaryop withitem

_asyncio missing-from-manifest Modules/_asynciomodule.c 4441 public 8
  Future Task all_tasks current_task future_add_to_awaited_by future_discard_from_awaited_by
  get_event_loop get_running_loop

_codecs core Modules/_codecsmodule.c 1140 public 39
  ascii_decode ascii_encode charmap_build charmap_decode charmap_encode decode encode escape_decode
  escape_encode latin_1_decode latin_1_encode lookup lookup_error raw_unicode_escape_decode
  raw_unicode_escape_encode readbuffer_encode register register_error unicode_escape_decode
  unicode_escape_encode unregister utf_16_be_decode utf_16_be_encode utf_16_decode utf_16_encode
  utf_16_ex_decode utf_16_le_decode utf_16_le_encode utf_32_be_decode utf_32_be_encode utf_32_decode
  utf_32_encode utf_32_ex_decode utf_32_le_decode utf_32_le_encode utf_7_decode utf_7_encode
  utf_8_decode utf_8_encode

_collections mapped Modules/_collectionsmodule.c 2906 public 3
  OrderedDict defaultdict deque

_contextvars mapped Python/_contextvars.c 69 public 4
  Context ContextVar Token copy_context

_functools mapped Modules/_functoolsmodule.c 2050 public 4
  Placeholder cmp_to_key partial reduce

_heapq mapped Modules/_heapqmodule.c 813 public 10
  heapify heapify_max heappop heappop_max heappush heappush_max heappushpop heappushpop_max
  heapreplace heapreplace_max

_imp core Python/import.c 5674 public 17
  acquire_lock check_hash_based_pycs create_builtin create_dynamic exec_builtin exec_dynamic
  extension_suffixes find_frozen get_frozen_object init_frozen is_builtin is_frozen
  is_frozen_package lock_held pyc_magic_number_token release_lock source_hash

_interpreters missing-from-manifest Modules/_interpretersmodule.c 1687 public 28
  CrossInterpreterBufferView InterpreterError InterpreterNotFoundError NotShareableError WHENCE_CAPI
  WHENCE_LEGACY_CAPI WHENCE_RUNTIME WHENCE_STDLIB WHENCE_UNKNOWN WHENCE_XI call capture_exception
  create decref destroy exec get_config get_current get_main incref is_running is_shareable list_all
  new_config run_func run_string set___main___attrs whence

_io core Modules/_io/_iomodule.c 747 public 15
  BlockingIOError BufferedRWPair BufferedRandom BufferedReader BufferedWriter BytesIO
  DEFAULT_BUFFER_SIZE FileIO IncrementalNewlineDecoder StringIO TextIOWrapper UnsupportedOperation
  open open_code text_encoding

_locale mapped Modules/_localemodule.c 1110 public 76
  ABDAY_1 ABDAY_2 ABDAY_3 ABDAY_4 ABDAY_5 ABDAY_6 ABDAY_7 ABMON_1 ABMON_10 ABMON_11 ABMON_12 ABMON_2
  ABMON_3 ABMON_4 ABMON_5 ABMON_6 ABMON_7 ABMON_8 ABMON_9 ALT_DIGITS AM_STR CHAR_MAX CODESET
  CRNCYSTR DAY_1 DAY_2 DAY_3 DAY_4 DAY_5 DAY_6 DAY_7 D_FMT D_T_FMT ERA ERA_D_FMT ERA_D_T_FMT
  ERA_T_FMT Error LC_ALL LC_COLLATE LC_CTYPE LC_MESSAGES LC_MONETARY LC_NUMERIC LC_TIME MON_1 MON_10
  MON_11 MON_12 MON_2 MON_3 MON_4 MON_5 MON_6 MON_7 MON_8 MON_9 NOEXPR PM_STR RADIXCHAR THOUSEP
  T_FMT T_FMT_AMPM YESEXPR bind_textdomain_codeset bindtextdomain dcgettext dgettext getencoding
  gettext localeconv nl_langinfo setlocale strcoll strxfrm textdomain

_math_integer mapped Modules/mathintegermodule.c 1297 public 6
  comb factorial gcd isqrt lcm perm

_opcode mapped Modules/_opcode.c 450 public 16
  ENABLE_SPECIALIZATION get_executor get_intrinsic1_descs get_intrinsic2_descs get_nb_ops
  get_special_method_names get_specialization_stats has_arg has_const has_exc has_free has_jump
  has_local has_name is_valid stack_effect

_operator mapped Modules/_operator.c 2034 public 57
  abs add and_ attrgetter call concat contains countOf delitem eq floordiv ge getitem gt iadd iand
  iconcat ifloordiv ilshift imatmul imod imul index indexOf inv invert ior ipow irshift is_ is_none
  is_not is_not_none isub itemgetter itruediv ixor le length_hint lshift lt matmul methodcaller mod
  mul ne neg not_ or_ pos pow rshift setitem sub truediv truth xor

_posixsubprocess missing-from-manifest Modules/_posixsubprocess.c 1364 public 1
  fork_exec

_queue missing-from-manifest Modules/_queuemodule.c 642 public 2
  Empty SimpleQueue

_signal core Modules/signalmodule.c 2078 public 66
  ITIMER_PROF ITIMER_REAL ITIMER_VIRTUAL ItimerError NSIG SIGABRT SIGALRM SIGBUS SIGCHLD SIGCLD
  SIGCONT SIGFPE SIGHUP SIGILL SIGINT SIGIO SIGIOT SIGKILL SIGPIPE SIGPOLL SIGPROF SIGPWR SIGQUIT
  SIGRTMAX SIGRTMIN SIGSEGV SIGSTKFLT SIGSTOP SIGSYS SIGTERM SIGTRAP SIGTSTP SIGTTIN SIGTTOU SIGURG
  SIGUSR1 SIGUSR2 SIGVTALRM SIGWINCH SIGXCPU SIGXFSZ SIG_BLOCK SIG_DFL SIG_IGN SIG_SETMASK
  SIG_UNBLOCK alarm default_int_handler getitimer getsignal pause pidfd_send_signal pthread_kill
  pthread_sigmask raise_signal set_wakeup_fd setitimer siginterrupt signal sigpending sigtimedwait
  sigwait sigwaitinfo strsignal struct_siginfo valid_signals

_socket missing-from-manifest Modules/socketmodule.c 9381 public 430
  AF_ALG AF_APPLETALK AF_ASH AF_ATMPVC AF_ATMSVC AF_AX25 AF_BRIDGE AF_CAN AF_DECnet AF_ECONET
  AF_INET AF_INET6 AF_IPX AF_IRDA AF_KEY AF_LLC AF_NETBEUI AF_NETLINK AF_NETROM AF_PACKET AF_PPPOX
  AF_RDS AF_ROSE AF_ROUTE AF_SECURITY AF_SNA AF_TIPC AF_UNIX AF_UNSPEC AF_VSOCK AF_WANPIPE AF_X25
  AI_ADDRCONFIG AI_ALL AI_CANONNAME AI_NUMERICHOST AI_NUMERICSERV AI_PASSIVE AI_V4MAPPED
  ALG_OP_DECRYPT ALG_OP_ENCRYPT ALG_OP_SIGN ALG_OP_VERIFY ALG_SET_AEAD_ASSOCLEN
  ALG_SET_AEAD_AUTHSIZE ALG_SET_IV ALG_SET_KEY ALG_SET_OP ALG_SET_PUBKEY CAN_BCM
  CAN_BCM_CAN_FD_FRAME CAN_BCM_RX_ANNOUNCE_RESUME CAN_BCM_RX_CHANGED CAN_BCM_RX_CHECK_DLC
  CAN_BCM_RX_DELETE CAN_BCM_RX_FILTER_ID CAN_BCM_RX_NO_AUTOTIMER CAN_BCM_RX_READ
  CAN_BCM_RX_RTR_FRAME CAN_BCM_RX_SETUP CAN_BCM_RX_STATUS CAN_BCM_RX_TIMEOUT CAN_BCM_SETTIMER
  CAN_BCM_STARTTIMER CAN_BCM_TX_ANNOUNCE CAN_BCM_TX_COUNTEVT CAN_BCM_TX_CP_CAN_ID CAN_BCM_TX_DELETE
  CAN_BCM_TX_EXPIRED CAN_BCM_TX_READ CAN_BCM_TX_RESET_MULTI_IDX CAN_BCM_TX_SEND CAN_BCM_TX_SETUP
  CAN_BCM_TX_STATUS CAN_EFF_FLAG CAN_EFF_MASK CAN_ERR_FLAG CAN_ERR_MASK CAN_ISOTP
  CAN_ISOTP_CHK_PAD_DATA CAN_ISOTP_CHK_PAD_LEN CAN_ISOTP_DEFAULT_EXT_ADDRESS CAN_ISOTP_DEFAULT_FLAGS
  CAN_ISOTP_DEFAULT_FRAME_TXTIME CAN_ISOTP_DEFAULT_LL_MTU CAN_ISOTP_DEFAULT_LL_TX_DL
  CAN_ISOTP_DEFAULT_LL_TX_FLAGS CAN_ISOTP_DEFAULT_PAD_CONTENT CAN_ISOTP_DEFAULT_RECV_BS
  CAN_ISOTP_DEFAULT_RECV_STMIN CAN_ISOTP_DEFAULT_RECV_WFTMAX CAN_ISOTP_EXTEND_ADDR
  CAN_ISOTP_FORCE_RXSTMIN CAN_ISOTP_FORCE_TXSTMIN CAN_ISOTP_HALF_DUPLEX CAN_ISOTP_LISTEN_MODE
  CAN_ISOTP_LL_OPTS CAN_ISOTP_OPTS CAN_ISOTP_RECV_FC CAN_ISOTP_RX_EXT_ADDR CAN_ISOTP_RX_PADDING
  CAN_ISOTP_RX_STMIN CAN_ISOTP_SF_BROADCAST CAN_ISOTP_TX_PADDING CAN_ISOTP_TX_STMIN
  CAN_ISOTP_WAIT_TX_DONE CAN_J1939 CAN_RAW CAN_RAW_ERR_FILTER CAN_RAW_FD_FRAMES CAN_RAW_FILTER
  CAN_RAW_JOIN_FILTERS CAN_RAW_LOOPBACK CAN_RAW_RECV_OWN_MSGS CAN_RTR_FLAG CAN_SFF_MASK CAPI
  CMSG_LEN CMSG_SPACE EAI_ADDRFAMILY EAI_AGAIN EAI_BADFLAGS EAI_FAIL EAI_FAMILY EAI_MEMORY
  EAI_NODATA EAI_NONAME EAI_OVERFLOW EAI_SERVICE EAI_SOCKTYPE EAI_SYSTEM ETHERTYPE_ARP ETHERTYPE_IP
  ETHERTYPE_IPV6 ETHERTYPE_VLAN ETH_P_ALL INADDR_ALLHOSTS_GROUP INADDR_ANY INADDR_BROADCAST
  INADDR_LOOPBACK INADDR_MAX_LOCAL_GROUP INADDR_NONE INADDR_UNSPEC_GROUP
  IOCTL_VM_SOCKETS_GET_LOCAL_CID IPPORT_RESERVED IPPORT_USERRESERVED IPPROTO_AH IPPROTO_DSTOPTS
  IPPROTO_EGP IPPROTO_ESP IPPROTO_FRAGMENT IPPROTO_GRE IPPROTO_HOPOPTS IPPROTO_ICMP IPPROTO_ICMPV6
  IPPROTO_IDP IPPROTO_IGMP IPPROTO_IP IPPROTO_IPIP IPPROTO_IPV6 IPPROTO_NONE IPPROTO_PIM IPPROTO_PUP
  IPPROTO_RAW IPPROTO_ROUTING IPPROTO_RSVP IPPROTO_SCTP IPPROTO_TCP IPPROTO_TP IPPROTO_UDP
  IPPROTO_UDPLITE IPV6_CHECKSUM IPV6_DONTFRAG IPV6_DSTOPTS IPV6_HDRINCL IPV6_HOPLIMIT IPV6_HOPOPTS
  IPV6_JOIN_GROUP IPV6_LEAVE_GROUP IPV6_MULTICAST_HOPS IPV6_MULTICAST_IF IPV6_MULTICAST_LOOP
  IPV6_NEXTHOP IPV6_PATHMTU IPV6_PKTINFO IPV6_RECVDSTOPTS IPV6_RECVERR IPV6_RECVHOPLIMIT
  IPV6_RECVHOPOPTS IPV6_RECVPATHMTU IPV6_RECVPKTINFO IPV6_RECVRTHDR IPV6_RECVTCLASS IPV6_RTHDR
  IPV6_RTHDRDSTOPTS IPV6_RTHDR_TYPE_0 IPV6_TCLASS IPV6_UNICAST_HOPS IPV6_V6ONLY IP_ADD_MEMBERSHIP
  IP_ADD_SOURCE_MEMBERSHIP IP_BIND_ADDRESS_NO_PORT IP_BLOCK_SOURCE IP_DEFAULT_MULTICAST_LOOP
  IP_DEFAULT_MULTICAST_TTL IP_DROP_MEMBERSHIP IP_DROP_SOURCE_MEMBERSHIP IP_FREEBIND IP_HDRINCL
  IP_MAX_MEMBERSHIPS IP_MULTICAST_IF IP_MULTICAST_LOOP IP_MULTICAST_TTL IP_OPTIONS IP_PKTINFO
  IP_RECVERR IP_RECVOPTS IP_RECVORIGDSTADDR IP_RECVRETOPTS IP_RECVTOS IP_RECVTTL IP_RETOPTS IP_TOS
  IP_TRANSPARENT IP_TTL IP_UNBLOCK_SOURCE J1939_EE_INFO_NONE J1939_EE_INFO_TX_ABORT J1939_FILTER_MAX
  J1939_IDLE_ADDR J1939_MAX_UNICAST_ADDR J1939_NLA_BYTES_ACKED J1939_NLA_PAD J1939_NO_ADDR
  J1939_NO_NAME J1939_NO_PGN J1939_PGN_ADDRESS_CLAIMED J1939_PGN_ADDRESS_COMMANDED J1939_PGN_MAX
  J1939_PGN_PDU1_MAX J1939_PGN_REQUEST MSG_CMSG_CLOEXEC MSG_CONFIRM MSG_CTRUNC MSG_DONTROUTE
  MSG_DONTWAIT MSG_EOR MSG_ERRQUEUE MSG_FASTOPEN MSG_MORE MSG_NOSIGNAL MSG_OOB MSG_PEEK MSG_TRUNC
  MSG_WAITALL NETLINK_CRYPTO NETLINK_DNRTMSG NETLINK_FIREWALL NETLINK_IP6_FW NETLINK_NFLOG
  NETLINK_ROUTE NETLINK_USERSOCK NETLINK_XFRM NI_DGRAM NI_IDN NI_MAXHOST NI_MAXSERV NI_NAMEREQD
  NI_NOFQDN NI_NUMERICHOST NI_NUMERICSERV PACKET_BROADCAST PACKET_FASTROUTE PACKET_HOST
  PACKET_LOOPBACK PACKET_MULTICAST PACKET_OTHERHOST PACKET_OUTGOING PF_CAN PF_PACKET PF_RDS
  SCM_CREDENTIALS SCM_J1939_DEST_ADDR SCM_J1939_DEST_NAME SCM_J1939_ERRQUEUE SCM_J1939_PRIO
  SCM_RIGHTS SHUT_RD SHUT_RDWR SHUT_WR SOCK_CLOEXEC SOCK_DGRAM SOCK_NONBLOCK SOCK_RAW SOCK_RDM
  SOCK_SEQPACKET SOCK_STREAM SOL_ALG SOL_CAN_BASE SOL_CAN_ISOTP SOL_CAN_RAW SOL_IP SOL_SOCKET
  SOL_TCP SOL_TIPC SOL_UDP SOMAXCONN SO_ACCEPTCONN SO_BINDTODEVICE SO_BINDTOIFINDEX SO_BROADCAST
  SO_DEBUG SO_DOMAIN SO_DONTROUTE SO_ERROR SO_INCOMING_CPU SO_J1939_ERRQUEUE SO_J1939_FILTER
  SO_J1939_PROMISC SO_J1939_SEND_PRIO SO_KEEPALIVE SO_LINGER SO_MARK SO_OOBINLINE SO_ORIGINAL_DST
  SO_PASSCRED SO_PASSRIGHTS SO_PASSSEC SO_PEERCRED SO_PEERSEC SO_PRIORITY SO_PROTOCOL SO_RCVBUF
  SO_RCVLOWAT SO_RCVTIMEO SO_REUSEADDR SO_REUSEPORT SO_SNDBUF SO_SNDLOWAT SO_SNDTIMEO SO_TYPE
  SO_VM_SOCKETS_BUFFER_MAX_SIZE SO_VM_SOCKETS_BUFFER_MIN_SIZE SO_VM_SOCKETS_BUFFER_SIZE SocketType
  TCP_CONGESTION TCP_CORK TCP_DEFER_ACCEPT TCP_FASTOPEN TCP_INFO TCP_KEEPCNT TCP_KEEPIDLE
  TCP_KEEPINTVL TCP_LINGER2 TCP_MAXSEG TCP_MD5SIG TCP_NODELAY TCP_QUEUE_SEQ TCP_QUICKACK TCP_REPAIR
  TCP_REPAIR_OPTIONS TCP_REPAIR_QUEUE TCP_SYNCNT TCP_THIN_DUPACK TCP_THIN_LINEAR_TIMEOUTS
  TCP_TIMESTAMP TCP_USER_TIMEOUT TCP_WINDOW_CLAMP TIPC_ADDR_ID TIPC_ADDR_NAME TIPC_ADDR_NAMESEQ
  TIPC_CFG_SRV TIPC_CLUSTER_SCOPE TIPC_CONN_TIMEOUT TIPC_CRITICAL_IMPORTANCE TIPC_DEST_DROPPABLE
  TIPC_HIGH_IMPORTANCE TIPC_IMPORTANCE TIPC_LOW_IMPORTANCE TIPC_MEDIUM_IMPORTANCE TIPC_NODE_SCOPE
  TIPC_PUBLISHED TIPC_SRC_DROPPABLE TIPC_SUBSCR_TIMEOUT TIPC_SUB_CANCEL TIPC_SUB_PORTS
  TIPC_SUB_SERVICE TIPC_TOP_SRV TIPC_WAIT_FOREVER TIPC_WITHDRAWN TIPC_ZONE_SCOPE UDPLITE_RECV_CSCOV
  UDPLITE_SEND_CSCOV VMADDR_CID_ANY VMADDR_CID_HOST VMADDR_CID_LOCAL VMADDR_PORT_ANY
  VM_SOCKETS_INVALID_VERSION close dup error gaierror getaddrinfo getdefaulttimeout gethostbyaddr
  gethostbyname gethostbyname_ex gethostname getnameinfo getprotobyname getservbyname getservbyport
  has_ipv6 herror htonl htons if_indextoname if_nameindex if_nametoindex inet_aton inet_ntoa
  inet_ntop inet_pton ntohl ntohs setdefaulttimeout sethostname socket socketpair timeout

_sre mapped Modules/_sre/sre.c 3485 public 12
  CODESIZE MAGIC MAXGROUPS MAXREPEAT ascii_iscased ascii_tolower compile copyright getcodesize
  template unicode_iscased unicode_tolower

_ssl missing-from-manifest Modules/_ssl.c 7566 public 119
  ALERT_DESCRIPTION_ACCESS_DENIED ALERT_DESCRIPTION_BAD_CERTIFICATE
  ALERT_DESCRIPTION_BAD_CERTIFICATE_HASH_VALUE ALERT_DESCRIPTION_BAD_CERTIFICATE_STATUS_RESPONSE
  ALERT_DESCRIPTION_BAD_RECORD_MAC ALERT_DESCRIPTION_CERTIFICATE_EXPIRED
  ALERT_DESCRIPTION_CERTIFICATE_REVOKED ALERT_DESCRIPTION_CERTIFICATE_UNKNOWN
  ALERT_DESCRIPTION_CERTIFICATE_UNOBTAINABLE ALERT_DESCRIPTION_CLOSE_NOTIFY
  ALERT_DESCRIPTION_DECODE_ERROR ALERT_DESCRIPTION_DECOMPRESSION_FAILURE
  ALERT_DESCRIPTION_DECRYPT_ERROR ALERT_DESCRIPTION_HANDSHAKE_FAILURE
  ALERT_DESCRIPTION_ILLEGAL_PARAMETER ALERT_DESCRIPTION_INSUFFICIENT_SECURITY
  ALERT_DESCRIPTION_INTERNAL_ERROR ALERT_DESCRIPTION_NO_RENEGOTIATION
  ALERT_DESCRIPTION_PROTOCOL_VERSION ALERT_DESCRIPTION_RECORD_OVERFLOW
  ALERT_DESCRIPTION_UNEXPECTED_MESSAGE ALERT_DESCRIPTION_UNKNOWN_CA
  ALERT_DESCRIPTION_UNKNOWN_PSK_IDENTITY ALERT_DESCRIPTION_UNRECOGNIZED_NAME
  ALERT_DESCRIPTION_UNSUPPORTED_CERTIFICATE ALERT_DESCRIPTION_UNSUPPORTED_EXTENSION
  ALERT_DESCRIPTION_USER_CANCELLED CERT_NONE CERT_OPTIONAL CERT_REQUIRED Certificate ENCODING_DER
  ENCODING_PEM HAS_ALPN HAS_ECDH HAS_NPN HAS_PHA HAS_PSK HAS_PSK_TLS13 HAS_SNI HAS_SSLv2 HAS_SSLv3
  HAS_TLS_UNIQUE HAS_TLSv1 HAS_TLSv1_1 HAS_TLSv1_2 HAS_TLSv1_3 HOSTFLAG_ALWAYS_CHECK_SUBJECT
  HOSTFLAG_MULTI_LABEL_WILDCARDS HOSTFLAG_NEVER_CHECK_SUBJECT HOSTFLAG_NO_PARTIAL_WILDCARDS
  HOSTFLAG_NO_WILDCARDS HOSTFLAG_SINGLE_LABEL_SUBDOMAINS MemoryBIO OPENSSL_VERSION
  OPENSSL_VERSION_INFO OPENSSL_VERSION_NUMBER OP_ALL OP_CIPHER_SERVER_PREFERENCE OP_ENABLE_KTLS
  OP_ENABLE_MIDDLEBOX_COMPAT OP_IGNORE_UNEXPECTED_EOF OP_LEGACY_SERVER_CONNECT OP_NO_COMPRESSION
  OP_NO_RENEGOTIATION OP_NO_SSLv2 OP_NO_SSLv3 OP_NO_TICKET OP_NO_TLSv1 OP_NO_TLSv1_1 OP_NO_TLSv1_2
  OP_NO_TLSv1_3 OP_SINGLE_DH_USE OP_SINGLE_ECDH_USE PROTOCOL_SSLv23 PROTOCOL_TLS PROTOCOL_TLS_CLIENT
  PROTOCOL_TLS_SERVER PROTOCOL_TLSv1 PROTOCOL_TLSv1_1 PROTOCOL_TLSv1_2 PROTO_MAXIMUM_SUPPORTED
  PROTO_MINIMUM_SUPPORTED PROTO_SSLv3 PROTO_TLSv1 PROTO_TLSv1_1 PROTO_TLSv1_2 PROTO_TLSv1_3 RAND_add
  RAND_bytes RAND_status SSLCertVerificationError SSLEOFError SSLError SSLSession SSLSyscallError
  SSLWantReadError SSLWantWriteError SSLZeroReturnError SSL_ERROR_EOF SSL_ERROR_INVALID_ERROR_CODE
  SSL_ERROR_SSL SSL_ERROR_SYSCALL SSL_ERROR_WANT_CONNECT SSL_ERROR_WANT_READ SSL_ERROR_WANT_WRITE
  SSL_ERROR_WANT_X509_LOOKUP SSL_ERROR_ZERO_RETURN VERIFY_ALLOW_PROXY_CERTS VERIFY_CRL_CHECK_CHAIN
  VERIFY_CRL_CHECK_LEAF VERIFY_DEFAULT VERIFY_X509_PARTIAL_CHAIN VERIFY_X509_STRICT
  VERIFY_X509_TRUSTED_FIRST get_default_verify_paths get_sigalgs nid2obj txt2obj

_stat mapped Modules/_stat.c 713 public 70
  SF_APPEND SF_ARCHIVED SF_DATALESS SF_FIRMLINK SF_IMMUTABLE SF_NOUNLINK SF_SETTABLE SF_SNAPSHOT
  ST_ATIME ST_CTIME ST_DEV ST_GID ST_INO ST_MODE ST_MTIME ST_NLINK ST_SIZE ST_UID S_ENFMT S_IEXEC
  S_IFBLK S_IFCHR S_IFDIR S_IFDOOR S_IFIFO S_IFLNK S_IFMT S_IFPORT S_IFREG S_IFSOCK S_IFWHT S_IMODE
  S_IREAD S_IRGRP S_IROTH S_IRUSR S_IRWXG S_IRWXO S_IRWXU S_ISBLK S_ISCHR S_ISDIR S_ISDOOR S_ISFIFO
  S_ISGID S_ISLNK S_ISPORT S_ISREG S_ISSOCK S_ISUID S_ISVTX S_ISWHT S_IWGRP S_IWOTH S_IWRITE S_IWUSR
  S_IXGRP S_IXOTH S_IXUSR UF_APPEND UF_COMPRESSED UF_DATAVAULT UF_HIDDEN UF_IMMUTABLE UF_NODUMP
  UF_NOUNLINK UF_OPAQUE UF_SETTABLE UF_TRACKED filemode

_string mapped Objects/unicodeobject.c 15106 public 2
  formatter_field_name_split formatter_parser

_thread shim Modules/_threadmodule.c 2887 public 18
  LockType RLock TIMEOUT_MAX allocate allocate_lock daemon_threads_allowed error exit exit_thread
  get_ident get_native_id interrupt_main lock set_name stack_size start_joinable_thread start_new
  start_new_thread

_tokenize core Python/Python-tokenize.c 447 public 1
  TokenizerIter

_types core Modules/_typesmodule.c 76 public 29
  AsyncGeneratorType BuiltinFunctionType BuiltinMethodType CapsuleType CellType
  ClassMethodDescriptorType CodeType CoroutineType EllipsisType FrameLocalsProxyType FrameType
  FunctionType GeneratorType GenericAlias GetSetDescriptorType LambdaType LazyImportType
  MappingProxyType MemberDescriptorType MethodDescriptorType MethodType MethodWrapperType ModuleType
  NoneType NotImplementedType SimpleNamespace TracebackType UnionType WrapperDescriptorType

_warnings core Python/_warnings.c 1713 public 3
  filters warn warn_explicit

_weakref core Modules/_weakref.c 188 public 7
  CallableProxyType ProxyType ReferenceType getweakrefcount getweakrefs proxy ref

atexit mapped Modules/atexitmodule.c 363 public 2
  register unregister

binascii mapped Modules/binascii.c 2825 public 30
  ASCII85_ALPHABET BASE32HEX_ALPHABET BASE32_ALPHABET BASE64_ALPHABET BASE85_ALPHABET
  BINHEX_ALPHABET CRYPT_ALPHABET Error Incomplete URLSAFE_BASE64_ALPHABET UU_ALPHABET Z85_ALPHABET
  a2b_ascii85 a2b_base32 a2b_base64 a2b_base85 a2b_hex a2b_qp a2b_uu b2a_ascii85 b2a_base32
  b2a_base64 b2a_base85 b2a_hex b2a_qp b2a_uu crc32 crc_hqx hexlify unhexlify

builtins core Python/bltinmodule.c 3596 public 153
  ArithmeticError AssertionError AttributeError BaseException BaseExceptionGroup BlockingIOError
  BrokenPipeError BufferError BytesWarning ChildProcessError ConnectionAbortedError ConnectionError
  ConnectionRefusedError ConnectionResetError DeprecationWarning EOFError Ellipsis EncodingWarning
  EnvironmentError Exception ExceptionGroup False FileExistsError FileNotFoundError
  FloatingPointError FutureWarning GeneratorExit IOError ImportCycleError ImportError ImportWarning
  IndentationError IndexError InterruptedError IsADirectoryError KeyError KeyboardInterrupt
  LookupError MemoryError ModuleNotFoundError NameError None NotADirectoryError NotImplemented
  NotImplementedError OSError OverflowError PendingDeprecationWarning PermissionError
  ProcessLookupError PythonFinalizationError RecursionError ReferenceError ResourceWarning
  RuntimeError RuntimeWarning StopAsyncIteration StopIteration SyntaxError SyntaxWarning SystemError
  SystemExit TabError TimeoutError True TypeError UnboundLocalError UnicodeDecodeError
  UnicodeEncodeError UnicodeError UnicodeTranslateError UnicodeWarning UserWarning ValueError
  Warning ZeroDivisionError abs aiter all anext any ascii bin bool breakpoint bytearray bytes
  callable chr classmethod compile complex copyright credits delattr dict dir divmod enumerate eval
  exec exit filter float format frozendict frozenset getattr globals hasattr hash help hex id input
  int isinstance issubclass iter len license list locals map max memoryview min next object oct open
  ord pow print property quit range repr reversed round sentinel set setattr slice sorted
  staticmethod str sum super tuple type vars zip

errno mapped Modules/errnomodule.c 988 public 135
  E2BIG EACCES EADDRINUSE EADDRNOTAVAIL EADV EAFNOSUPPORT EAGAIN EALREADY EBADE EBADF EBADFD EBADMSG
  EBADR EBADRQC EBADSLT EBFONT EBUSY ECANCELED ECHILD ECHRNG ECOMM ECONNABORTED ECONNREFUSED
  ECONNRESET EDEADLK EDEADLOCK EDESTADDRREQ EDOM EDOTDOT EDQUOT EEXIST EFAULT EFBIG EHOSTDOWN
  EHOSTUNREACH EHWPOISON EIDRM EILSEQ EINPROGRESS EINTR EINVAL EIO EISCONN EISDIR EISNAM EKEYEXPIRED
  EKEYREJECTED EKEYREVOKED EL2HLT EL2NSYNC EL3HLT EL3RST ELIBACC ELIBBAD ELIBEXEC ELIBMAX ELIBSCN
  ELNRNG ELOOP EMEDIUMTYPE EMFILE EMLINK EMSGSIZE EMULTIHOP ENAMETOOLONG ENAVAIL ENETDOWN ENETRESET
  ENETUNREACH ENFILE ENOANO ENOBUFS ENOCSI ENODATA ENODEV ENOENT ENOEXEC ENOKEY ENOLCK ENOLINK
  ENOMEDIUM ENOMEM ENOMSG ENONET ENOPKG ENOPROTOOPT ENOSPC ENOSR ENOSTR ENOSYS ENOTBLK ENOTCONN
  ENOTDIR ENOTEMPTY ENOTNAM ENOTRECOVERABLE ENOTSOCK ENOTSUP ENOTTY ENOTUNIQ ENXIO EOPNOTSUPP
  EOVERFLOW EOWNERDEAD EPERM EPFNOSUPPORT EPIPE EPROTO EPROTONOSUPPORT EPROTOTYPE ERANGE EREMCHG
  EREMOTE EREMOTEIO ERESTART ERFKILL EROFS ESHUTDOWN ESOCKTNOSUPPORT ESPIPE ESRCH ESRMNT ESTALE
  ESTRPIPE ETIME ETIMEDOUT ETOOMANYREFS ETXTBSY EUCLEAN EUNATCH EUSERS EWOULDBLOCK EXDEV EXFULL
  errorcode

fcntl missing-from-manifest Modules/fcntlmodule.c 858 public 83
  DN_ACCESS DN_ATTRIB DN_CREATE DN_DELETE DN_MODIFY DN_MULTISHOT DN_RENAME FASYNC FD_CLOEXEC FICLONE
  FICLONERANGE F_DUPFD F_DUPFD_CLOEXEC F_EXLCK F_GETFD F_GETFL F_GETLEASE F_GETLK F_GETLK64 F_GETOWN
  F_GETOWN_EX F_GETPIPE_SZ F_GETSIG F_NOTIFY F_OWNER_PGRP F_OWNER_PID F_OWNER_TID F_RDLCK F_SETFD
  F_SETFL F_SETLEASE F_SETLK F_SETLK64 F_SETLKW F_SETLKW64 F_SETOWN F_SETOWN_EX F_SETPIPE_SZ
  F_SETSIG F_SHLCK F_UNLCK F_WRLCK I_ATMARK I_CANPUT I_CKBAND I_FDINSERT I_FIND I_FLUSH I_FLUSHBAND
  I_GETBAND I_GETCLTIME I_GETSIG I_GRDOPT I_GWROPT I_LINK I_LIST I_LOOK I_NREAD I_PEEK I_PLINK I_POP
  I_PUNLINK I_PUSH I_RECVFD I_SENDFD I_SETCLTIME I_SETSIG I_SRDOPT I_STR I_SWROPT I_UNLINK LOCK_EX
  LOCK_MAND LOCK_NB LOCK_READ LOCK_RW LOCK_SH LOCK_UN LOCK_WRITE fcntl flock ioctl lockf

grp mapped Modules/grpmodule.c 411 public 4
  getgrall getgrgid getgrnam struct_group

itertools mapped Modules/itertoolsmodule.c 4243 public 20
  accumulate batched chain combinations combinations_with_replacement compress count cycle dropwhile
  filterfalse groupby islice pairwise permutations product repeat starmap takewhile tee zip_longest

marshal core Python/marshal.c 2223 public 5
  dump dumps load loads version

math mapped Modules/mathmodule.c 3132 public 68
  acos acosh asin asinh atan atan2 atanh cbrt ceil comb copysign cos cosh degrees dist e erf erfc
  exp exp2 expm1 fabs factorial floor fma fmax fmin fmod frexp fsum gamma gcd hypot inf integer
  isclose isfinite isinf isnan isnormal isqrt issubnormal lcm ldexp lgamma log log10 log1p log2 modf
  nan nextafter perm pi pow prod radians remainder signbit sin sinh sqrt sumprod tan tanh tau trunc
  ulp

math.integer mapped Modules/mathintegermodule.c 1297 public 6
  comb factorial gcd isqrt lcm perm

posix core Modules/posixmodule.c 19130 public 340
  AT_NO_AUTOMOUNT CLD_CONTINUED CLD_DUMPED CLD_EXITED CLD_KILLED CLD_STOPPED CLD_TRAPPED CLONE_FILES
  CLONE_FS CLONE_NEWCGROUP CLONE_NEWIPC CLONE_NEWNET CLONE_NEWNS CLONE_NEWPID CLONE_NEWTIME
  CLONE_NEWUSER CLONE_NEWUTS CLONE_SIGHAND CLONE_SYSVSEM CLONE_THREAD CLONE_VM DirEntry EFD_CLOEXEC
  EFD_NONBLOCK EFD_SEMAPHORE EX_CANTCREAT EX_CONFIG EX_DATAERR EX_IOERR EX_NOHOST EX_NOINPUT
  EX_NOPERM EX_NOUSER EX_OK EX_OSERR EX_OSFILE EX_PROTOCOL EX_SOFTWARE EX_TEMPFAIL EX_UNAVAILABLE
  EX_USAGE F_LOCK F_OK F_TEST F_TLOCK F_ULOCK GRND_NONBLOCK GRND_RANDOM MFD_ALLOW_SEALING
  MFD_CLOEXEC MFD_HUGETLB MFD_HUGE_16GB MFD_HUGE_16MB MFD_HUGE_1GB MFD_HUGE_1MB MFD_HUGE_256MB
  MFD_HUGE_2GB MFD_HUGE_2MB MFD_HUGE_32MB MFD_HUGE_512KB MFD_HUGE_512MB MFD_HUGE_64KB MFD_HUGE_8MB
  MFD_HUGE_MASK MFD_HUGE_SHIFT NGROUPS_MAX NODEV O_ACCMODE O_APPEND O_ASYNC O_CLOEXEC O_CREAT
  O_DIRECT O_DIRECTORY O_DSYNC O_EXCL O_FSYNC O_LARGEFILE O_NDELAY O_NOATIME O_NOCTTY O_NOFOLLOW
  O_NONBLOCK O_PATH O_RDONLY O_RDWR O_RSYNC O_SYNC O_TMPFILE O_TRUNC O_WRONLY POSIX_FADV_DONTNEED
  POSIX_FADV_NOREUSE POSIX_FADV_NORMAL POSIX_FADV_RANDOM POSIX_FADV_SEQUENTIAL POSIX_FADV_WILLNEED
  POSIX_SPAWN_CLOSE POSIX_SPAWN_DUP2 POSIX_SPAWN_OPEN PRIO_PGRP PRIO_PROCESS PRIO_USER P_ALL P_PGID
  P_PID P_PIDFD RTLD_DEEPBIND RTLD_GLOBAL RTLD_LAZY RTLD_LOCAL RTLD_NODELETE RTLD_NOLOAD RTLD_NOW
  R_OK SCHED_BATCH SCHED_DEADLINE SCHED_FIFO SCHED_IDLE SCHED_NORMAL SCHED_OTHER SCHED_RESET_ON_FORK
  SCHED_RR SEEK_DATA SEEK_HOLE SPLICE_F_MORE SPLICE_F_MOVE SPLICE_F_NONBLOCK ST_APPEND ST_MANDLOCK
  ST_NOATIME ST_NODEV ST_NODIRATIME ST_NOEXEC ST_NOSUID ST_RDONLY ST_RELATIME ST_SYNCHRONOUS
  ST_WRITE TFD_CLOEXEC TFD_NONBLOCK TFD_TIMER_ABSTIME TMP_MAX WCONTINUED WCOREDUMP WEXITED
  WEXITSTATUS WIFCONTINUED WIFEXITED WIFSIGNALED WIFSTOPPED WNOHANG WNOWAIT WSTOPPED WSTOPSIG
  WTERMSIG WUNTRACED W_OK XATTR_CREATE XATTR_REPLACE XATTR_SIZE_MAX X_OK abort access chdir chmod
  chown chroot close closerange confstr confstr_names copy_file_range cpu_count ctermid
  device_encoding dup dup2 environ error eventfd eventfd_read eventfd_write execv execve fchdir
  fchmod fchown fdatasync fork forkpty fpathconf fspath fstat fstatvfs fsync ftruncate get_blocking
  get_inheritable get_terminal_size getcwd getcwdb getegid geteuid getgid getgrouplist getgroups
  getloadavg getlogin getpgid getpgrp getpid getppid getpriority getrandom getresgid getresuid
  getsid getuid getxattr grantpt initgroups isatty kill killpg lchown link listdir listxattr lockf
  login_tty lseek lstat major makedev memfd_create minor mkdir mkfifo mknod nice open openpty
  pathconf pathconf_names pidfd_open pipe pipe2 posix_fadvise posix_fallocate posix_openpt
  posix_spawn posix_spawnp pread preadv ptsname putenv pwrite pwritev read readinto readlink readv
  register_at_fork remove removexattr rename replace rmdir scandir sched_get_priority_max
  sched_get_priority_min sched_getaffinity sched_getparam sched_getscheduler sched_param
  sched_rr_get_interval sched_setaffinity sched_setparam sched_setscheduler sched_yield sendfile
  set_blocking set_inheritable setegid seteuid setgid setgroups setns setpgid setpgrp setpriority
  setregid setresgid setresuid setreuid setsid setuid setxattr splice stat stat_result statvfs
  statvfs_result strerror symlink sync sysconf sysconf_names system tcgetpgrp tcsetpgrp
  terminal_size timerfd_create timerfd_gettime timerfd_gettime_ns timerfd_settime timerfd_settime_ns
  times times_result truncate ttyname umask uname uname_result unlink unlockpt unsetenv unshare
  urandom utime wait wait3 wait4 waitid waitid_result waitpid waitstatus_to_exitcode write writev

pwd mapped Modules/pwdmodule.c 411 public 4
  getpwall getpwnam getpwuid struct_passwd

select missing-from-manifest Modules/selectmodule.c 2938 public 32
  EPOLLERR EPOLLET EPOLLHUP EPOLLIN EPOLLMSG EPOLLONESHOT EPOLLOUT EPOLLPRI EPOLLRDBAND EPOLLRDHUP
  EPOLLRDNORM EPOLLWAKEUP EPOLLWRBAND EPOLLWRNORM EPOLL_CLOEXEC PIPE_BUF POLLERR POLLHUP POLLIN
  POLLMSG POLLNVAL POLLOUT POLLPRI POLLRDBAND POLLRDHUP POLLRDNORM POLLWRBAND POLLWRNORM epoll error
  poll select

sys core Python/sysmodule.c 4752 public 85
  abi_info abiflags activate_stack_trampoline addaudithook api_version argv audit base_exec_prefix
  base_prefix breakpointhook builtin_module_names byteorder call_tracing copyright
  deactivate_stack_trampoline displayhook dont_write_bytecode exc_info excepthook exception
  exec_prefix executable exit flags float_info float_repr_style get_asyncgen_hooks
  get_coroutine_origin_tracking_depth get_int_max_str_digits get_lazy_imports
  get_lazy_imports_filter getallocatedblocks getdefaultencoding getdlopenflags
  getfilesystemencodeerrors getfilesystemencoding getprofile getrecursionlimit getrefcount getsizeof
  getswitchinterval gettrace getunicodeinternedsize hash_info hexversion implementation int_info
  intern is_finalizing is_remote_debug_enabled is_stack_trampoline_active lazy_modules maxsize
  maxunicode meta_path modules monitoring orig_argv path path_hooks path_importer_cache platform
  platlibdir prefix pycache_prefix remote_exec set_asyncgen_hooks
  set_coroutine_origin_tracking_depth set_int_max_str_digits set_lazy_imports
  set_lazy_imports_filter setdlopenflags setprofile setrecursionlimit setswitchinterval settrace
  stderr stdin stdlib_module_names stdout thread_info unraisablehook version version_info
  warnoptions

time mapped Modules/timemodule.c 2407 public 37
  CLOCK_BOOTTIME CLOCK_MONOTONIC CLOCK_MONOTONIC_RAW CLOCK_PROCESS_CPUTIME_ID CLOCK_REALTIME
  CLOCK_THREAD_CPUTIME_ID altzone asctime clock_getres clock_gettime clock_gettime_ns clock_settime
  clock_settime_ns ctime daylight get_clock_info gmtime localtime mktime monotonic monotonic_ns
  perf_counter perf_counter_ns process_time process_time_ns pthread_getcpuclockid sleep strftime
  strptime struct_time thread_time thread_time_ns time time_ns timezone tzname tzset

```
