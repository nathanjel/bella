| Point | Verdict | Evidence or required change |
|---|---|---|
| 1 · Brief | **hold** | Known conflicts masked by missing evidence, event IDs lost, unchecked constructors and open acceptance gates |
| 2 · First failure | **accept** | Reproduced the exact red assertion. Four of five mutations caught |
| 3 · Closed fixtures | **hold** | Names restricted, scripts underconstrained. Three contract rows missing |
| 4 · Scope | **accept** | Model only. 127 earlier tests and five seeds green. Median paired import cost +50.83 ms |
| 5 · Quality | **hold** | Partial evidence, extension compatibility, diagnostics and negative coverage |

# Independent review of 30e1e44 · Packet A, session 1a

Paths below use H for `refmodel/histories.py`, T for `refmodel/tests/test_threads_a_publish.py`, O for `refmodel/objects.py`, F for `val/core/FIRST-SESSIONS.md`, P for `val/core/PACKET-A.md`, C for `val/core/CONTRACT.md`, and W for `val/w178-REPORT.md`. Review artifacts are relative to `val/a263/`. All runs use CPython 3.15.2 with .venv/bin first, bytecode writes and core dumps disabled. No network, builds, tracing, debugger or git mutations. The pytest commands use the requested temporary directory and cache settings with `--noconftest` because the repository-wide autouse fixture writes build notes in the temporary directory even for model tests. There are no model conftests. Hypothesis storage is local to this review.

## Scope and acceptance evidence

* **Met** for model isolation (F10–12, P36, C178). `git show --stat HEAD` shows only H (+745), O (+6) and T (+253). O112–117 imports and re-exports the module, History, Fixture, Result, Transitions and both codec functions. No previous lookup or lifetime code changed. H9–12 imports only schema and typing support. H424–448 is a protocol with empty bodies. H492–745 walks supplied records, checks local facts and classifies local controls. T4–10 imports pure test helpers and model definitions. No release checker, order search, cross-root visibility decision, transition engine, operating-system operation, thread launch, scheduler, header or product change. C7–15,25–36,180–195,201–207 remain constraints for later replay.
* **Met in another form** for the public entry point, **missing** literal file-list compliance (F12, P11,38–40). The separate H module is additional to the two named files. W5 calls the split permitted. The written brief says to change only O after T. Record the exception explicitly in F12 and P11 by adding “The schema and decoder may live in refmodel/histories.py and be re-exported by refmodel/objects.py.” No need to move the implementation if that exception is adopted.
* **Met** for handoff content (F56, P36). W7–25,61–79,81–122 record the asserted failure, schema and API names, verdicts, changed sources, seed outcomes, time and pending legs. T17–19 exercises the pin value directly. F68–80 reserves the test and defers the conformance case to 1b.
* **Missing** full all-zero acceptance (F56–66). W101–115 reports unchanged `make lint` exited 2 with unrelated untracked val/ files, exited 0 in a clean source copy. `make verify` exited 2 twice, 770/786 then 768/786, with socket failures, a timeout and a buffering difference on the diagnostic run. W115–120 gives no passing full rerun. These are historical outcomes, not evidence that H caused a regression. The scoped review does not rerun project-wide gates. Require successful unchanged lint and verify on a clean checkout in a suitable environment before claiming F56.

## 2 · First failure and sensitivity

**Met** for the failure mechanism and the retained test (F14–23, P7,11,36). T16–32 declares x=7 and literally reads it, gives R1, V0, S0, live G1, E1, Event(1), [0,1], pin, digest, x86-64, CPython variant, identical graphs and empty obligations. T35–50 accepts the positive, deletes only the source in a deep copy, checks HELD with Event(1) and `missing source`, then changes only S0 to S9 in a fresh copy and checks INVALID, Event(1), `fabricated source S9`. T9–10 uses the production entry point. The raw mapping permits omission before constructing a new Read.

`permissive.py` compares the recorded version and payload with the independent initial binding and ignores the source. It temporarily substitutes that reader in the kept function, then runs the three cases separately so the first failure cannot hide the third. `red.log` shows VALID three times. The kept test fails at T43 with `assert 'VALID' == 'HELD'` after a passing positive. Independently S9 fails VALID vs INVALID. This reproduces exactly W9–21 and F19, including the direction of the assertion. W25 says S9 was added after red. A single commit and a reconstruction cannot independently establish edit chronology.

