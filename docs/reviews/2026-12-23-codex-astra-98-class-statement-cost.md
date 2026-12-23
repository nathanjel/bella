# Worker 9 | Class statements

Read CLAUDE.md and val/REPORT-profile.md. No network, so nightly CI status not checked.
Preparing paired instruction counts before compiler or runtime changes.

## Method

The benchmark generator uses the same class statements as the regression test. A call to sys.getrecursionlimit marks each loop boundary. Callgrind dumps just before that function, keeping imports and exit separate. Each process runs all shapes once in the same order, with N iterations of each. The reference is CPython 3.15.2 with PYTHONHASHSEED=0, -P -s. A pass loop controls for loop costs. Targets selected for paired builds are cli_easy_slugs and service_easy_tokens, including argument parsing and the target fixtures, using val/profile/measure.py's environment. Target assertions check status and both output streams.

## CPython before changes

All three Callgrind runs completed. Tables use thousands of instructions per iteration from least squares over 1, 100 and 1000. Function costs overlap. Self is exclusive and all other named functions include callees unless stated. CPython's tail-call dispatch gives meaningless recursive inclusive instruction-handler costs. I use its outer builtin___build_class__ and type_new, and direct edges to named callees. Build splits into Other (including base checks, winner selection, attribute lookup and cleanup), Prep (the method or C-function vectorcall under _PyObject_VectorcallDictTstate), Body (_PyEval_Vector) and Meta (the rest of the two vectorcalls including shared dispatch). There is no separate symbol for the inlined base and winner checks. New, Self and Ready are type_new, its self and type_ready. MRO is mro_internal. Copies includes both type_new calls to copy_lock_held_untracked including the snapshot for set_names. Names and Init are the type_new edges to PyObject_CallFunctionObjArgs and _PyObject_VectorcallDictTstate. Their inlined scaffolding and slot work are in Self. Func is MAKE_FUNCTION self plus direct non-dispatch callees, Dict and Set are PyDict_New and PyDict_SetItem across the whole loop. There is no CPython counterpart to cpython_find. Interning in the interpreter is largely done when loading code, outside these loops.

CPython

| Shape | Build | Other | Prep | Body | Meta | New | Self | Ready | MRO | Copies | Names | Init | Func | Dict | Set |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| empty | 31.60 | 0.73 | 0.06 | 1.12 | 29.69 | 29.28 | 20.76 | 3.77 | 0.37 | 0.60 | 0.00 | 0.08 | 0.36 | 0.04 | 1.15 |
| methods1 | 33.66 | 0.90 | 0.06 | 2.44 | 30.26 | 29.85 | 21.58 | 3.78 | 0.33 | 0.65 | 0.00 | 0.08 | 0.73 | 0.04 | 1.80 |
| methods5 | 35.67 | 0.96 | 0.06 | 4.57 | 30.08 | 29.68 | 20.75 | 3.70 | 0.32 | 0.79 | 0.00 | 0.08 | 2.18 | 0.04 | 2.20 |
| methods20 | 46.88 | 1.31 | 0.06 | 14.12 | 31.38 | 30.98 | 21.51 | 3.70 | 0.33 | 1.54 | 0.00 | 0.08 | 7.58 | 0.04 | 5.53 |
| attrs | 32.54 | 0.80 | 0.06 | 1.46 | 30.21 | 29.81 | 20.88 | 3.70 | 0.33 | 0.77 | 0.00 | 0.08 | 0.36 | 0.04 | 2.08 |
| slots | 33.80 | 0.76 | 0.06 | 1.29 | 31.70 | 31.29 | 21.44 | 4.50 | 0.33 | 0.62 | 0.00 | 0.08 | 0.36 | 0.04 | 1.22 |
| A | 40.91 | 0.82 | 0.06 | 3.18 | 36.84 | 36.43 | 28.14 | 4.26 | 0.41 | 0.55 | 0.00 | 0.08 | 0.36 | 0.04 | 1.13 |
| A, B | 52.54 | 0.86 | 0.06 | 6.74 | 44.88 | 44.47 | 34.04 | 5.80 | 1.53 | 0.55 | 0.00 | 0.08 | 0.36 | 0.04 | 1.40 |
| dict | 41.96 | 0.81 | 0.06 | 3.07 | 38.01 | 37.60 | 28.53 | 4.20 | 0.36 | 0.58 | 0.00 | 0.08 | 0.36 | 0.04 | 1.17 |
| Exception | 46.86 | 0.82 | 0.06 | 3.73 | 42.25 | 41.84 | 33.42 | 3.97 | 0.41 | 0.57 | 0.00 | 0.08 | 0.36 | 0.04 | 1.54 |
| int | 39.40 | 0.82 | 0.06 | 1.12 | 37.40 | 36.99 | 28.12 | 4.49 | 0.36 | 0.56 | 0.00 | 0.08 | 0.36 | 0.04 | 1.51 |
| Hook | 43.26 | 0.82 | 0.06 | 1.12 | 41.25 | 40.85 | 29.05 | 4.22 | 0.36 | 0.55 | 0.00 | 3.74 | 0.36 | 0.04 | 1.14 |
| metaclass=Meta | 44.16 | 1.23 | 1.10 | 1.12 | 40.71 | 30.13 | 20.76 | 4.75 | 1.34 | 0.58 | 0.00 | 0.08 | 0.36 | 0.00 | 1.10 |
| decorated | 40.52 | 0.92 | 0.06 | 8.99 | 30.55 | 30.15 | 20.65 | 4.21 | 0.33 | 0.82 | 0.42 | 0.08 | 1.45 | 0.04 | 2.48 |
| descriptors | 43.23 | 0.76 | 0.06 | 9.79 | 32.61 | 32.21 | 21.51 | 3.74 | 0.33 | 0.66 | 2.42 | 0.08 | 0.36 | 0.04 | 1.68 |
| annotations | 33.55 | 0.76 | 0.06 | 2.53 | 30.20 | 29.80 | 21.57 | 3.73 | 0.33 | 0.65 | 0.00 | 0.08 | 0.72 | 0.04 | 1.75 |
| dataclass | 34.01 | 0.76 | 0.06 | 2.51 | 30.67 | 30.27 | 21.57 | 3.78 | 0.33 | 0.57 | 0.00 | 0.08 | 5.16 | 2.04 | 21.68 |
| Enum | 387.85 | 1.64 | 17.92 | 81.14 | 287.16 | 185.31 | 30.52 | 5.50 | 1.62 | 1.66 | 142.94 | 0.08 | 0.37 | 0.00 | 2.23 |
| NamedTuple | 572.17 | 2.61 | 0.06 | 2.51 | 566.99 | 41.53 | 30.61 | 3.47 | 0.76 | 0.90 | 0.00 | 0.08 | 4.14 | 1.03 | 6.27 |
| Protocol | 112.75 | 1.00 | 0.06 | 2.40 | 109.29 | 68.23 | 35.41 | 6.20 | 1.88 | 0.57 | 0.00 | 22.18 | 1.10 | 0.10 | 2.10 |
| ABC | 64.10 | 1.02 | 0.06 | 3.72 | 59.31 | 40.59 | 30.32 | 5.46 | 1.54 | 0.76 | 0.00 | 0.08 | 1.08 | 0.04 | 2.47 |

