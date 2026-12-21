# A76 • review of PLAN-c.md at 63b5e5f

The candidate marks below are predictions on post-lifetimes L2. All native runs use HEAD with its existing counts. Under `val/`, each `v_NAME.py` has the full printed L2 in v_NAME.l2, generated C++ in v_NAME.cpp, and literal stdout and exit codes in .pyout/.pystatus (CPython 3.15.2) and .out/.status (r76-bella). Reproduce with `.venv/bin/python val/emit.py --l2 val/v_NAME.py`, omit --l2 for C++, and `bash val/run.sh v_NAME`. Line numbers in the tables refer to those L2 dumps unless qualified.

## 1 • Stores and shadowing

First result, [v_stores.py](val/v_stores.py) lines 27–56. In [the dump](val/v_stores.l2) at 377–383 the critical sequence is

```
t6 = local x
t7 = local y
t8 = copy(t7)
store local x, t8
t9 = binary(+, t6, t7)
release t7
release t6
```

CPython prints `add left / end left / left`. A reread of x would give `end left / add right / right`. Rules 2 and 4 reject t6. Even t7 is blocked by 2. This closes the RL-1235 path for this form. See pipeline/l2/lower.py:339–351,387–426,471–488,544–550 and pipeline/backend/cpp.py:1150–59,1437–68. The emitted counted read is visible at val/v_stores.cpp:813ff.

| Focus in v_stores | L2 | Would mark? Observation and effect |
|---|---|---|
| subscript key walrus | 394–400 | No t15, store. get sub precedes end sub. |
| chain, kill first or middle | 411–427,436–452 | No t25 (store), no t38 (two releases in branches, kill in one). Yes t30,t37, consumed before any kill. lt first / end first / lt right, then lt right / lt middle / end middle. |
| x += (x := y) | 460–467 | No t47. add aug / aug. Yes t52 after the store. |
| x[0] += (x := y), x[x := y] += y | 480–508 | No t57,t64. Count through SetItem even when GetItem preceded the kill. Yes t68. get, add, set, end all name the original target or key. |
| conditional, default expression | 515–529,540–550 | No t73 (If), t86 (Store). Yes flag t75. add if, add default before their ends. |
| comprehension shadow, walrus escaping comprehension | 561–575,614–636,1028–1082 | No t97 (Runtime, CallInlined). Yes inner x at 628 and outer t104, distinct slots. shadow shadow. Escaping x is cell/free, rule 1, prints comprehension inside. |
| del | 584–599 | Yes t110 released first, yes t114 must still check at load. delete / end delete / unbound. |
| for, with as, match | 662–683,689–731,771–822 | Yes x in each .label before and after the binding. Releases precede stores 678,725,814 or occur in a fresh body. end for / for! / end for! / for!with / end for!with / for!withmatch. |
| except as and implicit clear | 846–875 | Yes t82,t89,t94. Handler binding on Try, cleanup in C++:1512,1516 outside t89's span. before! / cleared. Keep bound check on t94. |
| import as | 905–926 | Yes t3,t8. Reimport store 918 after release. Prints pi then e. |
| global, nonlocal, class | 946–1008,1160ff | No. global g, cell x and delete free x, class name x. add cell / add global / end cell / end global. add class / end class / class. Module synthetic import slot at 6–11 is local but feeds Runtime and is deleted. |
| exec alone, explicit dicts, locals write | 1108–1155 | Yes t4,t13,t23 across ordinary calls (also t32). Each prints add fast / fast, then fast / end fast. A snapshot can lose x while its slot retains it. |

No marked load here should change stdout. [Full CPython transcript](val/v_stores.pyout).

[v_stores.out](val/v_stores.out) agrees through line 63. CPython exits 0. HEAD exits 70 on implicit exec at line 111 (runtime/src/staged.cpp:98). The final `end fast` comes from exit cleanup. This is a named stop, excluded. The runnable snapshot cases recur separately in v_scopes.

## 2 • Plain operands and counts

[v_ops.py](val/v_ops.py), [L2](val/v_ops.l2), [CPython](val/v_ops.pyout) and [HEAD](val/v_ops.out) both exit 0 with identical stdout. Rule 3 holds in these rows.

