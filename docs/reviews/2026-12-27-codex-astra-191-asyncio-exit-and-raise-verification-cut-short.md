# A191 conformance review of 3f6f6cdb

Read CLAUDE.md first. Offline review using the pinned local CPython and GCC 16.2.1. Initial free space 123 GiB. Using private source copies under this directory to confine even the wrappers' build caches here. No CI query.

## A191-1 · Blocking regression in throw normalization

**p/owner.py** creates an exception class local to a factory. Start's constructor raises its instance. On restart the metaclass rejects that instance and construction returns a KeyError. Detaching the Future runs Watch.__del__, which collects and reports whether a weak reference to the class is live. Both legs start with these lines.

```
check Temporary False
check Temporary True
make Temporary
detach True
```

| CPython, exit 0 | HEAD, SIGABRT (-6, shell 134) |
|---|---|
| after True | after False |
| make KeyError | std::logic_error on stderr |
| caught KeyError | |
| end True | |

The lost owner is **the type**, independent of the repaired traceback. generator.cpp 205–230 writes a borrowed typ from failure. Returning a different constructed value releases failure on the way out. Neither the incoming Start argument nor the returned KeyError owns Temporary. The caller still needs it after decref of the Future at 833–834. By then collection has removed the class. In CPython, errors.c 420–475 normalizes an owned triple and Modules/_asynciomodule.c 1943–1973 retains the type over Py_CLEAR, until errors.c 60–99 consumes it. Keep an owned normalized type through restore in both users of normalize_throw, including any destructor that runs on helper return. Keeping the old exception alive longer would itself alter finalization. Retain the weakref and the detachment check in a regression test.

## Source checks and method

Paths in this report are relative to val/a191 unless repository paths are given. logs/change is git show HEAD. h uses HEAD, b uses all four runtime sources from 2601c1d3 (HEAD~1), m takes only core.cpp and call.cpp from there. No changed pipeline code beyond tests. Private trees seeded with the keyed member and Python unit caches, no old executables. Shared val/slots.py via a symlink, original wrappers. env sets the seed, disables bytecode and core dumps, redirects temporary files and gates builds on disk space. run.py records JSON lines of row, return code (negative for signals), stdout and stderr class/stop markers. r is PYTHONHASHSEED=0 .venv/bin/python -P -s, h and b the executables from BELLA_ORACLE=off .venv/bin/python val/wbuild.py TAG. No matching on built-in error text.

### Shutdown model

Python/pylifecycle.c 2480, 2484, 1929–1991 and interpreter clear give the collection before module teardown, one after removal and restoring builtins, one after clearing surviving modules in reverse order then sys and builtins, and a last one after thread clear. Modules/_asynciomodule.c 4207–4276 visits the types, package, helpers, exception classes, both registries, type cache and keyword tuple. Clear drops those plus thread loop/task, free calls clear. The module and its functions can themselves keep these edges reachable. Bella's runtime/src/call.cpp 4667–4732 instead keeps native state, tries the non-eager caches just after the second collection and again after the last sys clear. Thread state and the eager set (up to two clears) have separate lifetimes.

runtime/src/asyncio.cpp 1283–1304 visits each counted cache edge, including duplicates. object.hpp 4089, 4413ff preserves duplicate child counts, restores the trial counts before returning, then asyncio puts back one count per discounted edge before calling finalize_garbage. The walk calls no Python. A normal return therefore restores all counts before callbacks. The finalizer pass holds each object and skips finalized and unlisted entries, with nested collection blocked. Allocation failure during the trial has no scope guard for restoring the discounted counts. This is a source caveat, not a reproduced error.

This pass differs from refmodel/objects.py 1256–1300, refmodel/collector.py 42–121, 214ff and object.hpp 4632–4775. The model rejects a zero-count root (possible after discounting a sole owner), and a full collection processes weakrefs first, checks resurrection and clears garbage. Here there is only trial, finalization and unlisting. D-04 allows ordering variation but retains the weakref-before-finalizer sequence. D-07 allows differences in callback presence and ordering, with a floor on available names and the same set of finalized objects. D-19 expressly excludes program objects held only by module state.

### Exception paths

* Python/errors.c 33–100 and 152–241 validate the requested class, ask only for exception-instance values, then normalize once when needed. None gives zero arguments, a tuple supplies positional arguments, another value supplies one. A failed check escapes directly. A construction failure gets a note, with repr fallback and then %S, and the original failure survives a failed conversion or add_note. On success the current handled exception is fetched after user code, the cycle back to the new value is cut and the actual type and traceback are restored. Bella uses generator.cpp 187–202, 775–810 and core.cpp 1541–1575. No second metaclass check at restore.
* errors.c 388–497 restarts with the raised triple on a failed check or construction, keeping the previous traceback only if the replacement has none. Depth 32 substitutes RecursionError. Bella's loop has this substitution but no CPython recursion headroom increment or fatal backstop at 34. An ordinary built-in RecursionError passes the next check. PyErr_Restore may call the type again on mismatch, with no restart. Objects/genobject.c 546ff and Modules/_asynciomodule.c 1908ff validate first. FutureIter clears its Future between normalization and restore.
* Ownership audit. The arguments own the incoming triple. The saved traceback in both Bella callers spans normalization, detach and restore. The local failure owns the replacement during the next check or call. A returned Ref takes over before failure dies. The old traceback is separately retained, including across clearing the exception's own field. The Future receiver owns the stored exception and cannot be reinitialized. Cancellation and message temporaries survive the call, the state owns the classes, and the caught PyError keeps the original failure through repr, conversion, dropping the repr result and adding the note. The actual class is borrowed via the value. Unlike C's owned type across detach, this relies on the instance retaining its class. Also errors.c 427–449 remembers inclass before calling the hook, whereas generator.cpp rereads it on success. Bella refuses ordinary __class__ assignment (types.cpp 2009). This distinction matters if that restriction changes.
* Python/ceval.h do_raise 539–606 takes or builds the value, validates it, constructs and attaches any explicit cause and suppression, then uses the originally requested type. core.cpp 1712–1749 has both the local and escaping callers using normalize_raise. Same-class exact type shortcuts the test. The statement's real throw on the slow path chains once. Bare reraise uses core.cpp 1577–1583. sysmodule.c 920 uses SystemExit as requested class. call.cpp 2334–2346 keeps tuple identity and otherwise goes through SetObject, so an already suitable subclass need not be wrapped.

