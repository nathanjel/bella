# A190 • Can the one-thread cases move ahead of frames?

Review of the worktree starting at `2601c1d3`. I use the corrected IDs B1 C-7-137, B2 C-7-138, B3 C-7-139 and A6 C-7-136. E-02 still governs. The source subset in val/cpython-src/tree/Python-3.15.2/Lib lacks asyncio. I use the local .venv CPython 3.15.2 standard library, the Python source used by the build. No remote CI query or external access.

## Verdict — proceed with these changes

Start B1 and B2/B3 side by side as case and test assignments. Keep a working non-debug B1 as the integration gate for B2/B3. Split debug scheduling from idle debug toggles, separate ordinary shutdown from default error reporting, and give B8 an explicit frame dependency. B3 has no intrinsic A6 blocker. No positive B1–B3 case needs to change when eager execution becomes available.

The ordinary probes, a controlled SIGINT and a structured shutdown handler matched CPython on both evaluators and compiled. A failed background task, a dropped pending task and a shutdown failure all reached the same frame stop under the default handler. Debug scheduling can report a different stop from the first blocked operation. The briefs below specify which observations to record and which belong in negative tests.

### Risks, highest first

1. **A diagnostic can end an otherwise ordinary run.** Task repr reaches cr_frame during failure reporting, sometimes after all useful stdout. A custom handler failure can take the same route through a nested context. Assert final status and stderr, drain children and include an explicit default-handler regression.
2. **Debug can be on before Runner applies its argument.** Ambient debug produced an extra ignored cleanup error on a partially initialized Unix loop. Explicit debug produced a secondary Task repr stop. These paths need distinct tests. An approved coroutine frame view alone may still leave sys._getframe unavailable.
3. **Cancellation and object release are changing under these cases.** A wrong saved traceback, context, cancel count, wakeup order or last release can escape an apparently correct value comparison. Keep native repairs under a single owner and rerun after integration.
4. **Schedule-dependent expectations are fragile.** Avoid polling races, tied timer order, set iteration, raw traceback or callback text and real interrupt timing. Use deterministic gates and a separate process for interruption.
5. **The requested evaluators use the host library.** Passing them does not establish compiled library provenance or exercise every native path. The section 4 closure and integration gates remain open.

## Reachability ledger

Bare module names below denote files in the installed Lib/asyncio/ with the .py suffix. Short src/ and prelude/ paths are under runtime/. **O** is ordinary non-debug execution, including the scheduled exceptions and cancellations the cases deliberately handle. **D** is diagnostic, explicit inspection, misuse or a failed cleanup. **G** is debug only. **E** is opt-in eager execution. B2 and B3 inherit the entire B1 loop, Handle, Future and Task surface. B3 also inherits any B2 combinators its driver uses, including gather during Runner cancellation. These are library-generated edges. Arbitrary payloads, user callbacks, factories, handlers, log formatters and overrides can add their own reads.

### B1 and shared scheduling

