# Bella timing review at 6183d2ee

I read CLAUDE.md first and used local inputs only. No remote CI lookup. I compared the complete HEAD~1 diff (15 files, 41 inserted lines, 32 removed) with the published sources at 8f8783d6. The first disk check showed 90 GiB free. To isolate compiler output, caches and temporary files, I use a private copy of the tracked tree here and the worktree's build slot coordinator.

**Verdict — changes still needed.** All fifteen programs agree with the publication in ordinary runs. The wakeup race and five follow-up reads are fixed for the tested orders. Complete delivery loss still defeats ten programs, two late orders can pass without an interruption, and repeated stalls exhaust the single sendall deadline. The one quiet coverage warning is 85 on CPython. No difference between the two implementations was found in the paired output checks.

## First finding from the owner modules

test_select_select.compare_program and test_socket_type.compare allow 30 seconds **per process**, independently for Python and Bella, outside compilation. The four selector classes each run three waits of up to ten seconds. Already the first three misses leave no allowance for startup or the other nine. The interrupt action prints an empty readiness list even on ordinary timeout, so missing that particular action can be invisible. Both effects were confirmed in copies.

### Silent miss in selectors

In `probe/selectors/prog.py lost 0` only the interrupt in SelectSelector has its timer omitted. CPython took 10.527 s and exited 0 with all published bytes and 11 actions, compared with 12 in N. The library catches InterruptedError and returns an empty list. A plain timeout also returns an empty list. Both print `wake []`. The branch on action in the new code never reads on this row. This is inherited ambiguity, now with a longer wait. Check a handler flag as well as the result if missing this action should fail the test. The gap is different from the wake action failing to deliver data.

### A delayed write can affect the *next* wait

With SIGALRM blocked for the initial wait, unblocking it between return and cleanup in 118 permits a write after the empty result. The guarded read correctly skips it. The next select then finds that byte and can finish before the exception. In 120 all three selectors share the same pipe. The next selector's registration check can find the stale byte and the next wake can succeed without an action. At 50 ms CPython changed lines starting at 20 in 118 and 18 in 120, with only two of 120's three actions. Unblocking after cleanup changed just line 20 or 18. The first failure remains detectable, but subsequent rows cease to isolate what went wrong. These tests force a full 10 s expiry. A single five-second pause does not by itself cross this limit.

### Case checks

All six verify invocations reported 2/2. All six individual cold strict mypy commands were clean. Only 118, 119, 120 and 122 occur in eval1-baseline.txt and eval2-baseline.txt, and each passed 1/1 on both listed legs. All six occur in evalc-baseline.txt. No differences under conformance/expected from HEAD~2. See cases.log. First ordinary CPython comparison, old.log versus new.log, matched exit status and both streams for all 15. The references come from git show HEAD~2, independently of the worker report.

## Cost of losing delivery

These are seconds on the program's own clocks. I add waits that can actually consume time in the absence of the alarm. Descriptor checks with data already queued, invalid arguments, immediate writable ends, EOF and zero polls do not add their nominal timeout. Rounding, interpreter start, scheduling and ordinary work are extra. The cost of losing **one tick** of a periodic timer is different from losing every delivery. Here `miss 0` omits all timer starts and leaves the original operations and deadlines. A dash in the headroom column means the program has no guaranteed margin. The six cases have the default 120 s including compilation in conformance/harness.py. The last nine have a 30 s limit on each leg excluding compilation. The specific owners are given below.

