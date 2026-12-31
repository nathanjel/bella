| Review at 0de90ad3 | Verdict | What decides it |
| --- | --- | --- |
| I · A263 1 Implementation | **hold** | Duplicate event IDs in an accepted prefix, incomplete conflict checks, full gates outstanding |
| I · A263 3 Closed controls | **hold** | Writable canonical table and deadline from the wrong control |
| I · A263 5 Quality | **hold** | Wrong diagnostic locations and a failing new-schema return path |
| II · 1 CPython case | **accept** | 220 matching runs plus both direct pin environments |
| II · 2 Publish predicate | **hold** | A stale history can be returned VALID and known conflicts can be held |
| II · 3 First failure | **accept** | Original line 340 reproduced |
| II · 4 Scope and regressions | **accept** | 148 current tests, 8 + 9 original tests and five seeds passed |
| II · 5 Next sessions | **hold** | Names and fields ready, verdict behavior unsafe to freeze |

# A267 · Independent review of 0de90ad3

I compared 30e1e447, 7c50809b and 0de90ad3, including the two original test modules. H refers to refmodel/histories.py at HEAD, T to refmodel/tests/test_threads_a_publish.py, U to refmodel/tests/test_history_controls.py, F to FIRST-SESSIONS.md, C to CONTRACT.md and P to PACKET-A.md in val/core. Evidence links are relative to val/a267. No product admission follows from any result here.

## I · Closing A263

### Reproduction and the three adaptations

[replay.py](replay.py) runs A263 sources in memory with output redirected here. IDs, values and followup retain their original logic. I compared the input columns against the old TSVs and the retained pairs against the actual 60 rows in w182 in order.

* [Closure](closure.log) catches TypeError separately for the epoch and list, skips only operations on the two objects that can no longer be constructed, then runs the None and schema probes. I count 62 HELD, 25 INVALID and one VALID among the individual probes, plus 155/155 unexpected keys INVALID. The VALID is **required**. H625–626 chooses the original row's type before parsing. The raw reader did not acquire a field, default or new authority when the module name History was rebound. Adding extra=99 fails. U's test_original_wire spells out the old reader, wait, debit and pending records independently of the encoder. This proves insulation from an unrelated extension, not compatibility with modifying an existing class in place.
* [Followup](followup.log) gives PREFIX only at debit ticks 2 and 3. Tick 4 is INVALID. No off-row success in either driver on stock HEAD. Armed twice and G42's alien obligation both fail. The final VALID is in a deliberately broken copy.
* [IDs](ids.log) gives 121 domain comparisons, 22 bad ID payloads rejected, 81 ID slots rejecting 810 foreign domains and 243 plain/bool/subclass inputs, 30 bad integers and 99 illegal Values rejected. Total 1,182, plus 18 legal bool/int Values accepted. Public decoder rejections 5,265 + 248 + 1,188. [None/empty](values.log) preserves the distinction from missing.
* [Sweep](sweep.log) changes only the expected verdict for the five prepared variants (1, 5, 9, 13, 17). These change phase and deadline, outside C72's armed row. All 31 round trips, 4,491 frozen fields, 1,214 tuples and 1,648 mutated input containers check out. [Missing](missing.tsv) covers 1,015 + 168 keys, deletion and explicit MISSING each. All 2,030 + 336 are HELD with the indexed path or pinned read-source reason and the expected enclosing event, including the recovered 70 + 36. Ignore the old driver's status column which expects bare keys. I asserted the actual columns including the original expected IDs.
* [Mutations](mutations.log) relocates 521→634 (drop missing event), 648→742 (fabricated→unknown), 619→800 (publication→issue), 631→752 (one tick later, now the common due comparison), 726→921 (disable visible-only guard). All five isolated location checks pass. T failures respectively source + publish, source + required evidence + publish, own read, live wait, forward without store. Only that last negative kills the old survivor. Followup confirms INVALID no pending store becomes VALID complete. The [permissive reader](red.log) fails the kept test and both negative controls. These adaptations are faithful.

### The sixty decisions

[All pairs](pairs.tsv) give 2,293 INVALID and 75 HELD. Of those holds, 74 remove the change itself or its enclosing record. [Every retained edit](sixty.tsv) is listed with actual deletion, verdict, reason and event. My decisions below cover those rows in order, counting from one, excluding the header.