`mutations.py` makes independent single-line changes in five copies. It checks which package was imported and runs the unchanged eight tests in each. See `m<line>.log` for failures and the additional location check.

| H line | Change | Only kept test that failed |
|---|---|---|
|521|Remove missing event attribution|test_source_required at T44|
|648|Change “fabricated” to “unknown”|test_source_required at T50|
|619|Call the publication obligation “issue”|test_issue_and_own_read at T213|
|631|Delay overdue rejection one tick|test_live_wait_and_debits at T196|
|726|Replace the visible-only check with a test for an impossible kind|**Survives** all eight|

The survivor leaves the source test credible but exposes an uncovered branch. Add a copy of the complete binding read with only `kind="forward"` and require INVALID, `no pending store`, Event(1). The positive pending-store case should still give PREFIX.

## 1 · Implementation and handoff, item by item

### IDs and immutability (F28, P11,153)

**Met** for domain identity, wire validation and decoded immutability. **Missing** runtime enforcement at direct record construction. H15–76 defines eleven distinct frozen slotted types. H79–82,525–550 insist on exact types, including IDs inside tuples, optional slots and Root-valued data. `ids.py` found 121/121 ordered domain comparisons correct at payload 1. Writes to every ID failed. All eleven constructors rejected both True and an int subclass. See [field matrix](ids.tsv), [public decoder trials](public-ids.tsv) and [totals](ids.log).

| Coverage | Direct construction | Decoder |
|---|---|---|
|81 nominal ID slots across all dataclasses, including inherited fields, tuple elements, optional IDs, protocol records and Result|All 810 other-domain substitutions and 243 plain int, bool or int subclass substitutions accepted|All 1,053 rejected by the actual field parser|
|15 integer slots, bool and int subclass|All 30 accepted|All 30 rejected|
|9 Value slots permitting Root|All 99 other ID or int subclass trials accepted|All 99 rejected. Exact bool and int are legal values in their own right (18 controls)|

The public test exercised every reachable slot across the ten records below and a supplemented record with Outcome, explicit obligations, nested Value, causal and callback references. Empty ID tuples were populated for the negative, optional None replaced, ID payloads retained where present. All 5,265 nominal ID, 248 bad integer and 1,188 bad Value trials were INVALID. The other 22 slots are outside History, including Claim and Reservation positions. There is no public raw path to those, so the field parser was also tested directly.

H85–327,332–421 provide annotations and shallow freezing, with no constructor validation. For example, `replace(step, epoch=Generation(1))` succeeds and re-encoding it gives INVALID at decode. Passing a list directly as arguments leaves the frozen Step externally mutable (`closure.log`95–97). Static checking helps typed clients but cannot protect dynamically supplied records or the independently supplied fixture. Add a shared post-init validation of exact declared ID and integer domains, optional members and tuple element types, rejecting mutable constructor inputs or copying them recursively. Keep the existing raw path for incomplete evidence. Add direct-constructor regression tests alongside T63–89.

### Codec, records and obligations (F28–30, P11,38)

| Requirement | Finding and evidence |
|---|---|
|Both graphs, live generations, aliases, roots, versions, sources, resources, strong edges, weak phases, owners, pending debits, grants, external inputs|**Met**. H118–236,307–315 and T159–246. Empty domains explicit. H459–470 preserves ID leaves.|
|Fixture, mode, evidence digest, allowed items, branches, target, variant and epoch bound before replay|**Met** for independent equality at H499–511,577–580,590–591,736–743 and the raw-only mismatches in `closure.log`56–66. **Missing** a closed definition of the trusted control, discussed in §3.|
|Event, generation, epoch, sequence, program order, invocation bounds, phase, substep, operation, arguments, roots, dependencies, cause, callback, source, versions before/after, result/error, ownership delta, cleanup, completion|**Met**. H85–143,239–281. Read inherits Binding. Write carries pre-version and post-binding. Error preserves owned exception, type, site, arguments, context, chain and suppression. This preserves facts for later replay.|
|Poll units, counters, limits, resets, requests, service and cut domains|**Met**. H284–315 and populated T242–246.|
|Issue, forwarding, whole publication separated, no global visibility decision|**Met**. H127–143,566–570,685–707, T200–221. The prefix retains V0 publicly, S1/V1 pending, own forward of 8, publication owed by G1 at Event(1). Adding explicit publication at Event(3) round-trips HELD.|
|Live wait, debit and owned error|**Met** for the listed examples. T159–197,224–246. Wait attempt 3 with absolute deadline 25 gives PREFIX armed/G1/Event(1). The second prefix also has debit/G1/Event(1). Tick 4 past due 3 gives INVALID for debit 4 even without polls or final aliases. The owned error, context, chain, poll and cut survive HELD.|
|Round trips, equality, deep immutability|**Met** for canonical wire records. `common.py` captures the nine histories passed to T53–60 and adds the empty-read T155 case. `sweep.py` checks these ten, an expanded record and 20 distinct variants. See [run](sweep.log) lines 1–32.|
|Four verdicts and reasons|**Met** for the controls, **missing** in general. H318–327,473–475,616–652,655–745. VALID complete, HELD for absent/unclassified evidence, INVALID for proven conflicts and PREFIX with obligations all occur. Unknown name, opaque operation, added dependency, missing read, publication and owned error hold. Complete unclassified records keep typed history. Missing fields withhold it. Event attribution, precedence and classification exceptions follow.|

