# A230 closing verification of 6bb73ec6

Read CLAUDE.md and A223 before running probes. Offline review, no CI query. The two updated author decisions in the request govern D-68 and D-71. CPython 3.15.2, seed zero, no core files. Started with 122 GiB free. Private source and build directories here because pipeline/build.py derives its output directory from its own path. The wrappers use the original slot manager. Only content-keyed dependencies are reused for the cold test. Source copies were exported with git archive. The slot manager and virtual environment point back to the checkout. The other build and test outputs are private. Results below are local.

## Findings at a glance

* A223 point 2 passes. The previously declined 24 entries all ran. The three D-68 method entries differ as required. Host replay stops only when it needs the STRING fallback for those calls.
* A223 point 3 passes for the original controls and sweep. All 3,282 native lines equal eval2. Both differ from CPython on 33 rows, eval1 on 187. Every difference in that grid is accounted for. The stricter closing requirements are not all met.
* The kept test misses three required D-71 pairs. It also cannot distinguish original-closure replay from the altered comparison tree on its own. The warm run passed but took longer here.
* One unrelated C++ unit changes, C-2-08. Two unused compiler-created comparison cells disappear.
* The separate 300-entry round is incomplete on native. Six observed exits 70 on the pre-existing bound/default key collision left 18 complete comparisons. This is a limitation of my probe design as well as a documented P2+ limit.

## Resolution and replay

I compared staging/annotations.py lines 98–211, 255–380, 401–427 and 554–617 with l2/resolve.py 365–450 and Python/symtable.c 735–782, 805–932 and 1269–1297. For ordinary identifiers the visible class is the nearest one reached through consecutive type-parameter scopes. A function body cuts that link, a new class supplies its own. Definitions, target stores and deletes count for the whole class, including a declaration later than the annotation. A bare parenthesized name annotation does not bind. Nonlocals are subtracted even when assigned. The rewriter emits LOAD_GLOBAL for a class global. Otherwise it loads the class dictionary and falls back to globals for class-bound names before considering an outer binding, including a type parameter. A free name falls back to its cell. These choices agree with the corresponding class-entry tests in the resolver. The synthetic implicit cells have their own treatment in the resolver.

Every admitted evaluator still passes the ordered opcode/name test, exact free tuple and both synthetic execution comparisons. An unsupported tree or unmatched owner can be rejected earlier. The comparator for native compilation is **not always the bytecode of the unmodified source**. For a module with eager class targets, staging recompiles a private AST with a dead read of each such target at the end of its class. This creates a symbol without binding it, preventing the copy of low flags for an absent symbol in inline_comprehension between child analyses. All entries use this second compile for that module. The control tree is never executed. The table in build.py also checks the uniqueness of qualified name and first line against original code.

[Replay evidence](replay.log) shows 15 load mismatches in the unmodified grid on the host path, including methods 3080, 3116 and 3152. No native-path load mismatch. On the host, dryrun.py records the rejection and completes. In separate programs with format markers, VALUE and FORWARDREF each returned 20, STRING reached boot/sitecustomize.py's _key_of and _refuse at **run time** and exited 70 with the recorded mismatch as first stderr line. The alias and deferred examples use ordinary value access, never requesting that fallback. Both the reference and replay exit 0 with `0 ()` and `({'b': 0}, ())` respectively.

## New entries

[freshgen.py](freshgen.py) generates six programs, five classes of ten entries apiece per program. Label sijk identifies context i (function, nested class, class in a method of a class), binding j (assignment, def, class, import, loop, enclosing comprehension walrus, delete, global, nonlocal with assignment, late assignment), site k (ordinary method, class annotation, shadowing generic method, generic class bound/default, generic function bound/default, alias value, generic alias default/value). The second name flag captures a distinct enclosing value. CPython and lower both reject a walrus **inside** a class-body comprehension with the same SyntaxError. I used an enclosing comprehension walrus and also placed a class walrus around a comprehension result. A draft used a constraint tuple in a bound slot and called evaluate_bound on None. I corrected that generator before native runs. [Final input checks](freshgen.log) count 300 admitted entries. [Interpreter runs](freshlegs.log) include HEAD~1.

