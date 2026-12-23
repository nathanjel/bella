# Worker 14 | Class construction

Read CLAUDE.md and the class and target reports. No network, so nightly CI not run.
Measuring the unmodified runtime with generated class loops and the slugs and tokens fixtures.

## Measurement setup

val/newtype/generate.py takes the shapes from pipeline/tests/test_class_statement.py, plus the decorated shape with two class constants. Runs use 100 iterations per shape in one process, markers at sys.getrecursionlimit, PYTHONHASHSEED=0 and Callgrind 3.28.1. Collection toggles at type_new or type_new_builtin. This isolates the constructor including all its callees, excluding body execution, decoration after return and collections outside the constructor. CPython 3.15.2 ran with -P -s. All 11 CPython regions have 100 calls and sum to their type_new inclusive count. The first marker excludes imports.

Objects/typeobject.c:5118 parses arguments before type_new_get_bases (empty bases, MRO entry checks, winner and possible delegation, best base). type_new_init at 4958 makes a private dict before slot processing, then allocates. type_new_set_attrs at 4862 handles name, module, qualname, doc, function wrapping, descriptors, slots and cells. type_new_impl at 5001 publishes through type_ready, checks keys, calls set_names on a snapshot, then init_subclass with keywords. mro_implementation_unlocked at 3471 rejects incomplete bases before its single-base copy. Multi-base uses the merge.

## CPython reference

Ir per constructor rounded to nearest instruction. Self is exclusive and all other costs include callees unless marked Self. Parse, Best, Copies, Alloc, Add, Names and Init are direct calls from type_new to PyArg_ParseTuple, find_best_base, copy_lock_held_untracked (both copies), PyType_GenericAlloc, add_subclass, PyObject_CallFunctionObjArgs and _PyObject_VectorcallDictTstate respectively. Ready is type_ready, MRO is mro_internal. Columns overlap.

| Shape | New | Self | Parse | Best | Copies | Alloc | Ready | ReadySelf | MRO | MroSelf | Add | Names | Init |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | 
| empty | 29386 | 20760 | 302 | 0 | 562 | 343 | 3751 | 2730 | 365 | 73 | 799 | 0 | 78 |
| methods5 | 29886 | 20751 | 302 | 0 | 836 | 351 | 3798 | 2730 | 414 | 73 | 526 | 0 | 78 |
| A | 36563 | 28135 | 302 | 89 | 578 | 355 | 4295 | 3183 | 442 | 73 | 656 | 0 | 78 |
| dict | 37590 | 28530 | 302 | 94 | 588 | 337 | 4240 | 3158 | 429 | 73 | 592 | 0 | 78 |
| Exception | 41796 | 33424 | 302 | 115 | 524 | 381 | 4037 | 2903 | 477 | 73 | 583 | 0 | 78 |
| slots | 31319 | 21443 | 302 | 0 | 632 | 651 | 4513 | 2727 | 347 | 73 | 505 | 0 | 78 |
| decorated | 30156 | 20654 | 302 | 0 | 836 | 350 | 4189 | 2730 | 328 | 73 | 523 | 504 | 78 |
| attrs | 29957 | 20881 | 302 | 0 | 736 | 370 | 3693 | 2730 | 327 | 73 | 796 | 0 | 78 |
| properties | 30584 | 20993 | 302 | 0 | 905 | 364 | 3696 | 2730 | 327 | 73 | 532 | 424 | 78 |
| dataclass | 30008 | 21567 | 302 | 0 | 574 | 713 | 3757 | 2730 | 327 | 73 | 489 | 0 | 78 |
| Enum | 172238 | 30512 | 302 | 89 | 1658 | 364 | 5488 | 3173 | 1630 | 184 | 576 | 129847 | 78 |

## Unmodified Bella source

type_new_builtin checks the receiver, arity and tuple, scans bases for MRO entries then for metaclass selection and delegation. In type_new the best-base scan precedes a separate error/duplicate scan. dict_copy holds a private namespace until return or unwind. For dense combined dicts it clones storage and takes counts, sparse or overridden dicts take other paths. The subsequent namespace work is:

1. Scan live keys for exact str, pulling out qualname and both cells, recording eq/hash and forming an ordered borrowed entries vector. Four independent dict_get probes fetch slots, doc, static attributes and module. Slot conflicts also scan entries once per ordinary slot. Items are validated before conflicts, with additional sorting for str subclasses.
2. Copy entries to ClassSpec.attrs, copying key strings. Scan those attributes for the three wrappers. __firstlineno__ and annotations are ordinary payloads here. __static_attributes__ additionally seeds shared keys. Handle a missing module after wrappers.
3. make_class walks ClassSpec.attrs to intern keys, take counts and insert in order. ClassAttrs::set bumps the version before each write. make_class issues the initial version again and registers with each base unless the metaclass supplies the MRO (then deferred to set_mro, unversioned). There is no eager all-method table. The 4096-entry cache fills on lookup including misses, the init cache starts empty. note_new_state resolves allocator state. make_class lays fields out, then promote does so again after dict_kind_of.
4. Materialize ClassAttrs.items, then scan it for slot descriptors to pop before adding getsets. The class cell and any custom MRO run before members go back, then doc/hash defaults and the class dict cell. Materialize items again and visit in order for __set_name__ with one held value at a time and notes on failure. Finally walk the MRO after the class to bind __init_subclass__ and pass the keywords.

The added test program ran on CPython (282 output lines). It includes a namespace cleared by slot iteration, a hook deleting the next descriptor and installing another, a hooked MRO, slots and wrapping, exception notes, and generated depth/attribute counts.

## Bella constructor profile before edits

Every loop has exactly 100 type_new_builtin calls with inclusive Ir equal to the sum of all self Ir in the dump. For each shape, the first row is inclusive, the second is self and the third is calls, all per construction rounded to integers. Totals include hooks so e.g. Enum's own Python code also contributes to the constructor's symbols. Rows use the outer symbol of a recursive function. Overlapping columns do not add.

Copy = dict_copy, Probe = dict_get, Cmp = out-of-line std::operator== for strings, Make = make_class, Order = layout_order (includes c3), Fields = lay_out_fields, Kind = dict_kind_of, Solid = solid_base, Flags = collection_flags_of. Set = ClassAttrs::set, Items = NameMap::items, Proxy = class_proxy (__classdictcell__ also materializes the dict through class_dict_of), State = note_new_state, Walk = type_lookup_slow, Find = cpython_find. NewOp and DeleteOp are operator new and delete including their array forms. Root = possible_root, GC = run_collection. Names, Init and Bind are direct calls from type_new_builtin to call_special, invoke and descr_get respectively. Alloc sums self in allocation operators, malloc family and mimalloc, Refs sums self in incref, decref and Ref methods. Inlined registration with the heap's class vector is inside Make. Ref drops can buffer possible roots without running a collection.

