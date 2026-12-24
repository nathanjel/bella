# A128 | Python review of 5494b86 and b90cf0b

Read CLAUDE.md first. Base for code comparisons is be3c7b5. Line numbers refer to HEAD unless specified. CPython 3.15.2, no C++ build or compiled execution.

## 1. Fold soundness

**Before, by reading.** On leaving the body walk, a folded loop contributes its entire layout unwind to the current row's finals (pending returning copy) or loops, and to a group rooted at the loop body. The loop has no native catch. For a raising operation after transfers and before the result, or a suspension after giving up its operand, record path, error route and remaining unwind. At completion require exact combined lists and ordered first destruction of every non-survivor, preserving catch owners. For a route ending at a row, each group there whose root does not prefix the cut path must be disjoint both from the cut unwind and from possible hidden owners. Thus even a pre-entry cut with the iterator alone was refused. See validation/control.py 495–525, 544–581, 843–867, 896–927 and the parent diff.

**After, by reading.** Only the body prefix of the layout unwind enters the exclusion group. The complete unwind still feeds the same row, exact equality and first-clear checks. A hold defined in an enclosing folded body remains in that enclosing group. Generator logical numbers equal slots (validation/layout.py 423–441). Clearing an empty slot again does not count as another destruction.

**Boundary proof, by reading.** validation/layout.py 202–203, 338–356 requires the L2 holds, explicit cleanup (both hidden stores and holds), a generator and suspension for folding. Zero holds cannot fold. The tuple representation and replay allow multiple distinct holds (pipeline/l2/wf.py 597–616, 738–745), but Python lowering produces only zero for while and one for for, including the already evaluated iterator case (pipeline/l2/lower.py 233–252). Each is used against the live set before entering the body (wf.py 278–284). Layout replays those sets and rejects errors (94–124, 439–442), and control.py 329–341 independently checks entry and backedge where reached. No reachable uninitialised hold. A hold need not be live at *every* earlier cut. The exact suffix is appended after all body drops, with no possible interleaving. This proof assumes checked layout, as control takes layout as an input.

**Experiment design and first results.** Ran folds.py as six shards (start 0 through 5, stride 6). The input index is 0 for genexpr_code.txt, 1–300 for the imported programs(300), 301–310 for ten additional sources in folds.py. They include handlers, both finally paths, with, yield as the inner iterable, an inner iterator defined in the outer folded body, sequential and alternative loops. Captured the actual Planner.inputs and printed original unit with checking off, checked each generator independently, keeping even the originals that fail. Mutations never build on one another.

A row is a cleanup recipe, not a live set. Deleted individual entries and prepended folded body temporaries to each row list, including retained field indices for live. Changed block unwind destinations (removed the route if only one row). For each off-ancestry group reaching the same row, injected each integer body member in first-clear order into a single reconstructed cut and ran the real done on that cut in isolation, so a pre-existing refusal elsewhere cannot hide success. Separately changed one Step.unwind per distinct path and temporary, checking layout and control independently. Exchanged each body member, including hidden names, with the suffix hold in Loop.unwind, keeping the planned row unchanged. Checking control alone is a deliberate test past the normal layout boundary. The first file gave 8 accepted generators, 1 fold, 7 rejected live injections and 8 rejected swaps at each boundary.

| Trial | Made | Refused | Accepted |
|---|---:|---:|---:|
| Unchanged control | 541 | 8 | 533 |
| Row finals | 2,735 | 2,735 | 0 |
| Row loops | 4,955 | 4,955 | 0 |
| Row clears | 19,556 | 19,556 | 0 |
| Row live | 2,173 | 2,173 | 0 |
| Native unwind route | 7,824 | 7,824 | 0 |
| Injected live cut | 4,515 | 4,515 | 0 |
| Step unwind, layout | 4,152 | 4,152 | 0 |
| Same step edits, control only | 4,152 | 3,988 | 164 |
| Swap, layout | 2,581 | 2,581 | 0 |
| Same swaps, control only | 2,581 | 2,581 | 0 |

8 + 510 + 23 generators, 1 + 151 + 16 folds. The 8 original refusals were all synthetic (33, 97, 113, 213, 304, 305, 306, 309). 4,508 direct injections hit “occupied sibling in folded drop”, 7 hit an earlier synthetic at the same cut. Reran all 4,515 against just the targeted group (live.py, live.log). All hit occupied sibling. Swaps hit “loop unwind order” at layout.py 356 and independently “folded cleanup order” at control.py 913–914. Step edits hit “unwind before result” at layout.py 117. Control alone hit occupied sibling 3,644 times and synthetic 344 times. All 164 passes were input edits filtered out at suspension (control.py 843–867). verify_points.py reconstructed identical cuts for these cases. No accepted live injection. Printed all 164 via unit.unit and Emitter, byte-equal to original (accepted-*.cpp and corresponding .good, count.py, count.log, points.log). No differing text. Counts are checker trials, paired edits counted at both boundaries. Shards 1–5 stride 6 and 0,6,12,18 stride 24 in f*.log. Excluded an aborted first shard under first/ whose assertion required the occupied message even for the earlier synthetic in 306.

