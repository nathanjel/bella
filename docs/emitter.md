# The C++ emitter and the runtime core

The L4 unit pass turns a checked L2 module into a translation unit plan. The printer
in `pipeline/backend/cpp.py` formats the plan as C++26 against
`runtime/include/bella/runtime.hpp`. The build in `pipeline/build.py` chooses the modules,
registers entry points and links the compiled units with the runtime library.

## 1. Where things live (decided 2026-11-02, `docs/DECISIONS.md`)

C++ holds storage and the hot primitives; whatever is defined by other Python operations is
Python in `runtime/prelude/`, compiled by Bella like any program.

| Part | Where | What |
| --- | --- | --- |
| The object model | `runtime/include/bella/object.hpp` | values (`Obj`, `Ref`), counting, classes, instances, attribute lookup, inline caches, deaths in CPython's order; tested three ways by `make object-test` |
| Exact `int` | `runtime/include/bella/int.hpp`, `runtime/src/bigint.cpp`, `runtime/src/bn.inc` | the 63-bit fast paths, tested by `make int-test`, which say when a result does not fit; then the Python layer in `bigint.cpp` over a copy of SEL's `bn` (case C-6-10) |
| The runtime core | `runtime/include/bella/runtime.hpp`, `runtime/src/*.cpp` | `str` (PEP 393), tuple, list, CPython's compact dict, hashing (SipHash-1-3 keyed as `PYTHONHASHSEED` says, `int` and `tuple` hashes as CPython's), the call protocol and argument binding, function objects and cells, modules and names, the exception carrier and frame records, iteration, operators, `sys.stdout` |
| The prelude | `runtime/prelude/build_class.py`, `builtins.py` | `__build_class__`; `print`; `property`, `staticmethod`, `classmethod` (the containers' `repr` moved to `runtime/src/repr.cpp` in the final round, A1, with `Py_ReprEnter`'s list; C-3-96). CPython runs each against its builtin in `runtime/tests/test_prelude.py`. What a module exports looks like CPython's builtin: a function is a `builtin_function_or_method` (its repr, its `__self__`, never bound as a method), a class is immutable (RL-217) |
| Types and classes | `runtime/src/types.cpp`, `set.cpp` | the builtin types' attributes as getset and method descriptors; `type.__new__` and calling a class; attribute access on classes and on the C++ types' objects; special-method dispatch; `set` and `frozenset` as CPython's table (`Objects/setobject.c`), so their order is CPython's (D-05) |

`object.hpp`'s `Str` is the real `str` now (PEP 393 code units beside the UTF-8 text the attribute
code reads), and its kinds include the runtime's, whose deaths the runtime registers (`destroyer`).
`object.hpp`'s `call` reaches every callable through the runtime's hook, so a descriptor or a
finaliser written in Python runs from the attribute machinery; an exception a finaliser raises is
reported as CPython reports an unraisable one and dropped (RL-191).

A name CPython has and the runtime lacks yet is refused, never answered with NameError or
AttributeError (RL-211): `tools/cpython_names.py` records from the pinned CPython the builtins, a
script's globals, `sys` and each built-in type's own attributes with their kinds
(`runtime/src/cpython_names.inc`, checked by `make verify`). A lookup that finds nothing consults
it before `__getattr__` runs: `"a".startswith("a")` stops with `bella: not implemented:
str.startswith (…)` and exit 70, while `"a".nosuch` raises AttributeError as in CPython. The same
table says which methods CPython keeps as slot wrappers; the runtime holds those as method
descriptors and refuses their repr and type (RL-218). It also records which operators CPython
handles between the built-in types (and an instance whose own methods declined): an operator
the runtime lacks there (`str %`, `type | type`) is refused, while one CPython rejects too still
raises CPython's TypeError.

Operators follow `abstract.c`: `binary_op1` tries the number slots (the C++ types' own:
`int` arithmetic, the set operators, `dict |`; then the operands' methods), and only then the
sequence slots, concatenation by the left operand and repetition by either, so `+=` defers to a
right operand's `__radd__` before it extends a list, and `*=` repeats a list in place. Sets
compute `|`, `&`, `-` and `^` by `setobject.c`'s algorithms, whose order of insertion decides the
result's iteration order (`set_merge` copies slots in place into an empty table of the same
size). Dicts, sets, ranges and slices compare as CPython's do; the empty tuple is one object.

## 2. What generated code looks like

The wrapper and the beginning of the split body of `fib` in
`pipeline/examples/out/fib.cpp` are

```cpp
static Ref f_fib(rt::PyFunction* fn, rt::Args args) {
    if (rt::stack_short()) [[unlikely]] return rt::on_new_segment(f_fib, fn, args);
    Ref n;
    rt::bind_here(fn, args, {&n});
    return Ref::steal(f_fib_body(fn, n.release()).release());
}
// the body of fib: from its entry, or entered directly by a typed body's call; its parameters'
// references are handed to it, and it lets them go as the function's frame does
static rt::Owned f_fib_body(rt::PyFunction* fn, Obj tva0) {
    rt::Param tvp0{tva0}; Ref& n = tvp0.ref();
    if (rt::stack_short()) [[unlikely]] { auto again = [&] { return f_fib_body(fn, n.release()); }; return rt::on_new_segment_with(again); }
    [[maybe_unused]] rt::Module* M = fn->module;
    rt::MarkedFrameGuard frame(code_fib, M, n);
    BELLA_LOOK();
    ...
```

* There is a code record for every code object. A generator has a factory and a resume
  function. A sequence entry can supply an exceptional output. A typed caller can
  enter a split body directly (`docs/typed-slice.md`). Entry symbols follow the qualified
  name (`f_T_init` for `T.__init__`, runs of `_` folded, since C++ reserves `__`; the same on every run); a module body is
  `module_body(Module*)`, and the function object is the parameter `fn`. Python locals keep
  their names. A name C++ reserves, or one that matches the single pattern of the emitter's own
  names (`t3`, `fin2`, `S_x`, `code_f`, `py…`), is escaped injectively: `py`, then the name with
  `_` written `_1` and a non-ASCII character `_2` and its code point (RL-207, RL-219). Runtime
  calls are qualified (`rt::`), so no Python name shadows them.
* The general body follows L2 order. A view can omit a load or release and the comparison
  and counted-loop forms below can combine statements. L2's `line n` sets `frame.line = n`.
