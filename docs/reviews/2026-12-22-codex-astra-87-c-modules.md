## A. Verdict

1. Keep the static, CPython-free product as the default. Reopen source compatibility on a bounded surface.
2. Keep the lockfile ledger and one implementation per package (design 528).
3. Compile Python fallbacks first, then use tested intent mappings and direct library bindings.
4. After the phase 4 core, test C1 with a small accelerator and a hostile ownership case.
5. Admit source extensions individually, including regenerable producer subsets (C4).
6. Offer an explicit in-process island for whole scientific clusters if the author accepts its different contract.
7. For strict builds reject uncovered dependencies by name. Never silently change semantics.
8. Reserve processes for coarse jobs and crash containment. Defer subinterpreters.
9. Skip binary emulation. Consider handles for willing ports only.
10. **Fact 1.** Bella already counts stable heap objects and traverses cycles, but containers hold tagged words (B).
11. This saves a general shadow heap in C1, while invalidating even simple compiled pointer loads in C2.
12. **Fact 2.** Only 26 of 106 platform publishers offer abi3, 5 abi3t and 60 cp315t (C).
13. **Fact 3.** NumPy exports another pointer table and consumers depend on its types, storage and ownership (C).
14. Keep NumPy, SciPy and pandas together. A fast scalar bridge alone proves little.
15. **Unknown.** Can borrowed immediate values survive retention, callbacks and concurrent collection cheaply enough without changing ordinary Bella values?

## B. Bella against Python.h

O and R mean `runtime/include/bella/{object,runtime}.hpp` respectively, S means `runtime/src/`, H means `val/ext/src/cpython/Python-3.15.2/Include/`. Verdicts concern source adapters unless marked binary. “There” means usable semantics, never an exported C entry. Offsets below follow ordinary 64-bit alignment, inferred from declarations.

|Part|Evidence and verdict|Required change|
|---|---|---|
|Heap head|O128,160,183–198,242,438. There. Nonvirtual base, 64-bit ClassObject* at 0, plain uint32 refs at 8, uint16 flags at 12, byte Kind at 14. Separate immortal flag. H object.h:124–168. Binary impossible as it stands.|GIL build puts an 8-byte count union first (32-bit count plus overflow and flags), type at 8. Threaded has owner, flags, mutex, GC bits, local and shared counts then type. Could redesign prefix for **one** ABI, still need actual type records. For C1 use opaque accessors and a C-compatible extension prefix with checked alignment, placement construction and paired destruction. No aliasing C structs onto arbitrary C++ subclasses.|
|Values, id and counts|O72–125,444–450,500, R1181–88,1519–20. Expensive. Zero unset, odd signed 63-bit int, low 10 selected doubles including +0, aligned pointer otherwise (including −0 and NaN). id is immediate bits or half the address.|Pin a canonical address per exposed word for overlapping lifetimes, distinguish bool, preserve heap aliases. Give a retained box counted ownership. A temporary argument box dies too early for a stored borrow. No native Py_REFCNT for a word. Avoid allocating inside infallible GET macros by preparing exposed storage ahead of time, including on mutation. Reject code needing exact counts or digits until separately supported.|
|Unicode|O532–554. Cheap reads, expensive writes. UTF-8 text, ASCII self-storage, otherwise little-endian 1/2/4-byte units, code point length and hash. H cpython/unicodeobject.h:419–423 READY is trivial.|Map KIND, length, ASCII. DATA needs lifetime, native endian, alignment, typed access and full-width terminator. Supply aligned construction storage for New, allow writes, rebuild text and invalidate hash on publication, preserve surviving pointers. Test surrogates.|
|Bytes and bytearray|O2319–26. Cheap reads. std::string, cached hash and export count.|Keep address stable across exports, forbid resize, permit embedded zeros, implement writable unpublished bytes and stealing resize/error rules.|
|Tuple|O2246–53, H cpython/tupleobject.h:9–37. Expensive. Vector of owned words, cached hash.|GET_ITEM borrows from owner, SET_ITEM steals during construction. Hold immediate boxes with owner and invalidate hash on permitted reuse. Inline ob_item array impossible as laid out.|
|List|O2271–75, H cpython/listobject.h:7–47. Expensive.|Translate GET_ITEM, distinguish stealing macro from replacing function. Exposed pointer arrays need synchronized replacement at every mutation, including callbacks. Reject raw ob_item writes or change storage. Neither cast nor detached copy works.|
|Dict|O779–795. Lookup there, borrows expensive. Ordered entries, versions, split and module cells.|GetItem suppresses lookup errors, WithError propagates. Pin through membership, never keep an entry address across rehash. Prefer GetItemRef under concurrency. Implement Next and mutation discipline.|
|Types and inheritance|O1439–65,2186,2254,2275,3386,3695, H cpython/object.h:150–231. MRO and invalidation there, static type compatibility expensive.|Translate PyType_FromSpec slots into ClassObject descriptors first. Static PyTypeObject needs canonical record for its address, Ready, inherited slot tables, metaclass, allocation sizes, version updates and reverse trampolines. Python subclass needs native prefix plus dict/slots and base dealloc. C subclass of Python heap base needs compatible layout, managed attributes and traversal. Enforce CPython's base restrictions and reject unsupported combinations.|
|Errors|R549–577. Raising there, C indicator expensive.|Catch PyError and allocation failures at every entry back into C, keep per-thread pending error separate from handled exception, implement fetch/restore/clear and normalization, convert NULL or −1 on return, distinguish iteration end, detect inconsistent returns as SystemError. Preserve payload, context, traceback and reentrant cleanup. Never unwind through C or Rust.|
|Counting and cycles|O438–450,3787,3941–63,4029,4150,4275,4522–54. There for known kinds. H objimpl.h:171. Expensive integration.|Add extension kind, allocation, GC track/untrack and candidate removal, route tp_traverse edges once each, tp_clear and dealloc. Trial deletion starts at buffered candidates, then weak callbacks, finalizers, resurrection check and clearing. Hidden raw roots can leak even here. D-04 allows timing/order latitude for cycles, D-07 at exit, never arbitrary delayed acyclic drops (deviations 27–31,47–51).|
|Modules|R379–391,2410–24, H moduleobject.h:85–117. Namespace and registry there. State expensive.|Generate full-name → init symbol registry, support single-phase and create/exec, circular imports, failed-init rollback, per-module state, method binding, traverse/clear/free and shutdown. Check interpreter and GIL slots before admission.|
|Buffers and memoryview|O2319, runtime/prelude/memoryview.py:1–10,80,112,261,467,798, H pybuffer.h:10–32. Expensive.|Managed one-dimensional octet holds exist. Add exporter slots, Py_buffer owned obj, format, dimensions, signed strides, suboffsets, flags, contiguity and exactly-once release on failure too. Test negative strides and write-through.|
|Capsules|S unicodedata.cpp:1471–96. Cheap core. Immortal name and repr stand-in.|Add actual void pointer, nullable name matching, import, context, destructor and lifetime. Keep table and code loaded while clients survive.|
|Weak references|O200–210,3511–3581,4391. There.|Connect side records to native target eligibility, weak offsets, clearing order and strong GetRef under lock.|
|Calls|R65–83, H abstract.h:290, cpython/object.h:156,231. Cheap shape, expensive generality.|Args already contiguous positional then keyword values with separate names, optional handover and Ref result. Build pointer vector, names tuple, nargsf and offset scratch slot. Dispatch METH families, stealing conventions, parsing, recursive callbacks and reverse vectorcall.|
|Threads|design 192,647,718, deviations 212–217, H pystate.h:88–109, ceval.h:104–119, critical_section.h:12–50. Impossible in full today.|Single-thread _thread and plain counts. Add attach/nested Ensure/Release, SaveThread/RestoreThread around ALLOW_THREADS, safepoints and suspendable ordered one/two-object locks. Py_mod_gil is a declaration to audit. Legacy code relying on exclusion needs all competing accesses serialized or confinement. A mutex just around native entry misses Bella writers.|


## C. Demand measured

All archive paths below start at `val/ext/src/<name>/`. Where there is one version directory, paths within that package start inside it. Counts are lexical, across branches. **Names/uses** includes function and macro spellings, including flags and object-like macros. It excludes most data, types, enums and generated names. L is in Misc/stable_abi.toml without abi_only, U other public-header candidates, P private _Py, A residual ABI-only functions, I remaining internal-only candidates. H counts internal includes separately. This list test is conservative even for public macros (METH_KEYWORDS is absent from the TOML). See I for replication.

### NumPy 2.5.5 first pass

|Scope|All|L|U|P|A + I|H|
|---|---:|---:|---:|---:|---:|---:|
|2,224 native files and templates, excluding backport|439/11020|283/8670|152/2346|4/4|0|0|
|Backport header alone|331/908|154/373|125/365|51/169|1/1|0|
|f2py/src alone (included in first row)|54/166|38/141|15/24|1/1|0|0|
|35 package union including NumPy, excluding three producers|1028/117299|587/67526|356/48647|73/1090|2/9 + 10/27|see below|

