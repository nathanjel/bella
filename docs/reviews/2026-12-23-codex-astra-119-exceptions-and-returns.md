# Bella step 5 review

I tested 7d54e8d2753bd35d8fe60c65eb4bdffe5c2fb358 in this worktree with .venv CPython 3.15.2. The first five prelude units through the checking build produced 682 accepted control plans. No compiler edits.

## 1. Production records

From the repository root, source `val/a119/env.sh` and run `.venv/bin/python val/a119/run.py`. The scripts here adapt val/prev-a117. Six spawned workers use tools.emitted_text with fresh inputs, including each own import in its program context. Each checks the original and keeps it with the original inputs in memory. counts.py walks the L2 lists, counting protection relative to the enclosing loop for loop transfers. It counts final copies and dispatch arms in the actual table. trial.py starts each edit from the accepted plan and calls validation.control.check. As in the preceding review the unit of sampling is one unequal edit per applicable kind per code object. Equal values are skipped except deliberate type changes. Only InvalidControl counts as a report.

A typed match has a `matches` operand and one shared clear before branching (cpp.py 1224–1225, 1331–1333). Removing the clear on only one outcome cannot be represented. I removed the common clear and separately removed the operand. A binding has one event so no internal permutation exists. For each of bind, normal and failure I substituted each of the other two routes one field at a time. Site exchanges are tested both by changing either origin and by exchanging the pair. For a target I preferred a different ABI row in the same code, then a different row in another code in that worker. The table separates those cases. A copy bit change moves the key, replacing a colliding destination if present. I also change each final origin in place so the old key set alone cannot decide the result.

### Census

414 source jobs yielded 821 entries and 464 C++ units. The prelude group gave 6,218 code objects, six examples gave 25 and 350 cases including imports gave 17,651. The sole refusal was C-3-14 (PEP 798). Of 23,894 original control plans 403 were generators and 23,491 had native records.

| Count | Observed | Step 5 |
|---|---:|---:|
| L2 tries | 1,552 | 1,552 |
| Handlers | 1,333 | 1,333 |
| Named | 742 | 742 |
| Normal copies | 302 | 302 |
| Exceptional copies | 302 | 302 |
| Protected returns | 471 | 471 |
| Protected breaks | 6 | 6 |
| Protected continues | 10 | 10 |
| Protected raises | 542 | 542 |
| Loop cleanup catches | 80 | 80 |
| PREP_RERAISE_STAR | 16 | 16 |

There are 1,554 Protected sites after expanding copies. 48 functions use pending storage, 10,475 plans are marked and 2,117 plans have nonempty fall. The dispatchers have 54 return, 4 break and 5 continue arms. No dispatch for exhaustion or looking break occurred.

summary.py checked the job multiset against sources(). All 57 runtime/prelude files were included, along with pipeline/staging/annotate_rt.py. See census.log, run.log and counts0–5.json. **317,920 of 317,920 edits reported**, no unexpected errors. There is no accepted production edit to classify, diff or build. Independently of these totals, supplement.py applied 349 edits of 94 kinds on nine examples, all reported (trialS.json). These include the absent production cases of a star in a final copy and a missing implicit mark. For the latter I supplied falling-through L2 by stripping the frontend's terminal return and recomputing layout, operations and control, as in test_marks.

## 2. Simulation and small plans

By reading validation/control.py, with executed examples from rules.py (rules2.log). Line references in this section are to that checker unless qualified. Every base plan passed before editing.

| Comparison | Independent work and inputs |
|---|---|
| Shapes, guards, fall, declarations, coverage | 324–355, 393–414. Exact grammar first. Use Entry.marked if present. Otherwise use switches, visibility, kind, layout.stack and a scan of L2 lists for tries. Reconstruct fall using G.falls_through and reverse each layout scope's Refs. Compare pending with layout.pending and separately with existence of reason 1. Check all six key sets, including dead lists. |
| Lexical state | 359–369, 409–410, 434–440. Start at escape with layout.stack, empty normal exits, no copy bits and no active handler. A scope prepends destruction to both continuations. Compare unwind for every list, then read that checked route to rank clears. Branches inherit state. |
| Throw before a result | 416–461, 484–486. A raise or helper marked potentially throwing uses Step.unwind if the step exists. Use slots and destination Step.before from layout. Keep survivors out of the first-clear map, require increasing first ranks for the other logical values. Only integer slots in destroy and loop events contribute. Derive bare, explicit or caused raise from L2 and compare its entire suffix. |
| Loop | 465–479, 510–523. Derive looking from L2 exits, looks and absence of any cold copy. Take exceptional cleanup from checked layout, add the catch to body errors only. Push the loop on exits for body, restore outer state for else. Continue keeps holds. Other exits drop L2 holds via layout slots, return continues outwards. Only exhaustion with else sets exhausted, only a hot looking break sets look. |
| Jumps | 490–535. Compute reason 1/2/3/4/5 for return/break/continue/end/looking break. Build explicit writes and accumulate implicit pop/destruction separately. Compare the concatenation at each actual transfer. Save once for return crossing any finally. At each goto record the reason, look up the proposed dispatch route and restart the two accumulators. Compare that route against the next independently computed segment. Require take at the end or mark if needed and direct return. |
| Try and match | 554–595. Wrap all parts in the final destination if present. Substitute handlers only for body errors. Visit else in the surrounding state and check success gating. Reconstruct arrival, layout clears, optional raised and Handling plus the preserving unmatched rethrow. Chain errors include pop and earlier match scopes. Check match slot from L2 type and layout, its destructor membership and the shared clear. |
| Name and star | 445–447, 537–552, 595–606. Derive owner from current handler and STAR helper. Check the synthetic target through ordinary Store/Delete validation after verifying caught and substituting a constant. Check bind, reachable normal removal via G.falls_through, and failure including layout.before_delete. Add removal to jumps and failure sequence to errors. |
| Finally | 607–625. Compare dispatch keys in sorted derived reason order. Check exceptional arrival, combined layout clears, Handling and rethrow. Both copies use outside boundaries. Cold appends True, adds pop and clears the active star owner. Warm appends False and adds hidden cleanup, conditional cancellation and throw to its error continuation only for reason 1. Check origins exactly, then walk both bodies. |