## Case checks

[Eval2](cases.log) passes 13/15 including C-3-137, which is already in the fifteen. C-3-70 exits 1 with first stderr line `Traceback (most recent call last):`. C-8-15 exits normally but differs on stdout. Both are the same failures recorded by A223.

## Selection audit

[select.py](select.py) independently maps the earlier failures and runs CPython on the selected sources. [Results](selection.log) and [mapping](coverage.json). There are 1,107 accepted, 183 refused, 332 selected in eight batches, plus two separate reductions. BELLA_SCOPE_FULL=1 returns exactly the accepted list. The original 60 logged labels plus the four cell observations are all in. Seven other old controls are in. The additional 261 are all 160 order, 41 staging, 40 layout and 20 implicit rows. The six old generator loops contribute 2, 50, 2, 13, 5 and 1 selections respectively, counting overlap. All 18 order witnesses and all 24 previously declined shapes have equivalents, 39 distinct labels after overlap. These are shape matches, not identical A223 source. Both reduced STRING programs are in scope_formats.txt. Deferred, shared, before, after, generator, directive, prior and subsequent class read, nested and mixed-lambda controls are present.

I also changed each reference line individually in memory and required _expected to reject it. It locks 39 pairs, comprising 27 D-68 class rows (18 before plus nine nested/deferred/both), nine D-68 capture rows and three D-71 explicit nonlocals. The **three D-71 free reads are missing**, even with the full switch. [guards.py](small/guards.py) uses the kept generator's free parent and logs the guard's type. For list, set and dict CPython gives `['cell', 3, 3, 3, 1, 0]` and both evaluators give `['UnboundLocalError', 1, 1, 0]`. [minima.log](minima.log) also records A223's unmodified guard.py.

## Staging gate

[staging-check](staging.log) through wmake exited 2, first stderr line `make: *** [Makefile:99: staging-check] Error 1`. All five determinism checks, both named refusals and both mechanisms on all three phase-1 targets passed. The closure reports 129 accepted and two handwritten functions without owners. Initial P1 result 373/381. My PYTHONDONTWRITEBYTECODE setting affected exactly the stdout of C-7-28 (sys flags) and C-7-128 (subprocess options). Both passed with the default flags on the same interpreter in a private environment ([28](fixed28.log), [128](fixed128.log)). This accounts for all 375 other cases across runs. No single green gate is claimed.

None of the six socket cases passed here. [Local checks](local.log) confirm EPERM on stream and datagram socket creation (C-7-123 addresses, 124 TCP, 126 sendmsg, 140 asyncio server), Unix bind (125 datagrams) and the socket pair operation (132 asyncio running loop). The gate summarizes failures without retaining individual exit lines. No network or permission escalation.

## A223 grid

[gen.py](gen.py) and [extend.py](extend.py) are unchanged copies. The generated rows match A223 byte for byte. Of 523 rejected inputs, zero differed in exception class or diagnostic. [sides.log](sides.log) covers 12 files and 3,282 lines each on CPython, eval1 and eval2 with status 0 and no stderr. The native harness [test_grid.py](test_grid.py) uses the same builder as wbuild inside wtest to build in parallel under a slot and delete each executable and its objects in a finally block. As in A223, untyped sweeps use BELLA_ORACLE=off and program -O0. Each original partition is kept with the 24 previously declined calls moved to the end of their respective files.

[Counts and IDs](compare.log) and [per-row evidence](differences.jsonl). Eval2 has 33 differences. Nine are D-68's captured target affecting a later free read. Eighteen are D-68's class-body clause, six each for list, set and dict. The three mixed-lambda cases keep the cell on both sides. The other fifteen differ on the outer cell as well. Six are D-71, including 1995, 1999 and 2003 without a directive. Eval1 has those 33 and 154 more, 187 distinct. Across 157 rows STRING raises ValueError, three overlapping D-68 class rows. Fourteen also show AttributeError in place of ForwardRef. I classified these as the existing evaluator annotation-format problem per the request. RL-1516 itself is worded in terms of STRING. All remaining fields agree with eval2. Row 2352 now has the expected `('t1', 'x', 'fault')`.

