|Session|A281 disposition|Sweep vs 1bb285a3|Decoder|Guard|Decision|
|---|---|---|---|---|---|
|3b|Named probes lifted, initial debit duplication remains|826 requested changes|Unchanged|4.535 CPU s|**hold**|
|2b|Named probes lifted, unsigned weak ownership remains|No changes|40 locations fixed|7.718 CPU s|**hold**|
|7a|Lifted|6 requested changes|Unchanged|6.530 CPU s|**accept**|

# A282 · Independent closure review at 576c9f05

Baseline 1bb285a3 (HEAD~3) through eb9c81ac, 85806a55 and 576c9f05. Only the three predicates and their tests differ. I used A281 §2, §3 and Disposition with SECOND-SESSIONS (shared checks, 3b, 2b, 7a and recording clarifications) and CONTRACT §1, especially steps 1–5, 7–8. The decoder is a frozen comparison route. All results concern model histories. No visibility decision or product claim.

## 3b · Time first

**Lifted as worded for the external edge.** In A281 more.py, changing just E5.start on [0,5] to 5 now changes VALID to INVALID `wrong external interval` at E4. Both routes agree. The all-tied original passes. `_wait_intervals` tests starts against the receiving end directly and through HB. With an absent intermediate call, `_fixed_links` first closes the script positions, using the predecessor's response or successor's start where the gap is on the same actor. A pending source still has a lower bound. On a closed script, same-actor responses precede successor starts. The maximum predecessor start therefore fits each closed receiving interval or a wait fails. No clock order is inferred between unrelated plain accesses.

My cases in timing.py and timing.out use fresh bounds and both routes.

|Constraint|Verdict and location|
|---|---|
|E5 [4,5] before E4 [1,3]|INVALID external E4|
|E4 [3,6] before E1 [0,2]|INVALID external E1|
|E5 [3,4] through absent E4 before E1 [0,2]|INVALID external E1|
|E5 [3,4], E4 [1,5], E1 [1,3]|VALID, all meet at 3|
|Open E5 starts at 4, E4 ends at 3|INVALID external E4|
|Same with E5 starting at 3|HELD read G3 PO0 E5|
|E5 [5,6] through open E4 before E1 [3,4]|INVALID external E1|
|Lock release E2 [4,5] through missing acquire E4 before E5 [3,4]|INVALID acquire E5|
|Wire E5.start omitted or MISSING|HELD events[4].start E5, no history|

The independent grid enumerated [0,0], [0,1] and [1,1] on each occupied call, with all possible effect points and zero-duration placements of missing calls. It constrained only same-actor response/start order, grant edges and external edges. Rendezvous included missing E1, E4 or both. Each relay value included each single missing lock call and all four missing together. All 10,692 verdicts agreed, including 192 feasible complete records and 481 feasible gaps. No impossible VALID. The complete rows here use the fixed acyclic scripts. The external cycle and stale relay are separate negatives.

## Guard measurements

A281 guards.py timed each whole new test alone in sequence with process_time and perf_counter. The table uses the outer readings in guards.out. The extra review runs below are separate. All three are below the ten CPU second target here. The 2b account also records an earlier isolated 12.371 CPU s run and a 7.860 s repeat.

|Test|Generated|INVALID|HELD|VALID|Paired in test|CPU s|Elapsed s|
|---|---:|---:|---:|---:|---:|---:|---:|
|3b causal|9,679|8,728|635|316|580|4.535|4.568|
|2b W1|7,903|7,581|18|304|882|7.718|7.766|
|7a shutdown|10,134|9,440|146|548|104|6.530|6.564|

* **3b** checks every success against `_times_fit` and `_oracle`. Independent topological closure, writer edges, justification, local permutation replay, assignment product and labels precede the comparison to the model's actual candidates. It includes the timing negative, 3,072 relay cuts, all 316 successful edits on both routes and 378 separate wire negatives.
* **2b** predicts the class by edit path, uses of names and time bounds in `_expected_edit`. The independent `_ledger` checks ownership, removal, counted upgrade, payment, disconnection and the final state on all 304 successes. All successes and holds are paired.
* **7a** applies the edit restriction and `_simulate` to each of the 548 successes. That separate simulation reselects the binding, pops hooks and registrations, tracks the worker through cleanup, exit and join, and checks repetition and fence. The edit restriction keeps the manual errors fixed. Four generated successes take both routes in the guard.
* **Lifted as worded in all three** for serial measurement, reporting elapsed time and independent checking of every generated VALID. None of those oracles calls the predicate to obtain an expected result.

