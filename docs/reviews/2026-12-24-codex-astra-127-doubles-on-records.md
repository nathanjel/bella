# A127 • 6825b31e1b272da7464a8b4a1a06cd5226e42a05 against keep-w56

## 1. Emission and certificates

First result. After extracting keep-w56 with git archive, git diff keep-w56 HEAD -- pipeline/l3/doubles.py validation/doubles.py shows exactly the environment fallback at doubles.py line 19 changing from "off" to "on". No checker change. Scheduled CI status unavailable (connection failed and retry approval failed).

Ran with .venv/bin/python (3.15.2), PYTHONHASHSEED=0. Run emit.py new from the root, then ../emit.py old from the extracted w56tree with the same interpreter. Both set doubles, layout and oracle on. Used tools.emitted_text with w60/off.zip case inputs, normal bootstrap for math and fresh typing of test_double_locals.program_text() as prog.py. No old build. Each JSON records the selected control arms as delivered to the real control checker, keyed by function, structural code path, block and start.

Ran align.py here. It also checks the five old emissions against the lines obtained by applying the reviewed done56 diffs to all-w56-off.zip. Aligned whole files line by line, including whitespace. At each function definition built both directions of the identifier map from corresponding token positions, including unchanged occurrences. Checked consistent uses and inverse uniqueness, unchanged nonnumeric portions and exact slow-site suffixes, then applied the map to the original lines. Inspected changed names (alignment). Only f_double prefixes and u, h, e and rng auxiliaries change. All guards, unpacking, computations, fits, stores, comparisons, abs checks and releases, transfers, restores, line updates and fallback statements agree in order. The only other differences are in a separate function, listed at the end. Afterwards ran val/w60/compare.py. It agrees over the five units it covers, using preset mappings and reporting off line numbers.

| Unit | C++ lines | Region functions and emitted copies | Sites | Certificate actions |
|---|---:|---|---:|---:|
| math | 13529 | fsum 5 | 5 | 55 |
| C-2-05 | 8113 | by_constant 3 | 3 | 9 |
| C-6-38 | 4674 | operations 2 | 2 | 6 |
| C-6-39 | 1099 | turns 1 | 1 | 6 |
| C-6-47 | 968 | edges 1, observed 3, failure 1, mixed 1 | 6 | 69 |
| prog | 3501 | exercise 22, changes 1, delayed 1, shadow_body 1, final 2 | 26 | 241 |

All 43 sites match by recursive field and type comparison after JSON conversion (tuples become arrays in both). Inputs, outputs, absolute and all 386 ordered action records including at, kind, fit and restore agree. Splices and optional tails also agree. The two expansions in final account for the 44th emitted copy.

## 2. One edit per trial

Ran damage.py with each of math, C-2-05, C-6-38, C-6-39, C-6-47 and prog as its argument, using emit.py's checked inputs. All original texts rechecked byte for byte. The *.run files give per-copy stream offsets (entry, success goto, after). Each *.damage line gives site, kind, offset(s), standalone cursor result, unit test mode, unit result and print comparison if needed. No alias edits. Replaced only one field or the steps tuple in a fresh body, function and Unit each time.

All 3,560 trials across 44 copies rejected with InvalidUnit. Ran validation.body.Cursor.check from the start of the function every time. For the unit result I used the A125 method. Traced the expectations of the original validation.unit.check, ran full unit.check again on the first instance per kind per unit and every start-later trial (336 full), otherwise reran the unit checker's actual Cursor.expect at the first differing instruction with its saved expectation (3,224). All such edits failed there. Every diagnostic agreed exactly with the fresh function walk. No unchecked pass to print. Example from turns, stream offset 15, after removing the step guard the expected double-entry had input step then input total and the actual had only input total.

The entire guard list lives in one entry record. Moving it one later puts every guard after the first unpack. Individual guard removals and duplicates are separate trials. Tested both moving the fit action alone and moving its failure block past publish or pack. Moved publications past the next fast read where one exists and separately past a later read of the written local. Tried both changing goto strings (another slow site where available, otherwise after, and a synthetic out-of-range name) and moving the actual slow label across the next ordinary instruction and outside the stretch. Tested every emitted ordinary non-label record, including comparison fallback. Counts are calls by edit kind, so some outcomes recur, e.g. an ordinary line deletion also tested in the line family. Added one restore at every fit, removed each existing restore and swapped adjacent restores where a pair existed. Number edits include destinations, label prefixes and unused numbers. Both start and end move each way by one.

