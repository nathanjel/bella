# A126 · Creation conformance

Reviewed 24c5e7a against 303d61e and the local .venv CPython 3.15.2. Local g++ reports 16.2.1, so these are developer runs outside the pinned GCC image. Scope is observable behaviour. D-03 (docs/deviations.toml:20–25) allows identity differences for equal immutable values in either direction. Loss of characters, different calls into user code or other effects require separate examination.

## 1 · By reading

Read CLAUDE.md, the commit, the creation tests and val/REPORT.md lines 45–63. For the before build I archived HEAD~1 under before/ including both old headers and copied the wrappers, anchoring slots.BASE at the original shared locks. Started that library early with growth.py. Relinking just the changed .cpp files would mix Code layouts and inline implementations.

**Intern.** Compare object.hpp old 654–670 with new 654–689. Both keys use the entire string_view. Str::text is UTF-8 including surrogate encodings (535ff), separate from the width-dependent units. A different construction history or width does not supply a second byte representation for equal code points. A surrogate pair is two code points and differs from an astral scalar. Empty and embedded zero bytes participate in the length-aware comparison. In the new power-of-two table a collision advances modulo capacity, no erase breaks a chain and growth at two thirds reinserts all entries by the same hash. Nobody outside intern has a slot pointer. The return value, literal caches, NameMap, SharedKeys (744ff), and TypeCacheEntry (1444ff) hold pointers to the allocated objects. Moving unique_ptrs preserves these, including the just-inserted result. No Python order walks these buckets. sys_intern (call.cpp:1871–76) still rejects subclasses and interns the text, which can return a different object from the first dynamic argument.

**Classes.** The incoming dict copy (types.cpp:1147–48) precedes make_class and is separate from the optimization. Holes there need not become holes in NameMap. In object.hpp:694–739 the vector appends on successful insertion only, exchange keeps an old position and pop nulls its key and removes the index. Equal sizes therefore prove no holes. Old items always filtered. New items copies the vector by value if clean and filters in the same order otherwise. reserve at 1988–90 only sets capacity. ClassAttrs::set and successful pop still bump first (1717–29). A snapshot of Obj handles is shallow. At types.cpp:1395ff each hook target gets a hold as its turn arrives, and the earlier namespace copy is still in scope. Test mutations of later entries as well as additions. The only doubled base find removed is for __init_subclass__ (1417–23). No user code ran between finds. descr_get takes the Obj by value (243), and the slot pointer is not used after binding. Ordinary super, class and instance reads serve as controls.

**Shared.** Old call.cpp:315–326 made fresh str_new results apart from empty and single Latin-1 singletons (core.cpp:643–49). The old co_name and co_qualname getters also did so. Now runtime.hpp:383–395 and types.cpp:2512–13 use cached interned names. Pointer equality of the two source C strings is just a shortcut, equal texts still meet in intern. call.cpp:317–342 keeps one initial doc per Code and interns ASCII letters, digits and underscore including the empty case. Other docs need not be shared across different Code records. Function fields still receive their own Ref and the module, defaults, cells and annotation function are acquired afresh. Watch embedded NUL because Code::doc is const char* (runtime.hpp:359) and both paths infer length. Replacement values do not write back to Code.

**Final, by reading only.** Old types.cpp:4087ff tested every builtin against owner + "." + attribute. New 4090–95 first takes lower_bound of owner + ".". call.cpp:2640–47 strips a common scope prefix in table order. Any matching key lies in a contiguous range beginning at that lower bound. Dots inside either component cannot cause a false negative. A shorter owner of a nested class can pass unnecessarily, then the original exact query decides. [Static inventory](owners.txt) from [owners.py](owners.py) checks the order of 12,414 keys and enumerates all 174 cmethod keys' 30 distinct owners (cpython_names.inc:4483–4656). Strict prefix pairs among those owners are **none**. For completeness the inventory lists all 240 strict prefix pairs across all scopes and each side's prefix result, checked against linear search. int and interpreter both miss, bytes and bytearray both miss and neither is a prefix of the other. _io and decimal pass as enclosing names. No C-method differential probe was run.

## 2 · Generated rows and HEAD

Both trees live here so the caches and wrapper outputs also stay here. after/ is git archive HEAD, seeded from this tree's warm compiler cache. run.sh sets TMPDIR here, disables bytecode writes and uses PYTHONHASHSEED=0. The Python cases use the creation tests' mypy ignore-errors directive. The .ref, .new and .old files are literal stdout. The separate .err and .status files keep diagnostics apart. A stop case gets its own fresh process via stops.py and stops.args. Comparisons count one structured print per line, including an entire ordered list as one row. The focus is the output, with identity-only differences separated in the analysis.

