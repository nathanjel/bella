# Independent review of 5d583fc2 and 0d0b21b7

Read CLAUDE.md first. Local evidence only. No builds, CI lookup, tracing or git changes. I take the release and precedence from the review brief. The runtime survey results are the authors' measurements unless explicitly identified as fresh CPython observations.

Reviewed w163 and w165 with 99eedbb9 between them. The file names below without an extension in passage references denote .rst under val/langdef/doc-3.15.2/{reference,library,builtins,whatsnew}, or val/langdef/peps for PEPs. I used the study reports to recover the counting rules and provenance, and read the actual release text to judge the claims. I distinguish the pin, an observation on the pin, a compiled observation, and a specification promise.

## A · What the names establish

I checked all 107 decisions. [names.log](names.log) records the positive lines and whole-word search counts by owner, with the hit lists beside it. [names.py](names.py) searches all four supplied volumes recursively. I accept the 69 owed classifications. 63 point to manual lines that actually contain the name. These include the hook argument attributes at threading 141–144 (the public argument contract, irrespective of private class spelling), generator.gi_frame at inspect 245, the code, frame and traceback members at datamodel 1543–1637, 1706–1780 and 1850–61, both hashlib functions at 326 and 360, and the sys directives. Availability conditions like hashlib 352–358 or E-02 do not erase names. A documented interface member need not be promised a slot in the type's *own* dict.

The ten Mapping names at collections.abc 154–156 need one more link to establish the owner. Datamodel 1715–22 calls f_locals a mapping and allows a write-through proxy. Types 336–343 points to Final PEP 667. Its lines 151–157 commit the optimized view to the full Mapping interface. That fills a gap in the manuals. It does not import the whole MutableMapping row. For the other six proxy names I checked the following.

* `__setitem__` and `__delitem__` are indirect citations. PEP 667:159–160 specifies assignment, 176–184 permits deleting extra keys and forbids deleting real locals. Neither line spells the dunder. Cite datamodel 3320–26 and 3329–35 for the actual names alongside the PEP for applicability.
* setdefault and update are explicit at 161–162, pop at 177–181, copy at 190–192 (plain dict result). Datamodel 3205–13 recommends these generally. Neither that recommendation nor the proxy description specifies this subset. What's New 3.13:2651–55 corroborates copy. The PEP adds detail in the gap and contradicts neither manual.

I found no owner-specific listing requiring reclassification among the 38 tracked pairs. Zero hits include the three struct-sequence counts, SSLAgainErrors, `__alloc__`, _co_code_adaptive, _varname_from_oparg, co_branches, co_exceptiontable, all four `__vectorcalloffset__` pairs and the five unlisted sys spellings. Dunder hits need context. The audit event names at types 159, 187ff and marshal 119,153 are not documentation of own constructor attributes. Copy 116–123 describes a protocol. The matching, repr, comparison, reverse and operator protocols do not promise these particular implementations on the named types. Datamodel 2273–85 explains how an equality override without a hash can yield `__hash__` = None (the pin has None here). It does not list a proxy hash member. I count names by owner and interface, not every inheritance of object. A literal search alone would misclassify these.

### Enforcement and reach

* Four tests passed in pipeline/tests/test_closure_names.py. I also ran main with only compare replaced by list fixtures and a temporary decisions file ([extra.py](extra.py), [extra.log](extra.log)). A new unmarked name, an extra stale mark with otherwise matching lists, and duplicate decisions each exit 1. Update refuses additions before writing and prunes obsolete decisions. List equality also notices order and duplicates. A syntactically valid imaginary sys citation passed, as expected from the regular expression. There is no citation-content test for names. The new test's last empty file exercises missing marks. Its successful update exercises pruning, not rejection of a stale mark in check mode. I read the changed compiled tests including the native subset assertion in test_tee_dealloc.py. Running test_missing_names.py, the tee builds or the actual two-program survey would violate the no-build instruction.
* The 308 lock keys are covered as import targets (59 native plus 250 in the second program, _thread in both). Coverage is a snapshot. tools/missing_names.py:53–100 walks values and MROs of native modules, types and selected instances against cpython_names.inc, taking _ast before _asyncio. It uses first matching scope, skips member-table extras, and has no independent census of unreachable types. A missing scope can become a single ?:type entry. The second program takes one fresh process per name and compares only sorted keys of vars(sys.modules[row]) after import. It never follows values into source classes, nested modules, custom lookup, later lazy loads or later parent mutations. Seven stops check exit status, empty stdout and last error line instead of keys. They are ssl, two concurrent.futures shims and four spellings of the two frozen bootstraps. The hidden bootstrap names and detached prelude dictionaries at runtime/src/imports.cpp:998–1011,1781–99 are not evidence of exposed globals.
* The five listed bindings are genuine shim helpers (imports.cpp:720–732 and runtime/shims/annotationlib.py:1240–54). There are further visible names outside this construction. Either _bella value is itself a Module with annotate_freevars, annotate_with, set_class and refuse, installed directly into its dict at 723–731. No lock row walks vars(annotationlib._bella). These are runtime helpers too. Later changes include child registration on a parent, _ast.Tuple.dims after ast, builtins._ after sys.displayhook (sys 349–376 and runtime/src/call.cpp:1882–1902), sys.last_exc, last_type, last_value and last_traceback installed before the exception hook (sys 1442–89 and call.cpp:4995–5001). These examples show blind spots, not four more proven differences. The time module setter at prelude/time.py:676–79 can also write after import. A test of initial keys cannot verify subsequent values.
* Six documented names are deliberately subtracted from the native reference by tools/cpython_names.py:360–365. The specified pin invocation really has builtins.{copyright,credits,exit,help,license,quit}. See builtins/constants 97–119 and functions 964, site 18–23. §§3,6 and D-18 explain the absence, and the Library map records it. These are additional owed names under the stated rule. The 107 are complete only for the filtered comparison. Keep the runtime's lookup table semantics separate from reporting these six. A name already accounted for as absent should not silently disappear in a purported list of missing CPython names.

