| Point | Verdict | Evidence or required change |
|---|---|---|
| 1. Earlier findings | hold | L1 retains an owner too long. Both evaluators differ in import hook programs. |
| 2. Kept tests | accept | Live program comparisons, 503 passed and 8 native skips. One auxiliary fixture check removed, discussed below. |
| 3. Forty builtins | accept | 80 complete three-way matches in 240 processes. |
| 4. Emitted C++ | accept | All nine files byte-identical. Requested path diff empty. |
| 5. Start-up | accept | Median wall 134.22 → 102.50 ms, CPU 133.02 → 101.62 ms. |
| 6. Retained annotation cells | hold | L1 snapshots omit annotation closure cells and implicit class cells. |

# A260 independent review of bb6e7ee4 and 39814245 against b0edfe3f

Read CLAUDE.md first. Offline, pinned CPython 3.15.2. Only focused checks and text emission. Paths below are relative to val/a260/ unless given from the repository root.

## 1. Replay of A255

**Hold.** The cold wrapper, warm warning replay, failed stores, previous shared-cell examples and stale STRING expectations are answered. The differences extend beyond the two deferred programs. Even among A255's named annotation examples, L1 differs in the lifetime line of annotations.py. Additional programs in the directory differ on import hooks. Several differences predate this range.

[Whole outputs and per-program verdicts](A255.md) cover every Python file in `val/a255/probes/` as an entry point, including helpers, plus all four saved batches. [a255.jsonl](a255.jsonl) gives file name, CPython, L1 and L2 in that order. Each result is [exit status, stdout, stderr]. I compared bytes before decoding, with no expectation edits, trimming or traceback masking. L1 matches 28/46, L2 matches 29/46. The 14 differing non-batch files gave exactly the same triples on repeat without a redirected bytecode path (`recheck.log`).

`compare.py` follows the earlier driver's convention with a fresh process for every leg. It runs from the archived HEAD with seed 0, bytecode writes disabled, the input's directory on PYTHONPATH for sibling imports, and the original program path. CPython uses `-P -s`, the evaluators use `-P pipeline/l1/run.py` and `-P pipeline/l2/run.py`. The same driver produced the independent sweep and cell records. No evaluator code was edited. The tracked diff and index diff remained empty. The review directory used 78 MiB on disk.

### Findings named in the earlier report

| Programs | Observed on this run |
|---|---|
| wrap, prog | All return 0 with exactly `compile\n` on stdout and `x:1: UserWarning: callback\n` on stderr. dryrun.py:169–180 now dispatches a changed compile to the hook. Its saved compile records that call. |
| late, dicts, stagelive, execglobals | Both evaluators match the live lookups, deleted name, imported replacement module and staged namespace results. |
| stage, early | Deferred by assignment. CPython prints 88, L1 and L2 print TypeError. All return 0 with empty stderr. The first call still prepares the staging artefact in-process (l1/run.py:223–230). |
| stage_warn, warningkind | All print SyntaxError with empty stderr, exit 0. The replay helpers and category lookups use the saved dictionary in `_staged_warnings.py`. |
| stores, sites, astores | All three legs have the same 14 lines for each. The with value dies before exit. The for, star and last values die before their handlers. The last drops are rhs then aug, followed by the handler, retained 5 and done. |
| awaitstore, order, susp | All agree. Deletion precedes handler and done. Unpacking drops 0, 2, 1, 3, 4 before the handler. Suspension gives pause, del, aexit, handler, done. |
| cells, celldrop | All agree on identity, B B, empty, failed nonlocal deletion and refill C. The lifetime program prints drop before set, then empty and the dictionary containing again. |
| annclass, alias, collected | Both match every format, including the class versus enclosing lookup, changed len of 987 and a dead function weak reference after collection. |
| annotations | CPython and L2 print `gone True`. L1 prints `gone False` at line 13 of stdout. Every other line matches, including all formats after deleting the function. All exit 0, stderr empty. |
| scope_formats | Both match all four CPython lines including the two dictionaries containing x, ZeroDivisionError and the final STRING dictionary. |