|Program|Timed work if each row were reached|What happens with no delivery|Outer margin before overhead|
|---|---|---|---|
|118|0.0001 + 10 + 10|Both selects expire. No byte and no raised line.|about 100 s for build and rest|
|119|about 0.001 + 10|No registration edit, empty snapshot. The final HUP and NVAL are immediately available.|about 110 s|
|120|initial epoll about 0.001 + 3 × (0.001 + 10)|Three empty signal rows, no reads.|about 90 s|
|122|0.01 + 10 + 10|First timed recv_into raises uncaught TimeoutError after about 10.01, so the second alarm row is unreachable on total loss.|about 110 s on total loss, 100 by sum|
|76|8 × 20 + 4 × 0.3 = 161.2 in timed waits and fallback writers alone|Two long sleeps, three child writes, a signal wait, two long lock waits and four NAPs. The first plain pause can block indefinitely. So can the raising, counted and restart-test pauses and the wakeup read. Turn counts are no wall clock bound.|—|
|85|24 timed workloads, no deadline on any|The timer is the interruption being tested. Without it, finite regex and integer workloads can outlast the harness.|—|
|epoll|10|No close during poll. Empty events and still open.|20 s|
|interrupt|10 + 10 + 0.04, plus untimed wake|Blocks at first select even with a nonblocking pipe.|—|
|poll_signal|2 × 10|Two empty polls, no registration edit.|10 s|
|selectors|4 × 3 × 10 plus four small empty checks, about 120.004|The first class consumes the owner limit by itself. A too-early interrupt can also cause a retry, with no attempt limit.|—|
|datagram_signals|5 × 10 + 2 + 3 × 0.01 = 52.03, plus six untimed rows|First untimed recvfrom stalls. Timed part alone exceeds owner.|—|
|partial|20|One failed sendall ends with uncaught TimeoutError. There is no per-drain extension.|10 s|
|sendmsg_signals|2 × 10 + 0.01 plus two untimed rows|First untimed sendmsg stalls on a full socket.|—|
|signals|2 × 10 + 0.3 plus two untimed rows|First recv_into stalls.|—|
|tcp_signals|4 × 10 + 3 × 0.01 = 40.03 plus untimed rows|First untimed accept stalls. Later connect waits have no Python deadline. Timed part alone exceeds owner.|—|

test_socket_bytes owns signals and partial. test_socket_datagrams, test_socket_tcp and test_socket_sendmsg own the other socket fixtures. test_select_epoll owns epoll and selectors, test_select_poll owns poll_signal and test_select_select owns interrupt. Ending through the outer TimeoutExpired or an uncaught error is different from printing a differing result line. In particular neither 122 nor partial prints such a line on its first failed transfer.

## Reading the 15 patches

I read git diff HEAD~1 in full. None adds a one-shot wait, rearms a timer in a handler, opens an active region during cleanup or adds work between a guard and its claim. The changed timer start in 76 is in arm, called inside the protected try. The periodic interval survives and disarm marks the region inactive before cancelling. The old literal exceptions still matter. In tcp_signals the next statement is the tick increment, then a branch. The first resumed accept deliberately leaves eligibility open. Each failed buffer or snapshot probe can restore eligibility, and datagram recvfrom clears a spare array before cancellation. In partial the claim is for one drain and no handler-side cancellation occurs. In 76 once keeps the timer to wake pause, counts and arrives count several turns, and 85 on_timer cancels only on the requested arrival. The single-action handlers using claim delegate the guard, store and cancellation to it. These details prevent an unconditional claim of literal four-rule compliance.

