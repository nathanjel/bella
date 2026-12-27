# A195 • independent conformance review

I read CLAUDE.md first. Local CPython 3.15.2. Reviewed c18163b8 (B1) and 9f5ad776 (B2/B3 and evaluator change) against A190 assignments and study §4, using the assignments' case numbers. No remote CI query under the local-only instruction. Initial free space 108 GiB. Build and test tools ran in a private copy under this directory.

**Recommendation** — Hold B1 for a reproducible timing-dependent assertion in two debug tests. Accept B2 and B3 with the listed type issues open. All three positive cases passed on all requested legs.

## Coverage ledger

Numbers alone are lines in the case for that row. Fixture names refer to the committed .txt lines before the tests prepend a mypy directive. I checked the actual source and outgoing observations.

### B1 • C-7-137

| Scope | Observation |
|---|---|
| Default run, factory run, default and custom Runner, repeated use, loop identity, state and no running loop outside | 21–46, 125–146, 149–159. The first run returns its loop, the second is distinct and factory-owned. Repeated Runner calls include same-owner identity, saved state and an explicit context. states 15–60 crosses created/initialized/used/closed with enter/get/close/invalid/fail/awaitable. |
| Saved, explicit, callback snapshots | 49–61, 136–152 capture before callback execution and write to each context. contexts 7–47 crosses 3 main and 4 callback choices, including explicit shared context and a timer. “saved/shared” passes None for both and therefore uses implicit callback capture. |
| Nested refusal, shutdown and hygiene | 82–91 closes both rejected coroutines. 64–79, 116–122, 153–159 distinguish explicit cancellation from leaving a live sleeper, wait through cleanup's extra yield and check task counts, cancellation, repeated close. 11–18, 28–45, 125–160 check hooks, executor absence at samples, handler log and sorted Linux fd snapshots. states 49–60 repeats close and checks hooks/fds. Clean streams check emitted warnings under normal filters. Snapshots cannot exclude transient executor creation, fd reuse or filtered warnings. |
| Sleeps and timer heap | 93–106 first/second/awake/next/last for 0 and −1, 108–114 cancelled callback, positive result and NaN type. timers 4–21,50–56 tests size 100/101/128 across half, over half and all but one cancelled, heap order, scheduled flags and final clearance. 24–47 × 54–56 cancels before start, suspended and after finish. |
| Debug off and idle toggle | 35–37,127–145 default, explicit false and idle true then false before any scheduling. |
| Main thread SIGINT | test_asyncio_runner.py 30–46 starts fresh pairs. signals 13–52 enqueues self-signal before waiting on a closed gate. cancel shows cancellation, conversion and restoration. preinstalled and replace show custom handler delivery and preservation, suppress returns, second sends again while suspended and prints cleanup count. |

### B2 • C-7-138

| Scope | Observation |
|---|---|
| gather | 9–28 empty, already done, duplicate and edge membership, 29–52 reverse delivery and ordered repeated result, first error and surviving sibling, collect with exception identity, child vs outer cancellation, pending and released edges. matrix 29–77 also drains Tasks, checks edges and cancellation counts. 55–73 adds shield, wait and as_completed. |
| wait_for | 76–103 None, done and cold at both 0 and −1, step visibility, cancelled/count and cause/context. 104–121 cancellation suppression vs interrupt while draining, child pending and ultimate recovery. |
| Timeout ownership | 124–148,228–233 disabled/immediate/past reschedule/nested/external on same turn. Records expiry inside and out, counts, cancellation status and exception identity, cause and context. exit 4–36,81–82 adds disable after reschedule, suppress, propagate, replace, group and invalid reschedule after exit. |
| TaskGroup | 151–214 success and awaited-by removal, cancel before entry and twice during body, body and two child errors, one yielding cleanup, nested pair, outside cancel vs internal abort, ordered types, parent counts and redelivery. 215–221 split and 235 remaining tasks. exit 39–89 separately covers SystemExit, KeyboardInterrupt, GeneratorExit, ArithmeticError plus cleanup error, CancelledError and both external/group callback orders during body and exit. split 26–50 handles/reraises/replaces across four error shapes including nested and BaseException. origin 8–27 exercises derive during projection. |

### B3 • C-7-139

