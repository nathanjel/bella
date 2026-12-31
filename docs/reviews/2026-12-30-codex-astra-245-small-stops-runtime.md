# A245 · Closing review of w174

Range `03a55e47..a9de4dfd`. I read CLAUDE.md, the review log's classification, the commit, the account and fixtures. Offline, pinned CPython 3.15.2. No nightly query, suite or corpus. Review scripts, cache and evidence are local to this directory. `env.sh` sets seed 0, the oracle off, core size zero, no bytecode writes and the temporary directory. For wbuild only, `config/sitecustomize.py` points pipeline.build.BUILD here. Existing content-addressed runtime and prelude files are read through local symlinks. No change to compiler or runtime code, flags or slot acquisition.

## Initial source checks

The argument failures in Objects/typeobject.c:10513 precede static-base allocation checks. runtime/src/super.cpp sends only the old refusal edge through types.cpp:96. For the frame-module call the count check precedes the name test and depth conversion. Python/getargs.c distinguishes a keyword-only excess. The two ordinary checks are still present. I compare diagnostic wording as extra evidence even where D-08 exempts built-in exception text.

## 1 and 2 · args12.py

The default run had 76 identical stdout lines, empty stderr and status 0. The surrogate variant added one more matching row. The 37 super calls include extra positional and keyword arguments, keyword-only cls, actual super, a disguised non-type, an instance with a raising metaclass name, a renamed class, a union and a generic alias. No spurious comparison, representation, subclass or name hook. Both temporary keyword values were finalized before the corresponding handler. CPython's S(super) succeeds and allocates S. Bella still refuses the declaration before the allocation with exit 70. This is separate storage and binding work outside the wrapper's three errors, allowed to remain.

Of 35 frame-module calls before the finalizers, only the valid depth uses the supplied index hook. Count failures win even with several keywords. The suggestions and quoting agree for case, edit-distance boundaries, non-ASCII, embedded NUL, tab, newline, apostrophe and 300 characters. Python/getargs.c:2254 compares Unicode contents, then :1576 checks tuple membership and formats the key on failure. The separate pre-dispatch limit for keyword subclasses is recorded below.

## 7 · Imports in the same binary

The stderr transcripts are `args12.{one,many,nested,changed}.ccerr`. Each has exactly one line starting with `bella: not implemented: importing`, then the qualified name. The directory ends in `a245/one`, `a245/many and 2 more`, `a245/reg/subns`, or `a245/added/dynns and 1 more` respectively. Each ends in `has no __init__.py: add an empty one; a package spread over several directories is not supported yet)`. CPython reaches “after” and exits 0. Bella prints “before” and exits 70 before “after”. The regular parent's initializer runs first in the nested case. The regular-only, skipped and sys.modules-hit cases agree through exit 0, including the parent's absolute __file__ and __spec__.origin.

The diff in closed_world.py retains the first winning search branch, records unique resolved directories for a namespace only and still breaks at the same place. A regular parent supplies its own directory. build.py:1006 still uses str(origin or path) when path exists, with unchanged kind, body and package flag. The closure lock is only read. No serialization or lock-writing code changed. In imports.cpp the changed-path search still lets a file win over portions and tests for a missing program directory first. It counts portion hits on that path, whereas the build table deduplicates resolved directories. The namespace branch throws before returning an origin as a file.

`grep -rn "a namespace package" pipeline tools conformance docs` found no live test holding the obsolete words. The F48 changed-path prefix is updated. The literal “(step 3b)” diagnostic remains in the historical 2026-11-04-sonnet-swarm-compiled-imports-super-metaclasses.md:277 and a still-valid prefix in 2026-11-04-10-gemini-4-argon-high-compiled-imports-super-metaclasses.md:293, both under docs/reviews. The closed_world.py field comment still notes step 3b. The distinct discovery refusal is untouched.

## 3 · A newly returned AttributeError loses the supplied name

`attrs34.py attrs` compares 175 rows, four prelude functions (binascii.crc32, hexlify, b2a_base64 and a2b_base32) and len as control. Both runs exit 0. AttributeError, obj, the message, ordinary set and del statements and release of the temporary assigned value agree. Fifteen differences concern only identity of equal exact strings, permitted by D-03. Ten change the type of the structured field. Eight of those reach the newly repaired path.

```python
import binascii
class Name(str): pass
key = Name("new")
try:
    object.__delattr__(binascii.crc32, key)
except AttributeError as ex:
    print(type(ex.name).__name__, ex.name is key, ex.obj is binascii.crc32)
```