### Hand changes and decisions

Sources below are bodies of `def f(a,b,c)`. The log gives full paths, copies and unedited event lists.

| Input or structure | Edit and actual decision |
|---|---|
| `try: a()` with `except b()` then bare except | Send a throwing match back to this try or its second clause. Both InvalidControl 439. It must leave the match scope and Handling and propagate out. |
| `try: return a` with `finally: raise b` | Leave ret held by dropping conditional cancellation, InvalidControl 620. Removing it in the warm unwind alone fails 439. |
| Outer for, try calling b, finally containing `for y in c: break` | Redirect inner break to outer loop, InvalidControl 522 in each copy. Redirecting the break used to implement iteration end fails there too. |
| `for x in a` with `try: b()` and `except ValueError as e: continue` | Remove both unbind and delete, InvalidControl 522. The loop retains its iterator while the handler loses its name. |
| `with a, b: raise c` | Original with hidden clears between arrival and Handling accepted. Moving the clears before arrival or after Handling fails 576 at each of four applicable catches. |
| Return a under three nested try/finally statements calling b, b, c | Save, goto inner(1), then inner arm goes to middle(1), middle goes to outer(1), outer takes ret. At each transfer the exited body is destroyed. Skipping middle or taking at middle fails 504, none at outer fails 535. |
| `try: a()` with `except* ValueError: raise` | STAR at body/1/handlers/0/body/37 uses body/1. Another real catch fails 413. |
| Try containing for/else, inner try with conditional break and finally | The end edge clears slot 2, sets exhausted and breaks. The explicit break goes via reason 2 to inner finally then clears slot 2 and breaks. The enclosing finally follows the loop and guarded else. Removing exhausted or adding it to the break arm fails 522. |

### Finding A. Outside D-10, a loop exit can cause a checker exception

Small input tested with both break and continue (rules2.log).

```python
def f(a):
    while True:
        try: pass
        finally: break
```

Normal source correctly gets DialectError at pipeline/l1/frontend.py 243–265, 3312. To test the L2 premise I disabled only check_finally for a second lowering in memory. wf2, layout and operations allowed it. Control raised KeyError for `(('body', 1), (True,))` at 511, wrapped as RuntimeError by cpp.py 557. The outer loop was registered with no copy bit at 466. Line 499 uses the inner copy bits for all destinations. With `try: pass` and `finally: return` in the same function and no loop, the out-of-dialect plan instead passed at 531–535.

D-10 is a frontend premise. If checking such L2, explicitly reject a return or transfer crossing a finalbody boundary with InvalidControl before destination lookup. Local transfers inside a finalbody remain legal. This finding does not affect a source admitted by D-10.

## 3. Independence

By reading, plus fields.py's AST inventory in fields.log. At validation/control.py 12–17, 324–355 and 359–625 the native path takes the following names.

* L4 control as C supplies Plan, Inputs, Native, Event and the Route and Site aliases. These are data, including constructor defaults and generated equality. Body and Path from layout are aliases. Arg and H from operations supply an operand record and the helper enumeration with effect contracts including H.STAR. The checker uses no L4 selection function, reason constant, _Native method, supported_constant or binding builder.
* L2 grammar as G supplies Stmt, If, IfEnd, Loop, Break, Continue, EndLoop, Try, Return, Raise, Temp, NameRef, Const, Store and Delete as data classes or types. G.falls_through is **shared logic**, including its use of leaves_by (grammar.py 544–576). Both sides use it for implicit exits and reachable handler deletion (planner 557, 687 and checker 401, 600). wf._statement_lists (wf.py 101) enumerates lists for the checker’s try scan. The planner tests layout.native instead. The earlier block check also uses wf._mentions and moved_on_use from resolve, for counting and handoff, outside the new simulation.
* No direct L3 or backend import. Entry and Fragment arrive through Inputs. Validation additionally uses joins._exact and InvalidJoin (joins.py 38–72) and operations._same, _verify and InvalidOperation (operations.py 20–41, 57–150). These are checking routines. Arg is a named tuple, so the specific operand comparison in operations matters in addition to the grammar check.

