# Phase 2: the work list

2026-12-03. Phase 1 closed with review R51 and spec v0.79. Phase 2 is the typed fast path and ownership (design section 11):
static types from the annotations the strict checker accepts, exactness checked where values enter a typed function, Bella's
own flow analysis inside, unboxed `int`, `bool` and `float`, direct calls where a binding provably never changes (the author's
decisions of 2026-11-02, 2026-11-03 and 2026-11-30). This list holds everything decided for phase 2 so far, with a source, a
kind and rough effort, and a recommendation, decided with the author as the final round's list was (`docs/phase1-final-round.md`):

* **first**, **then**: the phase's order, numbered;
* **with X**: done in the step X, which touches the same code;
* **batch**: one batch of small exact steps between two large ones;
* **by use**: done when the evidence rule finds use (a count over the standard library, the venv and the thirty packages);
  until then it stays a stop by name;
* **later**: a named milestone after phase 2 (threads, async, C extensions).

The **decision** column is the author's. Every step keeps phase 1's rules: a case first, the model before the header, exact or
a stop by name, focused checks per step and the nightly full check.

## A. The phase's frame

| # | Item | Source | Kind, effort | Recommendation | Decision |
| --- | --- | --- | --- | --- | --- |
| A1 | Phase 2's gate. Design section 11 says each phase is closed by a measurement, and phase 2's is not written. Proposed: (i) phase 1's gates still hold (the corpus on its three legs, the six targets compiled, staging); (ii) a benchmark set, the Gate 0 report's eight rows and the six targets' runs, written as the dialect asks (annotated, checked strict), runs typed at no more than CPython's time on each row, and boxed no slower than at phase 1's close; (iii) every typed pass has its `PassSpec` with evidence, and each pass that removes a check emits a certificate the validator decides | design section 11; Gate 0 report section 5 | words, the author's | first: the gate's words, with the ratio the author picks | B (2026-12-03): typed rows within CPython's time, the integer rows within half; start-up, targets and boxed builds no slower than at phase 1's close; Nuitka timed beside each row as a reference, not a bar. Words in design section 11 |
| A2 | The order of this list | this list | the author's | as numbered below | A (2026-12-03): as numbered, with A3 second (the gate's baseline before anything changes boxed costs) |
| A3 | The benchmark set (`bench/`): the Gate 0 report's seven work rows written as the dialect asks, a program that does nothing and the six targets, with a runner that times CPython, the compiled program (boxed now, typed when it exists) and Nuitka beside them as a reference; the boxed baseline at phase 1's close (`f6e4e8a`) committed; the four library rows (strings, dicts, sorting, `json.dumps`) profiled, and what the profile finds put on this list as new items | A1's B; A2's A | tooling, a day | 2 | done 2026-12-03: `bench/rows.py`, `bench/nothing.py`, `tools/bench.py` (`make bench`), `bench/baseline-phase1.json`; the profile gave D5 and D6 |

## B. Decided, early

| # | Item | Source | Kind, effort | Recommendation | Decision |
| --- | --- | --- | --- | --- | --- |
| B1 | `_decimal` ported over libmpdec (BSD-2-Clause, in the pinned tree): the C module's arithmetic, contexts, signals and messages, so `decimal` is CPython's C module, not `_pydecimal`; ends D-20's decimal clauses and the 4,300-digit limit on decimal's conversions (RL-1137) | R51, the author's C (2026-12-03) | surface, several days | 1: first (decided "early") | done 2026-12-03 (f10d44b; words v0.80; CPython's test_decimal run, C-7-106) |
| B2 | The glue pass for module globals: an L2-to-L2 pass after `resolve-names` that gives every global the closed world sees a field in one application object, the module dict a view over the fields (the model first); with `docs/l2.md` decision 6's per-site cache for global reads, never built (D1's (d)); D-36 ends with it (RL-1123) | the author's P-3 (2026-11-02); final round C3 | pass and model, about a week | 3 | A2; detailed 2026-12-04 (the author's 1A, 2A, 3A, 4A, 5A; DECISIONS): cells in the real dict, a block per namespace, functions hold the namespace (D-36 looked at again), module attribute sites keep the cell, decision 6's per-site cache not built. Points 1, 2, 4 and 5 built 2026-12-04 (DECISIONS); point 3 dropped (the author's A: its premise refuted by the exit's trace; D-36 narrowed). Done |

