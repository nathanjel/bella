|Session|A282 Decision|Sweep vs 576c9f05|Independent probes|Verdict|
|---|---|---|---|---|
|3b|Lifted as worded|0 of 25,697 edits moved, full candidate product unchanged|Both passed on all three scripts|**accept**|
|2b|Lifted as worded|0 of 4,919 edits moved|Both passed, including intervening release|**accept**|

# A283 · Closure review at 4718645a

Scope is limited to c7607be8 (3b) and 4718645a (2b) against HEAD~2 (576c9f05). All checks concern the threaded reference model.

## A282 decision cases

[extra.out](extra.out) is a fresh run of A282's extra.py. The script's embedded “old” column uses 1bb285a3. I reran it with the HEAD~2 consumers, reproduced A282's saved output exactly and compared the two “new” columns. [All four changes](extra_changes.out) agree between direct construction and decoding followed by the consumer. The bare decoder still returns HELD with a typed history in these cases.

|Unsigned case|576c9f05|4718645a|Requested|
|---|---|---|---|
|3b relay, initial x2, final x1|HELD fixture.initial|INVALID duplicate debit at fixture.initial.debits[1], E−670|Yes|
|2b rescue, completed None with take|HELD fixture.digest|INVALID wrong weak result, E4|Yes|
|2b holder, completed None with take|HELD fixture.digest|INVALID wrong weak result, E6|Yes|
|2b pending rescue E4, E5 disconnects|HELD fixture.digest|INVALID wrong pay writes[0], E5|Yes|

Both copies of the 3b x1 control remain HELD for fixture.initial. Final x2 alone still fails at final.debits[1], E−670. The two signed None controls still fail at E4 and E6. With E5 paying only the list debit, unsigned rescue stays HELD for fixture.digest whether E4 returned or remains pending. With the dead write and matching dead graph the returned unsigned case still fails at E5. Both signed disconnects still fail at E5 with the script's “wrong pay writes” diagnostic.

## Independent probes

[independent.py](independent.py) checks full results on each route under an equal, separately supplied fixture. [independent.out](independent.out) gives the baseline and current result for all 24 records. Every change below was requested.

|3b scripts|Control on both revisions|Single change|576c9f05 → 4718645a|
|---|---|---|---|
|A · conditional, relay 7 and 9, rendezvous|Populated unsigned cut with three distinct debits carried once in reverse order, HELD fixture.initial|Append initial entry 1 again|HELD → INVALID fixture.initial.debits[3], E−812 on all four|
|B · same four bases|Original digest, complete flag, three distinct initial debits and none final, HELD fixture.initial|Change only the last initial number to −5, matching the first, with a different edge and event|HELD → INVALID fixture.initial.debits[2], E−817 on all four|

In 3b, `_occupied` creates a fresh set per graph before script classification. The second probe distinguishes debit number from edge and record equality. The existing final checks still run first.

|2b probe|576c9f05 → 4718645a|
|---|---|
|A · G8 takes edge 84 at E41 after G2 tests the slot|Returning the root or leaving the response pending with a live target stays HELD for fixture.digest. A completed None moves HELD → INVALID wrong weak result E41. With E41 pending, a disconnect at E52 moves HELD → INVALID wrong pay writes[0] E52.|
|B · Drop edge 84 at E49 before G1 pays and disconnects at E52|HELD for fixture.digest on both revisions. G8 drops after returning. In the pending variant G2 records the drop so G8 has no successor. Removing just the drop from E49 keeps the returned case INVALID at E52 and moves the pending case HELD → INVALID at E52.|

In 2b, `_check_weak` rejects a completed None with a take. For the unanswered call it identifies the one distinct live target from the reads. `_check_ledger` records it by edge, applies releases, then tests dead writes against the remaining owners. Payment of the list edge leaves edge 84 alone.

## 3b candidate product

[replay.py](replay.py) compares the full candidate tuples with HEAD~2 on each input to A281's independent product oracle, including assignments, order, labelled edges and logical store endpoints. Both [original builders](original-candidates.out) and [current builders](candidates.out) reproduced A282 exactly. The runs covered 253 and 254 named positives respectively, plus all 10,224 log permutations each (24 conditional, 10,080 relay, 120 rendezvous). Rendezvous retains 35412 and 53412. Shared C3 11 retains 1324 and 1342. Separate C3 00 retains (4,1) and (2,3) together. No visibility decision is implied.

## A282 sweep

[review.py](review.py) reads both predicates directly from HEAD~2 with git show. [replay.out](replay.out) uses A282's original 1bb285a3 builders to retain the archive's population. It checks every base, edit key and expected class against the A281 archive in order, and checks exhaustion. It compares both consumers on the same records at 576c9f05 and HEAD, including reasons and events. Decoded submissions keep the same authority as the direct route. A wire refusal propagates, and a typed unclassified history proceeds to the consumer.