| Shape | Copy | Probe | Cmp | Make | C3 | Order | Fields | Kind | Promote | Solid | Flags |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | 
| empty | 354 | 384 | 779 | 3791 | 1069 | 1099 | 550 | 1663 | 381 | 17 | 868 |
| empty self | 136 | 124 | 410 | 587 | 647 | 30 | 326 | 67 | 60 | 12 | 19 |
| empty calls | 1 | 4 | 25 | 1 | 1 | 1 | 2 | 1 | 1 | 1 | 1 |
| methods5 | 530 | 384 | 2098 | 5532 | 1060 | 1090 | 550 | 1653 | 381 | 17 | 868 |
| methods5 self | 269 | 124 | 1108 | 677 | 647 | 30 | 326 | 67 | 60 | 12 | 19 |
| methods5 calls | 1 | 4 | 68 | 1 | 1 | 1 | 2 | 1 | 1 | 1 | 1 |
| A | 355 | 384 | 779 | 4064 | 1252 | 1282 | 652 | 2141 | 432 | 862 | 932 |
| A self | 136 | 124 | 410 | 628 | 796 | 30 | 386 | 75 | 60 | 110 | 29 |
| A calls | 1 | 4 | 25 | 1 | 1 | 1 | 2 | 1 | 1 | 2 | 2 |
| dict | 362 | 384 | 779 | 4117 | 1260 | 1290 | 652 | 3500 | 432 | 3584 | 932 |
| dict self | 136 | 124 | 410 | 626 | 796 | 30 | 386 | 67 | 60 | 124 | 19 |
| dict calls | 1 | 4 | 25 | 1 | 1 | 1 | 2 | 1 | 1 | 2 | 1 |
| Exception | 359 | 384 | 779 | 5702 | 1377 | 1407 | 2205 | 3072 | 1148 | 2440 | 2725 |
| Exception self | 136 | 124 | 410 | 766 | 890 | 30 | 632 | 73 | 53 | 138 | 57 |
| Exception calls | 1 | 4 | 25 | 1 | 1 | 1 | 2 | 1 | 1 | 2 | 3 |
| slots | 378 | 394 | 1377 | 7220 | 1070 | 1100 | 2491 | 0 | 1263 | 0 | 868 |
| slots self | 158 | 128 | 754 | 1037 | 647 | 30 | 716 | 0 | 51 | 0 | 19 |
| slots calls | 1 | 4 | 52 | 1 | 1 | 1 | 2 | 0 | 1 | 0 | 1 |
| decorated | 475 | 405 | 1618 | 4995 | 1070 | 1100 | 550 | 1668 | 384 | 17 | 868 |
| decorated self | 225 | 124 | 852 | 641 | 647 | 30 | 326 | 67 | 60 | 12 | 19 |
| decorated calls | 1 | 4 | 52 | 1 | 1 | 1 | 2 | 1 | 1 | 1 | 1 |
| attrs | 591 | 405 | 1979 | 5834 | 1073 | 1103 | 550 | 1662 | 381 | 17 | 868 |
| attrs self | 216 | 124 | 1050 | 672 | 647 | 30 | 326 | 67 | 60 | 12 | 19 |
| attrs calls | 1 | 4 | 65 | 1 | 1 | 1 | 2 | 1 | 1 | 1 | 1 |
| properties | 517 | 405 | 2098 | 5753 | 1072 | 1102 | 550 | 1671 | 381 | 17 | 868 |
| properties self | 257 | 124 | 1108 | 675 | 647 | 30 | 326 | 67 | 60 | 12 | 19 |
| properties calls | 1 | 4 | 68 | 1 | 1 | 1 | 2 | 1 | 1 | 1 | 1 |
| dataclass | 466 | 384 | 1234 | 4026 | 1057 | 1087 | 550 | 1666 | 381 | 17 | 868 |
| dataclass self | 181 | 124 | 626 | 605 | 647 | 30 | 326 | 67 | 60 | 12 | 19 |
| dataclass calls | 1 | 4 | 36 | 1 | 1 | 1 | 2 | 1 | 1 | 1 | 1 |
| Enum | 938 | 4286 | 6883 | 12716 | 3771 | 1277 | 652 | 2142 | 1655 | 4804 | 932 |
| Enum self | 584 | 1352 | 3616 | 960 | 2388 | 18 | 386 | 75 | 57 | 397 | 29 |
| Enum calls | 1 | 111 | 239 | 1 | 3 | 1 | 2 | 1 | 1 | 8 | 2 |

