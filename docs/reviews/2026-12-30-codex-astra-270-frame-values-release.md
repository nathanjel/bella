| Point | Verdict | Deciding result |
| --- | --- | --- |
| 1. Never-awaited fixtures | **accept** | All 29 runs match CPython. Four differed on the parent. |
| 2. Release order | **hold** | [drop/returned.py](drop/returned.py) prints 2 then 1 on CPython and the parent, 1 then 2 on HEAD. |
| 3. Releasing frame and warnings | **accept** | No new location failure found. Native warnings improve. Older stack differences remain. |
| 4. Lifetime, visibility and depth | **hold** | [focus/gc_once.py](focus/gc_once.py) needs a second collection on HEAD alone. |
| 5. Scope of change | **accept** | Only `pipeline/l1/eval1.py` changed. No external import of `_FrameLocals`. |

# Review of fab2b585 against f0650e00

**Hold for two regressions.** [proposed.diff](proposed.diff) gives the exact changes tested in a separate copy. The checkout's evaluator is unchanged.

## 2. The order of two finalizers changes on a returned traceback

[drop/returned.py](drop/returned.py) raises in a function with two tagged locals. The handler three frames up returns `err.__traceback__` directly. With automatic GC disabled, the caller deletes the traceback and collects. The complete stdout sequences are below. All statuses are zero and stderr is empty.

| Program | CPython 3.15.2 | Parent | HEAD |
| --- | --- | --- | --- |
| returned.py | drop 2 1 end | drop 2 1 end | drop 1 2 end |
| markers.py | drop 2 1 collect end | drop collect 2 1 end | drop collect 1 2 end |
| assigned.py | drop 1 2 end | drop 2 1 end | drop 1 2 end |

[markers.py](drop/markers.py) separates delayed release, which is older, from the new inversion. The host traceback can reach the evaluator's `run` frame through the frame chain. That frame retains its local `result`, the traceback itself. The parent popped slots in reverse order even during cyclic collection. With HEAD the collector can finalize the tags in allocation order. [assigned.py](drop/assigned.py) is a control with a real program local retaining the traceback. Its cycle is intentional and HEAD matches.

**To lift point 2**, in `make_function.run` at HEAD line 711, transfer the result out of the host frame. Replace the final `return result` with the following after the existing release loop.

```python
        try:
            return result
        finally:
            del result
```

This preserves the user's own references. The combined trial matched all three controls and [more/match_order.py](more/match_order.py), including its six releases in order 2 1 4 3 6 5 on both catch and later drop.

## 4. Cyclic garbage survives an extra collection

[focus/gc_once.py](focus/gc_once.py) saves the current frame's traceback as a local and returns a weak reference to an unrelated local. It asks whether the referent is gone before GC, after one full collection and after two. [focus/gc_del.py](focus/gc_del.py) adds a finalizer. Status zero and empty stderr on all legs.

| Program | CPython and parent | HEAD |
| --- | --- | --- |
| gc_once.py | False True True | False False True |
| gc_del.py | False finalized True True | False finalized False True |

At line 423, `self.held = rest + slots` creates a list **during** finalization. It is outside the set the collector is checking for resurrection. Its strong references can make the old objects appear live. The second probe shows a finalized object still reachable through the weak reference after the first collection. [risk/cycle.py](risk/cycle.py) shows the same problem with two values. Its order improved from b a to a b, but both references still resolve on HEAD.

**To lift point 4**, allocate an empty `self.held: list[Any] = []` in each mapping's constructor. After `rest.reverse()`, extend this existing list first with `rest`, then with `slots`. Keep `self.clear()`. This places the list in the same collection as its owner and retains the deferred reverse release on the ordinary path. The trial matched all three cycle probes.

## 1. Fixture results

[check.py](check.py) copied all 23 texts with the test filenames, including `mod_async` next to `importer`. It supplied all six exit modes, both edge modes, both default warning policies, main where applicable and the no-argument cases. The importer pair used `-s` without `-P`. Applied just the test's address substitution and CPython traceback File and source removal on plain, crash, ending and latehook. No compiled expectations or exit-event reordering.

- **Parent only** differed on plain, crash, ending and localexit. They named `eval1.py:414` at `self.pop(name, None)`. HEAD gets `<sys>:0`, including the entire callback, warning, arg, first, second sequence in ending.
- **latehook matched on both revisions**, also on a separate rerun. Its custom hook printed `callback False False False False` then `hook f True True True True`. I could not reproduce a fifth parent failure.

## 2–3. Order and location matrix

Each of [order/](order/), [frame/](frame/) and [warning/](warning/) contains 20 programs. The order probes use a parameter where applicable, an untaken earlier binding, deletion and rebinding, and an alias. The caller of a successful class body deletes the class and collects. The catch path is drive → outer → inner → failing body. The keep path stores the traceback globally and drops it after drive returns. Exit leaves a suspended generator or coroutine, or a traceback from a failed function or class. These use explicit collection and atexit markers.

Each cell gives the number of **whole outputs equal to CPython**, parent → HEAD. These counts exclude the separate returned-traceback probes above.

