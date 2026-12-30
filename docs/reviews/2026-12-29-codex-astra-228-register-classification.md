# Bella at Python 3.15.2 · 29 December 2026

[Classification](classification.toml) preserves the forward register’s 73 parent records, including the original notes and observables, and adds a clause array to each. The 27 pilot entries retain their 54 suffixes. The other 46 entries are new. [Pilot reread](pilot.md) compares every old clause. [Integrator review](review.md) includes every uncertain judgment, every requires and departs and the qualifications to register notes. [Further shared places](other-direction.md) records six observations separately.

The most direct cases for the language-first register are the stale inherited attribute after collection (D-04i), an expired signal wait returning a record (D-26a), and the escaping generator exception (D-67a). For the reverse comparison, start with S1. Both implementations skip an explicitly named item-access call in dict.update. The remaining five observations have stronger text elsewhere explaining the shared behaviour.

## Reading the classification

The Language Reference comes first, then the Library Reference including builtins/, then applicable Final PEPs at e003f7d7 where the manuals leave a gap. A manual expansion determines its result and the order of the operations it names. I treated operations absent from it separately. The PEP snapshot supplies historical context even where a later manual controls. What’s New dates interpreter behaviour. The using/ volume supplies no obligations.

Each clause has a stable suffix. After z the sequence continues aa, ab, ac. Read scope with its parent summary, particularly for hot call sites, builds and exclusions. The cpython and bella fields give the comparison in that order. The reference field is the kind. Requires means the passage excludes the pin result. Departs means Bella misses a positive obligation, including an explicit stop on an excluded operation. Coverage cites the forward specification in ../a226/input/dialect-spec.md. Exclusions or phases describe the boundary of Bella’s promise. They do not rewrite the manual. Open needs express latitude, including postponement of collection. Silent means the nearest rule I found does not decide the difference.

Relation is independent of kind. Conditional includes switches, build and run dependence, and reserved differences where the current controls agree. Internal covers implementation choices. Equal controls such as D-07’s underscore ordering, D-15’s standard streams (os.rst 133–134 and C-8-17), and D-20’s restored native decimal and datetime are boundaries, not additional differences. The old pure-Python accelerator results in D-20’s observable are history. The future platform name in D-16 is a design decision. The current import stops. One module can have several semantic clauses. These are not multiple module rows in a support map.

Confidence describes the document reading. The measured label identifies the interpreter pin. The pointer gives a repository-relative test or case, or a full row ID in docs/reviews/review-log.md. Evidence specifies its reach. A control, source comparison or one-sided probe does not establish a paired result. Where the forward observable is the only account of the pair, I kept that attribution. No programs were compiled or run as new binaries. No changes were made to expectations, the register, review log or git state. All work was offline.

Since concerns only the stated CPython behaviour. I used a version directive, What’s New or a relevant PEP Python-Version. “Not found” is a search result, not a date bound. The 3.12 introduction of inlining does not date the D-68 or D-71 failures. The 3.7 generator rule does not date D-67’s lambda exception. D-15b retains “not found” for the exact UTF-8-mode fix. What’s New 3.15 at 747–748 dates locale spelling support to 3.10, while PEP 686 at 89–92 mentions a 3.11 repair in its prose and has Python-Version 3.15. D-13’s date covers widths alone.

## Cases that need care

- D-04 and D-07 distinguish allocation and collection timing from documented generation selection and shutdown guarantees. RL-986 protects single-underscore deletion. C-9-07 limits the note’s unqualified PEP 442 claim about clearing weak references. A plain weak reference can survive resurrection. D-04i concerns an ordinary class assignment after DEBUG_SAVEALL, outside E-05’s direct dictionary write.
- D-06 separates general traceback text from the assertion-specific source sentence at simple_stmts.rst 409–411. For D-10 the manual specifies a warning despite the broader choice in PEP 765. For D-18 I separated effects named in library entries from interpreter settings known only through configuration fields. For D-24 the weaker lean profile accounts for the conditions in the register. A performance tier alone gives no exemption.
- D-25 has precise comparison statements but limited direct fixtures. C-7-85 checks the long-work controls. `test_signals.py` lines 636–639 in pipeline/tests explicitly describe the residual reporting case outside the test. D-26’s C-7-76 deliberately hides the returned record. D-27 separates the printing path from cache effects, whitespace, path search, write granularity, exception escape and the coroutine helper. The runtime printer differs from a direct traceback API call in D-28.
- D-33 has gaps identified in RL-1026. RL-953 holds CPython’s lock observations and RL-956 and RL-1024 hold the unchecked unlock argument and replaced primitives. D-34 uses test_import_text.py’s actual refusal and replacement table. It compares definitions. It does not execute every path. I distinguished promises on publicly documented loader classes from private helpers and identified the reach of E-04 individually. For D-35 the import chapter explicitly permits other mechanisms to bypass the import hook. It leaves caller globals under native deferred evaluation undecided.
- D-38’s summary states the intended descriptor rule. Its observable and C-8-30 lines 8–11 explicitly identify the P2+ class-assignment stop. I used that stop for b. The same case tests only cold descriptor reads for a. D-41’s retained pair is RL-1174. The pilot’s two evaluators both follow CPython there. D-57’s IEEE argument does not grant express Python latitude.
- D-65’s strongest evidence is RL-1430 for synchronous class namespace operations. RL-1409 alone is about destruction. The manual’s deletion happens inside the handler. For the additional store of None I give the manual priority over PEP 3110’s older translation. D-68’s §6.2.4 locator should be replaced by Expressions, Complex comprehensions, 819–822. The pilot opening mentions a class supplement without separately quoting its wording. Its scope program actually observes both a type alias and an annotation. I retain d for the alias and use e for the class variable annotation.
- The local review log ends at RL-1786. Forward references to RL-1789 and RL-1791 survive in the copied parent notes only. The checkout’s test_registered_departures.py holds the direct D-68 rows and D-67, D-69 and parts of D-43 and D-63. The forward observable supplies the extended D-68 and D-71 observations. D-68d/e have reference and evaluator evidence only, so the binary result is inferred. D-73’s Task extension, D-76’s later finalisation and D-77’s residual after the poll.modify fix also lack separate paired witnesses here.