A255's section on private library helpers describes mechanism checks. The kept helper tests, the live-name probes, import timings and the independent sweep cover the observable questions here. A255 also recommended baseline integration. The requested empty conformance diff confirms the nine L1, four L2 and six type-report additions are still separate integration work. I did not run a corpus or revalidate those counts.

### Whole scope batches

`scopes.py` confirmed each saved program equals the current generation byte for byte. All 12 processes exited 0 with empty stderr. L1 and L2 have identical stdout. Against raw CPython there are 42 differing rows, each exactly the existing D-68/D-71 outcome. Comparing the complete streams to the retained expectation including the last newline leaves zero differences. [scope.tsv](scope.tsv) gives every divergent or formerly overridden line.

| Batch | Lines | L1 vs CPython | L2 vs CPython | Old RL-1516 overrides | Overlap with deviations |
|---|---:|---:|---:|---:|---:|
| 0 | 278 | 8 | 8 | 14 | 0 |
| 1 | 278 | 16 | 16 | 23 | 6 |
| 2 | 277 | 5 | 5 | 18 | 0 |
| 3 | 277 | 13 | 13 | 14 | 0 |

All 69 formerly overridden STRING values are correct. Six of those rows still differ in other fields under the existing deviations. The two reductions run by pytest are separate from these batches.

### Other unequal files

| Program | CPython | L1 and L2 |
|---|---|---|
| compile_int | called, TypeError | called, Unsupported |
| uncaught_stop | other, after | caught Unsupported, after |
| exec_hook, exec_hook2 | exec h, 0, exit 0 | exec h, then E-01 on a code object at `__main__:replace`, exit 70 |
| logimp | sub, `_io`, `_io`, `__future__`, `_io`, sys, then list[int] | The `_io` immediately after `__future__` is missing. logimp_primed agrees. |
| h_dual, h_sub, helper_is as main scripts | Code-generation SyntaxWarning at line 1 in each. h_dual also emits the parser warning for line 2. | Only h_dual's parser warning remains. These standalone helpers exercise the existing warning limitation described by test_parser_only. |
| delete, rebind | 0 0 and 0 30 respectively | E-06 at line 2, exit 70. Section 4 excludes direct deletion or rebinding of the module's `__builtins__`. |
| g_rebind | 0 30 | 0 0, the indirect E-06 case. g_delete prints 0 0 everywhere. |

Unless specified otherwise in this table the runs return 0, with empty stderr except for the warning helpers. The helper warnings and E-06 controls are reported separately from the builtin replacement verdict. The earlier saved `val/a255/imports.jsonl` already shows compile_int, exec_hook and logimp differing at the first commit.

### Changes to lift 1

* **Function lifetime.** At eval1.py:611–628 the ordinary function wrapper closes over fn, set to the function itself. This strong cycle also appears in the parent. Replace the back-reference with a weak reference resolved to the live function for the duration of a call, preserving default and keyword-default lookup. Retaining only `__annotate__` must allow the acyclic owner to die immediately. Pin annotations.py without adding a collection and retain collected.py as the control.
* **Import results.** At modules.py:97–114, validate a replacement compile result before requiring a staged body when the normal exec is in use. An integer must give the program TypeError. Associate the exact loader code handed to an exec hook with the lowered module body so forwarding it to saved exec runs h once. For the zero-argument, closure-free `alternate.__code__` in uncaught_stop, resolve the already known program body by code identity and run that body with exec's namespace semantics. Keep the existing checks for unrelated unstaged code. A catchable internal Unsupported is observable in both compile_int and uncaught_stop.
* **Cold import trace.** Keep the tool's earlier import of `__future__` from satisfying the program's first import when it was absent at interpreter startup. Preserve the tool's own references and let the ordinary loader supply the program module. Pin both logimp and its primed control, including the `_io` callbacks.