| Body | Cases | Order | Frame and stacklevel 2 | Never awaited |
| --- | --- | --- | --- | --- |
| Function | return, catch, keep, exit | 3 → 3 | 0 → 0 | 1 → 2 |
| Generator | same plus close and suspended deletion | 6 → 6 | 0 → 0 | 0 → 5 |
| Coroutine | same plus close and suspended deletion | 6 → 6 | 0 → 0 | 0 → 5 |
| Class | return, catch, keep, exit | 4 → 4 | 0 → 0 | 2 → 3 |

The native warning **location** agrees in 16 of 20 on HEAD. The whole-output count is 15 because `warning/fn_exit.py` gets `<sys>:0` right and still differs in finalizer order. The four global keep cases now point at `del saved`. Both simpler shutdown controls in `more/{arg_exit,exit_pair}.py` changed from mismatches to matches.

In the frame probes, `__del__` calls saved references to `sys._getframe(1)` and `warnings.warn(..., stacklevel=2)`. For example, CPython reports `<module>` line 42 in `frame/fn_keep.py`, and no caller and `<sys>:0` at shutdown in `frame/gen_exit.py`. L1 exposes the evaluator's call machinery on both revisions. The ten-line shift in that machinery is not a new stack behavior.

## 4. Other lifetime and visibility checks

- [more/rescue_frame.py](more/rescue_frame.py) saves a traceback from a local's finalizer. CPython and HEAD keep a sibling alive across two collections and release it after the saved traceback is dropped. The parent lost the sibling. `risk/rescue.py` also changed from a mismatch to a match. `risk/rescued_cell.py` and `risk/cyclegen.py` match on both revisions.
- [more/closure_return.py](more/closure_return.py) enables coroutine sites and checks a finalizer reading and writing the same nonlocal on return. Both revisions match, including the second call observing the write.
- No unexpected `held` key or attribute appeared. [focus/locals_async.py](focus/locals_async.py) returns a supported inlined comprehension's locals with `held=123` and checks a separate vars snapshot without it. Both match. Class locals and vars also preserve the user's key. Plain function snapshots have the older limitations below.
- [risk/deep.py](risk/deep.py) and two repeats in `more/` hold 10,000 recursive frames in one traceback. Every run exited zero with empty stderr, zero releases before the drop and all 10,000 distinct numbers released once by the drop. CPython printed 0 through 9999 in order. The positions that differed varied between runs on both L1 revisions. I found no consistent worsening.

## older

- `order/fn_exit.py` and its frame and warning variants have shutdown order arg last first rebound on CPython, rebound first last arg on the parent and arg first last rebound on HEAD.
- `drop/markers.py`, `more/match_order.py` and `returned/async_*.py` defer a directly returned traceback's releases until GC on both revisions. The new inversion is covered by hold 2.
- All 20 `frame/` cases expose `expr` and warn from eval1.py, including shutdown. Parent lines 2247/2245 or 2243 become 2257/2255 or 2253.
- All four `warning/*_catch.py` cases name eval1.py at line 414 on the parent and 1838 on HEAD instead of the handler's last statement.
- `returned/async_warning.py` names eval1.py on the parent and the program's collection line on HEAD. CPython names the earlier deletion.
- `risk/cell.py` and `risk/closure.py` delay the nonlocal edit until collection, changing what the other call sees in the latter.
- `risk/locals_keys.py`, `risk/named.py` and `risk/vars.py` stop with status 70 on ordinary function locals or vars, including a direct return of locals with the user's held key.
- `risk/frames.py` misses the user's assigned held key in both the suspended generator's f_locals and inspect.getgeneratorlocals.
- `risk/deep.py` and `more/deep{1,2}.py` reorder some tags on both revisions. Counts of misplaced tags were 350, 387, 387 on the parent and 387, 386, 388 on HEAD.

## 5. Scope and reproduction

Read CLAUDE.md first. `git diff --name-status HEAD~1 HEAD` shows only `pipeline/l1/eval1.py`. `git grep -n -F _FrameLocals HEAD` finds only the definition and three constructions in that file at 408, 651, 686 and 984. No external import. No L2 or compiled execution.

The parent copy contains the evaluator's Python dependencies, prelude and configuration, with eval1.py from `git show HEAD~1:pipeline/l1/eval1.py`. The two revisions differ only there. From the repository root, run the following serially.

```sh
ulimit -c 0
.venv/bin/python -B val/a270/check.py rows repeat order frame warning risk focus more drop returned
```

The driver runs the pinned interpreter with seed 0, BELLA_ORACLE off, no inherited warning options, and a private bytecode cache. It compares status, stdout and stderr separately, with the fixture-only exceptions above. [results/](results/) holds the complete comparison triples. [prepare_trial.py](prepare_trial.py) creates the proposed copy. [try_fix.py](try_fix.py) takes paths relative to this directory. [trial_rows.py](trial_rows.py) checks fixtures against the saved CPython results.

The combined trial passed all 29 fixture comparisons and both `returned/` programs. The native warning in `returned/async_warning.py` moved to `del saved` on line 25, matching CPython. The trial still showed the older deep-order difference. No tracked files or Git state were changed.

## Final verdicts

1. **accept** — All 29 fixture runs matched.
2. **hold** — In `make_function.run`, return `result` in a `try` and delete it in `finally` so the returned traceback can die on the caller's drop.
3. **accept** — The remaining location mismatches also occurred on the parent.
4. **hold** — Initialize the per-mapping empty list in `__init__` and extend it with reversed rest and then slots in `__del__` before clearing the mapping.
5. **accept** — Only L1's evaluator changed.