| Shape | Set | Items | Proxy | State | Walk | Intern | Find | NewOp | DeleteOp | Root | GC |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | 
| empty | 1572 | 765 | 0 | 191 | 0 | 1919 | 2059 | 993 | 628 | 39 | 0 |
| empty self | 465 | 509 | 0 | 74 | 0 | 473 | 937 | 717 | 99 | 34 | 0 |
| empty calls | 6 | 2 | 0 | 1 | 0 | 11 | 3 | 46 | 34 | 1 | 0 |
| methods5 | 2513 | 1738 | 3390 | 223 | 0 | 3558 | 2059 | 1343 | 817 | 38 | 0 |
| methods5 self | 845 | 1264 | 23 | 88 | 0 | 903 | 937 | 1020 | 129 | 33 | 0 |
| methods5 calls | 11 | 3 | 1 | 1 | 0 | 21 | 3 | 73 | 49 | 2 | 0 |
| A | 1089 | 588 | 0 | 221 | 0 | 1555 | 2059 | 815 | 609 | 37 | 0 |
| A self | 313 | 415 | 0 | 89 | 0 | 387 | 937 | 672 | 96 | 32 | 0 |
| A calls | 4 | 2 | 0 | 1 | 0 | 9 | 3 | 43 | 33 | 1 | 0 |
| dict | 1546 | 732 | 0 | 223 | 0 | 1919 | 4890 | 1028 | 647 | 37 | 0 |
| dict self | 465 | 509 | 0 | 88 | 0 | 473 | 2259 | 734 | 102 | 32 | 0 |
| dict calls | 6 | 2 | 0 | 1 | 0 | 11 | 7 | 47 | 35 | 1 | 0 |
| Exception | 1410 | 755 | 0 | 195 | 0 | 1737 | 3671 | 1416 | 801 | 37 | 0 |
| Exception self | 389 | 496 | 0 | 74 | 0 | 430 | 1587 | 972 | 126 | 32 | 0 |
| Exception calls | 5 | 2 | 0 | 1 | 0 | 10 | 5 | 62 | 43 | 1 | 0 |
| slots | 2229 | 901 | 0 | 182 | 0 | 2521 | 758 | 1666 | 1140 | 111 | 0 |
| slots self | 731 | 639 | 0 | 74 | 0 | 645 | 321 | 1275 | 180 | 96 | 0 |
| slots calls | 9 | 2 | 0 | 1 | 0 | 15 | 1 | 81 | 61 | 22 | 0 |
| decorated | 2291 | 1773 | 2950 | 196 | 0 | 2875 | 2059 | 1674 | 950 | 76 | 0 |
| decorated self | 720 | 1186 | 23 | 74 | 0 | 731 | 937 | 1097 | 150 | 66 | 0 |
| decorated calls | 9 | 3 | 1 | 1 | 0 | 17 | 3 | 110 | 79 | 21 | 0 |
| attrs | 2817 | 1421 | 0 | 190 | 0 | 3548 | 2059 | 1972 | 723 | 40 | 0 |
| attrs self | 937 | 799 | 0 | 74 | 0 | 903 | 937 | 868 | 114 | 35 | 0 |
| attrs calls | 11 | 2 | 0 | 1 | 0 | 21 | 3 | 56 | 39 | 1 | 0 |
| properties | 2785 | 1862 | 3329 | 199 | 0 | 3534 | 2059 | 1760 | 950 | 78 | 0 |
| properties self | 961 | 1264 | 23 | 74 | 0 | 903 | 937 | 1130 | 150 | 68 | 0 |
| properties calls | 11 | 3 | 1 | 1 | 0 | 21 | 3 | 105 | 102 | 46 | 0 |
| dataclass | 1718 | 1200 | 2329 | 194 | 1 | 2264 | 2059 | 1578 | 722 | 38 | 0 |
| dataclass self | 579 | 856 | 23 | 74 | 1 | 559 | 937 | 878 | 114 | 33 | 0 |
| dataclass calls | 9 | 3 | 1 | 1 | 12 | 30 | 3 | 107 | 60 | 8 | 0 |
| Enum | 6524 | 3117 | 7988 | 257 | 17493 | 24285 | 6324 | 7639 | 6188 | 2185 | 0 |
| Enum self | 2527 | 2379 | 330 | 29 | 17442 | 6193 | 2787 | 6433 | 975 | 1890 | 0 |
| Enum calls | 40 | 3 | 24 | 1 | 230 | 365 | 108 | 1136 | 879 | 235 | 0 |

| Shape | New | Self | Names | Init | Bind | Alloc | Refs |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | 
| empty | 16289 | 1567 | 1586 | 121 | 290 | 1620 | 412 |
| methods5 | 26554 | 2348 | 2901 | 121 | 287 | 2159 | 1019 |
| A | 16314 | 1541 | 1060 | 121 | 304 | 1424 | 373 |
| dict | 20600 | 1671 | 1586 | 121 | 344 | 1674 | 427 |
| Exception | 23636 | 1715 | 1323 | 121 | 309 | 2216 | 401 |
| slots | 22266 | 2348 | 1849 | 121 | 285 | 2806 | 649 |
| decorated | 27915 | 2092 | 6328 | 121 | 295 | 2623 | 1283 |
| attrs | 23593 | 2287 | 2941 | 121 | 290 | 2694 | 557 |
| properties | 30719 | 2344 | 6871 | 121 | 290 | 2710 | 1363 |
| dataclass | 20646 | 1746 | 1850 | 121 | 279 | 2299 | 651 |
| Enum | 666239 | 4821 | 617034 | 121 | 279 | 14161 | 27650 |

For empty and methods5 respectively, string comparison costs 779 and 2098 Ir, the constructor itself asks dict_get four times, and the two direct items snapshots cost 765 and 1096. The methods shape also builds a proxy at 3390 Ir with a third snapshot. __set_name__ dispatch costs 1586 and 2901, even without any user callbacks. c3 costs 1069 and 1060. The independent cpython_find work remains in place.

Baseline slugs 269 type_new_builtin calls before f_main, 14,652,231 inclusive out of 101,093,927 start and 138,931,040 whole. Tokens 347, 22,427,787 out of 145,638,736 start and 180,368,425 whole. Both fixture status and streams matched.
Four focused model tests passed before the model change. For one ordinary base C3 consumes the bases list at the same time as the base MRO's first element. The base's order is already linearized. Preserve the existing merge for custom and incomplete orders.

The reference model passed python3 -m refmodel.selftest on seeds 20261031, 14 and 20261223 (5040 operations each, 1172, 1077 and 1210 deaths). Added tests for changing a later value's type hooks, finalization on failing slots, and inherited promoted attributes. CPython and L2 agree on all 287 lines. Staged intermediate C++ sources under val/tmp for separate measurements on the old header before the C3 header edit.

## Inlined constructor work before edits

I compiled the unmodified types.cpp separately with the runtime flags plus -g while holding a build slot. Its .text matches build/compiled/members/types-8b60ffa2e760775c.o byte for byte (329087 bytes). The type_new_builtin symbol sizes also agree with the loop binary. lines.py reads Callgrind instruction offsets relative to the entry point, uses addr2line -ai on the matching object and groups instructions by the innermost types.cpp frame in type_new/type_new_builtin. Calls charge their full inclusive counts to the call site. The first row for each shape partitions the whole constructor, the self row partitions its exclusive count, checked before rounding. Optimizer line attribution can move instructions and cleanup across adjacent regions. Other is unmapped.

Args includes the receiver and name/bases/namespace type checks. Bases includes MRO entries, metaclass choice, best base and base errors. Copy is the private dict, Setup the spec and temporaries, Scan the special-key scan and entries vector, Slots the slot lookup and validation. NamesDocCell includes name, qualname, doc, class cell and duplicate error checks. Spec copies attrs, Static processes shared key hints, Wrap searches for implicit wrappers, Module includes the metaclass finalizer check. Make includes c3, the first layout and slot descriptor construction. Hold includes the class, metaclass, name and bases references. Layout includes dict_kind_of and promotion. Getsets includes saving members, dict and weakref insertion. Cell includes the doc signature and class cell. MROhook is the custom order. NewState includes buffer checks. Publish includes members, doc/hash, class dict cell and collection flags. SetName includes the snapshot and holds. Init includes finding, binding and invoking the inherited hook. Cleanup includes return and remaining destructors.