* **O** runners 88–110, 141–158, 199–205 check for nesting, create the loop, check the coroutine and schedule it with an explicit context. events 706–745, 790–805, 840 onward supply policy/new loop. coroutines 37–54 uses types and a cache. runners 98 and tasks 742 use inspect.isawaitable for other awaitables (Lib/inspect.py 373–378 checks gi_code.co_flags for generators). Code metadata exists in src/types.cpp 2518,4543–45. No inspect state or locals call here. tasks 698–727 uses a bare yield via types.coroutine or a Future plus timer, with futures 323–327 guarding the result. No repr there. Lib/types.py 305–324 marks the generator function by changing co_flags. The wrapper at 337–340 can inspect gi_code, and its optional frame proxies at 272–276,292–293 are not used by sleep.
* **O → E** tasks 1042–69 constructs the eager factory at import. It does not start anything. base_events 443,465–501 selects the default Task or forwards kwargs to a factory. tasks 398–404,730–759, runners 110, base_events 702–709 (including the shutdown coroutines), 564 and taskgroups 220 all pass through this choice. No default supplies true. A Runner loop_factory can install an eager factory as early as runners 153–154. The standard eager factory defaults to true at tasks 1062–64, even if the caller omits it. Explicit false is ordinary. Native src/asyncio.cpp 725–28 refuses truthy eager_start even before loop-running checks, 967–76 refuses native eager registration. Registry snapshots 996–999 including existing eager sets do not start a task. tasks 85,114–120,256–273 are the Python implementation, not the accelerator selected at 386–395. Do not route around it.
* **O → G** base_events 435–445 always calls set_debug(coroutines._is_debug_mode()). coroutines 10–13 checks dev_mode or nonempty PYTHONASYNCIODEBUG unless ignore_environment (even a string zero is nonempty). runners 50–52,146–157,204 sets an explicit override **after** loop construction. selector_events 59–67,119–125,281–286 builds a Handle for the self-pipe first. Thus even debug=False cannot rescue ambient debug at construction. selector_events 64 always calls logger.debug with a selector class name. It passes no task. unix_events 61–82,1012–20 probes pidfd and handles close. Its shutdown warning formats a loop, as do base_events 455–458,746–747,763. None asks for a coroutine frame.
* **O → G** events 41–54 on every Handle checks get_debug. A true value calls sys._getframe(1) before format_helpers.extract_stack. This includes TimerHandle and _ThreadSafeHandle (118–120,146–149), base_events 798–801,812–819,833–854,878–886 and selector registration. Source traceback trimming only edits lists. base_events 841–849 checks invalid callbacks in debug (including repr of a noncallable), via coroutines 30–32 for function classification. format_helpers 70–84 uses sys._getframe().f_back if no frame is supplied, then walk_stack and StackSummary.extract. Here the caller supplies the frame. futures 91–93 is the Python fallback, also with sys._getframe(1). Native Future and Task initialization (src/asyncio.cpp 241–246,729,1393–94, except during finalization) instead calls cached **traceback.extract_stack()**, matching Modules/_asynciomodule.c 536–545,4329–30. Lib/traceback.py 293–302 normally asks sys._getframe, but runtime/replaced/traceback.py 61–69 obtains the current stack from the runtime. Thus the native debug Future itself can succeed. A Task then schedules its first Handle at src/asyncio.cpp 694–701,755–59. A failure there can be followed by pending-task repr during release (src/call.cpp 4425–51). Task creation trims at base_events 475–476. A debug Runner with a normal environment can fail on its main Task before entering its body. A loop constructed under ambient debug can fail still earlier. src/call.cpp 1608–09 is the direct sys._getframe refusal. prelude/bootstrap_c.py 890–902 initializes dev_mode false and ignore_environment zero in Bella. Do not equate CPython development-mode startup flags with a tested binary switch. The replacement for traceback.extract_stack does not intercept asyncio's own helper.
* **O → G** base_events 650,671,2076–98 calls the tracking helper at setup/cleanup. Unchanged false returns immediately. Enabling saves sys.get_coroutine_origin_tracking_depth and sets the debug depth, disabling restores it. A running set_debug queues that change with call_soon_threadsafe after changing the flag, so enabling can already fail constructing its Handle. An idle toggle alone need not read a frame. Depth and cr_origin already exist (src/generator.cpp 446–450,826–853, src/call.cpp 2391–92). Avoid assuming the depth setter itself stops.
* **O** runners 112–139,160–167 uses no attribute of the interrupted frame. base_events 650–680 swaps asyncgen hooks and running-loop state. runners 66–81,208–226 cancels outstanding tasks, gathers them with return_exceptions, inspects task.exception(), then runs both shutdown coroutines and closes. base_events 561–598 handles asyncgen bookkeeping, gather and close errors. Its 569,595 format an async generator, not ag_frame. **D** A non-cancelled task that failed during cancellation goes to the handler with a task at runners 222–226. This is possible after the main result and before Runner.close finishes. Handled main exceptions are retrieved at base_events 709–724.

### Formatting and diagnostics shared by all three rows