These changes address the non-deferred annotation and import differences. For complete raw parity on the three standalone warning helpers the launcher would also have to emit the main compiler's code-generation diagnostics once, after parser diagnostics, without duplicating them. That is a pre-existing warning issue. Leave E-06, D-68, D-71 and the two explicitly deferred first-use cases out of the acceptance condition.

## 2. Kept tests

The staging cache location is fixed relative to the source file by `pipeline/staging/run.py`. I used the clean HEAD archive for pytest and for the three-way program comparisons to contain all writes. For pytest the environment had the original absolute venv bin as its entire PATH, TMPDIR set to this directory's tmp and PYTHONPYCACHEPREFIX to its pyc. From head, with root denoting the checkout, I ran

```sh
TMPDIR="$root/val/a260/tmp" PYTHONPYCACHEPREFIX="$root/val/a260/pyc" PATH="$root/.venv/bin" \
  "$root/.venv/bin/python" -m pytest -q -p no:cacheprovider -n 4 \
  pipeline/tests/test_replaced_builtins.py pipeline/tests/test_evaluator_warnings.py \
  pipeline/tests/test_scope_resolution.py
```

Exit 0. The project's extra -q suppresses the summary. I counted the progress rows in `pytest.log`, 503 passes, 8 skips (test_compiled_scopes). Both reductions ran their Python legs. No build. The tmp tree contains all 326 parametrized builtin case directories.

| Check | What decides the result |
|---|---|
| test_replaced_builtin and test_evaluator_regression | New file. `_compare` runs the pinned interpreter afresh with seed 0, -P -s, the same arguments, directory and environment as both evaluator runs. It requires a successful reference and compares return code, stdout bytes and stderr bytes exactly on both legs. It explicitly prepares bytecode for sibling and leaves cold as source. All 163 names × 2 and all 13 fixtures use this path. stores includes 20 expanded failures plus loop and nested cases. |
| test_host_tree_helpers | Internal check. tree.txt computes dump, unparse and walk from the ordinary library at run time, also checks literal results, source and docstring against fixed values. One subprocess with assertions, no evaluator output comparison. |
| test_launcher_imports | Internal check. An audit event list and sys.modules must show no eager unparser, `_colorize` or L2 grammar. No CPython program oracle is needed here. |
| test_observed_compiles | The wrap tuple must equal CPython **and** exactly one callback including its warning. The old 2/4 counts for L1/L2 remain for prof and mon. No warnings ignored. Other known warning differences elsewhere in this module have their own unchanged expectations. |
| test_scopes and test_reductions | `_run` requires success and empty stderr and compares text split into lines. This already ignored final newline distinctions. Each batch or reduction gets a fresh CPython run. Only the pre-existing D-68 and D-71 substitutions remain, each checked against the exact reference trace. Both evaluators now take the same expectation. scope_formats no longer allows four ValueErrors. Compiled expectation logic is unchanged. |

I compared both older test files with `git show HEAD~2:<file>`. No evaluator output pin permits a new discrepancy from CPython. There is one loss of an independent assertion about the fixture. The old RL-1516 branch first required a literal quoted x on each affected expected line. Without that assertion a future common change to the fixture and all three outputs could go unnoticed. All 69 rows still have the quoted x on this run, confirmed independently in `scopes.py`. The output checks now require the correct STRING result alongside the other formats and closure tuple. To preserve the extra coverage check, retain the assertion on `stage/*` and `*/method` rows without the replacement. This does not affect my acceptance of the runtime comparisons.

## 3. Independent builtin sweep

