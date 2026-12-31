| Closing check at d9d75bb6 | Verdict | Evidence |
|---|---|---|
| 1. A267 lifting conditions | **hold** | All named witnesses pass. The general capture condition and full gate evidence remain open. |
| 2. Changes since 0de90ad3 | **hold** | One newly accepted E17 result fails replay. |
| 3. Identity of the validated record | **hold** | Both entry points can accept a history that fails rechecking. |
| 4. Frozen surface | **accept** | All four interfaces are ready. Dispatch still depends on 1b. |

# A269 closing review

**Hold the freeze.** [The two reproductions](adversarial.log) use ordinary model fixtures and change only the event key or one result. The first leaves an armed wait out of the obligations and lets a debit bind the wrong event. The second reports the worker alive after exit and join in a VALID history. Only the second is new in this commit. See §3 for the inputs and fixes.

## 1. A267 replay

H denotes refmodel/histories.py at d9d75bb6. I used CONTRACT.md lines 34, 70–72 and 86–88. A267's concrete counterexamples now give their intended verdicts. The stronger requirement that every accepted result describe the checked facts still fails in §3.

| A267 final row | Disposition |
|---|---|
| I · A263 1, implementation | **Not lifted in full.** A and B pass the named programs. The general capture condition fails in §3. Clean full lint and verify results on this tree remain integration evidence to supply. w183 reports scoped runs and explicitly excludes the full gates. I did not run integration checks. |
| I · A263 3, closed controls | **Lifted on A267's examples.** Controls are read-only, extra-step conflicts win, and the wait extension is typed HELD. Reader stays VALID. The universal identity condition remains open in §3. |
| I · A263 5, quality | **Lifted in another form.** Indexed diagnostics, exact concrete schema registration and all five mutants checked below. |
| II · 2, publish | **Lifted on A267's examples.** The checker uses the decoder's facts and pins the digest. The new E17 result in §3 blocks the general recheck requirement. |

### Gaps A–F

| Gap | Replay and outcome |
|---|---|
| A · lifted | [more](more.log) gets E1,E2, PREFIX owing publication at E1, identical on replay. The deliberately permissive test still fails at original line 340. |
| B · lifted | [probes](probes.log) rejects the E2 collision and self-dependency even with the pending ID absent. Losing the own read cannot hide owner G42. [more](more.log) rejects all three negative starts with extras and all three S9/partial-write combinations. Missing-only event slots hold. |
| C · lifted | H571 wraps the fresh return of _controls() in MappingProxyType. No writable backing dict is retained separately. The attempted write and restore both raise TypeError. The changed authority still gives HELD. |
| D · lifted | The no-deadline extension at tick 26 is typed HELD at wait.deadline. With deadline 25 it is INVALID. Debit 4 remains overdue independently. |
| E · lifted | All seven E12 placements report their actual indices and E12. Changing the debit step alone reports events[0].event, E9, bound to E1. The nested extra key names events[0].reads[0].extra at E1. E5 distinguishes its two source slots. Single-read messages survive. |
| F · lifted in another form | Rebinding History alone no longer selects a schema. Unregistered next gives typed HELD on the base shape and INVALID on extra. Registering exactly Extended for next gives HELD “missing extra” with no history, then typed HELD with extra=99 and equal replay. A further subclass fails. The frozen reader remains VALID and wait, debit and pending remain PREFIX. |

[Current tests](current.log) passed 61/61 including the four old wire samples. [Five mutant checks](mutants.log) reproduced 2, 3, 1, 1 and 1 failures, each with a passing location check. The permissive reader failed three controls and passed the positive. [Retained ledger](retained.log) matched 2,366 holds for omissions and markers, 2,293 INVALID and 75 HELD pairs, including 59 INVALID and one HELD from the retained sixty. The hold removes the events proving the unfinished wait. The old status column grades bare names. I compared the actual verdict, location and event columns.

### II.2