## B · Reproduction and fault injection

The clean .venv/bin/python tools/render_conformance.py --check exited 0. With BELLA_LANGDEF=val/langdef, .venv/bin/python -m pytest -p no:cacheprovider -q pipeline/tests/test_{closure_names,conformance_tables}.py passed 4 + 8, including the citation check. Makefile adds a phony generator and runs --check first in verify. I did not run the remaining verify recipes. [check.py](check.py) makes the comparisons and exercises a local tree of the necessary source, test, config and data directories, using the original langdef by absolute path in that copy. [check.log](check.log) includes hashes and failure names. Starting with HEAD~1's specification and empty companion, two generations exactly matched both checked-in byte streams. Removing just the insertion and its blank line recovers the entire HEAD~1 specification including all 71 literal register rows and prose entries. All 360 pre-existing TOML field values across 73 entries compare equal to git show HEAD~1:docs/deviations.toml. The additions are 73 each of reference, measured and cites, and nine since fields.

Each row below started clean. “Test” is the new table module, which itself runs --check. Regeneration is a second experiment on each fault. A pass there distinguishes testing a rule from merely detecting stale output.

| Single edit | --check | Test | After regeneration, check / test |
|---|---|---|---|
| D-01a open to silent | fails validation | fails | regeneration refused |
| D-01 parent open to silent | fails validation | fails | regeneration refused |
| remove D-04j | both stale | fails | passes / fails on 240 and links |
| language 001.1 supported to partial | both stale | fails | passes / passes |
| D-01a first citation 34–34 to 37–37 | detail stale | fails quote too | passes / fails quote |
| D-01 original register sentence, number to string | passes | passes | passes / passes |
| same edit in TOML summary alone | passes | passes | passes / passes |
| add literal D-99 accepted/no row only below markers | passes | passes | passes / passes |

Validation checks the set of parent kinds, so a change within a still-mixed entry can evade that protection. test_links pins only selected individual judgments. A three-line move that still includes the excerpt can pass after regeneration. BELLA_LANGDEF is optional and a wrong directory skips the test. Two further isolated mutations ([more.log](more.log)) changed D-04d from silent to open inside a still-mixed entry and emptied D-04a’s requirement. Both failed both checks for staleness then passed both after regeneration. The separate pipeline/tests/test_register_copies.py compares IDs, status and lint, so it catches a new D-99, not sentence drift. I confirmed both outcomes with [confirm.py](confirm.py). The new test parses generated IDs only. The generator properly preserves author prose even if edited. It cannot certify equivalence to the classified claims.

### What survives rendering

* tools/render_conformance.py:51–111 strips roles, backticks, function/data prefixes and some title punctuation. Library chapters become filename stems. PEP status is printed as final from a constant. The individual commit, Python-Version and title of that PEP citation, and all excerpt text, disappear. The header carries the snapshot. The test checks quotes against ranges, not section identity, version, entailment or historical dates. “Built-in functions, Built-in functions” in the index is a particularly weak locator.
* There is **no automatic eight-word cut**. A long first scope without a suitable subject fails validation. 23 supplied subjects replace scopes in the index. Only the first clause gives the subject, including for mixed parents. Thus D-18 reads “PYTHONPATH supplied” even for warnings and dev mode, D-20 “pbkdf2_hmac without OpenSSL in build” even for codecs, D-04 “automatic GC enabled at positive first threshold” even for class lookup. These are misleading as parent subjects. Only one to three chosen citations survive there and validation requires a subset, never coverage of each kind. For example D-04 lacks Custom classes for its requires clause. Homogeneous groups have a deliberately empty clauses cell. Mixed dates omit unknown suffixes. A common date loses its suffix and any qualification, e.g. D-13's 3.3 refers only to widths.
* Lines 143–228 give departures one governing citation (first by default, override for D-38b), dropping other necessary support such as descriptor precedence for D-38b. The short table has no individual pin or date. Detail carries these but omits the requirement and coverage, and deduplicates formatted citation+file+range. I found no such duplicate at present. Empty strings can pass for semantic fields such as documented, coverage, outcomes or note. No slicing of these cells. Empty pointers become “none found”. cell() escapes pipes etc. and adds code spans to dunders but is not a general Markdown encoder.
* Summary extracts only suffix-shaped departure IDs, discards multiplicity and other differences, groups by first path component or lock status, merges present with supported and not-applicable with background, and assigns absent modules later except [X] or preclassified background. PEP totals ignore set-asides, group by number and first topic, compare just the first word of the disposition and reduce mixed states to partial. Different exclusion IDs alone do not produce partial.
* Lines 231–317 discard the name citations and reconstruct categories by owner. No check that a surplus is actually a helper. Language drops heading line, anchor and sure. Library drops kind/name as separate fields, anchor, manifest, cross_links, cases and sure, combining flag and note. PEP rows drop Python-Version, bears, sure, the separate number and set_aside reason field. Blank disposition shows “set aside”, empty spec line a dash. Gaps omit probe ID as a separate field, finding, L1 and L2, including all nine evaluator differences (a233). 38 compiled cells say “none found”. The gap disposition and spec are inherited via a regex join whose last value wins for duplicate keys. No duplicates today. Assembly from studies had already dropped evidence prose and objections per w165. Those losses precede rendering.
* A related check is red. [related.log](related.log) shows the old register-copy test passes and tools/tests/test_bella_lint.py::test_table fails at line 69. HEAD extends --explain to registered IDs, guarded for missing rules, without adding D-71 through D-77 to RULES. The underlying ID gap predates HEAD. My final focused run including the build-free tee assertion and old register-copy test passed all 14 ([tests.log](tests.log)), excluding this separate lint inventory check. It is not evidence that these commits changed an existing decision.

