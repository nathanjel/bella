| Session | A272 findings and disposition | Sweep vs 69c90589 | Generated guard | Case or handoff | Decision |
|---|---|---|---|---|---|
| 3a | All four lifted | 9,078 moves explained | VALID checked both ways | — | **accept** |
| 2a | Entry and debt checks lifted. Duplicate still held | No moves | Survivors and totals checked | 120/120 match, late control differs | **hold** |
| 6a | Debt and authority checks lifted. Open calls miscounted | No moves | Survivors checked by class | Obligation implicit in step | **hold** |

# A275 · Independent review at 78c76f1e

Compared 02833672 (2a), 6942a39e (6a) and 78c76f1e (3a) with 69c90589. Read CLAUDE.md first. Offline, serial, bytecode and core dumps disabled, no builds. The decoder is outside the review. Read the contract, briefs, A272 report and programs, and the three repair accounts. Used the pinned venv from the repository root.

## Replay

`bash val/a275/replay.sh` runs the original sweep, probes and recount unchanged via `run.py` with `PYTHONHASHSEED=0 .venv/bin/python -P -s`. Separate working directories redirect the hardcoded relative output. Imports resolve to the baseline files extracted by git show under `old/` or the checkout under `now/`. Each has sweep.out, probes.out, recount.out and val/a272/results.tsv.gz. No changes to the archive. Every baseline was VALID with its own history in both runs. The baseline replay matched A272's decompressed archive line for line. `compare.py` checks the same ordered edit keys, including repeated labels, in both runs.

| Session | Bases | Edits | VALID before → now | INVALID before → now | HELD before → now | Raised before → now |
|---|---:|---:|---:|---:|---:|---:|
| 3a | 199 | 117,896 | 4,000 → 7,638 | 79,010 → 81,677 | 33,624 → 28,581 | 1,262 → 0 |
| 2a | 4 | 6,651 | 196 → 196 | 6,439 → 6,439 | 16 → 16 | 0 → 0 |
| 6a | 10 | 10,463 | 644 → 644 | 8,793 → 8,793 | 1,026 → 1,026 | 0 → 0 |

No PREFIX. All 4,840 previous successes survived. A272 recount checked all 8,478 current successes. No wrong VALID found in these edits. This is a finite comparison of typed predicates. For Last the independent fixture stays fixed. The projections alone grant no whole-program admission.

## C-9-31

`pins.py` and `pins.out` check CPython 3.15.2 with GIL. Each of the two pin commands ran 60 times serially, exit 0, empty stderr, one stdout across both, byte-equal including newline to the authoritative JSON.

```sh
TZ=UTC LANG=C COLUMNS=80 PYTHONHASHSEED=0 .venv/bin/python -P -s conformance/cases/C-9-31_foreign_last.py
TZ=Europe/Warsaw LANG=C.UTF-8 COLUMNS=120 PYTHONHASHSEED=0 .venv/bin/python -P -s conformance/cases/C-9-31_foreign_last.py
.venv/bin/python -m mypy --no-incremental --strict --warn-unreachable --disallow-any-explicit --follow-imports=silent --python-version 3.15 conformance/cases/C-9-31_foreign_last.py
```

Cold strict mypy passed (cache and temp directed here, `mypy.out`). Annotations, direct sole construction, retained weak handles and uncaptured target remain. The worker's next statement now logs entry, with the weak test one statement later. This lifts the timing finding in the form suggested by A272. Recorded first, then A272's `late.py` with the same tag before delayed_load, which releases the retained popped entry at the first weak load.

```text
['before', ('del', True), ('newer', True, True), ('older', True, True), 'successor', ('after', True)] False
['before', 'successor', ('del', True), ('newer', True, True), ('older', True, True), ('after', True)] False
```

**Residual blind spot.** Disconnecting weak links before `__del__`, then running `__del__` and calling newer and older, still prints the first line. §4 requires intact weak links through the finalizer's opportunity to resurrect. The destructor only inspects thread identity. `early.py` simulates that order by deferring the destructor's log action until the first callback sees the plain weak handle dead, before logging either callback. Only the log action is simulated here. CPython's disposal mechanism is unchanged.

## Every verdict change

[Full list, one row per move](moved.tsv) (9,078 data rows). The first column is the one-based line in each decompressed sweep and the A272 archive. Edit subscripts are zero-based. The last two columns give the answer for each record and the applicable 3a finding. “Yes by class” means the disposition asked for the check but did not enumerate that literal edit. No changes were outside those classes. Reasons or event locations alone moved on another 10,930 rows in 3a and 10 in 6a. All Last triples were unchanged. The ten Handle changes locate overdue debit 17 at E4 in place of generic wrong final debits.

