# Bella steps 2, layout changes and 3 at 8535dc4

## Earlier results revisited

Ran probe.py with CPython 3.15.2. For `def f(a,b,c): return a` as a standalone code root, changing the prefix to `('body',999)` was rejected as required (wrong code origin). The Step subclass with a changed handover was also rejected (step or unwind). validation/layout.py:126–152,205–214 requires the independently traversed prefix and the exact Step type.

Ran copies under val/a115 with PYTHONHASHSEED=0, PYTHONDONTWRITEBYTECODE=1, PYTHONPATH=., TMPDIR=$PWD/val/a115/tmp, BELLA_JOBS=1, BELLA_CHECK_LAYOUT=on and .venv/bin/python from the root. The small earlier drivers ran with BELLA_ORACLE=off. See each matching .log. Updated paths, passed CodePaths(c) for isolated functions, and let prepare supply its own paths on real emission. Caught the new expected errors to continue in probe, target and keys. change and edge stop at their expected rejection. text_test reads the new per-import refusal key.

| Input and driver | Observed, as required | Deciding rule |
|---|---|---|
| collision.py, `def f(tTrue): return bool(tTrue)`, slot 1 → True (change) | Rejected, slot number | validation/layout.py:155–156,184 requires exact positive ints. |
| `return a+b`, remove cut 2 (target) | Omitted barriers rejected by Python, explicit {2} rejected as resume locations. Restoring view 1 rejected too. | validation/layout.py:210,223,314 requires caller cuts and forbids spanning views. |
| `f(x)`, (-1,0) → (-1,0,0) (edge) | Rejected before planning | pipeline/l2/wf.py:52–72 counts distinct positions. |
| Refused main importing b, then change b from print(2) to print(3). Also a refused a before b, changing print(1) to print(2) (text_test) | Both replays rejected, status 1, each found one changed own/x/b.cpp | tools/emitted_text.py:49–90,93–112 records one outcome per discovered unit and continues. |
| `pass`, two case/x.cpp archive members, correct one last (text_test) | Rejected, status 1 | tools/emitted_text.py:123–132 counts member names before reading by name. |
| `pass`, setting ON (keys) | Rejected at key and at emission | pipeline/l4/joins.py:246–250 accepts only on and off, default off. |
| `pass`, raise RecursionError inside layout.check (keys) | RuntimeError naming the failed check, as required | pipeline/l4/joins.py:276–285 wraps the fault before pipeline/build.py:293–294 translates excessive source depth. |

target also rejected all six hidden name edits and both directions for each reserved pair. The two text agreements and the five other requested earlier items are closed on these examples.

### Earlier exception cleanup still misses the else owner

Ran edge.py on unchanged finally_case.py. In `try: pass` with a bare except and an else defining g decorated with @D() and @(1/0), the second decorator raises. Checked emission accepted. The else has (_dec1, _dec0) and the tried body has (). pipeline/backend/cpp.py:1514–1524 covers both with one catch but clears only the latter list. edge.cpp still agrees byte for byte with prev-a113/edge.cpp. This is separate from the seven changes. The compiler should release the first decorator before entering finally. Check the combined exceptional paths and include hidden owners from all three parts of the try.

Native rerun confirmed the mismatch. CPython 3.15.2 printed **drop → finally → caught**, the checked build printed **finally → drop → caught**, one word per line. See finally.cpython and finally.native. cmp agreed on edge.cpp and finally_case-edge.cpp.

### Layout corpus method

run.py is adapted from the earlier six-worker spawn driver. The old val/emit28.zip is absent. Used fresh program_types, main paths only for cases and examples, and tools.emitted_text.emit for preludes. Captured the actual checked inputs and plans at the three check calls, keeping each module alive in its worker. sweep.py uses the real barriers and independent paths, with the original synthetic cut for the view-cut test. One example per applicable kind per code, as before. Later phases reuse these objects. No cache of Python object identities was copied across processes.

run.log gives 6,218 prelude codes (57 runtime/prelude files plus pipeline/staging/annotate_rt.py), 25 example codes and 17,471 case codes. There are 783,841 layout steps. The only earlier stop among 413 sources was C-3-14_comprehension_unpacking.py, Unsupported PEP 798 before wf2.

The separate dead.py rerun still accepts the slot exchange and rejects the alias. Starting with `while True: break` and `else: a+b`, replace the other EndLoop with Break in L2. No edge now sets ended1. The swap changes t2 and t3 consistently in unreachable text (full diff in dead.log). This is equivalent at runtime and outside the corpus counts. pipeline/l2/wf.py:611–618 only visits a reached loop else, validation/layout.py:427–430 checks visited steps and declarations. Keep unreachable declarations consistent and make no claim of a live replay for those statements.

All 23,714 original layouts accepted. Of 389,940 changes, 389,940 rejected and 0 accepted. Each kind has the earlier count. See the final tables.


## Typed joins

For each case main and example with a fragment, typed.py calls validation.joins.check on the complete unit for every single change. One per applicable kind per entry or fragment. All 135 entries in these units had fragments. The caller's selected sources, layouts, and symbols stay unchanged. Counts are trials, so two kinds can exercise the same edit. To compare accepted changes, collect the same code symbols again, reserve the original split names, reuse the checked inputs, and print both entire units with the saved and changed tables. The comparator omits redundant check calls after the actual verdict. Equivalent here always means identical emitted bytes.

