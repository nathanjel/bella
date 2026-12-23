# The integer-loop slice: one loop through the whole typed pipeline

Status: built 2026-12-09 (phase 2; the author's order of that day, `docs/DECISIONS.md`: "take one integer loop through the
entire typed pipeline", with three refinements: minimal real L3 and L4, type facts the same cold and warm, exactness rows from
the start). This document is what the slice built and how; `docs/design.md` section 8 has the levels, `docs/l2.md` the types.

## 1. The example

The loop row of phase 2's benchmark set (`bench/rows.py`, the Gate 0 report's second work row):

```python
def loops() -> int:
    total = 0
    for i in range(3_000_000):
        total += i % 7
    return total
```

Measured 2026-12-09 on the shared 16-CPU host (load average 18 during the run), best of five, the same work:

| Build | ms |
| --- | ---: |
| CPython 3.15.2 | 161 |
| Nuitka (phase 1's baseline, `bench/baseline-phase1.json`) | 116 |
| Bella, boxed (phase 1's baseline) | 223 |
| Bella, typed | 16.6 |

## 2. What runs

The function's C++ (the emitter's, unchanged around it; `pipeline/backend/cpp.py`), the typed body in the middle:

```cpp
static Ref f_loops(rt::PyFunction* fn, rt::Args args) {
    ...                                          // the frame, its locals `total` and `i`, as in every build
    Ref t1, t2, t3, t4, t5, t6;                  // the boxed body's temporaries: declared before the typed body
    // typed body of loops (phase 2): what its guards prove, entered directly; the boxed body below runs otherwise
    {
        frame.line = 2;
        total = Ref::share(Obj::small(0));
        frame.line = 3;
        {
            // for i in range(...): i a machine int in [0, 2999999] (certificate); when range is not the builtin or a bound no immediate, the boxed loop
            Ref range_i = rt::load_global(M, GLOBALS, 3, S_range);
            if (!rt::is_range_type(range_i.get())) { t1 = Ref::steal(range_i.release()); goto boxed_4; }
            range_i = Ref{};
            const std::int64_t i_stop = 3000000;
            for (std::int64_t i_ = 0;; i_ += 1, BELLA_LOOK()) {
                frame.line = 3;
                if (!(i_ < i_stop)) break;
                i = Ref::share(Obj::small(i_));
                frame.line = 4;
                const Obj x5 = total.get();
                const std::int64_t x7 = rt::py_mod(i_, 7);
                Ref x8 = rt::int_add_i64(x5, x7);
                total = std::move(x8);
            }
        }
        frame.line = 5;
        const Obj x9 = total.get();
        return Ref::share(x9);
    }
    // the boxed body: what runs when a guard of the typed body does not hold
    frame.line = 2;
    ...
    t1 = rt::load_global(M, GLOBALS, 3, S_range);
boxed_4:;
    t1 = rt::invoke_moving(t1.release(), {Obj::small(3000000)}, 0x0, true);
    ...                                          // the boxed loop, exactly as phase 1 writes it
}
```

* **Exactness is Bella's own.** A literal is an exact int, so is what the builtin `range` yields and what int's operations give
  for exact ints. A parameter mypy types `int` is guarded at the typed body's entry: a `bool` or an `int` subclass takes the
  boxed body (the author, 2026-11-03). mypy's types say which parameters to guard; nothing else rests on them (C1's census:
  they are claims).
* **Machine ints only under a certificate.** Three claims for this loop, each decided at the build by
  `validation/certificates.py` (the interval checker, Z3 where it is installed and the intervals cannot decide; only PROVED
  counts, and anything else leaves the function boxed):
  * `i` in [0, 2999999] fits the 63-bit tagged immediate (the variable is stored as one each turn);
  * `i + 1` fits 64 bits (the counter steps past the last value);
  * `i % 7` (Python's floor modulo, added to the checker's language for the slice) fits 63 bits.
* **The fallbacks.**
  * *Overflow*: `total` is an exact int, which the runtime holds as a tagged immediate or a big int; `rt::int_add_i64` adds
    immediates and, past 63 bits, calls int's own add, so the loop goes on with a big int. Nothing leaves the loop.
  * *Subclasses and `bool`*: the entry guard, then the boxed body from its start.
  * *`range` rebound*: the loop's guard, which gives the value it loaded to the boxed loop's temporary, then the boxed body
    from after that load (`goto boxed_4`), which runs what the program put there. The global is read once, as CPython's
    `LOAD_GLOBAL`: a second read was not invisible, since a namespace key whose hash collides with the name's has its
    `__eq__` run by each lookup (codex's point, 2026-12-11; `test_a_failed_range_guard_reads_the_global_once`).
* **The frame tells the truth.** The Python variables stay the frame's `Ref` slots and the typed body stores them at every
  store, as tagged immediates (no count to keep). A traceback, a signal handler at a loop's turn (`BELLA_LOOK()`, where the
  boxed loop looks), and the boxed body after a guard see the values CPython's frame has. Only temporaries are machine ints.