* **118** describes two waits correctly. Each 3 becomes 10. Only the first single-fd read set admits a read. No other consumer exists and w is open. If a timeout wins over a late writer the captured list stays empty. This test of the returned list never polls again.
* **119** now describes both possible meanings of successful nested poll correctly. Its 10000 ms outer wait retains the old registration snapshot. The zero poll shown after cleanup reports current registrations. Only a nonempty snapshot authorizes reading. The only other end is open and there is no competing consumer.
* **120** uses 10 in each of three exercises. The registration includes write interest, but r is a pipe's read end and the writer remains open. Ordinary nonempty results mean readable data. See the carry-over experiment above. The alias and shared epoll description still fits.
* **122** puts 10 on the receiver for both active calls after the 0.01 rejection. The later makefile owner uses that setting too, with data and EOF already supplied. The docstring and sources still describe the reads, buffer export and descriptor ownership.
* **76** qualifies the early-arrival assurance, correctly describes the child for handler-written data, and no longer promises termination on lost alarms. SOON 0.005 → 0.020 affects real, virtual and profiling timers. EVERY stays 0.020. LONG 5 → 20 also changes the elapsed test from 2.5 to 10 seconds, the arrival cap from 250 to 1000, and all three fallback writers. The NAP deadline stays 0.3. The first tick can still arrive before the operation. Setting armed before timer installation makes the wakeup read's raising handler eligible in the old gap. No extra reads or consuming probes were introduced. The description of the ordinary loop, generator and wait paths fits.
* **85** adds the correct Python helper source and no executable change. The giant division is warmed outside the timer. The docstring is a description of intended checks. The clock comment suggesting an early expiration ends work at its first look is too strong. A callback can end the attempt before work starts, or can see the inactive flag before activation. A completed output line cannot locate an interruption.
* **epoll** returns 10 instead of 3 from __index__ after the open check. An early close should still produce EBADF, quite different from entering poll on an already closed object. The negative fraction remains independently guarded by the owner.
* **interrupt** makes r nonblocking before any of the four rows, moves the two finite 5 s waits to 10, and catches BlockingIOError around the select and read expression. Neither readiness nor the blocking mode of w changes. The first wake is untimed. The last row deliberately consumes a byte after a false readiness result. After cancellation the handler still writes synchronously before control returns to the interrupted code. An actual miss now has a missing-byte branch. The catch could also label a BlockingIOError from select as missing data.
* **poll_signal** puts 10000 ms on both polls. No following read. The registration edit still depends on nested re-entry failing under the live snapshot.
* **selectors** changes 3 to 10 on each wait and moves the read inside the successful wake branch, before the finalizer. A successful writer has already closed the claim and cancelled. A late writer can no longer turn an empty list into a successful read. Each class gets a new pipe. No competing consumer. Missing the interrupt remains invisible.
* **datagram_signals** gives 10 to each timed raise and both resumed receives. The new conditional keeps the resumed sendto at 2. With this Unix queue one drained datagram still leaves the timed sendto to expire here. The timeout controls remain at 0.01.
* **partial** changes only one budget and documents the estimate. Twenty drains at 0.6 s each would use about 12 s. Neither the number of transfers nor the accumulated scheduling delay is bounded by that calculation.
* **sendmsg_signals** gives timed raise and resume 10 instead of 2. Both exports are still required before either action. Timeout control stays 0.01.
* **signals** changes the outer value to 10 and applies 0.3 only to the timeout action. Resume was 2 and raise was 0.3. The unchanged timeout still requires a held marker. Omitting only its alarm loses that marker, as seen in the lost control.
* **tcp_signals** covers timed accept raise and resume, timed connect and connect_ex raises at 10 rather than 3. The 0.01 controls and untimed drain do not change. An early connection or drain can still eliminate waiting for a peer or a retransmission.

### Partial progress versus a five-second pause

On CPython R50 and R500 both made 20 held drains and passed. R500 took 10.804 s, over the former 8 s limit. R5000 made four drains, got past the prefill, then failed after 20.673 s with TimeoutError and no output. A **single** 5000 ms count on the first drain passed in 6.341 s. The reported failure requires cumulative delays. A program with this deadline cannot absorb five seconds at *every* drain.

### 85 and the first division

divruns.py repeats the Python-line experiment from a156b with 50, 500 and 5000 ms counts. A raise during the cold _pylong import at _find_and_load_unlocked line 1263 again gave ImportWarning and a returned quotient at every setting. Warmed up as in HEAD, that import site was absent. A raise in int_divmod line 532 came out as Interrupted. These are requested loop lengths because an exception ends a count early. In the two giant controls the cold interruption appeared at module level and the warm one inside inner. This mechanism is specific to CPython. Bella classifies sys.settrace as TRACING in runtime/src/call.cpp and uses native arithmetic, so I test its actual case with timer and frame markers instead. No system calls were traced.

The first instrumented CPython series matched the published bytes 1500/1500. Without artificial load workers but with competing builds on the host, only 4/100 runs of 85 met a156b's strict requirement that all the usual helper locations be confirmed. All had 28 actions. At B50 even the timer actions inside the inserted loop sufficed. position.py adds a separate CPython check using the interrupted frame's instruction offset and disassembly, with results in position.log. CALL and FORMAT_SIMPLE in the decimal lambdas do not prove a helper had started. Treat uncertain sites as missed confirmations, not proof of failed arithmetic. In the lost control I omitted only the first match's timer. It changed line 1 after 232.294 s on this busy host, well beyond the case limit even without building. The all-missed copy hit the 120 s guard.

### Expiry can pass without interrupting select