`sweep.py` generates `sweep/`. I checked 40 distinct names against dir(builtins). For each name I assigned a fresh object and separately deleted the entry at the same moment. The moments rotate by name, 14 before any definition, 13 between sequence and resume, 13 after the generator yields 2. `compare.py sweep` ran each file once per leg. All 80 reference runs returned 0 with empty stderr. Both evaluators matched each complete tuple. There are no differences to list. See `sweep.log` and `sweep.jsonl`.

| Group | Names |
|---|---|
| Functions | `__build_class__`, `__import__`, compile, exec, getattr, hasattr, isinstance, issubclass, iter, next, len, repr, format, print, globals, sorted |
| Types | type, super, object, int, str, bytes, tuple, dict, list, range, slice, memoryview |
| Exceptions | BaseException, ExceptionGroup, AssertionError, ValueError, KeyError, TypeError, AttributeError, StopIteration |
| Constants | None, True, Ellipsis, NotImplemented |

The same body checks the changed table through a saved print, sends 4 into the generator, unpacks its delegation, formats results and runs comprehensions. A metaclass stamps a context manager whose override calls zero-argument super(). A mapping and sequence pattern, two except* arms, caught failing assertion and two lazy aliases run even if class creation fails. The adjacent a260_neighbor.py is a cold source import. Across the 80 reference outputs I counted 78 successful context entries, 80 checks of the assertion message, 80 alias evaluations and 52 successful imports. CPython itself reports two class errors and 28 import errors through the program's handlers. The evaluators match those too.

## 4. Emitted text

I extracted `git archive HEAD | tar -x -C val/a260/head` and copied `val/a255/emit.py` unchanged here because it writes beside itself. From `head/` I ran the copy with seed 0 and the pinned interpreter. It obtains types from the default oracle and calls the text emitter. Its header macro query is preprocessing only. `head.emit` gives sizes and SHA-256 digests. `diff -rq cpp-head ../a255/cpp-parent` exited 0 with empty `cpp.diff`. This includes collatz, fact_big, fib, loops, mandelbrot and methods (also equal to tracked output) and C-3-41, C-3-80 and C-3-129 (439943, 436698 and 168896 bytes). `git diff --stat HEAD~2 HEAD -- pipeline/examples/out runtime tools docs conformance` produced empty `paths.diff`. No native compilation or linking.

## 5. Import cost

`timing.py` times only `import pipeline.l1.run` inside a fresh pinned `-s -c` process with seed 0. I used the working tree and `val/a255/parent`, redirected bytecode to `pyc/`, and checked the loaded file's location in each process. After one warm-up per tree, 20 pairs alternate which goes first. No other review jobs ran during timing. `timing.log` records all samples in ms, using perf_counter_ns and process_time_ns. The medians above are 23.6% lower wall time and 23.6% lower CPU here. They measure warm-cache imports, excluding interpreter launch.

## 6. Retained annotation cells

**Hold for missing free variables in L1 snapshots.** For ordinary captured function locals the second commit fixes the split binding. In `pipeline/l1/eval1.py:506–525`, `_annotation_cell` moves an existing value out of scope.vars with pop or creates an empty cell. Subsequent annotations reuse it. Scope.local at 103–110 reads the cell first, treating an empty cell as missing. Interpreter.load uses that for the owner and enclosing scopes at 1511 and 1577. The annotation call itself uses its actual closure, including any substitutions by annotationlib (489–503, 1466–1478). Nonlocal stores find the owner and the ordinary cell store returns before writing the mapping (1599–1616). Deletes check occupancy, preserve NameError versus UnboundLocalError and empty the cell (1631–1656). Handler cleanup stores None and deletes through the same paths even on exit (1861–1871).

`cells.jsonl` gives the full runs of these twelve programs. CPython and L2 agree on all twelve, returning 0 with empty stderr. L1 matches 01–11 completely.

