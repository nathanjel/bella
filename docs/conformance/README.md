# Conformance data
The Language and Library References are for Python 3.15.2, measured against CPython 3.15.2.
Final PEPs use repository commit e003f7d7 of 2026-12-24.
`classification.toml` records clauses, outcomes, document readings and evidence for the register.
`language-map.tsv` maps Language Reference passages to specification rows.
`library-map.tsv` maps modules, built-ins and related topics to the specification and closure.
`pep-map.tsv` identifies applicable provisions, manual coverage and conflicts by PEP.
`pep-gaps.tsv` records provisions missing from the manuals and the available evidence.
TSV fields are literal. A blank pointer means no retained witness. A control may cover only part of a clause.
`make conformance-tables` generates the tables in section 11 and in `docs/conformance.md`.

## Stop inventory

`stops.tsv` assigns each condition a primary language or library unit for counting.
A site names a file and an enclosing function or configuration key. Its
identity includes the fixed words of the diagnostic. Braces identify variable
text such as a name, source line or forwarded diagnostic. A second occurrence
of the same template in the same function has the suffix `#2`, and so on.
The tables show these names so that moving code leaves the published text intact.

`message` gives the diagnostic for the condition. Where it specialises a shared
message, `template` gives the expression's fixed text with `{}` for substitutions.
`via` lists other contributors such as a caller, forwarding function or lookup
table. Multiple conditions can share a site. A test can exercise one instance of a
condition. A control exercises a related path. “Source only” identifies a
source finding without a direct retained test.

Run `python tools/stop_sites.py` or `python tools/render_conformance.py --stops-sweep`
after changing a refusal. Both commands compare sites in both directions and
report compiled stop test modules without a witness link. Review each
condition at a shared site before updating the rows.

* **Open** records a known implementation gap in a promised operation. Only
  these conditions enter the open counts. A zero means none assigned primarily
  to that unit. An open stop grants no permission to differ.
* **Unresolved scope** (`unresolved`) awaits a ruling on the predicate, for
  example a private interaction or an undefined native result.
* **Tracked** needs an undocumented CPython name on the known paths.
  **Runtime-only** needs a private name introduced by Bella. Neither counts as
  a gap in the documents. A public path to the same guard matters even if it
  uses private metadata internally.
* **Observed** records a CPython-only result outside the documented contract,
  including a pin extension or an input with undefined behaviour.
* **Excluded** names an existing exclusion. **Later** identifies the phase
  or dependency assigned to the work, including historical schedules.
* **Registered** links to an existing clause. A narrower comparison can cite
  a broader parent decision for the other inputs. **Specified** records an
  explicit rule such as stopping on an uncertain search after path changes.
* **Decided** quotes a decision or review finding retaining a diagnostic.
  It does not change a promise or register a deviation.
* **Build** identifies an input or compiler limit before executable code is produced. Front-end
  conditions with their own semantic standing keep it. **Relay** identifies
  a secondary forwarding site for a condition counted elsewhere. **Internal**
  records a defensive check with no identified program path. Reachability
  remains unproved in either direction for some guards.

The sweep searches direct Unsupported, DialectError and CheckerRefusal raises,
selected factories and refusal calls in L1, the oracle, build driver, preludes
and shims. It skips evaluator limits and known intermediate forms. In runtime
sources and headers it searches direct throws and returns of NotImplemented,
selected helpers, staged refusals, path and socket dispatch and native exclusion
tables. It includes manifest messages, locked unsupported functions and host
syntax errors. Test discovery looks for equality with 70 and literal message
prefixes, with exclusions for evaluator, replay and tolerated outcomes.
Aliases, generated text, indirect calls, other spellings, dynamic messages and
other exits can escape collection. The sweep proves neither post-L1 coverage
nor a program path. A lowering refusal can occur before a binary exists.
Section 7 also describes a refusal at execution of a library statement.
Optional import failures and the omitted `tracemalloc` raise ordinary import
errors. The manifest's `ctypes.pythonapi` is an excluded attribute of a module
outside the closure.

The `use` field counts files matching the stated source pattern, once per file,
in 694 standard-library and 904 installed-package Python files. Tests are
excluded. Comments and strings count. Dynamic uses may be missed and matches
can overlap. This gives no frequency of failure.

## Publication checks

Run the generator twice and then `python tools/render_conformance.py --check`
to check both published views. Without `BELLA_LANGDEF` the command reports that
it skipped reference checks. For release documentation set `BELLA_LANGDEF` to
a directory containing `doc-3.15.2/` and `peps/` and run
`python tools/render_conformance.py --check-references`. This read-only check
requires the inputs. It compares clause quotes, checks map anchors and Final
PEP status, and checks bounds for manual ranges and name locators. The register's
`since` field carries exactly the dates its clauses record: one date where all
clauses agree, otherwise each dated clause's suffix and date; an entry whose
clauses record no date has no such field. The generator refuses a register
that differs.