All 15 original comparisons used truth slots. Separately ran boxed.py on a for loop assigning flag = x < 1.0 with views off. All 28 additional edits rejected at both full checks, including double-bool operator, form, operands and destination. Kept separate in boxed.extra.

Ran early.py for the same six arguments. Independent replacements in the captured control plan or its operation inputs, once per site. The *.early rows record site, edit, index, control diagnostic, chained doubles diagnostic and operation diagnostic (- for none). Full control check each time. All 1,776 control edits rejected. 979 originated in validation.doubles.check through control (action cover, entry guards, operation/fit, restores and callable identity). 797 originated in control itself (source and region coverage, comparison fusion and double continuations). E.g. swapping the two restorations in exercise yields “missing or extra miss owner”. Removing an ordinary index can fail cover immediately or shorten a contiguous suffix and then fail certificate coverage.

All 384 operation table edits passed control including its doubles call, and all 384 failed validation.operations.check against unchanged L2, e.g. “expected ORDER with L2 operands”. These edits concern inputs to the final validator. Control checks the comparison ABI and continuation, not the general operation table. Operation checking runs in checked mode. No earlier layer consumes a Unit. Entry/unpack order, individual fast result declarations, callable release/pack order and the physical placement of labels and fits have no separately writable earlier instruction. Compared the corresponding fields where present (e.g. absolute, fit flag, action order, miss index and name). No edit escaped its applicable checks.

## 3. Independence and policy

### Checker, by reading

validation/body.py imports only Action, Apply and Body from pipeline/l4/body.py (13). Calls Action and Apply as record constructors. Body is a type and exact type check. No Lower or other producer calls. No imports or calls from pipeline/l3/doubles.py or pipeline/backend. Arg and H come from operations. The separate validation/doubles.py imports Certificate from L3.

| Lines in validation/body.py | Where expected values come from |
|---|---|
| 27–53, 115–137 | Exact Body and steps types, cursor starts at zero regions. Only actual comes from the stream. Each expectation consumes one actual, comparing concrete types and every nested field including defaults (identity shortcut for shared immutable inputs). Reject extra tail. Unit invokes this at validation/unit.py 412 after checking the control policy at 380. |
| 221–228, 266–288 | Checked node selects doubles or fusion. For fusion, L2 Compare and read of its atoms, layout slots/views and checked operation row supply arguments and operator spelling. Control supplies kind, op, inversion, branch, writes, hit/miss runs and test. Checker places else, end, assign-test, if-taken and recursive L2 branch. Same logic for ordinary tail and standalone fusion. |
| 290–304 | Entry path from block and region start. Serial by counting visits. Ordered inputs, outputs, optional absolute from certificate, callable physical index from layout. Derives one unpack or declaration per listed name. |
| 306–328 | Logical Temp.n or exact L2 float hex. Index checked actions only for restore lists. Walk control's ordinary indices until tail truth. L2 Line uses ordinary row (72–86, including constant conversion and copy context), Store gives local and value, Let Load gives logical destination and local. |
| 329–351 | L2 Compare gives token and operands, tail selects truth with slot of L2 truth temp, otherwise slot of comparison. Binary/InPlace token stripped of trailing equals decides plain arithmetic or separate result plus guarded division/power. L2 unary or call gives negate or abs and operand. Destination always from L2. |
| 352–362 | Derived fit, restore list in certificate order mapped through layout, slow name made from source index, end of failure arm. L2 call temp and result mapped to release then pack. Release rows add no fast step. Derive success jump and close. |
| 363–370 | Replay ordinary cover, switch to checked fusion at tail.at. Labels at independently collected arithmetic indices, ordinary rows from operations. After label from last covered index plus one. No splice names or candidate steps used as expectations. |