## B · Clause review

[read.py](read.py) enumerates in TOML order. [contexts.py](contexts.py) retrieves adjacent lines, suppressing repeated lines within each kind. I expanded the critical contexts separately. [prog.py](prog.py) and [prog.out](prog.out) contain my fresh observations with PYTHONHASHSEED=0 .venv/bin/python -P -s val/a234/prog.py. These include the site names, before/after imports, hot descriptor reads, Template, generator escape, handler cleanup, captured targets, locals and loader inheritance. A reference run establishes only one side.

### Requires · 13 checked, 13 supported on the stated point

| Clause | Why the measured result is ruled out |
|---|---|
| D-04i | Datamodel 1176–83, 1206–07 sends lookup on to the base and updates that dictionary on assignment. No shadow or hook yields stale 2 after 3. Ordinary class assignment is outside E-05's raw dictionary write. |
| D-26a | Signal 699–716 says “Returns None if a timeout occurs” and recomputes timeout after an unrelated returning handler. With no requested signal and no time left there is no record to return. C-7-76:641–57 discards the result. Cite the actual observation in addition to this control. |
| D-38a | Datamodel 1152–58 specifically makes this read-only attribute the module namespace. Normal lookup at 2432–34 and overriding data descriptors at 2618–21 reinforce it. The shorthand at 926–27 cannot make the attribute a string. Cold dict, hot str on the pin. |
| D-41a | Expressions 1606–14, 1650–54 adds the mapping’s contents as keywords. Empty contents contribute none. string.templatelib 145–50 specifies variadic `__new__`, no minimum. The pin accepts Template() and rejects Template(**{}). No keyword exists to reject. |
| D-65a | Compound_stmts 281–94 puts del inside the handler by an explicit “as if” translation. 306–09 restores the preceding exception on leaving it. Sys 485–90 makes the innermost active one observable. My prepared mapping saw NoneType on implicit deletion and ValueError on explicit inner deletion. The synchronous callback distinguishes these. PEP 3110:121–26 adds a None store but still deletes inside. Keep the low confidence and limit this conclusion to deletion. |
| D-67a | Expressions 2445–52 makes a lambda a function, 1084–89 makes a yielding function a generator. Exceptions 506–19 covers direct and indirect raises in all generator code, consistent with PEP 479:158–62. Raw escaping StopIteration is excluded. |
| D-68a, b | Expressions 819–30 isolates the target, expressly preserving the outer name. Executionmodel 113–33 gives nearest scope and block-wide binding. Neither the last target nor an artificial intervening unbound local can replace the existing outer binding, including in a subsequent nested read. |
| D-68c | Same isolation plus executionmodel 152–56. Nonlocal must write the nearest actual enclosing function binding. The pin left 70 unchanged. |
| D-68d, e | Executionmodel 165–74, 195–222 admits class names to both alias values and variable annotations. The class has no such binding. The unbound class-local exception cannot turn a comprehension's private target into one. Both results were 900 on my pin. The required enclosing value is well founded. Both compiled results are explicitly inferred, pointers empty. Mark the comparison unverified pending a binary witness, retaining the document judgment. |
| D-71a, b | Expressions 813–30 and executionmodel 113–33 make the later for target local throughout the comprehension apart from the first iterable. Early direct and nested reads have no value. Exceptions 322–25, 646–50 require a name error, never a cell. My direct read saw cell. The precise subclass for a comprehension scope is a separate issue as D-71c says. |

### Departs · all 42 checked