CPython gives `Name True True`. The compiled rows for this shape give `str False True` (attrs34.attrs.ccout lines 32–33, also f.__delattr__). A direct delattr(f, key) is correct on line 31. The probe's Name also has __str__ and __format__, neither called. An ordinary str subclass suffices. Section 2 expressly covers AttributeError.name, and D-03 does not permit the type change.

Objects/object.c around 2070 sets the context from the supplied name. runtime/src/types.cpp:1982 passes only the interned key to delattr, which gives that key twice to delattr_given (ops.cpp:2056). The intern operation predates w174. What **this step** introduced at ops.cpp:2050–53 is the wrong observable field on a prelude-function deletion that used to stop. b_delattr already separates the lookup key and the supplied name at call.cpp:1046. The wrapper can do the same without another test. No new issue found in the pre-existing store path.

## 4 · Invalid exception display changes effects

`attrs34.py real` sends 21 values to each hook, including a real traceback as argument 3 on the second pass. Status 0, return None and all 42 lines of actual stderr match. `bulk` repeats them on a recording stream. Both differ on stdout for Spy. Suppressed stderr makes no calls on either side. Detailed transcripts are in `attrs34.MODE.{pyout,ccout}`. These are step findings on the newly handled side of call.cpp:1695, including where the new code reuses an older helper.

* **One missing write lookup.** With None, Lib/traceback.py:1725 calls print with an empty end. Python/bltinmodule.c:2373,2384 and Objects/fileobject.c:107 look up write twice. On `switch`, CPython gets writer 0, writes “NoneType: None” plus newline, drops writer then result, gets writer 1 and writes the empty string. Bella calls writer 0 twice, then drops both results and the writer. A property that returns a different destination each time can send the second write elsewhere. ErrSink::write at call.cpp:3834 caches the bound object.
* **Reversed destruction.** Even on the three-piece fallback for an ordinary invalid value, ErrSink::raw releases each call's result before its writer. CPython drops the writer first. In `spy` a metaclass property returns a temporary Label whose __format__ returns a temporary Word (a str subclass). CPython logs class, name, format, drop name, drop word. Bella logs class, name, format, drop word, drop name. call.cpp:4492 discards the formatting result while the input Ref is still live. The same reversal occurs with the real stderr. These are acyclic finalizers, covered by section 2. Getter failures, bad format results, stderr redirection, a failed first None write and failed flush were also exercised.
* **A supplied traceback printer is bypassed.** Python/pythonrun.c:1152–1178 fetches traceback._print_exception_bltin, checks callability, calls it with value alone and returns on success. A lookup or call failure falls back to the C diagnostic. In `trace`, sys.modules["traceback"] is a program object with a property returning a method. CPython logs only fetch, show, drop hook on every call. Bella never fetches it and proceeds to write. In `missing`, `noncall` and `broken`, CPython attempts the fetch and, for broken, the call, then falls back even for None. Bella treats any non-None module as the normal printer (call.cpp:4465,4481). The None module case itself selects the right fallback. This replacement via sys.modules needs no custom finder. The separate `path` stress case changes sys.meta_path and is excluded by E-04. D-28 covers hints and colour, not any of these effects.

A fake exception with a raising __traceback__ getter (`noproxy`) falls back after the getter. A fake with a successfully read __traceback__, even None (`proxy`), still exits 70. CPython in this example runs __str__ before falling back. This is a genuine remaining subset of the old refusal. It enters TracebackException construction, including arbitrary exception attributes, chaining and formatting (Lib/traceback.py:145–177,1157–1250). I consider leaving this **named** stop within the small-exact-repair remit, as with subclass allocation in item 1. It is not full proxy support. Likewise the missing/unwritable stream address-dump refusals remain visible in the source. None of those limits explains the mismatches above.

## 5 · First operand and D-80

In `walk56.py walk`, 80 rows exit 0 on both legs. Only pair7, m01, m05, bad-2 and info-first differ, exactly at the D-80 leaf. Both evaluators match all 80 reference rows. I used the requested rule and test_class_information.py, without assuming any further deviation. The ten earlier pairs are first. F is a read of the outer first operand, B a nested one's read, S a second-operand read. E1 and E2 denote the argument 1 and argument 2 TypeErrors respectively.

| Pair | CPython in order | Compiled in order |
|---|---|---|
| empty | F F False | F F False |
| base | F F True | F F True |
| indirect | F F B True | F F B True |
| list | F E1 | F E1 |
| raising | F LookupError | F LookupError |
| hook | hook True | hook True |
| empty classinfo tuple | False | False |
| bad second | F S F False | F E2 |
| bad both | F E1 | F E1 |
| tuple of str and int | F F F F True | F F F F True |

