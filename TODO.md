# TODO — Gate 0, first increment

The next gate is the one the reviewer set in round two and refined in round three: executable
artefacts, not prose. Each task below says what exists today, what is left, and what "done"
means. Order matters: 1 constrains everything after it; 4 is where the next review happens.

## 1. ~~Compute the real phase-1 dependency closure on CPython 3.15.2~~ Done 2026-11-01

* `make closure` exits 0 on 3.15.2 with `authoritative: true`: 175 modules (112 compiled, 37
  mapped, 19 core, 7 shims; after the closure reviews, review log RL-52 to RL-70). `closure.lock.json` is committed, and CI requires it to be what the
  pinned image computes. Every adaptation in the manifest has its note in spec section 7 (v0.6).
  Decisions: `docs/DECISIONS.md`; mechanism: design section 10.4.
* Runtime work this leaves for the phase-1 runtime: the 16 `first-use` bindings (PEP 810), the
  functions listed under `unsupported_functions` in the lock (each exists as an ordinary object,
  since `shutil` sets `supports_root_dir` on two of them at import, and raises the
  milestone-naming error when called), the `annotationlib` shim (review log D-5: it serves the
  annotation formats through the compiler-generated `__annotate__`), and the codec search over
  the ten phase-1 codecs.

## 2. Grow the conformance corpus on 3.15.2

* Today (2026-11-01): 57 cases (53 \[P1\], 4 \[P2+\]) and 2 excluded-construct cases, recorded
  on 3.15.2; `make verify` reproduces 58 expectations. Every \[P1\] row of spec sections 3 and
  7 has at least one case. The harness checks \[P2+\] cases (the runner must refuse them with
  `[P2+]`) and deviation cases (D-20, simulated on CPython), and `make lint` type-checks the
  corpus as dialect programs. Added in this increment: PEP 810 lazy imports (C-8-05..07,
  X-4-02), PEP 798 (C-3-14, \[P2+\]), `frozendict` and `sentinel` (C-6-05, C-6-06), D-14 seeding
  (C-6-07), generators, `except*`, `match` (C-3-15..17), chained rich comparisons (C-2-02), dict
  mutation (C-6-08: only a size change raises; otherwise iteration follows CPython's entry
  table), `__class__` and `__getattribute__` (C-3-18, C-3-19, \[P2+\]), D-20 (C-7-03), the
  archive formats (C-7-04, \[P2+\]), and one or two cases per stdlib row (C-7-05..14).
* To do: a row is not a sentence. Cases for the normative sentences each row still leaves open,
  starting with section 6 (`str`, `bytes`, `float` formatting and parsing, `complex`, `range`,
  `list`/`tuple` operations, `set` order beyond C-6-03), the data model (numeric protocol with
  `NotImplemented` and reflected operands, `__format__`, `__index__`), exception chaining
  (`__cause__`, `__context__`, `__suppress_context__`), `with`, closures and `nonlocal`,
  `__init_subclass__`, `__set_name__`, `super()`, t-strings (PEP 750). Then port the first 100
  functions from CPython's `test_descr`, `test_int`, `test_dict`, `test_generators` as clauses
  (PSF-licensed; test-only, never shipped).
* Done when: every [P1] clause in the spec has at least one case, and `make verify` passes on
  the pin.

## 3. Finish the reference object model and write the real header from it

* Today: `refmodel/objects.py` models promoted fields, dict exposure/replacement/sharing with
  insertion order, descriptors by Python's rules incl. descriptor-class mutation, `__getattr__`,
  class versions from one global counter with subclass propagation (review log D-1),
  runtime-created classes that die (the oracle's `recreate_class`), inline caches keyed by
  version with validity predicates, and checks
  every cached read against the generic path; `refmodel.selftest` and the Hypothesis state
  machine agree with CPython on tens of thousands of random operations.
* To do, in the model first (with a conformance case each): `__setattr__`/`__delattr__`/
  `__getattribute__` overrides; `__class__` assignment; dict-mode (runtime-created) classes
  with shapes; setattr caching; `MAY_RECEIVE_COMPUTED_WRITES` as a class fact and the
  `__getattr__` shortcut it licenses; weak references; object lifetimes, so that `found` is
  really borrowed (review log RL-20); oracle operations for the other 2026-11-01 scenarios
  (RL-22: a raising `__get__`, a memoising `__getattr__`). Before the header, make
  lifetimes explicit (review log D-2, RL-20, RL-49): release points in the L2 grammar
  (`docs/l2.md` v1), checked by `eval2` against CPython's finaliser traces, and lifetimes in
  the model. `eval1` keeps no finaliser traces (author, 2026-11-02: L1 says nothing about when
  an object dies, so `eval2` is the first level exact about lifetimes).
  * Done 2026-11-02: lifetimes in the model (`refmodel/objects.py`): counted objects and dicts,
    CPython's release orders (slots most-derived first, then instance attributes in the class's
    shared-keys order, a failed `del` included; split and ordinary dicts), class mutations that
    version before they release, `CacheEntry.found` borrowed and checked (RL-20). Case C-9-08;
    the oracle compares death logs after every operation (`drop`, tagged values, dying
    descriptors), in the self-test and the Hypothesis machine.
  * Done 2026-11-02: `runtime/include/bella/object.hpp`, written from the model, single-threaded
    (16-byte header, plain counts, classes disposed but not freed, standard containers for
    storage). `make object-test` (in `make check` and CI, also under ASan and UBSan) runs the
    model's random programs on the model, on CPython and on the header through a `ctypes`
    binding (`runtime/tests/object_binding.cpp`), comparing every outcome, death and attribute
    after every operation; the header's checking mode compares every cached read with the
    generic lookup. The first half of the done-when below holds; the second waits for the
    emitter (C-3-01..12 under the compiled runner).
  Then write `runtime/include/bella/object.hpp`
  from the model (start from `docs/drafts/object.hpp.draft` and the two findings in
  `docs/DECISIONS.md`), single-threaded first: plain counters, no atomics, no collector.
* Done when: the C++ object model passes the same stateful test through a thin Python
  binding, and C-3-01..12 pass under the compiled runner.

## 4. One complete compilation path on the target programs

* Scope (review log D-2, decided 2026-11-01; revised the same day by D-7 and D-10, below): phase
  1 was first cut as 1a (core language and the data-structure modules the target programs
  need), 1b (`enum`, `dataclasses`, `typing`) and 1c (I/O, `re`, `json`, `logging`, `unittest`
  and the rest), each closed by a gate on its slice of the manifest (design section 11). D-7
  removed 1b: phase 1 is the easy three, staged 1a.1 to 1a.3, and 1c is the rest of the manifest
  (`targets/closure-summary.json` lists it). This task is 1a's first path. The toy emitter
  refuses, rather than invents, what it cannot represent.
* Today: `make slice` runs `pipeline/examples/*.py` through parse → L1 → `eval1` and through
  the toy C++ emitter; 5 integer programs (Mandelbrot among them, `docs/measurements.md`) agree
  with CPython, `fact_big.py` since the big ints. The target programs are chosen
  (author, 2026-11-01) and recorded: six under `targets/`, an easy and a tricky one per shape
  (`docs/targets.md` has the comparison and the recommendation), their libraries vendored at
  pinned commits, recorded on 3.15.2 and identical under two hash seeds and under the phase-1
  omissions (`make targets-check`, in CI). On 3.15.2 they stay inside the manifest except for
  pycodestyle (`optparse`, `configparser`).
* To do: take the easy three in the order `docs/targets.md` gives — `cli_easy_slugs`,
  `service_easy_tokens`, `data_easy_sales` — and grow the slice until the first runs end to
  end: BigInt in `int.hpp` on a copy of SEL's `bn` (decided 2026-11-02), `str`, `list`,
  `dict`, exceptions as C++ exceptions, functions as objects, classes with promoted fields
  (argparse's `Namespace` is the first computed-write object), the `re` parser/compiler
  compiled and `_sre` ported, `unicodedata` with tables generated from the UCD (case C-7-15),
  the copy protocol (case C-3-20), `float` with CPython's `repr` (digits from libstdc++'s
  `<charconv>`, `make float-diff`; decided 2026-11-02), the L2 grammar (`docs/l2.md` v1). Write `bella-lint` as an `ast`
  walker over `docs/deviations.toml` and the tier table (`tools/score_candidate.py` is its
  seed).
