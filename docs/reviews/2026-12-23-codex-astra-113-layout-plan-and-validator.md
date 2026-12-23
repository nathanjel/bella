# Review of 5245f1b, steps 0 and 1

## 1. Mutations

### An accepted prefix can identify the wrong code object

Ran `PYTHONPATH=. .venv/bin/python val/a113/probe.py`. For the function in `def f(a,b,c): return a`, replacing just `code_path` by `('body',999)` passes. It should fail if the plan certifies origins. No owning module or expected prefix reaches validation/layout.py:124–138,316. The index is local. pipeline/l4/layout.py:96–123 prefixes every occurrence with that path and pipeline/backend/cpp.py:679–685 passes it on to children. This changes no C++ today, but siblings with the same local paths can acquire identical origins. Check the prefix against an independent module traversal before using origins as evidence.

The same probe overrides Step.handover to toggle 1 and passes. This tests a changed implementation, **not an independent data mutation**. In the actual frozen Step (layout.py:42–55) the property is exactly before minus handed. Both inputs are checked (validation/layout.py:93–112), so the only way to change the value in plain data is to change an input. No current printer reads Step. Check the computed property too if it becomes independently stored or implemented differently.

### Slot 1 and True compare equal and name different objects

Ran `change.py` via `PYTHONPATH=. BELLA_CHECK_LAYOUT=on .venv/bin/python val/a113/change.py`. This extra single mutation is outside permutations of the planner's existing integers. No custom types, changes to L2 or second mutation are needed. Python bool is an int subtype. For `collision.py`

```python
def f(tTrue):
    return bool(tTrue)
print(f(0))
```

replace only `p.slots[1] = 1` with `True` in f. Accepted, should reject a malformed slot. Validation/layout.py:75–89,163–175,303–313 sees the same order, set and declarations because True == 1 and True > 0. cpp.py:73–74,283–291,469–471,686,1110–1113 escapes t followed by digits and formats the actual value at use. The user name tTrue is legal. Here is the full changed span from build.to_cpp (`base.cpp`, `mut.cpp`).

```diff
     Ref t1, t2;
     frame.line = 2;
-    t1 = rt::load_global(M, GLOBALS, 2, S_bool);
+    tTrue = rt::load_global(M, GLOBALS, 2, S_bool);
     t2 = Ref::share(tTrue.get());
-    t1 = rt::invoke_moving(t1.release(), {t2.release()}, 0x1, true);
+    t1 = rt::invoke_moving(tTrue.release(), {t2.release()}, 0x1, true);
     frame.returning();
     return std::move(t1);
```

The mutant calls bool on bool instead of zero. Pinned CPython with PYTHONHASHSEED=0 and -P -s printed False. Require exact positive int values for slots and all independently printed numeric references, including declarations and drop tuples, before any equality or ordering checks. This is a checker hole, with no evidence of the current allocator constructing a bool.

### Coverage and barrier check

Ran `PYTHONHASHSEED=0 .venv/bin/python val/a113/run.py` with TMPDIR under val/a113/tmp, bytecode writes disabled, six spawn workers, `go` signalling the start of sweep.py. The workers intercepted L.layout at cpp.py:679, explicitly checked each original with the caller's barriers, kept (code, plan) in memory, and offered each replacement separately to the real check with those barriers. Sources from tools.emitted_text.sources matched all 58 prelude paths, 6 examples and 349 case paths. Used the saved val/emit28.zip type inputs for the 354 matching stems and fresh discovery for the new case. Only the requested source units, not imported modules. C-3-14_comprehension_unpacking.py was refused before any plan (PEP 798 [P2+]). No original InvalidLayout. run.log gives per-file counts. counts*.json and accepted* give counts and accepted sites. Reproduce in a fresh private output directory or retain the go file for immediate mutation after lowering.

