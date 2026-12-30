# Independent review of the conformance tables

Read CLAUDE.md first. Tree 2e769014, including 2d1d2a49 and 98f5ff3e over 7d2bd9f2. Offline review, no nightly lookup, builds, suites or generator runs. Numbers in A are physical lines of docs/conformance/stops.tsv, counting its header. Reachability findings are source arguments. Only the reference observations are execution results.

**Recommendation — hold all three parts.** The counts reproduce, but the labels carry more certainty than the sources. Row 81 already has a decision, three supposed internal guards have program paths, and seven stale locators would fail the coverage check. The six site names and the corrections to the individual register judgments stand. The closing checklist separates data repairs from presentation changes.

## A1 · Decision audit

I get **91 right, 1 needs a better decision, 7 not decided in full**. All 99 citations exist and all the excerpts occur in their own entries. This counts a partially supported row against the whole claim once. “Decided” here includes a recorded decision to retain a diagnostic, even a historical one. That alone neither changes the first-release promise nor registers a deviation. A verdict on a class counts when its predicate matches the guard. A report that a neighbouring operation stops does not.

I used the following corrections. The line-by-line evidence table immediately below is keyed to the original order. D in its source column means a physical line of DECISIONS.md, RL identifies a finding. I matched the words in the decisions themselves, including each side of an ellipsis (evidence.py and check). For rejected citations these are the closest words, with the missing scope explained here.

* 28 and 34 each need splitting. D1294–1302 says “in a function”. Keep that half. Open the class-body half of eval and exec separately. staged.cpp 106 and 148–154 use the same unset marker for both. The decision actually distinguishes a snapshot from a class's prepared namespace. RL-409 is about comprehension locals.
* 371 is open. D1129–34 governs discovery in a directory (370), not import at imports.cpp 501–502. RL-262's regular-module precedence doesn't decide this. D-34m is about getting code. Seek an explicit import verdict.
* 388 should cite **2026-11-03, operators on the built-in types**, D679–82, “then a refusal when the recorded table … says CPython handles that pair of types”. This covers binop, iop and cmp. RL-1148 limits a comparison after a declined method and refers back to the behaviour of binary operators. Keep it as supplementary evidence.
* 408 and 411 are open as blanket stops. D369–378 says “where it would run” about a statement in a target's closure and expressly keeps dialect errors at compile time. build.py 807–816 catches even DialectError, SyntaxError and WellFormednessError for an entire staged unit. staged.cpp 94–105 refuses the invocation before any statement runs. D937 explicitly authorizes this row mechanism for compile (406). I found no equivalent authorization for arbitrary eval/exec body failures. Narrow to a genuine statement refusal or record the broader policy.
* 427 is open. RL-257's “One the build does not compile” is the ModuleKind::Refused case at imports.cpp 476–479 (372). The next independent name check at 480–484 stops a **second** bootstrap, even without that kind. E-04's second built-in object is a different thing.
* 432 is open (private). The 2026-11-09 importlib decision covers loading code and extensions, hence 430, 431, 433, 434. Requesting marshalled data in a query isn't loading. _imp.py 141–149 refuses even an unknown name before the membership test. RL-398 concerns original names only.

Qualifications for the retained rows matter. 24, 70, 374–375, 440, 447, 485 are the same unbuilt-library rule, with omissions, optional searches and the codec exceptions left out. §7:163 still promises ModuleNotFoundError for computed misses. Flag that conflict. 384 should say **store/delete of a missing native data descriptor**. 421 and 423 apply the explicit class-miss check after deletion, not to the initial contents. 416/480 are conditional on failing to present the wrapper, since the current code handles actual wrappers first. 397 is the residual comparison after the supported operands in D2221. 464–465 require a non-generic setter, 467 a refused layout and 482 fields the C cannot hold or walk. Narrow those labels. RL-1165 describes the shared rebound-function policy for 44/63, with the frame case explicit again at D850. For 68 the waiting generator is the remaining returned-frame case. The live comprehension check (69) still precedes it in call.cpp 3474–3499.