I read “not covered” as no applicable §4 exclusion or later-phase carve-out, not as “unregistered”. §§3 and 5 still support live mappings, literal class writes and computed access. A tier cost gives no dispensation. E-02 is narrow, E-03 concerns instrumentation, E-04 enumerates particular import mechanisms, E-05 lists particular internals. None excludes the entire gc, sys, signal or importlib.machinery API.

**35 pass for the stated requirement and coverage**, subject to the bounds below. Seven need correction or qualification. Dating and the sufficiency of the short locator are separate checks.

| Accepted clauses | Controlling passage and coverage |
|---|---|
| D-04a, b, g, j | gc 38–57, 95–119, 124–138, 151–54, 295–320. The optional collector, once offered with these controls, has a net threshold, selected generation including restored middle, young-only selection at 0 and per-generation reporting. No E-05 for these controls. Datamodel 61–75 allows postponing reclamation generally. It does not convert an enabled threshold control into an unrelated quarter-population test. |
| D-06b, D-10a | simple_stmts 408–11 says the assertion source will be displayed, not that every diagnostic needs markers. Release builds have no exclusion. Compound_stmts 472–75 says SyntaxWarning, controlling over PEP 765:92–95 allowing an error. §3 expressly refuses the transfer in P1. |
| D-11a | functions 166–78 and sys 303–20 specify the default debugger hook. E-03 covers pdb only. A failed import warning is not the ordinary installed default. |
| D-15a, b, D-16b | os 111–14,148–52 and functions 1478–79, io 982–83 give the opt-out and explicit locale choice. No exclusion, including for a non-UTF-8 C locale. Platform 112–15 promises an identifying string, not specifically CPython. D-16 and §7 default defer the port. |
| D-18b, c, d, e | site 13–23, 74–108, 126–69, sys 655–57, 924–31 plus PEP 810:706–13, warnings 210–14. Site, eligible startup entries, all mode and filters are specified. E-04 covers customization including .pth and .start, not initial site import, environment selection or warning controls. Limit b's “executable lines” to eligible ones. Site 106–07 explicitly suppresses those with matching .start files. |
| D-18g, h, i, j | devmode 13–14, io 142–45, sys 385–89 and 430–35 support the four startup effects. No applicable exclusion. For i quote the dependency on the environment, with 1 the enabling case. |
| D-20b, f, g, h, i | hashlib 352–74 limits pbkdf2_hmac explicitly but lists scrypt without that restriction. What's New 3.6:1109–10 gives OpenSSL history. “Without OpenSSL” describes Bella, not the measured pin. §7:148 explicitly acknowledges absence in P1 but gives no E or specific future tier. Codecs 1071–74,1124,1362–65,1381,1470–94 list the codecs and transforms. §7:139 defers the full registry. |
| D-21c, D-24a, b, D-27a | sys 2363–65 says build number and compiler. Signal 38–52 requires later execution, with no particular loop-turn guarantee. Count indefinite non-delivery in continuing Python execution only. Signal 19–22 specifies KeyboardInterrupt under the given inherited default. Warnings 38–41,526–29 specifies showwarning and, for the default, formatwarning. No coverage for these differences. |
| D-34a, f, k, n | importlib 762–76,827–31,937–39,901–07 with 576–86 and 606–14,974–83. Search, code return, concrete metadata/write and extension creation/initialization are documented. E-04 names the ABCs, E-02 reading bytecode, neither a general machinery exemption. |
| D-34aa, ab, ac | Datamodel 601–04,1155–58, functions 2224–26,514–35. Defining globals and namespace dictionaries and a dir list are owed. The list can be incomplete. A whole-namespace stop is not covered. |
| D-38b | Datamodel 2441–67 permits module subclass assignment. 2618–21,2630–31 gives property precedence. The §3/§5 P2+ assignment stop intervenes before lookup. Supply both passages in the short table. |

**Seven questioned rows**

* D-18a. Sys 1601–03 and library/sys_path_init 14–16 require adding PYTHONPATH. “Not covered” is defensible against the literal §4 list alone. But §8:181 expressly groups PYTHONPATH with .pth, .start and site under E-04. Record both readings, for example “ignored by §8 (cites E-04), not enumerated in §4”. D-18c similarly should say that .start is not separately named **in §4**.

* D-24c. Signal 625–28 explicitly says “None or a frame object”. The cell omits that alternative. “Current” is evidence for a real frame where one exists, but the passage does not state that None is restricted to no-frame cases. E-02 explicitly describes lean None. Quote both alternatives and classify the selection condition as silent absent a stronger rule, or document the inference and uncertainty in the table.
* D-24e. gc 134–38 supports a threshold trigger. It does not specify the next evaluation check for a collection already pending. Datamodel 61–75 permits postponement. Split an actual failure to trigger (D-04a) from delay after scheduling (open on reclamation timing). No tier exempts the trigger. Do not count ordinary deferral as a second established violation.
* D-34g, h, i. The results are supported by importlib 429–53,465–77,545–48,617–29. The E-04 coverage is too broad. Importlib 879–84 expressly makes machinery.SourceFileLoader a concrete implementation with these bases. The pin confirmed the four inherited methods. Bella's runtime/prelude/bootstrap.py:764–83,840–55 stops them on that loader too. The machinery map even lists the stops, while linking the departures only to absent importlib.abc. Separate excluded ABC access from uncovered concrete access and link both. E-01 covers unstaged compilation for h only. Merely reading existing source or data is not E-01.
* D-34p. Importlib 145–62 governs public reload of Python modules, specifically excepting a second extension init. It gives no independent contract for private _exec. E-04 correctly covers reload. Narrow to public reload of a reloadable Python source module, identify _exec as the stopping implementation step, and treat any standalone private call separately. Cite 154–62 for re-execution.

