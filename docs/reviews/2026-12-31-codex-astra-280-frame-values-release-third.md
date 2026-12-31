| Point | Verdict | Deciding result |
| --- | --- | --- |
| 1. Identity | **accept** | Exact reconstruction. The comment at line 722 is reworded. |
| 2. Test edit | **accept** | All seven runs matched. Both old bad-target rows were stale. All 96 class exceptions remain live. |
| 3. Never awaited | **accept** | 28 of 28 parameterized comparisons matched, including the four repaired rows. |
| 4. Suspension after finalization | **hold** | A late capture of n fails on all three paths on HEAD alone. |

# Closing review of f0650e00 through efd37a48

Read CLAUDE.md first. Local CPython 3.15.2, seed 0, core limit zero. No network, builds, tracing or debugger. All review files are under val/a280/.

## 1. Identity

[identity.py](identity.py) replaced the batch's entire `_FrameLocals` definition with the one A273 reviewed at f7c1c8b7 (now lines 408–425), and substituted the return hunk from A270. The only literal exception to A270's wording is **eval1.py:722**. Its comment reads “A traceback that is the result reaches this frame through f_back: this frame must not keep it.” A270 wrote “A returned traceback can reach this frame through f_back.” The four executable lines 723–726 are identical. With that comment the reconstruction equals f7c1c8b7. Applying the four hunks of [combined.diff](../a273/combined.diff) at the specified positions gives exactly a5afcec3, efd37a48 and the working file (138,346 bytes each). No other line to name.

## 2. Expectations

I generated both programs with their own `program()` functions and checked the complete (exit status, stdout, stderr) triples. All seven runs exited zero with empty stderr. The [lookup results](with_lookup_order/results.json) and [class results](class_end_lines/results.json) include the alternatives.

| Program | CPython | HEAD L1 | HEAD L2 | Batch L1 |
| --- | --- | --- | --- | --- |
| [with_lookup_order](with_lookup_order/prog.py), 225 lines | output(0) | output(1) | output(1) | output(1) |
| [class_end_lines](class_end_lines/prog.py), 192 lines | output(0) | output(1, eval1=True) | output(1) | outside scope |

The batch test generates the same lookup source and the same ordinary outputs for both sides. Its L1 override alone differs on lines 31 and 65 (sync and async bad-target). Even f0650e00 prints `-enter -value exit TypeError -exit TypeError`. The old override put `-value` last. HEAD removes only that override and the plumbing for it. No other stale expectation in either file. For class_end_lines all 96 non-plain L1 rows still end in `block` where L2 has a number, and the 96 plain rows agree.

## 3. Never awaited

[test_review](test_review/) passed all 10 comparisons. [test_unawaited](test_unawaited/) passed all 18 across 12 rows, including all six exit modes and default with and without PYTHONWARNINGS=error. I used the test's `observe` address substitution and removed CPython's traceback location and indented lines only for plain, crash, ending and latehook. No compiled comparison rules or reordering. The non-parameterized importer is outside these two tests.

| Row | Exit | HEAD L1 vs reference | Batch L1 |
| --- | --- | --- | --- |
| [plain](test_review/plain.json) | 1 | ValueError then warning at `<sys>:0` | eval1.py:414 |
| [crash](test_review/crash.json) | 1 | ValueError then warning at `<sys>:0` | eval1.py:414 |
| [ending](test_review/ending.json) | 1 | finally, traceback, ValueError, callback, warning at `<sys>:0`, arg, first, second | eval1.py:414 |
| [localexit](test_review/localexit.json) | 0 | finally on stdout, warning at `<sys>:0` and hint on stderr | eval1.py:414 |

The batch warnings also include the source line `self.pop(name, None)`. Together with the one lookup test this accounts for all five failures.

## 4. A resumed generator loses a local

[probe.py](probe.py) sends the generator itself in as `me`, drops the external reference and collects the cycle explicitly. During implicit close, the finally suite yields again, so the generator stays suspended. The program's unraisable hook prints the resulting RuntimeError by type. The three ways of keeping the generator are appending it to a global list in finally, a local Keeper's destructor appending its generator, and a weakref callback on a separate short-lived Target appending the generator it captures. The weak callback observes a dead Target. No callback tries to read the generator out of its own dead weakref. After collection each case finds exactly one saved generator and advances it.

- **Older** ([whole outputs](probe.json)). The ordinary fast local `n = 41` is readable during close. After collection CPython prints `resumed 42` and catches GeneratorExit. Both L1 revisions catch UnboundLocalError instead. The batch pops names from `bindings.order` in its mapping destructor.
- **New** ([cell.py](cell.py), [whole outputs](cell.json)). The only change is a nested function reading n and its call after the resumed print. All three batch runs now match CPython. HEAD alone catches UnboundLocalError. All three processes exit zero with empty stderr. The program uses no evaluator internals.
- **New for coroutines too** ([coro.py](coro.py), [whole outputs](trial_coro.json)). A small awaitable yields the same markers, and the driver uses send(None) in place of next. The result is identical to the late-capture generator on each leg.