The 20 variants comprise five each changing read IDs and bounds, wait phase and deadline (including None), forward IDs and end times, or owned-error arguments and context. Each passed both `encode_history(decoded.history) == raw` and typed equality after another decode, strict leaf-type comparison, hash and verdict checks. Across the 31 cases I attempted assignment and deletion at 4,491 fields and indexed replacement and deletion at 1,214 tuples including empties. All failed. I then decoded list-backed equivalents and mutated all 1,648 source lists and mappings. No change leaked into the result. List input is normalized to tuple output (H532–537), so arbitrary list spellings do not round-trip literally. T85–89 tests that normalization separately.

### Missing evidence (F28–30, C25,34)

**Met** for presence and field name, **missing** for all available event IDs. [Every trial](missing.tsv) uses both deletion and the actual H455 sentinel at every mapping key, including all nested tuple members that are records. IDs are atomic on this wire. Over 1,015 keys from T's ten schema-complete cases (including prefixes and typed HELD), 2,030/2,030 returned HELD with exactly `missing <field>`, zero exceptions, zero VALID, zero defaults. This includes 105 explicit None and 242 empty-tuple positions. H519–524,536–544,562,581–583 distinguish those valid values from absence. The supplementary expanded case adds 336/336 holds. Invalid controls are handled below.

I also substituted None and () separately at **every** key ([values.tsv](values.tsv)). The field parser recognized None as present in 206 T positions and ill-typed in 809, and () as present in 444 and ill-typed in 571. None of those inputs set the missing flag or raised out of the public decoder. The expanded case adds 336 substitutions. Public diagnostics still conflate an empty event sequence with an absent one in H673.

H554–557 propagates only a Step ID. All available Step IDs survived, including when a nested dependency ID was deleted. An absent Step.event or an unassociated graph field cannot supply an ID. For **35 other keys, 70 trials**, Event(1) was present and lost. Both forms fail for each of the following.

* Debit case, fixture.initial and final, debits[0].{number,edge,root,version,target,payer,due}.
* Forward case, final.pending[0].{owner,binding} and its binding.{root,key,version,source,value}.
* Error case, fixture.initial and final, grants[0].{grant,resource,owner,phase}, and cuts[0].{states,roots,candidates,nodes,edges,scratch}.

The supplementary case adds 36 such trials including Obligation. Carry the nearest valid event on entry to Debit, GrantState, PendingStore, Obligation and Cut records outside Steps. Keep the enclosing Step for a reference such as Dependency.event. Carry the indexed path for ambiguity or when the ID itself is absent. Preserve the exact T44 and T50 reasons.

### Contradiction precedence (F28, C34–36)

**Missing**. [Every pair](pairs.tsv) contains the changed path, deleted path, whether deletion erased the edit, verdict, reason and event. Starting from the appropriate reader, wait or debit case I applied each of the 29 contradictions in T46–50,70–74,107–122,127–139,148–153,178–196 separately, without carrying forward a prior omission. All were INVALID alone. I deleted each single field from the resulting mapping, including fields added by a mutation. Of 2,368 pairs, 2,234 gave INVALID, 134 HELD, none raised or gave VALID/PREFIX.

Here is the complete HELD list grouped by identical path sets. Each listed deletion is a separate trial. S means events[0], R means S.reads[0], B means final.bindings[0], W means S.wait, D means final.debits[0]. Braces expand to individual fields.