## 2. Existing finding | A generator-expression helper remains in an inactive loop's slot

Small reproduction (hidden.py, hidden.log, mini.cpp), as in the worker's reduction.

```python
def f(a):
    for x in a: yield (x for x in a)
    yield
```

Checked lowering says “synthetic owner in inactive sibling”. That is correct under the ownership rule of docs/emitter.md 251–265. The plan it was given, including the underlying L2 lifetime, violates the rule. A correct lowering should consume or clear the private reference after use and pass. The combined row itself matches the layout. No fix made. The worker's count of 75 in 2,100 is by reading, not rerun.

pipeline/l1/frontend.py 2380, 2453–2472 hoists a helper function and reads its synthetic name for genexpr. pipeline/l2/resolve.py 297–306 excludes _gen from move-on-use. validation/control.py 1048–59, 1083–90 correctly propagates the store through the backedge and exhaustion. After a nonempty iteration mini.cpp 81–89 stores the **function** in _gen1 (slot 3), shares into t5, clears t5 and yields t7 (the generator). Lines 75–78 clear only t2 at exhaustion. At 96–98 there has been no reset. The last cut ('body',6) has empty temporary unwind and possible _gen1. Throw there goes through 65 and 107–128. Row zero resets _gen1 to None at 115 before clearing the empty t2, then empties _gen1 at 126. That first reset can release a real reference outside the body. See control.py 915–927.

CPython 3.15.2 disassembly and execution in hidden.log give no saved helper local, [1] then None for a=(1,), and only a and x in the suspended locals. A user sees the checked compilation fail. By reading, the unchecked version can retain an extra function reference after the consumer drops the inner generator. This helper has no defaults or closure, does not own the result or its iterator and is private. No visible change in yielded values or demonstrated user finalizer difference here. A capturing helper can also retain cell references (runtime/src/call.cpp 341–349, 3169–76, generator.cpp 358–364), which need not be last references. Object graph and refcount inspection are outside the dialect (E-05). Compiled behavior not run.

Rule: a synthetic written in a folded body must have no possible remaining owner at an outside cut using its row. Exempting pre-entry holds gives no exemption to stores inside the body.

## 3. Ordinary selection and certificates

By reading, validation/control.py 270–321, 387–417 checks the same surrounding plan (exact records, source/block coverage, scopes, slot exits, counters, typed splices, loops, jumps, error routes and cleanup) if called either way. With the switch off an ordinary build skips that call. A doubles arm additionally needs a contiguous in-bounds ordinary fallback in a function, operation rows without NEXT/INLINED, enabled policy, correct optional fused comparison/truth tail ending at the join without swallowing a branch, and precise entry, per-arithmetic slow labels and after continuation. The arm is permitted in protected code. Its certificate covers the source excluding two fused tail positions.

validation/doubles.py 25–127 independently requires a reached, non-inlined function loop body, exact action positions and live-in/out, ordinary noncell/nonhidden fast locals, sorted first-read input guards and killed-only outputs, matching view backing, fresh results, internal operands or representable float constants, allowed operators/comparisons, restricted terminal abs with the exact outside callable and handover, exact operations, fits, ordered restore sets excluding views and outside owners, legal releases and stores, and no private value stranded on exit. It does not need to reproduce a profitability choice.

Checking mode additionally checks layout, joins and operations upstream. validation/unit.py 334–422 ties the control inputs including doubles to policy, code and layout identities, visits all code in order, and checks names, incoming ABI, symbols, records, frames, entries, prototypes, typed fragments and literal/global pools. Cursor at 414 checks the actual instruction stream. validation/body.py 290–370 reconstructs guards, unpacks, computation with exact operands and slots, publishes, fit/miss/restore and abs release/pack, label placement, ordinary fallback, fusion and success join per emitted copy. It relies on the checked certificate. Neither check interprets printed C++.

