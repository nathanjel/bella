# What the Final PEPs add at Python 3.15.2

## First ten minutes

The inventory has 299 entries. PEP 824 is the only one with a definite version beyond the pin. PEP 566 says `3.x` and concerns distribution metadata, so it stays in the accounting without assigning a minor version to it.

Three distinctions matter on a first pass. The manuals settle the order of context manager lookups even though the old expansions in PEPs 343 and 492 would give a different observable order. The documentation of `operator.length_hint` gives the fallback order and the data model gives the range, but PEP 424 goes on to say what happens when the method itself raises TypeError. And the seven citations to PEP 709 about saving a cell concern a single obligation already covered by comprehension scope. A citation count would overstate what PEPs add.

I used the [local PEPs](../langdef/peps/) at e003f7d7 and the [3.15.2 manuals](../langdef/doc-3.15.2/). The Language Reference controls first, then the Library Reference including built-ins. I used the applicability rule in [SCHEME.md](../a226/SCHEME.md) for the remaining silence. A proposal's former name, an implementation strategy, a rejected option and a porting recipe do not independently bind a program. I kept conflicting readings visible even where the pin has moved on.

## Reading the map

Start with [gaps.tsv](gaps.tsv) for the additional provisions. Join its lettered IDs to `gap` in [pep-map.tsv](pep-map.tsv). For example, 424b isolates a TypeError from the hint itself. The control in 424a raises it in `__len__`. The former selects the default and the latter still tries the hint. The manuals give the general fallback and admissible values. I counted only the missing failure rules. By contrast, the context manager rows place the two expansions beside the manual instructions and follow the manual on each lookup. Neither expansion creates a gap.

* **Population.** I retained the topic and version strings from the [inventory](../a226/peps.tsv). A comma-separated version qualifies if any entry is through 3.15. I kept Python-facing parts of mixed proposals, including configuration visible at startup in PEP 587 and the marker left by PEP 800. I set aside PEP 692 because the new restriction governs static checking. PEP 3118 has a Python memory view as well as a native interface. PEPs 635 and 636 describe matching without adding rules to 634.
* **Rows.** The first row uses the PEP number. Suffixes distinguish provisions with different answers. Treat IDs as strings. Each `units` field uses space-separated keys of the [language](../a231/language-map.tsv) and [library](../a232/library-map.tsv) maps. Keys can also locate a successor or the nearest discussion. A blank key field means no applicable unit. The `clauses` field indexes actual citations in the [register](../a228/classification.toml), grouped by PEP. The notes can mention other relevant deviations.
* **Carriage.** Whole means I found the applicable behaviour in the manuals at the scope stated in the row. In part means a specific addition or a different rule remains. Not at all includes a wholly displaced construct, backports specific to the older branch, and background material without an operative rule. These last cases do not revive historical requirements. I counted mixed rows once per PEP as in part. A bare cross-reference to a PEP directs the reader there without restating the rule. I followed explicit corrections within a PEP, including the withdrawals in 520 and 3104.
* **Compiled scope.** `spec_line` refers to the [forward specification](../a226/input/dialect-spec.md). Supported and later follow its phase commitments and the relevant unit, subject to recorded exceptions. An E number identifies an exclusion. Partial covers a restricted surface or a boundary the available documents leave open. Background adds no current compiled requirement. For example, 525a has a kept P1 case while the forward table still defers async statements. I kept the latter disposition. For 442b the specification and C-9-02 explicitly preserve the callback-free weak reference on resurrection.
* **Confidence.** High indicates a close match or clear scope decision, medium marks qualifications or an interpretation of silence, and low flags a platform, configuration or migration boundary. These are editorial judgments. The inventory is complete by number. Module-scale entries describe the principal running-program contract and can miss smaller historical signature changes. A gap requires an identifiable positive rule in the PEP. Silence cannot be established mechanically.

## Evidence and reproduction

[citations.tsv](citations.tsv) has repository-relative files and inclusive line numbers. Look up a map row for its unit anchors and forward line, a PEP number for reading pairs, nearby passages and register citations, or a gap ID for its PEP text and compiled evidence. Manual paths in the tables start under the local manual directory. Quotes collapse whitespace only. Each digest covers the entire cited span, joined with newlines. A short excerpt locates the passage and may stop before the decisive words.

I ran each [probe](probes/) in fresh processes with seed zero, bytecode writes and core dumps disabled. The reference used `.venv/bin/python -P -s` and the evaluators used `.venv/bin/python -P` followed by [L1](../../pipeline/l1/run.py) or [L2](../../pipeline/l2/run.py) and the same file. The result fields show exit status, stdout with lines separated by a slash, then the last diagnostic line if present. Findings compare the full status and streams in [observations.json](observations.json). A match among the three runs can still differ from the PEP. No compiled program, debugger, profiling or tracing hook was run. Probe 709a reads an exception after it was caught. The PEP's explanation of instrumentation events is recorded as implementation context.

The compiled column gives locations in [kept cases](../../conformance/evalc-baseline.txt) or compiled tests. It marks related checks that cover only a stop, milestone or part of the observable. “None found” is a search result. It leaves the specification in force. The Linux probe 235a tests the spelling control only, and 810i uses the specified launch with no override. Neither establishes the other startup or filesystem conditions.

