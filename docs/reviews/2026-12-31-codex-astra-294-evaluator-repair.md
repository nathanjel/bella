| Point | Verdict |
| --- | --- |
| 1. Correction | Accept |
| 2. Differential sweep | Accept |
| 3. New test | Accept |
| 4. Smoke failures | Accept |
| 5. Documents and messages | **Hold** |

Reviewed scratch a036ab4f against 06ac998e (full archive in old/, plus a copy of the new test). CPython 3.15.2, seed 0, serial. No builds, network or Git changes. Paths to evidence are relative to val/a294/.

**Only the publication text is held.** The move is sound when the frame is released. It repairs both smoke failures and the four resize checks. The initial search missed a file that runs both evaluators. I ran it on both corrected trees. Section 5 gives replacement text.

## 1. Ownership and release

- frontend.py:36–41, 1431 and 2561–2678 allocate a fresh synthetic `_itN` for the first parameter, publicly `.0`, and `_loopitN` for the second. Only a generator expression has that pair and name. The first clause chooses `iter` versus `async_iter`, independently of whether a later await makes the body async. eval1.py:2698–2708 passes (iterable, iterator), including when these are the same object. Failure to acquire the iterator precedes calling the helper.
- eval1.py:672–710 binds the resolver's ordered params and transfers hidden values from _FrameLocals to the new Scope.temps **before** run_genexpr creates the frame at 1951. An error in this setup before construction cannot finalise a nonexistent frame. Each invocation gets its own dictionary, even with cached code, nested generators or a class or comprehension outside. The source expression is evaluated outside. When that expression itself returns a generator, the outer expression owns it just like any other iterable.
- An async entry takes parameter 1 out at 1953, keeps it on the host until first entry, then binds it for the loop. A synchronous unstarted entry still has both temporaries. After the move the iterator can go with the scope before the source goes with bindings. load (1499ff), _take_iterator (2711ff) and l2/resolve.py:328 move loop temporaries. None consumes `_itN`. The other _ComprehensionFrame factory at 1014–20 takes the single iterator for an inlined comprehension. The name guard excludes it even after that argument has been consumed. Ordinary eager helper calls also skip run_genexpr.
- _Frame.__init__ keeps the original mapping in bindings. finish() merely replaces scope.vars. Until the host actually drops its _ComprehensionFrame reference, even a completed close may leave the source live (a retained host frame is a good test). The assignment at 1107 pops `node.params[0].name` into `self.bindings[".0"]`. The finaliser thus transfers the source to the original mapping, then detaches that mapping from an escaped Scope. _FrameLocals.__del__ (408–426) reorders fast entries in reverse, then the extras. co_varnames (l2/resolve.py:453ff) omits synthetic names. Thus ".0" goes behind the ordinary targets. The mapping keeps the source alive through the return from this finaliser. It does not force release of another owner's reference.
- Automatic destruction of a GC-tracked Python instance runs its finaliser once, including across resurrection. finish() itself does not pop. There is no second evaluator call to this destructor. Code outside the evaluator could explicitly invoke a private method on a leaked implementation object or mutate its dict. Such interference would violate the invariant. A manual second call would raise KeyError and an automatic call after a manual one could print an unraisable exception. Such access to the private frame via frame introspection is excluded by dialect-spec E-02. No missing key follows from any ordinary generated helper or any of the listed exits.

## 2. Differential sweep

I ran 43 independent programs, each in a fresh process for CPython, published L1, repaired L1 and repaired-tree L2. I also ran published L2 for every L2 mismatch. `sweep.py` invokes the pinned `.venv/bin/python -P -s` directly or with `pipeline/l{1,2}/run.py` before the program path. Hash seed 0, oracle off, no type checking. All comparisons include exit code, stdout and stderr without filtering. Every run exited zero with empty stderr, including the cyclic case and failed acquisition. No swallowed destructor exception was printed.

`batch.py` selects 18 forms with printing finalisers, then a second version of each alternating between context managers and live weak references with callbacks. In the base production the source and iterator are distinct, the target and element have their own markers, and the context version enters and exits around creation of both source and payload. The extra pilot row is weak_frame. `extra.py` adds six directed probes. The exact standalone programs and streams are in [cases/](cases/), the per-program classifications in [results.tsv](results.tsv) from count.py. The new test and the two smoke inputs are separate from these counts.

| L1 outcome | Count | L2 outcome on those rows |
| --- | ---: | --- |
| Repaired | 31 | 27 match and four unchanged differences |
| Matching before and after | 9 | All match |
| Same mismatch before and after | 3 | All match |
| Introduced or changed mismatch | 0 | No new L2 mismatch observed |

On direct exhaustion, early close, throw and suspended drop the separate iterator, target and source go in that order. On a cold sync drop only iterator then source go, previously reversed. With a held traceback the target and source wait past `kept`. With gi_frame even the iterator waits until the retained frame goes or is cleared. The nested generator releases the outer source before starting the inner one. A source that is a generator expression, a class attribute, an escaped closure, async iteration through drop, close, throw or exhaustion and cold async close over a sync source all matched on repaired L1. The eager async list, set and dict controls matched throughout.

