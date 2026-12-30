# B6 third review at 210b385c

**Hold for two test changes.** All four A205 items are closed. The changed receivers accept excess stream data, and the IP matrix accepts duplicate sends or delivery before rejecting a destination. Both gaps are reproducible.

Read CLAUDE.md first. Local only, so no remote CI query. Python 3.15.2, GCC 16.2.1, core dumps disabled. All scratch under val/a211. The compiler hardcodes build/compiled, so builds use a private source copy with the original venv and read-only slot locks. Initial free space 98 GiB.

C denotes the case and P the test module. M, S, R, E, B, T denote matrix, servers, streams, endpoints, boundary, tls before the test prefix.

## The four A205 items

I read both earlier reviews, w146's account and all seven files in the HEAD diff. replay.py transfers the A205 interventions onto current sources. eval.py takes the two E rows from a205/eval.py and changes the source to HEAD. See replay.log and eval.log. All successful reference runs here use -P -s, seed 0, stdin /dev/null, status 0 and empty stderr.

1. **Closed for port ownership and error delivery.** A205 matrix_rebound and matrix_reply both assumed execution of peer.close(). I moved the attempted second bind just before exercise and guarded the receive/echo on success. A bind error must be EADDRINUSE, and a successful claim fails the probe. All 18 trials (IPv4 factory, adopted IPv4 and adopted IPv6 × address, implicit and other × silent and replying owners) matched ordinary runs. M159–206 keeps the IP peer bound through loss. Eight sends print `packet b'abcd' tuple` then `done ['made', ('error', 'ConnectionRefusedError'), ('lost', 'NoneType')] True True`. This includes both adopted other destinations. Factory other prints `caught ValueError` then `done ['made', ('lost', 'NoneType')] True True`. All three Unix sends print `after True False ['made', ('error', 'ConnectionRefusedError')]` followed by the same done line as the eight. M23–27 consumes a trigger only after real delivery. The pin's _SelectorDatagramTransport._read_ready catches the OSError and M65 checks the object by identity. Neither a missing delivery nor optional ICMP supplies this transcript. C uses live peers and E keeps its TCP refusal socket bound.
2. **Closed.** Both R families, raise and cancel, matched under A205's one-result epoll, withholding writable readiness for 1, 2 and 4 batches, and immediate connect/reversed events. R208 samples in finally. The opener prints opened before awaiting that Future, then waits for EOF before callback output, then writer closure before the handler flags. A completed Future preserves the same order. TCP raise gave the lines below. Unix changes tcp tuple to unix str. Cancel gives cleanup False, callback b'' [] and handler True True.
```
opened raise tcp tuple
cleanup False
callback b'' [(['exception', 'message', 'transport'], 'LookupError', False)]
handler False True
```
3. **Closed.** A205 case_large_again (4 MiB request, first large stream send would block) matched all 1,372 bytes. `queued True ['made', 'pause']`, `blocked False True`, `drained True True`. C108 samples immediately after fill, before C109 can synchronously retry. C61–65 caps each fill at 64 × 257,024 = 16,449,536 bytes and fails explicitly on exhaustion. Subsequent loss, resume, EOF and exact data remain in the recorded comparison.
4. **Closed as a strict refusal.** E accept and queue gave 91 and 122 bytes respectively, L1 identical. Both L2 results were (70, empty stdout, exactly `bella-eval2: unsupported: eval2 generated text is too deeply nested` plus newline). P220–230 checks all three fields, with no xfail, alongside the separate compiled rows. The issue remains in L2. E86,122,128 have 2 + 2 + 1 managers. In the full E copy replacing only the innermost with by if True allowed L2 accept to finish with all 91 bytes. Keeping it and using an immediate recv instead of the inner await retained the refusal. Uncalled async f(c) with just nested with c around await c passed CPython and L1 at both depths, L2 at four and the exact refusal at five. This establishes the reduction for this shape. See pipeline/l2/eval2.py 1306–24.

## Findings that hold the row

These are demonstrated false passes of the changed comparisons. They are fault injections into one side, with the original CPython result on the other. They do not establish that Bella currently emits any extra data. survive.py changes the transport method in a private program, runs it, and passes its actual triple as the binary result through the real test function. The observer is unchanged. The separate *_check.py companions then make the missing observation. All five programs and their witnesses returned 0 with empty stderr. See survive.log. The old fixed-size WAITALL calls also had a prefix limitation.

