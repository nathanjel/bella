# Bella -- developer entry points. Everything here also runs inside the Docker image.
# the project venv when there is one (developer machine), else the image's /opt/venv python3
PY      ?= $(if $(wildcard .venv/bin/python),.venv/bin/python,python3)
CXX     ?= g++
CXXSTD  ?= c++26
RUNNER  ?= $(PY) {case}
# Parallelism: `make check` runs the two closure steps first (they write the locks the others
# read), then every other step at once (`make checks`), each step's output kept together; inside
# a step, pytest (pytest-xdist), the conformance harness, the target runner and the slice spread
# their work over BELLA_JOBS workers. JOBS=1 gives the old serial run.
JOBS    ?= $(shell nproc 2>/dev/null || echo 4)
export BELLA_JOBS ?= $(JOBS)
XDIST    = $(shell $(PY) -c "import xdist" 2>/dev/null && echo "-n $(JOBS)")
CHECKS   = lint test verify probes slice int-test float-diff object-test targets-check staging-check \
           eval1-corpus eval2-corpus compiled-corpus targets-eval1 targets-eval2 targets-eval1-async targets-eval2-async targets-compiled

.PHONY: conformance-tables help prune-builds test checks-rest selftest closure record verify check-conformance probes slice emitted-text int-test float-diff object-test \
        object-test-lockstep object-test-sanitized object-test-reentrancy targets-record targets-check targets-closure \
        staging-check eval1-corpus eval2-corpus compiled-corpus targets-eval1 targets-eval2 targets-compiled lint bella-lint check checks clean \
        targets-eval1-async targets-eval2-async bench

help:
	@echo "make test              pytest (refmodel, pipeline, validation, tools) + refmodel self-check"
	@echo "make closure           phase-1 import closure vs manifest.toml  -> closure.lock.json"
	@echo "make record            record conformance expectations under the pinned CPython"
	@echo "make conformance-tables  regenerate the conformance tables in docs/"
	@echo "make verify            the pinned CPython must reproduce every recorded expectation"
	@echo "make check-conformance run the corpus through RUNNER and compare with expected/"
	@echo "make probes            compile the C++26 feature probes       -> toolchain-probes.md"
	@echo "make slice             the toy end-to-end slice: python == eval1 == emitted C++"
	@echo "make emitted-text      replay ARCHIVE=... (ACTION=save or check for fresh oracle inputs)"
	@echo "make int-test          differential test of runtime/include/bella/int.hpp vs CPython"
	@echo "make float-diff        libstdc++ to_chars/from_chars vs CPython's float digits (FLOAT_CASES=3000000 on a GCC bump)"
	@echo "make object-test       object.hpp against the reference model and CPython in lockstep (also under ASan/UBSan)"
	@echo "make targets-record    record the target programs under the pinned CPython -> targets/expected/"
	@echo "make targets-check     re-run the targets (two hash seeds) and compare; TARGET_RUNNER= for compiled binaries"
	@echo "make staging-check     the staging prototype: dry-run determinism, the P1 corpus and targets under the replay"
	@echo "make eval1-corpus      the conformance corpus under eval1: no case of conformance/eval1-baseline.txt may regress"
	@echo "make eval2-corpus      the corpus through L2 (to-anf, lifetimes, wf2) under eval2; conformance/eval2-baseline.txt"
	@echo "make compiled-corpus   the corpus compiled through L2 into C++ (pipeline/build.py); conformance/evalc-baseline.txt"
	@echo "make targets-eval1     the easy three under eval1, each with its whole closure lowered (the gates' second leg)"
	@echo "make targets-eval2     the easy three through L2 under eval2, each with its whole closure"
	@echo "make targets-eval1-async  both async targets under eval1 with closure locks and both hash seeds"
	@echo "make targets-eval2-async  both async targets under eval2 with closure locks, both hash seeds and type checks"
	@echo "make targets-compiled  the compiled binaries against the recordings (all eight: gates 1a.1 to 1a.3, the tricky three, the async gate's two)"
	@echo "make targets-closure   each target's closure and the phase-1 increments -> targets/closure*"
	@echo "make lint              ruff and mypy, and the dialect programs under strict mypy (keep them clean)"
	@echo "make check             everything above (what CI runs): the closures, then the rest at once (JOBS=$(JOBS))"
	@echo "make checks            everything above but the two closures, at once (make -j$(JOBS))"
	@echo "make checks-rest       the checks but the tests and the compiled corpus (CI's third part; BELLA_TEST_SHARD=k/n make test is a part of the tests)"
	@echo "make bella-lint        check case declarations and target drivers with the dialect linter"