|Population|VALID bases|VALID edits|INVALID edits|HELD edits|Moved vs HEAD~2|
|---|---:|---:|---:|---:|---:|
|3a inherited|210|4,743|13,636|2,224|0|
|3b|43|1,280|3,459|355|0|
|2a inherited|4|252|1,356|12|0|
|2b|13|537|2,723|39|0|

All 270 bases and 6,812 expected VALID edits remain VALID. All 30,616 edits matched expectations. No incorrect success or loss of a correct complete record was found. The 826 inherited self-causes already changed in A282 and matched its moved.tsv. Neither repair changed them.

The separate replay of 26,865 archived Order holds matched by original ordinal. The same 25,104 inherited and 310 new-script cases stay HELD. All 1,419 inherited and 32 new-script rejections matched A282's released.tsv. No result moved relative to HEAD~2.

The A281 probes, pairs and more outputs matched A282 with both builder sets. [timing.out](timing.out) also matched, including all 10,692 timing grid rows. A first wrapper around more.py used extra Python stack frames, shifting the bare decoder's depth threshold without changing a consumer verdict. Repeating A282's direct and module-level calls reproduced both saved outputs exactly.

## Named tests and generated edits

[named.out](named.out) compares 1,565 original Order calls and 2,300 original Last calls, including repeats. No result moved. In the new named tests only these records changed, all requested HELD → INVALID on both routes.

* 3b test_carried_debit repeats the A282 initial x2 case and adds a nonadjacent repeat of 67 after 68 with a different edge. They fail at fixture.initial.debits[1] E−670 and [2] E−671 respectively.
* 2b test_unsigned_weak_results and test_unsigned_pending_weak_take repeat the three unsigned changes in the first table. Missing or ambiguous target evidence still holds under the matching unsigned fixture.

[generated.out](generated.out) covers both routes for the original 120,416 inherited Order edits, 3,013 causal edits, 6,666 supplemental Order edits, 6,651 retained Last edits and 7,903 W1 edits. All 144,649 results stayed unchanged, including 8,645 VALID. These populations overlap other checks in this report.

The repairs added 36 generated records. The 18 controls stayed HELD. All 18 moves were requested HELD → INVALID. The following indices are zero-based within `_review_edits` for Order and within each branch of `_unsigned_weak_edits` for Last.

|Session and prior hold|Changed indices|New diagnostic|
|---|---|---|
|3b fixture.initial|6389 conditional, 6431 relay 7, 6499 relay 9, 6567 rendezvous|duplicate debit at fixture.initial.debits[1], E−670|
|3b fixture.digest|6615 twice, 6647 reread 00|duplicate debit at fixture.initial.debits[1], E−670|
|2b fixture.digest, rescue|1, 7, 13|wrong weak result, E4|
|2b fixture.digest, holder|1, 3, 5|wrong weak result, E6|
|2b fixture.digest, rescue, pending with one live read|3, 9, 15|wrong pay writes[0], E5|
|2b fixture.digest, rescue, pending with two reads of the same target|5, 11, 17|wrong pay writes[0], E5|

In each Last row the three indices exercise edge 4, −77 and 10⁵⁰⁰⁰ respectively.

[tests.out](tests.out) records a passing run of the two test modules (52 Order and 45 Last tests). The causal guard checks candidate products on all 316 successes and the W1 guard checks the independent ownership ledger on all 304. Those success counts match A282. The runs overlapped other review work, so I draw no timing conclusion.

## Reproduction

Run at 4718645a from the repository root with GIL CPython 3.15.2. The commands can run sequentially. I kept generated files under val/a283 and used read-only git queries. No tracked changes, builds, network, debugger, tracing or core files.

```sh
ulimit -c 0
export PYTHONHASHSEED=0 PYTHONDONTWRITEBYTECODE=1 PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 GIT_OPTIONAL_LOCKS=0
.venv/bin/python val/a282/extra.py > val/a283/extra.out
.venv/bin/python val/a283/extra_baseline.py > val/a283/extra_changes.out
.venv/bin/python val/a281/more.py > val/a283/more.out
cmp val/a282/more.out val/a283/more.out
.venv/bin/python val/a282/timing.py > val/a283/timing.out
cmp val/a282/timing.out val/a283/timing.out
for check in replay independent named generated
do
    .venv/bin/python -u val/a283/$check.py > val/a283/$check.out
done
TMPDIR=$PWD/val/tmp .venv/bin/python -m pytest -q -p no:cacheprovider --noconftest -s refmodel/tests/test_threads_a_order.py refmodel/tests/test_threads_a_last.py > val/a283/tests.out
```

## Decisions

* **3b — accept**
* **2b — accept**