No planner-created arm can escape the new scan. pipeline/l4/control.py 531–546, 585–610, 645–654 creates it only for a non-inlined function inside a loop body and immediately appends the node to the block saved in the result. layout.blocks (pipeline/l4/layout.py 148–159) includes both branches, loop else, try parts, handler matches and bodies, and finally. Copies reuse the block. Each child including MakeFunction and CallInlined gets its own iteration (pipeline/l4/unit.py 135–146, 267–275, 298–329). A nested ordinary function can qualify independently. Generators and inlined comprehensions cannot. The scan tests non-None arms over all blocks, independent of the switch or presence of a loop in a potentially inconsistent layout. No claim about a printer inventing unchecked code.

**Census run.** census.py shards 0–5 stride 6, PYTHONHASHSEED=0, doubles on, layout checking off. Used tools.emitted_text.sources and emit with base63 replay metadata and the tool's normal fresh discovery for C-6-47 (absent from that archive). Intercepted at emit_module, ran actual Planner.inputs through control checks, stopped before printing. Compared identities of every successful _double_region result with the scan and recorded real control.check calls. census*.jsonl rows give group, job, file, qualname, path, kind, inlined, loop, site count and selected. Counts include each imported occurrence, not deduplicated by source. C-3-14 is an upstream Unsupported with no plan.

| Group | Code objects | Have loop | Have region | Sites | Selected | Loop skipped |
|---|---:|---:|---:|---:|---:|---:|
| Prelude | 6,126 | 310 | 1 | 5 | 1 | 309 |
| Example | 25 | 9 | 0 | 0 | 0 | 9 |
| Case | 17,627 | 1,466 | 7 | 12 | 7 | 1,459 |
| Own module | 112 | 2 | 0 | 0 | 0 | 2 |
| Total | 23,890 | 1,787 | 8 | 17 | 8 | 1,779 |

All 8 selected. math.fsum (5 sites), C-2-05 by_constant (3), C-6-38 operations (2), C-6-39 turns (1), C-6-47 edges (1), observed (3), failure (1), mixed (1). No selection among 22,103 loopless, 735 inlined or 405 generator objects. The last three categories overlap.

**Ordinary build mutation run.** cert.py uses the field families of val/done56/a122/mutate.py on one small unit with arithmetic, comparison and abs (source in script, baseline cert.cpp). Patched C.control to replace one certificate field in a fresh plan per run. Ran build.to_cpp twice per edit with BELLA_CHECK_LAYOUT=off and doubles on. First suppressed only validation.control.check to classify text. Then left the ordinary gate intact. All 132 rejected with InvalidControl, including every one of the 55 that changed printed text. No checking-mode unit validation involved. cert.log gives each result.

| Certificate field | Made | Refused | Accepted | Text changed / same / no text with check bypassed |
|---|---:|---:|---:|---:|
| Inputs | 6 | 6 | 0 | 6 / 0 / 0 |
| Outputs | 3 | 3 | 0 | 3 / 0 / 0 |
| Callable | 3 | 3 | 0 | 1 / 1 / 1 |
| Remove action | 23 | 23 | 0 | 16 / 7 / 0 |
| Index | 23 | 23 | 0 | 4 / 7 / 12 |
| Kind | 23 | 23 | 0 | 15 / 1 / 7 |
| Fit | 23 | 23 | 0 | 0 / 18 / 5 |
| Restore | 28 | 28 | 0 | 10 / 18 / 0 |

No text means downstream assertion under bypass. Some same-text mutations concern unused metadata or slot aliases.

## 4. Switch snapshot

**By reading.** All production to_cpp callers and text publication in pipeline/build.py follow. Lines at HEAD. The tests below use b.BUILD under val/a128/tmp, a wrapper at the same seam as the kept test, real lowering, no object build. These are configuration changes *within* a Python process. No spontaneous switch change under stable settings found.