## Staging and test control

The first loops.py required argv[1] and stopped at the dataclass with exit 70 (E-01, exec at dataclasses:_FuncBuilder.add_fns_to_class of a text the dry run did not stage). I gave the staging run a default count of one. The measured runs still pass the count on argv. The first CPython table above predates this default. I repeated CPython for paired measurements. The generated differential test passed on the unmodified tree, including 21 benchmark shapes, four combined cases and twelve failures.

## Targets before the change

Millions of instructions, fixed fixtures. Start ends just before the driver's f_main. Build counts outer f_build_class incl. nested work during Start. CPython numbers are from val/REPORT-profile.md, with its warm bytecode cache.

| Driver | CPython whole | Bella Start | Build | Bella whole |
| --- | ---: | ---: | ---: | ---: |
| cli_easy_slugs | 94.47 | 103.244 | 33.153 | 141.217 |
| service_easy_tokens | 107.60 | 148.272 | 48.163 | 183.060 |

Both matched status, stdout and stderr. Fresh wbuild outputs used for both, no cache-key selection.

## Reading the Bella tables

All per-class numbers are thousands of instructions. Paired costs subtract the pass-loop slope. CP and B show the two interval slopes as well as the fit over all three points. They include collections inside the loop, unlike the builder in most rows. Loops share one process in fixed order. They do not model independent cold imports. The 1000-iteration run of methods20 included 56.62k in trial_deletion alone. The empty class had 3.57k and the two-base loop had none. Treat the direct costs as more informative than a whole-loop difference in rows where collections move.

* Build is prelude_build_class::f_build_class. Bases, Winner and Mapping are f_update_bases, f_calculate_metaclass and f_is_mapping. Prep is type_prepare or the prepare override. Body is the generated f_C entry for that loop. Meta subtracts Prep from the two direct call_ex edges combined, so includes dispatch overhead of both. IsType counts all f_is_type calls, including ones inside Bases. Self is the builder's own instructions. Getter dispatch, class-cell validation, packing and cleanup make up additional work. These are inclusive measurements, not additive shares.
* New is type_new_builtin including the inlined type_new. Self includes its scans, validation and inlined work. Make, C3, Order, Fields and Kind are make_class, c3, layout_order, lay_out_fields and dict_kind_of. Names and Init are direct edges from New through call_special and invoke respectively. State, Attr and Write are note_new_state, ClassObject::set_attr and ClassAttrs::set. Version and cache work is inlined into the existing operations. I found no separate cost symbol for it. No change to object.hpp, model, attribute lookup, cache, dictionary or lifetime rules.
* Dict counts all dict_new, Copy the namespace dict_copy directly under New. Set, Store, Func and BindMethod are dict_set, store_name, make_function and bind_builtin plus Method::Method. Intern, Find, Global, Bind and Lookup are intern, cpython_find, load_global, bind, type_lookup_slow. Whole-loop functions include any library work. As in val/profile, only outer inclusive contexts are used. A zero can mean inlining or a value below display precision.
* Hook is dataclasses._process_class or the corresponding metaclass __new__. Trial is trial_deletion. The remaining library columns classify self instructions with val/profile/tables.py's labels across that shape, including exception handling, GC, call machinery, attributes, dictionaries, allocation, reference counts, hash and memory helpers, generated code. Other categories are omitted.

CPython