Sample one applicable site per kind per code object, not all combinations. The general exchange takes the lowest logical number and the first with a different slot. The separate exchange also tries the last such candidate if distinct and never together in before. Reserved swaps use the nearest co-live number on each side when present. Alias uses a pair in before. Drops use the first eligible list per operation, including Step.unwind, stack, row, loop and scope lists. Declaration moves transfer a physical declaration, leaving logical definitions alone. A hidden pending return is a flag and a generator entry, not a member of Scope.hidden. The per-step test takes a nonempty example where possible, else adds 1 (no fallthrough can become a singleton). Step handover is the method override described above, counted separately from stored data. A view has no editable end. View store/suspend try installing a view on a live read across a same-name Store or yield, view cut puts an actual check argument and corresponding plan barrier just inside a selected top-level view. Some mutants violate multiple invariants, so a refusal need not diagnose the intended one.

Also ran extras.py and target.py outside those counts. The latter specifically removed and moved _subj0, _dec1, _exit1 and swapped both ways in `c+(a<b<c)` and `for i in a: b[i]+=c`. All refused. `return a+(a:=7)` with t1 borrowed is refused, though the reason “view across resume” here means the load was never view-marked (validation/layout.py:214–216,227–229,319). An ordinary while True still gets EndLoop in L2, so the attempted dead else is actually replayed (l2/lower.py:233–239).

### Default check accepts a deleted barrier

Ran target.py. For `return a+b` marked with views, the cut at top-level index 2 removes a from {1:a,2:b}. Restoring that view fails. Removing only the barrier from the counted plan passes check(c,q) and fails check(c,q,{2}) with “resume locations”. The default takes the answer from q at validation/layout.py:127–128,137. This is equivalent for this isolated untyped example, yet unsound evidence of resume positions. A missing interior resume can also change entry_only and put a declaration after a jump (cpp.py:1316–1329). Require the external set, or default to a known empty set for an explicitly unspliced code. The actual checked emitter supplies it at 678–682.

## 2. Independence

By reading validation/layout.py:9–15, the complete L4/backend import list is Body (statement tuple alias), Drops (int/string tuple alias), Layout (data record with methods), Path (field/index tuple alias), all from pipeline.l4.layout. No backend imports, no planning function, no calls to Layout.scope, occurrences, origins or entry_only. No call to order_slots, _temp_slots, _reserved_temps, _method_pairs, _frame_locals, or the generator or region computations. This is independent of the allocation search. It is not a second proof of the underlying L2 semantics.

* The shared foundation is G, wf._Checker, _Loop, _statement_lists, _operands, and resolve.moved_on_use. L4 uses _LiveAtDefs (l4/layout.py:443–487), the checker _Replay (validation/layout.py:51–121). Both use the same flow engine for live sets, control joins, repeated definitions, reverse unpack, and moves (l2/wf.py:265–269,310–353,462–493,538–678). The checker reconstructs handed from operands where the producer takes a set difference. It checks views and bound through wf.code:695–702, views:384ff and bound:355ff, without running the marking passes or lifetimes. Nested codes are skipped by the individual replay and checked on their own emission. Child checks are not recursive guarantees of check(parent).
* The frame formula at 131–136 is effectively the same computation as _frame_locals (l4/layout.py:628ff). The method and reservation predicates at 208–213 repeat the same field tests and reversed-number inequalities as l4/layout.py:565–600, though the gather walks differ. Thus the checker would agree on a missing category of reservation. It compares actual live pairs instead of reproducing the allocator's dependency graph. Unpack order comes from the same wf loop (548–554). The order for ordinary generator definitions is not tested by the non-generator inequality at 87, but identity is required at 336.
* Hidden suffix sorting uses regex vs stripping digits, the same assumption about creation order. _Block aggregates definitions, stores and nested suspensions separately, while the planner repeatedly walks regions. Generator order uses independently constructed rank pairs vs a list of first pushes. The rules share assumptions about frame prefix, finalbody and synthetic names. The checker recomputes expected unwind by decreasing proposed slot number, justified by the live-order proof, not a direct replay of CPython.
* Trust boundaries include the unverified prefix, the two-argument barrier fallback and integer spelling above. The checker permits a subset of L2 views (319) and valid bool choices (189–247,320), not exact optimiser output. Logical-to-physical assignment is a witness subject to constraints. Actual selection of resumes, hidden metadata, logical numbering and holds come from outside. No check derives operand origins, clone counts or the meaning of the computed properties. No separate independently mutable handover exists.

