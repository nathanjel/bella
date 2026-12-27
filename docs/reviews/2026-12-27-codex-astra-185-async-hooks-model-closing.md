# A185 | Async generator hooks

Against HEAD `3a167a68`, [diff stat](stat.log) and [status](status.log) show only `refmodel/objects.py`, `refmodel/tests/test_async_generator_cleanup.py` (+209/−35 total) and the 21 untracked `hook_*.txt` listed by the test. The diff confirms the described state, including both finalizer-local deletions and the expanded 44-line handled checks. No late list or deferred checks remain. Compared with A184's `noA2` control, only the `_Lent` docstring differs in objects.py.

Local CPython 3.15.2, hash seed 0. [Copied runner](compare.py), [results](all.log), [audit](audit.log). All 70 A183c comparisons independently reproduced byte for byte, including 4,150 matching rows in 21 kept programs. [Serial cleanup tests](tests.log) passed 8/8. [Seed 185](selftest.log) matched over 5,040 operations in 84 worlds.

## A184 rechecked

* **Single read holds.** One `LOAD_ATTR firstiter` at objects.py:3063. After incref, list, deletion, loan and pop use the same object. All four switch cases and 12 instrument swaps/clears call the original. All three collection sweeps select old from +3. [names](names.model) finds only self and empty held, even on saved failure.
* **Throw order holds.** [throws](throws.model) 90/90, methods 96/96, owners 60/60. Both factories pop inputs before hook work. For throws, caller-located warning above one argument precedes initialization, then hooks precede arity. Warning failure allows first use on retry. Hook failure wins over TypeError. Four temporaries die d c b a before catch even with saved error. Successful drivers own one count per input and generator, releasing a, a b or a c b after RuntimeWarning.
* **[Test controls](mutate.log).** `test_hook_is_read_once` catches redispatch after incref (clear TypeError, replace AssertionError), misses an unused read and cannot prove atomicity. `test_release_error_is_reported` now requires one host ModelError after deliberate over-release on successful aclose. Missing and duplicate reports fail, a synthetic report passes. It leaves one generator count and checks neither origin nor hook failure. A184's propagation expectation is gone.

## Differences by program

Counts are unequal rows. Each stem has `.ref`, `.model` and `.model.diff` here.

| Program | Rows | Recorded class and observation |
|---|---:|---|
| frames | 6 | Extra traceback frames, weak references agree |
| stop_frames | 6 | Same frames under StopIteration |
| back inspect | 20 | Helper frames in f_back only |
| early | 14 | Restored model traceback keeps caller local |
| roots | 10 | Traceback keeps dead wrapper |
| observe | 60 | Helper frames and host counts (close call hook/generator 1/2 vs 2/3), all events agree |
| driven | 3 | Driven one-argument throw drops frame early, as HEAD |
| factories | 12 | Same driven throw, all twelve match HEAD |
| counted | 4 | Raising counted destructor leaves unfinished finalisation |
| release | 10 | Unfinished finalisation or host report of injected over-release |
| detection | 2 | Host report changes stderr, discarding handler hides it |
| automatic | 48 | Host collection timing |
| automatic_counted | 48 | Host collection timing including drop |
| cycle | 10 | Host collection timing |
| switch | 4 | Count monitoring via `__setattr__`. CPython original … old-drop at unset, model switch original old-drop |
| visible | 6 | Tracing and monitoring see _Lent |
| instrument | 42 | Helper observation, retention, interruption or injected setter |
| loans | 3 | Signal at model instructions can strand First or Result |
| signals | 6 | Signal at helper or driver handoff can reorder drops or strand driver |
| A184 names | 4 | Extra helper frame |
| A184 windows | 43 | 40 interruptions before count acquisition completes, three raising signals before loan |
| A184 constructor | 4 | Trace at constructor, entry Break strands First and reports AttributeError |
| A184 world | 1 | Host report, then Oops and two successful World creations |
| A184 late | 13 | Host report and helper frames, both cross-heap operations succeed |
| A184 silent | 2 | One host report when observed, none visible when discarded |

## Finding outside those classes | Optional host JIT

Default warm matched all 150,030 calls. With `PYTHON_JIT=1` and automatic GC disabled, six successful host-hook calls differed reproducibly. Changed portions below, all under Caller. [HEAD](control.log) already shows this order on throw, three and close. The `next` row differs here but matches on HEAD in this sequence. [Two next batches](next_twice.head) reproduce it on HEAD too.

| Program | CPython | Model |
|---|---|---|
| [warm.py](../a183/warm.py) [JIT diff](jit.model.diff) | first result made | result first made (next ×1, three ×1, close ×2), result made first (throw ×2) |
| [jitwatch.py](../a183/jitwatch.py) [diff](jitwatch.model.diff) | first result made | Same six, each prefixed lent0 hook1 |
| A184 [hot.py](../a184/hot.py) [diff](hot.model.diff) | first result made | result first made (next ×1) |

Additional JIT controls from [hot.py](hot.py) also give CPython `first result made` versus model `result first made` in the second batch only.

- [next_twice](next_twice.model.diff) on next twice.
- [next_first](next_first.model.diff) on send once.
- [next_after_close](next_after_close.model.diff) on next once.

## Record as open in design and decisions

- Helper frames and host references can alter traceback retention. Host collection points vary.
- Driving a single-argument throw releases the frame early.
- Raising counted destructors can strand a count. Result destruction can propagate.
- Host unraisable reporting can hide a release error if replaced. No deferred delivery.
- Count acquisition and handoff are interruptible. Tracing or signals can leak counts.
- Qualify firstiter-before-result for the optional host JIT. The older discrepancy depends on call order.

accept with the listed open items recorded
