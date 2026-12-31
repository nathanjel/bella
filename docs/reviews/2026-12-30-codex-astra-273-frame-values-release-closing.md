| Point | Verdict | Deciding result |
| --- | --- | --- |
| 1. A270 holds | **accept** | 7/7 exact matches, including the drop before collection |
| 2. Host release order | **accept** | Both combined table paths decrement forward. 90/90 mapping checks passed. |
| 3. Lifetime, exceptions and cost | **hold** | Three locals exceed the 3% limit. The lifetime checks pass. |
| 4. New mismatches | **hold** | Nine order regressions, including order_nested.py. |

# Review of f7c1c8b7 against f0650e00 and fab2b585

## 1. Replay

Read CLAUDE.md and A270. The two commits together change only `pipeline/l1/eval1.py`. I used the local pin (3.15.2) with seed 0, bytecode writes disabled for the seven replays on CPython and HEAD, a private bytecode cache for the new comparisons, BELLA_ORACLE off and core limit zero. No network, builds, tracing or debugger. Each [replay](replay/) records exit status, stdout and stderr separately, with no masks. All fourteen statuses were zero and all stderr streams empty. These are the complete stdout lines on **both** CPython and HEAD, separated here by /.

| A270 program | stdout |
| --- | --- |
| drop/returned.py | drop / 2 / 1 / end |
| drop/markers.py | drop / 2 / 1 / collect / end |
| drop/assigned.py | drop / 1 / 2 / end |
| focus/gc_once.py | False / True / True |
| focus/gc_del.py | False / finalized / True / True |
| risk/cycle.py | [] [False, False] / ['a', 'b'] [True, True] / ['a', 'b'] |
| more/match_order.py | caught / 2 / 1 / 4 / 3 / 6 / 5 / back / done / caught / back / 2 / 1 / 4 / 3 / 6 / 5 / done |

Deleting the evaluator's result in the finally removes the host frame's back edge. The explicit local in assigned still forms the program's own cycle. The temporary list of pairs dies before the collector checks for resurrection. The original mapping participates in this collection and both weak references are dead after it.

## 2. What the host releases

Source paths below are relative to `val/cpython-src/tree/Python-3.15.2/`. For a **combined** table the answer is yes on both paths. This describes the order of decrements. A value's other owners and the collector's earlier finalization pass matter to observable order.

- In `Objects/dictobject.c`, `dict_dealloc` (3605–3631) takes the null `ma_values` branch to `dictkeys_decref`. `dict_tp_clear` (5080) goes through `PyDict_Clear` (3132) and `clear_lock_held` (3081–3106), setting used to zero and switching to `Py_EMPTY_KEYS` before dropping the old keys. Both assert sole ownership for the nonempty combined table.
- `dictkeys_decref` (485–513) skips immortal keys. On the last reference both `DK_UNICODE_ENTRIES` and general `DK_ENTRIES` loops run i = 0 up to dk_nentries exclusive, XDECREF key then value at i. Holes have nulls. `free_keys_object` only disposes of storage.
- After clear, update from pairs takes `dict_merge_from_seq2` and `merge_from_seq2_lock_held` (4004, 4052–4146), calling `setitem_lock_held` in iterable order. New combined keys append at dk_nentries in `insert_combined_dict` (1868–1909), reached via `insertdict` (2001–2035) on nonempty tables. A new non-string key forces general storage. `dictresize` (2156, 2238–2302) copies intact arrays or scans forward skipping holes, also on Unicode to general conversion. Rebuilding hash indices leaves that order intact at 1,000 entries.
- `Objects/typeobject.c` has `subtype_dealloc` (2823–2917) call the finalizer and return early on resurrection, then on continued teardown clear weakrefs, slots and the managed instance dictionary before delegating to the base. `subtype_clear` (2720–2756) clears slots and managed attributes and calls baseclear. The attribute `order` lives separately from the mapping payload. A **split** attribute dict has separate value-index loops (3619–3626, 3108–3121, including a separate embedded case). Its shared-key indices need not be that instance's insertion order.
- In `Python/gc.c` (1566–1587), `finalize_garbage` precedes `handle_resurrected_objects` and then `delete_garbage` with its tp_clear calls. Tags in the same isolate can therefore run before clearing ever starts.

[mapping.py](mapping.py) prints each finalizer's name and checks the entire sequence ([output](mapping.txt)). It ran plain dicts and the imported HEAD subclass, lengths 1, 2, 8, 9 and 1,000, strings alone and with one integer, after clearing a previous integer key. The subclass used full and partial order (no ordered name for the one-extra case). The integer in order is a host stress case. It also checked the managed flag (Include/object.h:482) and an independent attribute. The three paths are last-reference drop, explicit clear in original order and a self-edge forcing young GC. For the latter the tags were promoted **before** building the mapping so they could only run on actual release. The edge adds one untagged entry. Each ordered path released reverse slots then remaining entries in insertion order. The 90 checks all passed. Only payload tags were promoted. The attribute marker was young.

## 3. Re-entry and second disposal