|Pressure|Occurrences and interpretation|
|---|---|
|Ownership|1,838 DECREF, 745 XDECREF, 750 INCREF, 63 XINCREF. 226 selected borrows, comprising tuple macro/function 155/16, list 8/1, dict plain/string/with-error 14/8/24. Also Sequence_Fast_ITEMS 8, Fast_GET_ITEM 6, Dict_GetItemRef 10.|
|Layout|130 selected arrow accesses including 92 tp_* (name 31, free 12, alloc 9), ob_type 7, ob_refcnt 2, ob_item/size/digit 0 each. Another 345 dot tp_* including initializers. The two count reads are disabled debugging (_core/src/multiarray/dtype_transfer.c:45–59). Real pointer arrays occur in array_coercion.c:1164 and umath/ufunc_object.c:4398.|
|Types|20 literal initialized PyTypeObject records, 3 with static keyword, zero FromSpec family, 37 Ready. Includes _rational_tests.c:686,941. Misses pasted names and embedded types. See arrayobject.c:1263, scalartypes.c.src:3459 and multiarraymodule.c:4859–77 under _core/src/multiarray.|
|Error and calls|974 SetString, 400 Format, 181 Occurred, 126 ParseTuple, 55 ParseTupleAndKeywords, 56 BuildValue. 5 Object_Vectorcall and 2 VectorcallMethod.|
|Threads|72 selected tokens including GILState Ensure/Release/Check 9/9/3, BEGIN/END_ALLOW_THREADS 2/2, Save/RestoreThread 4/3, ThreadState Get/GetDict 1/2, BEGIN/END_CRITICAL_SECTION 4/4. Macro definitions hide multiplicity.|
|Private|One each _PyDict_GetItemStringWithError, _PyObject_VAR_SIZE, _Py_HashDouble and _Py_TPFLAGS_HAVE_VECTORCALL. Zero internal includes says little about layout independence.|
|Outside the function/macro count|PyObject 5,373, PyExc_ValueError 705, Py_ssize_t 512, PyExc_TypeError 411, PyTypeObject 190, PyType_Slot 57. PyArray_DESCR, NDIM, DATA appear before parentheses 548, 441, 239 times respectively.|

**Two hard gates.** In `numpy/numpy/_core/src/multiarray/shape.c:91–115` uniqueness can select success vs ValueError on resize. Even a protective extra reference can change this. In the same directory `multiarraymodule.c:5388–90,5410–18` publishes a capsule, rejects multiple interpreters and declares GIL-free support. A free-threaded wheel does not establish subinterpreter support.

**Second API.** `numpy/numpy/_core/code_generators/generate_numpy_api.py:25–46,75–89,206` gets _ARRAY_API by name, checks the capsule, extracts void** and indexes PyArray_API. `generate_ufunc_api.py:17–31,65,134` supplies the parallel ufunc table. Consumers require matching version checks, indices, function signatures, dtype layouts, exact type pointers, allocator and base-object lifetimes. See `scipy/scipy/spatial/src/distance_wrap.c:63–74`, `pandas/pandas/_libs/algos.pyx:16`, `pandas/pandas/_libs/src/vendored/ujson/python/{ujson.c:419,objToJSON.c:606}`, `pybind11/include/pybind11/numpy.h:122,324–353`. A mapped array view cannot furnish those tables. orjson uses __array_struct__ (`src/typeref.rs:169`, `src/ffi/numpy/array.rs:16`), a different interface.

### Package sample

Cy means Cython, R Rust, P3 PyO3, F Fortran. G counts files carrying a Cython generation marker. N counts candidate NumPy API files (self for NumPy). Zero means no evidence in scanned files. X is A except greenlet's I. Fields are arrow total/tp subset/dot tp, **head** is arrow type/count/item/size/digit (ob_ prefix). Types are explicitly static/all initialized records/literal FromSpec/all spec calls including that literal. B counts the seven borrows above. T is GILState plus ALLOW_THREADS tokens/all selected thread tokens.


|Package|Native path|G/N|All|L|U|P|X|H|Fields|Head|Types|B|T|
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
|aiohttp|Cy→C|4/0|504/11660|319/6456|160/5018|24/184|1/2|6|421/184/6|8/0/11/0/4|10/10/0/8|158|26/105|
|bcrypt|R/P3|–|0/0|–|–|–|–|0|–|–|–|0|–|
|cffi|C backend|–|251/1888|161/1302|86/581|3/4|1/1|0|52/30/11|6/0/0/0/0|14/14/0/0|73|19/46|
|charset-normalizer|Cy→C optional|–|0/0|–|–|–|–|0|–|–|–|0|–|
|coverage|C tracer|–|83/282|58/165|25/117|–|–|1|15/2/2|–|0/2/0/0|2|–|
|cryptography|R/P3+cffi|–|0/0|–|–|–|–|0|–|–|–|0|–|
|cython|C/C++ templates|0/1|651/4309|374/2833|230/1392|47/84|–|5|245/69/9|0/0/3/0/1|0/0/0/2|75|75/143|
|frozenlist|Cy→C|–|0/0|–|–|–|–|0|–|–|–|0|–|
|greenlet|C++/asm|–|147/420|81/227|42/142|14/24|10/27|7|31/15/40|–|0/2/0/0|2|0/23|
|hpy|C runtime|–|247/731|193/586|49/131|5/14|–|0|73/56/3|–|1/1/1/2|15|0/4|
|httptools|Cy→C|2/0|442/4775|281/2800|139/1874|21/99|1/2|2|123/73/0|0/0/4/0/2|4/4/0/4|81|12/46|
|kiwisolver|C++/cppy|–|81/350|50/243|31/107|–|–|0|12/12/0|–|0/0/6/6|8|0/7|
|lxml|Cy→C|11/0|645/48165|422/24668|183/22995|40/502|–|11|2038/1366/39|1/0/20/0/7|224/224/0/14|851|58/296|
|markupsafe|C|–|18/35|5/9|13/26|–|–|0|–|–|–|0|–|
|msgpack|Cy→C|1/0|503/3965|303/2004|178/1901|21/59|1/1|1|72/45/0|0/0/2/0/1|3/3/0/2|51|8/28|
|multidict|C+optional Cy|–|230/1591|147/1134|82/456|1/1|–|0|22/21/4|–|0/0/0/8|23|0/92|
|numpy|C/C++/Cy/f2py|0/243|439/11020|283/8670|152/2346|4/4|–|0|130/92/345|7/2/0/0/0|3/20/0/0|226|25/72|
|orjson|R/P3-ffi+C|–|128/588|70/358|48/206|10/24|–|0|0/0/5|–|0/0/1/1|5|0/3|
|pandas|Cy/C/C++|0/8|135/743|79/538|55/204|1/1|–|0|2/1/0|0/0/1/0/0|–|6|14/14|
|pillow|C|–|151/1922|103/1557|47/364|1/1|–|0|7/7/74|–|16/16/0/0|27|20/229|
|protobuf|C/upb|–|192/1462|152/1269|39/192|–|1/1|0|40/0/6|5/0/0/0/0|0/0/3/6|8|0/3|
|psutil|C|–|80/1800|59/1582|20/137|1/81|–|0|2/0/0|–|–|0|26/30|
|psycopg2|C|–|194/2230|133/1658|59/570|1/1|1/1|0|61/61/5|–|0/24/0/0|33|60/98|
|pybind11|C++ headers|0/2|395/871|255/563|125/286|15/22|–|0|96/69/10|–|0/0/1/1|10|13/70|
|pydantic-core|R/P3|–|3/3|3/3|–|–|–|0|0/0/2|–|–|0|–|
|pyyaml|Cy→C|–|3/3|2/2|1/1|–|–|0|–|–|–|0|–|
|regex|C|–|136/1367|88/617|46/748|2/2|–|0|10/5/35|5/0/0/0/0|5/5/0/0|22|2/23|
|rpds-py|R/P3|–|0/0|–|–|–|–|0|–|–|–|0|–|
|scipy|C/C++/Cy/pybind11/Pythran/F/f2py|0/67|172/3773|135/3177|37/596|–|–|0|65/38/0|–|0/6/0/0|33|26/32|
|simplejson|C|–|174/926|105/508|68/417|1/1|–|0|16/12/1|1/0/0/1/0|2/2/0/2|11|0/10|
|sqlalchemy|Cy→C optional|–|0/0|–|–|–|–|0|–|–|–|0|–|
|tornado|C|–|15/19|9/9|6/10|–|–|0|–|–|–|0|–|
|ujson|C|–|94/260|59/192|35/68|–|–|0|2/2/0|–|–|6|–|
|uvloop|Cy→C|1/0|575/16225|363/6871|180/9251|31/102|1/1|2|532/383/8|0/0/2/0/1|77/77/0/2|105|10/36|
|websockets|C|–|24/26|9/10|15/16|–|–|0|1/1/0|–|–|0|–|
|wrapt|C|–|206/1245|179/1080|27/165|–|–|0|25/25/0|–|0/0/0/1|10|0/40|
|yarl|Cy→C|–|0/0|–|–|–|–|0|–|–|–|0|–|
|zope_interface|C|–|101/556|66/417|35/139|–|–|0|7/6/0|1/0/0/0/0|0/0/0/6|6|0/15|

A dash denotes zero. Rust uses dots. In orjson add type/count/item/size/digit **3/12/3/3/2** and long_value 3 (nested fields count twice). See `src/ffi/pylistref.rs:63`, `compat.rs:62–74,193`, `pydictref.rs:27`. In Cython output also check ->long_value then .ob_digit (44 long_value arrows in lxml). Greenlet includes seven different internal headers including pycore_stackref.h. Coverage and generated extensions include pycore_frame.h under guards. These cases cannot all be handled with a missing-symbol list.