### The pool check loses first-use order

Ran demo.py with the real oracle and checking enabled. This small runnable program exercises two kinds of swap in one typed fragment.

```python
def f() -> None:
    for i in range(1): print("a", "b")
f()
```

The keys in pool.py start with (@g,range), (@s,range), (@g,print), (@s,print), (@k,a), (@k,b). Exchange just the two @g keys or just the two @k keys. Both accepted. Both should be rejected if the table certifies the first-use sequence in step2-report item 13. pipeline/l4/joins.py:328–337,422 records order in a dict. validation/joins.py:557–568,830 adds to a set and checks its size. That catches repetition and loses ordering. In fact global_read visits @s before @g where the producer discovers @g first. Specify the discovery order separately from argument evaluation and compare the ordered, first-occurrence projection. Replacing the set by a list alone would reject originals.

pipeline/backend/cpp.py:391–412,450–457,519–546,1143–1150 numbers the unit pools as encountered, before pipeline/l4/joins.py:442–452 resolves names. The global indices change together with the layout, and constant numbers change together with their uses. These are byte differences. They do not by themselves establish a different Python result. Here are the complete zero-context diffs for pool.py.

```diff
--- original
+++ g
@@ -33 +33 @@
-    GLOBALS = new rt::Layout(std::vector<const rt::Str*>{S_f, S_range, S_print});
+    GLOBALS = new rt::Layout(std::vector<const rt::Str*>{S_f, S_print, S_range});
@@ -113 +113 @@
-            rt::Owned ctr_i_range = rt::load_global_cell(M, GLOBALS, 1, S_range);
+            rt::Owned ctr_i_range = rt::load_global_cell(M, GLOBALS, 2, S_range);
@@ -124 +124 @@
-                rt::Owned tv5 = rt::load_global_cell(M, GLOBALS, 2, S_print);
+                rt::Owned tv5 = rt::load_global_cell(M, GLOBALS, 1, S_print);
@@ -140 +140 @@
-    t1 = rt::load_global(M, GLOBALS, 1, S_range);
+    t1 = rt::load_global(M, GLOBALS, 2, S_range);
@@ -153 +153 @@
-            t3 = rt::load_global(M, GLOBALS, 2, S_print);
+            t3 = rt::load_global(M, GLOBALS, 1, S_print);
--- original
+++ k
@@ -31,2 +31,2 @@
-    K_2 = Obj::of(rt::intern("a"));
-    K_3 = Obj::of(rt::intern("b"));
+    K_2 = Obj::of(rt::intern("b"));
+    K_3 = Obj::of(rt::intern("a"));
@@ -127 +127 @@
-                    tv6 = rt::call_builtin_with(tv5.get(), {K_2, K_3});
+                    tv6 = rt::call_builtin_with(tv5.get(), {K_3, K_2});
@@ -130 +130 @@
-                    tv6 = rt::invoke_moving(tv5.release(), {K_2, K_3}, 0, true);
+                    tv6 = rt::invoke_moving(tv5.release(), {K_3, K_2}, 0, true);
@@ -154 +154 @@
-            t3 = rt::invoke_moving(t3.release(), {K_2, K_3}, 0x0, true);
+            t3 = rt::invoke_moving(t3.release(), {K_3, K_2}, 0x0, true);
```

Exchanging the first pair (@g, @s) here yields identical bytes since they allocate in separate tables. Exchanging @s range and print also yields identical bytes. Declarations and initialisers are sorted by identifier. A global or constant already numbered in the unit keeps that number. This explains why swapping two same-kind keys can also be equivalent.

### Two attribute names with one C++ spelling

A separate @s example uses two attributes whose names map to the same base identifier. First use gets S_a_b and the next gets S_a_b_2 (cpp.py:391–404,1782–1789). Exchange the two attribute keys in the fragment. Accepted, should be rejected under the same order rule. Accesses and class stores both follow the renamed identifiers. Ran intern.py through demo.py.

```python
def f(x: "A") -> None:
    for i in range(1): print(x.a_b, x.a__b)
class A:
    a_b = 1
    a__b = 2
f(A())
```

```diff
--- original
+++ s
@@ -37,2 +37,2 @@
-    S_a_b = rt::intern("a_b");
-    S_a_b_2 = rt::intern("a__b");
+    S_a_b = rt::intern("a__b");
+    S_a_b_2 = rt::intern("a_b");
@@ -154 +154 @@
-                rt::Owned tv7 = rt::attr_at(tv6, S_a_b, BELLA_SITE());
+                rt::Owned tv7 = rt::attr_at(tv6, S_a_b_2, BELLA_SITE());
@@ -156 +156 @@
-                rt::Owned tv9 = rt::attr_at(tv8, S_a_b_2, BELLA_SITE());
+                rt::Owned tv9 = rt::attr_at(tv8, S_a_b, BELLA_SITE());
@@ -188,2 +188,2 @@
-            t5 = rt::getattr(x.get(), S_a_b, BELLA_SITE());
-            t7 = rt::getattr(x.get(), S_a_b_2, BELLA_SITE());
+            t5 = rt::getattr(x.get(), S_a_b_2, BELLA_SITE());
+            t7 = rt::getattr(x.get(), S_a_b, BELLA_SITE());
@@ -213 +213 @@
-    rt::store_name(ns, S_a_b, Ref::share(Obj::small(1)));
+    rt::store_name(ns, S_a_b_2, Ref::share(Obj::small(1)));
@@ -215 +215 @@
-    rt::store_name(ns, S_a_b_2, Ref::share(Obj::small(2)));
+    rt::store_name(ns, S_a_b, Ref::share(Obj::small(2)));
```