| Path | Key and guard |
|---|---|
| Imported own, frozen and standard library units, 1186–1198 | lowered_unit 331–356 samples nine effective booleans via _switches, passes that tuple to _ways and separately reads typed_paths. A hit before or under lock reads existing files. On miss _lower_unit 359–380 calls to_cpp, compares the nine again and raises before either facts or cpp is published on mismatch. The message reads switches a third time. |
| Staged compile, exec and eval, 761–766, 815–820, 1206–1211 | Namespace identifies source/mode/future information. Both the probe and later retrieval use lowered_unit with its own key and guard. A switch mismatch RuntimeError is not a staged refusal. |
| Annotation second entries for main and imports, 395–440, 1180–1198 | entries/*.json includes cpp. Independent typed_paths and _ways() before discovery, direct to_cpp on evaluator AST when nonempty, no guard. |
| Prelude, 547–576, 583–616 | _prelude_key uses _ways() before to_cpp. Typed paths disabled by policy for preludes. No guard on preludes/*/*.cpp. Workers and subsequent parent lookup can reuse this text. Library member objects use actual bytes, headers, flags and compiler identity. Library archive keyed by member names, no separate lowered text. |
| Main source and launcher, 998–1059, 1172–1178, 1212–1215 | Main Python text goes directly through refused_in(..., to_cpp, ...). Optional keep writes to a caller path without a switch key. main_unit assembles the separate launcher and tables without to_cpp. Neither has a switch-keyed source cache. |
| units, 1066–1093 | Temporary cpp for each object uses an actual text/content key with headers, flags and compiler identity. No switch snapshot needed here. |
| Other writes, 1218–1245, 1255–57, 1268–73, 1305–23, 1400 | Binary key includes object names, library, link settings, typed_paths and fresh _ways(). Combined facts go beside the binary. Last pointer uses fresh typed_paths and _switches via _ways(settings), notes track cleanup. These are not reusable lowering text. Lock files and binary copy are not text caches either. No whole-build snapshot. |
| tools/emitted_text.py 59,80,83 | Direct prelude, main and own-module calls. User-specified archive by member name, outside compiled cache. |

_switches and _ways are at 1276–1302. Defaults on except layout. The doubles reader includes the effective float-words gate. The tuple is local to each invocation. Ordinary imports are enumerated by _build outside to_cpp (275–300, 1164–1198), with no production recursive _lower_unit call found. Injected a genuine second lowered_unit for q.py from the to_cpp of p.py containing import q. Stable settings produced two correct files with no spurious refusal. A persistent doubles flip was refused on both an ordinary and a staged namespace, no cpp saved.

**Kept test run.** .venv/bin/python -m pytest -p no:cacheprovider -q pipeline/tests/test_switch_snapshot.py passed 3/3. It establishes two files, removes them in its own scratch directory, flips off to on just before real lowering, requires RuntimeError and no cpp, then rechecks stable settings. Covers doubles, views and sequence-end. It does not require distinct text, inspect facts, force a warm bad hit, test the other six or typed, restoration, nested calls, races, prelude, annotation or staged paths.

### Finding 1 | Restoring a switch before return defeats the endpoint comparison

```python
def f(x):
    while x: x += 1.0
```

switches.py, transient.diff. Start BELLA_DOUBLE_LOCALS=off, set on around real to_cpp and restore off in finally. At build.py 339–343 and 367 both observations are off, but pipeline/l4/unit.py 259–262 saw on. No exception. The next off hit returns 2,794 bytes, including is_float_word and Obj::float_fits, identical to cold on. Fresh off gives 2,239 bytes, going directly to rt::arith. Expected cold off text or refusal to keep. This is a limit of the endpoint design even with all nine booleans sampled.

Rule: the key must describe the values actually used throughout lowering. Comparing the endpoints alone cannot establish that.

### Finding 2 | BELLA_TYPED is in the key but outside the guard

```python
def f():
    for i in range(2): pass
```

extra.py, range0.diff. Start boxed, switch BELLA_TYPED on before to_cpp and leave on. build.py 342 keys boxed, 367 and 1278–96 ignore the typed flag. unit.py 49–57, 259–262 reread it. No refusal. Warm off returns 3,828 bytes with f_f_body instead of the fresh 2,657 bytes without it. Two earlier straight-line probes had equal text in both modes.

Rule: include the separate typed/boxed choice among the settings fixed or verified before publication.

### Finding 3 | Prelude misses bypass the guard

Same two-line loop as finding 1 in tiny.py. _lower_prelude at build.py 568–575 takes the off path from 547–562, then calls to_cpp with BELLA_DOUBLE_LOCALS flipped on and still on at return. No refusal. A later off lookup returns 2,744 bytes with the double fast path in place of 2,189 without (prelude.diff).

Rule: the prelude cpp writer must enforce the same correspondence between key and effective lowering settings as imported units.

### Finding 4 | Annotation entry JSON bypasses the guard

```python
def f(a: int): pass
```

switches.py, annotation0.diff. Start BELLA_BOUND off, flip on before real to_cpp and leave on. build.py 404–409, 434–439 caches a 4,116-byte evaluator under off. The next off hit lacks the fresh 4,158-byte evaluator's rt::bound(format, "format") and substitutes Ref::share for rt::load_fast. The pass reads bound_on at 291–293. No refusal.

Rule: when cached JSON embeds lowered text, validate the settings for that text before publishing the container. All four findings concern conditional cache consistency. None establishes a Python result mismatch.