| Rows | Decision and independent premise |
|---|---|
|1|INVALID. −1 is outside the nonnegative clock even without start.|
|2–4, 5–7, 8–10|INVALID. The one authorized read fixes result 7, operand R1 and key x independently of operation, the reads tuple or its corresponding leaf.|
|11–14|INVALID. The reader's return has to finish. Losing event, generation, phase or the complete flag does not permit an open response here.|
|15–16|INVALID. There is only V0 even if the source is absent. There is no writer for S9 even if writes is absent.|
|17–29|INVALID. Slot zero is fixed at 7. None of the nine other graph domains or four other binding fields can turn the surviving 8 into 7.|
|30–34|INVALID. Four leave committed intact. The fifth still records a grant in an empty domain.|
|35–37|INVALID. Every remaining entry in obligations conflicts with the completed reader, including one whose phase is missing.|
|38–41, 42–45|INVALID. G1 and lock 2 are independently fixed. Deleting the Step copy or another Wait member cannot authorize G2 or lock 3.|
|46|HELD missing events. The fixture fixes the initial lock, not the fact that an open wait has actually been recorded. No step, pending grant, outstanding debit or final obligation survives to contradict completion. An extended script could complete and would itself need classification. Treating the missing collection as the one armed step would supply the missing evidence.|
|47–50|INVALID. Three preserve the open end. Without end the sole armed step with no outcome still excludes completion.|
|51–60|INVALID. Even without final, final.debits or the due field the bound debit 4 is due at 3 and the sole step cannot pay it. The seven other member deletions preserve the overdue final debt directly.|

### Assertions retained and strengthened

[1a](test_1a.py) and [1b](test_1b.py) are unchanged git show copies. 1b added the publish test to 1a. No pre-existing expected outcome was relaxed or reversed at HEAD. The 1b publish assertions are substantively identical, including the 4 missing-source checks. The new helper additionally asserts concrete tuple/dict shapes during navigation. T now mutates the original arguments list by saved reference, so it tests isolation from that list even if a decoder were to replace the raw slot. The previous append through the slot also implicitly required the slot still support append. Extracting _pending leaves the facts unchanged.

T adds the exact invalid-domain path, path and event on mixed end/result/generation and roots/arguments/open-end trials, the S9 reason or read leaf on missing branches, fixture.variant mismatch, unclassified fixture text and final binding value with no arbitrary event. It adds reasons and where applicable events for dependency/opaque, grant/cleanup, empty reads, wait generation/resource, completed armed wait and the later publication. The new test_forward_without_store pins INVALID, no pending store and Event(1). U is additional coverage, not a replacement for either original.

### What remains of each A263 prescription

See [probes.py](probes.py) and [results](probes.log), [more.py](more.py) and [results](more.log). The experiments change no production source. E1 means Event(1). A path index is zero-based.

| A263 request | Disposition at HEAD |
|---|---|
|1 · direct construction, nested immutability, protocol|Lifted. H90–119 checks exact domains recursively at construction. Lists are normalized only on the wire. The 18 [protocol methods](protocol.tsv) match after comma spacing. The carriers do not purport to execute transitions.|
|1 · partial evidence, nearest event, named mixed omissions and controls|Lifted on all requested samples. H583–695 retains field presence, context and location. H702–813, 837–953 check sources, operands, partial waits, graphs, completion, debts and obligations before H967. U tests partial conflicts, obligations, nearest IDs and constructor rejection. General precedence and agreement with construction still fail below.|
|1 · schema file exception and full gates|F12 and P11 adopted the exception. Full green lint and verify are unestablished. w178 records a clean-copy lint pass before the repair, two failed verifies and no passing rerun. w180 records a separate staging failure. w182 reports scoped checks only. I did not run project-wide or network checks. This is an open integration condition, not evidence that H broke a socket case.|
|3 · P11, C rows, independent model constants|P11 corrected. C72 and C86–88 adopted the rule and rows, using “session 1a” for the commit reference. H532–577 constructs equivalent data without tests and adds the debit alternative. The registry itself remains mutable.|
|3 · entire scripts, authority, advance, ordering, aliases, effects and obligations|Lifted on the supplied records. H856–953 compares known fields, binds allowed items, fixes sequence, PO, versions and dependency, handles consistent renamings and timing. H816–834 uses exact preimage identity. Extra publication stays typed HELD. Gaps remain on extensions and changing input.|
|5 · preserve old wire, refuse silent defaults, narrower types|Lifted in another form for today's controls. H494–513 has recursive Wire, Raw and a shared encoder. H580–617 uses _Fact and checked _Fields keys, with one History cast after construction. T removes Any. Required keys still use MISSING. Dispatch by row type protects old controls. The recommended new-schema path itself fails below.|
|5 · separate parsing and classification, duplicate logic, strict comparison|Lifted in another form. H619–673 collects facts first. H965 applies one local predicate to partial facts **before** typed construction. Only H702–748 determines declaration completeness, including missing kind/after. H521–529 and H676–694 distinguish True from 1. H767 rejects a repeated explicit armed obligation. Empty visible and forwarded reads both hold.|
|5 · diagnostic paths, events and tests|Partly lifted. Indexed omissions, first graph difference, no arbitrary graph event, explicit empty events, auxiliary reasons and the forward mutant are covered. Paths still fail in concrete cases below.|