### Open and silent · 80 distinct rows

There are 77 open and 109 silent, so one pass taking rows 5,10,15,… within each kind yields only 15 and 21. I kept all of those and continued with 1,6,11,… and then 2,7,12,… until 40 of each, never repeating a row. Exact order follows, with D- understood.

* Open — 03c 03h 04k 07d 16a 19c 20d 25b 29a 29g 38c 43b 50b 60b 65d / 01a 03d 03i 05a 07e 16c 19d 20e 25d 29b 29h 40a 43c 51a 63a 69a / 02a 03e 03j 07a 07f 16d 19e 21a 25e.
* Silent — 12a 17c 18m 20j 25f 27d 28b 28g 32a 33e 34d 34o 34u 34z 39a 52a 57a 59b 65b 66b 74a / 04d 13a 17d 18n 21b 25h 27e 28c 28h 33a 33f 34e 34q 34v 35c 44a 53a 58a 61a.

**Open — 38 supported, one wrong, one incompletely evidenced.**

* D-38c is the strongest correction. Datamodel 926–27 gives a lookup shorthand. Even a conflict would not grant an implementation a choice. Datamodel 1396–98 says `__class__` is the instance's class, 2432–34 invokes normal lookup, 2441–67 specifically assigns module class semantics and distinguishes attribute access from directly reading globals. 2618–21 says “always override”. The pin's descriptor has `__set__`. At one call site the answers changed from type/dict to str/str. I would put c with a under requires and change test_links, which pins the contrary answer. At minimum no cited words expressly allow this choice.
* D-20d is likely right about optional availability. ssl 17–21 references ../includes/optional-module.rst, missing from this snapshot. The checker validates the directive itself. Library index 7–9,25–30 allows optional components, ssl 61–64 requires OpenSSL for this one. Keep the missing expansion visible or supply the actual optionality text. Neither the file name nor optional availability specifies the exact failing import or downstream fallback.
* D-01a, 02a, 03c/d/e/h/i/j and 05a. Functions 1020–25 permits reuse across disjoint lifetimes, addresses are an implementation detail, and 1786–88 says “often”. Datamodel 103–110 and expressions 231–34 expressly permit immutable reuse. io 708,757,891–903, struct 74–79 and argparse 1070,1259 do not require distinct equal objects. SUPPRESS must actually be the sentinel for the identity argument. Datamodel 451 and stdtypes 5396–5407 say unordered.
* D-04k, 19c/d/e, 40a, 43b/c, 50b, 51a, 60b, 63a, 65d, 69a. Datamodel 61–76 allows postponement or omission. Weakref 98–101 conditions the callback on impending finalization. Import 397–400 orders cache removal. Expressions 500ff,819ff, simple_stmts 193,297 and compound_stmts 289,348–54,733 order operations, not destruction of temporaries. D-43b's ambiguous “later items first in reverse” must describe destruction, never evaluation. D-07a/d/e/f involve shutdown `__del__` under datamodel 2046–47 and 2082–87, retaining the single-underscore guarantee. Do not extend that to weakref.finalize, whose reverse order is specified at weakref 284–91.
* D-16a/c/d and 21a. Sys 1251–53,1271–74 leaves identifier and cache choice to the implementation. Importlib 1077–79 allows None and 1185–87 specifies the unusable-tag consequence. Sys 546–49 qualifies the executable path by where it makes sense. D-20e depends explicitly on installed compression modules at shutil 696–99,814–17.
* D-25b/d/e. Signal 38–52 gives the next instruction as an example and allows uninterrupted native work. D-29a/b/g/h. Warnings 22–31 allows ignoring display, distinct from issuing a warning under lexical_analysis 882–84,963–65 and exceptions 902–05.

**Silent — 37 supported on the narrow point, three doubtful.**