Production evidence beyond file extensions and generation banners (archive-relative).

- `numpy/pyproject.toml:1–10`, `pandas/pyproject.toml:10–18`, `scipy/pyproject.toml:18–33` use meson-python. SciPy also requires pybind11 **below 3.1.0**, while the sample has 3.1.0. See `scipy/scipy/linalg/meson.build:67–98` for fblas/flapack wrapper generation and `numpy/numpy/f2py/src/fortranobject.c:105–165` for CPython/array glue. Fortran kernels alone give little guidance about extension cost.
- `charset-normalizer/setup.py:17–34`, `sqlalchemy/setup.py:17–76`, `multidict/setup.py:108–123`, `frozenlist/pyproject.toml:13–46`, yarl/_quoting_c.pyx and yaml/_yaml.pyx inside yarl and pyyaml respectively explain low totals. `pillow/setup.py:20,1083–1100` uses pybind11's parallel build helper for C, `kiwisolver/py/src/variable.cpp:8,299` uses cppy and FromSpec.
- `cryptography/Cargo.toml:33` requests abi3 and abi3t, `src/rust/Cargo.toml:14,25` also links cffi glue. See bcrypt's nested Cargo.toml:11, `rpds-py/Cargo.toml:14`, `pydantic-core/Cargo.toml:30`, `orjson/Cargo.toml:51`. First three need the generated PyO3 layer, orjson uses its FFI directly. No mypyc producer inferred for these 35. In `val/ext/venv/` 243 .so paths include one with mypyc in the basename. Count its linked runtime and generated C separately if source becomes available.

### Producers and alternative implementations

Conditional counts overlap. Columns are PyPy, Graal, limited API, CPython mode, free threading, HPy ABI, target abi3t. C counts physical conditional directive lines, Rust cfg attributes including cfg_attr. API numbers pool all branches and declarations. They are **not** per-mode link requirements.

|Source slice|API|PyPy|Graal|Limited|CP|FT|HPy|3t|
|---|---:|---:|---:|---:|---:|---:|---:|---:|
|cython/Cython/Utility|651/4309|94|44|263|129|45|0|0|
|pybind11/include/pybind11|395/871|28|10|0|0|18|0|0|
|orjson/include/cargo/pyo3-ffi-0.29.3/src|1465/2499|1110|251|185|0|95|0|0|
|hpy including CPython backend|247/731|1|1|0|0|0|33|0|
|numpy without backport|439/11020|0|0|10|0|21|0|20|
|numpy backport alone|331/908|44|0|1|0|5|0|0|
|numpy/numpy/f2py/src|54/166|0|0|0|0|0|0|0|

|Cython mode, ModuleSetupCode.c lines|Type slots/specs|List/Unicode/long internals|Avoid borrowed refs|
|---|---|---|---|
|Limited 66–105|0/1|0/0/0|default 0|
|Graal 169–195|normally 0/0|0/0/0|1|
|PyPy 249–272|1/default 1|0/0/0|1|
|CPython 330–377|default 1/0|normally 1/1/1, list disabled for free threading|default 0|

Limited takes precedence and warns on PyPy/Graal (75–79). Graal mode calls GraalPyFrame_SetLineNumber (934) and special array accessors (arrayarray.h:78–91). pybind11 switches GIL management on both (`detail/common.h:225,278`) yet builds types by slots (`detail/class.h:51–85`). PyO3 hides an unreliable Graal field, calls _Py_TYPE and remaps PyPy symbols (`object.rs:168–221` under the FFI slice). Its sibling pyo3-build-config-0.29.3/src/impl_.rs:113–129 selects stable ABI by version and GIL. Do not impersonate those VMs. NumPy's 20 abi3t guards are all in core includes. See `numpy/numpy/_core/include/numpy/numpyconfig.h:127–129` requiring target ≥2.5 and `ndarraytypes.h:618,791–793,845` hiding prefixes for **clients**. The core itself still builds static types.

### Wheel census

`val/ext/src/wheel-census.json`, last_update 2026-12-01 06:58:41. Projects once per row below, download weights for whole projects in billions, rounded. “Platform” is any tag other than */none/any. The nonexclusive columns describe offers.

|Latest release|Projects|Downloads bn|
|---|---:|---:|
|All|500|129.250|
|Only pure tags|393|98.873|
|No tags (pyspark)|1|0.048|
|Any platform|106|30.329|
|Of those also offering pure|25|8.805|
|Of those only ABI none|5|0.975|
|abi3|26|7.113|
|abi3t (all compressed with abi3)|5|1.807|
|Any cp31?t ABI|77|25.526|
|cp313t / cp314t / cp315t|5 / 75 / 60|1.227 / 25.355 / 21.248|
|cp315t Linux class|59|21.139|
|cp315/cp315|71|22.950|
|cp315t or abi3t|65|23.055|
|cp315/cp315 or abi3|93|28.204|
|abi3 and any cp31?t|18|5.606|
|Neither|21|3.296|
|pp3*|24|7.191|
|GraalPy|4|1.973|

Thus 101 show some non-none ABI. Even platform-only data packages can enter 106, and 25 mixed releases may avoid native code. These weights are neither wheel downloads nor application coverage. A 3.15t island gets candidates for 65/106 (including MarkupSafe, NumPy, pandas, SciPy), subject to target, dependencies and import checks. orjson here offers ordinary 315 but no t. C2 abi3 targets at most 26 observed publishers through that tag. Split the combined tag cp315/abi3.abi3t (e.g. lines 124–125). Its five publishers are cryptography, bcrypt, ast-serialize, argon2-cffi-bindings and hypothesis. All also publish cp314t. Among the top 100, 29 offer platform wheels, 5 abi3, 1 abi3t and 22 cp315t. C1 can reach beyond tags with builds, while pp3/Graal tags show some porting investment. None tells how many packages can regenerate in limited mode.

### NumPy operation index

**+** Bella has a corresponding operation or representation, including partial ones in B. For example, tuple_steal, sequence_fast and number conversions (R848,1166–69,1177–1213), ordinary invoke for vector calls, dictionary insertion for module Add, memory allocation for PyMem, context operations in runtime/prelude/_contextvars.py. **−** needs a new facility, including C pending-error state even where Bella can raise, format parsers, real capsules, exported pointer spans, thread attachment or layout contracts. **=** declaration, flag or build constant to supply. Judgments concern the core operation. Even + needs ABI glue, checks, borrowing and error conversion. No Bella Python.h today. The sign applies to every name on its row. Totals are 291 with a counterpart, 93 gaps and 55 declarations or flags. Counts at left are per family **and sign**.


**Thirty most frequent gaps** (descending, alphabetical ties).

- `PyErr_SetString` 974, `PyErr_Format` 400, `PyErr_Occurred` 181, `PyArg_ParseTuple` 126, `PyErr_Clear` 106
- `PyUnicode_FromFormat` 63, `Py_BuildValue` 56, `PyArg_ParseTupleAndKeywords` 55, `PyObject_HEAD` 45, `PyType_Ready` 37
- `PyCapsule_GetPointer` 36, `PyVarObject_HEAD_INIT` 33, `PyObject_CallMethod` 30, `PyObject_CallFunction` 24, `PyCapsule_New` 22
- `PyErr_ExceptionMatches` 22, `PyModuleDef_HEAD_INIT` 22, `PyErr_Fetch` 20, `PyObject_New` 17, `PyErr_SetObject` 15
- `PyModule_Create` 15, `PyObject_GetBuffer` 11, `Py_SET_TYPE` 11, `PyErr_Restore` 10, `PyTraceMalloc_Untrack` 10
- `PyCapsule_IsValid` 9, `PyErr_BadInternalCall` 9, `PyGILState_Ensure` 9, `PyGILState_Release` 9, `PyBuffer_Release` 8

