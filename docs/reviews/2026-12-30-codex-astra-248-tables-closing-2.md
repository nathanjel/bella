# A248 · Independent conformance review

I compared 3afbd7d0 → 078adf90 and 74d70b57 → e0410c3a. I left e305069b and the rehearsed documents in 74d70b57 outside the verdicts. I used the local 3.15.2 manuals, PEP snapshot and pinned interpreter. No network, compilation, corpus, debugger or tracing. Compiled outcomes below use retained expectations and source inspection.

**Disposition.** Hold point 3 for the missing built-in function pointers in two part 7 rows. The part 8 changes pass. The issue affects navigation and the attribution of the promise. Published totals agree with the data.

## 1 · Clause readings and measurements

I used the judgment key in conformance.md at 2052 and the precedence rule at 11. The README separately defines stop standings. A rule requiring the compiled answer and precluding the pin's is “requires”. An explicit choice would be “open”. No deciding rule is “silent”. I found no departure from a controlling document here. All twelve relations are “different” for the indicated observations, including where adjacent controls agree. cites.py checked each quotation against the indicated local lines, collapsing only whitespace. All matched, across 49 distinct ranges. The following locators are relative to doc-3.15.2/reference unless named otherwise. PEP numbers identify peps/pep-NNNN.rst.

* **D-78a, b · requires.** compound_stmts.rst 506–510, 563–564 and 1723–1728, 1742–1743 order entry lookup, exit lookup, then invocation or awaited invocation. The special lookup exception changes how the methods are found. PEP 343 at 246–247 and 492 at 385–386 put exit first. Both notes explicitly identify that conflict. The manuals settle it. In both retained forms I saw get-exit before get-enter and only get-exit followed by OSError for two raising descriptors. The paired manual expectation gives LookupError. The full joined program matched the reference column on 225 lines, 178 distinct from the other column.
* **D-79a, b · silent.** introduction.rst 23–25 warns about implementation details. lexical_analysis.rst 487–488, 511–517 and simple_stmts.rst 840–842 govern wildcard visibility (subject to `__all__`) and undocumented dunder use. datamodel.rst 925–927 describes module lookup. None fixes the exact keys in these dictionaries. The five helper keys were absent on the pin, four in annotationlib and one in codeop. All 38 tracked keys were present in vars of the specified owners. The dunder caveat alone could not settle the plain spellings. I checked the distinctive names in the manuals and PEP snapshot, including co_branches, SSLAgainErrors and is_remote_debug_enabled. Documenting a protocol or an inherited method does not require an own dictionary entry. The 75 names with document locators remain separate.
* **D-80a, b · requires.** builtins/functions.rst 1137–1145 and 1152–1159 put reached invalid class information on the TypeError path. datamodel.rst 3008–3020 and PEP 3119 at 188–192 preserve hook dispatch. PEP 604 at 121 and builtins/stdtypes.rst 6484–6485 support union checks and the early match control. An object with a tuple named `__bases__` does not thereby become a type. On the pin both checks gave False for Empty(), True for (Empty(), int) with the matching operand, and propagated the raising getter's LookupError. The prior-match and hook controls succeeded. All 77 lines matched, 19 differing from the compiled expectations.
* **D-80c · silent.** The same exception rules constrain the outcome. Neither those rules nor datamodel.rst 1251–1252, 3020 specifies a probe of a non-class's bases or the instance's class during validation. A getter logging a read is observable separately from the result. Both raising rows logged bases and proxy-empty logged class before False. In generic.py a getter returning None logged a read before TypeError for both functions, separating the side effect from the required error. The compiled default rejects invalid information before that read. D-80 correctly aggregates to mixed.
* **D-68d, e · requires.** expressions.rst 819–822 and PEP 709 at 146, 152–153 isolate targets even in a class. executionmodel.rst 113–114, 166–167, 200–215, 233–242 and PEP 695 at 493–494 give annotation scopes class access without making the target a class local. The next binding is the enclosing function's. The 160 order/ rows yielded the 27 expected differences. Before alias, generic, bound and default, the comprehension gave 3 followed by module 0 and no cell. Moving it after the declaration restored 1 and the x cell. Both method value reads and the deferred b annotation gave 0 in the affected order.
* **D-68f, g · requires.** executionmodel.rst 152–153 and datamodel.rst 2923–2924 send method reads and nonlocal writes past the class. compound_stmts.rst 1799–1800, executionmodel.rst 204–211 and PEP 695 at 392–393, 400–401 put the parameter in scope, including for other parameters. In the retained class section all 33 expected differences matched. Thirteen readers raised NameError, including definitions on either side. The other twenty gave 53 or NameError. In reduced.py the pin printed 99 and 37 after a nonlocal write, found builtin len in an alias and module 53 in a constraint. L1 and L2 both printed 99 and 99 and rejected both identity comparisons.
* **D-54d · silent.** datamodel.rst 1858–1859 ties tb_lineno to the exception. Lines 1647–1649 and PEP 626 at 163 admit ranges with no line. Lines 1307–1311 specify `__static_attributes__` and its introduction. None assigns the implicit store a source line. All 192 rows matched, including 21 affected None results against a numbered last statement.