### Reproducible gaps and necessary changes

**A. The Step ID checked can differ from the one built.** H663 reads event for context, H672 fetches it again for data. H772 and H887 use the first. H914 exempts the second from comparison and H612 constructs from it. In more.py a Step Mapping on the issue returns E1 then E2. The result is PREFIX with typed IDs (E2,E2), a publication owed at E1 and a dependency on E1. Re-encoding this very result is INVALID duplicate event. No concurrent thread or private access is needed. The double lookup predates HEAD. The new comparison now relies on the first ID for the row too, whereas 7c50809b compared the dependency to the constructed issue and held this record. Read each submitted field once, derive context and comparisons from the same captured value and test re-decoding every accepted result. Use that single snapshot in II.2 too.

**B. Contradictions can still disappear on ordinary dicts.** Delete pending-store's issue event ID and set both final.pending[0].event and the read's data dependency to E2. H887–895 accepts their agreement despite E2 already naming the read. Even if the pending ID also goes missing, the recorded read now depends on itself. Both give HELD. No completion of these holes can give distinct events and an issue dependency. Compare the known references to each other **and** against the other occupied event slots. Do not construct the missing ID. H867–874 also returns early on a count mismatch. Dropping the own read and changing the only pending owner to G42 holds despite G1 issuing and being the only live actor. Appending an extra event hides a recorded start of −1 on every local row. Check surviving invariant facts before holding an unclassified shape, without requiring the original pending final graph after an actual publication.

**C. The table is writable.** The 1a tuple of names became a plain dict at H566. With the digest changed in both record and authority the reader holds. Assign that same changed History to h._LOCAL_FIXTURES["binding-read"] and it becomes VALID. This needs access to a private attribute, not a crafted ordinary submission. The probe restores the entry in finally. Use a read-only mapping over an unaliased backing dict or immutable row lookup. Test failed assignment and unchanged verdict. The frozen History values alone do not freeze the mapping.

**D. Extensions can inherit the wrong deadline.** Change the armed Wait's deadline to None and tick to 26, with no debit. H908 uses 25 from the canonical row and returns INVALID expired deadline before recognizing the unclassified extension. There is no recorded expiry. Apply the fixed deadline only to the matching control or a genuinely fixed missing premise. Hold this complete extension with its typed history. Still reject tick 26 on the actual deadline-25 control and enforce unpaid debts independently.

**E. Diagnostics can blame an unchanged record.** In A263's own closure.log the reader with E12 prepended reports unclassified events[1], E1. Likewise inserting before either pending event blames events[2], E2. H871 assumes additions are suffixes. Report the first locatable deviation or the collection count if alignment is ambiguous. With the debit control unchanged except for Step.event=E9, H941 blames fixture.initial.debits[0].event, E1. The independent debit and final graph still agree. Point at events[0].event, E9 and mention the bound E1. H669 omits the enclosing path for an unexpected key. H632 collapses both E5 read slots to the identical missing source. Preserve the pinned single-read diagnostic. Include the slot on multi-read records, either in the reason with corresponding test updates or through an explicitly agreed additional diagnostic channel.