* **Readable.** One C++ statement per L3 operation; the operations are named (`rt::py_mod`, `rt::int_add_i64`); the comment
  says what the loop's certificate is and when the boxed loop runs.

## 3. The levels, as far as the slice needed them

* **L3** (`pipeline/l3/grammar.py`, the pass `typed-bodies` in `pipeline/l3/lower.py`): a typed body per function, each
  temporary with a representation, `int` (an exact int in an `Obj` or `Ref`) or `i64` (a machine int under a certificate);
  statements for a line, a store, a return, the entry guard and the range loop. A function gets one when every statement of its
  body is one the slice lowers and it has a range loop; otherwise it stays boxed.
* **L4** (`pipeline/l4/`): the typed body's C++ as a tree (declarations with a C++ type, assignments, calls by name, `if`, a
  counted `for`, `break`, `goto`, `return`), checked by **wf4** before it is printed: every name declared, every call one of the
  runtime's functions a typed body uses with its number of arguments, no `Ref` read after its move, no view (`Obj v = n.get()`,
  an exact int's load that takes no count) read once `n` was assigned, moved or let go of on any path (RL-1235: L3 gives a
  load a count of its own when its local is stored before the temporary's last use, as in `x + (x := 7)`), every `goto` to a
  label the boxed body has. The printer decides nothing. The pass is `typed-cpp`.
* **The joins** (Question 111, step 2, `pipeline/l4/joins.py`) give the emitter each selected tree, the split entry's
  signature, the frame and temporary names and the labels at which to resume. A code object's identity is its path from
  the module. Each direct call names the final entry of that code, with the method guard at the load. The emitter prints
  the tree and places the labels, declaring the boxed slots before any jump that would cross their initialisation.
* **Checking the joins** (`BELLA_CHECK_LAYOUT=on`, `validation/joins.py`). Match the selected statements to L2, including
  the loads of the counter that take no instruction, the values both arms of an `if` assign and the releases. A local
  read as an exact int needs a guard or only exact stores. An unchecked load needs a binding on every path. A range's
  dynamic bounds each need the immediate test and its literal bounds and step must be the call's own. From those facts
  derive the interval of the values taken, prove the step past the last value too and replay the certificates of the
  machine operations and boxes. Check the L4 instruction patterns, including the guard before the use, the arguments
  and mask of a miss, the marks on returns, and the order of the owners in scope if an operation raises.
* **The runtime** (`runtime/include/bella/runtime.hpp`): `is_exact_int`, `is_range_type`, `py_mod`, `int_add_i64`, each giving
  what the generic operation gives for such values.
* **No evaluator** for L3 or L4 yet: the slice's semantics is checked by the compiled leg against CPython
  (`pipeline/tests/test_typed_slice.py`, the compiled corpus, the six targets).

## 4. What holds it

* `conformance/cases/C-6-32_integer_loops_exact.py`: the deterministic rows as a case of the corpus, on its three legs (its three
  functions take the typed path in the compiled build). Before it, no function of the corpus or of the six targets' drivers had
  the shape the slice types (counted 2026-12-09): the rest of the compiled corpus holds the boxed path, not the typed one.
