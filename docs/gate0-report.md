# Gate 0 report

2026-12-01, on `main` at `95ef222`. Gate 0's task 6 (`TODO.md`): what the closure found, which clauses pass, what the model
changed in the design, what the toolchain probes say about GCC 16 and the measured compile times. It closes Gate 0 and is the
input to phase 1's final round (queue item 11: the open items decided with the author one at a time) and to the review round
that follows it.

## Summary

Gate 0 is design section 14's four requirements. All four are met, and phase 1's increments are reached:

| Requirement | Evidence | State |
| --- | --- | --- |
| (1) A dependency-closed phase-1 manifest, with the supported APIs and the adaptations they need | `make closure` on the pinned CPython 3.15.2: 183 modules, no error, `authoritative: true`; `closure.lock.json` and `targets/closure-summary.json` committed, CI recomputes both | Met 2026-11-01; held since |
| (2) Executable conformance cases for every finding, deviations separated from defects | 264 cases recorded from CPython; 34 registered deviations and 8 exclusions; 1,122 review findings, each with a reproduction and a verdict | Met; 35 findings open |
| (3) The generic object model as code: dictionaries, descriptors, protocol results, lifetimes, cache validity | `refmodel/` agrees with CPython on random worlds; `runtime/include/bella/object.hpp` is written from it and runs in lockstep with it and CPython | Met |
| (4) One complete compilation path on the named programs, with a pinned GCC and libstdc++ and feature probes | All six target programs compiled agree with their recordings; GCC 16.2.0 in the image; `make probes` 17 of 20 | Met |
| Phase 1's increments | 1a.1 `cli_easy_slugs` (2026-11-07/08), 1a.2 `service_easy_tokens` and 1a.3 `data_easy_sales` (2026-11-08), the tricky three compiled (2026-11-09/10), 1c every manifest module (2026-11-29, `e77c152`) | Reached |

## 1. The closure

`make closure` computes the closure of the phase-1 manifest from the pinned standard library, on CPython 3.15.2 (uv-managed,
the same build as the image's), not by inspection. It is authoritative only under the pinned interpreter; CI fails when the
committed lock is not what the image computes. Today: 183 modules, of which 121 are compiled from CPython's own source, 37
mapped (CPython's C modules, written here in C++ or as a Python prelude standing for the C), 18 core and 7 shims; 8 functions (of 4 modules)
in the lock's `unsupported_functions`, which exist as objects and stop by name when called (`shutil`'s archive formats among
them, C-7-04, \[P2+\]).

What it found that inspection had not (the closure reviews, RL-52 to RL-70, and design sections 13 and 15): `logging` needs
`threading`, `traceback` and `sys._getframe`; `argparse` needs `gettext`; `statistics` needs `bisect`; `collections` needs
`keyword` and `reprlib`; `shutil` imports `bz2` and `lzma` when it can; 16 bindings are PEP 810's first-use imports;
`annotationlib` needs the compiler's `__annotate__`; the codec search covers ten codecs. Each adaptation has its note in spec
section 7.

The six target programs and the increments their closures make (`make targets-closure`):

| Target | Stage | Compiled | Core | Mapped | Shims | The program's own |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| `cli_easy_slugs` | 1a.1 | 78 | 17 | 21 | 5 | 1 |
| `service_easy_tokens` | 1a.2 | 90 | 17 | 32 | 5 | 9 |
| `data_easy_sales` | 1a.3 | 92 | 17 | 32 | 5 | 8 |
| `cli_tricky_check` | later | 82 | 18 | 22 | 5 | 2 |
| `data_tricky_toml` | later | 84 | 17 | 24 | 5 | 12 |
| `service_tricky_markdown` | later | 86 | 17 | 26 | 5 | 20 |

Increment 1a.1 is 121 modules and 54,475 compiled source lines; 1a.2 adds 23 (7,356), 1a.3 adds 13 (11,757), so the easy
three are 157 modules and 73,588 lines. 1c is the 28 manifest modules no target reaches; its gate (Question 32) asked every
manifest module to import compiled with CPython's public names, but where a deviation or an exclusion says otherwise, and is
held by a sweep of 134 rows, the lock's 122 public modules and CPython's private start-up modules
(`pipeline/tests/test_manifest_sweep.py`).

## 2. Conformance

**The corpus.** 264 cases under `conformance/cases`: 260 for the spec's clauses (C-2 to C-9) and 4 for its exclusions (X-4,
each a construct that must stop by name). Each expectation is recorded from the pinned CPython (`make record`), never edited;
`make verify` has the pinned CPython reproduce every one. A case prints structured observables: never `str()` of a built-in
exception, never an address. Every case runs on three legs, two reference interpreters and the compiled program:

| Spec section | Cases | eval1 (L1) | eval2 (L2) | Compiled |
| --- | ---: | ---: | ---: | ---: |
| 2 Observational equivalence | 2 | 2 | 2 | 2 |
| 3 Accepted language | 87 | 68 | 75 | 87 |
| 6 Built-in types | 29 | 26 | 28 | 29 |
| 7 Standard library | 101 | 75 | 84 | 100 |
| 8 Program model | 26 | 16 | 17 | 26 |
| 9 Finalisation and resources | 15 | 9 | 12 | 15 |
| 4 Exclusions (X-4) | 4 | 1 | 1 | 4 |
| All | 264 | 197 | 219 | 263 |

The compiled program passes every phase-1 case. The 264th, C-7-04, is \[P2+\]: the compiled program stops by name there, but
with the words of a module not written yet ("importing 'zipfile'") where the harness asks for the \[P2+\] marker, so it fails;
an open item for the final round. The eval legs are reference interpreters for the pipeline's levels, not products: a case they do not pass is one whose facility they do not
model (the cases' list is `conformance/eval1-baseline.txt` and `eval2-baseline.txt`; none may regress).

**Beyond the corpus.** 155 test modules (`pipeline/tests`, about 44,000 lines with the runtime's and tools' tests) hold the
rest: every review round's programs, run on both sides and compared whole, and a generated sweep for each class of defect a
finding revealed (the argument counts of 4,933 methods of 168 types; json's walk; 153 operations that may give back their
argument; 100 rows of str subclasses as names; what a class holds; the import system's text against CPython's; the names
every manifest module has). A sweep that finds nothing new is kept as a test all the same.

**Deviations and exclusions.** Spec section 11 registers 34 accepted deviations (D-01 to D-35; D-22 ended on 2026-11-05 when
big ints were written), each with what a program can observe, its rationale and the lint rule that would flag code depending
on it (`bella-lint` is not written yet). Section 4 lists 8 exclusions (E-01 to E-08): constructs that stop by name with their
id, which a build reports where it sees them in the program's text. Every other difference from CPython is a defect.

**The findings.** 69 review rounds (external reviews, codex, Claude workflows and swarms, and findings of the session's own)
gave 1,122 findings in `docs/reviews/review-log.md`, each reproduced before a verdict: 991 fixed, 41 registered, accepted or
decided by the author, 27 needing no change, 35 open, the rest deferred to a milestone or excluded. 82 questions went to the
author (`docs/DECISIONS.md`); the spec is at v0.75.

## 3. The object model as code

`refmodel/objects.py` (2,085 lines) and `refmodel/collector.py` (265) are the executable model the design asked for:
attribute lookup in Python's order, instance storage (inline promoted fields, a dictionary that exposure makes a separate
object, replacement and sharing), descriptors and the descriptor class's own changes, `__getattr__`, inline caches keyed by
class version with a validity predicate per kind, lifetimes with CPython's orders of release, and the cycle collector.
Every cached read is checked against the generic path by comparing the plans both select before any code runs; the model
refuses to be unsound silently. `python3 -m refmodel.selftest` runs 5,040 random operations over 84 worlds per seed against
CPython 3.15.2, deaths included, and a Hypothesis state machine does the same with shrinking.

`runtime/include/bella/object.hpp` is written from the model, and `make object-test` runs header, model and CPython in
lockstep, also under AddressSanitizer and UBSan. A change to lookup, caches, dictionaries or lifetimes goes into the model
first.

What the model changed in the design:

* Class versions come from one process-wide counter (the review log's decision D-1): with per-class counters an entry of a freed class could match a
  new class at the same address (RL-23, reproduced in the model once its entries stopped holding their class).
* An entry that resolves to instance storage still depends on the version of the class of what the class lookup found: a
  non-data descriptor becomes a data descriptor through its own class alone (found in the model on 2026-10-31; widened on
  2026-12-01 to every object of a program's class, RL-1117).
* A shadowed class attribute's entry gives the instance's value from its one probe: probing twice ran a dict key's own
  `__eq__` twice (RL-1118, 2026-12-01).
* Exposure migrates promoted fields into an ordinary dictionary with its own lifetime (`DICT_EXPOSED`); real `__slots__`
  never migrate (review round three, finding 2).
* CPython's orders of release, measured on 3.15.2 and modelled: a finaliser, then `__slots__` (the most-derived class first,
  each sorted by name), then the dict's values in the shared keys' order (RL-20, RL-49).
* The cycle collector is CPython's `Python/gc.c` rule for rule, modelled first (2026-11-12), and finds its objects by trial
  deletion over candidate roots (the author's decision, 2026-11-14); what one collection promises is CPython's alone
  (Question 58).

## 4. The compilation path

The pipeline is written in Python: the host's `ast` as L0; passes to L1, a small desugared core with its reference
interpreter `eval1`; to L2, A-normal form with explicit lifetimes and a well-formedness predicate, with `eval2`; and a C++26
emitter whose output keeps Python's identifiers and is committed for the examples (`pipeline/examples/out`). Every pass has
a `PassSpec` with its levels, facts, obligations and proof status, which the pass manager checks. The runtime is C++26 on GCC
(39,400 lines of source and headers) with 34,800 lines of Python preludes standing for CPython's C modules, compiled by the
same pipeline.

All six target programs, compiled, agree with their recordings on CPython (`make targets-compiled`); the easy three also
agree on eval1 and eval2 with their whole closures lowered (`make targets-eval1`, `make targets-eval2`).

**The toolchain.** Pinned: CPython 3.15.2 (uv-managed, uv 0.13.6, `uv.lock`), the grammar at 3.15, and GCC 16.2.0 built
vanilla in the Docker image, which is the reference for C++ results and runs the nightly check. `make probes` on this host's
GCC 16.2.1 (`toolchain-probes.md`): 17 of 20 facilities present, C++26 reflection, expansion statements, contracts, `#embed`,
`std::simd`, `std::inplace_vector` and `std::indirect` among them. The three absent are library facilities the runtime wraps
behind its own interfaces until libstdc++ ships them (design section 10.3): `std::hazard_pointer` (xenium), `std::rcu` and
`std::execution` (a libuv scheduler). None is needed before the threads milestone.

**Compile times.** `make slice` (five example programs through eval1 and the C++ emitter): 5 of 5 in about two minutes. One
target from a cold cache, `cli_easy_slugs` (the runtime and 121 modules): 5 min 38 s on 16 jobs, 62 CPU-minutes, 1.8 GB of
peak resident memory, 2.2 GB of build cache, a 78 MB binary. The same build warm: 2.3 s. The full check (`make check`) took about 80
minutes on 16 CPUs when last measured (2026-11-13); CI runs a smoke job on every push and the full check nightly on main's head in the image.

## 5. What a compiled program costs today

Phase 1 is exact first and fast later: every value is boxed, every call goes through the generic protocol, and the compiled
program is a C++ rendering of CPython's evaluation. Measured on 2026-12-01, one machine, best of three:

| Work | CPython 3.15.2 | Compiled | Ratio |
| --- | ---: | ---: | ---: |
| `fib(27)`, recursive | 33 ms | 109 ms | 3.3 |
| a loop of 3 million `total += i % 7` | 160 ms | 220 ms | 1.4 |
| 300,000 method calls, each making an object | 62 ms | 888 ms | 14.3 |
| 300,000 strings built and joined | 98 ms | 538 ms | 5.5 |
| 300,000 dict reads and stores by built keys | 154 ms | 542 ms | 3.5 |
| sorting 300,000 ints | 85 ms | 220 ms | 2.6 |
| `json.dumps` of 20,000 records | 34 ms | 88 ms | 2.6 |
| a program that does nothing | 0.01 s, 11.6 MB | 0.03 s, 26 MB (77.1M instructions; a 36 MB binary) | 3 |

Where it goes: a bound method object made and released for each method call where CPython calls the function directly; a
str's two buffers (its UTF-8 and its code units) made for each new string; a C++ exception for each Python raise, about ten
times a CPython raise; the import system's own text run at each start. The stack: a native frame per Python call, about 304
bytes a level for a plain call and 687 for a method call since queue item 4 (720 for a minimal call before it), on a 256 MiB
main stack (design.md's paragraph on the stack, Question 70), until segmented stacks lift the limit.

Phase 2 (decided 2026-11-02 and 11-03, `TODO.md` "After Gate 0") is the answer to most of this: static types from the checked
annotations, unboxed `int`, `bool` and `float`, direct calls where a binding provably never changes (the author's direction of
2026-11-30 for C++ calls where annotations make a call certain), the module globals glued into one object, and a pass for the
common try-and-except idioms.

## 6. What is open

* **Queue item 8's rest:** the exit's two sweeps (RL-926, RL-934), with the next step on the exit; the names each compiled
  module interns at its static initialisation whether or not it runs, and `N()` at 48 places given a name as `const char*`
  (RL-1087's cost rows).
* **Queue item 9, segmented stacks** (Question 70, before the threads milestone): depth bounded by memory and the recursion
  limit, as in CPython; D-17 narrows when it lands.
* **Queue item 11, phase 1's final round** (the author, 2026-12-01): every open item listed and decided with the author one at
  a time: the 35 open findings, `TODO.md`'s open entries ("Later", "Open from reviews S22 and A22", "Open from review F48"),
  the cost rows, and the stops by name a program can meet (195 names CPython has and the runtime lacks,
  `conformance/names-baseline.txt`, and the \[P2+\] list), and C-7-04's stop words. Then phase 2.
* **After Gate 0:** the documents consolidated (design sections 3 to 10 rewritten around the final decisions, sections 13 to
  15 kept as history) and each `PassSpec`'s status naming its evidence; `bella-lint`, which the deviations' lint rules wait for.
* **The estimate.** Design section 11's estimate (three to four engineers, 33 months) was to stay provisional until (1) and (4)
  existed. Both exist now. The work to this point took from 2026-10-30 to 2026-12-01, by the author with AI coding agents,
  which the estimate did not assume; re-estimating phases 2 to 5 is left to the author and the next review round.