| Shape | Build | Other | Prep | Body | Meta | New | Self | Ready | MRO | Copies | Names | Init | Func | Dict | Set |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| empty | 31.60 | 0.73 | 0.06 | 1.12 | 29.69 | 29.28 | 20.76 | 3.77 | 0.37 | 0.60 | 0.00 | 0.08 | 0.36 | 0.04 | 1.15 |
| methods1 | 33.65 | 0.90 | 0.06 | 2.44 | 30.25 | 29.85 | 21.58 | 3.78 | 0.33 | 0.65 | 0.00 | 0.08 | 0.73 | 0.04 | 1.79 |
| methods5 | 35.67 | 0.96 | 0.06 | 4.57 | 30.08 | 29.68 | 20.75 | 3.70 | 0.32 | 0.79 | 0.00 | 0.08 | 2.18 | 0.04 | 2.21 |
| methods20 | 46.88 | 1.31 | 0.06 | 14.12 | 31.38 | 30.98 | 21.51 | 3.70 | 0.33 | 1.54 | 0.00 | 0.08 | 7.58 | 0.04 | 5.53 |
| attrs | 32.55 | 0.81 | 0.06 | 1.46 | 30.22 | 29.81 | 20.88 | 3.70 | 0.33 | 0.77 | 0.00 | 0.08 | 0.36 | 0.04 | 2.08 |
| slots | 33.80 | 0.76 | 0.06 | 1.29 | 31.69 | 31.29 | 21.44 | 4.50 | 0.33 | 0.62 | 0.00 | 0.08 | 0.36 | 0.04 | 1.22 |
| A | 40.91 | 0.82 | 0.06 | 3.18 | 36.84 | 36.43 | 28.14 | 4.26 | 0.41 | 0.55 | 0.00 | 0.08 | 0.36 | 0.04 | 1.14 |
| A, B | 52.54 | 0.86 | 0.06 | 6.74 | 44.88 | 44.47 | 34.04 | 5.80 | 1.53 | 0.55 | 0.00 | 0.08 | 0.36 | 0.04 | 1.40 |
| dict | 41.97 | 0.81 | 0.06 | 3.07 | 38.02 | 37.61 | 28.53 | 4.20 | 0.36 | 0.58 | 0.00 | 0.08 | 0.36 | 0.04 | 1.17 |
| Exception | 46.86 | 0.82 | 0.06 | 3.73 | 42.24 | 41.83 | 33.42 | 3.97 | 0.41 | 0.57 | 0.00 | 0.08 | 0.36 | 0.04 | 1.54 |
| int | 39.41 | 0.82 | 0.06 | 1.12 | 37.41 | 37.00 | 28.12 | 4.49 | 0.36 | 0.56 | 0.00 | 0.08 | 0.36 | 0.04 | 1.52 |
| Hook | 43.26 | 0.82 | 0.06 | 1.12 | 41.26 | 40.85 | 29.05 | 4.22 | 0.36 | 0.55 | 0.00 | 3.75 | 0.36 | 0.04 | 1.15 |
| metaclass=Meta | 44.18 | 1.23 | 1.10 | 1.12 | 40.73 | 30.14 | 20.76 | 4.75 | 1.34 | 0.58 | 0.00 | 0.08 | 0.36 | 0.00 | 1.11 |
| decorated | 40.53 | 0.92 | 0.06 | 8.99 | 30.56 | 30.16 | 20.65 | 4.21 | 0.33 | 0.82 | 0.42 | 0.08 | 1.45 | 0.04 | 2.49 |
| descriptors | 43.25 | 0.76 | 0.06 | 9.80 | 32.62 | 32.22 | 21.51 | 3.74 | 0.33 | 0.66 | 2.42 | 0.08 | 0.36 | 0.04 | 1.69 |
| annotations | 33.55 | 0.76 | 0.06 | 2.52 | 30.20 | 29.80 | 21.57 | 3.73 | 0.33 | 0.65 | 0.00 | 0.08 | 0.72 | 0.04 | 1.76 |
| dataclass | 33.96 | 0.76 | 0.06 | 2.51 | 30.63 | 30.22 | 21.57 | 3.78 | 0.33 | 0.57 | 0.00 | 0.08 | 5.16 | 2.04 | 21.67 |
| Enum | 387.93 | 1.63 | 17.96 | 81.15 | 287.19 | 185.32 | 30.52 | 5.50 | 1.62 | 1.65 | 142.94 | 0.08 | 0.37 | 0.00 | 2.23 |
| NamedTuple | 572.27 | 2.61 | 0.06 | 2.51 | 567.09 | 41.53 | 30.61 | 3.47 | 0.76 | 0.90 | 0.00 | 0.08 | 4.13 | 1.03 | 6.27 |
| Protocol | 112.55 | 1.00 | 0.06 | 2.40 | 109.08 | 68.13 | 35.41 | 6.09 | 1.77 | 0.57 | 0.00 | 22.18 | 1.10 | 0.10 | 2.10 |
| ABC | 64.10 | 1.02 | 0.06 | 3.72 | 59.30 | 40.59 | 30.32 | 5.46 | 1.54 | 0.76 | 0.00 | 0.08 | 1.08 | 0.04 | 2.48 |

Paired costs

| Shape | CPython | CP1–100 | CP100–1000 | Bella | B1–100 | B100–1000 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| empty | 34.97 | 41.82 | 34.54 | 40.81 | 33.40 | 41.28 |
| methods1 | 39.74 | 34.94 | 40.05 | 76.14 | 97.60 | 74.78 |
| methods5 | 49.75 | 37.06 | 50.55 | 92.66 | 51.21 | 95.30 |
| methods20 | 69.89 | 65.75 | 70.15 | 234.15 | 281.64 | 231.13 |
| attrs | 38.80 | 54.36 | 37.81 | 63.50 | 41.93 | 64.87 |
| slots | 38.86 | 34.84 | 39.11 | 76.17 | 39.70 | 78.49 |
| A | 44.46 | 40.26 | 44.73 | 65.07 | 39.14 | 66.72 |
| A, B | 53.94 | 48.60 | 54.28 | 46.18 | 46.28 | 46.17 |
| dict | 43.37 | 61.73 | 42.20 | 78.05 | 43.39 | 80.26 |
| Exception | 50.98 | 45.49 | 51.33 | 75.41 | 46.41 | 77.25 |
| int | 43.66 | 40.83 | 43.84 | 73.15 | 43.57 | 75.04 |
| Hook | 44.52 | 41.78 | 44.69 | 41.74 | 42.15 | 41.71 |
| metaclass=Meta | 45.49 | 39.69 | 45.86 | 96.64 | 55.84 | 99.24 |
| decorated | 51.23 | 64.84 | 50.36 | 181.99 | 362.71 | 170.50 |
| descriptors | 44.33 | 37.82 | 44.75 | 68.29 | 43.89 | 69.84 |
| annotations | 39.53 | 34.59 | 39.84 | 71.15 | 39.69 | 73.15 |
| dataclass | 1129.31 | 1118.59 | 1129.99 | 782.12 | 816.00 | 779.97 |
| Enum | 389.20 | 436.20 | 386.21 | 1401.66 | 1294.17 | 1408.50 |
| NamedTuple | 573.53 | 585.02 | 572.80 | 1453.07 | 1600.71 | 1443.68 |
| Protocol | 113.79 | 107.52 | 114.19 | 273.45 | 175.06 | 279.71 |
| ABC | 65.34 | 77.36 | 64.58 | 138.06 | 92.29 | 140.97 |