## A281 sweep and candidate handoff

I used A281's own programs. `replay.py` imports the original tests bound to the old models for positive collection and unchanged example construction. It submits the resulting histories to HEAD. It checks the archive's lane, base, edit and expectation on every row in sequence and checks exhaustion. This matters because the new named tests add successful records and the retained pay builder changed. All 36,543 sweep rows aligned. The original probes gave no flagged disagreements. See original-probes.out, original-more.out and original-pairs.out. The unsuffixed runs in probes.out, more.out and pairs.out also exercise the repaired builders. The two exclamation marks there reflect the new, feasible pay cut.

|A281 population|Bases|VALID edits now|INVALID now|HELD now|Changed classes|
|---|---:|---:|---:|---:|---|
|3a inherited|210|4,743|13,636|2,224|826 HELD → INVALID|
|3b|43|1,280|3,459|355|0|
|2a inherited|4|252|1,356|12|0|
|2b|13|537|2,723|39|0|
|7a|7|747|5,166|14|6 INVALID → HELD|

**Every moved record** is listed in [moved.tsv](moved.tsv) with the original base and zero-based edit key, both verdicts and reasons, the new event and whether requested. All were requested. The 826 are every inherited self-cause. The six are the last open fence of AZ-12, post-clear, empty-tail and test_names_and_intervals0, 1 and 2. The manual last call was already HELD. All seven appended operations marked “?” fail beyond the end, unchanged. No other mismatch with the sweep expectations. The 277 original positives passed, all 7,559 VALID edits stayed VALID, no new VALID and no incorrect success found. The A281 sweep's extra call is distinct from the ten time-reversed Last tails in the kept generators.

A separate replay of A281's Order holds against their original ordinals is in [released.tsv](released.tsv). All 1,451 changes are requested HELD → INVALID. Inherited edits account for 1,212 PO, three actor and 204 self-dependency faults. New rows account for 27 PO and five actor moves. The other 25,104 and 310 holds remain. This is separate from the self-causes above.

**3b handoff lifted as worded.** A281 candidates.py independently matched the full product, assignment multiplicities, labels and logical store endpoints for all 253 original positives and 10,224 new-script serializations (original-candidates.out). Both E3 E5 E4 E1 E2 and E5 E3 E4 E1 E2 remain for rendezvous, both 1324 and 1342 for shared C3 11, and (4,1) and (2,3) on separate roots for 00. The run using current builders also matched all 254 positives (candidates.out). Only display picks a single witness.

## Disposition by point

### Shared paragraph

* **Lifted as worded for the named final-debt example in every lane.** At the deadline the unsigned x1 control holds. The x2 duplicate fails at `final.debits[1]`, E1. Same-step duplicate pay and detach fail. The graph copy of an already counted obligation remains a distinct rejection. The paired tests exercise open responses, implicit obligations, one and two graph copies, completed unfinished calls, depth, huge signed renames, clean holds and closed controls.
* **Not fully lifted for 3b on the initial graph.** In extra.py take a partial relay with unknown digest and no events, at tick 0. Carry debit 67, edge 670, payer G1, E−670, due 0, once in each graph. Both routes correctly hold. Duplicate only the entry in the independent initial graph and the corresponding submitted fixture. Order still holds for fixture.initial. The same charge is live twice at the starting boundary, independently of any missing execution. CONTRACT §1 steps 1 and 8 require INVALID at `fixture.initial.debits[1]`, E−670. Order's `_occupied` checks only final.debits. Last and Shutdown reject the initial duplicate too. See extra.out. This is the general duplicate-live-debit requirement applied to both graphs. A281's literal final-only probe passes.

### 3b