|Family (names/uses)|Runtime|API token × occurrences, then class|
|---|---|---|
|Argument conversion 5/239|-|`PyArg_ParseTuple` 126L, `PyArg_ParseTupleAndKeywords` 55L, `PyArg_UnpackTuple` 1L, `PyArg_VaParseTupleAndKeywords` 1L, `Py_BuildValue` 56L|
|Errors 10/202|+|`PyErr_CheckSignals` 1L, `PyErr_GivenExceptionMatches` 4L, `PyErr_NewException` 1L, `PyErr_NoMemory` 149L, `PyErr_WarnEx` 23L, `PyErr_WriteUnraisable` 19L, `PyExceptionInstance_Class` 1U|
|↳|+|`PyException_SetCause` 1L, `PyException_SetContext` 1L, `PyException_SetTraceback` 2L|
|Errors 14/1757|-|`PyErr_BadInternalCall` 9L, `PyErr_Clear` 106L, `PyErr_ExceptionMatches` 22L, `PyErr_Fetch` 20L, `PyErr_Format` 400L, `PyErr_NormalizeException` 5L, `PyErr_Occurred` 181L|
|↳|-|`PyErr_Print` 6L, `PyErr_Restore` 10L, `PyErr_SetFromErrno` 1L, `PyErr_SetNone` 3L, `PyErr_SetObject` 15L, `PyErr_SetString` 974L, `PyErr_WarnFormat` 5L|
|Threads 22/78|-|`PyCriticalSection_Begin` 1L, `PyCriticalSection_End` 1L, `PyEval_RestoreThread` 3L, `PyEval_SaveThread` 4L, `PyGILState_Check` 3U, `PyGILState_Ensure` 9L, `PyGILState_Release` 9L|
|↳|-|`PyInterpreterState_Main` 1U, `PyMutex_IsLocked` 2U, `PyMutex_Lock` 5U, `PyMutex_Unlock` 5U, `PyThreadState_Get` 1L, `PyThreadState_GetDict` 2L, `PyThread_acquire_lock` 6L|
|↳|-|`PyThread_allocate_lock` 4L, `PyThread_free_lock` 1L, `PyThread_release_lock` 4L, `PyUnstable_Module_SetGIL` 5U, `Py_BEGIN_ALLOW_THREADS` 2L, `Py_BEGIN_CRITICAL_SECTION` 4L, `Py_END_ALLOW_THREADS` 2L|
|↳|-|`Py_END_CRITICAL_SECTION` 4L|
|Threads 3/33|=|`Py_GIL_DISABLED` 21U, `Py_MOD_GIL_NOT_USED` 11U, `Py_MOD_PER_INTERPRETER_GIL_SUPPORTED` 1U|
|Buffers 1/2|+|`PyMemoryView_Check` 2U|
|Buffers 6/27|-|`PyBuffer_Release` 8L, `PyMemoryView_FromObject` 4L, `PyMemoryView_GET_BASE` 1U, `PyMemoryView_GET_BUFFER` 2U, `PyObject_CheckBuffer` 1L, `PyObject_GetBuffer` 11L|
|Buffers 9/55|=|`PyBUF_ANY_CONTIGUOUS` 4L, `PyBUF_C_CONTIGUOUS` 2L, `PyBUF_FORMAT` 14L, `PyBUF_F_CONTIGUOUS` 4L, `PyBUF_ND` 2L, `PyBUF_SIMPLE` 10L, `PyBUF_STRIDES` 4L|
|↳|=|`PyBUF_WRITABLE` 5L, `PyBUF_WRITEABLE` 10U|
|Capsules 7/79|-|`PyCapsule_CheckExact` 7U, `PyCapsule_GetContext` 2L, `PyCapsule_GetPointer` 36L, `PyCapsule_IsValid` 9L, `PyCapsule_New` 22L, `PyCapsule_SetContext` 2L, `PyCapsule_SetName` 1L|
|Allocation and GC 15/409|+|`PyMem_Calloc` 10L, `PyMem_FREE` 18U, `PyMem_Free` 84L, `PyMem_MALLOC` 1U, `PyMem_Malloc` 66L, `PyMem_RawCalloc` 10L, `PyMem_RawFree` 111L|
|↳|+|`PyMem_RawMalloc` 71L, `PyMem_RawRealloc` 12L, `PyMem_Realloc` 5L, `PyObject_Del` 3U, `PyObject_FREE` 1U, `PyObject_Free` 9L, `PyObject_Malloc` 3L|
|↳|+|`Py_VISIT` 5U|
|Allocation and GC 11/44|-|`PyObject_GC_Del` 1L, `PyObject_GC_New` 1U, `PyObject_GC_Track` 1L, `PyObject_GC_UnTrack` 1L, `PyObject_INIT` 1U, `PyObject_Init` 3L, `PyObject_InitVar` 2L|
|↳|-|`PyObject_New` 17U, `PyObject_NewVar` 1U, `PyTraceMalloc_Track` 6U, `PyTraceMalloc_Untrack` 10U|
|Ownership 10/3603|+|`PyUnstable_SetImmortal` 3U, `Py_CLEAR` 46L, `Py_DECREF` 1838L, `Py_INCREF` 750L, `Py_NewRef` 31L, `Py_SETREF` 97U, `Py_XDECREF` 745L|
|↳|+|`Py_XINCREF` 63L, `Py_XNewRef` 2L, `Py_XSETREF` 28U|
|Ownership 4/7|-|`PyUnstable_Object_IsUniqueReferencedTemporary` 1U, `PyUnstable_Object_IsUniquelyReferenced` 2U, `Py_REFCNT` 3L, `Py_SET_REFCNT` 1L|
|Module and import 7/64|+|`PyImport_Import` 3L, `PyImport_ImportModule` 22L, `PyModule_AddIntConstant` 9L, `PyModule_AddObject` 20L, `PyModule_AddStringConstant` 1L, `PyModule_GetDict` 8L, `PySys_GetObject` 1L|
|Module and import 4/45|-|`PyModuleDef_HEAD_INIT` 22U, `PyModuleDef_Init` 6L, `PyModule_Create` 15U, `PyModule_Create2` 2L|
|Module and import 5/44|=|`PyMODINIT_FUNC` 22U, `Py_MOD_MULTIPLE_INTERPRETERS_NOT_SUPPORTED` 5U, `Py_mod_exec` 5L, `Py_mod_gil` 6L, `Py_mod_multiple_interpreters` 6L|
|Type and layout 6/211|+|`PyType_Check` 8U, `PyType_GenericNew` 2L, `PyType_IsSubtype` 14L, `PyType_Modified` 1L, `Py_SIZE` 2L, `Py_TYPE` 184L|
|Type and layout 9/137|-|`PyObject_HEAD` 45U, `PyObject_HEAD_INIT` 5U, `PyObject_VAR_HEAD` 2U, `PyType_GetFlags` 1L, `PyType_Ready` 37L, `PyVarObject_HEAD_INIT` 33U, `Py_SET_SIZE` 2L|
|↳|-|`Py_SET_TYPE` 11L, `_PyObject_VAR_SIZE` 1P|
|Type and layout 16/70|=|`Py_TPFLAGS_BASETYPE` 4L, `Py_TPFLAGS_DEFAULT` 26L, `Py_TPFLAGS_HAVE_GC` 2L, `Py_TPFLAGS_HAVE_VECTORCALL` 1L, `Py_TPFLAGS_HEAPTYPE` 2U, `Py_TPFLAGS_METHOD_DESCRIPTOR` 1L, `Py_TPFLAGS_SEQUENCE` 1U|
|↳|=|`READONLY` 16U, `T_BOOL` 1U, `T_CHAR` 3U, `T_INT` 4U, `T_OBJECT` 4U, `T_OBJECT_EX` 1U, `T_PYSSIZET` 2U|
|↳|=|`T_ULONGLONG` 1U, `_Py_TPFLAGS_HAVE_VECTORCALL` 1P|
|Call 13/85|+|`PyCallable_Check` 10L, `PyEval_GetBuiltins` 1L, `PyMethod_New` 1U, `PyObject_Call` 11L, `PyObject_CallFunctionObjArgs` 29L, `PyObject_CallMethodNoArgs` 1U, `PyObject_CallMethodOneArg` 1U|
|↳|+|`PyObject_CallObject` 10L, `PyObject_CallOneArg` 2U, `PyObject_Vectorcall` 5L, `PyObject_VectorcallMethod` 2L, `Py_EnterRecursiveCall` 6L, `Py_LeaveRecursiveCall` 6L|
|Call 4/61|-|`PyObject_CallFunction` 24L, `PyObject_CallMethod` 30L, `PyVectorcall_Call` 2L, `PyVectorcall_NARGS` 5L|
|Call 6/512|=|`METH_CLASS` 8L, `METH_FASTCALL` 78L, `METH_KEYWORDS` 164U, `METH_NOARGS` 35L, `METH_O` 29L, `METH_VARARGS` 198L|
|Object protocol 30/282|+|`PyObject_AsFileDescriptor` 2L, `PyObject_Bytes` 1L, `PyObject_ClearWeakRefs` 1L, `PyObject_Format` 2L, `PyObject_GenericGetAttr` 4L, `PyObject_GenericGetDict` 1L, `PyObject_GenericSetAttr` 4L|
|↳|+|`PyObject_GetAttr` 10L, `PyObject_GetAttrString` 55L, `PyObject_GetItem` 10L, `PyObject_GetIter` 1L, `PyObject_GetOptionalAttr` 9L, `PyObject_HasAttrString` 16L, `PyObject_Hash` 9L|
|↳|+|`PyObject_IsInstance` 13L, `PyObject_IsSubclass` 3L, `PyObject_IsTrue` 22L, `PyObject_Length` 5L, `PyObject_LengthHint` 1U, `PyObject_Not` 2L, `PyObject_Print` 14U|
|↳|+|`PyObject_RichCompare` 6L, `PyObject_RichCompareBool` 32L, `PyObject_SelfIter` 5L, `PyObject_SetAttrString` 5L, `PyObject_SetItem` 3L, `PyObject_Size` 1L, `PyObject_Str` 13L|
|↳|+|`PyObject_Type` 1L, `PyObject_TypeCheck` 31U|
|Mapping 25/301|+|`PyDictProxy_New` 2L, `PyDict_Check` 7U, `PyDict_CheckExact` 6U, `PyDict_Contains` 5L, `PyDict_ContainsString` 1U, `PyDict_Copy` 2L, `PyDict_DelItem` 4L|
|↳|+|`PyDict_DelItemString` 2L, `PyDict_GET_SIZE` 1U, `PyDict_GetItem` 14L, `PyDict_GetItemRef` 10L, `PyDict_GetItemString` 8L, `PyDict_GetItemStringRef` 14L, `PyDict_GetItemWithError` 24L|
|↳|+|`PyDict_Keys` 1L, `PyDict_Merge` 3L, `PyDict_New` 36L, `PyDict_Next` 15L, `PyDict_SetDefaultRef` 3L, `PyDict_SetItem` 26L, `PyDict_SetItemString` 101L|
|↳|+|`PyDict_Size` 7L, `PyDict_Values` 1L, `PyMapping_GetItemString` 7L, `_PyDict_GetItemStringWithError` 1P|
|Tuple 12/590|+|`PyTuple_Check` 55U, `PyTuple_CheckExact` 16U, `PyTuple_FromArray` 9U, `PyTuple_GET_ITEM` 155U, `PyTuple_GET_SIZE` 88U, `PyTuple_GetItem` 16L, `PyTuple_GetSlice` 3L|
|↳|+|`PyTuple_New` 71L, `PyTuple_Pack` 27L, `PyTuple_SET_ITEM` 112U, `PyTuple_SetItem` 2L, `PyTuple_Size` 36L|
|List 11/72|+|`PyList_Append` 12L, `PyList_AsTuple` 1L, `PyList_Check` 17U, `PyList_CheckExact` 2U, `PyList_GET_ITEM` 8U, `PyList_GET_SIZE` 6U, `PyList_GetItem` 1L|
|↳|+|`PyList_New` 16L, `PyList_SET_ITEM` 7U, `PyList_Size` 1L, `PyList_Sort` 1L|
|Other sequence 22/147|+|`PyIter_Check` 1L, `PyIter_Next` 2L, `PySeqIter_New` 1L, `PySequence_Check` 24L, `PySequence_Concat` 2L, `PySequence_Contains` 2L, `PySequence_Fast` 14L|
|↳|+|`PySequence_Fast_GET_ITEM` 6U, `PySequence_Fast_GET_SIZE` 11U, `PySequence_GetItem` 27L, `PySequence_InPlaceConcat` 1L, `PySequence_InPlaceRepeat` 1L, `PySequence_Length` 6L, `PySequence_List` 2L|
|↳|+|`PySequence_Repeat` 1L, `PySequence_SetItem` 2L, `PySequence_Size` 28L, `PySequence_Tuple` 4L, `PySlice_AdjustIndices` 2L, `PySlice_Check` 3U, `PySlice_GetIndicesEx` 5L|
|↳|+|`PySlice_New` 2L|
|Other sequence 1/8|-|`PySequence_Fast_ITEMS` 8U|
|Bytes 8/92|+|`PyBytes_AS_STRING` 12U, `PyBytes_AsString` 5L, `PyBytes_AsStringAndSize` 7L, `PyBytes_Check` 45U, `PyBytes_FromString` 1L, `PyBytes_FromStringAndSize` 9L, `PyBytes_GET_SIZE` 10U|
|↳|+|`PyBytes_Size` 3L|
|Unicode 40/314|+|`PyUnicode_1BYTE_DATA` 1U, `PyUnicode_2BYTE_DATA` 1U, `PyUnicode_4BYTE_DATA` 1U, `PyUnicode_AsASCIIString` 10L, `PyUnicode_AsEncodedString` 1L, `PyUnicode_AsLatin1String` 2L, `PyUnicode_AsUCS4` 1L|
|↳|+|`PyUnicode_AsUCS4Copy` 2L, `PyUnicode_AsUTF8` 2U, `PyUnicode_AsUTF8AndSize` 17L, `PyUnicode_AsUTF8String` 4L, `PyUnicode_Check` 73U, `PyUnicode_CheckExact` 2U, `PyUnicode_Compare` 3L|
|↳|+|`PyUnicode_CompareWithASCIIString` 4L, `PyUnicode_Concat` 7L, `PyUnicode_Contains` 1L, `PyUnicode_Format` 2L, `PyUnicode_FromEncodedObject` 15L, `PyUnicode_FromKindAndData` 5U, `PyUnicode_FromObject` 1L|
|↳|+|`PyUnicode_FromString` 90L, `PyUnicode_FromStringAndSize` 14L, `PyUnicode_GET_LENGTH` 3U, `PyUnicode_GetLength` 13L, `PyUnicode_InternFromString` 2L, `PyUnicode_KIND` 2U, `PyUnicode_READ_CHAR` 1U|
|↳|+|`PyUnicode_Replace` 1L, `PyUnicode_Substring` 1L, `PyUnicode_Tailmatch` 1L, `Py_UNICODE_ISALNUM` 2U, `Py_UNICODE_ISALPHA` 2U, `Py_UNICODE_ISDECIMAL` 1U, `Py_UNICODE_ISDIGIT` 2U|
|↳|+|`Py_UNICODE_ISLOWER` 2U, `Py_UNICODE_ISNUMERIC` 1U, `Py_UNICODE_ISSPACE` 17U, `Py_UNICODE_ISTITLE` 2U, `Py_UNICODE_ISUPPER` 2U|
|Unicode 2/64|-|`PyUnicode_FromFormat` 63L, `PyUnicode_FromFormatV` 1L|
|Numbers 52/465|+|`PyBool_Check` 10U, `PyBool_FromLong` 21L, `PyComplex_AsCComplex` 5U, `PyComplex_Check` 5U, `PyComplex_CheckExact` 5U, `PyComplex_FromCComplex` 1U, `PyComplex_FromDoubles` 4L|
|↳|+|`PyComplex_ImagAsDouble` 3L, `PyComplex_RealAsDouble` 3L, `PyFloat_AS_DOUBLE` 6U, `PyFloat_AsDouble` 15L, `PyFloat_Check` 8U, `PyFloat_CheckExact` 7U, `PyFloat_FromDouble` 24L|
|↳|+|`PyFloat_FromString` 1L, `PyIndex_Check` 2L, `PyLong_AsLong` 33L, `PyLong_AsLongAndOverflow` 5L, `PyLong_AsLongLong` 13L, `PyLong_AsLongLongAndOverflow` 1L, `PyLong_AsSsize_t` 13L|
|↳|+|`PyLong_AsUnsignedLongLong` 5L, `PyLong_AsUnsignedLongLongMask` 1L, `PyLong_AsVoidPtr` 3L, `PyLong_Check` 18U, `PyLong_CheckExact` 15U, `PyLong_FromLong` 127L, `PyLong_FromLongLong` 18L|
|↳|+|`PyLong_FromSsize_t` 11L, `PyLong_FromUnicodeObject` 2U, `PyLong_FromUnsignedLong` 5L, `PyLong_FromUnsignedLongLong` 9L, `PyLong_FromVoidPtr` 4L, `PyLong_IsZero` 1U, `PyNumber_Absolute` 2L|
|↳|+|`PyNumber_Add` 10L, `PyNumber_And` 1L, `PyNumber_AsSsize_t` 4L, `PyNumber_Check` 3L, `PyNumber_Float` 2L, `PyNumber_FloorDivide` 1L, `PyNumber_Index` 2L|
|↳|+|`PyNumber_Long` 6L, `PyNumber_Lshift` 3L, `PyNumber_Multiply` 8L, `PyNumber_Negative` 3L, `PyNumber_Or` 4L, `PyNumber_Power` 3L, `PyNumber_Rshift` 1L|
|↳|+|`PyNumber_Subtract` 4L, `PyNumber_TrueDivide` 3L, `_Py_HashDouble` 1P|
|Time and context 11/20|+|`PyContextVar_Get` 4U, `PyContextVar_New` 2U, `PyContextVar_Set` 1U, `PyDateTime_Check` 2U, `PyDateTime_FromDateAndTime` 2U, `PyDateTime_IMPORT` 1U, `PyDateTime_TimeZone_UTC` 1U|
|↳|+|`PyDate_Check` 2U, `PyDate_FromDate` 1U, `PyDelta_Check` 2U, `PyDelta_FromDSU` 2U|
|Constants and return 9/653|+|`Py_Ellipsis` 9U, `Py_False` 32U, `Py_None` 318U, `Py_NotImplemented` 125U, `Py_RETURN_FALSE` 19U, `Py_RETURN_NONE` 84U, `Py_RETURN_NOTIMPLEMENTED` 13U|
|↳|+|`Py_RETURN_TRUE` 20U, `Py_True` 33U|
|Build and other 9/115|+|`PyOS_snprintf` 25L, `PyOS_string_to_double` 2L, `Py_EQ` 37U, `Py_GE` 6U, `Py_GT` 11U, `Py_GenericAlias` 4L, `Py_LE` 6U|
|↳|+|`Py_LT` 10U, `Py_NE` 14U|
|Build and other 4/11|-|`Py_FatalError` 6L, `Py_Finalize` 1L, `Py_Initialize` 1L, `Py_IsInitialized` 3L|
|Build and other 16/122|=|`PY_LONG_LONG` 13U, `PY_MAJOR_VERSION` 1U, `PY_MINOR_VERSION` 1U, `PY_SSIZE_T_MAX` 12U, `PY_VECTORCALL_ARGUMENTS_OFFSET` 2L, `PY_VERSION_HEX` 36U, `Py_CHARMASK` 5U|
|↳|=|`Py_CLEANUP_SUPPORTED` 2U, `Py_LIMITED_API` 14U, `Py_MAX` 5U, `Py_MIN` 4U, `Py_PRINT_RAW` 1U, `Py_SAFE_DOWNCAST` 2U, `Py_TARGET_ABI3T` 20U|
|↳|=|`Py_UNUSED` 3U, `Py_USING_UNICODE` 1U|

