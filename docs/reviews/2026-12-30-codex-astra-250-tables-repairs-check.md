# A250 · Independent review of the conformance tables

I reviewed e0410c3a → 49420b31 → 761ecc43 against A248's closing verdicts. A248 accepted points 1, 2, 4 and 5 and held only the two library pointers in its point 3. I used the local checkout, the pinned interpreter and val/langdef. I confined writes to val/a250, disabled bytecode and core dumps, and left the author’s prose outside the review.

## 1 · A248 follow-up

49420b31 has exactly three paths. In docs/conformance/library-map.tsv at 300 and 302 the only cell changed on each row is the specification pointer. Both now read `§3:66 Builtins [P1] + §3:52 Statements, async [P4]`. Both functions retain the present disposition, both module promise cells are empty and both sets of witnesses survive. The corresponding two cells at docs/conformance.md 558 and 560 are the only publication changes. Line 66 covers calling the functions, including anext with a default. Line 52 covers the protocol used by async statements. The type/async_generator row at 463 still targets 52 alone.

In pipeline/tests/test_conformance_tables.py, test_phase_four requires the full string for each function at 145–146. In test_specification_lines, library_anchor at 302–305 uses the following words to distinguish the two targets. The loop checks each coordinate against the actual row prefix. Together the checks require both destinations and preserve the separate async-generator check. This lifts A248's hold exactly.

## 2 · Dates in 761ecc43

[dates.py](dates.py) is the independent ten-line reconstruction. It reads both TOML files, checks the ID sets, keeps clause order, and uses Python None for absence, which TOML cannot encode. [All 76 match](dates.txt). Of these, 13 have a single common date string, 14 have suffix lists and 49 omit the field. Comparing against the parent gives 14 additions, four replacements and one removal (D-79). D-13a is the only date_scope.

### Five source readings

I read every dated clause in these five entries. Paths below are relative to val/langdef/doc-3.15.2 for the manuals and val/langdef/peps for PEPs. These are dates of components or changes, with the qualifications below.

| Entry | Passage and finding |
| --- | --- |
| D-04 | b — library/gc.rst 56–57 restores the middle generation for collect(1) in 3.14.5. g — 117–120 and 334–337 give get_stats in 3.4, callbacks in 3.3 and duration and candidates for both in 3.15. |
| D-13 | a — pep-0393.rst 7 and 13–16 give 3.3 and the one-, two- and four-byte representations. The “widths only” qualification correctly leaves cache policy undated. |
| D-15 | a — pep-0540.rst 8 and 121–123 give 3.7 and the two opt-outs. b — pep-0686.rst 89–92 explicitly dates the locale fix in UTF-8 mode to 3.11. The option itself dates to 3.10 (PEP 686 at 77, PEP 597 at 7), the new default to 3.15 (PEP 686 at 52). |
| D-17 | a–d — builtins/exceptions.rst 464–471 introduces RecursionError in 3.5. That is the shared date, limited to the exception class. |
| D-20 | a–c — library/hashlib.rst 356–358, 374 and 170–178 give 3.12 for removal of the fallback, 3.6 for scrypt (also whatsnew/3.6.rst 1109–1110) and 3.2 for algorithms_available. d — library/ssl.rst 62–65 gives 3.10 for the OpenSSL minimum. h and i — library/codecs.rst 1504–1508 restores binary transforms in 3.2 and aliases in 3.4. |

### Negative cases

[probe.py](probe.py) changed only the duplicate register in a physical copy of tracked files under val/a250/tree, starting each case from the original and restoring it afterwards. I called validate directly, ran the copied Tables.test_published under pytest, then isolated that test's assertions by mocking only its initial subprocess call. The generator failure at test line 711 would otherwise prevent reaching line 722. [Log](probe.log). I verified the 3,226 copied files against their originals before cleaning up the scratch tree. To recreate it from the checkout root, run `mkdir val/a250/tree` and `git ls-files -z | tar -cf - --null -T - | tar -xf - -C val/a250/tree` before running the probe with the environment in point 4.

| Scratch register | validate | test_published | Assertions alone |
| --- | --- | --- | --- |
| Unchanged control | pass | pass | pass |
| D-17 field removed | reject | reject | reject |
| D-15 shortened to `a 3.7` | reject | reject | reject |
| D-17 set to `not found` | reject | reject | reject |
| D-79 restored to `since = "not found"` | **pass** | **pass** | **pass** |

tools/render_conformance.py 249 and pipeline/tests/test_conformance_tables.py 722 both supply the literal as the default for a missing key. For undated clauses since(group) yields that same literal. The published index also comes straight from the clauses, so the regenerated content cannot expose this error. The D-99 fixture in test_future_entries at 679 and 695–698 actually requires acceptance of this invalid state.

