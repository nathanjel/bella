# A164 · C-3-133 review

Reference CPython 3.15.2. Comparing e277c8d9 against its parent. Offline. I used private git archive copies and private copies of content-keyed build caches here. The wrappers use the original shared slot locks. I checked disk before the build batches and removed my binaries. No expectation changes. Disk initially 119 GiB available (rounded).

**Verdict.** No new discrepancy found in the step. Both evaluators and compiled code matched the full 40,950-row protocol sweep. The one lifetime discrepancy reduced to an older L1 issue. The socket checks remain blocked.

## Source review

I read the change against HEAD~1, including the case, expected output, test templates and model. The two method stop checks have gone. The compiled frame stop remains. CPython citations below are in Objects/genobject.c unless qualified. In this pin the discriminator is a null `agt_typ` (2599–2621).

Sentence audit of the new paragraph of docs/design.md in order

1. Fresh driver — yes on each successful call, generator.cpp 481–495.
2. Owns generator and arguments until destruction — yes, AsyncThrow in runtime.hpp, traversal in core.cpp and driver_die. Owner goes before type, traceback and value as in 2272–2298.
3. No type means close — yes. Passing Python None is different.
4. First send injects without closing delegates — yes for a valid initial drive past the guards. The flag is false for both modes and follows recursive native generator and coroutine calls (generator.cpp 284–326 and 601–608, C 625–685, 2347–2368). A non-None first send against a fresh available frame raises RuntimeError and leaves INIT. A finished frame wins even over that check.
5. Driver throw uses ordinary delegation even initially — yes, throw_m defaults the flag to true and skips the finished and closed-bit checks of send (2425–2456).
6. Close may suspend — yes, a raw token passes through.
7. Body yield rejects close and either termination completes it — yes for aclose mode, including later sends. This describes driving aclose. The separate driver.close() consumes termination (2376–2420, 2465–2489, 2502–2524).
8. Three separate states — yes, Generator.state, async_closed and AsyncGenDriver.state. ag_running is separate again.
9. Ignoring exit may leave a suspended closed generator — yes, the bit was set before injection. Sending another fresh aclose then raises StopAsyncIteration even though asend can resume the frame.
10. Immediate item ends the driver, later send after suspension unwraps directly — yes, for athrow (2364–2380, generator.cpp 594–632).
11. The latter releases ag_running without retiring the driver — yes (1912–1937). This is specific to send. Throw retires it at an item.
12. Host asynchronous generators on both evaluators — yes. The sole evaluator edit removes callee's refusal. Indirect routes including partial that already bypassed the check now have the same intended behavior (RL-1573, RL-1584). The other RL-1583–1587 limits concerning code objects and a yielding statement's line remain outside this finding count.
13. Same suspension plan and emission — yes by diff, no L2, control or emitter change.

Shared paths reviewed. Appending a Kind changes the table bound without renumbering existing kinds. The extra class is registered, final and nonconstructible, with a separate traversal and size switch. tools/cpython_names.py now samples both drivers and the table diff only adds async_generator_athrow metadata. AsyncSend still owns its send value, and moves state to a common base. The model's two extra edges default to None on old paths. It models holding the triple, explicitly declines driving a nontrivial triple. Ordinary send_ex is forced inline. The new closed bit set on asend termination is read only by the new driver. Shared close and finalization dispatch by kind. The wrapped asend result takes a changed path described in the measurements below.

## Independent sweep

sweep.py generates 9 × 7 × 10 × 13 × 5 = 40,950 rows. Body indices follow the question, splitting the four GeneratorExit handlers. States are fresh, yield, token, reentrant, return, exception and successfully closed. The final state is set by closing a fresh frame, to keep it distinct from a failed close. Methods 0–9 are a class, instance, class and scalar, class and tuple with a real traceback, GeneratorExit, StopAsyncIteration, StopIteration, a BaseException subclass, an integer, and aclose. Competitors 0–4 are none, __anext__, asend(8), athrow(IndexError) and aclose. Actions 0–6 send, send a value, throw, close, next, await and drop. 7–9 throw, close or drop after one step, 10–12 after draining. Not all combinations can suspend. A second driver is created before the action and driven between steps. Token finalizers, states, StopIteration arguments, cause and context classes are in the comparison. Reference output is 310,725 lines.