No native field is simply accepted as its own specification. The walk reads already compared marked, unwind and destroy, and uses a proposed dispatch arm as the **next route to test**. Expectations for marks can come directly from Entry (validation/joins.py 496–498). Stack, slot assignment, scope membership, hidden lists, loop cleanup, pending declaration and lifetime cuts come from layout (validation/layout.py 117, 269, 356, 385–413, 422). The interpretation of a helper's ability to raise comes from its contract.

**Further limits.** The checker verifies a structured description. It does not propagate an actual pending value, reason-zero state, handler stack or per-slot contents through a control-flow graph. It relies on C++ lexical scope, helper effects and the template to implement the same transitions. It checks each explicit jump segment even when a finally always raises. A missing Step skips the live-rank test. Rank checks only concern raising rows and raises, and only integer slots. The test for exception_matches is destructor membership plus route structure, without a separate operation cut at the helper. No synthetic failure walk for binding, removal, poll, rethrow or cancellation itself. Hidden-drop order and order between explicit writes and implicit scope exits are structural comparisons. They do not reconstruct CPython's stack or of which exception a finaliser sees. D-10 and shared reachability are premises. These limits matter before relying on the plan for the wider transformations in port-study section 4.

## 4. What still belongs to cpp.py

By reading. Field references were inventoried with fields.py, then followed through whole-record equality and helper calls.

| cpp.py | Decision still made there | Constraint in validation/control.py |
|---|---|---|
| 514–562, 580–612, 625–665 | Assemble context and visibility, select generator, wrapper, frame, stack guard and pending storage placement. Handle unsupported coroutine path, typed vs boxed entry and implicit exit placement. | 324–355, 393–414 constrain native presence, marked, pending, fall and stack events. Wrapper policy is external. |
| 765–767, 972–978, 997–1010, 1021–1050 | Map hidden clears to None and numbered clears to empty Ref. Select declaration sites and C++ scopes. Pair L2 statements with copy bits and prefer native jumps over the older Jump node. | 235–321, 406–412, 434–439, 482–535. Native.destroy and unwind are witnesses. No direct rendering of either table. |
| 1155–1206 | Allocate loop flags, surround loop and increment with a catch-all for nonempty cleanup, rethrow, place look and guarded else. | 265–304, 465–480, 510–523 constrain cleanup, looking, turn and exit flags. |
| 1208–1266, 1598–1602 | Select concrete operations for events. Skip implicit events. Render return value by moving temp or sharing constant. Read raise operands from L2, stop at raise. Select caught value vs None and preserving vs C++ rethrow. | Route comparisons 405, 439, 486, 504, 522, 535, 576, 591–602, 613–620 constrain kind, path, drops and reason together. In particular no explicit read of e.reason is needed by the checker. Target rows checked 537–552. |
| 1268–1320 | Allocate flags and labels, initialize reason zero, put handler catch around body only, put else under !raised, place both final copies and their nested scopes, restore copy state, conditionally wrap warm body in catch-all and print independent dispatch tests. | 554–579, 607–625 and 503–509 constrain catch, otherwise, normal, exceptional, final, rethrow, cancel and dispatch. Only the bits of the site are used to print the L2 finalbody. |
| 1322–1346 | Choose clause by path index, nest each next match in the false arm, bind before protected handler body, wrap only when failure exists and place normal removal after body. | 569–606 cover handler count and order, unmatched, path, match, bind, failure and normal. |
| 1284, 1364–1365, 1632–1639 | Map catch paths to actual exception names and supply STAR's original. | 413, 445–447, 579, 615 constrain owner including cold reset. |

I found no unconstrained native record field read by the printer. For example, the checker even constrains the unused path half of a final origin. Actual placement of Handling, the braces that implement pop/destruction, and the timing of a name's removal relative to Handling are still decisions of this template. The older 1417–1585 transfer and try code remains for generators.

## 5. Printed results

generate.py instantiates pipeline/tests/completions.txt via program_text(), then adds eight small probes and 2,295 labelled rows (51 function/part pairs × 3 modes × 15 reasons, over 22 functions). I adapted the block generator and finaliser probes from prev-a117. The modes keep a rebound target, delete it explicitly, or run inside an ambient AssertionError. For shapes without a target the first two are repeated controls. The rows cover fall, return, break, continue, locally handled error, error caught outside, escape, throwing match, bare raise, explicit cause, cancellation at two depths, recovery inside finally, groups and a ValueError for local matching. Some combinations intentionally coincide, for example cancellation without a final body is an ordinary return. The star clauses use only legal exits, with loop transfers and returns in the protected body and else. The loops variant inserts loops in body, handler, else and finally. With variants include suppression. Each added point prints the type and value of sys.exception(), or its type in the small probes. I also used the program's argument mode for actual process-level uncaught exceptions.