| Shape | Other | Args | Bases | Copy | Setup | Scan | Slots | NamesDocCell | Spec | Static | Wrap | Module | Make | Hold | Layout | Getsets | Cell | MROhook | NewState | Publish | SetName | Init | Cleanup |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | 
| empty | 0 | 115 | 146 | 361 | 328 | 1098 | 103 | 154 | 544 | 118 | 335 | 116 | 3795 | 437 | 2102 | 1156 | 7 | 9 | 269 | 1149 | 2471 | 820 | 655 |
| empty self | 0 | 77 | 70 | 7 | 152 | 188 | 12 | 44 | 223 | 17 | 65 | 15 | 4 | 36 | 48 | 180 | 7 | 4 | 7 | 59 | 207 | 77 | 68 |
| methods5 | 0 | 115 | 146 | 537 | 328 | 2558 | 103 | 154 | 1087 | 118 | 875 | 116 | 5536 | 437 | 2092 | 1396 | 7 | 9 | 301 | 4574 | 4310 | 817 | 936 |
| methods5 self | 0 | 77 | 70 | 7 | 152 | 487 | 12 | 44 | 398 | 17 | 155 | 15 | 4 | 36 | 48 | 230 | 7 | 4 | 7 | 76 | 357 | 77 | 68 |
| A | 0 | 115 | 672 | 362 | 328 | 1092 | 103 | 154 | 523 | 118 | 335 | 116 | 4068 | 452 | 2631 | 489 | 7 | 9 | 321 | 1223 | 1658 | 882 | 655 |
| A self | 0 | 77 | 139 | 7 | 152 | 188 | 12 | 44 | 223 | 17 | 65 | 15 | 4 | 40 | 48 | 108 | 7 | 4 | 7 | 72 | 147 | 97 | 68 |
| dict | 0 | 115 | 2058 | 369 | 328 | 1088 | 103 | 154 | 536 | 118 | 335 | 116 | 4121 | 452 | 3990 | 1153 | 7 | 9 | 323 | 1217 | 2445 | 908 | 655 |
| dict self | 0 | 77 | 148 | 7 | 152 | 188 | 12 | 44 | 223 | 17 | 65 | 15 | 4 | 40 | 48 | 180 | 7 | 4 | 7 | 61 | 207 | 97 | 68 |
| Exception | 0 | 115 | 1944 | 366 | 328 | 1092 | 103 | 154 | 527 | 118 | 335 | 116 | 5706 | 452 | 4279 | 801 | 7 | 9 | 317 | 3175 | 2129 | 908 | 655 |
| Exception self | 0 | 77 | 202 | 7 | 152 | 188 | 12 | 44 | 223 | 17 | 65 | 15 | 4 | 40 | 48 | 152 | 7 | 4 | 7 | 89 | 177 | 117 | 68 |
| slots | 0 | 115 | 147 | 386 | 332 | 1329 | 1797 | 154 | 571 | 118 | 443 | 116 | 7224 | 437 | 1318 | 1139 | 7 | 9 | 260 | 1801 | 2904 | 814 | 846 |
| slots self | 0 | 77 | 70 | 7 | 156 | 241 | 532 | 44 | 240 | 17 | 83 | 15 | 4 | 36 | 45 | 277 | 7 | 4 | 7 | 89 | 237 | 77 | 83 |
| decorated | 0 | 115 | 149 | 482 | 328 | 2105 | 124 | 154 | 985 | 118 | 659 | 116 | 4999 | 437 | 2110 | 1225 | 7 | 9 | 274 | 4295 | 7603 | 779 | 840 |
| decorated self | 0 | 77 | 70 | 7 | 152 | 381 | 12 | 44 | 364 | 17 | 119 | 15 | 4 | 36 | 48 | 210 | 7 | 4 | 7 | 76 | 297 | 77 | 68 |
| attrs | 0 | 115 | 146 | 598 | 328 | 2381 | 124 | 154 | 1216 | 118 | 875 | 116 | 5838 | 437 | 2101 | 1593 | 7 | 9 | 268 | 1184 | 4328 | 822 | 835 |
| attrs self | 0 | 77 | 70 | 7 | 152 | 453 | 12 | 44 | 398 | 17 | 155 | 15 | 4 | 36 | 48 | 220 | 7 | 4 | 7 | 59 | 357 | 77 | 68 |
| properties | 0 | 115 | 152 | 524 | 329 | 2558 | 124 | 154 | 1099 | 118 | 875 | 116 | 5757 | 437 | 2110 | 1490 | 7 | 9 | 277 | 4550 | 8234 | 774 | 912 |
| properties self | 0 | 77 | 70 | 7 | 152 | 487 | 12 | 44 | 398 | 17 | 155 | 15 | 4 | 36 | 48 | 226 | 7 | 4 | 7 | 76 | 357 | 77 | 68 |
| dataclass | 0 | 115 | 147 | 473 | 328 | 2037 | 103 | 154 | 627 | 118 | 507 | 116 | 4030 | 437 | 2105 | 1145 | 7 | 9 | 272 | 3558 | 2783 | 809 | 766 |
| dataclass self | 0 | 77 | 70 | 7 | 152 | 275 | 12 | 44 | 240 | 17 | 83 | 15 | 4 | 36 | 48 | 190 | 7 | 4 | 7 | 76 | 237 | 77 | 68 |
| Enum | 0 | 118 | 676 | 945 | 328 | 6882 | 103 | 154 | 3330 | 118 | 2775 | 139 | 12720 | 428 | 3855 | 1444 | 7 | 8234 | 357 | 1237 | 619835 | 798 | 1756 |
| Enum self | 0 | 77 | 139 | 7 | 152 | 1354 | 12 | 44 | 1043 | 17 | 461 | 38 | 4 | 40 | 48 | 322 | 7 | 5 | 7 | 72 | 807 | 97 | 68 |


Baseline .venv/bin/python val/wtest.py pipeline/tests/test_class_statement.py passed the expanded program. The model test module passed all 73 cases. The three intermediate builds use val/newtype/stages.py, which acquires val.slots.held() once and uses the wrapper's pipeline.build.build operation serially, selecting each scratch copy of types.cpp under the same basename. The headers remain original for those three builds. wbuild handles both endpoint builds.

## Changes under test