| Scope | Observation |
|---|---|
| Queues | 16–35 FIFO/LIFO/priority, empty but join pending, task_done and over-release. 37–61 full bounded queue, blocked FIFO putters/getters and cancellation of selected first waiter after wake. queues 5–54 crosses get/put/join, order, victim and stage. |
| Shutdown | 64–97,197–199 graceful/immediate × with/without an item already taken. Blocked getter on separate empty queue, putter and join on full queue, exceptions, drain/removed vs in-flight, post-shutdown refusal and final accounting. |
| Event, Lock, Semaphore | 100–114 set, clear before resumption, cancel, old and new waiter. 117–134,201–208 handoff order including newcomer, selected victim, state, result types and bounded over-release. locks 9–29,33–50,72–93 adds bounded contention and both acquire and context entry. |
| Condition and Barrier | 137–163 notify one then cancel on selection or during reacquisition, cancel again while held, lock state at exception, replacement wakes second without another notify. 166–192 indices, cancellation and replacement, reset/abort, broken state, reuse. locks 45–79 also observes notify_all and barriers with blocked/woken victims. |
| Second loop | 214–225 fast vs contended shared Lock. binding 20–57 primes real blocked operations then cancels and drains before the next run. Queue/Priority/Lifo × put/get/join, Lock/Semaphore/Bounded, Event, Condition and Barrier, plain payloads. |

No missing mandatory positive scenario found. B8 shutdown with a live async generator, real pending/unretrieved reports, failing cleanup sent through the default handler, TaskGroup's already-finished parent and reentrant eager abort remain outside these positives. The handler test supplies a Task directly. It does not prove that the real shutdown path constructs that report.

## Determinism and observables

**High • B1 negative-test flake.** asyncio_runner/stops.txt 28–35 runs a debug loop with the default slow callback threshold. In debug the stop Handle is already debug-enabled. In live the first ready callback turns debug on and the second (stop) is timed. The pin's base_events.py 2061–69 checks the flag per Handle and charges time spent descheduled. test_asyncio_runner.py 81–89 requires empty CPython stderr in both modes. A stall of just 100 ms between clock reads can fail the test before it checks the compiled stop. I reproduced both with delay.py, a trace hook pausing 150 ms at entry to the actual stop callback, leaving the fixture unchanged. Both exit 0 with start/end, but CPython adds “Executing <Handle BaseEventLoop.stop()…> took … seconds” (delay.log). The compiled path stops earlier at debug Handle creation. Set slow_callback_duration to infinity for these two probes, keeping the separate slow probe at zero. Do not ignore arbitrary stderr. This is a risk for the test suite even though neither callback is in the positive case.

**Low within the watchdogs • B1 hour-long sentinels.** 137:67,76–79,116–122,153–157 and timers 7–17. The sleeper sets the Event and installs the timer within one task step. Explicit cancellation is already ready before a due timer can wake the child. For the second launch the parent returns, and the loop still needs the run-until-complete callback. If a whole hour elapses before the next timer scan the sleeper can finish before close. In timers, the live heap root can expire before inspection. I advanced the loop clock by 3,601 s at the next turn with such a timer (pause.py, synthetic, separate from ordinary runs). CPython changed outstanding False 1 to True 0 and shutdown True True 0 to True False 0. First heap sample changed from 100 entries with root retained to 98 and root lost. A real delay that long already exceeds the harness's 120 s or tests' 60 s limit. For strict independence use sleep(inf) for the cancellation-only sleeper and freeze loop time just during the heap sample, keeping distinct offsets. These are the only finite positive deadlines competing with unfinished work I found.

Other scheduling checks against the pinned library:

* 137:58–60,95–106 use ready FIFO and snapshot turns (base_events.py 2048–58). 108–110 cancels synchronously, then only waits for a result. contexts 20–26 enqueues soon before the single due timer is appended. This is reliable on this loop, though a portable loop API alone would not prove it. timers 30–46,54–56 has even the one-microsecond sleep created by a step in the same ready batch as cancellation. The next timer scan cannot overtake the cancel. New and finished surround execution. No equal-deadline order is sampled. states uses zero only. signals 22–38 uses FIFO self-delivery on the main thread with no alarm or outside sender. stops slow 42–47 forces a warning regardless of duration and checks a prefix, never the number.
* 138:30–52 gates partial completion with a turn. 66–72 tests sets by membership/equality and only b is ready before a. 93–121 uses None or nonpositive wait_for, with child queued before the drainer and Events for handshake. 127–137 and exit 8–15 use disabled or already-due deadlines. timeouts.py 65–70 converts each due deadline to call_soon, including both nested zeroes. External cancel joins that same FIFO. exit 70–74 deliberately reverses registration. 163–166,189–203 and split 9–17 use fixed task creation order and equal numbers of ready yields. TaskGroup iterates a set to abort (taskgroups.py 251), but the failures have already run and only one sibling prints cleanup. Errors are appended by completion callback (271). matrix 49–77 separates gates, consumes results by child index, and observes no order of cancelled siblings. origin is synchronous.
* 139 and all three sync fixtures use zero-turn checkpoints, explicit queue capacity, held locks, waiter deques and ordered creation. In particular 128–133 and 153–162 select then cancel before release/resumption as intended. Event/Condition/Barrier traces rely on the pin's deque iteration (locks.py 190,335–349), including broadcast, without relying on general fairness promises for other loops. queues 23,43 and locks 35,56,72 use dict insertion order from the specified permutation. binding iterates a list. No unordered container is printed. The “woken” matrix stage means cancellation after the wake operation, not that every victim was selected. For single-wakeup operations only the first eligible waiter is selected. All victims are covered.
* Case output contains no object repr of the listed kinds, time measurement, address or built-in exception wording. 137:18,160 would expose a handler message on unexpected failure, expected log empty. 138:133 reads time only to make a past deadline. 139:142 prints the supplied cancel arguments, not library prose. The standalone plain diagnostic probe intentionally checks a Future repr outside the cases. No case prints, recognizes or catches a Bella stop. These runs assume ordinary startup. Only test_asyncio_runner.py 17–21 actively clears both debug environment variables. B2/B3 and direct case runs should also start with ambient debug off.

## Deferred behavior

Exact negative checks include status 70, stdout start plus LF only and one stderr line including LF. Expand each entry below with the common prefix `bella: not implemented: `. CPython reaches end for the guarded probes. A printed “caught” would fail.

| Where | Modes | Exact suffix |
|---|---|---|
| test_asyncio_runner.py 51–89, stops 14–62 | debug, live, ambient, origin (extract_stack), current graph | sys._getframe (a frame object: frame introspection, E-02) |
| same | slow, explicit Task graph, default handler with Task under task or future | coroutine.cr_frame (E-02) |
| same and test_asyncio_gather.py 39–45, gather/stops 5–25 | eager factory, group factory and group eager keyword | _asyncio.Task eager_start=True |
| test_asyncio_task.py 50–59 | eager / register | _asyncio.Task eager_start=True / _asyncio._register_eager_task for a native Task |
| same | repr, get_stack, print_stack | coroutine.cr_frame (E-02) |

The old direct Task driver has no catch-all guard, but checks exact streams. test_asyncio_task.py 39–47 also expects empty stdout and 70 with `bella: not implemented: traceback.tb_frame (frame introspection: a compiled program has no frame objects of CPython's, E-02)` plus LF for failed Task/Child stack methods. CPython succeeds. Runner's plain Future control compares full successful diagnostics. The Task-bearing rows check the pin's diagnostic prefix, then the full compiled refusal. Ambient uses BaseSelectorEventLoop to isolate the self-pipe, leaving actual Unix partial-construction cleanup unverified. Low coverage caveat at test_shims.py 51–55,75–78 — the indirect unittest debug refusal expects 70 and cr_frame but compares only the stripped final stderr line. Extra earlier lines could pass there. The new direct debug probes are strict.

## Generated comparisons

matrix 80–86 gives 7 × 3 × 3 × 6 = 378. queues 50–54 gives 3 × 3 × 6 × 3 × 2 = 324. locks 82–94 gives (2+2+2+1+2+3) × 6 × 3 × 2 = 432. Total 1,134 distinct labelled output rows across these products. Binding's 24 lines and the other fixtures are extra. test_asyncio_gather.py 25–36 and test_asyncio_sync.py 16–24 count CPython lines then compare the entire status, stdout and stderr tuples in order. Counts alone cannot pass. test_asyncio_import.run 17–21 uses text=True (universal newline translation, so CRLF vs LF could disappear), seed 0, closed input and a 60 s timeout. No filtering, sorting, stripping or masking of the compared text. splitlines is for counts only.