| Affected check | Fault on the tested path | Accepted answer | Independent read |
|---|---|---|---|
| E154–159, P204 | After a one-byte send, the remaining queue contains b and cd. Retain the final vector twice during adjustment. | `partial True b'abcd'` | `tail b'cd'` |
| M212–218, P120 | Duplicate Transport.write on TCP connected | `bytes b'abcd'` | `tail b'abcd'` |
| B64–69, P276–280 | Write the fallback block twice, local sendfile | `sent 6 b'234567'`, `restore True True 8` | `tail b'234567'` |
| M194–206, P62–73 | Send twice on adopted IPv4 other gone | One packet line and the expected deferred refusal | `tail b'abcd'` |
| M139–140, P70–71 | Send to the cached peer **before** validating an invalid explicit destination on inet-dgram other gone | `caught ValueError`, after made only, clean loss | `tail b'abcd'` at the reserved peer |

1. **Check the end of the stream.** All three new loops stop at the required length. A duplicated leftover in the forced partial-vector test corrupts exactly the data that test is meant to check. The same issue affects matrix writes and gathers and the sendfile byte count. Keep the short-read loops. In M and E, after the existing closure waits require one more byte read to return EOF. In B, end writes after successful sendfile and await EOF on the peer, keeping the restoration checks. An EOF check needs no timing guess.
2. **Check the number of IP sends, including zero on rejection.** M reads once on injection and never reads the peer on factory rejection. The injected refusal is independent of how many packets went out. This permits delivery despite supposed validation and duplication on a single call. Count successful sender socket send/sendto operations as E already does, including the factory other control. Require zero on rejection and one correct payload on each successful gone send. Keep both the real peer delivery observation and the injected exception. Do not rely on an empty receive queue at a particular instant to prove absence.

**Narrower reproductions.** specific.py also tested three faults confined to the relevant operation. Reusing the preceding vector in an empty trailing slot on Unix lines remote-eof left cd. Retrying just the completed fallback transfer left 234567. Sending before validation only for an invalid explicit address delivered abcd and raised ValueError. That mutation preserved every applicable factory other transcript (connected, gone, closing and closed). See specific.log.

**Check on these recommendations.** observe.py in scratch adds one more stream read to the printed bytes (B uses write_eof and a nonblocking loop.sock_recv), and observes successful socket sends in M. All 28 normal transcripts stayed identical (12 M stream, 12 M gone datagram, E vectors, B native/native-paused/local). All five faults changed output, respectively abcdc, abcda, 2345672, two sends and one forbidden send. See observe.log. These experiments used CPython. No tracked fix or recorded expectation change.

## Audit of the other changed assertions and failure modes

P55 requires a clean live reference, nonempty stdout and whole-triple equality (text mode, including final newline). A reference failure cannot pass just by agreement. The extra assertions below apply after equality. The matrix no longer accepts independently chosen transcripts. I found no additional false rejection or specific hidden regression in the changes below.