This depends on prior checks. validation/control.py 184–223, 284–321 and 387 ff check fusion, cover, switch, certificate and splice. validation/doubles.py 25–127 reconstructs action kinds, fit, owners, guard sets and callable. In pipeline/l4/unit.py 286–324 operations run through the checker with layout checking, and enabled loop controls are checked even without it. The final Unit check itself is gated at 500–513.

### Printer, by reading the parent diff

| pipeline/backend/cpp.py | Decision inventory |
|---|---|
| 320–330 | 322 tests builtin-abs mode and spells t plus key. 324 asserts string, 325–326 resolve frame name and form word predicate. 327 chooses Unset-or-word for output, 329 asserts input. |
| 332–341 | 334 distinguishes an integer logical number from a literal string. 336–338 form f_dt plus number and dispatch on kind. 340 maps guards in args order and joins with && inside the printed if. 341 increments indentation. |
| 342–353 | Unpack/local/load/publish select fixed templates. f_dlocal suffix from place(items[0]) using frame locals (155, 281–284). Publication spells cache assignment, release and slot write together. No choice about eliding a store. |
| 354–368 | Operator and arguments from items. 357 and 359 select f_dt, truth or boxed t plus n by kind. Negate, fabs and result declaration are separate kinds. |
| 369–378 | Plain fit unless kind at 371 or 374 specifies division or power. 372 and 375 map two operands in order. Nonzero, positive base, pow_plain, assignment and fit test are fixed C++ per tag. 377 prints the failure if and 378 increments indentation. |
| 379–389 | Restore/pack and release use t plus n. Goto and label use f_double plus n, underscore and items[0]. Unknown kind asserts. Other indentation unchanged. |
| 391–404 | Existing loop walks steps in order, distinguishes Apply and Action and checks indentation balance. New 403 prefix test only routes double actions. |

No new explicit loop, fresh-name allocator or counter in the printer. The maps above are its iterations. No environment, L2, inferred type or certificate read. The isinstance tests distinguish record representations. The existing auxiliary counter at 156 and 664–671 is untouched by these actions. In pipeline/l4/body.py 54, 253, 290–291, 345–360 each Lower starts from zero and increments once per encountered entry including each finally expansion, then records that serial on transfers and labels. Thus the numeric prefix is fixed by entry order within the function body. The slow suffix is fixed by source index, not by ordinal alone. cpp.py uses the recorded fields even if forged. The independent cursor count checks them.

### Switch and keys

By reading, only pipeline/l3/doubles.py 18–22 directly reads the variable in production, rejecting invalid values, defaulting on and requiring BELLA_FLOAT_WORDS other than off. pipeline/l4/unit.py 257–262 calls it once per Planner, 314–318 threads the policy through every code. pipeline/build.py 92, 1272–1295 registers the reader in SWITCHES and SWITCH_NAMES. _switches calls it, _ways adds b"no double locals" only for effective off. CLI validation at 1380 does not freeze it. Lowered unit 339–355, annotations 397–398, prelude 540–565, link 1211 and 1261–1266 and last pointers 1248, 1298–1313 account for the setting. Object/member keys depend on actual contents (535–537, 1064 ff). Main is lowered fresh at 1165. Other modules and staged text at 1187–1204 may use the cache.

Ran policy.py. A previously planned on unit still validates and prints exactly its old text after switching off, while a second lowering then has no fit. Stable off, on, off requests used two distinct cache entries and all matched fresh output. Two units of one build can disagree if the process environment changes between them. There is no build-wide snapshot. A full build with a concurrent environment change was not run.

### A127-1 • A mid-lowering switch change can save on text under an off key

Small input used in policy.py

```python
def f(x):
    while x: x += 1.0
```

