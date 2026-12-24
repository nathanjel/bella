# Bella control review at 64345eb7

## 1. Plans used by the emitter

First result from run.log — bootstrap.py passed with 87 code objects and memoryview.py with 181. CPython 3.15.2, PYTHONHASHSEED=0, BELLA_CHECK_LAYOUT=on, BELLA_JOBS=1, PYTHONPATH=., PYTHONDONTWRITEBYTECODE=1 and TMPDIR=$PWD/val/a117/tmp. Run from the repository root with .venv/bin/python val/a117/run.py. Six spawn workers call tools.emitted_text.emit with fresh oracle inputs, including the owned imports per program. The wrappers run the actual checks and retain inputs and plans together in their originating process. The phase files named trial, sweep, typed, boxed and own let the same workers run each driver in order.

trial.py takes one nontrivial edit per applicable kind per code object, following the earlier sweep convention. Each trial starts from the original and calls validation.control.check on the complete plan. Node counts are per occurrence. Counts of edits are per trial, so two descriptions can sometimes produce the same record. Implicit child paths are tested by assigning the sibling block at the original key when the blocks differ. A moved release or redirected counter is one transfer. For covers, substituting a neighbour from the other arm changes one position. Exchanging the two complete covers or their destinations is an identity operation on every valid pair (validation/control.py 171,175), recorded as zero actual changes. A different destination is tested on each side. Region tests use function code. Inverting a two-sign tuple reverses its order.

second session

Resumed at 64345eb7. No worker from the first session remained. The previous trial files stopped at 300/4356 and 900/3674, with no complete shard. Saved those partial logs under `first/`. I reran the lowering once with the same six spawn workers and kept the objects for all sweeps. All totals below exclude the interrupted run. The scheduled CI lookup could not reach GitHub and automatic approval rejected the retry with “approval request failed”.

The repeated trials also check the second operand mode, replacement of each release list by its sibling's, and removal of a positive exit look. Omit equal replacements, except for intentional equal-by-value changes of type. Count end tests separately from end jumps. For every original fusion I also compared its releases to the two operations rows, the hit run to the interior of the ordinary run, and the actual release helpers to the omitted views.

The census in `run.log` has 414 sources and 821 output keys. The 58 prelude inputs include the 57 runtime files and pipeline/staging/annotate_rt.py (6,218 code objects together). Six examples give 25. The 350 case inputs give 349 mains and 51 imported units (17,651 code objects together). All 464 emitted units passed wf2 and the original checks. C-3-14_comprehension_unpacking.py alone stopped before wf2, with Unsupported for PEP 798. There is no control plan for that input. This confirms 23,894 plans, counting imports in each importing context.

`census.py` reconciled the input names and counts per worker, checked every unit had a wf2 pass, and added the six completed files. It found 72,226 blocks, 11,754 fusions (9,297 order, 1,497 identity, 960 membership, including 31, 14 and 9 boxed consumers), 269 counts (198 local, 71 passed to children with 71 receives), 2,435 loops (1,991 increment looks, 2 looking break flags) and 2,621 direct exits (2,435 ends, 80 breaks, 48 continues and 58 returns). Also 17,861 separate tests (15,489 bool, 115 boxed and 2,257 end), 2,995 uses, 111 whole typed bodies, 29 typed regions and zero ordinary regions. All requested occurrence counts agree.

**696,537 edits made and rejected.** No acceptance to sample or reprint. Full counts at the end. There was no nontrivial hold permutation (178 empty, 2,257 singleton) or direct exit drop permutation in this corpus. The two-loop return below supplies the latter. The looking break flags include decisions for exits routed through a try. One code had a direct positive exit look to remove.

## 2. Constructed plans

Ran `.venv/bin/python val/a117/rules.py` in the same environment. See rules.log for source strings, edits and the rejecting stack lines. Each body is in `def f(a, b, c)`, views and typing off except where indicated. Started from checked production results. Each inconsistent plan in the following table was rejected as required. Numbers are lines of validation/control.py. These are separate from the corpus totals.

| Body or condition | Edit and deciding rule |
|---|---|
| `if a < b: return c` | Wrong code origin 330, wrong scope 237, missing child 234, integer flag 328, no entry look 331, ordinary index for test 261, extra live number 137. |
| Same comparison | The hit runs rows 4,5 dropping 2,1. Remove the first row and drop together 172. Send the miss to 5 instead of 4 at 175. Change operand mode 149, point at the wrong truth 154, omit the truth row 173, invert with real drops 174. |
| Same, BELLA_TRUTHS=off | Move the consumer one later 164, omit it 163. |
| `if a is b: return c` | Absent miss 328, empty expansion 171 even though the helper always decides. |
| `for i in a` with `try: b()` and `finally: c()` | Remove the turn or specify a body look, both 271. There is no separate location inside a try in the grammar. |
| `for i in ()` with conditional break, continue and else returning a | Break enters else or end skips it 294, continue drops the hold 293. |
| `for i in a` around `for j in b: return c` | Reverse the two exit drops 293. |
| Two loops over `range(a)` and `range(b)` | Other load 193, reversed drops and truncated miss 203, other loop 210, using the first words for both loops 349, reversed fields 198, disabled policy 184. Also duplicated the ForNext in the L2 input only. The code-wide count failed first at 210. |
| `return [i for i in range(a)]` | Parent sends other words 220, wrong child load 90, child's use reads other words 349, changed incoming parent 330, truncated receive 250, region enclosing the receive 315. |
| Typed identity test then list append in a range loop, exact body in rules.py | No splice 336, wrong entry 340, no continuation 342, miss one statement inside the fusion 346. Move the fragment boundary too and 315 still rejects the interior cut. The same test with an interior entry into two ordinary rows fails at 315. |

Accepted controls. Grouping those two ordinary rows and, separately, grouping the nested arm of `return a if b else c` gave identical C++ in checked emission (5,042 and 2,177 bytes). A region with one arm simply prints the same rows. Changing the child's **input** parent path along with its incoming record and use was accepted, as expected for a supplied premise. This is outside the single-plan trials. By reading, consistently renaming the incoming key still selects counter 0 at cpp.py 558 and 1087–88. A wrong path in just the parent or just the child was rejected.

On `pass`, BELLA_CHECK_LAYOUT=ON gave ValueError, on with a simulated RecursionError in the checker gave RuntimeError naming control, and off emitted. See pipeline/l4/joins.py 246–250 and cpp.py 548–557. By reading, pipeline/l4/control.py 338–349 registers the three prerequisites, CONTROL and tested status.

### Range limits