Objects/abstract.c:2497–2600,2712–2808 and call.cpp:856–944 agree on early identity for an exact class target, tuples, unions and special checks before fallback. Two real classes use the MRO. A real first operand with metaclass property and invalid second gets one metaclass read before D-80. A non-tuple property gives E1 and a KeyError escapes. Real first against int or itself gets zero such reads. With a non-class first and metaclass target, the reads are F, meta, F before the walk reaches target identity. Invalid target bases or a raising target end at F, meta. As an intermediate node that class's property is read during the walk.

optional_getattr masks AttributeError, and non-tuples are absent. Validation releases each tuple, then the walk reads again. Tested changing getters, temporary sole owners, tuple subclasses whose sequence methods raise, repeated and nested alternatives, failing later getters, aliases, fallback through __getattr__, and short circuits. No __eq__ calls. The delT and child finalizers match in order. Ref's swap assignment (object.hpp:521) releases the previous tuple after evaluating the new read, as Py_XSETREF does.

**Stack.** Both legs returned True through 120,000 single links and through 120,000 forks with a successful first branch. A stateful single-edge cycle terminated on read 40,001 on both. A permanent single-edge self-loop timed out on both (one second, 124). Both implementations loop iteratively there, so no increasing stack and no promised RecursionError. The self-cycle with two bases, the two-node cycle with a fork, and a getter recursively calling issubclass all raised catchable RecursionError and then completed a successful call, exit 0. No native crash. Every recursive descent in the new walk is preceded by check_native_stack. runtime.hpp:1358 and core.cpp:1092–1107,1256 reserve up to 192 KiB below that soft limit and raise there. I see no unguarded growing recursion in this walk on the measured Linux stack. The general guard relies on a known stack bound. D-17 allows the native cutoff to differ in depth.

## 6 · No frame

All 30 exit modes matched both streams and status. Five variants of the registration sequence include early SystemExit, a replaced main, an uncaught error, manual invocation with a live frame, and normal shutdown. The plain direct registrations give only dir then vars on stderr with SystemError('frame does not exist'), status 0. With a custom unraisablehook the exception has no traceback, the reported object is None and the callback text names the actual registered function. globals and locals give None to the sentinel, whose true, false and raising comparisons and finalizers all agree. During manual invocation the module dict and list appear instead.

The other 24 runs use each builtin under a C callable iterator as the stream flush callback, with normal, substituted, invalid, deleted and None main entries, plus SystemExit. Before shutdown I saw the original dict (marker 29), replacement dict (17) or sorted keys including marker for dir, as appropriate. Bad main entries suppress the comparison on that flush. The flush machinery swallows the error, so the exact import exceptions there were checked by source. At shutdown globals/locals give None, vars/dir fail and the failed final flush produces 120, even over SystemExit(4).

Python/bltinmodule.c:1356,2024,2778, Objects/object.c:2195 and Python/ceval.c:2711,2762 distinguish a missing frame from a running main as implemented. Python/pystate.c:1236 and errors.c:1173 require an exact module, ModuleNotFoundError for absent/None and ImportError otherwise, with name __main__. The flag is cleared before pre-finalization and on exit from the uncaught hook. Modules/main.c:733 sets it before the first signal check, Bella just after, before any program code installs handlers. I found no program-visible semantic failure here. The cost condition fails below.

## Ordinary paths and object evidence

I recomputed the call.cpp member keys from both revisions with the build's headers, flags and compiler identity. Both objects existed (GCC 16.2.1, x86-64, -O2). All eight listings in val/w174-disassembly.txt were present verbatim in fresh objdump output. `assembly.py` and `assembly.log` compare relative instruction positions, opcodes, operands and branch labels. Data and cold relocations move. The four instruction sequences agree, including padding. Reading the actual branches gives the following counts, counting a call or tail jump once and adding the shown helper separately.

| Path | Before | After |
|---|---:|---:|
| object_recursive_isinstance / real_isinstance, complete | 185 / 82 | 185 / 82 |
| object_issubclass / real_issubclass, complete | 173 / 16 | 173 / 16 |
| isinstance(1, int) | 23 | 23 |
| isinstance of a proper subclass instance | 32 + 25 | 32 + 25 |
| issubclass(C, C) | 30 | 30 |
| issubclass(C, D), distinct ordinary classes | 29 + 15 | 29 + 15 |