Ran .venv/bin/python val/a127/policy.py with a temporary BUILD under TMPDIR. Start with off and an empty cache. At entry to the real _lower_unit set the variable to on using a wrapper, then restore off before a second lowered_unit call. That warm off lookup returns the on text. The following is the complete difference against fresh off (unchanged context included).
```diff
--- fresh-off
+++ warm-off
@@ -55,8 +55,22 @@
         frame.line = 2;
         truth2 = rt::truth_here(x.get());
         if (truth2) {
+            if (x.get().is_float_word()) {
+                double f_dlocalx = x.get().word_float();
+                const double f_dt3 = f_dlocalx;
+                const double f_dt4 = f_dt3 + 0x1.0000000000000p+0;
+                if (!(Obj::float_fits(f_dt4))) [[unlikely]] {
+                    goto f_double1_slow1;
+                }
+                f_dlocalx = f_dt4;
+                (void)x.release();
+                x = Ref::steal(Obj::float_word(f_dlocalx));
+                goto f_double1_after;
+            }
+f_double1_slow1:;
             t2 = rt::arith<rt::BinOp::Add, true>(x.get(), K_1);
             x = std::move(t2);
+f_double1_after:;
         } else {
             break;
         }

```

pipeline/build.py 339–355 samples the key before calling _lower_unit. At 360–372 it lowers and publishes to that earlier path. pipeline/l4/unit.py 260–262 reads the environment again when making Policy. The cache key and lowering must use the same effective switch snapshot. This is a conditional configuration issue in the shared build mechanism, with no observed output mismatch under stable settings or regression in double arithmetic.

## 4. Text gates

gates.sh runs make emitted-text ARCHIVE=val/w60/before.zip ACTION=replay PY=.venv/bin/python with BELLA_JOBS=5 and TMPDIR under a127. Plain BELLA_DOUBLE_LOCALS=off finished in 243.32 s. 824 members, 2 additions only (inputs/C-6-47_doubles_in_locals.json and case/C-6-47_doubles_in_locals.cpp). All 822 archived members match. See plain.log. The driver exits 1 on additions or changes, so make exits 2.

BELLA_DOUBLE_LOCALS=off BELLA_CHECK_LAYOUT=on finished in 221.52 s, also 824 members and just the same two additions. See checked.log.

Default (switch unset) with BELLA_CHECK_LAYOUT=on finished in 183.88 s, 824 members and six archive differences. Four changed and the same two added. All emitted plans accepted, 465 units (57 preludes, 6 examples, 351 cases and 51 own modules). C-3-14 is an unchanged archived refusal, not an emitted plan. The other 358 members are inputs. All three make statuses were 2 for the expected differences (gates.status).

Ran additions.py to check C-6-47 from fresh discovery in both modes and compare the archives. All 822 common members are identical in before.zip and off.zip. The only two additional off.zip members equal fresh checked off. Across modes inputs match at 8,405 bytes and the C++ changes from 32,998 to 39,930 bytes. Fresh default equals the section 1 comparison file. See additions.log, C-6-47.diff and default.log. Thus these are exactly the five C++ changes against the complete off set.

- prelude/math.cpp
- case/C-2-05_a_comparison_decides_a_branch.cpp
- case/C-6-38_floats_in_every_place.cpp
- case/C-6-39_floats_seen_by_locals.cpp
- case/C-6-47_doubles_in_locals.cpp

## 5. Compiled

Using compiled.sh with PYTHONHASHSEED=0, TMPDIR under a127 and the requested slot wrappers. The supplied done56/a122/rows.py already contains the earlier explicit-namespace change on line 585. Copied it under a127 for the builds.

Ran the earlier generator in a127/tmp and diffed its output against the supplied file. exec.diff has exactly this change.

```diff
-        exec("print('exec', x, cell, old)")
+        exec("print('exec', x, cell, old)", globals(), locals())
```

CPython 3.15.2 -P -s on the supplied version matched the reference byte for byte, 8,132 lines, 495,859 bytes and empty stderr. The earlier implicit-namespace stop was not rerun.

on build via val/wbuild.py, exit 0. Program exit 0, empty stderr, 8132 lines and 495859 bytes. diff -u and cmp against reference both clean. 386 fit checks and 3 builtin abs checks.

off build via val/wbuild.py, exit 0. Program exit 0, empty stderr, 8132 lines and 495859 bytes. diff -u and cmp against reference both clean. 0 fit checks and 0 builtin abs checks.

Both copied binaries were removed immediately after recording the results. Then .venv/bin/python val/wtest.py pipeline/tests/test_double_locals.py exited 0 with one pass (wtest.log). This exercises both checked builds against CPython. No tracked changes or commit.