Ran the guards as plans only. Validation 44–70 derives start, exclusive stop and step from L2 arguments. Missing start is 0 and missing step is 1. An exact integer constant gives a singleton even outside the guard range. Another constant such as True gives the empty interval (1,0). A temporary gets [L,H] with L = −2^62 and H = 2^62−1. Even `n = 7` followed by `range(n)` gave ((0,0),(L,H),(1,1)), just like the parameter. No name propagation. Three parameters gave both signs. The two extreme triples (L,H,H) and (H,L,L) gave + and − respectively. Asserting + for (10,0,−1), or any direction for zero step or True, failed at 70.

The largest distance is H−L = 2^63−1. A descending last advance is at least L+1+L = −2^63+1 and an ascending one at most H−1+H = 2^63−3. A too-small length failed at 66 or 69 and raising the limit to 2^63 failed at 70. There is no overflowing last advance with valid hit arguments. For (0,2^63−1,3) and (0,−2^63,−3) an unchecked advance would reach 2^63+1 or −2^63−1. Both valid plans allow no hit and adding a direction failed at 70. Giving the one-parameter plan the overflowing positive bounds directly failed at 60. By reading, runtime/include/bella/runtime.hpp 1646–1678 implements the guard and final advance. Its contract is a premise.

## 3. Independence

Ran fields.py (AST import and attribute inventory, fields.log) and checked the uses by reading. The 52 rejections above include tests that change an input. They do not all stand for different production edits.

| validation/control.py 12–17 | Use |
|---|---|
| pipeline.l2.grammar as G | Atom, Code, Stmt, Temp, Let, Do, Load, Delete, Release, Compare, Truth, Call, CallInlined, CellOf, Line, Iter, Runtime, ForNext, If, IfEnd, Loop, Try, Return, EndLoop, Continue and Break are data or type aliases. Some are constructed for equality. |
| G.falls_through | Shared logic at control check 269 and planner 420. Recursive L2 grammar 559ff also calls leaves_by. The checker separately walks explicit continues and looking breaks at 29–41. That walk enters nested loop else, skips nested loop bodies and skips handler match lists, like the planner's exit policy. |
| pipeline.l2.wf | _mentions (118ff) counts occurrences, excluding child codes. _statement_lists (101–115) enumerates lists for hidden references. Shared with wf2. The planner uses its own _mentions (186–197), views.lists and _steps_once. |
| pipeline.l2.resolve.moved_on_use | Shared hidden-name policy at 297–306, used by check 85 and planner 228. |
| pipeline.l4.control as C | Inputs, Plan, Test, Fusion, Count, Words, Incoming, Receive, Use, Loop, Jump and Region are data. Block, Arm, Splice and Node are also reached through type hints. No planner function called. |
| pipeline.l4.layout and operations | Body and Path are tuple aliases. Arg is a row operand and H supplies TEST, TRUTH, MOVING, NEXT and INLINED identities. No selection logic. |
| pipeline.l3 and pipeline.backend | No direct import or call. Fragment data arrives via Inputs. |
| validation.joins | InvalidJoin and _exact (33–72) share recursive shape checking, using the planner's declared types. This validates the plan, without revalidating all Inputs. |

**Conditional facts.** The checker uses candidate positions and variants as witnesses. It checks a legal cover, not the planner's preferences. It need not select every eligible fusion or counter, and does not derive the planner's exclusions for whole typed bodies, top-level orders with splices or continuation adjacency (planner 357–358,379–387). It accepts a legal ordinary grouping. It checks the cuts supplied by joins. It does not choose fragments, prove label uniqueness again or reconcile an independently changed barrier set. Path and scope use layout. Test storage, views, reached steps and physical allocation come from layout. Operand modes and transfer cleanup come from operations. Environment, inlining, frame and identity policy come from cpp.py. Neither shared fallthrough nor moved-on-use has an independent derivation here.

Incoming is compared to the supplied parent record (330). The parent establishes guard origin and field order at 198, the child's words at 220–222 and the target at 226–227,349. The child checks the hidden name, triple at the supplied position, uses and occurrences (81–100,249–251,333–335,349). It does not search for an earlier unrelated loop or reconstruct the caller. The parent's choice of child object and actual propagation via cpp.py remain premises. The check of hidden references at 97–99 examines direct ref fields. It is not a general scan of every nested data field. Unreached lists have structural coverage but no reached join proof. A protected list starts a new direct-exit stack (307–312), leaving exits through its surrounding try to the printer.

### Release order

The checker does establish an ordered relation to **ordinary L2 occurrences**. Lines 142–170 reconstruct the comparison, its exact truth hook, intervening releases only and immediate death of the result. Lines 171–175 require the whole cover on both sides, the exact intervening positions and numbers on hit, and the complete ordinary expansion including the extra result release on miss. A hit never owns that boxed result. Lines 176–178 compare live sets, losing ordering there alone. The code at planner 393–404 computes very similar lists. The check reads L2 independently and does not simply compare the two recorded lists to each other.

The separate operations check 111–115,260–302 verifies each release helper and ordinary release suffix. In all 11,754 windows the hit run equalled the interior of the miss run. The two ordinary row suffixes agreed with the two recorded sequences. The 13,337 operand releases comprised 10,192 RESET and 3,145 OMIT. All 11,754 comparison result releases were RESET. 75 windows had no operand release. In 2,068 inverted windows every hit release was OMIT. For order and membership this allowed the printer to skip 1,716 no-op positions. Identity has no dynamic miss.

This is conditional evidence for the same ordered operand effects. There is no independent execution or comparison of physical owner traces on success, helper failure, re-entry or a thrown truth test. In particular cpp.py uses run, not Arm.drops, to select statements. A future alternative arm would need a separate check of actual owner events at each exit, including when a result never exists. Equality of live locations alone cannot supply that check.

## 4. Printer decisions

By reading pipeline/backend/cpp.py against validation/control.py. No control field read by the printer was unconstrained given the checked inputs. The following column on the right identifies decisions whose actual C++ implementation the control rules do not check.