## D. What each route buys

Estimates below are engineering judgments, in thousands of new handwritten lines including integration/tests and person-weeks (pw) after thread core. One host/target first. Lower ends cover a deliberately narrow accepted workload, upper ends include failure paths, callback reentry, concurrency and packaging on another target. No upper end promises arbitrary-program equivalence. Generated files, dependencies and independent porting of the package's Python dialect are excluded. For scale, even 100 new operations at 20–80 lines each imply 2–8k before ownership, loader or tests. No timing measured. Design 536–538 labels its numbers hypotheses.

### I-A. One interpreter in process — 12–32k, 24–70 pw

Embed pinned libpython, control paths/startup/shutdown, load matching wheels and dependent libraries, attach thread states, cache inverse proxies by identity, translate protocols, exceptions, callbacks and buffer leases. Budget roughly a third each to hosting, bidirectional objects and lifecycle/testing. Import small and generated modules early. Whole NumPy/SciPy/pandas workloads confined there are plausible before any array crosses. A t build needs a compatible binary even if its GIL is enabled. Choose a separate ordinary CPython profile for ordinary wheels. Design 532 expects one legacy import can serialize the interpreter. Bella-only threads can continue.

A scalar call attaches, marshals arguments, dispatches, wraps the result and releases holds. Repeated element access pays repeatedly. Share plain numeric storage only under a pin with format, bounds, shape, strides, write permission and release (design 695). Copy otherwise only under explicit value semantics. Keep object arrays inside. Both runtimes and retained graphs stay resident. No crash isolation.

