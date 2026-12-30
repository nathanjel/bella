# The Language Reference in a compiled Bella program

## First reading

The denominator is 280 heading records in sections.tsv. It includes the ten chapter titles in addition to the 270 subordinate headings. The index is navigation. The map keeps each heading even where the disposition is the same as its parent’s. The full path distinguishes repeated headings such as Special read-only attributes.

Scope and execution need separate columns in this study. For example, forward §3 still schedules async statements for P2+, while C-3-127 and C-3-135 already exercise them as P1 on the compiled baseline. The same baseline also contains C-3-14, a P2+ refusal case. Counting filenames alone would turn a successful refusal into support.

I used the two forward files under val/a226/input, the 3.15.2 RST and the clause readings of val/a228. No build or network lookup. The baseline and kept tests are historical evidence. The probes compare the pin with the two evaluators only.

## Reading the map

[language-map.tsv](language-map.tsv) uses source filenames under val/langdef/doc-3.15.2/reference. The path retains RST markup. The heading line is the line to check against sections.tsv. The first line anchors a part under it and the part name distinguishes readings of the same words, such as staged and unstaged eval. A parent row covers its own prose. Children have separate assessments. The index has its own background row in addition to the inventory.

“Supported” records the first-release contract, including explicit semantic qualifications. “Later” retains an explicit milestone even where a kept case has overtaken it. “Excluded” requires a §4 ID. “Partial” also handles obligations for which there is no promise either way, particularly alternate interpreter launch modes and import infrastructure. A missing promise does not imply a refusal. I read the frozen §3 grammar as covering source syntax for the named constructs. I infer generic declarations and aliases from that grammar, the definition and reflection rows and staged typing (§7 Core data). These are weaker readings than express §3 entries.

The evidence column uses full case basenames in conformance/cases and test functions in pipeline/tests. Examples show the named operation or a boundary, without establishing every sentence, implementation configuration or error path. For example, a multiline expression tests legal joining without checking every invalid indentation. A refusal case holds the stop. See conformance/harness.py lines 35–38 and 329 onward. Where I could not substantiate a pair I used “none found” and preserved single leads in the note. Confidence describes the placement and promise, with medium for implications or indirect observations and low for open boundaries.

The citation rule is by source passage, including context citations. [citations.tsv](citations.tsv) keeps each Language Reference citation in clause order. For a departure with several citations, count it at the governing passage once. For the other three kinds list the clause once in each unit touched. This preserves the distinction between the CPython comparison and a limit on the language promise. There is no inference from a clause citing only a library page or PEP.

## First ten minutes

Seven of the 42 departures have a Language Reference citation. Two of those seven concern collection and share the same passage. D-38b belongs to changing the module class at datamodel.rst 2441, with the descriptor and module dictionary passages retained as context. D-06b belongs to the assertion source promise on simple_stmts.rst 409–411, even though its first citation starts with optimization. The most useful immediate checks were the deleted first argument of super(), a declaration without a write to __builtins__, the evaluator’s reserved local name and a declared Latin-1 source file. Each produced a visible difference. Details follow below.

## Sources and checks

The shortcuts in [units.txt](units.txt) refer to successive inventory records, with 0 reserved for the index. [generate.py](generate.py) expands the rows and evidence, then joins the clause citations. The final key uses file, heading path with part, and first source line. The unit number is a convenience for this edition. The line and anchor columns let a reader check the original heading and the opening of a split without mistaking an editorial part for a printed heading. Identical-method families stay together when the promise is identical, as for the six rich comparisons. The full grammar and the recap of comprehension syntax are background. Local grammar that changes the meaning of a subscript or whitespace in a string is assessed with the construct.

The substantive promise comes from §§3–6. Sections 7–9 supply context on library boundaries, staging and lifetime. For example, §4 E-08 excludes whole tools and modules, but the language headings do not specify those library APIs. The annotation protocol in datamodel.rst 3705–3733 is distinct from evaluating string expressions with ForwardRef.evaluate, whose P2+ refusal is held by C-3-23.

A bracketed test selector names one kept input to a parameterized test or test loop. For example, test_excluded_names.py runs separate programs by argument on one binary. The selectors identify different inputs, with no claim of independent implementations. The evidence column measures the unit. It need not replicate the exact registered difference. C-3-14 is one file for all four unpacking forms and execution may stop on the first. Its four frontend controls are in pipeline/tests/test_review_2026_11_01.py lines 378–385. I do not count those lowering-only controls as compiled cases.

