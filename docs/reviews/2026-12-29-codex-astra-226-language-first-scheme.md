# Two measures for Bella · 29 December 2026

Working record begun at 18:55 UTC. The inputs are the forward copies in input/, plus the author's class annotation clause for D-68. All counts refer to that snapshot unless marked otherwise. Sources are the local 3.15.2 archive and PEP snapshot e003f7d7. No network, builds, tracing, debugger or new compiled measurements. I use recorded case and test evidence separately from evaluator observations. The local interpreter reports 3.15.2.

## 1 · Scheme

[SCHEME.md](SCHEME.md) contains both ten-row extracts and counting rules. The inventories are [sections](sections.tsv), [modules](modules.tsv) and [PEPs](peps.tsv). There are 270 sections beneath ten chapters, 104 of 297 current declared module names in the lock and 299 Final PEPs with a version field. The local manuals refer built-ins to a separate unsupplied index. Evidence depending on it remains provisional. The forward register puts the exception-name example at D-65(a), not D-67. Both are sampled.

## 2 · Pilot

[pilot.toml](pilot.toml) overlays the forward copy. Each measured label inherits the project or author's CPython 3.15.2 observation. It is not a claim that I ran a binary. RL numbers refer to docs/reviews/review-log.md. Where there is no separate retained test the attestation is identified, particularly D-68b–d. A case covering only a control is marked accordingly. Each suffix has its own proposition, witnesses, source excerpts and reasoning. Omitted since suffixes mean not found. The few dates established refer only to the behaviour identified, e.g. widths, JIT API and warning issuance, never an inferred first bug release.

The joint lookup and classification batch took 4.05 elapsed minutes (18:58:12 to 19:02:15 UTC). Per-ID minutes below allocate that time by clause, double weight for proof of obligation or violation. These are estimates, not individual timings. The small decimals distribute a shared interval, rounded to the nearest thousandth of a minute. Only the batch was clocked. Human sign-off is estimated separately.

|ID and subject|Clause, kind and confidence|Since for CPython|Minutes|
|---|---|---|---:|
|D-01 Identity numbers|a open high|not found|0.063|
|D-05 Set order|a open high|not found|0.063|
|D-09 Assertion profile|a open medium|not found|0.063|
|D-13 String layout|a silent medium|a 3.3|0.063|
|D-17 Recursion accounting|a silent medium · b silent medium · c silent medium · d silent medium|not found|0.253|
|D-21 Executable, prefixes, version, private metadata, JIT|a open medium · b silent medium · c departs low · d silent medium · e open high|e 3.14|0.38|
|D-25 Signal checkpoints|a open medium · b open medium · c silent medium · d open medium · e open medium · f silent medium|not found|0.38|
|D-29 Warning replay|a open high · b open high · c open high · d open high · e open high · f silent medium|a 3.12 b 3.12 c 3.8 d 3.8|0.38|
|D-33 Import locks|a silent high · b silent high|not found|0.127|
|D-37 Oversized allocations|a silent low|not found|0.063|
|D-41 Empty keyword unpacking|a requires medium|not found|0.127|
|D-45 Class-call argument release|a open high|not found|0.063|
|D-49 Foreign MRO mutation|a silent medium|not found|0.063|
|D-53 Shared key order|a silent high|not found|0.063|
|D-57 NaN payload|a silent medium|not found|0.063|
|D-61 Codec buffers|a silent medium · b silent medium · c silent medium|not found|0.19|
|D-65 Handler cleanup|a requires medium · b silent high · c silent high · d open medium|not found|0.316|
|D-67 Yielding lambda|a requires high|not found|0.127|
|D-68 Captured targets and class annotations|a requires high · b requires medium · c requires medium · d requires medium|not found|0.506|
|D-69 Slice unwinding|a open medium|not found|0.063|
|D-71 Early target reads|a requires medium · b requires medium|not found|0.253|
|D-72 Property error fields|a silent low|not found|0.063|
|D-73 Future iterator reuse|a silent medium|not found|0.063|
|D-74 Traceback timing|a silent medium|not found|0.063|
|D-75 Invalid cause|a open medium|not found|0.063|
|D-76 Failed socket init|a silent medium|not found|0.063|
|D-77 Invalid epoll descriptor|a silent high|not found|0.063|

54 clauses across 27 IDs. Six IDs are wholly open, thirteen silent, four requires and four mixed. The one tentative departure is D-21c. library/sys.rst:2363–64 asks for build number and compiler. runtime/src/call.cpp:2414 gives the release, “bella” and GCC version. C-7-28 checks only the first word and types. Neither an exclusion nor a tier covers it. If a standalone build has no meaningful build number, reclassify this as silent.

**Checks on the notes.** No flat contradiction to the cited scope rule emerged. D-68's §6.2.4 pointer is stale. Counting the headings under Atoms makes Parenthesized groups fourth and Comprehensions sixth. Cite Expressions → Comprehensions → Complex comprehensions, lines 819–822. PEP 709:140–144 explicitly aims to preserve the outer cell. The D-65 note's translation is right for a synchronous mapping operation but cannot force prompt finalisation. PEP 3110:121–126 additionally shows a None store, absent from the manual. D-67's reference to all code since 3.7 is supported by What's New 3.7:2247 and PEP 479:406, not a date for the lambda bug. D-57's IEEE statement is insufficient evidence of an express Python choice. D-29's switch governs display, not generation (warnings.rst:22–31). D-76's uninitialised state needs separate judgment. D-77's motivating poll.modify history is already repaired, as RL-1468 records.