| Change | Evidence and limits |
|---|---|
| P24–41 startup, compilation and input writer | PYTHONWARNINGS is removed for both children alongside normal_startup. The default filters and stderr check remain. With always::ResourceWarning set on entry, drop printed `drop True b'' True []` with empty stderr. The g++ skip covers calls to programs only. With which returning None, test_matrix_size and both real E evaluator tests ran, programs skipped. E uses the same mypy line and body as compilation. |
| P76–118 coordinates and IPv6 | The independent set checks 147 stream and 140 datagram coordinates, even when some are skipped. A unique substitution preserving 287 failed. Creation and ::1 bind are per socket type, before child results. Missing AF_INET6, EAFNOSUPPORT or EPROTONOSUPPORT on creation, EADDRNOTAVAIL on bind and permission denials at either stage skip only the dependent kind. Resource and address-in-use errors propagated in the simulations. |
| M18–99,167–206 and P62–73,126–130 | Constructor restoration is in finally. Wrong error object, stream callback on UDP, pause/resume, wrong class, count, timing, payload, sender type, loss and final flags are observable. The fixed transcripts apply to all twelve gone sends. Extra outbound traffic is the second finding above. For stream resets, the reader stays paused before polling. The only fd is registered with zero requested events and must show Unix HUP or TCP ERR. The application cannot consume the reset while synchronously polling. All 21 gone stream coordinates matched with 1,024 filler descriptors, with BrokenPipeError on Unix and ConnectionResetError on both TCP kinds for write/lines. |
| M212–218, E154–159 and B64–69 | All 16 corresponding reference rows matched with one-byte recv (12 M, E vectors and three B successes). Early EOF fails the part assertion. E still forces the partial vector and B still checks offsets, count, position and restoration including native-paused. Extra data escapes as demonstrated above. |
| C57–65, S81–106, R61–92,238 | Up to 64, 32, or 16 full blocks respectively. R also sends 68,204 bytes of pieces and tail. With a paused receiver and a 4096 send-buffer request, all reached pressure. S primes one byte before counting so discard retains an accepted prefix. Flush checks full data and resume. Discard checks exactly the sent prefix and no resume. R now pauses the accepted writer's public transport, paired with r. Its two drains are scheduled before new writable callbacks, cancellation precedes resuming the receiver, then full contents, zero backlog and EOF are checked. All seven large_again runs matched, as did four S primer would-block and two R wide-vector runs. The budget fails explicitly if pressure cannot be reached. |
| S235–255, P133–157 | The probe skips only the combined port-option and wrapper exercise for missing SO_REUSEPORT, unsupported option or permission at setsockopt. Creation and actual bind failures propagate. Options tcp independently requires address False, bool addr, address True, supplied True, with no ignored flag evaluation. The other test still checks both false, bool addr before bool port, both true and the wrapper option. |
| R188–232 and P180–186 | The raise transcript fixes both closure samples, exception keys and class, EOF, task status, and family-specific peer shape. Cancel still compares the whole live pair, including cancellation and an empty error list. The handler no longer prints independently. |
| E178–225, P212–215 | Successful sendto calls are recorded after returning. An initial BlockingIOError adds no entry. Delivery is sorted separately. Reversing just the order of the two received values passed as intended. Reversing the transport queue failed with `sent [b'two', b'one']` despite identical sorted receipt. Aliasing the mutated bytearray, duplicate receipt, missing pause or resume also failed. |
| P220–230 | Both modes require L1 equality and the entire L2 diagnostic. An unexpected success, extra stdout, another reason or wrong status failed each test. The kept program itself still must compile and agree on the ordinary rows. |

### Mutation ledger

mutate.py ran the actual P test functions using captured CPython controls and substituting a changed result at run. Each unaltered control had to pass first. For M it selected the indicated coordinate, testing the generator separately. It also tried identical corruptions on both sides where an independent assertion applies. **107 rejections** in mutate.log, with the following breakdown. Some exercise the same mutation on different rows or legs.

| Trials rejected | Changes |
|---|---|
| 1 | replace one matrix coordinate by a fresh invalid operation |
| 50 M | every gone datagram send (wrong exception identity, missing refusal or packet, missing ValueError or delayed Unix error), extra callback, nonempty queue, wrong loss, duplicate refusal, sender type, corrupt payload, final newline, stderr, status, wrong TCP/Unix reset class and reordered gathers |
| 14 R | cleanup already closing, wrong handler exception, premature drain on both families, lost cancellation on one side |
| 14 S | flush and discard data mismatches in both families, ignored flag evaluated, address option disabled, wrapper missing reuse |
| 12 E | queue order, buffer aliasing, receipt content, pause, resume, dropped vector byte |
| 6 B | offset shifted on each of native, native-paused and local |
| 10 evaluator | bad L1 output and four L2 changes per mode |

extra.log additionally records the real case comparator returning FAIL for a false queue predicate, omitted gather byte, and early drain. Program mutations cloned the injected exception, called data_received on UDP, closed in cleanup, or reversed the send queue. Each was rejected. lasttwo.log covers address option and native-paused offset mutations. The five surviving program mutations are separate from the rejection counts.

**Facilities.** facilities.log has 33 skip/propagation controls plus the missing compiler and warning controls. In addition, C and 15 selected fixture runs under a mask blocking ALRM, INT and PIPE, with simulated EAFNOSUPPORT on IPv6 socket creation and EPERM setting SO_REUSEPORT, matched unmodified controls. The processes checked for the inherited mask and absence of a terminal. Actual host uid 1001, seccomp mode 2, IPv6 usable. No root run or system-wide changes. A blocked SIGALRM disables the inner 20 s or case 60 s stop. P's parent still times out children at 60 s (120 s for simulation), and the case harness at 120 s. A timeout cannot satisfy any of the comparisons.