* **Lifted as worded** for occupied roles and positions, pending phase, successors, self-causes and duplicate consumption. The displaced relay E3, rendezvous E2 and reread 00 moves now fail. So do twice E3's data loop, repeated pay or join, and E7's self-cause. Unsampled and sampled pending Ay with a later Ax fail at E2. Ax left in return phase fails at E2.
* **Lifted in shared helpers** for competing preimages, pending entries and graph replay. `_preimages` catches the extra V0→V1 store at E−82 in conditional and relay. The effect-free extension holds. `_plain` and `_fixed_orders` allow pre-write Ax E2 and pre-grant E4 with their actual graphs. The post-write and committed-grant controls still hold. `_fixed_final` delegates to `_fixed_cut`. Losing the delivered grant, losing the states or freeing L after E4 fails at E4. Restoring held L just after release fails at E2.
* **Lifted in another form** for compelled paths. `_fixed_links` bridges absent slots before causal checking. Removing E2, E4, E5 or E6 one at a time leaves the fresh relay HELD at the absent operation, actor and PO. The stale one fails for HB reversal on R1 at E7 every time. The independent timing and product checks are above.

### 2b

* **Lifted in another form** for whole-record checks. Closed replay still checks its script. Before a hold, `check_last` adds `_check_slots` and `_check_ledger` across the record. Both retained copies with reused invocation fail at E99 even with fresh PO. Clean extensions hold. On every W1 branch the past-tick tail, unsigned negative start, short tick and self-cause fail at their steps. Repeated detach fails.
* **Lifted as worded** for the supplied accounting contradictions and exclusions. Duplicate, wrong-payer and paid-but-listed debt fail at indexed entries. The unsigned dead weak read with a target result fails at E6. The supplied disconnection defeats revived weak or strong state. Item 10 with explicit clear or delete fails at fixture.branches[0] before dispatch, while unsupported authority alone holds.
* **Lifted as worded** for retained graphs. `_check_cut` reconstructs each consumed prefix. Restored weak or strong links at join fail at final.weak[0].phase or final.strong. The old terminal pay graphs fail at final.live. The corrected E5 cut retains the worker, live weak links and removal debit, and holds for pay G2 PO3. The old open joins hold for join G1 PO1 E14/E15. The omitted last observation names joined G1 PO2.
* **Lifted as worded** for independent progress and response gaps. Exited and joined states both hold at pending join on all six branches, with the separate holder still live when required. Published rescue E1 through E4 and counted E4 through E5 both hold for the outstanding response. Contradictory saved owners and same-actor successors still fail. Retained named tests use the paired route. The authority locations are covered below.
* **Not fully lifted for reconciling weak evidence before any hold.** The reverse of A281's dead-result example still slips through. On unsigned W1 rescue or holder change only the completed weak result to None, leaving its live target read and counted take. A failed weak call cannot have acquired that target. The signed controls reject at E4 and E6 respectively. Both unsigned routes hold for fixture.digest. In `thread_last.py` lines 248–266, the check for a live take runs only for a Root-valued result.
* **A pending response also masks a recorded owner.** Use the same rescue cut through E5 as A281. E4 is pending with no result, but it explicitly reads the live target and takes SAVED. E5 may pay and leave that target live. Give E5 the no-rescue disconnect write instead and record the corresponding dead graph without SAVED. No release intervened. CONTRACT §4 requires INVALID at E5. With unknown digest both routes hold. Restoring the E4 response alone exposes the contradiction at `pay writes[0]`. The ledger at lines 155–229 records the owner only when the result is a Root. See extra.py and extra.out for both controls and the old verdicts. These cases and the initial debit already held at 1bb285a3. I count them under the general Disposition wording.

### 7a

* **Lifted in another form.** `_boundary` checks call/substep keys and invokes `_occupied` on unclassified fixtures. All four scripts reject the shared actor position, copied last step, reused invocation or nonzero substep, self-cause and reversed lookup/shutdown intervals. Unknown authority cannot hide the supplied stale second selections at AZ E15 and post-clear E13 or gate in place of completion at AZ E24.
* **Lifted as worded** for pending effects and progress. `_replay` and `_check_cut` compare the submitted graph with feasible script prefixes, constrained by supplied effects and peer observations. Both sides of post-clear E12 and AZ E20 registration hold. Fences can already have taken effect. Pending AZ E18 through E19 holds for native2 G1 PO15. The tests also cover 101 post-effect cuts, 33 distinct pre-effect cuts and 27 lost effects.
* **Lifted as worded** for the unclassified pre-fence call. E90 holds for missing unknown.end G1 PO20 on the unfenced graph. Actual launch or entry, a stale classified selection, second consumption and completed omission of either owed round remain INVALID. The unclassified in-handler control remains HELD.