* [probes](probes.log) rejects stale-then-good at E9, parent-release-then-good at E7 and duplicate-grant-then-good at E8, all without a typed result. The ordinary stale read remains INVALID with polls omitted or marked, cuts marked or the last step marked. The three overlaps remain VALID. The three inversions, seven reversed intervals and impossible reacquire fail. All 17 cause changes fail at their own steps.
* Missing entry generation with a parent release, missing predecessor with cause E1, absent second grant with duplicated delivery, late start with missing end, tick 15 with missing last end, and the extra successful grant E100 all give INVALID. [confirm](confirm.log) also rejects both marker/release combinations and all eleven occupied-cause cases. The two consistent renamings and nine invocation controls are VALID. A raw digest mismatch is INVALID. Changing both sides to other gives typed HELD.
* [Ledger](matrix.log) · [trial details](ledger/val/a267/matrix.tsv). All 644 locations including 459 Step fields matched A267's trial inputs and verdicts. Of 1,932 changes, 1,880 are INVALID and 52 VALID. All 119 no-ops are VALID. All 171 successes returned identical Results on recheck. The 52 accepted rows are unchanged. Among the rejects 62 reasons and two event attributions changed. A changed E4 generation now conflicts at E5 instead of E3. A late E17 end now points to E17 instead of no event. These are separate from the archived test assertions in §2.
* All 618 deletions held, with only the E5 reasons changed. [All 618 markers](markers.log) agreed exactly with deletion. The 8, 16, 7 and 136 sequence marker positions in more.py all held by path.
* [API](api-roundtrip.log) preserved the 52 dataclasses including _Id, their field names, order, types, defaults and constructor order, and all seven re-exports. Verdict remains INVALID, VALID, HELD, PREFIX. Result remains verdict, reason, event, obligations, history. The 18 normalized [protocol signatures](protocol.tsv) match.

## 2. Original modules and differential results

[Original pytest log](original.log) · [sweep](sweep.py) · [results](sweep.log) · [seeds](seeds.tsv) · [all stable verdict changes](changes.tsv).

The unmodified git-show copies passed 8/8 at 30e1e447, 8/9 at 7c50809b and 9/10 plus 11/11 at 0de90ad3. Only the assertions at 406 and 459 failed. Replaying all four read slots per module gives HELD at the same events. E5 alone now says “missing events[4].reads[0].source” or “missing events[4].reads[1].source”. E9 and E17 retain “missing source”. The original suffixes after the interrupted loops passed, including S99 and the wrong final graph. No archived expectation was edited.

The sweep collected the ten distinct accepted histories via the four original modules' public calls. It compared each with both implementations under its own ID classes. It deletes keys or tuple entries, inserts MISSING, substitutes wrong types, None, empty containers, neighboring and boundary numbers, changed names and IDs, and additionally varies five authority fields individually with matching wire copies. I rechecked every accepted Result with the same predicate and fixture. Of 12,883 trials, 7,872 remained INVALID, 4,756 HELD, 220 VALID and 31 PREFIX.

| Seed | Edit | 0de90ad3 → HEAD | A267 |
|---|---|---|---|
| 5, publish | digest with ! appended in both places | VALID → HELD | Yes, II.2 fingerprint |
| 6, overlapping publish | same | VALID → HELD | Yes, II.2 |
| 5, publish | delete E7 from tuple | HELD → INVALID | Follows II.2, two grants with no intervening release |
| 6, overlapping publish | same | HELD → INVALID | Same rule |

No stable single wire edit crossed the acceptance boundary with fixed authority. No reverse change occurred on these stable inputs. The changing E17 field in §3 adds one reverse change, INVALID → VALID, which A267 did not request. Neither changing-key example is a regression of HEAD.

## 3. Both predicates can return a history that fails replay

**A false PREFIX in decode_history.** The debit control returned PREFIX with an E9 wait, an E1 debit and only the debit obligation. Encoding that typed history and decoding with the original fixture gave INVALID, “wrong debit event at events[0].event, bound to E1”. Without the debit, the two PREFIX results differed by the armed obligation.

The cause is in histories.py at _Decoder.record. The cache keeps caller keys at H690. H693 and H701 look up event separately. A str subclass named event can compare unequal on the first lookup and equal thereafter. The event used for context, obligations and the debit check is absent at the first lookup. The event used for the Step is present at the second. Both lookups use the captured dict.

**A new false VALID in check_publish.** In [adversarial.py](adversarial.py), replace only events[16].result with Payload holding the same (("end", 11), False). Its metaclass answers equal to int. The Value fast path at H656 uses membership, which invokes equality, and keeps this tuple subclass as a scalar. The first iteration in _differences sees the correct worker-dead result. The second in _build at H632 returns (("end", 11), True). The returned Step contains an ordinary tuple. Rechecking gives INVALID “wrong read-end result” at E17. This needs no concurrent mutation, access to model internals or changes to frozen objects. The previous checker rejects the identical input. The key example above already failed on 0de90ad3.

Require exact str keys before hashing or comparing them in the decoder. Derive event context and construction from one canonical field value, including for debts and obligations. Use identity tests for the allowed Value leaf classes in both _Decoder.field and _matches (H656 and H99). Normalize all remaining permitted sequences once, including subclasses. Reject other values. Keep both adversarial cases as regressions, comparing the entire Result with its replay.


### Coverage

[adversarial.py](adversarial.py) starts with the failing cases on each revision. Its separate matrix passed 3,592 trials across the reader, wait, debit, pending store and publish. I switched each mapping operation independently on repeat use (getitem, get, keys, items, iteration, length and containment) and each corresponding list and tuple operation, including shared graphs and sequences. The matrix checked equality of the whole Result after encoding and rerunning the same predicate with the independent fixture. All 2,146 VALID and 1,100 PREFIX results were stable. The 342 scalar substitutions with changing equality or hash and four bad-first views were INVALID. [Changing key hashes](key_hash.log) also gave 22 INVALID results. The failures above are separate from these counts.