**F. New History subclasses cannot be returned.** This is a separate issue from A263's successful regression sample. Under the same simulated defaulted-int extension, select a new, nonlocal fixture. Without extra the result is HELD missing extra as required. With extra=99 the facts pass and _build succeeds, but H971 raises TypeError invalid Result.history. H119 requires the exact original History class. No accepted subtype path exists. Register the allowed concrete schema types explicitly for that slot or use composition with an explicitly supported record type. Keep unrelated subclasses rejected. Add a complete new-authority round trip as well as the old-wire tests. This is a defect in the advertised extension procedure, not a request to add a new semantic predicate.

[confirm.py](confirm.py) also runs the two affected controls against 7c50809b's own H and T in memory. [Comparison](confirm.log) shows the changing issue ID previously held on dependency and the no-deadline extension previously got PREFIX. The correct outcomes are a single self-consistent snapshot and HELD for the extension, respectively.

## II · Session 1b

### 1 · CPython case

**Accept for the specified pin.** [cases.py](cases.py) used two fresh exec chains under 3.15.2, one even and one odd, pairing alternating hash seeds 0 and 1 for 200 runs. Then one chain ran 20 more alternating trials alongside a separate busy process. Each exec ran the file as __main__ with -P -s, with an external 12 s alarm, no case timeout. No alarm, exception or output variation. [confirm.log](confirm.log) checks all 220 stdout and stderr files and the two direct invocations from F (UTC/C/80 and Europe/Warsaw/C.UTF-8/120, seed 0). All match the authoritative 3.15.2 JSON byte for byte, empty stderr, successful termination. The two lines are

```
[('parent', 7), [3, 5], ('reply', 8)] True True True
('end', 11) False
```

C-7-143, 144 and 145 have the same four header fields in the same order. 143 also uses section 7 (Concurrency), 144 and 145 shorten it to section 7. All three are P1. This next ID correctly uses P2+ and names the Library Reference start, primitive lock release/acquire and join. The expectation agrees. No identifier value, address, ordering by numeric ID or exception text is printed.

Lines 20–26 acquire before installation and successful start. Lines 10–15 check the tuple, list identity and values, compute 8 and release on the worker. There is no ready signal for the reply. Lines 28–32 copy the box after the grant and before go. Only the nested list is shared through the shallow copy and it never changes. The worker cannot append 11 until go. Lines 33–36 signal, join, inspect the tail and compare liveness. Output comparison checks the relationships. This is the launch and lock portion of val/core/handoff.py, with the separate last-drop work removed.

No circular wait under the stated pin. A pre-start exception or a true failure to start never reaches the second acquire. In the target there is **no assertion before try**. Either failed assertion or an exception computing/appending the reply runs the release. The worker then unwinds instead of waiting. Parent-side failure after start runs set and join. The gate can stay held at exit. No later operation needs it. This is not a guarantee under asynchronous interruption, starvation or bootstrap failure. In the pinned threading.Thread.start the native launch precedes the wait on _started. An interrupt there after launch but before line 27 can leave a non-daemon worker waiting on go. A worker failing before target entry could strand the parent. Neither is an ordinary path in this case. Wrapping start in an outer finally that always sets go would cover the interruption window, with join only after successful start. A harness watchdog still has a role.

[Failure controls](case_controls.py) and [observations](case_controls.log) cover prelaunch and simulated start failure, both sides' assertions and three deliberately wrong executions. A stale **copy itself** missing the reply changes line one. A stale direct index read after acquire can return the original nested list while copy is current. The wrong list in the probe does exactly that and both lines pass. A broken join can return while the worker is still blocked, then the worker finishes before the next observation. The probe makes the next load wait for that finish and again prints both lines. Even a missing publication guarantee can be invisible on schedules that happen to propagate the writes. The end may be visible well before termination. The program observes it after join and does not prove that join first made it visible.

Without sleep, assert the direct tail and length immediately after acquire, check the snapshot's nested identity and full contents and check the whole final box after join. A separate cleanup marker checked immediately on return strengthens termination evidence. None of these proves the instant of return from two later observations. Keep exact causes in the model. Do not insert another child-to-parent synchronization before the first read.