### Joins coverage and interpretation

Confirmed 105 whole bodies and 29 regions in 131 code objects across 33 case mains, plus 4 bodies in 4 codes across two examples. These 35 tables had 135 entries and 138 fragments. The counts come from Joins.fragments grouped by source class. There were 4,457 changes. Every acceptance was a pool permutation. Of 276 accepted, comparing all 276 pairs gave 267 identical and 9 different texts. See joins0.log through joins5.log. The changed units were C-3-110 joined and C-3-112 filled (range/str), C-3-118 passes and with_names, C-9-17 turns and `in_values.<locals>.grow`, C-9-20 snapshots, C-9-26 caller and C-9-15 transformed (strings). C-6-41 one illustrates equivalent first pair and @s changes, C-6-41 during_the_body an equivalent @g change and C-7-107 local_at_return an equivalent @k change. The two-attribute example above is additional.

The guard substitutions prefer another occurrence of the same kind in the unit, then another available path. Edge substitutions use real split entries. Other-class tests retain the method edge and substitute just the record. Certificates use a different load index in the same code where possible, then another loop in the unit. The L3 edits affect the top-level sequence or the region loop body. The L4 early read uses the declaring name in its own initialiser. Mutating a fragment source alone is usually rejected immediately at validation/joins.py:477. For `def f(): return f()`, shared.py additionally replaced the same L3 source in the caller's selection, separately dropping, duplicating and exchanging the first statements. All three still got a source statement rejection from lines 222–267,298–400.

### An equal guard copy can be rejected

Ran shared.py on `def f(): return f()`. Copy only the direct guard test with dataclasses.replace, keeping the path and all fields. The table compares equal and prints identical C++ (same.cpp), yet the check rejects the copy as a malformed splice with a numeric key. validation/joins.py:430 uses value equality. Lines 552,644,683,687,699 later look up the L3 operation by object identity in a map keyed by guard-test identity. The normal builder shares the object. If a record is identified by its occurrence and value, this copy should be accepted. Use the checked occurrence for lookup, or make sharing an explicit requirement and diagnose the mismatched occurrence. This is a separate consistency test, outside the table counts.

### Native comparisons

Six builds total. native.py adapts the earlier wrapper. It invokes val/wbuild.py with its normal slot lock, redirects BUILD under tmp/native, reuses cached dependencies by link and disables previous-binary removal. The untyped finally_case used BELLA_ORACLE=off. builds.sh ran the other five with BELLA_ORACLE unset and checking on. The kept program C++ agreed byte for byte with every direct checked emission. Each executable and CPython ran with PYTHONHASHSEED=0, CPython with -P -s. Local GCC 16.2.1, outside the reference image.

| Program | CPython 3.15.2 | Original | Changed |
|---|---|---|---|
| pool.py | a b | a b | @g and @k separately, both a b |
| intern.py | 1 2 | 1 2 | @s gave 1 2 |
| finally_case.py | drop, finally, caught | finally, drop, caught | No change applied |

## Boxed operations

boxed.py uses the captured Context and Table for every code. The comparison unit is one applicable kind per code. It changes a row in place in the sequence by replacing that dictionary value in a fresh table, or changes the occurrence map or coverage alone. The helper comparison requires equal declared signature and result. Explicit forms such as method versus attribute are also tested even where signatures differ. Mode-only substitutions keep key and logical number. An additional trial substitutes the complete constant operand. A destination uses another existing slot where possible, otherwise the next number. Repeated and adjacent releases edit the recorded sequence, and individual release instructions are ordinary rows.

Ran all 23,693 codes in the requested files, with 726,458 rows. Four codes had no ordinary row and still received an added-row test. All 543,703 changes were rejected. No accepted operation-table change to reprint. The separate pipeline/staging/annotate_rt.py had 21 codes, 792 rows and 544 further rejections (boxed2.json, last object). These two groups account for 727,250 rows. The numbers are row occurrences, independent of how many copies an emitter prints. validation/operations.py:19–39 requires the same G.Const instance. The equal value, distinct object, bool/int, float/int, signed zero and subclass trials all exercise this rule.

For comparison with the full step 3 count, imports.py ran six spawned workers. They repeated discovery and typing for each importer, then lowered each imported case module once per main. The 42 supporting files appeared in 51 import contexts. All passed wf2 and the original checks, with no additional typed fragments. Their 112 code objects contributed 2,128 rows and 2,578 more changes, all rejected. Together the three groups give 23,826 code objects and 729,378 rows. verify.py matched the count for every helper in step3-report.md. BOX, KW, NOT_OBJ and STATE_DEL had zero original occurrences. Every Python file under conformance/cases was either a main or an import.