**Unchanged L1 differences.** In del_inside and with_inside, taking a generator out of a list comprehension, suspending it and deleting it prints `released` before any of the iterator, target and source drop. Collection then prints source, iterator, target. CPython and L2 release iterator, target, source before `released`. This is a separate lifetime problem before the destructor can help. The eager helper returns a synthetic result list (frontend.py:2647–50), load leaves it in the parent scope's temps, and the generator scope retains that parent. The list in turn holds the generator. The parent shortcut at eval1.py:707 only covers async generators without free variables.

```python
buf = bytearray(b"ab")
g = [(x for x in memoryview(buf)) for z in (0,)][0]
print(next(g))
del g
buf.append(99)
```

[inside_buffer.py](cases/inside_buffer.py) catches BufferError to report `97 blocked` on both L1 versions versus `97 ok` on CPython and L2. This is worth a separate older finding with an ordinary trigger. It does not show a regression in the move at frame destruction.

**Unchanged L2 differences.** del_frame, weak_frame, with_frame and clear drop the iterator on close, before the `closed` marker. CPython and repaired L1 defer that drop past `kept` until frame release or clear. Old L2 is identical to new L2 for all four. These probes use frame introspection (dialect-spec E-02). No L1 path here popped an absent key.

## 3. Kept test

`bash val/a294/check.sh old new` and `bash val/a294/check.sh head new` each select `test_evaluators` only with `pytest -q -p no:cacheprovider -n 0`. See old-new.log and head-new.log. Old fails at line 87, HEAD passes. CPython and both corrected evaluators print the following, status zero and empty stderr.

```
ok
97 98
ok
blocked
ok
97
blocked
ok
97
blocked
ok
97
```

Old L1 gives blocked instead of ok at lines 1, 5, 8 and 11. The fixture checks CPython first. Only resize success, the BufferError branch and byte values are printed. The exhaustion case keeps default arguments, the early closes retain a cell, and deleting the named view tests independent ownership. The async case uses await over a synchronous source. No unstarted drop, suspended drop without close, throw, traceback, retained frame, separate async iterator, nested expression, class or enclosing comprehension, or relative order of several releases is asserted. The smoke tests add order checks. Read the docstring’s ownership claim in the context of these examples. An independently held view or a retained frame can keep a source alive after close. `test_compiled` (lines 91–93) conditionally builds and runs the same source against the same tuple. Skipped by selection on both trees. It exercises unchanged compilation and has no reason to turn red on the old evaluator.

Independent replay in cases/controls.json also runs old L2. It already passes, which the failed first assertion on the old tree hides.

## 4. Smoke reproductions

| Node ID | 06ac998e | a036ab4f |
| --- | --- | --- |
| `pipeline/tests/test_display_rewrites.py::test_displays[l1-lifetime]` | FAIL | PASS |
| `pipeline/tests/test_async_genexpr.py::test_async_genexpr[lifetime]` | FAIL | PASS |

See {old,head}-{display,async}.log from check.sh. Both exact IDs, same pytest flags. The display node selects L1 itself. The async node has no separate L1 parameter. At test_async_genexpr.py:67 it calls test_async_define.legs, which eagerly evaluates build **before** the loop. only_l1.py replaces that imported helper for this node with the first command from the very same evaluators() and makes its build helper raise if used. The fixture, program, CPython run, layout check and equality assertion remain intact.

Old display prints `use0_4 -a -b after` where CPython prints `use0_4 -b -a after`, also use1_4 with the same reversal. In cases/smoke_async.json, after drop iterator in drop, close and exhaust, the old evaluator prints drop source before respectively drop 1, drop 1 and drop 2. CPython, HEAD and L2 print each numbered line first. Never started and cold close agree throughout.

## 5. Publication text

### RL-2100 and RL-2101

The review log first asks whether the reviewed change caused the defect. For older defects it then considers the trigger. **Step's** fits the two lifetime reversals in RL-2079's final form even though finalisers expose them. The 06ac998e test file positions in the sorted four-way split (conftest.py and .github/workflows/ci.yml) are 77 for displays and 15 for async, hence parts 1 and 3. Section 4 confirms the actual quotes. **Older** fits RL-2101. The memoryview example uses an ordinary resize without finalisers, weakrefs or a collector call. The earlier bug is retention via the captured evaluator scope, even for an integer default. The new finaliser also fixes release order without an escaped callback.

The filed A286 report gives accept / hold / accept. Its 2a reconstructs A280, 2b covers four sets of three variants, and 2c reports the temporary and named controls, attributes the bug to the retained scope, and reruns the proposed text on eight programs including the twelve variants. Its code block matches the diff verbatim. Part 1 concerns SIG_IGN inherited at startup. Part 3 accepts wording about propagation outside Exception, with no decoder test claimed. The index and both messages describe these outcomes correctly. The only evaluator changed is L1. The L2 import at eval2.py:42 supports including its tests. The build path does not generate C++ from _ComprehensionFrame. The kept test indeed has both evaluator checks and a conditional compiled check.