## 3. What cpp.py still decides

### Exception from else reaches finally with an extra owner

Ran `PYTHONPATH=. BELLA_CHECK_LAYOUT=on .venv/bin/python val/a113/edge.py` and pinned CPython on finally_case.py. No mutation. The reduced shape is below with the function called under an outer ZeroDivisionError catch.

```python
class D:
    def __del__(self): print("drop")
def f():
    try: pass
    except: pass
    else:
        @D()
        @(1/0)
        def g(): pass
    finally: print("finally")
```

CPython prints drop, finally, caught. Accepted. The plan has hidden = (_dec1, _dec0) on orelse, empty on the tried body (edge.log). The native catch wraps the whole try/handlers/else but uses only scope(s.body).hidden at cpp.py:1667–1679. The generated edge.cpp:151–156,184–212 has `_dec0 = std::move(t1);`, then `t1 = rt::arith<rt::BinOp::TrueDiv>(Obj::small(1), Obj::small(0));`. The two delete_fast calls are beyond the throw. After frame.arrived the catch goes directly to Handling and the print, with no `_dec0 = rt::none_ref();`. The guard is outside. The same choice existed at HEAD^ cpp.py:1765. This is a real omission in the port's edge coverage even though byte equality preserves it. See l2/lower.py:277–303 for the single combined Try. Validation checks each separate list (170–178,266–296) but constructs a combined finals row only for flat generators. Plan and validate native exceptional cleanup for every incoming part of a finally, including handlers and else. Consume the relevant list before entering the exceptional copy.

### Remaining storage and release decisions, by reading

Line numbers here refer to pipeline/backend/cpp.py at HEAD. These are boundaries of the check. Some are deliberately later work in port-study rows 2–6.

| Lines | Choice still made when printing |
|---|---|
| 73–75,283–291,373–420,421–465,528–554 | Escape names, assign global cells on first mention, allocate constant and interned name storage and emit static declarations. Separate from boxed temporary reuse. |
| 467–505,563–629,683–686 | Resolve slot spellings and view reads, encode public frame entries as twice the frame position plus cell bit or -1, order parameters, derive child paths. The actual frame sequence comes from the plan. |
| 687–745,747–795,2038–2050 | Entry vs body declarations of parameter owners and references, comprehensions, binding, closure indices and cells, guard selection, order of frame guard, StackValues, ret and region declarations, implicit return. pending decides existence only. |
| 810–843,849–887,889–912 | Enumerate planned persistent keys into C++ aliases and indices. Allocate integer slots and exception rows independently. Compose row cleanup before row.clears, or on escape before escape then stack, with finals then conditional ret then loops. Choose none_ref vs empty Ref. No field gives this whole sequence. |
| 914–943,1469–1476 | Yield handoff and sent value assignment or discard, delegation source clear before resume and temporary step owner, return and program-counter changes. |
| 944–1041,1043–1091 | Choose rows and parents, flag and scope placement, move loop suffixes into finals, add final clears and pending return flags only on particular completions, pop handling states, keep and rethrow exception, drop match result on either arm, synthesise named exception store and cleanup. Flat match uses block directly. |
| 1105–1147,1149–1183,1305–1329 | Select braced regions, omit persistent native declarations, place bool and Ref groups relative to typed text and labels, compute introduced labels and permitted external boxed temporaries. Typed joins and direct entries (1189–1303) outside Layout. |
| 85–107,109–196,783–791,1340–1454,1921–1925 | Recognise comparison and range windows, skip materialisations, replay releases on selected paths, introduce taken and counters, propagate counter storage to comprehensions and skip iterator load/delete. Counted hit orders moved arguments descending then callable (1381–1385). |
| 1477–1514,1780–1784,1796–1855 | Select bound check, omitted release, held release or ordinary reset, stores and deletes, move or share, truth and end-test consumption. Unpack declares an auxiliary Ref array, clears the source then moves targets in source order (1496–1503). This differs from the reverse *definition rank* used for destruction. |
| 1515–1596,1598–1641 | Place loop flags in native or generator storage, choose catch boundaries and row attachment, walk nested exits inside out, choose hold drops vs continue, named cleanup, row restoration, direct return vs ret and final jump. Raise uses borrowed operands through the throw. |
| 1643–1766,1768–1776 | Flat vs native from index membership, brace scopes and auxiliary flags. Choose which hidden list to use when, pending return cancellation after final drops, handler state, match result release, binding and synthesised None store/delete on normal, abrupt and exceptional exits. |
| 1861–1866,1883–1886,1897–1905,1926–1962,1997–2006 | Select method helper that may empty the receiver, release call operands and form masks, choose active exception owner for prep_reraise_star, move the comprehension iterator and supply closure/counter arguments. |