* namespace builds ClassSpec.attrs directly with capacity for the live namespace. It collects exact-string special entries in the key validation scan, processes them in their original phases and skips the wrapper search without a candidate. The earlier descriptor snapshot is unnecessary unless the spec can produce members or a slot descriptor is present, including an explicit namespace value. The later __set_name__ snapshot remains. Empty 14380 and methods5 22616 Ir after this change.
* hooks does the same type_lookup and call_as_method as call_special for __set_name__ with one BELLA_NAME at that site. Each iteration still holds the value through return or exception, finds the method afresh and adds the error note as before. No speculative descriptor cache.
* layout uses the sole layout base directly and keeps it as tp_base. Multiple bases keep both passes and their error order. The initial lay_out_fields already used this MRO and dict kind. If the kind stays the same and there are no static keys, no field can change. Otherwise promote still runs, reading the shared names by const reference. The base tuple, slots processing and custom MRO steps remain in place.
* w14final adds the model's one-base C3 path with one allocation. It preserves empty/pending bases and unversioned MROs on the general path. No new cache, version, class registration, reference count or collector policy. No changes to cpython_find.

All three intermediate builds passed both fixed target fixture checks. The main module C++ of every shape and driver matched the baseline byte for byte. After namespace, hooks and layout, before the C3 change, slugs was down 2,678,442 constructor Ir, tokens 3,295,092. The first hand-inspected namespace shape values above truncate fractions. Rounded to nearest they are 14381 and 22617. The dict subclass had the largest gain from reusing the only base (17176 to 13066 including the layout change).

## Final constructor profile

Same categories as the baseline. Cmp here includes string_view comparison. The call_special edge in Names disappears because lookup is local to the loop. The remaining call_as_method cost appears as dispatch in the paired table. For empty and methods5 the change takes C3 from 1069 and 1060 to 110 and 109, field layouts from two to one and intern calls from 11 and 21 to 5 and 10. Type dictionary writes are unchanged at 6 and 11. The names-table lookup still takes 2059 Ir for 3 calls on each of them. Empty goes from 46 allocation calls to 29 and methods5 from 73 to 53. The class proxy remains at 3410 Ir in methods5. The copy and required snapshot each still occur.

| Shape | Copy | Probe | Cmp | Make | C3 | Order | Fields | Kind | Promote | Solid | Flags |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | 
| empty | 369 | 0 | 197 | 2851 | 110 | 140 | 275 | 1605 | 0 | 0 | 868 |
| empty self | 136 | 0 | 140 | 587 | 71 | 30 | 163 | 65 | 0 | 0 | 19 |
| empty calls | 1 | 0 | 26 | 1 | 1 | 1 | 1 | 1 | 0 | 0 | 1 |
| methods5 | 528 | 0 | 240 | 4584 | 109 | 139 | 275 | 1611 | 0 | 0 | 868 |
| methods5 self | 269 | 0 | 164 | 677 | 71 | 30 | 163 | 65 | 0 | 0 | 19 |
| methods5 calls | 1 | 0 | 29 | 1 | 1 | 1 | 1 | 1 | 0 | 0 | 1 |
| A | 349 | 0 | 197 | 2923 | 107 | 137 | 326 | 1654 | 0 | 0 | 919 |
| A self | 136 | 0 | 140 | 628 | 71 | 30 | 193 | 73 | 0 | 0 | 29 |
| A calls | 1 | 0 | 26 | 1 | 1 | 1 | 1 | 1 | 0 | 0 | 2 |
| dict | 343 | 0 | 197 | 2976 | 108 | 138 | 326 | 1653 | 0 | 0 | 932 |
| dict self | 136 | 0 | 140 | 626 | 71 | 30 | 193 | 65 | 0 | 0 | 19 |
| dict calls | 1 | 0 | 26 | 1 | 1 | 1 | 1 | 1 | 0 | 0 | 1 |
| Exception | 346 | 0 | 197 | 4396 | 108 | 138 | 1108 | 1797 | 0 | 0 | 2725 |
| Exception self | 136 | 0 | 140 | 766 | 71 | 30 | 316 | 71 | 0 | 0 | 57 |
| Exception calls | 1 | 0 | 26 | 1 | 1 | 1 | 1 | 1 | 0 | 0 | 3 |
| slots | 384 | 0 | 602 | 6274 | 113 | 143 | 1319 | 0 | 0 | 0 | 868 |
| slots self | 158 | 0 | 384 | 1037 | 71 | 30 | 358 | 0 | 0 | 0 | 19 |
| slots calls | 1 | 0 | 49 | 1 | 1 | 1 | 1 | 0 | 0 | 0 | 1 |
| decorated | 482 | 0 | 240 | 4001 | 109 | 139 | 275 | 1599 | 0 | 0 | 868 |
| decorated self | 225 | 0 | 164 | 641 | 71 | 30 | 163 | 65 | 0 | 0 | 19 |
| decorated calls | 1 | 0 | 29 | 1 | 1 | 1 | 1 | 1 | 0 | 0 | 1 |
| attrs | 592 | 0 | 197 | 4672 | 110 | 140 | 275 | 1606 | 0 | 0 | 868 |
| attrs self | 216 | 0 | 140 | 672 | 71 | 30 | 163 | 65 | 0 | 0 | 19 |
| attrs calls | 1 | 0 | 26 | 1 | 1 | 1 | 1 | 1 | 0 | 0 | 1 |
| properties | 532 | 0 | 240 | 4624 | 109 | 139 | 275 | 1596 | 0 | 0 | 868 |
| properties self | 257 | 0 | 164 | 675 | 71 | 30 | 163 | 65 | 0 | 0 | 19 |
| properties calls | 1 | 0 | 29 | 1 | 1 | 1 | 1 | 1 | 0 | 0 | 1 |
| dataclass | 495 | 0 | 390 | 3077 | 109 | 139 | 275 | 1607 | 0 | 0 | 868 |
| dataclass self | 181 | 0 | 248 | 605 | 71 | 30 | 163 | 65 | 0 | 0 | 19 |
| dataclass calls | 1 | 0 | 41 | 1 | 1 | 1 | 1 | 1 | 0 | 0 | 1 |
| Enum | 948 | 3902 | 797 | 12738 | 2465 | 1253 | 326 | 1658 | 0 | 3881 | 932 |
| Enum self | 584 | 1228 | 460 | 960 | 1544 | 18 | 193 | 73 | 0 | 287 | 29 |
| Enum calls | 1 | 107 | 64 | 1 | 2 | 1 | 1 | 1 | 0 | 6 | 2 |