## Independence

Ran independence.py for the import inventory, premise tests and fault classification. The descriptions of how the names are used are by reading. The log expands every module alias, including all H members referenced. Neither check imports pipeline.backend. Neither calls the respective table builder.

### validation/joins.py:16–21

* pipeline.l3.grammar as T supplies aliases Atom, Op, Stmt and records AddInt, Arith, Box, Call, CallMethod, Compare, Copy, Counter, Declare, EnterGuard, GetAttr, If, IntConst, Let, Line, LoadGlobal, LoadLocal, LoadMethod, Mod, NoneConst, ObjConst, RangeLoop, Region, Release, Return, SetAttr, SetItem, SetLocal, T and TypedBody. No L3 selection or lowering logic.
* pipeline.l4.grammar as C supplies CExpr, CStmt and the records CAddr, CAssign, CBin, CBlock, CBraced, CBreak, CCall, CComment, CDecl, CExprStmt, CFor, CGoto, CIf, CInt, CMethod, CName, CNot, CRelease, CReturn, CStep and CStr.
* pipeline.l4.layout supplies aliases Body and Path, and **blocks**, shared traversal logic. Line 497 uses it to find a try for the mark. The producer uses _has_try there, but also uses blocks for sites and boundary facts (pipeline/l4/joins.py:295–299,344,403). layout.scope at 436 is also a shared accessor. pipeline.l4.joins supplies data records Boundary, Guard, Fragment, Inputs, Joins. Entry and nested types are reached through field annotations in _exact.
* pipeline.l4.wf supplies the WellFormednessError type, MARK instruction and **check**. The builder also runs wf.check (joins.py:420), so the second wf result is shared evidence. The separate instruction reconstruction at validation/joins.py:542–831 does additional work. Both roads use validation.certificates for arithmetic. The check rebuilds expressions and bounds before using that shared proof logic (169–220,347–350).

### Which joins facts are taken as given

By reading, coverage is relative to Inputs.selected and Inputs.bodies. The entry path is followed through L2. record and wrapper are compared to supplied symbols, body to the supplied split name with additional uniqueness and signature checks. Params, binding and mark are derived from L2 and settings (468–515). No second symbol allocator, proof of global symbol uniqueness, selection search, or verification that a proposed split spelling is valid C++ beyond those tests. A changed table cannot simply choose another symbol. Changes made consistently upstream and in the table are a different question.

Fragment.entry must agree with the definition. source is compared with selected and replayed against L2. The checker reads the chosen spans, entry-guard parameters, local representation, direct/init and list-append choices and tests their admissibility and consequences (176–220,305–329,360–398,403–458). It does not derive a unique choice for each. locals uses the caller's naming function, slots the checked layout. guards and edges are reconstructed against source and definitions, proofs against loop operands, boundaries against live sets and a conservative binding scan, cleanup against lexical scopes. tree is reconstructed with two qualifications, the ordered pool issue above and comment text below. No separate proof that a nonempty cleanup slot actually holds an owner on each path.

Ran `def f(a): return f(a)` with Inputs.targets emptied after planning. Accepted, as expected from lines 85–111,161–167,431. The check derives the used edge directly from definitions. Disabling Inputs.enabled with the same table was rejected. The selector's target map is therefore not validated as a standalone output. Do not treat an unused target or unselected code as certified.

### Single-line comments are not byte-checked

Ran demo.py on pool.py. Changing only the first CComment was accepted as permitted by validation/joins.py:793–803. pipeline/l4/printer.py:74–75 emits it literally. The rule concerns single-line comments. Compare final bytes separately if the wording matters. This additional control is outside the pool counts.

```diff
--- original
+++ comment
@@ -108 +108 @@
-    // typed body of f (phase 2): what its guards prove, entered directly; the boxed body below runs otherwise
+    // typed
```

### validation/operations.py:6–9

The complete L4 list is layout.Path and operations.Arguments (aliases), Arg, Context, Row, Table (data), H (shared enum and its Contract records). No L3 or backend import, no operations, binding, COMPARE or _Plan call. From L2 the check shares grammar G and uses wf._statement_lists and wf._operands to walk blocks and enumerate the simple operations' arguments in field order. The builder uses layout.blocks and explicit operation patterns.

By reading, code_path and body prefixes come from the supplied layout. The outer walk derives index and rows coverage, line and releases (261–302). It checks helper, args including modes, keys and logical numbers, operator, destination, site, mask, callable, cleanup and order (19–39,57–258). It consults r.helper to choose the site rule and runtime keyword permutation before checking helper identity separately. Thus there is no independently variable unexamined Row field in this walk. It trusts L2 constants by identity, L2 flags and names, the checked layout, and Context.frame, cells, inlined, identity and state. It does not establish how the caller obtained these inputs. Ran `a.x`. A state_get table was rejected under the ordinary context and accepted when the supplied state set contained x. Check these settings against the unit before relying on them across units.