**Shared island correctness limit.** A canonical proxy can return its original on round trip, yet exact type, type(x) is T, isinstance, subclass dispatch, weakref and dictionary-key identity can disagree. Two builtin universes make even a real list awkward. Copy loses mutation/aliasing, proxy fails native list checks. A callback held by a foreign object that is held by its Bella closure roots both heaps indefinitely. Restrict cycles or implement coordinated graph tracing. Dropping handles at shutdown misses synchronous finalization.

Two sys.modules caches split singleton imports, monkey patches and pickle's module/qualname lookup. Translate exception classes, args, custom fields, cause, context, suppression and stack order. A split traceback exceeds a line-text exemption. Two sys.stdout objects can reorder bytes. Choose one signal owner, forward pending interrupts, mediate streams, environment snapshots and writes. Sharing OS state alone cannot synchronize Python-level replacements. These are defects within the dialect (spec 17–29), unless the author explicitly changes scope. A coarse service returning declared values is a more defensible contract.

### I-B. Subinterpreter per cluster — 17–45k, 34–100 pw total

Reuse I-A, add interpreter-local caches, creation/destruction, explicit thread-state routing for foreign callbacks and import checks over the full cluster. No passing objects directly between clusters. Pay state switches, repeated module state and more shutdown ordering. Separate interpreter locks where supported. Native globals and crashes remain process-wide. MarkupSafe declares per-interpreter support (_speedups.c:179–184). Generated code needs inspection per build. NumPy's explicit refusal excludes the proposed scientific cluster from this route. Group by shared types, capsules, callback and object traffic as well as imports.

### I-C. Process per cluster — 10–24k, 20–50 pw for value RPC, 25–60k, 55–130 pw with proxies

Run a pinned worker per compatible wheel set. Add framed messages, handle generations, reverse calls, cancel/drain, error transport, worker failure and shared-memory ownership. Copies cost encoding and bytes moved plus scheduling. Shared mappings require explicit backing allocation, offsets and leases, never raw pointers. Remote release traffic changes finalizer timing. Handle cycles still leak. Process environment diverges, signals and buffered output need forwarding. Debug with correlated request traces. Worker failure containment does not undo external effects. Works earliest for a complete fit/transform or table operation, poorly for MarkupSafe-sized calls. Separate ordinary and t workers can serve incompatible closures without symbol collisions.

### C1. Source compatibility — 2–5k, 4–10 pw for first module, 20–55k, 45–120 pw for a reusable subset

Own Python.h maps accessors to B. Start with MarkupSafe. Add argument formats, borrowed/owned conversion, error state, module state, spec types, buffers and traversal for selected hand code and controlled Cython. Heap operands may need only a pointer and a count operation. Tagged operands need boxes or producer rewrites. Pointer spans can cost a full sequence walk plus persistent storage. UTF-8 construction may require a second pass. Keep one authoritative object and collector. Count-visible optimization, arbitrary pointer arithmetic and raw writes are rejection gates.

NumPy-quality attempt **70–180k, 160–400 pw total**, dominated by static types, slot inheritance, exposed storage, ndarray lifetime and build recipes. NumPy first, then its actual clients. Allow **another 30–100k, 70–230 pw** for generated and scientific clients if that succeeds. Greenlet's frame internals and coverage's tracer need independent work or exclusion (spec 77). Source patches make layout dependencies visible but create a versioned downstream port.

### C2. Load binaries on Bella

- **Full ABI, 150–400k+, 350–900+ pw** for one minor/build family. Supply dynamic loader, exported functions, globals and singleton/type addresses, calling conventions, exact headers in memory, allocator and GC contracts, layouts for list, tuple, Unicode and long digits (H cpython/longintrepr.h:95–100). Already-compiled loads bypass every accessor. Layout-compatible redesign sacrifices current representation, synchronized mirrors revive much of a second object model. Even MarkupSafe reads raw Unicode. Generated clients add private/version dependencies. No reliable universal endpoint.
- **abi3, 45–120k, 100–270 pw** for a tested historical subset. Misc/stable_abi.toml:104–126,157–162 exposes object members while hiding PyTypeObject. H refcount.h:255–276,327–338 shows older limited targets can embed count operations. Export ABI-only symbols as well. A wheel resolving all imports can still corrupt the heap. Start with vetted spec-only modules after checking their target floor and layouts.
- **abi3t, 25–70k, 55–155 pw** for selected opaque modules. H pyabi.h:42–90, refcount.h:98–105 and TOML:49–66 hide PyObject and more. More operations can go through calls. Still need retained addresses, slot/module exports, structs such as Py_buffer, errors and thread semantics. H moduleobject.h:97–105 and internal/pycore_importdl.h:99,127–131 show the additional slots path. Best binary candidate technically, only five tagged offers here. Neither stable subset admits arbitrary full-API NumPy.

### C3. Handles — 10–30k, 22–68 pw plus ports

Use context operations and opaque owned handles. In Bella a handle can encode an Obj word, Dup/Close can count pointers, and fields/globals can expose GC edges. Validate stale handles in debug builds. No borrowed result or layout contract for immediates. Pay context dispatch and explicit handle lifetimes, plus real buffers. Implement type specs, call and error protocols, field traversal and a loader for the chosen ABI. A rewritten accelerator can work first. No automatic route for Python.h, existing Cython, NumPy or its clients. Hybrid escape to PyObject* brings C1 back.

`hpy/hpy/devel/include/hpy.h:29–55,188–194`, `hpy/docs/api.rst:20–30,110–155` and `porting-guide.rst:28–54,115` support the mechanism. The project's feasibility-study 159,271 flags maintenance risk. Treat the design as useful independently of adopting that distribution.

### C4. Producer paths — incremental on C1

|Path|Extra k lines / pw|First viable scope and limiting cost|
|---|---|---|
|Cython|5–18 / 12–40|Regenerate a simple accelerator with limited API and type specs. Audit injected C, utility selection and borrowed returns. More calls replace inlines. Try a Bella mode for strong refs, never assume all lxml or pandas follows.|
|pybind11|8–25 / 18–55|Pin and adapt type creation, ownership holders, casts, GIL management, exception translators and cross-module registry. Try functions before classes, NumPy casters last.|
|PyO3|8–30 / 20–70|Target the selected crate's cfg, link names, FFI structs, handles and panic/error boundary. Test a small wrapper first. Rust ignores Python.h macro rewrites. orjson needs separate surgery.|
|f2py and related glue|4–15 / 10–35|After ndarray API, rebuild generated wrappers, descriptors, strides, in/out copies and callbacks around the Fortran ABI. SciPy also needs the other producers.|
|mypyc or cffi generated modules|5–20 / 12–45 each|Estimate only. Obtain generated output and runtime dependencies first. Prefer compiling original Python or extracting fixed foreign declarations.|

**Precedent.** HPy docs/overview.rst:15–30 and api.rst:125–134 identify CPython layout leakage and PyPy's moving, non-reference-counted collector. cpyext paid for stable shadow records, identity maps, synchronization of raw count changes with tracing, lifetime of borrows and repeated transitions out of optimized code (recollection). Bella avoids relocation and collector translation for ordinary heap pointers under C1. Stable scalar addresses, pointer arrays, native slot layout, callback overhead and C2 mirrors remain. C++ inheritance alone guarantees no C ABI. GraalPy's alternate access paths and PyPy remappings in C demonstrate producer cooperation, not portable binaries. No performance inference from these precedents.