* `pipeline/tests/test_typed_slice.py`: the exactness rows, each compiled with the oracle on and compared with CPython, and each
  asserting which functions got a typed body: the benchmark's loop; an int that leaves 63 bits inside the loop; `True` and an
  `int` subclass given to a typed parameter (a subclass's own `__add__` runs); `range` rebound in the globals and restored
  while the program runs; negative steps and a negative divisor (floor modulo); a signal's handler raising at a loop's turn
  (the traceback's entries and lines are CPython's; its source text is D-06's, and a traceback's frame is E-02's, so no
  program reads the frame's values).
* `pipeline/tests/test_oracle_types.py`: the type facts a build used are written beside the binary and are the same for a cold
  build, a warm one and one after the cached units are removed.
* `validation/tests/test_certificates.py`: floor modulo in both checkers.

## 5. Direct calls: `fib` (C4, 2026-12-09)

```python
def fib(n: int) -> int:
    return n if n < 2 else fib(n - 1) + fib(n - 2)
```

**Which calls.** The unit's plan (`_Select` in `pipeline/l4/joins.py`) takes a module-level `def` whose name the
module's own code stores once, by that `def`, with positional parameters only and no cells, that has a typed body of its own
(a typed body needs a range loop or a direct call, so the set is settled by dropping, until none drops, the functions whose
body is typed only through a call of one dropped). A typed body's call of such a global with as many positional arguments as
parameters is direct.

**What L3 gained for it.** Two representations, `bool` (a comparison of exact ints, what an `if` tests) and `obj` (any object
in a `Ref`: a global's value, a call's result); `LoadGlobal`; `Arith` (`+` and `-`: the immediates' path, then int's or the
protocol's own operation, the in-place form for `+=`, so exact for any operands); `Compare` of exact ints; `Call`, with its
direct target and L2's hand-over; `If` with the value both branches give declared before it; L2's releases of owned values,
where L2 has them.

**The C++.** The function is split: its entry binds the arguments as every call does (`rt::bind`) and hands the parameters'
references to its body, `f_fib_body(fn, Obj...)`, which owns them as the frame's locals and lets them go as the frame does. A
direct call is, at each call,

```c++
if (rt::is_function_of(tv6.get(), &code_fib)) {
    tv9 = f_fib_body(rt::as_function(tv6.get()), tv8.release());
    tv6 = Ref{};
} else {
    tv9 = rt::invoke_moving(tv6.release(), {tv8.release()}, 1, true);
}
```

The guard asks whether the global still holds a function of that code (a function cannot be subclassed and its `__code__` is
not replaced, E-07); the body reads its globals from that function (`fn->module`). Otherwise the call is the boxed body's own.

**What it trusts.** Nothing of the annotations: they choose which parameters the entry's guard asks about, and the guard at each
call decides the rest. So nothing a program sees of a call changes: the frame and its record (the body's `FrameGuard`), the
recursion count and RecursionError where CPython's is, the traceback's entries, the signal check at entry, a rebinding of the
name at any time (the next call sees it). The author's direction of 2026-11-30 foresaw spec words for what the annotations must
guarantee; this form needs none.

**Held by** `pipeline/tests/test_typed_slice.py` (C4's rows): `fib` with ints, `True`/`False`, an `int` subclass whose
`__lt__` and `__sub__` run, big ints through `-` and `<`; the name rebound from inside the recursion and restored; two
functions calling each other; the recursion limit (the depth where RecursionError comes, through direct calls and through a
call of the boxed kind) and a traceback's entries through five direct calls; plus the compiled corpus and the six targets.

**Timing** (`bench/rows.py fib`, `fib(27)`, the best of 5, the shared host; CPython in the same minutes): boxed 155 ms; direct
calls 44 ms (CPython 33); after the per-call costs below 26 ms (CPython 33 to 37); with the boxed body's temporaries after its entry's label (2026-12-11, the gate's rows first) 23.1 ms against the same binary's 29.0 before it, CPython 31.9, in the same minutes; with the marked frame below 15.2 ms against 23.4 before it, CPython 33.1 in the same minutes (0.46 of its time, the host at load 9). Nuitka's was 44 ms (A3's baseline). The gate's bar for this row is half CPython's time.

**The per-call costs** (callgrind, instructions a call: 378 with the first direct calls, 257 after; 2026-12-10; 228.5, then 172.5 on 2026-12-11). Each change is
the same operations at the same points, and none costs the boxed code compile time:

* the frame's record: the recursion count, its limit and the frame chain's head are inline variables of `runtime.hpp`, so
  `FrameGuard` counts and links inline (`enter_frame`'s raises are cold functions of `call.cpp`); before, three calls a frame;
* the typed body's temporaries are `rt::Owned`, a `Ref` whose destructor is inlined, and the typed helpers
  (`rt::add_fast`, `rt::sub_fast`, `rt::int_add_i64`, `rt::load_global_cell`) and a direct body give one, so their fast paths
  make no `Ref` to let go: `Ref`'s destructor stays out of line in the boxed code, a call even for an empty one, because
  inlined in every unit it cost a third more compile time (`prelude__collections` 40 -> 52 s, `prelude_posix` 63 -> 91 s);
* a global's cell read inlined in a typed body (`rt::load_global_cell`); the boxed code calls it out of line as before
  (inlined there with `FrameGuard`'s exit it cost 28% more compile time; `FrameGuard`'s exit alone 8%).
* the boxed body's temporaries declared after its entry's label where the typed body's guards resume it only there (`typed_region` in `pipeline/backend/cpp.py`): a typed return lets go of no empty temporary (`fib`: four destructor calls a call, 256.5 -> 228.5 instructions). Where a guard resumes inside the boxed body (a range loop's), they stay before the typed body, since a goto may cross no declaration.
* the frame of a function with a typed body is a `MarkedFrameGuard` (`runtime.hpp`): such a function has no try or with statement, so its only normal exits are the returns the emitter writes, and the emitter marks each one (`frame.returning()`, once the value returned is made: wf4 holds both for the typed body, a mark before every return and a returned value whose making cannot raise). The mark tells a normal exit from an exception's, where `FrameGuard` asks `std::uncaught_exceptions` at entry and exit, and the exit is inline: 228.5 -> 172.5 instructions a call. A function whose stack values have a guard of their own keeps `FrameGuard`; the boxed code keeps it everywhere, so its compile time is as before. (Since phase 2.5 a function of general code with no `try` has the marked guard too: design.md, "A function's entry for the plain call".)

* the counts' common paths inline in those handles, and a direct body's parameters held by one (2026-12-19, Question 94's B1):
  `incref_here` and `decref_here` (`object.hpp`) test an immortal object, count one that stays alive and is no new candidate for
  the collector, and send the last reference straight to the death; what is left is the whole function's, out of line. A direct
  body's parameter is an `rt::Param`, a `Ref` whose end is inline, declared where the `Ref` was, so it ends where it did. The
  boxed code's `Ref` keeps its calls: the same path inline there made a unit 2 to 2.6 times slower to compile and the binary
  twice as large. `fib`: 138.3M -> 102.7M instructions a repetition (CPython 293M), calls 5.1M -> 1.3M.

Left in a call: the frame object's slot (an out-of-line destructor), the function object's count as the global is read
(CPython's `LOAD_GLOBAL` takes one too).

## 6. Methods: a program's classes (the methods row, Question 87, 2026-12-12)

```python
class Point:
    def __init__(self, x: int, y: int) -> None:
        self.x = x
        self.y = y

    def moved(self, d: int) -> Point:
        return Point(self.x + d, self.y - d)

def methods() -> int:
    p = Point(0, 0)
    for _ in range(300_000):
        p = p.moved(1)
    return p.x
```

**What the oracle says.** C1's vocabulary has a program's classes (`docs/l2.md` section 8, the author's 1 A of Question 87): `self`
and `p` are `__main__.Point`. The type chooses which function a call may enter directly; it is trusted for nothing else.

**What L3 gained.** Locals of any object (`obj`: a local is an exact int's until a store refutes it, and the body is lowered
again with it an object's), `None` as an atom, and four operations at sites of their own:

* `GetAttr`, `obj.name`: the site's first entry asked inline for an object of a program's class (`Kind::Instance`) whose class
  has the entry's version, the promoted field read at the entry's place (`rt::attr_at`; CPython's `LOAD_ATTR_INSTANCE_VALUE`);
  anything else is `getattr` at the same site, which learns.
* `SetAttr`, `obj.name = v`: the same for a store's entry (`rt::set_attr_at`, `STORE_ATTR_INSTANCE_VALUE`), the new value kept
  before the old one is let go of; a field's first store (the class's keys, the object's order) out of line.
* `LoadMethod` and `CallMethod`, `obj.m(...)`: at the load's place, where the receiver's type is a class of the unit with a
  method `m`, the site's entry asked for a function of that method's code that the object does not shadow, with no
  `__getattr__` on the class (`rt::method_at`, `LOAD_ATTR_METHOD_WITH_VALUES`); the call then enters its body directly with the
  receiver first, the function held until it returns. Otherwise the generic load at the same site and the generic call. The
  load is made where CPython's is, before the arguments.
* `Call` of a class of the unit (`init`): when the class's entry names a function of its `__init__`'s code and its metaclass is
  `type` itself (`rt::init_function`: what `invoke` and `type_call` ask first, through C4's `init_entry_use`), the instance is
  made and `__init__`'s body entered with it (`rt::construct_direct`, `enter_init`'s tail: the function held, `None` asked for,
  the instance let go of on an error); the arguments stay the call's until it returns and are then let go of last to first,
  the class after them, as the generic call's hand-over does (D-45).

**Which functions.** The unit's plan (`_Select`, `class_methods`) takes, of a class the main module's code makes once at
its top level whose bases are such classes, each function its body stores once by its `def` with positional parameters only
and no cells. A method or `__init__` gets a typed body of its own when its statements lower and some typed body's call enters
it (settled by a fixed point with the module's functions), so a method nothing enters directly stays boxed.

**The runtime.** A cache entry keeps the place of its name's cell among the object's fields (`CacheEntry::place`, model first:
`refmodel CacheEntry.place`); a class's layout is fixed in `type_new` before any code can see it, so the version names the
place. A build with `BELLA_CHECK_SITE_HITS` makes the generic plan at every inline hit and stops on a difference.

**Held by** `conformance/cases/C-3-108` (what may change between a place's runs), `pipeline/tests/test_typed_methods.py` (the row,
the case with its typed bodies asserted, recursion through direct method calls, and D-45 and D-46 through typed bodies, both
sides held), the compiled corpus and the six targets.

**Measured** (callgrind, the row's turn; the host loaded for the times): 1,611M -> 892M instructions, the first-level instruction
cache's misses 19.2M -> 1.7M (CPython 0.5M); 257 -> 124 ms against CPython's 65 in the same minutes (1.9). What is left of a
turn is mostly an instance's birth and death (two allocations and the attribute storage's release) and the frames.

**Views of locals (2026-12-16; the methods row, an exact step of Question 90's 2 C).** A typed body or a loop region reads a
frame local through a view, an `Obj` with no count of its own, where CPython 3.15's compiler uses `LOAD_FAST_BORROW`: the
local's own reference keeps the value for the view's whole life, so no object dies at another moment. `self.x` and `self.y` took
and dropped a count each before, and a `decref` that leaves an instance alive also buffers it as a possible root of a cycle,
about 30 instructions a pair. L3 decides (`_held_loads`), and a load keeps a count of its own where the value goes on beyond the
local: a method load's receiver (`rt::load_method_owned` may empty it), a call's callable, an if's join, a load that may raise
`UnboundLocalError` (`rt::load_fast`), and a local stored before the temporary's last use (`x + (x := 7)`, `(x := y).peer = x`:
RL-1235, which the exact ints' views had since `9b31b27`). wf4 refuses a view read once what it views was assigned, moved, reset
or let go of, on every path. What could tell the difference is excluded or accepted: a frame's locals written from elsewhere
(`frame.f_locals`) stop by name (E-02; CPython keeps an overwritten value until the frame ends for this reason), counts
(`sys.getrefcount`) are E-05's, and fewer possible roots move a collection's moment (D-04). Held by `C-9-16` (a property,
`__getattr__` and `__setattr__` dropping every other reference to the instance, a raising getter, `self` rebound between reads) and
`test_typed_methods.py`'s rows of which loads are views (review A62's programs); validated before it started by codex (review
A62). The methods row: 549M -> 513M instructions a repetition (CPython 559M), calls 18.0M -> 15.6M (CPython 2.4M).

**Counts and a plain death (2026-12-19; Question 94's B1 and C).** The row runs fewer instructions than CPython and stalls on
calls. The counts of a typed body's temporaries and parameters went inline (section 5's per-call costs), and an instance whose
death is its values' alone now dies in one function (`detail::dies_plainly`; `docs/design.md`, Deaths). The methods row:
513.3M -> 453.6M instructions a repetition (CPython 559M), calls 15.6M -> 10.8M (CPython 2.4M), taken branches 69.1M -> 49.6M. The other rows run as many as before or
fewer, within the counter's noise (`json` 212.2M -> 212.6M). Held by `C-9-17` (a class and its base given and losing a
finaliser between its instances' deaths, and during one), the lockstep's operation of the same kind (`World.op_finaliser`),
and `test_typed_methods.py`; validated before it was committed by codex (review A65).

**One block an instance (2026-12-19; Question 94's A).** An instance such as the row's `Point` was three allocations, the
object, its cells and the order of its attributes; it is one (`docs/design.md`, "Instances"), so the storage of one whose
attributes the class keeps in it is got and given back by one call of the allocator each, and the first store of such an
attribute writes two bytes of order beside it. The methods row: 453.6M -> 408.6M instructions a repetition (the median of 24
states of the heap at the loop's start, by the hash seed; 405M to 416M but for one at 450M, where the allocator's page for
such blocks is full at the wrong moment and each birth takes its slow path; CPython 559M), calls 10.8M -> 8.5M (CPython
2.4M), taken branches 49.6M -> 43.4M. `strings` +0.3 and `dicts` +0.4 per cent, the others as before. Compiling a typed unit
(`rows`) takes 6.8 per cent more instructions and its code is 9 per cent larger, a boxed one (`pycodestyle`) 1.7 and 1.8;
the six targets run as many instructions as before (-0.4 to 0 per cent). On a quiet host (the median of seven interleaved
rounds, each the best of five; before Question 94, after B1 and C, after A; CPython; Nuitka 4.4.3), in ms:

| Row | Before | B1, C | A | CPython | Nuitka | A, least, of CPython's least |
| --- | --- | --- | --- | --- | --- | --- |
| `methods` | 76.7 | 67.0 | 56.7 | 63.4 | 113.5 | 0.89 |
| `fib` | 21.1 | 13.4 | 13.3 | 33.2 | 46.8 | 0.41 |
| `loop` | 15.7 | 14.6 | 11.0 | 158.1 | 119.8 | 0.07 |
| `strings` | 90.0 | 88.2 | 89.1 | 99.3 | 92.4 | 0.91 |
| `dicts` | 138.5 | 134.0 | 140.1 | 153.2 | 139.8 | 0.90 |
| `sort` | 62.1 | 62.0 | 58.7 | 89.0 | 84.2 | 0.66 |
| `json` | 35.2 | 34.3 | 35.2 | 27.7 | 30.0 | 1.25 |

`loop` and `sort` run the same instructions before and after A, so their change is not the step's work; where the code
landed is the likely cause, as for `dicts`, which moved by 4 per cent between two builds with the same dict code. A second
run with the commit just before A as a control put `methods` at 64.7 ms before A and 56.8 after it (the least of each). Held
by `C-9-18` (the order under stores, deletions, exposure and names from outside), the lockstep's run of stores and deletions
on one object (`op_attribute_run`, the header built with `BELLA_CHECK_CELLS`) and `test_review_2026_12_19_a67.py` (an object
on either side of the place limit, a slot declared again); its plan and draft validated by codex (review A67). On the way
two older defects came out: RL-1243 (a garbage class's cached lookup, met in the checking mode) and RL-1244 (the order
values die in). codex's review of the step (A68) found no difference of it, and the older class of RL-1245 to RL-1248 (walks
of an instance's dict).

**What a container has just taken, and a display run again (2026-12-20; Question 95's H and K).** `json` was the one row
over CPython's time. H: the release of a display's temporary or an append's value, right after the container took it, notes
no candidate for the collector (`docs/design.md`, the collector; `C-9-19`): 212.7M -> 177.3M instructions a repetition. K: a
display whose keys are distinct str constants copies the hashes and index slots its place kept from an earlier run
(`docs/design.md`, "A display of constant names"; `C-6-36`): 162.7M (CPython 197M). With them went D-48's end, the kind on
every dict's table (`C-6-35`), which no row's count shows: `dicts` 924.9M -> 925.4M, the others as before. On a quiet host
(the median of seven interleaved rounds, each the best of five; before H, with H, with all three; CPython; Nuitka 4.4.3), in
ms:

| Row | Before | H | All three | CPython | Nuitka | All three, least, of CPython's least |
| --- | --- | --- | --- | --- | --- | --- |
| `methods` | 53.3 | 53.8 | 54.4 | 61.5 | 110.3 | 0.89 |
| `fib` | 12.9 | 13.5 | 13.2 | 32.0 | 45.2 | 0.41 |
| `loop` | 10.5 | 13.4 | 13.5 | 156.0 | 115.7 | 0.08 |
| `strings` | 88.7 | 87.8 | 86.8 | 97.1 | 91.3 | 0.90 |
| `dicts` | 133.7 | 134.3 | 132.3 | 149.2 | 138.1 | 0.88 |
| `sort` | 57.0 | 57.1 | 56.6 | 87.4 | 82.8 | 0.65 |
| `json` | 34.5 | 26.8 | 25.4 | 28.2 | 28.7 | 0.89 |

Every row is within CPython's time here; phase 2's bar is judged on the full bench, not on this. `loop` runs the same
instructions in all three builds (130.7M), so its 3 ms are not the steps' work: where the code landed is the likely cause,
as when it went the other way with A.

**The full bench (2026-12-20, `c5cfa1c`; `tools/bench.py`, the best of five, the least of two runs on a quiet host, load
1.5; Nuitka 4.4.4 as the reference).** In ms, and of CPython's time; the fifth column is the boxed build's ratio at phase
1's close:

| Program | CPython | Compiled | Boxed | At phase 1's close | Nuitka |
| --- | --- | --- | --- | --- | --- |
| `fib` | 31.9 | 12.8 (0.40) | 91.8 (2.88) | 3.30 | 43.6 (1.37) |
| `loop` | 154.2 | 13.1 (0.09) | 194.3 (1.26) | 1.36 | 116.7 (0.76) |
| `methods` | 60.5 | 52.9 (0.87) | 188.9 (3.12) | 13.88 | 109.8 (1.81) |
| `strings` | 95.7 | 88.2 (0.92) | 126.5 (1.32) | 4.93 | 92.8 (0.97) |
| `dicts` | 149.4 | 134.3 (0.90) | 179.1 (1.20) | 3.43 | 136.9 (0.92) |
| `sort` | 85.9 | 56.9 (0.66) | 56.7 (0.66) | 2.51 | 81.0 (0.94) |
| `json` | 28.0 | 24.2 (0.86) | 24.7 (0.88) | 3.02 | 27.9 (1.00) |
| `nothing` | 16.6 | 17.9 (1.08) | 18.1 (1.09) | 1.28 | 36.0 (2.17) |
| `cli_easy_slugs` | 37.6 | 59.5 (1.58) | 59.9 (1.59) | 2.57 | 48.7 (1.29) |
| `cli_tricky_check` | 49.2 | 123.9 (2.52) | 121.7 (2.47) | 4.00 | 54.0 (1.10) |
| `data_easy_sales` | 38.4 | 74.8 (1.95) | 74.0 (1.93) | 3.67 | 50.0 (1.30) |
| `data_tricky_toml` | 57.2 | 107.1 (1.87) | 107.8 (1.88) | 3.08 | 57.9 (1.01) |
| `service_easy_tokens` | 41.2 | 75.6 (1.84) | 76.0 (1.85) | 2.89 | 49.9 (1.21) |
| `service_tricky_markdown` | 70.1 | 169.8 (2.42) | 170.9 (2.44) | 4.10 | 70.8 (1.01) |

The gate's clause (ii) is met in both runs: each work row typed within CPython's time, `fib` and `loop` within half of it.
So is clause (iii): each program built boxed is nearer to CPython's time than at phase 1's close. The gate itself is claimed
after a full check and the review of the last steps. The whole programs take 1.6 to 2.5 times CPython's time, and Nuitka 1.0
to 1.3 times: they are short, and by instructions the imports of the standard library's modules are 69 per cent of
`cli_tricky_check` (its own work 16), 59 of `cli_easy_slugs` (13) and 47 of `service_tricky_markdown` (41 the rendering),
all of it boxed code, which the typed path does not touch.

## 7. Loop regions: `strings` and `dicts` (C3, Question 87's 2 A; the author's B on Question 89, 2026-12-12)

```python
def strings() -> int:
    parts: list[str] = []
    for i in range(300_000):
        parts.append(str(i) + "-" + hex(i))
    return len("".join(parts))
```

Neither row's function gets a typed body (a list or dict display before the loop is not lowered), so the loop is typed by
itself: a **region**, the pass `loop-regions` (`pipeline/l3/lower.py`, `loop_regions`). A region is a `for v in range(...)` at
the top level of a function with no typed body (not inside a `try` or another statement, in a function with no cells),
whose body's statements the typed lowering lowers with every local but the loop's variable an object's. The emitter writes it
before the boxed loop it stands for; the boxed body is the emitter's as before:

```cpp
    frame.line = 3;
    // loop region of strings (phase 2): the loop at line 3 typed, the boxed loop below it when its guard does not hold
    {
        rt::Owned ctr_i_range = rt::load_global_cell(M, GLOBALS, 22, S_range);
        if (!rt::is_range_type(ctr_i_range.get())) {    // and a bound that is a variable not an immediate
            t1 = Ref::steal(ctr_i_range.release());
            goto boxed_5;                                // the boxed loop, after its load of range, with the value loaded
        }
        ctr_i_range.reset();
        const std::int64_t ctr_i_stop = 300000;
        for (std::int64_t ctr_i = 0;; ctr_i += 1, BELLA_LOOK()) {
            frame.line = 3;
            if (!(ctr_i < ctr_i_stop)) break;
            i = Ref::share(Obj::small(ctr_i));           // the frame's i, stored at each turn
            frame.line = 4;
            ...
            rt::Owned tv8 = rt::load_global_cell(M, GLOBALS, 20, S_str);
            rt::Owned tvb1 = rt::Owned::steal(Obj::small(ctr_i));
            rt::Owned tv10;
            if (rt::is_str_type(tv8.get())) {            // CALL_STR_1
                tv10 = rt::str_call_1(tvb1.get());
                tvb1.reset();
                tv8.reset();
            } else {                                     // the generic call
                tv10 = rt::invoke_moving(tv8.release(), {tvb1.release()}, 1, true);
            }
            ...                                          // + "-", hex(i) (CALL_BUILTIN_O), parts.append (CALL_LIST_APPEND)
        }
    }
    goto after_4;
    t1 = rt::load_global(M, GLOBALS, 22, S_range);
boxed_5:;
    ...                                                  // the boxed loop, exactly as phase 1 writes it
after_4:;
```

* **The guard** is the typed body's range loop's: the global `range` read once (the boxed loop takes the value it loaded),
  and each bound an immediate when the loop starts (an immediate is an exact int that fits; a bool, an int subclass or an
  int past 63 bits takes the boxed loop). The counter's certificates are the typed body's.
* **The locals are the frame's.** A region reads and stores the function's own variables; a load is checked (an
  `UnboundLocalError` at CPython's line) unless every path to the loop binds the local and the function deletes it nowhere.
  The loop's variable is stored at each turn, so it is CPython's after the loop, after an empty loop and after an exception.
  A signal is looked for at each turn, where the boxed loop looks.
* **CPython's specialised calls, made directly** inside regions (the author's B) and, since 2026-12-14, in typed bodies too
  (the author's B on Question 90; a specialised call is no gain that makes a body typed): `str(x)` of one argument
  (`CALL_STR_1`: when the value is the str type, `PyObject_Str`); a built-in's call (`CALL_BUILTIN_O`, `CALL_BUILTIN_FAST`:
  when the value is a built-in that is no unbound method descriptor, `call_builtin` with its own self); `o.append(x)`
  (`CALL_LIST_APPEND`: for an exact list, no method load and `list_append`, list's type being immutable). Each is the call the
  generic one ends in for that callable (`invoke_other`, `rt::str_call_1`, `rt::call_builtin_with`, `rt::list_append_call` in
  `runtime.hpp`, each with the generic path's MemoryError), and lets go of the moved arguments, the last first, then the
  callable, as the generic call does (`rt::Handed`); anything else, a subclass's own `append` or `str` replaced in the globals
  in the middle of the loop, takes the generic call at the same place.
* `o[k] = v` is lowered (the generic store, `rt::setitem`, in typed bodies and regions), and so is a constant CPython 3.15
  loads as one of its common constants (`LOAD_COMMON_CONSTANT`: a folded `-1`, `None`, `''`, `True`, `False`; the
  fold-constants pass had left `-1` a negation run at each pass, which kept `range(n, 0, -1)` from the typed path).

**Held by** `conformance/cases/C-3-109` and `C-3-110` (what may change between a region's turns; C-3-110's builtins replaced),
`pipeline/tests/test_loop_regions.py` (which loops are regions, the bounds' guard, an unbound local, `range` rebound inside a
region, a signal's handler raising at a region's turn, the specialised calls' guards), the compiled corpus and the six targets.
In typed bodies by `C-3-111` and `C-3-112` (`str` shadowed in the globals, and `str`, `hex` and `len` replaced in builtins,
before a call and from inside the body; a function a typed body enters directly and a method's body; a list subclass's own
`append`, one replaced in the loop, another object's; arguments that raise and that die at the call) and
`pipeline/tests/test_typed_calls.py`; the corpus's typed bodies and regions the same before and after (37 and 15).

**Measured** (callgrind, instructions a turn with the start subtracted, `bench/rows.py`): `strings` 3,187 -> 2,980 with the
region alone, 2,329 with the specialised calls, against CPython's 2,341 (Question 89's hand-patched forecast was 2,287);
`dicts` 4,222 -> 3,338 against CPython's 3,806. By time (2026-12-14, `20c92f8`, best of seven, CPython in the same minutes, the host's load about 2 to 4 of 16): `strings` 102.3 ms against 98.7 (1.04: at CPython's count of instructions, not yet at its time), `dicts` 148.1 against 149.5 (0.99).

## 8. Not yet

What C3 widened brings: other operations (`*`, `//`, `%` of objects), comparisons of objects, constants other than ints and
strs (a float, a bytes, a big int, a bool: a str constant is an atom since 2026-12-12, L3's `ObjConst`, the module's own object
the boxed body reads, so a constant's identity is CPython's `co_consts` entry's), floats,
while loops, loops nested in other statements, calls with keywords, and methods of classes other than the main module's. E1,
which moved with the slice, is done (RL-494: a traceback entry's line inside a statement of several lines is CPython's
instruction's, `pipeline/tests/test_traceback_lines.py`). C3's loop regions are section 7; the specialised calls are made in
regions (the author's B on Question 89) and in typed bodies (the author's B on Question 90).