### 2 · Fixed predicate

**Positive and intended negatives.** H1100–1124 binds the first grant, installation of R2/S1 and R1/S2, launch, distinct live worker entry and its two reads with identity dependency. E6 writes the S3 reply based on E5. E7 releases the parent's gate on the worker, E8 grants it to the parent with a distinct ID, E9 reads exactly S3 and E10 records the three relationships while live. E11 set → E12 satisfied wait → E13 S4 end → E14 drop edge 2 → E15 actual exit → E16 observing join → E17 inspect end and dead worker. H1125–1135 checks tick and graph including the alias, retained edge, held lock, delivered grant and joined handle. The primitive does not require the acquirer to be the releaser. C §3 requires the actual releaser's history. This is the foreign-release and real-join part of +5, with go in this case. The queue and third role of +5 are outside 1b. The stale S2 control is precisely the −3 failure mechanism.

[Cause and interval results](probes.log) include the positive, all 17 cause changes including spurious causes on E1/E2, individual overlaps, swapped effects and invalid intervals. Each cause fails as wrong <operation> cause at its own event. The matching stale V1/S2/result fails as stale reply after publication at E9, not as fabrication. T373 onward checks exact distinct resource and generation errors, duplicate/absent grant, alias, ownership, synthetic exit, early end, stale end, wrong final graph and source controls. The 459 top-level deletions and [all 618 deletions](deleted.tsv) hold with field names. The four omitted read sources identify E5 twice, E9 and E17. The multi-read ambiguity is in I.E. [more.log](more.log) also covers all 136 individual publish sequence slots with a marker.

**Mutation ledger.** [matrix.py](matrix.py) walks all 17 × 27 Step fields and the remaining nested keys, tuple members and whole event positions, 644 locations total. Each receives a different schema-legal neighbor (including +1, a different literal, optional payload or changed tuple), a forbidden float, and a one-way substitution from another event. Each trial starts from the original, with the donor unchanged. The generator prefers the same field, then a same-named or compatible donor. Some columns such as callback are constant. The ledger records 119 unchanged same-column controls separately as well as a changed donor trial. Complex field replacements test the whole field, with individual descendant trials too.

[Every verdict, reason and event](matrix.tsv) · [all changed VALID rows](valid.tsv) · [counts](matrix.log). Of 1,932 changed trials, 1,880 INVALID, 52 VALID, none HELD/PREFIX or exceptional. All 644 illegal values failed. These are **all** the accepted changes in the matrix, grouping identical replacements by event number.

| Change | Events | Trials | Interpretation |
|---|---|---:|---|
|start i−1 → i|E1 through E17|33|Point intervals at the original end, still feasible. Neighbor and next donor coincide except at E17.|
|end i → i+1|E3, E7, E11, E15|8|Cross-generation overlap at launch, unlock, set and exit. No same-actor overlap.|
|invocation i → i+1|E3, E7, E11, E15, E17|9|Still unique within actor. A peer can use the same local number.|
|event E17 → E18|E17|2|Unreferenced terminal ID, once via the whole-event neighbor and once directly.|

This leaves 28 distinct target/new-value pairs and 27 distinct semantic changes. The 119 no-ops also pass. No fixed source, grant, generation, alias, dependency, PO or result change passed in these stable records. [Additional controls](confirm.log) accept consistent Event and Grant renaming, invocation 0 separately on E1–4, E8–9, E16–17 and −1 on E17. Invocation is an integer key scoped by generation, distinct from sequence, PO and time. I found no sign or density requirement for that key in 1b.

**Order.** H1045–1064 places effects in the earliest possible nondecreasing order by retaining the maximum start so far. The previous response constrains the same actor. A bound below that earliest possible point cannot be repaired by delaying any effect. E8 starting at 3, E12 at 7 and E16 at 11 each pass, also together in T. The checker rejects an acquire whose end precedes the earliest possible release. For this fixed script each adjacent pair is ordered by PO or by launch→entry, release→grant, set→satisfied wait or exit→join. No independent adjacent effects remain to transpose. The three attempted effect inversions fail even when the calls overlap. The tuple must describe effect order, not a log sorted by invocation time. If arbitrary serialization of keyed records is intended, that would need a separate input convention.