For each late-capture program the following lines surround the difference. All three paths print their mode, `ready armed` and `close 41` first and `done` last. The table uses slashes between stdout lines. No filtering of either stream.

| Path | Common sequence through collection | CPython, batch and proposed change after collection | HEAD after collection |
| --- | --- | --- | --- |
| finally | unraisable RuntimeError / saved 1 | resumed 42 / read 41 / caught GeneratorExit | caught UnboundLocalError |
| local | unraisable RuntimeError / local finalizer / saved 1 | resumed 42 / read 41 / caught GeneratorExit | caught UnboundLocalError |
| weak | weak callback True / unraisable RuntimeError / saved 1 | resumed 42 / read 41 / caught GeneratorExit | caught UnboundLocalError |

**Why the late capture matters.** The nested definition makes n a non-parameter cell variable, excluded from the fast names returned by `pipeline/l2/resolve.py:453–481`. L1 sets `bindings.order` from `code.co_varnames` (eval1.py:649–653). The batch therefore leaves this n in the mapping. L1 only moves n to an actual cell when it constructs the closure (`_closure_cell`, line 560). That definition has yet to execute at collection time.

The pinned collector calls finalizers before checking for resurrection (`val/cpython-src/tree/Python-3.15.2/Python/gc.c:1566–1573`). Saving the generator during close does not cancel the rest of that pass. HEAD keeps the mapping in `_Frame.bindings` but unconditionally replaces `self.scope.vars` at eval1.py:996. The resumed expression looks in the scope, finds neither a cell nor an entry, and raises at lines 1541–1545. This is a reachable resumption after frame finalization.

### Exact change to lift point 4

[proposed.diff](proposed.diff) is the tested patch against efd37a48. In `suspension_code`, wrap the supplied body after frame creation in a native try/finally calling `frame.finish()`. Move the detach from `_Frame.__del__` to `finish` and keep `self.bindings`. A yield or await inside the user's finally leaves the outer try active. Ordinary return, completed close and exceptional exit detach the scope. Preserve the existing destructor for the two comprehension paths without this wrapper using `_ComprehensionFrame`. The two non-suspending detach sites, mapping refill, result deletion and cache stay unchanged.

I also tried [guarding the destructor](guard.diff) with `gc.is_finalized`. That restored the reads but skipped cleanup on the eventual exit. [escape.py](escape.py) lets the new closure escape and checks a weakref to a fresh, unrelated local after exit and collection. CPython prints `released True`. The [guard](guard_escape.json) and batch print `released False` (older), and HEAD fails before the check. The [proposed patch](trial_escape.json) passes. This is why the patch uses body exit.

In a private copy the patch matched CPython on all paths of [probe](trial_probe.json), [cell](trial_cell.json), [coro](trial_coro.json) and [escape](trial_escape.json), plus A273's [order_gen](trial_order_gen.json), [order_coro](trial_order_coro.json) and [risk_gen_cycle](trial_risk_gen_cycle.json). Both order controls still release b before a. [All 30 L1 comparisons from points 2 and 3](trial_recheck.json) passed again. This is a focused trial. It changes the generated wrapper's exception handling and leaves comprehension teardown as it was. No full-suite or compiled claim.

## Reproduction

Run serially from the checkout root at efd37a48. [check.py](check.py) loads the tests' data and helper functions, omitting build imports and test bodies. It uses the tests' -P -s commands, BELLA_ORACLE off and seed 0. [identity.py](identity.py) creates a private batch copy with the evaluator from f0650e00. All other evaluator dependencies are unchanged across these revisions. [trial.py](trial.py) builds the proposed source copy from HEAD and records status, stdout and stderr separately. [recheck.py](recheck.py) compares that copy against the saved expectations.

```sh
ulimit -c 0
export PYTHONDONTWRITEBYTECODE=1 PYTHONHASHSEED=0 BELLA_ORACLE=off
.venv/bin/python val/a280/identity.py
.venv/bin/python val/a280/check.py lookup warnings
.venv/bin/python val/a280/probes.py probe cell
.venv/bin/python val/a280/guard.py escape
.venv/bin/python val/a280/trial.py probe cell coro escape ../a273/cases/order_gen ../a273/cases/order_coro ../a273/cases/risk_gen_cycle
.venv/bin/python val/a280/recheck.py
```

## Final verdicts

1. **accept** — All code matches. Line 722 rewords A270's comment.
2. **accept** — Remove the stale lookup override as HEAD does. Keep the class override.
3. **accept** — All four repaired comparisons and the other 24 pass.
4. **hold** — Apply [proposed.diff](proposed.diff) to detach the suspension scope on actual body exit. HEAD alone loses a local awaiting capture on all three generator and coroutine revival paths.