* D-21b misses library/sys_path_init 30–57,75–79 and sys 528–42. With PYTHONHOME unset and pyvenv.cfg **alongside** the executable, prefix and exec_prefix point to its containing directory. The base pair remains distinct when the base installation is elsewhere. Bella assigns all four one parent-of-bin path at runtime/src/call.cpp:2424–28. Split this documented case into departs. A freestanding binary without config or landmarks can retain silent. This is a source comparison, not a new binary observation.
* D-25f. “Later point (for example …)” at signal 38–40 gives the same scheduling latitude as D-25d, and 50–52 allows native work to finish. Sys 440–45 does not settle a hook frame's existence. Separate open dispatch timing from silent frame construction. Do not present this as wholly silent.
* D-65b. Compound_stmts 306–09 and sys 485–90 decide the exception while in the handler. There is no specified moment for dropping a hidden iterator. But the observation is in a finaliser. Datamodel 61–76 expressly permits collection after restoration, just as in D-65d. Separate silent hidden-reference lifetime from open callback timing or explain a consistent narrower distinction.
* For D-12a datamodel 1091–1101 specifies a file when supplied but no relocation stage. For 17c/d sys 972–75,1893ff and exceptions 466 cover Python stack limits, not private helper depth or a native reserve. For 18m/n PEP 587:519–21,560–61,1121–46 maps C configuration fields. It does not impose that C configuration API, parser output or import log on a standalone program. Sys 583ff lists flag meanings. For 25h neither signal 38–52 nor sys 440–45 requires _pylong helpers.
* D-20j, 27d/e, 28b/c/g/h. Warnings 526–32 says try reading a line, not how to search, hint or split writes. Sys 440–45,2312–16 does not prescribe presentation hints. What's New 3.15:629–31,694–95 dates suggestions without making them requirements. D-32a io 962–63,1102 gives an opaque position, no decoder replay algorithm.
* D-33a/e/f, 34d/e/o/q/u/v/z, 35c. Import 31–34,192,391ff and importlib 133–39,277–83,429–31,764–85,829,1095–1100 specify cache, finder, loader and invalidation results. No private lock, local names, replacement primitives, underscored helper calls, Linux framework loading, exact candidate universe or metadata import follows. Functions 2351–64 explains package resolution without fixing the globals object for a native re-run.
* D-39a. Expressions 1656–57 imposes the string precondition but, unlike 1652–54 on duplicates, states no required failure. Exceptions 633–34 describes TypeError. Final PEP 584:90–100 illustrates a dict failure, not a universal pre-entry check for these five calls. D-44a exceptions 207–16 covers optional attributes without automatic augmentation of a propagated error. D-52a datamodel 1769,1822 and PEP 626:17–22,44–47 leave no unique line for artificial temporary release. D-53a datamodel 1308–11 specifies the tuple, not cache preparation. D-74a datamodel 1822–25 requires traceback insertion on unwind, not a particular interleaving within the failing frame.
* D-04d. Weakref 103–05 orders callbacks per referent. PEP 442:137–42 orders phases, not callbacks across referents. D-13a. PEP 393:112–14,198–206 specifies a C API cache. Datamodel 365 and stdtypes 2018 do not require that layout of a standalone runtime. D-57a datamodel 272–74 addresses range and overflow, not NaN payload priority. D-58a stdtypes 5761 gives membership, not restart on reentrant table replacement. D-59b expressions 1372–75, simple_stmts 193 and datamodel 3329,3531 do not order a repeat lookup against index conversion. D-61a codecs 576–81 and stdtypes 5125–29 restrict a held buffer without prescribing a codec's export interval. D-66b sys 985–92 gives direct size plus overhead, no equation involving the two type fields.

### Three independent recounts and 30 unit judgments

I used csv.DictReader on the TSVs, not render.maps or summary. [maps.py](maps.py) and [maps.log](maps.log) give the row keys, grouping and distinct links. These are counts of mapped units, not counts of tests or of all 308 modules. All three printed count vectors and link sets match the inputs.

| Filter | Units | Supported or present | Partial | Later | Excluded | Background | Other absent | Links |
|---|---:|---:|---:|---:|---:|---:|---:|---|
| compound_stmts.rst | 38 | 33 | 1 | 3 | 0 | 1 | 0 | D-10a |
| builtins/functions.rst | 73 | 46 | 26 | 0 | 0 | 0 | 1 | D-11a, 15b, 34ab, 34ac |
| module with how=compiled | 84 | 45 | 39 | 0 | 0 | 0 | 0 | D-15a, 18e/h, 20b/f/g/h/i, 24a/b/c, 27a, 34a/f/k/n/p |

* **Compound statements, 9 of 10 sound.** 002.1 if (83), 004.1 for (141), 007.1 except* (335), 009.1 ordinary unwinding (419), 024.1 mapping pattern (1042), 028.1 multiple inheritance (1509) supported by §3 Statements, Exceptions, Classes and §5 tier 3. 009.2 (455–75) partial for D-10. 031.1 (1664) and 032.1 (1709) later under §§3,5 despite earlier running cases. 030.1 (1630–48) needs a split. §7:161 explicitly lowers defining async def and defers running the coroutine. A single high-confidence later for “Coroutine function definition” obscures the exception. Make it partial or separate definition from execution.
* **Functions, 10 of 10 dispositions defensible as availability.** abs 59, globals 936, zip 2244 present under §§3,5,6. Help 964 absent under §3. Breakpoint 163, compile 299, dir 511, locals 1211, memoryview 1310 and open 1396 partial for D-11, staging/E-01, frozen namespace, comprehension stop, octet subset (§6:119) and D-15b respectively. Fix dir's runtime locator from imports.cpp:1818 (plain-name check) to 1796–99. The locals disposition correctly records a gap in a §3 promise, but has no corresponding departure.
* **Compiled modules, 8 of 10 defensible as availability.** abc, weakref (§7:138) and argparse (149) present. Codecs (139), hashlib (148), threading (145) partial for the registry, missing functions and single-thread shim. Subprocess (144) partial in implementation with child creation stopped, selectors (145) present in the lock with C-7-120. Both remain P2+ promises, as the detailed table says. **queue** is also P2+ (145). The map says present with only one thread, while queue 11–14,24–26 specifically describes multi-producer/consumer locking. Count partial for the actual subset or later for the promise. **ssl** (146,155) cannot import at all because _ssl is omitted. See manifest.toml:301–02, C-7-129 and ssl 17–20. Keep how=compiled but assign later or unavailable, not partial. A locked file with no usable module is not a partially usable API.

