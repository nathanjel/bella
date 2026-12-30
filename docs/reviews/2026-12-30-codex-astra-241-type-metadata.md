# Closing review of w172

Reviewed a53cb453 against 3353ce29, with f2372f36 on top (baseline additions). Read CLAUDE.md first. Offline source review and small programs only. No build, suite, corpus, regeneration or verification target run. Compiled predictions below are by inspection. Reference was local CPython 3.15.2, seed 0, -P -s. Both evaluators ran with -P.

**Hold on point 3.** The new records repair the original stops and the initial layout. Treating the ABC implementation type as native also makes the runtime ignore subsequent ABC registration and live class names. Both changes affect results the parent could produce correctly. The first changes which match arm executes. The programs under “For the integrator to run” distinguish the compiled paths from the two evaluators.

## 3. Correct layout, two regressions

**A241-1. Registering the implementation type no longer changes patterns.** In abc.cpp:236–249, ABCMeta.register still updates the registry and calls set_collection_flag_recursive. On the parent the implementation type had heap_type set and was outside prelude_classes, so the setter stored the flag and type_flags inserted it into the inherited flags. With abc.cpp:408, c_type returns true (call.cpp:2909). types.cpp:2432 now returns before updating the class. Both collection_flags_of and type_flags read the original table flags, 20992 with neither collection bit. A successful registration can therefore give True for issubclass and a silent false negative for the corresponding pattern. This is a public ABC operation, with no assignment to a built-in type attribute. C-3-141 registers only ordinary classes. The sweep never registers this sample’s type.

**A241-2. Reading annotations makes dir incomplete.** types.cpp:2143–2179 recognizes the heap flag and materializes `__annotate_func__` and `__annotations_cache__` in the live class dictionary. Before this change merge_class_dict (1757–1767, called by type_dir at 1802) enumerated its attributes. It now finds three recorded members (`__doc__`, `__module__`, `__new__`) and skips live names altogether. Neither cache name comes from object. Thus an ordinary read followed by dir loses names that vars still shows. No explicit class mutation is needed. Both predictions and minimal programs are below.

The layout itself is right. builtin_type starts with object as base. heap_type controls the runtime's treatment as a heap class, while note_prelude_class enrolls it for the C layout, preserves heap naming via bit 9 and leaves it mutable (bit 8 clear). The old path synthesized a subclass of object. Now the record gives flags 20992, size 48, item size and both offsets zero. Its final marker already existed. The change to a by-name stop on built-in `__subclasses__` follows section 6 and D-30.

I found no second missed registration of this shape. The explicit heap_type=true sites are abc.cpp:405, queue.cpp:198 (SimpleQueue, noted at 201), asyncio.cpp:35 (spec notes at 46 for Future, Task, FutureIter and TaskStepMethWrapper) and ordinary type_new at types.cpp:1333. Static builtin_type and static make_class sites already take the C path without that marker. Python-written native types enter through call.cpp's prelude exports and hidden classes, imports.cpp's fill_in_python and types.cpp's present_as_c_types, present_native_class, regex presentation and struct-sequence finish. DecimalTuple is deliberately a namedtuple. Other C++ sources call type() for PyErr_NewException-style classes. For _queue.Empty, _interpreters.NotShareableError, socket.herror, socket.gaierror and ExceptionGroup, heap.py found all five numbers identical to an empty type() over the same bases on the pin. They need no extra C struct.

## For the integrator to run

Each block is an independent program. The output shown was identical on CPython, L1 and L2. The compiled outcomes are predictions from the diff, pending your run.

### A241-1 (register.py)

```python
from abc import ABC
from collections.abc import Sequence, Mapping
x = ABC._abc_impl
T = type(x)
for base in (Sequence, Mapping):
    base.register(T)
    print(issubclass(T, base), T.__flags__ & 96)
    match x:
        case [*_]:
            print("sequence")
        case {}:
            print("mapping")
        case _:
            print("other")
```

```text
True 32
sequence
True 64
mapping
```

I expect w172 to print True 0 and other twice. The single starred wildcard avoids an item or length operation.

### A241-2 (dir.py)

```python
from abc import ABC
T = type(ABC._abc_impl)
print(T.__annotations__, "__annotations_cache__" in dir(T))
```

```text
{} True
```

I expect w172 to print {} False.

