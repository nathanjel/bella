# Packet A · 1a starts now

## 1a · Preserve the source of each read

**Goal**  
Give the Python reference model an immutable record of a small execution that can be replayed without guessing what a read observed. Distinguish missing evidence from evidence that contradicts the record. Freeze the types, decoder and verdict interface that the publication test will use next.

**Ready now.** The four intake reports are available and the reservations below satisfy the only initial dependency. No other session can run beside 1a. The same engineer can continue to 1b when 1a passes, but the two sessions write the same files. No author answer or C++ work is needed.

**Inputs.** In [CONTRACT.md](CONTRACT.md) use “The thread rule · D-81 [73]”, “1 · Finite history decision procedure” (especially steps 1, 4, 6 and 8), “Closed fixture modes and rejection witnesses”, “3 · Handoffs and lifecycle” and “4 · Death and collection”. The model is a checker for a supplied finite history. Its verdict never gives permission to run product threads. See `refmodel/objects.py` for current object identities and ownership and `refmodel/tests/test_table.py` for the standalone test convention. Use the repository root and its pinned CPython 3.15.2 environment for all commands in this hand-out. These commands are for the implementation sessions.

**Files in order.** Create `refmodel/tests/test_threads_a_publish.py` first. After the first test, put the schema and decoder in `refmodel/histories.py`, re-export the public interface from `refmodel/objects.py` and keep additional control regressions in `refmodel/tests/test_history_controls.py`. Model changes and multi-seed checks precede any header. No packet A session writes a header. Leave conformance cases, existing lifetime and lookup behavior, runtime, pipeline, validation, registries, baselines and expectations alone. Do not implement the release checker, order search, native synchronization or a scheduler here.

### First failure

Write `test_source_required` against a permissive **test-local** decoder. Use a raw mapping so deletion is representable before typed construction. Make the baseline read the fixture and accept a known version and payload without looking at the source. Supply a closed, single-reader fixture with a declared initial binding `x=7` on root R at version V0, initialization source S0, and a read by live generation G returning 7 from S0 at V0. Give the read an event ID and interval, bind mode, target, variant and epoch, and finish with the same graph and no obligations. Use a literal CPython binding and read as the value control. S0 is a recorded identity, never inferred from 7.

1. Assert that the complete input passes.
2. Copy the record and delete **only** the read’s source field. Assert `HELD` naming the read and missing source. Run the command below now. It must fail at this assertion because the baseline returned `VALID`. A missing module, constructor exception or rejected positive is a broken setup.
3. Independently substitute a well-typed but undeclared S9. Require `INVALID` naming the fabricated source. Replace the permissive decoder with the model entry point. Keep all three assertions in the permanent test.

```sh
.venv/bin/python -m pytest -q refmodel/tests/test_threads_a_publish.py::test_source_required
```

### Implementation and handoff

* Freeze distinct immutable ID types for Generation, Epoch, Resource, Root, Version, Source, Event, Edge, Claim, Reservation and Grant. Check that equal numeric payloads in different domains cannot substitute. Freeze nested collections too. Preserve an explicit missing field at the raw boundary. Return a result with verdict, reason and offending event or live obligations. A demonstrated contradiction wins over missing evidence. A consistent but unproved record is HELD. A completed classified witness is VALID. A feasible classified prefix is PREFIX with each outstanding phase and owner. An overdue unpaid debit is INVALID.
* Round-trip the initial and final graphs, alias classes, versioned roots, resources, strong edges, weak phases, owners, pending debits, grants and external inputs. Bind fixture, mode, evidence digest, allowed exceptions and branch evidence, target and build variant before replay. Record generation, epoch, sequence and program order, invocation bounds, phase and substep, operation, arguments, dependencies, cause, actual source, versions before and after, results or exception site, arguments, context and chain, ownership changes, cleanup and completion. Preserve poll units, counters, resets, requests, service and cut domains. Empty domains are explicit.
* Keep issue, local forwarding and whole publication distinct. Round-trip a pending store and an own read of its version without inventing publication before that read. Do not decide cross-root visibility. Round-trip another record with a live wait, checking its owner and phase, and one with an owned error. Check immutability and equality after decoding. Refuse silent defaults for required evidence.
* Freeze the following **model signatures** as a typed protocol. They describe future transitions. No operating-system calls or transition engines belong here.