The helper check is enum identity. Neither the Contract signature, result, raises, reenters, ownership and frame fields nor their agreement with the printer are independently derived (pipeline/l4/operations.py:18–118, validation/operations.py:104–105). In particular a future consumer cannot infer that an effect field was independently checked just because a Row passed. The line field models a straight stretch, releases the immediately following Release instructions, and cleanup unclaimed argument positions. They give no separate account of actual execution, handler context, final pool numbers or printed copies. On `pass`, injecting RecursionError and SyntaxError at each of the three checks produced six RuntimeErrors with their original causes.

## What the emitter still decides

By reading pipeline/backend/cpp.py at 8535dc4. These are the reads and the corresponding decisions beyond the two table checks. A checked field constrains the input to printing. Neither validator consumes the output.

| Lines | Inputs and remaining decisions |
|---|---|
| 81–195,197–257,349–387,482–514 | Recognise branch, range and comprehension windows. Set cells, state, visibility, looks, typed eligibility, refusal and naming policy. Traverse code objects, choose symbols and give callbacks to prepare. Selection and linking themselves are in joins.py. |
| 391–478,515–553,555–642,1766–1802 | Number constants, globals and intern names and format bytes and doubles. Emit code records from code, frames and metadata, flags, public names, argument order, prototypes, initialisers and segment checks. At 535–538 entry.body and len(params) determine the split prototype. No check compares that declaration, definition, binding implementation or final unit layout. |
| 644–680 | Read fragments, entry, params and layout, walk to the non-inlined frame and set Context. Select the first fragment's locals for the whole function. The check compares every fragment's mapping to the same callback. No rule establishes the callback's escaping or the frame policy. |
| 681–775 | Choose wrapper versus ordinary function, class, module, generator or inlined helper. Print parameters, bindings, split release expressions, rt::Param aliases and segment retry from entry.body, params and binding. Choose guard class from marked, synthesize guards, cells, closure loads, pending return and initial look. Actual handover, retry and destruction order across wrapper/body are outside the fragment tree. |
| 776–792,1098–1141,1152–1178 | Pick whole-body versus region emission, use boundaries to insert the typed text, miss and success labels. Decide where declarations go using refs, bools, persistent and entry_only. Decide which windows fit around those labels, print the fallback L2 and implicit return. No rule checks the final interleaving, declaration crossings, coverage or fallthrough of this combined C++. |
| 1143–1150 | Consume f.pool and f.tree, resolve symbolic operands and print via J.resolve and the L4 printer. Symbolic instruction shape is checked. Pool order, concrete substitutions and printed comments have the limits above. |
| 1188–1302 | Fuse or skip statements, branch on identity, membership or order, choose and populate counters, pass extra arguments and clear moved slots on a counted hit. Read layout.moves, views, truths and O.COMPARE. The fast comparison uses the producer's operator map directly. Slow arms call stmt. Neither check links both arms to a common effect sequence. |
| 1312–1329 | Lookup by statement identity and path. Omit OMIT. For UNPACK invent the array, choose length, pass the star index, reset a nonconstant source and move results in order. Row args are checked, this expansion and its sequencing are not independently replayed. |
| 1635–1687 | Convert modes and keys to C++ slot reads, releases, moves, constants, shared values, frame references, module cells, namespace and current handler. Substitute actual child symbols and expand implicit operands. The check ends at symbolic modes and identities. |
| 1689–1723 | Turn LINE and ENCLOSING into writes, visit arguments by order, build nested braces, synthesise assignment and reset, choose cache macro and argument position by helper, append masks and callable flags conditionally. site is used for presence only, never as the cache identity in C++. |
| 1724–1758 | Use the logical iterator to add counter arguments or choose range_step, expand share, template and in-place flags, comparison, negation, bool boxing and default helper calls. Read Contract.name and sometimes result. Add the destination assignment. No independent argument or result check of the emitted expression. |
| 1330–1359,1478–1497,1576–1611,1631–1633,1044–1077 | Unindexed statements take another path. Synthetic target binding, store-None and deletion create new rows via O.binding outside Table.rows on normal, early and exceptional exits. No row check covers them. Source control, yields, truth and exhaustion tests also remain here. |
| 1360–1477,1499–1574 | Emit loop flags, looks, folded drops, catches, holds, transfers, boxed returns and marks, raises, completion flags and exceptional copies. The lists and slots in layout are checked individually. Composition, chosen exceptional edge and execution order remain in the printer, including the observed else mismatch. |
| 796–1084,1179–1187 | Map saved slots, assign program counters, bind generator arguments, choose resume paths and parent rows, combine finals, handlers and scope clears, delegate yields, copy finally bodies and restore exception state. The same ordinary row can be printed in several contexts. There is no per-copy operation check. |

The emitter never separately executes guards, edges, proofs, Fragment.cleanup, the boundary live/bound sets, Row.cleanup or Row.releases as recipes. For example, releases print through their individual rows. Non-Line row.line is evidence only. Entry record and wrapper names also reach the output via the emitter's own symbols and the linked tree. Check each expanded path, including synthetic operations, before using these records to omit a release or a guard.

## wf2 and switch checks