**Required change.** In validate and test_published, when all clause dates are `"not found"`, require `"since" not in entry`. Otherwise require the field equal to the full formatted date string. Keep the display fallback in the renderer. In test_future_entries omit the field on D-99, validate that control, then insert the literal and require a ValueError for D-99. Add regression cases for a missing and a truncated dated field.

## 3 · Summary numbers and wording

[count.py](count.py) reads the TSV files and classification directly and compares its counts with both published views. [Recount](count.log). Every cell of the two section 11 matrices agrees, as do the numeric columns and departure links of all 28 chapter rows in docs/conformance.md 19–46.

| Part | Units | Promised | Available | Partial | Open stops |
| --- | ---: | ---: | ---: | ---: | ---: |
| Language | 415 | 315 | — | 30 | 2 |
| Library modules | 297 | 68 P1 + 6 P4 | 54 | 49 | 10 |
| Built-ins | 212 | — | 146 | 44 | 14 |
| Library topics | 1 | — | 0 | 0 | 0 |
| Retained Final PEPs | 233 | 140 | — | 31 partial + 28 mixed | 0 |

The **Open stops** heading at dialect-spec.md 223 and conformance.md 17 works with the primary-unit sentence. Of the 26 open rows, Data model and Simple statements have one each. Modules have three compiled from source, four core, one mapped and two shim. Functions have all 14 built-in rows. A zero for PEPs means no primary assignments. The ten unresolved rows are separate. The 22 entries in the judgment row Open describe latitude in the documents, a different question.

**The denominator at dialect-spec.md 221 is mislabeled.** “Of 493 listed conditions under which a compiled program stops by name” implies 493 execution conditions. The 493 inventory rows span 359 site/diagnostic pairs. I count 432 execution conditions, 25 front-end conditions, two build limits, four relays and 30 defensive guards, as conformance.md 1414 says. Even the two open language rows (stops.tsv 9 and 11) are front-end refusals. Rows 372 and 493 can prevent a binary from existing, and 398 forwards another message. Some guards have no known program path.

Replace that sentence in stop_counts with “The stop inventory includes front-end refusals, build limits, runtime conditions, relays and defensive guards. Of its 493 rows, 26 are open stops and 10 are unresolved scope questions.” Keep all three numbers generated.

| Judgment | Entries | Different | Conditional | Internal | Same | Unverified | Mixed |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Requires | 5 | 5 | 0 | 0 | 0 | 0 | 0 |
| Open | 22 | 12 | 9 | 0 | 0 | 0 | 1 |
| Silent | 29 | 17 | 10 | 1 | 0 | 0 | 1 |
| Departs | 3 | 2 | 0 | 0 | 0 | 0 | 1 |
| Mixed | 17 | 9 | 3 | 0 | 0 | 0 | 5 |

**The departure sentence at 241 is accurate.** By clause I count 20 requires, 79 open, 115 silent and 41 departs, totalling 255. D-10, D-11 and D-15 are wholly departing (four clauses). D-04, D-06, D-16, D-18, D-20, D-21, D-24, D-27, D-34 and D-38 contribute the other 37 in Mixed. Hence 13 of 76 entries have a departure. D-15 alone shows why the axes matter. Its two departing clauses have different relations, so it falls in row Departs, column Mixed.

Clause relations total 172 different, 78 conditional, two internal, zero same and three unverified. Only D-13 is wholly internal. D-34s is in a mixed entry. D-21f, D-34ad and D-65b are all in mixed entries, explaining the zero Unverified column.

### Do the definitions fit?

I read the scope, both outcomes and notes in classification.toml. The following judgments concern the wording, with the classifications left intact.

| Conditional | Fit of “they differ only under a condition the clause names” |
| --- | --- |
| D-03d | No. Constant merging “currently matches, reserve for differences” (lines 109–113). No present trigger for divergence is claimed. |
| D-05a | Too strong. Set order may differ. The clause gives no specific trigger. |
| D-08a | Too strong. Incidental error wording can vary. The scope excludes prescribed messages but gives no test for when the two strings differ. |
| D-09a | Yes. Both enable assertions by default. The optional optimisation setting separates them. |
| D-15b | Yes. Explicit locale encoding with UTF-8 mode and a non-UTF-8 locale selects different encodings. |
| D-18h | Yes. The environment opt-in at an implicit open selects the warning. |
| D-24e | Yes. A scheduled collection in a lean busy loop can wait until the next runtime check. |
| D-28d | Yes. Terminal or forced colour and suppression affect the report. |
| D-31a | Yes. Format version and reference sharing can affect the bytes despite an equal round trip. |
| D-58b | Yes. A set refilled during equality can reuse its table address and change the lookup decision. |