| 3a edit | Count | Before → now | A272 request and independent check |
|---|---:|---|---|
| Huge Event | 792 | raised → VALID | Finding 1, renderable fresh name |
| Huge unread initial Source | 73 | raised → VALID | Finding 1, unused declaration, including sep01-2341 |
| Huge undeclared read Source | 397 | raised → INVALID | Finding 1, fabricated source |
| Fresh invocation | 2,773 | INVALID → VALID | Finding 2, unused in that generation |
| Non-live actor | 1,587 | HELD → INVALID | Finding 4 and disposition, absent from initial live set and no launch |
| Extra store | 792 | HELD → INVALID | Finding 3 by class, two V0 → V1 advances on the same backing |
| Initial version changed | 684 | HELD → INVALID | Finding 3 by class, store preimage precedes supplied initial version |
| PO −1 or 111 | 790 | HELD → INVALID | Finding 3 by class, forces occupied same-actor intervals out of order |
| Unknown insertion | 991 | HELD → INVALID | Finding 3 by class, G1 PO 99 at [0,0] after a known positive end, irrespective of log index |
| Final debit | 199 | HELD → INVALID | Finding 3, completed and past due |

`compare.py` also checks each original exception against its individual 111 control. The other 3a successes remain log swaps, fresh unreferenced event names, unused sources and feasible interval or tick changes. 2a retains 114 invocation names, 14 event names, 10 starts, 50 ends and 8 ticks. 6a retains 376, 76, 125, 47 and 20 respectively. No verdict moves in either. See `compare.out` and both recounts.

## Open-call representation

**Implicit in the open step.** The phase, actor and event are supplied explicitly. Listing that same obligation again in the final graph duplicates it. The field itself is present as the empty tuple for a lone open call. The text alone does not spell out the wire encoding. The bound control and the frozen examples resolve it.

* CONTRACT §1, lines 34 and 36, says “Pending calls at a recording boundary have an explicit phase and live obligations.” It specifies the **result** separately. “Return **VALID** for a completed, classified witness and **PREFIX** for an otherwise classified feasible partial execution with live obligations, listing their phases and owners.” Also, “A known contradiction takes precedence over missing evidence.”
* Closed fixture modes, lines 72 and 87, says “The following three model-only controls bind the complete fixture, graph and step data constructed in refmodel/tests/test_threads_a_publish.py at session 1a, with no hidden fields or other effects.” The live-wait row says “G1 waits on held lock 2, attempt 3, deadline 25, armed without response, optionally debit 4 due at tick 3 in both graphs. PREFIX lists armed and any debit with G1 and the event.”
* `test_threads_a_publish.py:31–32,202–218,235–239` supplies `obligations=()`, `phase="armed", end=None` and asserts `result.obligations == (wait,)` with `wait = h.Obligation("armed", G, READ)`. The optional debit adds a different obligation. `test_history_controls.py:263–291,302–309` pins the same empty tuple in the original wire record. Lines 338–340 add exactly one matching graph entry and require `"INVALID", "duplicate obligation at final.obligations[0]"`. The helper at lines 19–20 changes both graphs. The original positive alone already disproves a requirement for an explicit copy.
* The phase name differs for a join or observation. Nothing gives “pending” a second encoding or a different count. I apply the same convention to these typed calls. A272's explicit pending controls were therefore malformed. The described decoder rejection agrees with this precedent. The smaller change is local to the consuming predicates and their tests. No decoder change or new PREFIX classification.

`extra.py` and `extra.out` repeat the cuts with zero, one and two matching graph entries, and retry the entry faults with zero. These run directly on typed histories. I also ran the empty-tuple controls at 69c90589 (`implicit-old.out`). Last held even the contradicted entries, and Handle rejected even the clean entries as unfinished. Both original defects therefore reproduce without the extra obligation.

| Open step | Empty tuple today | One matching entry today | Two matching entries today |
|---|---|---|---|
| Last E14 join (AZ 8 E15 analogous) | HELD missing events[13].end | same HELD | same HELD |
| Handle E2 live | HELD missing live obligation at G1 po 0 | HELD missing live.end at G1 po 0 | INVALID duplicate live obligation |
| Handle E4 synthetic join | HELD missing join obligation at G1 po 2 | HELD missing join.end at G1 po 2 | INVALID duplicate join obligation |

With the empty tuple each call should hold by missing response. Either nonempty form should reject the duplicate. For these scripts §1 step 8 and the closed-row rule leave an otherwise consistent cut unclassified.

