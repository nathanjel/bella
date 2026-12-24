# Bella step 6 review, 7224fa4

## 1. Archive and edits

First result. Checked emission of bootstrap.py and _ast.py matches base42.zip, with zero and one machines respectively. CPython reports 3.15.2. The scheduled CI query in CLAUDE.md could not connect and its escalation failed. No nightly status inferred.

From the root, source val/a121/env.sh and run .venv/bin/python val/a121/run.py. Adapted the a117/a119 capture, phase, status and summary scripts. Six spawn workers use tools.emitted_text.sources and emit, with the archive's recorded typing and own-module inputs, once per root including imports per importer. They run the full original control check, retain machine inputs and plans and compare fresh outputs to archive bytes. See run.log. Each phase starts when its namesake marker exists. TMPDIR is val/a121/tmp and bytecode writes are off.

trial.py starts each edit from the original immutable record, changing one sequence element or route, or performing one exchange. A sequence test takes one example per applicable kind per machine, per printed point, per row (including zero), or per protected site. It deletes or doubles the first entry, appends an extra one or exchanges distinct ends. Thus a count for fields measures machines, not all combinations of fields. The additional route substitutions change just one side of an exchange. Each delegation field also has its entire route removed or repeated and a swap with an adjacent field (last with previous, so the final pair occurs under both labels). For a singleton closure, wrap or cell, moving the event swaps it with the next factory event. Parameters and alias names live inside events. A pending flip empties a nonempty tuple or inserts a site. Protected has no native bit. I substitute the other form of its catch or final entry, and separately change membership in Machine.flat. A zero in a sequence swap or removal row means no suitable tuple. Only InvalidControl counts as reported. Logs trial0–5.log include the code object, site and diagnostic.

### Confirmed census

All six counts files agree in aggregate with the step 6 totals. The 414 root jobs yield 464 C++ units. No byte differences. The sole recorded refusal is C-3-14, comprehension unpacking (PEP 798).

| Recorded item | Observed |
|---|---:|
| Machines / escape rows | 403 / 403 |
| Persistent Refs / temporary fields / bindings plus ret | 4,979 / 3,881 / 1,098 |
| Integer fields | 33 |
| Catch rows | 160 |
| Handlers / pop / named / finally / pop-final | 42 / 42 / 20 / 28 / 28 |
| Distinct source sites / delegating / under try | 527 / 18 / 94 |
| Printed cases / under nonzero row | 534 / 95 |
| Live temporary indices summed across printed cases | 319 |
| Flat / native tries in generators | 58 / 10 |
| Rows with flags or loop folds | 8 |
| Factory closure / cell / wrap events | 45 / 3 / 0 |

Source counts discard copy bits within a code. Try membership uses a prefix in layout.handlers or layout.finals. Counts are static. extra.py also removes individual events in shared Protected and Handler records, dispatch arms and suffixes, swaps in a sibling copy, drops whole delegates and checks each transfer reason independently.

The prelude group includes annotate_rt.py along with runtime/prelude. It supplied 32 machines, six examples supplied zero, cases including imports supplied 371. The archive comparison includes 356 recorded input JSONs, so equality there checks round-trip serialization only. Two workers hit a duplicate keyword in the supplementary harness (extra.py, fixed by renaming the label parameter). They retried the phase on the same inputs, with fresh counters. No source was lowered again for that retry.

Separately, observe.py on the 12 inputs in shapes.py captured 12 accepted machines and applied trial.py, including actual wrap events, a multi-cell factory and a yielding lambda. 2,646/2,646 reported (trialS.log). These numbers are excluded from the archive tables.

**All 55,473 production edits reported.** 52,548 primary plus 2,925 supplementary. No accepted samples, checker crashes, changed-text examples or mutation builds. Tables at end. This measures actual altered inputs, without claiming that every possible alternative plan was tried.

## 2. Simulation, by reading and by execution

Line numbers here refer to validation/control.py. See shapes.py for the exact minimal inputs, observe.log for full PC and row maps, rules.py and rules.log for hand-built records. I kept the original checked L2, layout, shared plan, row tables and site keys. I wrote the complete Point values for all 21 cases of the ten shapes by hand, including the delegate and both ways into final bodies, then replaced the table and checked it. These are partial reconstructions of the plan, not independent lowerings. All ten passed. All eleven deliberate counterexamples failed as expected. My first with record assumed binding order was physical order and failed at 793 (first-attempt.log). The layout maps its seven bindings to 0,2,3,4,5,6,1.

| Source in shapes.py and hand case | Expected state and rule | Wrong edit and actual InvalidControl |
|---|---|---|
| cold, outer return 7 with an inner raise inside finally | PC 5 has copy bits false,true, parent 3, handled 2, flag 0 and the outer pending site. A cold copy gains no new pending return but keeps an enclosing one. | Remove pending → saved line or pending return, 772 |
| named, yield e in except ValueError as e | PC 4 has parents 2,3 and handled 1. Throw goes first to named removal 3, then pop 2, then escape. | Bypass 3 → throw route, 805 |
| stop, yield from it under except StopIteration | PC 2, parent 1. Close calls the delegate. If its close raises StopIteration(value), pending consumes that value, pops the delegate and sets ended. The next step uses sent without a second call (generator.cpp 375–415, 424–438, 450–455). | Use pending_stop as exit → forwarded error or completion, 820 |
| line, (yield 1), (yield 2) | Both line 2. PC 1 holds nothing and PC 2 holds physical 0, the result of the first yield. | Empty second live → suspended owners, 795 |
| first, (x for x in it) | Outer code obtains the iterator. Created close clears the frame including _it0 before case 0. Only after entry does PC 1 hold index 3. | Enter case on close → created generator, 708 |
| call, g(a(), b(), (yield 1)) | t1, t3, t5 are the callable and two evaluated results, indices 0,2,4. t6 awaits sent. | Omit 2 → suspended owners, 795 |
| return, return 7 through two yielding finals | One save. Hot PC 3 has inner pending, dispatch forwards reason 1 to outer PC 6 with outer pending, then finish and move-ret. Cold PCs 5,8 have neither pending. | Keep inner at 6 → saved line or pending return, 772 |
| loop, if (yield i) continue, otherwise break, finally yield 0 | Both enter the same final. Reason 3 retains t2 for continue. Reason 2 clears it before breaking. Only exhaustion takes else. | Replace either arm by the other → loop continuation twice, 564 |
| with, with cm yielding once | PC 3 has parent rows 1 (finally) and 2 (handlers). Close injects exit into 2, under the cleanup for the saved exit method. Rows 3,4,5 cover pop, named removal and pop-final. | Direct clear → close route, 807 |
| star, except* ValueError as e yielding e | PC 6 parents 2,4,5 and handling 1,3. Group reassembly still names the source outer handler. | Change original → handler coverage, 427 |