| cpp.py | Plan reads and validation lines | Printer decisions |
|---|---|---|
| 242,352–384,515–558,580–581,648–665,710,786,964–969 | entry_look 331, splices and after 336–346, incoming words 198,221,330,334 | Unit look and inlining policy, parent-before-child visitation, declaration and first-parameter handling, whether a body is emitted, macro placement, generator resume looks, whole typed route, fallthrough return and marking. |
| 971–1009,1020–1049,1084–85 | blocks, owns, nodes, at and ordinary 230–258,306–321,348. Splice at, miss, after 336–346,315 | Select nonempty lists by layout identity. Declare bools and references, resolve pools and labels, order ends then entries then misses, choose declaration placement across gotos, handle a terminal continuation and expand ordinary runs. Whole typed entry goes through fragment 0. |
| 1050–59,1112–1149 | Test kind and value 113–137. Fusion kind, op, hit.writes, branch.at/value, inverted and both runs 139–179 | Choose direct bool, test or is_end, read actual operands and order operator from the row, spell helper templates and negation, allocate flag or slot, omit identity miss and inverted hit, append boxed test on miss and print child lists and braces. |
| 1060–69,1087–1110,1558–64,1625–31,402 | Count at, words, drops, miss, child and use 181–228. Receive miss and incoming.words 81–100,249–251,330–335. Use.words 281–285,349 | Allocate symbols, declare bool and three int64 words, assemble arguments from L2 and call range_here. Clear slots on hit, print miss rows, zero unused words on child miss, set the child's first record during printing, pass by value, guard load/delete and choose range_step versus ordinary next. Parameter types by ordinal and zeroing are printer rules. |
| 1070–83,1151–1193,1011–18 | Loop otherwise, turn, holds, looking_break 263–280. Jump kind, drops, run_else, look 286–304 | Choose automatic or persistent flags, initialisation, increment position, direct C++ exits, flag setting, cold-copy suppression, placement of the post-loop look before else, folded unwind versus catch and actual clears. |
| 1195–1212,1232–1306,1318–1445,669–957 | Return drops on direct edges 293. Other exits consume saved loop holds and flags | Operations index and actual resets, pending return versus direct transfer, frame marks, generator switch and exception rows, native try and catch selection, cleanup of named handlers, routing and redispatch through finally. These can bypass a planned direct jump when the exit belongs to the enclosing dispatcher. |

Evidence with no direct printer read includes Plan.path, Test.join, Fusion.modes and truth, both arm covers and drops, miss.writes, Count.load, hit, bounds, signs and limit, Incoming.iterator and load, and Use.iterator. A fused branch's kind is checked but implicit in that printer path. The lookup spelling `join` in the printer is also used for string assembly. Only the control records were counted here.

## 5. Leaving the parts of a try

Used an identical copy of val/prev-a113/finally_case.py so all products land here. Checked emission in observe.py shows `f` at ('body',1) has empty to_handlers and before_delete[0], with to_finally = ('_dec1','_dec0'). The exceptional copy clears both before Handling and finally (finally_case.preview.cpp 202–206). By reading, pipeline/l4/layout.py 207–208,255–263,630–640 takes hidden stores in the body before handler selection, in the whole protected part including match and else before finally, and per named user handler before deletion. Validation/layout.py 204–207,328–329,364–386,413 checks shape, reconstructs the entries and requires exact equality. The three consumers are cpp.py 1391–93,1349–51,1430–33. Cancelling a pending return has a separate path at 1363–69.

Ran generate.py. The original pipeline/tests/test_try_parts_hidden.py contributes (8×6−2+1)×4 = 188 combinations, each with six nonsuspending-program actions (including three generator actions) and three suspending actions, 1,692 runs by reading. Here matrix.py has 800 functions and **2,400 rows** in one file. Twenty statements cover function and class decorators, simultaneous base and keyword, one and three managers, class/mapping/sequence subjects, chain, augmented target and index, for and comprehension iterators, argument list, formatted parts, star and double-star calls, multiple deletion, assertion message and positional and keyword-only lambda defaults. They cross ten sites (else, handler, matching, rebound as, nested handler try, raising finally, pending return from else, handler break and continue, and tried body) with finally, outer handler, loop with else and outer with. Matching uses a live operand in the actual type expression and a helper for the statement. A return stays pending while its inner finally runs. Each row requests an early failure at trip(), late failure after the statement, or no injected failure. An unconditional assert or explicit raise can still terminate the last two. Managers log exit separately from destruction. The sweep targets ordinary functions, without the older suspension variations.

Ran CPython 3.15.2 with -P -s and PYTHONHASHSEED=0. Eval2 matched the earlier example exactly. For matrix.py the initial eval2 invocation failed before output. supported.py compiled the three-manager bodies separately under eval2, then blanked only the unsupported definitions and calls, preserving line numbers. CPython on subset.py matched the corresponding projection byte for byte. Eval2 completed all 2,337 supported rows. compare.py checked each label and timing before comparing output. **2,217 matched and 120 differed**, all 40 base/keyword combinations in all three modes. See supported.log, eval2.log, subset.eval2.diff and observe.log.

### Eval2 keeps the class keyword through the handler

Small input in class_kw.py. Define D with a finaliser printing drop. Inside try define `class C(key=D())` whose body raises ValueError. Print caught in the handler and done afterwards. CPython prints drop, caught, done. Eval2 prints caught, drop, done. The matrix early example r_bases_else_finally prints `raise -kw -base finally caller done` on CPython and `raise finally caller -base -kw done` on eval2.

The original plan was accepted. This class argument belongs to a call, outside the NativeTry hidden-store lists. The frontend at pipeline/l1/frontend.py 2836–2841 emits a load_build_class call. Pipeline/l2/eval2.py 1210–1213,1269–84 runs runtime/prelude/build_class.py 123–149, with kwds still live over body(ns). The frame removal at eval2.py 69,328–358 recognises evaluator files and the match prelude. Instrumenting strip in observe.py confirmed the retained build_class frame still contained key of type D. Rule for eval2 — release the class builder's private references on failure before the enclosing handler or finally can observe them.

### Eval2 reverses base and keyword destruction on a successful class call

In order.py the base returns () from __mro_entries__, the metaclass accepts the namespace and returns None, and the base and keyword have distinct finalisers. CPython prints key, base. Eval2 prints base, key. No try required. The plan was accepted. The successful prelude call at build_class.py 129–152,168 keeps orig_bases and kwds in separate locals and stores __orig_bases__ in the namespace. Eval2 emits a host function and call (eval2.py 557–566,570–637). By reading there is no explicit ordering of these final drops on normal return. Rule — preserve the release order of class call operands even when the metaclass retains neither.

### Eval2 expands an accepted function past the host nesting limit

depth.py only defines f(m). In a one-element for loop raise ValueError, handle it and enter `with m, m, m` to print the item. CPython accepts the file with no output. Checked C++ emission accepts. Eval2 exits 1 with SyntaxError “too many statically nested blocks” on the with, even though f is never called. Eval2.py 610–626,815–846,881–943 emits extra function, loop and region protection. The host rejects the translated tree at 1060. This excluded 21 functions (63 runs). Rule — an evaluator's generated cleanup should not consume the source program's available block depth. If the evaluator cannot represent a valid row, distinguish that limit from a syntax error in the original.

### Native comparisons

Used BELLA_ORACLE=off and BELLA_CHECK_LAYOUT=on. The native.py wrapper calls val/wbuild.py and obtains the usual slot. Build and staging output are redirected under val/a117/tmp, with existing keyed cache files available as links. Local g++ reports GCC 16.2.1 20261029 (Red Hat), outside the reference image. Ran the resulting binaries with PYTHONHASHSEED=0.