## Execution record

Builds used unmodified val/wtest.py, wcase.py, warm139.py and wbuild.py under a211/repo. This contained the tracked files, the supplied wrappers and plugin, an interpreter link, the same advisory locks and copies of compiler intermediates without any programs. sources.log records 3,090 matching files. The environment is in env, including TMPDIR and bytecode settings. No outside host, debugger, tracing, suite or corpus run. Disk checks in jobs.log, casejobs.log and compiled.log precede the build invocations.

* C ordinary CPython, pipeline/l1/run.py and pipeline/l2/run.py each matched the recording (eval.log). seedpart.py and jobs.py compared the raw status and both byte streams for 50 fresh CPython runs with seeds 0–49, then 50 with seeds 50–99 under the fourth module run's CPU load. 100/100 matched (0, 1,372 bytes, empty stderr). See seeds.log.
* Consecutive runs of val/wtest.py pipeline/tests/test_asyncio_streams.py, including slot wait, were 19/19 in 330.57 s, 19/19 in 199.63 s and 19/19 in 155.72 s. All exited 0 with no skips (test1–3.log). The expected status 70 stops include the two E L2 rows above, 16 thread starts with first stderr line `bella: not implemented: creating a thread (the threads milestone, [P2+])` and E debug with `bella: not implemented: coroutine.cr_frame (E-02)`.
* First val/wcase.py C-7-142_ exited 1 after the build-inclusive timeout. Harness status −1, empty stdout, first diagnostic `timed out after 120 seconds`. See case.log. The longer wall time includes waiting for a slot.
* Two scratch drivers exited 1 with first stderr line `Traceback (most recent call last):`. The initial mutation setup recursed through its mock (driver-error.log). The separate program mutation driver found two candidate substitution sites in S and stopped before the S/B pair (extra.log). Discarded both failed setups. The corrected mutation driver and independent lasttwo.py supplied the results above. No target failure counted as a rejected mutation.
* warm139.py exited 0. val/wcase.py retry returned `PASS  C-7-142_asyncio_streams.py`, 1/1, exit 0. cccheck.py ran the warmed binary once normally and once with ALRM, INT and PIPE blocked. Both returned 0 and matched all 1,372 bytes with empty stderr. Removed that binary after the retry.
* Loaded module run (test4.log) 19/19, exit 0, no skips, 637.14 s including the slot wait. jobs.py started one busy process on each CPU 0–15, waited for affinity acknowledgements, then launched the same module command. All 16 exited 0 and were reaped (jobs.log). The minimum free space at any wrapper launch was 91 GiB.
* BELLA_ORACLE=off val/wbuild.py a211 on the HEAD copies of matrix_reply, case_large_again and streams_batch succeeded. compiled.log shows **28/28** comparisons equal to ordinary CPython, exit 0 and empty stderr. The nine IP gone send coordinates, C and R raise/cancel TCP/Unix each ran normally and with ALRM, INT and PIPE blocked. Exported programs, emitted C++, private compiler cache, mirror, links and pytest trees were removed. The tracked diff and index diff are empty.

To reproduce the two holds from the worktree, use the commands below. The first script creates the fault copies and witnesses used by the last. The logs mark a false pass with `test accepts True` and an independent `tail` read. The observation controls should say same and the faults DIFF.

```bash
source val/a211/env
.venv/bin/python -P -s val/a211/survive.py
.venv/bin/python -P -s val/a211/specific.py
.venv/bin/python -P -s val/a211/observe.py
```

## Open items and verdict

* L2's limit still prevents executing E. Keep the two exact refusal tests until the evaluator accepts this shape.
* Cold builds may need warming. A masked alarm leaves the parent timeout as the backstop. Ordinary Linux socket facilities and delivery on live loopback peers remain prerequisites.

**Hold.** Require EOF after the expected bytes on the changed M, E and B stream reads. Count successful IP socket sends in M's gone send comparisons, including zero on invalid destination. Retain the current delivery, exception, closure and payload checks. Neither the case recording nor an evaluator or runtime change is requested by these findings.