## Isolated STRING differences in the 300 entries

All 600 VALUE and FORWARDREF reads on each evaluator match. On STRING eval1 has 300 differences and eval2 has 210. [Every differing field](freshdiff.jsonl) is indexed by site, side, prior output and reduction. The reductions [ran on both revisions](minima.log). No new evaluator difference. The 90 ordinary annotation entries that previously printed lowered expressions on eval2 now pass. The PEP 695 evaluation helpers still show their internal calls on both evaluators. This is separate from the choice of namespace and occurs with a single name.

| Label suffix | Site and reduction | Eval1 STRING | Eval2 STRING |
|---|---|---|---|
| 0 | [parameter](small/site0.py) | ValueError | matches |
| 1 | [class variable](small/site1.py) | ValueError | matches |
| 2 | [generic parameter annotation](small/site2.py) | ValueError | matches |
| 3 | [class bound](small/site3.py) | `__bella_0__()` | same |
| 4 | [class default](small/site4.py) | `__bella_1__()` | same |
| 5 | [function bound](small/site5.py) | `__bella_0__()` | same |
| 6 | [function default](small/site6.py) | `__bella_1__()` | same |
| 7 | [alias value](small/site7.py) | `__bella_v__()` | same |
| 8 | [generic alias default](small/site8.py) | `__bella_0__()` | same |
| 9 | [generic alias value](small/site9.py) | `__bella_v__()` | same |

Each suffix occurs 30 times. A default alone has index 0 in a reduction. In the full program each class and function default follows a bound, so its index is 1.

## Sensitivity

[mutate.py](mutate.py) takes the 25 default-context production hunks from git diff HEAD~1 HEAD, restores one old hunk in a private copy, runs the relevant kept test in a fresh process, then restores HEAD in a finally block. The test data and assertions are the committed ones. I recorded first discrepancies and program statuses in the runner, disabling the optional build of a reduction for this Python-only check. [Log](mutations.log). These are targeted failures or survivals of the named check, separate from the timed default module. Line numbers below are the start of the new side of each diff hunk, including context.

| File | Hunk starts | Result |
|---|---|---|
| l1/eval1.py, l1/wf.py | 1419, 285 | scope_implicit fails, exit 1 and 70 respectively |
| l2/eval2.py | 44, 69, 158, 310, 482, 743, 1438 | scope_formats fails. 69 and 158 exit 1, the other five give wrong STRING lines |
| l2/eval2.py | 1340 | survives. Old inline factory parameter text is identical to interpolating _FACTORY_PARAMS |
| l2/resolve.py | 15 | survives batch 2. Iterator is used only in a postponed annotation |
| l2/resolve.py | 105 | batch 1 catches i1, x, z, y in place of i1, z, x, y |
| l2/resolve.py | 470, 513, 539 | batch 2 exits 1 on each inconsistent helper interface |
| staging/annotations.py | 78, 95, 257, 305, 346, 555 | test_staged_scopes raises on inconsistent constructor, attribute or replay signature |
| staging/annotations.py | 145, 273, 325, 568 | test_staged_scopes assertion fails |

Thus 23/25 literal reversions fail. An exception from an inconsistent interface is weaker evidence than a changed answer. I repeated meaningful edits without breaking interfaces. Restoring the fast-local ordering as a unit gives i1, y, x instead of i1, x, y ([log](logical2.log)). [Separate staging tests](logical.log) catch removal of parenthesized-target handling, definition names, nonlocal subtraction, class fallback and dead reads individually. Removing just replay=True from evaluators_for_source **survives**. The kept test only calls evaluators_for_text. [focus.py](focus.py) demonstrates the missing two-path assertion with one method ([result](focus.log)).

## A223 decisions 2 and 3