## Findings by predicate and disposition

`old/probes.out` and `now/probes.out` are the original paired runs. `extra.out` supplies other named examples and isolates faults in the open calls. In all three first-failure pairs the weak reader still returns VALID twice, the real reader VALID then INVALID.

### 3a · accepts_order

1. **Lifted.** `_number` (18–23) uses hexadecimal when decimal fails. E3 → `Event(10**5000)`, the full huge Root rename and an unused huge initial Source all give VALID. A huge undeclared read Source is INVALID at E3. The discarded candidate in sep01-2341 no longer needs a diagnostic string. The 1,262 former raises all give the same answer as their short controls.
2. **Lifted.** `_occupied` (334–390) checks actor and invocation independently of PO. In twice, 37 and descending call numbers are VALID. Reuse of 2 gives INVALID `wrong invocation` E3. All 2,773 fresh changes now pass, including the 792 changes to 111.
3. **Lifted for the requested contradictions.** Final overdue debt 17 is INVALID on complete and incomplete records and with missing digest. Even at the deadline a completed unpaid debit fails. The duplicated read after an unknown slot or absent end gives INVALID `duplicate event` E3. The probe that also copies the store's source already failed on duplicate source S1 at E1 and still does. Missing E3 plus E2 taking V0 gives INVALID `wrong preimage` E2. Removing the read and inverting E1's interval gives INVALID `wrong interval` E1. Supplied facts are checked in `_sources`, `_occupied`, `_preimages` and projection replay before the relevant holds. An isolated unclassified payment still holds by ownership.
4. **Lifted.** Omitting E1 or E3 gives HELD for store G1 po 0 or read G1 po 2. Omitting E2 leaves E3 reading undeclared S2, INVALID. G9 at E3 is INVALID `non-live actor G9`. The broad [0,tick] unknown operation at each tested log position is HELD naming unknown, G1 po 80 and E90. Final `x.version` and `x.source` are named separately. At E3 the stale S1/V1 and fabricated S9 are distinct INVALIDs, the omitted wire source is HELD `missing source`.

The requested regressions are retained in `test_threads_a_order.py:344–560`. Separate 00 still has R1 init < E4 < E1 and R2 init < E2 < E3. Shared 00 fails with the R1 cycle. The reversed +1 witness, transitive aliases and y-first 10/11 pass, y-first 00 fails, worked +2/+3/+4 stay HELD by fixture name. Scope remains root projections.

### 2a · check_last

1. **Entry checks lifted. The explicit control still has a contradiction.** A272's exact join holds at E14, and epoch 2, resource 41, PO 0 and self-cause now give four distinct INVALIDs, each naming the join field at E14. With the duplicate removed the clean join still holds by end. The same four changes, wrong actor, sequence, substep, start and reused invocation all fail on both scripts. Fresh invocation 37 holds. A completed open join fails. `_Script.expect` (216–275) checks the occupied slot and supplied facts before the missing-end hold. `test_open_join` has the clean form. `test_open_join_entry` adds a duplicate and expects HELD. The reader overlooks even two copies, so that part is **not lifted** under the frozen convention.
2. **Lifted.** With identical unclassified digest on both sides, the clean record holds. Repeated pay in E5's ownership is INVALID `duplicate payment` E5 and the due-0 debt is INVALID `overdue debit 17` E1. Unchanged authority gives the same negatives. Changing only the submitted digest gives INVALID `wrong fixture.digest`. `_unclassified` (94–118) distinguishes separate numbered debts on separate edges from paying the same debt twice. The paired tests also cover the matching substep invocation and the removal deadline.
3. **Observation confirmed, no separate repair requested.** Broad E90 before launch or disconnect fails on expected operation. Appended, it holds by events.operation. The high PO before lower same-actor positions in the insertions does not establish a rejected lawful extension. No extra event passed. Closed payer, callback order, cause, phase, payment, version and observation controls pass, including E7 on creator rejected as wrong destructor payer. Both tied-interval scripts pass.

The case timing improvement is above. The existing public re-export remains identical to the predicate. No further case, expectation or module relocation is needed for these findings.

### 6a · check_handle