| Row | Condition | Source | Words in that source | Finding |
|---:|---|---|---|---|
| 3 | Give a class a str subclass as `__qualname__` | RL-415 | “`__qualname__` stops by name” | right |
| 4 | Assign bases in a hierarchy with a custom metaclass mro | D1031 | “Other bases, or a metaclass with its own `mro()`, stop by name.” | right |
| 6 | Create a class whose metaclass has a finaliser | D1852 | “not written, so `type_new` stops by name before the class exists.” | right |
| 7 | Install a finaliser on an existing metaclass | RL-1038 | “fixed: the store stops by name” | right |
| 9 | Pass a str subclass as a keyword name | RL-1561 | “No change: a stop by name of the general call, not of the socket code.” | right |
| 13 | Type parameter evaluators with identical qualified name and first line | D1031 | “They stop by name when read with STRING or FORWARDREF.” | right |
| 24 | object.`__reduce_ex__`(2), slotted `__getstate__` or bytearray.`__reduce__` needs an implicit import missing from the closure | RL-1143 | “where a missing module of the standard library stops by name” | right |
| 25 | Exception group nested beyond the recursion limit | D933 | “A group nested deeper than the recursion limit stops by name” | right |
| 26 | Compile staged text with a bytes or path-like filename | D937 | “Stopped by name: … `compile()` to or of an ast tree, a file name that is bytes or a path.” | right |
| 27 | dir() inside an inlined list, set or dict comprehension in a function, class or module | D1294 | “Left as stops by name: the three inside a list, set or dict comprehension.” | right |
| 28 | Staged eval with implicit function or class locals | D1294 | “`eval` and `exec` in a function with the frame's locals stop as before” | open in part |
| 31 | Staged eval with overridden builtins dictionary access | RL-1166 | “RL-1164's stop, for the builtins mapping too” | right |
| 32 | Staged eval with overridden global dictionary access | RL-1164 | “A stop by name: `exec` and `eval` given globals or locals of a dict subclass” | right |
| 33 | Staged eval with overridden local dictionary access | RL-1164 | “A stop by name: `exec` and `eval` given globals or locals of a dict subclass” | right |
| 34 | Staged exec with implicit function or class locals | D1294 | “`eval` and `exec` in a function with the frame's locals stop as before” | open in part |
| 37 | Staged exec with overridden builtins dictionary access | RL-1166 | “RL-1164's stop, for the builtins mapping too” | right |
| 38 | Staged exec with overridden global dictionary access | RL-1164 | “A stop by name: `exec` and `eval` given globals or locals of a dict subclass” | right |
| 39 | Staged exec with overridden local dictionary access | RL-1164 | “A stop by name: `exec` and `eval` given globals or locals of a dict subclass” | right |
| 40 | Computed attribute name overrides string hashing or equality | RL-1122 | “The builtins getattr, hasattr, setattr and delattr stop by name for these” | right |
| 41 | String subclass attribute name collides with a user key in the instance dictionary | RL-1253 | “Stops by name (nothing at run time: asked only for a name that is no exact str)” | right |
| 44 | Create sentinel after rebinding function `__module__` | RL-1165 | “as `module_rebound` stops for a function's rebound `__module__`” | right |
| 45 | Infer the defining module after rebinding its `__name__` | RL-1165 | “Fixed 2026-12-07 as a stop by name where the module's `__name__` is no longer the name it was made under” | right |
| 46 | Store an attribute under a string subclass name | D864 | “the runtime has interned names, so these stop by name rather than lose the type.” | right |
| 49 | Create a class with a str subclass as its name | D864 | “the runtime has interned names, so these stop by name rather than lose the type.” | right |
| 51 | Use a str subclass key in the class namespace | D864 | “the runtime has interned names, so these stop by name rather than lose the type.” | right |
| 52 | vars() inside an inlined list, set or dict comprehension in a function, class or module | D1294 | “Left as stops by name: the three inside a list, set or dict comprehension.” | right |
| 59 | Raw readinto retains the view from buffered read or read1 | D2083 | “a raw `readinto()` that keeps the view a `read()` or `read1()` handed it; each stops by name” | right |
| 63 | Read frame module name after rebinding function `__module__` | RL-1165 | “as `module_rebound` stops for a function's rebound `__module__`” | right |
| 64 | Read frame module name after rebinding module `__name__` | RL-1165 | “Fixed 2026-12-07 as a stop by name where the module's `__name__` is no longer the name it was made under” | right |
| 65 | Report an exception after deleting sys.stderr | RL-517 | “A report after `del sys.stderr`, or to a `sys.stderr` that cannot be written, stops by name” | right |
| 68 | Format a traceback with a name suggestion in a suspended generator | D1744 | “stops by name only for a generator's frame while it waits” | right |
| 69 | Format a traceback with a name suggestion in an active comprehension | D1316 | “and a frame with a list, set or dict comprehension running in it.” | right |
| 70 | Combine a union type with 1 on either side without the required library module | RL-1143 | “where a missing module of the standard library stops by name” | right |
| 71 | Byte string longer than 4 GB | RL-1284 | “a str or bytes object of more than 2**32 bytes that the host could hold still stops by name.” | right |
| 72 | Left shift beyond 2**40 bits if a memory probe succeeds | D818 | “A left shift or a power beyond 2**40 bits stops by name” | right |
| 73 | Power exceeding 2**40 bits | D818 | “A left shift or a power beyond 2**40 bits stops by name” | right |
| 75 | String longer than 2**32 characters | RL-1295 | “MemoryError where the host has no such memory, as CPython says there, the stop by name where it has” | right |
| 76 | String representation over 2**32 bytes | RL-1284 | “a str or bytes object of more than 2**32 bytes that the host could hold still stops by name.” | right |
| 77 | A warning hook changes the integer digit limit during compilation of main | RL-605 | “Fixed, by a stop that names itself” | right |
| 78 | Boolean descriptor while showing a warning | D1285 | “Left as stops by name: … a bool as the file's descriptor” | right |
| 79 | Read source through a replaced TextIOWrapper after tokenizer failure | D1285 | “Left as stops by name: … an `io.TextIOWrapper` of the program's own when the tokenizer failed after it found an encoding” | right |
| 80 | Show warning with lost stderr | D1285 | “Left as stops by name: … a deleted `sys.stderr`” | right |
| 82 | warn_explicit with module_globals | D1285 | “Left as stops by name: `warn_explicit` given `module_globals`” | right |
| 365 | Execute class statement after replacing builtins.`__build_class__` (E-01 names direct calls) | RL-1511 | “The compiled program's stop on a replaced builder stays (RL-1167, E-01).” | right |
| 370 | Discover children of namespace package | D1129 | “A namespace package, whose portions the registry does not keep, stops by name.” | right |
| 371 | Import namespace package | D1129 | “A namespace package, whose portions the registry does not keep, stops by name.” | open |
| 372 | Unavailable frozen module | RL-257 | “One the build does not compile is refused by name” | right |
| 373 | Execute a module without a compiled body | RL-1033 | “`_bella_exec` of a name that is no str stops as for a module the program has not compiled.” | right |
| 374 | Import an unbuilt standard library module (depends on target and closure) | RL-1143 | “where a missing module of the standard library stops by name” | right |
| 375 | Import an unbuilt standard library submodule (depends on target and closure) | RL-1143 | “as `ModuleKind::Unbuilt`, which stops by name when imported, whichever way.” | right |
| 382 | Annotation entry parameters or free variables differ from the function | D1031 | “The runtime also checks the parameter and free variables, and stops by name on a mismatch.” | right |
| 383 | ast.AST.`__init__` after a failed store of a field whose name has a `__hash__` written in Python | RL-852 | “The row's own case is a stop by name now” | right |
| 384 | Absent type attribute | RL-255 | “is refused as the read is.” | right |
| 385 | Missing built-in name | RL-211 | “A lookup that finds nothing refuses such a name” | right |
| 386 | Missing inherited native member | RL-310 | “a name CPython's type has of its own, found on a later class here, is refused where it is read” | right |
| 388 | Unsupported binary operator pair | RL-1148 | “The refusal is for a pair whose C comparison CPython would call” | replace |
| 390 | a primitive of the runtime handed a '{name}' object where it takes a str | RL-1033 | “goes through `name_arg`, which stops the program by name where the value is no str” | right |
| 395 | A datetime timetuple result has a native item slot of unknown sequence status | RL-1188 | “another C type with a `__getitem__` stops by name.” | right |
| 397 | Compare decimal signal dict to another type | D2221 | “every other operand stops by name, `None` included” | right |
| 400 | _opcode.get_executor | D923 | “`stack_effect` and `get_executor` are about code objects a compiled program does not have and stop by name.” | right |
| 402 | Compile an AST (E-01 names unstaged source text) | D937 | “Stopped by name: … `compile()` to or of an ast tree, a file name that is bytes or a path.” | right |
| 405 | Request an AST from runtime compilation (E-01 names unstaged source text) | D937 | “Stopped by name: … `compile()` to or of an ast tree, a file name that is bytes or a path.” | right |
| 406 | Unsupported body after staging a compile text | D937 | “A row it cannot give carries its refusal” | right |
| 408 | Unsupported body after staging an eval text | D369 | “A statement the pipeline does not lower yet compiles to a refusal where it would run” | open |
| 411 | Unsupported body after staging an exec text | D369 | “A statement the pipeline does not lower yet compiles to a refusal where it would run” | open |
| 416 | the repr of {owner}.{name}, a slot wrapper in CPython | RL-218 | “their repr and type are refused” | right |
| 417 | Access _frozen_importlib._builtin_from_name | RL-399 | “a name of CPython's they lack stops by name when read” | right |
| 418 | Access _frozen_importlib._install | RL-399 | “a name of CPython's they lack stops by name when read” | right |
| 419 | Access _frozen_importlib._install_external_importers | RL-399 | “a name of CPython's they lack stops by name when read” | right |
| 420 | Access _frozen_importlib._object_name | RL-399 | “a name of CPython's they lack stops by name when read” | right |
| 421 | Missing or deleted bootstrap name _frozen_importlib.FrozenImporter.get_source | RL-419 | “one a class lacks stops by name (`refuse_in`)” | right |
| 422 | Missing or deleted bootstrap name _frozen_importlib._load | RL-399 | “a name of CPython's they lack stops by name when read” | right |
| 423 | Missing or deleted bootstrap name _frozen_importlib_external.FileFinder.discover | RL-419 | “one a class lacks stops by name (`refuse_in`)” | right |
| 424 | Missing or deleted bootstrap name _frozen_importlib_external.marshal | RL-399 | “a name of CPython's they lack stops by name when read” | right |
| 425 | Overwrite a private runtime binding on a frozen bootstrap module | RL-419 | “an assignment stops by name” | right |
| 427 | User importlib package triggers second bootstrap | RL-257 | “One the build does not compile is refused by name” | open |
| 430 | _imp.create_dynamic | D931 | “the loaders of frozen code and extensions stop by name.” | right |
| 431 | _imp.exec_dynamic | D931 | “the loaders of frozen code and extensions stop by name.” | right |
| 432 | _imp.find_frozen with withdata | D931 | “the loaders of frozen code and extensions stop by name.” | open |
| 433 | _imp.get_frozen_object | D931 | “the loaders of frozen code and extensions stop by name.” | right |
| 434 | _imp.init_frozen | D931 | “the loaders of frozen code and extensions stop by name.” | right |
| 437 | Create a built-in module absent from the native registry | RL-1033 | “a built-in module of `sys.builtin_module_names` the runtime has not written stops by name” | right |
| 438 | BytesIO exporter requested with PyBUF_READ or PyBUF_WRITE alone | D2083 | “`_io._BytesIOBuffer.__buffer__` with `PyBUF_READ` or `PyBUF_WRITE` alone, and a raw `readinto()` that keeps the view a `read()` or `read1()` handed it; each stops by name” | right |
| 440 | Implicit or computed import without io in the program closure | RL-1143 | “where a missing module of the standard library stops by name” | right |
| 441 | TextIOWrapper callback removes a required stream component | RL-1186 | “where the C reads it the program must stop by name, not crash” | right |
| 442 | Reconfigure a TextIOWrapper whose encoding disappeared | RL-1186 | “where the C reads it the program must stop by name, not crash” | right |
| 447 | Implicit or computed import without linecache in the program closure | RL-1143 | “where a missing module of the standard library stops by name” | right |
| 451 | Call unraisablehook with a traceback and a non-exception value | D955 | “stops by name … and so does a traceback given beside a value that is no exception.” | right |
| 452 | Malformed unraisablehook type with no safe reference result | D955 | “an `exc_type` that is no class stops by name (CPython 3.15.2 crashes there), and so does a traceback given beside a value” | right |
| 453 | Set a flag after replacing sys.flags with an object of a different type | RL-530 | “a `sys.flags` that is no longer the runtime's own stops by name” | right |
| 456 | the report of a SyntaxError that carries the parser's _metadata | D1368 | “Two things it cannot do exactly stop by name: … a SyntaxError that carries the parser's `_metadata`.” | right |
| 464 | object.`__delattr__` on a C++ type's object | D2591 | “For a type with a setter of its own CPython refuses the call, and the runtime keeps its stop there.” | right |
| 465 | object.`__setattr__` on a C++ type's object | D2591 | “For a type with a setter of its own CPython refuses the call, and the runtime keeps its stop there.” | right |
| 466 | Native construction unavailable for requested type | RL-220 | “`type_call` refuses (`bella: not implemented: creating an instance of the built-in type 'int'`)” | right |
| 467 | Nested refusal during class creation | RL-564 | “A layout the model does refuse is a stop by name at the class statement now” | right |
| 469 | `__text_signature__` of {key} | D2481 | “`__text_signature__` of the runtime's C++ functions stops by name” | right |
| 480 | the type of {owner}.{name}, a slot wrapper in CPython | RL-218 | “their repr and type are refused” | right |
| 482 | a unicodedata iterator or segment whose fields the program changed | RL-433 | “stop by name; any other value is walked as the C would walk it” | right |
| 485 | Implicit or computed import without warnings in the program closure | RL-1143 | “where a missing module of the standard library stops by name” | right |