### Avoiding either bridge

Compile MarkupSafe's `src/markupsafe/_native.py:1` when its observable contract suffices (fallback at __init__.py:8–10). An intent mapping wins for a locked, fully tested subset such as a dense numeric operation with known dtype, error and alias behavior and no external ndarray consumers. A fixed ctypes/cffi ABI declaration over an approved C library can lower to a direct call with verified sizes, errno, ownership and callback policy (study 153). A generated cffi module with Python-specific logic still needs that logic. Estimate **0.5–4k / 1–8 pw** per thin binding and **2–15k / 5–35 pw** per narrow mapping. No whole-library estimate follows.


## E. Comparison

|Route and reach|Call and data cost|Observable risk, memory and cycles|Threads|Delivery, licence review and upkeep|Debug and isolation|
|---|---|---|---|---|---|
|Fallback / intent / direct library|Compiled call or native ABI, possibly conversion|One heap. Test fallback differences, aliasing and foreign owner|Audit library and callbacks|Static where available. Review library, recheck mapped API per lock|One stack, native fault fatal|
|I-A whole cluster|Attach + proxy, views or copies|Two heaps, split type/import and effects, cross cycles|One interpreter's GIL risk|Pinned libpython + matching wheels and DSOs. PSF and transitive review each minor|Mixed stacks, same crash|
|I-B vetted clusters|I-A + state switch|Extra module roots, same split|Check every interpreter slot, shared C globals|I-A plus per-cluster certification|Trace interpreter IDs, same crash|
|I-C coarse jobs|Serialization or shared pages + IPC|Process copies, handle cycles, delayed releases|Independent workers|Ship or provision workers and wheels, review each. Version RPC|Distributed traces, process containment|
|C1 selected sources|Accessors, scalar boxes, spans|One collector if edges visible. Counts, id and mutation exposed|Common stop protocol, require thread safety or confinement|Static recipes. Own header, audit package/deps. Diff headers every minor|One stack, instrument borrows, same crash|
|C2 full|Direct loads only after redesign|Layout errors can corrupt memory, mirrors can retain cycles|Exact build's atomic and GIL rules|Wheel DSOs, exported symbols and data, audit each build/minor|Binary mismatches hard to locate, same crash|
|C2 abi3|Mix of calls and old loads|One heap only with compatible prefix or restricted clients|Legacy synchronization required|Dynamic, review wheels and every supported ABI floor|Need actual binary audit, same crash|
|C2 abi3t|Opaque calls, stable boxes|Fewer layout leaks, same semantic and GC work|Must meet concurrency contract|Dynamic, review wheels, extend symbol set across minors|Hook calls, same crash|
|C3 ports|Context calls, tagged handles|One heap, lost closes or unvisited fields|Context and synchronization explicit|Static source possible. Review runtime and ports, track handle API|Handle checks, same crash|
|C4 controlled generators|C1 plus chosen helpers|One heap, hidden generated edges or casts|Regenerate and inspect FT paths|Pin tool, generated code and runtime licences. Recheck each generator and minor|Map generated frames to source, same crash|

**Distribution detail.** One application binary here means linked program modules and runtime. `pipeline/build.py:1001,1237–1250` generates a module table and uses a whole archive. `docs/licences.md:21–22` records system dependencies including dynamically linked glibc. A bundle of wheel shared objects changes that deployment model even if extracted from one file. For I-A/B keep real CPython symbols away from any Bella shim (hidden or renamed symbols or separate processes). For C2 forbid accidentally binding a real libpython.

For C1/C4 produce static objects from pinned setuptools, meson-python, Cython and maturin/Cargo recipes. Record generated headers, target Python configuration, CPU dispatch, C++ ABI, Fortran compiler/runtime and BLAS choice. Run generators on the build host with target sizes and flags supplied separately. Require target libraries and a target execution gate. Rename duplicate short PyInit_* and PyModExport_* names per full module, hide helpers, retain entry objects and delay execution until import. Register both entry kinds, validate Py_mod_abi. Compare `cpython/Python-3.15.2/Modules/xxsubtype.c:25,110–141,306–330` with `xxlimited.c:75–92,569–582,642–684`. For I/C2 match actual architecture, OS runtime, CPython build and dependent DSOs, including loader search paths. Census “linux” is insufficient.

**Licences.** CLAUDE.md:42–46 and docs/licences.md:3–9 govern. Record libpython separately (PSF, feasibility-study 251), copied CPython inline code/headers and any non-approved shipped component. L-01 for stdlib does not settle them. A fresh implementation using the ABI list as an inventory avoids copying header bodies. Check provenance of generated declarations, tables, notices and templates before relying on that distinction. Audit wheel contents, source bundles, Rust crates and compiler runtimes too. NumPy and MarkupSafe top-level LICENSE.txt:1–18 contain BSD terms. That says nothing about a particular BLAS or bundled DSO. Build-only tools have different rules.

## F. Staged recommendation

**First discriminating experiment, after phase 4 core.** Compare `markupsafe/src/markupsafe/_speedups.c:75–200` as C1 against its matched wheel via I-A, pinned CPython and compiled _native.py. C1 needs METH_O, module definition/init and two capability slots, INCREF, Unicode Check/READY/KIND, length, ASCII, three DATA macros and New, plus declarations, kind enums and error-return checks. Exercise unchanged input, embedded zeros, escaping with each width, lone surrogate, subclass and non-string direct call (NULL without error). Verify exact return type, identity and errors.

Strings alone evade the hard question. Add **one** companion round-trip method on each path. Borrow the same dynamic int and float twice from a surviving tuple and list, compare pointers, retain with NewRef, invoke a Bella callback replacing the list item, re-read the tuple, return the retained object, then release. Keep a tuple borrow across calls while holding its owner. Never use a borrow invalidated by mutation. Include a heap sentinel with a weak callback and a child that raises. This needs Tuple/List GET_ITEM, CallOneArg, NewRef/DECREF and pending-error translation. Repeat with a second thread under valid critical sections.

Measure differential traces, retained objects after teardown, box allocations, bytes copied, peak live bytes, cold startup, steady scalar and batched latency, binary/bundle size and engineering time. Separate baseline from adapter time. **Reverse the C1 investment** if valid borrows require a permanent shadow graph, extra holds change acyclic death, or C1 fails the agreed performance budget while I-A passes the *same* admitted traces. If neither passes, keep fallback or reject. If C1 wins only against I-A but loses to the fallback, ship the fallback. No prospective experiment here was run.

|Next gate|Proof of completion|
|---|---|
|1. Ledger|Per lock and target, one chosen strategy per package and shared native graph. Missing artifact, licence decision or forbidden island is reported. Verify the default cannot load CPython. Design 526 says today's policy fields are largely inert.|
|2. Reusable C1|Pass spec-based type, module reload/failure, weakref, resurrection, native↔Bella cycles, buffer pin and subclass cases modeled on xxlimited.c:225–230,469,569–582,601–657. Then a small actual C accelerator such as tornado speedups. No leaks, ABI fallthrough or extra exit callbacks.|
|3. Controlled C4|Regenerate one simple module such as yarl/_quoting_c.pyx in limited mode. Record selected APIs and fail closed on unexplained fields. Require reference traces for the accelerator and callback reentry, then repeat for one actual PyO3 wrapper before promising Rust.|
|4. Scientific need|If approved, keep NumPy + SciPy + pandas in one I-A interpreter. Gate sliced writable arrays, errors, callback cycles and pickle. Verify a SciPy solve and pandas group operation end to end, including import and teardown. Keep object arrays inside. Use I-C only for a separately specified value service.|
|5. Reconsider full source NumPy|Require a target-specific inventory, static dtype and ndarray types, resize/refcheck, ufunc override, object-array ownership, strided writes, capsule consumer and no-GIL stress. Then run one real f2py routine and pandas Cython consumer against those exact tables. Expand only if deployment or crossing measurements justify it. Reopen abi3t on demand for a specific tagged wheel.|

## G. What phase 4 should decide now

Follow Question 100 (docs/DECISIONS.md:2543, design 647). Start async, then prove thread core before committing to a bridge. C1/C4 gain most because native code shares the objects being synchronized. I-A needs thread attachment and lock order even with a GIL. I-C needs least shared machinery.

- Keep addresses stable and header access behind functions. Reserve a native kind with traversal and finalization hooks, alignment checks and side metadata for exposed values. Measure header growth against the unextended runtime. Avoid freezing either CPython prefix.
- Decide bias merge at a stop vs atomic local reads, overflow, owner exit and rehoming, reliable uniqueness under outstanding borrows, and class/version/descriptor snapshots. Resolve synchronous last-drop vs queued finalization under the spec before exposing counts (design 192,713,718). Numeric id and repr differences D-01/02 and immutable identity D-03 do not authorize a changed resize result, inconsistent alias or printed test of pointer equality against id.
- Define attached, detached and parked states, nesting, interpreter token, pending/handled errors, callbacks from new native threads and import lock order. Publish roots and outstanding buffer holds before detaching. Detached code cannot touch Bella objects. During a stop wait for attached participants to park or detach, merge counts, traverse native edges, then resume safely before arbitrary reentry. A long attached C loop without polls can stall the world.
- No waiting for a foreign GIL, RPC reply or callback while holding a Bella lock needed on return. Adopt suspend/recheck semantics for nested critical sections (H critical_section.h:7–26). Require owned reads or protected borrows. Stress concurrent deletion, owner exit, finalizer reentry and shutdown with callbacks outstanding. A free-threaded tag alone proves none of these. See xxlimited.c:660–670 for GIL fallback and Cython ModuleSetupCode.c:2799–2822 for atomic module-state lookup.