The fixtures project observations before printing. matrix 5–12,37–41,73–77 reduces errors to type/arguments or recursive group members, sets to membership and counts, edges to booleans. queues 43–47 discards gather results and shows victim state plus traces/accounting. locks 72–79 prints result types. Unprinted changes need not fail. In mutate.py I called each real test function with fresh CPython output, substituting only the candidate provider. Identical replay passed, adding one character on the middle row without changing line count raised AssertionError at gather:36, sync:24 and sync:24 respectively (mutate.log). This probes the comparator independently of actual builds.

## The no-location change

**Confirmed fix, high impact on B2 before the change.** I extracted pipeline/ from 2601c1d3 (HEAD~2) privately with git archive. Against that code, 138 on L1 exited 1 with ValueError about co_firstlineno after printing both split arms. L2 already passed the case. The committed origin.txt run directly on the old evaluators printed two matching derives then exited 1 on both, ValueError on L1 and TypeError on L2 (None as integer). On this revision both match the pin, including the third derive at −1 and “rest”. This exercises a separate failure from just handling every leaf.

frontend.py 283–288,2223–28,2262–72,2277–87 distinguishes 0 (line in force) from −1 (genuinely absent). The append of rest uses 0. Gathering an error and the synthetic cleanup from reraise preparation use −1. These are execution sites, not definitions. coroutines.py 83–103 keeps the first applicable inline line, normalizes translated f_lineno None to −1, and already takes −1 from L1 walkers. At 155–164,186–189,218–225 the positive definition line of the helper is retained for absent sites and its location table is replaced. Both the temporary chain for callee and the cached code for at_site take that path. No fabricated program line 1.

I ran trace.py with CPython -P -s and each default evaluator. It constructs a coroutine in Group.derive and raises RuntimeError on the third derive, so the traceback actually crosses cleanup. All three printed [(10, 'derive'), (20, 'split')] twice, then [(10, 'derive'), (-1, 'split')]. For the traceback entry named split, measured at tb_lasti, results were as follows (cp.trace, l1.trace, l2.trace).