### Boundary of the name lookup (missing.py and rename.py)

```python
import abc
x = abc.ABC._abc_impl
T = type(x)
T.__name__ = "RenamedData"
match x:
    case [*_]:
        print("sequence")
    case _:
        print("other")
print(T.__flags__, T.__basicsize__)
```

```text
other
20992 48
```

Changing the assigned string to "list" gives the same reference output. set_type_name (types.cpp:2091ff) replaces c->name. With the new C path I expect exit 70 looking up flags:RenamedData, or sequence and 37770530 40 from list's rows on collision. A write to a built-in type is worded as excluded in E-06, so I have not made this a separate gate. There is a reason to test it if mutable extension types are intended to be covered. CPython accepts this write and pipeline/tests/test_abc.py already exercises adding and deleting t.note. Retaining the original metadata key independently of the visible name would cover both variants. Adding rows for user-supplied names cannot solve this.

## 1. Generator and consumers

The inventory is curated. tools/cpython_names.py:117–243 adds type objects from selected namespace expansions, individually named types, private asyncio classes and type(sample) for a hand-written list. The key is CPython's tp_name, which can be bare, qualified, or different from the public binding. The lock in record() at lines 389–400 supplies native module *attribute names* to native_modules(), not an enumeration of classes for type_names(). Neither the generator nor make verify proves closure under all possible results of calls. Verification checks that the pin reproduces this inventory.

The step adds three type samples (the ABC implementation object, a bound METH_METHOD from BytesIO, and an await wrapper from a subsequently closed coroutine). It replaces the special partial ABC recording with add(). For each recorded Py_TPFLAGS_BASETYPE key, an empty child is measured. A bare Generic is rejected by its subclass hook, so the probe defines class Z[T], asserts the direct base is typing.Generic, and records the child's flags. Other failed child probes now fail generation. The diff adds 30 names and six method documentation/signature records, with no deleted rows. The 17 repaired stops reported by the worker represent 15 routes to the one missing heapflags key and two missing direct types. The ABC type previously returned derived numbers.

### Which records are needed

call.cpp:2483,2666–2678 uses table_name(c) = c->name. Number and text reads both use the same exact scope, colon and name. Below K means the native name and B the first C type reached along tp_base, including the class itself if native. It is not a search for any matching spelling in the MRO.

| Direct number caller | Key and use |
|---|---|
| types.cpp:76,81 dict_kind_of | flags:B for an existing dictionary, heapflags:B for a class adding one |
| types.cpp:850 table_has_own_allocator | flags:K, disallowed instantiation or `__new__` |
| types.cpp:2074 heap_named | flags:K, heap type bit |
| types.cpp:2362,2368 type_flags | flags:K directly, heapflags:B for classes with dict, weakref, collection, abstract and vectorcall adjustments |
| types.cpp:2428 collection_flags_of | flags:K, sequence and mapping bits for C types |
| types.cpp:4066 i_bella_no_tp_new | flags:K along the MRO, disallowed instantiation and heap inheritance |
| call.cpp:2734 note_prelude_class | flags:K, GC tracking |
| call.cpp:2912 immutable_type | flags:K, immutable bit |
| imports.cpp:1078,1097 fill_in_python | flags:K, hidden and exported classes' allocation |
| ops.cpp:252 has_sequence_methods | presence of flags:K gates sequence:K, a slot-table check separate from pattern bits |

The paired text reads are offsets:B (dict_kind_of, 74), offsets:K (type_offsets, 2383, recursing for a class) and sizes:B (type_sizes, 2409). A missing numeric row can select a fallback in the softer checks. Missing flags or heapflags in type_flags, or missing pairs in the layout getters, throw NotImplemented. Both match predicates take the type descriptor directly. bootstrap_c.py:_getstate_default asks for item size even when required is false. Reduction can also ask i_bella_pickle_short for both pairs. A program class needs no entry of its own.

### Coverage checks

