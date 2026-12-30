# A212 • Review of the async gate applications

Reviewed a5bbaae3 and 41e3bc08 against the 2026-12-25 study §4, especially T1, T2 and measurement item 3. Paths to evidence are relative to val/a212/. Scope is the two applications and their plumbing. No outside hosts, nightly lookup, corpus or full suites. Core limit zero. CPython 3.15.2 from .venv. The original tracked tree was clean at start.

**Easy A — accept with the listed open items. Tricky A — hold for write backpressure.** All twelve Bella runs agreed with CPython. Orders still passed with an early queue join. Echo still passed with a no-op drain, an early stream close wait or lost handler exceptions. The instrumentation, fault results and concrete acceptance condition appear in A212-02 through A212-06, A212-09 and A212-12.

## A212-01 • What the recording can certify

The expected outputs include 12 ordered rows and one parse diagnostic within those rows (line 5, column 28), or seven indexed digests and cancellation of index 7, then shutdown counts. The programs return 0 even for nonzero diagnostic counters. A failing counter is detected by the runner's byte comparison at targets/run_targets.py check, so checking status alone would be insufficient. Neither recording contains a write buffer or pause observation. T2 asks for backpressure and cancellation transcripts. I test those paths separately below.

## A212-02 • Easy A genuinely exercises both bounds

`features.py` generates the two `*_observed.py` copies and runs them under the pin, seed 0. Its awaitable forwards the underlying iterator's yields and records a suspension only if the iterator actually yields. Extra observation goes to stderr, captured in features.log. Both original stdout streams still matched.

* Orders lines 46–111 use ordinary TaskGroup, sentinels, finally/task_done and an ordered collector. Puts of rows 3, 5, 7, 9 and 11 and two sentinels actually suspended at 2/2. Reply puts for 1 and 6 also suspended at 2/2. Inbox join waited with four unfinished jobs. Outbox join after group exit entered at zero.
* Workers Task-3/4/5 read the request via reply (25–43) after item yields, including row 1 after rows 2, 3, 5, 4 and 7. All twelve resets read zero. The empty order and malformed row return without item yields. Row 5 produced the expected JSONDecodeError column 28 and processing continued. Actual outbox posts were 2,3,5,4,7,1,8,9,6,11,12,10. The collector emitted 1–12.
* The eight done tasks were process, producer, three workers, collector and two Runner shutdown tasks. The artificial yields make otherwise synchronous arithmetic interleave. The task factory and private loop inspection are measurement code.

## A212-03 • Tricky A splits and cancels in flight, but never waits for write capacity

* Echo lines 53–63 and 106–123 use an Event handshake. On IPv4 loopback with an assigned nonzero port, both initial fragments (1 and 7 bytes) were received before either tail was sent. Server read sizes by index were 0 → 1+3+10, 1 → 7+7, 2 → 4+31, 3 → 2+2+23, 4 → 9+8, 5 → 3+1+23, 6 → 5+22, 7 → 8+15. Index 0 split the prefix into hex 00 and 00000a. The next read suspended on each frame. These are stream reads, independent of packet boundaries.
* At line 136 both Events were set. The server had validated the complete last body and was waiting for EOF. Each live task's waiter was its reader's actual pending waiter. After the exchange was cancelled the server read empty bytes. Of eleven tasks only Echo.exchange was cancelled. The other ten were process, one server address helper, two clients, two accepts, two handlers and two shutdown tasks. Seven length/checksum pairs and the cancellation are printed in index order.
* Every one of 25 drain calls (two stream IDs, sixteen pieces and seven echoes) entered with zero buffered bytes, unpaused protocol, low/high 16384/65536. None yielded. Even the whole workload is smaller than one high watermark. The per-fragment handshake provides application pacing only. The table's API is present, but T2's write backpressure is missing. Require a reproducible paused writer, an observed blocked drain and a controlled resume in the gate. Use a gated reader and sufficient bounded data with explicit watermarks, or a separate deterministic flow-control case. Check the sequence without printing timing or a kernel-dependent byte count.

## A212-04 • Shutdown counters detect isolated failures with some limits

mutate.py ran generated driver copies from mutants/ in fresh seed-0 subprocesses. The controls match. mutate.log compares stdout bytes, stderr and status with the pinned recording. Files ending .observed record independent probe values only. Common code is orders 114–173 and echo 166–237. Each injection below ran separately and returned 0.