## Interim results

* logs/tests reached 100% (49 passed, two x's, wrapper exit 0). The default -q is doubled by pyproject.toml. run.py stages produced 450/450 pairs, with 378 exact and 72 reversing only the last cycle marker relative to the intact call. All 18 uncaught rows invoke sys.excepthook and exit 1. Others exit 0. No stderr. Atexit, main, sys, builtins, math, four generations of freshly made self-cycles, thread clear and the last sys clear each have destructor and weak variants. Plus the uncaught hook and the unraisable hook for a failing atexit callback and for a failing destructor in the first collection. For each placement the 15 accelerator functions plus pending Future.result, completed Task.result and FutureIter.send are selected by argument. The callback in main weak itself roots globals through gc.garbage, so those 18 pairs are silent after end. mainweak.py adds a sys reference to the module to force explicit clearing.
* logs/note.h and restart.h match all 180 and 20 lines. At limits 1, 2, 31, 32, 33 the counts are 1, 2, 31, 32, 32, respectively, and the last delivers RecursionError. The 24 invalid-state rows include a failed second Task step. Bad %S leaves the original failure without a note.

## Inventory of exception class selection

I scanned runtime/src for native raise, throw PyError, chain and restore sites and runtime/prelude for nonconstant raise targets, then checked against the pinned C calls, including indirect calls via errors.c. Line numbers below are in this tree.

| Route | C site and metaclass decision | Bella path and observability |
|---|---|---|
| Resume into a suspended handler | Objects/genobject.c 277 calls Python/errors.c 746–760. With a handled exception in **that frame** there is a SetObject on the actual class, so yes. | generator.cpp 963 calls raise directly. A check can log, substitute or raise. The normalization check on a three-argument throw is separate and runs in the caller. |
| Warnings promoted to errors | Python/_warnings.c 824–836, 862. Yes on the actual category for an existing warning, or the requested category for one just made, if the value is an exception. | _warnings.py 595–615 raises the value. Goes through statement normalization for its own class, loses the requested class after redirection. |
| JSON scanner | Modules/_json.c 425–439. Yes for the class fetched from json.decoder before the call, if the value is an exception. | json.cpp 144–149 via _json.py 88–91 has the same loss. |
| Codec handlers | Python/codecs.c 780 strict, 1309 and 1390 surrogatepass encode/decode, 1440 and 1478 surrogateescape encode/decode. Yes on the input's actual class. | _codecs.py 491, 575/582, 598/615, 630, 645 now get this through the raise statement. |
| Future, Task | Modules/_asynciomodule.c 750 and 987 use the cached cancellation class and the actual stored class respectively. Yes on an exception. 638, 660, 671, 765, 970, 1013, 1026 and Format at 3077 use the cached invalid-state class on text. No check on text, including when the constructor gives back an unrelated exception. | asyncio.cpp 168, 183, 191 and 1115 now route through the common operation. The cache can be replaced at import. |
| sys.exit | Python/sysmodule.c 920 uses the fixed SystemExit. An exception status gets IsSubclass with SystemExit as second argument, so the subclass's metaclass is not called. | call.cpp 2334ff. Tuples cannot themselves be exception instances here. |
| Explicit raise and bare raise | Python/ceval.h 523–606 asks on the requested class for explicit forms. Bare uses SetRaisedException with no check. | core.cpp 1712ff and 1577ff. A cause class is called but not raised separately. |
| Direct injection and generator return | Objects/genobject.c 546–594, 787ff and Modules/_asynciomodule.c 1908ff. NormalizeException can ask on a class plus instance. Restore and SetRaisedException do not ask, and returning a StopIteration subclass object is still returning a value. | generator.cpp 205–258, 814ff, 174–179, asyncio.cpp 456, 475. These are not additional SetObject sites. |

For the two prelude omissions the smallest exact repair is one private prelude primitive forwarding **both** objects to raise_exception_object. Use the existing category and message at the error action after filtering. Bind the decoder class once before constructing, then pass that same binding and the result. Preserve the initial call and its errors, with no second attribute lookup, Python issubclass imitation or extra raise of the normalized value. This also handles a non-exception return via CreateException. No repair made.
