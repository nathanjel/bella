# Worker 17 | Calls and ownership

Measurement and prototypes only. Work confined to val/ and normal wrapper caches.
No network, nightly status not checked. Built a copy of bench/rows.py.

**First choice is the guarded exact-list receiver.** It saved 7.49 M instructions on strings. Borrowing self at a guarded Python entry saved 7.15 M on methods, with more machinery for escaping frames. The pin can transfer a borrow directly. Moving the last use of a local instead is observably wrong. See [measurements](#measured-traffic) and [the per-form table](calls/forms.csv).

## CPython 3.15.2 findings

The proposed premise of one increment at the call is false for ordinary inlined Python calls on this pin. Python/flowgraph.c:2853–3167 simulates the operand stack within each basic block. It follows COPY and SWAP, tracks both products of a fused load together, propagates possible self through the method bit of LOAD_ATTR, flags producers still live at block exit, producers stored to a local and those whose supporting local may be killed by a store, clear or delete while they live. CALL consumes its inputs within the block like other ordinary pops. LOAD_FAST or the fused pair without a violation becomes BORROW. LOAD_FAST_CHECK remains a checking opcode. Both it and an ordinary LOAD_FAST duplicate via PyStackRef_DUP (bytecodes.c:271–291, pycore_stackref.h:621–634), which preserves an already borrowed parameter without incrementing. _PyFrame_Initialize stores the function stackref unchanged at pycore_interpframe.h:192. A live caller supports a chain of borrows. del or rebinding closes the old slot, so a borrow costs no decref and a replacement has its own ownership. Frame proxy writes in full Python preserve displaced values on the frame. Bella excludes frame writes (E-02).

Python/bytecodes.c:4386 (_DO_CALL, plain Python vectorcall and no eval hook), Python/ceval.c:2034 and initialize_locals:1773,1899 transfer the stackrefs, including the borrow tag, into slots, including matched keywords. CALL_PY_EXACT_ARGS at bytecodes.c:4615 uses Include/internal/pycore_interpframe.h:371 _PyFrame_PushUnchecked, which initializes the frame, leaving space for the instruction itself to assign self and each arg by value. CALL owns no leftover argument. The frame takes responsibility for closing the stackref. In pycore_stackref.h:531–550,651–686, CLOSE on a borrow costs no decref. Stealing to a raw owning PyObject pointer instead does Py_NewRef for a borrow. A return or yield makes its value heap safe (bytecodes.c:1566 ff). _PyFrame_Copy makes function and locals heap safe for generator creation (bytecodes.c:5848) or frame escape (Python/frame.c:54). Packing *args, **kwargs also needs real owners. CALL_EX unpacking a tuple takes new references to its elements, steals unpacked keyword references, then drops the packs (ceval.c:2074). C vectorcall receives borrowed pointers with the stack inputs protected until cleanup.

Ran counts.py on the pin. Base 2, cold and warm (2,2,2,3) for direct sys.getrefcount, f(x), f(x=x), f(*(x,)). Warm disassembly shows borrowed f and x, CALL_PY_EXACT_ARGS, CALL_KW_PY and CALL_EX_PY. E-05 diagnostic only. Ran C-9-15 and life.py before prototyping. After del of the parameter weakref is live for a last-used local and for a caller whose locals snapshot was edited. It is dead for a temporary and for a nonlocal rebound by callback. In the last-use row death follows “caller”, at replacement. The generator outlives its caller's del, and the caught exception holds the argument until its traceback is cleared. x.visit(x := new) uses old self and del self kills it before inspecting new. A last read cannot justify moving the local.

## Bella sequence and counting plan

Read docs/l2.md §5, design.md on local reads and plain entries, A76/A77 including RL-1273–76, RL-1208, C-9-20…26 and the next general work in TODO. Re-emitted bench/rows.py in Python only to inspect typed paths. In rows.preview:1589–1599, dumping's comprehension assigns i, reads t5 = Ref::share(i.get()), then t4 = rt::invoke_moving(t4.release(), {t5.release()}, 0x1, true). release empties the handle, no decref. For str(i), invoke_other uses str_of, Handed::~Handed closes the still-set argument bit then callable. Here i is immediate so only the tests execute. For a Python function bind_here exchanges the mask to zero, uses Ref::steal for a moved bit and Ref::share otherwise. bind does the same for shown/inlined code, plus keyword/default/error handling. A parameter slot releases on delete, replacement or frame cleanup, or passes to the escaping frame. The load's increment therefore need not have its decrement at the call instruction. Merely clearing its bit would restore an increment at entry.

In strings:1170–1206 the receiver takes Owned::share(parts.get()), the exact-list guard skips method creation, list_append_call reads the receiver and takes a list element reference, tv15.reset drops the temporary argument, tv7.reset the receiver. In methods:1044–62, Owned::share(p.get()), method_at, Owned::share of the found function, move to held_tv9, tv8.release() as self. Point.moved:721–24 wraps it with Param, whose exit decrefs. The boxed fallback uses load_method_owned which may clear the owner. In dicts:1322–38 d is similarly shared, generic lookup followed by invoke_method_moving mask 3, for receiver and temporary key, with immediate 0. Fib's typed recursive arguments are results of sub_fast, already handed off. Its global callable is held across each call. A counted global cannot generally be borrowed across an argument evaluation or the body (rebinding, descriptor changes).

run.py collects serial whole-process Callgrind baselines and preserves link manifests. instrument.py annotates emitted call sites in a private re-emission with L2 origins and calls counter.cpp before any move. countbuild.py uses executed namespaces from the stock traces, including prelude bodies, to limit the extra builds. No changes to pipeline or runtime.

## Conditions and proposed checks

The proof is continuous ownership by a live, unchanged slot through the last borrowed access, including exception cleanup. At each escape make an independent owner first. Mutation of the object is fine. For a first implementation use views' own fast set (function or lambda, true local, no hidden names, cells, free vars, generators or anonymous comprehension storage), one definition, one moved call position, same statement list, allowing only Line, Release and ordinary Let/Do in between, no span ends, no other use except the matching method lookup. Keep the unbound check at the load and reject jumps into the span including typed resumes. No walrus to the name between lookup and call, even on a fallback. Once the call begins the caller is suspended. Arbitrary code, including finalisers, cannot change this slot by ordinary Python access. Closure cells fail the proof. A caller in a suspended generator and an inlined comprehension need separate proofs. Preserve existing count-sensitive implementation checks (e.g. _holders in a prelude). E-05 and D-04 cover count inspection and collection schedule, not changed death on an acyclic last release.

* Plain Python, including unbound method self after a successful guard. Removing both count operations requires a distinct borrowed parameter convention. At an exact direct entry pass Obj plus compile-time mode, or a borrow mask **separate** from the handover mask. Test the actual function/code and signature. For a parameter never rebound, deleted, caught into, cell-captured or cleared implicitly, allow reads from a slot representing that borrowed value. Any independent load for storage, a return, a nested owning call, a snapshot or container gets its own owner. The callee can run arbitrary code. Upgrade live borrows before the slot can move to a frame object, including through f_back after normal return (core.cpp record_frame, frame_ends and take_ownership). Keep the slot visible to the frame throughout. On unwind always promote before the frame guard runs. Bind failures must clean up exactly the owned inputs. A generator or coroutine and closure capture start owned. Generalizing to writes requires per-slot state, closing a borrowed value by doing nothing and thereafter owning the replacement. Never blindly skip the slot destructor. The prototype restricts this to an unwritten self, leaves the common ABI untouched and uses a separate direct entry.
* A moved last fast local. Reject for mortal objects on liveness alone. lifetimes._moved knows last uses of temporaries. Even no later load on any path and a proven-bound name are insufficient. Destruction immediately at del in the callee, snapshots, a failed RHS leaving the old binding, handler/finally reads, reverse frame clearance and traceback retention are observable. Require equivalence of lifetime up to the original kill on every path as well, e.g. a separate guaranteed owner throughout plus no observations of the missing binding or else keep the binding. Immediates and immortals need no move to avoid count writes. Prefer a borrow, leaving the slot intact.
* Temporary. Preserve _moved's unique dying temporary condition and 64-place mask. A positional/keyword argument handed to a shown Python parameter has no second count to remove. A repeated temporary, callable alias, out-of-mask position, or *args pack is different. Classes and instances go through invoke_other, which strips handover except the star link. A typed construction explicitly shares again for __init__ (construct_direct, D-45). A class or __call__ can still use a stable local to replace the outer hold while leaving inner ownership intact. Never lend a temporary instead of moving it. C-9-15 shows deaths before the statement following del versus after the body for instance __call__.
* Keywords may borrow with the same stable caller, when the **actual** parameter mapping and escape contract are known. With an unchanged generic binder, drop the moved bit only for a proven borrowed slot, let bind share the parameter, retain ordinary duplicate, surplus, missing and cleanup rules. This shifts traffic. Keep * and ** packs and their release order. Never infer stability of an element from stability of its mutable container. For a direct load of a stable exact tuple used as the pack, clear its handed bit and keep the star identity link. call.cpp call_ex uses handed to set after, independently of setting star on an exact tuple. A keeper must take a strong reference. No direct fast pack was measured. Exclude stars in the first version.
* Method receiver. Preserve the object until lookup, and, for the method form only, as self until consumption. For a stable local use a lookup interface taking Obj and returning both the owning callable and a self-present bit. On ordinary getattr, hook/descriptor result or instance field, pass no self. Never clear the real local. If a method is found and invoked generically with no self count, clear bit zero, allowing Python binding to share and native code to read. On a typed exact list, use the existing guard before argument evaluation, no owner until generic fallback. On evaluation failure drop owned operands in reverse stack order, receiver before callable (RL-1208). A method descriptor found via a mutable class must be held even with a stable self.
* Callable. A stable fast local can supply f.get() with no callable handover through invoke. For a bound method this also prevents the m->refs == 1 stealing branch in invoke_method. The fast local must keep the method and self alive. For CPython _MAYBE_EXPAND_METHOD takes fresh self and function references and closes the old method stackref. A borrowed function entering a generator or surviving frame needs promotion wherever its ownership is required. Do not elide the global, class attribute or temporary owner. A walrus in life.py proves f(f := two) calls one.
* Native calls. invoke_other borrows across a builtin call already. Even reentrancy is safe with this caller proof if every keeper takes its own reference. A narrower first table can guard callable identity, shape and exact types. Python/bltinmodule.c:1998 and Objects/abstract.c:57 dispatch len to slots. list_length, tuple_length, unicode_length and dict_length on exact list/tuple/str/dict read size only. builtin_hex:1889 on a small exact int uses PyNumber_ToBase and the long formatter, no __index__ override. str(one small exact int) uses the int text path, no __str__ override. builtin_abs:368 dispatches through PyNumber_Absolute, restrict to exact small negative ints for a fresh positive result. builtin_isinstance_impl:3130 and Objects/abstract.c:2639 have a pure exact class match first, otherwise __class__ or __instancecheck__ may run. life.py observed both len and check callbacks. No blanket name qualifies. Guard failures run the original call without repeating argument effects. For list.append only the receiver is read this way, the item is kept (ops.cpp:2894).

For a general L2 change ask the author for an explicit borrow role and its interaction with Call.moved, GetAttr.method and CallEx. wf2 should independently inventory all mentions including unreachable lists (RL-1273), verify the span, allowed operand and matching self, disjoint owned/borrowed masks and fallback on guard failure, and rederive eligible parameter writes and escapes from the destination code. A move needs all-edge binding and lifetime proofs. eval2 can keep a strong shadow and originating activation, slot identity and write epoch. Assert still bound and identical before each access, after callbacks, on both exits and before promotion. Reject use after release, an unpromoted escaping slot, closing a borrow as owned, or a moved local observed before replacement. Make failures sticky like BrokenView. Last-release timing still needs differential finaliser/weakref programs. For unchanged temporary handover check existing death, mask and uniqueness rules and instrument one consumption per owned bit including failures. A pure emitter specialization introduces no new L2 mark for wf2/eval2 to see. Validate the equivalent guards and data flow at the emitting level, compare switch off/on, and key all generated units including preludes (RL-1274).

## Prototype status

The wrapper acquired the slot and wrote rows-base.cpp. cmp with rows.preview succeeded and test_count.py passed all four tests. variants.py makes the exact-list change only on the list arm, and separately clones Point.moved for the guarded typed receiver. The clone sets up an empty self slot before enter_frame can throw. The guard installed immediately after filling the slot with the borrowed word disarms it on normal return without a frame object, otherwise increments before frame cleanup. The stack segment retry passes the same borrow. This only works for the checked body with self read and never written in both typed and boxed code. The function itself stays held, and the fallback still owns the receiver. escape.py changes Point.__init__ at runtime, catches and retains an exception below Point.moved, then exercises an exception leaving the method. CPython observed three then two live weakrefs respectively and none after traceback clearing. check_escape.py compares both binaries. The first mypy check caught a wrong ignore code for method assignment, fixed. Ruff found unused imports, loop captures and import placement during development, fixed.

## Stock trace cross-check

The first build finished. Whole Ir on rows with one repetition from the independent stock profiles is 196025636, 222843236, 498581514, 671588646, 1018593886, 455403641, 253395104 in bench order. By val/profile/analyse.py Profile, f_fib_body receives 1 + 635620 entries including recursion, f_Point_moved_body 300000, f_Point_init_body 300001. Inclusive Ir of the work functions fib27, loops, methods, strings, dicts, sorting, dumping is 103924101, 130714479, 406469299, 579481139, 926421682, 363302080, 161185514. The rest of the process is substantial, including imports. Slugs matched exit and both streams at 125700137 Ir.

## Before and after

Markdown matched exit and both streams at 410703081 Ir. Hand transformations applied directly to rows-base.cpp, one edit per binary, pipeline.build._compile with PROGRAM_FLAGS and the original link order and objects except this module. Each run under Callgrind, --vgdb=no, one repetition, no affinity changes, seed zero. Baseline and both edits agreed on row and result with the pin, exit zero and no stderr.

| Row | Whole before | Whole after | Work before | Work after | Whole saving per loop turn |
|---|---:|---:|---:|---:|---:|
| strings | 671588646 | 664099221 | 579481139 | 571976964 | 24.96 |
| methods | 498581514 | 491429957 | 406469299 | 399313645 | 23.84 |

Work is inclusive f_strings or f_methods. Strings self Ir fell 102600190 to 95100183, 25.00 per turn. The methods loop body function's self fell 44700223 to 41100233, 12.00 per turn. The moved body changed from 79499990 self to 76499736 plus 255 for the one ordinary call. 299999 direct point_view calls and one fallback. Further effects include collector candidate work and code placement. These are instruction changes, no wall speedup claim.

The prices build measures an extra share and destruction across an opaque read versus the same read without them (prices.hpp, noipa keeps both symbols, 10000 calls per type, inclusive Ir divided by entries minus the matching one-instruction control, same link as strings plus prices.cpp compiled with LIBRARY_FLAGS). Program / library Ir per pair were 11 / 10 for immediate, 19 / 18 for immortal None, 36 / 37 for a mortal string, 28 / 29 for a warmed list. Only mortal objects have count writes. A model using these prices for argument/receiver/callable **fast loads** is a scale estimate, not the exact self cost in situ. It uses list prices for other mortal objects, misses new cycle candidates, register allocation, branch elimination and cleanup on unrelated paths. The actual change for both hot receivers is smaller.

check_escape.py passed on both binaries, stdout, stderr and status equal to CPython. Both variants are proofs of concept in emitted code, with no change to L2. A reusable typed optimization would need to recognize the pattern across L3._handed and L4 lowering or match it at the emitter. Verify stable source slot and resume/fallback ownership independently, including L4 checks and normal exit with a retained frame, before applying to arbitrary functions. Neither test establishes safety for writable receivers.

## Scope of the census

One whole process per row (one timed repetition), slugs and Markdown from targets.toml in targets with run_targets.env_for(0). For rows compare CPython name and result fields and check timing syntax, stderr and exit. For targets match recorded stdout, stderr and exit. Counting builds are for occurrence counts only. Uninstrumented builds supply Ir. The counted events are emitted L2 Call, CallEx and typed calls, including calls emitted for Python language constructs, in the drivers, imported Python units, staged and prelude code. No implicit C++-internal calls (e.g. descriptors, protocol hooks or the extra __init__ within construction), named L2 runtime intrinsics, or calls completely eliminated by typed range lowering. The counter sees the callable before the move and after lookup and argument evaluation, even on a binding error. Method load events are separate and earlier. Counted code covers the namespaces with f_* or module_body symbols in the baseline traces (48 for rows, 64 slugs, 125 Markdown, union 134 including shared m_main for three different main units). Other linked units reuse their original objects. A path newly taken only under instrumentation outside this set would be missed.

[forms](calls/forms.csv) groups by call form, [details](calls/details.csv) additionally separates syntax, destination and source unit type, [totals](calls/totals.csv) aggregates. Star takes priority, then explicit keyword, then actual self present or bound Method, then direct shown Python with exactly its positional parameters and no other parameter kind, hidden PyFunction or native Builtin, Class, remaining Python and other. A method-bit lookup yielding a plain callable with no self is classified by the destination. See details for syntax C/M/X (plain operand layout / method layout / packed), K for explicit keywords and + for self passed. Exact includes a generator with matching shape, while the read-only filter requires bind_here. Hidden includes C stand-ins. Unit M is main general, T main typed, U dependency, V dependency using program flags and P prelude. Details lower-case pure filter letters l/h/s/t screen len, hex, str and exact-match isinstance by native kind and name or str identity, arity and value types. Name checks are census filters only. Real specialization needs identity.

CSV roles a = explicit argument, r = method object before optional removal (cost '-' if removed at lookup), f = callable, load = receiver at lookup including lookups with no call. Origin fast = direct user fast Load (single definition, including generator slots for the census), counter = typed machine-loop local already materialized as an immediate, global = Load global, const = L2 literal, temp = other expression or merge including cell/mapping reads, elided = exact-list callable never loaded. Star counts a tuple and optional dict as actual L2 operands, packed counts their elements separately. *_word_i includes immediate values regardless of origin and overlaps the source breakdown. Cost tags i = word, s = immortal, u = mortal exact string, m = other mortal. *_ir estimates only direct fast loads, r_ir excludes dropped receivers, load_ir counts them at lookup. *_span screens straight-line fast local opportunities, *_read intersects with an exact shown bind_here code whose parameter is unwritten (no store/delete, exception alias or cell). *_outer counts screened operands whose outer hold could disappear while keeping inner binding untouched on native, hidden, class, append and other paths. These are candidate counts before label, hidden-runtime-contract and profitability checks. temp_moved counts temporary arguments passed with a handover bit, including operands that native callees leave to caller cleanup.

## Measured traffic

Dynamic calls, mutually exclusive forms. Main and prelude are overlapping breakdowns of total.

| Row | total | exact | method | builtin | class | keyword | star | python-other | other | main | prelude |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| fib | 655506 | 636618 | 1877 | 13988 | 2257 | 151 | 253 | 361 | 1 | 635633 | 14580 |
| loop | 19885 | 997 | 1877 | 13988 | 2257 | 151 | 253 | 361 | 1 | 12 | 14580 |
| methods | 619886 | 997 | 301877 | 13988 | 302258 | 151 | 253 | 361 | 1 | 600013 | 14580 |
| strings | 919887 | 997 | 301878 | 313989 | 302257 | 151 | 253 | 361 | 1 | 900014 | 14580 |
| dicts | 919886 | 997 | 301877 | 13989 | 602257 | 151 | 253 | 361 | 1 | 900013 | 14580 |
| sort | 19887 | 997 | 1877 | 13989 | 2258 | 151 | 253 | 361 | 1 | 14 | 14580 |
| json | 59924 | 997 | 1879 | 14012 | 42267 | 152 | 253 | 362 | 2 | 40015 | 14609 |
| slugs | 24598 | 1187 | 2486 | 17054 | 2798 | 263 | 308 | 498 | 4 | 131 | 18861 |
| markdown | 114240 | 6878 | 27741 | 66974 | 9978 | 654 | 740 | 1221 | 54 | 112 | 42842 |

Argument origins before star unpacking. The final two columns overlap the others. Writes counts fast arguments with real count traffic, one increment and eventually one decrement per pair.

| Row | a | a_fast | a_counter | a_temp | a_global | a_const | a_word_i | writes |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| fib | 669728 | 20068 | 0 | 641952 | 2563 | 5145 | 638311 | 12128 |
| loop | 34107 | 20068 | 0 | 6332 | 2563 | 5144 | 2690 | 12128 |
| methods | 934109 | 20068 | 0 | 606332 | 2563 | 305146 | 902692 | 12128 |
| strings | 934109 | 20069 | 600000 | 306333 | 2563 | 5144 | 602690 | 12129 |
| dicts | 1234108 | 20069 | 0 | 906332 | 2563 | 305144 | 902690 | 12129 |
| sort | 34109 | 20069 | 0 | 6332 | 2563 | 5145 | 2691 | 12129 |
| json | 74180 | 60107 | 0 | 6353 | 2567 | 5153 | 42697 | 12157 |
| slugs | 43969 | 25625 | 0 | 8017 | 3092 | 7235 | 3711 | 15012 |
| markdown | 172720 | 95371 | 0 | 32488 | 15601 | 29260 | 34025 | 54382 |

Fast loads and pair price estimates in Ir. Receiver and callable columns count mortal fast loads within load_fast and f_fast respectively. Every row has one more lookup than arrival at a method-layout call. Lookup numbers include the extra receiver.

| Row | a_fast | a_ir | loads | load_fast | receiver | load_ir | f_fast | callable | f_ir |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| fib | 20068 | 493958 | 2312 | 1010 | 791 | 27265 | 1078 | 1055 | 31008 |
| loop | 20068 | 493958 | 2312 | 1010 | 791 | 27265 | 1078 | 1055 | 31008 |
| methods | 20068 | 493958 | 302312 | 301010 | 300791 | 8427265 | 1078 | 1055 | 31008 |
| strings | 20069 | 493986 | 302313 | 301010 | 300791 | 8427265 | 1078 | 1055 | 31008 |
| dicts | 20069 | 493986 | 302312 | 301010 | 300791 | 8427265 | 1078 | 1055 | 31008 |
| sort | 20069 | 493986 | 2312 | 1010 | 791 | 27265 | 1078 | 1055 | 31008 |
| json | 60107 | 934962 | 2315 | 1011 | 792 | 27294 | 1079 | 1056 | 31037 |
| slugs | 25625 | 625360 | 3151 | 1331 | 977 | 35632 | 963 | 939 | 27663 |
| markdown | 95371 | 2210911 | 23089 | 14463 | 12974 | 408028 | 20282 | 20240 | 587613 |

Option (a) read-only parameter and self candidates, callable span, option (d) narrow table and wider native/class/hidden/other outer holds. Counts of operands. The pure and outer candidates overlap.

| Row | a_read | r_read | f_span | pure | a_outer | r_outer |
|---|---:|---:|---:|---:|---:|---:|
| fib | 1206 | 245 | 904 | 1767 | 17586 | 633 |
| loop | 1206 | 245 | 904 | 1767 | 17586 | 633 |
| methods | 1206 | 300245 | 904 | 1767 | 17586 | 633 |
| strings | 1206 | 245 | 904 | 1767 | 17587 | 300633 |
| dicts | 1206 | 245 | 904 | 1768 | 17587 | 300633 |
| sort | 1206 | 245 | 904 | 1767 | 17587 | 633 |
| json | 1207 | 245 | 905 | 41779 | 57622 | 633 |
| slugs | 1340 | 214 | 760 | 2086 | 22482 | 951 |
| markdown | 10200 | 8263 | 19409 | 8827 | 78219 | 5233 |

Same candidates at measured pair prices, Ir. Gross opportunity before added guards and upgrades. Labels *_read do not include generator entry. No extra saving for (b) or (c).

| Row | a_read_ir | r_read_ir | f_span_ir | pure_ir | a_outer_ir | r_outer_ir |
|---|---:|---:|---:|---:|---:|---:|
| fib | 27339 | 7105 | 25962 | 47833 | 436897 | 16519 |
| loop | 27339 | 7105 | 25962 | 47833 | 436897 | 16519 |
| methods | 27339 | 8407105 | 25962 | 47833 | 436897 | 16519 |
| strings | 27339 | 7105 | 25962 | 47833 | 436925 | 8416519 |
| dicts | 27339 | 7105 | 25962 | 47861 | 436925 | 8416519 |
| sort | 27339 | 7105 | 25962 | 47833 | 436925 | 16519 |
| json | 27368 | 7105 | 25991 | 488181 | 877815 | 16519 |
| slugs | 30921 | 6206 | 21776 | 56829 | 553024 | 24859 |
| markdown | 242991 | 239199 | 562516 | 247252 | 1806553 | 141313 |

## Interpretation

Start with the exact-list guard. About 1.12% of the entire strings process went away with no change to function entry, method semantics, or L2. The dict receiver has the same volume. A possible next test is a guarded exact dict.get that keeps the descriptor but passes d.get() with bit zero clear. Key equality may call Python, so the stable caller proof must survive reentry. That change was not measured. The guarded Point entry saves 1.43% of methods but duplicates code and needs frame escape handling. The 300000 method calls also take a function count. Its source is lookup, not a local. No general saving for that callable is included.

In this local rows-base binary, objdump locates p's load at 0x20a9b55, null, word and flag checks through 0x20a9b6e, addl of its count at 0x20a9b74 and spill at 0x20a9b7a. The separate function count is at 0x20a96a8. Receiver reload and clear at 0x20a96c1 and 0x20a96c8, call at 0x20a96db. The callee stores self from rdx at 0x20921b1 into -0x38(%rbp), d into -0x40. Normal self teardown loads and clears this slot at 0x2092ea4, branches on object, immortal, unique, zero and buffered, with the buffered decrement and store at 0x2092ee9 and 0x2092eed or a slow path. Addresses identify the instructions, the measurement uses counting builds and self deltas above.

The 635620 recursive fib operands are already moved subtraction results (635621 including the seed constant). No extra share saved there. All a_temp positions in these inputs are in the handover or equivalent typed cleanup class. This includes typed specializations where the operand is reset after use or held across construction, without implying the callee steals it. The two strings reads of i per turn are the machine counter, no local heap count to save. The 40000 extra str arguments in json are immediate local loads. The pair-price estimate for them is 440000 instructions of possible tests and overhead, zero count writes. loop has no calls in the timed loop. The repeated 19873 non-main calls across the first six rows include the work of importing json even when unused. Do not extrapolate 20068 fast arguments to the arithmetic loops.

On Markdown 59171 of 78219 outer argument opportunities are to native Builtin, 11940 hidden PyFunction, 7068 class and 40 other. Slugs has 16289, 3530, 2659 and 4. Under the narrow filter Markdown has 7844 len operands, 976 exact-match isinstance operands, 7 str and no direct fast hex. Slugs has 1937 len and 149 isinstance. Exact shown read-only argument and self estimates together are 482190 Ir on Markdown and 37127 on slugs, about 0.12% and 0.03% respectively. The broader outer argument change alone suggests 0.44% each before overhead. The local callable case (about 0.14% on Markdown) needs no borrowed parameter ABI. The 19409 screened local callable loads there include bound methods, so test the cleared callable bit explicitly. Prefer guarded local receiver specializations and a local callable experiment over changing every function prologue.

The finaliser row of life.py rebinds a cell while the call runs. It prints callback, in original, die original, live False, caller. The unbound row prints unbound before any effect and calls effect only on the next bound invocation. These are counterexamples to crossing a cell or sinking the bound check. For a wrong temporary borrow expect delayed death, for a wrong move or missing promotion expect early death, for an invalid receiver or callable span expect the new target instead of the original. For a wrong native classification expect a reentry or retained-value error. The narrower proof does not depend on purity of all builtins.

## 1. Files

All paths below except this report are under val/calls/. No tracked file changed.

- val/REPORT.md records evidence, design alternatives and results.
- rows.py is the unchanged bench/rows.py build input.
- life.py probes lifetimes, snapshots, callback writes, argument effects and protocols.
- counts.py probes borrowed counts and adaptive bytecode on the pin.
- run.py builds stock binaries, records link manifests, checks output and runs Callgrind serially.
- variants.py applies the two hand edits and inserts the calibration workload.
- prices.hpp defines the matched share/drop and control symbols.
- prices.cpp instantiates the dependency version under library flags.
- escape.txt is the original extra workload for the retained-frame check.
- escape.py contains the shortened row plus that workload with import placement and the method-assignment ignore corrected.
- check_escape.py compares both binaries to the interpreter.
- instrument.py records L2 origins and inserts probes at general and typed call sites in private copies.
- counter.hpp declares the private call, load and parameter counters.
- counter.cpp classifies live operands and aggregates records without retaining values.
- countbuild.py rebuilds reached units under raw/observed and relinks privately.
- tables.py reads counter data and Callgrind and produces the CSV tables.
- test_count.py checks decoding, L2 origins, invalidated spans and edit anchors.
- forms.csv is the per-form census of calls, origins, costs and opportunities.
- details.csv breaks down forms by syntax, unit, native filter and destination.
- totals.csv gives program totals.
- rows-base.cpp is the wrapper output.
- rows-append.cpp is the exact-list receiver prototype.
- rows-point.cpp is the guarded self prototype.
- rows-prices.cpp is the calibration entry.
- escape-base.cpp is the original retention test translation.
- escape-view.cpp is the retention test using the borrowed entry.
- rows.preview is the Python-only preview checked against wrapper output.
- rows.count is the annotated preview for inspection.
- build.log records the wrapper result.
- base.log records builds, measurements and comparisons.
- mypy.log records the initial annotation errors before cleanup.
- rows-base is the stock rows executable.
- rows-append tests the exact-list receiver.
- rows-point tests the direct entry.
- rows-prices runs the calibration.
- rows-count collects dynamic row counts.
- escape-view tests frame retention.
- [scratch.md](calls/scratch.md) lists each generated raw file and purpose.
- raw/ holds generated stock and counted target executables, emitted copies, link inputs, probe objects, Callgrind dumps and logs, and per-run count CSVs. These and __pycache__ are scratch. The wrappers also populated normal build caches. val/calls/ including all local scratch occupies about 1 GiB.

## 2. Checks and reproduction

Run from the root with a fresh val/calls/raw directory for a fresh revision. The private observed objects are reused by original object filename, so use a new scratch directory after changing instrumentation.

- .venv/bin/python -VV reported Python 3.15.2.
- cp bench/rows.py val/calls/ followed by .venv/bin/python val/wbuild.py base val/calls/rows.py > val/calls/build.log 2>&1 printed built base and exited 0.
- PYTHONHASHSEED=0 .venv/bin/python -P -s val/calls/life.py passed on each iteration, final 11 rows including finalizer and bound.
- PYTHONHASHSEED=0 .venv/bin/python -P -s val/calls/counts.py printed base 2 and cold and warm (2,2,2,3) with the adaptive disassembly.
- PYTHONHASHSEED=0 .venv/bin/python -P -s conformance/cases/C-9-15*.py exited 0, including early del, receiver, C, star and binding error rows.
- Python-only .venv/bin/python heredocs using oracle.program_types and build.to_cpp emitted rows.preview, rows.count and checked the escape transform (95318 to 98115 bytes). PYTHONPATH=val/calls .venv/bin/python heredoc applied variants.append, point and prices, producing 77178, 79979 and 77553 characters on the preview. cmp val/calls/rows-base.cpp val/calls/rows.preview passed.
- .venv/bin/python val/calls/test_count.py Counts.test_packed Counts.test_method Counts.test_tags passed 3. .venv/bin/python val/calls/test_count.py passed 4.
- PYTHONHASHSEED=0 .venv/bin/python -P -s val/calls/escape.py printed normal 2 and retained and cleared rows. .venv/bin/python -m mypy val/calls/escape.py initially rejected the ignore code and then passed.
- PYTHONHASHSEED=0 PYTHONDONTWRITEBYTECODE=1 PYTHONUTF8=1 BELLA_TYPED=on BELLA_FIDELITY=exact .venv/bin/python val/calls/run.py base >val/calls/base.log 2>&1 exited 0. Runs valgrind --tool=callgrind --vgdb=no with per-input output/log paths for all nine stock runs, append, point and prices. Both escape comparisons passed. 136 emitted units counted across three programs, no unmatched namespace, all nine counting outputs matched. Only one measurement at a time.
- PYTHONPATH=val/calls .venv/bin/python heredocs reading profile(), prices() and the link manifests checked work Ir, probe deltas, namespace coverage and call counts as above. diff -u val/calls/rows-{base,append}.cpp showed only guard, receiver load and release edits. nm val/calls/rows-base and objdump -d --no-show-raw-insn on f_methods_body and f_Point_moved_body confirmed the addresses above.
- .venv/bin/python val/calls/tables.py passed twice. .venv/bin/python CSV checks reconciled argument, receiver and callable origins, temporary handover and form totals for all 9 programs.
- .venv/bin/ruff check val/calls/*.py passed after initial findings and fixes. .venv/bin/python -m mypy --follow-imports=silent val/calls/*.py passed on 11 files after prototype typing fixes. .venv/bin/python -m mypy val/calls/*.py reports only the existing val/slots.py:12 unannotated _KEPT list. No pipeline or tools/ files changed.
- git diff --check passed. git status --short showed only ?? val/.

## 3. Not finished

No production change requested or made. The final typing cleanup of measurement scripts was checked with Python-only tests and table regeneration. The expensive binaries were not rebuilt after those annotation edits. No proof for arbitrary stores into borrowed parameters. No wall timing, compiler-wide pass, dict specialization or per-instruction trace of every caller. Counts price gross opportunities with the stated calibration. Full suites, corpus, target suite, conformance recording, network/nightly, L2 evaluator, ASan and production feature toggles were not run. No new case or baseline.

## 4. Questions for the author

- Should L2 admit a stable-local borrow at call sites, distinct from Call.moved and present Load.view? Today the latter requires one Release and forbids method loads and calls. The candidate tables bound the benefit. The two measured typed edits need no new L2 semantic rule when done locally. A reusable L2 annotation needs a decision on role, caller ownership, dynamic fallback and the independent validators.
- Is the read-only parameter convention worth a general entry variant, or should the work stay with guarded typed receiver paths? The measured near 7.15 M whole-process saving on methods depends on an unwritten self, while ordinary read-only argument candidates price at just 0.243 M on Markdown and 0.031 M on slugs. No new deviation or change to D-45 proposed.

## 5. Outside the task

val/slots.py:12 fails standalone strict mypy through its consumers. Left untouched. No new compiler mismatch established.