## C. The typed path

| # | Item | Source | Kind, effort | Recommendation | Decision |
| --- | --- | --- | --- | --- | --- |
| C1 | The oracle's types in L2 (`Fact.TYPES`, the marked gap of Gate 0's task 4): the strict checker's type of every L2 expression, carried and checked by `wf2` | TODO "After Gate 0"; `docs/l2.md` | pass, days | 5 | A2 |
| C2 | L3 and L4: their grammars, well-formedness predicates, `PassSpec`s and an evaluator for each, as L1 and L2 have (design section 9: they come with the typed path) | design sections 9 and 11 | levels, a week | 6 | A2 |
| C3 | Typed bodies: where a function's annotations are checked, a typed body runs for exact values and the boxed body takes the rest (`int` admits `bool` and subclasses); unboxed `int` with range analysis and its certificates, `bool`, `float`; no veneer, the generated code shows the operation | the author, 2026-11-03 | the phase's core, weeks | 7, measured on A1's set at its end | A2 |
| C4 | Direct C++ calls where annotations make a call certain (a binding that provably never changes), and a method call without a bound method object (Gate 0: method calls that each make an object take 14.3 times CPython's time) | the author, 2026-11-30; Gate 0 section 5 | pass, days | 8 | A2 |
| C5 | A pass for the common try-and-except idioms (a C++ throw costs about ten times a CPython raise) | TODO "After Gate 0" | pass, days | 9 | A2 |
| C6 | Ownership: reference-count traffic removed where a value's lifetime is proved, with certificates | design section 11 ("the typed fast path and ownership") | pass, a week or more | 10 | A2 |

## D. Costs (the final round's P2 rows)

| # | Item | Source | Kind, effort | Recommendation | Decision |
| --- | --- | --- | --- | --- | --- |
| D1 | The names each compiled module interns at its start whether or not it runs (most of 9.6M of a start's 77M instructions), and `N()` at 48 places given a `const char*` A3's profile found the second half on the hot path: `sequence_slot_of` interns its `const char*` name at each call, 907,000 calls and 5 per cent of the dicts row | final round A4, A5 (RL-1087) | cost, a day | with B2 (a module's names become its fields) | A2. Done 2026-12-04 with B2 (DECISIONS): names made by a module's first run, the start 7 per cent less |
| D2 | `unicodedata` at 27 times CPython's time, str's character properties in two copies, helpers typed again in two preludes | final round B11 (RL-436, RL-438, RL-439) | cost, a day or two | batch (4) | A2. Done 2026-12-05 (DECISIONS); the grapheme iterator's native state left open with RL-436 |
| D3 | A str keeps an ASCII text twice (`Str::index()` copies `text` into `units`): the deep `repr` rows take 2.5 to 4 times CPython's time | TODO (found with A1, 2026-12-01) | cost, a day | batch (4) | A2. Done 2026-12-05 (DECISIONS) |
| D4 | `ops.cpp` at GCC's limit of a unit's growth by inlining; `isinstance` against an ABC four times CPython's, a plain class eight, `ABCMeta`'s classes nine | final round C1, C2 | cost | with C3 and C4 (the typed path calls past them) | A2 |
| D5 | The linker keeps the first unit's copy of each inline function: the runtime is an archive linked after the program's units, so its out-of-line calls (`std::string`'s move and `size()`, `Str::index()`) run the copy of whichever unit came first, often a standard-library unit's built at `-O0`. Linked with the runtime's members first, by hand on the benchmark binary: strings 27 per cent less time, dicts 22, `json.dumps` 29, method calls 4, `fib` 2; sorting 8.5 per cent more, which the step explains before it lands | A3's profile (2026-12-03) | cost, a day | before B2 (3), so that B2's and D1's effects are measured on the link as it stays | A (2026-12-04): next, before B2. Done 2026-12-04 (DECISIONS) |
| D6 | `list.sort` has CPython's check of the keys' types, but sends its int, float and latin-1 kinds to the general comparison, since they answer the same (`runtime/src/sort.cpp`'s opening): CPython compares those with `unsafe_long_compare`, `unsafe_float_compare` and `unsafe_latin_compare` directly. The sort row spends 30 per cent of its instructions in `compare` and `by_kind`; the direct compares are exact and give the same pairs in the same order | A3's profile (2026-12-03) | cost, exact, a day | batch (4) | A (2026-12-04): in the batch. Done 2026-12-05 (DECISIONS) |
| D7 | A list or set comprehension adds each item by `res.append(item)` (`res.add`), an attribute lookup and a bound method per element (`pipeline/l1/frontend.py`, `comprehension`), where CPython's `LIST_APPEND` and `SET_ADD` call the C; a dict comprehension already has its intrinsic, `map_add`. `res` is the comprehension's own new list or set, so nothing can see the lookup, and an intrinsic is exact. In the sort row, 303,075 attribute lookups and about 6 per cent of the instructions | D5's profile (2026-12-04) | cost, exact, half a day | batch (4) | A (2026-12-04): in the batch. Done 2026-12-05 (DECISIONS) |
| D8 | An intrinsic L2 calls by name (`rt::runtime_call`: a slice, and the others the front end names) is found again at each call: the name's chain of comparisons, then `builtin()`, which interns the name and searches the tables, about 600 instructions, before the call. A slice (`x[1:]`) is then made by calling the `slice` type, through `type_call` and `object_init` (D9): 3,960 instructions, where CPython's `BUILD_SLICE` and `BINARY_SLICE` call `PySlice_New`. Measured (200,000 calls): `x[1:]` 0.188 s, CPython 0.015; `zip(a, b)` pays two lookups by name | D2's profile (2026-12-05) | cost, exact (an intrinsic found once per site; a slice made directly, `slice` being neither subclassable nor replaceable), half a day | batch (4) | A (2026-12-06): in the batch; an intrinsic found once per site, a slice made directly. Done 2026-12-06 (DECISIONS) |
| D9 | `object_init`, which every call of a C type keeping object's `__init__` runs with the call's arguments (`int`, `float`, `slice`, `enumerate`, `zip`, `map`, `filter` and the other prelude types), asks CPython's names table about each class of the MRO at each call (`allocator_is_objects`, CPython's `type->tp_new == object_new`): 1,580 of `int(s)`'s 3,730 instructions, 1,340 of `float(s)`'s. A C type's answer never changes, so a memo per class, as D3's `cpython_find` item has, is exact. Measured (200,000 calls): `int(s)` 0.134 s, CPython 0.018; `float(s)` 0.168, CPython 0.020 | D2's profile (2026-12-05) | cost, exact, half a day | batch (4), first: the widest of the four | A (2026-12-06): in the batch; a memo per class. Done 2026-12-06 (DECISIONS) |
| D10 | A prelude function, written `def f(*args, **kwds)` because CPython's is C, is bound as a Python function is: a new tuple and dict at each call (`bind`, 706 instructions a call, the empty dict 214). Every prelude function and type of that shape pays it (most of the C modules' functions; `enumerate`, `zip`, `map` and their kin) | D2's profile (2026-12-05) | cost; a design question (a shared empty mapping for `**kwds` when no keyword is given, after an audit that no prelude writes its own; or C's calling conventions for preludes) | measure its share of A3's rows first, then decide | A (2026-12-06): one shared empty mapping for a prelude's `**kwds` when no keyword is given, after an audit that no prelude writes or keeps its own, with a test that holds it. Done 2026-12-06 (DECISIONS) |
| D11 | `re`: a match of a one-character string takes 30 times CPython's time (9.2 s against 0.30 for 1,114,112 matches), `_sre.unicode_tolower` 8 times; not profiled yet | D2's sweep (2026-12-05) | cost, unknown until profiled | profile, then a row of its own | Profile (2026-12-06), then a row of its own |
| D12 | A list, set or dict comprehension is a hidden function made and called at each evaluation (the front end's `_comprehension`; its frame is hidden, so what a program sees is PEP 709's, but the function object is made each time): `make_function` about 1,000 instructions and `bind` 135 an evaluation. `zip(a, b)` is 27,000 instructions (200,000 calls: 1.08 s, CPython 0.039), of which its prelude `__new__`'s two comprehensions are 2,000 to make | the profile of `zip` and `enumerate` (2026-12-05) | cost; a change of L1's lowering (inlined in the enclosing body, as CPython 3.12 does) and of resolve-names' recorded difference (DECISIONS: "L1 differs on purpose"), days | measure on A3's rows first, then decide | C, then B (2026-12-06): its share of A3's rows measured, then the body called directly with no function object. C measured 2026-12-06 (DECISIONS): under 0.01 per cent of each row |

## E. The lowering's positions and orders

| # | Item | Source | Kind, effort | Recommendation | Decision |
| --- | --- | --- | --- | --- | --- |
| E1 | A traceback entry's line inside a statement of several lines (17 of about 140 constructs): expression positions through L1 and L2 | final round B1 | older, one to two days | with C2 (the new levels carry positions from the start) | A2 |
| E2 | A comprehension's helper stays a variable of its frame until the frame ends; where a `match` statement's temporaries go (8 of 14 shapes) | final round C10, C12 | older, low | with C2 | A2 |

## F. Exact steps decided for phase 2

| # | Item | Source | Kind, effort | Recommendation | Decision |
| --- | --- | --- | --- | --- | --- |
| F1 | Integer conversions through `__index__` (RL-466 to RL-469), with a sweep of the class | final round B3 | exotic, a day | batch (4) | A2 |
| F2 | `io` over a raw stream of the program's own (RL-474, RL-475, RL-478) | final round B4 | exotic, half a day | batch (4) | A2 |
| F3 | Suggestions: `import jsn` (RL-493), a ModuleNotFoundError whose `name` is no str (RL-495) | final round B9 | older, half a day | batch (4) | A2 |
| F4 | `PYTHONWARNINGS`, `PYTHONDEVMODE`, `PYTHONWARNDEFAULTENCODING` honoured; `PYTHONOPTIMIZE` with D-09 | final round C7 (RL-483, RL-527) | surface, a day | batch (4) | A2 |
| F5 | A staged text that makes CPython's compiler warn stops by name | final round C8 | surface, half a day | batch (4) | A2 |
| F6 | The stops on \[P1\] features R51's reviewers met (RL-1147: about 25, from binascii's uu and base85 to a metaclass with `__del__`) | R51, the author's B | surface, each small | by use; the rest stay stops | A2 |
| F7 | `bella.toml`'s `[runtime]` and `[staging]` tables, read by nothing | D1's check (e) | docs, an hour | batch (4): read them or remove them | C (2026-12-06): both tables removed; the spec's section 8 sentence that names `[staging]` redrafted for the author. Tables removed 2026-12-06; the spec's words wait for the author |

## G. Tooling and the register

| # | Item | Source | Kind, effort | Recommendation | Decision |
| --- | --- | --- | --- | --- | --- |
| G1 | `bella-lint` as a variant of ruff (the deviations' lint rules; ruff has no plugin API: a pinned fork or configured rules first) | final round D3, the author 2026-12-01 | tooling, days | after C3 (its type rules read the same checker) | A2 |
| G2 | Deviations due for a look in phase 2: D-08 (exception message text free), D-20 (B1 ends its decimal clauses), D-23 (after `del obj.__dict__`), D-25 (where an exact build looks for signals), D-36 (B2 ends it) | `docs/deviations.toml` (`expires`) | words | each with its step; D-08 and D-25 at the phase's end, with evidence | A2 |

## Later (named milestones, not phase 2)

Threads beyond the main one (phase 4, the GIL-free runtime; segmented stacks were done for it), coroutines and `asyncio`, C
extensions (phase 3), `marshal` and `zipimport`'s code objects, the \[P2+\] rows of spec sections 3, 4 and 7 (final round E3).