* `BELLA_LOOK()` (`bella/runtime.hpp`) where CPython's evaluation loop looks for a pending signal
  (docs/DECISIONS.md, 2026-11-11): at a frame's start once its arguments are bound (RESUME: a
  function, a lambda, a class or module body, a generator's first resume and each resume after a
  plain `yield`, never into `yield from`, by `throw()` or by `close()`), at a loop's turn
  (JUMP_BACKWARD: `for (;; BELLA_LOOK())`, which C++ runs after the body and at `continue`), and
  after a loop that a `break` CPython compiles backward has left (`if (brokeN) BELLA_LOOK();`,
  L2's `Break(looks)`). Not at an inlined comprehension's entry (its loops' turns look), nor in
  prelude units, which stand for CPython's C. The build supplies the look policy. The macro tests one word and is nothing at all in a lean
  build (D-24).
* Each code object has a layout (`pipeline/l4/layout.py`, Question 111). Once the typed
  paths have supplied their resume positions, the unit pass reads the layout for the frame
  variables, slots, declarations and lists of what to drop. The statements and their
  operands have their places by field and index in L2, down through the code objects,
  with the normal and exceptional copies of a `finally` distinguished. At a call the
  live set before the effect includes what the call will take. After the handover those
  references are gone, and on failure the result is still absent. The plan keeps both
  cuts and the live set on success. A statement no path reaches still has a place.
* A region (the function, a `try` body, a handler's match or body, the `else` or the
  `finally`) declares its `Ref` slots in increasing order. Unwinding destroys them in
  reverse order (L2's exception edge, `docs/l2.md` section 8, decision 1). A slot may be
  taken again once emptied. A method load's function goes below its object (RL-1208),
  a comparison's middle operand below its left (RL-1297), an augmented store's result
  below the owner and key. Unpacking defines the targets from last to first (RL-1333).
  A generator keeps distinct temporary numbers. Its frame clears saved slots backwards,
  with expressions above the surrounding iterators and synthetic variables. A region
  without suspensions can still have native declarations. An ordinary release writes `t = Ref{}`,
  a held release uses `release_held`, and views and machine bools need no release. A store
  moves its value in, and the old value is released after the new one is stored.
* The unit has a table of typed entries and joins (`pipeline/l4/joins.py`, Question 111,
  step 2). Selection runs before any body is printed. The typed paths supply layout's
  barriers, then the pass `joins` links the selected L3 with the final code records,
  frame variables and physical slots. The unit pass reads the split signatures and the
  checked L4 trees. It assigns pool numbers in the same order as for boxed operations.
  A split entry can remain even when its implementation ends up entirely boxed.
* A fragment gives its pool keys in order of first discovery in L3. Keep the first
  visit to each pair of kind and spelling. Walk each list in statement order, an
  `If`'s then arm before its else arm. Visit a `RangeLoop`'s global `range` first,
  then its prelude, start, stop and body. A global (also `LoadGlobal`) gives the
  cell index key `@g` before the intern key `@s`. Staged code needs only `@s`.
  An object string constant gives `@k` where the operand stands.
  At a `Let`, visit the operation's operands from left to right, the receiver
  before the attribute's `@s` for `GetAttr` and `LoadMethod`, the arguments of
  `Call` and `CallMethod` in tuple order after the callable. Visit `SetAttr`'s
  object, name (`@s`) and value, `SetItem`'s object, key and value, and the value
  of `SetLocal` or `Return`. No other statement adds keys. This order gives the
  first of two names with one C++ spelling its unsuffixed symbol.
* A typed body precedes the boxed body. A loop region stands just before the load of
  `range`. The table gives each boxed continuation its label and statement index.
  On a miss after loading `range`, the typed code hands the value to the boxed slot
  and jumps to the following statement. A second lookup could call a key's `__eq__`
  twice. On success a region jumps past the loop. Each boundary records which
  temporaries are live and which local bindings the splice can rely on.
* Each ordinary boxed statement has a row in the code object's table
  (`pipeline/l4/operations.py`, Question 111, step 3). The key is its L2 field and index
  path within the code. A `Line` sets the frame line and, in an inlined comprehension,
  the enclosing line as well. A row knows the last such line in the straight stretch.
  Otherwise it inherits the incoming frame line. The two copies of a `finally` use the
  same rows. Each printed cache macro still makes a site of its own.
* A helper has a signature, result kind, failure phase and effects on the frame and
  owners, including possible re-entry. The helper record states `raises`, `reenters`,
  `ownership` and `frame`. Step 5 takes the failure phase as a premise when checking
  exceptional exits. No check derives these effects from the helper's implementation. Its arguments name the actual slots, views,
  frame variables, literals or pool keys. A literal keeps the original constant, down to
  the sign of a zero and the identity of a NaN. The groups of a call or display say
  which values go together in braces. Pool discovery order can differ from their order
  in the text. The row also gives the result slot and the following releases in order.
  Each release has its own row, even one that writes nothing.
* A moving call hands over the marked owners before dispatch. Argument bits run from
  the first positional value through the last keyword value. The callable travels
  separately. On return or throw the helper releases unclaimed arguments backwards
  and then the callable. The method helper skips an empty receiver and shifts the mask
  with it. For a starred call the two bits are the tuple's and the dict's.
* The control plan (`pipeline/l4/control.py`, Question 111, step 4) gives the blocks of
  each boxed body, with the layout scopes above. An index names one L2 statement and
  its ordinary row where it has one. A branch names a boxed truth, a machine bool or
  the test for the end of iteration. The two arms have their own blocks. A loop gives
  the holds, its turn in the third expression of the `for`, any look on leaving by
  `break` and the flag that admits its `else` on exhaustion. The `else` belongs to the
  surrounding block for jumps. On a direct return the inner loop's holds go first.
* A window in a block accounts for the source statements on each path. The comparison
  gives both sequences of releases, including the release of the comparison result
  made only on the ordinary path. Both paths give the same machine truth or set the
  same branch flag. Identity always answers directly. A counted loop gives the load
  of `range`, the call, the argument limits and possible step signs, and the one
  use of its counter. The tuple of flag and three words keeps the call's path even
  in an inlined comprehension. The ordinary statements on a miss are the same rows
  as before. Each typed splice gives the entry, misses and any jump past the loop.
  No window may straddle a continuation. A nested `Region` can group ordinary rows
  in their original order, without a new entry or a second loop.
* With `BELLA_DOUBLE_LOCALS=on` (the default, requires float words), a
  `Region` in a nonsuspending function's loop can have a second arm (Question 109,
  C-6-47). The L3 pass `double-locals` selects a straight stretch of fast local
  loads, arithmetic, releases, line marks and stores. Each input must hold a float
  word. A destination first written must hold a float word or be empty. Every store
  updates the double and the actual slot immediately. No cache crosses a branch,
  observer, exception or loop edge.
  The arm checks each result of `+`, `-`, `*`, `/`, unary minus and a positive
  base raised to `0.5` (through `pow_plain`) for fit. Division first checks for zero.
  A comparison can end the stretch with the ordinary result or the same machine
  truth a fused comparison writes. A single-argument `abs` can end it after a
  guard on the already loaded native callable. The global lookup stays outside.
  On a miss the splice restores the live word temporaries and jumps to the
  ordinary operation in the same block. Only pure arithmetic can be repeated.
  The two copies of a `finally` have separate labels. `validation/doubles.py`
  checks the guards, live owners, operations, result checks and publication sites
  against L2 and layout. `validation/control.py` checks the splice and any fused tail.
  The unit's policy reads the switch once. Set `BELLA_DOUBLE_LOCALS=off`
  to keep just the ordinary statements. Other values are errors.
  The body stream fixes the guard operands, unpacking, arithmetic and fit tests,
  line changes, publications, callable release, restored slots and labels for
  each copy. `validation/body.py` reconstructs them from the checked source,
  layout and certificate before the printer spells the instructions.
* Step 5 gives the same plan its `Native` part, the completion routes and native scopes.
  A site is the statement path and one bit for each enclosing copy of a `finally`.
  Even a loop inside two such blocks has its own look decision in each of the four
  copies. A `Protected` statement gives the two catches where present, its clauses
  in order, the edge to the `else`, both copies and the continuations after the
  normal copy. The handler's store and delete have ordinary helper signatures.
  The original exception for `prep_reraise_star` is named by the enclosing catch.
* A route lists the actions at a transfer in order. A jump gives the explicit
  releases and assignments before the transfer, then the scopes C++ leaves.
  On the way to a normal copy it saves the reason. The continuation for that
  reason can reach another such copy. Only a return travelling that way uses
  `ret`. The two ways to finish a return, and a fall through the end of a
  function, give the mark where the frame guard needs one. A block's exception
  route gives the unwinding up to the next Python catch or out of the frame.
  A destruction there stands for all the region's `Ref`s, last declaration first.
* Step 6 adds a `Machine` for each generator, a generator expression included.
  The factory makes the object, binds the arguments before entering its frame,
  then takes the closure and makes the cells. Each saved `Ref` has the index
  given by layout. A local keeps its binding, including the unbound state.
  A `Point` gives the indices of just the temporaries carried over the suspension,
  the active integer flags and the normal copy in which a return can be pending.
  The slot for the result of a yield is still empty. A plain yield hands its
  operand out. Delegation first gets the iterator, then clears the operand.
  Failure of the first operation still sees the operand. Failure of a step
  pops the delegate first.
* The switch has case zero, a case at each suspension and a case for each
  exception destination, in one numbering. A separate number, `cur1`, says
  which row takes an exception here. Row zero leaves the frame. The others
  clear their values, keep the exception and dispatch again under the parent.
  A `try` that can suspend is flat. Its protected parts name these rows and
  its handlers push and pop the handled exception explicitly. A `try` that
  cannot suspend keeps native scopes, enclosed so no case can jump into them.
  Both use `Protected` and the same jump routes. The two copies of a
  `finally` share temporary slots and have separate sites, labels and flags.
* `BELLA_CHECK_LAYOUT=on` checks the plan the emitter will use (`validation/layout.py`).
  The switch defaults to `off` and accepts only `on` and `off`. The checker reconstructs
  code paths from the module root, takes resume positions from typed selection and checks
  reached definitions against live values, declarations against definitions in scope,
  the orders above and the view, bound and move marks against L2. Violations detected
  during checked lowering stop compilation. A checker failure is a compiler error.
  Checked lowerings have separate keys and a cache hit reuses the checked text.
  The same switch checks the joins (`validation/joins.py`) against L2, including
  the guards, proof hypotheses, direct targets and transfers (`docs/typed-slice.md`).
  A guard is its occurrence path and test value. The check derives the pool order
  and the literal comments of the typed body, region, entry guard and range.
  It checks the operations (`validation/operations.py`) against L2, the checked layout
  and the unit's settings, including the state fields supplied for prelude code.
  The control check (`validation/control.py`) reads each block against its L2 list.
  It checks the cover in order, the destinations at joins, the truth hooks and
  releases, the loop edges and looks, and the uses of counters against the guards
  and the helper's signature on both sides. The joins table supplies the actual
  splice positions. It checks the shape even of a block that no path reaches.
  The checker follows each jump through the dispatchers.
  For each operation that can raise it reads the layout's cut after handover
  and before the result, expands the scope exits and checks the order of the
  first clears of the live slots. An exception in a handler's test leaves the
  chain. Each Python catch records arrival before clearing synthetic variables.
  A cleanup-only catch rethrows without recording a new arrival.
  For a generator it reconstructs the case numbers in L2 order, the handler
  parents, active exceptions and destination on a throw. It looks back through
  the enclosing blocks for the suspension's frame line. The switch cannot cross
  a declaration with an initialiser, a native catch or an automatic `Ref`.
  It checks folded lists inside out, including the loops above a pending return.
  At failure cuts it checks inactive siblings against temporary liveness and
  the possible hidden owners, joining paths and following loop backedges.
  This checks which helper is called and what it receives. The helper's implementation
  and the spelling of the final C++ remain trusted.
* A loop with a held iterator and a body that stores synthetic variables gets a cleanup catch
  (RL-1334) unless its body yields. In that case the generator folds cleanup into a row
  or the escape path. In the native case the enclosing region still owns the body's temporary
  slots, so the catch empties them in reverse declaration order, skipping views and machine bools. It then clears the
  synthetic variables the body stored, newest first, releases the iterator and rethrows. The loop's
  `else` is outside the catch. A loop without either kind of value needs no catch.
* A view (`Load.view`, `docs/l2.md` section 5, "A load that takes no count") has no temporary: its
  `Let`, when checked, is written as the test alone, `rt::bound(n, "n");` (an UnboundLocalError where the load
  stood), each use of it reads the local (`n.get()`), and its `Release` is nothing. So the lines
  above with the check are written `rt::bound(n, "n"); t2 = rt::order<rt::CmpOp::Lt>(n.get(), Obj::small(2));`
  since phase 2.5, and the view takes no slot (a temporary's number may still name one: slots are
  shared by temporaries that are never live together). The layout takes the marks as `wf2` checked them
  (`_views`, `pipeline/l4/layout.py`) and counts two kinds all the same: a generator's, and a
  top-level one whose span holds a label of the boxed body (the statements a typed body resumes at,
  and where a loop region stands, resumes and ends), since a jump to the label has not passed the
  test. `BELLA_VIEWS=off` builds with every load of a general body counted, in the program, the
  library and the preludes (the keys of each hold the setting).
* A typed body's and a loop region's views are their own lowering's. One follows the switch too,
  the receiver of an exact list's `append` (`_append_view`, `pipeline/l4/lower.py`). A fast local's
  load, the method load and its call must stand in one block with no store or branch between.
  The bound test, if needed, stays at the load. Both the guard and `rt::list_append_call` read
  `const Obj tv7 = parts.get();`, a view checked by `wf4`. Only on a miss does `held_tv7` take a
  count, before `rt::load_method_owned` can empty it. The generic call takes that slot as before.
* With `Load.bound` (section 5 of `docs/l2.md`), a counted read is `Ref::share(n.get())` and
  a view needs only `n.get()` at each use, with no test at the load (`BELLA_BOUND=off` keeps it).
* A `for` over a call of `range` written in the statement, in a function or a lambda, is four
  statements in a row: the call of what the global name `range` gave (positional arguments only,
  one to three, the callable and every argument temporary handed over), the `Iter` of its result,
  that result's release, and the `Loop` that holds the iterator and steps it in one `ForNext`
  (`_counted_range`). Neither the range nor its iterator can be reached by the program, so where
  the name gave the built-in type, every argument is an immediate int, the step is not zero and the
  unit is compiled with optimisation, the loop runs on a counter and neither is made (CPython's
  FOR_ITER_RANGE, without the two objects):

  ```cpp
  t1 = rt::load_global(M, GLOBALS, 4, S_range);
  t2 = ...;                                        // the first argument, as it is written
  bool rng1_on;
  std::int64_t rng1_at, rng1_step, rng1_left;
  rng1_on = rt::range_here(t1.get(), {t2.get(), Obj::small(5)}, rng1_at, rng1_step, rng1_left);
  if (rng1_on) {
      t2 = Ref{};
      t1 = Ref{};
  } else {
      t1 = rt::invoke_moving(t1.release(), {t2.release(), Obj::small(5)}, 0x1, true);
      t3 = rt::iter(t1.get());
      t1 = Ref{};
  }
  for (;; BELLA_LOOK()) {
      t4 = (rng1_on ? rt::range_step(rng1_at, rng1_step, rng1_left) : rt::for_next(t3.get()));
      if (rt::is_end(t4)) { ... }
  ```

  The loop is written once, as every loop is: only its `ForNext` asks which it is, so its exits,
  its `else`, its looks and the release of the iterator's temporary (empty when counted) are the
  same statements either way. The name is looked up where the statement starts, as it is written,
  and anything but the built-in type and immediate ints (a bool, an int subclass, an object with
  `__index__`, an int past 63 bits, a step of zero, another object under the name) takes the
  statements as they are, from the start: of the four nothing has run. What the call would have
  taken is let go of where it would have been, in the hand-over's order (the argument temporaries
  last to first, then the callable). The counter's variables have no initialiser, so a jump may
  pass their declaration.

  An inlined comprehension's later clauses have the same form. In its first clause the enclosing
  code takes the iterator with `Runtime("iter")` and hands it to `CallInlined` after the release,
  any line changes and the closure's cells. Where `_first_iterator` finds the hidden parameter's
  load and deletion feeding just the loop above, the direct call also takes the flag and counter
  by value. On success the iterator is empty and the helper skips that load and deletion. On
  failure the iterator is passed as usual and the three unused words are set to zero. Counter
  zero belongs to the first clause in the helper, with later counters numbered from one.

  A generator's own loops keep their iterators (visible among the generator's referents).
  Module and class bodies use a name load. Functions with a typed body and loops covered by a
  loop region already have a fast path. The control pass also skips windows that span a region's
  labels, so a jump cannot bypass the guard. `BELLA_COUNTED=off` disables both forms.