* In the committed file all 469 flags keys have both pairs, and the 311 heapflags keys are exactly the flags keys with bit 10. I checked the 90 distinct literal names passed to builtin_type, builtin_class, no_instances_yet and io_type in runtime/src/*.cpp and the 19 literal struct sequence names in the preludes. All are present. I also checked the variable-name families in core.cpp (exceptions and iterators), iterating.cpp, datetime.cpp, the four asyncio specs, interpreter errors, ordered dict views and the native class presentation paths. The frame stand-in uses no_instances_yet("frame") at core.cpp:332. The test marker in object.hpp and the temporary _UnionBuilder in bootstrap_c.py have no numeric key. Neither is a public Python result type. _UnionBuilder.make returns an argument or a Union, never the builder.
* native.py read the 60 builtin-kind namespaces of the 308 lock entries on the pin, including the types of their values and MROs, skipping site additions. It used the generator's tp_name convention. Of 407 distinct classes, 406 had direct records and all five values agreed. The sole absent key, ModuleSpec, is a Python class in the frozen import machinery (runtime/prelude/bootstrap.py:129), covered through object. Two pairs share spellings, locale.Error and binascii.Error, struct.error and zlib.error, with equal numeric tuples within each pair. The kept test extends this check to the compiled-module paths through observable results. I did not run that sweep.
* The direct-record table in point 2 lists **present** native keys, one per selected type. A slot on the class is wrapper_descriptor, a bound slot method-wrapper, vars(dict)["fromkeys"] classmethod_descriptor, and the two descriptor samples are type.`__name__` and function.`__closure__` taken from their class dictionaries. An ordinary bound builtin and a bound METH_METHOD have different rows. Both sizes of range iterator, both string iterators, the six dict iterator directions and the forward and reverse deque types are included. Tuple, string, bytes, bytearray and octet memoryview reverse through reversed. Set and frozenset share set_iterator. Frozendict reuses dict views and iterators.
* types.UnionType is typing.Union on this pin. There is no separate types.UnionType key. The typing type parameters use qualified keys, distinct from AST nodes of the same short names. The keys for enum.Enum, EnumType, Flag, IntEnum, IntFlag, StrEnum and a user Color are **absent** as expected. Their bases lead to heapflags:object, heapflags:type, heapflags:int or heapflags:str, all present. None requires direct numeric metadata. I found no missing native key at its original name for an in-scope pattern, state or copy operation. The name mutation boundary is covered in the integrator section.

## 2. Numerical comparison

values.py compared the five public type attributes with the three direct records on CPython 3.15.2. All 107 distinct selected keys agreed. The table gives the common values in the order `__flags__`, `__basicsize__`, `__itemsize__`, `__dictoffset__`, `__weakrefoffset__`. These machine numbers are review evidence only.

Question 67 in docs/DECISIONS.md (2026-11-28), D-66 (2026-12-24) and spec section 2 require the pinned layout. The generator records that layout and types.cpp:2406ff adds eight bytes per slot cell for a derived class, keeping the base item size. Managed dict and weakref do not add cells. This step leaves the compiled program's own `__sizeof__` and sys.getsizeof untouched.

All 18 heapflags checks matched empty class statements, including both class C[T] and class B(typing.Generic[T]) for Generic. Each child had the intended direct base.

| Base | Reference child flags | heapflags |
|---|---:|---:|
| typing.Generic | 22044 | 22044 |
| object | 22044 | 22044 |
| list | 37770812 | 37770812 |
| dict | 541087324 | 541087324 |
| tuple | 71325232 | 71325232 |
| str | 272651804 | 272651804 |
| bytes | 138434064 | 138434064 |
| int | 20993552 | 20993552 |
| bytearray | 4216348 | 4216348 |
| set | 4216340 | 4216340 |
| collections.deque | 22068 | 22068 |
| types.GenericAlias | 24084 | 24084 |
| decimal.Decimal | 22044 | 22044 |
| datetime.date | 22044 | 22044 |
| _io.BytesIO | 22016 | 22016 |
| _queue.SimpleQueue | 22036 | 22036 |
| _asyncio.Future | 22044 | 22044 |
| _asyncio.Task | 22044 | 22044 |

### Direct records present and equal

| Native key | flags | basic | item | dict | weakref |
|---|---:|---:|---:|---:|---:|
| _abc._abc_data | 20992 | 48 | 0 | 0 | 0 |
| builtin_method | 22786 | 64 | 0 | 0 | 40 |
| coroutine_wrapper | 20866 | 24 | 0 | 0 | 0 |
| builtin_function_or_method | 22914 | 56 | 0 | 0 | 40 |
| method | 22786 | 48 | 0 | 0 | 32 |
| function | 153858 | 152 | 0 | 88 | 96 |
| code | 4354 | 208 | 2 | 0 | 144 |
| method-wrapper | 20866 | 32 | 0 | 0 | 0 |
| wrapper_descriptor | 151938 | 56 | 0 | 0 | 0 |
| method_descriptor | 153986 | 56 | 0 | 0 | 0 |
| classmethod_descriptor | 20866 | 56 | 0 | 0 | 0 |
| getset_descriptor | 20866 | 48 | 0 | 0 | 0 |
| member_descriptor | 20866 | 48 | 0 | 0 | 0 |
| generator | 20866 | 152 | 8 | 0 | 16 |
| async_generator | 20866 | 152 | 8 | 0 | 16 |
| async_generator_asend | 20866 | 40 | 0 | 0 | 0 |
| async_generator_athrow | 20866 | 56 | 0 | 0 | 0 |
| anext_awaitable | 20866 | 32 | 0 | 0 | 0 |
| coroutine | 20866 | 152 | 8 | 0 | 16 |
| cell | 20738 | 24 | 0 | 0 | 0 |
| traceback | 20738 | 40 | 0 | 0 | 0 |
| frame | 20866 | 152 | 8 | 0 | 0 |
| mappingproxy | 20802 | 24 | 0 | 0 | 0 |
| slice | 20738 | 40 | 0 | 0 | 0 |
| callable_iterator | 20866 | 32 | 0 | 0 | 0 |
| iterator | 20866 | 32 | 0 | 0 | 0 |
| generic_alias_iterator | 20866 | 24 | 0 | 0 | 0 |
| sys.flags | 71324066 | 64 | 8 | 0 | 0 |
| sys.version_info | 71324066 | 32 | 8 | 0 | 0 |
| datetime.IsoCalendarDate | 71324448 | 40 | 8 | 0 | 0 |
| Token.MISSING | 4482 | 16 | 0 | 0 | 0 |
| keys | 20866 | 168 | 0 | 0 | 0 |
| items | 20866 | 168 | 0 | 0 | 0 |
| values | 20866 | 168 | 0 | 0 | 0 |
| _io._BytesIOBuffer | 21376 | 24 | 0 | 0 | 0 |
| list | 37770530 | 40 | 0 | 0 | 0 |
| list_iterator | 20866 | 32 | 0 | 0 | 0 |
| list_reverseiterator | 20866 | 32 | 0 | 0 | 0 |
| tuple | 71324962 | 32 | 8 | 0 | 0 |
| tuple_iterator | 20866 | 32 | 0 | 0 | 0 |
| reversed | 21762 | 32 | 0 | 0 | 0 |
| str | 272635138 | 64 | 0 | 0 | 0 |
| str_ascii_iterator | 20866 | 32 | 0 | 0 | 0 |
| str_iterator | 20866 | 32 | 0 | 0 | 0 |
| bytes | 138417410 | 33 | 1 | 0 | 0 |
| bytes_iterator | 20866 | 32 | 0 | 0 | 0 |
| bytearray | 4199682 | 64 | 0 | 0 | 0 |
| bytearray_iterator | 20866 | 32 | 0 | 0 | 0 |
| range | 4386 | 48 | 0 | 0 | 0 |
| range_iterator | 4482 | 40 | 0 | 0 | 0 |
| longrange_iterator | 4482 | 40 | 0 | 0 | 0 |
| set | 4216066 | 200 | 0 | 0 | 192 |
| set_iterator | 20866 | 48 | 0 | 0 | 0 |
| frozenset | 4216066 | 200 | 0 | 0 | 192 |
| dict | 541087042 | 48 | 0 | 0 | 0 |
| dict_keyiterator | 20866 | 56 | 0 | 0 | 0 |
| dict_reversekeyiterator | 20866 | 56 | 0 | 0 | 0 |
| dict_keys | 20866 | 24 | 0 | 0 | 0 |
| dict_values | 20866 | 24 | 0 | 0 | 0 |
| dict_valueiterator | 20866 | 56 | 0 | 0 | 0 |
| dict_reversevalueiterator | 20866 | 56 | 0 | 0 | 0 |
| dict_items | 20866 | 24 | 0 | 0 | 0 |
| dict_itemiterator | 20866 | 56 | 0 | 0 | 0 |
| dict_reverseitemiterator | 20866 | 56 | 0 | 0 | 0 |
| frozendict | 4216130 | 56 | 0 | 0 | 0 |
| collections.deque | 22304 | 216 | 0 | 0 | 208 |
| collections._deque_iterator | 21248 | 56 | 0 | 0 | 0 |
| collections._deque_reverse_iterator | 21248 | 56 | 0 | 0 | 0 |
| collections.OrderedDict | 541087042 | 112 | 0 | 96 | 104 |
| odict_iterator | 20866 | 64 | 0 | 0 | 0 |
| odict_keys | 20738 | 24 | 0 | 0 | 0 |
| odict_values | 20738 | 24 | 0 | 0 | 0 |
| odict_items | 20738 | 24 | 0 | 0 | 0 |
| memoryview | 20770 | 144 | 8 | 0 | 136 |
| memory_iterator | 20866 | 48 | 0 | 0 | 0 |
| object | 5378 | 16 | 0 | 0 | 0 |
| type | 2155896066 | 944 | 40 | 264 | 368 |
| int | 20976898 | 24 | 4 | 0 | 0 |
| types.GenericAlias | 23810 | 64 | 0 | 0 | 40 |
| typing.Union | 20866 | 56 | 0 | 0 | 48 |
| typing.Generic | 22016 | 16 | 0 | 0 | 0 |
| typing.TypeVar | 21276 | 80 | 0 | -1 | -32 |
| typing.ParamSpec | 21276 | 56 | 0 | -1 | -32 |
| typing.ParamSpecArgs | 21256 | 24 | 0 | 0 | -32 |
| typing.ParamSpecKwargs | 21256 | 24 | 0 | 0 | -32 |
| typing.TypeVarTuple | 21276 | 56 | 0 | -1 | -32 |
| typing.TypeAliasType | 20738 | 64 | 0 | 0 | 0 |
| os.stat_result | 71324192 | 104 | 8 | 0 | 0 |
| re.Pattern | 21376 | 96 | 4 | 0 | 64 |
| re.Match | 21376 | 88 | 8 | 0 | 0 |
| decimal.Decimal | 22272 | 104 | 0 | 0 | 0 |
| datetime.date | 5378 | 32 | 0 | 0 | 0 |
| datetime.time | 5378 | 40 | 0 | 0 | 0 |
| datetime.datetime | 5378 | 48 | 0 | 0 | 0 |
| datetime.timedelta | 5378 | 40 | 0 | 0 | 0 |
| datetime.timezone | 4354 | 32 | 0 | 0 | 0 |
| datetime.tzinfo | 5378 | 16 | 0 | 0 | 0 |
| _contextvars.Context | 20738 | 48 | 0 | 0 | 32 |
| _contextvars.ContextVar | 20738 | 64 | 0 | 0 | 0 |
| _contextvars.Token | 20738 | 48 | 0 | 0 | 0 |
| _asyncio.Future | 22300 | 112 | 0 | -1 | -32 |
| _asyncio.Task | 22300 | 168 | 0 | -1 | -32 |
| _queue.SimpleQueue | 22272 | 72 | 0 | 0 | 64 |
| FrameLocalsProxy | 20802 | 24 | 0 | 0 | 0 |
| _io.BytesIO | 22272 | 64 | 0 | 40 | 48 |
| _asyncio.TaskStepMethWrapper | 21248 | 32 | 0 | 0 | 0 |
| _asyncio.FutureIter | 21248 | 24 | 0 | 0 | 0 |

## 4. C-3-141

The current source and authoritative recording agree on all 29 lines (28 subjects and one state), empty stderr and successful exit on CPython and both evaluators. The first failing subject on the parent would be `Box[int]()`. After the class pattern, sequence(x) calls runtime/prelude/match.py's match_is_sequence, which asks for type flags before it can test length. types.cpp:2368 walks to typing.Generic, whose heapflags row is absent on the parent. Parcel and Concrete exercise the other generic paths. In isolation io.BytesIO().getbuffer needs flags:builtin_method directly, and its state read exercises its layout. Both mapping and sequence are called independently. The closed coroutine is distinct from its await wrapper, covered in the kept test.

The fixed subject order, type names, match categories, booleans and None expose neither hash order nor addresses nor machine sizes. Section 7 covers io, collections (including abc), dataclasses, enum and typing. No array dependency remains. The positive controls include registered and inherited collections as well as native containers. The case holds the original failure by reading the parent, without relying on exception wording.

## 5. Kept sweep

pipeline/tests/test_type_metadata.py constructs imports from closure.lock.json, except marshal, zipimport, ssl and concurrent.futures.{interpreter,process}. The CPython branch in type_metadata.txt takes vars of the loaded modules plus handmade samples and two private asyncio types. discover walks each binding both as a possible class and through type(value), follows each MRO, skips _sitebuiltins, deduplicates by identity and ranks paths. The binary gets module, name or sample index, class/type choice, MRO index and last permitted operation from the reference. It must reproduce the actual output. 1,585 and 1,000 copies are floors, not a frozen inventory.

Every complete route prints the five direct metadata values. When supported, it also prints those five for a child, checks actual child identity on allocation, tests [*_] and {}, and prints normalized object state (None, sorted keys or dict truth and sorted slot names). Copy adds exact class identity as a boolean, self identity and normalized state of the copy. The reference chooses direct, child, state or copy. Replay cannot silently shorten a row. A winning samples route additionally tests the sample's two patterns and, for the three new private types, state. It does not generally test patterns on a direct-only class's instance. The worker's 1,572 full comparisons and 13 individual exit-70 comparisons use the same binary. Eight lock routes stop before metadata, two at subclassing and three at allocation. The latter five pin the available metadata prefix. These counts come from the code and worker account, not a rerun here.

A newly exposed native type on a discovered route that needs a missing record will normally fail replay. There is no general table membership assertion. A hidden result type of a new method, a nested attribute, a new iterator or another type with no such route needs a sample or other discovery. A native class mistaken for an ordinary Python class may produce plausible derived values instead of looking up a row. The test also returns without g++.

## 6. Cost

The changed NameIndex constructor in call.cpp:2520–2536 is evaluated at compile time. It inserts rows with digit- or minus-leading values first, then the others, using the same single array. Neither the predicates, type_flags, cpython_type_number, cpython_find, hash nor linear probe loop gained instructions in source. The added registration runs once at _abc initialization. I did not disassemble or build.

I simulated both layouts with probes.py and the two committed tables. 13,297 to 13,327 keys, capacity 32,768 and longest key 70 on both. Of 1,708 prior numeric lookups, 434 shorten and none lengthen. Of the 776 flags and heapflags lookups alone, 163 shorten, none lengthen. flags:list and heapflags:object both stay at one probe. flags:tuple goes from two to one. The worker's static instruction comparison is consistent with the source. It is not a guarantee of identical executed instructions on every lookup. There are 553 longer successful probes elsewhere, including 24 among final, weakref, sequence, solid, state and itemsize, e.g. final:dict_reversekeyiterator goes from one to two. These are outside the two pattern predicates' numeric path.

## Outside this review

No independent older defect established in these checks.

## Closing decisions

| Point | Decision | Basis or change needed |
|---|---|---|
| 1. Generator | accept | The selected native inventory covers the current keys checked here. It offers no automatic completeness guarantee for future private types. |
| 2. Values | accept | Direct tuples and subclass flags match the pin. D-66 is respected. |
| 3. ABC layout | **hold** | Keep the C layout and fix both live behaviors below. |
| 4. Case | accept | The parent lacks both critical keys. The amended recording is stable and in scope. |
| 5. Sweep | accept | Dynamic discovery and reference-selected replay with explicit limits on private types and refusals. |
| 6. Cost | accept | Unchanged lookup code and no longer probe chain for any prior numeric key. |

To lift point 3, keep the direct C records for _abc._abc_data. In set_collection_flag_recursive allow registration to replace this mutable heap type's sequence/mapping bits. In collection_flags_of and type_flags use those live bits for it, preserving the other recorded bits. The initial collection bits here are zero. Changing the setter alone cannot fix either reader. In merge_class_dict use the live attributes for this fully implemented mutable type so added and deleted names are reflected. Keep the table fallback for incomplete native namespaces. Add register.py and dir.py as isolated compiled comparisons with the pin, and retain the original layout check. The registration test changes process-wide state.

**Overall decision — hold**