**Growth result.** growth.py produced 100/100 matching HEAD rows. Kept 200 old names, then the requested 20,000 distinct additional names and a further 80,000, checking all 200 after each thousand. The first 20,000 alone would not ensure multiple growths. Starting empty, insertions 21,846, 43,691 and 87,382 suffice for three. Two live instances use 15 shared keys in opposite order. No missing identity, order or read failures.

**Coverage notes.** strings.py compares a literal, a slice of a wider text, a join of characters and the interned result. Includes lone high and low surrogates, an explicit pair vs the scalar, combining text, embedded NUL, 120,001 characters, a str subclass and fresh equal arguments. Orders use generated names. classes.py uses seed 126, multiplier 1664525 and increment 1013904223 modulo 2^32, with an independent namespace per iteration, both dict and class edits, one getattr site and three reads per instance. Additional rows preserve the complete 5,000-name orders. hooks.py covers prepared namespaces including a raw non-dict and a converted one, changes to pending hooks, growth during hooks and rebinding or deletion inside __get__, including the specific __init_subclass__ path. edges.py crosses input deletions with actual class-map holes (types.cpp:1355–59 removes own slot descriptors, 1383ff reinserts), warming the same call site on the class and a subclass. Also interns inside slots, keyword assembly and a set-name hook.

gen.py emits functions.py, holding 5,000 functions from six defs. At each hundred it samples one sibling pair per def, checking identity, captured values, cells, defaults and annotations. pair columns after tag, index, name and qualname are same function, same code, name/name, qual/qual, doc/doc, name/co_name, qual/co_qualname, repeated co_name, repeated co_qualname, both code names across the pair, name/qual and doc/name. Also two separate equal defs, nested classes and methods, lambdas in comprehensions, a generator and a generator expression, replacement and deletion, 14 doc forms and a globals rename. library.py exercises wraps and copy. An extra lone-surrogate *docstring* trial raised UnicodeEncodeError at CPython compilation before any rows. Excluded from the matrix and replaced with a BMP doc. Surrogates in ordinary strings remain in strings.py.

**Initial string rows.** HEAD matches CPython on 43 of 63 lines of strings.py. On ten text rows (4–7, 9–14) and all ten fresh rows only the input object that is identical to the canonical string differs. For instance, for a constructed s = 'virgin value #' + str(i), sys.intern(s) is s is True on CPython and False on HEAD. A second equal input returns the same canonical object on both. CPython Python/sysmodule.c:1005–18 can intern the input itself. Bella call.cpp:1871–76 passes the bytes to intern, which on a miss allocates another Str. D-03. No mismatches in TypeError, order, length, equality, hash agreement or attribute retrieval.

**Hook result.** HEAD matches CPython on all 32 rows of hooks.py. In particular a deleted later descriptor still gets its snapshot turn and a newly added one does not. Replacing the base hook while binding changes what the next subclass observes.

### Embedded NUL truncates the initial function doc · shared path

Smallest tested payload, edges.py:6–8, omitting the row label

```python
def only():
    "\0"
print(repr(only.__doc__))
```

CPython prints `'\x00'`. HEAD prints `''`. For `"a\0b"` the outputs are `'a\x00b'` and `'a'`. This is a value difference. A function must start with the entire doc constant, including embedded zero characters. The emitter (pipeline/backend/cpp.py:455,496) preserved the bytes in edges-new.cpp:61–62. runtime.hpp:359 holds only const char*. The inferred-length string_view at call.cpp:320 loses the suffix before classification. Parent verification follows below. All four warmed cache combinations and both mid-operation order rows match on HEAD.

**Function result.** HEAD matches 647/656 lines of functions.py. All 300 sampled pairs and 300 state rows agree, including independence of the mutable defaults, closure cells and annotation dicts. So do the replacement, deletion, module, generator and comprehension cases. Besides the two NUL values, equal non-name docs across separate defs in this unit can be distinct on HEAD (two global and doc 3, 4, 5, 7, 10, 11). The latter six are also distinct from the result of interning that very doc. These are D-03. CPython's Objects/codeobject.c:117–136 checks all bytes of an ASCII constant, 523–27 interns both code names, and Objects/funcobject.c:211–17 installs the initial fields.

**Class and library results.** All 3,039 classes.py lines agree on HEAD, including the three shared-site reads on every generated class and full proxy orders through size 5,000. All six copy/wrap rows agree. aliases.py adds controls for NUL before a name or non-name suffix and two different defs with identical docs.

**Extra NUL controls.** HEAD prints True for aliases.py's minimal name/doc comparison, against CPython False. Different docs sharing an ASCII name prefix before NUL also coalesce. A non-name prefix of length two does not, and a single Latin-1 character is already a singleton.

## 3 · Parent comparison