test:
	@if $(PY) -c "import pytest" 2>/dev/null; then $(PY) -m pytest $(XDIST); else \
	  echo "pytest not installed: running the test modules directly"; \
	  $(PY) tools/tests/test_closure.py && $(PY) tools/tests/test_scope.py && $(PY) tools/tests/test_shims.py && $(PY) -m refmodel.tests.test_cases && \
	  $(PY) -m pipeline.tests.test_frontend_eval1 && $(PY) -m validation.tests.test_certificates; fi
	$(PY) -m refmodel.selftest --iterations 3000

selftest:
	$(PY) -m refmodel.selftest --iterations 20000

closure:
	$(PY) tools/closure.py --manifest manifest.toml --out closure.lock.json

eval1-corpus:
	$(PY) tools/eval1_corpus.py

eval2-corpus:
	$(PY) tools/eval1_corpus.py --level 2

compiled-corpus:
	$(PY) tools/eval1_corpus.py --level c

EVAL1_RUNNER = $(shell $(PY) -c "import sys; print(sys.executable)") -P $(CURDIR)/pipeline/l1/run.py --modules closure --lock closure/{name}.lock.json {driver} {argv}
targets-eval1:
	$(PY) targets/run_targets.py check --target cli_easy_slugs --target service_easy_tokens --target data_easy_sales \
	  --runner "$(EVAL1_RUNNER)"

EVAL2_RUNNER = $(subst /l1/run.py,/l2/run.py,$(EVAL1_RUNNER))
# the easy three's drivers are typed and held to their types: eval2's checking mode stops at a value outside the oracle's type
# (phase 2's C1; the corpus's places are eval2-corpus's census)
targets-eval2:
	BELLA_CHECK_TYPES=1 $(PY) targets/run_targets.py check --target cli_easy_slugs --target service_easy_tokens --target data_easy_sales \
	  --runner "$(EVAL2_RUNNER)"

# Allow for lowering the full asyncio closure on a shared runner (A212-11).
ASYNC_TARGETS = --target async_easy_orders --target async_tricky_echo
targets-eval1-async:
	BELLA_TARGET_TIMEOUT=$(or $(BELLA_TARGET_TIMEOUT),3600) $(PY) targets/run_targets.py check $(ASYNC_TARGETS) \
	  --runner "$(EVAL1_RUNNER)"

targets-eval2-async:
	BELLA_TARGET_TIMEOUT=$(or $(BELLA_TARGET_TIMEOUT),3600) BELLA_CHECK_TYPES=1 $(PY) targets/run_targets.py check $(ASYNC_TARGETS) \
	  --runner "$(EVAL2_RUNNER)"

# the compiled binaries (the gates' third leg): pipeline/build.py builds each driver once (cached) and runs it; all the targets
# (the easy three by 2026-11-08; data_tricky_toml 2026-11-09, service_tricky_markdown and cli_tricky_check 2026-11-10)
COMPILED_RUNNER = $(shell $(PY) -c "import sys; print(sys.executable)") -P $(CURDIR)/pipeline/build.py --run {driver} {argv}
targets-compiled:
	$(PY) targets/run_targets.py check --runner "$(COMPILED_RUNNER)"

# phase 2's benchmark set (design section 11, the gate): the seven work rows, a program that does nothing and the six targets,
# CPython against the compiled program, compared with the boxed baseline at phase 1's close. BENCH_SYSTEMS=cpython,compiled,nuitka
# adds Nuitka's times as a reference (an environment of its own: tools/bench.py says how). Not part of `make check`: times on
# a shared host are noisy, and a gate claim is measured on a quiet machine
BENCH_SYSTEMS ?= cpython,compiled
bench:
	$(PY) tools/bench.py --systems $(BENCH_SYSTEMS) --against bench/baseline-phase1.json

staging-check:
	$(PY) pipeline/staging/check.py

record:
	$(PY) conformance/harness.py record

conformance-tables:
	$(PY) tools/render_conformance.py

verify:
	$(PY) tools/render_conformance.py --check
	$(PY) conformance/harness.py verify
	$(PY) tools/cpython_names.py --check
	$(PY) tools/opcode_tables.py --check
	$(PY) tools/bootstrap_frames.py --check

check-conformance:
	$(PY) conformance/harness.py check --runner "$(RUNNER)"

probes:
	$(PY) tools/probe_toolchain.py --cxx $(CXX) --std $(CXXSTD) --out toolchain-probes.md

ACTION ?= replay
emitted-text:
	@test -n "$(ARCHIVE)" || { echo "set ARCHIVE=path.zip"; exit 2; }
	PYTHONHASHSEED=0 $(PY) tools/emitted_text.py $(ACTION) "$(ARCHIVE)"