| Fault | Orders observable | Echo observable |
|---|---|---|
| Extra factory task waiting indefinitely when main returns | done=9/9 cancelled=1 pending=0 | done=12/12 cancelled=2 pending=0 |
| Extra task created at close after Runner cleanup | done=8/9 cancelled=0 pending=1 | done=11/12 cancelled=1 pending=1 |
| Close retains a ready Handle with payload | ready=1 | ready=1 |
| Close retains a TimerHandle with payload | scheduled=1 | scheduled=1 |
| Retain open socket through report | fd_delta=1 | fd_delta=1 |
| Raise ValueError from `__del__` | unraisable=1 | unraisable=1 |
| warnings.warn | warnings=1 | warnings=1 |
| Call loop.run_in_executor and catch its RuntimeError | executor=1 | executor=1 |

The pending cases also emitted `Task was destroyed but it is pending!` first on stderr. Runner cancels the ordinary orphan. A normal one-hour timer is correctly discarded at close, so to test *after* close the defective close preserved and reinserted the actual handles. No listed counter was inert.

* Directly constructing and awaiting an extra asyncio.Task bypassed the factory and matched both recordings (direct_task). `all_tasks` sees unfinished tasks only. Counts cannot distinguish the identities of two completed tasks, or detect all exceptional completions.
* The callback snapshots measure the two loop queues at report time. A saved callback run once after close left no entry. Checks miss detached handles retained elsewhere. The FD check measures a net count. Closing a pre-existing socket and leaking another (offset_socket) passed both. Distinct resource identities or explicit checks on owned sockets would be stronger.
* The hooks bracket run and one collection, excluding imports and later interpreter teardown. The executor override detects loop dispatch and prevents actual submission. It cannot certify every direct thread or pool API. These are limits on claims about the counters, with no evidence of an actual leak in the normal drivers.

## A212-05 • Stability, watchdogs and deployment

`seeds.py` launched the original drivers from targets/ with runner env_for, a new session, piped stdout/stderr and /dev/null stdin. Seeds 21200–21219 without added workers, 21220–21239 with one continuously busy process pinned on each CPU 0–15. All 80 matched full bytes, empty stderr and exit 0. No claim of an idle host. Whole-process seconds from seeds.log follow.

| CPython | No added load, min / median / max | Added load, min / median / max |
|---|---|---|
| Orders | 0.6913 / 0.7984 / 1.2698 | 0.6708 / 1.1343 / 1.9263 |
| Echo | 0.5397 / 0.9740 / 1.4600 | 0.7778 / 1.2571 / 2.0048 |

* Orders reads a local file before the loop. Each positive-length order yields once per item via sleep(0). The producer can block on any data or sentinel put and then joins the inbox. Each worker waits for input, handles it and can wait for output capacity. The collector takes exactly twelve replies and never waits on the next missing index before draining more. Each get has one task_done, including sentinels. Three workers can end after three sentinels. Group exit waits on all five children, then outbox join at zero. There is no driver timeout. Broken counts can hang until run_targets.py's 600 s per-process timeout (BELLA_TARGET_TIMEOUT override, 3600 in the Docker checks-rest job). The 12 s missed_done limit in mutate.py is my shorter external watchdog.
* Echo wraps startup, accepts, connections, TaskGroups and cleanup in timeout(180). The accept callback creates each handler in the outer group. Each client writes its ID and drains. A client sends the first fragment before waiting on its own Event and, for the first pair, its peer's. Each handler sets its fragment Event as soon as it has its own cut, so both clients can release each other. Then each client sends the rest, drains, reads exact length and body. Servers drain seven replies. On the last exchange, reading is signalled before waiting for a header, started after the server reads the body. The parent awaits both before cancel and joins the child. Both servers wait on client EOF. Client finally closes the stream, allowing server EOF before group exit. Every writer close/wait_closed has a separate 180 s timeout. Server close/wait_closed in finally has another. A stalled receive with the outer limit shortened to 0.25 s printed the echo watchdog diagnostic and exited 1. A writer timeout can surface as an ExceptionGroup. Nested cleanup can extend elapsed time. The outer process timeout also covers Runner cancellation, shutdown_asyncgens and shutdown_default_executor in both drivers and a stuck event loop.
* Neither prints a port, fd number, timing, worker assignment, task name or kernel read size. Orders sorts keys and flushes by input line. Echo uses assigned port only to connect, prints in input order and reports agreed cuts. Printed active-worker count and waited flag rely on the fixed workload and default yielding scheduler. All workers get work and the producer fills a capacity-two queue before a consumer can drain it on the pin. The intentionally reversed starts below preserved both outputs. Task totals include CPython implementation helpers and could change with another version. Fixed Linux /proc, a stable descriptor baseline, socketpair/selector support and for Echo available loopback ports and no unrelated peer are environmental assumptions. An exhausted host or long descheduling can break the run.
* `container.py` in the local bella:task1 image with --pull=never --network none --read-only --user 0:0 --ulimit core=0:0 and read-only mounts confirmed uid 0, Seccomp 2, CPython 3.15.2. Seeds 0–3 each matched, 0.875–1.189 s orders, 0.787–1.040 s echo (container.log). All runs finished well inside the watchdogs. I did not isolate the effect of uid. Numeric loopback also passed with socket.getaddrinfo/getnameinfo replaced by failures. This tests that image's CPython under its default filter. A policy denying local sockets or /proc access would break assumptions. Compiler build time is separate.