Archived the full parent and rebuilt the runtime, including all 119 members. I found an existing archive with the same member keys and copied it in while waiting. The fresh build replaced it before even the first parent program linked. The first wrapper invocation was for growth.py directly (successful exit recorded in growth.old.status), the others use run.sh. Each wrapper writes its kept C++ here and each copied executable is removed after capturing output. The parent matches all 100 growth checkpoints as well.

### Shared · a truncated doc now aliases a name or another doc

Smallest observed change away from CPython, aliases.py:2–4 without the label

```python
def aa():
    "aa\0"
print(aa.__doc__ is aa.__name__)
```

| CPython | HEAD | Parent |
|---|---|---|
| False | True | False |

A second def with doc `"aa\0other"` or `"aa"` also yields False / True / False for the two docs' identity. So does `"ae_0"` vs `"ae_0\0"`. On the other hand two copies of `"aa\0"` now agree with CPython on identity with each other while both have the wrong value. See [all nine controls](aliases.py) and [CPython](aliases.ref), [HEAD](aliases.new), [parent](aliases.old).

Parent call.cpp:323–325 uses separate str_new calls. core.cpp:643–49 only shares the empty and single Latin-1 cases there. HEAD call.cpp:320–24 classifies the shortened string as entirely name characters and interns it into the table used for the function name at 338. The new observable is the alias. The incorrect equality of the values predates this step. D-03 permits identity differences between equal immutables. It cannot explain the value loss or promise that **unequal CPython strings** may be merged. This is one interaction with the old truncation, not a second loss of text. Carry the byte length through classification and construction to preserve the entire constant.

The parent also matches all 3,039 classes.py rows.

**Truncation verified on parent.** edges.old also prints `nul 'a'` and `only ''`. The two NUL doc rows of functions.py have the same lost suffix in both. The old implicit string_view conversion at call.cpp:325 was lengthless too. This is older than the step. The 20 strings.py identity mismatches and the cross-def differences for non-name docs also predate it. strings.py, growth.py, classes.py and hooks.py are byte-identical across builds. Both single-site controls in edges.py moved toward CPython. `def same(): "same"` followed by comparing its doc to its name and its name to co_name prints True True on CPython and HEAD, False False before. The nested factory's name, qualified name and space-containing doc all change from False to True for two calls, matching CPython.

**Delta audit.** Each kept main C++ unit compared byte for byte equal across revisions. In 3,920 main rows including five isolated stops, 342 stdout lines changed (functions 331, edges 2, library 4, aliases 5). Only identity fields changed. Of 2,940 False → True results, CPython says True for 2,933 and False for seven. The latter are precisely the aliases.py comparisons described above. No True → False move. The counts include repeated probes of the same comparison. Four library rows changed. Rebinding both names and clearing a doc kept both versions in agreement with CPython.

**Isolated stops.** On each side exit 70 before stdout, same name in stderr. CPython's one-line results are shown without the tag.

| Probe in stops.py | CPython | Both compiled builds |
|---|---|---|
| types.FunctionType(f.__code__, globals()) then compare three fields | True True True | creating an instance of function, E-07 |
| f.__doc__ is f.__code__.co_consts[0] | True | code.co_consts, E-02 |
| sys._is_interned on name, qualified name and doc | True True False | sys._is_interned, E-05 |
| type with Key(str) as namespace key | 1 Key | subclass of str as a class namespace name, types.cpp:1163 |
| sys.getrefcount(f.__doc__) > 1 | True | sys.getrefcount, E-05 |

## 4 · Model and header

By reading, refmodel/objects.py:1565–90 eagerly interns both names, including dotted names. The header caches them lazily. For an exact string from a def both hand each function initial references shared with its code and siblings. types.cpp:2409–20 replaces only the function field. The model tests initial sharing and rebinding. It is not a full implementation of Python setters, deletion, defaults, annotation state or method wrappers. The model keeps its supplied non-name doc object, so passing the same object to two RefCodes need not model separate C++ code records. For embedded NUL, the model checks the whole string. [modelprobe.py](modelprobe.py) confirmed that RefCode('aa','aa','aa\0') preserves the NUL and that doc is name is False, in agreement with CPython and in disagreement with HEAD. See [output](modelprobe.out). First pytest case passed.

[model.sh](model.sh) runs the requested tests from the isolated HEAD archive, with the worktree .venv and the same slot locks. [Model log](model.log) shows five passing seeds (1, 54, 126, 3152, 65537), each with 5,040 operations across 84 worlds, for 25,200 operations total. Selftest counts deaths within a collection as a multiset.

[Pipeline creation tests](creation.log) passed all three parameters through val/wtest.py. The regular header runs agreed with both the model and CPython for 3,000 operations without cycles and 3,022 with them. Both ASan/UBSan differential runs also agreed for 1,020 and 1,042 operations, respectively.

[object-test](object.log) through val/wmake.py passed including the sanitized reentrancy and unnamed state checks. [Both wrappers returned zero](tests.status).

## 5 · Lifetimes