Ran owners.py on freshly lowered L2 using the normal lifetime, view and binding passes. It checks originals first, then one change at a time, then calls the checked emitter if wf2 accepts. See owners.log for the L2 and *.diff for every changed text. These are inconsistent L2 inputs, separate from changes to plans built from fixed L2. No native builds of these inputs. Across the source sweep 412 modules reached wf2, 412 passed and zero were wrongly rejected. No valid counterexample found to any of the new refusals. The single PEP 798 refusal never reached this pass.

| Rule in pipeline/l2/wf.py | Tested input | Result as required |
|---|---|---|
| 52–72,333–359 | `f(x)` repeat 0, replace a position with 1 past the last argument, −2, 64 or False. `f(*x)` move −1. | All rejected. Separate hand-written calls with the final owner actually present at 63 and 64 accepted 63 and rejected 64. |
| 726–729 | `for x in y: break` repeat the iterator in holds | Rejected |
| 730–734 | `a,b=x` reverse the targets | Rejected |
| 735–743 | `try: pass` with `except E: pass` put the identical handler twice | Rejected |

### The moved operand's number can still be a bool

`f()` with the callable use Temp(True) and moved=(-1,) was accepted by wf2. The definition remains Temp(1). Lines 52–72 require exact positions but count owner numbers by equality, and 275–285 use equality for liveness. The operations check rejected this later (validation/operations.py:19–26,194–219). Require exact positive int temp numbers at definitions and uses, including moved owners.

### A method call can lose the connection to its method load

`x.f()` with only Call.method set to False still passes wf2 and checked emission. The receiver and callable are both moved. Reversing the change on `f(x)` passes too. Lines 351–359 only constrain the operand shapes. validation/operations.py:194–219 accepts the flag as given. cpp.py:1717–1723,1756 consequently switches helpers. The method helper handles the empty receiver specially (runtime/include/bella/runtime.hpp:2082–2103). Reject inconsistent pairings. Trace the callable to the method load and require its receiver in the first position on the matching call.

```diff
--- ordinary
+++ ordinary changed
@@ -37,3 +37,3 @@
     t1 = rt::load_method(t2, S_f, BELLA_SITE());
-    t1 = rt::invoke_method_moving(t1.release(), {t2.release()}, 0x1, true);
+    t1 = rt::invoke_moving(t1.release(), {t2.release()}, 0x1, true);
     t1 = Ref{};
--- method
+++ method changed
@@ -37,3 +37,3 @@
     t2 = rt::load_module_name(M, GLOBALS, 1, S_x);
-    t1 = rt::invoke_moving(t1.release(), {t2.release()}, 0x1, true);
+    t1 = rt::invoke_method_moving(t1.release(), {t2.release()}, 0x1, true);
     t1 = Ref{};
```

### A held iterator can be released before its break

`for x in y: break` with Release(t2) just before Break, t2 still in holds. Accepted through checked emission, producing two clears. The second clear operates on an empty slot in this example. Lines 602–622 compare back edges, then subtract holds from the sets on exits even if already absent. cpp.py:1462–1464 still emits the loop's release. Reject an explicit consumption of a current hold before the loop performs its exit cleanup, including exits through finally (docs/l2.md:136–141).

```diff
--- early_release
+++ early_release changed
@@ -47,2 +47,3 @@
             t2 = Ref{};
+            t2 = Ref{};
             break;
```

### An unpack index can compare equal and print differently

`*a,b=x`, replace star 0 by False. Accepted through checked emission. Same result replacing −1 by False on `a,b=x`. Lines 572–577 check the upper bound and 730–734 constrain only targets. validation/operations.py:19–26,109–110 uses the same L2 key as its expected operand. cpp.py:1316–1325 formats it directly. Require an exact int, either −1 for ordinary unpacking or an index in the target sequence. No C++ compiler run on this text.

```diff
--- star_zero
+++ star_zero changed
@@ -38,3 +38,3 @@
     t1 = rt::load_module_name(M, GLOBALS, 0, S_x);
-    { Ref u1[2]; rt::unpack(t1.get(), u1, 0);
+    { Ref u1[2]; rt::unpack(t1.get(), u1, False);
         t1 = Ref{};
```

### A copied handler can still share its match statements

`try: pass` with `except E: pass`, append dataclasses.replace(handler) in the same try. The handler is new but its nonempty match tuple and statements are shared. wf2 accepted, layout rejected with “declaration hides enclosing slot”. Lines 718–743 check handler identity alone. Ensure each indexed nonempty statement list and source occurrence has one position per code. Equal clauses lowered separately should remain legal.

### A bare handler can have a match program

`try: pass` with `except: pass`, set match to (Line(99),) and leave type absent. Accepted through checked emission. Lines 672–680 walk match unconditionally and 742–743 only check the bare clause's position. cpp.py:1582–1588 emits this line before the unconditional match. Require a bare clause's match list to be empty.

```diff
--- bare_match
+++ bare_match changed
@@ -35,2 +35,3 @@
         {
+            frame.line = 99;
             bool h4 = true;
```

### Strict switch and cache separation

