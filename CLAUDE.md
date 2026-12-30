# Working in the Bella repository

Bella is a Python → C++26 compiler. It answers first to the language as its documents define it
(the Language Reference, the Library Reference and the PEPs at 3.15.2) and keeps CPython 3.15.2 as
its reference implementation: exact where the documents leave a choice or are silent, every
difference registered. This file is for any agent or person working here. It is short on purpose;
the documents it points to are long.

## Authority

1. `docs/dialect-spec.md` decides what a compiled program must do. On semantics it wins.
2. `docs/design.md` decides how the compiler and runtime are built (sections 3-10 describe
   phase 1 as built, rewritten 2026-12-02; sections 13-15 keep the review rounds of 2026-10-30 as
   history, and where they differ, 3-10 are current). Reviews from 2026-11-01 on are resolved in
   `docs/reviews/review-log.md`, and their decisions are folded into the sections they change.
3. `docs/DECISIONS.md` lists every decision taken; do not reopen one silently. If a decision
   turns out wrong, say so in the PR and record the change there and in the living document.
4. `docs/feasibility-study.md` is history.

The reference implementation is CPython **3.15.2**. "What does CPython do?" is answered by
running it, not by recollection; the conformance harness exists for that.

## Rules that are not negotiable

* **Never fix a mismatch by editing an expectation.** `conformance/expected/*.json` is recorded
  from CPython. If Bella differs, either Bella is wrong or the difference goes into
  `docs/deviations.toml` with an id, a rationale and a lint rule — never silently.
* **Never approximate.** A construct the pipeline cannot handle raises `Unsupported` naming it
  (see `pipeline/l1/grammar.py`). A runtime facility that does not exist throws
  `bella::NotImplemented` (see `runtime/include/bella/int.hpp`); a compiled program then stops
  with `bella: not implemented: ...` and exit 70. A slow correct path is fine; a
  fast wrong path is not.
* **A conformance case first.** A new runtime mechanism or pass starts with a case under
  `conformance/cases` (or a reference-model test under `refmodel/tests`) that CPython passes,
  then the implementation. Cases print structured observables, never `str(exc)` of a built-in
  exception, never addresses.
* **Every pass has a `PassSpec`** with its levels, facts, obligations and proof status
  (`pipeline/passes/spec.py`). The manager refuses incomplete records. A pass that removes a
  check emits a certificate the validator can refute (`validation/`).
* **The model before the header.** Changes to attribute lookup, caches, dictionaries or
  lifetimes go into `refmodel/objects.py` first and must keep `python3 -m refmodel.selftest`
  green on several seeds; `runtime/include/bella/object.hpp` is written from the model.
* **Pins are pins.** CPython 3.15.2, the GCC 16 image, `uv.lock`, the grammar at 3.15.
  `--allow-unpinned` runs are for development and are marked non-authoritative in their output.
* **Licences.** Anything linked into a shipped artefact is MIT, BSD or ISC. Components that may
  ship under another licence, or whose source is still open, are entries in `docs/licences.md`,
  settled one by one when worth it; until then the work proceeds. Tools and test-only
  dependencies may differ (Hypothesis MPL-2.0, Lean 4, GCC). Codon, Boost, Abseil, folly,
  stdexec, Eigen, GMP, Shed Skin are out (study, section 12).
* **Readable output.** Generated C++ keeps Python identifiers and is committed
  (`pipeline/examples/out/`). If a reviewer could not follow it, it is wrong.