### Where the expected values come from

* 324–351 require exact types and reachable **and** dead list coverage, source identity via layout, typed boundaries and machine presence iff generator. 355–377, 401–428 start with error row 0, empty exits, copy bits, original handler path, parents, handling and pending. A scope prepends destruction on both continuations. Covering a row replaces the error route, pushes a parent and prepends explicit exits. Each list must agree with Native.unwind. Branches inherit state. No runtime execution or enumeration of sent values.
* 676–721 compare fields directly with checked layout.generator plus set coverage and uniqueness, reverse the indices for release, derive factory aliases from frame and arguments from L2 parameter classes, closure from freevars and cell/wrap from cellvars and parameters. Resume, start, finished, arrived, returned and close_result are literal protocol expectations adjusted by shown and looks. Row 0 has a fixed label, empty live, layout.escape clears and layout.stack emptying. The checker does not simulate the runtime behind these events.
* 462–528 and 723–795 count introductions of points and catch PCs together and rows separately. Row labels and point labels require the next PC, empty scopes, single error destination, exact parents and handling. A row is checked against its enclosing site/copies, layout clears, sorted field indices for entry.before (the enclosing try for named), caught number, PC, restored parent and retry. Lines come from a backwards search of validated H.LINE operations, handler test included, falling back to first_line. Point live comes from step.before minus the transferred source, projected into layout.generator. The producer starts from handover (pipeline/l4/control.py 906–938). Missing step means empty live and no cut proof. Bindings project frame order. Active flags follow independently accumulated integer origins, copy prefixes and body membership. Pending comes from the walk.
* 796–825 require exact save-PC, line, yield for plain only, save-handled and sent destination from L2 Let versus Do. Plain send optionally polls, throw uses current row and a rowless plain close clears directly. Delegation checks install and source clear, repeat, end and failure, forwarding, pending StopIteration, close/exit and lookup failure as fixed sequences. Send references the already constrained end.
* 494–578 derive ended/broke indices, hot look policy, loop cleanup and jump stack from L2 and layout. Loop else is outside its body. Reasons 1–5 mean return, break, continue, exhaustion and looking break. Follow the actual dispatch arm after checking each prefix, including explicit restores and unbinding before implicit destruction. Only a return crossing a final saves once. An eventual generator return finishes before moving ret. Reasons collected from jumps must exactly cover sorted dispatch keys.
* 581–669 and 855–946 use layout.native to select the form. Native scopes check catches, hidden clears, pop, target deletion, cancellation and cold rethrow. Flat reserves final then handler rows before the body, leaves else outside the handler, walks matches under a pop row and named bodies under another removal row. Check typed clear on both outcomes, bind/delete ABI, unmatched original, retry and pop. Hot copy first, with conditional pending on reason 1. Cold copy pushes original plus pop-final, with no own dispatch. Parent state is restored on completion or replacement. STAR origins come from walking H.STAR under the active handler.
* 430–460, 481–489, 826–853, 949–1020 expand row and lexical destruction, comparing first-clear ranks against ordered unwind while preserving destination inputs. Loop folds use current row and pending site. Hot final groups and cancellation flags accumulate by destination. The second may-own walk merges predecessors by completion, iterates loop turns, models hidden stores, moved loads, resets and deletion, and starts handlers and cold copies with incoming names. Inactive groups at row cuts must be disjoint from unwinding temps and possible hidden owners. This is a cut check, with helper effects assumed.

## 3. Independence, by reading

Inventory of direct imports and qualified names in validation/control.py (12–17, 584), including the older block checks run before generator simulation.

| Origin | Names and role |
|---|---|
| pipeline.l4.control as C | Data, aliases and constructors only. Inputs, Plan, Native, Machine, Site, Route, Event, EntryEdges, Label, Test, Fusion, Count, Incoming, Words, Receive, Region, Use, Loop, Jump. Point, Delegate, Row, Handler, Protected and Flat are accessed through fields. No call to control, _Native, _Generator or its numbering, fold, or liveness routines. Numeric jump reasons are written separately. |
| pipeline.l4.layout | Body and Path aliases. Via context.layout use frame, generator, stack, escape, pending, slots, scopes, steps, loops, native, handlers, finals, index, views, truths and code_path. These are input facts. See validation/layout.py 225–230, 270–271, 350–385, 410–440 for the separate checks of persistence, flat choice, slot order and step coverage. |
| pipeline.l4.operations | Arg (operand record), H (helper contract enum, including LINE, STAR, TEST, TRUTH, INLINED, MOVING, NEXT). H.value.raises is shared effect data, not recomputed. No call to the producer's binding selector. |
| pipeline.l2.grammar as G | Data and constructors Atom, Code, Stmt, Temp, Const, NameRef, Load, Store, Delete, Let, Do, Release, Line, Call, CallInlined, CellOf, Runtime, Iter, ForNext, Truth, Compare, If, IfEnd, Loop, Try, Return, Raise, Break, Continue, EndLoop, Yield, YieldFrom. **falls_through** is shared executable logic. |
| pipeline.l2.wf | _mentions counts operands (75,95,191), _statement_lists traverses bodies (97,406). Shared L2 utilities, no generator numbering. Counts and incoming words are excluded for actual machines (184,693). The mark scan short-circuits on generator kind. |
| pipeline.l2.resolve | moved_on_use, a shared executable name rule (297–306), used for incoming parameter checks and hidden-owner kills (85,1014). Also used by layout and its checker for synthetic stack classification, and by control for the child ABI. |
| pipeline.l3 and pipeline.backend | No direct imports or calls. |
| Other validators | joins._exact and InvalidJoin check the closed grammar. NamedTuple Arg is checked as a class there, with scalar contents checked separately via operations._same and _verify for synthetic targets (581–596). Ordinary operation and layout validation remain prerequisites. |