## Decoder agreement

**Unchanged for 3b and 7a, improved for 2b. No new difference.** A281 parity.py and extended.py compared direct construction with the entire decoder route on 1,565 Order, 2,300 Last and 672 Shutdown named calls (including repeats), 223 bases and 154,783 generated records including inherited edits. The supplement covers 6,666 Order review edits and 1,248 Shutdown occupied and cut edits beyond A281's iterators. No DIFF, exception or PREFIX. The extra review comparisons do not enter the guard measurements.

Order used the same fixture on both sides. Fixed-authority wire changes were checked separately. For Last and Shutdown a submission edit leaves the authority fixed. A decoder refusal propagates, while a bare unclassified HELD retaining the typed record proceeds to the predicate. Successful typed facts, obligations and results agree. The named omission/MISSING pairs locate E6 cause, E6 result and E13 result respectively, and the independent epoch fault wins at E1. Agreement does not settle either remaining hold, since both routes use the same consumer.

[locations.out](locations.out) compares event differences against A281 by base, edit path and exact diagnostics, ignoring ordinals that moved. All 40 single-fault differences disappeared. Adding a debit, grant, pending store or obligation to fixture.initial on each of ten Last bases now gives the indexed [0] path and its event. This point is **lifted as worded**. The remaining 58 Order and 254 Last differences are the prior competing faults, such as a nonadvancing writer and inconsistent reader or a duplicate event beside an unfinished call. Shutdown has zero. See parity.out and extended.out.

## Reproduction

Run at 576c9f05 from the repository root. The read-only loader in baseline.py obtains each of the six old modules from 1bb285a3. The captured files used in the original comparison also matched those six blobs byte for byte. The shell blocks below are independent. Using exec for the subprocess-bearing programs leaves room for their child. Run guards alone. Pin frequency sampling and build or integration checks are outside this review.

```sh
export PYTHONHASHSEED=0 PYTHONDONTWRITEBYTECODE=1 PYTEST_DISABLE_PLUGIN_AUTOLOAD=1
ulimit -c 0
.venv/bin/python val/a281/guards.py > val/a282/guards.out
for check in probes more pairs candidates
do
    .venv/bin/python val/a281/$check.py > val/a282/$check.out
done
for check in timing extended
do
    .venv/bin/python val/a282/$check.py > val/a282/$check.out
done
```

With those same exports, run each line in its own shell.

```sh
exec .venv/bin/python val/a282/replay.py > val/a282/replay.out
exec .venv/bin/python val/a282/extra.py > val/a282/extra.out
exec .venv/bin/python -u val/a281/parity.py > val/a282/parity.out
exec .venv/bin/python val/a282/locations.py > val/a282/locations.out
TMPDIR=$PWD/val/tmp exec .venv/bin/python -m pytest -q -p no:cacheprovider --noconftest -s -k 'not test_pin_c3_observations' refmodel/tests/test_threads_a_{order,publish,last,exit,handle}.py > val/a282/tests.out
TMPDIR=$PWD/val/tmp exec .venv/bin/python -m pytest -q -p no:cacheprovider --noconftest -s refmodel/tests/test_threads_a_order.py::test_pin_c3_observations > val/a282/pin-test.out
```

All checks exited zero under GIL CPython 3.15.2. The diagnostic scripts print verdicts for review, including the unresolved examples. The 142 focused pytest tests ran in groups of 141 and one to keep the child process within the limit. The broader pytest run overlapped the review parity process and gave 7.663, 14.359 and 12.342 CPU seconds respectively. The isolated timings above answer the guard question. No tracked changes, git writes, builds, tracing, debugger, cores or network.

## outside this check

* No additional findings.

## Decisions

* **3b — hold.** In `_occupied` check debit-number uniqueness independently in fixture.initial and final before any authority hold. Locate the second initial copy at `fixture.initial.debits[1]` with its event. Add direct and decoded x1/x2 pairs from extra.py, allowing a single carried debit in both graphs.
* **2b — hold.** Before an authority hold, reject a completed weak call claiming a counted target take with a None result at that weak event. For an open call keep the response optional, but charge a supplied take to its uniquely recorded live target until release. Reject E5's dead write while that charge survives. Add paired unsigned rescue and holder result controls and pending rescue E4 through E5 with and without the dead write.
* **7a — accept.**