## Reference observations

The reference command was `PYTHONHASHSEED=0 .venv/bin/python -P -s prog.py`. The two evaluator commands used the same pin and seed with `-P pipeline/l1/run.py prog.py` or `-P pipeline/l2/run.py prog.py`. Bytecode writes and core files were disabled.

|Input and saved output|Result|
|---|---|
|[Reference cases](test_reference.py) · [pin](reference.out)|D-04i reads 2 after 3 was stored. D-38a changes from module and dict to shadow values. All five D-39 calls accepted the non-string key. D-26 returned struct_siginfo after the timeout elapsed in the unrelated handler.|
|[Same cases, D-62](test_reference.py) · [pin](reference.out)|With a view taken after nine bytes, the iterable supplied a tenth byte successfully. After seven bytes the same probe raised BufferError. These samples do not establish a general boundary. RL-1318 inferred the difference from source. Bella’s next-byte rejection remains inferred.|
|[Context](test_context.py) · [pin](context.out)|With LC_ALL=C and PYTHONCOERCECLOCALE=0, UTF-8 mode was on while explicit locale selected ANSI_X3.4-1968. All six codec samples resolved. The final deliberate assertion failed with source and markers.|
|[Captured target](test_scope.py) · [pin](pin.out) · [L1](l1.out) · [L2](l2.out)|The pin exposed two cells, read 2 after capture, left 70 after the nested write, and returned 900 twice in the class. Both evaluators raised unbound-name errors, read 70, wrote 81 and returned 70 twice.|
|[No capturing lambda](test_uses.py) · [pin](uses-pin.out) · [L1](uses-l1.out) · [L2](uses-l2.out)|Indirect uses also fail without capture. The pin gives a nested NameError even before the comprehension, class values 900 and unchanged outer 37. Both evaluators return 37 for class uses and leave 81 after the write.|

## Verification

Run `.venv/bin/python -B val/a228/verify.py` from the root. The read-only checker verifies the original fields, suffix coverage, evidence paths or actual review rows, excerpt bounds, titles, pin and PEP headers, 30-word limits, review membership, pilot table, report totals and shared witnesses. It checks the saved files without executing test suites. It cannot prove a passage entails the judgment, establish an earliest date from absence, or turn a control into an independent compiled measurement. Counts below are clause citation occurrences, including repeats across clauses. They exclude the separate shared comparison.

## Counts and review priorities

|Kind|Clauses|Wholly this kind|
|---|---:|---:|
|requires|14|5|
|open|76|22|
|silent|108|27|
|departs|42|3|
|mixed|—|16|
|total|240|73|

Mixed entries are D-04, D-06, D-16, D-18, D-20, D-21, D-24, D-25, D-27, D-29, D-34, D-35, D-38, D-51, D-65, D-71.

|Document|Citations|
|---|---:|
|Language Reference|300|
|Library Reference|415|
|PEP|33|
|What's New|18|
|total|766|

There are 413 distinct file, line and excerpt combinations. The Library Reference count includes 96 built-ins citations. The review list has 118 paragraphs.

Changed pilot entries by set of kinds — D-71. Changed existing suffix labels — none. D-71 becomes mixed when the exact error subclass is isolated. D-65 already mixed kinds, but its original mapping clause now reserves the implicit store for separate review.

### Ten clauses for a second reader

1. **D-65e** Does the historical extra store survive the shorter manual expansion?
2. **D-71c** Does the separate comprehension scope count as a function scope for the exact error subclass?
3. **D-68e** Test the annotation fallback independently of the alias and obtain a kept binary witness.
4. **D-38b** Confirm the P2+ stop before publishing the decision’s intended descriptor result.
5. **D-41a** Check the zero-argument inference against the native Template signature.
6. **D-21c** Decide whether a build brand carries the information required by sys.version.
7. **D-24c** Decide if None can stand for a current Python frame in the lean profile.
8. **D-04g** Determine whether simulated generation statistics can satisfy the gc contract.
9. **D-20b** Check whether the older OpenSSL condition still limits the scrypt entry.
10. **D-06b** Decide whether the assertion source promise describes a release diagnostic requirement.