| Contradiction | Deletions retaining the edit that returned HELD (60) |
|---|---|
|S.end = −1|S.start|
|S.result = 8|S.operation, S.reads, R.value|
|S.roots = (Root(9),)|S.operation, S.reads, R.root|
|S.arguments = ("z",)|S.operation, S.reads, R.key|
|S.end = None|S.{event,generation,phase}, complete|
|R.version = V1|R.source|
|R.source = S9|S.writes|
|B.value = 8|final.{live,aliases,resources,strong,weak,debits,grants,pending,obligations}, B.{root,key,version,source}|
|Committed grant|final.grants[0].{grant,resource,owner,event,phase}|
|Cleanup obligation|final.obligations[0].{phase,owner,event}|
|W.generation = G2|S.generation, W.{resource,attempt,deadline}|
|W.resource = Resource(3)|S.resource, W.{generation,attempt,deadline}|
|Complete live wait|events, S.{event,generation,end,phase}|
|Overdue tick 4|final, final.debits, D.{number,edge,root,version,target,payer,event,due}|

The other 74 HELD pairs deleted the changed field or an ancestor. For **each** of ten non-Source domains at R.source and each of R.{version,value,root,key,source} mutations delete events, S.reads or the changed R field. For each of six S changes (end −1, result, generation, roots, arguments, end None) delete events or the changed field. For fixture.variant delete fixture or fixture.variant. For B.value delete final, final.bindings or B.value. For each grant/obligation insertion delete final or its changed collection. For each W change delete events, S.wait or the changed W field. For completion delete complete. For overdue delete tick. No other pair held.

The blanket expectation of INVALID cannot be satisfied when the remaining input is identical to a normal omission. Even among the 60 retaining an edit, deleting the other premise can remove the proof, e.g. start for an interval comparison or due for a deadline comparison. Apply C34 to the facts left and the independently closed rule. Do not infer a missing source. Clear failures include these.

* B.value = 8 plus missing final.aliases still contradicts the immutable final value 7. H638–640 skips the entire comparison when one child is incomplete.
* W.generation = G2 plus missing W.deadline still conflicts with S.generation = G1. H597–602 loses the whole Wait. A complete open step also remains unfinished without its phase, event or owner (H595–596,635–637).
* Tick 4 with D.due = 3 and only D.edge missing still proves overdue. H537,581–582,620–622 discard the debit. Analogously, losing a committed grant's owner does not remove its recorded phase.
* S9 plus missing S.writes holds at H522–523,646–649. The single-reader script cannot supply a writer. Missing writes in a general script may instead leave declarations open.

**Fix.** Retain per-field facts and presence through validation, separate from typed construction. Compare known leaves against the bound initial and fixed final graph, check partial Wait pairs, track unfinished end and outstanding grant/debit facts independently of the ability to construct an Obligation, and close the one-reader source set at initialization. Run the applicable closed-script contradictions on partial data before H741, then return the first specific absence if no conflict is provable. Keep unresolved cases HELD. Add the above mixed negatives and their missing-only controls.

### Typed protocol (F31–54, P153–176)

**Met in another form** for literal typography, **met** for all signatures. [Character comparison](protocol.tsv) pairs each F34–51 line with H431–448 using its original annotation substrings, suppressing self, Python argument names and function syntax. It also checks the runtime protocol member set, resolves all hints, and rejects added parameters or defaults. Twelve match literally. Only the space after the tuple comma differs in claim, validate (twice), writer_prepare (twice), publish, retire and cleanup. Removing that space yields 18/18 exact matches, including order and union arms.

H79–115,330–429 represent the deadline, five reasons, owned edge and generation, exception site and chain, active ticket with roots and epoch, Wait retained by Armed, event/reason/grant in Outcome, claim and versions/sources, retry restoration, commit transfer and displaced debits, receipt of Owned or Error and optional Clean on notification. F54/P176 consumption, race resolution, retry, rollback, single transfer and synthetic absence are future behavioral obligations, partly comments, not enforced transitions. H421 permits None for synthetic. The signatures alone cannot prove linear use or prevent a constructed synthetic notification from carrying cleanup. No implementation was requested in 1a.

## 3 · Closed fixtures and the next two consumers