```text
admit(Generation, Epoch) -> Active | Refused
detach(Active, Roots, Epoch) -> Ticket
return_from_native(Ticket, Epoch) -> Active | Quarantined
prepare(Active, Resource, Deadline) -> Wait
arm(Wait) -> Armed | Outcome
grant(Wait, Grant, Event) -> Outcome | Compensate
cancel(Wait, Reason, Event) -> Outcome | AlreadyGranted
claim(Active, tuple[Root,...]) -> Claim
validate(Claim, tuple[Version,...], tuple[Source,...]) -> Validated | Retry
take(Validated, Edge) -> Owned
abort(Claim) -> Released
writer_prepare(Active, tuple[Root,...], tuple[Owned,...]) -> Reservation | Error
publish(Reservation, tuple[Version,...]) -> Commit | Retry
retire(Commit, tuple[Edge,...]) -> Paid
transfer(Generation, Generation, Owned | Error) -> Receipt
cleanup(Active, tuple[Edge,...]) -> Clean
terminal(Clean, Event) -> Notification
synthetic(Generation, Event) -> Notification
```

A ticket publishes roots and consumes Active until return. A wait keeps its resource, generation, attempt and absolute monotonic deadline or None across retries. Arm preserves that wait. An outcome names its event, reason (grant, timeout, interruption, cancellation or shutdown) and any grant, matched once even before parking. Validation retains claims through take or abort. A retry takes no ownership. Failed preparation or publication restores inputs to the owner. A commit transfers inputs once and names displaced debits. Owned pairs a live edge with a generation. Error retains the owned exception, site and chain. Transfer yields one receipt for one owned result or error. Synthetic notification carries no cleanup proof.

**Acceptance.** Rerun the first command and run the following. All must exit zero with the model predicate installed. Report the first failing assertion, final verdicts, schema names, changed files and seed results to 1b. Leave any unproved product path closed.

```sh
.venv/bin/python -m pytest -q refmodel/tests/test_threads_a_publish.py
.venv/bin/python -m refmodel.tests.test_threads_a_publish
.venv/bin/python -m refmodel.selftest --seed 0
.venv/bin/python -m refmodel.selftest --seed 1
.venv/bin/python -m refmodel.selftest --seed 20261031
make lint
make verify
```

## Reservations and dispatch boundary

These are packet-local reservations for the inspected checkout. No file in the table has been created by this plan. The highest existing case numbers in `conformance/cases/` are 7-145 and 9-30. Use the next numbers, leaving earlier gaps alone. The 18 `refmodel/tests/test_*.py` modules use named tests without a common number sequence. Reserve the exact module and function pairs below, using the session IDs as keys. Earlier async review proposals mention C-7-146 and C-9-31 (2026-12-25 study, lines 265 and 257). Neither exists in the case tree. Coordinate those proposals with the integrator before landing any cases against a changed tree. Never reuse an occupied ID.

|Session|Prerequisite|Case reserved under conformance/cases|Test reserved under refmodel/tests|
|---|---|---|---|
|1a|Reservation here|Model only|`test_threads_a_publish.py::test_source_required`|
|1b|1a accepted|`C-7-146_publish.py`|`test_threads_a_publish.py::test_foreign_release_publishes_reply`|
|3a|1b merged|Model only|`test_threads_a_order.py::test_same_dict_cycle`|
|2a|1b merged|`C-9-31_foreign_last.py`|`test_threads_a_last.py::test_deleting_worker_pays`|
|6a|1b merged|Model only|`test_threads_a_handle.py::test_synthetic_is_live`|

**End of current dispatch.** Only 1a has its prerequisites at the start. The four briefs below are held for the indicated handoffs. After 1b the independent fourth lane is 9a, which owns `validation/` files. After 1b, use PACKET-A step 9 and its evidence requirements for 9a's symbol mapping and independent required-edge check under `validation/`.

## 1b · Held until 1a passes · Publish a reply by foreign unlock

