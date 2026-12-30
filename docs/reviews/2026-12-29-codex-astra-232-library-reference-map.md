# The Library Reference at 3.15.2 on Linux

## First ten minutes

The first join exposed three places where counting lock rows alone would mislead a reader.

* A closure check and an import in a program answer different questions. The build rejects a required undeclared dependency of the library (forward §7, lines 153–155 and tools/closure.py:1586). The program registry can instead retain a refusal until the import executes. The kept test at pipeline/tests/test_compiled_imports.py:661–677 expects exit 70 for resource. Omitted imports, including fcntl, follow a third path.
* A locked module can fail its own import. The lock lists ssl as compiled. Its unguarded import of `_ssl` propagates ModuleNotFoundError (manifest.toml:288–301 and pipeline/tests/test_manifest_sweep.py:99–109). In the other direction `__main__` comes from the program itself.
* Looking for a literal spelling only in library/ would miss contracts. PEP 667:156–191 gives the proxy for optimized locals the Mapping interface. threading.rst:141–144 names the hook argument's four fields without naming its private concrete type. Some CPython names with no leading underscore have no declaration in the supplied texts.

The rows below use the author's 29 December order of authority. The implementation evidence is static. No compiled program, test, closure rebuild, network query or fresh name measurement was run.

## Reading the map

Start with [library-map.tsv](library-map.tsv). Each row gives the spelling, relative RST file under `val/langdef/doc-3.15.2/`, one-based line and literal source anchor. `unit` disambiguates a function from the type it constructs and a module from the type of the same name. The base texts are the two forward files in `val/a226/input/`. The clause decisions come from `val/a228/classification.toml`. When the references need supplementation I used the supplied Final PEPs.

* I scanned the 328 library pages and reconciled the directives to `val/a226/modules.tsv`. The 323 declarations give 321 spellings. I kept the first location in inventory order for email.message and xml.etree.ElementTree and recorded the other in the note. The 24 pages listed by removed.rst are tombstones, excluded before scoring. A dotted module gets its own row even inside a parent's page. A currentmodule directive supplies context. It creates no module.
* The Linux target is manifest.toml:24–35. The Windows-only rows are encodings.mbcs (codecs.rst:1705), msvcrt (msvcrt.rst:11), winsound (winsound.rst:14) and winreg (winreg.rst:16). I confirmed that the pinned Linux interpreter can import ctypes.wintypes. Optional Unix dependencies remain in scope. Site hooks are documented customization points even where a particular installation supplies no file.
* The built-ins count is by page role. The functions list includes decorators, constructors and the awaitable anext. stdtypes uses class declarations where available, and headings or the explicit type references for the remaining types and protocols. Shared operations belong to the relevant types. The two exception aliases on Linux count individually, as do the continuation declarations for exit and credits. The site-installed help object has both a function row and a constant row. The additional section rows preserve the free-threaded guarantees and CPython cost tables under their own stated applicability limits (threadsafety.rst:7–10, time-complexity.rst:7–10). The separate development-mode topic holds D-18g. Navigation and other non-module essays do not increase the module denominator.
* `how` is the exact lock value. Compiled takes CPython source, mapped a native replacement, core a runtime facility and shim a stand-in (manifest.toml:11–15). Aliases can have no independent source file. A dash means no corresponding entry. The 308 lock entries also include 204 names outside the current directive set. The manifest has two additional allocations, marshal and zipimport. Neither supplies a locked module.
* Present means locked with no identified gap in this search. Partial includes documented missing names, named stops on reachable paths, explicit subsets and applicable departures, including conditional ones. An open, silent or requires clause alone leaves availability unchanged. A missing child does not automatically make its parent partial. For built-ins I used forward §§3–6, the native inventory (runtime/src/cpython_names.inc:4765–4921), the baselines and kept tests. The evidence supports availability more strongly than semantic completeness. High confidence identifies a direct decision or source path. Medium marks negative searches, indirect calls and cases requiring interpretation.
* `promised` records §7 explicitly. The exclusion label [X] applies to whole units. A mention, a single excluded member or a description of a shim without a whole-module tier is named. The default at line 153 is later until the compilation ledger shows otherwise. I separate unnamed locked dependencies from explicit phase disagreements. The flag distinguishes a later module already reached from a split implementation and a later subset of sys. The threading shim is actually _thread under compiled threading. C-7-137 and C-9-29 exercise sys hooks. A lock entry by itself says nothing about how much of a later milestone has landed.

## Where an import stops

The absent label is strictly about lock membership after the platform filter. `import_result` separates the following outcomes under ordinary paths, without a same-named program module.