[refusals.tsv](refusals.tsv) gives the construct, unit and message expression at each site. A variable message remains a source expression so the reader can see which name and line it interpolates. There are 23 direct Unsupported raises in pipeline/l1/frontend.py and six in pipeline/l2/eval2.py. The list also includes the NestingLimit subclass, the two conditional async intrinsics, dialect checks, explicit syntax errors, evaluator Refused raises, the pin guard and the static application name check. The E-06 rows expand the shared message at line 109 for each caller. pipeline/l1/grammar.py lines 1–35 distinguish the errors and the uncatchable runtime refusal. §7 explains when an unlowered library statement can become a stop at its execution site. An application lowering refusal stops the build.

Only two L1 Unsupported sites directly select valid source constructs in this reading, lines 1387 and 2440. Other sites guard the shapes left by earlier passes, catch unknown nodes or check library substitutions. For instance, frontend.py lines 3183–3192 and 3218 handle an assignment expression before the fallback at 3172. C-3-29 and C-6-45 exercise it. The L2 name restriction and host nesting limit concern generated evaluator code. L2 operation and statement fallbacks say nothing about acceptance of a particular spelling in a compiled program.

Run the offline checker from the checkout root with `.venv/bin/python -B val/a231/verify.py`. It reads the saved results. To reproduce the observations use `.venv/bin/python -B val/a231/run_probes.py`. [probes.tsv](probes.tsv) identifies the passages and the extra boundary checks and controls. [observations.json](observations.json) records status, stdout and stderr separately. Each program ran with seed zero on CPython 3.15.2, using `-P -s` for the reference and `-P pipeline/l1/run.py` or `-P pipeline/l2/run.py` for evaluation. Core files and bytecode writes were disabled. No output normalization was applied. The runs used the default evaluator launchers. Both share the UTF-8 read at pipeline/l1/run.py line 92. L2 reserves names beginning with _l2_ in the translator at pipeline/l2/eval2.py lines 700–702. Neither launcher result establishes a compiled restriction.

## Units by disposition

|Measure|Count|
|---|---:|
|supported|293|
|later|37|
|excluded|35|
|partial|30|
|background|20|
|total|415|
|units with departures|6|
|units with evidence|357|
|supported without a pair|9|
|sections including chapter titles|280|
|sections split|57|
|reference files|11|
|Language Reference citations|300|
|citation links|303|
|distinct cited clauses|116|
|departs|7|
|requires|13|
|open|56|
|silent|40|
|refusal inventory rows|69|
|direct Unsupported raises|29|
|probes|18|
|differing probes|6|

A citation spanning two parts contributes a link to each. The clause counts describe distinct clauses with at least one Language Reference citation. These are counts of editorial units and register entries, so a percentage would depend on how finely a chapter was split.

## Units with departures

|Unit|Passage|Clause and limit|
|---|---|---|
|009.2|compound_stmts.rst 455–475|D-10a makes control leaving finally a build error where the reference describes a warning. See test_review_2026_11_21_a26.py lines 54–68.|
|039.2|datamodel.rst 61–65|D-04a adds a population threshold to automatic collection. D-24e can defer it in a lean busy loop. The specific trigger comes from the library contract in the classification. This passage gives general collection latitude. See test_cycle_collector.py and test_fidelity.py.|
|057.2|datamodel.rst 601–604|D-34aa stops access to the defining globals of frozen import functions. C-8-29 line 135 is the ordinary control. The locknames stop text names function globals alongside namespace access.|
|070.1|datamodel.rst 1155–1158|D-34ab stops vars on the frozen module. See pipeline/tests/review_f48/locknames/stops.txt lines 285–288 and test_review_2026_11_26_f48.py lines 297–320.|
|092.2|datamodel.rst 2441–2467|D-38b stops module class replacement before a subclass property can decide lookup. C-8-30 lines 8–11 state the limit. The compiled stop is held at test_review_2026_11_26_f48.py line 191.|
|261.3|simple_stmts.rst 409–411|D-06b omits assertion source in a release report under §§2–3. The classification points to val/a228/test_context.py for the reference side.|

## Promise against refusal