**False acceptance with changing input.** H1140 decodes one history. H1155–1163 reads the original mapping again, approves the second set of facts, then H1170 attaches the first history. Feed in probes.py is an ordinary Mapping with two successive event snapshots. With stale S2, parent as releaser or duplicate grant first, then the good tuple, each returns VALID containing exactly the bad events. Rechecking each returned history gives the intended INVALID by name. This issue already exists in 7c50809b. A caller need not mutate model globals. Use one recursively normalized snapshot for both structural and script checks, including partial records. A shallow outer dict copy is insufficient.

**Wrong holds on stable input.** H1158–1161 skips all script contradictions for any missing event slot, a different count or truthy polls/cuts. Explicit MISSING is truthy. S2 stale + omitted polls is INVALID, yet S2 stale + polls=MISSING, cuts=MISSING or a missing last step is HELD. A marker alone gets unclassified publish script instead of missing polls/cuts. Insert a fresh successful third acquire on the same held gate immediately after E8, with a new event and grant and no intervening release. This is HELD unclassified publish script. It is never VALID, but C34 and the primitive row already prove INVALID. Check the known gate transitions in this fingerprint before falling back to an unclassified count. No general matcher is needed.

H979–995 treats a missing pattern ID as a wildcard on every use. Delete E4.generation and put the parent on E7. Other worker slots, ownership and the distinct parent remain known, yet the result is HELD. Delete E7.event and set E8.cause to E1, already occupied by the initial grant. Again HELD. Delete E8.grant but leave the final delivered grant equal to the first. Again HELD. Start E17 at 18, omit its end and retain tick 17. Again HELD. Check all surviving equalities, inequalities, references to occupied IDs and each bound against the tick without supplying missing evidence. Return the specific absence only if consistent. Retain the existing missing-source controls.

**Authority.** A raw-only digest change is INVALID at fixture.digest. Replacing both digests by “other” passes H1143 because it tests only nonemptiness. Unlike C72's three local controls, C70 requires independent binding and does not give a literal digest for 1b. T defines a fingerprint digest, not a hash of the case file. With an independently trusted Fixture this is a trust boundary. For a predicate claiming only this one fingerprint, bind that known digest or require an explicit independent registry and hold unknown evidence. Do not infer identity merely from a nonempty string. No changed raw digest passed against the original authority.

### 3 · Red test

**Accept.** [more.py](more.py) substitutes the account's test-local rule into the actual 7c50809b module. It retains the typed history and promotes successful structural decoding to VALID. The good and overlapping records pass. The stale record still decodes with E7 gate release and E8 cause E7, grant 2. Only E9's coherent observation changes from V2/S3 to V1/S2 including result. The first failing assertion is the original line 340, expecting INVALID and getting VALID, exactly w180's direction. [Log](more.log). The committed test then passes against the real checker. The experiment establishes the failure mechanism. A final commit cannot establish the historical order of edits.

### 4 · Scope and regressions

**Accept.** 30e1e447 → 7c50809b changes H, T, the objects.py export and the one case/expectation. 7c50809b → HEAD changes H, T, U and removes only timeout=3 in the case. The expectation did not change. From 5322b575 the only objects.py diff is the six-line import/re-export at 112–117. No order search, general handoff matching, cross-root visibility decision, executable transitions, scheduler, header, pipeline, runtime, registry or baseline changes. git diff --check is clean.

[Combined pytest](tests.log) passed 165/165, comprising 8 original 1a, 9 original 1b and 148 current refmodel/tests. [Selftests](seeds.log) matched CPython for 5,040 operations in 84 worlds on each of 0, 1, 2, 3 and 20261031, with 1,190, 1,364, 1,308, 1,276 and 1,172 deaths respectively. This is scoped regression evidence only.

### 5 · Frozen surface and readiness

[api.py](api.py) compares [the original H](original_1b.txt) with HEAD. [Results](api.log) show all 52 dataclasses including _Id retain their field names, order, declared types and defaults and the same constructor parameter order. Verdict still has the same four literals. Result still has verdict, reason, event, obligations and history. [Protocol](protocol.tsv) has 12 literal matches and six differing only in comma spacing. The three functions and four main types in objects.py are the H objects. Import IDs, MISSING, Step, Graph, etc. from refmodel.histories or objects.histories. They are not direct objects.py exports. No consumer brief requires those direct exports. Wire annotations have narrowed and direct invalid inputs now raise TypeError. Reason strings have changed beyond the pinned messages. The name stability claim holds. The claim that any new History subclass can be returned does not.