Bella class builder

| Shape | Build | Bases | Winner | Mapping | Prep | Body | Meta | IsType | Self |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| empty | 31.15 | 1.08 | 0.86 | 0.92 | 0.06 | 1.82 | 18.12 | 2.20 | 1.02 |
| methods1 | 38.12 | 1.08 | 0.86 | 0.92 | 0.08 | 4.30 | 22.06 | 2.20 | 1.02 |
| methods5 | 49.05 | 1.08 | 0.86 | 0.92 | 0.08 | 8.70 | 28.48 | 2.20 | 1.02 |
| methods20 | 93.21 | 1.08 | 0.86 | 0.92 | 0.07 | 27.92 | 52.84 | 2.20 | 1.02 |
| attrs | 39.92 | 1.08 | 0.86 | 0.92 | 0.07 | 3.94 | 24.64 | 2.20 | 1.02 |
| slots | 37.64 | 1.08 | 0.87 | 0.92 | 0.07 | 2.18 | 24.19 | 2.20 | 1.02 |
| A | 37.02 | 3.68 | 3.40 | 0.92 | 0.07 | 1.82 | 18.24 | 4.41 | 1.08 |
| A, B | 43.93 | 6.18 | 5.87 | 0.92 | 0.07 | 1.82 | 20.07 | 6.61 | 1.08 |
| dict | 41.08 | 3.63 | 3.37 | 0.92 | 0.07 | 1.81 | 22.40 | 4.39 | 1.08 |
| Exception | 44.07 | 3.63 | 3.36 | 0.92 | 0.07 | 1.82 | 25.40 | 4.38 | 1.08 |
| int | 41.28 | 3.63 | 3.36 | 0.92 | 0.07 | 1.82 | 22.60 | 4.38 | 1.08 |
| Hook | 39.57 | 3.67 | 3.39 | 0.92 | 0.07 | 1.82 | 20.82 | 4.41 | 1.08 |
| metaclass=Meta | 94.49 | 1.08 | 0.89 | 0.92 | 1.33 | 1.82 | 74.22 | 4.63 | 1.08 |
| decorated | 127.13 | 1.08 | 0.86 | 0.92 | 0.07 | 85.82 | 29.52 | 2.20 | 1.02 |
| descriptors | 66.20 | 1.08 | 0.86 | 0.92 | 0.07 | 6.55 | 48.34 | 2.20 | 1.02 |
| annotations | 37.81 | 1.08 | 0.86 | 0.92 | 0.08 | 4.37 | 22.09 | 2.20 | 1.02 |
| dataclass | 37.59 | 1.08 | 0.86 | 0.92 | 0.07 | 4.31 | 21.97 | 2.20 | 1.02 |
| Enum | 1399.46 | 3.79 | 3.52 | 0.87 | 52.71 | 262.18 | 1061.62 | 4.65 | 1.08 |
| NamedTuple | 1450.86 | 12.05 | 3.56 | 0.92 | 0.07 | 4.31 | 1420.76 | 4.56 | 1.09 |
| Protocol | 271.22 | 3.90 | 3.51 | 0.92 | 0.07 | 4.17 | 248.95 | 4.85 | 1.08 |
| ABC | 90.21 | 3.79 | 3.51 | 0.92 | 0.07 | 8.83 | 63.49 | 4.64 | 1.08 |

Bella type creation

| Shape | New | Self | Make | C3 | Order | Fields | Kind | Names | Init | State | Attr | Write |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| empty | 16.20 | 1.57 | 3.77 | 1.05 | 1.08 | 0.55 | 1.66 | 1.58 | 0.12 | 0.19 | 0.21 | 1.55 |
| methods1 | 20.14 | 1.75 | 4.13 | 1.06 | 1.09 | 0.55 | 1.66 | 1.85 | 0.12 | 0.19 | 0.20 | 1.75 |
| methods5 | 26.57 | 2.34 | 5.57 | 1.05 | 1.08 | 0.55 | 1.66 | 2.90 | 0.12 | 0.19 | 0.20 | 2.55 |
| methods20 | 50.92 | 4.61 | 11.54 | 1.05 | 1.08 | 0.55 | 1.66 | 6.84 | 0.12 | 0.23 | 0.21 | 5.75 |
| attrs | 22.72 | 2.28 | 5.53 | 1.05 | 1.08 | 0.55 | 1.66 | 2.94 | 0.12 | 0.23 | 0.21 | 2.56 |
| slots | 22.27 | 2.35 | 7.24 | 1.06 | 1.09 | 2.49 | 0.00 | 1.85 | 0.12 | 0.19 | 0.80 | 2.27 |
| A | 16.30 | 1.55 | 4.11 | 1.26 | 1.29 | 0.65 | 2.11 | 1.06 | 0.12 | 0.21 | 0.20 | 1.11 |
| A, B | 18.14 | 1.67 | 4.66 | 1.65 | 1.69 | 0.75 | 2.56 | 1.06 | 0.12 | 0.24 | 0.20 | 1.08 |
| dict | 20.47 | 1.67 | 4.08 | 1.25 | 1.28 | 0.65 | 3.51 | 1.58 | 0.12 | 0.18 | 0.20 | 1.54 |
| Exception | 23.46 | 1.75 | 5.61 | 1.35 | 1.38 | 2.13 | 3.06 | 1.32 | 0.12 | 0.19 | 0.33 | 1.39 |
| int | 20.67 | 1.63 | 4.11 | 1.24 | 1.27 | 0.62 | 3.46 | 1.32 | 0.12 | 0.19 | 0.33 | 1.41 |
| Hook | 18.89 | 1.53 | 4.09 | 1.24 | 1.27 | 0.65 | 2.10 | 1.06 | 1.12 | 0.24 | 0.20 | 1.09 |
| metaclass=Meta | 22.16 | 1.59 | 3.75 | 3.16 | 1.08 | 0.55 | 1.66 | 1.58 | 0.12 | 0.18 | 0.19 | 1.55 |
| decorated | 27.60 | 2.09 | 4.84 | 1.05 | 1.08 | 0.55 | 1.66 | 6.32 | 0.12 | 0.18 | 0.37 | 2.22 |
| descriptors | 46.43 | 1.91 | 4.53 | 1.04 | 1.07 | 0.55 | 1.66 | 29.49 | 0.12 | 0.18 | 0.23 | 1.92 |
| annotations | 20.17 | 1.75 | 4.11 | 1.05 | 1.08 | 0.55 | 1.66 | 1.85 | 0.12 | 0.19 | 0.20 | 1.71 |
| dataclass | 20.06 | 1.75 | 4.02 | 1.04 | 1.07 | 0.55 | 1.66 | 1.96 | 0.12 | 0.19 | 6.05 | 4.03 |
| Enum | 717.99 | 4.81 | 12.76 | 3.71 | 1.25 | 0.65 | 2.13 | 668.98 | 0.12 | 0.42 | 3.14 | 6.70 |
| NamedTuple | 61.25 | 3.45 | 9.04 | 1.23 | 1.26 | 0.66 | 0.00 | 3.94 | 28.89 | 0.19 | 1.06 | 4.83 |
| Protocol | 110.30 | 1.89 | 4.47 | 4.02 | 1.36 | 0.77 | 3.74 | 1.85 | 60.14 | 0.30 | 5.87 | 3.87 |
| ABC | 32.54 | 2.11 | 4.76 | 3.71 | 1.25 | 0.66 | 2.11 | 2.11 | 0.12 | 0.21 | 1.31 | 2.33 |