* Ownership, L2:331–455. Yes for x at 346,357,370 (SetAttr, list and dict SetItem), the containers and keys, InPlace at 379 and GetAttr, GetItem, DelAttr, DelItem operands. The call of ref at 342–343 takes an owned x. `False True saved2 / True True / saved2 / end saved2 / True`. The last container deletion kills it. Truth, unary minus returning self, identity and field read at 384–400 each have their own results. The Not operand here is Truth's result. Compare in the fused branch still uses atom and both release paths use stmt (pipeline/backend/cpp.py:1109–27). Copy shares at :1504–05. The walrus Copies in v_stores are themselves safe but their sources cross Store, so stay counted.
* Callbacks, L2:580–650. Yes t21 and t22 for items[0] = new. The displaced value's finaliser and weak callback inspect new via a weak reference. `during del new / during weak new True / after True True / end new`. The callbacks captured the probe machinery, leaving new local.
* Closure, L2:1089–1189. No x in any of the five cases. Add, GetItem, Compare, SetAttr and index conversion use cell x, clear deletes free x. Each prints deleted then gone (stored field 7 intervenes for SetAttr). Results 2, 3, True, 42. The list seq remains local and eligible. Rule 1 does real work even without a visible Store.
* Sequences, L2:1213–1371. Yes for the + and += operands. The alias sees [7, 8] after += only. Original str, bytes, tuple stay 7, b'77', (7,) against 77, b'7777', (7, 7). sorted, sum, join, reduce give [7, 8], 15, 777, 15. Direct call arguments and method receivers stay owned. In recycled, L2:1390ff, yes for each first tuple across next, e.g. t9 at 1404–10. zip, enumerate, dict items and product keep (1, 3), (0, 'a'), ('a', 1), (1, 3) intact while producing different second results.

**Runtime audit.** pipeline/backend/cpp.py:1499–1551 passes raw Obj for the allowed positions. Method lookup :1530–35 and releasing arguments :1558–79 require ownership. runtime/include/bella/runtime.hpp:1526–75,1591–1606,1617–23,1751–62 shares fetched items, increments before replacing, returns immediate numbers or delegates. runtime/src/ops.cpp:304–339,459–493,513–546,820ff,1520–41,1966ff,2074–2127 returns Ref from dispatch (including user __iadd__), shares list and bytearray in-place results and unchanged tuples, builds other results or delegates to concatenation, and takes counts on storage. See also core.cpp:1328 and object.hpp:1062,1092–1122,2968–3068 for new keys, values and fields. No count-dependent list or str reuse found.