[Codec fragments](consumers.py) and [results](consumers.log) check carriage of downstream facts without implementing any downstream predicate. Use decode_history with independent authority. For a complete unclassified script, consume its typed history and discharge the named classification in the appropriate predicate. Do not require decoder VALID, silently discharge unknown authority or invent a missing fact.

| Session | Available at HEAD and remaining work |
|---|---|
|3a|Root, Alias, Graph.bindings, Read.source/version, Write.before/after, Step.generation/sequence/po/roots and dependencies are present. Both old reads on one or two backings and both matching same-valued sources round-trip typed HELD. S9 fails as invented. Omission holds at the read. The new accepts_order in thread_order.py must distinguish the two declared writes and check the root cycle.|
|2a|Heap, decref, _dealloc and RefWeak exist at objects.py 370, 425, 448 and 1472. Owned, Strong, Weak, Change, Debit(number, edge, root, version, target, payer, event, due), callback, cause and completion suffice for the named data. A paid debit does not remain in final.debits. Commit.displaced is a protocol carrier, not a Step field. Give removal/payment a common debit number in the operation arguments and bind edge, target, payer and version in check_last. Callback order and zero are script events. No automatic check or dedicated Step.debit field was promised.|
|6a|Generation is distinct from a recorded ident. ResourceState, Step.resource/cause/completion/cleanup, Notification.cleanup and result/argument tuples can carry synthetic versus actual state, map observations and the join right. The right has no dedicated nominal ID. Model it on the handle resource with its generation in check_handle. The prelude anchors at 424, 443 and 450 still name _ThreadHandle, _set_done and join.|
|9a|F80 explicitly puts the separate brief outside the set. P27,84–86,146 describe validation/thread_callers.py, validation/thread_a/callers.tsv and the future check_edges. The required-edge list is independent and variant-specific. C++ ~Owned is a caller symbol, not the Python Owned record. No additional frozen model symbol is required in that text. I cannot certify an unseen 9a brief.|

No promised predicate is missing from step 1. The four named consumer predicates are work for their respective sessions. The field surface is usable as it stands. **Hold dispatch** because F87 and P27 require an accepted/frozen 1b base before the four lanes and the verdict defects above affect that base. No public field rename is needed. The checkout has val/core/handoff.py and handoff.out. It lacks val/a253 and val/a217, including the referenced pin.jsonl, more.py/out and AZ recording inputs. This is an evidence availability issue separate from model coverage.

#### Exact replacement text for the planner

* F12's file rule, if it is to describe the repair as well, should read “After the first test, put the schema and decoder in refmodel/histories.py, re-export the public interface from refmodel/objects.py and keep additional control regressions in refmodel/tests/test_history_controls.py.”
* F87's input sentence should read “Use the schema exported through refmodel/objects.py and the launch and lock portions of val/core/handoff.py lines 11–36 and val/core/handoff.out lines 1–2.” For F133 use “Use the merged 1b records and val/core/handoff.py lines 16–27 with val/core/handoff.out line 2.” Retain the separate AZ comparison. In copies used for dispatch, supply the other cited archives or point to their actual accessible locations.
* F91's ambiguous observation sentence should read “At the parent's post-acquire read, substitute the child's earlier observation of the installed box, keeping its matching version, source, payload and result and leaving the actual unlock and successful grant intact.”
* F93's first sentence should read “Replace the reader with check_publish implemented in refmodel/histories.py and re-exported by refmodel/objects.py.” For P12 and P38 use “Add the typed conformance/cases/C-7-146_publish.py before implementing check_publish in refmodel/histories.py and exporting it from refmodel/objects.py.”
* F's integration paragraph says only the integrator generates both records. w180 records delegated generation, and w182 a byte-identical rerecording. The git diff alone cannot identify who ran the harness. To record that division of labor use “The integrator or the assigned case worker generates each new pin record with the pinned CPython harness after checking the case output, and only the integrator updates shared tables.”
* For the missing 9a pointer at F80 use “After 1b, use PACKET-A step 9 and its evidence requirements for 9a's symbol mapping and independent required-edge check under validation/.” This is a pointer to the material available here, not evidence that a separate brief was supplied.