Bella operations

| Shape | Dict | Copy | Set | Store | Func | BindMethod | Intern | Find | Global | Bind | Lookup |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| empty | 0.25 | 0.36 | 1.16 | 1.20 | 0.67 | 0.37 | 2.70 | 2.05 | 0.91 | 1.02 | 0.00 |
| methods1 | 0.37 | 0.43 | 4.00 | 2.63 | 1.39 | 0.42 | 3.13 | 2.05 | 0.91 | 1.02 | -0.00 |
| methods5 | 0.38 | 0.53 | 5.66 | 3.57 | 4.42 | 0.37 | 4.99 | 2.05 | 0.91 | 1.02 | 0.00 |
| methods20 | 0.32 | 0.98 | 15.11 | 10.12 | 15.30 | 0.36 | 12.74 | 2.05 | 0.91 | 1.02 | 0.00 |
| attrs | 0.24 | 0.46 | 3.17 | 3.27 | 0.66 | 0.36 | 4.73 | 2.05 | 0.91 | 1.02 | 0.00 |
| slots | 0.24 | 0.37 | 1.47 | 1.52 | 0.66 | 0.37 | 3.29 | 0.75 | 0.91 | 1.02 | 0.00 |
| A | 0.24 | 0.36 | 1.16 | 1.21 | 0.66 | 0.38 | 2.32 | 2.05 | 1.41 | 1.79 | 0.00 |
| A, B | 0.24 | 0.35 | 1.15 | 1.20 | 0.66 | 0.38 | 2.32 | 2.05 | 1.91 | 2.54 | 0.00 |
| dict | 0.24 | 0.35 | 1.15 | 1.20 | 0.66 | 0.36 | 2.69 | 4.93 | 1.44 | 1.78 | 0.00 |
| Exception | 0.24 | 0.35 | 1.16 | 1.20 | 0.66 | 0.38 | 2.51 | 3.66 | 1.44 | 1.78 | 0.00 |
| int | 0.24 | 0.35 | 1.16 | 1.20 | 0.66 | 0.39 | 2.51 | 5.59 | 1.44 | 1.78 | 0.00 |
| Hook | 0.24 | 0.35 | 1.16 | 1.20 | 0.66 | 0.23 | 2.32 | 2.05 | 1.54 | 2.42 | 0.00 |
| metaclass=Meta | 0.30 | 0.35 | 1.53 | 1.20 | 0.66 | 0.44 | 3.21 | 2.05 | 1.55 | 4.25 | -0.00 |
| decorated | 0.39 | 0.48 | 4.66 | 2.95 | 2.82 | 0.38 | 7.26 | 2.05 | 6.96 | 7.23 | -0.00 |
| descriptors | 0.24 | 0.41 | 2.44 | 2.51 | 0.66 | 0.38 | 3.33 | 2.05 | 1.27 | 2.12 | 0.00 |
| annotations | 0.38 | 0.43 | 3.92 | 2.59 | 1.47 | 0.38 | 3.18 | 2.05 | 0.91 | 1.02 | 0.00 |
| dataclass | 1.18 | 0.42 | 7.67 | 2.93 | 11.63 | 0.90 | 20.35 | 16.14 | 11.75 | 18.50 | 1.64 |
| Enum | 1.27 | 0.97 | 27.89 | 224.17 | 4.29 | 12.66 | 53.03 | 43.62 | 25.46 | 8.75 | 18.31 |
| NamedTuple | 0.93 | 0.65 | 4.86 | 2.54 | 9.72 | 1.11 | 29.91 | 25.03 | 18.19 | 18.34 | 1.68 |
| Protocol | 1.26 | 0.42 | 3.88 | 2.54 | 2.07 | 1.34 | 9.34 | 27.09 | 3.86 | 5.99 | 1.07 |
| ABC | 0.67 | 0.45 | 5.01 | 2.71 | 2.08 | 0.74 | 4.97 | 7.15 | 1.83 | 2.36 | 0.00 |