**Point 2 met for compiled programs.** All twelve native processes exited zero with empty stderr. [Grid result](grid.log) and [full comparison](compare.log). 3,282/3,282 exact native matches to eval2 by ID, 33 differences from CPython, every one in the two D-68 groups or D-71 above. Compiled [order.py](order.native) prints `1 ('x',)`, [deferred.py](deferred.native) prints `({'b': 1}, ('x',))`. The two reduced STRING cases pass the kept native reductions with `{'t': 'x'}` each. Eval2 agrees. Eval1 gets ValueError. The old 24 failures all have checked evaluators and completed calls. The following triples are VALUE, FORWARDREF, STRING. For the first 21 the entry captures only __classdict__ and falls back to globals. The last three capture x too and fall back to that cell.

| ID | Path | Reference | Eval1 | Eval2 | Native |
|---|---|---|---|---|---|
| 1086 | F.a / C.a / ann | `(32, 32, 'x')` | `(32, 32, 'ValueError')` | `(32, 32, 'x')` | `(32, 32, 'x')` |
| 1087 | F.a / C.a / gann | `(32, 32, 'x')` | `(32, 32, 'ValueError')` | `(32, 32, 'x')` | `(32, 32, 'x')` |
| 1094 | F.a / C.a / gshadow | `(32, 32, 'x')` | `(32, 32, 'ValueError')` | `(32, 32, 'x')` | `(32, 32, 'x')` |
| 1134 | F.a / C.del / ann | `(20, 20, 'x')` | `(20, 20, 'ValueError')` | `(20, 20, 'x')` | `(20, 20, 'x')` |
| 1135 | F.a / C.del / gann | `(20, 20, 'x')` | `(20, 20, 'ValueError')` | `(20, 20, 'x')` | `(20, 20, 'x')` |
| 1142 | F.a / C.del / gshadow | `(20, 20, 'x')` | `(20, 20, 'ValueError')` | `(20, 20, 'x')` | `(20, 20, 'x')` |
| 1270 | F.g / C.a / gshadow | `(32, 32, 'x')` | `(32, 32, 'ValueError')` | `(32, 32, 'x')` | `(32, 32, 'x')` |
| 1302 | F.g / C.del / gshadow | `(20, 20, 'x')` | `(20, 20, 'ValueError')` | `(20, 20, 'x')` | `(20, 20, 'x')` |
| 1374 | F.del / C.a / ann | `(32, 32, 'x')` | `(32, 32, 'ValueError')` | `(32, 32, 'x')` | `(32, 32, 'x')` |
| 1375 | F.del / C.a / gann | `(32, 32, 'x')` | `(32, 32, 'ValueError')` | `(32, 32, 'x')` | `(32, 32, 'x')` |
| 1382 | F.del / C.a / gshadow | `(32, 32, 'x')` | `(32, 32, 'ValueError')` | `(32, 32, 'x')` | `(32, 32, 'x')` |
| 1422 | F.del / C.del / ann | `(20, 20, 'x')` | `(20, 20, 'ValueError')` | `(20, 20, 'x')` | `(20, 20, 'x')` |
| 1423 | F.del / C.del / gann | `(20, 20, 'x')` | `(20, 20, 'ValueError')` | `(20, 20, 'x')` | `(20, 20, 'x')` |
| 1430 | F.del / C.del / gshadow | `(20, 20, 'x')` | `(20, 20, 'ValueError')` | `(20, 20, 'x')` | `(20, 20, 'x')` |
| 2164 | F.a / P.imp / gann | `('sys', 'sys', 'x')` | `('sys', 'sys', 'ValueError')` | `('sys', 'sys', 'x')` | `('sys', 'sys', 'x')` |
| 2245 | F.wal / C.wal / gann | `(32, 32, 'x')` | `(32, 32, 'ValueError')` | `(32, 32, 'x')` | `(32, 32, 'x')` |
| 2290 | F.cls / F.a / C.a / gann | `(33, 33, 'x')` | `(33, 33, 'ValueError')` | `(33, 33, 'x')` | `(33, 33, 'x')` |
| 2692 | F.none / C.del / gshadow | `(20, 20, 'x')` | `(20, 20, 'ValueError')` | `(20, 20, 'x')` | `(20, 20, 'x')` |
| 2758 | F.p / P.cls / gann | `('x', 'x', 'x')` | `('x', 'x', 'ValueError')` | `('x', 'x', 'x')` | `('x', 'x', 'x')` |
| 2919 | F.p / F.imp / C.a / ann | `(33, 33, 'x')` | `(33, 33, 'ValueError')` | `(33, 33, 'x')` | `(33, 33, 'x')` |
| 2991 | F.a / C.gd / F.del / F.nd / P.imp / gshadow | `('sys', 'sys', 'x')` | `('sys', 'sys', 'ValueError')` | `('sys', 'sys', 'x')` | `('sys', 'sys', 'x')` |
| 3080 | F.a / C.none / Q:before:ann | `(20, 20, 'x')` | `(31, 31, 'ValueError')` | `(31, 31, 'x')` | `(31, 31, 'x')` |
| 3116 | F.a / C.none / S:before:ann | `(20, 20, 'x')` | `(31, 31, 'ValueError')` | `(31, 31, 'x')` | `(31, 31, 'x')` |
| 3152 | F.a / C.none / D:before:ann | `(20, 20, 'x')` | `(31, 31, 'ValueError')` | `(31, 31, 'x')` | `(31, 31, 'x')` |