### Additional limits of independence

The step report's “never asks control” holds. It does not imply a second implementation of every L2 predicate. For example in named, adding a fallthrough after yield requires normal deletion. Both planner (pipeline/l4/control.py 997) and checker (909) consult grammar.falls_through (559–576), also shared for implicit fall and loop turns (409,269 vs 644,579). A common mistake in that predicate would survive agreement. Similarly a synthetic moved load is classified by the same L2 name predicate across layers. This is a shared premise in addition to C++ spelling, runtime protocol and helper contracts. No incorrect predicate demonstrated.

No unconstrained Machine value found. Direct reads of submitted data include the route followed at a jump, dispatch via dict, reverse destruction lists, expanded row drops, and delegate.end in send. The walk constrains each separately, including key sets, arm order and empty cases. The check is relative to supplied context, entry policy, operations, fragments and layout. It cannot certify that the caller selected the right code, that a Line is the actual dynamic CPython line on all incoming edges, or that a hidden slot owns a reference at runtime. Layout and L2 supply those structural cuts. The no-crossed-native-scope test checks an empty label and an error route consisting solely of the current row. It does not inspect declarations or jumps in rendered C++.

## 4. Printer audit, by reading pipeline/backend/cpp.py

| Printer lines and reads | Decisions left in the printer | Constraint in validation/control.py |
|---|---|---|
| 324–431, 465–525, 531–548, 619–620 | Collect code, choose symbols, metadata, flags, visibility, enclosing frame, policy and entry ABI. Emit the existing async stop. Route a machine to the generator printer. | 324–351 check machine presence against kind and context. Unit setup remains an input. |
| 637–662, 676–705. fields, integers, factory, resume, start.send, arrived, rows length | Render body first to allocate names, form slot dictionary and frame guard from layout.frame, place segment guard, aliases and integer references before the switch, select factory helper arguments and closure subscripts. Use two different frame guards and a PyError catch. | 693–721, 834–840, 855–870, 494–507. Exact routes include event fields. |
| 663–671, 707–717, 1092–1094. rows, finals, flags, loops, clears, transfer, label.pc | Nonzero row switch only if needed. Default falls to escape. Clear folded finals, OR comparisons with C.RETURN to conditionally clear ret, then loops and own clears, then transfer. Use None for names and empty Ref for temps. | 718–742, 826–853, 918–946. The four lists and routes are constrained separately. |
| 719–724, 873–888. points keys, delegate presence and install, suspend, label.pc, send | Choose source operand, insert a case between suspend and send. Select flat by membership and wrap a native try in braces. | 764–825, 834–836, 517–522 |
| 726–801. All six Flat routes. Protected catch, otherwise, normal, exceptional, dispatch, final, rethrow, handlers, unmatched and handler path/match/bind/normal/failure | Allocate flag and after labels. Put body before else, branch over handler chain, select error index from first catch event. Emit shared match cleanup in both outcomes. Print hot then cold final with distinct copy bits and branches past failure paths. | 855–946 plus 530–596 for dispatch and targets |
| 808–888, 986–1028, 1162–1240, 1242–1262 | Native declarations, direct source children, loop integer names, zeroing, turn and break poll placement, native catch scopes, unpack braces, STAR lookup using caught path and copies. | Shared block, loop, jump, star and native checks 230–321, 401–427, 462–669 |
| 1030–1160. Event kind, path, reason, drops | Implicit events emit nothing. Choose resume loop and switch, dynamic frame.line, return operand transfer, step sentinel and early return, move versus discard sent, recorded exception lifetime, retry, original rethrow, target store/delete and GEN_RETURNED. | Full tuple comparisons including unused event payloads throughout 401–946. Source operands and helper behavior are external. |

No generator field read by this printer escaped a constraint. Conversely release, finished, start.throw/close, returned, close_result, point line/bindings/flags/live/pending/throw/close, label parents/handling/scopes, row site/kind/live and the other seven delegate fields have no direct rendering. Some content occurs again in printed routes. For example send contains step and end, and save-line **copies the dynamic frame line** at 1062–1063 without reading its numeric reason. The listed fields still have validation obligations.

The step 7 inventory covers the broad categories. As a literal decision list it omits some behavior with observable consequences. Even with identical fields, 711–717 still chooses where cancellation sits between groups and how flags combine. 663–671 chooses the escape fallback. 719–724 and 1042–1076 choose where a resume case intercepts execution, which events are entirely runtime actions, which line to store and when a delegated result returns. 1099–1105 keeps both the exception and its recording before popping. No end-to-end text proof follows from checking the individual routes.

## 5. Whole-program differential