No second boxed slot allocator was found. All stored fields consulted by the emitter except code_path have some validation, subject to the equality hole. index is rebuilt including flat Try membership, bound and moves are exact maps. scope(body) and entry_only are trusted derived accessors, including the empty-body default (l4/layout.py:93–98,123–124). No validation proves their implementation or checks the resulting names, declarations, final printed concatenations or helper actions. steps and occurrence enumeration are never consulted by the printer.

### Repeating a moved position can pass both checks and change the mask

Extra boundary probe in edge.py, a changed **L2 input**, outside the plan mutation table. On `f(x)`, after lifetimes change Call.moved from (-1,0) to (-1,0,0). Both wf2 and the checked to_cpp succeeded. The only diff was

```diff
-    t1 = rt::invoke_moving(t1.release(), {t2.release()}, 0x1, true);
+    t1 = rt::invoke_moving(t1.release(), {t2.release()}, 0x2, true);
```

wf.py:323–336 checks each operand occurrence but discards the same live number twice harmlessly. validation/layout.py:100–112,201–202,318 uses a set and equality to the same repeated tuple. cpp.py:1927–1934,1949–1954 uses membership for release and sum for the mask. Reject duplicate move positions in wf2 and require that each mask bit correspond one-to-one to a transferred owner. A duplicate in the plan alone would fail. No evidence that unchanged lifetimes emits duplicates. Native execution of this malformed L2 not run.

## 4. Limits of the claims

By reading, I agree with the explicit exclusions in step1-report (dispatch, helper arguments, handler reachability and typed joins, also inactive-slot emptiness in its closing record). Additional limits matter before using this for ownership elimination.

* The validator checks logical live sets at wf cuts, not an ordered trace of actual owner transitions for all exits. For example `yield from a` has the operand on the failure cut and no separate cut after gen_delegate_to clears it but before gen_delegate_step can raise (cpp.py:923–934, validator:98–116). Method load may empty the receiver and counted range may never materialise iterator owners. Logical live is an upper bound on occupied locations in these examples. Require distinct cuts or explicit conditional ownership before assuming a count exists. This is a limitation by reading, not an observed miscompile of yield from.
* No independent checks of origin identity or coverage, equality vs textual name identity, accessor implementations, composition of cleanup lists, actual release sites and auxiliary declaration scopes. The combined native finally example is a concrete missing check. The duplicate mask illustrates a limitation of a shared wf premise. A skipped loop else has textual checks but no per-definition replay if no EndLoop reaches it (wf.py:588–595). Step coverage is replay.seen, not all textual statements (validation/layout.py:340–342).
* docs/emitter.md:90–113 and design.md:529 match the implementation for per-code planning after selection, before/after call cuts, sorted declarations, special order constraints, distinct generator numbering and tested status (l4/layout.py:154–178). The registered one-argument layout_pass has no actual resumes or prefix. The emitter invokes layout directly. Neither document should imply that the plan supplies the complete drops at every edge. “A bad plan stops compilation” applies only to violations the checker detects in checked lowering. Byte equality is an empirical gate within a configuration, not a proof. I did not rerun the author's original before-image comparison.
* emitter.md:114–130,193–209,283–314,622–642 describe real checks or emission choices for views, bound, bool definitions and uses, stack guards, pending returns, loops and generator rows. Qualify “gets a catch” for folded yielding loops, and “each generator temporary has its own slot” for native non-suspending subregions. The latter have distinct numbers, not necessarily saved elements. The generator ordering puts finalbody synthetic pushes as well as holds above ret. Inactive emptiness, nesting and D-10 are relied on. A held release uses release_held, views and bools emit no release. The general descriptions at 78–79 (one statement each) and 264–269 (every catch starts with arrived) do not literally hold for fused windows and cleanup-only catch-all blocks (cpp.py:1380–1388,1401–1454,1550–1556,1690–1695,1753–1756). The new plan checks none of those expansions. This audit concerns the step's documented rules, not unrelated runtime facilities in these chapters.