## A2 · All 37 internal labels

I find **three additional runtime paths, four reachable relays, one build refusal** and 29 guards for which I found no program path. No Bella binary was run. In particular a guard surviving this read is not proof of unreachability. Runtime filenames here refer to runtime/src unless otherwise indicated.

**387, lazy typing intrinsics.** The compiler supplies the spelling, but registration can fail without an import exception. In a fresh program before any real _typing import, frontend.py 965 asks for typealias. call.cpp 3658–71 imports _typing on first demand. imports.cpp 1943–53 accepts an existing sys.modules entry. No fill_typing, hence no registration from prelude/_typing.py 8 via imports.cpp 1065–66. load_match does not handle typealias. The fallback says “the intrinsic 'typealias'”. Keep this conditional on first use, classify as a private-module interaction, and test that precondition in a future binary run. [alias.py](alias.py) printed X.

```python
import sys
sys.modules["_typing"] = sys
type X = int
print(X.__name__)
```

**415, missing repr.** [repr2.py](repr2.py) and the public [repr3.py](repr3.py) both printed `<C object` (prefix before the address). The extra class supplies the hook for class creation. types.cpp 1066–81 checks layout compatibility, not inclusion of object. B adds no solid layout. The direct allocator checks C against StringIO and its allocator (types.cpp 96–109, io.cpp 929–32). It produces Kind::StringIO, not Kind::Instance. There is no StringIO repr slot (compare cpython_names.inc and io.cpp 4146ff), no matching container in repr.cpp 228–264, no object in the MRO, and call_special at types.cpp 693 reports a miss. This reaches ops.cpp 1337. D-49 concerns **later writes**. Open a repr gap.

```python
import _io
class M(type):
    def mro(c): return [c, _io.StringIO, B]
class B:
    def __init_subclass__(cls): pass
class C(_io.StringIO, metaclass=M): pass
print(repr(_io.StringIO.__new__(C)).split(" at ")[0])
```

**481, changed lookup key.** [member.py](member.py) printed None. prelude/_ast.py exports AST, a mutable heap type (flags 22016, immutable bit clear). Its dictionary descriptor is presented with its own owner by types.cpp 4256–58, 4278ff, 128–30. GetSet defaults to null doc (runtime.hpp 121). set_type_name changes c->name at 2097. descriptor_doc at 327–335 still sees a C type and looks up member:Elsewhere.`__dict__`, absent. The generated key at cpython_names.inc 14119 uses ast.AST. Generation in one pass cannot protect a mutable key. Record this as reachable alongside 472, flag E-06's built-in-type wording for adjudication (the pin allows this heap type write). This concerns the descriptor's documentation, not a program slot.

```python
import ast
d = vars(ast.AST)["__dict__"]
ast.AST.__name__ = "Elsewhere"
print(d.__doc__)
```

**366** is an input-contract rejection by pipeline/oracle.py 121–136 before emission. [badinput.py](badinput.py) uses `x: int = "s"` then prints x, giving s. Separate build/input from internal. **392, 426, 439, 448** are reached in normal dispatch. Keep them as secondary *sites* of the named conditions, not four impossible messages or four extra program failures. [forwards.py](forwards.py) ran the following independent calls, status 0. Its first stderr line was `SystemError: deallocated BytesIO object has exported buffers`.

| Row | Minimal operation after importing the named modules | Pin | Dispatch |
|---|---|---|---|
|392| `codecs.register_error("mine",lambda e:("X",e.end))` then `"é".encode("ascii","mine")` | b'X' | _codecs.py 282→65→bytes.cpp 2983, row 221 |
|426| `gc.is_tracked(1)` | False | gc.py 171→88→imports.cpp 1893, row 237 |
|439| `io.BytesIO().getbuffer().obj.__buffer__(256)` | SystemError | _io.py 709→153→imports.cpp 1450, row 438 |
|448| `os.wait4(-1,os.WNOHANG)` | ChildProcessError with no children | posix.py 2633→487→480→posix.cpp **1302**, row 61 |

Remaining site and caller checks follow. The strongest invariants concern closed tags. The two lexer consistency checks merit weaker wording.