Run constraint deviation. I started six early.py workers while the last two damage.py processes were still finishing. This briefly reached eight Python workers, exceeding the requested six. The batches used separate processes and output files. The archive gates ran serially with five workers each, and all builds and tests used the slot wrappers.

## Edit results

B/U counts rejections in the body and at the same comparison inside the unit checker, counting each trial once. Full is the subset with a complete unit.check run. C is InvalidControl, D the subset with InvalidDoubles as the cause, O an operations rejection. A zero outside the applicable layers means no such check consumed that edit. For operation rows C really was run and passed. Equivalent and Changed partition unreported edits by printed text. There were none. Counts are reproducible with counts.py.

In final verification I repeated the three publication substitutions where no other guarded local existed. The initial edits used a synthetic name there. slots_extra.py used another actual frame slot instead (observed x to y, exercise z to x twice). All three failed both full checks. Included as alternate frame slot, bringing the requested-unit stream total to 3,563.

### Stream • 44 sites or copies

| Edit | Made | B/U | Full | C | D | O | Unreported | Equivalent | Changed |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| abs callable | 5 | 5 | 3 | 0 | 0 | 0 | 0 | 0 | 0 |
| abs guard drop | 5 | 5 | 3 | 0 | 0 | 0 | 0 | 0 | 0 |
| abs guard duplicate | 5 | 5 | 3 | 0 | 0 | 0 | 0 | 0 | 0 |
| alternate frame slot | 3 | 3 | 3 | 0 | 0 | 0 | 0 | 0 | 0 |
| arithmetic op | 52 | 52 | 4 | 0 | 0 | 0 | 0 | 0 | 0 |
| arithmetic opcode | 14 | 14 | 4 | 0 | 0 | 0 | 0 | 0 | 0 |
| arithmetic operand | 124 | 124 | 5 | 0 | 0 | 0 | 0 | 0 | 0 |
| comparison form | 15 | 15 | 4 | 0 | 0 | 0 | 0 | 0 | 0 |
| comparison op | 15 | 15 | 4 | 0 | 0 | 0 | 0 | 0 | 0 |
| comparison operand | 30 | 30 | 4 | 0 | 0 | 0 | 0 | 0 | 0 |
| drop abs | 5 | 5 | 3 | 0 | 0 | 0 | 0 | 0 | 0 |
| drop arith | 52 | 52 | 4 | 0 | 0 | 0 | 0 | 0 | 0 |
| drop entry | 44 | 44 | 6 | 0 | 0 | 0 | 0 | 0 | 0 |
| drop goto | 110 | 110 | 6 | 0 | 0 | 0 | 0 | 0 | 0 |
| drop load | 113 | 113 | 6 | 0 | 0 | 0 | 0 | 0 | 0 |
| drop local | 31 | 31 | 4 | 0 | 0 | 0 | 0 | 0 | 0 |
| drop negate | 3 | 3 | 3 | 0 | 0 | 0 | 0 | 0 | 0 |
| drop pack | 5 | 5 | 3 | 0 | 0 | 0 | 0 | 0 | 0 |
| drop publish | 58 | 58 | 5 | 0 | 0 | 0 | 0 | 0 | 0 |
| drop release | 5 | 5 | 3 | 0 | 0 | 0 | 0 | 0 | 0 |
| drop result | 6 | 6 | 2 | 0 | 0 | 0 | 0 | 0 | 0 |
| drop truth | 15 | 15 | 4 | 0 | 0 | 0 | 0 | 0 | 0 |
| drop unpack | 70 | 70 | 6 | 0 | 0 | 0 | 0 | 0 | 0 |
| end earlier | 44 | 44 | 6 | 0 | 0 | 0 | 0 | 0 | 0 |
| end later | 44 | 44 | 6 | 0 | 0 | 0 | 0 | 0 | 0 |
| fast line drop | 34 | 34 | 3 | 0 | 0 | 0 | 0 | 0 | 0 |
| fast line value | 34 | 34 | 3 | 0 | 0 | 0 | 0 | 0 | 0 |
| fit after publication | 66 | 66 | 5 | 0 | 0 | 0 | 0 | 0 | 0 |
| fit block after publication | 66 | 66 | 5 | 0 | 0 | 0 | 0 | 0 | 0 |
| fit drop | 66 | 66 | 5 | 0 | 0 | 0 | 0 | 0 | 0 |
| input guard drop | 70 | 70 | 6 | 0 | 0 | 0 | 0 | 0 | 0 |
| input guard duplicate | 70 | 70 | 6 | 0 | 0 | 0 | 0 | 0 | 0 |
| miss label drop | 66 | 66 | 5 | 0 | 0 | 0 | 0 | 0 | 0 |
| miss label inside | 66 | 66 | 5 | 0 | 0 | 0 | 0 | 0 | 0 |
| miss label name | 66 | 66 | 5 | 0 | 0 | 0 | 0 | 0 | 0 |
| miss label outside | 66 | 66 | 5 | 0 | 0 | 0 | 0 | 0 | 0 |
| miss outside | 66 | 66 | 5 | 0 | 0 | 0 | 0 | 0 | 0 |
| miss to another statement | 66 | 66 | 5 | 0 | 0 | 0 | 0 | 0 | 0 |
| number abs | 5 | 5 | 3 | 0 | 0 | 0 | 0 | 0 | 0 |
| number arith | 52 | 52 | 4 | 0 | 0 | 0 | 0 | 0 | 0 |
| number div-fit | 4 | 4 | 2 | 0 | 0 | 0 | 0 | 0 | 0 |
| number entry | 44 | 44 | 6 | 0 | 0 | 0 | 0 | 0 | 0 |
| number fit | 60 | 60 | 5 | 0 | 0 | 0 | 0 | 0 | 0 |
| number goto | 110 | 110 | 6 | 0 | 0 | 0 | 0 | 0 | 0 |
| number load | 113 | 113 | 6 | 0 | 0 | 0 | 0 | 0 | 0 |
| number local | 31 | 31 | 4 | 0 | 0 | 0 | 0 | 0 | 0 |
| number negate | 3 | 3 | 3 | 0 | 0 | 0 | 0 | 0 | 0 |
| number pack | 5 | 5 | 3 | 0 | 0 | 0 | 0 | 0 | 0 |
| number pow-fit | 2 | 2 | 1 | 0 | 0 | 0 | 0 | 0 | 0 |
| number publish | 58 | 58 | 5 | 0 | 0 | 0 | 0 | 0 | 0 |
| number release | 5 | 5 | 3 | 0 | 0 | 0 | 0 | 0 | 0 |
| number restore | 9 | 9 | 4 | 0 | 0 | 0 | 0 | 0 | 0 |
| number result | 6 | 6 | 2 | 0 | 0 | 0 | 0 | 0 | 0 |
| number truth | 15 | 15 | 4 | 0 | 0 | 0 | 0 | 0 | 0 |
| number unpack | 70 | 70 | 6 | 0 | 0 | 0 | 0 | 0 | 0 |
| ordinary delete | 242 | 242 | 6 | 0 | 0 | 0 | 0 | 0 | 0 |
| ordinary line drop | 34 | 34 | 3 | 0 | 0 | 0 | 0 | 0 | 0 |
| ordinary line value | 34 | 34 | 3 | 0 | 0 | 0 | 0 | 0 | 0 |
| output guard drop | 31 | 31 | 4 | 0 | 0 | 0 | 0 | 0 | 0 |
| output guard duplicate | 31 | 31 | 4 | 0 | 0 | 0 | 0 | 0 | 0 |
| path | 592 | 592 | 6 | 0 | 0 | 0 | 0 | 0 | 0 |
| publication past next read | 34 | 34 | 3 | 0 | 0 | 0 | 0 | 0 | 0 |
| publication past same slot | 13 | 13 | 3 | 0 | 0 | 0 | 0 | 0 | 0 |
| publication slot | 58 | 58 | 5 | 0 | 0 | 0 | 0 | 0 | 0 |
| publication source | 58 | 58 | 5 | 0 | 0 | 0 | 0 | 0 | 0 |
| release after pack | 5 | 5 | 3 | 0 | 0 | 0 | 0 | 0 | 0 |
| restore add | 66 | 66 | 5 | 0 | 0 | 0 | 0 | 0 | 0 |
| restore drop | 9 | 9 | 4 | 0 | 0 | 0 | 0 | 0 | 0 |
| restore reorder | 1 | 1 | 1 | 0 | 0 | 0 | 0 | 0 | 0 |
| start earlier | 44 | 44 | 6 | 0 | 0 | 0 | 0 | 0 | 0 |
| start later | 44 | 44 | 44 | 0 | 0 | 0 | 0 | 0 | 0 |
| **Total** | 3563 | 3563 | 339 | 0 | 0 | 0 | 0 | 0 | 0 |