## 5. Text gate

Ran `PYTHONPATH=. BELLA_JOBS=1 BELLA_ORACLE=off PYTHONHASHSEED=0 .venv/bin/python val/a113/text_test.py` with private sources, real spawn and tools.emitted_text.main (tool.log). Two false greens.

### One refusal stops all later own modules

x.py is `import b` followed by `xs = [*x for x in []]`. Save discovers b and records it in inputs/x.json. Changing b.py from print(2) to print(3) and replaying yields the same Unsupported PEP 798 refusal, “2 entries, 0 archive differences”, exit 0. No own/b text was compared. An independent replay fixture with a successful main, then a.py containing `if :`, then b.py also gives zero (3 entries), though to_cpp on b changes (print(1) to print(2)). tools/emitted_text.py:49–69 catches around the whole job. This is a coverage gap even with a genuine save, not loss of a previously present key. Record success or refusal per discovered unit, keyed by context and module, and continue the other lowerings. Report discovery failure separately when the set is unknowable. The author’s gate covers fewer units whenever an early lowering refuses.

### Duplicate ZIP members silently collapse

With x.py containing pass, archive inputs/x.json plus two case/x.cpp members, changed bytes first and correct bytes last, replay says “2 entries, 0 archive differences” and exits 0. There are three members. The warning in tool.log is from creating the test archive. Lines 27–33 read by string (last member wins), 83 and 111 collapse names to sets. Line 93 checks current names only. Reject duplicate archive names before reading any inputs, and enforce unique produced names without relying on assert. This requires an anomalous archive, unlike the refusal case.

### What the gate does catch

By reading lines 27–38,72–115, ordinary unique entries are compared as bytes before the shortened display diff. A last newline change counts. Refusal type name and full str(exc) compare exactly, only the console summary truncates. No exception attributes beyond that string, site of failure or traceback are compared. A worker exception outside the three refusal families propagates from consuming map, including InvalidLayout. There is no ordinary result-dropping path in ProcessPoolExecutor.map. No separate source-result cardinality or minimum-key assertion exists. A newly empty result fails if it loses any saved key. Added and removed keys fail in either direction. A missing replay input triggers discovery, then a newly emitted input key is an addition. A changed import closure with unchanged saved inputs need not be discovered by replay, by design. Use check for that. Committed example drift is only reported, as documented at docs/emitter.md:476–489. iter_cases(None) is actually C or X initial (conformance/harness.py:222–225). Current selection matched the requested sets.

By reading tools/tests/test_emitted_text.py:14–45, the five replay corruptions are missing last newline, absent saved member, extra saved member, other unit bytes and altered SyntaxError text. The test does not plant duplicate members, a partial job, early/later own-module refusals, changes to input records, changes in discovery vs replay, multiple contexts, worker exception or missing worker result, prelude or committed-example drift, or check-mode damage. Its unmodified self-test was not run because it creates its directory at the repository root.

## 6. Build keys, failure propagation and cost

Ran `PYTHONPATH=. PYTHONHASHSEED=0 .venv/bin/python val/a113/keys.py` (keys.log, private BUILD). With an unchecked cache first, switched to on in the same process, planted InvalidLayout and observed it propagate for each cold checked lowering. Removed the plant, compared the texts and counted calls. The ordinary and annotation sources were `def f(x: int) -> int: return x+1`. The real prelude was _string.py.