The two dispatchers are unchanged. real_issubclass still tests both class tags first and tail-jumps to is_subclass. The new validation and recursion stay on the cold edges. super_new_m has the original success path (37 instructions). ops.cpp deletes the last special case. The keyword and invalid-value helpers reuse earlier checks. For _getframemodulename GCC hoists the kwnames pointer load (after 0x113c1, before 0x1163b only on the keyword arm), but drops more setup. Through clipped_index the no-argument path goes 22 to 18 and valid keyword 33 to 28. No new source-level load, branch or call is needed there. b_globals moves argument-error construction off the success path. The hot null test in frame_locals was already there. The run_program flag is read by the new helper only without a frame. Normal start/finish replaces the two stack booleans and two tests with setting, testing and clearing one flag. The main routine's static count is indeed 3630 to 3601, which alone cannot prove a particular path's cost.

**Item 6 adds one executed jump in a class body.** For example, `class C: names = tuple(locals())` takes the nonoptimized, f->ns set branch in frame_locals at call.cpp:1130. See runtime.hpp:1141, pipeline/l4/frames.py:154, pipeline/backend/cpp.py:265 and generated walk56-a245.cpp:754. The account's 31/31 follows the fall-through when f->ns is unset and module->locals is set. The class body instead takes the first jne. I counted the path in the two keyed objects, with no additional build. See `frames.py`, `frames.log` and the relocation-bearing `call-*.asm`.

| Class namespace, inclusive hex addresses | Executed instructions |
|---|---:|
| 456d4afd8264916c · 170a0–170f4, 17107–1713b | 17 + 10 = 27 |
| 3de1020cd41a48c1 · 20a10–20a64, 20aac–20acc, 20a97–20aab | 17 + 7 + 4 = 28 |

Both call incref once. GCC split the return blocks and added `jmp 20a97` at 20acc on the class path. No new predicate in the C++ is required for this regression. It affects locals(), vars() and dir() without arguments in class bodies. I applied the stated per-path instruction criterion, even for this one unconditional jump.

## Runs

Three calls to `.venv/bin/python val/wbuild.py a245 val/a245/PROBE.py`, one each for args12, attrs34 and walk56. Each had 87 GiB available on df -h beforehand and each succeeded. Existing encoding units were also reused via local links. The directory uses about 295 MiB. `run.sh` records status and the two streams separately for the seed-0 pinned `.venv/bin/python -P -s` and the compiled executable. The permanent loop had its own one-second timeout. `evals.sh` uses `.venv/bin/python -P pipeline/l1/run.py` and its L2 counterpart on six selected modes. L2 agrees throughout, L1 except in attrs (exact string identity under D-03 and the older timing issue below). No tracked edits. The object comparison is by inspection and counting, without tracing.

## Outside this review

* `sys._getframemodulename(**{type("K",(str,),{})("dept"):0})` raises TypeError on CPython, compiled stops at the older keyword-subclass check in call_ex (70).
* `setattr(binascii.crc32,type("N",(str,),{})("x"),1)` raises AttributeError on CPython, compiled stops in the older refuse_subclass_name_store check (70).
* `object.__delattr__(len,type("N",(str,),{})("x"))` gives AttributeError.name of type N on CPython, str compiled, already so for this native builtin.
* With Watch.__del__ appending to a list, `try: binascii.crc32.x = Watch("x")` then print the list in except AttributeError. CPython, L2 and compiled have the drop already, L1 still has [].

## Closing decisions

| Item | Verdict | What closes a hold |
|---|---|---|
| 1 · super.__new__ | **accept** | |
| 2 · sys._getframemodulename | **accept** | |
| 3 · builtin attributes | **hold** | In object_delattr's generic non-instance branch pass `delattr_given(self, intern(n->text), n)`, exposing the declaration to types.cpp. Preserve the supplied object for error context in both wrapper forms. Keep a str-subclass field-type regression row. |
| 4 · exception hooks | **hold** | In the cold invalid-value path honor a supplied traceback printer with CPython's lookup, call, release and fallback rules. Retain the formatted result until the name is released. Fetch write separately for each piece, including the empty end, and release each writer before its result and before the next lookup. Pin both hooks against spy, switch, trace, missing, noncall and broken, retaining correct stderr and flush behavior. |
| 5 · issubclass | **accept** | |
| 6 · no frame | **hold** | Merge the unoptimized namespace choices before a single Ref::share return, or otherwise restore the shared epilogue. Verify the f->ns set path is back to at most 27 instructions without adding work to the other ordinary branches. Keep the no-frame results unchanged. |
| 7 · namespace message | **accept** | |