generate.py appends matrix.txt, more.txt, generated operands and drivers to the unmodified program_text() from pipeline/tests/test_suspension.py. Adapted the previous matrix generator, comparison, prior-module loader and evaluator observation approach. With env.sh sourced, run .venv/bin/python val/a121/generate.py, then .venv/bin/python -P -s val/a121/matrix.py and .venv/bin/python pipeline/l2/run.py val/a121/matrix.py. Seed zero, no frame or code introspection in the comparison. The two CPython runs (ref.log and ref.repeat) agree byte for byte. One wbuild request via native.sh a121 val/a121/matrix.py (BELLA_ORACLE=off, BELLA_CHECK_LAYOUT=on). local/sitecustomize.py redirects build.BUILD to val/a121/tmp/compiled, with links to existing immutable archive, prelude and object inputs, to keep writes and previous-build management out of build/.

* The prefix has 186 drives and 3,349 lines. 116 additional shape names and 376 distinct shape/prefix pairs give **2,632 new rows**, over 14 times the drive count. Each uses a fresh generator. An action targets a state after a fixed prefix, then drains and closes. n is next, s sends 1, t/v/x/p throw KeyError/ValueError/GeneratorExit/StopIteration, c closes. Prefix l sends [3,4], m sends the KeyError class. 2,562 targeted actions were at suspensions, 42 at creation and 28 after termination, including two nested bad-lookup paths that already terminated. The 60,925 reference lines include del labels and the type of sys.exception(), enter/exit, caught errors, finally, return/stop values and running/suspended plus the type of gi_yieldfrom recursively after each action. No addresses compared.
* plain2, a yielding lambda, the generated operand_* bodies, item, aug and packed cover plain and nested yield, unary, binary sides, short-circuit, three comparison and conditional positions, function and argument positions, keyword and unpacking, displays, subscript and slice positions, assignment, method and formatting. Also list and generator comprehension inputs, a suspended generator expression and a distinct iterator acquired before entry. Delegation uses iterators, an iterable-only object, all eight method sets, a generator, bad lookup, failing close and StopIteration from close, at one, two and three layers. The remaining bodies exercise try parts including a match, named and starred handlers, one and three managers, loop exits and else, hot and cold pending returns, reentry, ignored and swallowed exit. These are selected paths through those shapes, not an exhaustive Python grammar or an enumeration of all possible action strings.
* compare.py requires identical row keys in order. It compares all lines within each row and accounts separately for lines after DONE. The eval2 prefix matches. Of the 2,632 new rows, 1,753 match and 879 differ. 853 differ only in exception context at finalization, four in order, 21 have delayed finalizers and one has a different exception from throw. Eval2 still produced 60,925 lines. Its 21 late lines are all del group NoneType. See eval.diff and eval.summary.

### Eval2 exposes the injected exception to finalizers

Minimal context.py, run on CPython and eval2. W.__del__ prints type(sys.exception()).__name__.

~~~python
def f():
    (W(), (yield))
g = f()
next(g)
g.close()
~~~

CPython prints NoneType, eval2 GeneratorExit. In matrix row packed n t the drops are second then before, each under NoneType on CPython and KeyError in eval2. In inside n p a bound name sees ValueError vs StopIteration. In star_one n t the prior state is ExceptionGroup vs KeyError. pipeline/l2/eval2.py 619–627, 821–844, 892–898, 913–928 emits host except/finally around explicit release. Preserve the previously handled exception during stack cleanup. The replacement is not yet a handled exception at these drops.

### Eval2 keeps the external iterator through an unstarted throw

created.py, run on both interpreters (created.log). W prints drop on destruction.

~~~python
class A:
    def __iter__(self): return iter([W()])
g = (x for x in A())
try: g.throw(KeyError)
except KeyError: print("caught")
~~~

CPython prints drop then caught. Eval2 prints caught then drop. The two-element expression-created rows show the same movement with second then first for t,v,x,p. pipeline/l1/eval1.py 1969–1972 passes iterable and iterator as host arguments. pipeline/l2/eval2.py 592–593, 610–627 places synthetic cleanup inside the body, which an unstarted throw skips. Release the separate iterator stack entry before handing the exception to the caller. Using iter([W()]) directly as the iterable keeps a second reference and both printed caught then drop in that control (reduce.log).

### Eval2 retains the frame after a suspended except*

group.py, run on both interpreters (reduce.log). W prints drop.

~~~python
def f():
    x = W()
    try: raise ExceptionGroup("eg", [ValueError()])
    except* ValueError: yield 1
g = f()
next(g)
g.close()
print("done")
~~~

CPython prints drop then done. Eval2 prints done then drop. In a separate evaluator process retained.py found two _HANDLED entries with f and x and clearing that dictionary immediately printed drop (retained.log). eval2.py 335 calls eval1._restore. pipeline/l1/eval1.py 1750–1776 transfers a strong reference to _HANDLED and subsequently looks it up. Release bookkeeping references when handling ends. This reproduces the earlier review's retention issue across suspension.

### A yielding lambda propagates StopIteration unchanged on CPython 3.15.2

Smallest reduction tested (lambda.py).

~~~python
g = (lambda: (yield))()
next(g)
try: g.throw(StopIteration)
except BaseException as e: print(type(e).__name__)
~~~

CPython prints StopIteration. Eval2 prints RuntimeError. The machine for this exact input passed (handcheck.log). Substituting propagate for uncaught in its last escape event was rejected with “escaping hidden values and PEP 479”. This is a wrong protocol premise, not a missed mutation. The checker should require the behavior of the lambda code object, preserving the original exception, while an ordinary generator def still converts it. That may be expressed by a distinct contract or inside the runtime's uncaught helper. Merely spelling an unsupported event is not a fix.