| Unit | Checked cold calls | Checked warm calls | Unchecked and checked keys |
|---|---:|---:|---|
| lowered_unit | 3 | 0 | 5b6f5da2b043b7f6 vs eff46755efbe8f65, as an unordered pair |
| annotate_entries | 2 | 0 | b8b95e7bd651e9f2 vs 2061810cfb13ee37, unordered |
| _lower_prelude | 20 | 0 | 6b68ae3c21d940f6 vs 17180587134aa894, unordered |
| to_cpp for main | 3 | 3 | fresh |

build.py:456–470 appends a marker outside the cached source tuple, which includes validation sources. It reaches 336–351,393–398 and 542–570. The main at 1167 is fresh. Checked warm reuse is intentional. The stored entries are trusted, no rechecking of manually changed cache contents. Writes follow success (357–366,423–428,566–571). Prelude pool results are consumed (583–588). No stale unchecked hit found. No key required for validation is missing under a stable on setting. The switch is absent from SWITCHES and SWITCH_NAMES (1273–1284), contrary to the study's common-switch convention. _ways, last pointer and link key were identical, as expected for identical text (1266–1302). Object/member keys depend on content, and link reuse comes after lowering (1067–1074,1210–1218). A binary or pointer alone does not establish that checking ran.

### Misspelt checking mode silently bypasses validation

For `pass` with a checker planted to fail, BELLA_CHECK_LAYOUT=ON produced 1107 bytes and no error. cpp.py:680 and build.py:459 only compare to literal lowercase on, while 1375–1380 validates only the other switches. Prefer one strict on/off reader shared by lowering keys and the printer, default off, included in switch testing with its different default. This is not a bypass of a correctly set on.

### Checker recursion failure is classified as a source refusal

Injected RecursionError from check on `pass`. Got Unsupported “a chain of operators, calls or branches too long for the compiler's passes” (build.py:280–296). This is a fault-injection result, no naturally overflowing validator found. It should report an internal checking failure. By reading, staged compile/exec can turn that into a declined entry at 758–762,812–816, and emitted_text.py:67 can record it as a refusal. Isolate validator exceptions before translating source depth errors. InvalidLayout itself does not match these catches or the CLI refusal tuple at 1385.

One small cost measurement with process_time on untyped-input build.to_cpp for pipeline/examples/fib.py, six alternating off/on batches of ten, dropping the first pair. Median CPU per call 26.86 ms off and 31.02 ms on, about +15.5%. No claim about full build overhead. keys.py also confirmed byte equality with a changed prefix and overridden handover on a sample identity function.

### Additional checks while the native jobs queued

* Ran checks.py, the eight Python-only tests in validation/tests/test_layout_plan.py preceding its large emission test, plus the pass evidence check. All passed. ladder() after those imports gives 25 registered entries, all tested, including layout. The historical phase-1 count in design.md:522 should not be used as today's registry size.
* Ran `PYTHONPATH=. BELLA_CHECK_LAYOUT=on .venv/bin/python val/a113/dead.py` to test the unreachable-else boundary. This is a separate constructed checked L2 example. Start with `while True: break` and `else: a+b`, change the lowered test's false arm EndLoop to Break before wf, then swap t2 and t3 in the plan. Accepted and equivalent. The two loads change names and the add and resets follow them (dead.log). Neither loop arm sets ended1, so that entire block is unreachable. Aliasing those slots instead is refused due to the surplus declaration. No reachable pair was established by this example.
* The input counts in run.log are 6,225 prelude, 25 example and 17,464 case plans, 783,841 reached step entries in total. The sweep had no accepted plain field edits. The computed-property test is equivalent for all sampled plans by absence of printer reads, regardless of which element is toggled. It would be bad input to a future consumer of that property. The extra True substitution, which was accepted, is outside the sweep's integer exchanges.

### Native confirmation of the accepted mutation

Ran `BELLA_ORACLE=off PYTHONHASHSEED=0 .venv/bin/python val/a113/native.py TAG val/a113/collision.py` for base and mut. native.py runs val/wbuild.py with its normal slot lock via runpy, redirects BUILD under val/a113/tmp using symlinks to reuse existing immutable cache files, disables previous-binary removal and installs change.py for mut. The mut hook itself calls check with the actual barriers before returning the damaged plan. The native jobs use ordinary cached dependencies. The isolated comparisons above used BELLA_CHECK_LAYOUT=on. The C++ files from the native builds compare byte-for-byte equal to base.cpp and mut.cpp respectively (cmp). Both ran again with PYTHONHASHSEED=0.