Library paths

| Shape | Hook | Trial | EH | GC | Calls | Attr | Dict | Alloc | Refs | Hash | Code |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| dataclass | 730.10 | 48.88 | 157.32 | 69.37 | 47.56 | 43.36 | 30.26 | 32.22 | 50.01 | 38.95 | 44.76 |
| Enum | 1058.15 | 46.33 | 347.11 | 64.20 | 111.35 | 99.24 | 88.04 | 46.32 | 84.05 | 70.50 | 52.65 |
| NamedTuple | 1417.56 | 63.83 | 699.90 | 85.78 | 69.60 | 36.05 | 49.51 | 40.36 | 61.06 | 60.53 | 36.76 |
| Protocol | 160.64 | 23.40 | 1.12 | 33.36 | 19.18 | 24.96 | 15.20 | 15.78 | 17.01 | 25.72 | 10.46 |
| ABC | 60.09 | 16.94 | 0.56 | 25.09 | 7.59 | 7.27 | 11.37 | 10.46 | 7.90 | 10.94 | 1.50 |

## Selection before editing

An empty class spends 31.15k in the builder, 16.20k in type_new_builtin and 1.82k in the body. With one ordinary base the builder takes 37.02k. Bases plus Winner grow from 1.94k to 7.08k to 12.05k for zero, one and two bases. In contrast, the default prepare itself takes under 0.1k and the namespace copy about 0.36k. The original unconditional result type test costs about 2.2k. Target Start has 239 type_prepare calls for slugs and 314 for tokens, including inherited preparation through other metaclasses. This points to skipping generic resolution and argument expansion only when the winner and preparation are known.

With library classes, exception handling is the largest classified self cost for dataclasses, Enum and NamedTuple. Enum alone spends 669k in the type_new_builtin edge for __set_name__ (including member creation). Protocol spends 60k under the init hook and 27k in cpython_find. For ABC, GC is a larger self cost than the individual dictionary, call or lookup categories. None of those hooks can be assumed empty. Names table unchanged.

## Implementation

Changed only runtime/prelude/build_class.py in shipping code. The guard checks the exact tuple of bases by type identity when no keywords were supplied. No instance checks, subclass checks, equality, descriptor access or other user hooks run in the predicate. If any base is not an exact instance of type or there are keywords, the original preparation and invocation path runs. Otherwise update_bases must preserve the tuple, the metaclass winner is type and the immutable type.__prepare__ produces a fresh dict (runtime/src/types.cpp type_prepare). runtime/src/core.cpp take_start_builtins gives runtime namespaces their original builtins. The body runs once on a fresh dictionary and type is called with the same three positional arguments. Errors, MRO calculation, all descriptor and subclass hooks still run in the usual code. Only test whether the result is a class if there is a class cell to verify. This is the single guarded optimization measured below. No decisions on new semantics.

Reference points read in val/cpython-src/tree/Python-3.15.2/Python/bltinmodule.c, update_bases and builtin___build_class__, and the runtime implementation of type_new. The L2 evaluator matched all 198 reference output lines. Ruff and mypy passed on the pipeline test and profiling tools. Running mypy separately over the prelude needs --explicit-package-bases (its directory contains builtins.py). That mode reports the same four errors on the original and current code, the injected _has_slot and _repr_text before their fallback definitions and two calls of objects typed object, meth and prepare.

## Paired targets after the change

Millions of instructions. As before, both targets matched status, stdout and stderr. The measured totals are for this worktree's binaries and environment. These are instruction changes, no wall time claim.

| Driver | Start before | Start after | Saved | Builder before | Builder after | Saved | Whole before | Whole after | Saved |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| cli_easy_slugs | 103.244 | 100.885 | 2.28% | 33.153 | 30.766 | 7.20% | 141.217 | 138.705 | 1.78% |
| service_easy_tokens | 148.272 | 145.423 | 1.92% | 48.163 | 45.335 | 5.87% | 183.060 | 180.305 | 1.51% |

Start calls of _update_bases went from 246 to 50 for slugs and 321 to 83 for tokens, so 196 and 238 class statements took the shortcut, including nested statements. The identity guard helper took 0.165M and 0.180M. The count of outer type_new_builtin calls stayed 269 and 347 respectively. Their costs went from 14.630M to 14.634M and 22.401M to 22.410M. Savings are in the surrounding builder.
Paired costs after the change

| Shape | CPython | Before | After | Saved | BuildBefore | BuildAfter | NewAfter |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| empty | 34.97 | 40.81 | 30.50 | 10.31 | 31.15 | 20.87 | 16.26 |
| methods1 | 39.74 | 76.14 | 65.92 | 10.23 | 38.12 | 27.75 | 20.21 |
| methods5 | 49.75 | 92.66 | 82.54 | 10.12 | 49.05 | 38.74 | 26.66 |
| methods20 | 69.89 | 234.15 | 224.10 | 10.05 | 93.21 | 83.12 | 51.28 |
| attrs | 38.80 | 63.50 | 56.23 | 7.27 | 39.92 | 29.71 | 22.83 |
| slots | 38.86 | 76.17 | 61.68 | 14.49 | 37.64 | 27.29 | 22.27 |
| A | 44.46 | 65.07 | 24.91 | 40.16 | 37.02 | 22.76 | 16.30 |
| A, B | 53.94 | 46.18 | 54.81 | -8.64 | 43.93 | 25.43 | 18.24 |
| dict | 43.37 | 78.05 | 63.16 | 14.89 | 41.08 | 26.90 | 20.50 |
| Exception | 50.98 | 75.41 | 61.51 | 13.89 | 44.07 | 29.90 | 23.48 |
| int | 43.66 | 73.15 | 29.26 | 43.89 | 41.28 | 27.10 | 20.66 |
| Hook | 44.52 | 41.74 | 56.72 | -14.98 | 39.57 | 54.57 | 48.15 |
| metaclass=Meta | 45.49 | 96.64 | 98.72 | -2.08 | 94.49 | 96.59 | 22.14 |
| decorated | 51.23 | 181.99 | 148.55 | 33.44 | 127.13 | 116.86 | 27.59 |
| descriptors | 44.33 | 68.29 | 78.65 | -10.36 | 66.20 | 76.58 | 67.04 |
| annotations | 39.53 | 71.15 | 61.72 | 9.43 | 37.81 | 27.49 | 20.23 |
| dataclass | 1129.31 | 782.12 | 769.34 | 12.79 | 37.59 | 27.15 | 19.98 |
| Enum | 389.20 | 1401.66 | 1404.90 | -3.24 | 1399.46 | 1402.72 | 753.77 |
| NamedTuple | 573.53 | 1453.07 | 1452.17 | 0.90 | 1450.86 | 1449.98 | 61.49 |
| Protocol | 113.79 | 273.45 | 271.62 | 1.84 | 271.22 | 269.41 | 94.61 |
| ABC | 65.34 | 138.06 | 137.20 | 0.86 | 90.21 | 89.37 | 32.59 |

