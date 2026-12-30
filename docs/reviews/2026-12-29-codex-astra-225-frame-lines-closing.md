# A225 independent closing verification

Review of 3ff50ebe, part one 7ff07cac, baseline 3acf5cc3. Read CLAUDE.md first. Offline by request. The pin reports Python 3.15.2. Core limit zero. No new tracing. First disk check 108 GiB free.

**Hold.** The 77,764-row compiled replay is clean. In the new 2,000 rows, 68 class exits still report a line where CPython has none. All 68 fail on both ancestors. See [the failing rows](new/failures.tsv) and [the smallest witness](reduced/one.py).

## Hold criteria under test

1. Mixed truth decisions including final consumers, ordering and evaluation count, and case coverage of those decisions and the closing store.
2. Actual edge into the store, including L2 break versus exhaustion, all A221 witnesses and controls, kept rows and D-52/54.
3. Per-block instructions excluding padding and whole operations including padding, with positive release and call costs separately identified.

## Setup and first observations

Three private HEAD archives differ in the two L2 files extracted from the three commits. The head archive uses the supplied val wrappers with slots.BASE set back to the original location. Individual links to existing immutable content-addressed artifacts, private locks, caches for new outputs, temporary files and staging. No prog or exits object preloaded for the cold test. batch.py shares a slot across wbuild children as in A221. pair.py takes the main emitted by the selected archive into the same build with runtime and library fixed. Each binary and link directory is removed after use. Logs include the disk checks.

gen.py, extra.py and follow.py run unmodified with the original header. All 79 generated sources byte-match A221. The 16 earlier kept sources are copied for the L2 comparison. As in A221 only n35 and n36 use the shallower driver on L2, separately compared to CPython. The two direct case observers in C-3-138 cover an inner decision and both constant-fallback and nonconstant exits, including the formerly correct true L2 path.

The additional grid in shapes.py has 64 decision sites, 24 class and loop sites and 12 suspensions. Each crosses bit and other with five settings. Two preliminary batch programs r2 and r3 exited 1 on CPython, first stderr line in each was `Traceback (most recent call last):` (new.log). Dropped both. The observer assumed numeric lines. The replacement s0 and s1 batches encode an absent line as -1 before subtracting base. Only r0, r1, s0, s1 count, 500 distinct rows each. No additional search round.

## Evaluator and case evidence

[replay2.log](replay2.log) compares all 95 fresh reference streams to A221. All match. Every CPython stack, signal, traceback and sys.exc_info sequence occurs in order in L2, allowing helper insertions. That test alone can accept a coincidental line. The separate indexed warning test also matches all 2,980 direct observations on the 2,065 prior native failures, plus 1,100 / 890 / 1,270 on the n/e/z residual L2 indexes. Raw differences are 68,932 / 2,688 / 4,864 / 5,760 on n/e/z/w. No w1, w2, event count or kind changes. See the per-family .tsv and .rows. All 16 reductions and controls agree literally on L2, including 6 in all three mixed tests and break 2 vs exhaustion 5. [epilogue](samples/epilogue.l2) gives true [0,1,-8] and false [0,3,-8].

[cases.log](cases.log) records reference harness checks, each 1/1. L2 gives the reference 3 1, 3 3, 5 1, 5 3 and truth 3, store True 1, store False 3. L1 exits 0 but reports 1633 for each warning and 1134, −144, −144 for the traceback differences. The limitation is explicit in docs/DECISIONS.md:1065 on interpreter traceback frames (C-3-67), :1358 on eval1 and warning lines (C-3-75), :1160,1279,1314 on stacks and signals (C-7-84/85/87). These are evaluator limitations. They do not excuse errors in compiled frame positions.

## Instruction cross-check

[costcheck.py](costcheck.py) independently decodes the existing address counts, excluding callee charges, against the saved objdump listings. It splits at targets and after transfers including calls, removes NOPs and xchg %ax,%ax for block sizes, counts all executed padding in the whole, and verifies equal external stub charges in the worker pairs. [cost2.log](cost2.log) and [cost/](cost/) contain the before/after vectors and block sizes with execution masks. All ledger pairs, including the separate edge trial, match. The mixed, class, other and charges tables were checked against the report text too. No tracing was run.