* A function's entry (phase 2.5; `docs/design.md`, "A function's entry for the plain call"). Where
  every parameter of a shown function or lambda is positional (none starred, none keyword-only, at
  most 64) the binding is `rt::bind_here(fn, args, {&a, &b})` (`Emitter.binding`): a call that gives
  exactly those parameters, with no keyword and no starred call's tuple or dict to let go of, binds
  where the function starts, and any other call is `rt::bind`'s from the start (as is every call in
  a unit compiled without optimisation). Independently of its binding, where a shown function or
  lambda has no `Try` in its L2 form (a `with` lowers to one) and none of the frontend's stack
  values, its guard is `rt::MarkedFrameGuard`, and `frame.returning();` stands before each normal
  `return` written inside the frame (not before the stop of a constant no build can make), after
  the loops' held iterators are released, the value being a temporary moved or a constant shared:
  the mark is the normal exit, and a frame that ends without it was left by an exception (a
  function with a typed body has had this guard since phase 2). A function with a `try` keeps
  `FrameGuard`, which asks `std::uncaught_exceptions()` at its start and its end.
  `BELLA_ENTRIES=off` writes `rt::bind` and `rt::FrameGuard` as before (a typed body keeps its
  marked guard).
* The end of an iteration by `__getitem__` (Question 106 point 1, C-6-46). After wf2, the pass
  `sequence-end` selects a shown boxed function or lambda that can take the sequence and index.
  The certificate (`validation/sequence_end.py`) names the receiver and key definitions, the
  `Let` of the `GetItem`, the `Return` and the subscript's path of field names and indices from
  its code object. The checker requires those exact node kinds, a single occurrence of the subscript
  statement and the certified definitions and return at that site. The emitter marks the path
  through the body or ordinary `If` arms, outside every loop, `Try` (including a `with`) and handler. The receiver
  comes from an attribute read or a fast local, the key from a positional parameter. Only the
  releases of key and receiver stand between the subscript and returning its result.
  The joins table links the certificate to the second entry's symbol and operation paths.
  The checker resolves each path against the same code and its layout. A whole typed body or
  a direct split entry keeps its existing ABI and gets no second entry. A typed loop region
  can precede a certified boxed tail. Both entries share the body, the ordinary one giving it
  a null pointer. Only `Iterator::SeqIt` gives it the address of a fresh `rt::SeqEnd`, through
  the usual slot lookup and the unbound function arm of `call_as_method`. A stack switch takes
  the ordinary entry again.

  The operations table places `list_end` and its conditional `slot_exit` together at that path.
  The checker requires the destination and operands from the shared layout, the same physical
  owners in unwind order as on a throw before the result, the hidden stack and the entry's
  frame policy. The ordinary scope declarations supply those destructors.
  The control plan places a `SlotExit` node at the subscript. Its normal edge falls
  through the two releases to the certified return. Its exceptional edge uses the
  operation's unwind order. The control check verifies the certificate and accounts
  for every selected path exactly once, outside protected blocks, loop holds,
  windows, ordinary regions and typed splices. A fused branch can lead to such a
  node in either child block. The second entry needs no typed fragment pool keys.
  At the selected statement `rt::list_end` takes the same item as `rt::subscript`. On an exact
  list's miss by an immediate integer, with an output given, it constructs the chained
  `PyError` in place there. The early return leaves the `MarkedFrameGuard` unmarked. Where
  the frame has a `FrameGuard` or `StackValues`, `failing()` tells each guard to take its
  exceptional exit. The same destructors then run in the same order with the line still the
  subscript's. `BELLA_SEQ_END=off` leaves every subscript on the throwing path.
* A truth that only branches read (phase 2.5; `docs/design.md`, the paragraph of that name).
  `_truths` names the temporaries of a code object whose every assignment is a `Truth`, a `Not` or
  the `Copy` of another it names, and whose every use is an `If`'s test, the operand of a `Truth`
  or a `Not`, the source of such a copy, or a release; none in a generator, and none whose span
  holds a label of the boxed body (a loop region's, a typed body's). Each is a C++ bool,
  `truth<slot>`, declared with its region's temporaries and with no initialiser:

  ```cpp
      bool truth2, truth3, truth4;               // if a and b:
      rt::bound(a, "a");
      truth2 = rt::truth_here(a.get());          // Truth: a bool is its own truth, else TO_BOOL
      truth3 = truth2;                           // Copy; a Not is `truth3 = !truth2;`
      if (truth3) {
          rt::bound(b, "b");
          truth3 = rt::truth_here(b.get());
      } else {
          truth3 = truth2;
      }
      truth4 = truth3;
      if (truth4) {
  ```

  The release of such a temporary writes nothing, and a statement that keeps the answer makes the
  object there (`Ref::steal(rt::boolean(!truth5))`). An ordering whose truth is named answers it
  in place, with no `If` needed after it: `if (!rt::order_here<rt::CmpOp::Lt>(a, b, truth4)) {`
  followed by the comparison, its truth and the release as they are written, or, where an operand
  is let go of, `if (rt::order_here<...>(...)) {` the releases `} else {` the same. `truth<n>` is
  one of the emitter's own names (`_COMPILER_NAME`), so a program's `truth2` is written
  `pytruth2`. `BELLA_TRUTHS=off` names none.