## A212-06 • Which runtime errors would pass

mutate.log, generated copies and their .observed files are the evidence. “Same” means the runner would accept all three observables. A dash means no relevant operation in that application, so the proposed bug alone leaves it unchanged by inspection.

| Change | Orders | Echo |
|---|---|---|
| 1. Reverse TaskGroup child starts by moving newly scheduled first steps to the front | Same, collector then workers 5/4/3 then producer | Same, client 4 then 3 |
| 2. Share a request cell across tasks, clearing it on reset | Diff, A17 carries line 8 instead of 1, exit 0 | — no per-request context read |
| 3. Queue.join immediately returns | Same even with four unfinished jobs. Group exit masks the early producer return | — |
| 4. readexactly(4) yields only three bytes | — | Diff, exit 1 |
| 5. drain returns immediately | — | Same, no paused write |
| 6. Deliver final cancel to serving task instead of exchange | — no explicit cancellation on success | Diff, exit 1 |
| 7. StreamWriter.wait_closed returns immediately | — | Same, four open fds with protocol close futures still incomplete at return. Later loop turns finish closing them |
| 8. A data callback executes once after close | Same, probe logged closed True | Same, probe logged closed True |
| 9. TaskGroup drops child exceptions | Same on normal run. With a late collector failure still diff, exit 1 from explicit result retrieval | Same on normal run. Even injected late handler failures consumed and dropped twice passed |
| 10. Off by one task_done | Extra decrement diff, exit 1. Omitted decrement timed out | — |

For 9, both injected controls fail with normal TaskGroup handling. The malformed row is caught inside handle, so the child succeeds. The mutant consumes the exception and completes group accounting without propagating it. Orders explicitly retrieves all five results. Echo has no corresponding check of handler exceptions. For 3, making Queue.full always false separately changed waited to False. The printed flag measures a predicate. It does not by itself prove a put suspended.

Abnormal mutation outcomes, dropped after observing status and first stderr line (mutate.log). Both late_child controls, easy extra_done, echo short and echo wrong_cancel exited 1 with `  + Exception Group Traceback (most recent call last):`. The easy lost_child copy exited 1 with `Traceback (most recent call last):`. The easy missed_done copy exceeded 12 s, no stderr. The stalled echo copy exited 1 with empty stderr and stdout `error: echo watchdog expired`. Both unmodified applications ran normally.

## A212-07 • Scheduling and dialect checks

schedule.py loaded run_targets.py and targets.toml via git show for 14484025, a5bbaae3 and 41e3bc08. It ran the default check plans with one worker and a recording-backed run_one, comparing ordered name, seed, phase flag, driver and argv for each existing target. No execution of the old programs for this comparison. schedule.log shows CPython 15 → 17 → 19 and custom 6 → 8 → 10. Existing calls identical. Each of the original six gets CPython 0 and 1, plus 0 with omissions for slugs, sales and tokens, custom 0 only. Each new later-stage target adds 0 and 1 to both plans. Implicit checks now require loopback. record still uses seed 0.

The option defaults false. env_for sets PYTHONHASHSEED explicitly, l1/run.py and l2/run.py use setdefault, runtime/src/core.cpp reads the environment. test_async_gate_checks_both_runner_seeds passed. It checks sorted calls for explicit names using a mock. It would miss regressions in legacy selection, phase flags or forwarding to a subprocess. Add a default-plan regression test. Makefile targets-eval1/2 still name the original three, so the ordinary evaluator jobs skip both async applications. targets-compiled and targets-check use unfiltered checks. Add explicit two-seed evaluator coverage for this gate.