* Caller has three distinct 11 to 12 instruction blocks. Useful +3 on all four paths. Whole +3, +3, +2, +2. Conditional preparation 19 to 20 and default invocation 11 to 12 cost one when reached, zero on early truth error. and_0 and same have identical per-block counts and identical whole totals. endcall is also flat. endloop loses one executed NOP on break, flat on exhaustion, unchanged useful blocks.
* The mixed tests cost no more useful instructions overall, though individual invocation blocks grow. Class C_3 pays one store on true. C_5 pays +5/+4 on outer false and C_7 +6/+7 to retain the otherwise dead decision through cleanup and choose a position. A shared location cannot distinguish the two arms. The truth callback and later call have separately observed lines, so removing one restore or asking for truth twice would change the output.
* split and release pay 4+3+1 useful instructions once per exhaustion with a shown caller, for setting the helper line, checking the caller and propagating to it. Whole 351 to 363 empty, 538 to 548 two items, 472 to 485 in release. This is a broader affected site than a source conditional. The visible frame at last-item release is the reason to charge it. These are costs of the present operation on this compiler and layout, not a proof of an absolute minimum.

## Kept test

[tests.log](tests.log) records cold 258.23 s, warm 64.20 s in pytest. End to end through wtest including the queue 334.527 s and 161.917 s. Cold means no retained objects for these test programs. The runtime and shared library units were available. Warm still relinks the temporary programs. Eleven tests passed in both runs. Nine builds cover 5,760 existing rows, one covers 86 decision and class rows. The sibling-entry check only runs the evaluator. Ten native programs per run.

## New round

HEAD native has **68 differences in 2,000 rows**. L2 has exactly the same 68 program-position mismatches. 38 L2 rows are byte-identical. The other 1,894 only expose host frames. For the direct warning comparison I exempted only w3 from a direct call inside a comprehension or class where w1 and w2 agree and the host helper is the next frame. The mapping callback, truth and comparison w3 tests remain in force. I also compared event order and both exception walks and checked the stack and signal sequences in order as in A221.

The 1,280 mixed rows (eight expressions times eight consumers) and 240 suspension rows pass in native and for L2 program lines. Of 480 class/loop rows, 412 pass. All 68 discrepancies involve the implicit namespace store. In every case CPython has no line. Below the numbers are the current frame lines relative to the enclosing function definition on false/true b. The programs in reduced/ isolate the traceback, with the grid's setting of other fixed. They share the same two-line class tail mechanism. Grid signal, stack and w3 all change, with 16 also changing both exception walks.

|Shape|other|Rows|Native and L2, false / true|Reduction|
|---|---|---:|---|---|
|if with discarded and in else|False|8|7 / 8|[branch](reduced/branch.py)|
|call or conditional discard|False|8|8 / 6|[branchcall](reduced/branchcall.py)|
|with on opposite arm|False|8|8 / 9|[withbranch](reduced/withbranch.py)|
|match default|False|8|7 / 6|[match](reduced/match.py)|
|for else|False|8|7 / 5|[forelse](reduced/forelse.py)|
|while else|False|8|8 / 6|[whileelse](reduced/whileelse.py)|
|break in with, loop exhausted|False|4|8 / 6|[breakwith](reduced/breakwith.py)|
|break in match, loop exhausted|False|8|8 / 6|[breakmatch](reduced/breakmatch.py)|
|continue through finally, loop exhausted|True|8|12 / 10|[continue](reduced/continue.py)|

Smallest common witness [one.py](reduced/one.py) raises in the mapping on `__static_attributes__` and reads `exc.__traceback__.tb_next.tb_lineno`. The tail is `if b: pass` followed by `else: b and 8`, b false. The pin prints None. No finalizer is involved. [class.dis](class.dis) shows why. Cbranch's first arm has stores at offsets 50 and 62 on lines 146 and 148. The second arm has a shared POP_TOP at 90 and STORE_NAME at 94, both without a location. Cforelse has a positioned break store at 54 versus no line at 90 on exhaustion. The closing store can inherit **absence** of a position. Treating every join as retaining the last positive line misses that case.

D-54 (docs/dialect-spec.md:264,317, docs/deviations.toml:352 and Question 94) covers the whole class of unpositioned value releases. Here the mapping is called by a subsequent instruction storing the compiler's tuple. Its own position is absent. The warning and caught exception come from executing a namespace method, even with only immortal values discarded. I found no waiver for that callback. D-52 concerns release of the subject before the case body.

### Attribution

[All rows](new/rows.tsv) and the [68 residuals](new/failures.tsv) give source batch, one-based row, site, bit, other plus outcome, reduction and six results. old/part/head mean HEAD~2/HEAD~1/HEAD, c is compiled, 2 is L2 with l2 at HEAD. An entry such as 4.call=-144→7 denotes the third warning of event four, relative to base 143. The raw reference is −1. [Full differences](new/oldc-partc-headc-old2-part2-l2.tsv) include event numbers and zero-based element indexes. Each batch also has all seven raw streams. [Counts](new/breakdown.log) were obtained by index.py and breakdown.py. All four batches were run on all revisions for both legs.