## Finding 1 · L1 loses a local while a traceback still owns its frame

life.py uses a local protected by a real traceback as an ownership marker. L1 can print its drop even before the generator catches E. The reduced holdasync.py needs only an unused async generator definition. Neither new method is called. This is the older evaluator limitation around host tracebacks (see also RL-1437 and RL-1506).

```python
async def gen(): yield 1
class M:
    def __del__(self): print('drop')
def trace(x):
    try: raise LookupError
    except LookupError as e: return e.__traceback__
tb=trace(M())
print('held')
del tb
print('gone')
```

CPython, L2 and compiled print `held / drop / gone`. L1 prints `drop / held / gone` both here and on HEAD~1. Removing the first line (hold.py) changes L1 to `held / gone / drop` on both revisions. The others still agree. The declaration activates coroutine support at pipeline/l1/run.py 170–190. Python/traceback.c 92 and 242–247 give the traceback a strong reference to its frame until deallocation. Python/frame.c 93–127 transfers a frame with external owners instead of clearing its locals. Objects/genobject.c 2599–2621 retains the traceback and 2272–2285 releases it. E-02 allows different order among locals and not keeping a function alive. It does not erase the guarantee for a held local. D-04 allows variation in cyclic collection. I do not count order among objects actually in cycles, or the handler and manager exceptions in D-65.

## Protocol observations

In cont.py an immediate caught throw yields StopIteration with args (None,) then six RuntimeErrors on reuse. A delayed catch gives park, StopIteration (None,), StopIteration ((2, 3),), StopIteration (4,), StopAsyncIteration, StopIteration (), RuntimeError. The empty tuple comes from the finished-frame check on the next send, which at last closes the driver (2314–2318). Throwing KeyError at park instead is caught, gives the None item and closes the driver immediately (2456–2463). Aclose rejects the item with RuntimeError either at once or after park, and later sends on that driver all raise RuntimeError. The next fresh aclose then sees the closed bit. For payload construction see 783–800 and 1929–1934.

Row 2 1 0 0 4 catches ValueError and parks. Making the competing aclose succeeds. Its first send raises RuntimeError while the first driver's ag_running remains true. The latter resumes, releases the token and gives None and then (5, 6) as individual items. The same guard kills a fresh competing throw or close, not the owner (2320–2334 and 2436–2454). A successful aclose completion has empty args, unlike a body yielding None. Awaiting via wait consumes a driver's StopIteration and the outer coroutine returning None therefore also gives empty args.

## Other checks

* C-3-133_ harness verify 2/2 on 3.15.2, harness check 1/1 on each evaluator. The independent sweep equals the reference byte for byte on L1 and L2, nine runs per evaluator concatenated in shape order, exits 0 and stderr empty. The two evaluators also match all 138 lines of cont.py and 444 of extra.py, including a rejected item's destructor re-entering the driver. On aclose.send the rejected item goes while running, on aclose.throw after clearing running (2359–2361, 2384–2386, 2467–2471).
* core.cpp, generator.cpp and sizes.cpp each passed the requested g++ C++23 syntax command. cpython_names.inc is an included initializer fragment, checked through call.cpp and the generated table check.
* make bella-lint passed 417 files and six drivers. make verify with the pinned PY initially gave 724/736 with bytecode writes disabled. Removing that environment switch restored C-7-28 and C-7-128. Final 728/736, eight PermissionErrors at socket creation (C-7-123 through C-7-126 under both configurations). Kept the network restriction. Ran the four subsequent --check commands separately, all passed including 13,088 CPython names.
* python3 -m refmodel.selftest on the system Python 3.14.11 passed seed 164, failed 165 and 166 at release_kept (model [False], host [True]). Both failures and operation logs are byte-identical on HEAD~1. With the pinned interpreter all three passed 5,040 operations each over 84 worlds. The 3.14 issue predates the change and does not exercise async drivers.