interrupt's final call uses a 40 ms timeout and its handler sleeps 60 ms before writing. Blocking SIGALRM across that wait and releasing the pending signal *after* return but before the read produced the expected false readiness and byte on CPython at all three durations. Releasing after cleanup changed line 4 to `missing byte`. This is a timing-dependent distinction in the new bounded read. There is no concurrent race with a partially executed handler on the same thread. A count inserted before a normal read preserved the result. The original unconditional blocking read would have been unsafe on the no-write path. The row still does not distinguish an ordinary expiry plus a late handler from expiry during a handler.

### Harness environment

make bella-lint passed 414 case files and six drivers. The initial make staging-check reported 360/362 with C-7-28 and C-8-10 failing. I had directed bytecode caches with PYTHONPYCACHEPREFIX, which changes observations of sys.pycache_prefix and import paths. I started a second run with that setting removed in the private tree. The first seven-module run exited 0 in 323.3 seconds. I record slot wait as part of elapsed wrapper time. It is outside the conformance harness timer.

### Wakeup gap closed

W delays exactly the single waking read in 76, immediately after the timer starts inside arm. CPython took 2.797, 3.056 and 3.029 s for the entire program. Bella took 2.629, 2.703 and 2.533 s. W50, W500 and W5000 all had the published line 22 and identical whole-program output. The count can end by Stop long before five seconds, as intended. A decision to skip eligibility is no longer between installation and that first tick. At the other extreme omitting only the timer for the first plain pause hung both copies until the separate 7 s guard. A duration is not a fallback for pause.

### Serial follow-up and staging rerun

The second staging check with ordinary cache placement passed 362/362 and reported all evidence holds (stage2.log). For 85 a separate 100-run CPython stream without my other frequency samples running gave 100 output matches and 31 complete sets of strict site markers (solo0.log). These runs still shared the machine with other jobs. In the first four simultaneous waves of 28, the rate was 2/100 using the first 100 indices. All 112 printed the expected bytes. The arithmetic location criterion is intentionally stricter than seeing a handler in the lambda that requested conversion.

### Compiled checks and the drain reproduction

compiled.log has 1/1 from the harness for each of the six wbuild executables. Each matched the published standalone run too. Bella repeated partial's success at R50 and R500 with 20 drains (1.856 and 10.744 s), its R5000 failure after four drains in 20.598 s, and success with a single five-second pause in 6.083 s. The all-missed transfer expired in 20.878 s on CPython and 20.564 s on Bella. Both exited 1 with TimeoutError and no stdout. In the 85 lost-first-match test Bella printed the changed first line in 64.537 s, with 27 actions instead of 28. Total loss hit 120 s on both legs.

### Compiled selector confirmation

Bella also printed the exact reference with only 11 actions in selectors lost 0 (10.986 s). Baseline N took 1.023 s with all 12. This is a false pass on either leg considered alone. Because the fixture owners compute their reference live, the two legs can also agree on a wrong result when both suffer the same loss.

### How to reproduce

The drivers here run with the pinned Python from the worktree root. setup.py made the private snapshot, the 15 published and current prog.py pairs and a private copy of the existing runtime and reusable build inputs. base.py selects that directory and the original shared coordinator. The review reuses the a156b measurement methods, with instrument.py deriving the counting-loop header from makeprobes.py. For example, run `.venv/bin/python -B val/a162/build.py probe C-7-119` to recreate a removed test binary. In `val/a162/probe/C-7-119`, use the pinned Python with `-P -s prog.py between 5000` or `./prog-b between 5000`, with PYTHONHASHSEED=0. Use the bounded experiments.py driver for omissions. Each delay file stores mode, milliseconds, comparison result and a record with status (−999 means an external guard), digests, elapsed time, markers, exception classes, output size and differing line indices. A missing line can offset later line indices.

* A counts after starting the timer, before activation where that gap exists. In 76 activation now already happened. In partial, signals and sendmsg_signals A temporarily withholds eligibility as in a156b. B is active before the call. C follows return or a catch before cleanup, D follows the first claim per arm, E follows shutdown, F is in fileno or before counted pause. The counting loops use a monotonic end, with no added sleeps. They create Python checkpoints and cannot simulate every native instruction boundary.
* W targets the raising wakeup read, X delays eligible handlers before cancellation (in 76 the eight LONG sites), R delays every failed resize before draining, single only the first. N is the instrumented control. The original 2200 and 3200 ms X probes are included. A delay repeated at many sites can exceed the owner's whole budget, so these copies have a separate 240 s observation guard. This tests lines and ordering. The owner can still time out under repeated stalls.
* between and after block SIGALRM across a whole wait, release before or after teardown and count for the specified interval. For interrupt the former is between returning from select and reading. For selectors and 120 the target is the first SelectSelector wake. A separate read count precedes interrupt's expiry read without masking. lost omits one specific timer. miss omits every timer and applies 30 or 120 s even though the program is already built. The 7 s pause-only control is intentionally shorter.