| Rows | Why I retained the guard |
|---|---|
|58|io.cpp 3990–4020 dispatches by nearest IO base. types.cpp 717–40, 1129ff and 1077 reject unrelated solid layouts even with custom MRO. object.hpp 2078 builds hidden fields separately from Python slots. The test checks the prefix, not slot count.|
|367, 368|call.cpp 295–312 receives EX after star packing and keyword merging (l4/operations.py 92, call_args_tuple). The other concrete caller generator.cpp 187–194 checks Kind::Tuple first and passes no keywords. An exotic mapping acts during the merge.|
|369|invoke at call.cpp 238–242 only goes here on Kind::Function. Emitted definitions, prelude functions disguised as builtins and native routines take the PyFunction or Builtin branches. No source constructor for the model's Function.|
|376|abc.cpp 80–88, 114, 147–49 takes ReferenceType from hidden_modules after native creation. imports.cpp 997–1107 separates that dict from the exported module. Changing _weakref.ReferenceType does not change it. Contrast 399.|
|389|l4/unit.py 362–390 selects the fallback before backend/cpp.py 52 emits core.cpp 1597. Literal forms and supported tuple constants have encodings. Runtime arguments do not become compiler constants.|
|391|cmath.py 666,675,687,708 pass internal arithmetic or libm error codes to 568–573. EDOM and ERANGE raise first. A converted number can choose an operand, not an arbitrary errno. A platform assumption.|
|393, 445, 449, 458|_codecs_call, _io_call, _sre_call and _tokenizer take their operation tags from the prelude call sites. imports.cpp 1428–35,1482–86,1639 installs the primitives privately. Callback results are payloads. _tokenize's _state and the scanner's _h_hold are hidden by call.cpp 2717–22 and object.hpp 1901ff. No substitute operation via a public method found. Actual tokenizer default is 1417.|
|394, 414, 446|call.cpp startup installs the memoryview prelude, then ensure_codecs (5271) and _io.open before stdio (5273–82). bytes.cpp 117–124, 2660–63,2984ff and io.cpp 34 use retained hooks, not exported attributes looked up afresh.|
|404|build.py encoded_value supplies None, booleans, integer, string and recursive tuple tags to staged.cpp 239–267. Unsupported arguments take the refusal route at build.py 749.|
|435, 436|imports.cpp 891–915 checks the outer kwds and args objects from _cfunction_o/fastcall installed in the hidden namespace at 1013. A list or dictionary supplied as an argument is inside the pack.|
|457|sizes.cpp switch through 159 handles the allocated kinds. KindCount is a sentinel. Subclass storage goes through extension, not a new tag.|
|459|tokenizer.cpp 463–501 sends callback/decode failures to the error exit, 1260–74 returns unset on ERRORTOKEN. 1380–1405 saves and restores the pending state around nested calls. No successful tuple with a pending error found.|
|460|tokenizer.cpp 1210–54,1293–1315 takes same-line offsets from token pointers and converts multiline ends separately. No independent user column argument. The implicit newline, cached line and empty trailing line make “always within” stronger than the evidence. Keep 1085 as a defensive check, reach unconfirmed.|
|462|tokenizer.cpp 199 parses the lexer's own formatting directives. A user's percent signs are data for a substitution.|
|468|types.cpp 2646–55 and 4505ff install the owner lookup on descriptors. method at 121ff and present_methods assign owner. Free builtins use another type.|
|470, 471, 473, 474|types.cpp 4150–78 converts properties only during presentation of bundled classes, filtered by CPython member kind. No user class registration path found. The getter and setter tables have 256 and 48 entries (4114,4134). native_module_create caches the module (imports.cpp 1835–48). Reimport is not repeated installation. Changing builtins.property does not replace the start binding of a prelude (core.cpp 294–301).|
|477|types.cpp 2770–77 tries an owner-specific key and then the slot name alone. tools/cpython_names.py 134 records the latter family. Even the AST rename leaves wrapper:`__repr__`. Unlike 481, there is a fallback.|
|483, 484|unicodedata.cpp 418–36 pushes pinned decomposition records for one scalar, not the input length. At 590–614 only successful compositions add skipped positions and the composite must still be a first element. Long runs of unrelated marks don't grow that chain. These are table invariants on this pin.|

An unsuccessful control using _IOBase and object.`__new__` in [repr.py](repr.py) exited 1. First stderr line was `<frozen site>:84: RuntimeWarning: Unexpected value in sys.prefix, expected .venv, got val/a236/../../.venv` (relative interpreter path). The actual TypeError says C is not a subtype of object. The StringIO allocator avoids that check.

## A3 and A4 · Samples

[sample.py](sample.py) and [samples](samples) give the draw and each original citation. Start Random(236), group each standing in TSV order by first site file, shuffle the nonempty files each round, pick one remaining row uniformly per file until full. Continue the same stream across the three standings. This favours file coverage (31, 10 and 5 files respectively). Do not extrapolate percentages.

### Later · 40 rows

33 supported as phase or facility assignments, one mixed, six requiring a different account. This is about what was assigned, including at the date of the decision. A milestone for a facility doesn't prove that a particular check still fires.

* 5, 14, 48, 53–57, 66 pass with a citation repair. RL-1147 says **most**. Add DECISIONS.md 2211 “B, phase 2 with `TextIOWrapper.reconfigure` now” and the enumerated backlog in TODO 1157–70. The bases change, ASCII85, aliased super, five constructors and failed error reporting belong to that group.
* 29, 35 map to RL-409's frame locals mapping. **43** only has a function in RL-1147. Split off class and module, cite D1294–1300 “the three inside a list, set or dict comprehension” as decided, as for 27, 52. Reconcile all three descriptions for the shared check.
* 61 names the missing resource result. 197, 207, 209, 217–218, 264 cover running async code, real threads, eager tasks and non-main-thread signals. 211 needs runtime evaluation of strings. 221–222 belong to the full codec registry, the latter on the custom encoder path. 229, 232, 234, 251, 258 are the extended buffer cases. Narrow 251 to residual exporters, since posix.py 2146–51 handles an ordinary writable view.
* 242 is precisely Plural-Forms. 255 has an explicit urllib.request dependency. 257 takes the unlisted-module route in pkgutil (also RL-1143), subject to §7:163. 273 is a socket operation, 284 subprocess child creation. 377 explicitly names S-1. 398 waits for a new pin with the fix, a concrete condition, no promised delivery date.
* **228** change to decided, D2617, Dec 25, the eighteen operations stop “before an interpreter is looked up”. §7:145 doesn't put all subinterpreter operations in concurrent.futures.
* **237, 239, 240, 241** cannot use §7:153's unlisted-module default. The ledger shows gc mapped and locked. 237 is decided by D1733 “is_tracked() stays a stop”, reaffirmed at 2619 pending measurement of untracking (also RL-1771). If kept as a dependency, name that measurement. 239–240 are decided by D1737 and RL-910, the explicit debug stops. **241** open with 454. D1819 and RL-923 describe printing and truncating, without authorizing the surrogate stop at gc.cpp 184.
* **401** change to decided like 400, D923 “stop by name”. RL-386 “Reopen if a target needs it” promises no milestone. Keep the Question 80 correction to E-02.

### Excluded · 30 rows

26 clear, one indirect, three to repair.