* Native failures 628 → 628 → 68. 560 repaired by part two. No previously correct row lost. **Every remaining row failed before either part.** Part two changed the wrong positive answer on 56 of those 68.
* L2 program failures 693 → 709 → 68. Part one lost 30 rows and gained 14. Part two repaired 641 and lost zero. The same 68 were wrong on all three, with the direct wrong answer moving in 60 since part one. All 1,962 raw discrepancies at HEAD also differed on both ancestors. The minimal host-only examples for the 1,894 remaining raw differences are [outer stack](reduced/outer.py) (length 1 vs 6), [comprehension](reduced/comprehension.py) (8 vs 5) and [class helper](reduced/helper.py) (6 vs 155). These effects are present on all three. Rows with extra helper frames but no intercepted warning use the outer stack witness for the visible extra frames. See docs/l2.md:489 and pipeline/tests/test_comprehension_direct_call.py:178.

[one.log](one.log) and the one.* outputs confirm 12 on all three builds and all three L2 runs versus None on the pin. The three C++ texts for this reduction are identical. In this smallest form even the two operands are on one line. The four failing paths in breakwith are those reaching the store despite the context manager. A call error can end in __exit__ first, and the op setting can fail before the body.

### Setup issues

The first pair launch did not inherit the shell guard (127, `../pair.sh: line 8: guard: command not found`). After the guard was supplied, the first link batch raced versions of s0 under one scratch name (1, `concurrent.futures.process._RemoteTraceback:`). No row from it was used. [pairs.py](pairs.py) serializes revisions of each source, parallelizes distinct sources within a held slot and checks emitted bytes before running. The successful log is [pairs.log](pairs.log). A directory check in cleanup initially stopped before deleting anything (status 1, first line `Traceback (most recent call last):`). Corrected the path check and completed cleanup. Three analysis scripts initially stopped with status 1 and first line `Traceback (most recent call last):` before their inputs were complete (n36 and observe) or on report table spacing (cost parser). They were checked on the complete inputs with corrected parsing. These were reviewer setup errors.

## Generated text and cases

[units.log](units.log) compares the actual main C++ bytes with HEAD~2. [mains.diff](mains.diff) contains the entire change. The two emit.py invocations use the same inputs, namespace, basenames and oracle module search, including targets/vendor. No target execution. In [controls/](controls/) c0 to c4 have no multiline expression (mixed Boolean, class test, loop, try/finally, discarded choice), c5 to c9 have an already correct split (same operator, arithmetic, comparison, ordinary call, if). **10/10 identical**, including against the intermediate version. There is no new instruction attributable to lowering there.

* All six example units equal both the old output and their committed C++. All three benchmarks unchanged. Three of the forty cases changed. Thus 3/49 requested mains or 3/55 with the six extra unchanged drivers from A221's manifest.
* All edits are position updates. C-3-136 adds line 18 before invoke on the join. C-2-05 lines 84 and 90 and C-3-67 line 49 restore the result line before loading the comprehension result, each with enclosing_line propagation. Same four updates as A221. In [kept.log](kept.log) all 16 original kept sources regenerated identical C++ on part one and part two, with the earlier saved version as a third check.
* Native harness checks in cases.log pass 1/1 each for C-3-136 and C-3-138. L1 results and limitations above.

## Reading the repair

In pipeline/l2/lower.py the recursive call on the left of a mixed group carries the group's line. Adjacent equal operators carry the consumer's line and the right recursion retains that consumer. The short case reuses the decided truth. The kept test exercises equal operators, and neither the order of effects nor which exception wins changed in the new rows. For class exits, closing reaches tail suites and break_closes reaches finally on a break. A discarded constant can contribute just its line. The extra Boolean conversions of a test can run without resetting the chosen arm. L2's selected position is local to each translated class and the implicit stores stay outside the completed regions. The place that remains wrong is specifically a tail join where CPython leaves the subsequent store without a location. Line zero in frontend.py:1439 means inherit. That is different from the explicit −1 accepted by _Code.at.

## Replay of the original compiled grid

|Generated by|Programs|Rows|Diffs on part one (A221)|Diffs here|
|---|---:|---:|---:|---:|
|gen.py|67|70,148|800|0|
|extra.py|5|2,720|385|0|
|follow.py|7|4,896|880|0|
|Total|79|77,764|2,065|0|

[batch.log](batch.log) and [native.tsv](native.tsv) record execution and the empty failure index. [n](n.nat.tsv), [e](e.nat.tsv) and [z](z.nat.tsv) give per-family denominators. Both full-depth sources n35 and n36 ran compiled. Hash seed zero. No normalization on the compiled leg.

The nine new reductions were also checked as [one combined program](reduced/minis.py) with the three emitted mains. [Reference](reduced/minis.ref) prints None 18 times. All three builds and all three L2 runs print positive numbers for those entries. See [minitest.log](minitest.log), [old](reduced/minis.oldc), [part one](reduced/minis.partc), [current](reduced/minis.headc) and [current L2](reduced/minis.l2).