checks.log records success on both original drivers with pinned `-m mypy --no-incremental --strict --warn-unreachable --disallow-any-explicit --follow-imports=silent --python-version 3.15` using a local cache dir and `-m tools.bella_lint`. Only the new pytest node was run.

## A212-08 • Closure reproduction

Copied inputs into regen/ with no output locks, then ran the pinned `tools/closure.py --all-targets` there to compute the summary including the older targets. The closure tool includes runtime import observation. Regeneration returned 0, recursive diff of all eight lock files returned 0 and cmp of closure-summary.json returned 0 (closure.log). Checked authoritative flags and empty errors/notes independently since a later-stage closure error need not make the command fail. delta.py and delta.log count source/frozen compiled library lines, excluding programs, mapped modules and shims, and compare the old summary from HEAD~2.

| Driver | Modules including program | Compiled modules / lines | Core / mapped / shim | Driver lines |
|---|---:|---:|---:|---:|
| Orders | 267 | 209 / 112769 | 18 / 33 / 6 | 177 |
| Echo | 262 | 205 / 111464 | 18 / 32 / 6 | 241 |

Each adds the same 44 library modules over the old six or 1a (38 compiled, 19041 lines, 4 mapped, 2 shims). The full list is in delta.log. The mapped additions are _asyncio, _interpreters, _queue and _socket. concurrent.futures.interpreter and .process are shims. Echo adds no library to Orders, removes _json and four json modules. Both already close over struct. Only later changes among increments, from 4 modules / 5744 compiled lines to 48 / 24785. Presence in the closure does not demonstrate execution of every operation.

## A212-09 • Positive control for the write-side gap

I changed index 2 **only in a separate CPython experiment**. pressure.py generates pressure_real.py and pressure_noop.py. A 512 KiB body, SO_SNDBUF request of 8192, transport high/low of 16384/4096 and an Event gating server consumption let a call_soon callback sample the drain waiter before releasing the reader. Both seeds 0 and 1 printed the following predicates in pressure.log (paused after write, waiter present before return, resumed on return, buffer at or below low on return).

```
real    pressure True True True True
no-op   pressure True False False False
```

All other lines matched between these two variants, including the new checksum, and both exited 0 with empty stderr. Even a larger transfer needs a direct observation. This demonstrates feasibility on this kernel. Buffering varies across hosts, and a 512 KiB checksum loop would add interpreter work.

## A212-10 • Container check of existing binaries

Separately mounted the pre-existing async_easy_orders-2b535e8f368bdaa1 and async_tricky_echo-44255761c182ad30 executables read-only in the same local image and isolation settings. container_compiled.log records uid 0, Seccomp 2, both seeds matching with empty stderr, 0.209–0.239 s orders and 0.288–0.438 s echo. This small host-specific sample complements the CPython container runs. The independent build/runner comparison follows separately.

## A212-11 • Reproduction of the legs

The original pinned `targets/run_targets.py check --target NAME -v` was run once for each name (cpython-easy.log, cpython-tricky.log). For the compiler and evaluator runs, legs.py uses an isolated copy with unchanged pipeline, validation, runtime, support files and targets. This confines staging files, generated code, cache writes, and build notes to this review. A copy of the unit and runtime caches seeds the build. No target executables or target pointer files were copied there. The build process takes the shared val.slots.held lock and checks free space before warming each driver via val/wrun.py in the runner environment, then uses BELLA_JOBS=1 for the compiled check. The evaluator runs use two workers, BELLA_CHECK_TYPES=1 on L2. Each runner gets its own child process per seed. The actual command lines are in eval.log and build.log. These are the templates, with P the absolute pinned interpreter and R the private source root.

```
$P -P $R/pipeline/l1/run.py --modules closure --lock closure/{name}.lock.json {driver} {argv}
$P -P $R/pipeline/l2/run.py --modules closure --lock closure/{name}.lock.json {driver} {argv}
$P -P $R/pipeline/build.py --run {driver} {argv}
```

### CPython and Orders evaluators

Individual check commands exited 0. Lines below are grouped by runner. Each pair ended with `all targets agree with the recording`.