**Missing** a consistent closure rule. F16–20 and F28–30 require a one-reader x=7 control, live wait and pending-store records. P11 says “well-formed fingerprint”. P38–40 and F89–93 describe the actual publication fingerprint, with start, foreign unlock, acquire, live parent observation and real join, in **1b**. T16–50 has none of those transitions. P11 is **met in another form** if “fingerprint” means a complete local schema example, **missing** if it means that publication history. P11's immutable graphs, IDs, intervals, variant, target, issue, forwarding, publication and positive/omitted/invented verdicts are otherwise present subject to §1's defects. P36's positive before one-fact rejection and exact named reasons are met by T35–50. Several auxiliary negatives assert only verdict or event (T74,110,118,122,135,139,153,156,181,184), so those do not independently establish a targeted rejection reason.

C70 requires a separate row for each additional fixture or HELD. C74's C3 has two writers and cross-loads. C77's Publish row requires the actual fingerprint or a specified cause control. C188 describes a wait transition. None of C72–95 closes the three local scripts H489 names. H655–733 nevertheless grants VALID or PREFIX. Treating every local record as HELD would defeat F18 and the prefix controls. Restrict explicit exceptions to these model controls.

### Reproduced boundary

* [Closure run](closure.log) 1–54. Twenty-seven changes of name including swaps, nine changes of mode, seven extra-event insertions and 155 additional keys across every mapping in the examples gave **zero VALID**. Unexpected keys are INVALID at H559–561. Nonempty unknown names are HELD at H670–671 when structurally consistent. Validity requires one pin read here. An actual live wait implies an unfinished call and a pending store implies outstanding publication, so marking either complete fails at H635–637.
* **Outside the specified scripts, VALID is possible.** H577–580 compares the raw submission with the supplied fixture. If only raw metadata changes it rejects. If both agree, H667–675 checks presence and a few categories, with no lookup of the authorized digest, platform, variant or initial graph. `closure.log`55–81 shows VALID with target, variant or digest equal to "other", a different binding y=999 under the original x=7 digest, two conflicting x bindings, or unrelated extra resource, alias, generation or grant. Even keeping the original independent Fixture fixed, changing only the event end to 5 at tick 1 or sequence to −5 still gives VALID. The caller cannot get VALID with a fourth name through an ordinary typed mapping, but a name is weaker than a closed fixture.
* Invalid prefixes also pass. See `closure.log`83–92 and [follow-up](followup.log)1–9. Additional item 999 alongside 74, invented issue result, duplicate sequence, missing dependency represented by (), or writing V0 back without advancing it get PREFIX. C36 explicitly requires advancing versions. H595–596,616–627 concatenate derived and explicit obligations. The same armed obligation can appear twice and an alien obligation with non-live G42/Event(42) passes. The deadline control is correct at ticks 2 and 3 (PREFIX) and 4 (INVALID). The extra probe at the end of `followup.log` verifies that the surviving H726 mutant turns INVALID into VALID.

### Exact documentation and implementation changes proposed

Replace P11's first-failure sentence with “In 1a, test_source_required deletes only the source from the closed binding-read control in CONTRACT §1. The publication fingerprint first runs in 1b.” Insert the following before C72 and append the three rows to that table.

> The following three model-only controls bind the complete fixture, graph and step data constructed in refmodel/tests/test_threads_a_publish.py at 30e1e44, with no hidden fields or other effects. Allow only the stated debit alternative, consistent renaming of event IDs and nonnegative timing changes respecting program order, deadlines and the recording tick. An unlisted extension is HELD unless a known contradiction already proves INVALID. No local result admits a product execution or a cross-root order.

| Fixture and authority | Transitions and allowed projections | Reject |
|---|---|---|
|binding-read / 1a, pin, x86-64, cpython-3.15.2, _reader|G1 reads only x=7 at R1/V0 from S0 visibly, same final graph, complete without obligations, VALID|Fabricated S9, forwarding without a store or changed final binding. Hold omitted source.|
|live-wait / 1a, pin, x86-64, cpython-3.15.2, _prefix and test_live_wait_and_debits|G1 waits on held lock 2, attempt 3, deadline 25, armed without response, optionally debit 4 due at tick 3 in both graphs. PREFIX lists armed and any debit with G1 and the event.|Wrong generation or resource, completed live wait or overdue debit|
|pending-store / 1a, compiled model, x86-64, only item 74, test_issue_and_own_read through the own read|G1 issues x=8 from V0 to V1/S1 then forwards S1 to its own read with the issue dependency. Public x stays 7. PREFIX owes publication by G1 at the issue event.|Wrong owner, order, version or forwarding source. Hold the additional publication for later replay.|