* 83, 88, 90, 92 are E-06 binding cases, including the actual child installed on its parent at 92 (RL-1020). 87 is E-07's other-body assignment. 89 is E-04's second built-in object. 100–103 match the four E-08 entries. 109 is unstaged source under E-01. 112–114 are the named E-05 gc queries. 118, 119, 134, 149 are E-03 debugger, profiler and audit hooks.
* 126, 158, 163, 175, 189–191, 196 are frame, opcode argument or code replacement operations under E-02. 174 depends on bytecode, but hash isn't itself named. Add D937 “hash() of such a code object (`code_hash` mixes the bytecode)”.
* **106, 108** §4:81 does not say running a function's code object with eval or exec. D937 expressly says “`exec`/`eval` of a function's code object (E-07)”. Cite that interpretation and reconcile §4, or classify decided pending reconciliation.
* **403** staged.cpp 462 has a broader type test than E-01's unstaged source text. [cases.py](cases.py) gets a code object for `compile(bytearray(b'3'),'m','eval')`. Separate run-only source from otherwise stageable input rejected for representation. §4:84 includes definition-time uses. Open the residual unless the staging contract explicitly limits them. Don't infer from “not staged” alone that “never stageable by design” was approved.

### Registered · 30 rows

I checked the child predicates as well as the register's parent wording. 29 have a matching operation (several only for a subset of inputs), one has a missing alternative.

* 302 D-10a covers all three exits. 306, 309, 311–314, 322, 330, 335 are D-33b's lock namespace, including the writes (parent §11:456). 317 D-34ad is precisely standalone _exec, distinct from reload.
* 318–320 restrict “frozen” to the bootstrap pair. 318 matches D-34ac and 319 D-34aa. **320** D-34ab says vars(module). Neither it nor the parent's list explicitly says reading `__dict__` directly. Extend the child with RL-419 or split out the second operation and cite that decision.
* 336 D-34o on Linux. 337–338 D-34n **valid extension**. 341, 348 D-34a **ordinary paths**. 346 D-34c private cache, 347 D-34b distributions. 349, 351 D-34g **existing source**, 350 D-34i **readable file**, 352 D-34h **valid source**. 356, 363 D-34e private bytecode builders. 358–359 D-34j optional base methods, distinct from the concrete override in 360. 361 D-34k **supported paths**. Put the bold restrictions in the affected rows. For unconditional refusals, account for the remainder separately or cite the parent's wider decision explicitly. A measured example with a valid file says little about error paths.

## A5 · Open inventory

[probes.py](probes.py) extracted all 30 fenced programs for classes 1–21, run in this directory with the specified interpreter, hash seed zero, -P -s. [observed](observed) gives status, output and stderr (tail for the long truncation). **All exited 0**. [passages](passages) gives the checked ranges, including both halves of each compound citation. All exist. References below are to the pinned .rst sources, using functions for builtins/functions, datamodel, executionmodel, simple_stmts for reference and other short names for library. The local PEP texts are under val/langdef/peps, not peps-clone. I searched the source index directives and body text including private names, plus the PEP texts. I rechecked the decision and review files by operation, underlying primitive, related exception and milestone, including the classes table. “Open” below means no matching disposition found, not that every observed result is required.

1. **10–11**. ModuleNotFoundError and 7. simple_stmts 801–813 and 1068–77 support the import and declaration. executionmodel 302–314 qualifies the usual builtins machinery. Neither probe binds the module's `__builtins__`. Keep open. D1943, D2003 and RL-1020 address actual bindings, including installation of a child, as does E-06.
2. **12, 379**. ForwardRef and `__class__`. annotationlib 146–57, 154–60 support the formats, allowing STRING variation. S-1 includes these compiler annotations. RL-1147 says comprehension, not lambda. RL-1809 leaves the class case open. Don't generalize the second probe to every declined entry.
3. **23**. SystemError under the 64 MiB limit. collections 603–604 specifies repetition, no particular maximum, allocation success or failure exception here. The list and str limits in RL-1284/1295 and general host constraints in D-37 do not decide this deque cap.
4. **30, 36, 409, 410**. 2, 4, 3 respectively for mapping locals, frozen globals and replacement builtins. functions 608–22 and 711–17 explicitly permit the locals. 687–89, 769–71 explicitly add frozendict globals in 3.15. 631–39 and 727–32 allow overrides but don't promise arbitrary types. executionmodel 302–314 says “this should be a dictionary or a module”. Track ChainMap as a pin extension. RL-1164/1166 concern dictionary subclass handling. E-06 doesn't exclude supplying a fresh globals argument.
5. **42**. False False. See detailed finding below. The stop misses a documented exception and a different reference result.
6. **47**. TypeError for int, also for the omitted class and 0 in cases.py. datamodel 1980–88 describes the role of cls in object.`__new__`, not a specific super allocator diagnostic. No subclassing super involved (RL-1147).
7. **62**. 1 on success. os 6380–98 describes Linux getrandom and Unix /dev/urandom, with NotImplementedError if that device is unavailable or unreadable. It gives no universal syscall-failure fallback. The probe never fails the syscall. posix.cpp 982 is the residual failure after retries, not evidence that every kernel failure has the same required response. Keep the untested failure separate.
8. **67**. TypeError. sys 1022–35 documents _getframemodulename and depth even though availability is implementation-specific. Unknown keyword handling is an ordinary call issue once provided. E-02's frame access and D-08's message latitude don't settle it.
9. **81**. SyntaxError. warnings 130–47 supports conversion to error. **Move to decided**. D1463–70, 2026-11-21, compiler warnings at each start, “the start stops by name if it meets that, and the step that honours the variable has it on its list.” D-18 ignores PYTHONWARNINGS. The guard in call.cpp around 4890 runs before the first statement. The probe sets a filter in a running program then calls compile. That's a control for the pin, no demonstration of reach at startup. Consider a substituted warnings module (RL-605) before calling it impossible.
10. **378, 381**. ForwardRef and False ForwardRef. annotationlib 250–63 documents the public call, neither mutation. No index or API entry for annotationlib._StringifierDict. In runtime/shims/annotationlib.py 779 and 816–29 the FORWARDREF namespace merges builtins then annotation globals, so an ordinary module's existing key wins (also [annotation.py](annotation.py)). The demonstrated change to that result uses the private class. Directly rebinding the module key meets E-06. No independent normal route established. **381** corrupts a Bella-only _bella table, absent on the pin. RL-1806 proposes registering the namespace difference, with wording pending, and expressly exempts private helpers absent a prohibition. Separate private-CPython and runtime-only cases.
11. **396**. LookupError. datetime 1401–10 gives the result for an ordinary astimezone, not a result when construction violates the layout assumption. See C reading below.
12. **399**. Context. contextvars 27–35 documents ContextVar on the facade. _contextvars occurs historically (whatsnew/3.9 85), no separate documented binding contract. Simply changing the facade doesn't substitute the native module's dictionary (decimal.cpp 67–69, _decimal.py 1350). Even the literal private name isn't necessary on the pin. [context.py](context.py) sets `sys.modules[contextvars.ContextVar.__module__].ContextVar = None` before importing decimal and gets Context. Check the exported module name on Bella (_contextvars.py 8) before treating this spelling as a compiled witness. It still depends on the private backing module.
13. **407**. AttributeError. functions 489–94 describes deletion if allowed. Add library/exceptions.rst on AttributeError for a failed attribute reference or assignment. No policy specific to deletion of an absent attribute of this kind of builtin found.
14. **412–413**. Direct dir and vars callbacks reported SystemError through unraisablehook. No such output for globals or locals, which doesn't establish their return values. atexit 59–67 permits registering the callbacks, no contract for frame absence. D1294's caller rule presupposes a frame.
15. **428–429**. other.py and None. datamodel 1555–57 covers co_filename, importlib 724–36 covers FrozenImporter. Neither _imp._fix_co_filename nor _imp._override_frozen_modules_for_tests is indexed as an API. E-02 retains filename metadata and gives no such mutator. The private test switch isn't promised. Track both separately.
16. **443–444**. LookupError, then 2 and bytes x followed by CR. io 1013–17 promises newline translation, not arbitrary replacement or encoder return layouts. See below. RL-1186 concerns missing components after a callback, not these wrong-typed results.
17. **450, 455**. stderr first lines `TypeError: print_exception(): Exception expected for value, int found` and `  File "a.py", line 0`, then SyntaxError. sys 438–47 describes normal excepthook input and reporting. Invalid direct argument and C fallback after traceback fails are different questions. D955 on unraisablehook, D1370 on the stream and metadata and D-28 do not decide these.
18. **454**. gc 286–89 does promise printing remaining garbage. The pin cut within a character (last prefix byte c3 then the dots). D1819 and RL-923 actually specify the 1000-byte path, not what authorizes stopping. Open with 241. Neither the byte limit nor a broken UTF-8 suffix is a manual requirement.
19. **461**. SyntaxError with text “from file”. _tokenize.TokenizerIter has no API entry. **Public path** via [token.py](token.py), with a file named `<string>` containing “from file” lines as in 19-1.py. `list(tokenize.generate_tokens(io.StringIO("(\n").readline))` raises TokenError whose `__context__` is SyntaxError with that file text. See [token.result](token.result), D947, tokenizer.cpp 1139, 1160. tokenize 23–28 expressly leaves invalid Python input undefined. Track the difference even though the public wrapper reaches it.
20. **472**. len's doc survives changing its module. datamodel 858–70 calls these attributes **read-only**, including `__module__`. Both names are documented, the successful write is a pin extension. Separate that precondition from the subsequent ordinary doc read.
21. **475–476, 478–479**. builtin_method gave 64, 0, 0, 40, 22786 and C(Generic[T]) flags 22044. datamodel 1251–62 describes the layout base, typing 1746–56 Generic. Neither promises these values. No API index contract for the five numeric dunders. Mentions e.g. PEP 697:115 and 253:906 don't specify the numbers, and PEP 800:437 notes the undocumented sizes. §6:127 doesn't list them. D2107 (Question 67) and §2/D-66 positively choose the pin's two sizes, not permission to stop. See public paths below.