### Quiet owner runs

All three invocations of the seven requested modules completed successfully (100%, exit 0). modules.log records elapsed times of 323.3, 1783.7 and 247.9 s including build-slot waits. For example, the second run waited most of its time before pytest started. No time spent in the queue is charged to an individual fixture. I used the exact module list in modules.py and wtest's 14 workers. The three repetitions with 28 Python counters started after these finished.

### Late poll reproduction

The exact 119 between/after ordering from latepoll.py now terminates on all twelve combinations of leg, release point and duration. Every run had the same differing stdout digest, no nested action and exit 0. For the 5000 ms count CPython had 245 callback entries between and one after. Bella had 249 and one. The earlier guard at 7 s would now kill a legitimate 10 s wait, so the review gives the copy time to finish. Elapsed times of 15.530 and 15.429 s on CPython, 15.506 and 15.331 s on Bella, include the five-second count. With no masking, delaying the eligible action by 3200 or 5000 ms still passed. The false empty snapshot path is now bounded even when the callback never claims.

### Loaded owner runs

All three module runs with 28 independent Python integer-counting loops exited 0 at 100%, in 745.4, 642.0 and 270.3 s including the build queue (loaded.log). The counters span each invocation and are terminated and waited for in finally. The two comparison helpers together cover all nine fixtures. These green runs are evidence about the fixtures as shipped. The forced false passes and overruns above are from modified copies.

### Guard inspection and read controls on both implementations

audit.py found 21 simple guard-load through claim-store spans in the 15 plain programs. All 21 lack CALL, backward jumps and RESUME between those operations in the pinned bytecode. None has an emitted BELLA_LOOK or a call through the runtime invoke/call helpers in the corresponding span. In particular tcp_signals still has source statements before the claim but the straight-line updates do not introduce a check here. This inspection concerns the actual uninstrumented spans, not all code in a handler.

For the five read tests each of the 30 masked release combinations on CPython (two release points × three count lengths × five programs) had the same status and stdout on Bella. All finished. Every after run differed. Every between run except interrupt differed. In 118 the late writer can remove the raised line, in 120 the mark count falls to two, and in selectors the first wake prints empty results and empty bytes. In interrupt **all six** between runs across the two legs passed despite a demonstrably post-select action. This distinguishes the order-sensitive read from the returned-list tests. No ordinary nonempty readiness result was followed by a missing byte.

All 15 plain Bella builds completed and their individual comparisons matched. The ordinary and concurrent comparisons use SHA-256 over unmodified bytes plus exit status, with both streams captured. Each new CPython case also matched the recorded stdout digest. No output filter is applied to the unmodified programs. For the instrumented copies only lines marked @ on stderr are removed. A third CPython 85 set after the counting loops ended gave 57/100 strict confirmations and 100/100 matching outputs (latequiet.log). This reinforces that an exact byte comparison is a weak test of location.

## Final comparisons

**All six build-inclusive checks passed.** casebuild.py used val/wcase.py with the actual case filenames. The harness gave 1/1 on each case. The wrapper took 229.07, 116.27, 117.20, 74.21, 329.14 and 50.63 s respectively for 118, 119, 120, 122, 76 and 85 (casebuild.log). These numbers include queueing before the 120 s guard. They cannot be treated as compile times or subtracted directly from the headroom table. A warm runtime and cached units were available. I also checked each separate wbuild program through the harness without compilation (compiled.log).

**All 30 individual unmodified runs and 840 group runs matched.** Each new program had one ordinary run and one 28-way wave per leg against published CPython. For the instrumented copies, all 3000 individual and 3360 simultaneous runs matched after removing markers. The four complete waves per leg give 112 indices. I used the first 100 by launch order and kept the 12 surplus in each file. No results were selected by completion time. Each wave starts from a threading barrier shared by 28 launchers. Quiet is a serial stream per program without the 28 counting loops. Different programs, compiler jobs and unrelated work can share this host. I replaced the two Bella series that overlapped or bordered the load interval (118 and 119) with new full series after it ended. See settle.log and overlap1.jsonl.