lambda.dis shows RETURN_GENERATOR in both functions but only def has an exception-table edge to INTRINSIC_STOPITERATION_ERROR. lamcheck.py also gives StopIteration with value 12 from a lambda, RuntimeError from def and StopIteration from next(iter(())) inside the resumed lambda. Eval2 gives RuntimeError three times. It constructs a host def at pipeline/l2/eval2.py 578–593. pipeline/l4/control.py 846–847 always selects empty, finish, uncaught. validation/control.py 718–721 requires this, cpp.py 1083–1089 calls gen_uncaught, and runtime/src/generator.cpp 483–494 converts any escaping StopIteration except an unstarted throw. See matrix.preview 13263–13293 for the actual emitted lambda. These runtime and evaluator rules predate the change.

handcheck.py also confirmed acceptance of context.py, group.py and created.py. In the generator expression the iterable is _it0 and the separate stack iterator to empty on throw is _loopit3. The created-close route clears the whole frame. The comparison C++ for the expanded matrix passes all control checks (77 machines, 138 printed points, 199 rows, preview.log). With the previous commit's three production modules installed in memory by parent.py, it emits the same 775,390 bytes.

### Native result

The one wbuild finished. matrix-a121.cpp, matrix.preview and matrix.parent.cpp compare equal (SHA-256 1ee5814471491310b911a07161c7adcf240f6487b52eecf9eb8d8d2a790e2fb0). PYTHONHASHSEED=0 val/a121/matrix-a121 exited 0 with empty stderr, as did eval2 and the reference. The binary printed 60,925 lines. Its prefix is identical. **2,609 of 2,632 new rows agree.** The 23 differing rows agree with eval2 exactly. cpp.diff lists every changed line. I built only the combined file. Shorter files here were checked and emitted, and run on CPython and eval2 with reduce.sh. Native output quoted below is from the indicated combined-file rows.

The lambda discrepancy above is confirmed in wraplambda n p. After next 1, the reference prints stop None and the executable prints raised RuntimeError. Both then print del lambda NoneType. This is the only difference in the result of an action across the compiled rows.

### A manager released after an unsuppressed exit sees the wrong handled exception

manager.py, reduced from manager1 n c.

~~~python
import sys
class W:
    def __del__(self): print(type(sys.exception()).__name__)
    def __enter__(self): pass
    def __exit__(self, *exc): pass
def f():
    with W(): yield
g = f()
next(g)
g.close()
~~~

| Observation | CPython | Compiled and eval2 |
|---|---|---|
| manager1 n c | exit one GeneratorExit, del one NoneType | exit one GeneratorExit, del one GeneratorExit |
| manager3 n t | exit three KeyError, del three NoneType | exit three KeyError, del three KeyError |

20 rows. Both positions, one and three managers, t/v/x/p/c. The three managers exit in reverse order. For t the middle suppresses and the remaining drops agree. The short input prints NoneType vs GeneratorExit (reduce.log).

The checker accepted the plan. pipeline/l1/frontend.py 1975–1988 turns a false exit result into a reraise and resets the saved bound method in a synthetic finally. That final runs with the error pushed (validation/control.py 936–946, cpp.py 765–772). See matrix-a121.cpp 7506,7520,7524 or manager_probe.cpp 361,375,379. The manager dies before gen_handling_pop. CPython's WITH_EXCEPT_START failure path restores the previous handled state before releasing the manager (dis.log, manager L4,L7). Preserve the exception triple for the exit call, then drop the saved method under the restored state on this edge. Correcting this requires an accurate lowering or equivalent special handling. The current checker validates the supplied L2 ordering.

### Normal named-handler deletion happens before the handled error is popped

bound.py, reduced from inside n n.

~~~python
import sys
class W:
    def __del__(self): print(type(sys.exception()).__name__)
def f():
    try: raise ValueError
    except ValueError as e:
        e = W()
        yield
list(f())
~~~

For inside n n and inside n s all three print restored ValueError. CPython then prints del bound NoneType. Compiled and eval2 print del bound ValueError. The reduced input prints NoneType vs ValueError. The exceptional path differs from this rule. For inside n t CPython and compiled both print del bound ValueError before raised KeyError.

The checker accepts restore, unbind, delete, skip-failure before the shared pop. Adding an earlier pop failed “flat target removal”, and **moving** the pop from Flat.handled to before normal deletion failed “handler pop” (handcheck.py, handcheck.log). pipeline/l4/control.py 975–980,989–997 and validation/control.py 884–889,905–912 agree on that split. cpp.py 747–748,792–796 therefore resets the binding in matrix-a121.cpp 12368–12369 before popping at 12381 (bound_probe.cpp 196–197,209). CPython's normal path at dis.log bound L5 executes POP_EXCEPT before STORE_FAST None and DELETE_FAST. The failure path L6 still deletes before reraising. Require the previous handled state for normal implicit deletion, keeping the exceptional path separate.

The last two lifetime differences also occur in non-suspending code in val/prev-a119/REPORT.md. Here they are reproduced after resumption. All three native discrepancies have identical pre-step and post-step C++ in this experiment. No evidence of a text regression from this commit.

## Edit tables

Archive only. The first table covers the primary systematic changes and the second the additional shared events and transfer reasons. “Equivalent” and “Text changes” subdivide only the edits accepted by validation. A zero there does not assert that every rejected edit affects printing. The archive had no wrap to delete or move. Those cases are included separately in trialS.log.