* **Reviews are input, not authority.** External reviews live in `docs/reviews/`; every finding
  gets an id, a reproduction and a verdict in `docs/reviews/review-log.md` before anything
  changes. Fix confirmed defects that leave the design intact; take design changes to the author.
  A defect only an exotic trigger reaches is fixed when the fix is exact, small and free at run
  time, and otherwise goes to the author by class with a count of use (the log's opening).

## Commands

```
make test               pytest (if installed) + refmodel self-check
make closure            phase-1 closure vs manifest.toml  (pinned interpreter; --allow-unpinned elsewhere)
make record             conformance expectations under the pinned CPython
make verify             the pinned CPython reproduces every recorded expectation and the runtime's
                        table of CPython's names (tools/cpython_names.py; fails closed)
make check-conformance  RUNNER="python3 {case}" today; the compiled runner later
make conformance-tables section 11's summary and docs/conformance.md, from their data and the register
make slice              CPython == eval1 == C++ on pipeline/examples
make emitted-text       replay ARCHIVE=... against fresh C++ (ACTION=save or check for fresh oracle inputs)
make int-test           int.hpp vs CPython with UBSan
make float-diff         libstdc++'s float digits (to_chars/from_chars) vs CPython; FLOAT_CASES=3000000 on a GCC bump
make object-test        runtime/include/bella/object.hpp vs the reference model and CPython in lockstep (and under ASan/UBSan)
make probes             C++26 feature report for the toolchain in use
make targets-record     record the target programs (pinned CPython); make targets-check compares
make targets-closure    each target's closure and the phase-1 increments (targets/closure-summary.json)
make staging-check      the staging prototype (docs/staging.md): the P1 corpus and targets with no exec
make eval1-corpus       the conformance corpus under eval1 (pipeline/l1/run.py); no case of
                        conformance/eval1-baseline.txt may regress; --update in tools/eval1_corpus.py
make eval2-corpus       the corpus through L2 (to-anf, lifetimes, wf2) under eval2; conformance/eval2-baseline.txt, and the
                        census of where the oracle's types do not hold (conformance/types-baseline.txt; C1)
make compiled-corpus    the corpus compiled through L2 into C++ (pipeline/build.py); conformance/evalc-baseline.txt
make targets-eval1      the easy three under eval1 with their whole closures lowered (the gates' second leg)
make targets-eval2      the easy three through L2 under eval2, each with its whole closure
make targets-eval1-async  both async targets under eval1 with closure locks and both hash seeds
make targets-eval2-async  both async targets under eval2 with closure locks, both hash seeds and type checks
make bella-lint         check case declarations and target drivers with the dialect linter
make lint               ruff and mypy, both clean; dialect programs and target drivers under strict mypy
make bench              phase 2's benchmark set vs the boxed baseline at phase 1's close (not in check; noisy on a
                        shared host); BENCH_SYSTEMS=cpython,compiled,nuitka adds Nuitka as a reference
make check              closure, targets-closure, lint, test, verify, probes, slice, int-test, float-diff, object-test, targets-check,
                        staging-check, eval1-corpus, eval2-corpus, compiled-corpus, targets-eval1, targets-eval2,
                        targets-eval1-async, targets-eval2-async (CI)
make checks             the same without the two closure steps
make checks-rest        the checks but the tests and the compiled corpus (CI's third part; `BELLA_TEST_SHARD=k/n make test`
                        runs the k-th of n parts of the test files)
```

`make check` runs the two closure steps first (they write the locks the others read), then the
rest at once (`make -j$(JOBS)`, each step's output kept together); pytest (pytest-xdist), the
conformance harness, the target runner and the slice spread their own work over `BELLA_JOBS`
workers. Both default to the CPU count; `JOBS=1` runs everything serially. About 80 minutes on 16
CPUs (2026-11-13), of which the compiled corpus is 42 and pytest 24.
Tests must not depend on their order or on running alone: one that does passes serially and
fails on a worker.

So the full set is not run per step (the author's decision, 2026-11-13, tightened 2026-12-23:
the conformance corpus and the whole test suite run once a day, by CI, and not per batch;
`docs/DECISIONS.md`). Per
step: the new or changed case on the legs it should pass; the test modules of the area touched;
`make lint` (and a cold mypy on a new case) and `make verify`; `make bella-lint` when a case was added or its header
changed (a use the linter finds and the header does not declare fails it, and a test with it); `python tools/missing_names.py` when
a name was added, and then also the tests that hold a stop by name, since one of them may have
held this one (`pytest pipeline/tests -k "stops or refused or absent or stop or lacks"`, about four
minutes); `make targets-compiled` when the runtime changed. A new case joins a baseline on
the strength of its own run. CI runs the smoke job on a push and the full check every night on
main's head (02:00 UTC; also on demand, "Run workflow"; a pull request runs the smoke job only; each as parts side by
side since 2026-12-24, a hosted runner's job ending after six hours); a green night
moves the tag `nightly-green` to the commit it checked. Before starting work, read the last
night's result (`gh run list --workflow ci.yml --event schedule --limit 3`): a red night is fixed
first, by focused runs over that day's commits. A gate claim ("all six targets agree") still gets
a full run before it is made.

On a developer machine run them through uv (`uv sync --extra dev` once, then `uv run make test`):
the project requires uv 0.13.6 and uses only uv-managed interpreters, so `.venv` holds the same
CPython 3.15.2 build as the image and Python-side runs are pinned. The image stays the
reference for C++ results (vanilla GCC 16.2.0; a distro GCC may differ).

Without pytest, every test module runs directly: `python3 -m refmodel.tests.test_cases`,
`python3 -m pipeline.tests.test_frontend_eval1`, `python3 -m validation.tests.test_certificates`,
`python3 tools/tests/test_closure.py`.

## Conventions

* Python 3.15 for the compiler's own code (its L0 is the host `ast`, so it runs on the reference
  minor only), typed, `ruff` clean (`pyproject.toml`); the dialect
  rules (annotations everywhere, no `Any`, no `eval`) apply to `conformance/cases` and
  `pipeline/examples`, which are dialect programs.
* C++26 on GCC only; `__int128` and `__builtin_*_overflow` are allowed (GCC-only project).
* Names: `bella.toml` (project policy), `bella-lint` (the dialect linter: `python -m tools.bella_lint`),
  `bella-plugin-<name>` (intent plugins). The spec calls deviations D-nn, exclusions E-nn,
  conformance clauses C-<section>-<nn>.
* Commit messages name the clause or finding they address (`C-3-05`, `round-3/finding-2`).

## Where to start

`TODO.md` lists Gate 0's first increment in dependency order. The programs the compiler is
being built for are under `targets/` (`docs/targets.md` says which comes first and why: the
easy three, `cli_easy_slugs` first). Task 1 (the closure on 3.15.2) is done; `make closure` runs pinned under `uv run` or in the image (`docker build -t bella .`),
and a manifest change is committed with the `closure.lock.json` it produces. Tasks 2-5 can
start on any developer machine with `--allow-unpinned`.