**The earlier example is fixed here.** finally_case-checked, CPython and eval2 each printed `drop`, `finally`, `caught` on separate lines, 20 identical bytes. Compared the source to val/prev-a113/finally_case.py and the kept C++ to the checked preview with cmp. Both pairs agree.

The separate reduced.py build combines class_kw.py, order.py and the uncalled definition from depth.py. It accepted all three and printed drop, caught, done, key, base, identical to CPython. Thus the two small class differences above are specific to eval2 in this comparison. See reduced-checked.cpp 116,160. The native calls transfer the arguments with invoke_kw_moving. By reading, runtime/include/bella/runtime.hpp 2045–2049,2073–2077 drops remaining transferred arguments in reverse position order, then the callable.

**All 2,400 compiled matrix rows agreed with CPython** including the 63 that exceeded eval2's translation limit. Exactly 181,971 bytes, no stderr, exit 0. See native.log, matrix.native.diff (empty), matrix-checked.cpp 13723ff (decorators before clearing e) and 26073ff (base and keyword). Three native builds used in total, one for the entire matrix.

## 6. Earlier sweeps

Kept the workers and their checked objects from point 1. The drivers preserve the earlier per-kind choices. The new C-2-10 case goes into added/ and the operation trials on owned imports into imports/. For direct comparison the old layout population excludes imports, and the operations total combines mains, annotation helper and imports. Joins tests use whole units with fragments.

### A copied handler can still share its match statements

Ran owners.py. In `try: pass` followed by `except E: pass`, append dataclasses.replace(h) to the handlers tuple. wf2 accepted the new handler with the same match tuple and statement objects. Checked emission then rejected the second match with InvalidLayout, “declaration hides enclosing slot”. The handler identity set at pipeline/l2/wf.py 755–761 catches reusing h itself but does not check the copied handler's children. See validation/layout.py 399–411. The earlier review identifies this separately and the fixes report assigns it to a general occurrence rule. It remains open at wf2 on this commit. Rule — every indexed statement and nonempty statement list must have one source position per code object. Equal clauses lowered independently should remain legal.

The other 16 of 17 inconsistent inputs in owners.py were rejected by wf2 itself (owners.log). These include repeated, past-end, negative, too-wide, boolean and starred moves, boolean temporary number, both method directions, repeated hold and early release, reversed unpack targets, both boolean star cases, identical handler instance and populated bare match. See wf.py 58–70,118–125,725–767. The separate mask controls accepted position 63 and rejected 64. No original input produced this failure.

Layout matched the earlier 23,714 codes and all 48 per-kind counts. 389,940 of 389,940 rejected. The additional 68 codes gave 1,145 more rejections. Separately, dead.py changed EndLoop to Break in `while True: break` with `else: a+b`, leaving no predecessor for else. The slot swap and alias both now failed with “unreached definition numbering” (dead.log). Validation/layout.py 442–445 requires identity numbering throughout the code when a definition is unreached.

Joins matched all 47 earlier change counts, 4,457 of 4,457 rejected on 135 entries across 33 case mains and two examples (109 whole bodies and 29 regions). This includes all 276 formerly accepted pool permutations (120 first pairs, 57 @g, 13 @k and 86 @s). Two additional whole bodies gave 46 more rejections.

Operations matched all 45 earlier counts. The original 23,826 codes gave 729,378 rows and 546,825 of 546,825 changes rejected. Of these, 543,703 were the original main and runtime trials, 544 the annotation helper and 2,578 the 112 imported codes. The new 68 codes gave 1,419 rows and 1,422 more rejections. All six workers exited successfully. See verified.log and the individual .totals files for the comparison with the old tables.

### Reproducing the runs

From the repository root, source val/a117/env.sh and use .venv/bin/python for each driver. run.py reads the five phase files named in section 1. They now all exist, so a rerun proceeds through all five without pausing. census.py checks the lowerings and summary.py accepts trial, counts, typed, boxed and the last three with an added- prefix. verify_results.py checks the logs and saved tables. The independent small runs use rules.py, fields.py, generate.py, supported.py, observe.py and owners.py. For each native source use `BELLA_ORACLE=off .venv/bin/python val/a117/native.py checked val/a117/NAME.py`. The three source stems were finally_case, matrix and reduced. Use `.venv/bin/python -P -s` for reference runs and `.venv/bin/python pipeline/l2/run.py` for eval2. compare.py takes pairs of output stems and legs, for example `matrix native subset eval2`.

## Change tables

Each row counts trials. Equivalent and changed refer to the emitted text of accepted plans. Controls with valid groupings, experiments with changed premises, the synthetic dead example and the L2 inputs in owners.py are reported above separately. The control table already includes the new case. Other tables split out that case to keep the earlier populations comparable. In the control table, “mode” is the first comparison operand, “turn” names the original setting, “one” shifts by one statement, and “window” moves to an interior position.

| Population | Made | Rejected | Accepted | Equivalent text | Changed text |
|---|---:|---:|---:|---:|---:|
| Control | 696537 | 696537 | 0 | 0 | 0 |
| Layout including C-2-10 | 391085 | 391085 | 0 | 0 | 0 |
| Joins including C-2-10 | 4503 | 4503 | 0 | 0 | 0 |
| Operations including C-2-10 | 548247 | 548247 | 0 | 0 | 0 |
| **Total** | 1640372 | 1640372 | 0 | 0 | 0 |

### Control