| Change | Made | Reported | Not reported | Equivalent | Text changes |
|---|---:|---:|---:|---:|---:|
| Protected flat to native | 58 | 58 | 0 | 0 | 0 |
| Protected native to flat | 10 | 10 | 0 | 0 | 0 |
| arrived drop | 403 | 403 | 0 | 0 | 0 |
| binding to temp | 364 | 364 | 0 | 0 | 0 |
| boundaries exchanged | 403 | 403 | 0 | 0 | 0 |
| close_result drop | 403 | 403 | 0 | 0 | 0 |
| delegate end double | 18 | 18 | 0 | 0 | 0 |
| delegate end from neighbour | 18 | 18 | 0 | 0 | 0 |
| delegate end neighbour | 18 | 18 | 0 | 0 | 0 |
| delegate end remove | 18 | 18 | 0 | 0 | 0 |
| delegate exit double | 18 | 18 | 0 | 0 | 0 |
| delegate exit from neighbour | 18 | 18 | 0 | 0 | 0 |
| delegate exit neighbour | 18 | 18 | 0 | 0 | 0 |
| delegate exit remove | 18 | 18 | 0 | 0 | 0 |
| delegate failure double | 18 | 18 | 0 | 0 | 0 |
| delegate failure from neighbour | 18 | 18 | 0 | 0 | 0 |
| delegate failure neighbour | 18 | 18 | 0 | 0 | 0 |
| delegate failure remove | 18 | 18 | 0 | 0 | 0 |
| delegate forwarded double | 18 | 18 | 0 | 0 | 0 |
| delegate forwarded from neighbour | 18 | 18 | 0 | 0 | 0 |
| delegate forwarded neighbour | 18 | 18 | 0 | 0 | 0 |
| delegate forwarded remove | 18 | 18 | 0 | 0 | 0 |
| delegate install double | 18 | 18 | 0 | 0 | 0 |
| delegate install from neighbour | 18 | 18 | 0 | 0 | 0 |
| delegate install neighbour | 18 | 18 | 0 | 0 | 0 |
| delegate install remove | 18 | 18 | 0 | 0 | 0 |
| delegate lookup_error double | 18 | 18 | 0 | 0 | 0 |
| delegate lookup_error from neighbour | 18 | 18 | 0 | 0 | 0 |
| delegate lookup_error neighbour | 18 | 18 | 0 | 0 | 0 |
| delegate lookup_error remove | 18 | 18 | 0 | 0 | 0 |
| delegate pending_stop double | 18 | 18 | 0 | 0 | 0 |
| delegate pending_stop from neighbour | 18 | 18 | 0 | 0 | 0 |
| delegate pending_stop neighbour | 18 | 18 | 0 | 0 | 0 |
| delegate pending_stop remove | 18 | 18 | 0 | 0 | 0 |
| delegate repeat double | 18 | 18 | 0 | 0 | 0 |
| delegate repeat from neighbour | 18 | 18 | 0 | 0 | 0 |
| delegate repeat neighbour | 18 | 18 | 0 | 0 | 0 |
| delegate repeat remove | 18 | 18 | 0 | 0 | 0 |
| factory aliases add | 403 | 403 | 0 | 0 | 0 |
| factory aliases double | 364 | 364 | 0 | 0 | 0 |
| factory aliases drop | 364 | 364 | 0 | 0 | 0 |
| factory aliases swap | 314 | 314 | 0 | 0 | 0 |
| factory arguments add | 403 | 403 | 0 | 0 | 0 |
| factory arguments double | 307 | 307 | 0 | 0 | 0 |
| factory arguments drop | 307 | 307 | 0 | 0 | 0 |
| factory arguments swap | 272 | 272 | 0 | 0 | 0 |
| factory cell add | 403 | 403 | 0 | 0 | 0 |
| factory cell drop | 3 | 3 | 0 | 0 | 0 |
| factory cell move | 3 | 3 | 0 | 0 | 0 |
| factory closure add | 403 | 403 | 0 | 0 | 0 |
| factory closure drop | 38 | 38 | 0 | 0 | 0 |
| factory closure move | 38 | 38 | 0 | 0 | 0 |
| factory move aliases | 403 | 403 | 0 | 0 | 0 |
| factory move arguments | 403 | 403 | 0 | 0 | 0 |
| factory wrap add | 403 | 403 | 0 | 0 | 0 |
| field add | 403 | 403 | 0 | 0 | 0 |
| field double | 403 | 403 | 0 | 0 | 0 |
| field drop | 403 | 403 | 0 | 0 | 0 |
| field swap | 394 | 394 | 0 | 0 | 0 |
| finished close kind | 403 | 403 | 0 | 0 | 0 |
| finished from start | 403 | 403 | 0 | 0 | 0 |
| finished send kind | 403 | 403 | 0 | 0 | 0 |
| finished throw kind | 403 | 403 | 0 | 0 | 0 |
| flat begin add | 58 | 58 | 0 | 0 | 0 |
| flat begin double | 58 | 58 | 0 | 0 | 0 |
| flat begin drop | 58 | 58 | 0 | 0 | 0 |
| flat begin swap | 12 | 12 | 0 | 0 | 0 |
| flat failed add | 58 | 58 | 0 | 0 | 0 |
| flat failed double | 42 | 42 | 0 | 0 | 0 |
| flat failed drop | 42 | 42 | 0 | 0 | 0 |
| flat failed swap | 42 | 42 | 0 | 0 | 0 |
| flat failed_final add | 58 | 58 | 0 | 0 | 0 |
| flat failed_final double | 28 | 28 | 0 | 0 | 0 |
| flat failed_final drop | 28 | 28 | 0 | 0 | 0 |
| flat failed_final swap | 28 | 28 | 0 | 0 | 0 |
| flat handled add | 58 | 58 | 0 | 0 | 0 |
| flat handled double | 42 | 42 | 0 | 0 | 0 |
| flat handled drop | 42 | 42 | 0 | 0 | 0 |
| flat handled swap | 42 | 42 | 0 | 0 | 0 |
| flat normal add | 58 | 58 | 0 | 0 | 0 |
| flat normal double | 28 | 28 | 0 | 0 | 0 |
| flat normal drop | 28 | 28 | 0 | 0 | 0 |
| flat normal swap | 0 | 0 | 0 | 0 | 0 |
| flat remove | 58 | 58 | 0 | 0 | 0 |
| flat success add | 58 | 58 | 0 | 0 | 0 |
| flat success double | 42 | 42 | 0 | 0 | 0 |
| flat success drop | 42 | 42 | 0 | 0 | 0 |
| flat success swap | 0 | 0 | 0 | 0 | 0 |
| integer add | 403 | 403 | 0 | 0 | 0 |
| integer double | 29 | 29 | 0 | 0 | 0 |
| integer drop | 29 | 29 | 0 | 0 | 0 |
| integer swap | 4 | 4 | 0 | 0 | 0 |
| native add flat | 10 | 10 | 0 | 0 | 0 |
| point bindings add | 534 | 534 | 0 | 0 | 0 |
| point bindings double | 465 | 465 | 0 | 0 | 0 |
| point bindings drop | 465 | 465 | 0 | 0 | 0 |
| point bindings swap | 351 | 351 | 0 | 0 | 0 |
| point close extend | 534 | 534 | 0 | 0 | 0 |
| point close from send | 534 | 534 | 0 | 0 | 0 |
| point close from suspend | 534 | 534 | 0 | 0 | 0 |
| point close from throw | 534 | 534 | 0 | 0 | 0 |
| point close shorten | 534 | 534 | 0 | 0 | 0 |
| point drop | 534 | 534 | 0 | 0 | 0 |
| point flags add | 534 | 534 | 0 | 0 | 0 |
| point flags double | 49 | 49 | 0 | 0 | 0 |
| point flags drop | 49 | 49 | 0 | 0 | 0 |
| point flags swap | 7 | 7 | 0 | 0 | 0 |
| point handling add | 534 | 534 | 0 | 0 | 0 |
| point handling double | 27 | 27 | 0 | 0 | 0 |
| point handling drop | 27 | 27 | 0 | 0 | 0 |
| point handling swap | 1 | 1 | 0 | 0 | 0 |
| point line | 534 | 534 | 0 | 0 | 0 |
| point live add | 534 | 534 | 0 | 0 | 0 |
| point live double | 304 | 304 | 0 | 0 | 0 |
| point live drop | 304 | 304 | 0 | 0 | 0 |
| point live swap | 12 | 12 | 0 | 0 | 0 |
| point parents add | 534 | 534 | 0 | 0 | 0 |
| point parents double | 95 | 95 | 0 | 0 | 0 |
| point parents drop | 95 | 95 | 0 | 0 | 0 |
| point parents swap | 37 | 37 | 0 | 0 | 0 |
| point pc point | 206 | 206 | 0 | 0 | 0 |
| point pc row | 121 | 121 | 0 | 0 | 0 |
| point pc unused | 534 | 534 | 0 | 0 | 0 |
| point pending flip | 534 | 534 | 0 | 0 | 0 |
| point scope | 534 | 534 | 0 | 0 | 0 |
| point send extend | 534 | 534 | 0 | 0 | 0 |
| point send from close | 534 | 534 | 0 | 0 | 0 |
| point send from suspend | 534 | 534 | 0 | 0 | 0 |
| point send from throw | 534 | 534 | 0 | 0 | 0 |
| point send shorten | 534 | 534 | 0 | 0 | 0 |
| point send swap close | 534 | 534 | 0 | 0 | 0 |
| point send swap throw | 534 | 534 | 0 | 0 | 0 |
| point suspend extend | 534 | 534 | 0 | 0 | 0 |
| point suspend from close | 534 | 534 | 0 | 0 | 0 |
| point suspend from send | 534 | 534 | 0 | 0 | 0 |
| point suspend from throw | 534 | 534 | 0 | 0 | 0 |
| point suspend shorten | 534 | 534 | 0 | 0 | 0 |
| point suspend swap close | 534 | 534 | 0 | 0 | 0 |
| point suspend swap send | 534 | 534 | 0 | 0 | 0 |
| point suspend swap throw | 534 | 534 | 0 | 0 | 0 |
| point throw extend | 534 | 534 | 0 | 0 | 0 |
| point throw from close | 534 | 534 | 0 | 0 | 0 |
| point throw from send | 534 | 534 | 0 | 0 | 0 |
| point throw from suspend | 534 | 534 | 0 | 0 | 0 |
| point throw shorten | 534 | 534 | 0 | 0 | 0 |
| point throw swap close | 534 | 534 | 0 | 0 | 0 |
| release add | 403 | 403 | 0 | 0 | 0 |
| release double | 403 | 403 | 0 | 0 | 0 |
| release drop | 403 | 403 | 0 | 0 | 0 |
| release forward | 394 | 394 | 0 | 0 | 0 |
| release swap | 394 | 394 | 0 | 0 | 0 |
| resume late pending | 403 | 403 | 0 | 0 | 0 |
| resume lose line | 403 | 403 | 0 | 0 | 0 |
| resume lose restore-handled | 403 | 403 | 0 | 0 | 0 |
| resume move restore | 403 | 403 | 0 | 0 | 0 |
| returned drop | 403 | 403 | 0 | 0 | 0 |
| row clears add | 563 | 563 | 0 | 0 | 0 |
| row clears double | 535 | 535 | 0 | 0 | 0 |
| row clears drop | 535 | 535 | 0 | 0 | 0 |
| row clears swap | 486 | 486 | 0 | 0 | 0 |
| row drop destination | 160 | 160 | 0 | 0 | 0 |
| row drop escape | 403 | 403 | 0 | 0 | 0 |
| row finals add | 563 | 563 | 0 | 0 | 0 |
| row finals double | 4 | 4 | 0 | 0 | 0 |
| row finals drop | 4 | 4 | 0 | 0 | 0 |
| row finals swap | 3 | 3 | 0 | 0 | 0 |
| row flags add | 563 | 563 | 0 | 0 | 0 |
| row flags double | 6 | 6 | 0 | 0 | 0 |
| row flags drop | 6 | 6 | 0 | 0 | 0 |
| row flags swap | 0 | 0 | 0 | 0 | 0 |
| row handling add | 563 | 563 | 0 | 0 | 0 |
| row handling double | 91 | 91 | 0 | 0 | 0 |
| row handling drop | 91 | 91 | 0 | 0 | 0 |
| row handling swap | 2 | 2 | 0 | 0 | 0 |
| row kind | 563 | 563 | 0 | 0 | 0 |
| row live add | 563 | 563 | 0 | 0 | 0 |
| row live double | 9 | 9 | 0 | 0 | 0 |
| row live drop | 9 | 9 | 0 | 0 | 0 |
| row live swap | 0 | 0 | 0 | 0 | 0 |
| row loops add | 563 | 563 | 0 | 0 | 0 |
| row loops double | 2 | 2 | 0 | 0 | 0 |
| row loops drop | 2 | 2 | 0 | 0 | 0 |
| row loops swap | 2 | 2 | 0 | 0 | 0 |
| row parents add | 563 | 563 | 0 | 0 | 0 |
| row parents double | 70 | 70 | 0 | 0 | 0 |
| row parents drop | 70 | 70 | 0 | 0 | 0 |
| row parents swap | 22 | 22 | 0 | 0 | 0 |
| row pc point | 563 | 563 | 0 | 0 | 0 |
| row pc row | 205 | 205 | 0 | 0 | 0 |
| row pc unused | 563 | 563 | 0 | 0 | 0 |
| row scope | 563 | 563 | 0 | 0 | 0 |
| row site | 563 | 563 | 0 | 0 | 0 |
| row transfer add | 563 | 563 | 0 | 0 | 0 |
| row transfer double | 563 | 563 | 0 | 0 | 0 |
| row transfer drop | 563 | 563 | 0 | 0 | 0 |
| row transfer swap | 563 | 563 | 0 | 0 | 0 |
| shape bool for int | 403 | 403 | 0 | 0 | 0 |
| shape list | 403 | 403 | 0 | 0 | 0 |
| shape str subclass | 403 | 403 | 0 | 0 | 0 |
| start close kind | 403 | 403 | 0 | 0 | 0 |
| start from finished | 403 | 403 | 0 | 0 | 0 |
| start send kind | 403 | 403 | 0 | 0 | 0 |
| start throw kind | 403 | 403 | 0 | 0 | 0 |
| temp to binding | 403 | 403 | 0 | 0 | 0 |
| **Total** | 52548 | 52548 | 0 | 0 | 0 |