Contribution of automatic collections

| Shape | GCBefore | GCAfter | RestBefore | RestAfter | RestSaved |
| --- | ---: | ---: | ---: | ---: | ---: |
| empty | 7.57 | 7.51 | 33.24 | 22.99 | 10.25 |
| methods1 | 35.92 | 36.08 | 40.22 | 29.84 | 10.39 |
| methods5 | 41.50 | 41.71 | 51.16 | 40.83 | 10.33 |
| methods20 | 138.83 | 138.89 | 95.31 | 85.20 | 10.11 |
| attrs | 21.50 | 24.46 | 42.00 | 31.77 | 10.22 |
| slots | 36.43 | 32.31 | 39.74 | 29.38 | 10.36 |
| A | 25.89 | 0.00 | 39.19 | 24.91 | 14.28 |
| A, B | 0.00 | 27.15 | 46.18 | 27.66 | 18.51 |
| dict | 34.79 | 34.09 | 43.26 | 29.06 | 14.19 |
| Exception | 29.15 | 29.45 | 46.26 | 32.06 | 14.19 |
| int | 29.69 | 0.00 | 43.46 | 29.26 | 14.20 |
| Hook | 0.00 | 29.36 | 41.74 | 27.36 | 14.38 |
| metaclass=Meta | 40.77 | 45.58 | 55.87 | 53.14 | 2.73 |
| decorated | 52.76 | 29.60 | 129.24 | 118.96 | 10.28 |
| descriptors | 24.27 | 44.89 | 44.02 | 33.75 | 10.27 |
| annotations | 31.25 | 32.16 | 39.90 | 29.56 | 10.34 |
| dataclass | 118.95 | 117.73 | 663.18 | 651.61 | 11.57 |
| Enum | 108.67 | 109.52 | 1292.98 | 1295.38 | -2.40 |
| NamedTuple | 151.45 | 150.64 | 1301.62 | 1301.53 | 0.09 |
| Protocol | 57.03 | 56.62 | 216.43 | 215.00 | 1.42 |
| ABC | 45.63 | 45.64 | 92.43 | 91.56 | 0.87 |

Rest subtracts the inclusive run_collection slope from the paired loop cost. Empty class setup saves 10.25k, one ordinary base 14.28k and two 18.51k outside collections. Methods save roughly the same fixed amount regardless of count. Automatic collections moved across loop boundaries, including into the two-base loop and the Hook loop. Raw totals rose there, for descriptors, for the custom metaclass and for Enum. The Enum general path cost 2.40k more even outside collections (0.19%). NamedTuple was close to flat. No change to GC policy. D-04 already covers collection timing and counts. A program observing automatic collection timing can see a different schedule. The benchmark includes it.

## Reproduction

Run at repository root with val/tmp present. Use the same programs in the unmodified and modified worktrees for MODE=before and MODE=after respectively. Here I changed the prelude only between those two sets of runs. No git operation is required. The benchmark always runs under PYTHONHASHSEED=0. The slugs and tokens programs use targets.run_targets.env_for(0) and load_targets() with the fixture arguments. After measurement the binaries and emitted C++ were moved to val/tmp.

```sh
export TMPDIR="$PWD/val/tmp" PYTHONHASHSEED=0
.venv/bin/python val/classes/generate.py
taskset -c 0,1 .venv/bin/python val/classes/profile_loops.py cpy
BELLA_ORACLE=off bash val/classes/run val/wbuild.py "$MODE" val/classes/loops.py
bash val/classes/targets "$MODE"
taskset -c 0,1 .venv/bin/python val/classes/profile_loops.py "$MODE"
taskset -c 0,1 .venv/bin/python val/classes/profile_targets.py "$MODE"
.venv/bin/python val/classes/tables.py "$MODE"
```

All build commands use the wrapper's shared machine lock and spawn, with a pytest plugin or sitecustomize for subprocesses. No builds in parallel. Each Callgrind command uses --tool=callgrind --vgdb=no --callgrind-out-file and --log-file under val/tmp. The loop marker is --dump-before=sys_getrecursionlimit or --dump-before=bella::*sys_getrecursionlimit*. Targets use --dump-before=bella::m_main::f_main(*.

## 1. Files changed or added

- runtime/prelude/build_class.py implements the guarded ordinary class path and checks for a cell before checking the result type.
- pipeline/tests/test_class_statement.py generates the shape and error sweep and compares status and both output streams with CPython.
- pipeline/tests/class_statement/setup.txt defines the bases, descriptors and metaclass shared with the benchmark.
- pipeline/tests/class_statement/hooks.txt defines the additional test hooks, bad cases and hook replacement.
- val/REPORT.md records the profiles, implementation and checks.
- val/classes/generate.py generates measured loops from the kept test's shapes.
- val/classes/loops.py is the generated untyped benchmark.
- val/classes/profile_loops.py collects three Callgrind profiles with per-loop boundaries.
- val/classes/profile_targets.py profiles the two fixed target invocations and checks their results.
- val/classes/tables.py converts dumps to per-class slopes, call costs and tables.
- val/classes/run launches wbuild through spawn on two cores.
- val/classes/targets sets target build environment and selects the two drivers.
- val/classes/test launches wtest with the spawn plugin.
- val/classes/spawnplugin.py selects spawn in pytest processes.
- val/classes/cases launches wcase with spawn in child processes.
- val/classes/spawn/sitecustomize.py selects spawn for the wcase build subprocesses.