## Warning and ownership details

warn.py, mode capture, all four executions agree. Category RuntimeWarning, source the live generator, text `coroutine method 'aclose' of 'gen' was never awaited` and `coroutine method 'athrow' of 'gen' was never awaited`. The discarded result is charged to line 23, the retained one to del at 25, both nested drops to 13 inside __del__. Driving both before release adds no warning. A rejected non-None initial send still leaves INIT and can warn. C 2528–2534 selects INIT and Python/_warnings.c 1580–1591 saves the active exception, warns at level 1 and reports failure as unraisable.

The replacement module's _showwarnmsg got both actual sources at lines 40 and 41. With sys.modules['warnings'] set to None the two printed warnings including source lines match after comparing the basename (wbuild's supplied filename). CPython and both evaluators under -W error give two unraisable RuntimeWarnings with object None, the async-generator finalization prefix, then end. Compiled programs have no interpreter -W startup filter (D-18). The explicit simplefilter('error') run agrees on all four. With the hook and globals of warn.py kept until shutdown, mode exit prints only end on all four. In the smaller end.py without a warnings import, both globals warn on stderr at `<sys>:0` on all four runs. The order here is aclose then athrow. D-07 covers exit order, D-20 the tracemalloc hint, D-27 the missing warnings library fallback.

life.py has five complete traces. CPython, L2 and compiled agree byte for byte. The driver keeps the generator alive before and during suspension even when the generator binding is removed. Token dies between resume and finished cleanup. Without the retained throw driver the caught exception, payload, traceback marker, local and argument go in that order after cleanup and before the finishing StopIteration. An exhausted close driver keeps the generator alive but does not keep those locals. Keeping the throw driver as well retains the exception, traceback and frame values until its own release. Weak references distinguish those holds. See C 2272–2298 and 2599–2621. L1 differs as described above. The reduced single-argument hold2.py without the traceback marker agrees on all four executions.

## Attribution of async-for improvement

I ran Callgrind with --tool=callgrind --vgdb=no on both preserved agen binaries as well as running a separate rebuild comparison. The preserved pair gave 13,154,017,585 and 10,542,219,619 Ir on this run. The __cxa_rethrow call counts in the Callgrind records fall from 200,010 to 10, exactly one saved per item. The small variations in absolute instruction totals across runs do not affect that result.

In the parent, async_drive threw PyError(StopIteration) inside the same try that caught it, reset the flags, and rethrew. HEAD retains the stop in a Ref, leaves the try normally, resets the same flags and throws once. No user payload can die in that shorter interval because StopIteration already owns it. PyError in runtime.hpp 608–623 installs the active error, rethrow 1066–1070 restores the same error and rethrows. There is still no implicit context on these item stops. CPython uses PyErr_SetRaisedException at 783–800 rather than PyErr_SetObject. Normal exhaustion has the surrounding handled exception as context. See legacy.py for an outer LookupError around both old drivers, yielding None, a tuple and an exception class.

## Suite status

* Nine neighboring modules including test_async_generator_close.py — 124/125, with all 12 new tests passing. L1 timed out at 300 seconds on test_review_a138[sweep]. Regenerated its word list from the source and confirmed the program matches the saved retry input. Outside pytest, CPython, both evaluators and the compiled retry agree exactly, 216,203 lines, exit 0 and empty stderr.
* Requested stop selection — 149/152. test_socket_conversion_stops[idna] and test_codec_stops both exit 1 at the first gethostbyname row, before the intended codec stop. Each program constructs and closes a socket before that row. test_sendmsg_stops reaches recv_fds and prints PermissionError 1, exit 0 instead of the stop. These depend on operations blocked here, unrelated to the two driver calls. No network-enabled retries.

## Whole comparison and rebuilt measurements