probes.py uses the retained program-producing functions and expected columns only. It extracts the class portion of registered_departures.txt and the order cases of scope_resolution. names.py checks the two inventories. Reference programs used PYTHONHASHSEED=0 and -P -s.

## 2 · Stop predicates and witnesses

Part 7 left stops.tsv unchanged. I compared the 16 replacements in part 8 with the source, including the witness-only edits. The standalone stop_sites.py sweep returned 0.

* **Row 45.** call.cpp 826–874 dispatches tuple, union and hook checks. At 877–913 invalid_classinfo raises Python TypeError. The old second-argument refusal is gone. For issubclass the default checks the derived argument first. check_derived at 881 reads its bases and throws exactly “issubclass with a first argument that is not a class but has `__bases__`” only for a tuple. Missing and non-tuple bases produce TypeError, and other getter exceptions propagate. The retained first/empty and first/base runs gave False and True respectively. In generic.py the pin also read the next object's bases and reached int. builtins/functions.rst 1148–1156 does not specify that walk. The built-in is promised at §3 line 66 and §6 line 127, and §1 line 9 supplies the pinned fallback. This makes the refusal an open implementation gap. D-80 grants no exception for it. test_class_information.py checks exit 70 and the diagnostic substring on both compiled routes.
* **Rows 482, 483, 485, 486.** E-06 at line 80 says “Assignment to attributes of built-in types” and gives “CPython already rejects the first” as its reason. CPython accepts the assignment in meta.py. I would keep all four unresolved until that scope is decided. I found no ordinary unrenamed public route. This is a source finding, bounded by the registrations and paths examined.
* **Key selection.** types.cpp 2086–2100 and call.cpp 2910–2913 allow the initial write for Add. The setter changes c->name. table_name at call.cpp 2483 and both readers at 2666–2678 use that current name. A program's own class follows tp_base (types.cpp 732–744) to the native layout base. Its own spelling cannot force a table miss. c_type at call.cpp 2909 includes the registered prelude classes. I checked the registration paths in call.cpp 5200–5250, imports.cpp 1070–1099 and types.cpp 3898–3965, 4278–4298.
* **Sizes.** types.cpp 2406–2416 takes sizes of the native base and adds slot space for derived classes. bootstrap_c.py 937–940 asks for item size even for ordinary object.`__getstate__`. **Offsets.** types.cpp 2381–2394 recurses for offsets and adjusts for managed fields. Direct offset reads work as a trigger after renaming. The default state route needs size first. **Flags.** types.cpp 2359–2378 queries flags on the native subject and heapflags on the first native base of a program class. match.py 38–48 reads the descriptor in both sequence and mapping tests. Creating the subclass before the rename still leaves it dependent on the renamed base's current key.
* **Controls.** On CPython, Add and its pre-existing subclass each retained flags 22024, sizes (24, 0), offsets (16, −32), no match for [] and state None after the rename to Elsewhere. None of the four Elsewhere keys exists. Independently I found identical sets of 468 flags, sizes and offsets keys and exactly 311 heapflags keys matching the subclassable bit. The bound builtin_method has 22786, (64, 0), (0, 40) and typing.Generic has heapflags 22044. All 19 literal struct sequence names have records. Of 97 distinct literal C++ constructor or class keys checked by meta.py, only _abc._abc_data lacked flags. abc.cpp 404–409 takes the heap path for that private type. The internal _UnionBuilder lacks records, but bootstrap_c.py 491–503 returns a member or a Union. The metadata test and C-3-141 are correctly labelled controls for these four predicates.
* **All 13 test_type_metadata.py STOPS routes** land on 11 rows. Row 2 covers super and _interpreters.CrossInterpreterBufferView at subclass creation, 78 covers _types.ModuleType and importlib.util._LazyModule at allocation, and 291 covers _threading_local.local's override. These remain later. Rows 308–315 each name the matching _frozen_importlib lock read under D-33b. The assertions compare the output up to the failing operation, exit 70 and the full diagnostic. No compiled leg was run.