| Change | Made | Rejected | Accepted | Equivalent text | Changed text |
|---|---:|---:|---:|---:|---:|
| arm destinations exchanged | 0 | 0 | 0 | 0 | 0 |
| block owns | 23894 | 23894 | 0 | 0 | 0 |
| block path | 23894 | 23894 | 0 | 0 | 0 |
| branch added | 8128 | 8128 | 0 | 0 | 0 |
| branch removed | 39 | 39 | 0 | 0 | 0 |
| break else | 66 | 66 | 0 | 0 | 0 |
| break kind | 66 | 66 | 0 | 0 | 0 |
| child iterator | 54 | 54 | 0 | 0 | 0 |
| child words | 54 | 54 | 0 | 0 | 0 |
| code path | 23894 | 23894 | 0 | 0 | 0 |
| continue else | 34 | 34 | 0 | 0 | 0 |
| continue kind | 34 | 34 | 0 | 0 | 0 |
| count call other | 18 | 18 | 0 | 0 | 0 |
| count call shifted | 210 | 210 | 0 | 0 | 0 |
| count limit | 210 | 210 | 0 | 0 | 0 |
| count load other | 18 | 18 | 0 | 0 | 0 |
| count load shifted | 210 | 210 | 0 | 0 | 0 |
| count longer | 210 | 210 | 0 | 0 | 0 |
| count loop other | 14 | 14 | 0 | 0 | 0 |
| count miss | 210 | 210 | 0 | 0 | 0 |
| count shorter | 210 | 210 | 0 | 0 | 0 |
| count use shifted | 210 | 210 | 0 | 0 | 0 |
| empty region | 14007 | 14007 | 0 | 0 | 0 |
| end else | 1788 | 1788 | 0 | 0 | 0 |
| end kind | 1788 | 1788 | 0 | 0 | 0 |
| entry look | 23894 | 23894 | 0 | 0 | 0 |
| exhaustion | 1788 | 1788 | 0 | 0 | 0 |
| exit fewer | 1691 | 1691 | 0 | 0 | 0 |
| exit look | 1788 | 1788 | 0 | 0 | 0 |
| exit more | 1788 | 1788 | 0 | 0 | 0 |
| exit reorder | 0 | 0 | 0 | 0 | 0 |
| extra key | 23894 | 23894 | 0 | 0 | 0 |
| gap region | 13212 | 13212 | 0 | 0 | 0 |
| guard order | 210 | 210 | 0 | 0 | 0 |
| guard origin | 210 | 210 | 0 | 0 | 0 |
| handover reorder | 148 | 148 | 0 | 0 | 0 |
| hit cover exchange | 8167 | 8167 | 0 | 0 | 0 |
| hit cover minus | 8167 | 8167 | 0 | 0 | 0 |
| hit cover plus | 8167 | 8167 | 0 | 0 | 0 |
| hit drop to other | 8167 | 8167 | 0 | 0 | 0 |
| hit drops exchange | 8167 | 8167 | 0 | 0 | 0 |
| hit drops minus | 8167 | 8167 | 0 | 0 | 0 |
| hit drops reorder | 785 | 785 | 0 | 0 | 0 |
| hit drops repeat | 8167 | 8167 | 0 | 0 | 0 |
| hit run minus | 8167 | 8167 | 0 | 0 | 0 |
| hit run reorder | 785 | 785 | 0 | 0 | 0 |
| hit run repeat | 8167 | 8167 | 0 | 0 | 0 |
| hit write another | 8167 | 8167 | 0 | 0 | 0 |
| hit write flag or slot | 8167 | 8167 | 0 | 0 | 0 |
| hold double | 1691 | 1691 | 0 | 0 | 0 |
| hold drop | 1691 | 1691 | 0 | 0 | 0 |
| hold reorder | 0 | 0 | 0 | 0 | 0 |
| identity to membership | 794 | 794 | 0 | 0 | 0 |
| identity to order | 794 | 794 | 0 | 0 | 0 |
| incoming child | 71 | 71 | 0 | 0 | 0 |
| incoming load | 71 | 71 | 0 | 0 | 0 |
| incoming parent | 71 | 71 | 0 | 0 | 0 |
| incoming signature | 71 | 71 | 0 | 0 | 0 |
| integer as bool | 23894 | 23894 | 0 | 0 | 0 |
| inverted | 8167 | 8167 | 0 | 0 | 0 |
| join larger | 10127 | 10127 | 0 | 0 | 0 |
| join smaller | 2588 | 2588 | 0 | 0 | 0 |
| list for tuple | 23894 | 23894 | 0 | 0 | 0 |
| looking break | 1788 | 1788 | 0 | 0 | 0 |
| looking exit removed | 1 | 1 | 0 | 0 | 0 |
| membership to identity | 367 | 367 | 0 | 0 | 0 |
| membership to order | 367 | 367 | 0 | 0 | 0 |
| miss cover exchange | 8167 | 8167 | 0 | 0 | 0 |
| miss cover minus | 8167 | 8167 | 0 | 0 | 0 |
| miss cover plus | 8167 | 8167 | 0 | 0 | 0 |
| miss drop to other | 8167 | 8167 | 0 | 0 | 0 |
| miss drops exchange | 8167 | 8167 | 0 | 0 | 0 |
| miss drops minus | 8167 | 8167 | 0 | 0 | 0 |
| miss drops reorder | 8167 | 8167 | 0 | 0 | 0 |
| miss drops repeat | 8167 | 8167 | 0 | 0 | 0 |
| miss run minus | 8167 | 8167 | 0 | 0 | 0 |
| miss run reorder | 8167 | 8167 | 0 | 0 | 0 |
| miss run repeat | 8167 | 8167 | 0 | 0 | 0 |
| miss write another | 8167 | 8167 | 0 | 0 | 0 |
| miss write flag or slot | 8167 | 8167 | 0 | 0 | 0 |
| missing key | 23894 | 23894 | 0 | 0 | 0 |
| mode | 8167 | 8167 | 0 | 0 | 0 |
| negated operator | 8167 | 8167 | 0 | 0 | 0 |
| node adjacent | 23890 | 23890 | 0 | 0 | 0 |
| node double | 23894 | 23894 | 0 | 0 | 0 |
| node drop | 23894 | 23894 | 0 | 0 | 0 |
| order to identity | 7570 | 7570 | 0 | 0 | 0 |
| order to membership | 7570 | 7570 | 0 | 0 | 0 |
| ordinary index | 23890 | 23890 | 0 | 0 | 0 |
| other ForNext | 57 | 57 | 0 | 0 | 0 |
| other child block | 10480 | 10480 | 0 | 0 | 0 |
| other comparison | 7570 | 7570 | 0 | 0 | 0 |
| other holds | 276 | 276 | 0 | 0 | 0 |
| receive removed | 71 | 71 | 0 | 0 | 0 |
| return else | 48 | 48 | 0 | 0 | 0 |
| return exits | 34 | 34 | 0 | 0 | 0 |
| return kind | 48 | 48 | 0 | 0 | 0 |
| second ForNext | 57 | 57 | 0 | 0 | 0 |
| second mode | 8167 | 8167 | 0 | 0 | 0 |
| splice after one | 26 | 26 | 0 | 0 | 0 |
| splice after window | 3 | 3 | 0 | 0 | 0 |
| splice entry one | 137 | 137 | 0 | 0 | 0 |
| splice entry window | 3 | 3 | 0 | 0 | 0 |
| splice miss one | 88 | 88 | 0 | 0 | 0 |
| splice miss window | 3 | 3 | 0 | 0 | 0 |
| start bound | 210 | 210 | 0 | 0 | 0 |
| step bound | 210 | 210 | 0 | 0 | 0 |
| step signs | 210 | 210 | 0 | 0 | 0 |
| stop bound | 210 | 210 | 0 | 0 | 0 |
| str subclass | 23894 | 23894 | 0 | 0 | 0 |
| test bool mode | 8909 | 8909 | 0 | 0 | 0 |
| test bool to end | 8909 | 8909 | 0 | 0 | 0 |
| test boxed mode | 105 | 105 | 0 | 0 | 0 |
| test end mode | 1691 | 1691 | 0 | 0 | 0 |
| test number | 10138 | 10138 | 0 | 0 | 0 |
| test region | 9520 | 9520 | 0 | 0 | 0 |
| truth position | 8167 | 8167 | 0 | 0 | 0 |
| turn increment | 1456 | 1456 | 0 | 0 | 0 |
| turn none | 342 | 342 | 0 | 0 | 0 |
| use iterator | 1947 | 1947 | 0 | 0 | 0 |
| use other iterator | 353 | 353 | 0 | 0 | 0 |
| use removed | 276 | 276 | 0 | 0 | 0 |
| use twice | 78 | 78 | 0 | 0 | 0 |
| whole covers exchanged | 0 | 0 | 0 | 0 | 0 |
| **Total** | 696537 | 696537 | 0 | 0 | 0 |