### Earlier • 43 sites or copies

| Edit | Made | B/U | Full | C | D | O | Unreported | Equivalent | Changed |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| abs callable | 5 | 0 | 0 | 5 | 5 | 0 | 0 | 0 | 0 |
| abs guard drop | 5 | 0 | 0 | 5 | 5 | 0 | 0 | 0 | 0 |
| arithmetic operator | 64 | 0 | 0 | 64 | 64 | 0 | 0 | 0 | 0 |
| comparison destination | 15 | 0 | 0 | 15 | 0 | 0 | 0 | 0 | 0 |
| comparison kind | 15 | 0 | 0 | 15 | 0 | 0 | 0 | 0 | 0 |
| comparison op | 15 | 0 | 0 | 15 | 0 | 0 | 0 | 0 | 0 |
| drop arithmetic | 64 | 0 | 0 | 64 | 64 | 0 | 0 | 0 | 0 |
| drop compare | 15 | 0 | 0 | 15 | 15 | 0 | 0 | 0 | 0 |
| drop drop | 108 | 0 | 0 | 108 | 108 | 0 | 0 | 0 | 0 |
| drop line | 33 | 0 | 0 | 33 | 33 | 0 | 0 | 0 | 0 |
| drop load | 110 | 0 | 0 | 110 | 110 | 0 | 0 | 0 | 0 |
| drop publish | 56 | 0 | 0 | 56 | 56 | 0 | 0 | 0 | 0 |
| end index | 86 | 0 | 0 | 86 | 0 | 0 | 0 | 0 | 0 |
| fit drop | 64 | 0 | 0 | 64 | 64 | 0 | 0 | 0 | 0 |
| inputs guard drop | 68 | 0 | 0 | 68 | 68 | 0 | 0 | 0 | 0 |
| inputs guard duplicate | 68 | 0 | 0 | 68 | 68 | 0 | 0 | 0 | 0 |
| line index | 33 | 0 | 0 | 33 | 33 | 0 | 0 | 0 | 0 |
| line late | 33 | 0 | 0 | 33 | 33 | 0 | 0 | 0 | 0 |
| miss inside | 64 | 0 | 0 | 64 | 0 | 0 | 0 | 0 | 0 |
| miss label | 64 | 0 | 0 | 64 | 0 | 0 | 0 | 0 | 0 |
| miss outside | 64 | 0 | 0 | 64 | 0 | 0 | 0 | 0 | 0 |
| ordinary delete | 416 | 0 | 0 | 416 | 28 | 0 | 0 | 0 | 0 |
| outputs guard drop | 31 | 0 | 0 | 31 | 31 | 0 | 0 | 0 | 0 |
| outputs guard duplicate | 31 | 0 | 0 | 31 | 31 | 0 | 0 | 0 | 0 |
| publish index | 56 | 0 | 0 | 56 | 56 | 0 | 0 | 0 | 0 |
| publish late | 33 | 0 | 0 | 33 | 33 | 0 | 0 | 0 | 0 |
| restore add | 64 | 0 | 0 | 64 | 64 | 0 | 0 | 0 | 0 |
| restore drop | 9 | 0 | 0 | 9 | 9 | 0 | 0 | 0 | 0 |
| restore reorder | 1 | 0 | 0 | 1 | 1 | 0 | 0 | 0 | 0 |
| row arithmetic destination | 64 | 0 | 0 | 0 | 0 | 64 | 0 | 0 | 0 |
| row arithmetic operand | 115 | 0 | 0 | 0 | 0 | 115 | 0 | 0 | 0 |
| row arithmetic operator | 56 | 0 | 0 | 0 | 0 | 56 | 0 | 0 | 0 |
| row comparison destination | 15 | 0 | 0 | 0 | 0 | 15 | 0 | 0 | 0 |
| row comparison operand | 30 | 0 | 0 | 0 | 0 | 30 | 0 | 0 | 0 |
| row comparison operator | 15 | 0 | 0 | 0 | 0 | 15 | 0 | 0 | 0 |
| row line | 33 | 0 | 0 | 0 | 0 | 33 | 0 | 0 | 0 |
| row publication slot | 56 | 0 | 0 | 0 | 0 | 56 | 0 | 0 | 0 |
| start index | 86 | 0 | 0 | 86 | 0 | 0 | 0 | 0 | 0 |
| **Total** | 2160 | 0 | 0 | 1776 | 979 | 384 | 0 | 0 | 0 |