All 40,950 rows match on **all three legs**. Compared the whole output and empty stderr, all statuses 0. I repeated the compiled run with hash seed 0. cont.py and extra.py match in full compiled as well. The checks include non-None first send followed by retry, an exception versus a normal return before factory call, direct iterator identity and the result of each competing drive.

Built the same gen.py, coro.py, agen.py and small.py as w113 and a separate legacy.py from the parent and HEAD with private content-keyed build caches, oracle off and layout checking on. All five emitted main units compare identical. Each of the original four also equals the corresponding w113 pre-change text. All three 200,000-iteration loops print 19999900000. Counts from my builds, Callgrind Ir including startup

| program | parent | HEAD |
|---|---:|---:|
| ordinary generator | 152,809,294 | 151,357,776 |
| coroutine await | 400,043,794 | 401,076,781 |
| async for | 13,144,795,385 | 10,542,259,897 |
| print-only ELF bytes | 45,529,576 | 45,534,640 |

Print-only text +8,592, data unchanged, bss +64, file +5,064 bytes. The async loop saves 19.8% with 200,010 versus 10 rethrows again. I would not claim a precise gain on the await loop. My pair is +0.26%. In the parent, gen_delegate_step and the separate send_ex clone cost 11.0M + 7.0M, in HEAD the inlined path costs 15.6M. But _mi_malloc_generic alone rose from 1.15M to 3.16M and its helpers also rose. Two more paired runs on the preserved coroutine binaries with hash seed 0 gave 405,572,260 to 397,556,200 and 399,978,193 to 397,622,076. legacy.py is identical on both builds, CPython and both evaluators. Items carry one argument even when None or a tuple, the caller is handling the stop, and ag_running is false. No observable change from moving that throw found.

## Remaining gate results

* C-3-133_ compiled via wcase passed 1/1 after prebuilding. This is the typed check alongside the untyped independent programs. The wider compiled retries passed C-3-12 11/11 and C-3-13 5/5, including C-3-133 again. All 16 programs were prebuilt under a slot.
* Validation, test_runtime_members.py and refmodel/tests passed 370/370 together. Counts here and in the two other wtest runs are from the completed pytest progress rows, counting failures separately.
* make object-test passed the ordinary and cycle lockstep runs (3,000 and 3,022 operations), the sanitized pair (1,020 and 1,042), reentrancy and state checks.
* wmake targets-compiled agreed on all six recorded outputs (cli_easy_slugs, cli_tricky_check, data_easy_sales, data_tricky_toml, service_easy_tokens, service_tricky_markdown).
* missing_names.py held a slot. The missing list loses nothing and gains nothing, 108 against 108, zero surplus. The 20 added inventory lines describe the new type.

To reproduce the sweep from the checkout, set PYTHONHASHSEED=0, BELLA_ORACLE=off and BELLA_CHECK_LAYOUT=on. The reference command is `.venv/bin/python -P -s val/a164/sweep.py 0 9`. Run each evaluator as `.venv/bin/python pipeline/l1/run.py val/a164/sweep.py 0 9` or the l2 equivalent, optionally one shape per process (half-open bounds). After checking free space, build via `.venv/bin/python val/wbuild.py c val/a164/sweep.py` and run `val/a164/sweep-c 0 9`. The two bounds select shapes only. The other main probes are cont.py, extra.py, life.py, legacy.py and holdasync.py without arguments, warn.py with capture, fake, absent, error, raw or exit, and end.py with exit.

## Findings in order of importance and limits

1. **Older L1 lifetime error** in holdasync.py. The first evaluator can release a traceback local while the traceback is still held. I found no new discrepancy in the driver implementation, in the compiled shared paths, or in the 13 design sentences read with the state guards above.

Socket restrictions prevented a passing run of three socket stop tests and eight socket expectations in make verify. The 300-second pytest run of the older await sweep remains a timeout, with the full retry passing on every leg. The two system-Python selftest failures are reproducible before the step and pass on the project pin. I did not run network checks, CI, a full compiled corpus or the full repository suite. I did not assess the out-of-scope hooks, async comprehensions, async generator expressions or builtins as new features.
