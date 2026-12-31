| Session | A275 disposition | Typed and decoded open records | Sweep against HEAD~2 | Decision |
|---|---|---|---|---|
| 2a · check_last | Lifted as worded | 36/36 agree | 0 of 6,651 moved | **accept** |
| 6a · check_handle | Lifted as worded | 87/87 agree | 0 of 10,463 moved | **accept** |

# A276 · Review of the open-call repairs

Reviewing 0e82a695 and 37560956 against 78c76f1e. Scope is limited to the two A275 holds, decoder agreement and regressions in the corresponding sweeps.

## A275 disposition

The frozen 1a and 1b convention applies to both sessions. The open step supplies the phase, generation and event. A lone open call has `final.obligations == ()`. The decoder counts the step before reading the graph (`refmodel/histories.py:988–1032`).

[Replay of A275 extra.py](extra.out), with the original script unchanged. Both nonzero columns give INVALID `duplicate obligation` at the event shown.

| Session and open step | No graph copy, HELD reason | One copy | Two copies | Entry faults with no copy |
|---|---|---|---|---|
| 2a C-9-31 join E14 | missing events[13].end | INVALID | INVALID | 9/9 INVALID |
| 2a AZ 8 join E15 | missing events[14].end | INVALID | INVALID | 9/9 INVALID |
| 6a AZ-1 live E2 | missing live.end at G1 po 0 | INVALID | INVALID | 8/8 INVALID |
| 6a AZ-1 synthetic join E4 | missing join.end at G1 po 2 | INVALID | INVALID | 9/9 INVALID |

The faults were epoch, generation, resource, PO, self-cause, sequence, substep and start beyond the tick, plus invocation reuse where the actor had a prior call. Each failure named the field or interval and the open event. In all four rows a fresh invocation of 37 still held for the missing end. Marking each unfinished call complete gave INVALID.

* **2a** implemented the requested order in `thread_last.py:272–277`. After supplied facts pass, `_Script.expect` checks tuple membership before the missing-end hold. The join entry test uses the empty tuple for both scripts. The separate duplicate cases also verify that a wrong epoch wins.
* **6a** implemented the requested count in `thread_handle.py:221–250`. In `_open_call` the first matching entry is already a duplicate. With no entries the graph checks still run and the hold identifies the missing end, actor, PO and event. The tests retain wrong owner, event and phase, graph, entry and completed-call negatives.

Both modules passed serially, 21 Last and 18 Handle tests ([test log](tests.out)).

## Regression sweep

I ran the A272 generator and recount used in A275 for each session against both revisions. The baseline modules and tests came from `git show 78c76f1e:<path>` under this review directory. The working tree matched HEAD for the model. The ordered baseline rows matched A275's archived `now` output. [Comparison](compare.out) used each base and edit in order, preserving repeated labels. Last used the base fixture throughout.

| Session | Bases | Edits | VALID before → after | INVALID before → after | HELD before → after | Verdict changes |
|---|---:|---:|---:|---:|---:|---|
| 2a | 4 | 6,651 | 196 → 196 | 6,439 → 6,439 | 16 → 16 | None |
| 6a | 10 | 10,463 | 644 → 644 | 8,793 → 8,793 | 1,026 → 1,026 | None |

[The move list](moved.tsv) has no data rows. Neither disposition called for a change in this sweep. Each base is complete and one edit cannot open a partial call and duplicate its obligation. No reason or event changed either. No PREFIX or exception occurred.

All 14 bases passed on both sides. Every VALID edit returned its submitted history. The [before](before/sweep.out) and [after](after/sweep.out) recounts checked fresh invocation names, fresh names for unreferenced events, and feasible start, end and tick edits, including the shared removal, pay and zero end in Last. The respective counts were 114, 14, 10, 50 and 8 for 2a and 376, 76, 125, 47 and 20 for 6a. No VALID was lost and no wrong record was VALID in either sweep.

## Decoder agreement and open-call changes

**No differing records in either session.** For each record I compared `decode_history(encode_history(record), fixture)` with the typed predicate. Each empty tuple gave HELD and preserved the submitted history. The decoder reported the open step's obligation once. Its HELD reason named the unclassified fixture, while the predicates identified the missing evidence. With either duplicate count both returned INVALID at the open event. The decoder located the first duplicate at `final.obligations[0]`.

| Set | Empty tuple, both HELD | One copy, both INVALID | Two copies, both INVALID |
|---|---:|---:|---:|
| 2a clean | 12 | 12 | 12 |
| 6a clean | 13 | 13 | 13 |
| 6a additional | 16 | 16 | 16 |

* **2a** includes join and pay on both original and renamed C-9-31 and AZ 8 scripts, plus the two original joins with cause absent or invocation 37.
* **6a** includes live with and without the ready cause, the detached synthetic join and the last call on all ten bases. Those cover join, rejoin and join_old across the eight branch combinations, renaming and overlap. Additional checks cover all 13 missing-resource variants, the two A275 fresh invocations and the synthetic join with a debit due at the current tick. The decoder listed that debit separately.

[Every open record and change](open.tsv) includes the old typed verdict, current typed verdict, decoder verdict and whether A275 requested each move. [Totals](open.out) cover 123 comparisons. These records are separate from the single-edit sweep.

* **2a** had 24 HELD → INVALID changes, one and two copies on each of 12 records. A275 requested all of them.
* **6a** had 29 HELD → INVALID changes, one copy on each of 13 clean and 16 additional records. A275 requested all of them. Two copies stayed INVALID with the requested duplicate diagnostic. Clean calls stayed HELD with a missing-end reason replacing the missing-obligation reason.

## Replay

From the repository root with CPython 3.15.2, offline and serial. I disabled pytest plugin autoload and the repository conftest so its build-note fixture would create no temporary files. No builds or Git state changes.

```sh
ulimit -c 0
export PYTHONDONTWRITEBYTECODE=1 PYTHONHASHSEED=0 PYTEST_DISABLE_PLUGIN_AUTOLOAD=1
.venv/bin/python -P -s val/a275/extra.py > val/a276/extra.out
TMPDIR=$PWD/val/tmp .venv/bin/python -m pytest -q -p no:cacheprovider --noconftest --capture=sys -rA refmodel/tests/test_threads_a_last.py refmodel/tests/test_threads_a_handle.py > val/a276/tests.out
bash val/a276/replay.sh
.venv/bin/python -P -s val/a276/open_records.py > val/a276/open.out
```

## Disposition

* **2a — accept**
* **6a — accept**