## 3 · Maps at v1.13 and after part 8

I compared both pairs of revisions by unit. The intervening commits did not change these maps. Part 7 changed 23 language and 19 library rows. Part 8 changed 31 and 15 respectively. The two endpoints each give 315 supported language units, 74 promised modules and 140 fully supported retained PEPs. Section 1 line 11 and section 10 line 209 put [P4] in the current promise. I found one pointer issue affecting two library rows. It changes no counts.

**Library-map lines 300 and 302.** The only specification pointer on function/aiter and function/anext now leads to §3 line 52, “Statements, async” [P4]. That covers the protocol used by async for. The actual promise for calling the two built-ins is in §3 line 66, “Every built-in function and type except …” [P1]. Neither is excepted. In particular the two-argument anext default has no counterpart in the async for expansion (compound_stmts.rst 1680–1696). The built-in functions are usable without any of line 52's constructs. [iterator.py](iterator.py) uses ordinary functions, including a generator implementing the awaitable protocol. The pin and both evaluators printed `True Ticket`, `42` and the exhaustion default `17`. The phase 4 implementation history (DECISIONS.md 2665) supports keeping the async cross-reference. The current program check at test_conformance_tables.py 300–301 accepts only the async destination for both functions. It therefore misses this distinction.

The following samples give the manual lines, map result and corresponding specification line or named row. S is dialect-spec.md. The language files are under reference. Module passages are in `library/<module>.rst` beginning at line 4 unless qualified.

### Twenty changed language rows

| Unit | Manual and provision | Disposition and destination |
| --- | --- | --- |
| 030.1 | compound_stmts 1630–1649, coroutine definition and resumption | Supported [P4], S52 and S162 explicitly include running it |
| 031.1 | compound_stmts 1664–1696, async loop and exhaustion | Supported [P4], S52, valid async contexts |
| 032.1 | compound_stmts 1709–1743, async manager | Supported [P4], S52, D-78b added in part 8 |
| 062.1 | datamodel 825–837, async generator call | Supported [P4], S52, call returns iterator |
| 117.1 | datamodel 3826–3844, awaitable and generator-based exception | Supported [P4], S52 await |
| 118.2 | datamodel 3894–3910, throwing through delegation | Supported [P4], S52 coroutine execution |
| 119.1 | datamodel 3926–3940, direct iterator result | Supported [P4], S52 async for |
| 120.2 | datamodel 3990–3994, awaitable exit | Supported [P4], S52 async with, D-78b |
| 133.5 | executionmodel 579–581, process creation | Partial, S67 and S144 [P2+] preserve subprocess import while child start stops |
| 133.7 | executionmodel 582–584, asyncio loop | Supported [P4], S52 and S145 on one thread |
| 153.3 | expressions 904–919, async dictionary comprehension | Supported [P4], S52, C-3-135 awaits key and value |
| 155.3 | expressions 1043–1048, async generator expression | Supported [P4], S52, separate from starred elements |
| 158.1 | expressions 1219–1238, async generator and hooks | Supported [P4], S52 and S145, hooks at expressions 1270–1275 |
| 264.2 | simple_stmts 509–513, empty return and illegal value | Supported [P4], S52 async generators |
| 010.1 | compound_stmts 506–510, 525–536, lookup and suppression | Supported [P1], S61 Exceptions covers suppression, S51 names with |
| 023.1 | compound_stmts 988–995, sequence eligibility | Supported [P1], S51 match, C-3-141 |
| 024.1 | compound_stmts 1063–1073, mapping eligibility | Supported [P1], S51 match, C-3-141 |
| 085.3 | datamodel 1858–1859, traceback line | Partial, S61 [P1] opaque traceback and report lines |
| 104.2 | datamodel 3013–3020, subclass hook | Supported, S127 explicitly honours it, S66 [P1] |
| 151.1 | expressions 819–822, target isolation | Supported [P1], S53 and S64 Expressions and Scoping |