### Additional edits

| Change | Made | Reported | Not reported | Equivalent | Text changes |
|---|---:|---:|---:|---:|---:|
| entire delegate missing | 18 | 18 | 0 | 0 | 0 |
| flat Handler bind event removed | 40 | 40 | 0 | 0 | 0 |
| flat Handler failure event removed | 80 | 80 | 0 | 0 | 0 |
| flat Handler match event removed | 86 | 86 | 0 | 0 | 0 |
| flat Handler normal event removed | 71 | 71 | 0 | 0 | 0 |
| flat Protected catch event removed | 126 | 126 | 0 | 0 | 0 |
| flat Protected final event removed | 84 | 84 | 0 | 0 | 0 |
| flat Protected rethrow event removed | 56 | 56 | 0 | 0 | 0 |
| flat Protected unmatched event removed | 42 | 42 | 0 | 0 | 0 |
| flat dispatch lost arm | 10 | 10 | 0 | 0 | 0 |
| flat dispatch lost suffix | 10 | 10 | 0 | 0 | 0 |
| native Handler bind event removed | 3 | 3 | 0 | 0 | 0 |
| native Handler failure event removed | 12 | 12 | 0 | 0 | 0 |
| native Handler match event removed | 20 | 20 | 0 | 0 | 0 |
| native Handler normal event removed | 6 | 6 | 0 | 0 | 0 |
| native Protected catch event removed | 30 | 30 | 0 | 0 | 0 |
| native Protected unmatched event removed | 10 | 10 | 0 | 0 | 0 |
| other final copy | 14 | 14 | 0 | 0 | 0 |
| row transfer again reason | 160 | 160 | 0 | 0 | 0 |
| row transfer caught reason | 160 | 160 | 0 | 0 | 0 |
| row transfer empty reason | 403 | 403 | 0 | 0 | 0 |
| row transfer finish reason | 403 | 403 | 0 | 0 | 0 |
| row transfer pc reason | 160 | 160 | 0 | 0 | 0 |
| row transfer restore reason | 160 | 160 | 0 | 0 | 0 |
| row transfer uncaught reason | 403 | 403 | 0 | 0 | 0 |
| shape bool pc | 358 | 358 | 0 | 0 | 0 |
| **Total** | 2925 | 2925 | 0 | 0 | 0 |

## Agreement and limits

| Comparison | Result |
|---|---:|
| Original production machines accepted | 403/403 |
| Archive entries matching, including recorded inputs and refusal | 821/821 |
| Production edits rejected | 55,473/55,473 |
| Small-input edits rejected, separate | 2,646/2,646 |
| Hand-built point tables accepted / targeted counterexamples rejected | 10/10 and 11/11 |
| Original prefix lines identical on both legs | 3,349/3,349 |
| New rows identical on all three legs | 1,753 |
| Only eval2 differs | 856 |
| Both differ from CPython in the same way | 23 |
| Only compiled differs | 0 |

All native differences are listed above. State observations, including the delegation chain, the order of manager exits, the return of 96 from stopclose n c, ignored-exit RuntimeError, swallowed exit, attempted reentry and the other throw/send/close outcomes agreed with CPython in the compiled file. The report measures one configuration and selected edits and paths. No accepted archive edit required a C++ diff or a mutation build. Separate native reductions, gi_frame and gi_code, whole project suites, nightly CI, a fresh type oracle, other switch combinations and exhaustive runtime or emitted-text verification were not run. No product file or expectation changed.