## 4. Frozen surface

[consumers.py results](consumers.log) and the briefs support the following judgments on the interface. Complete downstream fragments retain typed histories with HELD for unclassified fixtures. Each consumer still owns its predicate. FIRST-SESSIONS line 87 conditions dispatch on freezing 1b. These interface judgments do not clear that prerequisite.

| Session | Surface | Evidence |
|---|---|---|
| 3a | ready | FIRST-SESSIONS 108–119. Root, Alias, bindings, versions, sources, writes, actor and PO distinguish one and two backings and both equal-valued writes. S9 fails and omission holds at E3. |
| 2a | ready | Lines 128–141. Strong, Weak, Owned, Change, Debit, callback and cause carry removal through payment and disposal. Link a paid debit by number in the operation arguments and bind edge, target, payer and version in check_last. Heap, decref, _dealloc and RefWeak remain available. |
| 6a | ready | Lines 154–165. Generation, handle ResourceState, cause, completion, cleanup and results carry synthetic join, live observations, exit and rejoin. The handle resource can carry the join right independently of a reused ident. |
| 9a | ready | Line 80 now points to PACKET-A step 9 and its evidence requirements. The C++ destructor edge, independent per-variant required edges, locations and closure checks belong under validation/. No new History field is required. |

The cited val/a253 and val/a217 intake directories are absent here. This assessment covers the frozen surface only, without certifying the availability of intake files in dispatch copies.

## Reproduction and adaptations

From the repository root I disabled core dumps, bytecode writes and optional Git locks. All generated evidence is under val/a269. No network, builds, tracing, debugger, tracked edits or Git state changes. The interpreter reported CPython 3.15.2. The original copies are test_30.py and test_7c.py from the respective publish modules, test_0d.py and test_0u.py from 0de90ad3 publish and controls, and before.py from 0de90ad3 histories.py.

* No import changes were necessary in more.py, confirm.py, api.py, consumers.py or matrix.py. I ran the first four unchanged. [replay.py](replay.py) also runs the ledger in a private working directory and checks re-encoding through the original functions. The API run uses the actual exported functions because a wrapper would change object identity. confirm.py reads historical totals and archived output. I did not repeat the conformance runs.
* For probes.py the driver executes original source blocks. It catches the expected TypeErrors on assignment and restoration. It runs the original F block first and again with the same class registered for next, the new form of extension. It evaluates all three original Feed inputs through their report call and checks INVALID with no history. The old success-only print and recheck would encode None after a correct rejection. The driver preserves all counterexample inputs and expected verdicts. The insertion block comes from the same A263 closure program used by A267.
* [retained.py](retained.py) reuses the A267 prepared-wait handling and redirects output. [kept.sh](kept.sh) runs isolated test copies against the five original mutations relocated to H653, 774, 836, 788 and 1042, including A267's common due comparison. These deliberately broken copies are confined to the review directory. All pytest runs were serial with the repository cleanup fixture disabled.

```sh
ulimit -c 0
export PYTHONDONTWRITEBYTECODE=1 GIT_OPTIONAL_LOCKS=0
export HYPOTHESIS_STORAGE_DIRECTORY=$PWD/val/a269/hypothesis
for task in more confirm api consumers
do
    .venv/bin/python -m val.a267."$task"
done
.venv/bin/python -m val.a269.replay probes
.venv/bin/python -m val.a269.replay matrix
.venv/bin/python -m val.a269.markers
.venv/bin/python -m val.a269.retained
TMPDIR=$PWD/val/tmp .venv/bin/python -m pytest -q -p no:cacheprovider --noconftest -o addopts= --tb=short -v val/a269/test_*.py
.venv/bin/python -m val.a269.sweep
.venv/bin/python -m val.a269.adversarial
.venv/bin/python -m val.a269.key_hash
bash val/a269/kept.sh
```

## Final decisions

1. **hold** — Close the two capture failures in §3 and record green full lint and verify results for the corrected tree at integration. All named A267 model examples already pass.
2. **hold** — Close the new E17 acceptance by normalizing the submitted tuple before script comparison. Add the changing result as a regression requiring either rejection or a replayable result with the validated worker-dead value.
3. **hold** — Reject non-exact field keys before dictionary operations, use one captured event for context and data, and test Value leaf types by identity before normalizing sequences. Require the E9 debit mismatch to fail and every accepted result, including armed obligations, to reproduce exactly.
4. **accept** — The frozen field and signature surface is ready for 3a, 2a, 6a and 9a.