1. For a required dependency during library closure construction, the build names the missing module (manifest.toml:3–9, forward §7:153–155, tools/closure.py:1586–1615). For excluded uses visible in program text the build reports the exclusion, file and line (forward §4:71, pipeline/exclusions.py:63–69).
2. A blanket build-time stop for a program's own import conflicts with the kept tests. pipeline/tests/test_exclusion_report.py:154–207 explicitly requires a successful build, then runs the offending import. pipeline/build.py:1015–1019 records omissions, refused frozen modules and unbuilt children. runtime/src/imports.cpp:457–504 checks those entries and the pinned standard-library table at import. A refused name stops at that point. See also pipeline/tests/test_review_2026_12_03_r51.py:26–65 for logging.handlers and json.tool. For dotted imports the first unavailable parent can decide the outcome.
3. An omission behaves as uninstalled (manifest.toml:288–308). The same lookup can fail for a name outside the standard-library table or an unbuilt codec (pipeline/closed_world.py:97–117, runtime/prelude/bootstrap.py:970–993). In particular sys.monitoring.rst:11–16 describes a sys namespace, so the import failing is expected. Access to the documented sys attribute is missing. A computed lookup has the §7:163 and §8:167 closed-world rule, subject to the runtime's named refusals for recognized library names. The driver preinstalls `__main__` (runtime/src/call.cpp:4773–4777).

In TSV source citations, src/, shims/ and prelude/ start at runtime/. Lib/ denotes the pin's Python source. A § followed by a line refers to the forward specification. The lock's unsupported_functions (lines 101–122) names the actual blocked entry points, including private helpers. I followed these to public callers where possible. A replacement can still work. For example, the stack-formatting functions are adapted, while capture_locals reaches a refusal. A stop in a particular mode does not imply failure on every call. In particular the manifest's general wording on waits is broader than the signal-aware untimed loop in runtime/prelude/_thread.py:139–151. I did not classify every blocking wait as a refusal.

## Clauses and evidence

[citations.tsv](citations.tsv) expands the applicable release citations with their original line ranges. Each departure appears in one departures cell. Where two units share a departure, cross_links names the owning unit. The ledger retains both passages. For example, breakpoint owns D-11a, open owns D-15b, warnings owns D-18e and importlib.machinery owns D-34k. Where loader requirements are declared on importlib.abc the concrete loader can still be present in machinery. Differences repeat on each cited unit. A section shared by both exception groups or set types has links to both. The asyncio-future page sets its context to asyncio.

The cases column counts distinct files listed in conformance/evalc-baseline.txt with a syntactic import, from-import or literal lookup by `__import__` or importlib.import_module. I count the exact source name, plus a documented child named by a from-import. I exclude future directives, implicit parents and dependencies from the count. Branch reachability is unmeasured. Case filenames resolve under conformance/cases/. The kept public sweep generates an import per module at pipeline/tests/test_manifest_sweep.py:82–108, runs the compiled leg at lines 134–158 and checks the result at line 184. A refusal test supports the boundary it checks. I kept single witnesses for absent modules when no second compiled example surfaced. A blank search is marked “none found”. Built-in evidence is a weaker lexical lead from loaded identifiers, which may be shadowed.

Indirect examples are marked in the evidence column. The chain traceback → codeop → `__future__` uses eager edges at closure.lock.json:13134–13137 and 4517–4520. html imports html.entities at 9020–9023. urllib.parse loads its parent and eagerly imports ipaddress at 14369–14372. C-7-03 and C-7-29 look up utf-8-sig through the registry (manifest.toml:224–228). These witnesses explain how a module with zero direct cases can have import evidence.

## The two directions of the name comparison

[names.tsv](names.tsv) preserves baseline order, CPython owner and spelling, with one location for each positive decision. The baseline measures own dictionaries. tools/missing_names.py builds a survey of mapped and core modules and built-in shims, sys, builtins, types, reachable types and MROs, plus sample-only types. It separately visits _asyncio, matches short or qualified type names to runtime/src/cpython_names.inc and treats member records specially on the surplus side. Its NOT_IMPORTED set excludes several unreachable or hidden namespaces. It does not enumerate every pure Python export, prove that inherited operations fail or detect a callable stub. The additional hashlib and builtins omissions come from forward §7:148 and pipeline/tests/test_manifest_sweep.py:29–38.

A documented operation counts even through a private type. In particular the optimized-locals proxy owes the Mapping interface (PEP 667:156, collections.abc.rst:154–156) and specific updates and removals (PEP 667:159–191). This applies to the exposed mapping, with no requirement for where an implementation stores the descriptor. I kept generic dunders without an owner contract on the tracking side. The `code.__new__` and `function.__new__` spellings in types.rst:159,193 name audit events. The constructors themselves have stops on the types row. The organization of the six undocumented public spellings is provisional. The author's underscore rule alone does not settle them. I tracked these separately by kind pending a positive source. The name lookup for `_thread._ExceptHookArgs` leads to threading.excepthook. The traceback type in the baseline is distinct from the traceback module.

[helpers.tsv](helpers.tsv) is the reverse source inventory. The shim globals are `_bella` in annotationlib and codeop (runtime/src/imports.cpp:725–735), and annotationlib's `_bella_refuse_text`, `_bella_refuse_eval` and `_bella_ast_expr`. The marked `_collections_abc` edits bind existing names. The frozen import namespaces contain extra helpers, including the C stand-ins in bootstrap_c.py (runtime/src/call.cpp:5049–5056,5111–5149). D-34ab and D-34ac concern access to those namespaces. The private prelude rows are injected or locally defined implementation names. The export loop at runtime/src/imports.cpp:1068–1093 selects `__all__` and handles intrinsics separately. No surplus count should be inferred from these candidates or charged against conformance. The kept conformance/names-surplus.txt has no nonblank entries in its narrower scope. A measured reverse list requires the integrator's separate compiled sweep.