* Decided 2026-11-01: each increment is the closure of its target programs, and phase 1 is the
  easy three, one stage each with its own gate (review log D-7, D-10): 1a.1 `cli_easy_slugs`
  (111 manifest modules, 52,106 compiled source lines), 1a.2 `service_easy_tokens` (+24,
  7,356), 1a.3 `data_easy_sales` (+14, 11,757); 1c is the other 31. `cli_easy_slugs` already
  reaches `enum` (`re`'s flags), and `service_easy_tokens` `typing` (itsdangerous), so task 5's
  staging prototype comes before the first path is done. `make targets-closure` computes the
  stages from `targets.toml` (`targets/closure-summary.json`, checked in CI). The tricky three
  follow phase 1; their recordings stay oracles.
* **1c's gate (the author, Question 32, 2026-11-24: B; DECISIONS). Reached 2026-11-29 (`e77c152`).** The sweep of the manifest's modules (one program a
  module: each public name's type, module and callability) agrees but where a deviation, an exclusion or \[P2+\] decides
  otherwise; every \[P1\] row 1c's modules belong to has a case passing compiled; the compiled corpus passes; the six targets
  agree; a full run before the claim. On the day: 21 of 1c's 28 modules agree, `secrets` differs by D-20. To do:
  * ~~the `asyncio` and `socket` shims~~ (2026-11-29, with `subprocess`'s): `tools/shim_names.py` writes each from the pin
    (`make verify` checks them): the import succeeds, a name CPython's module has stops by name with the spec's row, any other
    is an AttributeError as CPython's; `unittest.async_case` imports, and an `IsolatedAsyncioTestCase` run stops at
    `asyncio.Runner` (`pipeline/tests/test_shims.py`);
  * ~~`marshal` and `zipimport` (Questions 33 and 34)~~: \[P2+\] since 2026-11-28 (Question 61: A), decided for the sweep;
  * ~~the names of `sys` that no exclusion or \[P2+\] covers~~: Question 76 answered A (2026-11-29): 14 implemented (C-7-93 to
    C-7-95); the other 20 named by E-01, E-03, E-05 and \[P2+\] (spec v0.69), each stopping with its entry's words;
  * ~~cases for t-strings, `secrets`, `uuid`, `unittest`'s runner and loader, `logging`'s handlers and formatters~~: C-3-91,
    C-7-96 to C-7-99 (2026-11-29), each passing on eval1, eval2 and compiled;
  * ~~the sweep as a test~~ (`pipeline/tests/test_manifest_sweep.py`, 2026-11-29): 122 public modules of the lock, all agreeing
    but where a decision says otherwise (D-20's names, site's names, the shims' rows, the names entries exclude); with the
    private modules of CPython's start, 134 rows; `genericpath` imported before `os` imports `os` first (RL-1109, Question 77: C;
    C-8-26);
  * ~~a full run before the claim~~ (2026-11-29, `make check` at JOBS=8 on `e77c152`): every step green: pytest 1701, verify
    496 of 496, the compiled corpus 254 of its 254 (the 255th, C-7-04, is \[P2+\]), eval2 210, the six targets on every leg.
    eval1's C-8-20 timed out under the run's load and the step passed when run on its own (191 of 191); the case takes 37 s
    of the harness's 120 under eval1 alone, so a loaded run can lose it again (Later).
* Measured 2026-11-02 (review log D-10; `docs/measurements.md`, `tools/scope.py`,
  `targets/scope/*.json`): `cli_easy_slugs`'s closure is 73 modules, 3,607 code objects and
  35,360 lines. Its recorded run executes 253 code objects (7 %) and 6,816 lines (19 %); with
  `--help`, a bad argument and other options, 403 and 8,650 (11 %, 24 %). The other two easy
  targets execute 6 % and 5 % of their code objects. Of the 379 executed units, 193 lower to L1
  today. The census of what L1 lacks, by executed units: classes 116, imports 68, parameter
  kinds 33, zero-argument `super()` 15, generator expressions 9, several targets 9, set
  displays 9, bytes 7, lambdas 6. The whole closure adds `match`, starred targets, dict
  unpacking, 94 generator functions and 40 `async def`. Found on the way: `_collections_abc`
  runs `async def` and `sys._getframe()` at import, and the frontend silently drops
  annotations and PEP 695 type parameters.
* Decided 2026-11-02 (P-1, P-2; spec v0.11 section 7):
  * P-1: the whole closure is compiled. A statement the pipeline cannot lower compiles to a
    refusal that names the construct and line (exit 70, `bella: refused:`). The build writes the
    inventory of refused statements, and the gate requires the target to reach none of them.
  * P-2: `_collections_abc` is a shim that takes its four probed types from `_types` (C-7-18).
* Recorded with P-1, for step B: the refusal node keeps the names its statement binds, so
  scoping is unchanged. Desugaring passes leave what they cannot lower in place, so that
  `to-l1` can refuse it, instead of failing the module. An `async def` is defined, not refused;
  running a coroutine is \[P2+\].
* The plan, in the order the census gives. Constructs come in as desugaring passes over the
  AST onto a small L1 core (author, 2026-11-02). Each pass has a `PassSpec` and is tested
  against CPython on observable behaviour, not on bytecode identity. The core grows only where
  a function or runtime object needs it, and `eval1` lends CPython's objects to the oracle only;
  the C++ runtime is Bella's own. Each step starts with conformance cases recorded on the pin.
  * A1 and A2, done 2026-11-02 (C-3-25, C-3-26, `pipeline/tests/test_l1_functions.py`; the
    cases also need A3 and A4 to run under `eval1`):
    * The core gains parameter kinds, the general call (`*` and `**` in place), lambdas, and
      `__annotate__` made with the function (PEP 649, in CPython's key order, lazy, PEP 563
      strings ready). Docstrings are cleaned as `_PyCompile_CleanDoc` cleans them.
    * `eval1` makes real function objects and binds arguments as `initialize_locals` does, with
      CPython's messages. `**` merges as 3.15.2's `_PyDict_MergeUniq`, read from its source.
    * Decorators stay a pass, and the definition applies them before its single store.
    * Desugarings call intrinsics, which a program binding `type`, `iter` or `format` cannot
      change (until now, a parameter named `type` broke `with`).
    * The oracle in `both()` no longer inherits the test module's `from __future__ import
      annotations`.
    * PEP 695 type parameters are refused, not dropped. `pipeline/l1/run.py` runs a program
      under `eval1`, and serves as the harness's runner.
  * A3 classes, done 2026-11-02 (C-3-27, `pipeline/tests/test_l1_classes.py`):
    * A class statement is lowered as CPython's compiler lowers it, to a single store of
      `build_class(<body>, name, *bases, **keywords)` with the decorators applied.
      `runtime/prelude/build_class.py` is CPython 3.15.2's `__build_class__` in Python, read
      from the pinned source. It covers metaclass resolution and conflict, `__prepare__` and its
      mapping check, `__mro_entries__` and `__orig_bases__`, and the `__class__`-cell checks.
      The prelude is compiled like any module; `eval1` runs it.
    * The core gains one node, the class-body function. Its names go through the namespace
      mapping, and its body is invisible to nested scopes except through the `__class__` cell.
    * Two passes do the rest:
      * `desugar-class-body` records qualnames and makes the implicit stores explicit:
        `__module__`, `__qualname__`, `__firstlineno__`, `__doc__`, `__static_attributes__`,
        and `__classdictcell__`, which 3.15 stores for any body with a `def`. It also makes
        zero-argument `super()` an explicit intrinsic call.
      * `desugar-private-names` mangles as `_Py_Mangle` does.
    * `eval1` makes its calls through a function whose globals are the program module's, so
      that `type.__new__`'s `__module__` comes from the program. Frame-walking calls
      (`sys._getframe`, `sys._getframemodulename`) are for step B.
    * `wf1` now binds names that nested scopes declare `global`.
    * Bytes, complex and Ellipsis constants are lowered.
    * Executed units of `cli_easy_slugs` that lower to L1: 300 of 375, up from 193 of 379.
    * Known edges, each a RuntimeError or AttributeError where CPython raises another kind:
      `super()` whose first argument was deleted, and `super` called through another name.
  * A4 imports, done 2026-11-02 (`pipeline/tests/test_l1_imports.py`; C-8-01 and C-8-04 to
    C-8-07 pass under `eval1`):
    * `desugar-imports` lowers every form as 3.15.2's codegen compiles it: `import_name`,
      `import_from` and `import_star` intrinsics with ordinary stores, and a fromlist that stays
      unmangled. Each import gets the mode codegen gives it: lazy, eager (in a function or class,
      in `try`/`except`/`finally`, or for `import *`), or default, which `__lazy_modules__`
      can make lazy at runtime. `lazy` outside module scope and `import *` in a function are
      SyntaxErrors. `__future__` features are read from the original tree, with CPython's
      placement rule.
    * `eval1` calls `__import__` and `__lazy_import__` as `_PyEval_LazyImportName` does; the
      latter from a frame whose globals are its locals, as it requires. `IMPORT_FROM` and
      `import *` run as CPython's own code, on the object handed over, and loads resolve lazy
      objects.
    * `pipeline/l1/modules.py` lets CPython's import machinery decide, with a meta-path finder
      that hands `eval1` the modules to execute: the program's own modules, and in closure
      mode the lock's compiled modules and shims, all lowered first (P-1).
    * `pipeline/l1/run.py` sets up `__main__`, `sys.argv` and `sys.path[0]` as `python
      program.py` does.
    * No code of the frontend or `eval1` imports while a program runs, so a program's
      `__import__` hook sees only the program's imports. One did: the hook recursed into
      `eval1`'s own late import.
    * `make eval1-corpus` (in `make check` and CI) runs the corpus under `eval1`: 43 of 73
      cases pass, and none of `conformance/eval1-baseline.txt` may regress. `wf1` accepts
      what a star import may bind until the compiler knows modules' exports statically.
    * In closure mode, 25 of `cli_easy_slugs`'s 72 closure modules lower whole. The rest wait
      on A5 (generator expressions, several targets, `yield`, sets, comprehensions, starred
      forms) and A6 (a `type` alias). `match`, and an `async def` in `_collections_abc`'s class
      bodies, wait on step B's refusals.
  * A5 the remaining forms, done 2026-11-02 (C-3-28, C-3-29, `pipeline/tests/test_l1_forms.py`):
    * Passes: several targets, stored left to right, with the temporary deleted afterwards.
      Every comprehension kind (list, set, dict with the key before the value, generator
      expressions as generators named `<genexpr>`), walrus targets binding in the containing
      scope (PEP 572; they were rejected before), and comprehensions in lambdas inlined into
      the lambda.
    * Core:
      * Starred targets, with CPython's unpacking, which reads an iterator only one item past
        what it needs (`eval1` used to read all of it).
      * Starred, set and dict-unpacking displays, built as codegen builds them (items first
        unless starred or more than 30; dicts in sub-dicts of 15 pairs).
      * Bytes, complex and Ellipsis constants; `yield` and `yield from`.
      * Function kinds: generator, coroutine, async generator.
    * Generators in `eval1`: the body runs on host generators, so the objects are real
      generators. A `StopIteration` is carried through the inner frames, so that PEP 479 acts
      only at the generator's boundary, as in CPython.
    * `async def` defines its function; the coroutine it makes refuses when run (P-1).
    * Refusals are uncatchable (`L.Refused`): no except clause catches them and no finally
      runs. That covers `eval1`'s own runtime gaps, which raised a catchable
      `NotImplementedError` before, and modules that do not lower.
    * `try` runs `finally` outside any handler for `return`, `break` and `continue`, and clears
      an except clause's name as codegen does. Except clauses match by the MRO.
    * `raise` evaluates the exception and its cause before instantiating either.
    * `make eval1-corpus`: 53 of 75. Of `cli_easy_slugs`'s 72 closure modules, 67 lower. Left:
      `match` (`dataclasses`, `traceback`, the `annotationlib` shim) and PEP 695 (`typing`,
      `_colorize`).
    * Found: the stdlib binds module globals by computed name from other modules (`re`'s flags,
      through `enum.global_enum`). The spec's compile-time NameError would refuse `re`. Decided
      as P-3 (spec v0.12 section 8): library modules look such names up at runtime
      (`strict=False`), and the program's own modules keep the compile-time error.
  * A5b `match`, done 2026-11-02 (C-3-17, `pipeline/tests/test_l1_match.py`):
    * `desugar-match` lowers `match` as 3.15.2's codegen does, onto ordinary checks and
      `runtime/prelude/match.py` (`MATCH_SEQUENCE`, `MATCH_MAPPING`, `MATCH_KEYS`,
      `MATCH_CLASS` in Python). Captures are stored in codegen's order before the guard; an
      or-pattern commits to its first alternative; sequence items are unpacked, or taken by
      subscript with `len()` at each access when the star is a wildcard. The order of
      effects is tested against CPython, and so are codegen's compile-time pattern errors.
    * t-strings (PEP 750) lower to `Template` and `Interpolation`; `annotationlib` builds one
      at import.
    * Found: `eval1` passed an empty keyword dict to every call. A C type that refuses
      keywords (`Template`) tells the two apart; now a call with no keyword items passes none,
      as `CALL` does.
    * The closure: 70 of 72 modules lower; PEP 695 is left (`typing`, `_colorize`).
  * A6, done 2026-11-02 (`pipeline/tests/test_l1_annotations.py`; C-3-25, C-3-27 and C-3-28 now
    pass under `eval1`):
    * `desugar-annotations` lowers module and class annotations as 3.15.2 compiles them (PEP
      649).
      * A module's `__annotate__` is made first, and every module annotation is conditional on
        its statement having run (`__conditional_annotations__`).
      * A class's function is stored last, as `__annotate_func__`, and reads the class
        namespace first. So do methods' annotate functions (`LOAD_FROM_DICT_OR_GLOBALS`).
      * Non-simple targets' annotations are never evaluated, and `x: T` makes `x` local.
    * Found: the frontend never stored a module's docstring as `__doc__`; it does now.
    * `desugar-type-params` lowers PEP 695 into hidden generic scopes, as the bytecode does:
      decorators first, lazy bounds, constraints and defaults, `Generic[...]` after a class's
      bases, `__type_params__`, and lazy alias values. `eval1` lets CPython make the objects,
      from a text whose expressions call `eval1` thunks; the compiled runtime will have its
      own.
    * Found: `eval1` cached `_has_yield` by `id()` of nodes that could be freed, so a reused id
      gave a stale answer under pytest. The cache now keeps the node.
    * `make eval1-corpus`: 58 of 75. All 72 of `cli_easy_slugs`'s closure modules lower.
    * The S-1 second entry point (FORWARDREF and STRING through the `annotationlib` shim) is
      still to do.
  * B, done 2026-11-02: the easy three print their recorded output under `eval1`, each with its
    whole closure lowered to L1. `make targets-eval1` runs it, in `make check` and CI. That is
    the second leg of gates 1a.1, 1a.2 and 1a.3; the C++ leg remains.
    * Staged texts (`pipeline/l1/staged.py`): the staging dry runs' artefacts, as the replay
      takes them. Every text is lowered before the program starts, in the caller's
      `__future__` context and with the builtins' preprocessing. At runtime it is found by the
      replay's key, from a frame stack `eval1` now keeps. A miss, a `[refused]` function and an
      `[unsupported]` one refuse.
    * Closure mode runs CPython's start-up modules under `eval1` first, applies the phase-1
      omissions (D-20) as the replay does, and gives the host its modules back before printing
      a traceback.
    * Found:
      * A module whose annotations all stood in blocks had no conditional set.
      * Vendored packages were held to the program's strict name rule; they are library code
        under P-3.
    * Not needed by the targets, so still open: P-1's statement refusals (every closure module
      lowers whole), the frames that `sys._getframemodulename` and `logging`'s `findCaller`
      read (namedtuple's default module worked through the staged text), tracebacks with
      frames, and the S-1 second entry point.
    * Each run takes about 11 to 15 seconds: `eval1` interprets `argparse`, `re`'s parser,
      `enum` and `dataclasses` from L1.
  * Reviewed 2026-11-02 (astra-low-07, gemini-4-argon-high-06; review log RL-136 to RL-168,
    `pipeline/tests/test_review_2026_11_02.py`): 30 fixes, among them CPython's compile-time
    errors from the host compiler, the pass `desugar-function-annotations`, PEP 563's
    `__annotations__` dict, call construction (`CALL_FUNCTION_EX`'s lone `*x`, keyword runs),
    dict merges with stored hashes, generator frames and the strict name check without the
    `globals()` exemption. `make eval1-corpus`: 59 of 75. Left as refusals: a `yield` in a `for`
    target, and beside a starred or `**` argument.
  * C the C++ leg (go-ahead 2026-11-02, `docs/DECISIONS.md`), in this order:
    1. The L2 leg, all Python and testable at once: the grammar file, `wf2`, the printer and
       `eval2` with its hygiene (a `gc.get_referrers` checking mode, explicit unwinding, a
       generated `__del__` probe per kind of release point); then `resolve-names`, `to-anf`,
       `protocol-ops` and `lifetimes`, each checked as `eval1 == eval2` on the corpus and the
       easy three, and the lifetime cases as `eval2 == CPython`.
       * Done 2026-11-02 (`pipeline/l2/`, `docs/l2.md` section 7): the grammar, `wf2`, the printer,
         resolve-names (checked against CPython's code objects), `to-anf` with protocol-ops,
         `lifetimes`, and `eval2` as a translation to host functions with the explicit unwinding.
         `make eval2-corpus`: 63 of 76, every `eval1` case and the lifetime cases.
       * Done 2026-11-02: the easy three under eval2 with their whole closures (`make
         targets-eval2`, in `make check` and CI): every closure module lowered to L2 and compiled
         before the program starts, the staged texts replayed by the calling code's site.
       * Done 2026-11-02, closing the step: the checking mode (`audit=True`) and the generated
         probes (`pipeline/tests/test_l2_probes.py`: 31 kinds of release point, at module level
         and in a function, all equal to CPython and clean under the audit). They found the `with`
         desugaring keeping its manager alive until the frame ended (fixed in the frontend).
       * Reviewed 2026-11-02 (astra-low-08, gemini-4-argon-high-07; review log RL-169 to
         RL-187, `pipeline/tests/test_review_2026_11_02b.py`): 19 fixes, among them the header's
         borrowed hook (a use-after-free), slots at the first emitted use, the frontend's
         synthetic variables dying where CPython's stack values do, on every path, and helper
         frames out of tracebacks. **Open:** when a list, set or dict comprehension raises,
         CPython drops its iterator and then its partial result; `eval2` drops the result first,
         because the caller's operand holds the iterator while the helper unwinds. The emitter
         moves the iterator into the helper; `eval2` needs a fused call to do the same (RL-186).
    2. Lifetimes in the model and `object.hpp` from it (task 3); independent of 1.
    3. The runtime types and the emitter: task 3's done-when (C-3-01..12 under the compiled
       runner) first, then gate 1a.1. Decided 2026-11-02 (`docs/DECISIONS.md`): a C++ core and
       a Python prelude, in this order:
       * 3a the emitter from L2 and the runtime core: C-3-01..03, 05..11 and the slice examples
         compiled; a compiled-corpus baseline; the toy L1 emitter retires.
         * 3a.1 done 2026-11-02 (`docs/emitter.md`): `pipeline/backend/cpp.py`, the runtime core
           (`runtime.hpp`, `runtime/src/`), `print` in the prelude, `pipeline/build.py`; the
           slice examples and `pipeline/tests/test_compiled.py` match CPython compiled, `make
           compiled-corpus` 1 of 76 (classes next); the toy emitter is gone.
         * 3a.2 done 2026-11-02 (`docs/emitter.md` section 3): classes compiled. The prelude's
           `__build_class__`, `type.__new__` in CPython's order, descriptors everywhere,
           special-method dispatch with CPython's protocols, `property`, `staticmethod`,
           `classmethod` and the containers' `repr` in the prelude, `set` as CPython's table.
           C-3-05..11 pass compiled; `make compiled-corpus` 15 of 76 (43 of the rest import
           modules). Left for 3a.2: the exception classes into the prelude, `super()`,
           metaclasses.
         * Reviewed 2026-11-03 (astra-low-09, gemini-4-argon-high-08; review log RL-188 to
           RL-219, `pipeline/tests/test_review_2026_11_03.py`): 23 fixes, among them `finally`
           running twice, finalisers' exceptions escaping a destructor, crashes on wrong
           receivers and arities, and injective names; 9 more found by running the earlier
           rounds' programs compiled, among them names CPython has now refused by a recorded
           table instead of answered with NameError or AttributeError. The L2 release-point
           probes run compiled (`test_compiled_probes.py`). Later: the slot wrappers' own types
           (their repr and type are refused, RL-218).
         * 3a.3 done 2026-11-03 (`docs/emitter.md` section 3a): one dict type, `object.hpp`'s
           compact dict with the runtime's hash and `==`, so an instance's `__dict__` is a dict
           like any other; the split rules measured on 3.15.2 and modelled first; the dict's
           missing methods (`clear`, `copy`, `popitem`, `setdefault`, `update`, `fromkeys`) and
           live views. C-3-01..03 pass compiled, and C-9-08 with them: `make compiled-corpus`
           18 of 76. Found on the way and fixed: `keys()`, `values()`, `items()` returned lists,
           `str(KeyError(k))` was not `repr(k)`, a lookup whose `__eq__` changed the dict raised
           RuntimeError instead of starting again. Then every C++ builtin and method words a
           wrong argument count as CPython does for its calling convention, `f(*value)` compiles
           (`call_args_tuple`), and `list.index` takes start and stop. Then the operators on the
           built-in types: dict, set, range and slice equality were identity, `[0] * 3` and
           `{1} | {2}` raised TypeError; they are CPython's now, and an operator CPython handles
           that the runtime lacks is refused by the recorded table. Left (refused): the views'
           set operations, `str %` formatting, `type | type`;
           the constructors of `int`, `float` and `dict` (they fell into `object.__new__`,
           RL-220). Then D-12: a frame
           enters a traceback where the exception arrives, the prelude and inlined comprehensions
           have no frames, and the report prints the chain (RL-221, RL-223 to RL-227, C-3-30);
           lines inside a multi-line statement are the statement's (RL-225, open).
         * Reviewed 2026-11-03 (astra-low-10, gemini-4-argon-high-09; review log RL-228 to
           RL-255, `pipeline/tests/test_review_2026_11_03b.py`): 27 fixes, among them an
           exception's fields as BaseException's (not its `__dict__`, released in
           `BaseException_clear`'s order; modelled first as a built-in base's native fields,
           C-3-31), context and cause as `_PyErr_SetObject` and `do_raise` set them, every dict
           operation calling back into keys as CPython's (C-6-09), crashes and a hang in `list`
           methods whose `__eq__` changes the list, and `list`, `dict` and `set` hashable until
           now. Open: RL-254 (a member's type).
       * 3b generators (state machines) and compiled imports: C-3-04. First `super()` and
         metaclasses, which the standard library needs as soon as it imports (`abc`, `enum`).
         * `super()` done 2026-11-03 (`runtime/src/super.cpp`, case C-3-32,
           `pipeline/tests/test_compiled_super.py`): super objects as `Objects/typeobject.c` makes
           them, the zero-argument form through the frontend's intrinsic, eval1's scenarios
           compiled. Found on the way: `object.__setattr__` and `__delattr__` took the object
           among their arguments, so neither `super().__setattr__(k, v)` nor
           `object.__setattr__(o, k, v)` worked; a free variable's NameError had no `name`;
           deleting a C++ type's member was refused.
         * Metaclasses done 2026-11-03 (case C-3-33, `pipeline/tests/test_compiled_metaclasses.py`):
           `type` subclasses as bases, the winning metaclass computed in `type.__new__`, a
           metaclass's `__call__`, stores, `__getattr__` and special methods serving its classes,
           `isinstance`/`issubclass` as `Objects/abstract.c`, `__abstractmethods__`. Found on
           the way: assigning a class's `__module__` recursed without end, and its `__doc__` could
           not be set. Next: subclasses of `dict` and `int` (enum's `_EnumDict`, `IntFlag`), then
           compiled imports with `_abc` in C++ (the lock's core module; `_py_abc` needs weak
           references, 3c).
         * Subclasses of the built-in types (decided 2026-11-03, `docs/DECISIONS.md`: the object
           is the built-in's, with the subclass's attribute storage beside it). In order, each
           with its case: the model (a built-in base's data released after the instance dict);
           `object.hpp`'s attribute storage for objects that are not instances; `dict`
           subclasses (the `dict` constructor with them, RL-220's refusal; done 2026-11-03,
           case C-3-34, `pipeline/tests/test_compiled_builtin_subclasses.py`; found on the way:
           the prelude's dict repr asked a subclass's `__len__`, `list(x)` never asked a Python
           object for its length hint, `object.__setattr__` and friends knew instances only);
           `int` subclasses (the `int` constructor; done 2026-11-03, case C-3-35; found on the
           way: a str constant with a NUL was cut at it, `range()` and `chr()` refused objects
           with `__index__`, a subclass's reflected method did not come first for subclasses of
           built-ins); `str`, `tuple`, `list` as the targets reach them. Then `types.GenericAlias`
           (`dict[str, int]` as a base or a value: `__class_getitem__`, `__mro_entries__`).
         * Compiled imports (decided 2026-11-03, `docs/DECISIONS.md`; `docs/emitter.md` section 4a):
           * The program's own modules, done 2026-11-03 (case C-8-10, C-8-01 and C-8-04 compiled,
             `pipeline/tests/test_compiled_imports.py`): the build finds them
             (`pipeline/closed_world.py`) and compiles each as a unit; the import system is
             `runtime/src/imports.cpp` and `runtime/prelude/bootstrap.py` (`importlib._bootstrap`'s
             text). With them `globals()`, `dir()`, `sys.modules`, `sys.path`, `sys.exit`,
             `ImportError`'s fields, the module type, and the first `str` methods
             (`runtime/src/str.cpp`). Found on the way: a class's slot descriptors stood in its dict
             in the order declared, not sorted, in the model and the header (Hypothesis found it);
             an AttributeError leaving `getattr` had no `name` and `obj` unless the runtime raised
             it; `sys.exit` and an uncaught exception left the modules' globals unreleased.
           * Lazy imports (PEP 810), done 2026-11-04 (C-8-05 to C-8-07; tests in
             `test_compiled_imports.py`): `lazyimportobject.c` and `import.c`'s lazy half in
             `imports.cpp`, with pending submodules, `__lazy_import__`, `ImportCycleError` and
             the declaration on a resolution error. Found on the way: the first version of C-8-10
             was outside the dialect (E-04, E-06: replacing `__import__`, writing `sys.modules`);
             those paths moved to the runtime's tests, which the standard library needs.
           * The standard library's path, done 2026-11-04 (C-8-05; `types` runs compiled): the build
             compiles a program's whole reachable closure from the lock (P-1), every one of
             `cli_easy_slugs`'s 70-odd modules compiles, `BuiltinImporter` and `FrozenImporter` are
             ported, `_types` is native, and the names table covers the native modules. Found on
             the way: a `for ... else: raise` got an unreachable `return` that wf2 refused
             (`operator`, `ast`), a Python name spelled like a macro of the headers broke the C++
             (`ENOENT`), the harness lost a whole run to one case's timeout, and parallel builds
             could read each other's half-written source.
           * Reviewed 2026-11-04 (G10 and eight Sonnet reviewers; `docs/reviews/review-log.md`,
             RL-256 to RL-326; `pipeline/tests/test_review_2026_11_04.py`). Fixed among them:
             finalisers at exit reading their globals as None, `next()` of a program's iterator,
             `int`'s special methods, instance layout conflicts, a metaclass's `mro()`, `from pkg
             import *`, frozenset hashed by identity. Decided by the author 2026-11-05: hashes
             keep 63 bits (D-22, the `bn` port stays where it is planned) and `__spec__.cached`
             is None (D-16); `sys.implementation` comes with `sys.version_info`, `cache_tag` None.
           * `_abc` done (C-7-19, `runtime/src/abc.cpp`): the frozen `abc` runs compiled on it, with
             strong references until 3c (confirmed by the author 2026-11-04). With it, views of a
             class's `__dict__`, `type.__subclasses__`, `object.__subclasshook__`,
             `__isabstractmethod__`, a built-in function's `__module__` and `__qualname__`, and the
             types a class cannot derive from (`final:` in the names table). When `match` is
             compiled, read the bits `__abc_tpflags__` carries: inherited, and passed on by
             `register` (`_PyType_SetFlagsRecursive`).
           * Subscripting a class and `types.GenericAlias` done (C-3-36), and `dir()` of a class or
             an object. `types.UnionType` (`X | Y`) is refused until it is written.
           * Reviewed 2026-11-05 (A11, RL-327 to RL-333; `pipeline/tests/test_review_2026_11_05.py`).
             Fixed among them: no special method from `slots.cpp` bound through a subclass instance
             (`E(1).__add__(2)`), and a program's class named after a built-in read that built-in's rows.
           * `bytes` and `bytearray` done (C-3-37, `runtime/src/bytes.cpp`): every method but `%`,
             and the UTF-8, ASCII, Latin-1 and utf-8-sig codecs with CPython's error ranges and
             handlers. Left, each stopping by name: `%` (with `str %`), a class derived from them
             (with `str`'s and `list`'s), the codecs UTF-16 and UTF-32, `namereplace`.
           * `list.sort` and `sorted` done (C-3-38, `runtime/src/sort.cpp`, powersort line for line,
             since a `__lt__` can see which pairs are compared), and `reversed`, `enumerate`, `zip`,
             `map`, `filter`, `min`, `max`, `sum`, `any`, `all` (`runtime/prelude/iterating.py`).
             `iter(callable, sentinel)` and `ascii` stop by name.
           * Big ints done (C-6-10, `runtime/src/bigint.cpp` on a copy of SEL's `bn`): every operator
             at every size, floor semantics, two's complement, CPython's hashes (D-22 ended), text in
             every base with the limit of digits, the three readings of an index, `range` past 64
             bits with `longrange_iterator`, a subclass holding a big value, `bin`, `oct`, `hex`,
             `divmod`, `pow`, `round`, `to_bytes`, `from_bytes`, `slice.indices`, `sys.maxsize`.
             Measured against CPython on numbers each program draws, past each of `bn`'s changes
             of algorithm, and under ASan and UBSan. Inline limbs wait for a measurement that asks.
           * `frozendict` done (C-6-11; C-6-05 reaches it through `copy`, which needs `_weakref`), and
             with it `dict.__reversed__` and the views' (`reversed` of a dict stopped by name until
             now). Set operations on dict views still stop by name.
           * `itertools` done (C-7-20, `runtime/prelude/itertools.py`): the first built-in module written
             in Python, compiled with the prelude and run at the first import.
           * `_operator` done (C-7-21, `runtime/prelude/_operator.py`), so `operator` is the standard library's.
           * `float` done (C-6-12, `runtime/src/float.cpp`), with `int / int`, `int ** negative`, `sum`'s
             compensation and `tuple.index` and `count`.
           * `_thread` done (C-7-22, `runtime/prelude/_thread.py`): one thread, and what would need another stops
             by name. `threading` itself is the standard library's, still to import.
           * `_collections` done but for `OrderedDict`, which stops by name (C-7-23, `runtime/prelude/_collections.py`),
             with `list` slice assignment and `str.maketrans`.
           * `set`'s and `frozenset`'s named methods done (C-6-13).
           * `str`'s methods done on ASCII text (C-6-14); beyond ASCII, what needs the Unicode database stops by name.
           * The format mini-language, `str.format`, `format_map` and `_string` done (C-6-15, `runtime/src/format.cpp`).
           * `str %` done (C-6-16, `runtime/src/format.cpp`).
           * `complex` done (C-6-17, `runtime/src/complex.cpp`).
           * `typing.Union` done (C-3-39, `runtime/prelude/bootstrap.py`): `int | str`, and `isinstance` of one. `|` with what is not unionable asks `typing`; a program that has not imported it stops by name, as it is not in its closure. `vars()` of a C type written in Python still lists its own `__new__`, and lacks `__getattribute__` (its private slots are fields with no name since 2026-11-20: RL-507, C-3-76).
           * Subclasses of `tuple` done (C-3-40): the object is a `TupleInstance` whose kind stays `Tuple`, as `PyTuple_Check` says yes of it; `is_exact_tuple` says what only an exact one does. `match` on one waits for `match` itself. `__class__` assignment stays [P2+].
           * Staged texts reach compiled programs (`runtime/src/staged.cpp`, `staged_tables` in `pipeline/build.py`): the dry runs' texts are compiled into the binary, and `eval` and `exec` run the one the site asks for, in the namespaces given, or stop with E-01. Still to do: a separate locals mapping (the second entry point, S-1, which `dataclasses` needs), `compile()`'s staged code objects, the manifest's refused and unsupported functions at their call, and a text's `__future__` flags against the caller's. `namedtuple` now stops at its generator expression.
           * Generators done (C-3-41, `runtime/src/generator.cpp`, the emitter's `generator`): the state machine of design section 10.3. Coroutines and async generators run on the same machinery (phase 4). Still to do: `gi_code` and `gi_frame` (no code or frame objects yet), and a generator in a reference cycle, which waits for 3c's collector (`throw(type, value, tb)` done 2026-11-19, C-3-75).
           * `_functools` done (C-7-25, `runtime/prelude/_functools.py`), with `sentinel` (bootstrap.py) and `types.MappingProxyType` over any mapping. `namedtuple` works compiled. `functools.update_wrapper` on a built-in function stops at `builtin_function_or_method.__doc__`.
           * The rest of the exception hierarchy (C-6-18): `OSError` with its errno map and the two-argument `args`, `SyntaxError`, the `Warning`s; `errno`; `NoneType()`. `ExceptionGroup` stays absent, with `except*`.
           * `posix` and `os` (C-7-26): every name of the pin's module exists, the calls a program most needs are real system calls (`runtime/src/posix.cpp`) with what CPython's errors carry, and the rest are functions that stop by name when called, as are `dir_fd=` and the like. `sys.builtin_module_names`, `platform`, `audit`, `getfilesystemencoding`, `getfilesystemencodeerrors`; `builtin_function_or_method.__doc__` from the names table. Named tuples (`_bella_structseq` in bootstrap.py): `sys.version_info` and `time.struct_time` will use them. Not yet: `scandir` and `DirEntry`, so `os.walk`; `fork` and the process functions.
           * A type written in C is one kind of thing whichever language the runtime writes it in (C-3-42): `present_methods` makes the prelude's methods built-ins that run the prelude's function, so `type()`, `repr()`, binding and the receiver's check are the C++ types' own; `wrapper_descriptor` and `method-wrapper` are real types, where they stopped by name; `object.__new__(itertools.count)` is CPython's TypeError, so the prelude allocates with `_bella_new_instance`, C's `tp_alloc`.
           * `object.__reduce_ex__`, `__reduce__`, `__getstate__` (C-3-43), in bootstrap.py from Objects/typeobject.c, over `copyreg`; a program that reaches them without importing `copyreg` stops by name. What a C type's layout refuses comes from the names table (`itemsize:`, `state:`). `type.__flags__` is exact (C-3-44): a C type's from the names table, a class's from what a class that says nothing has on its first C base, with its `__slots__`, abstract, collection and vectorcall bits; `abc` now keeps the collection flags, which `match` will read.
           * Subclasses of `str` (C-3-45): a `StrInstance` whose kind stays `Str`, as `tuple`'s, with `str`'s own slots reading the text whatever the subclass says. `str` operations return the very object where CPython's writer does (`s + ""`, `s[:]`, `"%s" % s`, `"{}".format(s)`, a partition that finds nothing), and `"%s" % (x,)` is compiled as the f-string it says (`optimize_format`). A str subclass as an attribute's stored name, a keyword's name, a class's name or a key in its namespace stops by name, since CPython keeps the object there. `enum` imports. Next: `_sre`, where both easy targets stop.
           * `re` over `_sre` (C-7-27), as review log D-9 decided: `runtime/src/sre.cpp` and `sre_lib.inc` are the C port of the engine and the code validator, in the C's shape with Secret Labs' notice (L-08); `runtime/prelude/_sre.py` is what `sre.c` does with objects. `tools/unicode_tables.py` generates `runtime/src/unicode_tables.inc` from the pin (L-03), held to it by `make verify`, and `runtime/src/unicode.cpp` answers from it: the engine's categories and case mappings, `repr()` beyond Latin-1, `str.isidentifier` (the tables gone 2026-12-05 with D2: `unicode.cpp` is unicodectype.c over CPython's own records). `iter(callable, sentinel)`; `builtin_method`; a prelude's property where the C has a member or a getset is that descriptor. `\\N{...}` waits for `unicodedata`; the other `str` methods beyond ASCII can now use the tables.
           * The `sys` surface of section 7 and what the library reads when it imports (C-7-28): `version_info`, `flags`, `float_info`, `int_info`, `hash_info`, `thread_info` as named tuples, `implementation` as D-16 has it, `set`/`getrecursionlimit`, `getsizeof`, and the rest. `sys.executable`, `prefix` and the others say the compiled program, deviation D-21, accepted by the author 2026-11-06 with a lint rule for `sys.executable`. 
           * The codec registry (C-7-29): `runtime/prelude/_codecs.py` from Python/codecs.c and Modules/_codecsmodule.c, over the UTF-8, ASCII and Latin-1 codecs of `runtime/src/bytes.cpp`, which now decode statefully (`final`). `str.encode` and `bytes.decode` take CPython's shortcuts for the names PyUnicode_AsEncodedString and PyUnicode_Decode shortcut, and the registry for every other name, so `encodings`' search function finds the phase-1 codecs by a computed name and a program's registered codec works; a failing codec gets CPython's note (`BaseException.add_note`, new). The eight error handlers are built-in functions of no module; a handler the program registers, or a built-in name re-registered, stops by name when a built-in codec would call it. Start-up imports `encodings` before the program's first line, as _PyCodec_InitRegistry does, so `_codecs`, `codecs`, `encodings`, `encodings.aliases` and `encodings.utf_8` are in `sys.modules` from the start; `find_program_modules` seeds every program with them and the manifest's `[dynamic.encodings]` list. Not written: UTF-16 and UTF-32 (phase 1), UTF-7, the escape codecs and charmap, namereplace.
           * `_io` (C-7-30): `runtime/prelude/_io.py` from Modules/_io, class by class with the C's bases, state and messages: the four base classes, `FileIO` over posix.cpp's calls, `BufferedReader`, `BufferedWriter` and `BufferedRandom` as one state machine (the C's `buffered` struct), `BufferedRWPair`, `BytesIO`, `StringIO`, `IncrementalNewlineDecoder`, `TextIOWrapper` with the C's pending bytes, read chunks, snapshot and seek/tell cookies, and `open`, `open_code`, `text_encoding`. `builtins.open` is `_io.open` from the start (`_io` is imported at start-up). A prelude property may have a setter now (a pool beside the getters), `__del__` is a slot wrapper of no arguments, and a heap type of CPython's keeps its inherited `tp_new` for `__reduce_ex__`. Where CPython hands a raw stream's `readinto()` a memoryview, the buffered classes hand a bytearray of the length and stop by name if it was resized. Not written, stopping by name: `BytesIO.getbuffer`, `TextIOWrapper.reconfigure`, (the RuntimeWarnings of `open` and `FileIO` are issued since 2026-11-10: C-7-63). The `ResourceWarning` for an unclosed file is emitted since 2026-11-10 (C-7-62; DECISIONS), as the dialect specification's lifetimes section asks. `sys.stdin`, `stdout` and `stderr` are `_io` objects made at start-up as create_stdio makes them (`PYTHONIOENCODING` honoured), in place of the runtime's own class; the runtime's reports (a traceback, a SystemExit's message, an exception ignored) go through `sys.stderr` as CPython's do, and the flush at the end that fails is exit status 120.
           * `pwd`, `grp`, `_locale`, `zlib`'s shape and `_ast` (C-7-31, C-7-32), what `cli_easy_slugs` imports next: `pwd` and `grp` over the C library's database calls with the C's converters and messages (`_Py_Uid_Converter`'s -1 and ranges); `_locale` over `setlocale`, `localeconv`, `strcoll`/`strxfrm` (wide strings), `nl_langinfo` and the `gettext` family, the pin's constants, and `_Py_SetLocaleFromEnv` with PEP 538's coercion at start-up; `zlib` with its constants and `error`, every function stopping by name (its library is licence entry L-02, still open); `_ast` as Python-ast.c makes it, generated from the pin: the 126 node classes with `_fields`, `_attributes`, `__match_args__`, docstrings, `_field_types` (the same dict as `__annotations__`) and the optional fields' class-attribute defaults, `AST.__init__`, `__reduce__`, `__replace__` and the depth-limited repr; `ast.parse` (compile()) and an abstract class's instantiation (a DeprecationWarning) stop by name. With them: `type.__annotations__` and `type.__annotate__` as typeobject.c has them (`__annotate_func__`, `__annotations_cache__`); a type of CPython's whose flags lack IMMUTABLETYPE (ast's nodes) takes a class attribute; a type C made with `type()` keeps its bare `tp_name` (the names table records which: `ast.Constant` says `'Constant' object`, `_io.FileIO` says `'_io.FileIO' object`); the names table is keyed by `tp_name`, since `ast.Match` and `re.Match` are not one type; `dir()` of an instance shows its dict where CPython's type has a `__dict__`; the t-string types `Template`, `Interpolation` and `TemplateIter` (`runtime/prelude/templatelib.py`, from templateobject.c and interpolationobject.c) behind the `template` and `interpolation` intrinsics and `string.templatelib`, which `annotationlib` imports. The prelude's units compile at -O1 (the `_io` unit took GCC 16 nine minutes at -O2).
           * `_typing` (C-7-33): `runtime/prelude/_typing.py` from Objects/typevarobject.c: `TypeVar`, `ParamSpec`, `ParamSpecArgs`, `ParamSpecKwargs`, `TypeVarTuple`, `TypeAliasType`, `Generic`, `NoDefault`, `_ConstEvaluator` and `_idfunc`, with the lazy bounds, constraints, defaults and values, substitution through `typing`, and the unions `make_union` and `_Py_union_type_or` make (a `TypeAliasType` is unionable now). PEP 695's intrinsics (`type_params`, `generic_class`, `typealias`, `set_type_params`) are the module's, imported at first use, reading the parameter text the frontend writes; a module prelude's `__intrinsics__` and `__hidden_classes__` work as a start-up prelude's. The frontend's lazy functions are CPython's shape now: one positional `format` parameter, 1 by default, refused above 2, named after their parameter or alias (one function for a constraints tuple), and eval1 gives the oracle's the same qualnames (C-3-25, C-3-27 and C-3-28 pass compiled with it). With them: `type()` refuses a base with `__mro_entries__` as CPython does; a presented class keeps its own `__class_getitem__`; a prelude class's `__module__` is its tp_name's; a C type without a `__dict__` row shows none. Not here: the STRING and FORWARDREF formats of a lazy function (`annotationlib`'s fake globals need the second entry point: `function.__closure__` stops), a string bound's `ForwardRef` (typing compiles it eagerly: stops at `compile()`).
           * A staged text under `exec(text, globals, locals)` with a locals mapping of its own (dataclasses' `_FuncBuilder.add_fns_to_class`): the text's `Module` carries the locals dict, its top level reads and writes it (LOAD_NAME, STORE_NAME) and its functions see the globals, as PyEval_EvalCode runs it; a mapping that is not a dict stops by name. `type.__dictoffset__` and `__weakrefoffset__` (dataclasses' `slots=True` reads them): a C type's from the names table (`offsets:`), a class's by type_new_alloc's rule (a managed dict is -1 where the base has none, a managed weak reference -32 where the base has none and is not variable-sized). `sentinel`'s hash and comparisons are object's as its own slots (tp_hash, tp_richcompare).
           * Code objects, their names and counts (C-3-46; E-02 narrowed in v0.14 by the author, 2026-11-07): `function.__code__` is one `code` object per compiled function with `co_name`, `co_qualname`, `co_filename`, `co_firstlineno` (a decorator's line), the argument counts, `co_nlocals`, `co_varnames` in CPython's order (an inlined comprehension's variables where it stands, its cells among them, `resolve.co_varnames`), `co_cellvars` (parameter cells first, the rest sorted, an inlined comprehension's among them, `resolve.co_cellvars`), `co_freevars` and `co_flags` (`CO_NESTED` from the enclosing codes, `CO_FUTURE_ANNOTATIONS` from the module's future set; review A14); `function.__closure__` is the cells; `del cell.cell_contents` empties a cell. The bytecode side (`co_code`, `co_consts`, `replace`, `code(...)`, `__code__` assignment) stops by name, except, since C-7-115, `replace` for an unchanged copy or the added `CO_ITERABLE_COROUTINE` on a generator's code, and the assignment of a code of the function's own compiled body. `dataclasses(slots=True)` repoints `__class__` cells with them; a slots dataclass without a `__class__` reference then imports `inspect` for `__wrapped__` members, which imports `dis` and `_opcode`: the next module (its tables from the pin; `stack_effect` and the rest stop by name). Under eval1 a function's `__code__` is the interpreter's own: a code object synthesised by the oracle (`compile` of a stub with the same parameters, locals, cells and kind, then `replace`) would make C-3-46 pass there too.
           * `_json` (C-7-34): `runtime/prelude/_json.py` from Modules/_json.c: `scanstring`, `encode_basestring`, `encode_basestring_ascii`, the `Scanner` (`make_scanner`, with the memo that makes a repeated key one object, the hooks, the StopIteration carrying the index) and the `Encoder` (`make_encoder`, answering one chunk in a tuple, the indent cache, `sort_keys` over the items, the notes a failing item adds, circular references by identity), each message the C's. The build searches `PYTHONPATH`'s entries after the program's directory, as CPython's import does, which is how the target runner's vendored packages (`targets/vendor`) reach a compiled target. `service_easy_tokens` stopped next at `binascii`, then `_struct`; behind them `hashlib`'s family (`_md5`, `_sha1`, `_sha2`, `_sha3`, `_blake2`, imported at `hashlib`'s import) and `_hmac`, then `time`.
           * `binascii` (C-7-35): `runtime/prelude/binascii.py` from Modules/binascii.c: `a2b_base64` and `b2a_base64` with 3.15's parameters (`padded`, `wrapcol`, `newline`, `alphabet`; `strict_mode`, `ignorechars`, `canonical`) and every message of the strict decoder, `a2b_hex`/`unhexlify` with `ignorechars`, `b2a_hex`/`hexlify` with a separator (Python/pystrhex.c, where a Latin-1 str separator is allowed when bytes come back), `crc32`, `Error` and `Incomplete`, the alphabets; the clinic's converters (an ASCII str or a bytes-like object; `size_t`'s three messages; `PyBytesObject`) and its calling conventions. uu, quoted-printable, `crc_hqx`, base32, ascii85 and base85 stop by name (a `crc32` seed outside 32 bits warns and is cut as 3.15 does, C-7-90).
           * `_struct` (C-7-36): `runtime/prelude/_struct.py` from Modules/_struct.c: the format string (byte order, counts, whitespace, every code of 3.15 including `Zf`/`Zd` and the native-only `n`, `N`, `P`), the native table with x86-64's sizes and alignments and the standard tables, pack and unpack of each kind with the C's range, type and count messages, `Struct` (`format` and `size` members, the methods, `__repr__`, `__sizeof__`), `unpack_iterator`, the module's functions over the hundred-entry cache, `error`. Floats go through two runtime primitives written from Objects/floatobject.c (`_float_pack`, `_float_unpack`: PyFloat_Pack2's software path, Pack4's cast with the overflow test and the NaN payload fix, and the plain casts of the complex codes that `init_endian_tables` puts in the little-endian table). A Struct subclass and a second `__init__` format stop by name (3.15 warns there).
           * `time` (C-7-37): `runtime/prelude/time.py` from Modules/timemodule.c and Python/pytime.c over ten calls in posix.cpp (`clock_gettime`, `clock_getres`, `clock_settime`, `localtime_r`, `gmtime_r`, `mktime` with the C's `tm_wday` sentinel, `strftime` with the doubling buffer, `tzset`, `clock_nanosleep` on the monotonic clock to a deadline, `pthread_getcpuclockid`): the clocks and their float and nanosecond forms, `sleep`, `gmtime`, `localtime`, `mktime`, `strftime` (an ASCII run through the C library, the rest copied up to the next `%`), `asctime`, `ctime`, `strptime` through `_strptime`, `struct_time`, `get_clock_info`, `tzset` and the module's `timezone`, `altzone`, `daylight`, `tzname` by this build's January-and-July rule (no HAVE_DECL_TZNAME), set on the module itself through a new prelude primitive (`_bella_module_set`, PyModule_Add from inside). A timestamp converts as pytime does (an index, else a real number; floor; the two overflow messages).
           * `math` and `math.integer` (C-7-38): `runtime/prelude/math.py` from Modules/mathmodule.c over one primitive (`_libm`, libm.cpp: the C library's function by name with errno, so math_1, math_1a, math_2 and is_error are the prelude's), and `runtime/prelude/_math_integer.py` from Modules/mathintegermodule.c (gcd, lcm, factorial, comb, perm, isqrt over Python's ints, the C's messages), registered as `math.integer` in sys.modules with math's six taken from it. CPython's own gamma, lgamma, sinpi, remainder, log/log2/log10 with the large-int path (`n / 2**bits` for `_PyLong_Frexp`), fsum, the double-length vector norm of hypot and dist, sumprod's triple length, pow's special cases, nextafter with steps over the float's bits (`_float_pack`), ulp, isclose, prod, floor/ceil/trunc through the special methods, frexp/ldexp/modf: each ported line for line. fmax/fmin keep GCC's expansion of the C (the first argument where equal, so `fmax(-0.0, 0.0)` is `-0.0`), which CPython's build has and the library call does not. `service_easy_tokens` stopped next at `_md5`.
           * The digests (C-7-39): `_md5`, `_sha1`, `_sha2`, `_sha3`, `_blake2` and `_hmac` as preludes from their C modules over `runtime/src/hashes.cpp`, where MD5, SHA-1, SHA-2, Keccak (SHA-3 and SHAKE) and BLAKE2b/s with the full parameter block are written from RFC 1321, RFC 3174, FIPS 180-4, FIPS 202 and RFC 7693 (no library: licence entry L-04 needs none). A hash's state travels as bytes (`_hash_new`, `_hash_update`, `_hash_digest`, `_hash_xof`), so a copy is a copy of bytes. The types' shapes are the C's: `_md5.md5` and `_sha1.sha1` made by their functions alone (the names table's DISALLOW_INSTANTIATION flag now marks a presented class), `_sha2.SHA256Type` and the rest, `_sha3`'s six types with their own constructors (whose errors say `sha3_224()`, as the clinic does), `_blake2`'s two with every parameter checked in the C's order, `_hmac.HMAC` with RFC 2104 in Python over the digests, the one-shots. The deprecated `string` keyword stops by name (3.15 warns). hashlib and hmac run as in a CPython without OpenSSL (deviation D-20): `hashlib.new('ripemd160')` and `hmac.new(key, msg, 'blake2s')` differ from the pin by design. `service_easy_tokens` stopped next at the `setup_annotations` intrinsic.
           * PEP 563 in the runtime (C-3-47): the `setup_annotations` intrinsic (SETUP_ANNOTATIONS's rules on the namespace: an exact dict asked without running code, another mapping through `__getitem__`, a new dict unless one stands), `function.__annotations__` with funcobject.c's rules (made once from `__annotate__` and cached, the setter and deleter clearing `__annotate__`, `__annotate__`'s setter clearing the dict), and under `from __future__ import annotations` the function's `__annotate__` returns the strings (as CPython 3.15.2's does; a first version made the dict at definition and dropped `__annotate__`, which the staging check caught in CI). `service_easy_tokens` stopped next at `zlib.compress` (licence entry L-02, settled 2026-11-08: zlib linked). `data_easy_sales` stops at `_csv`. `_contextvars` (which `traceback` imports) and `_opcode` (`inspect`) stay in the queue.
           * `_csv` (C-7-40): `runtime/prelude/_csv.py` from Modules/_csv.c, no primitive beyond `_tp_name`: the Dialect type with the C's conversions (`_set_char`, `_set_char_or_none`, `_set_str`, `_set_int` with its C-int range, `_set_bool`) and checks in its order, an instance reused when nothing else is given, attributes read off any object or a registered name; the reader's state machine (`parse_process_char` with its nine states and the end-of-line pseudo-character, so quoted fields span lines and `\r`/`\n` inside and outside quotes behave as the C's), QUOTE_NONNUMERIC/QUOTE_STRINGS floats and QUOTE_NOTNULL/QUOTE_STRINGS None, the field size limit, `line_num`, the strict errors; the writer's `join_append` with escaping, doublequote and the space-delimiter rule, the single-empty-record rule, `writerows`; the registry and `field_size_limit`. `_csv.reader`/`_csv.writer` are made by their functions alone (the table's flag), their members and getsets come from the prelude's properties. The `csv` package runs compiled over it (reader, DictReader, writer, Sniffer, dialect classes); `csv.DictWriter` stopped at the runtime's set operations on dict views (`rowdict.keys() - fieldnames`) until C-6-19, and `method_descriptor.__doc__` answers since the digests step. `data_easy_sales` moves from `_csv` to `_contextvars`, which `_pydecimal` imports for its context variable.
           * `_contextvars` (C-7-41): `runtime/prelude/_contextvars.py` from Python/context.c, no primitive beyond `_tp_name`: ContextVar (the constructor's `O|$O` parsing in the C's order, `get` with its three fallbacks, `set` returning a Token, `reset` with the used, other-variable and other-context errors, the hash from the address and the name), Token (`MISSING` as an instance of its own `Token.MISSING` type, the context manager of 3.14), Context (a mapping of variables replaced on every set and shared by copies, as the C's HAMT is; `run` enters the context so sets land in it and stay, re-entering refused; `__eq__` over values; the `keys`/`values`/`items` iterator types of builtins as hidden classes) and `copy_context`. The thread's current context is the module's. Iteration order is insertion order where the C's is its hash tree's (address-dependent, so no observable). `decimal` on `_pydecimal` runs compiled with it (`localcontext`, `getcontext`). `data_easy_sales` moves from `_contextvars` to `_bisect`.
           * `_bisect` (C-7-42): `runtime/prelude/_bisect.py` from Modules/_bisectmodule.c: the clinic's parsing (`lo` through PyNumber_Index and PyLong_AsSsize_t, non-negative; `hi` an index or None, -1 meaning the length as the C's default does, so `hi=-1` is the length and `hi=-2` is not; the messages in `_PyArg_UnpackKeywords`'s order), PySequence_Size and get_sq_item's errors (a C mapping type is "not a sequence", a class without `__getitem__` "does not support indexing", a class of the program with one is indexed, a subclass of dict included), the comparisons `x < key(a[mid])` and `key(a[mid]) < x`, insort's one key call and its insert through the object. The C mapping types are named (dict, mappingproxy, OrderedDict, defaultdict, re.Match, GenericAlias, Union, the weak proxies): the runtime has no slot to ask. `data_easy_sales` moves from `_bisect` to `_random`, which `random` imports for `statistics`.
           * `_random` (C-7-43): `runtime/prelude/_random.py` from Modules/_randommodule.c: MT19937 on 624 Python ints (init_genrand, init_by_array, genrand_uint32 as the C has them), `random` from two words, `seed` (an int's `int.__abs__`, an object's hash as a size_t, split into 32-bit words from the right; None takes 2496 bytes of `urandom` through posix.cpp), `getstate`/`setstate` with PyLong_AsUnsignedLong's and PyLong_AsLong's messages and the uint32 truncation, `getrandbits` with the uint64 converter's messages and MemoryError where malloc fails. Agrees with the pin bit for bit over seeds of every width and 2000 draws; `random.Random` subclasses it. `_statistics` (C-7-44): `_normal_dist_inv_cdf`, Wichura's AS241 with the C's expression association, sqrt and log through `_libm`. `_heapq` (C-7-45): the ten functions with the C's siftdown/siftup (the comparisons made and their order, the size-change RuntimeError), heapify's cache-friendly order past 2500 items, the clinic's messages; `heapq.merge` stops at the runtime's `list_iterator.__next__` (an iterator's `__next__` as an attribute), queued. `method_descriptor.__doc__` now answers for a method the prelude writes (its docstring is the C's ml_doc); `sys.excepthook` and `sys.__excepthook__` print the traceback as the top level does. `threading` moves from a shim to write to CPython's own module compiled over `_thread` (manifest, closure lock, `_threading_local` compiled as its never-taken fallback): locals, locks, RLock, Event, Condition, Semaphore and the main thread work with one thread, `Thread.start` stops with the milestone name. Known gaps left on the way: `vars()` of a presented C type shows the prelude's private slot members and `__module__`; `wrapper_descriptor.__text_signature__`; subclasses of `list`.
           * The set operations of dict views (C-6-19): `-`, `&`, `|`, `^` with a keys or items view on either side (dictviews_sub, _PyDictView_Intersect with its choice of which side to iterate, dictviews_or, dictviews_xor: a set, the other side any iterable), the comparisons against sets and views (dictview_richcompare, NotImplemented for the rest), `isdisjoint`, `mapping`, and the views' slot wrappers (`dict_keys.__or__` and its kin, the six comparisons) in set.cpp, ops.cpp and slots.cpp. `csv.DictWriter` runs compiled with it. Still queued: subclasses of `list`.
           * The built-in iterators' `__next__` and `__iter__` as attributes (C-3-48): slot wrappers on the sixteen iterator types (slots.cpp), so `it.__next__` binds as a method-wrapper that raises StopIteration at the end; `heapq.merge` runs compiled. The names table gained the bytes, bytearray and reversed-dict iterator types. Still queued on iterators: `__length_hint__`, `__reduce__`, `__setstate__`.
           * `zlib` (C-7-46): zlib 1.3.2, the pin's version, vendored under `runtime/vendor/zlib-1.3.2` (licence entry L-02, admitted by the author 2026-11-08; the release tarball's digest recorded there) and built into the runtime library as C; `runtime/src/zlib.cpp` runs the library's calls on stream handles behind one primitive, with the C module's output block schedule (32 KB, 64 KB, 256 KB, ... from pycore_blocks_output_buffer.h), which deflate's stored blocks take their boundaries from; `runtime/prelude/zlib.py` is Modules/zlibmodule.c in Python: compress, decompress, compressobj and Compress (compress, flush, copy), decompressobj and Decompress (max_length, unconsumed_tail, unused_data, eof, flush), _ZlibDecompressor's buffering, adler32, crc32 and the combines, the messages zlib_error builds. A start value outside an unsigned 32-bit int stops by name (3.15 warns of it, as binascii's does). _ZlibDecompressor with a zdict on a zlib-format stream raises the SystemError CPython 3.15.2 raises (decompress_buf's Z_NEED_DICT path sets no exception); a prelude method whose docstring is all indented lines gets it assigned after the class, since the compiler's docstring cleaning would strip the indent. With it `service_easy_tokens` agrees with its recording: gate 1a.2. `make targets-compiled` checks the easy three.
           * Next, what the survey and a walk of the built-ins' names found: `bytes %`; subclasses of `list` and `str`; `_typing` (`typing`, and the `type_params` intrinsic);
             `_heapq`; `object.__getstate__` and `copyreg`; `_ast` 6, `posix` 6 (`_stat` done, C-7-24; `os` is what stops them), `gc` 4.
             Generators are refused where they run (`weakref`'s iteration, a generator expression), and
             stop more once these are past. Then the rest of the start-up modules run at start-up (`encodings` and its codecs do, with C-7-29).
       * 3c, its first half done: weak references and resurrection (C-9-03, C-9-04, C-9-10), in the model
         first (`RefWeak`, the oracle's `weak_new`, `revive`), then the header and `_weakref`.
       * the `gc` module done 2026-11-12 (C-7-77; DECISIONS): its state, words and refusals, so `weakref.finalize` runs at
         exit; `collect`, `get_count`, `get_stats`, `is_tracked` and `is_finalized` stop by name until the collector is in
         the header, and the object-graph functions stay stops (E-05).
       * 3c, the collector in the model done 2026-11-12 (`refmodel/collector.py`, CPython's gc.c; DECISIONS): the
         author chose how the header finds its objects on 2026-11-14 (DECISIONS): trial deletion over candidate
         roots, so the model's collector is rewritten that way first (done 2026-11-23: `refmodel/collector.py`,
         DECISIONS), then the header;
         decided the same day: gc's numbers are the runtime's own and every collection is a full one (D-04 gets
         the observable and a lint rule), the candidate buffer's size triggers a collection (growing with the heap:
         taken, for the author to overrule), and a lean build collects only when asked, at the runtime's looks and
         at exit (D-24 gets it); then `make object-test` with `World(cycles=True)`.
       * 3c, the header from the model (planned 2026-11-23), in five parts, each with its checks:
         (H1, H2 and H3 done 2026-11-23: DECISIONS; what was left of H2, classes as counted objects, done 2026-11-24, C-3-12; and the
         collector's speed: trial counts in the objects' own counts and colours in the header's free bits, measured 3x
         on a loop that keeps 2,000,000 lists) `object.hpp` over the object model's own kinds (an instance and the attribute storage of every built-in
         base, dicts, weak references): a BUFFERED flag and the candidate buffer, an object that dies while buffered
         freed when the buffer is next walked (no room in the header for its place; a compaction when half of it is
         dead); a traverse and a clear per kind (`traverser(Kind)`, `clearer(Kind)`, as `destroyer`), each naming
         exactly the counted references the kind's release lets go of (a reference too many would free what lives; one
         too few only keeps a group); trial deletion and gc.c's sequence in the model's order; `object_binding.cpp`
         given `collect` and `ring`, and `make object-test` run with `World(cycles=True)`. (H2) the runtime's kinds
         (`runtime.hpp`): tuple, list, set, cell, function (closure, defaults, its dict), method, builtin, super, the
         iterators, views, slice, proxy, traceback and frame, lazy import, the abc data, the prelude's natives, and a
         generator's frame, whose traverse the backend emits; and whether a class is a counted object (C-3-12).
         (H3) `gc`: collect, get_count, get_stats, is_tracked, is_finalized, the threshold and the looks (exact: CPython's
         points; lean: gc.collect, the runtime's looks, exit). (H4, the exit, done 2026-11-23: DECISIONS, C-9-13; the exit is
         finalize_modules' sequence with its collections, over a trace in CPython's view since modules and classes are
         immortal here; review A43's fixes and `_abc`'s weak references done 2026-11-24: DECISIONS, C-7-19, C-9-13's row
         `abc`; the known gaps that entry and the one of 2026-11-23 list). (H5, done: the seven cases joined the compiled
         baseline as each passed, and review A41 was codex's of the collector, `7355673..256985b`.)
       * 3c, classes as counted objects done 2026-11-24 (C-3-12 compiled; DECISIONS; RL-929, RL-932): D-19's summary
         ("classes ... are reference-counted like any other"), the model first (`RefClass`), then the header. The proxy gap
         left from it is closed (2026-11-24, C-3-82): a mappingproxy of a class's dict holds the dict (`dict_view`), not
         the class. Left from it: a metaclass of the program's with `__del__` stops by name (its
         finaliser at each class's death, slot_tp_finalize on the class), when a class is made with it and when it is stored
         later (RL-1038, 2026-11-29); a class the runtime's own code makes (a prelude's,
         the bootstrap's) is immortal, as a C type is, and what a program stores on the import system's classes, which are heap types in CPython, is let
         go of where their module is wiped at the exit (RL-1041, 2026-11-29), which holds for a prelude that makes classes on a program's behalf
         too (none is known).
       * A class's basic weak reference (CPython's: its bases' lists of subclasses, `tp_subclasses`, hold one for as long as
         the class lives) is not there: `weakref.getweakrefcount(C)` is one less, `weakref.ref(C)` is a new object when the
         program holds none (CPython's is the same one each time), and (until 2026-11-29, RL-1047) a program's `hash()` of it was not the
         hash `_abc` keeps for the class, which an answer `_abc` caches follows: now a reference with no callback reads and
         fills the class's kept hash (`_class_reference_hash`), so what is left is the identity and the count. Found 2026-11-24 with `_abc`'s
         weak references (C-7-19 counts references as differences for it). Since RL-938 `_abc`'s hash is the class's field
         (`ClassObject::reference_hash`), which a program's reference with no callback reads and fills (RL-1047), and which
         goes when the class's bases are assigned and the program holds no such reference, as CPython's reference dies then
         (RL-1074, 2026-11-29).
  * ~~**Gap, marked (2026-11-02):** L2 v1 has a type slot on every place, always `object`; the
    design's level table says every L2 expression carries the oracle's type.~~ Closed by phase 2's C1 (2026-12-09):
    `attach-types` produces `Fact.TYPES` for the program's own modules (`docs/l2.md` section 8, decision 3). No pass uses
    a type yet; one that does guards it with the exact class first.
  * Module globals in phase 1: a dict per module and a per-site cache (key version and index, as
    `LOAD_GLOBAL_MODULE`); the author's glue pass is phase 2, with the module dict as a view over
    the fields, modelled first (see "After Gate 0").
* Decided 2026-11-01: `cli_easy_slugs` no longer uses `unicodedata` (it kept the lowered
  requirements when `unicodedata` became \[P1\] the same day, review log D-8); licence questions are registered in `docs/licences.md` and settled when worth it, so zlib's
  licence and the source of the hash primitives (items 4 and 5 of `docs/targets.md` section 5)
  do not block the work.
* After phase 1, with the tricky targets: items 1 to 3 of `docs/targets.md` section 5 (function
  metadata at runtime, dead excluded calls, manifest growth for pycodestyle) and stateful
  multiple inheritance with built-in bases (tomlkit). Item 6 is done (`[dynamic]`, review log
  RL-56).
* Decided after the target reviews (review log D-7 to D-11): the tricky three follow phase 1;
  `unicodedata` is \[P1\] (spec v0.8, for later revision); `re` runs on a port of `_sre`, its
  licence entry L-08; 1a is staged by target; the copy protocol is \[P1\] and `pickle` stays
  \[P2+\].
* The target oracle (`make targets-check`): bytes, an authoritative recording on the pin, two
  hash seeds and the phase-1 configuration per target; `service_easy_tokens` records whole
  tokens and verifies one CPython signed (review log RL-71 to RL-86).
* Done when (the gate of 1a.1): `cli_easy_slugs` prints the recorded output under CPython 3.15.2, `eval1` and the
  compiled binary (`make targets-check TARGET_RUNNER=...` passes for it), and the generated C++
  is committed under `pipeline/examples/out/`. **Reached 2026-11-07**: `make targets-compiled` (the third leg, in
  `make check` and CI) builds the driver with `pipeline/build.py --run` and compares the bytes; the compiled
  `cli_easy_slugs` agrees with the recording. **Gate 1a.3 reached 2026-11-08**: the compiled `data_easy_sales` agrees with its
  recording (`make targets-compiled` checks both), after `_csv`, `_contextvars`, `_bisect`, `_random`, `_statistics`, `_heapq`,
  `sys.excepthook` and CPython's own `threading` compiled over the `_thread` prelude. **Gate 1a.2 reached 2026-11-08** with zlib (L-02 settled: zlib linked): the compiled `service_easy_tokens` agrees with its recording. The easy three are done compiled. The tricky three were run compiled the same day (DECISIONS 2026-11-08): each stops before its first line, at `configparser`/`optparse` (admitted the same day, C-7-48 and C-7-49), `_warnings`, `_opcode` (done, C-7-47), `importlib` (core, not provided yet), a staged `compile()`'s code object and `list` subclasses, in that order of dependence; C-7-49 compiled also wants the exception-group classes, which `contextlib.suppress` reads. `_warnings` done the same day (C-7-50 on all legs, C-7-51 compiled after `importlib`), with `_tokenize` (construction only) and `sys.path_importer_cache`. `importlib` done 2026-11-09 (C-7-52; DECISIONS): the markdown target now stops at `str.isspace` beyond ASCII (the Unicode database), the CLI target at `collections.OrderedDict`. The exception-group classes done the same day (C-3-49; DECISIONS), and `list` subclasses (C-3-51; `import traceback` and C-3-50 compiled). The staged `compile()` code object done the same day (C-8-11; DECISIONS): **`data_tricky_toml` agrees with its recording compiled**, the first of the tricky three, and `make targets-compiled` checks it. `collections.OrderedDict` done 2026-11-10 (C-3-52; DECISIONS): cli_tricky_check now stops at `_tokenize.TokenizerIter` (the C tokenizer), and compiled `inspect.signature` answers as CPython does (S-2 is the author's to revisit). str's predicates and case conversions beyond ASCII done the same day (C-3-53; DECISIONS): **`service_tricky_markdown` agrees with its recording compiled**, the second of the tricky three. S-2 revised the same day: function signatures at runtime are \[P1\] (C-3-24 compares output). The tokenizer done the same day (C-7-53; DECISIONS): CPython's lexer as its own C text under `runtime/src/tokenizer.cpp`; **`cli_tricky_check` agrees with its recording compiled, and with it all six targets** (`make targets-compiled`). `atexit` done the same day (C-7-54, C-7-55; DECISIONS): the end of a program is `Py_FinalizeEx`'s order, `threading._shutdown` then the handlers, and C-7-49 compiled now stops at `os.scandir`. The hooks of the way out done the same day (C-7-56, C-7-57; DECISIONS): `sys.excepthook` with `sys.last_exc`, `sys.unraisablehook` with its `UnraisableHookArgs`, `traceback.tb_next`. `os.scandir` and `dir_fd` for `stat`, `lstat`, `open`, `unlink`, `rmdir` done the same day (C-7-58; DECISIONS): **C-7-49 passes compiled**. Next, with every target agreeing: (the copying functions of `os` are done: `copy_file_range`, `sendfile`, `chmod`, `fchmod`, C-7-59; `utime` and the extended attributes, C-7-60; `shutil`'s copy and move functions run) (the ResourceWarning of an unclosed file is done: C-7-62, in flight and on the way out; the default hook's "Enable tracemalloc" line, which E-03 leaves out, is accepted and listed under D-20: the author's decision of 2026-11-14; done after it the same day: the two RuntimeWarnings of `io` and `os`, a bool as a file descriptor and line buffering asked of a binary file, C-7-63; queued from it: the source line `_warnings` prints itself when `warnings._showwarnmsg` is gone, a stop by name until 2026-11-15, when it was written with C-7-86) (`dir_fd` for `os.mkdir`, `access`, `readlink`, `symlink`, `link`, `rename` and `replace` is done: C-7-64, and C-7-61 has their rows) (the descriptor functions of `os` are done: `dup`, `dup2`, `pipe`, `pipe2`, the inheritable and blocking flags, `closerange`, `fchdir`, `fdatasync`, `sync`, `truncate`, `ftruncate`, `pread`, `pwrite`, `lockf`, `posix_fallocate`, `posix_fadvise`, C-7-65; the wait statuses, `waitstatus_to_exitcode`, `major`, `minor` and `makedev`, C-7-66; ownership, the ids and groups, the priority, `getloadavg`, `sched_yield` and `getrandom`, C-7-67; of `os` still stopping by name: the process functions (`fork`, the `exec` and `wait` families, `kill`, `system`), `fork` and `forkpty` are [P2+] by the spec (sections 3 and 7) and stay stops, and `wait3` and `wait4` give a `resource.struct_rusage`, a module the manifest does not have; `_signal` done 2026-11-11 (C-7-75, C-7-76 on the compiled leg; D-24, D-25, D-26; DECISIONS), with `os.kill`, `os.killpg`, `_thread.interrupt_main`, SIGINT as KeyboardInterrupt and an untimed lock wait that is a real one: generated code looks at a frame's start and a loop's turn, as CPython's evaluation loop does, and the build has `--fidelity lean`, which leaves those looks out; case C-7-11 compiled still waits for `gc`. Left from it: the looks CPython's C takes that the runtime does not (D-25 (e): `_sre` every 4096 steps, big-int multiplication, division and conversion to decimal, the start of `str()`, `repr()` and print; each a `check_signals()` where the C has it): **closed on 2026-11-14 as the author decided, C-7-85** (a match, long arithmetic and the conversions are left by a handler that raises; a handler owed runs in `str()`, `repr()`, print and their like before the object is asked), but for four differences the register's (e) names, which the author accepted on 2026-11-15 (nothing is owed for them): ints between 2**30 and 2**64 (CPython's 30-bit digits look, a machine word does not: closing it puts a test of the operands' size on every `*`, `//`, `%` and `**` of ints), a quotient of two long literals (CPython's compiler folds it; closing it is constant folding as CPython's, which the frontend does not have for arithmetic), the frames of `_pylong` in a handler's stack listing, and a prelude's `str()` of a number of its own in a message (a helper that takes the text without the check, site by site); the other places of D-25, (b), (c), (d) and (f), are accepted (the same decision), with the lint rule for (c) owed to `bella-lint`, and stay reopenable if a program needs them (the generator-expression calls could be lowered as CPython's loop, and the layout looks marked as the breaks are); the frontend gives a list, set or dict comprehension in a scope that can see a class (an annotation scope, a type alias, a type parameter's bound in a class) its own frame and CPython's name and qualname (`<listcomp>`, symtable.c's `ste_can_see_class_scope`), where it inlines them today, a conformance case first; the signal tests found, and C-3-61 fixed, the lines of a with statement's own work; the switch is read from the build command and `BELLA_FIDELITY` only: `bella.toml`'s `[runtime]` is to carry `fidelity` when it is read at all, with D-09's `assertions` beside it (nothing reads that table yet); `statvfs`, `fstatvfs`, `sysconf`, `confstr`, `pathconf` and `fpathconf` are done, C-7-68; `readv`, `preadv`, `writev`, `pwritev`, `readinto`, `eventfd` with its read and write, `memfd_create`, `mkfifo`, `mknod` and `splice`, C-7-69; the five `timerfd` functions, the nine `sched_*` functions and `sched_param`, `pidfd_open`, `ctermid`, `device_encoding`, `getlogin` and `getgrouplist`, C-7-70; the setters of ids (`setuid` to `setresgid`), `setgroups`, `initgroups`, `setpgid`, `setpgrp`, `setsid` and `setpriority`, C-7-71; the pseudo-terminal functions (`openpty`, `posix_openpt`, `grantpt`, `unlockpt`, `ptsname`, `ttyname`, `tcgetpgrp`, `tcsetpgrp`, `login_tty`), `chroot`, `unshare`, `setns` and posix's two input-hook functions, C-7-72; `posix_spawn`, `posix_spawnp`, `wait`, `waitpid`, `waitid`, `system`, `execv`, `execve` and `abort`, C-7-74: the four names of `posix` left without a body (`fork`, `forkpty`, `wait3`, `wait4`) say what they wait for when they stop; members and getsets say CPython's `__doc__` and are the kind CPython's are (C-3-56); a partial given no dict has none (C-3-57); what a sweep of ninety types still shows: `type` lacks `__basicsize__`, `__itemsize__`, `__type_params__`, a generator `gi_code` and `gi_frame`, a module `__annotations__` and `__annotate__`, a code object most of its members, `__text_signature__` and `__vectorcalloffset__` are nowhere, `SimpleNamespace` shows a `__weakref__`, `vars(UnicodeEncodeError)` stops at its `__init__`, and the preludes' own slots (`GenericAlias._ga_parameters`, a union's) are visible in `vars()` of their types) (`gc` done 2026-11-12, C-7-77; `except*` done the same day, C-3-16 and C-3-62, DECISIONS) (the report of an exception group and of notes done the same day, C-8-12) the built-ins' `__text_signature__` (so that `inspect.signature` answers for a built-in and for a class with neither `__init__` nor `__new__`), source lines in an uncaught traceback. Review F17 done the same day (RL-404 to RL-421; DECISIONS): thirteen fixed, two stops by name; left from it: replaying a staged text's compile-time warning through the program's filters (RL-414, a stop until then), a frame's locals inside an inlined comprehension (RL-409, a stop), the quadratic C++ of a long `elif` or `and` chain (seen under RL-417), RL-410 and RL-419 were decided by the author and done on 2026-11-10 (DECISIONS: the dry run confined with a note; the bootstrap classes' members back and guarded, the two namespaces' own names hidden and their listing stopped by name). **On the roadmap from RL-419:** split `bootstrap.py` into the import system and a start-up module of its own (`SimpleNamespace`, `GenericAlias`, `Union`, the pickling helpers) and re-home the runtime's primitives, so that `dir()` and `vars()` of `_frozen_importlib` and `_frozen_importlib_external` are CPython's and need no stop; to do when a program needs the listing. Seen with RL-419, measured again and done on 2026-11-11 (C-3-54; DECISIONS): what an AttributeError carries when an attribute cannot be set or deleted, the members' wording, and a function's `__dict__`, `__doc__` and own attributes set and deleted. `property`, `staticmethod` and `classmethod` done the same day as CPython's types are (C-3-55 on every leg; DECISIONS): their fields in slots no program can name, the members and getsets by the names table, the constructors, copies, names and docstrings as `descrobject.c` and `funcobject.c` have them; with it a slotted class's own names ("is read-only") and `__reduce_ex__` of a subclass of a C type. Left from it: the words of a wrong arity to `__get__`, `__set__` and `__delete__` called by hand (`del` of a partial's `__dict__` is refused since C-3-57, and `partial.__setstate__` given no dict leaves the partial with none: `drop_dict` in the model and the header). **Three divergences measured with C-3-57 and C-3-58 on 2026-11-11, all older than them, all in the order an object's attribute values are released; all three closed the same day:** `del obj.__dict__` of a class's instance (C-3-58; a method call as the first thing asked afterwards stays different, deviation D-23, which the author wants reconsidered: exact needs a call's load told from a plain one through L1, L2, the backend and both evaluators; ended 2026-12-10 with C4's method call, spec v0.88); and the kind of dict an instance has, which is its class's (C-3-59; DECISIONS): the values in the object for a program's class and a subclass of a built-in type of fixed size, a dict of its own that shares the class's keys for an `int`'s or a `tuple`'s subclass, an ordinary dict for a type written in C with its own dict slot and whatever derives from it (exceptions, `functools.partial`, an `lru_cache` wrapper, `types.SimpleNamespace`, `staticmethod`, `classmethod`, `collections.OrderedDict`, the `io` classes, `threading.local`), decided by CPython's own type flags and dict offsets in the names table. A fourth, found by the model's Hypothesis machine right after C-3-59 and closed the same day (C-3-60; DECISIONS): a class's shared keys have thirty places, and each instance made takes one as a key does, so a class that has made some thirty instances takes one more name and then none. Left from C-3-59: a type the table has no row for keeps its values in the object, as before, and nothing lists such types yet (the test compares some seventy types with CPython, not all the runtime presents); seen while sweeping: subclasses of `set`, `frozenset`, `bytes` and `bytearray` done 2026-11-12 (C-3-63, C-3-64); `bytes % ...` (PEP 461) done the same day (C-6-20); the S-1 entry points in compiled programs done the same day (C-3-65 and, compiled, C-3-13, C-3-21, C-3-22; typing's `NamedTuple` and `TypedDict` class syntax, `__bases__` assigned the bases a class has, `types.CellType`, a module's `__annotations__` and `__annotate__`; DECISIONS), noted from it: a compiled traceback through annotationlib showed the shim's line numbers (done the same day, C-3-67: the three shims keep every line of CPython's at its own number, `tools/tests/test_shims.py`; FORWARDREF of a hand-written VALUE-only annotate function goes through a native stand-in on CPython's own lines); `C.__bases__` and `C.__mro__` were a new tuple at each read (done the same day, C-3-68: one object each until replaced, model first); a staged text's annotate functions get no entry point (a stop by name); a type parameter's bound or constraints and its default share the compiled key (qualified name and first line), so both are declined and stop under STRING and FORWARDREF: an anchor in the compiled `Code` (the first expression's position) would tell them apart; match's runtime half in compiled programs done the same day (C-3-66; C-3-17, C-8-08 and C-8-09 pass compiled; `runtime/prelude/match.py` among the runtime's Python modules, a type's tp_name from the runtime, and eval1's from CPython's own message; the length hint through the old protocol's iterator; `str.join` through `PySequence_Fast`; `pipeline/tests/test_compiled_match.py`); no message in the runtime truncates a name to CPython's `%.80s` or `%.200s`, so a type name longer than that is printed whole; binascii's base32 both ways and the UTF-16 and UTF-32 codecs done the same day (C-7-79; C-7-07 passes compiled; `test_base32`, `test_wide_codecs`); `cmath` done the same day (C-7-80; C-7-08 passes compiled; `test_cmath`; DECISIONS), and from it a question for the author: of two NaN operands CPython's float `+` and `*` give the left one's NaN and the runtime's compiled ones the right one's (GCC commutes them), complex `+` the other way round; decided by the author on 2026-11-14: unspecified, like libm's last bits (spec v0.18; DECISIONS); `unicodedata` done the same day (C-7-81; C-7-15 passes compiled; `test_unicodedata`; DECISIONS): the pin's generated databases copied whole (`tools/unicodedata_source.py`) and unicodedata.c ported to `runtime/src/unicodedata.cpp`, under a prelude for its objects; found with it and fixed: `bytes` and `bytearray`'s own `__len__`, `__iter__`, `__contains__` and `__getitem__` ran a subclass's overrides (C-3-64); the runtime's stops that waited for the Unicode database are done the same day (C-6-21; DECISIONS: `int()`, `float()` and `complex()` of a str beyond ASCII, a format's digits, a % format's errors, `namereplace`, `__slots__` names); the path finder's discovery, `_suggestions` and traceback from its entries done the same day (C-8-13, C-7-82, C-7-83; C-7-02 and C-7-14 pass compiled; DECISIONS: `PathFinder.discover` lists the registry's modules in each entry, `_suggestions` a prelude over suggestions.c's choice with its two limits, `_walk_tb_with_full_positions`, `StackSummary._extract_from_extended_frame_gen`, `clear_frames` and unittest's `TestResult._is_relevant_tb_level` replaced, `tb_next` assignable, so unittest's reports and `assertRaises` work compiled); left from it: traceback's suggestion for a raised AttributeError or NameError reads the innermost frame's locals and stops at `tb_frame`, as do `walk_tb`, `walk_stack` and `capture_locals` (`extract_stack`, `format_stack` and `print_stack` of the running stack done 2026-11-13, C-7-84: the runtime's frame chain through `StackSummary.extract`, and a frame object of the runtime's own where a traceback's entry stood for its frame; DECISIONS); review F21 of the day's last three commits done the same day (RL-430 to RL-444, review log; DECISIONS), and from it, open: the two copies of str's character properties, `unicode_tables.inc`'s ranges behind `unicode.cpp`'s predicates and CPython's type records in `unicodetype_db.inc`, to become one (done 2026-12-05 with D2: `unicode.cpp` is unicodectype.c over the records, the range tables gone; RL-438: the records answer every predicate; a step of its own with C-7-81's sweep); the METH_O and `_PyArg_CheckPositional` helpers about twenty preludes each type again, to become primitives every prelude has, as `_unpack_keywords` did for the clinic parsers (RL-439; the primitives `_cfunction_o` and `_cfunction_fastcall` done 2026-12-05 with D2, used by unicodedata and cmath, the others' own copies moved when each is touched); the direct-run blocks of nine test modules that miss tests and two modules without one (`test_bytes`, `test_collections`, `test_complex`, `test_generators`, `test_posix`, `test_review_2026_11_04`, `test_staged_compiled`, `test_thread`, `test_union`; `test_instance_dict`, `test_review_2026_11_09`), to become one runner that calls every test of a module, with a check (RL-443); `list.__iadd__` and `list.__imul__` as attributes (done 2026-11-13, C-3-51); a name of the names table read after the program deleted it, a native module's, a builtin or a module's own first name (done 2026-11-13, C-8-14: each module's names recorded once it is filled; DECISIONS); from the sweep of the manifest's modules made with them (118 modules, 101 with CPython's public surface name for name), the names the runtime does not have yet and stops at: builtins' `locals` (the author decided on 2026-11-14: `locals()`, `vars()` and `dir()` answer for every function, from the frame's record of its locals; **done 2026-11-15, C-8-15 and C-8-03 compiled** (DECISIONS): a code record says where its frame keeps each name CPython's code has, the frame record points at the frame's variables, and a class body's frame at its namespace; left as stops by name: the three inside a list, set or dict comprehension, whose variables are the frame's around it while it runs (PEP 709), and `eval`/`exec` in a function with the frame's locals, which can now be given the same dict: next there), `aiter`, `anext` (both done 2026-12-26, C-7-116), `__build_class__` and `__debug__` (`input` and `breakpoint` done 2026-11-13, C-6-22, and the six names site adds taken out of the names table, as the spec's Builtins row has them: a compiled program answers as `python -S`; DECISIONS), fifty of sys, which the spec's sys surface leaves \[P2+\] or \[X\] (`displayhook`, `breakpointhook` and their originals, `abi_info`, `gettrace`, `getprofile`, `getrefcount`, `path_hooks`, `call_tracing`, `getdlopenflags`, the lazy-import switches, the rest CPython's internals), `zlib.__getattr__`, `_locale._DATE_FMT` and `_ast._is_abstract`; a warning of the runtime's own needs `warnings` in the program's closure (`breakpoint()`'s D-11 warning in a program that imports it nowhere stops at the import; the author decided on 2026-11-14: such a program prints the warning as CPython's C does when it cannot import the module, `show_warning`, with a deviation for what still differs, and `copyreg` stays a stop by name; **done 2026-11-15, C-7-86 and D-27** (DECISIONS): the runtime's own import of `warnings`, and of `io` for the source line, does not find a module the program does not hold, the C's printing is ported whole with `display_source_line` and `_Py_FindSourceFile`, and the file's encoding is found by CPython's file tokenizer over the runtime's copy of its lexer; the stops left there: `warn_explicit` given `module_globals` (the older one; the C then prints the loader's line as it stands, one more place D-27 will name), a `sys.stderr` that was deleted (the C writes "lost sys.stderr" to its own stream), a bool as the descriptor of the source file, and an `io.TextIOWrapper` the program replaced when the tokenizer failed after it found an encoding); `input()` at a terminal reads the C stdin as CPython's does, so a program that also reads `sys.stdin` there mixes two buffers, as in CPython; the names of the names table the runtime lacks are a list under version control since 2026-11-13 (`tools/missing_names.py`, `conformance/names-baseline.txt`, held by `test_missing_names.py`: 271 names, of which 185 are the dialect's own; C-3-69 and DECISIONS for the first fifty-two off it: the callables' and the singletons' own slots, the docstrings of slot wrappers and of the built-in types' methods, `builtins.__debug__`, `_locale._DATE_FMT`, `zlib.__getattr__`, `_ast._is_abstract`), and what is on it and could come off next: `__getattribute__` of the nine types whose lookup is their own (module, super, type, method, the weak proxies, `types.GenericAlias`, `typing.Union`, the lazy import; the generic thirty-three done the same day), (the iterators' `__length_hint__`, `__reduce__` and `__setstate__` done the same day, C-3-71, with `reversed`, `enumerate`, `zip`, `map`, `filter` and `iter(callable, sentinel)`: `operator.length_hint` and `copy.copy` of a built-in iterator answer; DECISIONS) (`__reduce__` of a range, a slice, `Ellipsis`, `NotImplemented`, a built-in function, a bound method, the descriptors and the method-wrapper done the same day, C-3-72: `copy.copy` of a bound method answers; seen with it and left: an inherited built-in method called with the wrong number of arguments names the receiver's type when the receiver's type has its own `tp_getattro` or the call goes through the bound object (`k.meth.__reduce_ex__()` says `method.__reduce_ex__()` in CPython, `b = range(3).__reduce_ex__; b()` says `range.__reduce_ex__()`), and `object` in the runtime either way: left as it is, the author's decision of 2026-11-14, since D-08 leaves a built-in exception's wording free; for the sweep of messages if D-08 is tightened) (`~` on a bool with its DeprecationWarning, and the comparisons that `types.SimpleNamespace`, `types.GenericAlias`, `weakref.ref`, `_contextvars.Context` and a ParamSpec's `args` and `kwargs` name and decline, done the same day, C-3-74; left from it: the runtime's other stops at a DeprecationWarning, which can now warn the same way; **done 2026-11-19, C-6-23** (DECISIONS): `__index__`, `__int__`, `__float__` and `__complex__` answering with a subclass's instance, and `complex()` given a complex as a part, warn and give CPython's value, with RL-448 to RL-450 found on the way (an exception the C replaces kept the first one as its context in sixteen places of the preludes); `generator.throw(type, value, tb)` done the same day (C-3-75, with RL-451 and RL-452); the unsigned arguments (C-7-90: a start value of `zlib.crc32`, `zlib.adler32`, `binascii.crc32` and the combine functions outside 32 bits warns `integer value out of range` and is cut, and -1 is taken without a word, where every value outside 0..2**32-1 stopped) and an abstract AST node class instantiated (C-7-91, RL-453) done the same day; still stops, each to be done with its case: a subclass of `struct.Struct` and `Struct.__init__` with another format than `__new__`'s (3.15's rules between the two, with a FutureWarning and three DeprecationWarnings: a step of its own), and the import system's two for a module without `__spec__.loader`, which only `warn_explicit` with `module_globals` reaches) (`cell`'s comparisons, hash and repr done the same day, C-3-70, compiled only: the evaluators' own closure cells do not compare as CPython's), (`mappingproxy`'s `|`, `|=`, `reversed()` and comparisons done the same day, C-3-73: `proxy | dict` raised TypeError where CPython merges; with it `UnicodeTranslateError.encoding`, the Unicode errors' members as `PyMember_SetOne` has them and their `__str__` checks, `OrderedDict | frozendict`, and a proxy's hash in all 64 bits; DECISIONS) `ast.AST`'s attribute slots; the operator table (`binop:`, `iop:`, `cmp:` rows of the names table) measured over every type the missing-names program reaches and not a fixed set, so that an operator the runtime lacks stops by name (a mappingproxy's `|` raised TypeError until C-3-73); seen with it: a static method of a built-in type is the builtin itself in the type's dict where CPython's holds a `staticmethod` (`vars(str)["maketrans"]`), and an abstract AST node class instantiated still stops where CPython warns; a slot wrapper's `__doc__` and `__text_signature__` stop by name (`list.__add__.__doc__`); the frame a signal handler is given is to carry its record as traceback's frames do, so that `traceback.print_stack(frame)`, `format_stack(frame)` and `extract_stack(frame)` list the interrupted stack in a handler and `repr(frame)` is CPython's (the author's decision of 2026-11-14: traceback reads it, the program still cannot, E-02 unchanged; a frame walked after its handlers have run stops by name; **done 2026-11-15, C-7-87**, compiled leg: DECISIONS); done on 2026-11-15, C-7-88 (DECISIONS): traceback's own suggestion for an AttributeError or a NameError formatted with its traceback, which stopped at `tb_frame` and so ended any program that printed such a traceback (`traceback.print_exc()`, `logging.exception`, a unittest failure); the names of the frame that raised come from its traceback entry, or from the frame while it runs; a frame that is over and whose locals went with it stops by name until the collector (RL-222, case C-9-11 recorded for it); seen on 2026-11-14, put to the author on 2026-11-15 and **decided on 2026-11-19: left as it is, deviation D-28** (case C-7-89, DECISIONS): the runtime's own report of an exception (uncaught, `sys.excepthook`, the unraisable hook) ends with the exception's own message, without what traceback's `_print_exception_bltin` adds to the last line of an AttributeError, a NameError, an ImportError and a ModuleNotFoundError or puts in its place for a module of the standard library, while traceback's own functions compiled give them (C-7-88); nothing to do; a C module's class that allows it (ast's node classes) with a name deleted is not recorded and stops as before; left from it: the prelude's cost per call (a sweep of the whole database is 27 times CPython's time; done 2026-12-05 with D2, one primitive per operation; the grapheme iterator's native state left open with RL-436, 32 times CPython's time, its one standard-library user traceback's caret line); `pathlib.Path.write_bytes` makes a memoryview (\[P2+\]), which stops C-7-10, and C-7-01 makes one itself (the author decided on 2026-11-14: a minimal memoryview is \[P1\], one-dimensional views of octets over bytes and bytearray, the export count in the model first; DECISIONS; to do, a case first); a program's closure does not reach what a prelude function imports: `object.__getstate__` (and so `__reduce_ex__`, `set.__reduce__`, `bytearray.__reduce__`) imports copyreg as CPython's `_PyType_GetSlotNames` does, which stops by name unless the program imports copy, pickle or copyreg itself, `import queue` stops ("the standard library: step 3b"), and a program that imports `logging` stopped at `sys._getframe` (done 2026-11-12, C-7-78: `findCaller` replaced through `[replaced]`, the call sites from the runtime's frame chain; DECISIONS). Seen with `atexit`: a built-in module imported again after its entry left `sys.modules` is the same module object (CPython's multi-phase modules are made anew); to settle as a second creation or a stop. Seen 2026-11-08: the committed `fact_big.cpp` changes in its synthetic names
  (`_format3` to `_format4215`) when the slice's process has lowered the prelude units first, as the frontend's
  `_counter` is one per process; numbering per module (reset where `_TAKEN` is filled) would make the committed
  output a function of the program alone. Not done yet.

## 5. ~~Staging prototype~~ Done 2026-11-01 (`docs/staging.md`; S-1 to S-5 wait on the author)

* Why: review log D-2 and RL-50. `dataclasses`, `namedtuple`, `enum` and `typing` build code
  with `exec` at definition time; spec section 8 stages it, but the contract between the
  staged result and the runtime is unproven.
* Implement review log D-5 here (decided 2026-11-01): a compiler-generated `__annotate__` that
  answers VALUE, FORWARDREF when every name resolves, and STRING, and the `annotationlib` shim over
  it, so that `@dataclass`, `NamedTuple`, `TypedDict` and `singledispatch` read annotations while
  the module runs (spec section 8). Case C-3-13 is the target.
* To do: prototype one `@dataclass` and one `namedtuple` whose definitions have observable
  effects (a default factory that counts calls, a field order printed at definition, an
  `__init_subclass__` hook), with a conformance case each first. Try both mechanisms the
  review names: stage-time `exec` keyed by call site and source hash, and compiler intrinsics
  for the known users. Record the choice in `docs/DECISIONS.md`.
* Done when: both programs print CPython's trace under the compiled runner (or under `eval1`
  plus the staged artefact, if the runner is not there yet), and 1b has a mechanism.
* Done 2026-11-01. Staged texts, keyed by call site and text, with probes for literal
  `namedtuple` calls; intrinsics compared and rejected. C-8-08, C-8-09, C-3-21 and every other
  \[P1\] case, and the three phase-1 targets, print CPython's output under the replay model
  (`make staging-check`). `eval1` cannot run a class, so the replay runs the staged code as
  bytecode compiled at build time in its place. D-5's shim and tables are in
  `runtime/shims/annotationlib.py` and `pipeline/staging/annotations.py`. What remains moves
  to task 4: compile the staged texts through L1 to C++; generate each `__annotate__` and, beside
  it, the second entry point, which needs the L2 grammar to express name loads through a given
  mapping (decision S-1; prototype `pipeline/staging/annotations.py`; done 2026-11-12 by lowering
  the generator's evaluators, whose loads are calls of `annotate_rt.py`, C-3-65); give compiled functions the
  attributes the shim reads (`__globals__`, `__builtins__`, `__closure__`, `__defaults__`); provide
  the shim's `_bella` hooks and the refusal in the runtime; write the `bella-lint` warnings for
  `@dataclass` and `make_dataclass` inside functions (S-3). Open: the layout half of staging (field
  sets, MROs taken as facts), which the prototype does not use, under spec section 8's input rule.
  The other phase-1 shims (`threading`, `socket`, `subprocess`, `asyncio`, `_thread`, `codeop`) are
  still to be written.
* Revised 2026-11-01 after the reviews astra-low-05 and gemini-4-argon-high-04 (review log RL-88
  to RL-112) and decisions S-1 to S-5.

## 6. ~~Report~~ Done 2026-12-01 (`docs/gate0-report.md`)

* Write `docs/gate0-report.md`: what the closure found, which clauses pass, which the model
  changed in the design, what the toolchain probes say about GCC 16 (`make probes`), and the
  measured compile time of the slice. That document is review round four's input.

## Phase 2

**Closed 2026-12-20: the gate is reached at `864c9a2` (DECISIONS, that day).** What its work list still held was phase 2.5's
(DECISIONS, 2026-12-20; closed 2026-12-25): the typed path widened, imports and the general code, then C5, C6, the emitter's port onto L4 and G1.

The work list, `docs/phase2-work-list.md` (2026-12-03): everything decided for phase 2. The gate (A1) is in design section
11; the order (A2, the author's A): B1 (done), A3 the benchmark set and baseline, B2 with D1, the batch, C1, C2, C3, C4, C5,
C6 (DECISIONS, 2026-12-03). Amended 2026-12-09 (DECISIONS, the author's approach refined): after C1 (done), **the integer loop
slice**: `total += i % 7` through the whole typed pipeline (minimal L3/L4 by need; type facts identical cold and warm, by a test;
the C++, the range certificate, the boxed fallback for subclasses and overflow, the timing; exactness tests from the start; E1
with it), then C4 (`fib`'s direct calls, then the method benchmark), then C3 widened, then the emitter's port onto L4, C5, C6.
Amended 2026-12-11 (DECISIONS, the author's D after codex's view): after C4's class call, the gate's rows that miss their bar,
each as its own item, `fib` first (half CPython's time; first the boxed body's temporaries in a scope only a failed guard
enters); typed method bodies over a program's classes back to the author; C3's loop regions when a row shows loop control worth it. Amended 2026-12-11 (Question 87): `methods` next, by C1's program-class vocabulary brought forward, then C3's loop regions for `strings`, then `dicts`.

* **A3, the benchmark set** (done 2026-12-03): `bench/`, `tools/bench.py`, `make bench`; the baseline at phase 1's close is
  `bench/baseline-phase1.json`. Nuitka's environment: `build/nuitka-env` (the runner's docstring says how to make it). The
  profile put D5 (link order; done 2026-12-04, DECISIONS) and D6 (`list.sort`'s direct compares for ints, floats and latin-1 strs) on the list for the author's decision.

* **B2 with D1, module globals in cells** (detailed by the author 2026-12-04, DECISIONS; `docs/l2.md` decision 6): the model
  first, then the header, the pass, reads, writes, module attribute sites and the hold (a function holds the namespace;
  D-36's 36 rows looked at again). D7 (a comprehension's adds) placed in the batch. Built 2026-12-04 (DECISIONS): points 1, 2,
  4 and 5 and D1 (C-8-29, C-8-30); point 3 dropped by the author's A (its premise, that the hold makes D-36, refuted by the
  exit's trace; D-36 narrowed to the C modules, spec v0.82). B2 is done. Question 83 answered A (D-38, spec v0.81): CPython 3.15.2's specialised module reads
  (gh-162565, gh-156399) are registered; **when the pin moves**, D-38 is looked at again.
  Found with its profile, for the batch: `cpython_find` hashes two `string_view`s each time an instance is made
  (`refuse_getattribute_override`, `allocator_is_objects`), 41 million instructions of the methods row's 3,600 (1.1 per cent).
  Done 2026-12-05 with the batch: measured again, the cost was the store of an attribute the type lacks
  (`refuse_absent_data_descriptor`, 6.4 per cent of the row), now a memo per class (DECISIONS).

* **The batch** (A2's fourth step): D6, D7, D2, D3, F7 and `cpython_find`'s hashing. D7 done 2026-12-05 (DECISIONS; C-3-100:
  a comprehension adds by the operation at the item's position; sort -21.9 per cent). D6 done 2026-12-05 (DECISIONS;
  C-6-31: a sort of exact ints, floats or strs compares them directly; sort a further -45.8 per cent). D3 and
  `cpython_find`'s hashing done 2026-12-05 (DECISIONS: an ASCII str is its own units and is scanned 32 bytes at a time, the
  deep reprs at CPython's time; the attribute-store refusal asks a memo per class). D2 done 2026-12-05 (DECISIONS: str's
  predicates and case mappings read CPython's own records through a port of unicodectype.c, the range tables gone;
  unicodedata one primitive per operation, 8,870 instructions a property to 2,620; the conventions' checks primitives every
  prelude has; `test_character_records` holds every code point to CPython). The author's answers of 2026-12-06 (DECISIONS):
  D9 and D8 join the batch (a memo per class; an intrinsic found once per site, a slice made directly), D10 A (a shared
  empty `**kwds` for preludes, audited and held by a test), D11 profiled, D12 measured then its body called directly, F7 C
  (both tables removed, section 8's sentence drafted for the author). D9, D8 and D10 done 2026-12-06 (DECISIONS: `x[1:]` 5,150
  instructions to 1,385, `int(s)` 3,650 to 2,185, a prelude function 3,200 to 2,620; `test_object_init_of_c_types`,
  `test_prelude_keywords_read_only`); F7's tables removed and the spec's words approved (v0.83); D12's C measured (making a
  comprehension's function is under 0.01 per cent of A3's rows). D11 profiled 2026-12-06 (the work list's D11, and D13 and D14
  that it found: builtins written as preludes, `min(a, b)` 10 times CPython's time; a loop over a prelude iterator ends by two
  C++ throws, 25 to 38 µs against CPython's 0.5); the author's answers of 2026-12-06: D11 A, D13 A, D14 B (C++ where it can, DECISIONS), D14's layout A (native
  kinds). D11, D13, D14 and D12's B done 2026-12-06 (DECISIONS); `print` measured on its
  own (D13's answer): D15, `print` and `_io`'s write paths: the author's A (2026-12-07); `print` in C++ done the same day; next `_io` in steps, its order the author's B (2026-12-07): the four base classes first and `StringIO` (both done 2026-12-07, `runtime/src/io.cpp`), then the write path: `FileIO`, the buffered classes and `TextIOWrapper` with `IncrementalNewlineDecoder` done 2026-12-08 (the prelude's text, buffered and file classes all C++ now); review G53 (agy, narrow) of the three steps done 2026-12-08 (RL-1180 to RL-1186, all fixed). Seen in passing: `print`'s `write_object` looks the file's `write` up through the generic plan each time, 36 per cent of `print(i, file=f)`'s 6,689 instructions; a cache site there is the next saving. B3, `_datetime` in C++ (the author's C on RL-1168), done 2026-12-09 (`runtime/src/datetime.cpp`; `datetime` is CPython's C module); D-20's and section 7's words for it with the author (spec v0.86, drafted). Left from B3: `__text_signature__` of the runtime's C++ functions and descriptors stops by name (a missing name; the names table could record each method's, as it records its docstring), so `inspect.signature(datetime.now)` stops where `_pydatetime`'s function answered; RL-1168's intrinsics `__bella_tp_name__` and `__bella_type_name__` (frontend.py, call.cpp's `set_tp_name`, eval1's `tp_name_of`) have no user left, to go with the next frontend change. Review A54 (codex, 2026-12-09) of B3: RL-1187 to RL-1194, all fixed but RL-1193 (D-35); left, older and runtime-wide: a stored bound method of a C++ type (`m = obj.weekday; m(1)`, `I(5).bit_length` too) names the defining type in its argument errors where CPython names `type(obj)` (RL-1192's second half), to the author by class with a count of use.

* **The integer-loop slice** (2026-12-09, `docs/typed-slice.md`): built. `pipeline/l3/` (typed bodies: exact ints, machine
  ints under certificates), `pipeline/l4/` (the typed body's C++, wf4), the emitter's typed block and labels, the runtime's
  `is_exact_int`/`is_range_type`/`py_mod`/`int_add_i64`; the loop row 16.6 ms against CPython's 161. E1 done the same day
  (RL-494). C4's `fib` done the same day (direct calls under a guard at each call; 155 -> 44 ms, CPython 33;
  `docs/typed-slice.md` section 5). The per-call costs done 2026-12-10 (the frame's counters inline, `rt::Owned` in typed
  bodies, `load_global_cell`; 44 -> 26 ms, CPython 33 to 37; none adds compile time to the boxed code). The method
  benchmark begun 2026-12-10: a class statement's static attributes are promoted fields where the dict is inline, as
  CPython 3.13's inline values keep them (`RefClass.promote`, the header's `promote` and `lay_out_fields`, `type.__new__`;
  a subclass that cannot hold one keeps it in the dict; C-3-101), and an unexposed instance's release takes no allocation;
  `methods` 685 -> 593 ms (CPython 62). A method call without a bound method object done the same day (LOAD_ATTR's method
  form, `_PyObject_GetMethod`: the model's `Runtime.load_method` with the oracle's `install_method` and `call`, the header's
  `load_method` in lockstep, the runtime's, L2's `GetAttr.method` and `Call.method`, eval1's and eval2's on the host;
  C-3-102); it also ends two older differences: an AttributeError a property or an empty slot raises in a method call had
  the name and object, which CPython's method form leaves off; and a method call after `del obj.__dict__` gave the object
  an ordinary dict, where CPython's gives none (D-23: the model's and the header's `plan_at(..., method)`, C-3-58's rows;
  ended, spec v0.88). eval1 and eval2 still differ in one row, a plain read after such a call
  (`pipeline/tests/test_instance_dict.py`: the host has no read of an object's managed dict that makes none). `methods` 593 -> 548 ms (CPython 61), 10,200 -> 8,430
  instructions a turn. The C types' methods (`lst.append(x)`) were read as before, a bound built-in each time, which review
  A55 found not exact (RL-1196: a descriptor on a foreign receiver raised before the arguments); since its fixes
  `method_descriptor` and `wrapper_descriptor` are method descriptors as in CPython, given unbound and checked at the call. A type lookup cache done the
  same day (CPython's method cache, `_PyType_Lookup`: 4,096 entries keyed by a class version and a name, filled by a walk;
  every write to a class's dict through `ClassAttrs`, which bumps first; a class whose metaclass's `mro()` gave its MRO has
  no version, nor one derived from it, as `type_mro_modified` leaves it; model first, `TypeCache` checked against the walk,
  the oracle's sixth class shape; the header's checking mode compares every hit; C-3-103, which also fails at 54757fe
  compiled, where a site kept a stale method; abc's memo refuses a class with no version; `type.__call__`'s check of
  `__getattribute__` one lookup, not three): `type_lookup` 980 -> about 290 instructions a turn, `methods` 8,430 -> 7,320
  a turn (2,530M -> 2,196M; the wall time was not measured cleanly, the host loaded); start-up 48.2M instructions, of which
  `ClassAttrs::set` is 1.72% inclusive (the map's insert with the bump; 0.4% its own). A store's site done the same day
  (CPython's `STORE_ATTR_INSTANCE_VALUE`; `docs/design.md`, "A store's site"; model first, the oracle's store sites and
  `store_run`, object-test's binding; C-3-105): the store path 1,020 -> about 420 instructions a turn, `methods` 7,310 -> 6,700 a
  turn (2,194M -> 2,011M), 347 ms (CPython 68, the host at load 5; 548 before the type cache); `strings` and start-up
  unchanged. Its cost: each target about 1 MB larger (1.1%), the code of `BELLA_SITE()`'s guarded static at each store
  (234 bytes a site at -O1, 343 at -O0; rows has 17,622 sites and 3,887 of `BELLA_INTRINSIC()`). Both made cheaper the same
  day: a site's slot a pointer constant-initialised to null and filled out of line, no guard, a statement expression; an
  intrinsic's site a `constinit` static (`docs/design.md`, the inline caches): 62 bytes a site at -O1, 26 at -O0, 0 for an
  intrinsic's; a site compiles in 1.1 ms at -O1 (5.0 before) and 0.56 at -O0 (3.2); each target 10 MB smaller (rows 83.6 ->
  73.2 MB, its code 67.9 -> 62.7). `methods` 2,011M -> 2,029M instructions and `strings` 1,899M -> 1,890M, both from where the
  names land in a class's `field_index` (a map keyed by the name's address: the same 1.2M lookups at deaths, 21 -> 28
  instructions each); an index that does not depend on addresses is a later item of C4's, and so is one for `constructors()` (`call.cpp`, a C type's constructor by the class's address, asked at each class call: `methods`' 303k lookups 29 -> 42 instructions each after the class call's step, where nothing of its own changed). A class call's path to `__init__` done 2026-12-11 (CPython's `CALL_ALLOC_AND_ENTER_INIT`: each class keeps its `__init__` while its version holds, made from the class alone before `__init__` runs, an entry naming no function for a class whose calls take the generic path; `docs/design.md`, "A class's call"; model first, the oracle's class calls, object-test's binding; a build with `BELLA_CHECK_INIT_ENTRY` over the six targets and the C-3 cases; C-3-106, not under eval1, whose own frames keep an object past a handler): a class call 3,070 -> 1,800 instructions with its `__init__`, `methods` 6,760 -> 5,450 a turn (2,029M -> 1,636M; `__new__`'s call and the lookups gone, and `call_with_first` keeps fewer than eight arguments on the stack, not in a heap block); `strings` and start-up unchanged; each target 5 to 10 KB larger; the wall time not yet measured (the host loaded). CPython hands the arguments to `__init__`'s frame from a place's second run, where a compiled call holds them to the end: D-45 (Question 85, the author's A, spec v0.90). Review A56 (codex) of the three C4 steps: no regression, two older differences of the specialised instructions' class registered as D-46 and D-47 (Question 86). Next: the gate's failing rows, `fib` first (DECISIONS 2026-12-11). `fib`'s first step done the same day: the boxed body's temporaries after the entry's label where a typed body resumes only there (`docs/typed-slice.md`, the per-call costs): 256.5 -> 228.5 instructions a call, 29.0 -> 23.1 ms (CPython 31.9; the bar 16). Its second the same day: a function with a typed body has a `MarkedFrameGuard`, each return marked by the emitter, no `std::uncaught_exceptions`, its exit inline: 228.5 -> 172.5 instructions, 23.4 -> 15.2 ms against CPython's 33.1 in the same minutes: **`fib` within the gate's bar** (0.46; the gate's quiet run decides). The rows then measured (ratios to CPython, the host loaded): `methods` 4.2, `strings` 2.7, `dicts` 2.2, `json` 1.75, `sort` 0.78. `strings` and `dicts` share their costs (a str made, `+` of two strs, `str(i)`, `hex(i)`): `+` of two exact strs straight to str's concatenation, the text made once and an ASCII one not scanned (2026-12-11, `pipeline/tests/test_str_concat.py`): `strings` 279 -> 220 ms (CPython 102), `dicts` 352 -> 278 (CPython 155). An int's text the same day (an immediate's decimal and base digits from a stack buffer as an ASCII str; `str(x)` of one argument straight to `PyObject_Str`, CALL_STR_1; `pipeline/tests/test_int_text.py`): `strings` 220 -> 196 ms, `dicts` 280 -> 258. A method call on a built-in type's object without a bound method object done the same day (CPython's `_PyObject_GetMethod` for an exact int, float, str, bytes, bytearray, list, tuple, dict or set, `dictless_builtin` in `ops.cpp`; the model's empty `__slots__` shape, `test_a_dictless_objects_method_comes_with_it_c_3_107`; C-3-107): `strings` 1,432M -> 1,251M instructions, 197 -> 166 ms (CPython 104, 1.60); `dicts` 1,757M -> 1,574M, 260 -> 234 ms (CPython 154, 1.52). `hex`'s call through `call_builtin` measured again: its own cost is about 31 instructions a call, not 230 (the rest is `to_base`'s work). siphash13's round inlined the same day (GCC had kept it a function of its own, the four words through memory at each of its five places; `pipeline/tests/test_str_hash.py`): `dicts` 1,574M -> 1,532M instructions, about 226 -> 219 ms. An ASCII str's text written into the str itself (a concatenation of two ASCII strs, an immediate's digits, `hex`, `oct` and `bin` of one; no text made elsewhere and moved in) and an exact str's death without `dealloc`'s walk the same day: `strings` 1,251M -> 1,098M instructions, about 161 -> 141 ms (CPython 97); `dicts` 1,532M -> 1,420M, about 213 -> 200 ms (CPython 151; the host loaded). Review A57 (codex) of the day's steps to C-3-107: no regression; RL-1203 registered as D-48. Measured against CPython's own counts (callgrind, the start subtracted): `strings` 3,190 instructions a turn against 2,360, about 1,040 of them the boxed loop's control and the body's dispatch (the loop's counter itself about 66 a turn, measured 2026-12-12 by hand-patching the kept C++; see the regions' ceiling below); `methods` 4,990 against 1,880 and 58 instruction-cache misses against 1.7. Question 87's 1 A done 2026-12-12: C-3-108 first (a program's class through its methods, what may change between a place's runs); a cache entry keeps its field's place on every kind (model first); a program's classes in C1's vocabulary (`__main__.Point`); typed bodies with object locals, attribute reads and stores at their own sites asked inline, direct method calls and a class's call entered directly into `__init__`'s typed body (`docs/typed-slice.md` section 6, design's "A typed body's attribute sites"; `pipeline/tests/test_typed_methods.py`): `methods` 1,611M -> 892M instructions, instruction-cache misses 19.2M -> 1.7M, 257 -> 124 ms against CPython's 65 (1.9; the host loaded). What is left of a turn is mostly an instance's birth and death (two vectors, two or three allocations, four hashed lookups at release, the collector's candidate buffer): the layout and the collector are the author's, with numbers, later. Found by the model's self-test (seed 99991): a class whose metaclass's `mro()` lists a class `__bases__` cannot reach does not see that class's later special methods in its slots under CPython; registered by the author as D-49 (Question 88, spec v0.93), the oracle comparing no such class call. Behind it on the same seed, an older difference to reduce: the order an object's attribute values die after `del o.__dict__`, a method call and two stores, after one of the oracle's rings on another instance of the class (the model of 2026-12-10 the same; a plain program without the ring agrees). Settled 2026-12-15: the oracle's own, not the model's or the runtime's. CPython's side of a method call named its object by reading `revival` and `tag` of it (`_norm`), a plain read, which gives an object whose dict was deleted an ordinary dict (CPython's rule and the model's `_settle`), where the model's side of the call read nothing; the ring only gave the class's keys an order other than the stores'. `_norm` names the program's objects before reading anything of them (a row in `refmodel/tests/test_cases.py`); seed 99991 clean at 60,000 operations, seven other seeds at 20,000. Review A58 (codex) of `9462257..b5dee47`: four build failures, RL-1204 to RL-1207, fixed with `pipeline/tests/test_review_2026_12_12_a58.py`; rerunning its eight programs found RL-1208 (older, exotic: an unwound method call's function dies before its object, the other way under CPython), for the author by class with the next question. Question 87's 2 A, the regions' ceiling measured first (2026-12-12, `strings`' kept C++ patched by hand, instructions a turn with the start subtracted, best of seven in the same minutes): now 3,187 (141 ms, CPython 97.8: 1.44); a machine counter alone 3,121 (1.42); a region as the typed lowering stands, its body's calls generic, 2,980 (1.34); the boxed loop with CPython's specialised calls made directly (`CALL_STR_1`, `CALL_BUILTIN_O`, `CALL_LIST_APPEND`, each guarded) 2,515 (1.12); a region with them 2,287 (1.03); CPython about 2,360. The region alone misses the bar (CPython's time): the author's B on Question 89 (2026-12-12): the region first, as decided, with the direct calls inside regions; RL-1208's fix (the function's temporary first) in the same step (2 A; done 2026-12-13 as a commit of its own: L2's numbering, the emitter's slots, a typed body's declarations; C-3-109 joins the eval2 and compiled baselines). Order: C-3-109 first; str constants as atoms (ObjConst) as a step of its own with a corpus run; the region (the loop variable a machine int, every other local an object, an entry guard); the direct calls in its body; `strings` measured, then `dicts`. `json` after. Review A59 (codex gpt-6.3-astra and a verified Claude panel, phase 2 as a whole; the author's A, 2026-12-12): its defects first (RL-1209 on; done 2026-12-13, RL-1209 to RL-1215 fixed with `pipeline/tests/test_review_2026_12_12_a59.py`: `validation/`, z3 and the compiler's identity in the keys, `BELLA_TYPED=off` for the boxed build, `bench.py` building each system with its own settings, wf4's joins, a display presized as `BUILD_MAP` in the runtime and in eval1, C-6-33), then the runtime library keyed by its members, the corpus prebuild in parallel, no debug information in the default library, no full compiled corpus per step beyond the decided list (done 2026-12-13: each member of `libbella.a` an object of its own, keyed by its text, the runtime's headers, its flags and the compiler, a prelude's by its lowering's inputs; the archive by its members' names; no `-g` unless `BELLA_KEEP_DEBUG`: the archive 1.09 GB -> 93 MB, the same archive cold, warm and cold again, and after an edit to the pipeline 17 s with no member compiled (a full rebuild before, about 266 s); a program's loaded code byte-identical to the build before; the corpus prebuilt four cases at once, each unit made once under a lock, 3,417 s cold, inside the spread of earlier cold runs on the shared host (1,978 to 4,682 s), so no gain claimed; the full corpus per step now only where a step's plan names it); then the region, wf4's joins first (the region done 2026-12-13: the pass `loop-regions`, a top-level range loop of a function with no typed body typed by itself before the boxed loop, with CPython's specialised calls `CALL_STR_1`, `CALL_BUILTIN_O`/`_FAST` and `CALL_LIST_APPEND` made directly inside regions only, `o[k] = v` lowered, and CPython's common constants folded (`-1`); `docs/typed-slice.md` section 7, `pipeline/tests/test_loop_regions.py`, C-3-109 and C-3-110: `strings` 3,187 -> 2,329 instructions a turn against CPython's 2,341, `dicts` 4,222 -> 3,338 against 3,806, the wall times when the host is quiet); then review A60 of `0319f73..701aec9` (codex gpt-6.3-astra at high effort, the user's choice of 2026-12-13, and a Claude panel whose programs the session reran): RL-1218 to RL-1220, the reviewed commits' own, and RL-1223, older, fixed 2026-12-14 (`20c92f8`; the compiled corpus 293 of 293); RL-1217, RL-1221 (CPython's specialised subscript stores, D-46's class) and RL-1222 (a signal at a loop's turn after a name's multi-line assignment) for the author by class; then one question with the ideas that are the author's, answered 2026-12-14 (DECISIONS): Question 90 1 B (typed bodies make CPython's specialised calls too), 2 C (the `methods` row's exact steps first, each measured by a hand patch, one-block instances only if needed; seed 99991's death order settled first), 3 C (the allocator held, measured again after 2's and 4's first steps), 4 C (`json`: the comprehension's body typed as a region is, then the collector's bookkeeping during construction); Question 91 1 A (RL-1217 and RL-1221 registered as D-50, spec v0.94), 2 B (RL-1222 fixed exactly). RL-1222 fixed 2026-12-14 (`019752d`: L2 says the target's line at every name store and a class body's own stores at CPython's lines; a store oracle over the corpus went from about 2,900 differences to 24, each probed; the finding's program and five variants agree with typed paths on and off; the compiled corpus 293 of 293). Its residue, for the author: an `except*` clause's name cleanup runs at no line under CPython (a warning there says line -1), a compiled one at the clause's; no named `except*` outside the tests. Typed bodies make the specialised calls since 2026-12-14 (Question 90's 1 B: L3's two region gates lifted, the same guards and helpers; a specialised call is no gain that makes a body typed, so the corpus's typed bodies and regions are the same, 37 and 15; C-3-111 and C-3-112 first, `pipeline/tests/test_typed_calls.py`; no row's count moves, `json`'s comprehension step needs it). `json`'s comprehension body measured by a hand patch first (2026-12-14, `json_split.py`'s construction mode, the start subtracted, instructions, the hash seed fixed): 135.4M against CPython's 80.3M; the body's two `str` calls made as CALL_STR_1 131.4M, the line's two writes a turn and the checked loads gone besides nothing measurable, so typing the body (Question 90's 4 A) is worth about 4M. With the collector off from the start (`gc.disable()`): CPython 57.7M, compiled 90.6M (86.6M with the `str` calls): the collector costs CPython 22.6M of the construction and a compiled program 44.8M (`visit` 16.2M, `children_of` 13.1M, `trial_deletion` 9.9M, `possible_root` 1.4M), the rest of the gap malloc and free (about 32M), a dict's inserts (`insert_new` about 117 instructions an insert) and `str(i)`'s text. The order of 4 A and 4 B back to the author with these numbers (A first was chosen on the forecast that the body was the gap). Question 92 (2026-12-15, DECISIONS): `json`'s collector bookkeeping first, its comprehension body decided again after the allocator's measurement; RL-1222's `except*` residue fixed exactly. Seed 99991's death order settled 2026-12-15 (the oracle's own read, below). The `except*` lines done 2026-12-15 (the name's clean-up at the line in force, what a clause raises and the statement's own work at no line, the original group let go of where PREP_RERAISE_STAR takes it, before the last match: `prep_reraise_star` in a function, `gen_handling_pop`'s order in a generator; RL-1222's row). The `methods` row's exact steps measured by hand patches first (2026-12-15, a worktree at `4dade81`, the row's instructions with the start subtracted; the times not usable, CPython's own 133 ms against 63 the day before on the loaded host): 760M; (a) a per-class release plan, the promoted fields' places in the class's key order and the second walk skipped where the plan covers them, 692M; (b) the allocation kind kept per class, 740M; (c) a dying object taken out of the candidate buffer among its last eight and freed at once, a tombstone only past them, 675M; the three together 596M against CPython's 559M (1.07, from 1.36). The three done 2026-12-15 (`docs/design.md`, "Deaths" and the collector's paragraph): the plan keyed by the class's keys and their size (a class's keys are made once and only grow) and reset where the fields are laid out again or one is hidden, the allocation kind cleared at every write of an MRO; a build with `BELLA_CHECK_RELEASE_PLAN` and `BELLA_CHECK_ALLOC_KIND` (the old way beside the new, stopping on a difference) over the six targets and the 73 cases with `__del__`, `gc.` or `weakref`, then object-test, the slice unchanged, the six targets and the compiled corpus 295 of 295. Instructions with the start subtracted: `methods` 760M -> 593M (CPython 559M, 1.06), `strings` 699M -> 697M, `dicts` 1,002M -> 997M, `sort` 453M, `json` 283M -> 285M; the time not yet measured (the host loaded). `json`'s collector bookkeeping done 2026-12-15 (trial deletion, its roots and its trigger unchanged; `docs/design.md`, the collector's paragraph): `mark_gray` and `scan_black` take what an exact list, tuple, dict or set holds inline, in `children_of`'s order, and keep their stacks in a `WalkStack` whose push is inline (GCC had kept `push_back` a call, two at each object marked); a build with `BELLA_CHECK_GC_WALK` over the six targets and the 73 cases with `__del__`, `gc.` or `weakref`, then object-test, the slice unchanged and the six targets. The construction (`json_split.py`, the start subtracted): 134.4M -> 123.1M (CPython 80.3M), the collections' share 44.7M -> 33.2M (CPython's 22.6M); the `json` row 285M -> 272M (CPython 199M), the others unchanged. What is left is the walks' number, not their cost: each turn buffers its dict and its `tags` list, and the result list is buffered again at each collection, so every one of the construction's six collections walks the whole document built so far twice (a count by kind of the buffer at each collection, 2026-12-15); the roots are the author's. The allocator measured again 2026-12-15 at `6ee4f05` (glibc; the library preloaded alone, the control; mimalloc through the shim; instructions with the start subtracted, best of 7 in three interleaved rounds, the host quiet, load 1.4 to 2.4): `fib` and `loop` unchanged; `methods` 593M -> 578M, 86.0 -> 86.0 ms (CPython 60.6); `strings` 698M -> 613M, 101.6 -> 99.2 (95.9); `dicts` 998M -> 980M, 145.2 -> 144.9 (148.2); `sort` 453M -> 454M, 64.6 -> 59.8 (84.7); `json` 272M -> 232M, 40.6 -> 36.7 (28.0); the control within glibc's spread. mimalloc: `json` -10 and `sort` -7 per cent by time, nothing on the others; it closes no row (`methods`' -10 per cent of 2026-12-14 went with its exact steps). `json`'s document's death measured again the same day: 46.7M against CPython's 16.1M (glibc's `free` about 26M; each dict's death copies its entries into a vector of its own first, `dict_take_all`, about 8M with its allocation). Review A61 (codex) of `20c92f8..6ee4f05` the same day: eleven findings (RL-1224 to RL-1234), RL-1225 the range's own (a generator's abort, `82d39dd`); fixed the same day in that order: RL-1225 (`8ae6393`), the lines (RL-1224, RL-1226, RL-1228, RL-1230, RL-1234, `ed1c453`, with generated sweeps of every store, delete and unpacking with its target on another line and of the line in force after each compound statement), RL-1227, RL-1232 and RL-1233 (`dd88b80`, the model first); RL-1229 and RL-1231 (except*'s releases when a group's `derive` is replaced) and three residues of the exact fixes for the author by class. `methods`' time measured with the CPU's counters (2026-12-15, `perf_event_open` in user mode, a run's counts from 5 runs less 1, median of 3): 249.7M cycles against CPython's 173.4M for 593.7M against 559.6M instructions; front-end bound (top-down: 0.46 of the issue slots undelivered against 0.19), 18.9M calls a run against 2.4M and 82.8M taken branches against 25.5M, while first-level and last-level data misses, branch misses and instruction-cache stalls are near nought on both. About 29 of a turn's 63 calls are `incref`/`decref` out of line: GCC inlines them into no program unit, at `-O1` or `-O2` (`-fopt-info-inline-missed`: `inline-unit-growth` limit reached, the runtime's headers being most of each unit; the throws in them weigh on the early inliner too). Measured by hand (instructions, the start subtracted): the throws out of line alone change nothing; `always_inline` on the five functions: `fib` 138M -> 97M, `methods` 593M -> 552M, the others within 2 per cent, the binary 73 MB -> 177 MB; the program units alone given the budget (`-finline-small-functions --param=inline-unit-growth=400 --param=early-inlining-insns=40`, the throws out of line): `fib` 138M -> 99M, `methods` 593M -> 555M, `sort` -2 per cent, the others within 1, the binary unchanged; the times wait for a quiet host (the host's load was 9 to 19). Retired counts a run (taken branches, calls; they do not depend on the load), head / `always_inline` / the program units' flags / CPython: `methods` 82.8M, 63.3M, 64.5M, 25.5M taken and 18.9M, 10.5M, 12.0M, 2.4M calls; `fib` 20.7M, 6.7M, 7.3M, 9.5M taken; `strings` 99.0M, 89.4M, 95.4M, 39.6M; `sort` and `json` within 10 per cent of head: the out-of-line refcounting is about a third of `methods`' excess of taken branches over CPython's, the rest the code's own branches and their layout (a profile-guided layout, or `perf`, not installed, to say where). `json`'s dict released in place at its death (2026-12-15, `object.hpp`: `free_keys_object`'s order, the copy `dict_take_all` made first spared): the death 46.7M -> 36.8M instructions, construction unchanged. The program flags one at a time (2026-12-15, rows built from the main tree at `cdca997`, callgrind instructions with the start subtracted, retired taken branches and calls a run): `--param=inline-unit-growth=400` alone carries the gain (GCC's default at -O1 is 40, and the runtime's headers fill each unit, so the declared-inline incref and decref stay calls): `fib` 138M -> 96M (taken 20.7M -> 6.7M, calls 5.1M -> 0.6M), `methods` 594M -> 561M (82.8M -> 65.7M, 18.9M -> 12.6M; CPython 560M, 25.5M, 2.4M), `strings` 702M -> 709M, `sort` and `json` unchanged; `-finline-small-functions` alone worse (`fib` 147M, `methods` 618M); `--param=early-inlining-insns=40` alone `fib` 102M, `methods` 573M, but it is what grows frames (`pycodestyle`'s `get_parser` 544 -> 2,416 bytes, its module body 1,424 -> 2,976) and peak memory. The compile by hand, user seconds, peak memory and text: `pycodestyle`'s unit (1.2 MB of C++) 28.4 s, 634 MB, 1.24 MB at head, 45.3 s, 672 MB, 1.82 MB with the growth alone, 58.8 s, 833 MB, 2.11 MB with all three; the rows' unit 11.0 -> 16.7 s; frames under the growth alone flat in `pycodestyle` (largest 1,728 bytes, 21 grew by at most 32), the rows' recursive `fib` body 176 -> 352 bytes a level. By time, best of seven in three interleaved rounds, the host's load 8 to 9 of 16 (another job's eight threads, restarting every few minutes; head and CPython both about 5 per cent above the quiet figures): `methods` 91.1 -> 81.7 ms (CPython 63.8), `fib` 20.4 -> 12.1 (33.1), `strings` 105.6 -> 106.3 (99.5). The value's knee (2026-12-15): instructions with the start subtracted at 40 (GCC's), 60, 100, 200, 400: `fib` 138M, 109M, 97M, 97M, 96M; `methods` 594M, 584M, 569M, 562M, 561M (taken 82.8M, 79.2M, 71.4M, 65.1M, 65.7M); `loop`, `dicts`, `sort`, `json` unchanged at every value, `strings` 702M -> 709M from 100 on. The largest program unit is `tomlkit`'s items (1.4 MB of C++), then `pycodestyle` (1.2 MB): their text at 40, 100, 200, 400 1.90, 2.13, 2.91, 3.99 MB and 1.24, 1.54, 1.82, 1.82 MB; peak memory 750, 771, 807, 821 MB and 650, 664, 688, 688 MB; user seconds, one run under a load of 7 to 9, 38.5, 48.7, 65.5, 89.1 and 42.4, 54.6, 54.1, 44.2 (an earlier run under the same load: 38.4, 72.8, 84.3, 89.2 and 29.6, 34.7, 45.8, 45.5: at 200 1.5 to 2.2 times the time of these two units; the corpus's cases and the entry points' units, about 4 s each of the headers, unchanged); frames flat in both but for the rows' `fib` body. By time on a quiet host (load 1.3 to 1.6, best of seven in three interleaved rounds), head, 100, 200, 400, CPython: `methods` 87.5, 80.7, 78.1, 78.5, 61.5 ms; `fib` 19.4, 11.0, 10.7, 11.2, 31.6; `strings` 102.1, 104.2, 103.8, 103.3, 97.1; `dicts`, `sort`, `json`, `loop` within their spread (146 to 149, 66 to 68, 38.6 to 41.8, 11.4 to 13.4; CPython 150.6, 87.5, 27.9, 157.3). `methods`' calls a turn at 200, about 42 (CPython's about 8): three allocations and their frees (the instance, its `fields` vector, its `order` vector: glibc's malloc and free 85M of the row), `heap()` 4, `types()` 2, `release_order_of_slots()` 2, the collector's bookkeeping 5. For RL-1229 and RL-1231's count, 39 large PyPI packages' wheels (2026-12-15: anyio, trio, pytest, hypothesis, exceptiongroup, httpx, httpcore, starlette, fastapi, uvicorn, aiohttp, django, sqlalchemy, pydantic, rich, textual, black, mypy, websockets, pandas, numpy, sympy, networkx, requests, botocore, setuptools, pip, attrs, click, jinja2, flask, werkzeug, ipython, trio-websocket, pytest-asyncio, asyncpg, structlog, celery, twisted; 8,791 files parsed): one `except*` statement (Django's ASGI handler, one clause), two classes defining `derive` (the `exceptiongroup` backport's own, used below 3.11 only, and Hypothesis's `FlakyFailure`), neither with a finaliser: the trigger (two clauses, a replaced `derive`, a finaliser or a raising split) in none. The growth's cost counted without the load (g++'s own retired instructions, 2026-12-15) at 40, 100, 200: `tomlkit`'s items 142, 181, 250 billion; `pycodestyle` 107, 136, 165; two ordinary corpus cases' units (C-3-52, C-7-87) 25.5, 31.3, 40.5 and 28.2, 34.7, 45.4: every program unit about a quarter longer at 100 and three fifths at 200, their text about a third and four fifths larger. The six targets agree with their recordings at 100 and 200, and their instructions do not move at any value (`cli_tricky_check` 434M, `data_tricky_toml` 371M -> 370M, `service_tricky_markdown` 643M, the easy three 186M, 250M, 241M): the gain is the rows' `fib` and `methods` alone. mimalloc again at head (`cdca997`'s runtime, the shim, quiet host, load 1.2 to 2.1): instructions `json` 262M -> 223M, `strings` 703M -> 618M, `methods` 594M -> 579M, `dicts` 1,002M -> 1,049M, the rest unchanged; time `json` 39.1 -> 35.0 ms (CPython 27.8), `sort` 64.8 -> 60.9 (86.2), `strings` 102.1 -> 99.9 (96.9), `methods` 87.1 -> 86.2 (the control 86.2), `dicts` 144.6 -> 146.1 (spread 11.6), `fib` and `loop` unchanged: as at `6ee4f05`. Instead of the flag, `incref`, `decref` and `Ref`'s destructor `[[gnu::always_inline]]` where the compiler optimises (`__OPTIMIZE__`, glibc's pattern: the -O0 library units keep calls) and the two throws out of line (a worktree, 2026-12-15): `fib` 138M -> 97M, `methods` 594M -> 552M (taken 63.3M, calls 10.5M), `strings` 702M -> 683M, `dicts` 1,002M -> 995M, `sort` 453M -> 445M, `json` 262M; the six targets agree, their instructions 0.7 to 3 per cent fewer (186M -> 183M, 434M -> 431M, 250M -> 244M, 371M -> 360M, 241M -> 235M, 643M -> 631M); by time (load 5 to 9, best of seven in three interleaved rounds) `methods` 85.7 -> 76.3 ms (growth 100: 80.8; CPython 60.3), `fib` 19.3 -> 11.3 (11.0; 31.4), `strings` 102.0 -> 99.7 (104.0; 96.8). Its cost: g++'s instructions on the corpus cases' units 1.7 times head's (25.5 -> 43.8 billion, 28.2 -> 47.5), on `tomlkit`'s items 2.3 times (142 -> 331), `pycodestyle` 2.8 times (107 -> 298); text 1.7 to 2 times; each target's binary 22 to 25 MB larger (`cli_tricky_check` 75.9 -> 98.4 MB, `data_tricky_toml` 82.3 -> 107.5); its frames and the compiler's peak memory not measured, and the inline definitions would then differ by `__OPTIMIZE__` between units (the fidelity define's comment in `pipeline/build.py` keeps every header definition one). Without the destructor (`incref` and `decref` alone) it is worse than head: `methods` 627M, `fib` 142M, the targets 1 to 4M more each, so `Ref`'s destructor is what matters; the flag instead lets GCC choose with room in the unit. Untried: each function's fast path inline and one out-of-line call for the rest, measured with `-fstack-usage`; and, before one-block instances, the `order` vector bounded by a throwaway patch (its `reserve` alone 25M of `methods`). Question 93 answered 2026-12-16 (`docs/DECISIONS.md`): `json`'s comprehension body left (a later item, with displays in typed code), mimalloc vendored, three deviations (D-51 `except*` with a replaced `derive`, D-52 a `match` subject's line, D-53 a str not yet hashed in `__static_attributes__`; spec v0.95; D-52 has one case, the other drafted matched CPython in nine shapes). mimalloc vendored 2026-12-16 (`runtime/vendor/mimalloc-3.7.2`, L-12; `pipeline/build.py` ALLOCATOR: upstream's `src/static.c` compiled as C++, so a failed `new` throws `std::bad_alloc` and stays MemoryError, where compiled as C it aborts; its static override; MI_NO_GETENV). The version by measurement first, each preloaded through a shim: 3.7.2 (upstream's recommended line) and 2.5.5 against Fedora's 2.2.3 and glibc, instructions `json` 262M -> 222M, 222M, 222M, `strings` 702M -> 614M, 615M, 617M, `dicts` 1,002M -> 982M, 1,046M, 983M, `methods` 594M -> 578M, 577M, 579M. Vendored, against glibc (`rows-g40`, head before the step): instructions with the start subtracted `methods` 594M -> 548M, `strings` 702M -> 574M, `dicts` 1,002M -> 943M, `json` 262M -> 213M, `fib`, `loop`, `sort` unchanged, the start 139M -> 115M; time (load 2.5, best of seven, five interleaved rounds, fifteen for `dicts`), glibc, mimalloc, CPython: `methods` 89.1, 80.8, 63.0 ms; `strings` 105.8, 92.0, 100.3; `dicts` 149.7, 139.4, 154.3 (spreads 3.1 and 3.0); `json` 42.4, 37.3, 29.6; `sort` 68.4, 64.1, 96.5; `fib` 20.1, 19.8, 32.9; `loop` 12.1, 12.0, 161.1; a start 62.7 -> 52.9 ms. Faster vendored than preloaded, likely because the calls are the binary's own rather than through the PLT and a shim (not measured apart from the build's other differences: C++, `-fno-builtin-malloc`, initial-exec TLS). The six targets agree; their instructions 186M -> 154M, 435M -> 389M, 250M -> 214M, 371M -> 322M, 241M -> 203M, 643M -> 584M. Its cost: peak memory 5 to 11 MB more (the start 42.3 -> 48.4 MB, `strings` 88.2 -> 99.6, `sort` 50.2 -> 58.6, `json` 57.8 -> 62.6, the targets 54.4 -> 59.9 to 68.6 -> 73.5; CPython's start 11.5 MB, `json` 23.2; 7 to 18 per cent), binaries 0.3 MB larger, and a start's address space about 56 MiB larger (the rows run under `prlimit --as` from 136 MiB, 80 with glibc; below that both abort at the start, as before). Under an address-space limit of 512 MiB or 1 GiB, a program allocating until MemoryError (large bytes, then small lists) catches it twice and ends as CPython does, nothing on stderr. mimalloc compiles as C++23 and C++26 with GCC 14.4 and 16.2 (the smoke job's runner has its own g++). `methods` measured again at `117ca58` (2026-12-16; user-mode counters, the start subtracted, the least of nine runs with the variants interleaved; time best of seven in seven interleaved rounds, the host's load about 1): 549.1M instructions against CPython's 558.3M, but 219.7M cycles against 172.0M, 77.5 against 61.0 ms. The time goes in the front end: 18.0M calls against 2.4M (60 a turn against 8), 75M taken branches against 25M, 376M micro-operations not delivered against 125M; no branch or data misses to speak of. Calls a turn (callgrind): about 26 reference counts made out of line from the three `-O1` bodies (four `incref`/`decref` pairs `rt::Owned::share(self.get())` around `self.x` and `self.y`, which CPython 3.15.2 loads with `LOAD_FAST_BORROW`; a `decref` that leaves an instance alive also buffers it as a possible root, about 30 instructions a pair), about 12 for the instance's three allocations and frees, about 15 for its death's chain, about 8 for the class call. Throwaway patches, measured the same way: the four views (`Obj` for the `Owned` pairs, the C++ patched by hand) 208.4M cycles, 513.3M instructions, 73.9 ms; `order` in the object (four names inline) 214.1M; `order` and `fields` in the object (one allocation, the ceiling of one-block instances for this row) 205.7M, 509.6M, 73.2 ms; both 193.0M, 480.5M, 13.4M calls, 68.9 ms. Of the gap of 47.7M cycles, the views close 24 per cent, one block 29, both 56. The plan (views of object locals in typed bodies first, an exact step of 2 C's A; one-block instances put to the author with the ceilings of two more throwaways, the counts inlined in typed bodies and the death's chain flattened) validated by codex (review A62: sound with changes, taken in: the store rule on every path, checked loads and joins owned, wf4's views checked on every path, the pass records; counts from `methods 3` less `methods 1`, paired spreads). It found RL-1235 in the int views (a walrus storing a viewed local: freed memory read), fixed first (`bec04fd`). Step 1 done (2026-12-16): a typed body's or a loop region's load of a local is a view where the local outlives it (`_held_loads`: held for a method's receiver, a call's callable, a join, a checked load, a store before the last use); C-9-16; `docs/typed-slice.md` section 6. `methods` 549M -> 513M instructions a repetition, calls 18.0M -> 15.6M, as the hand patch measured. Its deliverable reviewed by codex (review A63, stopped twice by the provider's filter; its programs run by the session: RL-1236, older, to the author). Follow-ups: `pipeline/examples/out/methods.cpp` (the slice's C++, with views), wf4's views handed where a reference is taken, review A62's programs and a generated sweep of RL-1235's class kept as rows (the sweep aborts before the fix, memcheck finds 22 invalid reads there and none at head; memcheck clean on C-9-16, C-3-108 to 112, C-6-32 and the methods row, mimalloc's functions intercepted with `--soname-synonyms=somalloc=NONE`). The other rows: `dicts` 936.7M -> 928.9M instructions a repetition, the rest unchanged. Calls a turn of `methods` at the views' head: about 18 counts (13 from the bodies, the frame's parameters' `Ref`s the most), 6 allocation calls and the vectors', about 15 for the death's chain, 8 for the class call. Next: the two throwaways (the counts' common paths inline: in `rt::Owned`, and in `Ref` too; the death's chain flattened for a plain instance) with compile time and binary size, the targets' instructions, wall times beside CPython and Nuitka 4.4.3 (the user, 2026-12-16), then Question 94 (one-block instances or the call levers; RL-1236's class). The seven rows measured 2026-12-14 at `20c92f8` (callgrind instructions with the start subtracted, and best of seven by time against CPython in the same minutes, the host's load about 2 to 4 of 16): `fib` 138M against 293M (0.47), 20.8 against 32.7 ms (0.63); `loop` 131M against 1,494M, 0.12 by time; `methods` 760M against 560M (1.36), 119.7 against 63.0 ms (1.90); `strings` 699M against 702M (1.00), 102.3 against 98.7 ms (1.04); `dicts` 1,002M against 1,142M (0.88), 148.1 against 149.5 ms (0.99); `sort` 453M against 547M (0.83), 0.79 by time; `json` 283M against 198M (1.43), 43.9 against 27.9 ms (1.57). With mimalloc preloaded (a shim that sends malloc and its kin to `mi_*`; the library preloaded alone does not replace malloc): `methods` 760M -> 655M, `strings` 699M -> 614M, `json` 284M -> 243M, `dicts` and `sort` unchanged; by time, with a control (the library preloaded alone) in three interleaved rounds whose spreads were 0.4 to 6 ms: `methods` 119.1 -> 107.7 ms (-10%), `sort` 69.0 -> 62.5 (-9%), `json` 44.7 -> 40.1 (-10%), `strings` 105.1 -> 103.4 (in the noise), `dicts` 153.5 -> 158.2 (+3%); it closes no row. `json` split (2026-12-14, a program of four modes ending in `os._exit`, instructions): building the document 135.8M against CPython's 80.3M (1.69), its death 45.7M against 16.0M (2.86), `json.dumps` 100.8M against 102.2M (0.99): the C++ encoder is at CPython's count, the gap the comprehension's boxed body, the collector during it (`visit`, `children_of`, `trial_deletion` about 47M) and the deaths. `methods` under callgrind's cache simulation: 2.4M first-level data misses against CPython's 0.64M, 63 per cent of the write misses in glibc's malloc; an instance's birth and death (`release_instance_dict` 74.5M, `store_first` 34.8M, `release_attributes` 33.1M, the `field_index` map 25.2M, malloc and free about 110M) about 280M of the row's 760M. **2026-12-19, Question 94: `methods` by B1 and C, then A.** B1 and C done (the counts' common paths inline in typed bodies' handles and a direct body's parameters; a plain instance's death in one function; C-9-17, review A65): a repetition 513.3M -> 453.6M instructions (CPython 559M), calls 15.6M -> 10.8M (CPython 2.4M); `fib` 138.3M -> 102.7M; `strings` 571.3M -> 567.6M, `dicts` 927.8M -> 926.2M, `sort` and `json` as before; a typed unit (`rows`) compiles 9 per cent slower, a boxed one (`pycodestyle`) as before, the binary 33 KB larger. A done the same day, one-block instances (the object, its cells and its order in one allocation; model first; C-9-18, review A67 of its plan; `docs/typed-slice.md`, section 6): 453.6M -> 408.6M instructions (the median of 24 heap states), calls 10.8M -> 8.5M; on a quiet host `methods` 76.7 -> 67.0 (B1, C) -> 56.7 ms (A), CPython 63.4, Nuitka 113.5, in that run every row but `json` (1.25) took less than CPython's time, `fib` 0.41 and `loop` 0.07 of it (phase 2's bar is judged on the full bench, not on this). Compiling `rows` takes 6.8 per cent more instructions, its code 9 per cent larger; `pycodestyle` 1.7 and 1.8. Question 95 answered and done 2026-12-20: `json` by H (a release of what a container just took notes no candidate; C-9-19) and K (a display of constant names copies its table; C-6-36), 212.7M -> 177.3M -> 162.7M instructions (CPython 197M), on a quiet host 34.5 -> 26.8 -> 25.4 ms (CPython 28.2, Nuitka 28.7), so every row is within CPython's time there; D-48 ended, every dict's table has CPython's kind and size (C-6-35; RL-1249 to RL-1253, reviews A69, A70); D-55 for RL-1241 (long chains). The full bench (two runs, quiet host, Nuitka 4.4.4; `docs/typed-slice.md`, section 6) meets the gate's clauses (ii) and (iii): work rows 0.09 to 0.93 of CPython's time, `fib` 0.40, `loop` 0.09. The six targets take 1.6 to 2.5 times CPython's time (Nuitka 1.0 to 1.3), most of it the standard library's imports in boxed code. Review A71 (codex) of the three: RL-1255 and RL-1257 fixed (C-6-37), RL-1256 registered as D-56. Next: the full check for the gate, and phase 2.5 (DECISIONS, 2026-12-20). To the author with the next questions: RL-1254 (a dict cleared and filled again by a key's `__eq__` during its own lookup: CPython goes on or starts again by where its allocator puts the new table).

* **C1, the oracle's types in L2** (2026-12-09; the author's decisions that day, DECISIONS): `pipeline/oracle.py` (mypy
  in-process on the program's own modules; the build refuses what it rejects; `BELLA_ORACLE=off` for the tests' ad-hoc
  programs), `pipeline/typevocab.py` (the vocabulary, the matching to the `ast`, `admits`), `attach-types`, the carrying in
  `to-l1` and `to-anf`, `wf2`'s checks, eval2's checking mode (`BELLA_CHECK_TYPES`); the census of the corpus's places
  (`conformance/types-baseline.txt`, kept by `make eval2-corpus`), the easy three held to none (`make targets-eval2`);
  `pipeline/tests/test_oracle_types.py`. Left for later: a program's classes in the vocabulary (the author: later); types on
  the C++ (the author's point 6: not yet); the augmented assignment's in-place temporary and the unpacked temporaries are
  `object` (no source expression of their own).

* **B1, `_decimal` over libmpdec 4.0.0** (2026-12-03, begun with the author's go-ahead): `runtime/prelude/_decimal.py` from
  `_decimal.c`, `runtime/src/decimal_core.hpp` (libmpdec's calls on packed numbers) and `decimal.cpp`; manifest `_decimal`
  mapped. Under the pinned CPython the prelude equals the C module on 417 probes, 130,442 decTest runs and C-7-105
  (`tools/decimal/harness.py`); the docstrings are the C module's (`tools/decimal/docstrings.py --check`). D-20's and section 7's
  words approved (spec v0.80, 2026-12-03). The stops this brings, both at bugs of the pin, decided 2026-12-03 (DECISIONS;
  `pipeline/tests/test_decimal_stops.py`): a signal dict compared with an object whose memory CPython's C reads as a signal
  dict's, `None` included (gh-158063, open); a signal dict of no context given to a context, where CPython reads through a
  null pointer (gh-161389): **when the pin moves to 3.15.3** that stop becomes upstream's `ValueError("invalid signal dict")`,
  recorded then, and gh-158063 is looked at again. CPython's own `test_decimal`, run 2026-12-03 with the author's permission (`tools/decimal/run_test_decimal.py`: 731 tests, one real defect, a C type's power with a modulus, fixed as C-7-106; DECISIONS). Open from it: built-in functions' `__text_signature__` (a stop by name for every built-in; the types' are CPython's).
  The build compiles what Python text imports, so the modules `_decimal.c` imports itself are listed for it
  (`pipeline/closed_world.py`, `C_IMPORTS`: a program that imports `_decimal` alone has them). Others of the class, a C module
  whose prelude imports a library module only inside a function (`_json`'s `json.decoder`), reach it through their Python
  parent today; a direct import of such a C module that takes that path stops by name.

## Phase 2.5

**Closed 2026-12-25 at `e56741a` (DECISIONS, that day; the author's A).** The full check on that commit is green. The closing bench, as ratios to CPython's time with Nuitka 4.4.4 in brackets (`bench/close-phase2.5.json`, `bench/close-phase2.5-general.json`): phase 2's rows `fib` 0.36 (Nuitka 1.40), the loop 0.07 (0.75), `methods` 0.99 (1.83), `strings` 0.91 (0.95), `dicts` 0.83 (0.87), `sort` 0.49 (0.96), `json` 0.88 (1.04), a program that does nothing 0.99 (2.16); the six targets, whole processes, `cli_easy_slugs` 1.24 (1.34), `cli_tricky_check` 1.58 (1.18), `data_easy_sales` 1.39 (1.35), `data_tricky_toml` 1.36 (1.06), `service_easy_tokens` 1.38 (1.27), `service_tricky_markdown` 1.43 (1.05), where phase 2's close had 1.60, 2.52, 1.96, 1.80, 1.84 and 2.45; the seven general programs escape times 0.20 (1.21), n bodies 0.65 (1.80), the spectral norm 0.41 (1.31), the matrices 0.73 (1.11), Collatz 0.11 (0.60), the sieve 0.21 (0.55), the text scan 0.54 (0.52), where the baseline of 2026-12-20 had 5.49, 5.69, 4.05, 7.19, 1.70, 2.14 and 3.37.

* **Ownership's next step, measured** (2026-12-25; review-log, A131): by hand patches of the ten hottest functions of the regular-expression compiler, 0.47% of the six targets' instructions (about 1.3% projected over every library unit) for 2.6% to 17.7% more text: not built; the item stays on the list below as measured.
* **The exit, measured** (2026-12-25; `docs/reviews/2026-12-25-codex-astra-exit-study.md`): the six targets' exits are 10.5% of their instructions and CPython's own finalisation of them costs more (126.6 against 112.1 million); no step can be left out with nothing able to tell (twelve weaker conditions, each broken by a probe kept in `pipeline/tests/exit_steps/`). The item is closed: nothing to build. Found beside it and fixed: RL-1446.
* **The performance backlog the close leaves**, for codex sessions beside phase 4 when sessions are free, each step exact, reviewed and checked as a batch is: C6's next steps as the study of general code ranked them (the count traffic of temporaries together with direct guarded calls, then an exception's transfer inside one function, guarded global cells, an exact list's iteration, membership and truth where a profile asks); ~~the status arm of a local `try` (Question 106's second point: a raise caught in the function that raises, with no C++ throw)~~ (done 2026-12-25 for the operations and statements the design names: C-2-11, `BELLA_LOCAL_RAISE`, review A133; the six targets' throws 837 to 514, their instructions 1.13% fewer; design, "A raise caught where it is raised"); the collections at the exit (about a tenth of a target's instructions; CPython runs four and each can be seen, so leaving one out needs a condition on the whole remaining run).
* **Not built**: Question 108's wider calling conventions (0.44% of the targets' instructions at most; review A106).
* **Open with low priority**: the linter's rules that need types; the stops by name on an attribute name given as a `str` subclass with its own `__hash__` or `__eq__` (stores into an instance's or a module's dictionary, a class namespace's keys); the evaluators' three rows (RL-1440 to RL-1442); a staged site's key that holds a NUL (RL-1434); and, by the author's words of 2026-12-24, Questions 114 and 116.
* **With the author at phase 4's opening**: the second look G2 of the work list named for D-08 and D-25 at phase 2's end, which was not taken (the register's `expires` on D-08, D-20 and D-25).

Decided 2026-12-20 (DECISIONS): wider typed code first, then imports and the general code, then C5, C6, the emitter's port onto L4, G1 and the small steps left of F.

* **The baseline** (2026-12-20, seven programs the typed path has nothing for, `bench/general.py` since the close: escape times, n bodies, a spectral norm, a product of matrices, Collatz lengths, a sieve, a text scan): 1.7 to 7.2 times CPython's time, where Nuitka 4.4.4 takes 0.5 to 1.8.
* **Two plain numbers go to their arithmetic first** (2026-12-20): exact floats, with each other or a small int, no longer pass the questions for dates, complex numbers and in-place sequences; escape times 310 -> 197 ms (CPython 55), n bodies 185 -> 135, the matrices 42 -> 33; phase 2's rows run the same instructions.
* **How a float is held**: with the author (floats in the word, then doubles in machine locals; or the second alone). The plan's first draft was reviewed by codex (A72).
* **Floats in the word** are the default (Question 97, 2026-12-21; `BELLA_FLOAT_WORDS=off` builds without). Doubles in machine locals (design B) is decided after the cheaper steps are measured; if built, it writes through to the slot (review A74).
* **The steps of 2026-12-21** (design.md, "Two plain numbers where the operation is written" and the paragraphs after it): an attribute read or stored at its site (C-3-115); a program's counts in place (`-DBELLA_COUNTS_HERE`); a comparison that only decides a branch (C-2-05). The seven programs after them, against CPython's time: escape times 0.40, n bodies 1.04, the spectral norm 0.87, the matrices 1.13, Collatz 0.12, the sieve 0.46, the text scan 2.5.
* **Two strs compared, and a str's characters** (2026-12-21; C-6-40; design.md, the paragraph of that name): `==` and `!=` of two exact strs where they are written, the one-character strs below 256 from a table, `in` of an exact str first. The text scan 6.1 -> 2.5 ms (CPython 2.5); the other rows run the same instructions.
* **A local read where it is used** (2026-12-21; the pass `views`, C-9-20 to C-9-26; design.md, the paragraph of that name; its plan reviewed by codex, A76): a load of a fast local whose value an operation only reads takes no count (CPython's LOAD_FAST_BORROW), kept by `wf2`, by `eval2` and by a build without it (`BELLA_VIEWS=off`). Against the same tree with the pass off: escape times 19.7 -> 18.4 ms, n bodies 34.3 -> 30.2, the spectral norm 5.8 -> 5.4, the matrices 7.3 -> 6.2, Collatz 5.1 -> 5.1, the sieve 9.1 -> 8.2, the text scan 2.1 -> 2.0 (the first table compared two trees, and its slower Collatz was the builds' layout: design.md). The seven against CPython's time: 0.35, 0.95, 0.81, 0.98, 0.12, 0.40, 0.85.
* **A `for` over `range(...)` counted where it stands, and a float's power** (2026-12-21; C-6-41 to C-6-43; design.md, the paragraph of that name; the plan reviewed by codex, A78): a function's `for` over a call of the built-in `range` with immediate ints runs on a counter, the range and its iterator never made (`BELLA_COUNTED=off` builds without); `**` of two floats and `+ - * / **` of a float with an immediate int are answered in `rt::arith`. Against the same tree with the loops off: n bodies 31.4 -> 21.9 ms, the matrices 6.27 -> 5.05, the spectral norm 3.99 -> 3.62, the rest as they were. The seven against CPython's time: 0.34, 0.69, 0.56, 0.79, 0.12, 0.42, 0.81.
* **Review A77 of the pass `views`** (2026-12-21): every program built both ways agrees with CPython; four findings (RL-1273 to RL-1276): the checker passed a view's temporary in a list no path reaches (fixed); a prelude's kept text was keyed without the internal switches, so a build with one off linked the other's preludes (fixed: every internal switch is in every key, `SWITCHES` in pipeline/build.py; the off builds run again); a receiver or key a property's getter or a `__getitem__` lets go of dies at another moment from a place's second run under CPython (older; Question 101: A, D-60); seven sentences narrowed, and `eval2` ends a run with a broken view whatever handler took it.
* **A function's entry for the plain call** (2026-12-22; C-3-118, C-7-107; design.md, the paragraph of that name; the plan reviewed by codex, A79): a call that gives a function exactly its positional parameters binds them where the function starts (`rt::bind_here`), and a function with no `try` has the frame whose returns are marked, which a typed body had (`BELLA_ENTRIES=off` builds without). Against the same tree with the entries off: the spectral norm 3.71 -> 2.67 ms and 33.1 -> 25.9 million instructions a repetition, the sieve 5.08 -> 4.78 ms, the rest as they were. The seven against CPython's time: 0.34, 0.69, 0.40, 0.78, 0.11, 0.23, 0.85.
* **`sum` over a list or a tuple where the items lie, and a repeated list sized once** (2026-12-22; C-3-119; design.md, the paragraph of that name): `sum` adds the plain items of a list's or a tuple's own iterator in place and leaves the iterator where the steps one by one would, and `[x] * n` reserves its size at once. No switch; in instructions a repetition the sieve 77.3 -> 51.3 million (8.35 -> 5.08 ms beside it), the matrices 45.0 -> 44.8.
* **A truth that only branches read** (2026-12-22; C-2-07; design.md, the paragraph of that name; the plan reviewed by codex, A80: RL-1277 to RL-1280): a temporary that is a truth and nothing else is a C++ bool (`rt::truth_here`), and an ordering whose truth is one answers it in place wherever the truth goes next, so the operands of `and`, `or` and `not` in a condition make no bool object (`BELLA_TRUTHS=off` builds without). Against the same tree with the truths off: the text scan 1.92 -> 1.40 ms and 15.8 -> 11.3 million instructions a repetition, the sieve 4.77 -> 4.97 ms (GCC's three instructions for one jump in its inner loop's test), the rest as they were. The seven against CPython's time: 0.33, 0.70, 0.40, 0.80, 0.11, 0.24, 0.62.
* **Reviews A81 to A83 of the range, entry and `sum` steps** (2026-12-22; review-log, RL-1281 to RL-1289): the steps agree with CPython on every program built both ways. Three defects older than the steps are fixed, each with a case: which class's reflected method an operator asks first where an entry is no plain function (C-3-120), the line a statement written over several lines stands at when its own action runs (C-7-108), and a sequence repeated to a size no host has (C-8-31; a list's stop by name is gone). One of the steps': an annotation unit's kept text was keyed without the internal switches. C-6-42 prints what its operands tell and is recorded again; the reviewers' twenty programs, one of the session's and a sweep of 432 repetitions are kept (`pipeline/tests/test_review_2026_12_22_a81.py`). Measuring the fixes found the repetition's count pushed out of line (the sieve 52.0 -> 53.1 million instructions a repetition): a repetition now takes each item's references at once and copies in blocks, and the sieve runs 48.0 million (design.md, "A repetition's copy in blocks"). Open: a C++ test that asks each `_here` helper (`range_here`, `bind_here`, `order_here`, `in_here`) what it accepts and what it declines, since a helper that always declines changes nothing a program prints (RL-1287).
* **Review A85 of the register** (2026-12-22; the user's request): the ten deviations most likely to stop Bella's use on a real program, in order D-12, D-20, D-21, D-18, D-06, D-16, D-08, D-24, D-09, D-17. Fixed from it: a program's arguments are decoded as file names are (C-8-32, RL-1293). **The codecs are widened in phase 2.5** (the author, 2026-12-22), as the first work of the second item. By use in the standard library, the environment's packages and the targets: the escape codecs first (`unicode_escape`, `raw_unicode_escape`), then the charmap codecs (71 modules behind `charmap_decode`, `charmap_encode` and `charmap_build`), `idna` and `punycode`, the bytes-to-bytes codecs written in Python, UTF-7; the 24 CJK codecs wait for evidence of use. A case first; D-20's and section 7's words go to the author. Open: the review's section C, the register's words against the code for eighteen entries (D-17's summary still gives the stack as 256 MiB; D-06's and D-28's notes on debug builds; D-37's short read; E-04 beside D-35), to be read entry by entry, the summaries' changes brought to the author as one list.
* **`is` and `in` where they stand** (2026-12-22; C-6-44; design.md, the paragraph of that name; the plan reviewed by codex, A84: RL-1290 to RL-1292): an identity is the two words compared in place (`rt::is_here`), and a membership that only decides a branch is answered before the protocol for two exact strs (`rt::in_here`); `BELLA_IS_IN=off` builds without. Against the same tree with the switch off: the text scan 1.48 -> 1.22 ms and 11.3 -> 9.8 million instructions a repetition, the rest as they were. The seven against CPython's time: 0.34, 0.72, 0.40, 0.78, 0.11, 0.22, 0.52.
* **Analyses asked for by the user** (2026-12-22; review-log, A86 and A87; no decision, nothing scheduled): what the compiler produces on 64-bit Arm and the 32-bit Cortex processors (AArch64 Linux weeks, ARMv7-A Linux months, Cortex-M a different product; the `O_*` numbers of `runtime/prelude/posix.py` are x86-64's and would be silently wrong on Arm), and the island against compiling a package's C modules in (a bounded source compatibility with a `Python.h` of Bella's own after phase 4's core; an island only as an explicit profile for numpy, scipy and pandas together). Both are input to the author's decisions at the gate of phase 4's core.
* **The codecs a program has** (2026-12-22; C-7-109 to C-7-112; design.md, the paragraph of that name; DECISIONS; spec v1.03): 89 codec modules where phase 1 had ten: `unicode_escape` and `raw_unicode_escape`, `charmap` and the library's 70 single-byte tables, UTF-7 (C++ from CPython's C), `punycode`, `rot_13`, `hex_codec`, `zlib_codec`, `undefined` (CPython's modules compiled); in every program, 4.4 MB a binary. Outside (LookupError, D-20): the 24 East Asian codecs, `quopri_codec`, `uu_codec`, `bz2_codec`, `base64_codec` (no use counted), and `idna` until phase 4's sockets (Question 102: A). The start-up looks the standard streams' encoding up as CPython's configuration does. Reviewed by codex in two areas (A88, A89) and its answer in two more (A91, A92): the two bullets below.
* **Where the six targets' time goes** (2026-12-22; review-log, A95; `docs/reviews/2026-12-22-codex-astra-95-targets-profile.md`): against CPython with its bytecode cache filled the six take 1.49 to 2.20 times the instructions; 64% of the difference is the code that imports run (class creation, `re.compile` at module level, `typing`, `enum`, `inspect`), 26% the run, 10% the exit. No module body runs that an import did not reach. The mechanisms by size: class creation, the regular expression compiler, C++ throws (30,000 to 90,000 instructions each), the collector's trials, calls and binding, the table of CPython's names, interning. **Taken from it** (2026-12-23; review-log, A96 to A98): what one throw costs (about 50,000 instructions where it is caught in the function that raises, 24,000 more a Python frame) and three native frames fewer on the raise; every throw of the six runs by idiom (3,288 throws, 233.5 million instructions, 15% of all); the class builder's straight path. **Taken in a third batch** (2026-12-23; review-log, A101 to A105; design.md, "What the six targets' profile gave"): the table of CPython's names by an index built at compile time; `type_new_builtin`'s single scan and a one-base class's MRO; the collector's trial with each object's children saved once (44% of the trials' cost); the throws the runtime raised and caught itself, answered by a return (about a thousand of the 3,288); a personality routine in front of the library's that remembers its answers (27.5% of the unwinder's cost). **In** (2026-12-23, the fourth batch's sixth part): `callable_iterator`, `reversed` and six of `itertools`' iterators (`product`, `permutations`, `combinations`, `chain`, `pairwise`, `filterfalse`) as C++ types (D14's way; a worker's marker convention for them was not taken), reviewed (A112) and its findings fixed. **Measured again on this tree** (review-log, A120): about 70% of the six targets' instructions run before the program's own work begins; a worker's study of what start-up consists of followed the same day (72% of the instructions before the driver's first line; in the imported modules' bodies class statements, the regular-expression compiler and the making of functions lead, beside them the collector's walk and four collections at every exit; no exact way to put an import off was found), and its exact steps in the runtime are in work.
* **Reviews A93 and A94** (2026-12-22): Question 103's step reviewed by codex in two areas (what an exception lets go of first; a set's table while it is searched), 167,706 rows, sixteen findings, all in older code and all reproduced (RL-1328 to RL-1341; `pipeline/tests/test_review_2026_12_22_a93.py`; cases C-2-09 and C-3-123). One reaches an ordinary program: `pop` after a set was emptied and filled again began at the table's start (RL-1339; fixed, the class swept, 7,876 rows). Fixed besides: an unpacking's values die first to last when a later target fails (RL-1333; `to-anf`'s numbering, 644 rows swept), `eval2`'s regions, a frozenset's kept hash, the key itself in a frozenset, and the order each set operation lets go of its iterator, result and key. **Answered 2026-12-23** (DECISIONS; spec v1.05): Question 104, the four wordings (D-61, D-62, D-58's and D-43's sentences); Question 105: a loop's own exception edge where its body stores a stack value (RL-1334) and a cancelled `return` let go of before any handler (RL-1331), ~~both to implement~~ **both implemented** (2026-12-23; C-2-09, `pipeline/tests/test_loop_edge.py`) and reviewed before they were published (A100: 2,116 rows; they hold wherever the emitted code runs; a suspended generator closed with no handler active clears its frame by another path, RL-1351 and RL-1352, fixed in the fourth batch: a generator's slots are allocated in the order of CPython's stack; six older orders met beside the step, RL-1345 to RL-1350: four fixed exactly in the fourth batch, with the generator's two; two and one found beside them, RL-1348, RL-1350 and RL-1354, have no fix that is free and are with the author, Question 110); D-63 for a sequence pattern's items (RL-1329).
* **Question 103** (2026-12-22, the author: all three as recommended): (1) a chain's operands die in CPython's order: `to-anf` numbers a middle operand's temporary before the left operand's and the emitter gives it the lower slot (RL-1297; C-2-08; `pipeline/tests/test_chain_operands.py`, 524 chains under every plan, 4,883 rows); (2) a codec call's input read once is D-61, its row written when the author has its words (Question 104); (3) the repeat's words after CPython specialises a place need no entry: D-42 registers them since 2026-12-08 (the question had not looked, DECISIONS). With it: a set knows its tables by a count, so a look-up's answer is the same at every run (RL-1327). Question 104 answered 2026-12-23: D-61, D-62 (RL-1318) and D-58's sentence for a set are in the register (spec v1.05).
* **Reviews A91 and A92** (2026-12-22): the step that answered A88 to A90 reviewed by codex in two areas, 82,621 rows, 24 differences, all reproduced and fixed (RL-1307 to RL-1327; `pipeline/tests/test_review_2026_12_22_a91.py`). Two came of the step's new code (a starred target's room, the old protocol iterator's hint). One older one reaches an ordinary program: a keyword's name that came through a `**` mapping was compared by address at seventeen built-ins (`data.decode(**options)` with options read from a file); fixed, the class swept over 115 callables, case C-3-122. The rest need a subclass of a built-in that overrides its iteration, an `__eq__` that changes the set it is searched in, `__init__` on a bytearray that exists, or a UnicodeError taken apart: fixed by transcription. Both reviewers' programs agree since on every row but D-37's. Two corners found on the way are with the author in Question 104 (RL-1318, RL-1327).
* **Reviews A88 to A90 and A85's section C** (2026-12-22): the codecs' step and the views-to-truths steps reviewed by codex in three areas, 224,409 rows, of which 19 differences, all in older code and all reproduced (RL-1295 to RL-1306; `pipeline/tests/test_review_2026_12_22_a88.py`). Fixed: a set looked for in a set by 3.15.2's functions (C-3-121), objects of sizes no host has where the runtime stopped by name, an error's `args` after an earlier error of the same codec call, a UnicodeError's positions past 2**62, the name capsule, the argument errors' names in the codec functions, and a length hint's room made before an item is read. Three went to the author and are answered (Question 103, the entry above): the order two operands die in when a chained comparison's first leg raises (RL-1297), a codec call's input read once (RL-1299, RL-1300), and the repeat's wording after CPython specialises a place (RL-1296). Section C of A85: four notes of the register corrected, and thirteen places of the specification's words and the register's summaries brought to what the code does, approved by the author (spec v1.04; RL-1294). ~~**Open**: the argument errors that name a type, 31 places in the runtime's C++ and 36 in the preludes, swept against CPython's formatter one by one (None by its name, the cut; RL-1302)~~ (done 2026-12-23: 472 calls by ten values, `pipeline/tests/test_argument_type_names.py`).
* **A local that is always assigned** (2026-12-23; the pass `bound`, C-9-27; design.md, the paragraph of that name; implemented by two codex sessions, read and ported, and reviewed by a third before it was published: A99, 821 rows on three legs and 1,217 marks set by hand, no finding): a load of a fast local that every path to it has assigned is marked and takes no test for an empty slot; the frontend's hidden locals included, in module and class bodies too. `wf2` proves each mark again backwards from the read, `eval2` tests the slot at a marked read and ends the run on a broken mark whatever handler takes it, `BELLA_BOUND=off` builds without. Over the preludes and the cases 68,763 loads are marked and 361 keep the test (128 of the program's locals; 233 hidden: the `with` statement's flag, which its `finally` reads on every path, and three kinds a literal None clears).
* **The steps of 2026-12-23 beside it** (review-log; DECISIONS): F1 to F3 (C-3-124, C-7-113, C-7-114); the argument errors that name a type, the whole class; three native frames fewer on a raise; the class builder's straight path; `bella-lint`'s first increment (`tools/bella_lint`: a rule for each of the 68 entries of sections 4 and 11, 38 of them with a check on the syntax tree; `python -m tools.bella_lint prog.py`; its questions of shape are answered, Question 107 of 2026-12-24: cases declare what they trip, the rules kept light where a rule and a case conflict; the second increment is a worker's).
* **The steps of 2026-12-24** (review-log; DECISIONS): displays built as CPython's compiler builds them (a display that is only iterated or tested for membership is a tuple or a constant; a display of constants elsewhere is built from one constant; RL-1370, reviewed before publication, A118); forty functions of the runtime grow a container before they take a count (RL-1356's class; thirteen more are a worker's, and where no state can be returned to the question is the author's, Question 116); D-64 (the order of a set written as a display of constants, which CPython changes between runs; Question 117) and D-65 (the exception a finaliser finds being handled while a handler is left; Question 118) are in the spec, the register and the linter. CI runs its checks as parts side by side, a hosted runner's six hours having come within minutes.
* **The evaluator after the reviews of steps 4 and 5** (2026-12-24; review-log, RL-1403 to RL-1408): `eval2` is CPython's on what a class statement lets go of and when, and on which exception a finaliser finds being handled at each place its generated code cleans up (all 2,295 rows of A119's matrix; the compiled program differs on 229, D-65); it names its own nesting limit. Beside it the consumers that take an iterator's step once per call (`any`, `all`, `list`, `sorted`, `join`, `bytearray`, `deque`, four of `itertools`'; RL-1419).
* **Small fixes after the reviews of the port's last steps** (2026-12-24; review-log, RL-1406, RL-1423 to RL-1425; C-3-125): a target list with no targets builds and runs as CPython's (`[] = xs`); a generator expression's code object counts and names what CPython's does; `eval2` lets go of an unstarted generator expression's outside iterator where CPython does; the control check refuses a transfer out of a `finally` body by name.
* **The runtime part of 2026-12-24** (design.md, "The collector's walk, seven guarded entries"; reviews A123, A124, A126): the collector walks less for the same result (three shortcuts, each with a switch and a checking build), seven guarded entries stand in front of general paths of the runtime, and a class or a function costs less to make (the table of interned strings, a class's map of attributes, a function's names shared with its code). Left by the reviews: RL-1426 (wording, D-08), RL-1427 (the order of weak references' callbacks in one collection: Question 120), RL-1428 (a docstring with a NUL: a worker's). The study of the start names what is next there: the regular-expression compiler's output for a pattern kept from one run to the next, and the cost of ordinary classes, ABCs and enums made at import.
* **Doubles in machine locals** (2026-12-24; Question 109; design.md and emitter.md; reviews A122, A127, A128; C-6-47): on by default, since the escape-time loop takes 32% fewer instructions and the n-bodies loop 5% fewer with it, two other float rows are unchanged, and no target loses (three runs of each build of the two targets that moved most in one run: the least counts are 0.03% lower and 0.01% higher). With it: the control check's rule for folded loops (RL-1431), thirteen places that allocate before they count (RL-1418), a docstring that holds a NUL (RL-1428; C-3-126), the count of live containers for subclasses of `float` and `complex` (RL-1435). The generator expression's helper kept in a hidden variable, which the checking mode refused in a generator that suspends again after such a loop (RL-1433), went with the fifteenth part. Left: a staged site's key with a NUL (RL-1434); the build's switches read from the environment by each pass (RL-1432, the author's).
* **`bella-lint`'s second increment and the register's words** (2026-12-24; Question 107; the session of questions, its first three groups): `[lint]` in `bella.toml` (`select`, `ignore`, `strict_types`) under the command line's options; 45 checks (D-05 narrowed to what can show an order, D-64 by the scope's bindings, D-08 through `repr`, `args` and the current exception in a broad handler, three narrow warnings where the register says no: D-47, D-57, D-59); 94 case headers declare the entries their case is about, and `make bella-lint` compares declarations and findings in both directions over the cases and the six drivers (the test suite runs the same comparison). D-66 (the sizes `sys.getsizeof` and `__sizeof__` return: section 2's sentence as an entry the rule can name), a clause of D-65 for a class body's namespace (RL-1430) and a pointer from D-05 to D-64; D-67 (a `StopIteration` that leaves the generator of a lambda that yields; Question 119), D-68 (a comprehension's target that reuses a variable of an enclosing function and is captured; Question 112) and D-04's clause for the callbacks of weak references (Question 120): D-69 (the two bounds of a slice in an augmented assignment whose right side raises), D-63's words for a class pattern's attributes and D-43's for a dictionary comprehension (Question 110), and section 5's sentence on where CPython's C looks a builtin up (Question 115): all in the spec (v1.07), the register and the linter; `pipeline/tests/test_registered_departures.py` holds D-67, D-68, D-69 and the two additions on both sides. Left: the rules that need types; the name a built-in's argument error gives the callable (Question 114: open, low priority; RL-1392, RL-1395, RL-1426).
* **A generator expression's function is made where it is used** (2026-12-24; RL-1433; review A129): only the code is hoisted, no hidden variable; the control check accepts every plan of the sweep that found the class. With it: a generator expression in a class body that reads `__class__` (RL-1439), the harness reads a case's `# timeout:` (RL-1436), E-05 names `bytearray.__alloc__` and a type's `__vectorcalloffset__` (Question 113; spec v1.08). Left, the evaluators' own: an extra traceback entry at an inlined comprehension and the host's counts in a code record under `eval2` (RL-1440, RL-1441), an intervening `global` under `eval1` (RL-1442).
* **Measured in general code** (2026-12-23; review-log, A106 and A107): a call's arguments and a method's receiver (a guarded exact-list or dict receiver without a count is exact and local to the emitter; the wider conventions are with the author, Question 108); a global's load (the per-name cells stay: a read is 28 to 53 instructions, and neither an index at the site nor a cell that holds the value would pay). **Taken** (the fourth batch): a comprehension whose first clause iterates a `range` call runs on a machine counter under the guards of the `for` statement's (C-6-45; `BELLA_COUNTED=off` builds without); an exact list's `append` reads its receiver from a fast local without a count (the first of Question 108's A; under `BELLA_VIEWS`). **Doubles in machine locals** (design B) are measured and designed (A108): with the slot written at every store the escape-time row runs 54.6% fewer instructions and the n bodies row 20.0%; with the author (Question 109).
* **Found by the workers beside their tasks** (review-log): a metaclass's `__getattr__` after a descriptor's AttributeError (RL-1342) and a borrowed slot descriptor's place in a class's dict (RL-1343), both fixed in the fourth batch; a namespace's cells after `clear()` and a bulk `update` (RL-1344), reproduced and in work.
* **The fourth batch** (2026-12-23; DECISIONS; review-log, A110 and A111): seven sessions' steps, joined in one worktree, reviewed there by two further sessions and ported together. Beside the entries above: a staged text's compiler warnings are given at each compile, as CPython's are (F5; C-8-33); `yield from` lets go of what it delegates to where CPython does (RL-1362, RL-1363). The two reviews read 3,000 rows more on three legs: the steps hold, and twelve older differences came with them (RL-1357 to RL-1368; two fixed, four in work, six with the author in Questions 110 and 112). **Its second part** (the same day): a namespace's cells after a bulk fill (RL-1344); the four attribute reads of A111 (RL-1364, RL-1366 to RL-1368); seventeen of the 158 built-in names the runtime lacked (the `__getattribute__` of `type`, `module`, `method`, the generic alias, the union, the two weak proxies and the lazy import, called by name; five `__text_signature__` getters; `generator.gi_code`; `code.__repr__`; the capsule's `__doc__`; `_hmac.UnknownHashError`), 141 left, of which the specification excludes or defers 136 and five are CPython's internals, for the author; a list's append that cannot grow keeps the item's count as it was (RL-1356). In work: eight more prelude iterators as C++ types (D14; reviewed, A112: five small differences being fixed), an exception that leaves a `try` statement's `else` with a hidden value still held (RL-1375).
* **Answered 2026-12-23** (DECISIONS): Question 106, point 1: the end of an iteration by `__getitem__` travels in an error output along that one call, backend only (in, 2026-12-23: C-6-46, `BELLA_SEQ_END=off` builds without; with the switch on the two tricky targets make 212 and 835 throws fewer and run 5.6% and 14.9% fewer instructions; reviewed, A114, and its findings fixed). Question 111: the emitter's port onto L4 by moving one family of its decisions at a time into checked plans, the emitted text byte-identical at every step (in, 2026-12-24, all seven steps: `make emitted-text`; a layout plan per code object, `pipeline/l4/layout.py`; the typed joins as a table, `pipeline/l4/joins.py`; the boxed operations as a table of helper records, `pipeline/l4/operations.py`; branches, loops, counted ranges, the places of typed fragments, the exceptions and returns of code that does not suspend, and the generators (fields, suspension points, rows, delegation, `close` and `throw`) as a control plan, `pipeline/l4/control.py`; the unit (the order of functions and prototypes, the tables of names, constants and globals, the code records), the frames and entries, and the body as a stream of records, `pipeline/l4/unit.py`, `pipeline/l4/frames.py`, `pipeline/l4/body.py`, which is all the printer reads; each with a validator of its own under `validation/`, run by `BELLA_CHECK_LAYOUT=on`, and each with the emitted text byte for byte what it was. Step 1 reviewed, A113, and hardened after it; steps 2 and 3 reviewed, A115, and the checks tightened after it; steps 4 to 7 reviewed, A117, A119, A121 and A125: every altered plan refused, and what the reviews found beside them is in the log). The checks a batch gets before it is pushed are the narrow ones; the corpus and the whole test suite run once a day (CLAUDE.md).
* **Question 99** (2026-12-21): RL-1254 is D-58 and RL-1270 is D-59. **Question 101** (2026-12-21): RL-1275 is D-60 (the author's A; spec v1.02, the row's words approved 2026-12-22).
* **After phase 2.5** (Question 100, 2026-12-21; DECISIONS, design section 11): phase 4 before phase 3. `async` first (coroutines, asynchronous generators, `select` and `_socket`, `asyncio` on one thread), then the threaded core; whether the island or the rest of phase 4 follows is decided at the core's gate, after a stock-take on numpy or scipy of the bridges the island would still need, on which its approach is weighed again. Phase 4 opens with the bar for single-thread speed and the four protocols of section 14, each a question to the author.

## Phase 4

Opened 2026-12-25 with its first increment, `async` on one thread (Question 100; design section 11, "The order after phase 2.5").

* **The study and its validation** (2026-12-25; review-log, the worker's study and A130): a proposal of 43 steps in six tracks, and a review that keeps its direction and asks for five small experiments before the steps are scheduled: (1) one typed `async def` made, called, closed and completed on all three legs, with its flags, its code's identity and the abstract classes (RL-1443 to RL-1445 end there); (2) one `await` of a token inside `try`/`finally` across a change of stack segment and a pending signal, which fixes how a coroutine resumes and what the validators hold; (3) an asynchronous generator's cleanup in the reference model first (the hooks, the finalised mark on the acyclic and the cyclic route, resurrection); (4) the import of `asyncio` proved: the closure's ledger, the guards, the lazy pools, the cycle with `_asyncio`; (5) the smallest loop: `sleep(0)`, a cancelled read on a socket pair, the wake-up, an interrupted main program.
* **Done of it** (2026-12-25; the steps are codex sessions', each reviewed by another before it was published; DECISIONS, design): the module `select` in C++ with `selectors` compiled (C-7-118 to C-7-120; review A135); the first experiment: a coroutine with no `await` made, called, run to its end and closed on the three legs, the other asynchronous constructs stopping by name where they would run (C-3-127; review A134; RL-1443 to RL-1445 end with it); a stop where nothing can leave keeps what the program printed (RL-1447: found beside A134, the orchestrating session's repair, held by its rows).
* **The third experiment** (2026-12-25; design, "An asynchronous generator's cleanup, in the model first"): the reference model holds an asynchronous generator's cleanup on both routes, compared with CPython whole (`refmodel/tests/test_async_generator_cleanup.py`); the runtime's hooks followed with the asynchronous generator's later steps.
* **The second experiment** (2026-12-25; C-3-128; review A138; design, "An `await` that suspends"): one `await` of a program's own awaitable and of another coroutine, on the three legs, with a signal raised meanwhile, and compiled across a change of stack segment; the review's sweep of the protocol is a kept test.
* **`subprocess` compiled** (2026-12-25; C-7-128; review A139, RL-1487 to RL-1491; design, "`subprocess` is the library's module"): the stand-in is gone; what needs no child is CPython's but for the errors the spawn route's stop hides (RL-1488) and D-20; creating a child stops by name on both routes.
* **`ssl` as on a CPython without OpenSSL** (2026-12-26; C-7-129; reviews A147 and A166, RL-1602 to RL-1608; design, "`ssl` is the library's module"): `_ssl` is omitted and `Lib/ssl.py` compiled as written, so that `import ssl` raises ModuleNotFoundError for `_ssl`; D-20 and section 7 say so (spec v1.10). Kept: the case, `pipeline/tests/test_ssl_absent.py` with its five programs, the row of the manifest sweep, and the closure tool's and the linter's tests. Remaining: TLS, with its licence decision, and `find_spec`, `import_module` or `__import__` reached by a name an import statement gave it: a library module so asked for stops by name, and a module of the program's own that nothing else names is not found (RL-1602).
* **Throwing and closing into a delegation** (2026-12-25; C-3-129): a coroutine suspended in an `await` is given `throw`, `throw(GeneratorExit)` and `close` over each kind of thing an `await` delegates to (a generator, a native coroutine, an iterator that is neither, with and without `throw` and `close`, and one whose `throw` and `close` cannot be looked up), for each way the delegate can answer; the three legs agree with CPython with no change to the runtime or the evaluators (the `await` step's machine already did it). The traceback entries of a few of these (a throw over each plain kind of delegate and through deep chains, one close) are a kept test for the L2 evaluator and the compiled program (`pipeline/tests/test_delegation.py`); the L1 evaluator's tracebacks here are not CPython's (frames of its own, other line numbers), so the test leaves it out.
* **`async with` and `async for`** (2026-12-25; C-3-130, C-3-131; reviews A141 and A145, RL-1496 to RL-1517; design, "`async with` and `async for` over a program's own asynchronous iterator"): both statements run on the three legs over a program's own managers and asynchronous iterators, and the repair of the traceback an exit receives holds for the ordinary `with` too. Kept: the two cases, generated rows of lookup, unwinding, turns and lifetimes, the reviews' reductions and the validators' mutations. Remaining: the evaluators' longer lifetimes and host frames (asynchronous generators: the next bullet; the asynchronous comprehensions: the bullets below).
* **Asynchronous generators: the body, `__anext__` and `asend`** (2026-12-26; C-3-132; review A150, RL-1571 to RL-1576; design, "An asynchronous generator's body, `__anext__` and `asend`"): a `yield` in an `async def` runs on the three legs, driven by `async for`, `__anext__()` and `asend()`; this settles RL-1498. Kept: the case, twelve programs with 720 generated rows of bodies, endings and driving schedules, the compile errors, the stop of `ag_frame` and the validators' mutations. Remaining: the names and counts the evaluators' `ag_code` shows (`athrow`, `aclose`, `aiter`, `anext`, the hooks and the asynchronous comprehensions: the bullets below).
* **`types.coroutine`** (2026-12-26; C-7-115; review A152, RL-1577 to RL-1580; design, "A generator function marked a coroutine by `types.coroutine`"): the library's decorator marks a generator function on the three legs, so that its generators can be awaited, by E-02 and E-07 narrowed for that replacement. Kept: the case and `pipeline/tests/test_types_coroutine.py`, four whole programs and a sweep of 190 processes against CPython. Remaining: every other `code.replace` and `__code__` assignment (stops by name), the growth of a program that goes on making copies, and the evaluators' views of the host's code.
* **`athrow` and `aclose`** (2026-12-26; C-3-133; review A164, RL-1609; design, "Throwing into and closing an asynchronous generator"): both run on the three legs, by direct and indirect calls, through the driver `async_generator_athrow`. Kept: the case, `pipeline/tests/test_async_generator_close.py` (4,320 generated rows and seven programs) and the model's test of what an undriven `athrow` holds. Remaining: the older limit of the first evaluator that the review met, a frame's local released while a traceback holds the frame.
* **The built-ins `aiter` and `anext`** (2026-12-26; C-7-116; reviews A165 and A169, RL-1610 to RL-1612; design, "The built-ins `aiter` and `anext`"): both run in a compiled program, with `anext_awaitable` for a default, and the lookup they share with `async for` and `await` treats a descriptor's AttributeError as CPython does. Kept: the case and `pipeline/tests/test_aiter_anext.py` (six programs, four on the three legs and two compiled only, and 1,008 generated rows). Remaining: the evaluators' bare calls of a replaced built-in and their descriptor errors in `async for`.
* **The hooks of an asynchronous generator** (2026-12-27; C-9-29; reviews A172 and A174, RL-1642 to RL-1647; design, "The hooks of an asynchronous generator"): `sys.set_asyncgen_hooks` and `sys.get_asyncgen_hooks` run in a compiled program, the first call of `__anext__`, `asend`, `athrow` or `aclose` on an asynchronous generator calls firstiter and keeps the finaliser, and an unfinished generator that is dropped or collected goes to that finaliser. Kept: the case, `pipeline/tests/test_async_generator_hooks.py` and the model's `refmodel/tests/test_async_generator_cleanup.py`. Remaining: the first evaluator's lost locals and both evaluators' late callbacks at exit.
* **Asynchronous generator expressions** (2026-12-27; C-3-134; review A170, RL-1648 to RL-1652; design, "Asynchronous generator expressions"): an `async for` clause, or an `await` or an eager asynchronous comprehension that makes a generator expression asynchronous, gives an asynchronous generator on the three legs. Kept: the case, `pipeline/tests/test_async_genexpr.py` with its row files and generated rows, and the validators' test. A171 then found the location of an asynchronous turn wrong for this step as well, on all three legs; repaired (RL-1654). Remaining: the evaluators' differences in the release of sources and iterators and in a generator expression's code object, and the first evaluator's opening line where the first iterable of a generator expression written over several lines fails (RL-1660).
* **The eager asynchronous comprehensions** (2026-12-27; C-3-135; reviews A171 and A175, RL-1653 to RL-1662; design, "Eager asynchronous comprehensions"): list, set and dict comprehensions with `async for`, or an `await` or an eager asynchronous comprehension that makes them asynchronous, run inside the enclosing coroutine, asynchronous generator, or asynchronous generator expression around one, on the three legs. Kept: the case, `pipeline/tests/test_async_comprehensions.py`, `pipeline/tests/test_review_a171.py` with their row files, and the validators' tests. Remaining: the evaluators' limits (their frames in tracebacks, their closure cells, a lifetime, lines and a `global` name of the first evaluator, RL-1662). The deviation for a target named like a `nonlocal` of its function is registered as D-71 (RL-1659; Question 121, answered on 2026-12-27).
* **The item path of an asynchronous generator** (2026-12-27; review A180, RL-1663 to RL-1665; design, "The item path of an asynchronous generator"): a compiled program takes an item from the runtime's own awaitables without a thrown StopIteration; by the step's own measurement `async for` over an asynchronous generator goes from 52,006 to 1,268 instructions an item (CPython 2,076), and the review reproduced it (51,996 to 1,270). The method name in an argument-count error of `coroutine_wrapper.send` has since been made exact with the repairs of the native Future (RL-1664, RL-1703). Remaining: a loop over an asynchronous generator for the benchmark set, since the kept test holds no cost (RL-1665); and, by the step's measurements, `async with` (5,485 against CPython's 2,696), `await` of a coroutine (1,862 against 1,497), the method load of an explicit `asend` call (664 an iteration) and a free list for the driver (about 36 instructions at most).
* **The model's release of firstiter** (2026-12-27; reviews A177, A179, A181, A183, A184 and A185, RL-1666 to RL-1679; design, "The model's release of firstiter"): the reference model releases firstiter as the C does, with no handler and no second `raise`, and keeps no argument or finaliser in its frames; the compiled runtime was not touched. Remaining: a consistency error at the release reported, not raised (RL-1673); a one-argument throw releasing the frame early (RL-1675); an unfinished finalisation after a raising counted destructor (RL-1676); the model's own frames in a traceback (RL-1677); a count stranded by tracing or signals at the model's instructions (RL-1678); the order of release under the host's JIT (RL-1679).
* **`asyncio` imports, on a native `_asyncio`** (2026-12-27; C-7-131; review A178, RL-1680 to RL-1685; design, "`asyncio` is the library's package, on a native `_asyncio`"): the library's package is compiled in place of the stand-in, and a selector loop is made and closed.
* **The running loop, the current task and the registries of tasks** (2026-12-27; C-7-132; review A182, RL-1686 to RL-1695; design, "The running loop, the current task and the registries of tasks"): the module functions of `_asyncio` are C++, and a loop runs callbacks, timers, sockets and, through a task factory, the library's Python tasks.
* **Open from the import and the running loop** (2026-12-27; reviews A178 and A182): the objects a failed execution of `_asyncio` keeps alive are registered (a clause of D-19, the author, 2026-12-28; RL-1682); which objects are finalised in two exit scenarios is registered in D-07 (RL-1691); and four leads for the cost of a loop turn, per turn by the review's measurement: the deque's length, `append` and `popleft` 21,630 instructions, `math.ulp` 10,557, `Context.run` with `copy_context` about 8,622, `time.monotonic` 4,595 (RL-1690); also the evaluators' limits (RL-1683, RL-1684, RL-1692) and the frame stop (RL-1693), which waits for the frames step (Question 122, answered on 2026-12-27: frames of generators, coroutines and asynchronous generators with the reads the library's diagnostics need; then the running stack if an unobserved call gains no instruction; `f_locals` stays excluded).
* **The native Future and its iterator** (2026-12-27; C-7-133, C-9-30; review A186, RL-1696 to RL-1702; design, "The native Future and its iterator"): `_asyncio.Future` and FutureIter run compiled, and the review's findings 1 to 5 and its cost are repaired.
* **A managed dictionary's release** (2026-12-27; reviews A186 and A188, RL-1701 and RL-1710; design, "A managed dictionary goes before the base's release"): the model and the header give up a managed dictionary before the built-in base's release.
* **A weak reference during release** (2026-12-27; reviews A188 and A194, RL-1709; design, "A weak reference asked while its referent is released"): it answers None, where the compiled program ended with status 134.
* **Open from the Future and the release rules** (2026-12-27; reviews A186, A188 and A194, RL-1700, RL-1711 and RL-1715): the iterator's type after a retried import is registered as D-73; which class's deallocation owns the weak reference list for `ast` node types and subclasses of `types.GenericAlias` is left open by the author's answer of 2026-12-28 (RL-1711; each class gets CPython's order when it moves to C++); the kept weak sweep runs in one process and sorts the collector's events.
* **The native Task** (2026-12-27; C-7-134, C-7-135; reviews A189 and A193, RL-1723 to RL-1730; design, "The native Task"): `_asyncio.Task` runs compiled; three of the step's four findings are repaired by the Task's repairs, the fourth, at the exit, by the third repair round.
* **The module's state at the exit** (2026-12-27; reviews A187, A189, A191, A192, A198 and A199, RL-1717, RL-1726, RL-1727, RL-1743; design, "The state of `_asyncio` at the interpreter's exit"): a late finaliser can use futures, tasks and the module's functions, and what only the caches hold is finalised, after the collector's weak-reference step; what still differs is below.
* **Raising an exception object** (2026-12-27; reviews A186, A187, A191 and A192, RL-1718, RL-1731; design, "Raising an exception object as `_PyErr_SetObject` does"): one entry, with the restart of the normalisation, the owned triple, the prelude primitive and the resume inside a handler.
* **The `raise` statement and the metaclass** (2026-12-27; reviews A189 and A192, RL-1728; design, "The `raise` statement asks the metaclass"): a compiled `raise` asks the class's metaclass as CPython does.
* **A named module's attribute read as the C reads it** (2026-12-27; reviews A192, A198 and A199, RL-1750; design, "A named module's attribute is read as the C reads it"): one private primitive, used by ten preludes, for `json`'s decode error class and the other sites of that kind.
* **Open from the Task, the exit, the raising and the lookups** (2026-12-27; reviews A187, A189, A191, A192, A193, A198 and A199, RL-1721, RL-1729, RL-1730, RL-1735 to RL-1737, RL-1739, RL-1740, RL-1742, RL-1744 to RL-1747, RL-1749, RL-1752, RL-1753 and RL-1755): Question 123, answered by the author on 2026-12-27 (register now, look again with the design of native-module state; registered in D-07 (2026-12-28)), holds three things, each with no use known (an object handed to a substituted registry during the exit is finalised; a finaliser that registers a new cyclic object gets another set of finalisers; the third repair round's substituted registry, whose `add` CPython runs after the builtins are cleared and a compiled program runs before). A192's weak-reference rows are fixed. Recorded from the exit pass: A198's two notes and a length that stays 1 where an iteration is empty (A199). The lookup repair left the sites where the C does another operation. The evaluators' limits: the second asks the metaclass more often than CPython, and both lose a global marker's finaliser at exit with the host's Task. A `throw` outside a handler costs 367 instructions more than before the fourth repair round (A192's measurement). The tests' limits: the Task repairs' generated sweep does not reach the error-path formatting calls (A193), and the exit and metaclass tests have no frozen row count, compare sorted lines in some exit rows and keep no row of the remaining shapes (A192). A6 (eager tasks, stacks, a task's `repr`) waits for the frames step (Question 122, answered on 2026-12-27: frames of generators, coroutines and asynchronous generators with the reads the library's diagnostics need; then the running stack if an unobserved call gains no instruction; `f_locals` stays excluded).
* **The Runner and sleep** (2026-12-27; C-7-137; review A195, RL-1758 and RL-1763; design, "The Runner and sleep"): `asyncio.run`, `Runner`, `sleep`, timers, contexts and SIGINT run compiled with no change of the runtime, and the paths that read a frame stop by name.
* **gather, wait_for, timeouts and TaskGroup** (2026-12-27; C-7-138; review A195, RL-1759 and RL-1761; design, "gather, wait_for, timeouts and TaskGroup"): the library's combinators run compiled with deferred tasks, and the eager factory and the group's `eager_start` stop by name.
* **Queues, events, locks, semaphores, conditions and barriers** (2026-12-27; C-7-139; review A195, RL-1759; design, "Queues, events, locks, semaphores, conditions and barriers"): the library's queues and synchronisation primitives run compiled, shutdown, cancellation of a woken waiter and loop binding included.
* **Open from the Runner and the primitives** (2026-12-27; reviews A190 and A195, RL-1757, RL-1762 and RL-1764): the default exception handler's report of a task waits for the frames step (Question 122, answered on 2026-12-27: frames of generators, coroutines and asynchronous generators with the reads the library's diagnostics need; then the running stack if an unobserved call gains no instruction; `f_locals` stays excluded), debug scheduling goes with the running stack, the second point of the frames question (Question 122, answered on 2026-12-27: approved if an unobserved call gains no instruction), and four older evaluator failures stay open (C-3-62, C-3-92, C-8-12, C-8-19).
* **The thread pool's boundary** (2026-12-27; C-7-140; review A196, RL-1769 and RL-1774; the integrator's rehearsal, RL-1770; design, "The thread pool's boundary"): `concurrent.futures.thread` and `queue` are compiled, a program's work runs on the loop's thread through an `Executor` subclass of its own whose `submit` starts no thread, and a program stops by name where a thread would start; the process and interpreter pools still stop at import.
* **`_queue` in C++** (2026-12-27; reviews A196 and A197, RL-1765 to RL-1768 and RL-1778 to RL-1780; design, "`_queue` is native"): `SimpleQueue` on the C's ring buffer, an untimed `get` that waits for a signal, and CPython's order of release.
* **Open from the thread pool's step** (2026-12-27; reviews A196 and A197): objects kept only by an attribute of `_queue.Empty` or of another of the runtime's own classes are not finalised at the exit, nor what they reach (older, by class; RL-1767): to be repaired as a step of its own with a sweep of the class, and to the author if the repair is not exact and small; the resolver rows with a host given as bytes wait with the `idna` codec (RL-1769); the redundant flag of `queue.cpp` (RL-1778), a kind of its own for the ring (RL-1779) and the ring test's limit (RL-1780); the limits of the step's matrix (RL-1774), the two waits' signal handling (RL-1783) and a stale comment in the runtime's header (RL-1784).
* **The never-awaited warning and origin tracking** (2026-12-25; C-9-28; reviews A140 and A144, RL-1518 to RL-1540; design, "A coroutine that was never awaited, and where it was created"): a coroutine dropped or collected before it starts gives CPython's RuntimeWarning on the three legs, and `sys.set_coroutine_origin_tracking_depth`, its getter and `cr_origin` work. Kept are the case and `pipeline/tests/test_coroutine_never_awaited.py`. A compiled program still stops by name at `cr_frame`, and the evaluators' tracebacks of an uncaught error and some origins are not CPython's. The hook's traceback under an "error" filter in a compiled program that holds no `warnings` module is registered (a clause of D-27). With the author: the type of the two `sys` functions on the evaluators.
* **The evaluators' host compiles and the program's warnings** (2026-12-26; RL-1567, RL-1570; reviews A155, A158, A161 and A167, RL-1613 to RL-1641; design, "The evaluators' host compiles stay out of the program's warnings"): both evaluators compile under `quiet_compile` (`pipeline/quiet.py`), so that a host compile changes no filter and no registry of the program's and leaves the C's cached list alone; of an imported module they give the parser's warnings only. Kept: `pipeline/tests/test_evaluator_warnings.py`. The repair stops at its third round. Remaining, as the evaluators' limits: the import rule, the main program's code generator warnings, the older refusals, caller and audit hook of the first evaluator, warnings of the same category from an import hook, `-b`, what inspection of the guard shows, the C's cached list and a filter changed during the C's search (RL-1634), the interruption that leaves the binding (RL-1635), the manager's limit (RL-1640), and the double warning under `-X context_aware_warnings=1` (RL-1641).
* **`_socket`'s Internet addresses and name service** (2026-12-25; C-7-123; reviews A142 and A146, the read S54, RL-1541 to RL-1556; design, "`_socket`, its third part: Internet addresses and the name service"): the address conversions, `getaddrinfo`, `getnameinfo`, the host, service, protocol and interface calls, and `bind`, `getsockname` and `getpeername` for IPv4 and IPv6 are C++ from `Modules/socketmodule.c`. A host outside ASCII, and a `str` subclass whose `encode` raises UnicodeEncodeError or does not return exact `bytes` or `bytearray`, stop by name. Comparisons with CPython of numeric and local queries, sweeps of the argument messages and the codec's stops are kept tests; none makes a reverse lookup that succeeds. Next: the whole `idna` codec in C++ (the author's answer of 2026-12-26).
* **`_socket`'s connections and options** (2026-12-25; C-7-124; review A143, RL-1557 to RL-1560; design, "`_socket`, its fourth part: connections, socket options and the byte-order functions over the Internet families"): `connect`, `connect_ex`, `listen`, `accept` and the socket options work over IPv4 and IPv6, blocking, with a timeout and non-blocking, with signal handlers run during the waits, and so do the byte-order functions. Kept are the case, `pipeline/tests/test_socket_tcp.py` with its rows and the new rows of the socket sweeps. Remaining: a successful buffer export of a program's own class as an option's value stops by name ([P2+]), a host name outside ASCII waits for the `idna` codec's step, and `socketserver` and `http.client` stop at their import.
* **`_socket`: Unix addresses and datagrams** (2026-12-25; C-7-125; review A148, RL-1561 and RL-1562; design, "`_socket`, its fifth part: Unix addresses and datagrams"): Unix stream and datagram sockets work with pathname, abstract and autobound names, and `sendto`, `recvfrom` and `recvfrom_into` work over `AF_INET`, `AF_INET6` and `AF_UNIX`. Kept: the case and `pipeline/tests/test_socket_datagrams.py`, with a sweep of 170 processes against CPython. Remaining: `recvmsg`, `recvmsg_into`, `sendmsg_afalg`, the ancillary data of `sendmsg`, the other families, host names outside ASCII (the `idna` codec's step), and, in a compiled call, a keyword named by a `str` subclass and passed through `**` (older, general to calls).
* **`_socket`: several buffers in one call** (2026-12-26; C-7-126; review A149, RL-1564 to RL-1566; design, "`_socket`, its sixth part: several buffers in one call"): `sendmsg` gathers the buffers of an iterable into one call over `AF_INET`, `AF_INET6` and `AF_UNIX`, and `CMSG_LEN` and `CMSG_SPACE` answer. Kept: the case and `pipeline/tests/test_socket_sendmsg.py`, with a sweep of 120 processes against CPython. Remaining: ancillary data (checked, then a stop by name), `recvmsg`, `recvmsg_into`, `sendmsg_afalg`, `send_fds` and `recv_fds`.
* **Next of it**: ~~`_socket`'s first two parts with `socket` compiled in place of its shim~~ (done 2026-12-25: C-7-121, C-7-122; review A137, RL-1469 to RL-1479; design), ~~then its addresses and the Internet families~~ (done 2026-12-25 with connections, Unix addresses and datagrams: C-7-123 to C-7-125; reviews A142, A143, A146 and A148; design); ~~then `sendmsg` with several buffers~~ (done 2026-12-26: C-7-126; review A149; design), ~~then `types.coroutine`~~ (done 2026-12-26: C-7-115; review A152; design), then the other message calls and ancillary data and the whole `idna` codec; then the native module's execution step for `_asyncio`'s cycle and the smallest loop.
* **The closure's ledger** (2026-12-25; the fourth experiment; `docs/reviews/2026-12-25-codex-astra-asyncio-closure-ledger.md`): `import asyncio` and a run of `sleep(0)` need 43 modules more (37 Python sources compiled as they are, 6 C modules mapped, 9 stops by name); one thread with every pool's binding real, 63. `tools/closure.py` proves three more guard forms (a star import inside the `asyncio` package, an import the manifest omits for its importer, `sys.implementation.name`) and forgets a platform fact a module writes; the committed locks are as they were. For the accelerator: a native module that imports Python modules while it is being made needs an execution step after it is published (the runtime fills a native module at creation today).
* **`concurrent.futures` on one thread** (2026-12-25; C-7-127; the ledger's smallest cut; DECISIONS): the package and its `_base` compiled as they are, so `Future` works with no worker (its states, callbacks, `wait`, `as_completed`, an executor of the program's own); `_interpreters` is a native module with CPython's names (`runtime/src/interpreters.cpp`), each operation stopping by name after CPython's checks of its arguments; the three pool executors are the library's lazy bindings, and the first read of one stops by name at the import of its module. The closure has 271 modules where it had 264; the six targets' locks are as they were. The spec's Concurrency row still has the package at [P2+]: its words are the author's, to come with `select`'s.
* **Answered 2026-12-25** (DECISIONS, "what the `async` increment covers"): a program stops by name where a thread would start, so host names through `asyncio` wait for the threaded core; `_ssl` is omitted as `_hashlib` is, TLS later; `subprocess` is compiled and creating a child stops by name, for now; sockets are IPv4, IPv6 and Unix, stream and datagram, with `select`, `poll` and `epoll` and a blocking `getaddrinfo`.
* **Answered 2026-12-26** (DECISIONS, "`types.coroutine` by a narrowing of E-02 and E-07, and the `idna` codec in C++"): E-02 and E-07 are to be narrowed for exactly the replacement `types.coroutine` makes, `types.py` staying the library's; the `idna` codec is to be written in C++ and to join the codec set. Each is a step of its own (C-7-115, C-7-130), and the spec's words come to the author with it.
* **Answered 2026-12-27** (DECISIONS, "the author's answers: frames, the gate's programs, a comprehension's target, the `idna` deviation and the exit of `_asyncio`"): the frames of generators, coroutines and asynchronous generators with the reads the library's diagnostics need, then the running stack if a call nobody observes gains no instruction, measured (otherwise it returns to the author), `f_locals` excluded (Question 122): rows A6 and L14 can be built (A6's stack of a running or failed task, and debug mode, only after the running stack), B8's debug half after the running stack; the gate's programs are the study's Easy A and Tricky A (rows T1 and T2); a comprehension's target named like a `nonlocal` of its function is a deviation, D-71 (Question 121); D-70's sentences are approved, with a clause (f) for an argument released at the call's return; the three exit differences of the native `_asyncio` are to be registered (Question 123). Owed, each with words the author approves first: E-02's sentences with the frames step; D-70 still waits for the codec's publication; D-71 and the exit's clause are registered.
* **Answered 2026-12-28** (DECISIONS, "the author's answers: the gate without the running stack, the threaded core straight to atomics, and the registrations D-71 to D-77"): the `async` gate is taken without the running stack (asyncio's debug mode, `get_stack` of the running task and a failed task's stack stop by name and are listed in the gate's report; the running stack is built on the threaded runtime's per-thread state); the threaded core goes straight to atomics, with no stage under a global lock and a test-only switch that runs threads one at a time, and the study's packets are to be re-planned for that route and validated; RL-1492 is to be fixed exactly as a small step; nothing like a GIL (the author's note of 2026-12-28; read by the integrator as: in no shipped build, mode or fallback); programs that depend on it go to the author one by one; open row: RL-1711 (left open by the author's choice); on 2026-12-29 the author chose an exact repair of all the C library's texts (RL-1549, RL-1787, RL-1788), carried out and published, and withdrew D-15's clause before it was registered; D-71 names NameError too (RL-1789); D-71 to D-77 and the additions to D-07, D-19, D-27 and D-68 are registered; D-70 still waits for the codec's publication.
* **With the author** (the session of questions): the second look at D-08 and D-25; from the reviews of 2026-12-25: what the closure tool promises about a program that changes what the build fixed (RL-1451, with RL-1448); and the words of the spec's Concurrency and Network rows and of section 9 for what one thread now has. Before phase 4's core, by measurement or model: the bar for single-thread speed and the four protocols of design section 14; the study of the threaded core has been written and reviewed (review A209), and the plan of the core for the direct route has been written and validated (2026-12-29); its documents enter with the core's contract.

## After Gate 0

* Consolidate the documents (review log D-2): rewrite design sections 3-10 around the final
  decisions, keep sections 13-15 as history, and let `docs/reviews/review-log.md` carry review
  history; make each `PassSpec` status name its evidence, so that "tested" points at the tests.
* Phase 2, decided 2026-11-03 (`docs/DECISIONS.md`): typed code. Static types from the checked
  annotations, exactness guarded where values enter a typed function, Bella's flow analysis
  inside; unboxed `int`/`bool`/`float`, direct calls where the binding provably never changes.
  Until then the compiled program is an exact C++ rendering of CPython's evaluation.
* Phase 2, decided 2026-11-02: the author's glue pass for module globals, an L2-to-L2 pass after
  `resolve-names` giving every global the closed world sees a field in one application object.
  The module dict becomes a view over the fields (insertion order, mutation counter), written in
  `refmodel/objects.py` first as a kind of object for modules; 15 closure modules and every module
  with a dataclass expose their dicts, so migrating on exposure would not pay. Also phase 2: the
  oracle's types in L2 (`Fact.TYPES`, closing the marked gap of task 4) and a pass for the common
  try-and-catch idioms (C++ throws cost about ten times a CPython raise).

## Later

* D-06's source lines (review A85 ranked the entry fifth of those most likely to stop Bella's use): a traceback could read the
  line's text from the source file at the moment it is printed, as CPython does, where the file is there; a question for the
  author when tracebacks are next worked on (2026-12-22).
* ~~C-8-20 under eval1 takes 37 s of the harness's 120-second limit when run alone (it builds chains 200 000 deep in the L1
  evaluator), and on 2026-11-29 a full run at JOBS=8 lost it to the limit.~~ (done 2026-12-01, the final round's A6: a
  case's `# timeout:` header, 300 s for C-8-20.)
* ~~The stack a compiled program needs: to analyse~~ (the author, 2026-11-22 with Question 28 and 2026-11-24 with Question
  42: "such stack growth might flag a deeper design issue"). Analysed 2026-11-28 (Question 70: A; RL-1004, RL-1005;
  design.md's paragraph on the stack): a frame on the native stack is the design and the speed, the limit is in its
  degree and in a fixed stack per thread. Measured on 256 MiB: a minimal recursive call takes about 720 bytes a level
  (372,548 levels), a function of 20 statements about 2.3 KiB (114,825), `json.dumps` of nested lists about 9.6 KiB
  (27,892; CPython's C about 145 bytes, 57,937 on 8 MiB), where CPython's Python frames are on the heap and bounded by the
  recursion limit alone. Left, in this order:
  * ~~**Segmented stacks, before the threads milestone (Question 70: A).**~~ Done 2026-12-01 (C-8-27; `threading.stack_size`
    goes with the threads milestone). At the stack check a call that would overflow
    runs on a new segment, so depth is bounded by memory and the recursion limit, as in CPython, and a thread needs no
    stack size (`threading.stack_size` then honoured as CPython's). `on_main_stack` has the mechanism (`makecontext`,
    `swapcontext`); a C++ exception does not unwind across the switch, so each segment's base catches what reaches it and
    throws it again on the segment below; the stack watch (RL-624) takes each segment's bounds; signals keep the
    alternate stack. D-17 narrows when it lands. Two to three days, a case first (C-8-20's and C-8-21's rows deeper).
  * **Cost items, now (Question 70: A):** ~~frame slots reused by liveness~~ (done 2026-11-30: the emitter's slots,
    `_temp_slots`, and `--param=min-size-for-stack-sharing=0` for the program's and the prelude's units, GCC having given
    each call's returned Ref a slot of its own below -O2; a function of 80 statements 20,240 bytes to 320, `json.dumps` 848
    levels to 3,961 on 8 MiB, no run-time cost; design.md "A frame the size of its deepest statement". Left of it: a
    generator's temporaries keep a slot each, and the standard library's units at -O0 share none of the C++ temporaries:
    measure what -O1 costs their compile before choosing); ~~`_json`'s walk in C++~~ (done 2026-11-30:
    `runtime/src/json.cpp`, the prelude keeping the types; on 8 MiB nested lists 2,064 bytes a level to 96, dicts 3,104 to
    208, a decoded document 1,695 to 256 (CPython 144, 257, 128); a 320 KB document encoded in 13 ms where it took 445 and
    decoded in 13.5 where it took 410 (CPython 4.2 and 5.7); five differences of the prelude's put right with it;
    design.md "json's walks in C++", `test_json_walk.py`); ~~a thin `invoke`~~ (done 2026-11-30, measured and kept:
    inline in `runtime.hpp` for a Python function and a bound method, keyword calls one list; a plain call 624 bytes a level
    to 304, a method 1,008 to 687, a closure 1,264 to 591, keyword calls 20 per cent faster, the rest as fast; design.md "A
    thin `invoke`"). Later, and not now (the author, 2026-11-30): where the annotations make a call certain (a
    plain function or a method of a class of the program's, its arguments known), the call goes to the C++ function
    directly, with no `invoke` at all; the thin `invoke` first. Not heap frames (a new function model) and not larger
    reservations (an address-space limit undoes them, Question 69).
  * **What a method call costs after the inline caches (2026-12-01).** A loop of method calls is 893 ms compiled against
    CPython's 70 after the sites (design.md "The inline caches, in compiled code"). The rest, measured with callgrind: (a)
    `plan_cached` calls `hook_of` at every hit, a lookup of `__getattr__` up the MRO, which the class version covers: keep it
    with the entry, a change to the model first (`refmodel/objects.py` CacheEntry, selftest), then object.hpp; (b) a bound
    method made at every `obj.m(...)`, where CPython's LOAD_ATTR method form pushes the function and self (a GetMethod in L2
    and a call that takes self, the method's descriptor read by the same plan); (c) the instance dict probed for a field the
    class keeps in the object. Each measured before it is kept.
  * ~~**The inline caches, wired into compiled code**~~ (found 2026-11-30; Question 82: B; done 2026-12-01). The model (`refmodel/objects.py`
    Site, CacheEntry), the header (`object.hpp` `plan_cached`, `getattr(obj, name, Site*)`, the checking mode that compares a
    cached plan with the generic one) and design section 3 ("callers keep inline caches") have them; the emitter passes no
    site, so every attribute access plans from the MRO (a loop of method calls 15 times CPython's time after the names were
    interned once, 1,058 ms against 70). A `static rt::Site` at each GetAttr, and the site threaded through `getattr_impl`'s
    special cases to the template; `hook_of` on a hit too. About a day; threads later need the entries atomic (design
    section 15, finding 1).
  * ~~**%T and %N named by tp_name**~~ (found 2026-11-30 with json's notes; swept and done 2026-11-30): json's notes, the
    _csv, _struct and _warnings preludes' messages, and then, from every CPython message with %T or %N read against the
    runtime's text and each against its C site, bytes.fromhex, `{**x}` of what is no mapping, type()'s namespace,
    __annotate__'s result (two places), the two mro() checks, a member's empty cell (PyMember_GetOne; the generic miss stays
    tp_name, as CPython's is), abc's items(), the templatelib prelude's Interpolation conversion and Template arguments, and
    bootstrap_c.py's SimpleNamespace.__replace__. Clinic's and getargs' "argument must be ..., not %s", the generic
    getattr's miss and "is not callable" are tp_name in CPython as well. `test_type_names.py`, 19 rows.

* **CPython's module locks, with the threads milestone (Question 47: C; D-33).** Not before it: CPython's lock text compiled today
  costs 211 to 394 microseconds a lock cycle against 4 to 8 under CPython, more than tripling a first import (RL-1027). Port `Lib/importlib/_bootstrap.py:52-480`
  (`_WeakValueDictionary`, `_List`, `_BlockingOnManager`, `_DeadlockError`, `_has_deadlocked`, `_ModuleLock`,
  `_DummyModuleLock`, `_ModuleLockManager`, `_get_module_lock`, `_lock_unlock_module`) and `_ImportLockContext` into the
  prelude as CPython's text, `_find_and_load`'s lock with them, on the threads milestone's `_thread`; `_setup` binds
  `_thread` and `_weakref` as CPython's does; `__import__` calls `_lock_unlock_module` for a module still initialising, as
  `import.c` does. Measured 2026-11-25 under CPython: 12 Python calls more for each first import of a module (and 6 of
  `_ImportLockContext` with the finder's loop), the lock code at most 4 frames below `_find_and_load` (the finder 10).
  Then `pipeline/tests/test_module_locks.py`'s rows agree, `LOCKS` leaves the A46 test's `OPEN`, the names leave
  `ABSENT_BY_ENTRY`, and D-33 ends (D-17's clause keeps the finder and the code's reading).

* `runtime/src/ops.cpp` is at GCC's limit for a unit's growth by inlining (`--param inline-unit-growth`; about 2,080 calls
  refused at -O2, 2026-11-24), so which of its hot calls are inlined depends on the rest of the header: C-3-12's first build
  lost `ClassObject::lookup` that way, 3% of a method call (DECISIONS, 2026-11-24). When speed becomes a goal: find the
  hot paths it refuses (`-fopt-info-inline-missed`), and split the unit or mark them.

* Speeds seen measuring review A44's fixes (2026-11-24, one machine, compiled against CPython 3.15.2): 3 million turns of
  `isinstance(x, Sized) + isinstance(d, Mapping)` 13.1 s against 3.4 s; of `isinstance(x, Base) + isinstance(x, int)` with
  a plain class 3.2 s against 0.4 s; 30 000 classes made by `ABCMeta(...)` 2.2 s against 0.25 s. Not looked into: a loop's
  own arithmetic, `isinstance`'s call and `_abc`'s look-ups are each a candidate.

* The author's direction (P-3, 2026-11-02): a whole-program pass that glues the modules' globals
  into one application-wide object with fixed slots, once the closed world and the staging
  snapshot are known. It belongs with the C++ leg's L2; the model comes first, as promoted
  globals with a dict made only when exposed (`refmodel/objects.py`). It is to be detailed with
  the author.

* Revisit the staging mechanism (decision S-5, 2026-11-01): the author's idea of using the GCC
  compiler within the program, so that a text the dry run did not see can still be compiled.
  GCC's own licence and libgccjit's (GPL; *to verify*) would need a licence register entry.
* Settle the entries of the licence register, `docs/licences.md`, one by one when each becomes
  worth it (for example, when the component is about to be linked into an artefact).
* The start's modules as CPython has them (the author, 2026-11-21, with D-30: deferred, to be looked at again; RL-604). Before
  its first statement a compiled program's `sys.modules` has 15 modules and CPython's 32: the six its core imports that the
  runtime does not (`_thread`, `_weakref`, `marshal`, `posix`, `time`, `zipimport`), and the twelve `site` imports (`os`, `abc`,
  `stat`, `posixpath`, `genericpath`, `_collections_abc`, `errno` and their C modules, `_sitebuiltins`, `site`); `_contextvars`
  is the runtime's alone. Having them means compiling `os` and the rest into every program and importing them at each start,
  in CPython's order; `site` itself stays out (E-04).
* Honour `PYTHONWARNINGS` everywhere (the author, 2026-11-20: ignored for now, this to be looked at again; RL-483, D-18): the
  runtime fills `sys.warnoptions` from the variable and applies the options at start-up, with a port of the option parser
  (`warnings._setoption` and what it calls, about 60 lines) so that a program without `warnings` (D-27) has them too. Then a
  case, D-18 narrowed, and `pipeline/tests/test_start_up_environment.py` turned round. With it: filters that make one of the
  compiler's warnings of the main program's text an error (C-8-19). CPython's compiler puts a `SyntaxError` in its place, with
  other words for an escape sequence and the place of the token (`_PyErr_EmitSyntaxWarning`, `warn_invalid_escape_sequence`);
  the start stops by name there today (`warn_as_the_compiler`, `runtime/src/call.cpp`).
* ~~Replay a staged text's compiler warnings at each compile~~ (done 2026-12-23, RL-414, C-8-33). Each staged row holds
  what the pinned compiler warned of and the error it raises for each. The program's filters at the call decide which
  are shown and which ends the compile (`docs/staging.md` section 4).
* The other variables of CPython's start-up that D-18's row names as ignored (the author, 2026-11-20; RL-527), each when a
  program needs it: `PYTHONDEVMODE` and `PYTHONWARNDEFAULTENCODING` go with `PYTHONWARNINGS` (they are warning filters and one
  warning more), `PYTHONOPTIMIZE` with D-09's build-profile switch. The record they would join is `StartUp`
  (`runtime/src/core.cpp`), and C-8-16 the case.
* `hashlib.pbkdf2_hmac` (over the mapped HMAC) and `hashlib.scrypt` (libsodium) as an adaptation
  of `hashlib`, closing that part of deviation D-20 (review log D-6, option 2). When a target
  program needs either; then add a case, narrow D-20, and record it in `docs/DECISIONS.md`.

## Open from review F48 (2026-11-26)

Review F48 (`docs/reviews/2026-11-26-claude-fable-48-review.md`, RL-958 to RL-1101) went through Questions 33 to 48 and the
code of 2026-11-24 and 25. Its rows are in the log with their verdicts; nothing is built on a decision it shook until the
author has seen the measurement. In this order:

* ~~**Defects that end a program or lose its data, first.**~~ Fixed 2026-11-26 (the entry of that day; what is left of
  RL-1033 goes with Question 48's recount). RL-1033 (a module name that is no str: SIGSEGV in the import
  system's primitives; sweep every unchecked `as_str(...)->` of `runtime/src` as the class), RL-1070 (handlers given to
  `os.register_at_fork` are never let go of at the exit, so with `from logging import ...` and a filter or handler of the
  program's own, the main module's globals are not finalised and a file left open stays empty), RL-1039 (making a class
  with a deep chain of bases takes time doubling with each level).
* **The decisions to put back to the author**, one question a message, each with its measurement: ~~Question 48's recount~~ (D-34 written 2026-11-27, spec v0.49); ~~Question 38~~ (answered A on 2026-11-26: D-17, spec v0.43; RL-980 and RL-983 are the next question); ~~Question 44 and D-19~~ (Question 51, answered A on 2026-11-26: D-19 back, narrowed to the runtime's own modules, spec
  v0.46; RL-1012 to RL-1014 are defects, below); ~~Question 46 and `del __builtins__`~~ (Question 53, answered A on 2026-11-27: section 4's opening and the two rows,
  spec v0.48; the deletion and two missed bindings refused); Question 39 and D-07 (RL-985 to
  RL-990, RL-1071, RL-1072); Question 37 and D-03 (RL-972 to RL-978); Questions 35 and 41 (RL-966, RL-967, RL-998 to
  RL-1001); ~~Question 45 and E-05~~ (Question 53: worded by the write, v0.48; RL-1017 and RL-1018 are records and a test); Questions 33 and 34 (RL-958 to RL-964); Question 40 (RL-991 to
  RL-997); Question 47 and D-33 (RL-1024 to RL-1031, RL-1065 to RL-1069); ~~what D-17 says of frames CPython enters with no check of the limit~~ (Question 49, answered A on 2026-11-26:
  registered, spec v0.44; RL-980); ~~the entries `decimal` and `datetime` take as Python modules~~ (Question 50, answered B on 2026-11-26: their
  frames are none a program sees, D-20 lists the rest, spec v0.45; RL-983); ~~what D-19 says of code objects and the C modules' functions~~ (Question 71, answered A on
  2026-11-28: D-19 names them, section 8 no longer calls the code invisible, spec v0.65; RL-1014, and RL-1105 fixed with it); ~~how a review's findings are sorted~~ (Question 72, answered B on 2026-11-29: each verdict names its kind, an exotic one is fixed when exact, small and free at run time and goes to the author by class otherwise; the review log's opening, RL-1100); ~~D-03's "CPython already warns" and its lint~~ (Question 73, answered A on 2026-11-29: CPython's reference leaves it to the implementation and its compiler warns for a literal only, the lint partial, spec v0.66; RL-977); ~~RL-1017's sentence in Question 45's entry~~ (done 2026-11-29: the crash it names reproduced). ~~Writes to the builtins module and E-06~~ (Question 74, answered A on 2026-11-29: E-06's first clause dropped, the write seen as CPython sees it, a replaced `__import__` D-35's, spec v0.67; RL-1106).
* ~~**What only a built-in module's state holds, let go of at the exit (RL-987; the class of RL-1070).**~~ Done 2026-11-27
  (`_csv._dialects`, `_struct._cache`, sys's dict cleared last; `modulestate`, 9 rows). D-07 promises that
  which objects are finalised at the exit is CPython's. Measured 2026-11-26: an object with a finaliser given to
  `csv.register_dialect`, a str subclass's object used as a `struct` format (the cache keeps it), and a new object a late
  finaliser stores in sys's dict are finalised under CPython and never compiled. A sweep first, kept as a test: every
  module-level container of the preludes that a program's object can reach through the module's functions, each with a
  finaliser's row; then each let go of where CPython lets go of it (`release_state` in `finalize_at_exit`, as the at-fork
  lists are), and sys's dict cleared at the end as `interpreter_clear` does (`Python/pystate.c:924`). About a day.
* ~~**A str subclass with methods of its own as a name** (RL-1099, with RL-954 and RL-955).~~ Question 52, answered A on
  2026-11-27: an import by such a name stops (E-04, spec v0.47); RL-954 is excluded, and RL-955 is the import text's
  difference from CPython's, with Question 48 (below).
* ~~**`sys`'s and `builtins`' namespaces in CPython's order (RL-1061, RL-492).**~~ Done 2026-12-01 (start-up orders both by
  CPython's tables; `nativeorder` rows `sysbuiltins` and `suggestion`). RL-951 put every native module's names
  in CPython's order (`order_as_cpython`), but `sys` and `builtins` are handed out before it runs: `sys.__dir__()` has
  CPython's 120 names with 113 in other places, `vars(sys)` 70 of them with 65 elsewhere (the other 50 are the
  names-baseline's), and `builtins` differs too (RL-492); the F48 row `a45more` `native_direct` is in `OPEN` for it.
  Order the two by CPython's tables, as the other native modules are, a case first.
* ~~**A prelude's names resolve in the program's builtins (RL-1106, found 2026-11-28).**~~ Done 2026-11-29 with Question
  74 (A): the write is E-06's no more; the runtime's own namespaces find a builtin in the builtins as the program started
  with them (`settle_start_builtins`, `runtime/src/core.cpp`), and `bootstrap.py`'s stand-ins for C run from `bootstrap_c.py`
  over its namespace with them, its import text keeping the live builtins. The sweep is the F48 probe `builtinswrites`
  (152 rows, 79 entry points; 151 agree, `__import__` is D-35's), and C-6-26 the case. Left, D-35's: the runtime's own
  imports made as their C makes them (134 inside the preludes: PyImport_Import, which calls `builtins.__import__`, against
  PyImport_GetModule or PyImport_ImportModuleLevelObject), if a program is ever found that needs it.
* ~~**Promises stronger than CPython's** (the author's rule of 2026-11-28, Question 58)~~: done the same day (Question
  65): section 2's tables, section 9, and every "never", "always", "complete", "exactly" and "guarantee" read; the
  promises of that kind were those Questions 58 to 61 corrected, and `__subclasses__()`' "complete" (spec v0.60).
* ~~**Where exact is the cheaper direction (RL-973).**~~ Done 2026-12-01 (C-6-29, test_given_back's 153-row sweep). D-03 lets a library give back an equal new object where CPython
  gives back the one it was given; there the compiled program does extra work: `BytesIO` holds a `bytearray` of its
  initial bytes and `getvalue` copies three times where CPython copies none, 15 int operations copy an int beyond the
  immediates, a class's `__name__` is a new str at each read. Give the object back as CPython does, a sweep of the class
  first (review/q37/p4, p1 row int, p2 row names).
* ~~**Section 4's compile-time refusals**~~ (RL-1102, 2026-11-28): done 2026-11-30 as Question 79 answered it (B, spec v0.72):
  a build that only builds says each excluded construct it sees in the program's text with its id, file and line, and the
  program stops by name where it runs one; E-06 alone is refused (pipeline/exclusions.py; test_exclusion_report). The eval
  legs: done 2026-11-30, under `--modules program` they make the build's dry run at the program's first exec, eval or
  compile (`pipeline/tests/test_staged_compile.py`); C-8-24 stays out of their baselines for a function's code object, as
  C-3-46 does. ~~The five uses section 4 named that run as CPython runs them~~: done 2026-11-30 as Question 80 answered it
  (A, spec v0.73): the rows narrowed to what stops (`inspect.getsource` out, C-7-101; `threading`'s `_all_threads` pair;
  `dis` where it reads bytecode; `codeop`'s three, whose stop now ends "E-08)"; `timeit` and `pydoc` whole; `tracemalloc`'s
  import a ModuleNotFoundError, D-20), and the build says `dis`'s nine, `codeop`'s three and `tracemalloc`'s import.
  ~~`inspect`'s source functions over `decimal` and `datetime`~~ (the Python versions' files, where CPython with its C
  modules raises): listed in D-20 2026-11-30 with their class (`type()`, inspect's predicates, `decimal.__file__`) as
  Question 81 answered it (A, spec v0.74; test_pure_python_accelerators holds it to CPython with the C modules blocked).
* **The other defects**, each with a sweep of its class kept as a test (RL-1037, RL-1044, RL-1054, RL-1060, RL-1075, RL-965,
  RL-992, RL-1048, RL-1050, RL-1052, RL-1012, RL-1025, RL-1043, RL-1065 to RL-1068, RL-1094, RL-1058 and RL-1063 done 2026-11-27,
  RL-1013 with RL-1102 part 1 (Question 54, answered A on 2026-11-28: writes to `sys.modules` \[P1\], a second module
  object of a built-in module stops, E-04, spec v0.50), RL-1102's `sys.meta_path` (Question 55, answered A: an import that
  would search a changed list stops) and `sys.path` (Question 56, answered B: writes \[P1\], the live list searched,
  spec v0.51) and a program's own staged `eval` (Question 57, answered B: E-01 narrowed to a text the dry run did not
  stage, spec v0.52; its stops' words fixed), RL-1040 and
  RL-1049 to the author; RL-1053, RL-1057, RL-1059 and RL-1062 with the steps before): ~~RL-1037 (`fromhex` on a subclass)~~, RL-1043 (a class
  with no MRO as a base), RL-1044 (`__firstlineno__` after `__module__` is assigned), RL-1052 (`dir(x)` and a name's
  `__lt__`), RL-1053 (`__qualname__` inside a generator expression), RL-1054 (`repr` of a class without a module),
  RL-1057 (the import system's warnings and their stack level), RL-1058 and RL-1063 (lines of the frames table),
  RL-1059 (two functions of the prelude are 3.14's text), RL-1060 (an argument error names the code object's qualname),
  RL-1075 (`maxsplit` converted before an unknown keyword is refused), RL-1012 (a traceback entry's own hold), RL-1013,
  RL-1025, RL-1040, RL-1048 to RL-1050, RL-1062, RL-1065 to RL-1068, RL-1094, RL-965, RL-992.
* ~~**Tests that do not hold what they say**~~ (RL-1010, RL-1018, RL-1026, RL-1042, RL-1051, RL-1055, RL-1067 and RL-1077
  done 2026-11-27, the A46 sweep first, with RL-1032; RL-1076 goes with the records, RL-1078 to the author). Every runner of
  the review tests now fails a row that prints nothing under CPython (RL-1077's class).
* **Cost** (RL-1082 to RL-1087; RL-1083 and RL-1086 done 2026-11-27: a call 31% fewer instructions, an instance 23%, the
  start 6%; ~~RL-1082, RL-1085~~ done 2026-11-29: a missed attribute read and `import sys` ask for absence without an
  error, 21 microseconds to 0.7; ~~RL-1084~~ the same day: the names table searched in the scope's own run, a class store
  37% fewer instructions, the start 3.4%; RL-1087 in part, the same day: Str::index without a u32string and one copy of
  an interned name, the start 98.4M to 82.2M instructions in all): an `N()` that still hashes at each call (a per-site
  cache) and the static initialisation (13.2M of the start) are left (RL-1087). 2026-12-01: the class lookup at every object made
  (`BELLA_CLASS`) and the intern table sized once: the start 82.4M to 77.1M; left the names every compiled module interns at
  static initialisation, run or not, and `N()` at the 48 places given a `const char*`.
* **The queue, in order** (RL-1097, RL-1098; written 2026-11-29, the author's to reorder). What closes phase 1 first,
  then the answered steps that change the call, together, then the rest:
  1. ~~*1c's gate*~~ (Question 32; its entry under Gate 0): reached 2026-11-29 (`e77c152`).
  2. ~~*The view of octets*~~ (Questions 40 and 62, \[P1\]: "it needs to be solid early on"): done 2026-11-30 (its entry
     under the memoryview below; C-6-27, C-6-28, C-7-100).
  3. ~~*Section 4's compile-time refusals and the eval legs*~~ (RL-1102): done 2026-11-30 (Question 79, B; the eval legs
     `8f58a76`); the five rows section 4 named that run narrowed 2026-11-30 (Question 80, A).
  4. ~~*The stack's cost items*~~ (Question 70, under Later): frame slots reused by liveness, `_json`'s walk in C++ and a
     thin `invoke`, all three done 2026-11-30, before 5 as RL-1098 asked; the %T and %N sweep after them, done the same day.
  5. ~~*A call hands its temporaries over* (Question 30), then *a starred tuple as itself* (Question 29)~~: done 2026-12-01
     (C-9-15, C-3-92); the cross-check, one for both, follows (codex). Question 38's depth counter was answered without a
     step (D-17).
  6. ~~*The inline caches, wired into compiled code*~~ (Question 82: B): done 2026-12-01 (`BELLA_SITE()`; methods -12%).
  7. ~~*The folding*~~ (Question 37, with RL-972's NaN: done 2026-12-01), ~~RL-973~~ (done 2026-12-01), and ~~*the runtime's own
     sizes*~~ (Questions 35 and 67; done 2026-12-01).
  8. *The other defects* and the *sweeps owed* (above), ~~RL-1061's namespaces in CPython's order~~ (done 2026-12-01), and the
     *cost* rows.
  9. ~~*Segmented stacks*~~, before the threads milestone (Question 70): done 2026-12-01 (C-8-27; design.md "Segmented
     stacks"); D-17's and section 8's words drafted for the author.
  10. ~~*The Gate 0 report*~~ (task 6 above): done 2026-12-01 (`docs/gate0-report.md`), before item 9 (the author's direction,
     DECISIONS).
  11. *Phase 1's final round* (the author, 2026-12-01): the open items listed and decided 2026-12-01
     (`docs/phase1-final-round.md`, DECISIONS). To do, in this order: ~~A2 C-7-04's stop words~~ (done 2026-12-01: a function of
     the lock's `unsupported_functions` stops at its entry compiled with the eval legs' words), ~~A6 eval1's C-8-20 limit~~ (done:
     a case's `# timeout:` header, C-8-20 300 s), ~~B5 the five wrong exceptions~~ (done: C-3-95; RL-498 to RL-500 fixed,
     RL-506 and RL-509 found agreeing), B8 `__classdictcell__` and `__suppress_context__` (RL-254 found fixed by a6309a4;
     RL-489 dropped and noted, the author, 2026-12-02), ~~C11 the stack guard of the
     other recursions~~ (done: `isinstance` and `issubclass` over nested tuples, C-3-95; the report of a long chain of causes
     already agreed, 100 000 links), ~~A1 the containers' `repr` in C++ and a lower stack default~~ (done: 5cc8f48, C-3-96; 32 MiB, the author's A, spec v0.77), ~~E2 the plain missing names~~ (done 2026-12-02: C-3-97; 33 names, with `struct.error`'s `__weakref__` and tp_name; the missing list 195 -> 162; `inspect.signature` of a built-in type now reaches E-01's parser stop or CPython's ValueError), ~~A3 the exit's two sweeps~~ (done 2026-12-02: `test_exit_sweep.py`, 90 rows; the step rows all agree; one class found, RL-1123, 36 rows, registered as D-36: the author's B, 2026-12-03), ~~B2's words
     under E-02~~ (approved 2026-12-03, spec v0.78), ~~C15 the upstream report~~ (nothing to file: fixed upstream after 3.15.2; D-32 ends with the pin's move to 3.15.3), ~~D1 and D2 the documents~~ (done 2026-12-02: D2, each PassSpec names its evidence, `test_pass_evidence.py`; D1, design sections 3 to 10 rewritten as built, drafted and checked claim by claim by a second reader, 26 corrections; 978 lines to 679); ~~then an external
     review of phase 1~~ (done 2026-12-03: review R51, RL-1124 to RL-1149, its fixes and the author's decisions in b25ecf7 and
     dbb4af4, its words in spec v0.79; phase 1 closed with it); then phase 2, which takes the items marked P2 there.
* ~~**The walks CPython does in C, cheaper on the stack** (the author, 2026-12-01, option C; DECISIONS): the containers' `repr`
  (list, tuple, dict, set, frozenset, frozendict, the dict views) in C++ as CPython's C writes them, as `json`'s walk was, and
  the call path a level takes slimmed (`repr_unchecked` 528 bytes, `invoke_other` 432); then the main stack's default (64
  MiB) can come lower. On 8 MiB a list's `repr` reaches 2,301 levels (CPython 74,530), a deque's 1,221 (11,584), `==` of
  lists 12,467 (47,397). For the final round's list.~~ (the `repr` done 2026-12-01, A1: `runtime/src/repr.cpp`, C-3-96; on
  8 MiB a list's `repr` reaches 42,651 levels, a dict's 30,106, a tuple's 46,528, a frozenset's 17,649; a list nested 20 000
  deep 0.43 s, CPython 0.17. The deque's `repr` and `==` are as they were. The default is 32 MiB since 2026-12-02: there
  everything but the deque's `repr` reaches CPython's depths on 8 MiB.)
* **Found by D1's check of the design document against the code (2026-12-02), for the author or phase 2.** (a) to (c) done
  2026-12-03 (the author's approval, spec v0.78; `manifest.toml`'s `hmac` line with them). ~~(a) Spec rows the
  runtime runs: sections 3 and 5 mark `type(name, bases, ns)` at runtime, class bodies that depend on runtime values and
  stateful multiple inheritance \[P2+\] ("compiles to an error"), and the runtime runs all three (C-3-40 and 26 more cases
  call `type()` with three arguments; `data_tricky_toml`'s `tomlkit` has classes over `int`, `float` and `datetime`): words
  drafted for the author. (b) Spec section 7 names libraries never used: `json` "mapped onto yyjson" (it is a port of
  `_json.c`, `runtime/src/json.cpp`), the digests "onto BearSSL or libsodium" (written in-house, L-04); `manifest.toml`'s
  `hmac` line repeats the second: words drafted for the author. (c) D-24 does not list when a lean build collects cycles
  (only at `gc.collect()`, the runtime's looks and the exit), which the decision of 2026-11-14 said it would: a clause for
  the author.~~ (d) `docs/l2.md` decision 6, a per-site cache for global reads as CPython's `LOAD_GLOBAL_MODULE`, was never
  built: `rt::load_global` probes the module's dict and then the builtins at each read; with phase 2's glue pass (C3). (e)
  `bella.toml`'s `[runtime]` and `[staging]` tables are read by nothing (the build reads `main_stack_mib`, `[closure]
  include`, `[dynamic]` and `[reference]`'s pins); F7, the author's C of 2026-12-06: both removed).
* **From review R51, for phase 2** (the author's decisions of 2026-12-03; review log RL-1137, RL-1147):
  (a) `_decimal` ported over libmpdec (BSD-2-Clause, in the pinned tree; `_decimal.c`'s 8 000 lines of CPython API onto the
  runtime), early in phase 2; until then decimal is `_pydecimal`'s, with its 4300-digit limit and the differences RL-1137
  lists. (b) The stops on \[P1\] features the reviewers met (RL-1147's list, `docs/reviews/2026-12-03-sonnet-swarm-51-review.md`):
  binascii's uu, qp, crc_hqx, ascii85 and base85 (base64's a85 and b85), `bytearray.__alloc__`, hashlib's `string=`,
  `uuid1()` without a node and `getnode()`, a codec error handler or codec the program registered used by a built-in codec,
  a str or a bytes object past 2**32 bytes, a namedtuple whose fields the dry run did not see,
  `generator.gi_code`, `object.__setattr__`/`__delattr__` on a function, a module or a built-in object, zero-argument `super`
  through an alias, `super()` after `del self`, `__bases__` assigned other bases (a generic `NamedTuple`), subclassing
  `super`, a `ModuleType` subclass's instances, `inspect.signature` of a class with no `__init__` or `__new__`, a `__dict__`
  getset applied to a built-in object, `locals()` in a comprehension of a function, an annotation with a comprehension read
  as FORWARDREF or STRING, a str subclass as a keyword's name, a class namespace with a key that is not a str, `isinstance`
  against a runtime-checkable Protocol of an object whose class has `__getattr__`, the report of an exception when stderr
  cannot be written, a metaclass with `__del__`.
* **A str keeps an ASCII text twice** (found with A1, 2026-12-01): `Str::index()` copies `text` into `units` for every str
  made, so each str costs a scan and a copy of its text beyond CPython's; the deep `repr` rows of C-3-96 take 2.5 to 4 times
  CPython's time for it (a dict nested 20 000 deep, 0.96 s against 0.23). A width-1 str could read `text` itself. For phase
  2's costs. Done 2026-12-05 (D3 of the work list; DECISIONS): an ASCII str is its own units, scanned 32 bytes
  at a time; the nesting 20 000 deep at CPython's time.
* **The records** (the rows whose status is "Open (the records)"): corrected with the step that touches each.
* **Sweeps owed** (RL-1076): the classes of A43's to A45's findings have no generated sweep kept but RL-924's
  (`keywordsweep`) and RL-947's (`strkeysweep`), both the F48 reviewer's. Owed: ~~RL-931 and RL-943 (a str subclass's
  object where CPython reads an exact str)~~ (done 2026-12-01: `test_str_subclass_sweep.py`, 100 rows; it found RL-1122), ~~RL-939 and RL-941 (what a class holds)~~
  (done 2026-12-01: `test_class_holds_sweep.py`, 25 rows, 19 agree and 6 stop by name; nothing new found), ~~RL-926 (a program's
  value on a namespace the runtime keeps) and RL-934 (an exception inside one step of the exit)~~ (done 2026-12-02, the final round's
  A3: `test_exit_sweep.py`, 90 rows; RL-934's class agrees in every step; RL-926's found RL-1123, the order of a run-time-imported
  module's values against the main module's, registered as D-36 on 2026-12-03, to be looked at again with phase 2's glue
  pass for module globals).
* The review worktree (`../bella-r48`) keeps the reviewers' probes until the fixes' tests have taken their rows; then its
  probes are read through as the log's last section says, and it goes.

## Open from reviews S22 and A22 (2026-11-19)

The review log has each with its reproduction (`docs/reviews/review-log.md`, RL-454 to RL-522). Left after the round's commit:

* **For the author:** nothing open (2026-11-20). Decided that day: `PYTHONWARNINGS` ignored for now (RL-483); of the other start-up
  variables three honoured and the rest named as ignored (RL-527, C-8-16); `PYTHONIOENCODING` honoured, D-15 narrowed (RL-526,
  C-8-17); no colour in the runtime's report (RL-528, D-28); the state of a built-in type written in Python has no name (RL-507,
  C-3-76, C-3-77); a finaliser at exit when `sys` still reaches its module's globals: exact, with the collector (RL-514, listed
  there); the main program's decimal literals are checked against the limit of digits at its start (RL-555, C-8-18).
* **C-9-13 split by D-07 as sharpened: done 2026-11-24 (the author, Question 39: B; spec v0.35; DECISIONS).** The case
  prints, per row, the sorted tags of what its finalisers wrote (which objects are finalised; `warnings` and
  `gc_callbacks` none), recorded again from CPython; with BELLA_CASE_STEPS set it prints all they wrote in order, which
  `pipeline/tests/test_exit_steps.py` compares under CPython and compiled (the runtime's choice: CPython's order).
* ~~**A class's call that enters a Python `__init__` takes two entries of the recursion limit (Question 38, 2026-11-24: B).**~~
  Dropped 2026-11-26: put again after review F48 (RL-979), the author answered A: one entry everywhere, D-17 names where
  CPython takes a second (spec v0.43; `pipeline/tests/test_recursion_counts.py` holds fifteen class calls that agree and
  three that are registered).
* **A comprehension's helper is a variable of the enclosing frame until the frame ends (left of RL-882; low).** CPython's
  function object for a comprehension is a temporary: made, called, let go of (a generator keeps its own). The helper the
  frontend defines stays bound under its generated name, with the cells it closes over, so what a frame lets go of at
  its end can come in another order. A helper in a `while` test is called at each turn, so it cannot simply be moved on
  use; making the helper where the expression is evaluated needs a function expression in L1.
* **Left of RL-624 (2026-11-21; its wording was decided with Question 28 on 2026-11-22, spec v0.28):** the other places the
  runtime recurses on a program's data, to be swept with the same guard: `isinstance` and `issubclass` over nested tuples of
  classes, the runtime's report of a long chain of causes; `copy.deepcopy` and `json` are Python's own depth. And a speed
  seen with C-8-21: `repr` of a list nested 50 000 deep takes 73 s compiled, 1 s under CPython.
* ~~**A starred tuple reaches the callee as itself**~~ (the author, Question 29, 2026-11-24: A; RL-626; DECISIONS): done
  2026-12-01 (C-3-92; design.md "A starred call's tuple and dict"), with Question 30's starred forms. Was: Case
  first, CPython passing, from the 30 rows of the measurement (an exception class of the program's, `StopIteration`,
  `super().__init__(*args)`, `e.__init__(*t)`, its reduce, `itemgetter`'s reduce, `partial(MyError)(*t)`, the untyped
  cache's `__hash__` calls with two items, one and a bound, and the controls that are False in CPython too: `Exception`,
  `KeyError`, `OSError`, `BaseException.__new__`, two stars, a list, a tuple subclass, a function written in Python, typed
  or keyword caches). Then `call_ex` (`runtime/src/call.cpp`) passes the tuple's own items, not a copy, and notes the tuple
  for the call (saved and restored around it); the keepers take the tuple when the arguments are exactly its items with no
  keywords: `BaseException_new`'s `args` (also through `__init__`), `lru_cache`'s key, `itemgetter`, and `partial` with no
  stored arguments passing it on. A built-in exception class makes a new tuple when its `__new__` and `__init__` are
  BaseException's (CPython's `_PyExc_InitTypes` gives those `BaseException_vectorcall`), read from the runtime's class
  dicts, no table. A call without a star unchanged; the starred call's cost measured (it loses a copy).
* **D-03 widened (the author, Question 37, 2026-11-24: B; spec v0.33; DECISIONS).** Identity between equal immutable
  values in either direction, identity only; RL-699 to RL-701, RL-704, RL-719 and RL-720 covered. Left: bella-lint's rule, partial
  (`is`/`is not` with a literal operand other than None, True, False and Ellipsis, as CPython warns, or one declared
  int, float, complex, str, bytes, tuple or frozenset; not operands declared object, a type parameter, a union or a
  protocol, nor `operator.is_` or `assertIs`: Question 73, 2026-11-29, RL-977).
* ~~**Tuples of constants folded as CPython's compiler folds them**~~ (the author, Question 37, 2026-11-24: B; RL-623): done
  2026-12-01 (`fold-constants`, the pinned compiler asked of each expression of constants; one object for a module's
  equal constants; C-3-93; RL-972's NaN agrees). Was: Case
  first, CPython passing, of identity and of the counts of objects made (`def pair(): return (11, 22)`, `pair() is
  pair()`; a nested tuple; `-1` and a folded operation inside one; `x in [1, 2]` and `for x in [1, 2]` as a tuple
  constant, `x in {1, 2}` as a frozenset; a folded NaN, `1e300 * 1e300 - 1e300 * 1e300`, whose `is`, `count`, `in`, `index`,
  `remove`, dict and set lookups and list and tuple equality all take its identity: CPython prints `True 1 True 1` for
  `f() is f(), [f()].count(f()), f() in [f()], len({f(), f()})`, compiled today `False 0 False 2`, RL-972; the limits). Then a pass mirroring CPython 3.15.2's `Python/flowgraph.c`:
  `fold_tuple_of_constants` (1529), `optimize_lists_and_sets` (1697), `fold_const_binop` and `fold_const_unaryop` (1946,
  2035) with their limits (`MAX_INT_SIZE` 128 bits, `MAX_COLLECTION_SIZE` 256, `MAX_STR_SIZE` 4096, `MAX_TOTAL_ITEMS`
  1024, and `_PY_STACK_USE_GUIDELINE`, 30, above which `fold_constant_seq_into_load_const` still makes a literal tuple one
  constant: a 35-item one is one, RL-978), the folded value a module constant (`K_n`, `init_constants()`) keyed as CPython's
  `_PyCode_ConstantKey` keys it, by type and value, so equal constants of other types (1, 1.0, True; 0.0 and -0.0) stay
  apart (RL-978), with its `PassSpec`. What folding gets wrong is
  identity only and stays under D-03, but for a NaN, where identity decides containment and the equality of containers,
  so a NaN the pass does not fold as CPython's compiler does is a defect by D-03's own rule (RL-972); an evaluation saves
  the tuple's allocation (measured).
* **`TextIOWrapper.tell` after a seek: D-32 (the author, Question 31, 2026-11-24: A; RL-756; DECISIONS).** The cap
  stays (RL-347) and is registered; nothing to implement. To be reported upstream: see Housekeeping.
* **Open from review A34:** the argument counts of every method of every type were swept on 2026-11-22
  (`pipeline/tests/test_argument_counts.py`); what it leaves is `__sizeof__` (163 of its 182 stops: no type answers it yet).
  (RL-776, `Struct.__init__` with no format, was done on 2026-11-22 with the Struct step, C-7-92.)
* ~~**Open from review A32, with the buffer step (RL-702):**~~ Done 2026-11-23 with RL-583 (below; the log's rows; review F48, RL-1101). It read: a prelude copies a bytearray's bytes when it converts the argument;
  the C holds a view from the argument's parsing on and reads it at its use, so a later argument's `__index__` that overwrites
  a byte changes what CPython compresses, hashes, unpacks or writes (`zlib`, `binascii`, `struct.unpack_from`, `blake2b`'s
  key, `os.pwrite`: 18 rows). Exact: an export held from the conversion on (a resize is then refused, as the view makes it)
  and the read where the C reads. With RL-583 and the memoryview model.
* **`ast.AST.__init__` after a failed store of a field whose name has a `__hash__` written in Python stops by name (RL-852).**
  CPython calls the hash with the store's error still set, and its body ends with a SystemError at the first C function it
  calls. Exact only with a way to run a function of the program's "with an exception set"; nothing else needs one so far.
* **The minimal memoryview: done 2026-11-22 (C-6-25, spec v0.29; DECISIONS).** A consumer holds a buffer of a view while
  it runs: RL-702 and RL-583, done 2026-11-23 for the preludes' functions with a later converted argument. Of the nine
  \[P1\] cases outside the compiled baseline six are left, all waiting for the collector.
* ~~**All of a one-dimensional view of octets**~~ **done 2026-11-30** (C-6-27: `hex`, `count`, `index`, `toreadonly`, `cast`
  and slice assignment; C-6-28: the buffer protocol of the three types, `_from_flags`, the Buffer ABC and
  `io.BytesIO.getbuffer()` with its hold; C-7-100: the views a buffered stream hands its raw stream; the writers into a
  buffer in `pipeline/tests/test_memoryview.py`'s `written_into`, which is the sweep; the model has a view exporting itself
  and BytesIO's buffer object). Three things stop by name, each exotic: comparing views whose formats differ in a program
  without `struct` (CPython imports it to compare them; Question 78, A: the spec says so, v0.71, and a project lists
  `struct` in `bella.toml`'s `[closure] include` to have it, which the same answer added), `_io._BytesIOBuffer`'s
  `__buffer__` asked for `PyBUF_READ` or `PyBUF_WRITE` alone (CPython returns with an error set), and a raw `readinto()`
  that keeps the view a `read()` or `read1()` handed it (CPython's is of the memory of the bytes it returns; here a
  bytearray is copied out). `__sizeof__` stays with Question 35's step. The step's text:
  **All of a one-dimensional view of octets (the author, Question 40, 2026-11-24: B, "it needs to be solid early on";
  spec v0.36; widened by Question 62, 2026-11-28: A, spec v0.57; DECISIONS).** Case first, CPython passing: `hex` (with a
  separator and bytes per separator), `count`, `index`, `toreadonly`, `cast` to a one-byte format (`B`, `b`, `c`; RL-994),
  `__buffer__` and `__release_buffer__` of the view and of `bytes` and `bytearray`, and `collections.abc.Buffer` for the
  three (RL-997), item and slice assignment through a view of a `bytearray` (lengths that differ are a ValueError, a
  read-only view a TypeError), `io.BytesIO.getbuffer()` with its export (a `BytesIO` with a view out refuses to resize,
  BufferError; `hashlib.file_digest` of a `BytesIO` then runs; RL-995), a view as a buffer written into (`readinto` of
  FileIO, BytesIO and the buffered classes, `struct.pack_into`, `os.readv`, `os.preadv`, and the rest CPython writes into:
  sweep the preludes for `w*` arguments; sockets' `recv_into` are \[P2+\], RL-996), each holding the export while it
  writes (RL-702's hold, the model first if the hold changes), and a buffered stream handing a program's own raw
  `readinto` a memoryview over its buffer and its raw `write` a read-only one (RL-991; `bufferedio.c:1628-1642`,
  `1976-1996`), not released after the call: CPython only drops its reference, so a kept view stays usable with `obj`
  None and aliases the stream's buffer (RL-993; the prelude hands a bytearray and a bytes today). `__sizeof__` with
  Question 35's step. The stops' rows (`tools/missing_names.py --update`, and the tests that hold a stop by name); the F48
  rows `viewsmore` `BufferedRandom.write` (in `OPEN`) come out of `OPEN` with it.
* **What a frame object does not have yet (left by RL-222, 2026-11-23).** A frame object is shared by a frame's traceback entries
  and takes the frame's values when it is over, but: (a) `traceback.walk_stack` (and the signal handler's frame) make a new
  frame object at each asking, not the frame's own, so holding one keeps nothing (CPython's would keep the values past the
  frame's end, and `f is f` across two walks holds there); (b) the frame object holds no function (`f_funcobj`): a function
  deleted while a frame of it is kept dies earlier than in CPython (seen only by a weak reference to the function); (c)
  `tb_frame` and `f_back` as attributes stop by name (E-02), the adaptations reaching the frame through the runtime.
* **`vars()` of a built-in type lists only the names the runtime has (found 2026-11-22 with the memoryview; tried 2026-11-23).**
  `vars(dict)` has no `__sizeof__` where `dir(dict)` and CPython's `vars(dict)` have it; the same for every type with a name in
  `conformance/names-baseline.txt`. Tried and reverted: a stop for the dict as a whole and for a read or membership test of a
  lacking name. A membership test cannot stop: `collections.abc._check_methods` asks `name in B.__dict__` along each MRO, and
  the targets reach it at import for `coroutine.__await__` (all six stopped); nor can it answer True without a value for the
  name, which `_check_methods` reads next (`is None`). The way that fits: each lacking name present in the type's dict as a
  stub that stops by name when it is used (called, its attributes read), presented as the names table's kind, so membership,
  identity and `is None` answer as CPython's do; but a stub changes what the runtime's own lookups find (`__buffer__` on
  bytes, `__length_hint__`, `__reduce_ex__`), so every `type_lookup` of a name the table may lack needs checking first, and
  `tools/missing_names.py` must tell a stub from a name. A listing alone (len, iteration) could stop today without that.
* ~~**The runtime's own sizes (the author, Question 35, 2026-11-24: A; narrowed by Question 67, 2026-11-28: A; DECISIONS).**~~
  Done 2026-12-01 (C-3-94; runtime/src/sizes.cpp; design.md "The runtime's own sizes"). The rest of this entry is its brief:
  No deviation: section 2 declares `sys.getsizeof` values and the `__sizeof__` they are made from unobservable (Question 41: A,
  spec v0.37); a type's `__basicsize__` and `__itemsize__` are CPython's numbers since v0.62 (done: C-3-90, the names table's
  `sizes:` rows and type_new's rule for a class, which `object.__getstate__`'s test uses, RL-592). Case first (CPython passes
  it), with no relation between sizes as a promise (CPython keeps the two the entry named only for chosen pairs, RL-1000):
  a program's `__sizeof__` returning n gives `getsizeof` at least n, a negative one is a ValueError, `__sizeof__ = None` a
  TypeError. Then `object.__sizeof__` (the object's struct, header included), a `__sizeof__` per kind whose storage varies
  (list and bytearray by capacity, dict and set by table, str, bytes, int by digits, tuple, the preludes' types with buffers,
  `struct.Struct`, whose prelude gives CPython's figure today, RL-968), `sys.getsizeof` adding what lies before the object
  (`runtime/src/call.cpp`: the flat 64 goes, the `+16` checked against the runtime's own header). `tools/missing_names.py
  --update` then, and the stop rows of the argument counts sweep (163 of its 182 stops). `bella-lint`'s rule for a size a
  program reads is section 2's row and its consequence sentence: the lint item names `sys.getsizeof` and `__sizeof__` beside
  D-03's and D-31's rules (RL-966, RL-1001).
* **Question 43 (the author, 2026-11-25: B): the import system's frames as CPython's frames.** Done 2026-11-25 (C-8-22;
  C-9-14 joins the compiled baseline; `tools/bootstrap_frames.py`, checked by `make verify`; DECISIONS). Review A46's fixes
  the same day (RL-949, RL-951, RL-952, RL-948 in part) changed the comments of the runtime and the model that named D-19.
* **Question 47 (the author, 2026-11-25: C): the import system's module locks registered until the threads milestone.**
  Done 2026-11-25: D-17's import clause narrowed to what CPython's import system enters and leaves before a module's body
  runs (its path finder, its module locks, its reading of the code), D-33 for what one thread sees of the locks (spec
  v0.42; RL-950), and the fourteen names of the lock machinery stop with D-33's words (`ABSENT_BY_ENTRY`, call.cpp);
  `pipeline/tests/test_module_locks.py` holds it. CPython's locks themselves go with the threads milestone (Later).
* ~~**Question 48: the code objects of the functions the closed world rewrote (RL-948's remainder).**~~ Answered A on
  2026-11-26 and written on 2026-11-27 as D-34 (spec v0.49), after review F48's recount and the text step: thirty functions
  that stop, six of the closed world's own, 32 code objects with the runtime's locals.
* ~~**The import system's text against CPython's (RL-955 and Question 48's D-34).**~~ Done 2026-11-27: 22 functions are
  CPython's text again, 39 of 149 differ and are listed with their reasons (`pipeline/tests/test_import_text.py`), the
  sweep of code objects is repaired, `__globals__` of the two modules stops, and D-34 is written (spec v0.49). The lines of
  the frames table that were off are CPython's (RL-1058, RL-1063, 2026-11-27: each rewritten line states its line, and the tool
  fails on one that does not). Left: the four source loaders, which live in the first
  prelude and belong to the second module.
* **`marshal` and `zipimport`, \[P2+\] (the author, Question 61, 2026-11-28: A; \[P1\] ports by Questions 33 and 34 of
  2026-11-24).** Nothing phase 1 compiles, no package of the venv and no target uses them (RL-1095); they wait for a program
  that needs them, and an import of either stops by name as any module the build does not compile does. The plan, kept:
  * `marshal`: a port of `Python/marshal.c` for every type but code objects, which stop by name (E-02); `loads` and `load`
    exact, `dumps` and `dump` exact at version 2 and below, and at version 3 and above (the default, 6) an object's
    reference flag set by the runtime's own count where CPython's `w_ref` reads CPython's, so the bytes may differ, length
    included, and a set `loads` returns may iterate in another order (D-31 as corrected on 2026-11-28, Question 60: B). A
    case first (a global, a temporary, a local, a literal inside a list, an object held twice; a row a process, the bytes
    printed), then the port; D-31's lint rule in `bella-lint`. Under D-31 the flag bytes follow the compiled program's
    counts, so `marshal.dumps(x)[0] >= 0x80` reads whether x has a second reference, the fact E-05 excludes as
    `sys.getrefcount`: the port says so, or sets the flag by a rule over the value (RL-960). `marshal.dumps((1, 'a'))` measured on 3.15.2 is
    `2902e901000000da0161`, the tuple unflagged (3.15 borrows a constant's reference), and the version is 6.
  * `zipimport`, after `marshal` (it imports `marshal` at its top): CPython's `Lib/zipimport.py` compiled with the program,
    as the import system's own modules are (tracebacks name `<frozen zipimport>`). The reading half runs as CPython's code
    (`zipimporter`, `get_data`, `is_package`, `get_source`, `invalidate_caches`, `ZipImportError`, and `get_filename` and
    `find_spec` of a source member); what makes code stops by name: `get_code` and `exec_module` of any member (E-01 for a
    source, E-02 for a `.pyc`), and `get_filename` and `find_spec` of a module whose code is a `.pyc` member, which they
    unmarshal (RL-961). There is no `load_module` in 3.15 (RL-962). `exec_module`, inherited from the prelude's
    `_LoaderBasics`, must stop rather than raise AttributeError, and `zipimporter.__init__` reaches `_path_stat` (a refusal
    today, E-04) and `_read_directory` reaches `_verbose_message` (absent): both are the port's (RL-963).
    `get_resource_reader` imports `importlib.readers` and `zipfile` (\[P2+\]), so it stops; a zstd member gives the
    ZipImportError CPython gives without `_zstd` (D-20) (RL-964). An archive on `sys.path` stays E-04. A case first: the
    rows measured on the day (`get_data`, `is_package`, `get_source`, `find_spec`'s name and loader) and a stop row for
    `get_code`, the archive written by the case's own bytes, since `zipfile` is \[P2+\].
  * The sweep of 2026-11-22 found them the manifest's two modules that cannot be imported; `tools/missing_names.py` lists
    them in `NOT_IMPORTED`. They stay in the manifest's `core`, which CPython's import system names.
* **Where a `match` statement's temporaries are let go of (measured 2026-11-22 with C-3-80; low).** The order of the stores is
  CPython's now (`pipeline/l1/captures.py`). What a pattern holds beside the captures is still let go of after the stores, newest
  first (RL-185), and CPython does it elsewhere in 8 of 14 shapes run on both sides (`pipeline/tests/match_temporaries_probe.txt`,
  one row a process: `rows` lists them; to become a test with the step). Two mechanisms. (1) The POP_TOPs a mapping or class pattern ends with are exchanged with
  the stores like the stores themselves, so the tuple of a mapping's keys dies between them: `[a, {k.x: b}]` gives `b`, the
  keys, `a` (compiled: `b`, `a`, the keys), and `{k.x: a, **b}` the keys first. (2) The last case matches the subject itself,
  not a copy: a subject that only the stack holds (`match Seq([1, 2]):`) dies where the pattern consumes it, at
  UNPACK_SEQUENCE, MATCH_CLASS's result or the mapping's last POP_TOP, which is before the stores (`subject a b`; compiled
  `a b subject`); with a case after it, or a guard, both sides agree. To do: `capture_plan` already has every POP_TOP with its
  place; name what each one pops (the keys, a copy of the subject, an item) and let the lowering clear that temporary where
  `store_order` puts the POP_TOP, and delete the subject where the last case's pattern consumes it.
* ~~**Open from review A31** (2026-11-21, night): importlib's frames in a traceback (RL-668).~~ Done 2026-11-25 (Question 43: B,
  C-8-22). `importlib.import_module` of a module
  that raises shows `_gcd_import`, `_find_and_load`, `_find_and_load_unlocked`, `_load_unlocked`, `exec_module` and
  `_call_with_frames_removed` under CPython, where they are Python frames and are removed only for the import statement and
  `__import__` (`remove_importlib_frames`); the runtime's `bootstrap.py` is a prelude, whose frames are never shown. A step of
  its own, with the recursion limit's count of those frames (RL-639): the bootstrap's functions as shown frames, and the
  removal for the import statement the runtime's to do. And the class RL-698 beyond the reviewer's sweep: each prelude
  function that takes a str, bytes, int, tuple, list or dict, gone through against its C for a read of the object by a method.
* ~~**A call hands its temporaries over**~~ (the author, Question 30, 2026-11-24: A; RL-695; DECISIONS): done 2026-12-01 for
  calls without a star (C-9-15; design.md "A call hands its temporaries over"); the starred forms with Question 29 the same
  day. The codex review of every call follows. Was: Case first,
  CPython passing, from the 13 shapes measured (`del` and rebinding of a parameter given a temporary, two such in turn,
  `*args` deleted, `**kwds` cleared, a method's argument, `f(g(X()))`, a weak reference in the callee; the controls that
  agree: a caller's variable, an instance's `__call__` (CPython keeps a tuple), a lambda passing it on, `X().n`,
  `isinstance(X(), int)`). Then: the compiler marks an argument that is a temporary of the call and moves it into
  `invoke`; the `Args` protocol says which arguments are owned; a Python function's binding (`initialize_locals`) takes the
  caller's reference for its parameter instead of a new one, and the caller lets go only of what was not taken; a
  built-in takes nothing; a failed binding releases in CPython's order (the frame's clear), not the caller's. With
  Question 29's `call_ex` change in the same step or next to it, so the starred forms are done at once. The cost measured
  (one count up and down less per moved argument against the owned mark's test), `pipeline/examples/out` regenerated, a
  codex review after it (every call).
* **Open from review A27** (2026-11-21): the line under a refused literal's SyntaxError is the build's, where CPython reads it
  from the file when it makes the error and falls back on what its tokenizer read (RL-617; low: seen only where the file
  changes between the build and the refusal). Exact is the file first, by `err_programtext`'s rules, and the build's text
  where the file cannot be read or decoded.
* **Open from review A26** (2026-11-21): the words of a refusal for a text whose encoding CPython's file tokenizer refuses (a
  mark of the byte order with another cookie, a UTF-16 text) are the host's `decode_source` and `compile()`'s, not the file
  tokenizer's, which Python code cannot call (RL-607; low, a refused program either way). And RL-605 is a stop that names
  itself: the limit of digits changed while one of the compiler's warnings is shown, in a text with a literal a limit can
  refuse. Exact needs where each literal stands among the warnings, which the build can ask of the host by compiling under a
  recorder that lifts the limit at the n-th warning (the compile succeeds while the literal comes after it).
* **Open from review A25** (2026-11-21), each confirmed on both sides: `Struct.iter_unpack` keeps an export of its buffer where the
  prelude copies it (RL-583, with the memoryview step); the default state's size test over a C type with fields needs the
  type's size (RL-592; RL-591, a slot named twice, was done on 2026-11-22).
  Done on 2026-11-21, night: RL-585 and RL-598 (no finaliser for an exact BufferedRWPair, BytesIO, StringIO), RL-593 (a struct
  sequence's order of release), RL-594 (a Context's iterator keeps the mapping), RL-597 (`__del__` bound as a special method).
  Done on 2026-11-22: RL-588 (the names of `__slots__` sorted as objects; `slots_ordered` in the model and the header) and
  RL-599 (a solid base by CPython's own account: the names table's `solid:` rows).
* **Review A24** (2026-11-20) has nothing open: RL-574 (a tuple keeps its hash) was done on 2026-11-21 as C-6-24, RL-572 was the
  author's, decided and done the same day (C-8-19, D-29).
* **Open from review A23** (2026-11-20; RL-541 done the same day as C-3-78, the `__dict__` property under RL-548 too, the
  sweep of the order in which a built-in type lets go of what it holds on 2026-11-21, and RL-549, `struct.Struct.__new__`
  with no format, on 2026-11-22 as C-7-92): nothing open.
* ~~**A step of its own:** the line of a traceback entry inside a statement of several lines (RL-494)~~ (done 2026-12-09, E1: the
  four classes' rules from codegen.c, `pipeline/tests/test_traceback_lines.py`): CPython gives an attribute or a
  method call the line of the attribute's name, a decorator's call the decorator's line, a failed `assert` the line of its test,
  `raise (` ... `)` the line of the `raise`; the frontend gives each expression its first line. 17 of the reviewer's 140 constructs.
  To do with a case of those constructs and CPython's rules (`update_start_location_to_match_attr`, `maybe_optimize_method_call`,
  the decorator and assert locations in Python/codegen.c).
* **Suggestions:** ~~the builtins' namespace in CPython's order, so that a tie picks the same name (RL-492)~~ (done 2026-12-01); ~~discovery of top-level
  modules for a ModuleNotFoundError (RL-493); a ModuleNotFoundError whose `name` is no str (RL-495)~~ (2026-12-23, F3: RL-495 fixed,
  C-7-114; RL-493 is D-34's: discovery lists the program's own modules).
* ~~**Conversions and containers:**~~ (done 2026-12-23, F1: C-3-124, `pipeline/tests/test_index_conversions.py`, 1,691 rows; RL-468 and RL-469 agreed already)
  `struct`'s integer codes when `__index__` itself raises OverflowError, and `"P"` out of range
  (RL-466: it depends on the code and on native or standard size, so the prelude has to know which table a code is from);
  `float()` of a str subclass with `__index__` (RL-467); a deque's index converted twice (RL-468); a store into a tuple, str,
  bytes, range or Match with an `__index__` key (RL-469); `time.asctime` with a weekday past a C int and `list.index` with a
  float subclass that has `__index__` (RL-521).
* ~~**`io` with a raw of the program's own:**~~ (done 2026-12-23, F2: all five agree since `_io` is C++; C-7-113 and
  `pipeline/tests/test_io_over_a_raw.py`, 1,270 rows, hold them) what a bad `write()` answer becomes (RL-474), a `BufferedRandom`
  over what is not seekable (RL-475), an int that does not fit from `read()` or `readinto()` (RL-476), the errno of a
  BlockingIOError (RL-478).
* **Words:** `not None` where the clinic says so (RL-477; a sweep of every prelude function called with None is the way to find
  the rest); `dir()`'s two messages (RL-491); ~~a type's name cut where the C's format cuts it (`%.200s` and the like, RL-524)~~ (done 2026-12-23 with RL-1302's class).
* **An observation not reduced:** a warning from a `__del__` that CPython runs at exit (RL-525), with the collector.
* **Warnings:** a registry version too large for a C long (RL-484); a stack level of -2**63 (RL-485).
* **Names and frames:** `__classdictcell__` holds a mappingproxy (RL-489); the frame a handler is given is a new object at each arrival
  (RL-497); `NameError.name` after `del` of what is not bound (RL-498); NameError against UnboundLocalError for a deleted local read
  in a comprehension and a nonlocal deleted twice (RL-499); `print()` after `del sys.stdout` (RL-500); a Unicode error's `start`
  and `end` past 2**62 and as given to the constructor (RL-504, RL-505); `object.__lt__` and its three siblings called by name
  with the wrong arguments (RL-506); `breakpoint()` after `del
  sys.breakpointhook` (RL-509).

## Housekeeping

* ~~`uv lock` and commit `uv.lock`; pin the `gcc:16.x` image tag after `docker pull`.~~ Done
  2026-11-01: `uv.lock`, uv 0.13.6, `gcc:16.2.0` by digest (`docs/DECISIONS.md`, Pins).
* Rename the author line in the Markdown exports if the docs are published.
* ~~Turn the closure step on in `.github/workflows/ci.yml` once task 1 is done.~~ Done
  2026-11-01: both jobs run it without `continue-on-error`, and the pinned job also requires the
  committed `closure.lock.json` to match.
* **Report upstream to CPython (the author asked, 2026-11-24, with Question 31; D-32, RL-756).** `TextIOWrapper.tell`
  after a `seek`: with the bytes-to-characters ratio left from the chunk before the seek, `skip_bytes` exceeds the
  snapshot's length; `Modules/_io/textio.c:2949` asserts `skip_bytes <= PyBytes_GET_SIZE(next_input)` and a release build
  goes on to `DECODER_DECODE(input, skip_bytes, ...)`, handing the decoder the snapshot and the bytes after it (first the
  terminating NUL: `decode(b'a\r\x00', False)` on 3.15.2); `Lib/_pyio.py:2444` raises AssertionError at the same point.
  The reproduction: a Python decoder that decodes two bytes at a time, `_CHUNK_SIZE = 3`, a read-only `BytesIO` of
  `b"a\r\nb"` with `newline="\n"`, `t.read(1); t.seek(t.tell()); t.read(1); t.tell()` (review A34's A34-03,
  `docs/reviews/2026-11-22-codex-astra-34-review.md`). Before filing: search the tracker for an existing issue, check the
  main branch, and reduce the reproduction to the stock library. Filing is the author's, from the author's account: draft
  the issue text and show it; nothing is posted without the author's go-ahead. When upstream settles it, revisit D-32.
  **Settled upstream (found 2026-12-01, the final round's C15): nothing to file.** gh-160811 ("io.TextIOWrapper.tell() can
  read past its snapshot buffer after seek() past a carriage return", closed 2026-11-10; also gh-161053) was fixed by
  GH-160812 on main and backported to 3.15 (GH-161702) and 3.14 (GH-161703), all merged 2026-11-09, after 3.15.2: an estimate
  outside `0 <= estimate <= len(next_input)` makes `skip_bytes` 0 (the search starts at the snapshot's beginning), and the
  assert is gone, in the C and in `_pyio`. The reduced reproduction on 3.15.2 (a logging wrapper of utf-8's decoder over
  `b"\rc\n"`, `read(1); seek(tell()); read(1); tell()`): the C calls `decode(b'c\x00', False)`, `_pyio` raises
  AssertionError. So when the pin moves to a 3.15 release with the fix (3.15.3), the prelude takes upstream's rule in place
  of RL-347's cap, and D-32 closes (Later).