Ran switch.py (switch.log). Unset means off. Exactly `on` and `off` accepted. Rejected oN, On, ON, ofF, oFf, oFF, Off, OfF, OFf, OFF, the empty string, 1, 0, yes, no, true, false, enabled, disabled, leading space on, trailing space on and off, off with newline, on with tab, On with newline and full-width ｏｎ. All other spellings rejected by reading the two-literal test at pipeline/l4/joins.py:246–250. No trimming or case conversion. pipeline/build.py:1267–1287,1370–1376 shares that reader with the CLI. Invalid CLI status 2 by reading.

With a fresh spawn, `pass` saw the same value as the parent for unset, off, on, ON and empty. All three checks ran once for on, zero times for unset and off. Both malformed settings were rejected. A live worker created with on still saw on and made all three checks after the parent changed to off. This is process environment inheritance. Set the mode before creating the pool, or pass settings explicitly when reusing workers across modes.

Ran keys.py and worker_keys.py with private BUILD directories. Source `def f(x: int) -> int: return x+1` for the first two, _string.py for the third. Fresh spawned workers agreed with the parent on paths, text and counts. Off and on gave identical text but different keys for each. The on marker is `checked L4 layout`. The first run with a checked failure after populating the unchecked cache propagated InvalidLayout in all three. No additional checks on warm reuse, main to_cpp rechecks on each call.

| Unit and build.py lines | Off | On | Cold on checks, layout / joins / operations |
|---|---|---|---|
| Ordinary 335–351 | aa250c8572296c8c | c0a90611769a50ed | 3 / 1 / 3 |
| Annotation 393–398 | 4aa159d304e5c6bc | 445f885bb9823c0f | 2 / 1 / 2 |
| Prelude 536–565 | 9a2e2d75c471f7df | 3c05452b47b186c1 | 20 / 1 / 20 |

## Reproduction and change counts

At the repository root with the environment above and BELLA_ORACLE unset, run `.venv/bin/python val/a115/run.py`. The sweep, typed, boxed and end marker files are present for a continuous run. Each worker lowers its sources once, then runs the three scripts against objects retained in memory. In the review run I enabled phases in order as results came in. Repeating the run replaces the worker logs and JSON. `.venv/bin/python val/a115/totals.py counts typed boxed` checks completion and prints these tables. Run `.venv/bin/python val/a115/imports.py >val/a115/imports.log 2>&1` for the extra modules. With the saved run.log and native outputs, `.venv/bin/python val/a115/verify.py imports` compares the files, counts and outputs. Run demo.py with the same environment for the small diffs. The earlier driver copies and optional controls are outside the three totals. No full C++ build is needed for these tables.

Each row counts trials, with one edit per trial. Equivalent means accepted with identical emitted bytes. Changed means accepted with different emitted bytes. The two columns partition accepted. The last two columns do not classify runtime behaviour.

### Layout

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

### Joins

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
| pool @g | 57 | 0 | 57 | 55 | 2 |
| pool @k | 13 | 0 | 13 | 6 | 7 |
| pool @s | 86 | 0 | 86 | 86 | 0 |
| pool duplicate | 137 | 137 | 0 | 0 | 0 |
| pool first pair | 120 | 0 | 120 | 120 | 0 |
| proof duplicate | 63 | 63 | 0 | 0 | 0 |
| range load twice | 63 | 63 | 0 | 0 | 0 |
| read before initialisation | 137 | 137 | 0 | 0 | 0 |
| region jump | 29 | 29 | 0 | 0 | 0 |
| region label | 29 | 29 | 0 | 0 | 0 |
| **Total** | 4457 | 4181 | 276 | 267 | 9 |

### Boxed operations

| Change | Made | Rejected | Accepted | Equivalent text | Changed text |
|---|---:|---:|---:|---:|---:|
| attribute to method | 5850 | 5850 | 0 | 0 | 0 |
| callable | 12727 | 12727 | 0 | 0 | 0 |
| cleanup reverse | 10023 | 10023 | 0 | 0 | 0 |
| constant 1 -> 1.0 | 3403 | 3403 | 0 | 0 | 0 |
| constant 1 -> True | 3403 | 3403 | 0 | 0 | 0 |
| constant 1.0 -> 1 | 94 | 94 | 0 | 0 | 0 |
| constant True -> 1 | 679 | 679 | 0 | 0 | 0 |
| constant a subclass | 950 | 950 | 0 | 0 | 0 |
| constant equal distinct str | 13278 | 13278 | 0 | 0 | 0 |
| constant operand for slot | 19238 | 19238 | 0 | 0 | 0 |
| constant signed zero | 95 | 95 | 0 | 0 | 0 |
| constant str subclass | 15041 | 15041 | 0 | 0 | 0 |
| constant to slot | 17646 | 17646 | 0 | 0 | 0 |
| destination | 22740 | 22740 | 0 | 0 | 0 |
| fresh equal Const | 18908 | 18908 | 0 | 0 | 0 |
| group operands exchanged | 9781 | 9781 | 0 | 0 | 0 |
| hand to read | 12725 | 12725 | 0 | 0 | 0 |
| helper same signature | 23689 | 23689 | 0 | 0 | 0 |
| in-place to plain | 327 | 327 | 0 | 0 | 0 |
| line inherited | 23022 | 23022 | 0 | 0 | 0 |
| line write | 23689 | 23689 | 0 | 0 | 0 |
| mask add | 12727 | 12727 | 0 | 0 | 0 |
| mask remove | 10070 | 10070 | 0 | 0 | 0 |
| mask shift | 10070 | 10070 | 0 | 0 | 0 |
| method to attribute | 3983 | 3983 | 0 | 0 | 0 |
| move to read | 12253 | 12253 | 0 | 0 | 0 |
| operands exchanged | 11921 | 11921 | 0 | 0 | 0 |
| operator | 9988 | 9988 | 0 | 0 | 0 |
| ordinary to state | 8469 | 8469 | 0 | 0 | 0 |
| plain to in-place | 2501 | 2501 | 0 | 0 | 0 |
| pool order | 13644 | 13644 | 0 | 0 | 0 |
| read to hand | 16971 | 16971 | 0 | 0 | 0 |
| read to move | 16971 | 16971 | 0 | 0 | 0 |
| release adjacent | 10516 | 10516 | 0 | 0 | 0 |
| release remove | 18466 | 18466 | 0 | 0 | 0 |
| release repeat | 18466 | 18466 | 0 | 0 | 0 |
| row added | 23693 | 23693 | 0 | 0 | 0 |
| row dropped | 23689 | 23689 | 0 | 0 | 0 |
| rows exchanged | 23042 | 23042 | 0 | 0 | 0 |
| share to view | 2621 | 2621 | 0 | 0 | 0 |
| site | 8898 | 8898 | 0 | 0 | 0 |
| slot to constant | 19235 | 19235 | 0 | 0 | 0 |
| state to ordinary | 710 | 710 | 0 | 0 | 0 |
| statement index | 23689 | 23689 | 0 | 0 | 0 |
| view to share | 3802 | 3802 | 0 | 0 | 0 |
| **Total** | 543703 | 543703 | 0 | 0 | 0 |