A value that strongly reaches the mapping keeps it alive on the refcount path. A weak path is gone by base deallocation. [reentry.py](reentry.py) verifies the latter, then uses a deliberate private strong cycle. Compare [HEAD](reentry-head.txt) with the [first repair](reentry-repair.txt).

- In cyclic finalization a value **can** see a live owner. The first repair exposes an empty mapping with values in held. HEAD exposes b, a, other, saver. An in-place write to b releases the old b then and keeps its position. The new b, a, other are later released in that order. With no write, b, a, other is exactly the required reverse slots then extras.
- A saved mapping remains finalized. `Objects/object.c` (586–591) and `Python/gc.c` (1065–1069) skip repeat finalization. On a private pop and reinsertion of b after refill, b moves to the tail and comes out after a and other. There is no second reorder. This is a real distinction for a direct alias to the evaluator's internal dict. The language paths I checked do not supply that alias.
- Captures move from vars to cells in `_closure_cell` (eval1.py:543–562), and stores to those cells return before updating the mapping (1615–1619). `risk_sites` observes 41 → 42 during finalization then 42 → 43 on the retained closure. `risk_nonlocal` checks two closures sharing a cell. In the supported coroutine comprehension `_snapshot` builds a plain dict (2785–2795). In `risk_snapshot` the local becomes 2, the finalizer reads the saved 1 and writes 99, and the caller sees 99. Class locals are the prepared namespace. Ordinary function locals and the delayed closure case are in older.
- In `risk_revive`, promoting x and y before building the traceback cycle separates their release from the young collector's finalizer pass. CPython, HEAD and the first repair print saved / back 1 / y / x / end. The batch loses both before back. `risk_gen_cycle` runs the generator's finally with its local still present on every leg.
- For evaluator-provided exact name strings and a tuple of slot names, hashing, equality and membership cannot invoke program code. The list pins the values during clear and refill. No ordinary program exception source emerged inside this method. Allocations can still raise MemoryError, including during update after clear. A partial refill could then release uninserted values in temporary-list order. Recursion limits can prevent entry, asynchronous interruption is possible, and a mutation through a private alias during iteration could invalidate the iterator. These are potential failures, not observed program regressions. Exceptions escaping a finalizer are unraisable. In `risk_raises` the **value** throws, and all legs print b / unraisable LookupError True / a / end. The first hook draft assumed a non-null hook object and itself failed with older evaluator frames. The saved probe tests for None.

### CPU cost

[bench.py](bench.py) runs an L1 loop calling the zero-argument function with pass or x = 1, y = 2, z = 3. Each measurement warms up 10,000 calls, then takes the difference of process_time_ns over 1,000,000 calls, including the same L1 loop and dispatch. No startup or lowering. Five interleaved rounds per revision, alternating body order. Each pair replaces its process with the next runner. [Raw nanoseconds](times.txt).

Median CPU seconds per million calls, five measurements per cell. Percentages use unrounded medians against the batch.

| Body | Batch | First repair | HEAD | HEAD change | Combined trial | Trial change |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Empty | 26.921894 | 27.945038 | 26.453351 | −1.74% | 19.841420 | −26.30% |
| Three locals | 53.931288 | 55.725827 | 57.051364 | **+5.79%** | 27.933203 | −48.21% |

The three-local ceiling was 55.549227 s. Even the fastest HEAD sample, 56.647602 s, exceeded it. The measurements cover whole calls on a shared machine. They do not isolate the cost of the destructor. HEAD avoids building the list for empty mappings. For a populated one it builds pairs, scans tuple membership for every entry (quadratic in the all-slots case), clears and refills. The candidate runs were separate processes and overlapped part of the main series. At most two review processes ran at once.

**Exact trial for point 3.** [candidate.diff](candidate.diff) on top of the ownership fix caches the frozenset returned by _local_names by node identity, storing the node with it like _SLOTS. This removes the repeat walk of the body at each call and leaves the mapping construction and refill unchanged. It assumes the lowered node stays fixed, and the cache retains a node and its name set for the evaluator's lifetime. [combined.diff](combined.diff) is the complete tested change against HEAD. The [separate five-sample run](candidate-times.txt) uses the same loop and clock. It passed all 7 A270 controls and matched 22/26 new programs, including all 9 regressions and all 10 HEAD matches.

I rejected an earlier speed trial ([cost.diff](cost.diff), leg cost). Hoisting the frozenset into the wrapper closure ran quickly but changed risk_revive to x then y after back on the initial run and three [repeats](controls/). That test's second, full collection includes both surviving tags, so the finalizers can run in the GC pass independently of dict release. This is why the direct host probe breaks the cycle before dropping its revived owner. I did not establish the reason for the GC order change.

## 4. Nine new mismatches

[order_nested.py](cases/order_nested.py) makes an unused inner function, then two tags and returns. There is no source cycle. With GC disabled until the explicit collect, CPython and the batch print b / a / end. Both repairs print a / b / end. [Complete output](results/order_nested.json). The callback created by make_function retains the enclosing Scope, whose vars retains the nested function. The batch pops the two tags inside mapping finalization. HEAD reorders, but leaves both tags alive for finalize_garbage to visit in allocation order. By tp_clear their finalizers have already run.