I searched refs in runtime/src/*.cpp and runtime/include/bella/*.hpp. The iterator cache and the local together rule out sole ownership (iterating.cpp:356,467, ops.cpp:2214). Similarly for a handed callable plus local (call.cpp:147), or a field plus state_get plus local (imports.cpp:808–811, prelude/itertools.py:275,858,912,965,1030,1219 and _collections.py:1464). Frame tests concern the frame object (core.cpp:1705, generator.cpp:24). An outside local is extra to class self-edges or struct sequence storage (object.hpp:3727–43,3860–68). Tests of nonzero counts, revival and death do not become zero while the slot holds.

**Qualify the count argument in §3.** Two omitted reads are io.cpp:1869–84 (fresh memoryview's baseline before readinto, retention check after return, no callee view span survives that call) and imports.cpp:813–818,1005–12 (_holders returns an exact count, injected into prelude globals). I found declarations but no call in runtime/prelude (_io.py:44,57). I found no supported observation of the exact count through those helpers. Also a nonlast decref can enqueue a candidate and schedule collection (object.hpp:365–375,438–456). Removing it can change candidate counts and collection timing. D-04 covers those observations. The claim about identical times should explicitly retain that qualification. This does not produce an unregistered difference.

## 3 • Exceptional exits

[v_errors.py](val/v_errors.py), [L2](val/v_errors.l2), [CPython](val/v_errors.pyout) and [HEAD](val/v_errors.out). Both exit 0. All 52 lines agree. Every end below is immediately followed by weak for the same label with True.

| Case and eligible reads | Observed order |
|---|---|
| plain, L2:409–413, c and b | raise c b, caught, end c,b,a, outside |
| local_handler, :487–491, a and b | handler local-b, deleted b, end local-b, finally local-a, past, end local-a |
| unwinding and keep, :555–559,592–645, x and y | raise held other, leaving held, saved, formatted True True True, drop, end held, end other, dropped |
| indexing, :694–733, b and i | continue / turn for 0,1,2. End of each previous value at next store, last after done |
| inner_failure, :757–775, x pending across call and y in raising add | raise temp inner, inner caught, end temp, inner done, end inner, end outer, alive 0 |

Rule 2 holds. A pending view has **no further use on the exceptional edge**. The previously counted release cannot be last there. The inner operation's argument references and traceback can outlive that edge. Even deleting b inside the handler doesn't kill it until the handled exception lets go of the callee. The kept test inspects both function names and exception suffix from traceback.format_exception, then detaches the traceback.

See val/v_errors.cpp:786–828,968–1010,1100–1115,1348–1387,1480–1498. pipeline/backend/cpp.py:526–552,881–893,1315–36,1343–65,1772–1819 places temporaries in regions inside the frame guard and uses increasing slots for simultaneous owners. runtime/include/bella/runtime.hpp:1074–81 and runtime/src/core.cpp:1662–1713 record the escaping frame and move its slots if retained. runtime/src/call.cpp:3271–85 only clears an owned, finished frame. Section 3's locals can thus end much later than unwind. Preserve the order of the remaining owners when removing view slots.

## 4 • Suspension and scopes

[v_suspend.py](val/v_suspend.py), [L2](val/v_suspend.l2), [CPython](val/v_suspend.pyout), [HEAD](val/v_suspend.out). Both exit 0 with identical stdout.

* waiting:228–236. No t4 across Yield, yes t5 (GetAttr over before suspension), t12, t15 and t19 in handler and finally. send prints add send value / send / finish send / end send / stop. throw prints caught throw / add throw retry / throw / finish throw / end throw. Explicit close and dropping the unfinished generator both print finish before end. No call to add in either.
* delegated:336–344 and replaced:382–395. No t3 in either. YieldFrom is a barrier. After the other yield there's also a store. add parent back / parent / end parent. add old sent / end old / old / new sent / end sent. A reread would wrongly add sent.
* interrupted:441–463. Yes x and a in the failing expression, both released before its first possible yield, also x in the handler. add index caught / after index / end index / ['index']. Genexpr:695–699 yes v in the add only, add 0 expr / 0 / end 0 / closed. The other genexpr's i is a call argument.
* pipeline/backend/cpp.py:600–649,684–709,881–891,1722–49 and val/v_suspend.cpp:548–562,1034–49,1183–1214,1245ff. Filter view definitions out of **both** slot allocation and exceptional clear lists (clears_of itself allocates slots), including duplicated finally paths. A running generator has slots visited at runtime/src/core.cpp:624. The local remains an edge, no borrowed slot should be installed. generator.cpp:17–44,58–92,359–382 rejects re-entry and clears on completion. No suspension inside a candidate. Coroutines and async generators currently stop at cpp.py:566–568.

[v_scopes.py](val/v_scopes.py), [L2](val/v_scopes.l2), [CPython](val/v_scopes.pyout), [HEAD](val/v_scopes.out). Both exit 0 with identical stdout.

* Module and Body x are name at 23 and 245, never eligible. Their comprehensions have their own local x at 224,276, both eligible. module ['modcomp'] and body ['classcomp']. Hidden variables may be local even in module/class code (e.g. _mod25). Test the enclosing code kind too. See pipeline/l2/resolve.py:332–352,379–405,516–534,546–575 and lower.py:467–474.
* shadow:420–485. Lambda parameter, inner comprehension x and outer x at 458,477,449 all eligible, all distinct. Prints lambda, ['inner'], outer. sharing:504–665. No x (cell/free), yes i in the two comprehensions and genexpr. No item across Store in the walrus. Prints ['sharing', 'sharing'], ['asharing', 'bsharing'], end sharing, ['escaped'], escaped, ['eescaped', 'fescaped'].
* snapshots:310–395. Yes across locals, vars, dir, snapshot mutation, explicit-dict exec and eval. fast fast fast, three fast rows, still fast False, fast, end fast, after. runtime/src/call.cpp:956–998 builds a fresh mapping for optimized functions. imports.cpp:2756 uses this for dir. staged.cpp:98–118 uses supplied dictionaries. In extended:724–733 a CallEx alone would not block x, but runtime call_args_tuple does. Output star / end star.

## 5 • Borrowing oracle

**The expectation of zero extra marks fails.** I used [v_oracle](val/v_oracle) with `.venv/bin/python val/v_oracle val/v_*.py`. It checks the printed L2 against the lowered tree, walks each code object separately, requires a sole Release and checks all occurrences and barriers. This models the proposal without changing the compiler. Each .marks file has view/own, L2 code name, Python line, name, L2 temporary and possible dis matches by code/line/name at byte offsets with a zero-based component. .dis contains the instruction listings. Inlined bodies use the enclosing CPython code. I resolved ambiguous rows by evaluation order and examined repeated copies of finally. The sweep covers the seven test programs, including annotation helpers. The proposed full library sweep is future work.

[Pairs](val/v_pairs.py) ([L2](val/v_pairs.l2), [stdout](val/v_pairs.pyout)) adds chains, paired operands with different lifetimes, a conditional binding, and the size control. [Edges](val/v_edges.py) ([L2](val/v_edges.l2), [stdout](val/v_edges.pyout)) adds a check before an effect, a CallEx without a Runtime barrier, captured parameter, call handoff and finally on break and continue. Both were included in the sweep.

395 predicted sites including hidden locals. 128 have no corresponding Python load. Of 267 with counterparts, **32 L2 sites have at least one counted or checked counterpart**, 33 bytecode operand occurrences counting duplicated code. The tables give every such occurrence. Numbers before @ are Python source lines and those after it are dis byte offsets.

### Plain LOAD_FAST (11 occurrences)

| Program | Code, local, L2 temporary | Line @ offset | Why |
|---|---|---|---|
| v_stores | statements e t89 | 72 @586 | except body |
| v_errors | local_handler b t12 | 51 @188 | except body |
| v_errors | local_handler a t18 | 55 @270 | exceptional finally, normal @96 borrowed |
| v_errors | unwinding x t11 | 65 @148 | exceptional finally, normal @96 borrowed |
| v_errors | indexing a t24 | 93 @290, @348 | finally entered from handler continue and exceptional copy, normal @164 borrowed |
| v_suspend | waiting x t12, t15 | 21 @162, 22 @194 | except body |
| v_suspend | waiting x t19 | 24 @244 | exceptional finally, normal @92 borrowed |
| v_suspend | interrupted x t10 | 49 @142 | except body |
| v_edges | scope x t21 | 67 @322 | exceptional finally, normal copies @120, @186, @240 borrowed |

These are reachable only via exception edges. val/cpython/flowgraph.c:3643–66,4147–57 first removes block pushes. optimize_load_fast starts at entry and walks instruction targets and fallthrough (2909–16,2925–40,3115–41). It skips i_except edges recorded separately at 4111–19. Those cold copies never receive the optimization. A handler can still have a straight-line L2 span.

### Fused and checked instructions

| Opcode | Program, code and sites | Why |
|---|---|---|
| LOAD_FAST_LOAD_FAST | v_stores operands y t37 36 @304, flag t75 45 @608 | Partner x is middle of chain or pending across If. |
| LOAD_FAST_LOAD_FAST | v_pairs pairs a t3 17 @14, a t12 18 @74, c t23 19 @138 | Partner b survives first compare, or a survives the branch. |
| LOAD_FAST_LOAD_FAST | v_pairs pairs a,c t47,t48 26 @356 and b,c t52,t53 28 @404 | Handler and exceptional finally as above. Normal pair @296 borrowed. |
| STORE_FAST_LOAD_FAST | v_stores operands._comp52 x t5 49 @816. v_scopes _comp26 x t5 16 @110, Body._comp29 x t5 22 @90, shadow._comp32 x t5 43 @132, sharing._comp38 i t5 50 @134, sharing.genexpr i t3 53 @24. v_suspend run.genexpr v t3 79 @22 | First read fused with loop target store. No borrowed rewrite for this opcode. |
| LOAD_FAST_CHECK | v_stores operands x t104 49 @884 and t114 54 @994, statements e t94 74 @670. v_scopes shadow x t18 44 @182. v_pairs checked x t5 35 @38. v_edges checked x t6 22 @54 | Possibly empty after comprehension restore, explicit deletion, handler clear or conditional assignment. The new bound check must run **at the Let**, before even an intervening side effect. |

flowgraph.c:2711–20 forms pairs, 2963–65 gives both halves the same instruction index, 2975–81 models store/load, 3143–66 sets a single REF_UNCONSUMED bit and rewrites only the two all-load forms. Lines 3217–34 propagate potentially empty slots. The apparently competing matches of v_stores:34 t30 and :43 t68 are actually borrowed at @250 and @554. Line 36 @332 belongs to the later walrus RHS, line 49 @796 to the excluded outer loads. No extra counterpart for v_ops.

The 128 unmatched loads are 123 annotation dictionary accesses (_annN, one line per entry in .marks) and v_stores statements t39 _err51, t45 _exc50, t55 and t75 _done41, t68 _items43 (L2:744–832). CPython implements these on the stack or by control flow. _formatN does map to format. Rule 1 excludes synthetic moves, so these other hidden slots are included. Keep a separate no-counterpart category. A sweep by line or simple opcode alone loses precisely the cases above.

[v_pairs.out](val/v_pairs.out) and [v_edges.out](val/v_edges.out) both match their CPython transcripts exactly, all exits 0. Pairs prints True / True / 4 / 7 / 8 / 10 / 1 / missing / equal size True / 11 11. Edges prints early before the sole side (4,) of the bound case, side (1, 2, 3) / star across the extended call, and finally guard 0 / finally guard 1 / exit / end guard around continue and break.

### A literal observation of slot removal, outside the dialect guarantee

v_pairs.py:8–13,40–44. In v_pairs.l2:95–102 the local x t1 qualifies. Its Binary and Release precede Yield. CPython borrows it (@8). In :133–140 number is global and stays counted. Both generator factories now allocate four slots (v_pairs.cpp:213–216,228–245,254,313–316,328–345,354). **Removing the view's slot changes equal size True to equal size False** under the current layout. The first generator will have three slots against four. cpp.py:660 passes len(self.slots), generator.cpp:342–348 sizes the vector, and sizes.cpp:17,117–120 includes its capacity times sizeof(Ref) in getsizeof even before first resume. This is a prediction from the code. Preserving an empty slot would avoid it. It involves no early death and docs/dialect-spec.md:38–43 explicitly excludes decisions based on implementation sizes. Narrow “no program can tell” to covered observations. No correctness change requested for this row.

## 6 • Checks and rule 2 barriers

[v_check](val/v_check), run as `.venv/bin/python val/v_check`, and [results](val/v_check.log). I simulated the identity assertion in a process-local eval2 translator subclass. It still owns the original temporary. The helper supplies the three literal staged texts for snapshots. Across all seven runs, 185 distinct candidate sites reached an operand use and passed. This is a check of slot identity only. Here are the negative controls from v_edges on the original bindings.

| Putative mark | Independent wf with rules | Simulated eval2 identity | dis |
|---|---|---|---|
| across t4, L2:310–322 | Accept. CallEx takes t8, never t4 | passed | BORROW @40 |
| across t13, :327–334, x := x | Reject Store | passed, same object | counted pair @100 |
| across t19, :338–345, x := Logged(...) | Reject Store | detected | counted @138 |
| captured t5, :373–389 | Reject cell | detected after reset | DEREF @34, no fast match |
| caller t5, :496–497, taking(x) | Reject call argument, consumed, no Release | passed before call | **BORROW @46** |

The last row reproduces A62's distinction. val/v_edges.cpp:954–960 passes a released temporary with mask 1. The callee deletes its parameter. We see callee / owned / caller owned / end owned. Handing off the local's only count would leave the caller without it. CPython can strengthen borrowers at escape (flowgraph.c:2861–75). Its opcode cannot certify Bella's handoff. Compare pipeline/l3/lower.py:534–568 and l4/wf.py:62–80. Rule 3 must reject every such operand even if the slot still agrees at the instant of use.

* **wf2.** Check membership and uses per code and actual statement list, including Let and Do, method flags, moved arguments, handler matches, loop holds and every branch. Current pipeline/l2/wf.py:100–121,157–215,262–322,355–388 checks liveness per path, allows definitions on different paths, and concatenates try body and else at 360. Use the original separate lists for rule 2. A per-path Release is insufficient (v_stores t38), as is stopping at first use (t57). A structural refusal would catch violations even on unexecuted paths.
* **A concrete verifier gap to guard against.** v_edges.captured has x in **both** varnames and cellvars (L2:373). I changed only t5's kind from cell to local in memory. Today's wf2 accepts that tree and a kind-only implementation of the proposed test admits t5. wf.py:82–90,394–406 explains why. Require local membership **and exclusion from cellvars/freevars** and check code kind. The real resolver does it correctly (resolve.py:392–400,516–534,546–564). cpp.py:561–565 boxes captured parameters, :1437–44 reads through the cell. A mistag would read the box itself. This probe requires malformed IR. The unmodified program prints end first / first / second / end second on both paths.
* **eval2.** Compare using is before each use, preserve the original object for comparison and diagnose unbound explicitly. See eval2.py:374–402,434–492,653–718. It sees a changed cell or the old-vs-new walrus where executed. A rebind to the same object, change and restoration, bad handoff at last use, missing runtime incref, or unexecuted path can escape it. A saved reference can itself mask early death.
* **dis.** Useful for finding disagreements and classifying them, including checked loads. A marked DEREF or missing candidate correspondence deserves explicit review. Exact agreement cannot check ownership or emitted code. The counted cases in §5 have explanations independent of safety.
* **All three can miss a backend error.** The emitter could accept a valid SetItem mark but omit the container's incref (v_ops:33, L2:357–363, CPython borrows x @90), omit a bound check or move it after side (v_edges:22, C++:571–574), or skip a release for an unrelated owning temporary sharing a C++ slot. Even valid marks could be looked up by recycled slot number, or temp number across code objects. v_stores.cpp:813–830 uses t2 for different L2 loads, and cpp.py:305–314,1772–1819 explicitly reuses slots. Key by code and logical temp before remapping. The proposed bound helper should retain the unset test and unbound_local call at runtime/include/bella/runtime.hpp:1343–46 while omitting Ref::share. See also object.hpp:500–521 for the difference between get, share and release. Check the emitted operations and run the native tests with views enabled and disabled, including fast and fallback branches, throw cleanup and generator slot counts. None of the three proves that the runtime's count tests are insensitive.

### Can the three barriers write a caller fast slot?

No such writer found in HEAD. Retaining them for the initial step is conservative. Distinguish an operation occurring in the span from giving it the borrowed reference.

| Operation | Evidence and verdict |
|---|---|
| CallInlined | grammar.py:329–335, lower.py:551–559, cpp.py:495–500,526–530,559–560,1625–28,1665–72. Separate C++ body and local Refs. Iterator moved, closure cells shared. v_scopes:515,525,538 and :632ff show how the escaping store goes through free x. The caller's slot for a plain local is never passed. |
| Runtime | grammar.py:233–239, lower.py:540–577,628–630. The walrus is already a Store. cpp.py:106,1583–98 gives ordinary intrinsics values, and namespace helpers a module, plus ns only in module/class code. runtime/src/call.cpp:3417–68 can write namespace entries via import_star or setup_annotations. slice builds a value. prep_reraise_star_from :3307–16 clears the catch's exception or generator error row. No fast-local destination. |
| Locals | grammar.py:93–94, lower.py:136, cpp.py:1506–07. Shares ns in class setup. v_scopes.l2:84–87 shows the separate Store to the __classdict__ cell. Source locals() in a function is Call, with snapshot behavior in §4. |

CallEx comparison at v_edges.l2:310–322 versus v_scopes.l2:724–733 is deliberate. With an additional positional argument, lower.py:594–630 builds the tuple via list operations. t4 survives through CallEx and is eligible, giving star. The lone-star form runs a Runtime operation and blocks the span.

## Verdict

I found no valid program where the four rules as written change a guaranteed observation or permit a read after death. Keep the four rules, including the original-position bound check. Correct the oracle expectation, qualify the claim about collection timing and generator sizes, and independently validate slot kind and ownership in the checker and backend tests. The seven Python files pass `.venv/bin/python -m mypy --strict val/v_*.py`. The specific ignores in v_stores, v_scopes and v_errors exercise deliberate deleted reads, side effects returning None, and a mismatched outer operand that an inner exception prevents from running. Six native runs matched in full. The seventh matched until the named implicit-exec refusal. The proposed native pass was not implemented or run.