### Class information and the pin

functions 1131–56 says “If *classinfo* is not a type or tuple of types and such tuples, a :exc:`TypeError` exception is raised.” It also allows unions and short-circuit success before a bad item. issubclass says “In any other case, a :exc:`TypeError` exception is raised.” For **this lone object**, no earlier success, no hooks, no type, union or tuple, both call for TypeError. Having tuple-valued `__bases__` changes none of those tests. datamodel 1251–62 documents type bases, 2999–3030 the two check hooks. Final PEP 3119:186–200 concerns those hooks, 500–521 is an open-issues alternative, “only an approximation”, about implementing Sized. PEP 252:227–35 describes class metadata and PEP 253:750 MRO. I found no published acceptance rule for this substitute.

In val/cpython-src/tree/Python-3.15.2/Objects/abstract.c 2497–2533 abstract_get_bases accepts a tuple. check_class at 2587 and the checks around 2625 and 2718 accept it as class-like. The search walks the actual class's ancestry **toward** the supplied object. It doesn't ask whether 1 belongs to any base named by p. Even with P.`__bases__` = (int,), cases.py got False, False, True for isinstance(1,p), issubclass(int,p), issubclass(p,int). Keep two results in row 42, TypeError owed and the booleans observed.

### Two C paths

I agree on the absence of a general defined result for these bad layouts. “Invalid memory read” needs qualification. A wrong struct interpretation need not cross an allocation boundary or crash. The programs above exercise safe controls only.

* Modules/_datetimemodule.c 6241–65 calls new_datetime_subclass_ex, whose subclass path at 1288–1312 calls the subclass without requiring the returned object to be a datetime. At 6957–6998 astimezone casts the result of offset subtraction, checks NULL and reads HASTZINFO, then date fields, or even replaces tzinfo using Py_SETREF. An exception is safely propagated. A non-null unrelated object can cause invalid reads **and writes**.
* Modules/_io/textio.c 1758–1804 checks replace for NULL, then treats the result as text. Native encoder selection reads PyUnicode_IS_ASCII on that assumption. On the other path an encoder may get the replacement and return the very same object. Only a **different** non-bytes result takes the TypeError check. Identity goes to PyUnicode_GET_LENGTH, invalid for a non-string. Ordinary string identity in the probe is safe. Bella's guards at io.cpp 3388 and 3412 separate precisely these two paths. A safety rationale is strong here, yet still requires an explicit standing.

### Which require an undocumented name?

By demonstrated dependency, 378, 399 and 428–429 need private implementation details, 381 is Bella's alone. Distinguish literal naming from acquiring the same object indirectly. 461 doesn't qualify. Add **476** for the demonstrated missing offsets. I found no independent public trigger for that row. The indirect pickle check (types.cpp 4052) can ask for offsets, but bootstrap_c.py 939 first asks for size, already missing for the same key. Don't put all of 21 there.

* **475** [state.py](state.py) calls `object.__getstate__(io.BytesIO().getbuffer)` and prints None (library/pickle 618–643 documents the default state). bootstrap_c.py 1053–58, 937–40 asks for itemsize even with required false. types.cpp 4040–42, 2410 needs the absent sizes entry.
* **478–479** [pattern.py](pattern.py) uses `case []` on that bound method and on C() from 21-2.py. Both take the fallback on the pin (reference/compound_stmts 988–995). frontend.py 1964, call.cpp 3613ff and prelude/match.py 38–48 read the type flags even though the user doesn't. cpython_names.inc 5170 marks getbuffer a C method, types.cpp 237 selects builtin_method, and the table has flags for builtin_function_or_method but lacks flags:builtin_method and heapflags:typing.Generic (types.cpp 2363,2369). Keep these public paths inside the review of the promise. Test the actual compiled route separately in a build window.

## A6 · Independent file sweep