## H. Decisions for the author

**Product promise.** Keep one linked application and the existing trace contract by default.  
Options are strict only, a separate explicit island profile, or new registered deviations for specified crossings.

**Compatibility unit.** Admit an audited source and producer configuration per lockfile.  
Options are curated recipes, a published source API floor, or a separately funded wheel ABI with fixed targets.

**Scientific boundary.** Keep ndarray producers and consumers together.  
Options are a whole I-A cluster, an I-C value service, a narrow mapping for closed clients, or a funded C1 port.

**Concurrency.** Choose what happens when an extension relies on global exclusion.  
Options are reject, confine its entire reachable graph, or serialize all participating access including Bella callers.

**Representation and speed.** Set a single-thread regression budget, memory ceiling and acceptable crossing workloads before F.  
Options are exposure-only boxes, a different representation for extension builds, or restricting which values may cross.

**Distribution and licensing.** Decide whether a second runtime and dynamically loaded wheel contents may ship.  
Options are source-only with reviewed inputs, a separately licensed bundle, or externally provisioned workers.

## I. Method and limits

Worktree `39ed05d`. Read-only Git rev-parse, status and diff --stat. Listed `val/ext/src/` before inspecting contents, then root, val, val/ext, version subdirectories, venv/lib, runtime/include/bella, runtime/src, generator and HPy include directories. Used ls, find, head, tail, cat, sed line ranges, rg/grep, cut, sort, uniq-equivalent sort -u, xargs for listing and wc. No repository code, archive code, build, probe, test suite, network or installation. Read val/census86.py, unrelated to wheel counts. No timings, target ABI probe, object-file inspection or actual wheel load. The only external history used from memory is marked (recollection). Estimates and recommendations are judgments, not precedent measurements.

**Counting runs.** All from `val/` with isolated Python. Final replay commands below. During development the scan driver was at the end of stock87.py (default, numpy detail, numpy markupsafe detail, producers wide), then moved to report87.py. Both files are mine. The driver reads only the local counting script as code. Table and index stdout were appended to the report. The initial wheel pass compared whole ABI strings, corrected to split compressed tags. check87.py checks this report and counts NumPy wrapper spellings.

```sh
python3 -I wheels87.py
python3 -I report87.py
python3 -I report87.py numpy markupsafe detail
python3 -I report87.py producers wide
python3 -I report87.py table
python3 -I report87.py index
python3 -I check87.py
```

**Search log, consolidated by scope.** Repeated filters, case variants, filename globs and shortened output are grouped here. The cited line ranges identify the reads. The scripts contain the exact counting expressions. No search-result line counts were used for the API totals.

- CLAUDE, docs/design, DECISIONS, dialect-spec, deviations, licences, feasibility-study, README and pipeline/build.py — headings, Question 100, 2026-12-21, phase 4, thread, handshake, island, cpyext, GraalPy, HPy, ctypes, cffi, static, single binary, link, libraries, pthread, ldflags, PSF, MIT, licence, CPython, deviation, lifetime, count, cycle, collect, identity, weakref, finaliz, buffer, storage, slots and module.
- runtime headers, src and prelude — struct/class, constexpr and inline definitions, Obj, Object, Kind, ClassObject, Ref, Str, Bytes, Tuple, List, Dict, Module, View, Arg, Error, IMMORTAL, incref/decref, release, memoryview, buffer, capsule, getrefcount, object_id, id_bits, id_value, builtin_id, id_impl, b_id, kSmallMin/Max, PyObject pointers, PyThreadState, Py_REFCNT, contextvar, PyErr_Format, PyArg_ParseTuple, Py_BuildValue, PyUnicode_FromFormat, PyLong/Float/Number, invoke, call, dict_get, tuple, bytes_from, list, warn, new_exception, truth, clear and unraisable.
- cpython Include, Misc/stable_abi.toml and Modules/xx* — Py_LIMITED_API, Py_TARGET_ABI3T, abi3t, OPAQUE, PyAPI_FUNC/DATA, PyObject/VarObject/TypeObject, HEAD, PyLong_AsLong, PyWeakref_GetObject, Py_uhash_t, Py_None, METH_, PyUnicode_READY/KIND/1BYTE_KIND, ob_*, long_value, digit, GET_ITEM, Py_TYPE, INCREF/DECREF/REFCNT, tp_*, GC_Track, Vectorcall, Py_BEGIN/END, GIL, Interpreter, critical sections, Py_mod_*, Py_MOD_*, PyABI, PyInit, PyModExport, PyModule*, m_size/traverse/free, PyType_From*, PyType_Ready, slots, static, PyListObject and PyDictObject.
- All package manifests, setup files, Cargo files, Meson recipes, native, pyx and pxd sources — language suffixes, backend, extension, mypyc, Cython, pybind11, cppy, cystck, nanobind, Pythran, f2py, pyf, f90, Rust, maturin, pyo3, cffi, generated banners, Python.h, METH_, PyInit, PyType*, Py_mod*, Py_LIMITED, PyPy, Graal, GIL_DISABLED, abi3 and NumPy include, cimport, import_array, PyArray_, PyUFunc_, _ARRAY_API and __array_struct__/interface. Located pythoncapi* and *pyo3* by filename. Read LICENSE.txt for NumPy and MarkupSafe.
- Specifically numpy core, f2py and code_generators — API tables, PyTypeObject initializers, Ready/From/Spec, tp_, ob_type/refcnt, Py_REFCNT, PySequence_Fast_ITEMS, _PyLong_Bytes, _PyDict_GetItemStringWithError, _Py_HashDouble, _PyObject_VAR_SIZE, vectorcall flags, PyFrame_GetBack, PyLongWriter_Create, PyUnicode_New, PyModule_AddObjectRef/GetState, PyGILState, Py_BEGIN/END, PYPY, GRAAL, LIMITED_API and TARGET_ABI3T. Inspected tools/ci/check_c_api_usage.py:13–22,122–142 as text only.
- Producer special cases — CYTHON_COMPILING_IN, CYTHON_USE_TYPE_SLOTS/SPECS, PYLIST/UNICODE/PYLONG_INTERNALS, AVOID_BORROWED_REFS, __Pyx, PyGILState, tstate, Py_TYPE, Py_REFCNT, ob_item/type/refcnt, PyCapsule, HPY_ABI, HPyField/Global/Dup/Close, moving, shadow, borrow and cpyext. MarkupSafe escape_unicode_kind1/READY, fallback definitions and type flags. Wheel JSON tags abi3, abi3.abi3t, cp31?t, pp3 and graal. Checked generated report headings, rows, ownership, gaps, ABI statements and totals.

**Repeatable stock-take.**

1. Inventory source releases, generated files vs inputs, native languages, recipes, declared ABI floors, target tags and consumers. Keep producer runtime and backports separate. Scan C/C++ headers and bodies, inc/inl, .src/.in variants and Rust. Exclude named test/doc/example directories as spelled in stock87.py, pythoncapi_compat.h and cargo vendor trees unless wide. Test modules beside production sources remain.
2. Strip ordinary comments and quoted literals approximately. Intersect whole tokens with 3.15 header defines, call-shaped identifiers and TOML functions/macros. Exclude TOML data/struct/typedef and common type noise. Classify by list membership first, then _Py, outer headers, ABI-only residue, internal. Count distinct and occurrences. Report internal include lines separately. Neither presence nor absence guarantees exposure to a particular target. Missing legacy names, multiline directives, raw strings, local aliases, Rust lifetimes and token pasting can mislead.
3. Count direct field shapes, static initializers, type factories, ownership, thread and capsule pressure. Arrow patterns include lookalikes such as allocated. Dot tp includes designators. B excludes other borrows such as Dict_Next. The NumPy linter's own exclusion for backports agrees with separating that header. One of four private hits is in a pre-3.13 branch (f2py/src/fortranobject.c:377–389). For hidden thread demand `numpy/numpy/_core/src` alone has 22 NPY_BEGIN_THREADS, 37 thresholded begins, 87 ends, 14 each BEGIN/END_ALLOW_THREADS and 9/11 ALLOW/DISABLE_C_API after comment removal in check87.py's file set. See ndarraytypes.h:1090–1104. Ends include alternate exits.
4. Join by operation to runtime evidence, mark the new facilities, sort by uses and separately identify low-frequency blockers. Whole-source counts include declarations, definitions, inactive branches and unexpanded templates. Zero means no recognized spelling. The conditional counts measure adaptation effort only indirectly. No claim that all uses compile together.
5. Next, outside this read-only exercise, obtain generated translation units and preprocessed target branches per locked producer mode. Count surviving calls, macros expanded to fields, globals, undefined symbols, slot signatures, borrowed escapes across calls, detach points, native cycles, init exports, NumPy table indices and dependent libraries. Reconcile against source counts and failing differential cases before pricing a specific port. The archives cannot establish these target-specific results.