[history.py](history.py) compared the December 30 head 5322b575, the parent and HEAD. [forms.py](forms.py) substituted the local historical eval1.py blobs into a separate copy of the archived tree. From f0650e00 to the parent this is the only changed non-test pipeline file. See the three `*-date.json` files and the five files named for the commits.

| L1 text | Both smoke programs vs CPython | New resize program |
| --- | --- | --- |
| 5322b575 | same | differs |
| f0650e00 before RL-2079 | same | differs |
| fab2b585, f7c1c8b7, efd37a48 (same eval1 as a5afcec3) | same | differs |
| 89562290 (A280, same eval1 as 06ac998e) | both differ | differs |
| a036ab4f | same | same |

The December 30 run even remains blocked after deleting callbacks. The wording “where it differs too” correctly avoids claiming identical output. The diff efd37a48 to 06ac998e matches the five hunks in A286 2a and the closing proposal in the filed A280 review. The previous `_Frame` already had a destructor. A280 moved that logic into finish and gave comprehensions their own subclass. “Lets the mapping go” means detaches scope.vars. The frame itself still owns bindings, so the source can actually die **before** the target, as in section 4.

### Scope of the checks and hold

docs/DECISIONS.md:2759 does say “thirteen test files of the evaluators that build nothing (551 tests)” and “The compiled legs were not built again on the repaired tree.” test_scope_resolution.py:197–205 and 209–216 call builder.build when g++ is available, even without BELLA_SCOPE_FULL. The correction identifies a real exception. The earlier entry names seven files and a category, without a complete thirteen-file manifest. I cannot independently recover the other twelve, whether g++ was present, the historical selections or how the list was remembered. Those are the integrator's account.

I checked 99 distinct names in files-run.txt. The available next-batch scratch 74b7b992 has identical evaluator files and new test, plus the inherited-interrupt test and conftest change. 2e064b54 has the same eval1 as the parent. There is no independent run log for the 99 here, or original A286 copy to verify the one-line shortening, session metadata or eventual publication. The parent lacks the A286 index target. File the supplied copy as `docs/reviews/2026-12-31-codex-astra-286-integrator-changes.md` with that index as planned.

[search.py](search.py) checked 358 test files in pipeline/tests, tools/tests, validation/tests and conformance, including launcher names, levels, evaluator names and helper calls. [search.log](search.log) shows candidates outside the list. I followed helper imports and checked the local import graph separately with [imports.py](imports.py). The two relevant omissions have different meanings.

| File outside the 99 | Evidence |
| --- | --- |
| `pipeline/tests/test_special_lookup.py:12–13` | `args = [str(HERE.parent / f"l{level}" / "run.py")] if level else ["-P", "-s"]` followed by subprocess.run. Lines 26, 34 and 42 loop over 1 and 2. This file actually drives both launchers. I ran it whole on [HEAD](head-special.log) and [74b7b992](next-special.log), **3 passed** on each. |
| `pipeline/tests/test_compiled_probes.py:18` | `from pipeline.tests.test_l2_probes import PRELUDE, TEMPLATES, program` reaches `from pipeline.l2 import eval2` at test_l2_probes.py:19, which imports eval1 at eval2.py:42. Indirect import only. The test runs CPython and a compiled program, so I did not run it. |

No further executing test outside the list surfaced. In particular test_fidelity substitutes a fake corpus run, test_staging names staging/run.py, and the two omitted imports of PY and run from test_async_define only use the generic subprocess wrapper. A search for literal l1/l2 misses a constructed path. Preserve the distinction between importing a test helper and exercising evaluator semantics.

**Required wording changes.** The 99-file completeness claim in RL-2100 is false. Replace its verdict cell with the following.

> Fixed by the correction of RL-2101. The integrator ran the 99 test files found by the initial search whole on the next batch's tree, whose evaluators have the corrected text. Review A294 found that the search missed `pipeline/tests/test_special_lookup.py`, which constructs both launcher paths, and ran it whole on the repair tree and the next batch's tree. All three tests passed on each.

Replace the last sentence of the proposed DECISIONS entry and the corresponding last sentence in message-documents.txt with the following.

> Before publishing an evaluator change, search the current tests for direct imports from either evaluator package and for calls to either evaluator, including launcher paths assembled at run time and calls through shared helpers. Run every matching test file whole. Include the second evaluator's tests when changing the first because the second imports the first.

This preserves the direct package criterion and covers actual executions through helpers. The compiled-only consumer above falls outside that wording. No revision to the code message, A286 index verdict or RL-2101 is needed.

hold — Correct RL-2100’s coverage claim and the search rule in DECISIONS and message-documents.txt first. No evaluator or test edit required.