**Goal**  
Prove that a successful start carries the parent’s initialized data into the worker. Show that the worker can publish a reply by releasing a primitive lock acquired by its parent. Distinguish that reply from a later write observed after real termination.

**Inputs.** Use “1 · Finite history decision procedure”, “Closed fixture modes and rejection witnesses”, “Ten worked histories” (+5 and −3) and “3 · Handoffs and lifecycle” in [CONTRACT.md](CONTRACT.md). Use the schema exported through `refmodel/objects.py` and the launch and lock portions of `val/core/handoff.py` lines 11–36 and `val/core/handoff.out` lines 1–2. No simultaneous packet session. Finish and freeze this interface before 3a, 2a, 6a or 9a begins.

**Files and first failure.** Create the annotated `conformance/cases/C-7-146_publish.py` first (clause C-7-146, spec section 7, status P2+, source the start and primitive-lock rules). Run the pin commands below before implementation. Parent acquires the primitive lock, installs `('parent',7)` and the shared list `[3,5]`, then starts one child. Child verifies contents and identity, appends `('reply',8)` using the sum, releases that lock and waits on go. Parent reacquires and explicitly reads the box while the worker is alive, checks that both live ident and native ID differ, then sets go. Child appends `('end',11)` and exits. Parent joins, reads the end and verifies the child is dead. Ensure failure cleanup unblocks the child. Print only structured values and relationships. Add no child-ready signal or sleep.

Then extend `refmodel/tests/test_threads_a_publish.py` with `test_foreign_release_publishes_reply`. A test-local reader using only the schema accepts the real history. At the parent's post-acquire read, substitute the child's earlier observation of the installed box, keeping its matching version, source, payload and result and leaving the actual unlock and successful grant intact. It must still decode. The first run fails because the reader accepts this stale observation instead of returning INVALID for publication. In separate records change the publishing resource and the generation. Require distinct resource and generation failures.

**Implementation.** Replace the reader with `check_publish` implemented in `refmodel/histories.py` and re-exported by `refmodel/objects.py`. Check the fixed launch, identity, release, grant, parent read and actual join causes in order. Accept the complete positive, reject each wrong cause and stale read by name, hold a missing required source. Leave general handoff matching to step 5. No headers, product start, runtime, scheduler, baseline, register, hand-edited expectation or shared table change.

**Commands.** Run the first two before model work and the third before and after the predicate. Require identical successful case output in both environments, no stderr and all final checks green. Hand the frozen model and outputs to the integrator.

```sh
TZ=UTC LANG=C COLUMNS=80 PYTHONHASHSEED=0 .venv/bin/python -P -s conformance/cases/C-7-146_publish.py
TZ=Europe/Warsaw LANG=C.UTF-8 COLUMNS=120 PYTHONHASHSEED=0 .venv/bin/python -P -s conformance/cases/C-7-146_publish.py
.venv/bin/python -m pytest -q refmodel/tests/test_threads_a_publish.py::test_foreign_release_publishes_reply
.venv/bin/python -m pytest -q refmodel/tests/test_threads_a_publish.py
.venv/bin/python -m mypy --no-incremental --disallow-any-explicit conformance/cases/C-7-146_publish.py
.venv/bin/python -m refmodel.selftest --seed 0
.venv/bin/python -m refmodel.selftest --seed 1
.venv/bin/python -m refmodel.selftest --seed 20261031
```

## 3a · Held until 1b merges · Order accesses on one root

**Goal**  
Replay each read against the last preceding state of its backing object. Show why two keys of one dictionary cannot both return the initial values in the cross-read example. Keep the two separate module projections feasible for the later visibility check.

**Inputs.** Read “The thread rule · D-81 [73]”, “1 · Finite history decision procedure” (steps 3–6 and 8), “Closed fixture modes and rejection witnesses” (C3) and “Ten worked histories” (+1 and −1) in [CONTRACT.md](CONTRACT.md). Use the frozen 1b records, `val/a253/pin.jsonl:3` and the same-dictionary control in `val/a253/more.py` and `more.out`. Both-old is a model witness for distinct roots, regardless of observed frequencies. May run with 2a, 6a and 9a on separate copies of the 1b base.