Commands from the root after sourcing val/a119/env.sh were `.venv/bin/python val/a119/generate.py`, `.venv/bin/python -P -s val/a119/matrix.py`, `.venv/bin/python pipeline/l2/run.py val/a119/matrix.py` and `BELLA_ORACLE=off .venv/bin/python val/wbuild.py a119 val/a119/matrix.py`. Hash seed zero and layout checking on. ref.log reproduced byte for byte in ref.repeat. The CPython and eval2 runs exited zero with empty stderr. parent.py loaded the three previous production modules from HEAD^ in a separate Python process with checking on. Its matrix C++ and the checked HEAD preview are byte-identical (608,089 bytes). There was no second build.

### Eval2 results

The 226 base lines agree. Of the 2,295 added rows 1,121 agree exactly, 1,053 have the same event labels with changed exception state, and 121 differ in the events present within row boundaries (compare.eval, eval.diff). The latter comprise 120 star rows and the last row, which collects delayed output after its end marker. Both files have 37,386 lines. See compare.py for the grouping rule. Each difference below is an observation about programs accepted by the pipeline, separate from detection of edits.

### Finding B. Eval2 exposes the propagating exception during cleanup

Use `import sys` and this common observer (matrix.py 183–185).

```python
class Watch:
    def __del__(self):
        print("drop", type(sys.exception()).__name__)
```

Each example is a function body, called under a catch in matrix.py 201–227. These are the differing finaliser lines.

| Small input | CPython | Eval2 |
|---|---|---|
| `for i in (0, Watch()): raise ValueError` | drop NoneType | drop ValueError |
| `try: raise ValueError` then `except (Watch(), 1/0)[1]: pass` | drop ValueError | drop ZeroDivisionError |
| `try: raise ValueError` then `except ValueError as e: e = Watch()` followed inside that clause by `raise KeyError` | drop ValueError | drop KeyError |
| `with T("a"): raise ValueError("v")` using matrix.py's manager | -a NoneType None | -a ValueError v |

pipeline/l2/eval2.py 619–627, 821–844, 892–898, 913–928 generates host except/finally cleanup. In the failure cases these blocks see the newly propagating exception. The name deletion case on a successful exit is distinct, discussed below. Unwinding a temporary can run Python. Preserve the previously handled exception at the point where CPython drops that temporary.

### Finding C. Eval2 keeps the original exception's frame after except*

Small standalone reproduction in delay.py, run with CPython and eval2.

```python
class D:
    def __del__(self): print("drop")

def f():
    x = D()
    try: raise ValueError
    except* KeyError: pass

try: f()
except ValueError: pass
print("done")
```

CPython prints `drop` then `done`. Eval2 prints `done` then `drop`. observe.py found one retained exception with f's traceback and x in its locals. After releasing the probe's references, clearing the evaluator's _HANDLED in that test process immediately printed drop (observe.log). eval2.py 335 calls eval1._restore. pipeline/l1/eval1.py 1750–1776 transfers a strong reference from _PUT_BACK into _HANDLED and looks it up without removing it. Bookkeeping for a temporary handled exception must release the traceback when the handling operation ends. No overridden group derive or intentional user cycle here. Standalone delay.py native build not run.

### Native results

The single checked binary exited zero, with 37,386 stdout lines and no stderr. The exact emitted file matrix-a119.cpp also matches matrix.parent.cpp and matrix.preview.cpp, SHA256 `065b9eb666dd525dd3899e1a93f7d2624fe8f45ee3e380d163a80bead0c9dce8`. Thus the following native differences predate this port. Step 5 codifies some of them as required plan order.

The 226 base lines agree. **2,066 of 2,295 new rows match CPython.** All 229 other rows have identical event labels in identical order. The differences are entirely in the handled exception printed by finalisers. The counts below are disjoint (out.diff, compare.out and check.log).

| Differing finaliser in a row | Rows |
|---|---:|
| Rebound handler name alone | 106 |
| Iterator alone | 55 |
| Both | 20 |
| Single manager | 17 |
| Three managers, all three | 17 |
| Conditional manager on non-suppressed errors | 14 |

The reductions below use the Watch class above. The three compact variants together in reduced.py were run with CPython and eval2 and emitted with checking, with disassembly in reduced.dis. Native execution is from the indicated corresponding rows of matrix.py, including the eight small probes. I did not compile a second file.

### Finding D. Successful handler cleanup releases the rebound name before restoring the previous exception

```python
def named():
    try: raise ValueError
    except ValueError as e: e = Watch()
named()
```