### Twenty changed library rows

| Unit | Manual provision | Disposition and destination |
| --- | --- | --- |
| asyncio | Concurrent I/O, asyncio-task 303–312 includes eager_start | Partial [P4], S145 selector loop, eager start and thread/child limits |
| concurrent.futures | 15–25, 519, 640, 674, executors, futures and waits | Partial [P4], S145 futures and waits, pool limits at read or submit |
| queue | 4–23, synchronised queue types | Present [P4], S145 single-thread use |
| select | 4–20, platform I/O primitives | Present [P4], S145, Linux poll and epoll |
| selectors | 4–24, higher-level multiplexing | Present [P4], S145 |
| socket | 4–25, 1811, 1993, BSD sockets and messages | Partial [P4], S147 limits families, names and messages, distinguishes ancillary send |
| ssl | 4–23, optional OpenSSL dependency | Later [P2+], S147 and S156, source locked but _ssl unavailable |
| subprocess | 4–15, spawning children | Partial [P2+], S144 permits import now |
| sys | 1147–1169, 2020–2027, 2045–2052, async hooks | Partial [P1], S142 and S182, [P4] hooks at S145 |
| signal | 61–69, main-thread handlers | Partial [P1], S143, foreign thread limit |
| contextvars | 4–20, context-local state | Present [P1], S138, still single-threaded with task contexts |
| codecs | 62–74, registry search and LookupError | Partial [P1], S139 lists codecs and defers full registry |
| dataclasses | 4–16, generated methods | Partial [P1], S138 plus staging limit S180 |
| annotationlib | 4–18, annotation inspection | Partial [P1], S138 shim and S55 format limits |
| codeop | 4–22, partial source compilation | Partial, named, S152 and S158 exclude compiling functions, flags available |
| function/aiter | builtins/functions 67–74, iterator acquisition | Present, S52 [P4] protocol, missing S66 built-in pointer |
| function/anext | builtins/functions 88–101, awaitable and default | Present, same pointer issue |
| function/isinstance | builtins/functions 1131–1145, class information | Present, §3 and §6 at S66 and S127, invalid input raises |
| function/issubclass | builtins/functions 1148–1159, subclass checks | Partial, same destinations, row 45 remains open |
| type/Union | builtins/stdtypes 6417–6428 and 6472–6489, union checks | Present, §3 and §6, including short-circuit controls |

### All clause links

I checked all 30 language, 14 library and seven PEP rows carrying one of the five IDs. The clauses belong to their units. These links describe differences, with no additions to departures.

* D-78a goes to 010.1 and 111.1–2 (with, entry and exit), b to 032.1 and 120.1–2 (async counterparts).
* D-79a and b share the module and dictionary passages 067.1, 070.1 and introductory background 211.1. The wildcard rules 231.1 and 269.1 concern a, the dunder passage within 231.3 concerns b. Library a goes to annotationlib and codeop. Library b covers _thread, asyncio for its sslproto submodule, functools, operator, sys and the bytearray, code, frame and function units. Frame includes the locals proxy (library/types.rst 336–343). The two `__new__` audit event names at types.rst 159 and 193 impose no own-key requirement.
* D-80a and c belong on 104.1 and function/isinstance, b and c on 104.2 and function/issubclass. The Union unit links the two result rules. The read rule is separate.
* D-68d–g are relevant to 027.1, 101.1, 125.1 and 151.1, respectively the class statement, class execution, resolution and comprehension isolation. The latter two retain a–c. The annotation and lazy evaluation rows 126.1 and 127.1 take d, e and g. Parameters, generic classes, generic aliases and the type statement (033.1, 035.1, 036.1, 275.1) take d and g. Generic functions (034.1) also take e. In generic.py the generic method's argument and return annotations and the inner class bound all found module 0.
* D-54d covers the attribute 072.4, traceback and line 085.1 and 085.3, namespace preparation 100.1 and execution 101.1. The earlier frame clauses stay on 083.1 and 085.1.
* PEP 343 and 492 record the opposing load orders explicitly and link D-78a and b respectively. 492 also records the superseded yield rule, with code copying separate in 492.2. PEP 695 links d and g on declaration scope, leaving runtime subscription to 695.2. PEP 709 links a–g on isolation at S64, separate from locals, tracing and traceback provisions 709.2–4. PEP 604 and 3119 connect both invalid-information outcomes to unions and hooks. PEP 626.2 links D-54d to line ranges without claiming a particular closing line.
## 4 · Generated views and totals