| Leg | co_firstlineno | offset | tb_lineno | covering co_lines() entry | co_positions()[offset // 2] after materialization |
|---|---:|---:|---|---|---|
| CPython | 17 | 110 | None | (110,140,None) | (None,None,None,None) |
| L1 positional helper | 149 | 68 | None | (0,74,None) | (None,None,None,None) |
| L2 translated function | 17 | 4864 | None | (4600,5540,None) | (None,None,None,None) |

The location agrees. The complete code objects and tracebacks differ. L1 exposes the helper's first line, many evaluator frames and no separate program derive frame in this traceback. L2 shows the three program names with different bytecode offsets and columns. These are evaluator limitations, not evidence that the site gained a bogus line. Frame/bytecode inspection here is a reviewer probe (E-02), not proposed compiled case output.

templates.py covers every helper I found at callee and at_site callers. 0xf8 starts an entry with kind 15 (no location), length field 0 (one two-byte unit), no payload and no line delta. The code length includes cache words. Counts for _outer, positional, keywords, store, delete, discard, release were 24, 37, 53, 8, 6, 20, 22. All seven had even code length, retained a positive first line, decoded to exactly one contiguous (0,len(co_code),None) range, one all-None position per unit, disassembly without lines, and None both on the traceback and live frame of a forced exception. No malformed or uncovered entry found.

Searched pipeline/ for replace, co_firstlineno, co_linetable and suspension_code callers. The other setters are eval1.py 453 (call at 493 or eval2.py 305, definition/lambda first line), 1733 (genexpr definition) and eval2.py 317–318 (generator definition or async generator's existing code first line). See frontend.py 2767,3017 and l2/lower.py 168. None uses the current instruction's f_lineno. The −1 rewrites above contain no nested definitions and cannot change those definition lines. No other caller found passing −1 or None for a pipeline-generated program. This conclusion covers the front end's output, not arbitrary hand-constructed invalid IR.

## Runtime type census

**Moderate • avoidable false type facts.** CPython returns lists and both evaluators preserve them. The L2 oracle copies the fixed-arity tuple overloads in mypy's asyncio/tasks.pyi. No wrong visible result occurred. These are seven distinct reported places, not seven different gather calls.

| Case/function | Lines | Observed vs inferred | Can keep the observation? |
|---|---|---|---|
| 137 | none | no report file created | No change needed. |
| 138 gathers | 22 | list vs tuple[int,int,int] | Yes. At 21 use gather(*[a, b, a]). Empty gather at 16 is already fine. |
| 138 gathers | 43,44,45 | list vs tuple[object,object,object] at await, iteration and indexing | Yes for all three. At 27 unpack [left, right, left] and retain return_exceptions. |
| 139 shutdown | 79,80 | list vs tuple[object,object] at await and use | Yes for both. At 79 use gather(*[getter, putter], return_exceptions=True). |
| 139 barriers | 175 | list vs tuple[int,int,int] | Yes. Use gather(*[a, barrier.wait(), barrier.wait()]). |

With those four call changes only in private copies (typeprobe/b2.py and b3.py), strict cold mypy passed and the L2 report runs produced no entries. Both CPython and L2 had identical output to the original for each. List unpacking selects the variadic overload, preserving evaluation order, duplicate identities, actual list result, failures and calls to gather. No cast, ignore, conversion of the result or lost check. See 138.txt, 139.txt, typecheck.sh and typecheck.log.

## Older evaluator failures

The literal star|group|origin filename search includes starred and start as well. Across those 11 cases plus 137 and 139, harness check yielded 19 passes and 7 differences in 26 checks. Repeating the failures with 2601c1d3 produced identical diffs for all seven (diff.py, before.log, evals.log). None is a new regression. Those failing legs do not list these cases in their eval1/eval2 baselines.

* **Medium, semantics and traceback** C-3-62 on both. CPython's invalid later match has only ValueError left in the context. Both also show TypeError. L1 bare raise shows internal offsets [1134,990,1099,1242] for [4]. L2 naked reraise gives [-39] for [-39,3].
* **Medium, identity** C-3-92 L1 loses exact starred tuple identity (e.g. program's class True becomes False and two-item cache count 0 becomes 4). L2 passes.
* **Medium, reporting** C-8-12 L1 emits internal frames for raised:15. Both replace the final full uncaught tree at line 77 with a two-line summary.
* **Medium, warnings** C-8-19 both omit code-generator SyntaxWarnings including the literal comparisons on 34 and 36. Both stdout (children) and stderr differ.

## Run ledger

All commands use the local .venv/bin/python (P below) and ordinary startup unless noted. I copied the tracked sources with git ls-files and tar, copied the val helpers and existing intermediate caches without the case executables, and linked the pin and shared slot lock files. All generated files including TMPDIR stayed under val/a195. No expectation recording. The slots were busy at the start. Free space was at least 100 GiB at the build checks.

* `P -m mypy --no-incremental --strict --warn-unreachable --disallow-any-explicit --follow-imports=silent --python-version 3.15 CASE` individually gave “Success: no issues found in 1 source file” three times. `P -m tools.bella_lint CASE` exited 0 three times. `P conformance/harness.py verify --filter PREFIX` gave “verify: 2/2 expectations reproduced by CPython 3.15.2” each for C-7-137_, C-7-138_, C-7-139_ (check.sh, check.log).
* `BELLA_CHECK_TYPES=report BELLA_TYPES_REPORT=$D/N.txt P -P pipeline/l2/run.py CASE`, D = absolute val/a195, N = 137–139, all exit 0 and stdout checked against the JSON. `P -Walways -P -s CASE` also matched, clean stderr (refcheck.py). All 13 runner/gather diagnostic modes separately reached start/end on the reference.
* `P conformance/harness.py check --filter PREFIX --runner "$PWD/.venv/bin/python $PWD/pipeline/LEVEL/run.py {case}"` individually, LEVEL l1 and l2. Each new case “1/1 passed” on both. Both also passed C-3-16,49,50, C-7-71,74 and C-8-16. C-3-92 passed L2 only. Each other difference above gave “0/1 passed”. Old-code control repeated C-3-62,92, C-7-138,71,74 and C-8-12,16,19 with the previous pipeline.
* closure.py ran `P -P -s pipeline/LEVEL/run.py --modules closure CASE` directly for all six pairs against the JSON, 1,200 s watchdog. All six “0 True True” (status, stdout match, empty stderr). provenance.py separately showed pipeline.l1.modules eval1_loader.<locals>.exec_module for asyncio and base_events, runners, events, tasks, taskgroups, timeouts, queues, locks, mixins on both, versus _LoaderBasics.exec_module on CPython. All three showed built-in True True for _asyncio and identity of Task and Future (see *.prov).
* fixtures.py compared `P -P -s FILE [MODE]` with `P pipeline/LEVEL/run.py FILE [MODE]` on every new non-stop fixture, including five self-SIGINT modes. All 15 runs per evaluator gave “0 True b''” (fixtures.log). Additional probes and controls described above.
* repeat.py plain ran `PYTHONHASHSEED=N P -P -s CASE` for N = 0…29, fresh process each. Each gave “30 / 30 OK” against the exact recorded bytes with exit 0 and empty stderr (plain.log). Plain means no review load processes, not exclusive use of this shared host.
* `P val/wcase.py PREFIX` gave “1/1 passed” each, using the local g++ 16.2.1, under slot control. No abnormal case exits. repeat.py load started eight independent Python busy loops, checked all eight alive after each batch, then terminated and waited for each in finally. It reran each reference at 0…29 and each new wcase executable at 0…19 under those same processes. Three “30 / 30 OK”, three “20 / 20 OK”, “stopped 8” (load.log). All 240 repeats including plain matched bytes, empty stderr, exit 0.
* `P -m pytest -q -p no:cacheprovider -n 4 pipeline/tests -k "eval2"` then `-k "origin or except_star or exception_group"` in a slot. Both reached [100%] with status 0, 86 and 9 dots respectively. The repository's extra -q suppresses the summary. See eval2.log, origin.log and selected.log (combined collection 95/3037).
* Two neighbours have weaker diagnostic comparisons. I separately built copies of test_shims.PROGRAM and the private import fixture via `BELLA_ORACLE=off P val/wbuild.py a195 main.py prog.py` (paths under neg). Running the first with “async test” gave 70, first and only stderr line `bella: not implemented: coroutine.cr_frame (E-02)`. The second with “private” gave 70, first line `bella: not implemented: the subclasses of the built-in type 'object': CPython's list names its own classes` (neg.log).
* I also repeated the injected pause on a private copy setting the slow threshold to infinity before the branches. Both debug and live then ran cleanly on CPython, and slow still emitted its Task warning (timing/result.log). This is a suggested test correction, not a change to the reviewed sources.
* `P val/wtest.py pipeline/tests/test_asyncio_{runner,gather,sync,task,future,running_loop,import}.py pipeline/tests/test_shims.py` gave 45 dots [100%], no skips or failures (wtest.log). This verifies the status and full stderr assertions in the deferred-behavior table, including the 10 Runner and two TaskGroup negatives. No unexpected compiled termination observed. I removed the private source trees, intermediates, temporary directories and executables after the runs. Logs and small probes remain beside this report.

## Limits and verdicts

I did not query remote CI, run the full suite, corpus, image, target or performance gates, independently repeat layout certification, or exercise deferred functionality beyond the probes described. No compiler plan changed. The single-row mutations test comparison sensitivity. They do not test compiler plan validation. I did not compile the proposed typing or timing edits. No tracked changes or git state changes.

| Row | Verdict | Action |
|---|---|---|
| B1 | **Hold** | Eliminate unintended slow-callback diagnostics from debug/live in runner/stops.txt, preserving strict stderr and the forced slow row. The issue is in the reference half of the differential test. All ordinary case runs passed. Hour-long sentinel and indirect shim coverage caveats are lower priority. |
| B2 | **Accept with open items** | Use the two variadic gather forms to clear the four reported places. Keep the evaluator fix. Cleanup origin and the missing traceback line match CPython. Broader pre-existing traceback and context discrepancies remain separate. |
| B3 | **Accept with open items** | Clear the three reported places with the two variadic gather forms. No missing synchronization scenario or load-dependent outcome found. |