CPython prints `drop NoneType`. Compiled and eval2 print `drop ValueError`. This is the SMALL named probe in matrix.py 187–189. The same difference occurs on return (195–199) and continue (211–216). With an ambient AssertionError, `case_except_named handler ambient fall` prints `-binding AssertionError ambient` in CPython and `-binding ValueError body` compiled. Explicit deletion in the body correctly sees ValueError. Raising KeyError from that body also correctly drops the target under ValueError compiled, unlike eval2.

CPython's POP_EXCEPT precedes STORE_FAST None and DELETE_FAST on success (observe.log). pipeline/l4/control.py 663–687 puts unbind and delete in the inline sequence, with pop implicit. Lines 566–593 concatenate all explicit actions before the implicit ones. validation/control.py 500–501, 524–535 and 599–603 accept that order. pop.py tried moving pop ahead of removal on fall, return, continue and break. The checker refused each attempt (pop.log). cpp.py 1220–1232 and 1322–1346 print the cleanup within the catch. matrix-a119.cpp 2817, 2836–2842 shows the Handling guard alive during assignment. See also 2907, 2923–2925 and 3047, 3063–3065. runtime/src/core.cpp 1480–1488 restores the stack only in the destructor. eval2.py 908–928 places the cleanup in a finally inside its host handler.

On successful handler exit restore the enclosing handled exception before releasing the rebound name. Keep the exceptional removal case distinct. A checker for CPython semantics should distinguish those two orders.

### Finding E. Break and return from a handler clear the enclosing iterator under the handler

```python
def loop():
    for _ in (0, Watch()):
        try: raise ValueError
        except: break
loop()
```

CPython and eval2 give `drop NoneType` for this reduction. The checked emitted text (reduced.cpp 283, 300–306, by reading) clears t3 before leaving Handling. The compiled `case_bare handler bound break` row (matrix.py 895–916) prints `-iteration ValueError body` against CPython's `-iteration NoneType None`. Likewise for return. No name binding is needed. Under ambient handling, CPython prints `-iteration AssertionError ambient` instead. Continue keeps the iterator. A finally between the inner handler and the loop can separate these actions, as in case_combined.

CPython pops the handled exception before discarding the iterator (reduced.dis). pipeline/l4/control.py 566–593 collects pop for later but emits clear immediately. validation/control.py 510–525, 535 checks that same order. cpp.py 1214–1219 skips pop and prints clear. matrix-a119.cpp 10941, 11028, 11052–11054, 11074–11075 clears the iterator within Handling. Cleanup of a scope outside a handler must see the exception state after leaving the handler. Placing every implicit action after every explicit action loses this distinction.

### Finding F. A non-suppressing with releases its saved exit under the propagating exception

```python
class W(Watch):
    def __enter__(self): pass
    def __exit__(self, *args): pass

try:
    with W(): raise ValueError
except ValueError: pass
```

The version with Watch's method directly on W is in reduced.py. In the actual SMALL on_with probe (matrix.py 104–115, 218–219), all three print `exit-a ValueError v`. The next line is `-a NoneType None` on CPython and `-a ValueError v` compiled and in eval2. For three managers the same discrepancy repeats in order c, b, a. A truthy suppression of LookupError in the suppress case agrees compiled.

pipeline/l1/frontend.py 1975–1988 retains the saved exit until a synthetic finally. After a false result that finally runs in the exceptional copy with Handling. The original handler rethrows at matrix-a119.cpp 3182–3184. Its enclosing catch creates h11 at 3202 before the assignment to _exit19 at 3216. cpp.py 1295–1305 and validation/control.py 613–617 agree on this exceptional-copy structure. The layout clears just before h11 at 3200–3201 do not include the saved exit. This is a distinction between the L2 expansion and CPython. The checked arrival list matches layout. Keep the manager through the exceptional exit call and its truth test, then release the saved callable under the prior handled exception when propagation resumes.

### Process-level propagation

uncaught.py ran the same file with one function selector per process under all three engines. All 21 uncaught ArithmeticErrors gave status 1 and the same last stderr line `ArithmeticError: escape`. The bare catch swallowed the error and exited zero on all three. I corrected an initial assertion that expected 1 even for the bare catch and reanalysed the saved streams. Excluding the common 249-line test prefix (which already contains the separate small probes), native agreed on stdout for 19 of 22 selectors. Only the three with forms differed. Eval2 agreed for the bare catch alone. The *.uncaught files retain complete stdout and stderr. Traceback text beyond the last line was not scored.

## Edit tables

Totals count distinct edits per kind per code object. Equivalent and text changes subdivide only the unreported column. A zero in Made denotes no such edit in that population. The two unrepresentable mutations are explained in section 1. The operational labels "warm" and "cold" mean the normal and exceptional copies respectively. For the dispatch redirect with only one arm I supplied a different continuation returning None.

### Production plans