## Sweep candidates

[sweep.tsv](sweep.tsv) selects 30 present modules in ascending order of direct case count, then exact module spelling. It gives a release location, the risk to test and a call witness when found. A witness shows that the call spelling is exercised somewhere. It need not exercise the proposed edge. I searched conformance/cases and pipeline/tests, including embedded programs and .txt fixtures, then checked owners, aliases and representative call sites by hand. Calls hidden by wrappers, dynamic lookup or generated source can be missed. The checker verifies the selected set, positive witnesses and declaration lines. Negative grep findings remain review judgments.

Several modules do not document three functions. I used declared methods, constructors and a decorator where available. For encodings.utf_8_sig I used the codec interface with the BOM contract at codecs.rst:1718–1725. urllib has only child modules, so the targets name those children. html has two functions, html.entities only tables, keyword two predicates and numbers one explicit method. Their remaining rows name data or attributes and use read status. An unexercised API is a lead for a future sweep, never evidence of a deviation.

## Reproduction

From the repository root, run `PYTHONHASHSEED=0 .venv/bin/python -B -P -s val/a232/verify.py`. The checker reads the saved tables and independently rescans release directives and register coverage. It also recomputes the editorial joins, import counts, sweep selection and the following tables. To regenerate the TSVs only, use the same command with generate.py. The inputs specific to this study are study.py, mapdata.py, choices.txt and sweep.py. No file outside this directory is an output.

## Modules by disposition

| Units | Present | Partial | Absent | Not applicable | Total |
|---|---:|---:|---:|---:|---:|
| compiled | 45 | 39 | 0 | 0 | 84 |
| mapped | 9 | 5 | 0 | 0 | 14 |
| core | 0 | 3 | 0 | 0 | 3 |
| shim | 0 | 3 | 0 | 0 | 3 |
| - | 0 | 0 | 189 | 4 | 193 |
| All modules | 54 | 50 | 189 | 4 | 297 |

104 locked. Of the absent rows, 168 lead to a named stop, 20 to ModuleNotFoundError and one to the existing entry module. 14 have just one kept import witness.

## Promise against lock

Later but locked (7) — asyncio, concurrent.futures, queue, selectors, socket, ssl, subprocess.

Shim split (1) — threading.

Later hooks available (1) — sys.

68 explicit P1 rows, 0 missing. 27 later, 11 excluded, 6 named without a whole-module tier and 185 unnamed. Of the unnamed, 23 are locked.

## Owed and tracked names

| Spelling | Owed | Tracked |
|---|---:|---:|
| public | 52 | 6 |
| underscore | 6 | 6 |
| dunder | 9 | 25 |
| All | 67 | 37 |

Separate source inventory of 329 helper bindings includes 5 shim globals, 84 frozen globals and 240 private prelude bindings.

## Built-ins by disposition

| Units | Present | Partial | Absent | Not applicable | Total |
|---|---:|---:|---:|---:|---:|
| function | 46 | 26 | 1 | 0 | 73 |
| type | 26 | 15 | 0 | 0 | 41 |
| exception | 68 | 3 | 0 | 1 | 72 |
| constant | 6 | 0 | 6 | 0 | 12 |
| section | 0 | 0 | 0 | 14 | 14 |
| Built-ins | 146 | 44 | 7 | 15 | 212 |

The 510 rows include one separate library topic. Of 179 cited clauses, 39 depart, 7 are required, 47 are open and 86 are silent. The 90 sweep targets have 52 call witnesses, 31 calls without a witness and 7 data or attribute reads without a witness.

## Hand checks

| Unit | What to check |
|---|---|
| `__main__` | Decide whether the published table should display the preinstalled entry separately from the lock denominator. |
| `sys` | Review is_remote_debug_enabled and the async hook milestone against the current pin. |
| `type/code` | Check co_branches, co_exceptiontable and the distinction between an audit event and an own constructor. |
| `type/frame` | Confirm how much of PEP 667's delegated Mapping interface should appear as individual proxy methods. |
| `threading` | Review the three undocumented struct-sequence counts and the four documented hook fields. |
| `queue` | Compare the manifest wait language with the signal-interruptible wait path. |
| `ssl` | Confirm that a locked module failing initialization should be displayed as partial. |
| `importlib.abc` | Check ownership of loader contracts when concrete classes survive without the ABC module. |
| `importlib.util` | Distinguish changed search state and extension loader paths from ordinary spec creation. |
| `uuid` | Check automatic node lookup on a host with ip or ifconfig available. |
| `hashlib` | Preserve the separate readings for the optional constructor and the documented scrypt gap. |
| `type/module` | Check the frozen namespace helpers against the integrator's surplus sweep where observable. |
| `test` | Check the assumption that the stripped pin's standard-library table controls the package and all its children. |