**Point 3 met for the original A223 controls and row threshold.** The 12 programs reached 3,282 four-way rows, including all 24 calls. The selection includes the requested ordered, mixed, generic, deletion and directive controls. The additional closing requirements have gaps identified separately here. A223 guard.py prints `cell`, `[2]`, `2` on CPython and `UnboundLocalError`, `1` on all Bella sides, including [native](guard.native).

## Generated C++

[emit.py](emit.py) captures the typed build immediately before object compilation. Both complete source trees used identical input filenames and paths. All six main examples match the committed bytes on both revisions. [Unit comparison](units.log) covers 570 example units and 6,903 occurrences for [forty cases](selected), first ten with classes and annotations, next ten with closures, last twenty other controls. No example changes. All entry units, drivers and dependencies match. C-3-137 is unchanged against e4f8549c.

**One unexpected main unit changes.** C-2-08_when_a_chains_operands_die.py shrinks from 386,444 to 386,038 bytes. [Diff](c208.diff), [hashes](changed.json), repeated three times per side ([before](re-old.log), [after](re-new.log)). At lines 271 and 313 a list comprehension has a chained comparison in the filter or item. Neither contains a Python walrus or a fast local first accessed in the inlined body. Both enclosing code objects keep the same public varnames. The frontend collects generated middle operands as outward bindings. The helper used to see synthetic nonlocals _cmp260 and _cmp269 on declaration. Skipping directives in resolve.py 108–112 and skipping comparison temporaries at the actual bind removes two unused cells, helper closure parameters and associated frame and reference operations. This is a scope finding under the unchanged-unit requirement, with no evidence of a wrong Python result. The change is consistent with expression_temporary's comment that a comparison operand is a temporary. [Isolated attribution](attrib.log) restores the old bytes both by reverting the one directive hunk and by retaining the old treatment only for synthetic comparison names.

## Native limit on the new round

**18 of 300 complete on all four sides.** I put a bound and a default on one parameter of each generic class and function. That choice exposed an existing compiled-key restriction and prevented full native coverage. All six programs linked. Each printed three complete triples equal to CPython, then exited 70 at its first generic class bound. I dropped each stopped program. No further native program in this round. The six stop IDs are s003, s053, s103, s153, s203 and s253. [Statuses and first stderr lines](tables.log) and [all 300 entry dispositions](tables.jsonl). Each first line says the build declined the entry point of the corresponding Study.T because another function shares its qualified name and first line. There is no complete triple for the stopped entry.