| Path | Reads and classification |
| --- | --- |
| Native Future repr | **D or explicitly requested**, src/asyncio.cpp 515–519 → base_futures 24–41,44–67. State, exception repr or reprlib of result, first/last callback descriptions and stored creation summary. No intrinsic live frame. Nested tasks in results, exception args or custom callback repr can re-enter Task repr. Applies also to _GatheringFuture. futures 95–112,268,280 are Python fallback repr, finalizer and invalid-state text, not the native completion path. futures 416–425 is a separate executor wrapper assertion. |
| Native Task repr | **D**, src/asyncio.cpp 865–867 → base_tasks 9–31 → Future info, name, optional waiter repr (can recurse into another Task), then coroutines 57–118 if coro truthy. Reads cr_code or gi_code 84–87, name 65–72, running flags 74–81 on the no-code fallback, gi_frame or cr_frame 99–102 for a coded coroutine, then f_lineno or co_firstlineno. Even a finished ordinary coroutine probes cr_frame via hasattr before deciding it is done. A custom coroutine lacking code can differ. The task name is normally a string, but src/asyncio.cpp 719–21,747–751 converts a supplied non-string name with str, so passing a Task as a name can also reach repr. src/generator.cpp 450,497 and E-02 govern frame access. |
| Stack and graph APIs | **D**, no implicit call. src/asyncio.cpp 893–901 → base_tasks 34–66 tries cr_frame, gi_frame, ag_frame even before applying a limit, follows f_back, or walks exception tb_frame/tb_next. 69–94 calls get_stack, uses f_lineno, f_code, f_globals, linecache, Task repr in every header and formats the exception. tasks 137–138,158–190 are fallback delegates. graph 40–81,128–185,215–248,257,270–277 walks cr_frame (even the ag_await branch spells cr_frame at 66), sys._getframe, f_generator/f_back and frame/code pairs for all three kinds. Limit zero skips capture of frames. Recording awaited-by edges does not invoke graph formatting. Lib/inspect.py 1816–25,1852–61,1885–94 uses gi_state/cr_state/ag_state, whereas locals at 1838–40,1870–72,1908–10 need frames. No B row calls these readers. |
| Default loop handler | **D**, base_events 1866–1899 skips message and exception, uses the latter's `__traceback__` for exc_info, formats stored source/handle summaries and eagerly calls repr on **every other context value** in sorted key order, before logger.error. A Task under either task or future therefore crosses E-02 even with logging filtered. 1926–1972 dispatches, tries task, future, handle for the custom handler's Context.run, and on handler failure gives the default handler the whole nested context. That repr can reintroduce the Task. Secondary logger.error sites 1934,1970 use exc_info. Logging's own caller and traceback walks have source-map adaptations in runtime/replaced/logging.py 16–56 and traceback.py 61–95,226 onward. They do not make explicit asyncio frame reads safe. |
| Finalizers | **D**, src/asyncio.cpp 255–279,771–793. An unconsumed exception reports “Task exception was never retrieved” with future=self (or the Future subclass's own name). A pending task with _log_destroy_pending set reports “Task was destroyed but it is pending!” with task=self. Both can occur on last release or collection, inside a turn as well as after output. Compare futures 98–112, tasks 123–135. base_events 704–707 and tasks 910–915 disable pending destruction logging for specific internally created tasks, not all diagnostics. |
| Handle and callback failure | **D**, events 56–73,92–110 formats a failing callback before dispatch, sends handle, exception and maybe source_traceback. Default handler then formats the Handle. KeyboardInterrupt and SystemExit bypass this callback handler. events 153–157 adds a timer deadline. format_helpers 10–27,30–67 unwraps functions/partials, uses function `__code__` metadata, names or callable repr. Non-debug arguments are hidden, including a Task argument. A callable's own repr can still recurse. **G** argument reprlib at 45–47, cached cancellation repr at events 78–87, and base_events 2061–2071 slow warning → _format_handle 73–79. The latter calls repr on `cb.__self__` if Task (step/wakeup), else str(handle), before logger.warning. selector_events 155–158 logs a self-pipe failure only in debug. No separate unconditional logger call passing a Task in these paths. |
| Invalid task protocols | **D**, src/asyncio.cpp 736,943–963,1050–1083,1111–15 formats bad constructor input, mismatched enter/leave, self-await, generator or nonblocking Future yielded incorrectly, foreign-loop Future and stepping a completed Task. Generic bad yield formats just the yielded value. Compare tasks 93,278,323–362,1096–1105. These can fail while constructing the error, before any handler. tasks 735–739's explicit ensure_future loop mismatch is instead a constant ValueError. base_events 1848 also formats an invalid exception handler. Ordinary cancellation and valid wakeups need none of these. |

### B2 additions

* **O** tasks 449–495,545–564 uses ensure_future and a separate waiter to cancel and drain unfinished work at nonpositive timeout. Already done returns directly. Otherwise (including None) it enters timeouts.timeout and awaits the argument. timeouts 49–70,84–141,144–161 uses the current Task, cancelling baseline, call_soon for an expired deadline or call_at for a future one, cancel/uncancel and cause/context surgery including ExceptionGroup members. No frame or repr. timeouts 76–82 only formats state and possibly a clock value if explicitly requested. tasks 975–1016 shield, if used, forwards results and clears awaited-by callbacks without formatting.
* **O** tasks 762–793,826–939 deduplicates, preserves positions, consumes errors, adds/discards awaited-by links (futures 429–482, native aliases 478–482), handles child vs outer cancellation. The “eagerly” comment at 934 is a done-Future fast path, reachable with ordinary precompleted Futures. No eager construction required. Dropping an exceptional outer Future or a detached sibling can invoke the shared **D** paths. Retrieve all outcomes.
* **O** taskgroups 42–70,206–222 uses a counts/flags-only group repr in lifecycle errors. 72–204,248–274,286–334 handles abort, completion, parent cancellation accounting, group cancellation, base errors and grouping without stack inspection. **E** kwargs at 220 can request eager start. 224–232 always schedules completion and handles abort during creation, including an eager child cancelling its own group. Defer those interleavings. **D** 275–284, a child failure with a parent already done, interpolates the child with !r and the parent with str **before** calling the handler. A custom handler cannot rescue that branch. A properly exited group drains its children while its parent is live.
* staggered is imported (base_events 47), reached for connection racing at 1154, not by B1–B3. staggered 75–105,112–120,145–178 uses Event gates that also work for deferred starts, wait_for, normal create_task, edge bookkeeping, cancellation and exception retrieval. Its `__debug__` at 170 is Python assertion mode, independent of loop debug.

### B3 additions

* **O** mixins 6–21 binds on demand under a threading.Lock. queues 45–77,125–218,220–280,283–309 uses deque/list/heap operations, unfinished work, Event, Future creation, cancellation cleanup and next-waiter handoff. locks 12–20,90–155,182–216,248–349,380–465,511–617 covers Lock, Event, Condition including reacquisition under cancellation, Semaphore permit restoration, bounded checks and Barrier drain/reset/abort. No independent task construction, eager switch, debug path, stack access, state reader or Task/Future formatting. A contended wait inherits the shared Future and Handle checks. Driver-created tasks inherit B1, and gather/TaskGroup used by a driver inherits B2.
* **D** mixins 20 formats self on loop mismatch. locks 79–84,171–176,241–246,373–378,496–501 format object identity, state and counts, never waiter objects. queues 79–99 repr **and str** format the queue contents and maxsize, but only count waiters. A queued Task (or a Future containing one) can therefore need A6 even through the error path. Queue operations on plain values do not. Never record identity-bearing repr.

## What supplies the runtime

Paths in this section are relative to runtime/ unless marked Lib or repository. These are existing implementations, including compiled Python preludes. There is no asyncio or selectors file under shims/ to replace.

| Users | Implementation and ordering constraint |
| --- | --- |
| All turns, B1 timers, B2 deadlines | base_events 434,778,798–819,1985–2074 and tasks 712–727. prelude/time.py 218–226,365–391 calls src/posix.cpp 1157–66 for monotonic clock and resolution. prelude/math.py 604,1243–55 uses src/libm.cpp 51 for nextafter in ulp. Select first, process events, then admit timers strictly below now + max(resolution, ulp(now)). Even sleep(0) uses a loop turn with this math. Snapshot len(_ready) once, popleft that many, defer newly queued callbacks. No promises between equal-deadline timers. |
| B1/B2 timers, B3 priority | Compiled Lib/heapq.py over prelude/_heapq.py 48–109,169–209. Preserve comparison order, heappush/pop and timer heapify after bulk cancellation. events 146–165 compares deadlines. Use distinct priorities or explicit tie keys. No new heap needed. |
| All loops | Lib/selectors.py 426–466,575–603 selects epoll when available, rounds positive poll delays up and maps returned readiness. src/select.cpp 332–492 implements construction, registration, modification, removal, poll with EINTR signal checks and deadline retry, close. selector_events 59–67,100–158,281–312,749–761 uses Lib/socket.py and src/socket.cpp 179–184,1594 onward for a real nonblocking socket pair, register, drain, send, unregister and close. unix_events 61–68,1012–20 probes pidfd_open on self through prelude/posix.py and src/posix.cpp 687. Selecting the fallback watcher does not start a child thread. |
| B1 interrupt | Lib/signal.py, prelude/_signal.py 284–345 and src/signals.cpp 84–126,318–324,387–388. Runner checks main/current thread and default handler identity. First SIGINT on a live main task cancels and queues a no-op via base_events 875–887, events 114–138, selector_events 142–158. This writes a zero byte, ignored at unix_events 84–89. Runner uses signal.signal and conditional restoration, **does not call set_wakeup_fd**. The second interrupt or a done main task raises KeyboardInterrupt directly. Conversion of escaping cancellation depends on uncancel. Unix add/remove_signal_handler uses set_wakeup_fd, signal.signal and siginterrupt (unix_events 91–174), part of B7. Keep D-24/D-25 in view. |
| All tasks and callbacks | Lib/contextvars.py → prelude/_contextvars.py 120–214,239–278,278 onward (copy on update, Context.run exits in finally), src/imports.cpp 1666–78 and src/asyncio.cpp 338,697–700,738–744. runners 107–110,157 reuses its saved Context, events 41–44,94 copies when unspecified and enters for each callback. Check values and isolation, never context iteration order. B1 only needs the existing one-thread context path, B2/B3 also depend on preserving the supplied context through delayed wakeups. |
| All ready queues and B3 waiters | Lib/collections/`__init__`.py → prelude/_collections.py 416,471–495,583,798. FIFO, iterator validity, removal on cancellation, release on clear matter. Event wakes all current waiters, Lock wakes the head, Semaphore reserves before resumption. |
| B1 lifecycle, B2 registry, all loops | Lib/weakref.py 22 → Lib/_weakrefset.py 11 onward, prelude/_weakref.py 112, src/imports.cpp 1110–1176, include/bella/object.hpp and src/gc.cpp. base_events 449,561–598 uses WeakSet for asyncgens. selector_events 67 uses WeakValueDictionary for transports. Native pending tasks have their own non-owning list (src/asyncio.cpp 615–668,996 onward), distinct from the non-native weak set and strong eager set. src/call.cpp 1662–1705,2034–39 and src/generator.cpp 500 support hooks. |
| All, no worker | Lib/threading.py 1607,1724, prelude/_thread.py 176,262,391,494,504 (lock, RLock, local, allocate_lock, get_ident). events 120,706,745,749, base_events 653,869, runners 112 and mixins 6 use these. Lib/concurrent/futures and _base are compiled, src/interpreters.cpp provides _interpreters. The lazy pool imports are repository manifest.toml 166 onward named stops, not working executors. base_events 19,429,600–615,751–755,889–908 imports the package, leaves the default None and returns from shutdown before creating a Future or joining thread. No B1–B3 scenario needs submit. Starting a thread separately stops in prelude/_thread.py 625,649. |
| B2 errors, B3 cancellation, B1 shutdown | src/asyncio.cpp 142–230,317–351,795–838,1018–1218 for stored exceptions, callbacks, waiter state and cancellation. src/core.cpp 1483–85, src/types.cpp 3332–3583,4685–4712 supply BaseExceptionGroup, narrowing to ExceptionGroup, split/derive and except*. Preserve member order, cause/context, external cancellation count and special KeyboardInterrupt/SystemExit propagation. taskgroups 195–198 raises from None. No new group implementation indicated. |

## Assignment briefs and rework

Start both assignments against A1–A5. B1 owns a real-loop smoke check used to judge B2/B3 failures. Keep B1 as an integration prerequisite, not a writing prerequisite. The separate cases come first, recorded on pinned CPython. Everything below called “record” is a proposed positive observable, not a claim that I ran an entire case.

### Assignment one • B1, C-7-137

1. Record default run and Runner, repeated runs, loop identity and closed state, no running loop before/after, saved vs explicitly supplied Context and callback snapshots, nested-run refusal using an awaitable whose lifetime is managed, and clean close with outstanding work cancelled and drained. Check no executor, hook restoration, idempotent close, no unexpected handler calls, warnings or descriptor leaks.
2. Record fixed ready order around sleep(0), negative delay, positive sleep result, NaN error type, cancelled timers and cancelled sleeping tasks. Add a test of heap cleanup after many cancellations. Assert causality with Events and call_soon, never elapsed values, relative speed or ordering of equal deadlines.
3. Record default/explicit false, get_debug and a true/false toggle on a stopped loop with no work created while true. Keep a main-thread SIGINT test in a fresh process, with deterministic self-delivery after the task suspends, cancellation, KeyboardInterrupt conversion and restoration. Also test a preinstalled handler is respected, cancellation suppression, second interrupt and deliberate handler replacement separately. Only use signals directed at the test process. No dependency on B7.
4. Defer debug scheduling, live toggles that construct a debug Handle, ambient debug startup, origin stacks and slow warnings to B8 after the frame decision. Defer eager factory and Task repr/stack/graph to A6/L14. Reserve real pending asyncgen cleanup and shutdown errors for B8. A successful custom handler reporting a structured shutdown error is already possible. Do not silently substitute it for testing default diagnostics.

### Assignment two • B2, C-7-138, then B3, C-7-139

1. B2 records gather empty, duplicate, precompleted and out-of-order inputs with ordered results, first error and sibling survival, return_exceptions, child vs outer cancellation and edge removal. Record wait_for None, zero/negative before first step and already done, cancellation suppression, cancellation while draining, timeout disabled, immediate, rescheduled and nested, and simultaneous external cancellation. Use scheduled callbacks, explicit ready gates and a deadline already passed. Check expired, cancelling, cancelled, exception types and cause/context identities. Avoid racing clocks.
2. Record TaskGroup success, child/body failures, siblings' cleanup, nested groups, group.cancel before/during entry, cancellation from outside vs internal abort, parent cancel counts, grouped types and member order when completion order is fixed. Test exceptional exits and except* separately. Drain all started work. Defer eager kwargs/factory, reentrant abort before task insertion, default Task-bearing reports, already-finished parent diagnostic and explicit stack views. Receiving a group exception or querying a finished Task result does not require A6.
3. B3 records Queue FIFO and backpressure, wake then cancel the selected getter/putter, join/task_done and over-release, both shutdown modes with blocked participants, outstanding removed vs in-flight items, PriorityQueue and LifoQueue, Event set/clear and cancellation, fair Lock and Semaphore handoff including cancellation after selection, BoundedSemaphore over-release, Condition notification replacement and reacquisition, Barrier arrival indices, cancellation, reuse, reset and abort. Test cross-loop binding on the contended path with plain values. **No intrinsic B3 deferral.** Only shared debug/eager drivers, leaked-task reports, and explicit task-bearing payload formatting wait. Use neutral payloads and observe state/counts.
4. This assignment owns all B2/B3 case and test files. Leave common loop infrastructure to B1. Test import and execution on pinned CPython and the three legs separately. A failure on the host evaluators can be a lowering or lifetime issue even though _asyncio there is CPython's.

### Acceptance for both owners

Keep one typed case, one pipeline/tests/test_async_X.py and sibling differential fixtures **per row**, including separate B2 and B3 cases. Follow study §4 for whole-closure evaluator runs and provenance, checked compiled layout, mutation tests for plan changes, cold case mypy, lint, focused tests and verification. Use the requested host-library legs as early checks. A refusal in a supported case stays red. Integrate with repairs before baseline promotion.

### File ownership and expectations

* Neither brief needs a change to the files under repair on the evidence below. Keep the two branches case/test first with separate files. Give B1 any proven timer/context/selector/signal issue in prelude/time.py, math.py, _heapq.py, _contextvars.py or src/select.cpp, socket.cpp, signals.cpp, posix.cpp. One owner for shared _heapq and _collections (B1 for timers and ready queue, B3 supplies priority and waiter regressions). B2 can isolate exception-group construction/splitting in src/types.cpp if necessary. No speculative rewrites of preludes.
* B1 shutdown, handler failures, finalization and hooks could collide with src/asyncio.cpp, generator.cpp, core.cpp and call.cpp. B2 stored-error delivery, Task stepping, cancellation and awaited-by changes would overlap the same team, especially asyncio.cpp. B3 generally needs only delivery and collection primitives. Weak ownership, resurrection or release findings on any branch go to the reference-model and include/bella/object.hpp owner. Send a minimized reproduction to the respective repair owner, retest on the merged repair, and assign residual native changes once. Have one integrator merge shared baseline/manifest edits. Do not fork the accelerator or change the library's error order.
* A6 should change **no positive expectation** here. Importing an eager factory is distinct from enabling it. Check deferred-start order with the default factory. Keep references until all results are consumed. Use named workers, booleans, counts, sentinels, exception types, ordered traces and sorted unordered sets. Avoid traceback text, Task/Handle/queue repr, raw context dumps, unobserved background errors, unordered cancellation arrival and accidental destructor output. Control debug flags from process start. Assert clean stderr and status as well as stdout.
* A case never prints or catches a stop. Keep unsupported branches in separate subprocess tests with the exact current stderr, status 70 and stdout prefix, including a catch-all guard that must not run. Prefer the direct mechanism to an incidental cascade. pipeline/tests/test_asyncio_task.py 39–59 already holds traceback.tb_frame, coroutine.cr_frame for repr/get_stack/print_stack, native eager_start and native eager registration. Reuse those tests. pipeline/tests/test_shims.py 45–55 already holds the secondary cr_frame failure for IsolatedAsyncioTestCase (Lib/unittest/async_case.py 137 forces Runner debug). Do not use that harness for the ordinary cases. When repr works, revisit that test even if the primary sys._getframe stop remains. Also audit test_generators.py 552, test_optional_attributes.py 157 and test_async_generator.py 52–55 in pipeline/tests when L14 changes frame access. Add a direct debug Handle check and a representative default-handler integration check, track both with their owning milestone, then replace only lifted negatives with CPython comparisons. Keep a pending diagnostic test separate from a healthy shutdown. A new success case can be recorded when approved. Do not preserve an accidental warning or a secondary stop as a permanent feature.

## Order beyond the pair

* **B8 (C-9-31)** originally inherited A6 through B1. Removing that edge requires making the dependency explicit for the combined row. Basic hook installation/restoration, a held async generator whose finally awaits, WeakSet accounting, closing through gather, and a structured failure handler need B1, L11 and the applicable B2 behavior, no inherent frame access (runners 66–81, base_events 561–598,650–674). They can be tested early. Keep full B8 after A6/L14 for default Task reports, slow-task repr and debug scheduling. Require an actual disposition for sys._getframe and stack capture. Approval of cr_frame alone would not unblock Handle construction. Existing origin-depth support alone does not unblock it either.
* **B4 (C-7-140)** after B1, **B5 (141)** after B4, **B6 (142)** after B5, **B7 (143)** after B1. No additional mandatory A6 edge on ordinary Linux paths. B4's guard is lazy executor use, including direct loop resolver calls and fallback sendfile (base_events 889–946,970–986,1301–15,1520–38). Preserve pre-pool validation and approved same-thread custom executor behavior. B5 uses selector_events 371–728 and unix_events 355–458, ordinary Future/Handle waits and transport cleanup. B6 may also need B2/B3 behavior for server gather (base_events 1602) and Happy Eyeballs (1144–1162 → staggered). selector_events 217,255–265 and streams 240–268 create ordinary tasks and retrieve callback exceptions, sending transport/exception context. streams 445–447 adds a **debug-only** direct sys._getframe, 457–458 can format its waiter on repr. B7's Unix signal Handle, wakeup bytes and pipe transports (unix_events 84–174,489–871) do not inspect the signal frame. All inherit the same optional diagnostics/debug/factory limitations. These are source judgments, not I/O test results.
* **T1 (C-7-144)** after B2/B3, with B1 integrated. Easy A's bounded queue, per-request ContextVar, TaskGroup, JSON conversion, malformed input handling and ordered output need no stack. Count remaining tasks via all_tasks minus current_task, never print the set. Keep work keyed, consume errors, reject unexpected handler calls, run both seeds and verify closure and resource cleanup. The CSV/Event/Lock alternate has the same frame boundary. **T2 (145)** still waits for T1 and B4–B8, thus for the full debug decision through B8.

## Runs and result lines

I used three small untyped source programs, each built once and run by mode. The sources and per-leg outputs are beside this report. The local drivers were `bash val/a190/check.sh usual runner group sync`, `bash val/a190/check.sh diagnose context never pending shutdown custom plain debug eager sigint` and `bash val/a190/extra.sh boundary direct`. `.venv/bin/python -B -V` returned `Python 3.15.2`. For each mode I ran `.venv/bin/python PROGRAM MODE`, `.venv/bin/python pipeline/l1/run.py PROGRAM MODE` and the same with l2. These defaults use host stdlib and _asyncio. For the compiled leg, `.venv/bin/python val/a190/build_probe.py review PROGRAM` runs the unmodified val/wbuild.py with tag review via runpy, redirecting pipeline.build.BUILD and staging.run.BUILD to private copies of the local caches. BELLA_ORACLE=off, bytecode writes disabled, TMPDIR under val/a190, ambient PYTHONASYNCIODEBUG unset except the last binary-only check. I ran each resulting PROGRAM-stem-review with its modes, checked both streams and status, deleted both executable copies after collecting output, then removed the private caches. df -h . showed at least 137G available before each build. No remote queries, installs, project edits or git operations that change state.

**usual.py** — runner, group, sync. All four executions per mode exited 0 with identical stdout and empty stderr. These are probes, not proposed case text.

```text
[runner]
start
zero ['in'] False
timer ok
future <Future pending>
done <Future finished result=8>
run next out
repeat next
end True True

[group]
start
gather 1 ValueError 1
none 4
zero timeout
expired True 0
errors ['ValueError', 'ValueError'] 0

[sync]
start
queue 4 9
shutdown
wake CancelledError True
wake CancelledError True
relocked True
barrier [0, 1]
```

**diagnose.py** — CPython, L1 and L2 returned 0 for each mode with matching stdout. Their stderr also matched each other except for traceback details in never, shutdown and plain. In the table a slash separates stdout lines. The last column gives the actual compiled status and stderr by key. Reference diagnostic descriptions identify the first message, not every traceback line.

| Mode | CPython stdout | Compiled stdout | Compiled status and diagnostic |
| --- | --- | --- | --- |
| context | start / body / returning / end | start / body | 70 F, explicit context with current task, before the default log or return |
| never | start / body / dropping True / returning / end | start / body / dropping True | 70 F, on release of failed Task, before “Task exception was never retrieved” |
| pending | start / dropping False / end | start / dropping False | 70 F, after closing a manually stopped loop and dropping its suspended Task, before “Task was destroyed but it is pending!” |
| shutdown | start / body / returning / end | start / body / returning | 70 F, after body output, before “unhandled exception during asyncio.run() shutdown” and before run returns |
| custom | start / body / returning / handler unhandled exception during asyncio.run() shutdown Task / end | same | 0, clean stderr, same failing cleanup delivered structurally |
| plain | start / body / future released / callback returned / returning / end | same | 0, logged both errors below, no frame stop, stderr differs |
| debug | start / body / returning / end | start | 70 F, before body with explicit run(debug=True) |
| eager | start / body / returning / end | start / body | 70 E, after the warning below, before child runs |
| sigint | start / body / installed True / cancelled / interrupt True / end | same | 0, clean stderr, self-delivery via call_soon(signal.raise_signal, SIGINT) |

```text
F   bella: not implemented: coroutine.cr_frame (E-02)
E   bella: not implemented: _asyncio.Task eager_start=True
G   bella: not implemented: sys._getframe (a frame object: frame introspection, E-02)
```

Eager stderr first reported `diagnose.py:49: RuntimeWarning: coroutine 'pending' was never awaited`. The eager refusal occurred before ownership passed to the Task. For an isolated stop test, follow pipeline/tests/asyncio_task/stops.txt with an already suspended coroutine. In plain the native Future and the failing callback taking a Task argument both logged. Selected compiled lines follow.

```text
Future exception was never retrieved
future: <Future finished exception=ValueError('future')>
ValueError: future
Exception in callback bad_callback() at diagnose.py:28
handle: <Handle bad_callback() at diagnose.py:28>
ValueError: callback
```

The callback argument stayed hidden. The handler saw a Handle, not a Task context entry. File spelling from wbuild, source-line display (D-06) and evaluator internals make raw tracebacks unsuitable as a common expectation. Test structural fields in an explicit handler and separately check the real default path.

**boundary.py** — direct mode. Reference, L1 and L2 matched exactly, status 0 and clean stderr. Compiled stdout matched through the following lines, then status 70 G at call_soon, before the other legs' final `scheduled` line. The except BaseException arm did not run.

```text
before loop
idle True
fifo CancelledError [1, 2]
join True
barrier 0 False
reuse [0, 1]
precompleted True [9, 9]
caught True 1
left 0
leaving
drained
closed True
debug future True
```

This checks cancellation of a woken getter, immediate shutdown/join, barrier cancellation and reuse, all-done gather, timeout rescheduling and swallowed cancellation, Runner draining a background task whose finally awaits, hook restoration, and a native Future with a nonempty debug summary. Split the positive prefix into a clean case. The failing Handle belongs only in a test. The difference between direct G and Runner F is consistent with the first Handle failing after pending logging was armed, then Task finalization invoking repr during unwinding. That sequence also appears in the comment in pipeline/tests/test_shims.py 52–54. I inferred it from source and the two outputs without instrumenting the unwinder.

**Same binary with PYTHONASYNCIODEBUG=1**, no mode needed. Only `before loop` appeared, then an ignored deallocator exception ending with `AttributeError: '_UnixSelectorEventLoop' object has no attribute '_signal_handlers'`, then 70 G. The saved deallocator line has its variable identity removed. The self-pipe Handle failed inside `super().__init__` before unix_events 63 assigned _signal_handlers. base_events 765 called close, which reached unix_events 73. Thus the stop is named but this is **not clean negative-test output**. Keep the extra unraisable visible as a separate finding for the cleanup/debug owner. Do not bless or mask it in a baseline.

## Limits of this validation

I read the scenario paths and searched the library for frame, stack, eager, repr, inspect, logging and debug sites, checked the native bindings and supporting runtime sources, and compared the listed processes. The probes cover a subset of the proposed cases. I did not run the full case suite, closure-mode evaluators, CPython test_asyncio, both driver seeds, B4–B8 or targets, real blocked-poll SIGINT/EINTR, multiple interrupts, slow warnings, a parent-done TaskGroup, graph/stack APIs, a full exception/cancellation matrix, live asyncgen shutdown, interpreter teardown races, resource-leak instrumentation or the concurrent repairs after integration. The repository's nightly query was excluded by the offline instruction. No gate or whole-library equivalence claim.
