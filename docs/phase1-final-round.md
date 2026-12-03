# Phase 1's final round: the open items

2026-12-01. Queue item 11 (`TODO.md`; the author's direction, `docs/DECISIONS.md` of 2026-12-01): every item still open when
phase 1's gates were reached, listed, and decided with the author one at a time, so that phase 1 does not run long. The
round then does what was kept for it, an external review of phase 1 closes it, and phase 2 begins.

Each item has its source, its kind (Question 72: *step*, *older* or *exotic*; *cost*; *docs*; *surface*), a rough effort,
and a recommendation:

* **now**: done in this round;
* **P2**: phase 2 (the typed fast path, the glue pass, the lowering's positions), where it fits the work;
* **later**: with a named milestone (threads, async, a target that needs it);
* **register**: no work; the difference is put in words (a deviation, an exclusion, or a row of an existing one), which the
  author approves as spec text;
* **drop**: no work and no words; it stays as it is (a stop by name, a measurement, a note).

The **decision** column is the author's, filled in as each is decided.

## A. From the queue and today

| # | Item | Source | Kind, effort | Recommendation | Decision |
| --- | --- | --- | --- | --- | --- |
| A1 | The containers' `repr` (list, tuple, dict, set, frozenset, frozendict, the dict views) in C++ as CPython's C writes them, the call path a level takes slimmed; then the main stack's default below 64 MiB. Also the speed: `repr` of a list nested 50,000 deep takes 73 s compiled, 1 s under CPython | 2026-12-01 option C; left of RL-624 | cost, about a day | now (decided as C) || now (as recommended, 2026-12-01) Done 2026-12-01/02: `runtime/src/repr.cpp` (5cc8f48, C-3-96); the default 32 MiB (the author's A, 2026-12-02; spec v0.77) |
| A2 | C-7-04's stop words: `shutil.make_archive` with a built-in format stops with "importing 'zipfile'" where the case asks for the \[P2+\] marker | Gate 0 report | step, under an hour | now || now (as recommended, 2026-12-01) |
| A3 | The exit's two owed sweeps: a program's value on a namespace the runtime keeps (RL-926) and an exception inside one step of the exit (RL-934) | RL-1076 | test, a few hours | now || now (as recommended, 2026-12-01) Done 2026-12-02: `test_exit_sweep.py` (90 rows); found RL-1123 (36 rows, exotic), registered as D-36 (the author's B, 2026-12-03; spec v0.78), to be looked at again with C3 |
| A4 | The names each compiled module interns at its static initialisation, run or not (most of 9.6M of a start's 77M instructions) | RL-1087 | cost, half a day | P2 || P2 (as recommended, 2026-12-01) |
| A5 | `N()` at 48 places given a name as `const char*` (a hash at each call) | RL-1087 | cost, half a day | P2 || P2 (as recommended, 2026-12-01) |
| A6 | eval1's C-8-20 takes 37 s of the harness's 120 s alone and lost it under load once (a case of its own limit, or shallower rows on eval1) | TODO Later | test, an hour | now || now (as recommended, 2026-12-01) |

## B. Open findings of the review log (35), by class

| # | Item | Source | Kind, effort | Recommendation | Decision |
| --- | --- | --- | --- | --- | --- |
| B1 | A traceback entry's line inside a statement of several lines: the statement's first line where CPython gives the failing instruction's (17 of about 140 constructs: an attribute or call later in a chain, a decorator's call, `assert (`...`)`, `raise (`...`)`) | RL-225, RL-494 | older; needs expression positions through L1 and L2, one to two days | P2 (with the lowering's positions) || P2 (as recommended, 2026-12-01) |
| B2 | The frame a signal handler is given is a new object at each arrival; `traceback.walk_stack` makes new frame objects; a frame object has no `f_funcobj` | RL-497; left of RL-222 | older, exotic; frame introspection | register under E-02 || register (as recommended, 2026-12-01) Done 2026-12-03: E-02's words approved (spec v0.78); RL-497 closed; `walk_stack` already stops by name under E-02 |
| B3 | Integer conversions through `__index__`: `struct`'s codes when `__index__` raises OverflowError, and `"P"` past 64 bits (RL-466); `float()` of a str subclass with `__index__` (RL-467); a deque's index converted twice (RL-468); a store into a tuple, str, bytes, range or Match with an `__index__` key not calling it (RL-469); `read()` given an int too large for `readinto()` (RL-476); a Unicode error's `start` and `end` not converted (RL-505); three more from a sweep (RL-521) | S22 | exotic; each exact and small, a day as a batch with a sweep of the class | P2 (a conversion sweep) || P2 (as recommended, 2026-12-01) |
| B4 | `io` over a raw stream of the program's own: a bad `write()` answer (RL-474), a `BufferedRandom` over what is not seekable (RL-475), a `BlockingIOError`'s errno when `write()` returns None (RL-478) | S22 | exotic, half a day | P2 || P2 (as recommended, 2026-12-01) |
| B5 | A different exception, not only other words: `print()` after `del sys.stdout` (RL-500: CPython RuntimeError `lost sys.stdout`), `breakpoint()` after `del sys.breakpointhook` (RL-509), `object.__lt__` and kin by name taking any number of arguments (RL-506), `del` of an unbound global giving a NameError without `name` (RL-498), a deleted local in a comprehension and a nonlocal deleted twice raising the other of NameError and UnboundLocalError (RL-499) | S22 | older, small; a few hours together | now || now (as recommended, 2026-12-01) |
| B6 | Words alone, of built-in exceptions: `not NoneType` where CPython says `not None` (RL-477), `dir()` of a frame's words (RL-491), `str()` of a Unicode error with `start` past 2**62 (RL-504), a type's name not cut at 200 characters (RL-524) | S22 | wording | drop (D-08 covers runtime wording) || drop (as recommended, 2026-12-01) |
| B7 | Warnings: a registry `"version"` too large for a C long (RL-484), a stack level of -2**63 (RL-485), a warning a `__del__` gives at exit not printed (RL-525, not reduced) | S22 | exotic | drop (RL-525 kept as an observation) || drop (as recommended, 2026-12-01) |
| B8 | `__classdictcell__` holds a mappingproxy where CPython's cell holds the namespace dict (RL-489); `BaseException.__suppress_context__` presents as a getset descriptor where CPython's is a member descriptor (RL-254) | S22; RL-230 | exotic, an hour each | now || now (as recommended, 2026-12-01) RL-254 found fixed by a6309a4; RL-489 dropped and noted (the author, 2026-12-02) |
| B9 | Suggestions: `import jsn` suggests nothing (module discovery, RL-493); `traceback` formatting a ModuleNotFoundError whose `name` is no str (RL-495) | S22 | older, half a day | P2 || P2 (as recommended, 2026-12-01) |
| B10 | Refused programs' words: a text whose encoding CPython's tokenizer refuses (RL-607), the line under a refused literal's SyntaxError when the file changed after the build (RL-617) | A26, A27 | exotic | drop || drop (as recommended, 2026-12-01) |
| B11 | Cost: `unicodedata` 27 times CPython's time (RL-436), str's character properties in two copies (RL-438), helpers typed again in two preludes (RL-439), the start (RL-1087: A4, A5) | F21, F48 | cost | P2 || P2 (as recommended, 2026-12-01) |

## C. Open entries of `TODO.md`

| # | Item | Source | Kind, effort | Recommendation | Decision |
| --- | --- | --- | --- | --- | --- |
| C1 | `ops.cpp` at GCC's limit of a unit's growth by inlining: which hot calls inline depends on the rest of the header | TODO Later | cost | P2 || P2 (as recommended, 2026-12-01) |
| C2 | Speeds seen: `isinstance` against an ABC four times CPython's, a plain class eight times, classes made by `ABCMeta` nine times | TODO Later | cost | P2 || P2 (as recommended, 2026-12-01) |
| C3 | The glue pass for module globals (the author's P-3) | TODO After Gate 0 | phase 2 by decision | P2 || P2 (as recommended, 2026-12-01) |
| C4 | Staging by GCC inside the program, for a text the dry run did not see (S-5 revisited) | TODO Later | design, licence entry | later || later (as recommended, 2026-12-01) |
| C5 | The licence register's open entries, one by one when a component is about to be linked | TODO Later | licences | later (as now) || later (as recommended, 2026-12-01) |
| C6 | The start's modules as CPython has them (`sys.modules` 15 where CPython's has 32; D-30, deferred by the author) | RL-604 | older | later (D-30 stands) || later (as recommended, 2026-12-01) |
| C7 | `PYTHONWARNINGS` honoured (ignored for now, the author 2026-11-20), with `PYTHONDEVMODE` and `PYTHONWARNDEFAULTENCODING`; `PYTHONOPTIMIZE` with D-09 | RL-483, RL-527 | surface, a day | P2 || P2 (as recommended, 2026-12-01) |
| C8 | A staged text that makes CPython's compiler warn stops by name | TODO Later | surface, half a day | P2 || P2 (as recommended, 2026-12-01) |
| C9 | `hashlib.pbkdf2_hmac` and `hashlib.scrypt` (D-20) | review log D-6 | surface | later (when a target needs them) || later (as recommended, 2026-12-01) |
| C10 | A comprehension's helper stays a variable of its frame until the frame ends, so what the frame lets go of can come in another order | left of RL-882 | older, low | P2 (lowering) || P2 (as recommended, 2026-12-01) |
| C11 | The runtime's other recursions on a program's data without the stack's guard: `isinstance` and `issubclass` over nested tuples, the report of a long chain of causes | left of RL-624 | older, an hour | now (with A1) || now (as recommended, 2026-12-01) |
| C12 | Where a `match` statement's temporaries are let go of: 8 of 14 shapes in another order | C-3-80, RL-185 | older, low | P2 (lowering) || P2 (as recommended, 2026-12-01) |
| C13 | `vars()` of a built-in type lists only the names the runtime has (follows the missing-names list) | 2026-11-22 | surface | drop (closes with the names) || drop (as recommended, 2026-12-01) |
| C14 | `ast.AST.__init__` after a failed store of a field whose name's `__hash__` is Python: a stop by name | RL-852 | exotic | drop (the stop stays) || drop (as recommended, 2026-12-01) |
| C15 | Report `TextIOWrapper.tell` after a seek upstream to CPython (the author asked, 2026-11-24; D-32) | Housekeeping | outward, an hour | now (drafted for the author to post or approve) || now (as recommended, 2026-12-01) Done 2026-12-02: nothing to file; fixed upstream after 3.15.2 (gh-160811, GH-160812, backported to 3.15), so D-32 ends with the pin's move to 3.15.3 |
| C16 | The author line in the Markdown exports, if the docs are published | Housekeeping | docs | later (when published) || later (as recommended, 2026-12-01) |

## D. After Gate 0

| # | Item | Source | Kind, effort | Recommendation | Decision |
| --- | --- | --- | --- | --- | --- |
| D1 | The documents consolidated: design sections 3 to 10 rewritten around the final decisions, 13 to 15 kept as history | review log D-2 | docs, one to two days | now (the review round reads them) || now (as recommended, 2026-12-01) Done 2026-12-02: sections 3 to 10 rewritten as built (978 lines to 679), each claim checked against the code by a second reader (26 corrections); 13 to 15 kept with a note; CLAUDE.md, docs/README.md and measurements.md aligned |
| D2 | Each `PassSpec`'s status naming its evidence ("tested" pointing at the tests) | review log D-2 | docs, half a day | now (with D1) || now (as recommended, 2026-12-01) Done 2026-12-02: `PassSpec.evidence`, required past "stated"; the 18 records name their tests, cases and gates; `test_pass_evidence.py` |
| D3 | `bella-lint`, which the deviations' lint rules wait for | spec section 2, E | tooling, days | P2 (or a milestone of its own) || P2, as a variant of ruff rather than a linter of our own (the author, 2026-12-01) |

## E. What a program can meet that stops by name

| # | Item | Source | Kind, effort | Recommendation | Decision |
| --- | --- | --- | --- | --- | --- |
| E1 | 195 names CPython has and the runtime lacks (`conformance/names-baseline.txt`): `sys` 34 (Question 76: each names its entry), the frame, code and `FrameLocalsProxy` objects' 56 (E-02), the coroutine's and async generator's 30 (\[P2+\]), `_thread._ExceptHookArgs`' 11 (threads), and 64 others across 48 types | names-baseline | surface | drop for the groups an exclusion or milestone names; for the 64 others see E2 || drop (as recommended, 2026-12-01) |
| E2 | Of those 64, the plain ones a program may call: `range.__bool__` and `__new__`, `method.__get__`, `type.__type_params__`, `type.__text_signature__`, `super.__getattribute__`, `traceback.__dir__` and `__new__`, the `__weakref__` of `UnsupportedOperation` and ast's node classes, the `__text_signature__` of `operator`'s three getters | names-baseline | surface, each small; a day together | now (a batch), or P2 || now (the author, 2026-12-01) Done 2026-12-02: C-3-97, and the same kind's `struct.error` (`__weakref__`, tp_name `error`); the missing list 195 -> 162 |
| E3 | The \[P2+\] list (coroutines and async generators run, `asyncio`, `marshal`, `zipimport`, the archive formats, frames, threads beyond the main one) | spec sections 4 and 7 | milestones | later (as decided) || later (as recommended, 2026-12-01) |

## After the decisions

The round does what was marked **now**, a step at a time as before (a case first, focused checks, the six targets); the
words marked **register** go to the author as spec text; the rest moves to `TODO.md` under phase 2 or its milestone. Then
an external review of phase 1 as a whole (codex and a Sonnet swarm, the review log's procedure), its findings verdicted
under Question 72's rule, and phase 2 begins.

Done 2026-12-03: the external review of phase 1 ran as R51 (codex A51 and eight Sonnet reviewers S51,
`docs/reviews/2026-12-03-*`): 26 verdicts (RL-1124 to RL-1149), eighteen fixed the same day with four cases and a sweep;
seven classes went to the author (TODO, "Open from review R51"), whose answers close phase 1. The author decided them the same day (DECISIONS): four done at once (allocation failures as MemoryError,
datetime's ordinary rows as the C module's, `TextIOWrapper.reconfigure`, a missing submodule of a library package stopping by
name), two dropped and noted, decimal's C module for phase 2; the spec's words that follow (D-37, D-20's datetime rows,
E-02's `co_varnames`) went to the author as drafts.