slice:
	$(PY) -m pipeline.slice --cxx $(CXX) --std $(CXXSTD) pipeline/examples/*.py

int-test:
	$(PY) runtime/tests/int_differential.py --cxx $(CXX) --std $(CXXSTD) --cases 2000

object-test: object-test-lockstep object-test-sanitized object-test-reentrancy object-test-state

object-test-lockstep:
	$(PY) runtime/tests/object_differential.py --cxx $(CXX) --std $(CXXSTD) --iterations 3000
	$(PY) runtime/tests/object_differential.py --cxx $(CXX) --std $(CXXSTD) --iterations 3000 --cycles

object-test-sanitized:
	$(PY) runtime/tests/object_differential.py --cxx $(CXX) --std $(CXXSTD) --iterations 1000 --sanitize
	$(PY) runtime/tests/object_differential.py --cxx $(CXX) --std $(CXXSTD) --iterations 1000 --sanitize --cycles

object-test-reentrancy:
	@mkdir -p build/object-test
	$(CXX) -std=$(CXXSTD) -O1 -g -fsanitize=address,undefined -fno-sanitize-recover=undefined -fno-omit-frame-pointer \
	    -Iruntime/include runtime/tests/object_reentrancy.cpp -o build/object-test/reentrancy
	$(PY) runtime/tests/object_reentrancy.py > build/object-test/reentrancy.cpython
	ASAN_OPTIONS=detect_leaks=0 build/object-test/reentrancy > build/object-test/reentrancy.header
	diff build/object-test/reentrancy.cpython build/object-test/reentrancy.header
	@echo "object.hpp: user code emptying the class it runs from: header == CPython (ASan, UBSan)"

object-test-state:
	@mkdir -p build/object-test
	$(CXX) -std=$(CXXSTD) -O1 -g -fsanitize=address,undefined -fno-sanitize-recover=undefined -fno-omit-frame-pointer \
	    -Iruntime/include runtime/tests/object_state.cpp -o build/object-test/state
	$(PY) runtime/tests/object_state.py > build/object-test/state.model
	ASAN_OPTIONS=detect_leaks=0 build/object-test/state > build/object-test/state.header
	diff build/object-test/state.model build/object-test/state.header
	@echo "object.hpp: a built-in type's fields that have no name: header == model (ASan, UBSan)"

FLOAT_CASES ?= 300000
float-diff:
	$(PY) runtime/tests/float_differential.py --cxx $(CXX) --std $(CXXSTD) --cases $(FLOAT_CASES)

targets-record:
	$(PY) targets/run_targets.py record

targets-check:
	$(PY) targets/run_targets.py check $(if $(TARGET_RUNNER),--runner "$(TARGET_RUNNER)",)

targets-closure:
	$(PY) tools/closure.py --all-targets

# Every test builds from a fresh temporary path, so nothing replaces its program: a run of `make check`
# left about 20 GB here. All of it is derived, and comes back when a build needs it.
prune-builds:
	@find build/compiled -mindepth 1 -maxdepth 1 -type d -name '*-*' -mmin +1440 -exec rm -rf {} + 2>/dev/null || true
	@find build/compiled/units -type f -mtime +7 -delete 2>/dev/null || true
	@find build/compiled/members -type f -mtime +7 -delete 2>/dev/null || true
	@find build/compiled/preludes -mindepth 1 -maxdepth 1 -type d -mtime +7 -exec rm -rf {} + 2>/dev/null || true

bella-lint:
	$(PY) -m tools.bella_lint.gate

# Ruff reads UTF-8 only. Check the Latin-1 case under its own name after decoding.
ENCODED_CASE = conformance/cases/C-3-140_source_encoding.py
lint:
	$(PY) -c 'import sys, tokenize; sys.stdout.write(tokenize.open(sys.argv[1]).read())' $(ENCODED_CASE) | $(PY) -m ruff check --stdin-filename $(ENCODED_CASE) -
	$(PY) -m ruff check . && $(PY) -m mypy
	# dialect programs: the input contract of design section 2 (strict, no explicit Any)
	$(PY) -m mypy --disallow-any-explicit conformance/cases pipeline/examples bench
	# the target drivers too; the vendored libraries they import are read, not reported
	MYPYPATH=targets/vendor $(PY) -m mypy --disallow-any-explicit --follow-imports=silent targets/drivers

check:
	$(MAKE) --no-print-directory prune-builds
	$(MAKE) --no-print-directory closure
	$(MAKE) --no-print-directory targets-closure
	$(MAKE) --no-print-directory -j$(JOBS) --output-sync=target checks

checks: $(CHECKS)

# CI runs the checks as jobs side by side (a hosted runner ends a job after six hours): the tests in parts
# (BELLA_TEST_SHARD=k/n make test; conftest.py), the compiled corpus, and the rest
checks-rest: $(filter-out test compiled-corpus,$(CHECKS))

clean:
	rm -rf build runtime/build pipeline/examples/out/*.bin .pytest_cache .hypothesis
	find . -name __pycache__ -type d -prune -exec rm -rf {} +