render_conformance.py --check, --stops-sweep and --check-references each exited 0. I supplied BELLA_LANGDEF=$PWD/val/langdef for the last command and the requested pytest invocation. The first check explicitly skipped references. test_conformance_tables.py, test_register_copies.py, test_closure_names.py and test_bella_lint.py together reached 100% and exited 0 with -q -p no:cacheprovider. I did not run test_missing_names.py or test_excluded_names.py.

The independent ten-line count.py reads the source tables without importing the renderer. It reproduces both matrices at lines 225–242.

| Part | Units | Promised | Available | Partial | Open |
| --- | ---: | ---: | ---: | ---: | ---: |
| Language | 415 | 315 | — | 30 | 2 |
| Modules | 297 | 68 + 6 | 54 | 49 | 10 |
| Built-ins | 212 | — | 146 | 44 | 14 |
| Library topics | 1 | — | 0 | 0 | 0 |
| Retained Final PEPs | 233 | 140 | — | 31 + 28 mixed | 0 |

Of 493 stop conditions, 26 are open and 10 unresolved. For 255 clauses in 76 entries, the nonzero columns by judgment are below. Same and unverified are zero as whole-entry relations. D-21f, D-34ad and D-65b remain unverified individually.

| Judgment | Entries | Different | Conditional | Internal | Mixed |
| --- | ---: | ---: | ---: | ---: | ---: |
| Requires | 5 | 5 | 0 | 0 | 0 |
| Open | 22 | 12 | 9 | 0 | 1 |
| Silent | 29 | 17 | 10 | 1 | 1 |
| Departs | 3 | 2 | 0 | 0 | 1 |
| Mixed | 17 | 9 | 3 | 0 | 5 |

## 5 · Publication boundaries

The part 8 diff changes only cites and since on D-54, since on D-68, and reference, measured, since and cites on D-78 through D-80. After stripping just those four fields, the register texts compare equal. I also compared both sides of the generated region byte for byte. The five replaced specification lines are inside the section 11 markers (built-ins, three judgment rows and unverified comparisons). rules.py adds a single two-argument Rule("no", …) describing runtime names, consistent with D-80 and the register.


## Outside this review

In [collision.py](collision.py), renaming ast.Add to list keeps its size at 24 on the pin, while call.cpp 2483 and types.cpp 2406–2416 predict a silent lookup of the existing sizes:list value 40.

## Verdicts

1. **accept** — All twelve readings, relations and reference observations check out.
2. **accept** — The first-argument gap is open. The four rename predicates warrant unresolved scope pending an E-06 ruling.
3. **hold** — In docs/conformance/library-map.tsv lines 300 and 302 set both spec cells to `§3:66 Builtins [P1] + §3:52 Statements, async [P4]`. Keep both dispositions present and the module promise cells empty. In pipeline/tests/test_conformance_tables.py require both destinations for these functions in test_phase_four. In library_anchor distinguish the two by the words following the coordinate, expecting Builtins for the first and Statements, async for the second. Keep type/async_generator on line 52. Regenerate docs/conformance.md and rerun the checks. No summary totals or author text need changing.
4. **accept** — All requested checks exited 0 and both summary tables agree with the independent counts.
5. **accept** — The field and marker boundaries hold and the D-79 lint row follows its neighbours.