**Additional pin checks.** [scope.py](pilot-checks/scope.py) and [three outputs](pilot-checks/scope.json) confirm the four D-68 conditions. The pin reads 2 directly, raises NameError in indirect reads and UnboundLocalError in a later comprehension, leaves the outer value at 70 after the nested write, and gives 900 from the module for both a class type alias and an annotation. Both evaluators read 70, reach 81 after the write and give 70 for both class results. The two early D-71 reads produce [7] on the pin and UnboundLocalError or NameError in both evaluators. [D-67](pilot-checks/lambda_error.json) gives StopIteration versus RuntimeError. [D-41](pilot-checks/template.json) gives TypeError on all three legs, while the recorded compiled outcome is construction (RL-1174). These checks are separate from the timed batch and the twenty reverse probes.

## 3 · Reverse check

[Other direction](other-direction.md) distinguishes three strong shared discrepancies, two qualified, four leads without compiled proof, three inaccurate implementation notes and nine resolved probes. One probe tests both sync and async statements, hence 21 rows. L1 refused P17 and L2 omitted an outer local there. The 17 language and 48 library notes overlap the probes. Eight inferred matches (two language, six library) lack an exact kept test. They are marked “same?” and are excluded from confirmed findings.

## 4 · Standing words

[words.md](words.md) pairs source quotations with proposed edits. The selected standing lines match the tracked text at the same locations. The root policy comments mainly govern pins. The package description itself makes the exactness claim. The scope default in §3 and commitments in §6 are outside the requested editing pass but depend on the priority rule.

## 5 · Decision cards

[Ten cards](CARDS.md) put precedence, agreement with CPython and clause granularity first. The cards ask for policy decisions only.

## 6 · Estimate

These are labour estimates for preparing the documentation and conformance views. They exclude compiler changes, a new interpreter pin, historical interpreter runs, filling absent manuals and additional binary testing. Only the first-pass rate below was measured.

|Work|Basis|Hours|
|---|---|---:|
|Remaining 46 IDs, assisted draft|4.05 min × 46 / 27 = 6.9 min. Scaling by input summary and note words instead (10,474 remaining vs 5,398 sampled, before the class supplement) gives 7.9 min.|0.12–0.13|
|Review the 46 for publication|Budget 15–30 minutes per ID to check citations, since evidence, classifications and test reach. Reserve the high end for D-07, D-27, D-34 and mixed decisions.|11.5–23|
|Review pilot for publication|Same assumption on 27 IDs, including unverified compiled extensions.|7–14|
|Language map|82 chapter/first-level units at 12–20 minutes, 198 child checks at 2–4 minutes, round up.|23–41|
|Library map|104 locked declarations at 12–25 minutes, 193 others at 2–4, 204 unmatched lock names and 104 missing names at 1–3. Add 4–8 hours for aliases and non-module pages.|37–80|
|PEP map|299 versioned Finals at 2–4 minutes, 450 others at 0.5–1 for header and relevance screening, assume 50 deeper crosswalks at 10–20 minutes.|22–45|
|Generator|Schema and validation 4–6, inventory adapters and joins 6–10, rendering and migration 5–8.|15–24|
|Test|Independent membership and pin checks 4–6, fixtures, Markdown drift and negative tests 4–8.|8–14|

**Planning range** is 82–166 hours for the map and 23–38 for generation and tests. Including review of all 73 IDs gives about 124–242 person-hours. The short measured assisted pass is only a lower bound. If a partial module needs a full member census, add 10–20 minutes per extra exception group. Historical proof of first occurrence is an unbounded separate task when the sources have no version note.

After the first three decisions, split the remaining register by ID and assign language, library and PEP maps independently. In parallel, build the schema, renderer and test fixtures using this pilot. Reconcile cross-references, negative space, owner decisions and both generated regions together at the end. Reserve pin remeasurement for a separate authorised run.

**Verification.** From the root, `.venv/bin/python -B val/a226/verify.py` checks the overlay, 156 source excerpts and 30-word limits, the two inventories of details, all 60 reverse and nine supplemental leg records, cited case baseline membership, links, counts and summary length. This verifies the study files, not a Bella build. Source inspection and controls are identified in the individual reports.

## Summary

Keep one register and classify observable clauses against the pinned Language and Library References plus applicable PEP provisions. Current subject manuals take precedence over conflicting historical PEPs. Keep explicit latitude distinct from silence. Generate a document support map with exclusions and departures, and a CPython 3.15.2 comparison grouped by kind. Retain equality rows for document departures and remeasure on every pin move.

The pilot covers 27 IDs and 54 clauses. Nine require Bella’s result, 18 are open, 26 silent and one provisionally departs over build-number information in sys.version. Four IDs mix kinds. The class annotation result in D-68 was reproduced on the pin and both evaluators.

Twenty reverse probes yielded three strong shared discrepancies under a literal reading, two qualified findings and four leads lacking compiled proof. Three implementation notes were misleading and nine probes resolved without a demonstrated language gap. The inventory covers 17 language and 48 library detail passages. The built-ins volume is absent.

Decide first which text governs conflicts, how to register a shared departure with CPython, and whether stable clause suffixes carry independent judgments.