**All 351 paired timing probes agreed on exit status, stdout and exception classes** including the external timeouts. Per leg 305 retained the reference and 46 differed. The differences comprise 15 complete omissions, three single omissions, 15 after, 12 between and one R5000. The fourth single omission, selectors, and the three interrupt between runs are the important false passes. See check.log, generated by verifywork.py. All A–F variants where applicable passed at 50, 500 and 5000 ms, as did W and X. There was no spontaneous discrepancy in any unmodified sample.

The former X3200 failures in 118, 119 and epoll and X2200 failures in signals and sendmsg_signals were all closed. At X5000 the entire programs took respectively 10.583/10.261, 5.534/5.463, 5.379/5.269, 25.744/25.425 and 20.589/20.312 s (CPython/Bella). The 5000 ms counts at *each* eligible action in selectors, datagram_signals and tcp_signals took about 61, 61 and 46 s, respectively, beyond the owner's 30 s. In 76, C and E took about 177 s, and in 85 several 24-work counts took over 120 s. These repeated-delay outcomes expose cumulative limits. They are not counterexamples for one five-second pause.

On **complete loss**, both implementations gave five ordinary differing outputs (118, 119, 120, epoll, poll_signal), two uncaught TimeoutError exits (122 and partial) and eight outer timeouts (76, 85, interrupt, selectors and all four socket signal fixtures). The last two groups fail the stated requirement to print a differing line within the limit. The bounded outcomes in seconds, CPython/Bella, were 20.556/20.262, 10.530/10.493, 30.660/30.283, 10.260/10.200, 20.619/20.333, 10.976/10.525 and 20.878/20.564 in that order. The timeout guards in these copies ran the already-built programs. Compilation can only reduce the time available.

### Where handlers acted

Each cell gives runs with **all** the intended sites confirmed, then the range of action counts in parentheses. Each complete run also records total callback entries separately from actions (including declined and nested ticks). See paths.py for the fixed site lists. Failed resize, both sendmsg exports, busy nested poll, and multiple successful partial drains are stronger evidence than the line of a blocking call. Six accept ticks include two nonconnecting first ticks. The remaining five TCP ticks must be on the connect call line. The four plain recvfrom actions do not require a buffer export. For selectors the location is inside the library wait. For 76 the first 17 computation and generator markers, all the direct waits, three counted pauses, three handler writes, repeated waits, restart tests and module loop must be represented. Sleep and lock calls through m share a frame, so the repeated counts there are combined. For 85 the expected 28 arrivals include regex and arithmetic sites, with equivalent _pylong helpers accepted on CPython and native arithmetic at the lambda on Bella.

|Program|Quiet CPython|Quiet Bella|28 at once CPython|28 at once Bella|
|---|---|---|---|---|
|C-7-118|100/100 (2)|100/100 (2)|100/100 (2)|100/100 (2)|
|C-7-119|100/100 (1)|100/100 (1)|100/100 (1)|100/100 (1)|
|C-7-120|100/100 (3)|100/100 (3)|100/100 (3)|100/100 (3)|
|C-7-122|100/100 (2)|100/100 (2)|100/100 (2)|100/100 (2)|
|C-7-76|100/100 (74–79)|100/100 (75–79)|100/100 (73–79)|100/100 (75–79)|
|C-7-85|4/100 (28)|95/100 (28)|2/100 (28)|97/100 (28)|
|epoll|100/100 (1)|100/100 (1)|100/100 (1)|100/100 (1)|
|interrupt|99/100 (4)|100/100 (4)|99/100 (4)|100/100 (4)|
|poll_signal|100/100 (2)|100/100 (2)|100/100 (2)|100/100 (2)|
|selectors|100/100 (12)|100/100 (12)|100/100 (12)|100/100 (12)|
|datagram_signals|100/100 (12)|100/100 (12)|100/100 (12)|100/100 (12)|
|partial|100/100 (20)|100/100 (20)|100/100 (20)|100/100 (20)|
|sendmsg_signals|100/100 (4)|100/100 (4)|100/100 (4)|100/100 (4)|
|signals|100/100 (5)|100/100 (5)|100/100 (5)|100/100 (5)|
|tcp_signals|100/100 (11)|100/100 (11)|100/100 (11)|100/100 (11)|