[life.py](life.py) uses two process arguments to isolate the str-subclass trial. It keeps the code object alive, holds weak references to the namespace values, both kinds of defaults, an assigned doc, the class and the function, drops the original namespace's values, and explicitly collects after class release. Half the classes have slots. Some iterations explicitly delete or replace a value first. Automatic collections are disabled in the measured interval so class-cycle timing is compared at explicit checkpoints. D-04 allows timing/order differences among cycle members. The test compares even these events in order.

**Result.** Both builds match CPython on all 101 object lines and 24 str-subclass lines, including 82 finaliser prints in order. The three initial weakref.ref attempts all raised TypeError. At the function checkpoint the default, keyword default, assigned doc and function were dead. At the class checkpoint all seven weakrefs were dead. Assigning instances of a weak-referenceable str subclass as all three fields also let each replacement die while the code remained accessible. See [objects](life-objects.new) and [subclasses](life-strings.new).

By reading, exact initial strings have no Python finalisers or weakrefs. Code owns the original doc and points to immortal names, with no route from those strings to user objects. The setters at types.cpp:2409–20 cannot install arbitrary replacements into Code. core.cpp:390–405 and 532–48 release the function's defaults, keyword defaults and doc in that order, then later its names. This agrees with CPython Objects/funcobject.c:1184–1234. No additional lifetime was visible by these probes. Raw reference counts and intern flags are the E-05 stops above.

## Results by part

[compare.py](compare.py) compares literal lines including their endings. [Counts by input and changed field](counts.txt) and [every differing row with three outputs](differences.txt) accompany this report. In the field counts the last three entries are parent, HEAD and CPython. Stops are counted separately from differences. The requested test suites and table inspection are outside the generated row counts.

| Part | Generated | HEAD equal | HEAD different | Parent equal | Parent different | Stops per build | Changed lines |
|---|---:|---:|---:|---:|---:|---:|---:|
| 1 intern | 165 | 145 | 20 | 145 | 20 | 0 | 0 |
| 2 classes | 3,076 | 3,075 | 0 | 3,075 | 0 | 1 | 0 |
| 3 shared | 679 | 655 | 20 | 320 | 355 | 4 | 342 |
| 4 final, by reading | 0 | — | — | — | — | — | — |
| 5 lifetimes | 125 | 125 | 0 | 125 | 0 | 0 | 0 |
| **Total** | **4,045** | **4,000** | **40** | **3,665** | **375** | **5** | **342** |

The 40 HEAD differences comprise 28 identity-only D-03 lines (20 intern and eight cross-def doc lines) and 12 NUL-related lines, including overlapping observations of the same truncation. Of the 342 changed lines, 336 now agree fully, five differ on both revisions and one went from agreement to disagreement. Every changed token was an identity boolean. No non-identity change was found between builds.

### Identities that changed

Grouped by comparison, including the copied or wrapped function when it supplied one operand. Each count is a field, so more than one can occur on a line. The final two rows are the seven moves away from CPython.

| Comparison | Changes | Parent | HEAD | CPython |
|---|---:|---|---|---|
| Function names across functions, including after globals rename | 327 | False | True | True |
| Qualified names across functions | 326 | False | True | True |
| Docs across functions, including two true matches on name-character docs across defs and the repeated truncated doc | 267 | False | True | True |
| Function name vs co_name | 324 | False | True | True |
| Qualified name vs co_qualname | 323 | False | True | True |
| Two reads of co_name | 327 | False | True | True |
| Two reads of co_qualname | 327 | False | True | True |
| co_name across code accesses including gi_code | 328 | False | True | True |
| co_qualname across code accesses including gi_code | 328 | False | True | True |
| Doc vs matching function name | 52 | False | True | True |
| Function name vs identical qualified name | 2 | False | True | True |
| Name-character doc vs sys.intern(doc) | 2 | False | True | True |
| Truncated doc vs function name (minimal and three repeated checks) | 4 | False | True | False |
| Different docs shortened to a common name (aa/bb, aa/cc, ii/jj in aliases.py) | 3 | False | True | False |

Initial name sharing and per-code doc sharing otherwise moved toward CPython. Replacing a function field left its code and siblings alone. Class qualified-name identity did not change. The old NUL value bug matters to this step because the new intern decision uses the shortened value.

### Limits

The five named stops above produced no compiled values. C-method selection was inspected only. The 3.15 inlined list comprehension has no separate Python function object to retrieve. Tested lambdas produced there and in a generator expression, and the exposed generator code. No measurement of raw slot addresses, intern flags, allocation failures or exact refcounts. The lone-surrogate doc trial did not produce an executable CPython oracle. The broader CI corpus and pinned GCC image were not run. The network-only nightly status lookup was unavailable. The kept program copies of binaries were removed and build caches left intact as requested. No tracked changes or commit.