### Earlier layout

| Change | Made | Rejected | Accepted | Equivalent text | Changed text |
|---|---:|---:|---:|---:|---:|
| augdown | 4 | 4 | 0 | 0 | 0 |
| augup | 88 | 88 | 0 | 0 | 0 |
| barrier | 88 | 88 | 0 | 0 | 0 |
| bools duplicate | 8859 | 8859 | 0 | 0 | 0 |
| bools remove | 8859 | 8859 | 0 | 0 | 0 |
| bound add | 18642 | 18642 | 0 | 0 | 0 |
| bound remove | 13804 | 13804 | 0 | 0 | 0 |
| chaindown | 39 | 39 | 0 | 0 | 0 |
| chainup | 103 | 103 | 0 | 0 | 0 |
| clear shorten | 402 | 402 | 0 | 0 | 0 |
| drop adjacent | 18340 | 18340 | 0 | 0 | 0 |
| drop duplicate | 21008 | 21008 | 0 | 0 | 0 |
| drop remove | 21008 | 21008 | 0 | 0 | 0 |
| escape shorten | 402 | 402 | 0 | 0 | 0 |
| finals shorten | 23 | 23 | 0 | 0 | 0 |
| gen omit | 402 | 402 | 0 | 0 | 0 |
| gen swap | 393 | 393 | 0 | 0 | 0 |
| handlers shorten | 35 | 35 | 0 | 0 | 0 |
| hidden move | 7572 | 7572 | 0 | 0 | 0 |
| hidden remove | 8158 | 8158 | 0 | 0 | 0 |
| holds add | 142 | 142 | 0 | 0 | 0 |
| holds remove | 1687 | 1687 | 0 | 0 | 0 |
| inner | 559 | 559 | 0 | 0 | 0 |
| live alias | 20967 | 20967 | 0 | 0 | 0 |
| loop add | 1758 | 1758 | 0 | 0 | 0 |
| loop remove | 52 | 52 | 0 | 0 | 0 |
| method | 3990 | 3990 | 0 | 0 | 0 |
| moved add | 8183 | 8183 | 0 | 0 | 0 |
| moved remove | 12735 | 12735 | 0 | 0 | 0 |
| nonpersistent | 402 | 402 | 0 | 0 | 0 |
| outer | 768 | 768 | 0 | 0 | 0 |
| pending | 53 | 53 | 0 | 0 | 0 |
| pending move | 4 | 4 | 0 | 0 | 0 |
| pending omit | 6 | 6 | 0 | 0 | 0 |
| refs duplicate | 22406 | 22406 | 0 | 0 | 0 |
| refs remove | 22406 | 22406 | 0 | 0 | 0 |
| scope hidden | 7882 | 7882 | 0 | 0 | 0 |
| separate swap | 14109 | 14109 | 0 | 0 | 0 |
| step before | 23714 | 23714 | 0 | 0 | 0 |
| step handed | 23714 | 23714 | 0 | 0 | 0 |
| step handover | 23714 | 23714 | 0 | 0 | 0 |
| step success | 23714 | 23714 | 0 | 0 | 0 |
| step unwind | 23714 | 23714 | 0 | 0 | 0 |
| swap | 21006 | 21006 | 0 | 0 | 0 |
| unpack | 699 | 699 | 0 | 0 | 0 |
| view cut | 3140 | 3140 | 0 | 0 | 0 |
| view store | 97 | 97 | 0 | 0 | 0 |
| view suspend | 90 | 90 | 0 | 0 | 0 |
| **Total** | 389940 | 389940 | 0 | 0 | 0 |

### Earlier joins

| Change | Made | Rejected | Accepted | Equivalent text | Changed text |
|---|---:|---:|---:|---:|---:|
| L3 adjacent | 137 | 137 | 0 | 0 | 0 |
| L3 drop | 138 | 138 | 0 | 0 | 0 |
| L3 duplicate | 138 | 138 | 0 | 0 | 0 |
| L3 repeat guard parameter | 60 | 60 | 0 | 0 | 0 |
| bool for int | 111 | 111 | 0 | 0 | 0 |
| bound add | 138 | 138 | 0 | 0 | 0 |
| bound remove | 126 | 126 | 0 | 0 | 0 |
| boundary +1 | 138 | 138 | 0 | 0 | 0 |
| boundary -1 | 63 | 63 | 0 | 0 | 0 |
| certificate other range | 56 | 56 | 0 | 0 | 0 |
| cleanup extend | 138 | 138 | 0 | 0 | 0 |
| cleanup order | 105 | 105 | 0 | 0 | 0 |
| cleanup shorten | 106 | 106 | 0 | 0 | 0 |
| edge different arity | 50 | 50 | 0 | 0 | 0 |
| edge method other class | 5 | 5 | 0 | 0 | 0 |
| edge same arity | 26 | 26 | 0 | 0 | 0 |
| entry arity | 135 | 135 | 0 | 0 | 0 |
| entry binding | 135 | 135 | 0 | 0 | 0 |
| entry frame mark | 135 | 135 | 0 | 0 | 0 |
| entry list | 135 | 135 | 0 | 0 | 0 |
| entry order | 76 | 76 | 0 | 0 | 0 |
| entry path | 135 | 135 | 0 | 0 | 0 |
| entry string | 135 | 135 | 0 | 0 | 0 |
| entry symbol | 135 | 135 | 0 | 0 | 0 |
| entry wrapper | 135 | 135 | 0 | 0 | 0 |
| guard duplicate | 116 | 116 | 0 | 0 | 0 |
| guard path call | 80 | 80 | 0 | 0 | 0 |
| guard path entry | 60 | 60 | 0 | 0 | 0 |
| guard path method | 52 | 52 | 0 | 0 | 0 |
| guard path range | 63 | 63 | 0 | 0 | 0 |
| guard remove | 116 | 116 | 0 | 0 | 0 |
| guard repeat parameter | 60 | 60 | 0 | 0 | 0 |
| int literal as bool | 102 | 102 | 0 | 0 | 0 |
| live add | 138 | 138 | 0 | 0 | 0 |
| live remove | 63 | 63 | 0 | 0 | 0 |
| miss index | 91 | 91 | 0 | 0 | 0 |
| miss jump | 91 | 91 | 0 | 0 | 0 |
| pool @g | 57 | 57 | 0 | 0 | 0 |
| pool @k | 13 | 13 | 0 | 0 | 0 |
| pool @s | 86 | 86 | 0 | 0 | 0 |
| pool duplicate | 137 | 137 | 0 | 0 | 0 |
| pool first pair | 120 | 120 | 0 | 0 | 0 |
| proof duplicate | 63 | 63 | 0 | 0 | 0 |
| range load twice | 63 | 63 | 0 | 0 | 0 |
| read before initialisation | 137 | 137 | 0 | 0 | 0 |
| region jump | 29 | 29 | 0 | 0 | 0 |
| region label | 29 | 29 | 0 | 0 | 0 |
| **Total** | 4457 | 4457 | 0 | 0 | 0 |