[Minimal results](minimal.new.tsv) confirm all 14 reductions plus endloop and endcall on CPython, L2 and native. [finalgrid.log](finalgrid.log) covers the separate samples. bits agrees including the two same-operator controls and both mixed polarities. epilogue matches on both paths in native too. The 51 class rows, 30 lines2 and 376 p4 lines match in native. class2/3 are 18/16 and 16/17 in native, both still 202/202 through the L2 namespace helper. The raw p4 L2 comparison includes extra host frames. The only native differences in these samples are the three last lines of observe. CPython 85, −1, −1 versus old and current native 84, 93, 93, with the current output also identical to A221's saved part-one output. release moves [7] to CPython's [6]. The fresh iterator sequence is 20,20,20,19 on native and the pin.

[Fresh disassembly comparison](listings.log) covers 51 selected bodies on both sides. All 102 lists of instruction offsets, mnemonics and padding agree with the listings behind the counts. The old caller and three old p4 bodies are relocated by −64 bytes. All other entry addresses agree. This ties the archived frequencies to these builds without collecting new execution counts. These are development GCC observations. The edge-placement trial was checked from its archived evidence only.

## Focused tests

The private copy's val/wtest.py ran validation/tests (247 passed, 334.32 s) and pipeline/tests -k switches (1 passed, 65.38 s). Times here exclude the build queue. See [validation](validation.log), [switches](switches.log) and [wrapper timing](tests.log).

[First line group](lines.log) passed 114/114 in 1263.84 s. [tests.sh](tests.sh) lists all eleven modules, including test_traceback_lines, test_traceback_entries, test_l2, the A61 and A64 release checks and test_comprehension_direct_call.

[Remaining selection](selected.log) ran in 2586.90 s, status 1. 313 passed. One inconclusive test, `pipeline/tests/test_getitem_iteration.py::test_program[eval2-end]`. The evaluator reached the test's 300-second timeout, child status −9, no stderr line (stderr_seq empty). Dropped without repeating it. No result on line equality for this node. Both compiled end nodes passed. [more.sh](more.sh) lists the eight additional modules, A221's 91 named nodes and the warning test with pdb unavailable. In total 427 of 428 focused tests passed apart from the kept, validation and switches runs.

All binaries, private build caches and temporary test directories removed. Review files occupy about 231 MiB. No tracked difference against HEAD. No git state changes, network, debugger, core files, tracing, whole suite or corpus run.

## Decision against A221

1. **Met.** C-3-138 covers both observers. The new mixed decisions test the inner operand at its own position and the last operand at the consumer. The A221 mixed reductions, bits controls, direct reads and new decision and suspension rows support this. The worker's account and the pre-repair answers support case-first development. A single commit cannot independently establish edit order.
2. **Not fully met.** Every named A221 check passes, including the formerly correct true L2 path and the D-52/54 samples. The requirement to preserve the effective CPython position into an observable unpositioned class exit still fails when there is **no** position. The 68 rows predate part one. They exercise the very store this repair changes. The single-line witness still returns 12, and on the multiline paths the patch can pay for a different wrong line.
3. **Met for the requested cost checks.** All ten unaffected controls have identical text. The worker's table reconciles with the block and inclusive counts, including the three useful instructions on false. The broader exhaustion charge has a positive release-line witness. This result cannot justify paying for positive arm lines at the missing-location sites in item 2.

## What would lift the hold

Make the narrow change confined to the implicit class stores reached through a discarded choice with an unpositioned join. Add [one.py](reduced/one.py) and the break versus exhaustion reduction to the kept exits test first. Preserve None in its traceback observer. Keep the existing positive controls.

Use the pin's already compiled class bytecode, as the frontend does for layout-dependent breaks (pipeline/l1/frontend.py around 3325). Identify the terminal discard whose shared POP_TOP and following implicit STORE_NAME have no location, by the incoming operand spans. Mark just that exit in lowering. At the join after the discard, before the implicit stores, use the existing explicit no-line value −1 instead of inheriting or manufacturing a positive arm line. Avoid the now-dead arm writes there. Leave the opposite path, earlier truth and release operations and all positively located copies alone. In eval2 make the selected store actually have no host location on this edge, using a no-location entry for that instruction if necessary (precedent in pipeline/l1/coroutines.py:157). Zero already means inherit.

Recheck the nine reductions in one build, s0 and s1 in two builds, both case checks and the kept exits comparison. Require the 68 reference answers, no lost positive answers, unchanged D-52/54 reads and no generated change in the ten unaffected controls. This is a local class-tail check. No change to general finalizer semantics or another search round is needed.

hold