The two off-site interrupt samples had their first wake in fileno, one each among the individual and grouped CPython runs. Both printed all four lines correctly. In the first CPython 85 sample, 94/100 runs had both the repr and f-string decimal sites in the lambda and two more had one there. This is the only program below nine in ten on the strict measure. The result warns about path confirmation. It does not show that 96 conversions were skipped. Bella's native sites make the two columns different kinds of evidence.

Multiple callbacks do not imply repeated single-use effects. For example D5000 in 76 recorded 8519/8267 entries and in 85 recorded 10051/11504. Both preserved the intended lines. B5000 in 85 recorded the intended action count entirely in the inserted gap on both sides. The longer first tick in 76 did not make even the generator-start and after-yield rows run out of work in the ordinary series.

### Integrity and scope

The initial and final source checks compared the copied inputs with the tracked files and git show, with identical private expectations. The tracked working diff and index diff remained empty. I used the original build slot coordinator, the existing runtime, default oracle on cases and the fixture owners' BELLA_ORACLE=off on ad hoc programs. Each build driver checked df -h . before starting and refused builds under 70 GiB. The smallest displayed allowance at launch was 82 GiB. All 30 wbuild executables have been removed after their comparisons (removed.log), along with private linked binaries from the harness and module runs. The copied sources, emitted main units, scripts and comparison records remain here.

A last standalone CPython set for 85 after the builds gave 11/100 complete site confirmations, again with 100 matches (finalsolo.log). Across four individually launched sets the strict rates were 4, 31, 57 and 11 per hundred. None reached 90. The shared machine was never reserved for this review.

## Disposition of a156b

1. **76 wakeup byte — closed.** All three gap counts passed on each implementation with the raising action eligible at installation.
2. **119 and related blocking reads — closed.** All five targeted post-wait reads terminate on forced expiry. Separate earlier untimed waits remain.
3. **partial cumulative deadline — not closed.** Both former counts pass, but four slow drains still exhaust the budget. A single five-second stall passed.
4. **Other two- to three-second deadline crossings — closed for the cited reproductions.** Every original X control and its five-second extension printed the published output on both legs.
5. **Coverage and wording — not fully closed.** The 118 description, 76 warning and 85 source list are fixed. The 85 clock claim and site uncertainty remain, as does TCP's literal next-statement exception.

## New findings in priority order

1. **Total delivery loss still exceeds the runner limit in eight programs.** Five can block at an untimed first socket or select call, selectors spends its allowance within one class, 76 can hang at pause and 85 has no workload deadline. Even the timed portions of 76, selectors, datagram_signals and tcp_signals exceed their budgets. Bound the whole program's failure path independently of successful alarm delivery.
2. **A passing line can conceal a missing interruption.** selectors can lose its interrupt entirely. interrupt can run the expiry action after the wait has returned. Record a per-attempt action and phase as well as the returned list or byte. This is most important where the successful line is identical on timeout.
3. **Two other misses terminate without a diagnostic result line.** 122 and partial let TimeoutError escape. A class-only failure row would make the loss observable as requested.
4. **85 falls below the requested path threshold on the strict CPython measure.** Decimal helper entry is uncertain on many runs. Separating operand preparation from timed conversion would narrow that ambiguity.
5. **The protected reads can leave stale data in 118 and 120.** Stop the sequence on its first missing result or use a fresh pipe to avoid attributing the byte to another wait. The initial mismatch is visible either way.
6. **Repeated stalls can exceed an outer limit even with every line correct.** Extending each nested wait independently leaves no total-time guarantee. This is separate from tolerance of a single stall.

## What I did not establish

I completed the requested run counts and local checks. Python-visible locations and failed re-entry or resize probes cannot establish kernel wait entry or prove EINTR. I could not exercise every native scheduling boundary or get an exclusive idle machine. The five-second counts are controlled schedules, sometimes cut short by an intended exception. Masking a signal for the full deadline and omitting timers are stronger interventions than delaying a single tick. The CPython import-line experiment has no equivalent Python import site in Bella. No remote CI lookup, system-call tracing, library changes, tracked edits, commits or git-state changes were made.