### Supplementary boxed comparison • 1 sites or copies

| Edit | Made | B/U | Full | C | D | O | Unreported | Equivalent | Changed |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| comparison form | 1 | 1 | 1 | 0 | 0 | 0 | 0 | 0 | 0 |
| comparison op | 1 | 1 | 1 | 0 | 0 | 0 | 0 | 0 | 0 |
| comparison operand | 2 | 2 | 2 | 0 | 0 | 0 | 0 | 0 | 0 |
| drop bool | 1 | 1 | 1 | 0 | 0 | 0 | 0 | 0 | 0 |
| drop entry | 1 | 1 | 1 | 0 | 0 | 0 | 0 | 0 | 0 |
| drop goto | 1 | 1 | 1 | 0 | 0 | 0 | 0 | 0 | 0 |
| drop load | 1 | 1 | 1 | 0 | 0 | 0 | 0 | 0 | 0 |
| drop unpack | 1 | 1 | 1 | 0 | 0 | 0 | 0 | 0 | 0 |
| end earlier | 1 | 1 | 1 | 0 | 0 | 0 | 0 | 0 | 0 |
| end later | 1 | 1 | 1 | 0 | 0 | 0 | 0 | 0 | 0 |
| input guard drop | 1 | 1 | 1 | 0 | 0 | 0 | 0 | 0 | 0 |
| input guard duplicate | 1 | 1 | 1 | 0 | 0 | 0 | 0 | 0 | 0 |
| number bool | 1 | 1 | 1 | 0 | 0 | 0 | 0 | 0 | 0 |
| number entry | 1 | 1 | 1 | 0 | 0 | 0 | 0 | 0 | 0 |
| number goto | 1 | 1 | 1 | 0 | 0 | 0 | 0 | 0 | 0 |
| number load | 1 | 1 | 1 | 0 | 0 | 0 | 0 | 0 | 0 |
| number unpack | 1 | 1 | 1 | 0 | 0 | 0 | 0 | 0 | 0 |
| ordinary delete | 3 | 3 | 3 | 0 | 0 | 0 | 0 | 0 | 0 |
| path | 5 | 5 | 5 | 0 | 0 | 0 | 0 | 0 | 0 |
| start earlier | 1 | 1 | 1 | 0 | 0 | 0 | 0 | 0 | 0 |
| start later | 1 | 1 | 1 | 0 | 0 | 0 | 0 | 0 | 0 |
| **Total** | 28 | 28 | 28 | 0 | 0 | 0 | 0 | 0 | 0 |

## All differences beyond renaming

Only C-6-38, f_places, outside f_operations. Source line 104 uses other in [other] and other in [math.nan]. Membership display change d27b686. The two lines below are 2507 and 2514 in both on files (2478 and 2485 off), reviewed first in each pair.

```diff
-    t4 = rt::build_list({t3.get()});
+    t4 = rt::build_tuple({t3.get()});
-    t9 = rt::build_list({t8.get()});
+    t9 = rt::build_tuple({t8.get()});
```

## What I did not reach

No requested gate outstanding. I did not run the original implicit-exec failure, compile malformed plans, rebuild keep-w56, run a concurrent full build with the setting changing, or run the full project suite. The printer and checker dependency inventories are by reading. The environment transition at cache fill was exercised deterministically in isolation. No scheduled CI result was available.