| Shape | Set | Items | Proxy | State | Walk | Intern | Find | NewOp | DeleteOp | Root | GC |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | 
| empty | 1592 | 446 | 0 | 191 | 0 | 827 | 2059 | 695 | 305 | 39 | 0 |
| empty self | 465 | 308 | 0 | 74 | 0 | 215 | 937 | 446 | 48 | 34 | 0 |
| empty calls | 6 | 1 | 0 | 1 | 0 | 5 | 3 | 29 | 17 | 1 | 0 |
| methods5 | 2498 | 1302 | 3410 | 239 | 0 | 1566 | 2059 | 1009 | 437 | 38 | 0 |
| methods5 self | 845 | 930 | 23 | 88 | 0 | 430 | 937 | 701 | 69 | 33 | 0 |
| methods5 calls | 11 | 2 | 1 | 1 | 0 | 10 | 3 | 53 | 29 | 2 | 0 |
| A | 1083 | 316 | 0 | 221 | 0 | 827 | 2059 | 521 | 267 | 37 | 0 |
| A self | 313 | 214 | 0 | 89 | 0 | 215 | 937 | 384 | 42 | 32 | 0 |
| A calls | 4 | 1 | 0 | 1 | 0 | 5 | 3 | 25 | 15 | 1 | 0 |
| dict | 1551 | 442 | 0 | 211 | 0 | 827 | 2072 | 709 | 305 | 37 | 0 |
| dict self | 465 | 308 | 0 | 88 | 0 | 215 | 975 | 447 | 48 | 32 | 0 |
| dict calls | 6 | 1 | 0 | 1 | 0 | 5 | 3 | 29 | 17 | 1 | 0 |
| Exception | 1398 | 515 | 0 | 185 | 0 | 827 | 3671 | 986 | 362 | 37 | 0 |
| Exception self | 389 | 295 | 0 | 74 | 0 | 215 | 1587 | 606 | 57 | 32 | 0 |
| Exception calls | 5 | 1 | 0 | 1 | 0 | 5 | 5 | 39 | 20 | 1 | 0 |
| slots | 2205 | 908 | 0 | 191 | 0 | 1246 | 758 | 1325 | 741 | 111 | 0 |
| slots self | 693 | 639 | 0 | 74 | 0 | 344 | 321 | 940 | 117 | 96 | 0 |
| slots calls | 9 | 2 | 0 | 1 | 0 | 8 | 1 | 60 | 40 | 22 | 0 |
| decorated | 2324 | 1269 | 2984 | 185 | 0 | 1237 | 2059 | 1302 | 573 | 76 | 0 |
| decorated self | 747 | 878 | 23 | 74 | 0 | 344 | 937 | 779 | 90 | 66 | 0 |
| decorated calls | 9 | 2 | 1 | 1 | 0 | 8 | 3 | 90 | 59 | 21 | 0 |
| attrs | 2654 | 836 | 0 | 192 | 0 | 1544 | 2059 | 1204 | 343 | 40 | 0 |
| attrs self | 964 | 465 | 0 | 74 | 0 | 430 | 937 | 551 | 54 | 35 | 0 |
| attrs calls | 11 | 1 | 0 | 1 | 0 | 10 | 3 | 36 | 19 | 1 | 0 |
| properties | 2645 | 1442 | 3406 | 182 | 0 | 1533 | 2059 | 1376 | 573 | 78 | 0 |
| properties self | 926 | 930 | 23 | 74 | 0 | 430 | 937 | 809 | 90 | 68 | 0 |
| properties calls | 11 | 2 | 1 | 1 | 0 | 10 | 3 | 85 | 82 | 46 | 0 |
| dataclass | 1687 | 899 | 2322 | 193 | 105 | 989 | 2059 | 796 | 399 | 38 | 0 |
| dataclass self | 541 | 642 | 23 | 74 | 100 | 258 | 937 | 606 | 63 | 33 | 0 |
| dataclass calls | 9 | 2 | 1 | 1 | 14 | 6 | 3 | 90 | 43 | 8 | 0 |
| Enum | 6571 | 2117 | 8022 | 260 | 16477 | 19552 | 6329 | 7285 | 5681 | 2185 | 0 |
| Enum self | 2608 | 1592 | 330 | 29 | 16422 | 5075 | 2787 | 6001 | 894 | 1890 | 0 |
| Enum calls | 40 | 2 | 24 | 1 | 234 | 356 | 108 | 1109 | 852 | 235 | 0 |

| Shape | New | Self | Names | Init | Bind | Alloc | Refs |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | 
| empty | 11424 | 1370 | 0 | 121 | 305 | 1000 | 388 |
| methods5 | 18405 | 1821 | 0 | 121 | 279 | 1445 | 975 |
| A | 10798 | 1336 | 0 | 121 | 293 | 788 | 357 |
| dict | 11875 | 1456 | 0 | 121 | 360 | 1013 | 403 |
| Exception | 15503 | 1507 | 0 | 121 | 298 | 1347 | 381 |
| slots | 16451 | 2164 | 0 | 121 | 282 | 2066 | 621 |
| decorated | 20814 | 1676 | 0 | 121 | 292 | 1874 | 1251 |
| attrs | 15041 | 1745 | 0 | 121 | 301 | 1545 | 513 |
| properties | 22408 | 1822 | 0 | 121 | 287 | 1947 | 1323 |
| dataclass | 14887 | 1604 | 0 | 121 | 276 | 1194 | 623 |
| Enum | 644869 | 3094 | 0 | 121 | 280 | 13308 | 27566 |


## Paired results

Ir, all columns cumulative. Adjacent columns are the before and after of one change, in order from unmodified to namespace scan, hook lookup, layout reuse, then C3. Saved is computed on unrounded figures. Dispatch is the direct call_special edge in the first two builds and call_as_method in the remaining builds, which now do lookup locally. For targets, Start ends at driver f_main entry. Calls, New and Self within Start cover the outer type_new_builtin symbol. Whole includes fixture handling and exit. All five versions of each main module emitted byte-identical C++ and both fixed fixtures matched exit, stdout and stderr in all five versions.

| Shape | w14base | namespace | hooks | layout | w14final | saved |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | 
| empty | 16289 | 14381 | 12904 | 12523 | 11424 | 4865 |
| methods5 | 26554 | 22617 | 19906 | 19333 | 18405 | 8149 |
| A | 16314 | 14402 | 13317 | 11929 | 10798 | 5515 |
| dict | 20600 | 18675 | 17176 | 13066 | 11875 | 8725 |
| Exception | 23636 | 21762 | 20423 | 16781 | 15503 | 8133 |
| slots | 22266 | 20567 | 18798 | 17421 | 16451 | 5815 |
| decorated | 27915 | 24514 | 22359 | 21775 | 20814 | 7101 |
| decorated dispatch | 6328 | 6350 | 3956 | 3952 | 3970 | 2358 |
| attrs | 23593 | 19090 | 16316 | 15832 | 15041 | 8552 |
| properties | 30719 | 26765 | 24027 | 23465 | 22408 | 8310 |
| properties dispatch | 6871 | 6963 | 3972 | 3974 | 3958 | 2914 |
| dataclass | 20646 | 18148 | 16260 | 15779 | 14887 | 5759 |
| Enum | 666239 | 654200 | 648749 | 645890 | 644869 | 21370 |
| Enum dispatch | 617034 | 616450 | 610346 | 610176 | 609202 | 7832 |