1. **Partly lifted.** The exact A272 open live and synthetic join probes now hold by operation, event, actor and PO instead of failing as unfinished. Both include the duplicate. For the lawful forms the verdict moved to HELD but the reason says an obligation is missing even though the open step supplies it. `_open_call` (221–250) requires a second copy, and `_open` and `_check_open` in the tests (288–331) encode that assumption. This part is **not lifted**. Both legal cuts with wrong supplied entry facts are INVALID. So are completed records with unfinished calls. The tests also check resource and graph evidence, self-join, cleanup, post-exit and reuse joins.
2. **Lifted.** At tick 5 after before_go the live detached cut is HELD `missing go event`. Adding the debit due at 0 gives INVALID `overdue debit 17` E4. The earlier cut, open call and complete record are covered. Equality with the deadline alone does not make a partial debt overdue.
3. **Lifted.** `_boundary_error` (184–210) rejects duplicate event, second detach at set_done and overdue debt before fixture classification. The clean unbound digest holds. The tests at 386–429 also cover separate consumption at join. All eight complete branches, renaming, overlap and the tied synthetic and actual-with-reuse histories pass. Missing events name their operations. Premature reclaim, future cleanup, stolen right, live self-join and map substitution keep distinct failures.

The private self-join question adds no blocker. A signalled raw worker joining itself in the separate pin is distinct from substituting it for the blocked script's parent or joining the fresh unsignalled handle. The prerequisite for 7a still depends on closing 6a.

## Generated guards

All 62 tests passed, including the three guards, with `TMPDIR=$PWD/val/tmp .venv/bin/python -m pytest -q -p no:cacheprovider refmodel/tests/test_threads_a_{order,last,handle}.py` (exit 0, `tests.out`). I compared the actual typed changes recursively, distinguishing booleans from integers. `guards.py` matches all 135,010 A272 edits including multiplicity. For 3a it groups final graph edits before event edits to match the test's generation order. `guards.out` records zero differences. Run the supplementary programs from the root with `PYTHONDONTWRITEBYTECODE=1 PYTHONHASHSEED=0 .venv/bin/python -P -s val/a275/<name>.py` for pins, compare, guards and extra.

* **3a, yes for VALID membership.** `test_threads_a_order.py:618–745` generates edits through constructors, reusing frozen variants. It checks both directions of VALID against `_lawful_change` for every edit, including log swaps, freshness, declaration/use consistency and per-actor bounds. It checks returned history on success. The six added renamings bring the totals to 205 bases, 120,416 edits and 7,829 VALID. An INVALID swapped for HELD can escape. Omitted single edit tested here — replace twice E3's invocation with `10**5000`. VALID. Its huge substitutions cover Event, Root and Source only.
* **2a, yes for survivors.** `test_threads_a_last.py:457–554` fixes the original fixture, checks each success retains the input, checks unused calls or fresh unreferenced event names, or verifies intervals in effect order and by actor plus equal removal, pay and zero ends. It pins totals for all three verdicts, without specifying each refusal. Omitted single edit — E14 join.cause = E14. INVALID `wrong join cause` at E14. Event substitutions sample 1, 2, 3, 111 and huge, plus optional absence. The separate open-join test does cover self-cause.
* **6a, yes for survivors.** `test_threads_a_handle.py:432–578` covers the eight branches, rename and overlap, caches step changes and calls the predicate afresh. It checks per-generation call uniqueness, unreferenced fresh event names and interval constraints against all prior steps. It pins counts by success class, with no individual HELD/INVALID oracle or changed-history equality check. Omitted single edit — give synthetic E4 the actual rejoin's cleanup dependency on E8. INVALID `future cleanup at join` E4. Its generated insertion uses E1. The dedicated publication test covers E8.

All three also omit negative Event substitutions. Renaming only the final unreferenced event to −7 gave VALID on twice, C-9-31 and synthetic AZ 1. The generators start from complete positives, so none decides the open-call convention.

## outside this check

* 3a still holds completed records with an undelivered committed grant or unfinished cleanup (199 each), despite the terminal rule in §1.
* 3a still holds all 792 single `end=None` substitutions on complete records, unlike the frozen unfinished-call negative.

## Disposition

* **3a — accept.** All named A272 defects lifted. No incorrect acceptance or lost success in the comparison.
* **2a — hold.** In `_Script.expect`, after validating supplied facts and before raising the missing-end hold, reject an explicit final obligation matching the open step's phase, generation and event as INVALID duplicate obligation at that event. Keep the clean empty-tuple hold. Use it for the positive and field mutations in `test_open_join_entry`, and make one matching entry a separate negative for both scripts.
* **6a — hold.** In `_open_call`, count the step itself once. Remove the missing-obligation hold on an empty tuple, retain the graph and entry checks and hold by missing operation.end with actor, PO and event. Reject even one matching graph copy as INVALID duplicate obligation. In `_open` and `_check_open` use the empty tuple for clean cuts and field negatives, test one and two copies as duplicates, and keep wrong owner, event and phase negatives. Preserve INVALID for completed unfinished calls.