### Earlier operations

| Change | Made | Rejected | Accepted | Equivalent text | Changed text |
|---|---:|---:|---:|---:|---:|
| attribute to method | 5884 | 5884 | 0 | 0 | 0 |
| callable | 12791 | 12791 | 0 | 0 | 0 |
| cleanup reverse | 10068 | 10068 | 0 | 0 | 0 |
| constant 1 -> 1.0 | 3428 | 3428 | 0 | 0 | 0 |
| constant 1 -> True | 3428 | 3428 | 0 | 0 | 0 |
| constant 1.0 -> 1 | 94 | 94 | 0 | 0 | 0 |
| constant True -> 1 | 679 | 679 | 0 | 0 | 0 |
| constant a subclass | 953 | 953 | 0 | 0 | 0 |
| constant equal distinct str | 13383 | 13383 | 0 | 0 | 0 |
| constant operand for slot | 19347 | 19347 | 0 | 0 | 0 |
| constant signed zero | 95 | 95 | 0 | 0 | 0 |
| constant str subclass | 15148 | 15148 | 0 | 0 | 0 |
| constant to slot | 17748 | 17748 | 0 | 0 | 0 |
| destination | 22863 | 22863 | 0 | 0 | 0 |
| fresh equal Const | 19019 | 19019 | 0 | 0 | 0 |
| group operands exchanged | 9846 | 9846 | 0 | 0 | 0 |
| hand to read | 12789 | 12789 | 0 | 0 | 0 |
| helper same signature | 23822 | 23822 | 0 | 0 | 0 |
| in-place to plain | 329 | 329 | 0 | 0 | 0 |
| line inherited | 23153 | 23153 | 0 | 0 | 0 |
| line write | 23822 | 23822 | 0 | 0 | 0 |
| mask add | 12791 | 12791 | 0 | 0 | 0 |
| mask remove | 10115 | 10115 | 0 | 0 | 0 |
| mask shift | 10115 | 10115 | 0 | 0 | 0 |
| method to attribute | 3997 | 3997 | 0 | 0 | 0 |
| move to read | 12349 | 12349 | 0 | 0 | 0 |
| operands exchanged | 11989 | 11989 | 0 | 0 | 0 |
| operator | 10041 | 10041 | 0 | 0 | 0 |
| ordinary to state | 8513 | 8513 | 0 | 0 | 0 |
| plain to in-place | 2510 | 2510 | 0 | 0 | 0 |
| pool order | 13717 | 13717 | 0 | 0 | 0 |
| read to hand | 17071 | 17071 | 0 | 0 | 0 |
| read to move | 17071 | 17071 | 0 | 0 | 0 |
| release adjacent | 10575 | 10575 | 0 | 0 | 0 |
| release remove | 18578 | 18578 | 0 | 0 | 0 |
| release repeat | 18578 | 18578 | 0 | 0 | 0 |
| row added | 23826 | 23826 | 0 | 0 | 0 |
| row dropped | 23822 | 23822 | 0 | 0 | 0 |
| rows exchanged | 23173 | 23173 | 0 | 0 | 0 |
| share to view | 2663 | 2663 | 0 | 0 | 0 |
| site | 8944 | 8944 | 0 | 0 | 0 |
| slot to constant | 19344 | 19344 | 0 | 0 | 0 |
| state to ordinary | 710 | 710 | 0 | 0 | 0 |
| statement index | 23822 | 23822 | 0 | 0 | 0 |
| view to share | 3822 | 3822 | 0 | 0 | 0 |
| **Total** | 546825 | 546825 | 0 | 0 | 0 |

### C-2-10 layout

| Change | Made | Rejected | Accepted | Equivalent text | Changed text |
|---|---:|---:|---:|---:|---:|
| augup | 1 | 1 | 0 | 0 | 0 |
| bools duplicate | 34 | 34 | 0 | 0 | 0 |
| bools remove | 34 | 34 | 0 | 0 | 0 |
| bound add | 38 | 38 | 0 | 0 | 0 |
| bound remove | 49 | 49 | 0 | 0 | 0 |
| clear shorten | 1 | 1 | 0 | 0 | 0 |
| drop adjacent | 48 | 48 | 0 | 0 | 0 |
| drop duplicate | 54 | 54 | 0 | 0 | 0 |
| drop remove | 54 | 54 | 0 | 0 | 0 |
| escape shorten | 1 | 1 | 0 | 0 | 0 |
| finals shorten | 1 | 1 | 0 | 0 | 0 |
| gen omit | 1 | 1 | 0 | 0 | 0 |
| gen swap | 1 | 1 | 0 | 0 | 0 |
| handlers shorten | 1 | 1 | 0 | 0 | 0 |
| hidden move | 40 | 40 | 0 | 0 | 0 |
| hidden remove | 44 | 44 | 0 | 0 | 0 |
| holds remove | 2 | 2 | 0 | 0 | 0 |
| inner | 4 | 4 | 0 | 0 | 0 |
| live alias | 52 | 52 | 0 | 0 | 0 |
| loop add | 2 | 2 | 0 | 0 | 0 |
| loop remove | 1 | 1 | 0 | 0 | 0 |
| method | 16 | 16 | 0 | 0 | 0 |
| moved add | 21 | 21 | 0 | 0 | 0 |
| moved remove | 23 | 23 | 0 | 0 | 0 |
| nonpersistent | 1 | 1 | 0 | 0 | 0 |
| outer | 12 | 12 | 0 | 0 | 0 |
| pending | 1 | 1 | 0 | 0 | 0 |
| refs duplicate | 60 | 60 | 0 | 0 | 0 |
| refs remove | 60 | 60 | 0 | 0 | 0 |
| scope hidden | 44 | 44 | 0 | 0 | 0 |
| separate swap | 48 | 48 | 0 | 0 | 0 |
| step before | 68 | 68 | 0 | 0 | 0 |
| step handed | 68 | 68 | 0 | 0 | 0 |
| step handover | 68 | 68 | 0 | 0 | 0 |
| step success | 68 | 68 | 0 | 0 | 0 |
| step unwind | 68 | 68 | 0 | 0 | 0 |
| swap | 52 | 52 | 0 | 0 | 0 |
| view cut | 3 | 3 | 0 | 0 | 0 |
| view store | 1 | 1 | 0 | 0 | 0 |
| **Total** | 1145 | 1145 | 0 | 0 | 0 |