**Files and first failure.** Create `refmodel/tests/test_threads_a_order.py` with `test_same_dict_cycle`. From x=y=0 use A writing x=1 then reading y and B writing y=1 then reading x. Fix both read sources at initialization. A test-local per-key reader first accepts distinct modules. Change only the backing to one shared dictionary, keeping valid initialization sources. The reader still accepts both old. The first command must fail at the expected INVALID for the root-order cycle.

**Implementation.** Create only `refmodel/thread_order.py` next. Implement the root replay part of `accepts_order`. Canonicalize aliases, enumerate orders from initialization with **within-root program order**, replay mutations and their versions and check each fixed read source. One dictionary forces `Wx < Ry < Wy < Rx < Wx`. Accept 01, 10 and 11 on one root. For separate modules show the two feasible projections explicitly. In one thread write 7 twice then read 7. Require the second source, reject the first and an invented third for distinct reasons and hold omission naming the source. Keep the positive and all negatives against the real predicate.

**Limits and acceptance.** No edits to `objects.py`, other steps, cases, headers, runtime, registry or expectations. General happens-before and anti-invention follow in 3b. The full visibility and forwarding verdict belongs to 3c. Run the first command again and the module. Both must pass. Report the two projections and the cycle, without granting global admission.

```sh
.venv/bin/python -m pytest -q refmodel/tests/test_threads_a_order.py::test_same_dict_cycle
.venv/bin/python -m pytest -q refmodel/tests/test_threads_a_order.py
.venv/bin/python -m ruff check refmodel/tests/test_threads_a_order.py refmodel/thread_order.py
.venv/bin/python -m mypy refmodel/tests/test_threads_a_order.py refmodel/thread_order.py
```

## 2a · Held until 1b merges · Charge disposal to the deleting worker

**Goal**  
Check that the worker deleting the last strong edge pays its debit exactly once. Require synchronous destruction followed by dead weak callbacks in newest-first order. Establish that the next worker statement sees a dead target before real completion.

**Inputs.** Read “1 · Finite history decision procedure”, “Closed fixture modes and rejection witnesses” (Last), “3 · Handoffs and lifecycle” and “4 · Death and collection” in [CONTRACT.md](CONTRACT.md). Use the merged 1b records and `val/core/handoff.py` lines 16–27 with `val/core/handoff.out` line 2. Compare the separate clear and thread-local cleanup control in `val/a217/intake/z/cases.py:263–287` and `results.jsonl` record 8. May run with 3a, 6a and 9a. Only 2a extends `objects.py` in this wave, through the integrator.

**Files and first failure.** Create the annotated `conformance/cases/C-9-31_foreign_last.py` first (clause C-9-31, spec section 9, status P2+, source the last acyclic release rule). Store a fresh marker directly in a list. Retain only a plain weak handle and two live callback handles, older registered first. Avoid strong captures. Worker records before, performs `del sole[0]` and checks the plain weak handle in the next statement. Join and print ordered tags and booleans. Require before, destructor on worker, newer then older callback both on worker with dead target, successor dead and joined worker no longer live. Run both pin commands before model work.

Create `refmodel/tests/test_threads_a_last.py` with `test_deleting_worker_pays`. A test-local phase-only reader accepts the positive. Move only the destructor’s executing generation to the creator. The first assertion of INVALID for wrong payer must fail because phase order still passes. Separately move a callback before destruction and require the phase error.

**Implementation.** Extend `refmodel/objects.py` with `check_last`, using the frozen types and existing Heap, decref, _dealloc and RefWeak conventions. Link removal, unique debit, zero and disposal by edge ID and actual generation. Reject a duplicated payment or one postponed to the creator. Replay the AZ clear control separately, keeping its local cleanup after successor. No W1 delay, speculative hold, biased counter, new collector rule, scheduler, runtime header, product start, table, baseline or edited golden.

**Commands.** Require identical successful case output, no stderr, the expected initial model failure and then green rerun, module, typing and seed checks. Hand off the debit and event order with the two case outputs.

