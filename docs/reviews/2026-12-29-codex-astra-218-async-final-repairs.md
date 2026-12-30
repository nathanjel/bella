# A218 · final async repair review

Reviewed e0fdc91f..b955e098 (HEAD~4..HEAD). Read CLAUDE.md first. CPython 3.15.2, local only, no nightly lookup. Core limit zero. Initial df -h showed 78G available. All scratch and builds confined to val/a218/. No debugger, core files, tracing, whole suite or corpus execution.

**One hold.** The new default-plan test fails on the pin under inherited SIGCHLD ignore. Guarding its two runner invocations restores all 29 calls, with the original disposition restored on exit. The other two rounds pass. See [the reproduction](#a212-12-gate-and-runner) and [verdicts](#verdicts).

## A211 · 15eae985

In this report **T** means status 1 with first stderr line `Traceback (most recent call last):`. **A** means status −14 with no stderr. Abnormal children dropped at that point. Successful program observations below are 0, empty stderr unless stated otherwise. The mutated result was supplied to the kept comparison against a live reference. These controls exercise the tests. They provide no evidence of a wrong Bella result.

| Item | Result | Control and observation |
|---|---|---|
| EOF after expected bytes | Closed | A211 survive/specific prefixes. E vectors `vec`, M tcp write connected `stream` and M unix lines remote-eof `trailing` all T. B sendfile local `fallback` and `fallback_only` each print `restore True True 8` then `caught AssertionError`. All five print `test accepts False` in streams.log. |
| Count successful IP sends including zero on invalid destination | Closed | M sock-dgram other gone `duplicate`, inet-dgram other gone `reject` and `late_validation` all T, all `test accepts False`. The good controls pass. |

M, E and B denote the stream matrix, endpoints and boundary fixtures. The old short-read loops still run. M and E wait for closure before reading for EOF. B half-closes and uses a nonblocking socket and an awaited read. The send log captures only successful bytes, with the old peer delivery and exact error checks retained. For IP other gone the factory takes the counting socket too, without triggering a refusal. See streams.py and streams.log.

## A214 · b955e098

### Socket observations

A214 mutants.py with the split refusal argv, follow.py and the HEAD variant of dgram.py, logs of the same stems. Each underlying fault below is on the candidate side.

| Item | Result | Control and observation |
|---|---|---|
| First connect cannot report EISCONN | Closed | `wrong_eisconn` tcp wait T, reject. Good `connect outcome True success`. |
| Closed loop exact exception | Closed | `wrong_closed` tcp idle RecursionError T, reject. Good `connect outcome True RuntimeError`. |
| Real suspended connect and cancellation | Closed | `wrong_blocking` v6 cancel T, reject. Good `connect registration True`, `cancel True`, `connect outcome True CancelledError`, two cleanups and `connected b'abc'`. |
| Partial hangup cannot become full success | Closed | `wrong_hangup` sendfile unix hangup gives `repaired False exhausted`, reject vs `repaired True BrokenPipeError`. |
| File position must equal bytes actually delivered on hangup | Closed | `wrong_offset` gives `repaired False BrokenPipeError`, reject. Progress drained synchronously before closing peer. |
| Cancelled file position before retry | Closed | `wrong_seek` gives `position False 65536` vs `position True 0`, reject even though both next report `position 3`. |
| Pressured sendto input kind | Closed | `wrong_sendto` wait A. EAGAIN-only `head_badview` wait A, cancel `first True 0`, `cancel False`, `caught TypeError`. Both rejected, good cancel still sends xyz. |
| Datagram boundaries and length | Closed | `wrong_truncate` wait T, reject vs `peer b'abc'`. One recv per datagram with one byte of headroom. |
| Extra datagrams and distinct retry | Closed | `wrong_duplicate` and `wrong_extra` cancel both T, reject vs `peer b'xyz'`. Nonblocking exhaustion checks before retry and after last packet. In final_packet.py, duplicating, lengthening or substituting abc for xyz on **only** the last Unix retry gives T in all six sendto/sendall trials. |
| No progress on fresh pair | Closed | `wrong_zero` sendall unix cancel gives `prefix False True`, reject vs `prefix True True`. Zero remains possible after whole transfers. |

### Changed comparisons and mutation checks

Each of the 18 A214 output edits, applied first on the candidate only and then on **both** legs, printed `binary reject both reject` in mutants.log. Each reference was captured on HEAD. The split network refusal runs as refusal.

| Item | Result | Rejected control |
|---|---|---|
| Blocking error | Closed | recv tcp blocking → ValueErrorExtra |
| Header | Closed | recv tcp wait → ready |
| Registration | Closed | connect tcp ready → registration False |
| Connect cancellation | Closed | connect v6 cancel → outcome False |
| Initial suspension | Closed | sendall unix wait → first True 0 |
| Cancellation request | Closed | accept tcp cancel → cancel False |
| Cancellation type | Closed | recv unix cancel → ValueError |
| Both cleanup lines | Closed | sendfile unix cancel → one after 2 False True |
| Repair | Closed | sendfile unix hangup → repaired False |
| Whole transfer, previously passed when shared | Closed | sendall unix wait → whole 514047 instead of 514048 |
| Position, previously passed when shared | Closed | sendfile unix cancel → position False |
| Prefix, previously passed when shared | Closed | sendall tcp cancel → prefix True False |
| Network connect | Closed | tcp → connect False |
| Network refusal | Closed | refusal → refused OSError |
| Reply | Closed | inet-dgram → reply 0 5 |
| Poll ready | Closed | ready → timeout |
| Poll expired | Closed | timeout → ready |
| Poll raise | Closed | raised → timeout |

### Interrupts and delivery

| Item | Result | Control and observation |
|---|---|---|
| Split marker on unbuffered stdout | Closed | A214 marker.py, 50 ms between token and newline, then 60 fresh Poll expired. All 61 give `waiting` then `PollSelector expired ['signal', 'timeout', '!']`. |
| 350 ms pre-entry pause | Closed | windows.py on regenerated miss.py. Epoll, Poll and Select all give `expired ['signal', 'timeout', '!']`. Windows 0.3/0.6/1.2/2.4 s, overrun 0.05 s. |
| Arbitrary scheduling delay | Cannot be closed through public behaviour without a timing assumption | Sampling a blocked syscall and delivering the signal are separate. A pause can consume every finite window. W152 explicitly acknowledged this. guard.py four clean misses → `Failed signal not delivered in time, missed all four selector waits`. |
| Deadline, watchdog and strict results | Closed | guard.py simulated budget exhaustion → TimeoutError and kill, −14 → explicit Failed, miss with stderr and wrong early result returned on first launch for comparison. Clean miss then correct → 2 launches. |
| Delivery bytes and handler dispatch | Closed | no_kill, no_raise, no_invalid, drop_pending and drop_fail all T on shared fixture. drop_discard still gives `[True, False, 'marker', (False, True, False)] True` as required. no_callback removing sleeps alone still delivered 'new', as in A214. |
| Fire and cancelled fire | Closed | no_fire and no_fire_cancel both T on shared fixture. |
| Wakeup callbacks, bytes and full-pipe round | Closed | no_trace, no_byte and no_full each T on shared fixture. |
| Restore inherited masks | Closed | follow.py, 7 controls × blocked and ignored, 14 × `restored True` including PROF guard and loop wake. |
| Delayed real delivery | Closed | windows_extra.py delayed the handler stamp past each deadline. Four misses fail with last child `missed ['signal', 'timeout', '!']`. The output cannot earn a pass after the deadline. |
| Ready and wake race regression | Closed | 5.15 s post-stamp delays give `ready ['signal', 'ready', '!']` on all three. 150 ms stalls give all ten expected traces including `loop ['signal', 'resumed']`, extra.log. |
| Marker EOF | Closed | caps.py empty and partial EOF rejected as `(0, '', '')` and `(0, 'wai', '')`. |
| Self-send denial by method | Closed | EPERM injected separately into os.kill and signal.raise_signal in the independent probe → `self-send of SIGUSR1 via kill denied` or `via raise_signal denied`. Wakeup skips for either, fire/cancel only for the latter. Read/write and unrelated handler groups run. All 288 handler rows unique without denial. Denial in the fixture alone still fails (deny_kill T). |

### Capability boundaries

caps.py adapts A214 caps.py with a deliberately wrong candidate tuple and a build sentinel where appropriate. Denials are injected in independent host probes. pressure.py feeds actual reference results through the kept reference assertions. See caps.log and pressure.log.

| Item | Result | Control and observation |
|---|---|---|
| Worker and detail need socket creation only | Closed | Denied sendto still gives `rejected name` and `rejected short` for bad candidates. Denied bind reaches worker build. Denied creation gives `no inet-dgram loopback (socket creation, PermissionError)` for both. |
| Reset separate from ordinary registrations | Closed | Denied linger still gives `rejected pair` for wrong candidate. Reset and detail peer skip at `abortive close, PermissionError`. |
| Refusal separate from TCP | Closed | With refusal probe denied, wrong recv tcp wait still rejected. Denied connect in tcp-refusal, v6-refusal and network refusal gives `connection refusal, PermissionError`. |
| Family-specific capability probes | Closed | All six families available. Injected missing AF_INET6 → `socket creation, AttributeError`, four IP binds → `bind, PermissionError`. Denied listen, accept/connect, recv, sendto/recvfrom and reply sendall skip at listen, connect and accept, stream delivery, datagram delivery and connected datagram reply respectively. |
| Optional SO_SNDBUF | Closed | caps.py EPERM → unix sendall wait `first False 2`, `whole 514048 2974463751 True`, `after 0 False False`. All 26 pressure rows × ordinary, 1048576 and denied tuning passed. Unix sendfile hangup wide → `repaired True exhausted`, ordinary and denied → `repaired True BrokenPipeError`. |
| Inline and preconnected controls | Closed | 12 tcp/v6 rows × ordinary and forced inline connect. Preconnected → `connect outcome True OSError EISCONN`. Inline closed-loop → `connect outcome True success`. PendingConnect still forces wait and cancel, including `cancel True`. |
| FIFO open policy | Closed | Separate denial on each end → `cannot create and open a temporary FIFO (policy)` and `fifo gone True balanced True`. |
| Procfs denial | Closed | Fake waiting child and denied syscall read → cleanup and `cannot observe child syscall through procfs`. |
| B5 parent inherits ignored SIGCHLD | Closed | A214 driver.py under ordinary and chld.py parents, memory/device/name/service/none/closed → reference 0, compiled 70, `bella: not implemented: creating a thread (the threads milestone, [P2+])`. Both groups `details passed` under each. |
| B7 parent inherits ignored SIGCHLD | Closed | Same driver, exec/shell → reference 0 and `exit 0`, compiled 70, `bella: not implemented: _posixsubprocess.fork_exec (child processes)`, `subprocess passed` under each. /bin/true and 10 interrupted calls restore ignore (`restored True`). |
| Unavailable SIGCHLD setup | Closed | Denied disposition change → `cannot set SIGCHLD to default for child reaping`. Unknown handler → `cannot restore an unknown SIGCHLD handler after child reaping`. |

## A212-12 gate and runner

| Item | Result | Replayed control and observation |
|---|---|---|
| Orders outstanding join | Closed | Kept C-7-139 prefix, `in flight True False`, then `joined True ValueError`. Instant join → `in flight True True`. Holding the last acknowledgement in the driving coroutine supplies the gate. |
| Orders full producer, cancellation and release | Closed | `full True [False, False, False] 10`, `cancelled True`, `put 1 False 12`, `put 1 True 13`. Broken full → `full False [True, True, True] 10`. Consumer withholds get until the sample. Both controls stop before the second join. |
| Echo pause, wait, peer progress and resume | Closed | `paused=True waiting=True peer_read=True low=True`. A212 immediate drain → `paused=True waiting=False peer_read=False low=False`. |
| Close at the await boundary | Closed | Immediate wait_closed → `streams_closed=False` vs True. Client and server fileno sampled on return. |
| Lost late handler exceptions | Closed | Swallowed ArithmeticError after both handlers complete → `handler_errors=2` vs 0. |
| Default plan including old drivers, both async seeds and phase omissions | Closed | gates.py control `pass 19 10 3` (reference calls, custom calls, phase runs). Dropped legacy target → `reject 16 0 2`, forced seed 0, suppressed omissions and extra argv each → `reject 19 0 3`, lost both custom seed-1 runs → `reject 19 8 3`. |
| Default plan under inherited SIGCHLD ignore | **Not closed** | A214 chld.py launcher applied to the new test. Both cli_tricky_check seeds give `exit 0 != 1`. The real assertion fails at tools/tests/test_run_targets.py:112, before checking the custom plan. |
| Both async evaluator checks wired into the gate | Closed | Both make goals print four `ok` lines and `all targets agree with the recording` (legs.log), also present in check and checks-rest. |
| Echo recording, both seeds, all requested legs | Closed | Both evaluators as above. wbuild.py a218 output matched stdout, empty stderr and exit 0 for seeds 0 and 1 (build.log). The pin matched on seeds 0 and 1 (pin.log). |

**Reproducible false failure.** From the workspace root use `source val/a218/env` and run `.venv/bin/python -P -s val/a214/chld.py val/a218/fixcontrol.py`. The recording-backed child at tools/tests/test_run_targets.py:104 correctly exits 1 with empty stderr for cli_tricky_check. Automatic reaping discards that status. The parent sees 0. This needs no bad runner plan. fix.log shows `inherited 1 actual assertion restored True ok 17` with two failures. The same test inside the new `child_reaping()` gives `inherited 1 guarded pass restored True ok 29 []`. Ordinary disposition passed 29/29 with and without the guard. groups.log independently reproduces it. W151 did not report this case.

gates.log replays the five kept mutants with an output logger. The two queue measurements use the existing case alongside Orders, as A212 allowed. The recorded Orders program is unchanged. The Echo comparisons allow only the named line to differ. The wider A212-12 “Beyond this pair” inventory is separate from the holds on these drivers and runner.

### Echo portability

The pressure observation depends on effective capacity. Normal Linux defaults are largely taken out of the experiment by the explicit 8192-byte SO_SNDBUF on the connected writer and SO_RCVBUF on the listener before either client connects. The server pauses transport reads before releasing the bulk writer. The 524288-byte write follows a separate header acknowledgement. The transport watermarks are explicit.

* `paused` samples the user-space queue. It does not directly observe a pause callback. It is false if the initial write leaves at most 16384 bytes, e.g. if the kernel accepts at least 507904 bytes inline. A larger tcp_wmem ceiling alone does not enlarge a socket with an explicit send-buffer setting. A different MTU or MSS changes segmentation, accounting and possibly the amount accepted. It would have to bridge that margin to flip the first flag.
* `waiting` samples a task after two zero-delay turns. It can be false if there was no pause or the queue drained to 4096 or less and the task completed before the sample. The paused transport stops application reads while the kernel can still receive and acknowledge data. If the combined effective capacity is large enough, `peer_read` can also be false at drain return, even after an initial pause. The peer flag measures one byte consumed by the application. `low` only measures at most 4096 bytes left at return, so it can also be true without pressure. No proof of the exact callback sequence follows from these flags.
* `streams_closed` and `handler_errors` depend on descriptor state and completed task exceptions, with no numerical buffer threshold. The extra echoed frame and drain task account for 8 instead of 7 echoes and 12/12 instead of 11/11 tasks. All prior request, cancellation and cleanup checks remain.

buffers.py and buffers.log use private instrumented copies. Host lo MTU 65536, tcp_wmem 4096/16384/4194304. Normal effective send and accepted receive are both 16384, MSS 4096, queued 507904 at write and before permit. MSS 1288 gave 508930 at both samples. With a 2 MiB effective receiver alone, 458805 then 393322 still gave four True flags. **Changing** the sender request to 1 MiB gave 2 MiB effective and 0 queued, with either receive size. Both gave `paused=False waiting=False peer_read=False low=True` and unchanged close and error lines. This sensitivity control changes the explicit request. The original request passed. W151 reported the host sizes, without a cross-kernel guarantee. A host must permit the two socket options and honour sufficiently small limits. Neither sysctls nor the interface MTU were changed.

## Assertion and skip audit

Compared each change to its parent, with `git diff HEAD~4..HEAD` as the boundary. Paths below are in pipeline/tests unless specified. The main conditional changes are the capability probes and group splits. No comparison of an observed candidate mismatch becomes a skip. The shared run helper has a broader effect than the two original status-70 failures. Text excerpts elide unchanged arguments. New line numbers refer to HEAD.

| File and lines | Parent text | New text | Assessment and request |
|---|---|---|---|
| test_asyncio_import.py 21–43 | `result = subprocess.run(command, ...)` | `with child_reaping():` then the same run. `if previous is None: pytest.skip("cannot restore an unknown SIGCHLD handler after child reaping")` | New conditional skip. A214 asked to skip precisely when normal reaping cannot be established. This protects all users of run, even comparisons that expect 0. |
| same 31–34 | No signal setup | `except (OSError, ValueError) as exc: pytest.skip(f"cannot set SIGCHLD to default for child reaping ({exc})")` | Same request. SIG_DFL passes straight through, other known handlers restored in finally. |
| test_asyncio_pipes.py 71–74 | `compare(*programs(tmp_path, name))` | `if name == "wakeup":` then `require_self_signal(number, "raise_signal")` and `require_self_signal(number, "kill")` before same compare | A214 requested precise self-send skips. Both methods needed for all four wakeup signals. |
| same 61–66, 108–120 | `compare(program, binary, str(int(number)), state, operation)` | `if method != "none": require_self_signal(number, method)` and `if send == method:` then identical compare | A214. Only `if result == (77, "", ""): pytest.skip(f"self-send of {signal.Signals(number).name} via {method} denied")`. Probe catches PermissionError on send. Add/replace/invalid/fail use kill, pending/discard raise_signal on live real signals, remaining rows none. |
| same 123–130 | `for mode in ("read", "write", "fire", "cancel"):` | `if "fire" in modes: require_self_signal(signal.SIGUSR1, "raise_signal")`, `for mode in modes:` | A214. Split into (read, write) and (fire, cancel), same compare for both. |
| same 157–177 | `with subprocess.Popen(...)`, `for _ in range(4):` | `with child_reaping(), subprocess.Popen(...)`, `for window in ("0.3", "0.6", "1.2", "2.4"):` | A214. Same two setup skips, four finite attempts and 60 s per-launch parent guard retained. Short marker reads now consume the remaining deadline. |
| asyncio_pipes/interrupts.txt | `timeout = 0.3 if mode == "expired" else None`, `time.sleep(0.35)` | `timeout = window if mode == "expired" else None`, `time.sleep(window + 0.05)` | A214 explicitly allowed larger windows on retry. Expiry is still required. |
| test_asyncio_sockets.py 123–129 | `check_loopback(family, refuse=family in ("tcp", "v6"))`, all rows | `check_loopback(family, refuse=refuse)`, `if (args == ("connect", family, "fresh") and family in ("tcp", "v6")) != refuse: continue` | A214. New tcp-refusal and v6-refusal parameters take exactly those two old rows, preserving comparison and narrowing skips. |
| same 66–80 | `if refuse:` after stream probe, `client.connect(bound.getsockname())` | `if creation_only: socket.socket(af, kind).close(); return`, `if refuse:` after bind, `client.connect(server.getsockname())` | A214. Only creation or refusal where requested. Refusal still requires ConnectionRefusedError on bound nonlistener. |
| same 178 | `check_loopback(family, reset=family == "tcp")` | `check_loopback(family, reset=family == "tcp", creation_only=family == "inet-dgram")` | A214. Removes irrelevant delivery prerequisite from IPv4 details. |
| same 191 | `check_loopback("inet-dgram")` | `check_loopback("inet-dgram", creation_only=True)` | A214. Same for worker boundary. |
| same 205–213, asyncio_sockets/network.txt 44–56, 76–78 | `check_loopback(family, refuse=family == "tcp")`, `assert "connect True\n" in want[1] and "refused ConnectionRefusedError\n" in want[1], want` | `check_loopback("tcp" if family == "refusal" else family, refuse=family == "refusal")`, `assert "connect True\n" in want[1], want`, `elif family == "refusal": assert "refused ConnectionRefusedError\n" in want[1], want` | A214. Separate invocation of refusal(), same literals and full comparisons. No longer tests their sequence in one process. |
| same 221–237 | `check_loopback(family, reset=family == "tcp")`, `modes.extend((*READS, "sendall", "sendfile"))` | `check_loopback(family)`, separate test_reset with `check_loopback("tcp", reset=True)` and `for mode in (*READS, "sendall", "sendfile"):` | A214. Reset skips only the six dependent rows here, retains status, nonempty, no stderr and `assert run(binary, "tcp", mode) == want, mode`. |
| asyncio_sockets/matrix.txt 195–199 | `a.setsockopt(socket.SOL_SOCKET, socket.SO_SNDBUF, 4096)` | Same inside try, `except OSError: pass` | A214 requested optional tuning. This does drop an implicit requirement that tuning succeed, including non-policy OSError. Suspension and integrity remain required. |

Other replaced assertions and expectations checked for loss of coverage:

| Location | Parent | HEAD | Result |
|---|---|---|---|
| tools/tests/test_bella_lint.py 197 | `assert len(list((ROOT / "targets/drivers").glob("*.py"))) == 6` | Same expression `== 8` | Integrator count correction, no relaxation. W151 reported the stale six. |
| Socket matrix 127–155 | `assert cancelled == pending`, `assert loop.is_closed() and not pending`, `assert state != "fresh" and result is None and client.getpeername() == target` | `assert pending` on suspended rows, `assert cancelled`, additional `and type(exc) is RuntimeError`, `assert state not in ("fresh", "cancel") and result is None and client.getpeername() == target` | Stronger, as A214 requested. The former `task.cancelled() == (state == "cancel" and pending)` now drops `and pending` after asserting pending. EISCONN permitted only on preconnected. |
| Socket matrix 223–230, 260, 292 | Two copies of `assert chunk == payload` | Same assertion in drain() called at both sites | Shared helper, stricter datagram read. |
| test_asyncio_sockets.py 139–158 | `assert lines[1:3] == ["connect registration True", "connect outcome True"], args`, `assert "repaired True" in lines, args` | `assert lines[1] == "connect registration True", args`, `assert lines[3 if state == "cancel" else 2] in [f"connect outcome True {outcome}" for outcome in outcomes], args`, `assert lines[2] in ("repaired True BrokenPipeError", "repaired True exhausted"), args` | A214. State-specific exact outcomes and full equality. Both genuine hangup paths were already accepted, now distinguished. |
| Echo output 9–13 | `echoed=7 disconnected=True serving=False`, `done=11/11 cancelled=1 pending=0` | `echoed=8 disconnected=True serving=False`, `done=12/12 cancelled=1 pending=0` plus three new lines | A212 extra exchange. Both `await close(writer)` calls now `if not await close(writer): self.streams_closed = False`. Always awaited. |

A211 added assertions only. The new Queue test cuts both copies before the final acknowledgements so a broken full() cannot strand join. No existing case was shortened or excluded.

## Makefile resolution

Compared HEAD, HEAD~3 (79f2dabb) and W151's own commit 852864da from the local reflog. dry.sh ran make -n on help, check, checks, checks-rest, targets-record, targets-check, targets-compiled, targets-eval1, targets-eval2 and both new async goals where present. Recursive make used the same selected file. See dry/, dry.log and check.log. No aggregate goal was executed.

* HEAD against W151 differs only in the two help lines and a comment. The integrator's neutral “record the target programs” and compiled “all eight” survive. Both new help lines survive with closures, both seeds and L2 type checking. Against HEAD~3 only the two extra phony goals, help, lists and their recipes were added. The bench docstring counts six plus two, in agreement with load_targets(). Only Echo actually needs IP loopback.
* check invokes prune-builds, closure, targets-closure, then parallel checks. The expanded list is `lint test verify probes slice int-test float-diff object-test targets-check staging-check eval1-corpus eval2-corpus compiled-corpus targets-eval1 targets-eval2 targets-eval1-async targets-eval2-async targets-compiled`. checks-rest removes exactly test and compiled-corpus. These lists and expanded commands match W151. Older target recipes are unchanged.
* Each new command uses `targets/run_targets.py check --target async_easy_orders --target async_tricky_echo` with the matching pipeline/l1 or l2/run.py under -P, `--modules closure --lock closure/{name}.lock.json {driver} {argv}`. Only L2 sets BELLA_CHECK_TYPES=1. The default **per child** is 3600 s for either, including an empty override. BELLA_TARGET_TIMEOUT=917 expands to 917 for both. Runner uses the value for subprocess.run. Echo's internal watchdog remains 180 s.
* Both Echo locks have 262 modules, authoritative and empty errors/notes. Removing first-reach metadata and the driver edge list makes the JSON objects equal. The added import is socket and subsequent line numbers shift by one.

## Execution

* From the workspace root, `source val/a218/env` sets A, pinned P, seed 0, bytecode off, core limit 0, temp and cache paths. setup.sh made a private copy. check.py verified 3126/3126 tracked files and the original wrappers. The venv and slots.py point to this checkout. Only keyed compiler inputs were linked individually, with new files, locks, staging, outputs and pointers private. No program binary was seeded. Tests use TMPDIR outside the private source root so the normal fixture can remove each binary.
* sweep.py uses fresh pinned `-P -s` processes, seed 0, captured streams, /dev/null and the kept parent for interrupts. Modes were PYTHONUNBUFFERED=1, SIGCHLD ignored before exec via A214 chld.py, inherited blocked SIGALRM/SIGINT/SIGPIPE and one spinning process pinned per available CPU (0–15). All 16 remained alive until the end and exited normally. This tests actual inherited dispositions. A separate comparison-parent check below exercises the reaping helper.
* analyze.py verified **1230 distinct rows × 4**, with identical outputs in each environment, all 0, nonempty stdout and empty stderr. The four JSONL files match byte for byte. Changed fixtures cover socket matrix 551 and network 3, stream matrix 287, endpoints 16 and boundary 36, interrupts 10. Also included the partitioned handler 288, cancellation 4, wakeup 1, registration 18 and detail 16 rows. See analysis.log and sweep.log.
* `PYTHONHASHSEED=0 .venv/bin/python -P -s targets/drivers/async_tricky_echo.py targets/data/echo.txt` gave **20/20 identical** complete 15-line transcripts, including the 10 loaded runs, plus matches in the other three environments. All exit 0 with empty stderr. No added load does not imply a quiet machine.
* legs.py ran both new make goals with BELLA_JOBS=4. eval1 82.4 s and checked eval2 476.2 s, each exit 0 with four `ok` lines (Orders and Echo, seeds 0 and 1) and `all targets agree with the recording` in legs.log. These times include concurrent work.
* echo_build.sh used `.venv/bin/python val/wbuild.py a218 targets/drivers/async_tricky_echo.py` in the private tree after df showed 76G free. Both seed runs passed cmp on each stream and exited 0. Removed the executable copies and emitted C++ after comparison.
* groups.py also called the five gate tests, the default-plan test and the eight-driver check directly in each environment. All passed except the default-plan assertion under SIGCHLD ignore. The busy group began under full load. Its last static linter check outlasted the load workers. A second full run in groups_busy.py passed all seven with 16 workers still busy at the end. Static lint read declarations, with no case execution. The changed fixture sweep and all ten loaded Echo samples finished under load.
* snapshot.py matched the sources and build notes and retained two temporary copies for the reaping checks. First launcher reaping.sh ended 1, first stderr `Traceback (most recent call last):`, before a result. It supplied the temporary pytest paths from snapshot.log to bound.py. checked.sh used the saved paths.json copies for bound.py as well as driver.py. All checks passed in checked.log and the copies were deleted.

### Module repetitions

run.sh invoked `.venv/bin/python val/wtest.py <module>` separately each time, 14 workers with the shared slot lock. The streams module owns all three changed stream programs. Each cell gives passed tests. runs.log and test_*N.out/err hold the per-run records.

| Module | 1 | 2 | 3 |
|---|---:|---:|---:|
| pipeline/tests/test_asyncio_import.py | 13 | 13 | 13 |
| pipeline/tests/test_asyncio_pipes.py | 31 | 31 | 31 |
| pipeline/tests/test_asyncio_sockets.py | 21 | 21 | 21 |
| pipeline/tests/test_asyncio_streams.py | 19 | 19 | 19 |
| pipeline/tests/test_async_gate.py | 5 | 5 | 5 |
| tools/tests/test_run_targets.py | 5 | 5 | 5 |
| tools/tests/test_bella_lint.py | 24 | 24 | 24 |

All 21 exits 0, no skips, empty stderr. df -h before each launch gave 75–84G free.

The 354 ordinary passes include the runner's default-plan test under normal child reaping. The separate inherited-disposition failure is reproducible. lastcheck.log shows all 3126 private source copies still matched. Removed private source, temporary pytest inputs, compiled artifacts and caches. Tracked and staged diffs empty, HEAD b955e098.

## Outside the scope

The unchanged targets/run_targets.py also depends on ordinary child reaping when it compares a nonzero recorded exit.

## Verdicts

| Round | Verdict | Reason and action |
|---|---|---|
| A212 / W151 gates, including the 79f2dabb integration edits | **hold** | In `tools/tests/test_run_targets.py::test_default_plans_reach_the_child`, enter `child_reaping()` from `pipeline.tests.test_asyncio_import` on the main thread around both `rt.main(args)` calls, or locally save SIGCHLD, set SIG_DFL before the plan loop and restore in finally. Keep exit 1 and every assertion. Recheck `fixcontrol.py` normally and through `val/a214/chld.py`. Both unwrapped runs should report 29 ok, no failures and restored True. This is the only requested repair. |
| A211 / W153 streams | **accept** | All eight prior escapes rejected. EOF, payload and successful-send counts held across reference environments and three full module runs. |
| A214 / W152 sockets and pipes | **accept** | All demonstrated false passes and false failures closed, including ignored-parent status checks. The finite scheduling assumption remains explicit and matches A214's allowed retry solution. |