These rows would add authority for the local controls. Fixture metadata for the live-wait row stays bound to its armed control, so a separate prepared/deadline variant may still round-trip as HELD. Store canonical data in the model independently of submissions, without importing tests. Match the entire authorized fixture and its exact allowed set with H478's type-sensitive comparison. Check script shape, bounds, unique sequence and actual pre/post versions, sources, effects, graph domains and obligation identities before returning VALID/PREFIX. Reject known contradictions even when a sibling field is absent. Hold unlisted extensions with their typed history when complete. Test each row's rejection witness including a one-field wrong-forward negative.

F91–93 needs **structural decoding** of both the publish positive and a matching stale source/version/value, then `check_publish` decides the actual handoff. F115–119 and P13,46 need the fixed sources and alias/PO evidence even for feasible projections without a global decision. In 3a the root checker can distinguish an earlier declared equal-valued write from the latest, and both from invention. Neither consumer can require decoder VALID before replay. H655–665 already keeps the complete history on an unclassified HELD. Preserve that distinction from missing data (H741–742) and from a missing authority that the consumer itself cannot discharge. Keep 3b causality and 3c visibility separate.

## 4 · Scope checks and import cost

**Met** for the focused acceptance commands. [checks.log](checks.log)13–37 records the reserved test, 8/8 in the new module, eight standalone ok lines, then 127/127 earlier tests with T excluded. Lines 38–52 show 5,040 operations over 84 worlds and model == CPython for **each** seed. Death counts were 1,190 (0), 1,364 (1), 1,308 (2), 1,276 (3), 1,172 (20261031). These checks and the six-line O diff support unchanged existing model behavior within the requested coverage.

**Import cost increased by about 51 ms** on this host. [imports.py](imports.py) runs fresh pinned processes with `-X importtime -c 'import refmodel.objects; print(refmodel.objects.__file__)'` in before/after copies. I used `git show HEAD~1:refmodel/objects.py` for before and the checkout sources for after, identical package initializers, no project bytecode caches, alternating order, two warm-up pairs then 30 timed pairs. Each process confirmed its module path. Because refmodel/__init__.py itself imports objects, I took the last, outer cumulative time. [Samples in µs](imports.tsv) and [summary](imports.log) give medians 60.47 ms before and 111.50 ms after, a median paired increase of 50.83 ms (middle half 49.85–52.50 ms). H itself took 49.74 ms cumulative at the median. This is a startup measurement on source copies, subject to host load, with no stated performance gate.

## 5 · Quality for subsequent sessions

**Met** for scoped tooling. `.venv/bin/ruff check` and `.venv/bin/python -m mypy --no-incremental` on H, O and T passed ([checks.log](checks.log)34–37). Strict mypy applies. CLAUDE.md under Conventions and pyproject.toml 70–82 distinguish repo code from dialect inputs. Explicit Any is permitted here.

### Extending the schema

H459–470 encodes dataclass fields. H558–563 iterates all resolved hints and uses MISSING irrespective of constructor defaults, and H581–583,741–742 stop incomplete records. In `closure.py` I temporarily substituted a History subclass with one extra int field defaulting to zero. The same old reader input became HELD, `missing extra`, and supplying 99 became VALID (`closure.log`101–102). A new field sent to the old decoder instead gives INVALID unexpected key. Even an optional type must have a key. Adding fields to existing records is therefore a wire break and may also break positional constructors in T.

C25,34,36 and F28–30 require HELD when a newly **required** fact is absent. They supply no general backwards-compatibility guarantee, nor any reason to invalidate complete 1a controls for unrelated future evidence. Preserve the 1a schema and fixture identities for those controls. Introduce a versioned schema or a fixture-specific extension for new evidence, dispatch by independent authority before parsing, and keep an old-wire regression sample. Require all keys within the chosen schema. Do not fill missing facts from defaults. A new complete field also needs an explicit classification rule before it can affect acceptance. H532–544 only supports homogeneous tuples, Literal strings and a narrow optional union (first arm, None second). A future wider union or fixed heterogeneous tuple needs explicit handling and tests.

### Any inventory

