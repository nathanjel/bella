# Worker 11 · C5 throw census and design

**Start with sequence exhaustion and the weak-reference hash field.** Together they account for 1,762 of 3,262 Python exception throws (54.0%) and 134.49 M of 232.37 M Python unwind instructions (57.9%). The first crosses a Python call into a runtime iterator catch. The second is a local prelude try. A local pass alone misses the largest cost. The four local shapes evaluated here offer 779 throws and 29.75 M unwind Ir, 1.92% of whole-process instructions. With selected runtime and cross-call paths the gross opportunity rises to 2,503 throws and 177.05 M Ir (11.42% of whole). These figures assume the proposed guards succeed. In the standalone sequence prototype, 1,000 loop-end throws disappeared, reducing inclusive measure from 98.37 M to 8.30 M instructions. No driver was changed.

[Every throw](c5/inventory.csv) · [Static census](c5/static.csv) · [Rank and target budgets](#rank-and-target-budgets) · [Design](#selection-by-idiom)

Read CLAUDE.md, REPORT-profile and REPORT-throw. No nightly query (network excluded). No compiler or runtime changes.

Pilot on the profile's cached slugs completed with matching output and 141,236,619 Ir, 206 throw markers. The cached driver directories disappeared before stack tracing (no deletion command issued). Rebuilt all six with the same build API and slot as wbuild, copies in val/c5/raw. The first hand probe, end.py, prints 8000 and a direct IndexError at line 10 on the reference. wbuild produced end-base.

## Static exposure

[Full AST counts](c5/static.csv). The build's find_program_modules and its library predicate select 159, 163, 173, 165, 171 and 167 sources in registry order. Shared files count once across the union of 185. Include frozen sources and the actual shim text compiled, exclude vendored applications, generated text and native modules. Also walked all 346 case files and separately the 57 top-level prelude Python sources. Count each simple-name handler of an ordinary one-statement try once, even if it has siblings, else or finally. No tuple, dotted, bare or star handlers. Class names and callee names are spellings. For assignments, expressions and returns take the root of the value. No descending through wrapping calls or conditions to charge additional sites. These are candidates, without a type, frequency or reachability test.

| Statement and exception | Library union | Cases | Prelude |
|---|---:|---:|---:|
| All counted handler pairs |517|556|134|
| import / ImportError |60|3|0|
| attribute / AttributeError |51|8|17|
| subscript / KeyError |42|2|1|
| next / StopIteration |11|2|9|
| subscript / IndexError |6|1|0|
| int / ValueError |4|0|0|

Several runtime catches have no such try in Python. Separate proxies in the CSV count all direct getattr calls with three positional arguments (194 library, 29 cases), hasattr with two (165, 133), .translate calls (17, 36), star imports (24, 3) and classes defining __getitem__ and no __iter__ directly (17, 36). Of those classes, 3 and 5 contain a return of a subscript in the method's AST. Inheritance, nested code, mutation and the identity of the callee are unresolved. No reliable AST count for a private state cell, the class namespace fallback or a descriptor inside optional lookup.

## Inventory method and first reconciliation

Running native and Callgrind processes serially, in targets, with run_targets.env_for(0), targets.toml arguments and byte/status assertions against targets/expected. No CPU pinning. Exact typed builds, CPython 3.15.2 and host GCC 16.2.1, outside the reference GCC image. The earlier throw worker's implementation is described in REPORT-throw, but this tree's core.cpp still calls raise from raise_new. Compare measurements on the same binaries.

* The separate observer trace.cpp uses LD_PRELOAD on these single-threaded executables. At __cxa_throw read the actual RTTI and, for PyError, the exception instance's class. Read FrameRecord from the main executable's current_frame_v (nm offset plus load bias), down the caller chain. Save the native IPs and stack positions with _Unwind_Backtrace. At __cxa_begin_catch pair by object address, retaining every intermediate catch through __cxa_rethrow. The last matching catch is the consumer. Count frames that disappear, excluding the surviving catcher, instrumentation, inlining and tail calls. Match native stack positions, using the next caller when outgoing argument space changes the top's stack pointer. Count visible Python frames by checking the surviving suffix by address and code, allowing a changed line. A local Python catch can still unwind several native frames. Hidden preludes have native names, no Python frame. PCs resolve through nm -nC. No raw addresses in the published census.
* C++ enters a catch with the old line still set. Match the destination's line against nested protected suites from inside out, using the pinned source and the actual class, to get the except line. The selected handler's source determines use. Drop means no direct binding, explicit inspection or raise in that suite, not a proof about its callees, finalisers or match expressions. A new raise may retain context even with no binding. Runtime filtering on class alone counts as drop.
* The original executable without preload runs under Callgrind 3.28.1 with --dump-before=__cxa_throw and --vgdb=no. Charge inclusive _Unwind_RaiseException and _Unwind_Resume from each marker to the next, including C++ rethrows. These are instructions (Ir), not wall time. Excludes allocation, handler work and traceback maintenance, as well as native dispatch outside those two symbols. Not a claim that the entire interval belongs to the throw. Callgrind can charge an incoming __cxa_throw edge on either side of the marker (slugs has two in one interval and zero in another). Check the total edges, one initial unwind per marker plus the interval's rethrows, whole Ir against the log and event totals against the independent ABI walk. Nested throws would need care if an earlier unwind resumed in a later interval.
* Rebuilt slugs passed both invocations. 141,453,435 Ir, 206 initial throws, 32 rethrows, 11,578,873 Ir in the two unwind functions. Two throws are native AttributeError carriers, distinct from the subsequent Python exceptions.

## Shared semantics of the proposed lowering

Keep the existing structured L2 and evaluator. Propose a late selection of equivalent C++ for specific operations. If made a pass, register a PassSpec after lifetime placement and wf2. Preserve scope, types, lifetime and line facts, check the selection against the actual def-use chain and enclosing regions, and issue and validate a certificate for any removed check. Retain the original path on guard failure. No Python annotations alone justify an exact type. No status convention across arbitrary calls.

pipeline/l2/lower.py constructs G.Try(body, handlers, orelse, finalbody). Each G.Handler(match, type, name, body) has a separate block computing a type temporary only on arrival, at the handler's own line. Start with one ordinary non-suspending handler, empty finalbody, a simple-name match (Line and Let of Load, with its normal lifetime operations), and a single failing candidate Let(t, GetItem(obj,key)) or Let(t, GetAttr(obj,name,method=False)) feeding a Store or Return. Accept operand computation before this operation, including calls, only on the ordinary throwing path for those computations. Restrict the optimization to the selected operation. Never repeat an operand, hash, equality comparison, conversion or lookup. A failure from a different operation, including a callback in the selected helper, still runs the original catch.

Proposed C++ implementation of try_handlers:

1. Put a stable initially empty optional PyError outside the try. Split the exact primitive just at its own raise. On a hit preserve result ownership and existing release/store/return logic. On a miss build the same object with the very same args, fields, cause, suppression and context. Factor core.cpp's raise through the context walk including cycle breaking, then construct the carrier directly in its final slot. A PyError copy alone does not set raising_owner. Restore the correct raising state across intervening releases and nested errors as on the throw path. Any failure building it still throws normally.
2. On that miss leave the try's inner RAII scope before entering the handler, bypassing normal-path statements. Use a structured branch with a shared emitter routine for the real catch and the status arm. No jump into a C++ catch. Preserve the region boundaries, owned and moved call arguments, views and slot reuse. Release operation-internal keepers as usual, then live owned temporaries of each exited region newest first, including iterators after newer body values. Use the same declarations/destructors or the same computed unwind list, never both. Keep outer live values. Explicitly propagate the exceptional-exit condition to any cleanup that watches std::uncaught_exceptions, or exclude that site. See docs/l2.md §§5 and 8.1 and A93.
3. At the same point as the first line of the catch, call frame.arrived(error) while frame.line is still the failing expression's. Preserve recorded, BARE_RAISE, traceback identity, the frame object's eventual ownership of the locals and the caller chain. Then reset the region's stored hidden variables to none_ref in reverse creation order (_synthetic_stored), flag the exception for else, enter Handling, and run match, exception_matches and the body in the existing order. Keep the current line updates for all of them. Preserve the as-name store and None/delete cleanup on every exit. Keep the exception alive through Handling destruction. Allow bare raise and sys.exception(), including in callees. New exceptions must chain as today. Else runs only on normal body completion. Never recatch a handler's own failure in its original try.
4. A spelling like KeyError is insufficient. check_builtins_binding forbids rebinding __builtins__ itself, not shadowing individual globals. Follow the dynamic identity guard precedent of range_here and is_str_type. Do not speculatively load a handler name before a failing operation. Either require a validated stable identity or do the original delayed match, including any resolution errors, in the status arm. On mismatch propagate the already recorded error outside this try via an owning throw preserving recorded and raising_owner, with no second chaining. rt::rethrow uses C++ throw; it only works in a real catch. Do not use it for this branch. Leave uncertain matches on the ordinary path until such propagation exists. Exclude tuples, computed targets, except*, custom dispatch and nested protective regions initially. exception_matches actually validates all members then uses the real subtype relation. Never replace that with Python isinstance or issubclass.
5. Exclude intervening finally, with, suspension, generators, async and a hidden cleanup that cannot be replayed. A surrounding finally still has to run on every exit in the original order, including unmatched propagation and replacement raises. flat_handlers is a different implementation. A future status arm there would have to enter the generator catch dispatcher with frame.arrived, the active row's clears, gen_caught, pc and parent restoration, then gen_handling_push/pop and gen_rethrow, preserving all slots across suspension. A direct jump to the suite would miss those effects.

No object elision in this design. Even except/pass can have visible evaluation of the exception type or callbacks. Only elide with proof that no user code runs at creation, no observer can see the value, context, traceback, retained objects or count changes, and no observable collection shifts. D-04 allows different cycle collection timing and member order and runtime-specific counts. It still specifies the collector and cyclic protocol. Do not assume it licenses skipping a candidate that could trigger callbacks or change a finaliser observation. The transient object can affect possible_root. Preserve allocation and lifetime. Tracing, profiling, monitoring and audit hooks are excluded by E-03. No hook event suppression assumption for a future dialect that supports them.

Reference evidence in c5/observe.py: the dynamic matcher sees KeyError already handled. Neither metaclass check prints. A helper sees the same KeyError with args (3,), RuntimeError context and traceback line 35 both before and after a bare raise, while f_lineno advances to 39 and 43. A finally inside __getitem__ sees IndexError even though the loop silently ends.

## Selection by idiom

### Old sequence end

This is not a G.Try in re. The consuming edge is G.Iter then G.ForNext (or another consumer reaching iterator_next) with Iterator::SeqIt. At the producer look for a normal, non-suspending __getitem__ with a tail GetItem feeding Return through lifetime operations, outside all handlers. re/_parser.py:168–171 has a slice branch. Execute isinstance and the branch and read self.data normally. Only the integer arm at 171 qualifies. No rewriting the iterator in terms of len, no reading self.data from the caller. Even a discarded IndexError goes through a Python frame. For example, a finally or a callback could observe it.

Propose a second, explicitly passed error output for selected entries along SeqIt → getitem → call_special → call_as_method → invoke → that exact function. Resolve the real slot each step and check the actual entry, receiver and normal binding, with no different descriptor, method override, trampoline, stack switch or re-entrant use of the output. Only that activation receives it. Preserve method hold, arguments, self, index, return path and recursion accounting. Ordinary invocation and direct subscripting never get it. At the tail, exact list plus immediate int allows item_here. On a hit share the item, on a proven out-of-bounds index create the normal list IndexError into the caller's slot. All other outcomes throw normally. Unset is meaningful here only with a filled error slot. Leave the exceptional frame unmarked with MarkedFrameGuard (or explicitly signal an exceptional FrameGuard exit). This records and detaches the same traceback and transfers escaped locals before returning through the call cleanups. No increments on failure. In SeqIt do the usual finish (exchange seq to Unset, decref), then destroy the carrier, then the index. Keep the original IndexError/StopIteration catch for all slow paths. This extends only selected transport paths, with no skip of user code that happens to raise the same class. The prototype below exercises transport through the current call chain without changing the shipped ABI.

### Empty weak hash and missing descriptors

runtime/prelude/_weakref.py:137–140 has Try(Return of GetAttr(self, "_hash")), match AttributeError, pass. cpp.py already selects state_get for the prelude's own fields. Specialize only the private state_cell path in ops.cpp. optional_state returns Unset on an empty cell, but on a null cell it calls optional_getattr. Instead guard a real cell and use state_get's original fallback on null. A present cell returns a shared value. An empty cell must still build the precise AttributeError message, name and obj and enter the hidden handler. Leave the subsequent weak target lookup, dead-target TypeError, hash callbacks and write untouched. Do not fast-path an arbitrary object exposing the same attribute name.

The ABC path is a different mechanism. optional_getattr calls getattr_impl with suppress, yet the type.__abstractmethods__ descriptor (types.cpp type_abstractmethods_get) can still throw. Specialize inside the descriptor dispatch only when the exact original getter has actually won and the enclosing suppression mode would consume this getter's own error. Reuse its type check and own attrs.find, on absence build the same error, run the same cleanup through the optional catch and return Unset. type_lookup alone would read inherited entries. No interception of a user descriptor. Similarly _collections.py:_od:956–957 calls a particular slot's __get__ inside a try. Requires an identity-guarded descriptor-status call with original argument binding and receiver validation. Defer it.

A plain GetAttr in inspect._signature_from_callable at 2477 or 2489 is local. For an exact ordinary function with unchanged lookup and no user descriptor/hook, split the final generic_getattr miss before raise_attribute_error, preserving getattr_site's attribute-error context and the match block and else. The suppress path used by hasattr and three-argument getattr already handles many clean misses. Blanket substitution of optional_getattr can conflate deeper errors and module lazy lookup. Leave arbitrary module attributes, __getattr__, method loads, proxies and descriptors on the existing path.

### Local subscripts and runtime table lookups

* re/_parser.py:243–244 is a GetItem after an attribute read, storing char. Guard exact str and immediate int, check bounds with the same negative-index handling as str_subscript, use the normal character result or prepare its IndexError and enter the local handler. Preserve self.next assignment and return. The second probe at 250 has a different replacement raise. Never consume a custom __index__ error.
* re/__init__.py:337–338 returns a GetItem. Evaluate the tuple key and all loads first. For an exact mutable dict only, take the dict_subscript path through dict_get once. It returns borrowed or Unset. On a hit share before dropping operands. Only on Unset after success of hashing and equality build KeyError exactly as dict_subscript does (invoke the exception class with the original key as one argument even for a tuple), then use the shared local handler logic. Leave callback exceptions, subclasses, __missing__, frozendicts and protocol dispatch alone. The same test applies to a Store. os._Environ.__getitem__ raises a replacement with context semantics and enum._proto_member.__set_name__ has an intervening unmatched TypeError catch. Defer both.
* str.cpp translate_lookup currently catches LookupError around getitem. Specialize an exact dict and internal integer key there, preserving the original KeyError creation and destruction on absence, item reset, AsItIs, integer/None/text handling and ASCII cache. Likewise imports.cpp import_star can handle a proven exact list or tuple's final miss **inside** its index loop, preserving fresh length checks on each step, the index's death before catch and the names object's lifetime. No Python handler, no extra caller traceback. These are native helper changes, with no G.Try at call sites.
* types.cpp mapping_get already uses dict_get on exact dicts and some proxies. The observed enum class-namespace misses go through getitem. Do not bypass the mapping protocol. Only a guarded terminal dict_subscript absence with proven original slot and no __missing__ could return status up to that catch. Optional imports involve loading, frames in frozen importlib, import hooks, partial bindings and cleanup. Keep the throws.

### Iterator StopIteration

Distinguish ForNext from Let(Call(Load("next"), ...)) in a G.Try. Runtime iternext and own_iternext have clean Unset ends. Explicit raises in prelude __next__ methods still reach for_next through dispatch. For a known prelude implementation allow an error output only at the consuming for_next boundary, as for SeqIt. Select the terminal G.Raise(Load of StopIteration via a temp) after the method's own state changes, matched by identity after the actual load. Preserve normalization, chaining, hidden-frame and argument cleanups, then consume at the same native boundary. Keep direct next calls, subclass overrides, callback raises, generator returns carrying values, strict zip, arbitrary nested iterators and forwarding adapters on the original path. In particular pairwise catches a next failure as e, clears state and re-raises as is. Counting these two C++ throws as one clean end would discard the handler. For a separate local next/StopIteration specialization require the real builtin, one positional argument and an exact non-overridden native iterator. Only its clean end may enter the normal b_next creation and local status dispatch. Preserve all user-raised StopIteration payloads. Do not turn int(s) or other validations into a pre-test.

## Progress and checks

Check matched both runs, 316,266,957 whole, 857 initial throws, 125 rethrows and 60,231,022 unwind Ir. The slugs and check interval rethrow counts agree with the intermediate ABI catches event by event. On check 204 of the 212 SubPattern ends have re._compiler._compile:58 as the surviving Python frame, 8 have SubPattern.__setitem__:173. The runtime iterator is the common catch. An optimization only at source-level for loops would miss consumers. 64 other throws come from str.translate lookups in re.escape.

Sales matched both runs, 181,704,775 whole, 290 throws, 33 rethrows and 18,568,618 unwind Ir. Of these, 83 sequence ends cost 7,707,297 Ir and 88 weak hash misses cost 2,916,320 Ir. Include the csv reader's next and its own subsequent StopIteration as separate events, likewise groupby and _grouper.

TOML's stack trace distinguishes three real local next(iter(self)) failures, _ArrayItemGroup.__bool__ at items.py:1415 → except StopIteration at 1416. They come through a generator slot. It also has one Array.__getitem__:1635 → _collections_abc.Sequence.__iter__:1023 IndexError, a Python generator handler rather than SeqIt. Excluded these from the direct iterator candidates.

TOML matched, 278,690,573 whole, 435 throws, 75 rethrows, 28,176,911 unwind Ir. Tokens matched, 183,214,350 whole, 236 throws, 53 rethrows, 14,867,986 unwind Ir. The exception hierarchy is in targets/vendor/itsdangerous/exc.py. TimedSerializer.loads:213 re-raises SignatureExpired bare at 216, the driver binds it at 60 and reads date_signed. BadTimeSignature is caught as BadSignature, saved at 218 and raised at 220. The handler in the driver at 63 drops it. These are separate initial throws even where the Python instance survives. No optimization proposed.

## Prototype setup

See [input](c5/end.py), [generated unit](c5/end-base.cpp) and [hand edit](c5/end-fast.cpp). Old sequence iteration over [3, 5] exercises two hits then a terminal miss per loop. A separate direct call on an empty sequence checks the Python exception class, args and traceback. Before, the producer does

```cpp
t4 = rt::subscript(t2.get(), index.get());
t2 = Ref{};
frame.returning();
return std::move(t4);
```

and the consumer uses `t5 = rt::for_next(t4.get());`. After, the consumer uses `t5 = step(t4.get());`. The new helper handles SeqIt with this exact method entry, owns an EndProbe with an optional PyError across the normal getitem call, and restores the previous pointer on all exits. The producer adds this before the original subscript.

```cpp
if (active && active->callee == fn && active->caller == frame.caller &&
    rt::is_exact_list(t2.get()) && index.get().is_small() &&
    !rt::item_here(t2.get(), index.get(), false) && rt::handled_exception().get() == rt::None()) {
    Ref msg = rt::str_new("list index out of range");
    Ref args_tuple = rt::tuple_new({msg.get()});
    Ref exc = rt::own(rt::new_instance(rt::exception_class("IndexError")));
    rt::set_exception_field(exc.get(), "args", args_tuple.get());
    args_tuple = Ref{};
    active->error.emplace(Ref::share(exc.get()));
    return Ref{};
}
```

The unmarked exceptional return lets MarkedFrameGuard record the error on its way out. The original code handles all hits, direct calls and calls with a handled exception. This is a fixed-program experiment. The pointer scoped to the call is only for this non-reentrant program. General code must not use a process-global active flag. The prototype duplicates part of iterator_next and of exception construction, including no context only when none is handled. It does an extra slot lookup on every step. Production code would share the helpers, explicitly thread an output for an eligible callee, preserve exactly the existing counts and exception setup, and test nested calls, callbacks, stack segments, traceback retention and finalisers first.

## Inventory notes

[inventory.csv](c5/inventory.csv) has the per-event counts. A row is one initial __cxa_throw including a new throw from a bare raise. Rethrows are separate columns on its row. native_path runs from the caller of __cxa_throw through the catching function inclusive, intermediate lists earlier catches. Names are shortened demangled nm symbols. python_origin, statement and python_at_catch are the visible program locations sampled at throw and final catch entry. operation gives the inner mechanism, including calls with no Python frame, handler gives the actual clause or runtime endpoint. A dash means no visible Python frame. For example buffered_init consumes a failed raw seek probing a standard stream. SystemExit reaches the top-level runtime with no Python handler.

The class column uses N5bella14AttributeErrorE for the C++ lookup signal. It is included to reconcile totals, separate from the PyError created by translation. Source positions for hidden prelude code are inferred from the native path and inspected method bodies, not extra Python frames. For itertools.chain, relative IPs 0x58e and 0xe0e separate the source and active calls. Check has two active map ends through next_slot then one source end. Markdown has four active ends and four source ends. The 10 pairwise iterations reach the second next (0xc04) and _raise_as_is (0xe93). For the selected inputs, statistics._convert recovers on the Decimal arm and BaseRenderer._get_method finds the registered method. Neither executes the other arm's raise. GeneratorExit's internal catches in tokenize are propagation through generator state, not successful matches of its except SyntaxError. No event was assigned an except by assuming every catch in that frame is the first clause.

## Callgrind prototype result

All six program runs matched CPython stdout, stderr and status. At 1,000, both print 8000 and the direct IndexError args and line 10. Whole includes process overhead and the separate failing direct subscript. Function is inclusive f_measure. Unwind is whole-process RaiseException plus Resume.

| Loops | Unit | Whole Ir | Function Ir | Initial throws | Unwind Ir | record_frame calls |
|---:|---|---:|---:|---:|---:|---:|
|0|generated|35934824|5470|12|1246261|1|
|0|edited|35961109|5455|12|1251657|1|
|1|generated|36040094|105523|13|1334322|2|
|1|edited|35954411|15475|12|1251657|2|
|1000|generated|134308129|98370400|1012|89307261|1001|
|1000|edited|44234726|8297629|12|1251657|1001|

Inside measure the edit saves 90,048 instructions at one iteration and 90,072,771 at 1,000 (91.6%). The unwind component above N=0 falls from 88,061,000 to zero at 1,000. The rest includes dispatch and cleanup differences. Startup varies enough to make edited whole at one smaller than at zero. Use the function counts. The program has two successes per miss, much shorter than some real sequences. This is no timing claim, guard-cost break-even measurement or proof for arbitrary inputs.

## Size

Built end.py via wbuild, then proto.py observed _link_key inputs during a byte-checked identical build and replaced only the first object with the edited C++ compiled by pipeline.build._compile. Same PROGRAM_FLAGS (GCC C++26, -O1, -w, -fno-tree-pta, --param=min-size-for-stack-sharing=0, -Wa,-mbranches-within-32B-boundaries, -DBELLA_COUNTS_HERE, -ffp-contract=off, -DBELLA_FLOAT_WORDS=1), --strip-debug and whole runtime first. GNU size text 197,438 → 203,619 in the object, 39,472,731 → 39,476,387 linked (+3,656). Actual .text 34,551,008 → 34,554,560 (+3,552), .eh_frame +16, .gcc_except_table +88. Linked BSS +16. One method and one loop only. A shared native entry would amortize most helper code. Per selected L2 site budget a guard, output storage, miss branch, cleanup and another handler arm if not shared. Retaining the real catch keeps landing pads. Outlining cold construction/dispatch can limit duplication. Avoid cloning arbitrary callee bodies. No six-binary size forecast from this one edit.

## Rank and target budgets

Markdown matched at 448,516,239 whole Ir, 1,264 throws, 87 rethrows and 100,097,852 unwind Ir. All six matched bytes and status in both processes. The inventory accounts for all 3,288 initial throws plus 405 C++ rethrows. Of the 3,262 PyError throws, 1,484 are IndexError, 920 AttributeError, 505 KeyError and 185 StopIteration. The other 168 include 57 ModuleNotFoundError, 6 ImportError and all six SystemExit. Of the 13 ValueError throws, 8 come from tuple.index, 4 list.index and 1 unpack. None comes from int. The six getattr calls in this ranking are two-argument reads in update_wrapper. All 50 typing hook errors cross a Python frame into optional_getattr. Neither the hook nor its raising code can be skipped.

3,226 Python events have a dropping consumer by the direct-use definition. The other 36 comprise 16 bindings, 11 context-forming replacement raises, one bare raise, two generator propagation catches and six exits. No direct sys.exception or traceback read identified in the matched handler bodies. This says nothing about implicit effects or indirect observation. See the use column and the method above.

First table sorted by measured unwind Ir. Rank N is by count including native signals, tied counts share a rank. The total includes those 26 signals and 1,149,976 Ir. Each process has weight one.

|Idiom|slugs|check|sales|toml|tokens|markdown|N|rank N|Ir|Ir/N|
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
|sequence end|10|212|83|118|21|835|1279|1|118493539|92645|
|weak hash|73|74|88|102|73|73|483|2|15991729|33109|
|prelude iterator end|0|138|1|0|0|2|141|4|12662951|89808|
|abstract methods|15|21|17|33|16|20|122|6|9101822|74605|
|optional import|14|1|11|11|15|11|63|12|8840685|140328|
|enum member lookup|4|30|4|39|4|30|111|8|6993742|63007|
|module attribute|8|8|8|8|8|8|48|15|6035504|125740|
|tokenizer|10|40|5|10|9|50|124|5|5477059|44170|
|typing hook|0|0|0|10|22|18|50|14|5301208|106024|
|mapping lookup|21|24|21|31|21|24|142|3|4665130|32853|
|signature lookup|0|60|0|0|0|0|60|13|4143630|69060|
|regex cache|8|38|3|8|7|48|112|7|4141781|36980|
|module hook|5|5|12|33|5|21|81|10|3729670|46045|
|star import|12|13|14|14|13|14|80|11|3657291|45716|
|translation|0|64|0|0|0|38|102|9|3378432|33122|
|ordered dict field|0|30|0|0|0|0|30|16|2725410|90847|
|open failure|0|18|0|0|0|0|18|21|2240694|124483|
|other iterator end|0|11|2|1|0|3|17|22|2078415|122260|
|next exhaustion|0|13|3|3|0|8|27|17|1967461|72869|
|other attribute|2|0|4|2|2|16|26|18|1874688|72103|
|C++ only|2|0|4|2|2|16|26|18|1149976|44230|
|file descriptor probe|1|19|1|1|1|1|24|20|887602|36983|
|SystemExit|1|1|1|1|1|1|6|31|840384|140064|
|explicit KeyError|4|7|0|0|0|0|11|25|823575|74870|
|OSError|2|2|2|2|2|2|12|24|768156|64013|
|POSIX failure|4|7|0|0|0|0|11|25|750641|68240|
|other dict subscript|0|0|2|2|2|10|16|23|646574|40411|
|getattr call|2|4|0|0|0|0|6|31|600196|100033|
|type attribute|1|1|1|1|1|1|6|31|562380|93730|
|tuple.index miss|0|0|0|0|0|8|8|29|514744|64343|
|explicit FileNotFoundError|3|6|0|0|0|0|9|28|449922|49991|
|environ lookup|4|7|0|0|0|0|11|25|418942|38086|
|explicit BadTimeSignature|0|0|0|0|4|0|4|34|307042|76760|
|list.index miss|0|0|0|0|0|4|4|34|263488|65872|
|other private state|0|0|2|2|3|1|8|29|252665|31583|
|explicit BadSignature|0|0|0|0|2|0|2|37|174902|87451|
|explicit TypeError|0|0|1|0|0|0|1|38|124251|124251|
|ABC sequence end|0|0|0|1|0|0|1|38|109894|109894|
|unpack|0|0|0|0|0|1|1|38|106386|106386|
|GeneratorExit|0|3|0|0|0|0|3|36|103592|34531|
|explicit SignatureExpired|0|0|0|0|1|0|1|38|89490|89490|
|bare raise SignatureExpired|0|0|0|0|1|0|1|38|75619|75619|
|All|206|857|290|435|236|1264|3288||233521262||

Each estimate cell gives candidate initial throws / gross unwind Ir. It is the count times the measured mean for those events on that target, computed by summing their two unwind columns. No assumed constant penalty per frame. Seq covers only the list miss in SubPattern. Local covers the weak hash field, Tokenizer string probe, _cache2 and inspect signature reads. Native covers the ABC abstract methods descriptor, translation and star import. Iter covers direct prelude ends reaching for_next without a forwarding adapter (50 callable iterators, 33 product, 30 ordered dict iterators, 24 permutations, 3 chain, 1 groupby). There are 17 more forwarded or re-raised iterator ends. The four selected groups are disjoint. Subtract the cost of guards on hits, status transport and any extra dispatch for a net forecast. Hit rates and guard success were not measured in the drivers. No target binary was optimized.

|Driver|Whole|PyError|Other|Rethrows|Unwind Ir|Seq|Local|Native|Iter|Total|% whole|
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
|slugs|141453435|204|2|32|11578873|10 / 927380|91 / 3152552|27 / 1666236|0 / 0|128 / 5746168|4.06|
|check|316266957|857|0|125|60231022|212 / 19587740|212 / 9763772|98 / 4279175|138 / 12393508|660 / 46024195|14.55|
|sales|181704775|286|4|33|18568618|83 / 7707297|96 / 3248414|31 / 1911849|1 / 93617|211 / 12961177|7.13|
|toml|278690573|433|2|75|28176911|118 / 10944736|120 / 4116558|47 / 3105710|0 / 0|285 / 18167004|6.52|
|tokens|183214350|234|2|53|14867986|21 / 1947771|89 / 3070361|29 / 1787629|0 / 0|139 / 6805761|3.71|
|markdown|448516239|1248|16|87|100097852|835 / 77378615|171 / 6402542|72 / 3386946|2 / 175826|1080 / 87343929|19.47|
|all|1549846329|3262|26|405|233521262|1279 / 118493539|779 / 29754199|304 / 16137545|141 / 12662951|2503 / 177048234|11.42|

All 1,279 sequence ends pop one visible and ten native frames. The 141 direct prelude iterator exits pop zero visible and ten native frames. All Local and Native events pop zero visible. Weak hash and regex cache pop three native frames, Tokenizer and signature reads five. The descriptor pops six, translation three, star import five. The 835 sequence ends on Markdown alone cost 77.38 M unwind Ir (17.25% whole). 802 are under _compile:58 and 33 under SubPattern.__setitem__:173. The gross estimate for the guarded end at the runtime boundary includes both. A targeted implementation at just one loop must use its own subset.

## Implementation order

The first two rows alone offer 134.49 M Ir, about 8.68% of six processes combined. Prioritize a guarded SeqIt transport experiment on the real regex list branch, then the private state field. The latter is the smaller first step if work must be local to one compiled function. Then reuse that local dispatch for string and exact dict misses. The 111 enum member lookups would require continuation through a failed match and another try. The 142 namespace misses require a protocol guard. Do not count those in the first tranche.

Before landing any implementation, start with new cases for a live outer exception, a matcher observing sys.exception, a rebound target, tuple validity, __missing__, a raising equality hook, finalisers at every operand, saved traceback/frame, old-protocol iteration including reentry, and direct versus consumed StopIteration. Compare the full CPython and compiled observables and validate the generated cleanup decisions. The prototype is deliberately isolated from those implementation gates.

## 1. Files

* val/REPORT.md records the evidence, design and handoff.
* val/c5/builds.py builds the six exact typed binaries via the existing slot and build API.
* val/c5/run.py runs one trace or one Callgrind process per selected input and checks results.
* val/c5/serial.sh waits for and measures each binary in order.
* val/c5/trace.cpp observes C++ ABI events and both stacks.
* val/c5/trace.so is the compiled observer.
* val/c5/events.py pairs throws and catches, resolves symbols and counts frames.
* val/c5/table.py reconciles the traces with Callgrind and maps sources, handlers and idioms.
* val/c5/summary.py checks the rows, writes the full inventory and prints both numerical tables.
* val/c5/inventory.csv contains one row per initial throw.
* val/c5/census.py counts one-statement tries and additional lexical proxies.
* val/c5/static.csv contains the static counts per target, union, cases and prelude.
* val/c5/observe.py tests the reference's match, context, line, bare raise and finally behavior.
* val/c5/end.py is the sequence test input, written before the experiment.
* val/c5/end-base.cpp is the emitted main module.
* val/c5/end-base is its unedited binary.
* val/c5/end-fast.cpp is its hand-edited counterpart.
* val/c5/end-fast is the edited binary.
* val/c5/proto.py compiles and links the one replacement unit and runs size.
* val/c5/bench.py checks and profiles the two binaries sequentially.
* val/c5/ARTIFACTS.tsv lists the regenerated raw files under val/c5/raw with purposes, one per line. Ordinary build, interpreter, lint and temporary caches excluded.

## 2. Commands and results

Run from the root, grouped for repeated invocations. No network or affinity flags.

* `PYTHONHASHSEED=0 .venv/bin/python -P -s val/c5/end.py 1000` printed 8000 and IndexError ('list index out of range',) 10.
* `BELLA_ORACLE=off .venv/bin/python val/wbuild.py base val/c5/end.py` printed built base.
* `TMPDIR=$PWD/val/tmp g++ -std=c++26 -O2 -fPIC -shared -Iruntime/include val/c5/trace.cpp -o val/c5/trace.so -ldl` succeeded. `nm -uC val/c5/trace.so` showed no unresolved Bella dependency.
* `PYTHONHASHSEED=0 LD_PRELOAD=$PWD/val/c5/trace.so C5_LOG=$PWD/val/c5/raw/end.trace C5_FRAME=$(nm -C val/c5/end-base | awk '/current_frame_v$/{print $1}') val/c5/end-base 2` printed 16 and the same IndexError, showing iterator_next and direct module catches.
* `.venv/bin/python val/c5/run.py cost 0 1` on the original cache passed the slugs pilot. `.venv/bin/python val/c5/run.py trace 0 6` initially stopped on the missing cached binaries. Switched to local builds.
* `PYTHONPATH=$PWD/targets/vendor PYTHONHASHSEED=0 PYTHONUTF8=1 PYTHONDONTWRITEBYTECODE=1 BELLA_FIDELITY=exact BELLA_TYPED=on .venv/bin/python val/c5/builds.py` completed all six.
* `bash val/c5/serial.sh` ran `.venv/bin/python val/c5/run.py trace i i+1` then `cost i i+1` for indices 0 through 5, each with numeric bounds. All 12 OK. Cost uses `valgrind --tool=callgrind --vgdb=no --dump-before=__cxa_throw`, individual output and log paths. No observer during Ir measurement.
* `PYTHONPATH=$PWD/targets/vendor .venv/bin/python val/c5/census.py` counted 185 library and 346 case sources, 517 and 556 pairs. Existing C-8-19 emitted its intentional SyntaxWarnings.
* `PYTHONHASHSEED=0 .venv/bin/python -P -s val/c5/observe.py` printed match KeyError, two KeyError records and finally IndexError as above.
* `.venv/bin/python val/c5/events.py i i+1` for indices 0 through 5 gave 206, 857, 290, 435, 236, 1264 events. First slugs attempt compared changing line numbers on rethrow, second assumed identical outgoing stack space. Adjusted the matching as described above. Inline Python with symbol_table and bisect checked prelude caller offsets on check and Markdown.
* `.venv/bin/python val/c5/table.py 0 1` initially failed a per-interval incoming-edge assertion. Inline Python with val.profile.analyse.Profile found 2, 0, 2, 0 incoming edges in intervals 1, 200, 204, 206 with all initial unwinds present. Checked global incoming totals and per-interval unwind entries instead. Repeated table.py on each numeric range i i+1, 0 through 5, all six sums matched the logs and independent counts.
* `PYTHONPATH=val/c5 .venv/bin/python` inline partial summaries on three then four inputs passed. `.venv/bin/python val/c5/summary.py > val/c5/raw/rank.md` passed all six, including per-event rethrow reconciliation. Inline csv/Counter checks gave the class, handler use and depth counts above, no unresolved clauses.
* `BELLA_ORACLE=off .venv/bin/python val/c5/proto.py` succeeded, size results above. `size -A val/c5/end-base val/c5/end-fast` gave the section deltas above.
* `.venv/bin/python val/c5/bench.py` ran `PYTHONHASHSEED=0 .venv/bin/python -P -s val/c5/end.py N` and both Callgrind runs per N, all six matched. Inline Profile reads of raw/end-{base,fast}-{0,1,1000} confirmed function Ir and record_frame counts.
* `.venv/bin/ruff check val/c5/*.py` initially reported unused imports, `.venv/bin/ruff check --fix val/c5/*.py` removed them. Reruns passed.
* `.venv/bin/python -m mypy val/c5/{run,builds,proto,events,bench,census,table}.py` initially reported slots import resolution and a reused path variable. Fixed both. The next run reached an annotation error on _KEPT in the supplied val/slots.py. Left that wrapper unchanged. `.venv/bin/python -m mypy --follow-imports=silent val/c5/*.py` found 12 errors confined to the two deliberately untyped test inputs (including dynamic handlers and old-protocol iteration). `.venv/bin/python -m mypy --follow-imports=silent val/c5/{run,builds,proto,events,bench,census,table,summary}.py` passed all eight tools.
* `.venv/bin/python val/c5/table.py 0 6 && .venv/bin/python val/c5/summary.py > val/c5/raw/recheck.md && cmp val/c5/raw/rank.md val/c5/raw/recheck.md` reproduced every target sum and both tables byte for byte. Inline Python checked nonempty raw artifacts, event resolution, total Ir and report rows while writing ARTIFACTS.tsv.
* `git diff --check` and `git status --short --untracked-files=no` produced no output. val is untracked in this worktree.

## 3. Not finished or not run

No production pass or runtime change in scope. No conformance runs, whole suites, make targets, nightly, tracing under CPython, debugger, wall timings, different inputs or seeds, hardware counters or optimized driver builds. No net prediction for the six drivers, successful-hit penalties, object-elision experiment, general proof of equivalence or validation on arbitrary callees. The per-event measurements are native stack observations paired in execution order with independent uninstrumented Callgrind intervals. Hidden source lines and handler use are source attribution, not an instruction trace inside the handler. No independent detection of indirect calls that might inspect the exception. Native offsets and the observer depend on this host build.

## 4. Questions not decided

* Should C5 extend the backend calling convention for selected producer/consumer pairs, or remain local to G.Try? SeqIt alone has 1,279 throws and 118.49 M unwind Ir, beyond the four local patterns' 779 and 29.75 M. A backend-only version can preserve the L2 rule that exceptions unwind. If a distinct status edge or return convention is to be represented in L2, the author needs to choose that rule and its validation obligations. No new L2 rule assumed.
* May an unobservable-looking exception allocation be skipped if this changes collection scheduling? 483 weak hash misses use 15.99 M unwind Ir. The status path can remove this unwinding while retaining the objects. The extra gain for elision is unmeasured. D-04 and possible_root give no proof about moved callbacks. No relaxation assumed.

## 5. Outside the task

No unrelated semantic defect confirmed. The supplied slot helper has the mypy annotation issue above. The previous report's optimized raise helpers are absent from this checkout. No attempt to integrate another worker's changes.