| Change | Made | Reported | Not reported | Equivalent | Text changes |
|---|---:|---:|---:|---:|---:|
| Protected from sibling | 209 | 209 | 0 | 0 | 0 |
| Protected moved | 784 | 784 | 0 | 0 | 0 |
| bare to typed | 13 | 13 | 0 | 0 | 0 |
| bind extend | 479 | 479 | 0 | 0 | 0 |
| bind from failure | 479 | 479 | 0 | 0 | 0 |
| bind from normal | 479 | 479 | 0 | 0 | 0 |
| bind reorder | 0 | 0 | 0 | 0 | 0 |
| bind shorten | 479 | 479 | 0 | 0 | 0 |
| bool for int | 2304 | 2304 | 0 | 0 | 0 |
| cancel missing conditional | 48 | 48 | 0 | 0 | 0 |
| cancel missing hidden event | 48 | 48 | 0 | 0 | 0 |
| cancel wrong reason | 48 | 48 | 0 | 0 | 0 |
| catch double clear | 112 | 112 | 0 | 0 | 0 |
| catch double clear event | 717 | 717 | 0 | 0 | 0 |
| catch drop clear | 112 | 112 | 0 | 0 | 0 |
| catch early Handling | 717 | 717 | 0 | 0 | 0 |
| catch late arrival | 717 | 717 | 0 | 0 | 0 |
| catch missing clear event | 717 | 717 | 0 | 0 | 0 |
| catch no Handling | 717 | 717 | 0 | 0 | 0 |
| catch no raised | 20 | 20 | 0 | 0 | 0 |
| catch swap clears | 105 | 105 | 0 | 0 | 0 |
| cold no rethrow | 192 | 192 | 0 | 0 | 0 |
| copy flip jumps | 2 | 2 | 0 | 0 | 0 |
| copy flip loops | 2 | 2 | 0 | 0 | 0 |
| copy flip stars | 0 | 0 | 0 | 0 | 0 |
| copy flip tries | 2 | 2 | 0 | 0 | 0 |
| copy flip unwind | 192 | 192 | 0 | 0 | 0 |
| destroy add | 23491 | 23491 | 0 | 0 | 0 |
| destroy drop | 22532 | 22532 | 0 | 0 | 0 |
| destroy swap | 20101 | 20101 | 0 | 0 | 0 |
| dispatch add | 192 | 192 | 0 | 0 | 0 |
| dispatch drop | 55 | 55 | 0 | 0 | 0 |
| dispatch exchange reasons | 2 | 2 | 0 | 0 | 0 |
| dispatch redirect | 55 | 55 | 0 | 0 | 0 |
| else from handler | 20 | 20 | 0 | 0 | 0 |
| exceptional site warm | 192 | 192 | 0 | 0 | 0 |
| exchange final sites | 192 | 192 | 0 | 0 | 0 |
| failure extend | 479 | 479 | 0 | 0 | 0 |
| failure from bind | 479 | 479 | 0 | 0 | 0 |
| failure from normal | 479 | 479 | 0 | 0 | 0 |
| failure lose hidden clear | 1 | 1 | 0 | 0 | 0 |
| failure reorder | 479 | 479 | 0 | 0 | 0 |
| failure shorten | 479 | 479 | 0 | 0 | 0 |
| fall add | 23491 | 23491 | 0 | 0 | 0 |
| fall drop | 2117 | 2117 | 0 | 0 | 0 |
| fall lose mark | 0 | 0 | 0 | 0 | 0 |
| final double clear | 103 | 103 | 0 | 0 | 0 |
| final double clear event | 192 | 192 | 0 | 0 | 0 |
| final drop clear | 103 | 103 | 0 | 0 | 0 |
| final early Handling | 192 | 192 | 0 | 0 | 0 |
| final late arrival | 192 | 192 | 0 | 0 | 0 |
| final missing clear event | 192 | 192 | 0 | 0 | 0 |
| final no Handling | 192 | 192 | 0 | 0 | 0 |
| final swap clears | 100 | 100 | 0 | 0 | 0 |
| handler double | 717 | 717 | 0 | 0 | 0 |
| handler drop | 717 | 717 | 0 | 0 | 0 |
| handler swap | 49 | 49 | 0 | 0 | 0 |
| int for bool | 23491 | 23491 | 0 | 0 | 0 |
| jump extra scope | 21421 | 21421 | 0 | 0 | 0 |
| jump fewer scopes | 21421 | 21421 | 0 | 0 | 0 |
| jump lose cause | 11 | 11 | 0 | 0 | 0 |
| jump lose delete | 289 | 289 | 0 | 0 | 0 |
| jump lose exhausted | 14 | 14 | 0 | 0 | 0 |
| jump lose goto | 55 | 55 | 0 | 0 | 0 |
| jump lose look | 1 | 1 | 0 | 0 | 0 |
| jump lose raise | 7666 | 7666 | 0 | 0 | 0 |
| jump lose reraise | 107 | 107 | 0 | 0 | 0 |
| jump lose unbind | 289 | 289 | 0 | 0 | 0 |
| jump missing drop | 1404 | 1404 | 0 | 0 | 0 |
| jump no mark | 10387 | 10387 | 0 | 0 | 0 |
| jump swap scopes | 374 | 374 | 0 | 0 | 0 |
| list for tuple | 23491 | 23491 | 0 | 0 | 0 |
| loop drop all | 51 | 51 | 0 | 0 | 0 |
| loop drop one | 51 | 51 | 0 | 0 | 0 |
| loop exchange clears | 51 | 51 | 0 | 0 | 0 |
| loop look flip | 1492 | 1492 | 0 | 0 | 0 |
| marked flip | 23491 | 23491 | 0 | 0 | 0 |
| match lose only one outcome | 0 | 0 | 0 | 0 | 0 |
| match lose shared clear | 714 | 714 | 0 | 0 | 0 |
| match lose test operand | 714 | 714 | 0 | 0 | 0 |
| none for return | 21150 | 21150 | 0 | 0 | 0 |
| normal extend | 479 | 479 | 0 | 0 | 0 |
| normal from bind | 479 | 479 | 0 | 0 | 0 |
| normal from failure | 479 | 479 | 0 | 0 | 0 |
| normal reorder | 286 | 286 | 0 | 0 | 0 |
| normal shorten | 286 | 286 | 0 | 0 | 0 |
| normal site cold | 192 | 192 | 0 | 0 | 0 |
| other unwind | 814 | 814 | 0 | 0 | 0 |
| pending flip | 23491 | 23491 | 0 | 0 | 0 |
| save without take | 48 | 48 | 0 | 0 | 0 |
| star other original | 12 | 12 | 0 | 0 | 0 |
| star wrong path | 12 | 12 | 0 | 0 | 0 |
| str subclass | 23491 | 23491 | 0 | 0 | 0 |
| take without save | 48 | 48 | 0 | 0 | 0 |
| target delete | 59 | 59 | 0 | 0 | 0 |
| target delete other code | 420 | 420 | 0 | 0 | 0 |
| target store | 59 | 59 | 0 | 0 | 0 |
| target store other code | 420 | 420 | 0 | 0 | 0 |
| typed to bare | 714 | 714 | 0 | 0 | 0 |
| unmatched no rethrow | 717 | 717 | 0 | 0 | 0 |
| **Total** | 317920 | 317920 | 0 | 0 | 0 |

