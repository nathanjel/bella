# A221 independent review of 7ff07cac

Started with CLAUDE.md, HEAD stat and worker account. Offline by request. CPython is the reference. Initial free space 142 GiB.


**Recommendation — hold.** The original false-arm caller is fixed. Two issues still affect compiled program lines, and the change to L2 loses previously correct answers. There is also a cost on multiline comprehensions with no source conditional.

|Independent grid|Compiled rows|Wrong|Forms|
|---|---:|---:|---|
|n|70,148|800|mixed Boolean value, inner and|
|e|2,720|385|class closing store, eleven forms|
|z|4,896|880|mixed value, inner or (800), negated mixed expression (80)|
|Total|77,764|2,065|413 differences per scope|

[Every differing compiled row](native.tsv) includes the smaller reproducer, event number, observer, element index and CPython → native lines. The event and element numbers are one-based. The 2,065 differences are repetitions of 14 constructs across settings. All change warning 3, stack and signal, with 535 also changing both traceback reads. None change warning 1 or 2 in the combined grid. The direct warning reductions below demonstrate the same error at level 2. Per-construct full denominators, including zeros, are in [n](n.nat.tsv), [e](e.nat.tsv) and [z](z.nat.tsv). Exact input and output are in grid/ under each batch name. The 79 new programs completed on CPython and native. The extra 5,760 kept rows agree on native in all three runs.

## Setup and first checks

Read A213 §§12, 15, 16, worker report, both diffs and tests. The two git archives under head/ and old/ have the same tracked inputs except that old/pipeline/l2/lower.py is git show HEAD~1:pipeline/l2/lower.py. The head copy uses this checkout's interpreter, private build and staging directories, read-through links to existing immutable content-addressed artifacts, and the supplied val wrappers with slots.BASE pointing back to the original slot directory. TMPDIR is outside both copies but inside a221. Core limit zero. No nightly query or profiling. Test program directories are handled by the repository fixture. batch.py shares a single held slot across its children for wbuild as wtest does and unlinks the programs after execution. Disk guards and command records are in the logs.

C-3-136 reference check 1/1 after making the runner path absolute (literal relative command failed before launching Python as the harness uses conformance/cases for cwd). Reference and L2 print (3,1), (3,3), (5,1), (5,3). L1 gives 1633 on all four. Direct lint exit 0. See case.log. Three consecutive kept runs pass 17 each (testlog). Independent worker-grid replay through both evaluators finished all 16 programs, with 5,760 rows per leg.

## Cost, original samples