```sh
TZ=UTC LANG=C COLUMNS=80 PYTHONHASHSEED=0 .venv/bin/python -P -s conformance/cases/C-9-31_foreign_last.py
TZ=Europe/Warsaw LANG=C.UTF-8 COLUMNS=120 PYTHONHASHSEED=0 .venv/bin/python -P -s conformance/cases/C-9-31_foreign_last.py
.venv/bin/python -m pytest -q refmodel/tests/test_threads_a_last.py::test_deleting_worker_pays
.venv/bin/python -m pytest -q refmodel/tests/test_threads_a_last.py
.venv/bin/python -m mypy --no-incremental --disallow-any-explicit conformance/cases/C-9-31_foreign_last.py
.venv/bin/python -m refmodel.selftest --seed 0
.venv/bin/python -m refmodel.selftest --seed 1
.venv/bin/python -m refmodel.selftest --seed 20261031
```

## 6a · Held until 1b merges · Separate a synthetic join from worker exit

**Goal**  
Model a private handle that reports done while its worker remains live. Reserve cleanup publication for actual termination. Keep the native join right and ownership attached to the original generation through identifier reuse.

**Inputs.** Read “1 · Finite history decision procedure”, “Closed fixture modes and rejection witnesses” (Handle) and “3 · Handoffs and lifecycle” in [CONTRACT.md](CONTRACT.md). Use the frozen 1b records. Transcribe the synthetic example from `val/a217/intake/z/cases.py:37–70` and `results.jsonl` record 1. Inspect `runtime/prelude/_thread.py:424,443,450` read-only. May run beside 2a, 3a and 9a.

**Files and first failure.** Create `refmodel/tests/test_threads_a_handle.py` with `test_synthetic_is_live`. The good record goes from ready and live to `_set_done()`, join returning None and done true. Before go the worker remains in the exception map, leaving and go are both false, and the Linux task is present where observable. A test-local signal-only reader accepts it. Add only a reclaim at this join. The first run must fail because that reader still accepts the record where the test requires INVALID for premature reclaim.

**Implementation.** Create `refmodel/thread_handle.py` with `check_handle`. Match join cause and generation. After go require leaving, worker cleanup, map removal, observed task disappearance where supported, exit and rejoin. Distinguish the exception map from the active Thread map. Model the native join or detach right explicitly. Reject publishing future cleanup at the synthetic join, consuming the right twice and live self-join. After actual exit simulate a new generation with the same ident joining the old handle while remaining live. Accept that join and reject transferred ownership. Record a distinct reason for each failure. Require no real recycling or numeric ID comparison as a substitute for generation identity.

**Limits and acceptance.** Leave `objects.py`, cases, native handles, prelude, runtime headers, shutdown, registries and expectations alone. Run the first command before implementation and again after replacing the reader. Require all commands green at handoff and identify which observations came from Linux and which transitions were simulated.

```sh
.venv/bin/python -m pytest -q refmodel/tests/test_threads_a_handle.py::test_synthetic_is_live
.venv/bin/python -m pytest -q refmodel/tests/test_threads_a_handle.py
.venv/bin/python -m ruff check refmodel/tests/test_threads_a_handle.py refmodel/thread_handle.py
.venv/bin/python -m mypy refmodel/tests/test_threads_a_handle.py refmodel/thread_handle.py
```

## Integration of the held briefs

The integrator or the assigned case worker generates each new pin record (conformance/expected/C-7-146_publish.json, conformance/expected/C-9-31_foreign_last.json) with the pinned CPython harness after checking the case output, and only the integrator updates shared tables. Run the corresponding pair only for a new case after checking its output. Never overwrite an existing expectation to fix a mismatch. For each integration run the applicable checks below, including the seed checks in 1a before downstream use. Capture the precise first failure, passing module, changed files, actual time and pending legs. Mark positive eval1, eval2 and compiled thread execution pending for later closure and replay. Ordinary product starts must still stop with status 70. No packet A verdict authorizes a header or product change.

```sh
.venv/bin/python conformance/harness.py record --filter C-7-146_publish.py
.venv/bin/python conformance/harness.py verify --filter C-7-146_publish.py
.venv/bin/python conformance/harness.py record --filter C-9-31_foreign_last.py
.venv/bin/python conformance/harness.py verify --filter C-9-31_foreign_last.py
make conformance-tables
make bella-lint
make lint
make verify
```