| File under cells/ | Observation |
|---|---|
| 01_late.py | Initially empty owner raises UnboundLocalError. Two entries share a late-filled cell and both see rebinding. |
| 02_bridge.py | Returned reader and two-level nonlocal += see 18, both report NameError naming token after deletion. |
| 03_class.py | Class locals() stays the class mapping. An injected class value shadows reads while nonlocal assignment and deletion change the outer cell. |
| 04_comps.py | Captured lambdas, lazy generator, annotation comprehension and a walrus share changes 6 → 8. |
| 05_delete.py | Repeated local and nonlocal deletion distinguish the two error kinds and allow recovery. |
| 06_handler.py | The exception target observes direct cell mutation. Handler exit empties it. |
| 07_group.py | The next except* clause sees a previous clause's nonlocal target cleared. |
| 08_snapshot.py | Implicit eval sees the changed cell from owner and child. An exec assignment changes only its copy. Empty slots are omitted. |
| 09_async.py | Inlined async comprehensions see the live value then a shadow. The old snapshot survives deletion. Fresh locals and dir omit it, vars sees the refill. |
| 10_suspend.py | A generator observes mutation and deletion across yields and refills the retained cell on completion. |
| 11_pattern.py | Loop, matching, guard, chained and unpacked stores update the entry. |
| 12_owner.py | All print the two dictionaries containing 20 and then 20 Box. CPython and L2 print 20 Box again. L1 exits 1 with NameError on the implicit eval of `__class__`. |

The smallest ordinary-local example is [reduced/12_entry.py](reduced/12_entry.py). The annotation is `p: (token, eval('token'))`. After the owner returns, the program writes `'after'` through the retained annotation cell. CPython and L2 print `{'p': ('after', 'after')}`. L1 prints `missing token`. All exit 0 with empty stderr (see `reduced.jsonl`). The direct expression reads the cell. The implicit eval in that very same annotation cannot find it. This distinguishes the failure from 08_snapshot, which asks for a snapshot of the owner or its ordinary child.

`_Annotation.run` at 498–500 gives the new annotation frame the actual closure as `annotation_cells` and a module as parent. The captured function scope is absent by design. `_snapshot` looks for a name in `locals_` and walks parents, so it never sees the annotation's own free cells.

The class reduction [detail/12_shared.py](detail/12_shared.py) directly changes the retained entry's `__class__` cell from Box to Other. All three print `initial True`, `assigned True`, `direct Other`. CPython and L2 then print `snapshot Other`. L1 prints `missing __class__`. The program catches the error, so all exit 0 with empty stderr. See `detail.jsonl`.

The class has a separate implicit cell at 2151. `_annotation_cell` returns it at 512, and a method reads it at 1557. The snapshot helper `_snapshot` (2815–2831), used for implicit eval/exec and the supported coroutine snapshots, skips **every** class scope and searches only ordinary locals. The search can also reach a same-named binding further out. A class body's own locals() should still expose only its mapping. L1's general refusal of ordinary function locals() at 2856 is unchanged and outside this finding.

**Change to lift 6.** In `_snapshot`, after checking any nearer locals, consult the active annotation frame’s `annotation_cells` for a resolved free name and use that actual call’s cell, including substituted cells. When resolving a free `__class__` through the nearest owning class, read that scope's actual cell, respecting inner shadowing. Stop there even on an empty cell, omitting it from the snapshot. Keep ordinary class dictionary entries out. Use the same cell resolution for direct reads and snapshots, and pin both reductions and 12_owner against both evaluators. No mirror in vars is needed.

## Final decisions

1. **hold** — Remove the L1 wrapper's strong self-reference and correct replacement compile results, forwarded loader code and cold import visibility as detailed in section 1.
2. **accept** — The changed evaluator comparisons use the live reference. Section 2 identifies the removed fixture assertion.
3. **accept** — 80 of 80 programs match on both legs.
4. **accept** — Nine identical outputs and an empty path diff.
5. **accept** — Lower median wall and CPU time.
6. **hold** — Read the active annotation's free cells and the nearest implicit class cell in L1 snapshots, including empty-cell masking.