1. **Zero-argument super, 102.2.** §3 Classes and Builtins cover super and Statements covers deletion. pipeline/l1/frontend.py lines 1382–1387 reject a function containing both the call and a deletion of its first positional parameter. The check is independent of order. It even catches the call before deletion. C-3-32 and test_compiled_super.py hold ordinary calls.
2. **A declaration alone, 273.1.** §3 Scoping covers global. E-06 describes binding or deleting the module name. pipeline/l1/frontend.py lines 135–137 reject any global declaration of __builtins__, including a function that never writes it. The assignment controls in test_builtins_binding.py lines 111–143 exercise the specified stop.
3. **An import without a module write, 269.1.** pipeline/l1/frontend.py lines 145–147 test every component of the from-module path. Even a function never called that imports a different name from a top-level module spelled __builtins__ triggers E-06. That goes beyond the §4 rebinding rule and §3 Imports. An actual submodule installed on a parent is a different case.
4. **Async execution, 030.1–032.1 and related protocols.** §3 Statements, async and §5 defer async. §7 already allows defining an async function while deferring execution. pipeline/l1/frontend.py lines 2080–2096, 2443–2556, 2932–2938, 2999–3002 and 3145–3148 lower active async units. The two refuse_async paths require a unit without the asynchronous flag. C-3-127 through C-3-135, C-7-116 and C-7-138 show execution, including generators, managers, iteration and comprehensions. See also test_async_define.py lines 95–111. The baseline supplies no general milestone stop for these rows.
5. **Class mutation, 072.3.** §4 explicitly leaves class mutation in scope and §5 permits named and computed class writes. The front end accepts an attribute target. pipeline/tests/test_compiled_metaclasses.py lines 25–57 show the later runtime boundary. Assigning the same bases works, while changing C.__bases__ to (A,) stops with “bella: not implemented”. The test does not require the rest of the message. This is a runtime qualification to the broad promise.

**Boundaries without a demonstrated source conflict.** The front end can lower ordinary class stores and definitions even when §5 requires a later stop. C-3-18 and C-3-19 are refusal passes. pipeline/tests/test_throw_memory.py line 40, test_class_call_entry.py lines 39–50 and the F48 module test hold the runtime messages. PEP 798 stops at frontend.py line 2440 as specified. C-7-33 and test_system_modules.py lines 64–68 exercise user generics, but they do not establish the fate of a specialization beyond staging. I found no compiled refusal message for that exact boundary. Likewise, the planned assertion profile has no source construct to refuse. C-7-128 tests subprocess before child creation. pipeline/tests/test_subprocess_import.py lines 15–19 and 64–76 hold the child creation stops. Those are distinct from the os operations in C-7-74.

## Probes that differ

Each cell gives the exit status and the salient output. The file relative.py tests an absolute from-import inside a function that is never called. The table compares only the three runs.

|File|Passage|Reference|L1|L2|
|---|---|---|---|---|
|`assertion.py`|simple_stmts.rst 409–411|1, file, line 2, assert n == 4, caret and AssertionError|1, traceback heading and AssertionError|Same as L1|
|`declaration.py`|simple_stmts.rst 1069–1075|0, 17|70, E-06, a global declaration of __builtins__ on line 2|Same message after L2 prefix|
|`encoding.py`|lexical_analysis.rst 164–190|0, 233|1, UnicodeDecodeError on byte 0xe9 at position 29 while reading UTF-8|1, same decode error|
|`relative.py`|simple_stmts.rst 801–813|0, defined|70, E-06, importing a submodule named __builtins__ on line 2|Same message after L2 prefix|
|`reserved.py`|lexical_analysis.rst 397–406|0, 3|0, 3|70, eval2 reports that the name '_l2_value' is reserved for the translation|
|`super.py`|datamodel.rst 2944–2951|0, A|70, super() in a function that deletes its first argument|Same message after L2 prefix|

## Hand review

- `039.2` Check the effect of the narrower library GC trigger on the broad language permission.
- `057.2` Look for an independent direct read of frozen function globals beyond the shared namespace diagnostic.
- `068.2` Reconcile the narrow spec fields with C-8-10 and C-8-13.
- `072.3` Determine how far the class mutation promise extends to layout-changing descriptors.
- `085.5` Check direct tb_next rewiring independently of traceback rendering.
- `092.2` Keep the stopped module class write separate from the intended descriptor result.
- `102.2` Review the order-insensitive super check against the first-argument rule.
- `105.2` Locate a compiled example guaranteed to specialize a user generic after staging.
- `133.5` Separate OS spawn from subprocess child creation when revising the process milestone.
- `190.1` Check multi-portion namespace packages when the build path stays unchanged.
- `202.1` Decide whether bytecode-cache validation has an applicable compiled obligation.
- `220.1` Check the compiled source reader independently of the evaluator launcher.
- `261.3` Look for a release-build assertion report with readable source.
- `275.1` Confirm the inferred §3 status of type aliases against the staged typing commitment.