```
CPython
ok   async_easy_orders (seed 0)
ok   async_easy_orders (seed 1)
ok   async_tricky_echo (seed 0)
ok   async_tricky_echo (seed 1)

eval1
ok   async_easy_orders (seed 0)
ok   async_easy_orders (seed 1)

eval2 checked
ok   async_easy_orders (seed 0)
ok   async_easy_orders (seed 1)
```

On this shared host the two-seed checks took 333.78 s eval1 and 392.67 s eval2 for Orders. The runner times include closure processing. The warm Orders execution matched before the compiled check.

### Orders compiled and Echo eval1

```
compiled
ok   async_easy_orders (seed 0)
ok   async_easy_orders (seed 1)
all targets agree with the recording

eval1
ok   async_tricky_echo (seed 0)
ok   async_tricky_echo (seed 1)
all targets agree with the recording
```

Both commands exited 0. Orders compiled took 42.13 s for both checks after warming, Echo eval1 took 160.49 s. The private 93261512-byte Orders executable was deleted before warming Echo.

### Echo compiled

```
ok   async_tricky_echo (seed 0)
ok   async_tricky_echo (seed 1)
all targets agree with the recording
```

Exit 0. Warmed in 307.22 s with matching output, then 98.16 s for the two-seed compiled check. Removed the private 93184768-byte executable. Free space checks in build.log were 92/91 GiB for Orders and 90/91 GiB for Echo. The host compiler was GCC 16.2.1 (Red Hat build), distinct from the GCC 16.2.0 reference image.

### Echo eval2 checked

```
ok   async_tricky_echo (seed 0)
ok   async_tricky_echo (seed 1)
all targets agree with the recording
```

Exit 0. The parallel two-seed command took 558.82 s on this busy machine. This is close to the default 600 s per child. That is a harness risk on shared CPUs even when the application is fast. The 180 s timeout starts inside the application, after evaluator preparation. Allow headroom for closure processing using the runner's existing timeout override in integration. No runtime stop, type failure or observable difference on any of the twelve Bella comparisons. All had the recorded stdout, empty stderr and exit 0.

The private runner, driver, expectation and lock copies compared equal to the originals. Temporary source trees, copied caches, binaries and regenerated locks were removed. prepare.sh documents how to recreate the scratch inputs. Run scripts from the checkout root with the pinned Python, core size zero, bytecode writes off and TMPDIR under val/a212/. The review probes use CPython internals deliberately and are separate from the typed drivers.

## A212-12 • Verdict and remaining gate work

**Easy A — accept with the listed open items.** The application earns its row. The three workers, two bounds, overlapping request contexts, JSON recovery and reordering are live. Two open items concern what the recording can detect. First, add a controlled join check with an outstanding job held by an Event, observe that the joiner remains blocked, then acknowledge the job and observe release. Second, force a producer to encounter a full queue with the consumer gated and record actual suspension and wakeup. These can be focused cases alongside Orders. The present waited flag alone and group exit cannot certify these semantics.

**Tricky A — hold.** The two-client framing, genuine partial header and in-progress cancellation earn their parts of the row. The blocking issue is T2 backpressure. Before accepting Tricky A as that measurement, require a deterministic write-side pause → waiting drain → peer progress → resume observable, with a no-op drain failing the comparison. Integrate it in the target or explicitly pair the target with a mandatory flow-control case. Verify the changed measurement on the pin and all three legs, both seeds, with the same cleanup checks. The proof in A212-09 shows why just increasing the payload would be insufficient. The other mutation gaps below call for separate gate cases.

**Beyond this pair.** Priorities from the false passes are ordered child starts where CPython guarantees order, child failure and ExceptionGroup propagation with sibling cancellation and awaited cleanup, task-local context inheritance and restoration, stream close completion at the await boundary, and forbidding callback execution after close. Exercise cancellation during queue operations and reads, truncated frames/EOF, timeout expiry and cleanup, async iteration and async generator finalization, and a Unix socketpair case. Verify the actual executor stop with its exact diagnostic and exit 70 separately, including inside a broad catch. The loop overrides here intercept calls before they reach that implementation.

Wire both application evaluator checks into the increment gate explicitly. Retain the study's independent public-name, signature, re-export, behavior and agreed-stop inventory, checked layouts and mutation results, and have integration run the full baselines. This review covers the two applications only. Shared-host timings do not establish quiet-machine performance.