This is downstream of the load check. [tables.py](tables.py) reads the actual compiled entry rows written by the six builds. Of 300 checked evaluators, 180 receive a native entry and 120 (suffixes 3–6) are declined by the key check. Of the 276 unexecuted entries, 162 had a native entry and 114 were already declined. I count neither as a runtime comparison. [Smallest key example](small/key.py) and [reference and key check](key.log). CPython prints int, both evaluate functions have key (T, 2). The native table omits instruction positions by design. HEAD~1 already had this rule in build.py and test_entry_points.py::test_evaluate_functions_with_one_key_stop. See docs/staging.md 291–305. On HEAD~1 only 90 of these same 300 pass the upstream staging check, 54 also have unique keys. HEAD adds 126 usable entries, with the same key restriction. A previous load mismatch can therefore become a key refusal, without adding a new cause of refusal.

For a replacement run, separate the bound and default on different parameters, e.g. `class Inner[T: token, V = (token, flag)]: pass` and `def fun[T: token, V = token](): pass`. Read evaluate_default on parameter 1 instead of 0 for those two sites. This keeps the entry count, contexts and names under test. Check uniqueness before compiling. The small control in key.log confirms the distinct keys. No change to Bella's entry identity is requested.

## Compiled case results

[15/15 compiled cases passed](nativecases.log), including C-3-137. I used [A223's parametrized case runner](test_cases.py) under wtest, building with the default oracle before calling the conformance harness comparator, then deleting each program. Each C-..._native.log has its disk check and harness verdict. This excludes build-queue time from the test program's timeout. The native compiler here is local GCC 16.2.1, not the reference image.

## Default time

[Cold](cold) and [warm](warm) both passed 17/17 with g++ and 14 workers. The cold run had no scope program units or executables and reused content-keyed dependencies. Pytest removed binaries after tests. The warm run retained program objects through the measurement. [Wrapper wall times](times) from wtest were 30m15.903s and 2m15.775s including the shared slot queue. To separate most of that wait, [file times](timing.files) from pytest temporary root creation to final log write give approximately 174.8s cold and 64.1s warm. These intervals exclude startup before pytest creates the directory. Longest compiled call 164.99s and 45.72s respectively. On the warm run an evaluator batch took 55.09s. I could not reproduce a sub-40s warm run on this shared host.

## Filtered tests and cleanup

[125/125 passed](area.log) with `.venv/bin/python val/wtest.py pipeline/tests -k "staging or annotation or annotate or eval2"`. Both commands in [rest.sh](rest.sh) exited zero. I removed the private source trees, caches, object files and executables. The remaining scripts refer to the private roots new (6bb73ec6), old (e4f8549c) and temporary copies mut and logical. Tracked and index diffs are empty. No git operation changed the checkout.

## Decision

I would lift the hold with this focused follow-up, designed for a two-hour check with a build slot.

1. Add list, set and dict free-read guards as in [small/guards.py](small/guards.py), with no directive in the middle function. Include all three in the default compiled selection independently of the original 64. Assert both exact lines from the selection audit. Expect 1,110 accepted, 183 refused and 335 selected. Put [the two-path check](focus.py) in the kept staging tests so dropping the replay flag alone fails. Re-run the kept module and check the new pairs on all three Bella legs.
2. Keep the synthetic comparison-cell cleanup out of this scope repair. In _Collector.function, for an inlined helper also call s.see on each sorted f.nonlocals name satisfying expression_temporary(n, s.synthetic). Keep real walrus targets at the actual load/store. [attrib.py](attrib.py) checked that narrow variant against C-2-08. Require its old d828d900 digest prefix and recheck layout/list/walrus and the nested fast-local controls. This is for isolation of the change, not a claim that the old unused cells are required by Python.
3. Complete the missing native evidence in a replacement six-program check with the separate bound and default parameters above. Preflight the compiled table as well as evaluators_for_text. Require 50 usable entries per program and 300 completed triples. Keep the existing P2+ key refusal test unchanged. The original six stopped programs were not resumed.

The author-approved D-68 resolution and D-71 behavior need no semantic change. The existing evaluator STRING issues, the two known evaluator case failures, the sandbox limits and the two behavior-preserving hunk reversions are not independent reasons to hold this repair.

hold