**Internal** fits both. D-13a distinguishes the UTF-8 copy despite equal character widths. D-34s distinguishes executing Python code from executing a compiled module body. These describe representation and mechanism respectively.

| Different | Fit of “their results differ whenever the clause’s operation runs” |
| --- | --- |
| D-10a | Poor. CPython accepts with a warning under ordinary filters. Bella refuses compilation, so there is no corresponding run. |
| D-16a | Yes. The implementation names are cpython and bella. |
| D-20g | Yes. The idna lookup succeeds on one side and raises LookupError on the other. |
| D-32a | Poor. The position agrees. The decoder can see different calls and an extra NUL (review-log.md 1364, RL-756). |
| D-38a | No. Only the specialised module read yields the shadowing dictionary entry. The first read agrees (C-8-30_a_modules_attributes.py 8–10). |
| D-41a | Yes. Template with an empty keyword expansion raises TypeError versus constructing the template. |
| D-44a | No. Both fill name and proxy on the first super read. The specialised CPython read omits them (review-log.md 1806, RL-1198). |
| D-72a | No. Both fill name and object on the first property read. Only Bella keeps doing so (review-log.md 2070, RL-1462). |
| D-78a | The lookup order differs. The effect on the result needs an observable lookup, for example two raising getters. |
| D-80a | Only for the specified contrasting outcomes. Tuple bases or a raising getter expose a difference. A reached non-class with absent bases gives TypeError on both sides (pipeline/tests/test_class_information.py 12–20). |

**Same** is a valid legend for an unused value. The zero column counts whole entries classified that way. A new reader could infer that the implementations never agree, even on a control. D-03d and the first read in D-72a show why that inference fails. The phrase “The other columns” also has no clear referent beside the entry index at conformance.md 2054.

Replace RELATIONS_TEXT at tools/render_conformance.py 420–423 in both views with the following wording.

> Relations compare Bella with CPython for the observation each clause describes. **Different** records a specific difference in behaviour, which may appear only on some executions or during compilation. **Conditional** records a possible difference that can depend on settings, inputs, timing or implementation choices, including cases that currently agree. **Internal** means they differ in a representation or mechanism. **Same** means agreement on the stated comparison.

In section 11 add “The Same column counts entries whose clauses are all classified Same. Individual runs can agree even when this column is zero.” In the companion, keep the pointer caveat at line 2058 and drop its now redundant opening sentence.

## 4 · Requested checks

[checks.log](checks.log) records the results on the unchanged checkout. I used CPython 3.15.2 through .venv/bin/python with TMPDIR=$PWD/val/a250/tmp and PYTHONDONTWRITEBYTECODE=1. The first two commands ran with BELLA_LANGDEF unset. For the last two I set BELLA_LANGDEF=$PWD/val/langdef.

| Arguments to .venv/bin/python | Result |
| --- | --- |
| `tools/render_conformance.py --check` | 0, references explicitly skipped |
| `tools/render_conformance.py --stops-sweep` | 0 |
| `tools/render_conformance.py --check-references` | 0 |
| `-m pytest -q -p no:cacheprovider pipeline/tests/test_conformance_tables.py pipeline/tests/test_register_copies.py` | 0, 30 passed |

No network, compiled builds, whole suites, corpus runs, debugging or tracing.

## 5 · Boundaries

I inspected both `git diff HEAD~2 HEAD` path diffs and compared the endpoint bytes in [boundaries.py](boundaries.py). [Results](boundaries.log). Removing only the since assignment lines makes the register files byte-identical. The parsed key comparison also finds only since changes on the 19 entries. The specification markers remain at 215 and 247, with identical bytes outside them. Only 219, 221, 223, 231 and 241 differ. The tracked checkout remains clean.

## Verdicts

1. **accept** — 49420b31 lifts A248's hold exactly.
2. **hold** — Enforce key absence for undated entries in validate and test_published, compare the complete string for dated entries, and correct the D-99 fixture. Add the three rejection cases in point 2. All 76 current entries agree.
3. **hold** — Replace the execution claim in stop_counts and the relation definitions in RELATIONS_TEXT with the wording in point 3, clarify the Same column in the overview and regenerate both views. Keep the counts, Open stops heading, departure sentence and clause classifications.
4. **accept** — All four requested checks passed.
5. **accept** — The register and specification stayed within their allowed boundaries.