### C-2-10 joins

| Change | Made | Rejected | Accepted | Equivalent text | Changed text |
|---|---:|---:|---:|---:|---:|
| L3 adjacent | 2 | 2 | 0 | 0 | 0 |
| L3 drop | 2 | 2 | 0 | 0 | 0 |
| L3 duplicate | 2 | 2 | 0 | 0 | 0 |
| bool for int | 2 | 2 | 0 | 0 | 0 |
| bound add | 2 | 2 | 0 | 0 | 0 |
| bound remove | 1 | 1 | 0 | 0 | 0 |
| boundary +1 | 2 | 2 | 0 | 0 | 0 |
| cleanup extend | 2 | 2 | 0 | 0 | 0 |
| cleanup order | 1 | 1 | 0 | 0 | 0 |
| cleanup shorten | 1 | 1 | 0 | 0 | 0 |
| edge different arity | 1 | 1 | 0 | 0 | 0 |
| entry arity | 2 | 2 | 0 | 0 | 0 |
| entry binding | 2 | 2 | 0 | 0 | 0 |
| entry frame mark | 2 | 2 | 0 | 0 | 0 |
| entry list | 2 | 2 | 0 | 0 | 0 |
| entry order | 1 | 1 | 0 | 0 | 0 |
| entry path | 2 | 2 | 0 | 0 | 0 |
| entry string | 2 | 2 | 0 | 0 | 0 |
| entry symbol | 2 | 2 | 0 | 0 | 0 |
| entry wrapper | 2 | 2 | 0 | 0 | 0 |
| guard duplicate | 1 | 1 | 0 | 0 | 0 |
| guard path call | 1 | 1 | 0 | 0 | 0 |
| guard remove | 1 | 1 | 0 | 0 | 0 |
| int literal as bool | 1 | 1 | 0 | 0 | 0 |
| live add | 2 | 2 | 0 | 0 | 0 |
| pool duplicate | 2 | 2 | 0 | 0 | 0 |
| pool first pair | 1 | 1 | 0 | 0 | 0 |
| read before initialisation | 2 | 2 | 0 | 0 | 0 |
| **Total** | 46 | 46 | 0 | 0 | 0 |

### C-2-10 operations

| Change | Made | Rejected | Accepted | Equivalent text | Changed text |
|---|---:|---:|---:|---:|---:|
| attribute to method | 2 | 2 | 0 | 0 | 0 |
| callable | 23 | 23 | 0 | 0 | 0 |
| cleanup reverse | 18 | 18 | 0 | 0 | 0 |
| constant 1 -> 1.0 | 3 | 3 | 0 | 0 | 0 |
| constant 1 -> True | 3 | 3 | 0 | 0 | 0 |
| constant True -> 1 | 2 | 2 | 0 | 0 | 0 |
| constant equal distinct str | 55 | 55 | 0 | 0 | 0 |
| constant operand for slot | 51 | 51 | 0 | 0 | 0 |
| constant str subclass | 56 | 56 | 0 | 0 | 0 |
| constant to slot | 55 | 55 | 0 | 0 | 0 |
| destination | 60 | 60 | 0 | 0 | 0 |
| fresh equal Const | 56 | 56 | 0 | 0 | 0 |
| group operands exchanged | 19 | 19 | 0 | 0 | 0 |
| hand to read | 23 | 23 | 0 | 0 | 0 |
| helper same signature | 68 | 68 | 0 | 0 | 0 |
| in-place to plain | 1 | 1 | 0 | 0 | 0 |
| line inherited | 61 | 61 | 0 | 0 | 0 |
| line write | 68 | 68 | 0 | 0 | 0 |
| mask add | 23 | 23 | 0 | 0 | 0 |
| mask remove | 18 | 18 | 0 | 0 | 0 |
| mask shift | 18 | 18 | 0 | 0 | 0 |
| method to attribute | 16 | 16 | 0 | 0 | 0 |
| move to read | 46 | 46 | 0 | 0 | 0 |
| operands exchanged | 39 | 39 | 0 | 0 | 0 |
| operator | 34 | 34 | 0 | 0 | 0 |
| ordinary to state | 17 | 17 | 0 | 0 | 0 |
| plain to in-place | 1 | 1 | 0 | 0 | 0 |
| pool order | 24 | 24 | 0 | 0 | 0 |
| read to hand | 47 | 47 | 0 | 0 | 0 |
| read to move | 47 | 47 | 0 | 0 | 0 |
| release adjacent | 20 | 20 | 0 | 0 | 0 |
| release remove | 52 | 52 | 0 | 0 | 0 |
| release repeat | 52 | 52 | 0 | 0 | 0 |
| row added | 68 | 68 | 0 | 0 | 0 |
| row dropped | 68 | 68 | 0 | 0 | 0 |
| rows exchanged | 61 | 61 | 0 | 0 | 0 |
| share to view | 5 | 5 | 0 | 0 | 0 |
| site | 19 | 19 | 0 | 0 | 0 |
| slot to constant | 51 | 51 | 0 | 0 | 0 |
| statement index | 68 | 68 | 0 | 0 | 0 |
| view to share | 4 | 4 | 0 | 0 | 0 |
| **Total** | 1422 | 1422 | 0 | 0 | 0 |

## What agreed

All six requested control counts and all earlier per-kind trial counts matched. No changed corpus plan was accepted. Every original that reached wf2 passed. The original finally example and all 2,400 generated native rows agreed byte for byte with CPython 3.15.2. The remaining observed issues were the copied handler at wf2, class argument lifetimes in eval2, and eval2's generated block depth.

## What I did not reach

No executable for the PEP 798 refusal. No eval2 output for 63 unsupported runs. The trials sample one applicable occurrence per kind per code, entry or fragment. Not run — every position, combinations of changes, an archived before/after text gate, the full repository suite, other toolchains or builds beyond the three described above. No accepted corpus edit required a C++ diff. Printer and helper conclusions are by reading except where exercised. These results do not prove complete owner traces or CPython equivalence for arbitrary programs.