### Supplemental plans

| Change | Made | Reported | Not reported | Equivalent | Text changes |
|---|---:|---:|---:|---:|---:|
| Protected from sibling | 3 | 3 | 0 | 0 | 0 |
| Protected moved | 7 | 7 | 0 | 0 | 0 |
| bare to typed | 3 | 3 | 0 | 0 | 0 |
| bind extend | 3 | 3 | 0 | 0 | 0 |
| bind from failure | 3 | 3 | 0 | 0 | 0 |
| bind from normal | 3 | 3 | 0 | 0 | 0 |
| bind reorder | 0 | 0 | 0 | 0 | 0 |
| bind shorten | 3 | 3 | 0 | 0 | 0 |
| bool for int | 7 | 7 | 0 | 0 | 0 |
| cancel missing conditional | 3 | 3 | 0 | 0 | 0 |
| cancel missing hidden event | 3 | 3 | 0 | 0 | 0 |
| cancel wrong reason | 3 | 3 | 0 | 0 | 0 |
| catch double clear | 1 | 1 | 0 | 0 | 0 |
| catch double clear event | 5 | 5 | 0 | 0 | 0 |
| catch drop clear | 1 | 1 | 0 | 0 | 0 |
| catch early Handling | 5 | 5 | 0 | 0 | 0 |
| catch late arrival | 5 | 5 | 0 | 0 | 0 |
| catch missing clear event | 5 | 5 | 0 | 0 | 0 |
| catch no Handling | 5 | 5 | 0 | 0 | 0 |
| catch no raised | 1 | 1 | 0 | 0 | 0 |
| catch swap clears | 1 | 1 | 0 | 0 | 0 |
| cold no rethrow | 5 | 5 | 0 | 0 | 0 |
| copy flip jumps | 2 | 2 | 0 | 0 | 0 |
| copy flip loops | 1 | 1 | 0 | 0 | 0 |
| copy flip stars | 1 | 1 | 0 | 0 | 0 |
| copy flip tries | 2 | 2 | 0 | 0 | 0 |
| copy flip unwind | 5 | 5 | 0 | 0 | 0 |
| destroy add | 9 | 9 | 0 | 0 | 0 |
| destroy drop | 9 | 9 | 0 | 0 | 0 |
| destroy swap | 8 | 8 | 0 | 0 | 0 |
| dispatch add | 5 | 5 | 0 | 0 | 0 |
| dispatch drop | 3 | 3 | 0 | 0 | 0 |
| dispatch exchange reasons | 1 | 1 | 0 | 0 | 0 |
| dispatch redirect | 3 | 3 | 0 | 0 | 0 |
| else from handler | 1 | 1 | 0 | 0 | 0 |
| exceptional site warm | 5 | 5 | 0 | 0 | 0 |
| exchange final sites | 5 | 5 | 0 | 0 | 0 |
| failure extend | 3 | 3 | 0 | 0 | 0 |
| failure from bind | 3 | 3 | 0 | 0 | 0 |
| failure from normal | 3 | 3 | 0 | 0 | 0 |
| failure lose hidden clear | 1 | 1 | 0 | 0 | 0 |
| failure reorder | 3 | 3 | 0 | 0 | 0 |
| failure shorten | 3 | 3 | 0 | 0 | 0 |
| fall add | 9 | 9 | 0 | 0 | 0 |
| fall drop | 1 | 1 | 0 | 0 | 0 |
| fall lose mark | 1 | 1 | 0 | 0 | 0 |
| final double clear | 1 | 1 | 0 | 0 | 0 |
| final double clear event | 5 | 5 | 0 | 0 | 0 |
| final drop clear | 1 | 1 | 0 | 0 | 0 |
| final early Handling | 5 | 5 | 0 | 0 | 0 |
| final late arrival | 5 | 5 | 0 | 0 | 0 |
| final missing clear event | 5 | 5 | 0 | 0 | 0 |
| final no Handling | 5 | 5 | 0 | 0 | 0 |
| final swap clears | 1 | 1 | 0 | 0 | 0 |
| handler double | 5 | 5 | 0 | 0 | 0 |
| handler drop | 5 | 5 | 0 | 0 | 0 |
| handler swap | 2 | 2 | 0 | 0 | 0 |
| int for bool | 9 | 9 | 0 | 0 | 0 |
| jump extra scope | 9 | 9 | 0 | 0 | 0 |
| jump fewer scopes | 9 | 9 | 0 | 0 | 0 |
| jump lose delete | 1 | 1 | 0 | 0 | 0 |
| jump lose goto | 3 | 3 | 0 | 0 | 0 |
| jump lose reraise | 3 | 3 | 0 | 0 | 0 |
| jump lose unbind | 1 | 1 | 0 | 0 | 0 |
| jump missing drop | 3 | 3 | 0 | 0 | 0 |
| jump no mark | 1 | 1 | 0 | 0 | 0 |
| jump swap scopes | 1 | 1 | 0 | 0 | 0 |
| list for tuple | 9 | 9 | 0 | 0 | 0 |
| loop drop all | 1 | 1 | 0 | 0 | 0 |
| loop drop one | 1 | 1 | 0 | 0 | 0 |
| loop exchange clears | 1 | 1 | 0 | 0 | 0 |
| loop look flip | 3 | 3 | 0 | 0 | 0 |
| marked flip | 9 | 9 | 0 | 0 | 0 |
| match lose only one outcome | 0 | 0 | 0 | 0 | 0 |
| match lose shared clear | 3 | 3 | 0 | 0 | 0 |
| match lose test operand | 3 | 3 | 0 | 0 | 0 |
| none for return | 7 | 7 | 0 | 0 | 0 |
| normal extend | 3 | 3 | 0 | 0 | 0 |
| normal from bind | 3 | 3 | 0 | 0 | 0 |
| normal from failure | 3 | 3 | 0 | 0 | 0 |
| normal reorder | 3 | 3 | 0 | 0 | 0 |
| normal shorten | 3 | 3 | 0 | 0 | 0 |
| normal site cold | 5 | 5 | 0 | 0 | 0 |
| other unwind | 8 | 8 | 0 | 0 | 0 |
| pending flip | 9 | 9 | 0 | 0 | 0 |
| save without take | 3 | 3 | 0 | 0 | 0 |
| star other original | 2 | 2 | 0 | 0 | 0 |
| star wrong path | 2 | 2 | 0 | 0 | 0 |
| str subclass | 9 | 9 | 0 | 0 | 0 |
| take without save | 3 | 3 | 0 | 0 | 0 |
| target delete | 1 | 1 | 0 | 0 | 0 |
| target delete other code | 2 | 2 | 0 | 0 | 0 |
| target store | 1 | 1 | 0 | 0 | 0 |
| target store other code | 2 | 2 | 0 | 0 | 0 |
| typed to bare | 3 | 3 | 0 | 0 | 0 |
| unmatched no rethrow | 5 | 5 | 0 | 0 | 0 |
| **Total** | 349 | 349 | 0 | 0 | 0 |

## Agreement and limits

All requested production census figures agreed. All 317,920 production and 349 supplemental edits were reported. The hand changes on legal L2 were rejected, including the attempts in pop.py to restore Handling earlier. The parent and step 5 emitted identical text for the differential, and all three engines agreed on the base plus 1,066 of the new rows. Matching emitted bytes does not settle CPython equivalence. The native differences concern the handled exception visible during cleanup, with additional discrepancies in eval2.

No accepted single-field edit warranted a changed-text diff or a modified-plan build. Only one native build was used. The production sweep samples each applicable kind once per code object. It does not enumerate every possible occurrence or combination. No generator control review, full test suite, alternate switch matrix, corpus-wide parent emission replay or proof of ownership was run. No project implementation or expectation was edited and no commit was made.