* `is`, `is not`, and `in` of two strs (phase 2.5; `docs/design.md`, the paragraph "`is` and `in`
  where they stand"). An identity is the two words compared, `rt::is_here(a, b)`, in one of three
  forms by what reads the answer; a membership that only decides a branch asks `rt::in_here`
  first, which answers for two exact strs in a unit compiled with optimisation and declines for
  every other pair:

  ```cpp
      truth3 = rt::is_here(x.get(), rt::None());               // if x is None: a machine truth
      taken1 = rt::is_here(x.get(), rt::None());               // the same in a generator: a flag
      t3 = Ref::steal(rt::boolean(!rt::is_here(x.get(), y.get())));   // return x is not y
      if (!rt::in_here<false>(s.get(), t.get(), truth4)) {     // if s in t: nothing to let go of
          t3 = rt::compare(rt::CmpOp::In, s.get(), t.get());
          truth4 = rt::truth_here(t3.get());
          t3 = Ref{};
      }
      if (rt::in_here<true>(t1.get(), t2.get(), truth4)) {     // if a() not in b():
          t2 = Ref{};
          t1 = Ref{};
      } else {
          t3 = rt::compare(rt::CmpOp::NotIn, t1.get(), t2.get());
          t2 = Ref{};
          t1 = Ref{};
          truth4 = rt::truth_here(t3.get());
          t3 = Ref{};
      }
  ```

  The window is an ordering's (`_branch_on_order`): the comparison into a temporary, the
  operands' releases, that temporary's truth and its release, and the `If` where the truth is no
  machine bool. A membership whose value is kept is `rt::compare`. In a function with loop
  regions the forms are written at the top level too, wherever no label stands among the
  window's statements. `BELLA_IS_IN=off` writes `rt::compare` for all four operators.
* The frame record and guard of decision 5: `FrameGuard frame(code_f, locals...)` after the
  locals. An exception is recorded where it arrives in the frame (D-12, RL-221): each catch that
  records a Python exception starts with `frame.arrived(e)`. Cleanup-only catch-all blocks omit it.
  The call prepends `(code, frame.line)` to the
  exception's `__traceback__` unless this frame has already recorded that throw (the `PyError`
  carries the recording frame's id) or re-raises it bare; the guard records an exception that no
  catch of the frame saw, and clears the mark so that the caller records the call. Each entry
  holds the frame's frame object, made with its first entry; when the frame is over, by an
  exception or a return, the guard lets that object die if nothing else holds it, or has it take
  the locals and its caller's frame object as `f_back` (RL-222, 2026-11-23). A generator's resume
  calls `frame.resume(gen1->resumed, gen1->pc)` after the guard: the frame's id and frame object
  go on from the last resume, and are handed on at a yield.
  Code CPython runs without a frame, the prelude and an inlined comprehension, has
  `Code::shown` false and is never recorded (RL-223, RL-224). The guard also counts the recursion
  depth (spec D-17: `RecursionError` past 1000).
  An inlined comprehension's code is a C++ function of its own signature,
  `f_...(rt::Module* M, Ref&& handed, Obj closure0, ...)`, which L2's `CallInlined` calls by
  name. The iterator handed over becomes its parameter and the cells its free variables.
  A counted first clause adds a bool and three `std::int64_t` arguments after the cells.
  The call needs neither `rt::make_function` nor `rt::bind` (D12's B, 2026-12-06).
* Exceptions are C++ exceptions (decision 4): `rt::PyError` carries the Python exception. An
  `except` clause is a `catch (rt::PyError&)` that matches its clauses in order and rethrows when
  none matches; a `Handling` scope makes the exception the one being handled, for a bare `raise`
  and for `__context__`. A clause's types are evaluated at the `except` line and all checked
  before any is matched (`CHECK_EXC_MATCH`, RL-228, RL-238). The synthetic variables a `try` body
  stored are set to None before the handlers, after the body's temporaries, as `eval2` does
  (review log RL-186).
* An exception's `args`, `__traceback__`, `__cause__`, `__context__` and `__suppress_context__`
  (AttributeError's `name` and `obj`, NameError's `name`) are fields of the object, not entries of
  its `__dict__` (`rt::exception_field`): `object.hpp`'s native fields, from the model's
  `RefClass(native=...)`, behind BaseException's getsets with CPython's checks, released after the
  subclass's slots in `BaseException_clear`'s order (RL-230). A raise sets `__context__` as
  `_PyErr_SetObject` does, replacing an earlier one and cutting a link back that would make a cycle
  (RL-229); `raise ... from` is `do_raise`'s.
* C++ has no `finally`. A `try` with one gets a completion variable (`int fin2`): the normal
  end, and every `return`, `break`, `continue` or loop end leaving the `try`, set it and jump to
  the label after the `try`, where the block runs once, outside the `try`'s catch, and the
  completion goes on outward (to the next `finally`, the loop, or `return ret`). The exception
  edge is a catch of its own that runs the block with the exception as the one being handled (a
  bare `raise` re-raises it, a new exception takes it as `__context__`) and then
  `rt::rethrow`s it (RL-192, RL-193). A loop's held iterator is released where L2 says.
  `except ... as e`'s `e = None; del e` cannot raise and is written inline on every way out of
  the handler. On exception its catch first clears the handler body's synthetic variables
  where the name is the program's. The private exception name in the expansion of a `with`
  still holds the handled exception, so deleting it cannot end a value.
  Without a `finally` on the way, `return` releases the loops' holds and returns.
  When a return can reach the normal copy of the `finally` block, a catch there clears the block's
  synthetic variables after its temporaries have unwound, then empties `ret` if the completion
  was a return (RL-1331). A handler inside the block can catch a raise and let the return continue.
* The two native catches of a `try` have their lists in `NativeTry` (C-2-10). Before testing
  the first handler, clear the synthetic variables stored in the body. Before entering the
  exceptional copy of `finally`, clear those of the whole statement up to that block, including
  every handler's test and body and the `else`. The region's `Ref`s have unwound already.
  Each list runs newest first, including stores in nested regions. A generator uses the same
  catches where the statement cannot suspend. Where it can, the generator's rows give the
  drops. The layout checker derives the extent and order of each list from the L2 stores.
* The frontend's synthetic variables are what CPython keeps on its stack (a `with` statement's
  manager, a match subject, an inlined comprehension's iterator and result): when an exception
  leaves the function, a `StackValues` guard drops them, newest first, after the temporaries and
  before the frame guard records the real locals (RL-213, as `eval2` does, RL-186). Unpacking
  releases its source before the targets are bound (RL-194).
* Constants: small ints are immediates (`Obj::small(2)`), strings are interned, tuples of those
  are made when the module first runs. A float is a C++ hexadecimal literal, its exact bits. A constant the runtime
  cannot make yet is refused where it is used, never when the module starts (P-1).

### The complete unit and its printer (Question 111, step 7)

`pipeline/l4/unit.py` collects code objects in definition order. It reserves record
and wrapper symbols before the joins pass requests direct and sequence entries.
The selected definitions supply the prototypes. Each function carries its code
metadata, frame, entries, resolved typed trees and boxed stream. The module
initialises interned names in symbol order and lazy constants in dependency order.
A global layout uses discovery order. Staged exec, eval and compile units run
against the supplied namespaces and have no global layout. The same pass handles
the extra annotation units. Discovery, registration and linking belong to the build.

* `frames.py` orders the bindings and the actions of each entry. Defaults live on
  the enclosing function creation row. Binding precedes frame construction. A split
  body guards the handed parameters before a retry. The sequence entry retries
  through its ordinary wrapper. A class exposes argument zero as its mapping.
  Public slots encode twice the physical position plus the cell bit, or −1 for
  an absent name. A physical cell used for inlining can have a public fast name.
* `body.py` lowers checked blocks, joins, operations and routes into an ordered
  stream of scopes, arms, helper applications and transfers. Every operand is
  supplied, including the values of raises, returns, yields and range guards.
  A resume case separates suspension from receipt. The saved line comes from
  the active frame. The delegated step returns on a non-end result. On a row
  transfer the returning flags are tested together between the folded final and
  loop clears. The default destination is the escape row. A preserving rethrow
  saves both exception and recording before popping.
* With `BELLA_CHECK_LAYOUT=on`, `validation/unit.py` walks the original code tree
  and checks the actual build policy and links to the earlier plans. It reconstructs
  the symbols, frame, ordered entry actions, prototypes and concrete pool links.
  `validation/body.py` consumes the instructions in the order required by each
  source construct, including both outcomes of a match and both copies of a
  final body. Checks include exact types, literal bits and nested item order.
* The printer accepts a finished `Unit`. It can choose whitespace, spell labels
  and local auxiliaries consistently, quote tokens, print braces for scopes
  and expand a selected helper ABI. Hidden binding clears write None and
  temporary clears empty their Ref. The location kind fixes this distinction.
  Neither source operands, oracle types, build inputs nor switches are consulted.
  The typed subtree formatter remains in `pipeline/l4/printer.py`.

**What the plan may not yet be used for.** Logical live sets bound the occupied locations
from above. Step 3 checks explicit transfers and the corresponding cleanup contracts
within ordinary statements. The plans still lack an ordered trace of actual owners across
control edges. A method load can empty its receiver,
a counted loop can omit its iterator, and delegation clears its source before a step that can
raise. No pass may remove a count on this evidence until the cuts distinguish these states
and conditional ownership is explicit. Replay shares wf2's premises and skips unreachable
steps such as a loop `else` with no end edge. Declarations are checked there too.
Where a temporary has no reached definition, every slot in that code object keeps
its logical number. The operations and control checks cover even such text.
The formatter, C++ scope rules and helper implementations remain premises. The check of
generator rows uses nesting, the distinction between synthetic and public names
and D-10. Byte comparison tests only the chosen configuration.

## 3. Classes (step 3a.2)

A class statement is L1's `load_build_class()(body, name, *bases, **kw)`, LOAD_BUILD_CLASS first: the frame's builtins'
`__build_class__` checked (a missing one CPython's NameError, a replaced one a stop by name, E-01; RL-1167), then the prelude's
`__build_class__` (CPython's `builtin___build_class__`, in Python) calls the class body, a C++
function of the namespace, and then the metaclass, `type`. `type.__new__` is CPython's
`type_new_impl` in its order: `__qualname__`, `__classcell__` and `__classdictcell__` taken out of
the namespace, `__slots__` checked and mangled (a conflict with a class variable is a
`ValueError`), `__new__` made a static method and `__init_subclass__` a class method, `__doc__`
None when absent, `__hash__` None beside an `__eq__`, the object model's class
(`object.hpp`'s `make_class`) made, a `__dict__` descriptor when the class adds an instance dict,
`__set_name__` in attribute order, then the next class's `__init_subclass__` with the keywords.
Calling a class is `type_call`: `__new__`, then `__init__` when the result is an instance.

Lookups follow CPython's order: on the type, through the descriptor protocol.
Functions are non-data descriptors (`function.__get__` binds), C++ methods are method descriptors,
the type's own attributes (`__name__`, `__mro__`, `__dict__`, ...) are getset descriptors on
`type`, and `object.hpp` counts any object whose type has `__get__` as a descriptor. Operators
dispatch to special methods with CPython's protocols: `binary_op1` (the left operand's method,
unless the right operand's type is a subclass overriding the reflected one), `do_richcompare`
(the subclass's reflected method first, identity for `==` and `!=` at the end), `__bool__` then
`__len__` for truth, `__iter__` and `__next__` or the old `__getitem__` protocol for iteration,
`__contains__` or iteration for `in`. The C++ types take part with their own operations, which
answer NotImplemented to operands they do not know. A property or `__get__` written in Python
that raises AttributeError falls back to `__getattr__`, which is called as CPython's
`call_attribute` calls it, after the AttributeError is dropped (RL-214).

What the passing class cases show is narrower than these sentences: the first review of this
code (2026-11-03) found 23 places where a protocol, a container algorithm or class validation
was not yet CPython's, among them callbacks that mutate or raise, rejected calls and abrupt exits
(review log RL-188 to RL-210). Those boundaries are tested now: every reviewer's program, a
matrix of every way out of a `finally`, and the 31 L2 release-point probes compiled
(`pipeline/tests/test_review_2026_11_03.py`, `test_compiled_probes.py`). A boundary no test
covers yet is not claimed to be exact.

## 3a. Instance dicts (step 3a.3)

There is one dict type, `object.hpp`'s `DictObject`: CPython's compact dict (an index table
probed with the perturbation scheme over entries in insertion order), with any key, whose hash
and `==` come from the runtime (`key_hash_hook`, `key_eq_hook`; a lookup whose `__eq__` changed
the table starts again, as CPython's does). The runtime's `Dict` is that type, so `vars(obj)` and
`obj.__dict__` are ordinary dicts (design section 3): stable identity, a lifetime of their own,
any key, every method, shared and replaced (`obj.__dict__ = d`), and `del obj.__dict__` starts the
object afresh. An exposed dict is split as CPython's materialised dict is: its values die in the
class's shared-keys order. Measured on 3.15.2 and modelled first (`refmodel` `RefDict`): a key that
is not exactly a `str` and `popitem` make it ordinary, `clear` too unless its values are still
embedded in the live object it was exposed from, and `copy` is split as well. Each operation
calls back into keys as CPython's does (case C-6-09): one lookup per operation (`setdefault`,
`pop`), a store that takes the value only once its lookup succeeded, a resize that finds the free
slot without comparing (`find_empty_slot`), `copy` and merges by `copy_lock_held` and
`dict_dict_merge` (a clean dict cloned, table and all; stored hashes otherwise), `fromkeys` of a
dict or set by their stored hashes, and an iterator that counts the entries still to come
(RL-232 to RL-237, RL-252, RL-253). `list`, `dict`, `set` and the keys and items views are
unhashable (RL-248), and an unhashable key's error names the container (RL-249). `keys()`,
`values()` and `items()` are live views (their repr is the prelude's); their set operations and
set comparisons are refused until they exist. `pipeline/tests/test_compiled.py` checks the
model's scenarios compiled.

`super` is a C++ type (`runtime/src/super.cpp`, case C-3-32): `super(type, obj)` checks `obj` as
`supercheck` does, and its lookup walks the MRO of `obj`'s type after `type`, each class's own
dict, binding what it finds with `obj` (None for a class) and that type (`super_getattro`);
`__class__`, `__thisclass__`, `__self__` and `__self_class__` are the super's own, `super(T)` is
unbound until `__get__`. The zero-argument form is the frontend's `super` intrinsic, given the
`super` the function sees, its `__class__` cell and its first argument; with no frames to read,
a `super()` the compiler does not see as such (`s = super; s()`) is refused.

A metaclass is a class of the program's that derives from `type` (case C-3-33). `type.__new__`
computes the winning metaclass from the bases (`_PyType_CalculateMetaclass`, a conflict a
TypeError, another winner's own `__new__` called instead); a class whose metaclass is such a class
takes its behaviour from it, as an instance takes its from its class (`has_python_type`): its
`__call__` makes the instances, its data descriptors and `__setattr__`/`__delattr__` take stores,
its `__getattr__` answers what the lookup did not find, and its special methods serve operators,
comparisons, truth, `in`, subscripts, `repr`, `str` and `hash`. `isinstance` and `issubclass` are
`Objects/abstract.c`'s (an exact type first, type's own check for a class whose metaclass is
`type`, else the metaclass's `__instancecheck__`/`__subclasscheck__`), and `type` has
`__call__`, `__setattr__`, `__delattr__`, `__instancecheck__`, `__subclasscheck__` and
`__abstractmethods__` (which makes `object.__new__` refuse an abstract class) for metaclasses to
reach through `super()`. A store to a class attribute CPython's `type` keeps as a descriptor the
runtime lacks (`__type_params__`, `__basicsize__`, `__bases__`) is refused.

A subclass of a built-in type makes objects of the built-in's kind (decision 2026-11-03; case
C-3-34 for `dict`): an instance of a `dict` subclass is a `DictInstance`, `object.hpp`'s dict with
the class's attribute storage beside its entries (its slots, an instance `__dict__`), so every dict
operation takes it as a dict, and the attribute machinery, a template over the object type, takes it
as an instance. An operation calls the subclass's override where CPython's slot would
(`overrides_builtin`): `d[k]`, `d[k] = v`, `del d[k]`, `in`, `len`, iteration, comparisons and
operators, truth, `str`; `dict`'s own methods do the dict's operation (so an override may call
`dict.__getitem__(self, k)`), a missing key reaches `__missing__`, and merges, `copy` and
`dict(d)` read the entries unless the subclass overrides `__iter__`, then `keys()` and
`__getitem__`. A class body stores through a `__prepare__`'d subclass's `__setitem__`. It dies as
`subtype_dealloc` then `dict_dealloc` release it: slots, the instance dict, then the entries.
`dict()` has its constructor (`dict.__new__`, `dict.__init__`); `list(x)` asks an object of a
Python class for its length hint, `tuple(x)` does not (3.15). An instance of an `int` subclass is an
`IntInstance` (case C-3-35): its value and the class's attribute storage; it is an int to every
operation that takes one (`as_int`, PyLong_Check), the fast paths that skip the dispatch take exact
ints only (`as_exact_int`), and its class's overrides come first where CPython's would (a subclass's
reflected method before the int's). `int()` is `long_new_impl`: `PyNumber_Long` (an int as
itself, `__int__`, `__index__`, a str) and `PyLong_FromString`'s rules for an ASCII str (a str
beyond ASCII is refused: its digits and spaces need the Unicode database).

A built-in module may be written in Python: `itertools` (case C-7-20) is `runtime/prelude/itertools.py`
and `_operator` (case C-7-21) `runtime/prelude/_operator.py`, compiled with the prelude and run at the first import (`NATIVE_IN_PYTHON` in `pipeline/build.py`,
`fill_in_python` in `runtime/src/imports.cpp`). It runs in a namespace of its own, which its functions
keep as their globals, and the module a program sees gets only what `__all__` names; the classes
present themselves as C types (`present_native_class`: the module's name in `tp_name`, the names
table, final or not, the docstring). It is written from the C line by line, down to when things die:
two primitives (`_held_once`, `_tuple_set`) let a result tuple be recycled when nothing else holds
it, which is what keeps the last items alive until the next step.

A weak reference is an object with a record off to the side (`WeakRecord` in `object.hpp`, step 3c): the
header has no room for a list and few objects have one, so the flags `HAS_WEAKREFS` and `WEAK_REFERENCE`
say to look. Any object can hold the record, so `weakref.ref` (`runtime/prelude/_weakref.py`) is a class
of the prelude, with a subclass's storage from the object model. A proxy's attribute access is forwarded
by the runtime (`ClassObject::weak_proxy`), and everything else by its methods, as the C's slots do.
Which types have room is the names table's (`weakref:` rows, from `__weakrefoffset__`); a class has it as
it has a dict, unless `__slots__` leaves it out or the object has a variable size (an int's, where a
slot asks for it). A finaliser that leaves a count on its object stops the disposal (PEP 442), so an object
can die twice over: `release_attributes` says which. At exit the walk that stands for the collector
handles weak references as the collector does: one with a callback is cleared before any finaliser,
and its callback runs only if the walk did not reach the reference too.

A `frozendict` is a dict: `Kind::Dict`, the same table, views and iterators, with its own class and
the flag `FROZEN_DICT` (case C-6-11). What reads a dict therefore reads it, as CPython's `PyAnyDict`
paths do, and what writes one asks `is_dict` (`PyDict_Check`) or `is_exact_dict`, so a frozendict
falls through to the generic path and its TypeError. It is filled only while it is being made;
a subclass's instance is a `DictInstance` with the flag. `frozen_hash` is CPython's `ma_hash`.

An int outside the immediates is a `BigInt` (`Kind::BigInt`, class `int`), and a value that fits
an immediate is never one. `as_int` still answers only for an immediate's size, so that the fast
paths stay as they were; a path that takes every int asks `is_int` and reads through `IntView`
(an immediate, a bool, a `BigInt`, an `IntInstance` with limbs). An index has CPython's three
readings: `index_value` raises what the caller names ("cannot fit 'X' into an index-sized
integer"), `clipped_index` clips as a slice's bounds do, and `ssize_arg` and `c_int_arg` are a
clinic argument's, worded as `PyLong_AsSsize_t` and `PyLong_AsInt` word it. A `range` keeps four
machine words while they fit (rangeobject.c's fast case); otherwise four ints, and its iterator
is `longrange_iterator` exactly when CPython's is.

Still in C++ until the next step: the exception classes (the decision puts them in the prelude);
not yet anywhere: subclasses of `str`, `tuple`, `list` and the other C++ types (refused by name),
`bool` (final in CPython: refused here), `types.GenericAlias` (`dict[str, int]`), a class that overrides
`__getattribute__` or assigns `__class__` (refused as \[P2+\], spec section 3).

## 4. Building and running

`python3 pipeline/build.py --run prog.py args...` lowers the program and the modules it imports
(section 4a), compiles each at `-O1` under `build/compiled/units/` and links them with `libbella.a`,
which is the runtime sources at `-O2` and the compiled prelude, each member kept by its own key (a
source by its text, the headers, its flags and the compiler; a prelude by its lowered text, itself kept by
the prelude's text and the compiler's own Python) and the archive by its members, under a lock, so
parallel builds share it (design section 10, "The build").
The program's `main` is `run_main`: the builtins module and `sys`, the prelude modules (each runs
as the module it names; an `__all__` goes into builtins), the built-in modules' specs, then
`__main__`. At the end the modules' globals are released (section 4a), stdout is flushed, and an uncaught exception prints CPython's
report, the chain of causes and contexts first, each traceback with file and line (spec D-06),
the type by its qualified name and a `str()` that raises as `<exception str() failed>`
(RL-231, RL-250), and exits 1; a facility Bella lacks yet stops with
`bella: not implemented: ...` and exit 70, as the evaluators refuse.

### Comparing emitted text

Before a change of emitter, `make emitted-text ARCHIVE=before.zip ACTION=save` writes a new archive
in this checkout. Afterwards `make emitted-text ARCHIVE=before.zip` lowers the current sources with
the saved types and own-module paths. With `ACTION=check` it discovers the modules and runs the
oracle again too. Keep the checkout path, compiler and switches the same. Use a fresh archive per
configuration, kept locally. The workers take their number from `BELLA_JOBS`.

The comparison is by name and byte for byte, final newline included, over the preludes, the examples,
the conformance cases and each program's own modules in its context, including the oracle inputs and
the text of refusals. A refused unit leaves the other discovered units to be compared.
Incomplete discovery, duplicate names, additions and losses fail the run. Differences with the six kept examples are reported
separately. This calls `build.to_cpp` afresh, without the lowered-text cache. It leaves out the separate
annotation entries, staged strings, library closure and the driver's registration and main unit.
It neither builds nor runs the programs.

## 4a. Imports (step 3b; case C-8-10, and C-8-01 and C-8-04 compiled)

A program is a closed world (spec section 8). `pipeline/closed_world.py` finds the modules it can
import from their import statements at build time, as CPython's import system would find them for
`python program.py`: a built-in or frozen module of the pinned interpreter first, then the
program's directory (`sys.path[0]`), a package before a module, a submodule in its parent's
directory, then the standard library as `closure.lock.json` knows it (`compiled`, or a shim whose
source is ours). The whole reachable closure is compiled (P-1): function-local imports count,
and an import that never runs costs only its compilation. What the runtime provides (`core`,
`mapped`) is not compiled, and the manifest's omissions behave as not installed. Each module is
emitted into a namespace of its own (`bella::mod_cycpkg_0a`), lowered once per content under
`build/compiled/lowered/` and compiled once under `build/compiled/units/`, keyed by its text, the
headers and the flags, so a change to the runtime's sources recompiles no unit. A build takes its
switches (`BELLA_VIEWS`, `BELLA_DOUBLE_LOCALS` and the others of `pipeline/build.py`) from its environment: the key is
made from them at the start and each pass reads them again when it runs, so they are not to be changed inside the
building process while a unit is being lowered, or that unit's text is kept under the other setting's key (a stated
limit: the author, 2026-12-24; RL-1432). The standard
library's units compile at `-O1` as the program's do (since 2026-12-21, Question 98: the level by run time; at `-O0`
before). The main unit, generated last, holds `main()` and the registry (`ModuleEntry`) handed to
`run_main`. A kept example's C++ is its module's unit, without the main unit's absolute paths.
Generated names avoid the headers' macros (`ENOENT`, `S_IFMT`, and `BELLA_LEAN`, `BELLA_LOOK`,
`BELLA_IS_LEAN`, which are reserved whether a compiler is found or not). Links strip debug information
(`BELLA_KEEP_DEBUG=1` keeps it), and a program rebuilt replaces its old binary of the same fidelity.
A build's fidelity is `exact` (the default) or `lean` (`--fidelity lean`, `BELLA_FIDELITY=lean`;
deviation D-24): a lean build gives `-DBELLA_LEAN` to the units compiled from the program and the
standard library and to the main unit, never to the runtime's or the prelude's, so one runtime
library serves both; its lowered text is the same, its units and binary are keyed apart.

The import system keeps CPython's split:
* `runtime/src/imports.cpp` is the C half: IMPORT_NAME (`_PyEval_LazyImportName`,
  `_PyEval_ImportName`), `builtins.__import__` (`PyImport_ImportModuleLevelObject`, `resolve_name`),
  IMPORT_FROM with each of its messages, `import *`, the module type (`__getattr__`, the messages of
  a partially initialised or shadowing module, `__repr__`, `__dir__`, `__dict__`, `ModuleType(...)`).
* `runtime/prelude/bootstrap.py` is `importlib._bootstrap`: CPython's own text for `_find_and_load`,
  `_load_unlocked`, `module_from_spec`, `_init_module_attrs`, `ModuleSpec`, `BuiltinImporter`,
  `FrozenImporter`, `_handle_fromlist` and `_module_repr`, unchanged except where a line says
  `bella:`. It runs as `_frozen_importlib`, so its classes say so. The closed world's registry
  stands for `sys.meta_path`'s finders; a source module's loader is a `SourceFileLoader` (of
  `_frozen_importlib_external`) whose `exec_module` runs the compiled body in the module's
  namespace, and the methods that read files are refused. A module CPython has frozen (`os`, `abc`)
  gets `FrozenImporter`'s spec and `<frozen os>` frames. With one thread a module lock is always
  this thread's own, so taking it waits for nothing. It has no frames, as importlib's are removed
  from tracebacks. It also holds `types.SimpleNamespace` (`namespaceobject.c`).
* A module the runtime provides is `BuiltinImporter`'s: `_types` so far, whose types without
  instances yet (a generator, a code object) exist as classes. The names table lists every attribute
  of the manifest's `core` and `mapped` built-in modules, so a name the runtime lacks is refused, not
  an AttributeError or an ImportError a program would take for the module's answer.

E-04 and E-06 exclude replacing `__import__` in a program's own code, and the linter will say so;
the runtime still behaves as CPython there. Writes to `sys.modules` are [P1] (spec v0.50): the
standard library makes them (`os.path`, `collections.abc`), and the runtime does them as CPython,
but for a second module object of a built-in module, which `_imp.create_builtin` stops by name
(E-04: the runtime's built-in module is one object, made once, and only handing it out a second
time stops, so the module the runtime made for its own use is the first import's). An import
that would search a `sys.meta_path` the program changed stops by name too (E-04, Question 55):
the registry stands for the start's three finders, which the check compares by identity. Writes
to `sys.path` are [P1] (spec v0.51): while the list is the program's directory the registry answers,
and after a write the registry's find searches the live list on the run's files, using the compiled
module where the search finds the file the build compiled (`search_changed_path`, Question 56). So
`pipeline/tests/test_compiled_imports.py` covers those paths, and case C-8-10 stays inside the
dialect. What a hook alone could see of
CPython's C code importing `_io` to read a module's file has no counterpart here.

Lazy imports (PEP 810; C-8-05 to C-8-07) are
`Objects/lazyimportobject.c` and `import.c`'s lazy half, in `imports.cpp`. A `lazy_import` object is
a root (the absolute name, the fromlist, the builtins) or a projection (a placeholder and an
attribute, which IMPORT_FROM makes); it remembers its declaring frame's code and line, read from
the frame chain (`detail::FrameRecord`, which `globals()` reads too). A global, name or class-dict
load, a module's attribute (also its `__getattr__` and `__dir__`) and `resolve()` resolve it, and a
load writes the result back if the namespace still holds the placeholder. A plain `lazy import a.b`
binds the root package and leaves `b` pending on `a` (`lazy_pending_submodules`), so that `a.b`
imports it when read; `hasattr` and `getattr` with a default take `_Py_module_getattro_impl`'s
suppressing path (`optional_getattr`). A placeholder resolving itself raises `ImportCycleError`. A
resolution error keeps its chain and names the declaration: an `ImportError` as its cause with
a traceback entry, or, when it has a chain already, a note. No filter and no `lazy_imports` mode
exist (D-18, E-04): `sys.get_lazy_imports()` is `"normal"` and `sys.get_lazy_imports_filter()` `None`,
CPython's answers, and `sys.lazy_modules` stops by name, since it would hold the start's lazy imports (D-30); calling `__lazy_import__` outside module level raises CPython's `SyntaxError` (a stop until the class existed; review F48, RL-277).

What follows from that, each as CPython: a module's namespace starts with `module_init_dict`'s five
names, then `__path__`, `__file__`, `__builtins__` (the dict; `__main__`'s is the module); a module
enters `sys.modules` when its body starts, leaves it if the body fails, and moves to the end when it
finishes; a module run again after a failure is a new module object, whose functions read their
own run's namespace (`fn->module`: the emitter keeps no module pointer per unit, and makes a unit's
constants once); `globals()` is the innermost shown frame's module's (`FrameGuard` keeps it); an
AttributeError leaving `getattr` without `name` and `obj` gets them
(`set_attribute_error_context`). `ImportError` has `msg`, `name`, `path`, `name_from`, its keyword
arguments, `str` and `repr`.

At exit, on every way out but a refusal (a normal end, `sys.exit`, an uncaught exception after its
report), each module's globals are released in insertion order, the modules in `sys.modules` order
and then those it no longer holds, oldest first: `finalize_remove_modules` drops `sys.modules`'
entries in that order and a module whose last count goes releases its namespace (measured on
3.15.2; a module of the program's is counted as CPython's is since Question 36, and D-07 leaves the
order open where a module is held by another or a traceback holds `__main__`). The status is
`_Py_HandleSystemExitAndKeyboardInterrupt`'s: a SystemExit's code, truncated to a C int.

Decided here, each stated where it matters:
* `sys.path` is `[the program's directory]` (D-18: it reflects the build): the other entries are the
  interpreter's search path, which a closed world does not have.
* `sys.modules` starts with `sys` and `builtins`, then `__main__`. CPython's start-up modules (`os`,
  `codecs`, `encodings`, `site`, ...) come when the runtime can run them at start-up, once their
  native modules exist; until then `'os' in sys.modules` before an import answers False where
  CPython answers True (open, in section 5).
* `__spec__.cached` is None and `cache_from_source` raises NotImplementedError, what CPython does
  with `sys.implementation.cache_tag` None (D-16): a compiled program has no bytecode cache.
* An ImportWarning has no effect while no `warnings` module is loaded: the default filters ignore
  it and nothing else can change them (`PYTHONWARNINGS` and `-W` are not read, D-18). Once one is
  loaded the warning is refused until warnings exist. A DeprecationWarning (`__package__ !=
  __spec__.parent`) is refused: the default filters show it in `__main__`.
* Importing a standard-library module the program does not have (`sys.stdlib_module_names`, in the
  names table: a native module not provided yet, a shim not written yet) is refused by name; a name
  found nowhere is ModuleNotFoundError when the import runs (C-8-04's `if False:` import never
  resolves). A namespace package is refused when imported.

`runtime/src/str.cpp` holds the str methods the import system needs first and the standard library
next (`find`, `split`, `partition`, `strip`, `replace` and their relatives), as `unicodeobject.c` and
`stringlib` do them: code-point indices, `ADJUST_INDICES`, `Py_UNICODE_ISSPACE`, each calling
convention's messages (an unexpected keyword is refused, since CPython's message may suggest one),
and the string itself where CPython returns it (`test_str_methods_are_cpythons`: each method on
nine strings and nine substrings with eight pairs of bounds, and each argument error).

## 5. Gaps, in the order the steps close them

* 3a.2, the rest: the exception classes into the prelude; subclasses of `str`, `tuple` and
  `list`; `types.GenericAlias`; the warnings machinery (a DeprecationWarning is refused where
  CPython would show one).
* The dict views' set operations and comparisons, `reversed` and `mapping`; `str %`
  formatting; `types.UnionType` (`int | str`).
* 3b, the standard library running: every module of a closure compiles, and what stops the corpus is
  now the native modules, by how many cases each stops: `_abc` 13, `_weakref` 5, `gc` 4, `_ast` 4,
  `_operator` 3, `itertools` 3, then one case each; and the builtins (`sorted`, `enumerate`, `zip`,
  `min`, `max`, ...), `str %`. `dir()` of names that are not all str
  waits for `list.sort`.
* CPython's start-up modules are not imported at start-up yet, so `sys.modules` shows them only once
  imported: a wrong answer for a program that asks before importing them, until they can run there.
* 3b: generators (state machines, design section 10.3): C-3-04, C-3-15, C-3-29, C-3-41. A generator function is two C++
  functions: the one the program calls binds the arguments into a new `rt::Generator` and returns it; the other is one
  resume, a `switch (gen1->pc)` whose `case` labels sit at the yields. A case label may be inside an `if` or a loop, and
  whatever a yield crosses lives in `gen1->slots`, never on the C++ stack: a region that yields has its temporaries there.
  But C++ cannot jump into a try block or back into a handler, so a `try` that yields has no C++ try of its own. One try
  around the switch catches everything, and `cur1`, the row of a table written with the body, says where each exception
  goes on and what it drops first, as CPython's exception table does. A handler's exception is kept in `gen1->errors[row]`
  and pushed on the handled stack explicitly. A `try` with no yield in it is emitted as in any function. The frame's
  handled exceptions leave the stack at each yield and return at each resume (`gi_exc_state`), and what a suspended frame
  holds dies when `gen_die` closes it, as `gen_dealloc` does.
  A pending throw runs before the switch, even at case zero, outside every
  handler of the body. A close of an unstarted generator clears its frame.
  So does a close at row zero with no delegation. Otherwise close closes
  the delegate first where present and resumes with `GeneratorExit` or the
  error from closing it. A return gives close its value, propagation of
  `GeneratorExit` gives it None and a fresh yield makes close raise
  `RuntimeError`. A throw into a delegate can yield directly. Its
  `StopIteration` takes the delegation's end edge with its value.
  A yielding loop's cleanup and the cancellation of a return in a flat `finally` go into the
  enclosing handler row, or the frame's escape path. Each generator temporary has its own
  number. A native region without a suspension can use automatic storage. Row cleanup
  relies on inactive slots being empty. Inner loops go first. Loops in the returning
  `finally` block and the block's own values go before the pending return, loops around it
  afterwards. D-10 allows at most one pending return. This adds no writes to `cur1` on normal paths.
  A close that clears the suspended frame without resuming walks its slots last to first.
  After the locals come the iterators and synthetic variables in nesting order, then `ret`,
  then the holds and synthetic values in `finally` blocks, then the expression temporaries in number order.
  Siblings have no live holds together and D-10 rules out a loop in a `finally` enclosing a
  new pending return. One layout serves every yield. A frame object that takes ownership
  takes the slots in the same order.
* 3c: the cycle collector and weak references, model first: C-3-12, which closes task 3; with it,
  a caught exception keeps its frame's locals (RL-222, D-12; done 2026-11-23).
* Lines: a frame's line is its statement's first line; CPython gives the failing instruction's,
  which differs inside a statement that spans lines (RL-225). The frontend and L2 would carry
  the expression positions; an inlined comprehension's line then goes to its caller's entry.
* `__notes__` in an uncaught exception's report (refused). The other exceptions' own fields
  (StopIteration's `value`) are refused by name, read, stored or deleted (RL-255), until those
  classes are built as CPython's.
* A `BigInt` holds its limbs in a `std::vector` and `bn` returns vectors, two allocations for each
  result, where the design has the limbs inline in the object. That is a speed matter and comes
  with the first measurement that asks; the numbers are the same.
* A class written in the prelude for a C type (`zip`, `itertools.chain`) is less than one in three ways
  no program should meet: its `__next__` is a function and not a slot wrapper, so its messages for
  wrong arguments are a function's; its slots' private names can be read; and
  `object.__new__(itertools.chain)` makes an empty one where CPython refuses.
* A request for an array of more than 2**40 words in `itertools` is a MemoryError at once: what the C
  would fail to allocate, the Python would first try to fill.
* Set operations and comparisons on `dict_keys` and `dict_items` and their `.mapping` are refused by
  name, for a frozendict's views as for a dict's. A container's `__repr__` is a function of the
  prelude, so `{}.__repr__(1)` says what a function says about its arguments, not what a slot
  wrapper says.
* Hashing nested frozendicts stops with RecursionError at a depth of 10000: CPython's limit there
  is the C stack, which no program can know.
* `1 << n` for `n` beyond 2**40 and a power of more than 2**40 bits are refused by name: where
  CPython has no such limit, memory decides, and it would answer with a MemoryError or a result.
* A constant CPython's compiler folds (`2**64`) is computed here at each evaluation, so `f() is f()`
  differs for it as for a tuple of constants; a literal is one object per module, as CPython's are.
* `_abc` holds classes where CPython holds weak references, until 3c (the author, 2026-11-04):
  `_get_dump` refuses a set with entries, and a metaclass's `__hash__` runs at each look-up where
  CPython's reference keeps the first answer. `__abc_tpflags__` is taken and checked, and its bits
  have no reader until `match` is compiled, when subclasses inherit them and `register` passes
  them on.
* `type.__subclasses__` of a built-in type is refused: CPython's list names classes of its own.
* `enumerate`, `zip`, `map`, `filter` and `reversed` are written in Python (`runtime/prelude/iterating.py`):
  their `__reduce__` stops by name, `dir()` shows CPython's names, and `reversed` of a dict stops by name
  (`dict.__reversed__`). `sum` keeps `builtin_sum_impl`'s stages, since which of them an item ends decides how a
  later float is rounded: exact ints in a C long, then floats compensated with ints in a C long among them, then `+`.
* `_thread` (`runtime/prelude/_thread.py`, C-7-22) has one thread to tell apart. A timed wait on a lock the thread
  holds sleeps out its timeout and says no; an untimed one, a thread's creation, `interrupt_main`, `set_name` and the
  struct sequence `_ExceptHookArgs` stop by name. `_local` is an instance with its dict: `local_getattro`'s one
  special case, `__dict__`, is in `getattr_impl`, because a program's `__getattribute__` is [P2+] and the prelude's
  would be refused with it. It keeps the weak reference to itself that the C's dummy keeps, since a program can
  count it, in a slot taken out of the class's namespace.
* `_collections` (`runtime/prelude/_collections.py`, C-7-23): a deque is a list kept right to left, so that a list's
  death, last to first, is a deque's, left to right, and with free cells below for appends on the right. `_d_state`
  counts what the C's `state` counts, since that is what an iterator watches. The C has only sequence slots here, so
  `ClassObject::sequence_slots` keeps `d + x` asking `x.__radd__` first, and says what `d["a"]` and `d * "a"` say,
  where a direct `d.__getitem__("a")` says what a slot wrapper does. `OrderedDict` stops by name until
  `Objects/odictobject.c` is written, and `deque.__sizeof__` for good reason: it counts the C's blocks.
* `str`'s case operations and predicates (`runtime/src/str.cpp`, C-6-14) know ASCII. A str beyond it stops by name
  in each of them, until the Unicode database (D-8). What needs no tables takes any text: padding, `splitlines`,
  `expandtabs`, `translate`, whose lookups a mapping can count, so the ASCII path's memory of its answers is the C's.
* A set display: which ones CPython folds to a frozenset constant is the pinned compiler's answer, asked in the
  frontend (`_folded_set_display`), and the answer shows, since the constant's table decides the order the set
  iterates in. `for x in {1, 2, 3}` iterates the constant itself; a display elsewhere is updated from it.
* A field of a C type written in Python is stored without a subclass's `__setattr__`, whichever class it is
  (`native_slot` in `ops.cpp`).
* `float` (`runtime/src/float.cpp`, C-6-12): the object is a double, and a subclass's instance adds an attribute
  storage as `IntInstance` does. The digits are libstdc++'s (`make float-diff`), and everything around them is the C's.
  What is not finished: `float()` of a str beyond ASCII stops by name until the Unicode database.
* A subclass of `tuple` (C-3-40) is a `TupleInstance`, whose kind stays `Tuple` as `PyTuple_Check` says yes of it: what reads
  the items directly (`%`, `isinstance`, `except`, `startswith`, comparison, hash) needs no change, what only an exact tuple does
  asks `is_exact_tuple` (unpacking, `*`, `tuple(x)`, `sequence_fast`, sort's tuple compare), and what a subclass may override
  asks `overridden` first. tuple's own wrappers (`slots.cpp`) read the items whatever the subclass says.
* `typing.Union` (`runtime/prelude/bootstrap.py`, C-3-39) follows `Objects/unionobject.c` beside GenericAlias. Two flags on
  the class say what a C type written in Python cannot otherwise say: `disallow_instantiation` (no `tp_new`) and
  `mapping_getitem` (a `__getitem__` that is `mp_subscript` alone, so `iter()` of one is an error).
* `complex` (`runtime/src/complex.cpp`, C-6-17) follows `Objects/complexobject.c`, with the mixed real forms and Annex G's
  recoveries, and shares float's digits. `sum()` has its stage. `complex()` of a part that is itself a complex, and
  `__complex__` returning a subclass's instance, warn in the C and stop by name until `warnings`.
* `str %` (`runtime/src/format.cpp`, C-6-16) follows `Objects/unicode_format.c`, with what counts as a mapping
  (`PyMapping_Check`, so `"x" % []` is `"x"`) and 3.15's messages that name the argument at fault. `bytes %` stops by name.
* The format mini-language and `str.format` (`runtime/src/format.cpp`, C-6-15) follow `unicode_formatter.c` and
  `unicode_format.h`, and `PyOS_double_to_string`'s layout around `<charconv>`'s digits (what `_Py_dg_dtoa` gives is
  worked out from them in `dtoa_digits`). A character beyond ASCII where a number may be stops by name, since whether
  it is a digit needs the Unicode database. `n` groups as the C locale does, not at all: the runtime never leaves it.
* `bytes` and `bytearray`: `%`, a class derived from them, the codecs UTF-16 and UTF-32 and the
  `namereplace` handler stop by name; `codecs.register_error` has nothing to register with until
  `_codecs` is written. `memoryview` and the buffer protocol are \[P2+\].
* A tuple of constants is built where it is evaluated: `f() is f()` for `def f(): return (1, 'a')` is
  True under CPython, which folds it into one constant, and False here.
* `types.GenericAlias` is written in Python (`bootstrap.py`), so `vars(types.GenericAlias)` shows a
  `__setattr__`, `__delattr__`, `__reduce_ex__` and a slot `_ga_parameters` CPython's lacks, and its
  methods are functions, where CPython's are slot wrappers and method descriptors. `X | Y` with an
  alias is refused until `types.UnionType` exists.
* `object.__getattribute__` of a class, or of an object whose class has `__getattr__`, is refused:
  the instances' path runs the hook and cannot yet skip it.
* `dir()` and `__dir__` list a built-in type's names from the table of CPython's, so `dir(x)` is
  exact; a direct `x.__dir__()` has them in the table's order, which `dir()` sorts away. A class's
  `__weakref__` is listed though its dict lacks it (RL-323).
* A class's `__dict__` is not a dict: the first view (`keys`, `values`, `items`, `iter`, `copy`)
  makes one that follows the class (`ClassObject::dict_view`, `RefClass.class_dict`). Set operations
  on views and comparing them stay refused for every dict.
* At exit a walk from the namespaces stands for the collector (RL-281), until 3c. Until then a
  finaliser on an object no namespace reaches does not run, and no class has `__weakref__` in its
  `__dict__` (RL-323). A special method CPython's built-in type has of its own and
  `runtime/src/slots.cpp` lacks is refused where it is read (RL-310); so is a built-in method's
  docstring (RL-279).
* `__suppress_context__` and super's `__thisclass__`, `__self__`, `__self_class__` present as
  `getset_descriptor`s, CPython's as `member_descriptor`s, whose type the runtime has, without
  methods (RL-251, RL-254).
* `super()` in a function that deletes its first argument is refused at build (RL-319; CPython:
  `RuntimeError: super(): arg[0] deleted`); under `eval1` it raises UnboundLocalError (task 4, A3's
  known edges).
* Later: the slot wrappers' own types (`wrapper_descriptor`, `method-wrapper`), whose repr and
  type are refused today (RL-218); the names RL-211's table refuses, as programs need them.
* Later: the Unicode database for `repr` beyond Latin-1, the rest of the builtins. (Decision 6's
  global reads were built in phase 2 as cells, B2: a module's unit lays out its globals in
  `GLOBALS` and reads, binds and deletes them through `rt::load_global(M, GLOBALS, i, name)` and
  its kin; a staged text's unit and a class body read their namespace as a dict.)
* Speed is not a goal yet: everything is boxed and every call binds generically, so the compiled
  `fib` takes about twice CPython's time. Phase 2's types change that.