Fresh seed 236, random.sample on sorted runtime/src/*.cpp then runtime/prelude/*.py. I searched rejection and termination paths, separating ordinary Python exceptions, NotImplemented as a returned value, and assertions from Bella refusals.

| File | All named stops I found | Match |
|---|---|---|
|zlib.cpp|none|—|
|posix.cpp|982 os.urandom when getrandom fails|62, wrong line|
|posix.cpp|1302 caller-supplied prefix plus “ (CPython has it; the runtime does not yet)”|448 relay, wrong line|
|slots.cpp|none|—|
|itertools.py|none|—|
|_sha3.py|64 [P2+] the buffer protocol (`__buffer__`)|232|
|_sha3.py|76 the 'string' keyword parameter of a sha3 constructor (3.15 warns of its removal)|57|

All four messages accounted for. A wider locator comparison ([loc.py](loc.py)) requires **62** posix.cpp 980→982, **448** 1150→1302, **396** datetime.cpp 2369→2365, **458, 459, 460, 461** tokenizer.cpp 1415→1417, 1403→1405, 1083→1085, 1137→1139 respectively. This tree cannot satisfy test_conformance_tables.py 125–40 as written. That's a source prediction, not a suite result.

The sweep has no general build or post-L1 guarantee. Add pipeline/build.py 298 “a chain of operators, calls or branches too long for the compiler's passes” (D759 point 7, “past it the build refuses by name”, and RL-417) as a build rejection. Separate a prelude contract failure at 251. Review L4 operations.py 214 and body.py 281–84 Unsupported paths for input reach before counting them. Unsupported IR is not automatically a program witness. Direct shim refusals **are** checked at test_conformance_tables.py 136ff. Other aliases, indirect helpers, generated diagnostics, headers, multiline/syntactically different throws, dynamically selected messages, tests without a literal stop and exits not using that exception evade one or more collectors. State the searched forms and keep build, reached program, relay and defensive guard counts separate.

## B · Verification against a234's Decisions

I compared the correction account with the current files, including changes by the third commit. [recount.py](recount.py) reads the files without importing the project. Its counts agree with the new totals. The original account's 241 clauses and second account's 81 open stops are intermediate states. This tree has 245 clauses of 73 entries and 34 rows labelled open. The latter label needs the corrections in A.

### Names · done

The site-enabled interpreter has precisely quit 97, exit 98, help 105, copyright 113, credits 114 and license 119 beyond the 157 builtins keys in CPYTHON_NAMES. All six are data definitions at those lines in builtins/constants.rst (help even has a noindex flag). All six appear as owed in names-documented.txt and in the rendered names section. Ordered names equal names-baseline.txt, 113 missing, 38 tracked, hence 75 owed. Five surplus entries remain separate. This confirms the reporting inputs and arithmetic without rerunning the compiled namespace survey.

tools/missing_names.py 190ff, 219 uses fresh site-enabled keys. test_closure_names.py 78–95 checks the difference separately and test_excluded_names.py 88ff restricts native stop expectations. No runtime policy change. conformance.md 1780–84, 1803 describe the snapshot, seven whole-module stops and sampling and give the proxy bridge to PEP 667:156 and assignment/deletion to datamodel 3320/3329. This part merits acceptance.

### Point 1 · partly done

| Requested reconciliation | Result |
|---|---|
|Comprehension dir, locals, vars|Done differently, incomplete. All three are partial with the right common guard at call.cpp 1075 and witness test_frame_locals.py 520–53. Stops 27, 43, 52 supply decisions or schedule. D-34ac/ab are correctly confined to module access. No new deviation was silently accepted. But §11's departure and open lists omit all three and the companion decided table omits locals. Add an explicit link in both views to the unregistered documented discrepancy (functions 514–15, 1243–54, 2232–41), with the scope split for 43.|
|273.1, 269.1|10–11 done in the inventory and both open tables, including direct lowering witnesses. The unit notes remain inconsistent. Remove “under E-06” as a conclusion at conformance.md 420, say the diagnostic invokes it but the declaration alone doesn't bind. Add the no-binding from-import exception at 413.|
|102.2|Partly done. Row 8 records both orders and frontend.py 1387 rejects both. RL-319 says “del self then super()”, RL-1147 and TODO.md 1165 say “after”. The new test at test_conformance_tables.py 101 actually uses the reverse order. [order.py](order.py) returns the saved proxy and prints super. Split the call-before-delete case out as open, retain the scheduled case after deletion. Include conditional/nonexecuted deletions in the uncovered predicate.|
|072.3|4 and 5 correctly distinguish a custom mro from changing bases. Keep the 2026-11-12 decision and add the phase citation for 5. Amend the unit note that same bases work to except custom mro. Row 4 has source only, not a retained direct witness.|
|Evaluator boundary|Done. Front-end lowering, source-only guards and retained tests are distinguishable. The reference programs in w165c are controls in several cases, as detailed in A5.|

### Point 2 · corrected judgments

| Item | Finding in classification.toml and dependent views |
|---|---|
|D-18a|Done. sys 1601–03 and sys_path_init 14–16 require the path. Explicit §8:181 treatment and the narrower §4 E-04 enumeration both appear.|
|D-18c|Substance done. site 166–69 covers eligible startup entries. E-04 covers site customisation, .start isn't separately named there. Add the explicit §8:181 cross-reference as for 18a.|
|D-24c|Done. Silent on choosing “None or a frame object” (signal 625–27). Lean None attributed to E-02.|
|D-24e|Done. Open on delay after scheduling, gc 134–36 and datamodel 62–66. Failure to trigger remains D-04a.|
|D-34g|Done. get_code and get_source for existing source, including concrete SourceFileLoader. importlib 441–50, 617–29, 880–84.|
|D-34h|Done. source_to_code for valid source, importlib 465–67, 481, 880–84. E-01 caveat applies to unstaged compilation.|
|D-34i|Done. get_data for a readable file, importlib 518–27, 545–48, 880–84. All three distinguish ABC access under E-04 from the concrete loader. The machinery unit and stops 349–352 link g,i,g,h respectively.|
|D-34p|Done. Public reload for reloadable Python source under E-04, importlib 147–60, 205, identifying _exec as the stopping step. D-34ad independent private _exec is separately silent and unverified.|
|D-38c|Done. Requires. datamodel 1396–98, 2432–34, 2441–67, 2618–21 give the instance class and data descriptor precedence. The specialization difference is on the reference side.|
|D-21b|Done by splitting. Standalone fallback silent. D-21f is an unverified departure with PYTHONHOME unset, adjacent pyvenv.cfg and a distinct base. sys_path_init 50–57, 75–79 and sys 530–42 versus call.cpp 2424–28. Source comparison only.|
|D-25f/k|Done. Silent on existence of a reporting frame, open on pending signal dispatch timing. signal 38–39, 50–51 and sys 440–45.|
|D-65b/g|Done. Silent and indirect on the hidden iterator reference, open on finalisation timing. compound_stmts 308–09, sys 490–92 and datamodel 62–66.|
|D-20d|Done via the permitted qualification. Low confidence. library/index 7–9 permits optional components, ssl 62–65 requires OpenSSL. The include at 17–21 is missing. These support the availability distinction, not a particular failure or fallback.|
|030.1|Done. Partial, §7:161 for definition, §§3,5 for scheduled execution. Compiled evidence beyond that schedule identified.|
|queue, ssl|Done. queue partial, one thread even where waits can handle signals. ssl later, locked source and propagated ModuleNotFoundError for _ssl are explicit, §7:155.|
|dir and vars|Done. imports.cpp 1796–99 is the namespace guard. call.cpp 1075 is the separate comprehension guard. The two module-argument departure links are correct.|

### Point 3 · dates and presentation

* Done for all six. D-15b 3.11 (PEP 686:89–92, the fix), D-34a 3.4 (importlib 762–78, 827–31), h 3.4 (465–87, conversion), i 3.3 (518–27), n 3.5 (972–83), p 3.4 (145–62, 205–08, public reload). The private helper gains no invented date.
* Done for the partial dates. D-04g 3.3 callbacks, 3.4 get_stats and 3.15 duration and candidates (gc 117–20, 334–37). D-38b/c 3.5 writable module class (datamodel 2466–67). D-26a 3.3 timed wait, 3.5 recomputed retry (signal 711–16), with the elapsed control distinguished from the register observation. D-67a 3.7 all-code conversion. D-68a–e and D-71a–c 3.12 inlining. D-68d adds 3.12 alias scopes and e 3.14 annotation scopes (executionmodel 233–42). None purports to date the bug. 74 clauses have at least a component date.
* Done differently and reasonably. The register keeps its original dates. render_conformance.py 91–95, 232–39 validates their inclusion and derives both displays from the fuller clause data. The example subject and selected citations are labelled. The four kinds and mixed parent grouping are defined, plus availability versus promise. I count 14 requires, 79 open, 111 silent, 41 departs. Every departure has version, section and a since cell, sometimes “not found”. D-68d/e explicitly distinguish pin 900 measured from compiled 70/37 inferred. The remaining publication issues are listed in C.

### Point 4 · tests and checks

Static review only. No suite, generator, linter or compiled test invoked.

* Done. test_conformance_tables.py 40–90 has fixed expectations for judgments, dates, three map counts, changed links, unit labels and summary examples. 415 language units (293 supported, 36 later, 35 excluded, 31 partial, 20 background) and 510 library units (199 present, 197 absent, 94 partial, 19 not applicable, one later) agree. 91ff holds lowering examples. 153ff checks named stops, 170ff specific stop-to-clause links and mismatches, 203ff decision evidence, 226ff counts and 436ff links including the changed D-38c expectation. The coverage test at 107ff is useful, but the **current data fail its location predicate** at A6's seven sites. Repair data, keep the test.
* Done. Required cells checked at renderer 214–27 and tests 247ff. 254ff exercises prose “Added” and table IDs, CRLF and outer bytes, repeat rendering and unchanged register bytes. 283ff uses future D-78 and D-79, 320ff checks publication, 342ff the explain command. w165b line 296 tracks the separate old lint inventory problem. No reason to weaken its test.
* Done conditionally. Makefile 109 runs --check. Renderer 540–94, 605–06 checks release inputs only with BELLA_LANGDEF, as does the test at 470ff. This is sensible for an external snapshot, but a default clean check gives **no** assurance on citations. Make the release documentation check set the variable and require the inputs, or expose a distinct required reference check and state when skipped. Clause quotes are compared, open ranges and name locators get bounds checks only. Pin the new examples for 8 and 43 by predicate, and test that the unit notes agree with the two E-06 splits. A whole-unit count alone won't detect the contradiction.

## C · Reader's view

**The two lists answer different questions.** The 41 departures are explicitly limited to registered clauses (§11:255). Good. The comparison legend (§11:344 and conformance.md 1526) distinguishes documentary latitude from silence. But the preceding §10 says the register is the only permission to differ. The “Known stops” heading under that register and its opening text (§11:301–303, companion 1377–79) never actually say these are implementation gaps carrying no permission. The second account at line 140 did. The current categorical “These 34 ... fall within” and “No ... recorded decision” are false for at least 381 and 81 respectively. Nor does an instruction to stop on a bad native layout turn the pin's undefined result into a language requirement.

I would put this directly above the summary in **both** views, with the counts regenerated after A.

> An open stop is a known implementation gap in a promised operation. It grants no exception to the specification. Only the author’s register records accepted deviations. We list unresolved scope questions, private interfaces and CPython-only observations separately. A decision to issue a diagnostic does not by itself change the promise.

Use “Unresolved scope” for questions awaiting a ruling. Keep “Open” in the clause legend qualified as “documents allow a choice”. Update docs/conformance/README.md 22–30 too. It still defines unclassified and omits the new decided and internal standings.

### Labels to change in the generated views

* §11:220–251 and companion 11. The legend defines supported as promised, present as available. Those are orthogonal. Use “Promised” in language rows, “Available” for library availability, and put an adjacent linked stop count or condition on each affected unit. Don't simply demote a promise on evidence of a defect. The **direct intersection** is 269.1 and 273.1 labelled supported, function/globals labelled present. Correct the first two as in B. Mark function/globals partial and name 412 at companion 551. Add 413 to locals, dir and vars, which already say partial. Update built-in function totals.
* For 037.1 annotations (55) point to 12 and 379. For 102.2 (177) show both orders, for 072.3 both guards. Point 278.1/280.1 to staged namespace limits 30, 36, 409–410. Link both isinstance and issubclass to 42, whose primary unit is only one of them. Include GC reporting under gc as well as sys. Refresh the datetime module's 2369 pointer at 639 along with row 396. Keep annotationlib's guard locator synchronized with imports.cpp 574. The companion's statement at 1420 that all 99 decisions are exact needs the A1 corrections.
* A zero in the Compound statements, Data model or PEP typing/annotations row means no open condition **assigned primarily there**. It cannot certify annotation handling or class metadata. Label the column “Open conditions assigned here”. Distinguish units, unique conditions, sites, classes and links. The 34 are inventory rows grouped into 21 questions in w165c. Counts per PEP use 233 retained numbers (11+111+62+19+30), with set-asides disclosed. They aren't coverage of every normative sentence. Neither 41 nor 34 is an all-program failure count. Keep the names snapshot qualifications at 1780 and 1803. Make the seven built-in **roles** versus six distinct names explicit (help appears twice).
* “Use” should read “Files matching pattern (stdlib/packages)”. Say **694/904 files searched**, the worker's denominators at w165c:33, with tests excluded, comments and strings included, dynamic uses missed and overlapping matches. 444's 121/0 counts IncrementalEncoder base mentions, not 121 broken writes. 0/0 for 479 misses the public match case. No source-pattern census measures how often the guard fires. Keep controls and paired runs separate.
* Replace “Measured on” (§11:257, 348 and companion 1530) with “Reference version”. Show evidence status directly in the short view, especially D-21f (document against source, only unverified departure), D-34ad, D-65b and D-68d/e. The latter two have a pin measurement but only a Bella inference. An explanation of unverified does little where the table omits the relation. Keep the existing scope-specific dates and examples.

### Size and placement

The generated insertion spans dialect-spec.md **214–424, 211 lines with markers, 209 interior lines, 62,747 bytes with markers**, 9,457 whitespace-separated words including table syntax. The longest interior line is 928 characters. The author table starts at 426. This is too long to precede the register it describes. The 1,808-line companion is the place to filter and compare evidence. I would keep the pin, hierarchy, definitions, a short count table with denominators, the warning about gaps and links to the register and companion in about 20–30 lines. Move the detailed chapter table, 41 clause comparisons, wide stop table with patterns and witnesses and 73-entry comparison index to the companion, reusing existing detail there. Preserve the author table and all bytes outside the markers. Change tests that currently require full duplicated lists to check summary counts and destinations plus completeness of the detailed lists.

## Disposition and changes to lift the holds

These are data and presentation repairs. No implementation change, new exclusion or acceptance of a deviation is implied.

* **A · hold.** Apply A1's split of 28/34, reopen 371, 408/411, 427 and 432 to the extent specified there, replace 388 and narrow the labels in A1. Separate 366 and relays 392/426/439/448. Replace the unreachability assertions on 387/415/481 with the A2 paths. Apply A3's phase evidence to 5, 14, 48, 53–57, 66, split 43, narrow 251 and reclassify 228, 237, 239–241, 401. Repair 106/108, 174 and 403, qualify 318–320, 337–338, 341, 348–352 and 361 exactly as in A4. Move 81 to decided. Separate 378/399/428/429/476, runtime-only 381 and the pin-only outcomes of 410/461/472 from proved language obligations. Keep 42's two answers, qualify 396/443/444 and attach the public paths to 461/475/478/479. Retain the A5 evidence limits on the other rows. Apply the seven A6 locator changes and account for build.py 298 (RL-417, D759 point 7) in a build category. Publish the selection bounds. Recount after splits.
* **B · hold.** Accept the names, corrected clause judgments and dates. Finish point 1 on 27/43/52, 10/11, 8 and 4/5 with the exact unit notes, dispositions and links above. Add §8:181 to D-18c. Complete point 3's evidence labels per C. Restore site coverage with A6's data fixes, assert both sides of the splits and ensure a reference-backed documentation check as specified in point 4. Retain the corrected counts as regression checks updated for the new dispositions.
* **C · hold.** Replace the introductions at §11:301–303 and companion 1377–79 with the gap statement, separate the unresolved and tracked groups, repair the specific unit rows, headers, counts and evidence labels above, and shorten the insertion as described. Keep the full comparisons and witnesses accessible from the summary. Regenerate both views together from the corrected data.

**A — hold · B — hold · C — hold**