Independently parsed the saved GCC 16.2.1 disassemblies and existing per-address counts in ../w154/cost. No new tracing. cost.py excludes callee charges and checks that every counted address belongs to the disassembled function. cost/summary has totals, executed padding addresses and instruction differences. cost/*.blocks split at branch targets and after transfers including calls. Third field counts non-padding instructions, fourth gives counts in invocation order. NOPs (including prefixed forms) and xchg %ax,%ax are padding. A prefix on a useful instruction is part of it.

|Body|Old including alignment|New including alignment|Old without padding|New without padding|
|---|---|---|---|---|
|caller|705 698 692 692|708 701 694 694|697 690 684 684|700 693 687 687|
|conditional_2_function|252 150 172 258 150 178|252 149 172 257 149 177|244 148 170 249 148 175|245 148 171 250 148 176|
|default_2_function|265 157 157 270 157 162|266 158 158 271 158 163|262 157 157 267 157 162|263 157 158 268 157 163|
|and_0_function|285 179 285 280 179 205|285 179 285 280 179 205|278 176 278 273 176 202|278 176 278 273 176 202|

caller order is (true,5), (true,0), (false,5), (false,0). The common invoke blocks for lines 18, 29 and 32 each grow 11 → 12 (old starts 20a5201, 20a5bae, 20a5d28 and new starts 20a51c1, 20a5b6e, 20a5cf7 in hex). All four execute all three extra movl instructions. False reaches seven padding instructions instead of eight. Thus +3 on every path excluding padding. The earlier account's +3/+2 includes padding.

p4 order is false normal/truth/call then true normal/truth/call. Only truth throws before the join. The conditional preparation block 20f0d0c → 20f0d04 grows 19 → 20. The default's invoke 20e59e1 → 20e599f grows 11 → 12. Each costs one on both sides when reached. Truth errors pay zero useful instructions, with a padding gain of one in default and saving of one in conditional. The control and_0 (no restore needed) has identical block counts and inclusive totals. Its false call label selects an ordinary completion because of the probe's identity check. These are counts of the operation in the selected function, not a time estimate.

## Evaluator mechanism

L2 generates host Python. G.If previously threaded the taken block's final location into the sibling. Now both the else and its deletion of the test start at the incoming position. The taken exit replaces the other exit if the other cannot fall through. For G.IfEnd the end block exits and the loop step starts at the test. This agrees with to-anf on reachable positioned successors. If two reachable exits differ, the Python translator still holds the else line until the next explicit Line. It relies on lowering to emit that Line and cannot represent a path-dependent unpositioned cleanup by this change alone.

The worker grid counts are in w.l1.tsv and w.l2.tsv, full indexes in the .rows files. L1 differs on w2 and w3 in 5,760, and on both traceback walks in 3,704. L2 differs on w3 in 900, w2 in zero and both walks in 144 comprehension rows. Removing only extra outer stack frames leaves 162 L2 stack and signal differences, all comprehensions. Both evaluators agree on level 1 and explicit warnings. See docs/DECISIONS.md on C-3-67, C-7-84/85/87 and C-3-75, pipeline/tests/test_await_token.py:26 and test_comprehension_direct_call.py:178. Those record host stacks and the L2 comprehension function. Module w3 can land in the runner past the program's outer frame.

## Main text comparison

emit.py used each archive's pipeline.build.to_cpp on identical source bytes and basenames in bella::m_main with oracle.program_types and find_program_modules (targets/vendor on the search path). The two .emit files list all 55 main units and hashes. All six examples also match their committed output. No change in the six present drivers (cli_easy_slugs, cli_tricky_check, data_easy_sales, data_tricky_toml, service_easy_tokens, service_tricky_markdown) or the three benchmarks (general, nothing, rows). Cases by section 2/3/6/7/8/9 number 10/13/3/7/3/4. **3 of 55 units change, four added lines** (main.diff). C-3-136 adds the line 18 write after both arms. C-2-05 lines 84 and 90 and C-3-67 line 49 restore the comprehension result's position on loop exhaustion before loading the result. Those are line writes including propagation to the nearest shown frame (runtime.hpp:1147). No other C++ edit. The last three are loop exits, with just the exhaustion predecessor. This correction reaches comprehensions even without a filter.

## Additional grid

gen.py and header expand each three-part expression at all 19 nondecreasing triples of line offsets 0 through 3 other than 000. Offsets refer to the first operand, test and alternative, or successive Boolean or comparison operands. Spaces, parentheses, statement lines and operator spellings outside these slots are fixed per template. fn, gen, co, ag, mod identify function, generator, coroutine, asynchronous generator and module. Generator controls use an unreachable yield. Suspension cases use a real yield, await or delegation in the arm or consuming the join. The reference marker is immediately before the first statement of the body (before the dispatch body for mod). Both input bits are varied independently. Normal, truth, call and op are requested settings. A short circuit can bypass the requested error. op replaces the callable and box by None, with badop, badattr and badsub separately forcing operation failures. compare raises in the comparison. throw injects ValueError on the suspended leg. extra.py extends this with class namespace callbacks on closing stores and positional, mapping, method, field and control-flow variations. The logs show the status and line counts by batch.

## Reproduction notes

The report paths are relative to val/a221 unless given as project source paths. An initial invocation of select.sh from the wrong working directory created an empty untracked collected at the repository root. I moved it to empty.failed-collection here and reran collection in the scratch archive. No tracked edit or index operation. Run row.py with the key, bit and action from an n or e index to print just that site and setting with the measurement machinery. Single-site versions relocate the harness, so compare the disputed frame relative to its marker. The original paired streams preserve every outer entry too. single.py and single2.py are examples.

## Nested Boolean decisions

**Compiled mismatch, also L2.** n21, decide111_fn False 0truth reports 1 instead of 2 in the third warning, the stack, the signal handler’s walk and both traceback walks. decide has ten layouts with positive first offset (111,112,113,122,123,133,222,223,233,333), five scopes and 16 settings each. All 800 differ, including both values and the normal leg. The truth error makes 200 of these differ on tb and sys. The final take line is correct. The smallest exception witness here is short.py. CPython's first tb_lineno is 6. L2 gives 5, as does parent L2. The two emitters generate identical text on this witness (samples/short.diff). The C++ sets 6 before calling B, then 5 before truth_here. This is older than HEAD and outside D-52/54.

The cause is _Code.decided at lower.py:380–399. It assigns self.expr_line of the outer BoolOp to *every* truth it emits. A mixed inner Boolean expression has decisions of its own. In bits.py the CPython TO_BOOL locations for the three operands of the inner and on line 16 are 16,16,15. The final operand is tested by the outer or. Conversely adjacent same-kind nodes at lines 21/22 and 24/25 give 21,21 and 24,24. Preserve the code generator's position for **each** decision, including same-kind folding. Carry both the current operator and the consuming test's location down decided. Use the inner position for its short-circuit tests and the consuming one for the last value. Keep the existing single evaluation and handling of a comparison chain. Replacing the line for the entire recursion by the inner one fails the last test.

## Harness constraints

Two L2 batches n35 and n36 (with at module level inside four driver loops) returned 70 with first stderr line “bella-eval2: unsupported: eval2 generated text is too deeply nested”. The same limit applied to flat/ with independent dispatch ifs. This is the documented host block limit (RL-1405 and RL-1429, test_eval_cleanup.py:106). shallow.py collapses three input loops to one product at the same line numbers. Reference stdout compares equal byte for byte to the original batches. L2 ran all 2,080 rows in this form (shallow.log), used for the L2 indexes only.

## L2 regression with direct traceback evidence

In epilogue.py the mapping returned by __prepare__ raises when the compiler stores __static_attributes__. Its exception is handled. The class body ends with a discarded conditional. Relative to the class statement, CPython gives true [0,1,-8] and false [0,3,-8]. Parent L2 (parent/ restores both files from HEAD~1) gives [0,1,-8] twice. HEAD L2 gives [0,2,-8] twice. **True regresses.** No extra frame, release, stacklevel overshoot or owner access is involved. The middle entry is the class itself. At a join with unequal arm positions, G.If now retains the else line (here the condition, since the false constant emits no position). The class epilogue explicitly has line 0 in frontend.py:1438–1443 and at(0) does nothing. That invalidates the assumption that there is always a new Line before the next observer. Simply restoring the previous evaluator would lose the branch-entry repair and still misreport false.

## Evaluator inventory

n is the 70,148-row grid and e the 2,720-row extension. The paired streams in grid/ are the source data. For each of w, n and e the files with suffix .l1.tsv and .l2.tsv give **every construct separately** and .rows gives every differing row, grouped by construct (family, batch, one-based output row, site, bit, action, differing fields). .examples gives paired examples by difference set. analyze.py reads all frames unfiltered. A Prefix column means a read has precisely the reference suffix, while stack and signal mean at least one read in the row differs beyond an outer prefix. A row can have both. There were no event kind, order/length or w1 differences.

|New rows|Rows differing|w2|w3|tb|sys|
|---|---:|---:|---:|---:|---:|
|n L1|69,388|68,818|68,818|51,281|51,737|
|e L1|2,720|2,680|2,680|1,620|1,620|
|n L2|68,932|0|13,214|10,971|10,971|
|e L2|2,688|0|869|576|576|

Classification of the indexes follows.

* All families, L1. Interspersed host calls on ordinary and signal walks, warnings landing in the walker and host traceback entries are the recorded evaluator limitation above. Apply the same qualification to the sys column (which includes reading a handled KeyError before it leaves its statement). This leg cannot independently certify a program caller's line.
* All families, L2. Extra outer host frames, including a third-level warning walking off the module, are recorded. The no-await co variant adds a signature wrapper even between program frames. The mechanism is recorded in docs/design.md:336–338 and docs/reviews/2026-12-25-codex-astra-138-await.md:74, implemented at eval2.py:299–308,706–713. The specific extra tb entry and w3 reaching it are visible in n00, first001_co. No such entry for a real Await. In await, awaitout, yield, yieldout, from and fromout every L2 difference is a pure outer prefix. Non-suspending comprehension helpers in comp, compelt, filterif and nestedcomp are explicitly recorded in test_comprehension_direct_call.py:178.
* L2 class and end* (host class construction and namespace stores), aug, augsub, inplace (inplace helper), field (format helper), iterarg and maparg (iterable and mapping expansion) also expose helper calls in active stacks. These are instances of the recorded host-frame limitation. I found no separate waiver by operation. See eval2.py:197–202,266–274,442–448,670ff and docs/l2.md:489 on the distinction between active calls and stripping tracebacks. The helper is measurable even without a position defect in program code. Direct site warning counts in direct.log include these helper interceptions. The mixed Boolean position above and the end* class **program** positions below are separate, unrecorded findings.
* For end* the namespace records the closing store from inside __setitem__. direct.py compares the innermost relevant warning, w3 when the callback relays through the mapping, not a whole stack. e.direct contains every observed change between parent and HEAD. endcond loses 30 formerly correct rows and moves 30 between wrong positions. endif loses 55 and gains 15. endmatch loses 55 and moves 15 between wrong positions. **140 lost, 15 gained, 45 moved.** These counts are for the setting grid with repeats. ends.py independently makes the mapping itself raise and prints only the middle entry from the program, avoiding a warning routed through the evaluator. ends.parent and ends.head isolate the same effects. Keep the two branch-entry corrections. On a divergent fallthrough make the actual predecessor's position available to an unpositioned observable successor (for example by emitting the class epilogue on each reachable edge with its correct source location). Choosing either arm for both is insufficient.

## Test evidence and scope

C-3-136 compiled via wcase passed 1/1. This covers a call after a conditional with a positioned successor. It does not detect a problem in truth conversion before that call or an implicit operation at the end of the enclosing body. The additional validation/tests run passed 247/247 and pipeline/tests -k switches passed 1/1 via wtest. Tests ran in the private HEAD copy. The three kept runs each include 16 compiled comparison programs and one evaluator branch test. Their full sequence and return codes are in testlog.

follow.py adds reverse mixed operations and same-kind controls at all ten layouts with the first operand off the caller line. Operators lead continuation lines. It also checks calls with two stars or two mappings, conditional callees, two-arm nested choices, comparison and Boolean consumers, formatting, decoration, handler and else calls, returns through finally and with, and suspensions in the false arm and on both sides. These are z batches. As with n and e the search is finite. Layout coverage is by relative line of the three marked subexpressions, not whitespace permutations, arbitrary arity, every nesting depth or every possible combination of these templates.

The distinction for the terminal class probes is important. docs/deviations.toml D-52 concerns the release of a match subject at entry to a body. D-54 concerns a value released at a point with CPython position −1. Here a Python method executes on the store of __static_attributes__ and the class entry in the traceback is positive. Both of these details can be checked without any finalizer. A61 explicitly tests the position in force for this kind of closing store (pipeline/tests/test_review_2026_12_15_a61.py:10–12,449ff). It does not waive it.

### Check for program lines obscured by helper frames

The z grid contributes 4,896 more rows. L1 differs in 4,896 with 4,854 differences each on w2, w3, stack and signal and 3,726 on each traceback walk. L2 differs in 4,864 with 0 w2, 1,644 w3, 900 each on tb and sys. See z.l1.tsv and z.l2.tsv for the same breakdown. project.py separately asks whether every CPython stack, signal and traceback line sequence occurs in order in the corresponding L2 sequence, allowing insertions anywhere. This is a conservative filter. An inserted line could coincide with a missing one. w has zero failures. n has only decide (800), z only reverse (800) and notchain (80), and e only the 12 end* families in project.log (545). The two mixed polarities and the negated consumer in z have the same location defect as decide. The same-kind controls, a mixed operator in an if or while *test*, and an intervening comparison have no such residual in these rows. The .project indexes list all failures to recover a CPython sequence, independently of the direct warning comparison.

## Compiler findings at class exit

385 of 2,720 e rows differ. In each, a mapping supplied by the metaclass observes the closing store. Every difference reaches w3, extract_stack and the signal frame. In 115 the call raises as requested and both traceback walks differ. All five scopes are represented. The table uses **class statement = 0** as in the reduced programs, one less than the positions in the e streams. The two bits are b and other. A row is counted only if the bad read was reached. For example, a truth error can bypass the closing store altogether.

|Construct and reduced file in small/|Failing inputs|CPython → compiled|Rows|
|---|---|---|---:|
|endcond.py, constant else|b false|3 → 2|30|
|endtrue.py, constant then|b true|1 → 2|30|
|endboth.py, both constant|b true / false|1 / 3 → 2|60|
|endnest.py, conditional in else|b false, other true|2 → 3|15|
|endand.py|b true|2 → 1|30|
|endor.py|b false|2 → 1|30|
|endfinally.py, or in finally|b false|5 → 4|30|
|endpass.py, passing assert|other false|2 → 1|40|
|endif.py|other false|2 → 1|40|
|endwhile.py|other false|2 → 1|40|
|endmatch.py, guard|other false|3 → 2|40|

ends.table contains every combination from a second probe in which the store raises directly. Columns are site, b, other, CPython, old native, HEAD native, parent L2, HEAD L2. Each of the 23 wrong native exits was also wrong before. The two previously incorrect endcall false exits are repaired. No other native exit moved. break in endloop correctly gives 2 in native but both versions of L2 give 5. On epilogue.py both native builds give true [0,1,-8], false [0,2,-8]. In class2.py the warning is issued from the mapping itself at level 2. CPython false/true is 18/16, old and new native 17/16. In class3.py CPython is 16/17 and both native builds 16/16. Both L2 versions land in a helper at 202 for both inputs in these warning-only reductions. The throwing reduction avoids that helper.

There are two distinct causes. In samples/epilogue.head.cpp a constant falls through from the truth test on line 14 without an update to 15. The other edge explicitly sets 13. In samples/ends.head.cpp the constant-false path of the if test already has 94, but a common 93 before branching erases that location. The assert, while and guard show the same pattern. Merely positioning atom copies does not cover this second group. CPython can branch directly on a constant. Preserve the edge's last effective instruction line through this case too. Use a positioned successor when one exists, as in endcall. The endloop result shows the independent L2 problem with assuming exhaustion for an exit via break.

### A loop exit with no conditional expression

samples/split.py contains just a multiline unfiltered list comprehension and two calls (empty and nonempty tuples). GCC inlined its helper into f. Old exhaustion reaches the result load at 20a61d9. HEAD first executes four useful instructions at 20a61d5–20a61e9 (write 2, get caller, test, jump), three at 20a6200–20a6207 (first caller's code is shown) and one at 20a6244 (write 2 there). Both calls therefore pay **+8 non-padding** on normal exhaustion, once per comprehension, zero per successful iteration for this restoration. In this stretch the branch falls across NOPs 20a61eb and 20a61f5. Before rejoining the normal cleanup two more at 20a625a and 20a6277 are reached with the list result. The old stretch has none. This is +12 inclusive through the branch after uncaught_exceptions. Static body counts alone (1,114 → 1,126 non-padding) include a hidden-caller search path these inputs skip.

This is a real widening of the charged set if the shape is understood to require a conditional argument, or even a source-level branch. It is an affected loop by the broader definition. samples/release.py shows why the new line can matter here. A finalizer runs as the last iteration variable is cleared. Old gives [7], HEAD [6], CPython [6]. The latter is a positive release line. It is outside D-54. Do not remove all three comprehension restores to shrink the diff. The unaffected control above and the identical mains show no growth for those samples. They do not prove a global cost bound.

### Narrow alternatives on the affected paths

I rebuilt observe.py twice and linked a third main (samples/observe.trial.cpp) with two edits to **old**. All three ran 77 output lines. See sample.sh, sample.log and the .asm files. blocks.py produces static per-block counts (.static, address range, useful, total, mnemonics) and aligned differences without padding (.delta). Hardware here is x86-64, GCC 16.2.1 development flags. No pinned-image claim.

* The true path of discard after truth has already cleared t3. t2 starts empty and has no earlier definition there. Old loads t2, installs the tagged 3, tests old t2 and takes the null branch (20a7852–20a7863), clears it and jumps back (20a7f7e, 20a7f87). The trial writes 38 once (20a7851) before the same terminal pc store. Six useful instructions become one on that edge. The false and truth-error paths skip the replacement. No discard output changed. This works only with proof that the overwritten slot is empty, the immediate harmless and its value dead. HEAD itself leaves discard unchanged. There is no live argument here.
* Both paths reaching pause's second yield save pc=2. Old at 20a86e4/eb/f1 takes three instructions to set pc and copy the active line. Trial at 20a85a4/ab takes two to save pc and literal 41, one less. Its only output change across the entire program is false throw 42 → 41. This alone leaves the active guard wrong until unlink. **HEAD already gets a zero net useful instruction change here**. GCC emits three instructions at 20a86e4/ee/f5 for active line 41, pc and saved 41. The load disappears. Static non-padding total 796 → 796, inclusive static 811 → 814. None of those saves runs on truth error. A delegated await may run Python before any save.
* In call_resume the common write of 33 at 20b8964 is +1 on either path reaching the invoke. Truth failures bypass it. The value in t2 is live. A213 §16's common move loses the false budget and the local version still adds an unconditional restore. The earlier truth position is itself observed even when conversion throws. There is no demonstrated general zero-cost call repair here. Neither a pc nor an argument value identifies all these positions. The local savings above do not offset a different block's charge or constitute proofs for arbitrary cleanup or exception paths.

The three release observations in samples/observe.ref are 85, −1, −1. Both independently built native outputs still end in 84, 93, 93. The other eight differing output lines of old are all repaired. The D-52/54 samples themselves therefore did not move.

### Rechecks and reading the evidence

kept.py compared all 16 fresh worker-grid inputs and CPython streams to the saved p files and regenerated both C++ versions independently. Both sets of 16 C++ texts agree byte for byte with the worker's saved versions. Recount against **saved old stdout** gives 406 of 5,760 (kept.log). The three HEAD sweep results above use fresh executions. My n, e and z rows and their reductions are independent of those saved executions.

For a concrete row, n21 output line 129 is decide111_fn False 0normal. Event 1's third warning changes from 2 to 1, as do the second frames at events 2 and 3. The next row sets 0truth and shows the corresponding exception. The reverse form contributes 800 more failures on z00 and z01, and notchain 80 in z03. A failing truth conversion happens before the final joined call. The other failures are in the implicit operation after the join. Run from val/a221 with bytecode writes disabled to print one full standalone witness, for example `head/.venv/bin/python row.py decide111_fn False 0truth`. For the minimal form see [decide](small/decide.py), [reverse](small/reverse.py), [notchain](small/notchain.py) and the eleven files in the class table. The different placements, observers and settings for one defect share the same reduction. See the grid sources for the exact layout of any individual instance.

The 91 selected tests in selected all passed (more.log and more.status). The list includes builtin warnings, system modules and staged warnings, module locks, test_exceptions_os, the Nov 9 warnings and traceback test, Nov 19 through F48 review fixtures, async and generator observers, selector, iterator, runtime callback and plain-entry tests. select.sh and more.sh give the modules and node selection. I took the relevant nodes from the worker's skipped groups, excluding unrelated grep hits on syntax positions, AST fields and first-line metadata. No whole pipeline run.

### Fresh disassembly cross-check

I used s_emit.py from the two archives, then samplebuild.py under a build slot to substitute only the selected bella::m_main text through wbuild. The rest of the build was held fixed. The first lines2 link failed (status 1, duplicate module_body in the generated annotation unit). My initial hook matched by filename, which the annotation unit shares. Restricting it to the main namespace and clearing that one stale scratch entry fixed the setup. See sample.log, linebuild.log, linevalid.log. No executable ran on the failed links.

Both fresh lines2 mains and both p4 mains match the worker's saved C++ exactly. HEAD output agrees in 30/30 and 376/376 lines respectively. In samples/ each selected body has an old and new objdump listing. check_sample.py and relocated.py verify all instruction start offsets and mnemonics, including padding, against the saved builds. All four HEAD listings agree exactly. Old function addresses in **these fresh builds are 0x40 below the saved addresses** used in the original cost table. Branch destinations, RIP-relative references and corresponding address immediates move with the layout (relocated.log). Relative offsets and padding are identical. These are fresh static checks of both sides with the original execution frequencies. No new dynamic instruction recording.

[Minimal results](minimal.tsv) are independent CPython, native and evaluator executions of all 14 reductions plus endcall and endloop controls. All 14 reproduce. The three Boolean reductions give 6 vs 5. The native output in bits.nat confirms both polarities and the extra level of nesting. On true, 16 16 15 becomes 15 15 15. On false, 19 19 18 becomes 18 18 18. The two same-operator controls agree on both inputs. In the last nested form true 28 28 becomes 27 27, false 28 27 becomes 27 27.

## Held release tests and final state

wtest on pipeline/tests/test_review_2026_12_15_a61.py and test_review_2026_12_19_a64.py passed 8/8 (testlog). The three A61 RL-1224 variants and A64 generated sweep also produce identical typed C++ on old and HEAD (releases.py, releases/r0 through r3, 2,208, 1,513, 1,977 and 7,719 lines). A61 covers adjacent match and guarded failure cases. The exact D-52 example is measured in observe.py. A64 checks death order and positive lines where CPython reports −1, plus the filter effect. It would not by itself catch a move between two positive compiled lines. The exact before-and-after values above close that gap for the supplied samples. The separate test_input.py builtin warning check where pdb cannot be imported also passed (builtin.log), bringing the selected additional checks to 92. No debugger or trace run.

All builds and test scratch removed. The remaining review files occupy about 334 MiB. No tracked changes. Git state unchanged. HEAD is 7ff07cac. No probe terminated by signal. The nonzero evaluator refusals and setup failures are described above. No network, whole-suite, corpus or target execution.

## What would lift the hold

1. Add case-first coverage for the failing mixed truth conversion and observable class closing store, including the formerly correct true L2 path. In _Code.decided assign the position of each actual short-circuit decision, including the outer consumer of the last operand. Keep the same-kind controls, evaluation count and exception order.
2. Preserve the selected edge's effective CPython position into an observable unpositioned class exit. Cover constant operands, constant test shortcuts, discarded expressions and finally. In eval2 keep the sibling entry correction, and model divergent fallthrough and break versus exhaustion through the closing store. One possible implementation is to split that store onto the reachable predecessor edges with their respective locations. Avoid assigning the last translated arm to both executions. Require the 14 reductions, the endloop L2 control and the indexed program positions to agree, with no new differences on the kept rows or moved D-52/54 samples. Existing host frames are accounted for separately.
3. Recheck the per-block cost for these repairs and the whole unaffected controls with padding. Account explicitly for the broader loop-exhaustion charge as well as the live-call restore. If the permitted affected set is only the conditional call, either avoid the extra charge elsewhere while retaining the positive release-line fix or obtain the author's explicit decision on that cost. The observed +3 useful caller instructions cannot be represented as +2 on false under the block rule.

hold