Thus 27 of 30 dispositions work with the studies' differing definitions. Publishing “supported or present” without defining both loses the distinction. In particular 0 later in this module row is no measure of the §7 milestone count.

## B · Publication language

These are all the non-table lines inside the section 11 markers. I quote the visible text and preserve link destinations.


> Language Reference 3.15.2 · Library Reference 3.15.2 · PEP repository at e003f7d7 of 2026-12-24 · Measured on CPython 3.15.2

The release labels and snapshot agree with the inputs. “Measured on” is safe as a reference pin for observations. It overstates the evidence as a blanket claim. State that this is the reference version, identify measurements separately and flag inferred outcomes.

> Against the language as defined

A fair heading for the direction of comparison. The table needs a legend distinguishing a promise, a lock entry, an actual subset and an exclusion. The chapter, module, built-in and PEP counts have different denominators.

> Modules outside the lock follow §7’s later default unless excluded or platform-specific. The other absent units are built-ins and development mode. Each applicable Final PEP counts once, with differing dispositions grouped as partial. Departure links can recur across documents. The manuals take precedence where a PEP differs.

The first two sentences describe the algorithm for the mapped units. §7:153 supplies the default. The other-absent column counts seven built-in roles (help twice) plus development mode. The third sentence overstates applicability. 233 distinct retained numbers include seven with bears=no (412, 617, 635, 636, 684, 762, 831), all background. Say “each retained PEP” and “different top-level dispositions”. 66 rows are set aside. Recurrence and manual precedence are accurate, though Language before Library should be explicit.

> Departures from the documents

This reads as a complete list. In fact it is the departs subset of the 73 classified parents. The unlinked comprehension stops below make that materially different. State the actual scope until reconciled.

> Against CPython 3.15.2

The pin is right. The index groups parents, with a fifth mixed bucket. The companion actually groups clauses by the four judgments. Readers need short definitions, particularly that requires excludes the pin result and open requires express latitude. Give mixed groups representative subjects and identify selected citations as such.

> Dates with suffixes apply only to those clauses. For other clauses the date was not found. [Full tables and names by module](conformance.md) give the evidence for each comparison.

The suffix rule is correct. “Other clauses” is ambiguous for unsuffixed dates like D-10. Say that an unsuffixed date applies to the whole entry and unlisted suffixes in a dated split have no recorded date. “Not found” is sometimes false. The last sentence is too strong. Two pointers are empty, other cases are narrower controls, and the name evidence locations are dropped. Promise the available evidence and gaps.

### Companion only

The version line and both “Against” headings repeat with the same judgments. The remaining non-table text follows.

> Conformance

A title, with the same scope caveat.