extra.py also reproduced finding 1 for a staged namespace (2,030 fresh off vs 2,585 warm off, staged.diff), and finding 3 on the actual math prelude (542,697 vs 548,874, math.diff). For every unequal pair the bad warm off matched independent on. Hit probes replaced to_cpp with an assertion to ensure the bytes came from the cache. Data and scripts are under val/a128.

## 5. Checked emitted text

Ran from this worktree with TMPDIR under val/a128/tmp and bytecode writes disabled.

```sh
BELLA_DOUBLE_LOCALS=on BELLA_CHECK_LAYOUT=on BELLA_JOBS=6 make emitted-text ARCHIVE=val/base63.zip ACTION=replay PY=.venv/bin/python
BELLA_DOUBLE_LOCALS=off BELLA_CHECK_LAYOUT=on BELLA_JOBS=6 make emitted-text ARCHIVE=val/base63.zip ACTION=replay PY=.venv/bin/python
```

On completed in 112.52 s, 826 entries and 57 raw differences (replay-on.log). Four changed units, two additions and 51 imported modules whose archived absolute filenames point to the worktree the archive was saved in, which is not this one. The supplied archive has 824 entries and lacks both inputs/C-6-47_doubles_in_locals.json and case/C-6-47_doubles_in_locals.cpp. It was used unchanged.

Off completed in 56.69 s with 53 raw differences (replay-off.log). Both make commands exited 2 because the comparison found differences (replay.status). Both completed all 826 entries and accepted every emitted plan. Each had 466 C++ texts (57 prelude, 6 example, 352 case, 51 own), 359 input records, and the same single frontend refusal for C-3-14 PEP 798 comprehension unpacking. There is no plan for that input.

**Reconciliation run.** tools/emitted_text.py 78–89 passes an absolute path for each own module. Re-emitted all 51 in both modes with the saved inputs. Replacing only the archived prefix <path> with this worktree's made every file exactly equal (275 occurrences each run, paths.py and paths.log). This difference includes code-object filenames as well as comments. No other normalization.

For the absent pair, supplement.py and supplement.log used fresh discovery in each mode. Inputs equal val/w60/off.zip in both (8,405 bytes). Off text equals that archive (32,998 bytes). On differs (39,930 bytes) and matches val/a127/new-C-6-47.cpp. A127 is from another revision. Its math text agrees too, but its C-2-05, C-6-38 and C-6-39 texts are not byte oracles for this branch (e.g. C-2-05's old generator records expose the hidden iterator parameter). To verify the exact baseline I extracted git archive HEAD~2 under before/ and ran compare.py with its Python compiler and checking on. All five on texts matched be3c7b5 byte for byte (compare.log).

With the path difference accounted for and the missing pair compared against the saved off pair, **zero differing units off and exactly five on**. These are the only differences attributable to enabling doubles.

| Unit | On bytes | Matches HEAD~2 on |
|---|---:|---|
| prelude/math.cpp | 548,874 | yes |
| case/C-2-05_a_comparison_decides_a_branch.cpp | 353,031 | yes |
| case/C-6-38_floats_in_every_place.cpp | 216,297 | yes |
| case/C-6-39_floats_seen_by_locals.cpp | 46,146 | yes |
| case/C-6-47_doubles_in_locals.cpp | 39,930 | yes |

## Final counts and limits

| Kind | Result |
|---|---|
| Original generator plans | 541 made, 533 accepted, 8 synthetic refusals |
| Changed row lists | 29,419 made and refused, 0 accepted |
| Changed block routes | 7,824 made and refused, 0 accepted |
| Live sibling cuts | 4,515 made and refused, 0 accepted, same result on isolated repeat |
| Step edits | 4,152 made, all refused by layout, 3,988 refused by control alone, 164 accepted with identical text |
| Hold/body swaps | 2,581 made, all refused at both checks |
| Planner census | 23,890 objects, 1,787 with loops, 8 with regions, 8 selected, 17 sites |
| Certificate mutations | 132 made and refused, 0 accepted, 55 text-changing under bypass |
| Snapshot tests and probes | 3 kept tests passed, 1 stable nested pair passed, 2 persistent ordinary/staged flips refused, 4 distinct cache gaps reproduced |
| Checked replays | 2 complete, 466 texts each, 0 plan refusals, 1 frontend refusal each, 57/53 raw differences on/off, 5/0 after reconciliation |

Not run: a C++ build or execution, full suite, full 2,100-shape sweep, exhaustive malformed plans or multi-field edits, simultaneous environment races, full staging or linking, or a full second archive save from HEAD~2. The cache reproductions use deliberate in-process changes. The helper's runtime effects beyond the CPython probe are by reading. No fixes or commits.