val/tmp is scratch only. It holds the profiles, temporary logs, binaries, emitted C++, generated probe, reference output, original prelude copy for mypy, diagnostic dump reader and the first collection wrapper. Normal build and tool caches are generated outputs. No target source, spec, expectation, baseline or git state edited.

## 2. Checks and outcomes

Commands use the environment above. Each profile_loops invocation expands to the three Callgrind runs at 1, 100 and 1000. Each targets invocation builds the two listed drivers with val/wbuild.py and the corresponding mode. I inspected the dumps with val.profile.analyse.Profile (including inline Python queries and val/tmp/inspect_dump.py), nm, grep and the generated tables.

- .venv/bin/python -V returned Python 3.15.2.
- .venv/bin/python val/classes/generate.py produced loops.py twice, before and after the staging default.
- .venv/bin/python -P -s val/classes/loops.py 1 passed.
- taskset -c 0,1 .venv/bin/python val/classes/profile_loops.py cpy passed twice, 23 boundaries in each run, including the rerun after defaulting the staging count.
- BELLA_ORACLE=off bash val/classes/run val/wbuild.py before val/classes/loops.py built before both times.
- bash val/classes/collect before ran the first profile_loops.py before. It stopped at exit 70, independently reproduced with val/classes/loops-before 1. The second run after the staging default completed all three profiles, 23 boundaries each. A subsequent shell tail -20 of two log paths failed on its option syntax. Rechecked with tail -n 25 and the validated profile dumps.
- bash val/classes/targets before built before.
- taskset -c 0,1 .venv/bin/python val/classes/profile_targets.py before passed both fixture checks.
- .venv/bin/python val/classes/tables.py and taskset -c 0,1 .venv/bin/python val/classes/tables.py before produced the initial CPython and paired baseline tables. All dump totals matched the log totals.
- .venv/bin/python -c 'from pipeline.tests.test_class_statement import program; print(program(), end="")' > val/tmp/sweep.py generated the test program. The first probe used print(program()).
- .venv/bin/python -P -s val/tmp/sweep.py > val/tmp/expected passed, 198 lines.
- bash val/classes/test pipeline/tests/test_class_statement.py passed on the unmodified runtime.
- BELLA_ORACLE=off bash val/classes/run val/wbuild.py after val/classes/loops.py built after.
- bash val/classes/targets after built after.
- taskset -c 0,1 .venv/bin/python val/classes/profile_targets.py after passed both fixture checks.
- taskset -c 0,1 .venv/bin/python val/classes/profile_loops.py after passed all three runs, 23 boundaries each.
- .venv/bin/python val/classes/tables.py after passed the totals checks and produced the comparison, repeated with run_collection included.
- .venv/bin/python pipeline/l2/run.py val/tmp/sweep.py > val/tmp/eval2.out exited 0. diff -u val/tmp/expected val/tmp/eval2.out had no output.
- bash val/classes/test pipeline/tests/test_{class_statement,compiled_metaclasses,l1_classes,class_holds_sweep}.py passed all 12 tests through val/wtest.py.
- bash val/classes/cases C-3-07_ passed 1/1 via val/wcase.py.
- bash val/classes/cases C-3-13_ passed 1/1.
- bash val/classes/cases C-3-27_ passed 1/1.
- bash val/classes/cases C-3-33_ passed 1/1.
- bash val/classes/cases C-3-55_ passed 1/1.
- bash val/classes/cases C-3-65_ passed 1/1.
- bash val/classes/cases C-3-68_ passed 1/1.
- bash val/classes/cases C-3-82_ passed 1/1.
- bash val/classes/cases C-3-99_ passed 1/1.
- .venv/bin/ruff check pipeline/tests/test_class_statement.py runtime/prelude/build_class.py val/classes/ passed. Earlier individual runs passed for test and prelude. The first tool run flagged generated repeated classes, loop indices, import placement and one-line bodies. The generator marks those four benchmark-only patterns.
- .venv/bin/python -m mypy pipeline/tests/test_class_statement.py val/classes/{generate,profile_loops,profile_targets,spawnplugin,tables,spawn/sitecustomize}.py passed on all seven files. Earlier test-only run passed. Fixed the first tool run's Profile slope types and analyse import.
- .venv/bin/python -m mypy runtime/prelude/build_class.py stopped at builtins.py shadowing. With --explicit-package-bases the new type call's ignore code needed adjustment during editing. Final .venv/bin/python -m mypy --explicit-package-bases val/tmp/original.py runtime/prelude/build_class.py reported four existing errors on each version, described above.
- git diff --check passed. git status --short showed only the prelude, test, test data and val after moving generated drivers to scratch.

## 3. Not finished or not run

Implementation, paired measurements and focused checks complete. Inlined operations cannot be independently priced from these binaries. No C-4-* files exist under conformance/cases in this checkout, so C-4 not run. No new conformance case, recording or strict case lint. Full suites, corpus, make object-test, make verify, other four targets and nightly CI lookup not run. No model or header change.

## 4. Questions left undecided

None. The collection schedule shifted as shown in the tables. D-04 already describes automatic collection timing. No new rule or deviation proposed.

## 5. Outside the task

The existing prelude mypy diagnostics reproduced on the original text. The initial benchmark's E-01 stop was a missing dry-run input, resolved in the benchmark. No other correctness defect found.