> [Section 11](dialect-spec.md#11-deviation-register) summarises the tables. Specification references use sections, row names and source lines in dialect-spec.md.

Accurate for specification references. The summaries omit much of the context.

> Language Reference

Accurate as a source heading.

> Library Reference

Accurate as a source heading. This is a selected unit inventory. For instance sys_path_init has no module directive of its own.

> Final PEPs

Accurate as a corpus label, including set-asides.

> Suffixes distinguish provisions. Set-aside PEPs are outside the totals in section 11. The manuals govern the conflicts listed here.

Correct. Preserve the reason for setting a PEP aside even when its note is empty.

> Provisions missing from the manuals

Too definitive. These are candidate gaps found by the study, some partial, historical or contested. A233 flags interpretation questions, for example 544 and 667.2.

> The last column identifies retained evidence, including controls and refusals. “None found” leaves the specification in force. Evaluator results are separate from compiled evidence.

The last column reports the available compiled evidence. Absence of that evidence says nothing about operational support. Evaluator results are omitted here and retained in pep-gaps.tsv. Identify that file explicitly.

> The kind records what the documents say. The relation compares the two implementations. A pointer can identify a control or review observation with narrower scope than the clause.

Correct in principle. A narrow witness is not a full pair. Publish the difference between observed and inferred, and explain the two classifications.

> CPython names missing from the compiled program

Needs the snapshot and site qualifications in A.

> The survey uses each module’s or type’s own dictionary. A documented name is owed even where section 4 excludes its use. Undocumented names are tracked separately.

The rule in the last two sentences is right. The first is too general. Seven namespaces cannot be read, native names use a filtered inventory and types are sampled. Avoid suggesting all documented missing names are included.

> The runtime’s own names

The five are genuine. Say “Additional names in surveyed dictionaries” to avoid a claim of exhaustive reach or automatic ownership.

## Material omissions beyond the row judgments

**Missing departures.** The count of 42 is reproducible only inside the classified data. The simplest cross-check is a function returning `[locals()['j'] for j in [17]]`. The pin gave [17]. In a second comprehension it gave [(True, 17, 17)] for membership in dir(), vars()['j'] and locals()['j']. Functions 1243–54 explicitly includes initialized iteration variables (3.12), 2232–41 equates zero-argument vars to locals, 514–15 requires a local-name list. Runtime/src/call.cpp:1071–75,1084–90 and runtime/src/imports.cpp:2894–98 send all three to the same stop. Pipeline/tests/test_frame_locals.py:520–53 explicitly asserts exit 70. This is not a request for a frame object under E-02. §3 Scoping and Builtins cover the operations. Library rows 341 and 369 mention the comprehension stop, 317 omits it, and PEP row 709.2 knows about it. None links a departure for it. D-34ab/ac concern a module argument, an entirely different condition. A reference comparison that ignores these stops is incomplete even on the evidence already in the repository.

Another cross-check is the declaration `global __builtins__` alone. Simple_stmts 1058–77 gives declaration semantics. §3 permits global, E-06 names rebinding or deletion. Pipeline/l1/frontend.py:135–37 rejects the declaration even if never followed by a write. Language 273.1 reports this in a note while showing supported with an empty departure cell. The a231 “Promise against refusal” list also warrants reconciliation for 102.2, 269.1 and 072.3. These are source/test findings, not new paired measurements. The inventory should distinguish a documented stop from a mere untested promise, and a known implementation gap from an accepted deviation. Do not assign new accepted decisions silently.

**Dates missed.** Only 24 clauses carry a positive since. These are concrete omissions even on a narrow reading of the date rule.

| Clause | Release evidence |
|---|---|
| D-15b | Final PEP 686:89–92 explicitly says “This issue was fixed in Python 3.11.” That is precisely the UTF-8-mode fix. What's New 3.15:747–48 dates the locale spelling to 3.10. The default changed in 3.15. Neither is the date of the fix. |
| D-34a | importlib 762–78,827–31 dates both find_spec methods to 3.4. The 3.5 change is for an invalid current directory, outside ordinary paths. |
| D-34h | importlib 465–87 dates source_to_code to 3.4, static method to 3.5 and fullname to 3.15. Use 3.4 for basic conversion. |
| D-34i | importlib 518–27 describes FileLoader expressly providing get_data, added 3.3. |
| D-34n | importlib 972–83 dates both PEP 489 methods to 3.5. |
| D-34p | importlib 145–62,205–08 dates public importlib.reload to 3.4. That says nothing about the particular private helper. |

For composite rows preserve partial dates as such. GC 117–20 and 334–37 dates get_stats to 3.4, callbacks to 3.3 and the two new fields to 3.15. Datamodel 2466–67 dates writable module class to 3.5, not the specialized lookup bug. Signal 711–16 dates timed wait and retry behavior, not the spurious record. Likewise 3.7 for all-code generator conversion and 3.12 for inlining are not evidence of the first erroneous results. Audit adjacent version directives beyond these examples. An index “not found” should not erase a documented component date.

## Decisions

**A — hold.** I would accept the 107 decisions for the filtered snapshot. To lift the hold under the stated documented-name rule, include the six site-added builtins in the missing and owed accounts, using constants 97,98,105,113,114,119 respectively for quit, exit, help, copyright, credits and license. Compare the observed builtins keys to the unfiltered reference for reporting without changing runtime stop semantics. Test that reconciliation separately from the native lookup inventory (113 missing, 75 owed, 38 tracked if nothing else changes). Include the manual dunder cross-references for proxy assignment and deletion and the PEP 667:156 bridge for Mapping, in a companion note if retaining one locator per line. Label the snapshot boundary, seven stops and sampled types. No requirement to inventory every possible later mutation or penalize the five helpers.

**B — hold.** I would lift this after the following changes.

1. Reconcile the three comprehension calls and declaration-only refusal above with the register and both views. Give each supported-but-stopped condition an explicit disposition, source and witness. Resolve the other a231 refusal notes against the same rule. Mark unsettled decisions as such. Do not turn evaluator differences into compiled facts.
2. Correct the seven coverage/requirement rows, D-38c, D-21b and the two timing splits as specified above. Supply direct optionality evidence for D-20d or qualify confidence. Correct 030.1, queue and ssl, the machinery links and stale dir/vars locators. Update dependent summaries, citations and tests including the D-38c expectation.
3. Populate the release dates above, distinguish inference from observation for D-68d/e, name the four kinds and define availability versus promise. Give each departure its measurement version and date or direct clause link to them, show the applicable section(s), retain name evidence, and qualify the publication claims identified above. Use whole-entry subjects or label topics and citations as examples. Keep one register as the source for both views.
4. Reject empty required cells, check the author ID set including prose entries, and test that regeneration preserves all non-generated bytes. Add independent regression fixtures for the corrected judgments, disposition counts and stop-to-departure links. Validate citations against the release inputs in the documentation check. The separate pre-existing lint inventory failure needs tracking, not a change to the author’s register or a relaxation of the test.