| Location | Assessment |
|---|---|
|H12,456|The import supports Raw = dict[str, Any]. Replace with a recursive wire type for encoder output, including typed IDs, primitive values, tuples and records. Accept untrusted input as Mapping[str, object]. Do not reuse Raw as the parsed partial record type (H503,585,616,629).|
|H459|Both parameter and result are Any. Use object for input, narrow allowed leaves explicitly, return the wire union. H469–470 duplicates the record comprehension at H464–465. Share a record encoder.|
|H518|schema, raw and return are Any. The reflected hint can be object with runtime narrowing, raw can be object, and the result a decoded-value union including the sentinel. Use typed partial records or narrowed accessors so checks cannot silently index misspelled keys.|
|H552|schema and result are Any. Once narrowed to a dataclass, use a generic constructor and a record-or-missing result. Keep any necessary cast at the dynamic construction boundary H583.|
|T7,97|The traversal variable can start as object and narrow by key/index and container kind, or use a helper returning dict[str, object]. The explicit Any is avoidable.|
|O110 and existing annotations|No Any added by O112–117. [Full pre-existing list with current line numbers](objects-Any.txt), 111 lines including import. Dynamic modeled Python values explain many. Narrowable examples include GcList.__iter__ at O268 and ownership containers O263,302–303 with an object protocol. No unrelated rewrite required.|

### Maintenance defects and diagnostics

* No unused new import or wholly dead public type found. Empty protocol methods and the future carriers are intentional. H733 can only return VALID for binding-read under today's checks. H688–707 builds a read expectation before H721 checks its shape, so a missing forwarded read as () gets a different rejection from the visible case. Decide whether this is missing evidence before comparing the forwarding source.
* H522–523 and H567–568 both mark a directly absent after. H567 is needed for an incomplete nested post-binding or absent kind. Centralize declaration completeness without losing that distinction. H697–698 and H706 use ordinary equality even though H478–486 defines type-sensitive equality. A preimage key 1 matched True (`closure.log`92). Python mapping keys may compare equal, but this comparison alone does not establish exact evidence identity. Use the same comparator for evidence, and separate mapping semantics where required.
* H640 reports “changed final graph” with an arbitrary set member, irrespective of which leaf changed. H675 “unclassified evidence” covers four domains, H679 “unclassified effect” covers eight, H687/H710 group several mode, count and permission causes, and H689/H722 conflate operation, phase and cardinality. H673 calls a present empty events tuple “missing events”, the same public reason as deletion. H521 “missing value” cannot distinguish initial binding, read and final graph without context. Use the actual indexed field path and the associated event where available. Do not attribute a global graph mismatch to a random event. Keep the two exact source messages. Add reason assertions to the auxiliary negatives and a regression for the surviving mutant.
* The substantive maintainability issue is losing partial evidence while checking semantic rules inside recursive decoding. Retain the presence and location of each fact until contradictions have been checked, then construct the fully typed history and dispatch to a separately registered fixture predicate. This also allows 1b and 3a to reuse the codec without treating a local verdict as authority for their scripts.

## Reproduction

Run from the checkout root with core dumps disabled, `PYTHONDONTWRITEBYTECODE=1`, `.venv/bin` first on PATH and scratch under `val/a263/`. `bash val/a263/checks.sh` records the focused commands. Run `.venv/bin/python -m val.a263.sweep`, then replace the last module component with `values`, `ids` and `closure`. Run `.venv/bin/python val/a263/mutations.py` before `.venv/bin/python -m val.a263.followup`. The red and mutation logs include intentional failures. The import copies are retained for `.venv/bin/python val/a263/imports.py`. No tracked file or git state was changed.

## Final decisions

1. **hold** — Validate direct record construction and nested inputs, retain partial evidence and event context, and add mixed-omission tests for the proven conflicts in §1. Apply the schema file exception in the scope section or consolidate in O. Close the local rules in §3 and obtain green unchanged lint and verify runs for the brief's full acceptance.
2. **accept** — The reported first failure is reproducible and both source assertions detect regressions. The forwarding survivor needs the separate §5 negative.
3. **hold** — Adopt the P11 clarification and three C rows in §3. Bind those exact controls, enforce their rejections and hold unclassified extensions while preserving complete typed evidence.
4. **accept** — Scope, all 127 earlier tests and five pinned seeds checked. The extra import time is measured above.
5. **hold** — Preserve the original wire controls across unrelated extensions, separate partial checks from classification, fix path/event reporting and the duplicate obligation case, and pin the wrong-forward rejection. Narrow the wire and parsed-data types at the boundary as detailed above. No blanket Any ban or transition implementation is needed.