### Boxed operations including case imports and the annotation helper

Each count is both made and rejected. Accepted, equivalent and changed text are zero throughout. The last column adds the two extra groups to the preceding table.

| Change | Case imports | Annotation helper | All units |
|---|---:|---:|---:|
| attribute to method | 31 | 3 | 5884 |
| callable | 54 | 10 | 12791 |
| cleanup reverse | 35 | 10 | 10068 |
| constant 1 -> 1.0 | 25 | 0 | 3428 |
| constant 1 -> True | 25 | 0 | 3428 |
| constant 1.0 -> 1 | 0 | 0 | 94 |
| constant True -> 1 | 0 | 0 | 679 |
| constant a subclass | 3 | 0 | 953 |
| constant equal distinct str | 88 | 17 | 13383 |
| constant operand for slot | 88 | 21 | 19347 |
| constant signed zero | 0 | 0 | 95 |
| constant str subclass | 90 | 17 | 15148 |
| constant to slot | 85 | 17 | 17748 |
| destination | 102 | 21 | 22863 |
| fresh equal Const | 94 | 17 | 19019 |
| group operands exchanged | 50 | 15 | 9846 |
| hand to read | 54 | 10 | 12789 |
| helper same signature | 112 | 21 | 23822 |
| in-place to plain | 2 | 0 | 329 |
| line inherited | 110 | 21 | 23153 |
| line write | 112 | 21 | 23822 |
| mask add | 54 | 10 | 12791 |
| mask remove | 35 | 10 | 10115 |
| mask shift | 35 | 10 | 10115 |
| method to attribute | 7 | 7 | 3997 |
| move to read | 76 | 20 | 12349 |
| operands exchanged | 50 | 18 | 11989 |
| operator | 42 | 11 | 10041 |
| ordinary to state | 37 | 7 | 8513 |
| plain to in-place | 8 | 1 | 2510 |
| pool order | 63 | 10 | 13717 |
| read to hand | 80 | 20 | 17071 |
| read to move | 80 | 20 | 17071 |
| release adjacent | 41 | 18 | 10575 |
| release remove | 92 | 20 | 18578 |
| release repeat | 92 | 20 | 18578 |
| row added | 112 | 21 | 23826 |
| row dropped | 112 | 21 | 23822 |
| rows exchanged | 110 | 21 | 23173 |
| share to view | 41 | 1 | 2663 |
| site | 39 | 7 | 8944 |
| slot to constant | 88 | 21 | 19344 |
| state to ordinary | 0 | 0 | 710 |
| statement index | 112 | 21 | 23822 |
| view to share | 12 | 8 | 3822 |
| **Total** | 2578 | 544 | 546825 |

### What agreed

All seven earlier items, including both text comparisons, gave the required results. The layout count and each change count matched the earlier review. All original plans checked. The typed body and loop counts matched step 2. Only joins pool permutations were accepted in the three sweeps. The small pool examples agreed with CPython in all five builds. The earlier finally example still differs. None of the inconsistent L2 inputs in owners.py was observed coming from the ordinary passes on this corpus.

### What I did not reach

Not run here — exhaustive combinations or every position within a table, a before/after make emitted-text archive comparison, the full test suite, all other switch combinations or native comparisons beyond the six builds. The old type snapshot was unavailable. The scheduled CI lookup could not reach GitHub and automatic approval rejected the retry outside the sandbox with “approval request failed”. The checks and these examples do not establish overall CPython equivalence.