| collision.py | stdout | Result |
|---|---|---|
| CPython 3.15.2 -P -s | False | reference |
| collision-base | False | agrees |
| collision-mut | True | **wrong** |

This reproduces observable breakage with just one slot value changed, with a successful validation verdict. No interpreter or runtime code was modified.

### Native confirmation of the missing drop

Third and last build, same wrapper with TAG edge and finally_case.py, no mutation. cmp matched edge.cpp from checked emission with finally_case-edge.cpp kept by the build. With PYTHONHASHSEED=0, pinned CPython -P -s printed `drop → finally → caught` and the compiled program printed **`finally → drop → caught`**, one word per line. This confirms the live extra owner described in section 3. Neither byte equality nor validating each list separately detects it.

## Mutation results

Counts are validator calls on changed plans, one candidate of each available kind per plan. A site may exercise more than one test in separate calls. Equivalent here means equivalent for current emitted code, even when future evidence would be wrong. The handover row is implementation fault injection. There is no independent handover field. The sweep total excludes the supplementary fixtures below.

| Kind | Made | Refused | Accepted | Equivalent | Wrong |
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
| step handover | 23714 | 0 | 23714 | 23714 | 0 |
| step success | 23714 | 23714 | 0 | 0 | 0 |
| step unwind | 23714 | 23714 | 0 | 0 | 0 |
| swap | 21006 | 21006 | 0 | 0 | 0 |
| unpack | 699 | 699 | 0 | 0 | 0 |
| view cut | 3140 | 3140 | 0 | 0 | 0 |
| view store | 97 | 97 | 0 | 0 | 0 |
| view suspend | 90 | 90 | 0 | 0 | 0 |
| **Corpus total** | **389940** | **366226** | **23714** | **23714** | **0** |

Selected additional single-plan probes, separate from the corpus. The last two use a constructed unreachable L2 arm. The omitted barrier test uses the default API. The unmutated finally defect and duplicate-move L2 probe cannot be counted as plan mutations.

| Kind | Made | Refused | Accepted | Equivalent | Wrong |
|---|---:|---:|---:|---:|---:|
| Prefix replaced | 1 | 0 | 1 | 1 | 0 |
| Physical slot 1 replaced by True | 1 | 0 | 1 | 0 | 1 |
| Barrier removed, no external set | 1 | 0 | 1 | 1 | 0 |
| Barrier removed, external set supplied | 1 | 1 | 0 | 0 | 0 |
| Reinstate view over supplied resume | 1 | 1 | 0 | 0 | 0 |
| Match subject remove / move | 2 | 2 | 0 | 0 | 0 |
| Decorator remove / move | 2 | 2 | 0 | 0 | 0 |
| With exit remove / move | 2 | 2 | 0 | 0 | 0 |
| Reserved operands up / down | 4 | 4 | 0 | 0 | 0 |
| Dead swap | 1 | 0 | 1 | 1 | 0 |
| Dead alias | 1 | 1 | 0 | 0 | 0 |

**What agreed.** No baseline plan was rejected. All sampled stored-data changes in the specified corpus sweep were refused with the emitter's external facts. The allocator and replay are separate, with shared L2 premises. Checked and unchecked lowering keys separated in all three caches. Ordinary InvalidLayout failures propagated. All three native texts agreed with their direct checked emissions.

**What I did not reach.** No exhaustive enumeration of all sites or pairs, imported closures, full switch matrix, fresh full oracle, before/after archive replay of HEAD^, full suite, native corpus or proof of CPython equivalence. The sweep uses the existing type snapshot where available. Three builds only. The stock allocator was not observed producing the bool corruption. The native finally error predates the port and remains unprotected. I would require canonical slot checks and a checked model of the complete exceptional edge before relying on these plans to remove reference counts.