| Shape | w14base | namespace | hooks | layout | w14final | saved |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | 
| cli_easy_slugs Calls | 269 | 269 | 269 | 269 | 269 | 0 |
| cli_easy_slugs New | 14652231 | 13415171 | 12444474 | 11973789 | 11741179 | 2911052 |
| cli_easy_slugs Self | 965727 | 893118 | 872177 | 866020 | 866020 | 99707 |
| cli_easy_slugs Start | 101093927 | 99795449 | 98828175 | 98423418 | 98057793 | 3036134 |
| cli_easy_slugs Whole | 138931040 | 137696654 | 136728136 | 136264625 | 135905630 | 3025410 |
| service_easy_tokens Calls | 347 | 347 | 347 | 347 | 347 | 0 |
| service_easy_tokens New | 22427787 | 20911625 | 19768864 | 19132695 | 18783184 | 3644603 |
| service_easy_tokens Self | 1232072 | 1143119 | 1118607 | 1110906 | 1110906 | 121166 |
| service_easy_tokens Start | 145638736 | 144169759 | 143061508 | 142404498 | 141934832 | 3703904 |
| service_easy_tokens Whole | 180368425 | 178988304 | 177930960 | 177133486 | 176859281 | 3509144 |

Constructor Ir fell 29.9% for empty, 30.7% for five methods, 42.4% for dict and 3.2% for Enum. The Enum member calls account for 609202 of the final 644869 Ir. Across target startup, constructor Ir fell 19.9% on slugs and 16.3% on tokens. Total startup fell 3.0% and 2.5% respectively, whole run 2.2% and 1.9%. Small differences outside type_new_builtin include other callers of c3, allocator and cache effects. These are instruction measurements on the stated inputs. No wall time claim.

## Reproduction notes

Run at repository root with TMPDIR=$PWD/val/tmp, PYTHONHASHSEED=0. The loop generator uses the kept test's shapes and setup. Each profile invocation runs valgrind --tool=callgrind --vgdb=no with a log and output in val/tmp, the markers above, and --dump-instr=yes on Bella loops. Bella uses the full demangled name of type_new_builtin in --toggle-collect. CPython uses the absolute venv interpreter with -P -s. Use fresh tags or a fresh scratch directory because measure.py reuses completed loop traces. Targets use targets.run_targets.env_for(0), load_targets(), the fixtures in targets/expected and --dump-before=bella::m_main::f_main(*. Build scripts use BELLA_ORACLE=off on the loop, PYTHONPATH=$PWD/targets/vendor PYTHONUTF8=1 PYTHONDONTWRITEBYTECODE=1 BELLA_FIDELITY=exact BELLA_TYPED=on on targets. Intermediate versions in val/tmp/{namespace,hooks,layout}.cpp apply the groups described above cumulatively to val/tmp/original.cpp. stages.py takes those snapshots with the original header and original runtime/src/types.cpp in place. The final build takes layout.cpp as runtime/src/types.cpp and adds the C3 header edit. No measurement processes ran in parallel.

## 1. Files changed or added

- runtime/src/types.cpp combines namespace processing, reuses the known layout and uses an interned special name with per-value lookup.
- runtime/include/bella/object.hpp copies a single normal base's MRO after the new class in c3.
- refmodel/objects.py models the single-base linearization before the header edit.
- refmodel/tests/test_cases.py tests a chain on top of a diamond, including base MRO identity.
- pipeline/tests/test_class_statement.py adds construction cases and a generated sweep over sizes and inheritance depths, with and without slots.
- pipeline/tests/class_statement/construction.txt exercises dictionary order, slot iteration, descriptor mutation and error notes, lifetimes, custom MRO, wrappers and inherited fields.
- val/REPORT.md records the work, counts and checks.
- val/newtype/generate.py generates val/tmp/loops.py from the kept shapes.
- val/newtype/build builds and saves the two endpoint sets with val/wbuild.py.
- val/newtype/debug.py builds the separate baseline debug object under the machine lock.
- val/newtype/stages.py builds the intermediate snapshots serially under the machine lock.
- val/newtype/measure.py collects Callgrind traces and checks both fixture results.
- val/newtype/counts.py checks trace totals and produces constructor and target tables.
- val/newtype/lines.py maps baseline instructions to source regions.
- val/newtype/delta.py compares stages and checks emitted main module C++.

val/tmp is scratch, including generated loops.py and sweep.py, the C++ snapshots above and header.hpp, saved binaries and emitted C++, debug object and extracted text, profiles, tables, outputs, logs, locks and the local run-stages, final-run and checks command sequences. Build and tool caches are generated outputs. No spec, deviation, baseline, expectation, prelude or git state edits.

## 2. Checks and outcomes

Related runs are grouped. Commands use the environment above. No CPU affinity applied.