From the repository root, run `.venv/bin/python -P val/a233/verify.py` for the read-only check. It rebuilds the expected tables in memory from the reading notes, checks the excerpts, full spans, unit anchors, clause links and probe sources, and reconciles the results below. Run `.venv/bin/python -P val/a233/run.py` to compare fresh runs with the saved streams. The optional `--record` on [run.py](run.py) replaces observations and `--render` on [verify.py](verify.py) writes the tables and the remainder of this report.

## Inventory and results

The 299 Final PEPs include 297 with numeric versions through 3.15. Counting PEP 566 (3.x) gives **298** through the pin. The map has 334 rows, including 268 for retained provisions.

| Inventory decision | PEPs |
| --- | --- |
| Kept in | 233 |
| Set aside — release process | 22 |
| Set aside — development workflow | 7 |
| Set aside — packaging and distribution | 8 |
| Set aside — C API and ABI | 27 |
| Set aside — static checker only | 1 |
| Set aside — after pin | 1 |
| Total set aside | 66 |

| Carried by the manuals | Distinct retained PEPs |
| --- | --- |
| whole | 165 |
| in part | 58 |
| not at all | 10 |

I recorded **81 gap provisions** in 28 PEPs and **40 conflicts** in 35 PEPs. The groups overlap. Of the register’s 240 clauses, **26 distinct clauses** cite 12 PEPs in 33 citation records. The map lists each clause once per PEP. The citation ledger keeps repeated references.

## Findings

In **9 of 81 probes** at least one evaluator differs from the reference. The other 72 observations agree across the three runs.

| Probe | Provision | Observed difference |
| --- | --- | --- |
| [572c](probes/572c.py) | Rebinding an enclosing iteration target with a walrus is a syntax error even in dead code | CPython raises SyntaxError and exits 1. Both evaluators report unsupported and exit 70. |
| [654b](probes/654b.py) | Explicitly raised subgroups form separate branches beside the remainder | CPython and L2 show two ExceptionGroup branches. L1 shows TypeError and KeyError. |
| [667g](probes/667g.py) | Frame views implement the full Mapping interface including keys, values, items and get | CPython shows just x with value 3. L1 reads None and adds .frame and .run. L2 reads 3 and adds _l2_box, _l2_BE and _l2_R. |
| [667h](probes/667h.py) | Frame views support setdefault and bulk update | CPython and L2 print 3 then 5. L1 prints None then 3. |
| [709a](probes/709a.py) | An inlined comprehension adds no stack entry to the traceback | CPython shows the module and f. L1 shows evaluator calls. L2 adds _comp0. |
| [749d](probes/749d.py) | Dataclass field type retains an unresolved ForwardRef after the name becomes available | CPython and L2 print ForwardRef. L1 raises AttributeError on items. |
| [798a](probes/798a.py) | A starred generator expression iterates with an inner loop without delegating send | CPython prints 1 then None. Both evaluators report unsupported and exit 70. |
| [798b](probes/798b.py) | A starred generator’s walrus updates the containing scope lazily per inner iterable | CPython shows the outer binding changing from None to [0, 1] to [2, 3]. Both evaluators report unsupported and exit 70. |
| [3104a](probes/3104a.py) | A nonlocal declaration colliding with a formal parameter raises SyntaxError | CPython raises SyntaxError and exits 1. Both evaluators report unsupported and exit 70. |

## What to check by hand

| Map row | Review question |
| --- | --- |
| 235 | The Linux spelling control cannot exercise case-insensitive lookup or PYTHONCASEOK. |
| 380 | 380d gets one argument on all three runs. Read the older three-argument expansion against the public throw signatures. |
| 442 | 442b keeps a callback-free weak reference alive after resurrection. Compare the scope of the clearing step with the forward rule and C-9-02. |
| 544 | Decide whether the unqualified issubclass permission is broad enough to contradict the data-protocol restriction. |
| 587 | Check the line between startup effects in a running program and the C configuration fields cited by the register. |
| 634 | Check guard interleaving against the mandated match order and distinguish rest syntax from the promised dict result. |
| 667.2 | Does calling an object a mapping already promise all the ABC methods? Read the write-through wording separately. |
| 709.4 | Check how far the promise on traceback reports extends to the names returned by extract_tb. |
| 749 | Check the wrapper attribute list and the distinction between Field.type and later evaluation of annotations. |
| 810 | 810c sees neither a dom key in vars(xml) nor a loaded xml.dom. Check when the pending-submodule rule applies. |
| 810.2 | 810i measures the default only. Check override precedence and the weaker cleanup promise for sys.lazy_modules. |
| 3104 | Check whether the formal parameter collision already follows from the more general binding rules. |
| 3108 | Check renamed and removed modules individually before relying on the representative destinations. |
| 3110 | A class namespace can see the extra store of None. Check the effect of reading the manual expansion literally. |
| 3135 | 3135a gets RuntimeError on all three runs where the PEP names SystemError. |