Keep C25, C34, C70–72, C86–88 and §3 intact. Their requirements for fixed facts, priority of contradiction, closed authority and matching grants are the grounds for the code changes. There is no reason to weaken the contract to permit the counterexamples. To make the input convention explicit, add “For the fixed C-7-146 witness, serialize events in effect order and capture each submitted fact once for both the verdict and the returned history.” For H623's extension advice until I.F is repaired use “Keep the original schema for these rows and add a new schema only when Result can retain it and both old and new wire samples round-trip.”

### Reproduction

Run from the checkout root with core dumps disabled and bytecode writes disabled. The original copies came from git show of T at 30e1e447 and 7c50809b and H at 7c50809b. Use the same interpreter for every command. Pytest uses --noconftest to avoid the root compiled-program cleanup fixture writing temporary build notes outside the review and -o addopts= for serial runs. No model conftest is needed. Hypothesis data is local. The replay's red and mutant failures are intentional. The two original files also passed [8/8](1a.log) and [9/9](1b.log) separately, and the [standalone module](standalone.log) passed all ten current tests.

```sh
ulimit -c 0
export PYTHONDONTWRITEBYTECODE=1
export HYPOTHESIS_STORAGE_DIRECTORY=$PWD/val/a267/hypothesis
TMPDIR=$PWD/val/tmp .venv/bin/python -m pytest -q -p no:cacheprovider --noconftest -o addopts= val/a267/test_1a.py val/a267/test_1b.py refmodel/tests
for seed in 0 1 2 3 20261031
do
    .venv/bin/python -m refmodel.selftest --seed "$seed"
done
.venv/bin/python -m refmodel.tests.test_threads_a_publish
TZ=UTC LANG=C COLUMNS=80 PYTHONHASHSEED=0 .venv/bin/python -P -s conformance/cases/C-7-146_publish.py
TZ=Europe/Warsaw LANG=C.UTF-8 COLUMNS=120 PYTHONHASHSEED=0 .venv/bin/python -P -s conformance/cases/C-7-146_publish.py
.venv/bin/python val/a267/cases.py
.venv/bin/python val/a267/case_controls.py
for task in replay matrix probes more api consumers confirm
do
    .venv/bin/python -m val.a267."$task"
done
```

### Final decisions and lifting conditions

| Part | Verdict | Exact action to lift |
|---|---|---|
|I · A263 1|**hold**|Capture event once, validate and build from the same fields, reject the impossible ID, ownership and timing combinations in I.A–B and retain their missing-only controls. Record clean unchanged lint and verify results for the reviewed tree at integration.|
|I · A263 3|**hold**|Make the canonical lookup read-only with no writable backing reference. Require the returned typed script to be the one checked. Enforce known conflicts before holding extra steps and hold the no-deadline extension in I.D. Keep the 1a old-wire VALID.|
|I · A263 5|**hold**|Correct the displaced-event and debit paths and ambiguous locations in I.E. Make registered extension results constructible and test a complete and incomplete new record alongside the four frozen old samples. Keep the five mutant checks.|
|II · 1|**accept**|The requested case reproduces and exposes the specified observations.|
|II · 2|**hold**|Run the fixed predicate on the decoder's one captured record. Check known actor, cause, grant, interval and stale-read conflicts even with missing peers, markers or extra steps. Reject the extra successful grant. Give omitted keys and markers the same specific reasons. Pin the fingerprint digest or document and enforce its independent authority. Add the II.2 counterexamples and require each VALID history to pass rechecking.|
|II · 3|**accept**|The intended stale-read assertion fails first.|
|II · 4|**accept**|Scoped changes, original modules, current suite and seed comparisons checked.|
|II · 5|**hold**|Close the preceding model holds and freeze that corrected 1b base. Align the file and evidence pointers above, supply the cited intake material to the consumer worktrees and identify the applicable 9a brief or adopt P step 9. No downstream engine is required to lift this hold.|