- valgrind --version and .venv/bin/python -V returned valgrind-3.28.1 and Python 3.15.2.
- .venv/bin/python val/newtype/generate.py created loops.py. .venv/bin/python val/newtype/measure.py cpy passed 11 regions. .venv/bin/python val/newtype/counts.py printed the reference table. Inline Python checks with val.profile.analyse.Profile inspected totals and direct edges.
- bash val/newtype/build w14base and bash val/newtype/build w14final each ran .venv/bin/python val/wbuild.py TAG val/tmp/loops.py and .venv/bin/python val/wbuild.py TAG targets/drivers/{cli_easy_slugs,service_easy_tokens}.py. Both printed built TAG twice. val/tmp/final-run sequenced the final source copies after the intermediate builds and invoked the latter build.
- .venv/bin/python val/newtype/measure.py w14base loops with a wildcard toggle first returned 0 Ir. Repeated with the full symbol from nm -SC val/tmp/loops-w14base, 109152603 Ir including imports. .venv/bin/python val/newtype/measure.py w14base passed slugs and tokens. .venv/bin/python val/newtype/counts.py w14base passed. Inline Python queries used counts.read, shapes, Profile counters, lines.sites and counts.breakdown to inspect the dumps and print the baseline table.
- .venv/bin/python val/newtype/debug.py compiled the matching object. nm -SC, objcopy -O binary --only-section=.text on val/tmp/types.o and build/compiled/members/types-8b60ffa2e760775c.o, and cmp val/tmp/{debug,old}.text confirmed the symbol and text checks. .venv/bin/python val/newtype/lines.py passed both region totals on every shape.
- bash val/tmp/run-stages ran .venv/bin/python val/newtype/stages.py then .venv/bin/python val/newtype/measure.py MODE for namespace, hooks and layout. All nine binaries built and the six target checks passed. .venv/bin/python val/newtype/delta.py w14base namespace hooks layout passed. Separate cmp checks of the emitted C++ agreed.
- .venv/bin/python val/newtype/measure.py w14final loops returned 96102370 Ir including imports. PYTHONPATH=val/newtype .venv/bin/python -c 'from counts import breakdown; breakdown("w14final")' passed. The first target invocation by val/tmp/checks saw the build message before binaries moved into val/tmp, failed the status assertion and produced no slugs log. A fresh .venv/bin/python val/newtype/measure.py w14final after the build command exited passed both fixtures. .venv/bin/python val/newtype/delta.py w14base namespace hooks layout w14final passed all dump and emitted C++ checks.
- .venv/bin/python -c 'from pipeline.tests.test_class_statement import program; print(program(), end="")' > val/tmp/sweep.py generated the test twice. .venv/bin/python -P -s val/tmp/sweep.py > val/tmp/ref and .venv/bin/python pipeline/l2/run.py val/tmp/sweep.py > val/tmp/l2.out followed by diff -u val/tmp/ref val/tmp/l2.out agreed on 282 and then 287 lines. A separate PYTHONHASHSEED=0 .venv/bin/python -P -s - probe printed the borrowed-member ordering described below.
- .venv/bin/python -m pytest -q -p no:cacheprovider refmodel/tests/test_cases.py -k 'one_base_inherits or metaclass_mro or one_mro' passed 4 before the model change. Same command without -k passed all 73 after it.
- python3 -m refmodel.selftest --seed SEED with .venv/bin first on PATH passed 20261031, 14 and 20261223.
- .venv/bin/python val/wtest.py pipeline/tests/test_class_statement.py passed 1 before runtime edits.
- .venv/bin/ruff check pipeline/tests/test_class_statement.py refmodel/{objects,tests/test_cases}.py val/newtype passed, including repeated subset checks.
- .venv/bin/python -m mypy pipeline/tests/test_class_statement.py refmodel/{objects,tests/test_cases}.py val/newtype/*.py and the initial subset without refmodel reported one imported-file diagnostic in val/slots.py. .venv/bin/python -m mypy pipeline/tests/test_class_statement.py refmodel/{objects,tests/test_cases}.py passed all 3 and .venv/bin/python -m mypy --follow-imports=silent val/newtype/*.py passed all 7.
- .venv/bin/python val/wtest.py pipeline/tests/test_{class_statement,compiled_metaclasses,metaclass_mro_slots,class_holds_sweep,slot_checks,repeated_slot_names}.py passed all 11 on the final runtime.
- val/tmp/checks ran .venv/bin/python -c 'from val import slots; slots.held(); import subprocess,sys; sys.exit(subprocess.call(["make", "-j1", "-k", "object-test-lockstep", "object-test-sanitized", "object-test-reentrancy", "object-test-state"]))'. The first two parts passed. Lockstep compared 3000 operations and 3009 with cycles, sanitized compared 1020 operations and 1029 with cycles. All four traces agreed across the header, model and CPython.
- object-test-reentrancy matched CPython and object-test-state matched the model under ASan/UBSan. The serial make command exited 0.
- .venv/bin/python val/wcase.py C-3- exited 1, 24/116 passed. 90 actual traces reported the harness's 120 second timeout. Two P2+ checks (18 and 19) lacked the required marker in the harness result, which does not print the actual trace for this status. val/tmp/retry.py selects exactly these 92 names from the log under one machine slot, four checks at a time using the same conformance/harness.py check --filter NAME --runner with val/wrun.py. It prebuilds by running val/wrun.py NAME separately before a fresh harness check if the timeout or missing marker repeats.
- .venv/bin/python val/tmp/retry.py passed all 92. C-3-109 and C-3-111 needed the separate prebuild, both exited 0 and both subsequent harness checks passed. C-3-18 and C-3-19 passed their required [P2+] checks. An inline Python set comparison verified that the two PASS lists are disjoint and their union is all 116 C-3-*.py filenames. The scratch check-results file records the original attempts, including the two failures (cases and target measurement) before the successful retries.
- .venv/bin/ruff check val/tmp/retry.py and .venv/bin/python -m mypy --follow-imports=silent val/tmp/retry.py passed.
- .venv/bin/python -P -s val/tmp/borrowed.py, BELLA_ORACLE=off .venv/bin/python val/wbuild.py w14probe val/tmp/borrowed.py and val/tmp/borrowed-w14probe succeeded and showed the different order below. ar t build/compiled/runtime-5d72d9e7358707b0/libbella.a confirmed the original types-8b60ffa2e760775c.o member.
- A slot-held .venv/bin/python - control selected a scratch copy of runtime/include with git show HEAD:runtime/include/bella/object.hpp and val/tmp/original.cpp as types.cpp. pipeline.build.runtime_library() returned the exact baseline archive runtime-5d72d9e7358707b0/libbella.a. pipeline.build.build on val/tmp/control/borrowed.py, then subprocess.check_output on control and final binaries, returned equal bytes.
- git diff --check passed. git status --short showed only the files above and the untracked val directory. No driver outputs left under targets.

## 3. Not finished or not run

Requested measurements, implementation and focused checks complete. No new conformance case, recording or strict case lint. Full suites, full corpus, make verify, all-target runs, other four drivers, network and nightly CI lookup not run. No timing, hardware-counter or memory benchmark. The grouping of inlined instructions is limited to compiler line information.

## 4. Questions not decided

None. No rule, deviation or specification change needed.

## 5. Outside the task

Borrowed slot descriptor order differs on both Bella versions. For class Owner with __slots__ = ("z",) and class Borrowed with other = Owner.z followed by tail = 42, CPython 3.15.2 puts other before tail. The original and final compiled programs put other after __weakref__ and before __doc__. All three report Borrowed.other is Owner.z. The existing member extraction removes even a descriptor declared on another class and reinserts it after getsets. The new guard retains that behavior for supplied descriptors. Changing it would be observable, so it remains for a separate correctness fix. Reproduction in val/tmp/borrowed.py.

The supplied val/slots.py line 12 lacks an annotation for _KEPT under strict mypy. No wrapper edits.