Across [26 new programs](cases/) the [whole-output matches](results/) are 14 batch, 8 first repair, 10 HEAD, 22 trial. Nine programs go from matching in the batch to differing on HEAD. The first repair also fails every one. All nine have exit zero and empty stderr. Slashes separate lines.

| Program | CPython and batch | First repair and HEAD |
| --- | --- | --- |
| [order_nested](cases/order_nested.py) | b / a / end | a / b / end |
| [order_capture](cases/order_capture.py) | 5 / b / a / end | 5 / a / b / end |
| [order_class](cases/order_class.py) | 7 / b / a / end | 7 / a / b / end |
| [order_comp](cases/order_comp.py) | [0, 2] / b / a / end | [0, 2] / a / b / end |
| [order_cycle](cases/order_cycle.py) | True / b / a / end | True / a / b / end |
| [order_lambda](cases/order_lambda.py) | 5 / b / new / a / end | 5 / a / b / new / end |
| [order_gen](cases/order_gen.py) | 2 / b / a / end | 2 / a / b / end |
| [order_coro](cases/order_coro.py) | 2 / 1 / b / a / end | 2 / 1 / a / b / end |
| [drop_nested](cases/drop_nested.py) | drop / b / a / end | drop / a / b / end |

The explicit collection follows the return, close or drop without an intervening timing marker. This isolates order. `drop_returned` separates retention from order. A genuine cycle in the recursive inner function in order_cycle does not own the two unrelated locals on CPython.

**Exact trial for point 4.** [proposed.diff](proposed.diff) detaches scope.vars in finally around execute_body in run and non-suspending resume when resolved.children is nonempty. The host frame's `bindings` still owns the original dict through traceback retention. For suspension, _Frame owns bindings and disconnects scope.vars in its finalizer while the original mapping remains held until host teardown. Keep the HEAD refill and del result. A trial confined to plain calls missed suspension. Copying immediate closures alone missed the class and inlined comprehension. The saved trial fixes 9/9, preserves all 14 batch matches and all 10 HEAD matches, and passes 7/7 replays. It is a focused candidate. I did not run the full suite. In particular a suspension resurrected after _Frame finalization deserves scrutiny before integration.

## older

These seven already differ on the batch and still differ on HEAD. The whole-program rule counts them once here.

- `drop_returned.py` delays a and b until after 2. HEAD also reverses their order.
- `frame_drop.py` reports expr instead of `<module>`. HEAD also reverses the labels.
- `order_args.py` releases x last instead of first after the parameter is deleted and rebound.
- `risk_closure.py` delays the finalizer's edit until after the retained closure runs.
- `risk_locals.py` refuses ordinary function locals() at line 10 with status 70.
- `warning_nested.py` names eval1.py:414 on the batch and gc.collect on HEAD instead of del saved. HEAD also reverses the tags.
- `warning_snapshot.py` names eval1.py:414 on the batch and gc.collect on HEAD instead of c.send. The trial still points to edit().

Other batch mismatches repaired by HEAD are drop_direct, drop_local, warning_drop, warning_gen and risk_revive.

## Reproduction

The historical copies use the same dependencies and configurations, with only eval1.py replaced from git show. [check.py](check.py) reproduces the serial comparison using the programs on disk. Reference commands use -P -s, evaluator commands use the corresponding pipeline/l1/run.py. No output substitutions. Run from the checkout root with no other review process running.

```sh
ulimit -c 0
export PYTHONDONTWRITEBYTECODE=1 PYTHONHASHSEED=0 BELLA_ORACLE=off
.venv/bin/python val/a273/prepare.py
.venv/bin/python val/a273/trial.py
.venv/bin/python val/a273/cost.py
.venv/bin/python val/a273/candidate.py
.venv/bin/python val/a273/check.py
.venv/bin/python val/a273/mapping.py
.venv/bin/python val/a273/reentry.py
.venv/bin/python val/a273/reentry.py val/a273/repair
.venv/bin/python val/a273/batch/pipeline/l1/run.py val/a273/bench.py 0 > val/a273/times.txt
.venv/bin/python val/a273/candidate/pipeline/l1/run.py val/a273/bench_candidate.py 0 > val/a273/candidate-times.txt
.venv/bin/python val/a273/summary.py
```

## Final verdicts

1. **accept** — Both A270 holds are lifted. All seven whole outputs match.
2. **accept** — Both combined-table paths release entries forward on this pin. GC may already have finalized the values.
3. **hold** — Three locals cost 5.79% more than the batch. Cache the immutable name set per lowered node as in [candidate.diff](candidate.diff) on top of point 4. The tested combined medians pass both limits.
4. **hold** — Nine new mismatches. Keep bindings owned by the active or traceback-retained frame, detach scope.vars on exit for nested bodies, and give suspended _Frame the same ownership through teardown as in [proposed.diff](proposed.diff). [combined.diff](combined.diff) lifts both holds in the focused tests.
