# RL-1492 closing review of 6ef28736

Read CLAUDE.md first. Offline, pinned local CPython 3.15.2, GCC 16.2.1 (Red Hat) on x86-64. Comparison base 3acf5cc3, intermediate f38bd1f7. No nightly query. Core dumps and Python bytecode writes disabled. Private trees under this directory use the supplied wrappers and shared slot manager. Only immutable content-keyed build inputs are reused. The worker's asmfinal.sh is absent after its cleanup, so this review uses independent linked disassembly.

A222 requires the two instruction increases to disappear without shifting work to callees, writer error release after the five owned fields, distinct death markers in one program, and the 538 writer comparisons plus both reductions. I counted its 24 text comparisons separately.

## Ground truth and method

I read the two diffs and the local C sources. In Python/errors.c lines 1672–1781 the hook call loses its temporary argument before testing the result. On failure the message changes, the original type, value and traceback are dropped, then the hook exception is fetched. At done the type, value, traceback, message and hook go away before the pending error is cleared. A frame may own another reference. In 1467–1609 the object heading is written in pieces and the second write can fail before repr. The C fallback explicitly flushes the file. It writes the separator even if str(value) is empty. Objects/typeobject.c 11319–43 saves and restores the previous exception around the finalizer. Objects/weakrefobject.c 1021 uses “while”, Python/gc.c 923 uses “on”. Modules/atexitmodule.c 120–144 calls through a copy of the registrations, with or without keyword arguments.

At HEAD call.cpp 3844–3897 puts the writer error first in declaration order. Reverse destruction then puts it last. The move at 3895 also clears the propagation marker if the caught PyError owns it. The original drops at 3884–86 still precede taking the hook error. The two cold helpers now do the transfer from the call wrappers. Callback selection reads the live holder, whose callback object.hpp 3728 has detached on ordinary deallocation and 4593 retains on collection.

[flags.log](flags.log) records the content keys and flags derived in the two source copies. The same compiler, project C++26 flags, default exact fidelity and disabled type oracle apply to the ad hoc builds. [modules.lst](modules.lst) contains the Python modules selected by literal matches, including every weakref mention. The kept test runs separately. The test fixture deletes programs outside each private tree, with TMPDIR here.

## Reachability of changed call.cpp bodies

The caller inventory below uses HEAD line numbers. A program can reach a changed function without causing an unraisable exception even if the changed source statement itself only runs in an error handler.

| Function | Incoming paths | Reachable without an unraisable exception |
|---|---|---|
| run_program (4999) | run_main's on_main_stack callback at 4973 | Yes, every launch. The changed catch follows threading._shutdown. The ordinary exit loop invokes the prelude's _atexit_call. |
| finalize_at_exit (4655) | run_program 5519 | Yes, normal shutdown. Changed catches cover module removal and builtins restoration. |
| clear_module_dict (4547) | finalize_at_exit 4717, 4723, 4737–38 for program views, surviving modules, sys and builtins | Yes, normal shutdown, including exact string keys. The non-exact key catch can report. |
| flush_std_stream (725) | run_program 5510–11, 5523, finalize_at_exit 4742–43, stop_where_nothing_leaves 750 | Yes, including a failed stderr flush with report false. Only reported stdout failures need take_raised. |
| call_finalizer (4452) | finalizer_hook via object.hpp 3744, ordinary deallocation and collection | Yes, ordinary function and descriptor success. |
| call_weakref_callback (4490) | weakref_callback_hook via object.hpp 3728 and 4593 | Yes, both types of successful callback. |
| report_failed_weakref (4482), report_failed_call (4442) | failed weak invocation, then shared helper also called by failed finalizer | No. |
| take_raised (3899) | failed hook or writer, report_failed_call, reporting catches in the above shutdown functions and in generator.cpp 124, 132, 291, 420, 432, 747, io.cpp 193, 1259, gc.cpp 80, 172, 179, imports.cpp 1724, asyncio.cpp 281, 788, signals.cpp 171, 217 and socket.cpp 246 | No on the runtime's normal interfaces. |
| report_unraisable overloads (3906–10) | String with Ref from flush, threading, module clearing/removal, builtins, GC shutdown, signals and i_unraisable. Ref alone from i_unraisable with no message. Prefix, shown object and Ref from report_failed_call, generator and coroutine reports, file, socket, scandir, asyncio and GC callbacks. The old borrowed overloads are gone. | Only reporting. imports.cpp 1445–49 pops the exception for atexit._call_one. Also dispatched by the internal i_io_call at 1456. |
| format_unraisable (3844) | Those three overloads only | Only reporting. |
| print_traceback(Obj,bool) (4401) | False via write_unraisable from format_unraisable or sys_unraisablehook. True via the one-argument wrapper from sys_excepthook 1645 and run_program's uncaught reporter 5042, 5057, 5059. | Yes, an ordinary uncaught exception or explicit sys.excepthook. A saved hook argument can also be replayed. |
| traceback_available (4395) | Short-circuited by chain at 4414 | Only unchained reporting. |
| print_plain_one (4265) | Direct unchained fallback at 4427 or print_plain 4390 after chained display failure or fatal_while_starting 4849 | Yes on the latter paths. Only the unchained path bypasses the SyntaxError refusal. |

## Kept test

One source copied to prog.py, one call to build before the loop, 15 reference/compiled process pairs. [start.log](start.log) records the first and second pytest calls. Program-cold with all prog-* objects excluded and shared runtime and standard library cached took **76.63 s** in the test, **193.884 s** wall including slot wait and pytest. Warm took **19.30 s**, **25.717 s** wall. Both passed. The same 1,302,872-byte program object was reused. The temporary filename changes the small main object and the fixture discards each executable. Warm still includes linking.

## A222 replay

I copied cross.py, distinct.py and both comparison drivers unchanged. [recheck.py](recheck.py) verifies their bytes and the reductions against A222. Both wbuild calls, 120 cross pairs and 30 distinct pairs completed successfully ([start.log](start.log), cross.ref, cross.got, distinct.ref and distinct.got). All 300 processes exited 120 as intended for failed stdout flush with empty stdout, 34 source markers and 26 after markers. The live handled cases retain the identity assertions and bare raise check. I used the original address removal and harness D-06 with no D-08 masking.

[replay.tsv](replay.tsv) indexes each key and source with mismatch bits for the saved first review and this run. [replay.log](replay.log) shows zero changed reference outputs. I retained the original 3,060 regular, None and closed comparisons from cross and substituted the 1,020 broken-writer comparisons from distinct. **4,080 agree, 562 previously different**. No other comparison regressed.

* The 538 writer differences are gone. Drop, hold, store, value, replace, delete and nested each contribute 68 repairs. Missing contributes 62. The hook and writer errors now carry distinct labels in the kept program too.
* Default and missing agree in both contexts for the cyclic weakref. Ordinary callbacks still say “while”. Interrupt and memory agree for remove, stats, garbage and both _clear passes in both contexts, including the space before the final newline.

## New coverage

[fresh.py](fresh.py) is one program. I reused the original caller triggers so each message could be observed directly. Every row now has a fresh self-replacing callable with a destructor, an independently marked local in its frame and an observed err_msg, including None. Six more triggers release a ContextVar default and a reset value, use a long atexit repr, raise a source exception group, and drop finalizable objects at atexit registration cleanup and at the first pass of sys module clearing. Each of the 15 processes per revision has 30 live and ten shutdown reports. The two _clear passes have distinct keys.

[freshcheck.py](freshcheck.py) compares status, stdout and ordered normalized stderr. Markers use descriptor 2 along with the actual report text. The 15 modes cover dropping or holding the argument, replacing stderr, failing precisely the second write, failing flush with traceback import blocked, None before or during the call, raising again in the hook exception's destructor with a secondary hook, grouped hook exceptions and a 32,771-character message. The long repr in large is 32,772 characters before its heading. All custom hooks replace themselves. No debug or tracing tools were used.

## Syntax

[syntax.log](syntax.log) records all eight changed runtime translation units and the changed header against g++ -std=c++23 -fsyntax-only -Iruntime/include -Iruntime/src. Nine successes. Only runtime.hpp diagnosed its pragma once when read as a main file.

**All 600 new comparisons agree.** [new.tsv](new.tsv) lists each mode and source followed by revisions that disagree with the reference. No head entry. There were 577 at old and 294 at mid. [new.diff](new.diff) is empty. See fresh-{ref,old,mid,head}.log and new-{ref,old,mid,head}/. All 60 launches produced empty stdout, exit 120, 40 messages and 30 after lines. Both destructor-raises modes also produced 40 secondary calls apiece at HEAD as in CPython. There is no new differing output to reduce. In the 294 intermediate differences there were seven full sets of 40 from second write or flush, eight other cyclic weakref headings and six late group displays. The callback in this program has a death marker even when it replaces itself. In twohold the hook error, local, original, frame token and hook go away before the write error in the first block.

## Linked cost

[quiet.py](quiet.py) prints ordinary, bound, weak, exit on each leg. I compared the emitted main modules byte for byte. [dump.py](dump.py) uses nm and objdump on each linked executable. [paths.py](paths.py) follows direct branches statically through the successful returns, splitting at branch targets and after jumps. Calls count once. Counts include ret. I count prefixed instructions once, omit alignment NOPs from useful instructions and keep them and prefix bytes in the route totals. In [paths.log](paths.log) a block gives offset, useful count, count with padding, bytes. The two atexit routes use the hidden non-inlined, non-quiet prelude frame, returning callback, failed still None, no unwinding or materialized frame. [symbols.tsv](symbols.tsv) records symbol bytes, bytes to next function, all and useful instruction counts in that order for each binary. [opcodes.diff](opcodes.diff) retains opcode and operand differences after relocation normalization. Symbols include unexecuted arms.

| Successful route | Useful instructions, both | With padding, both | Bytes including padding, old → head |
|---|---:|---:|---:|
| Ordinary method | 60 | 60 | 266 → 266 |
| Staticmethod descriptor | 69 | 69 | 317 → 317 |
| Weak callback | 39 | 39 | 163 → 163 |
| atexit._call_one without keywords | 225 | 225 | 1294 → 1292 |
| atexit._call_one with keywords | 259 | 259 | 1513 → 1511 |

No block on these routes changes its useful count. The finalizer symbol stays 585 bytes, 592 through alignment. The weak callback stays 171 and 176. It exchanges stack offsets -0x58 and -0x60 in its first 28-instruction block. The ordinary and descriptor paths are identical after relocation. The two atexit routes have the same normalized instructions. Their entry block loses five bytes, the last frame check loses one and the return block gains four. The entire _call_one symbol, including the exception handler, does grow from 4,941 to 5,107 bytes. Its emitted list creation is inside the catch. _atexit_call remains 3,884 bytes. The inspected linked dispatch, binding, descriptor, reference-count, deallocation, weak handling and user functions show no compensating increase. A222's two wrapper limits and no shifted work are met.

Outside these routes flush_std_stream is identical after relocation. clear_module_dict stays at 118 non-padding instructions but grows from 543 to 559 bytes with two added NOPs after the increment at old +0xdb, now +0xdd. finalize_at_exit has one fewer instruction in the block at +0x105e, with a second padding instruction at +0x10af (old +0x10b2). The whole symbol changes from 7,405 to 7,409 bytes. run_program shrinks from 17,471 to 17,252 bytes. One apparent increase, 24 to 26 at +0x2df0 → +0x2d10, is the inner __type_methods__ loop at call.cpp 5236–39. None of the seven startup preludes in pipeline/build.py defines that mapping. I do not count that as work charged to a normal launch. The supplementary .blocks tables in this directory match regions by branch and call sequence for inspection. Reordered handlers and splits do not imply execution of the paired blocks.

## A no-unraisable path that fails the cost rule

[silent.py](silent.py) is a three-line reduction. It explicitly calls the ordinary exception hook with stderr set to None. It never has an unraisable exception. CPython and both freshly linked programs exit 0 with both streams empty ([silent.log](silent.log)). Their emitted Python module C++ is identical. In [silent-head.asm](silent-head.asm) at 0x5132d1 the ordinary hook passes true and calls print_traceback(Obj,bool). sys_excepthook itself is 252 bytes, identical after relocation. The same 37 → 40 instruction increase appears in both pairs of linked executables.

| print_traceback segment | Base offset and count | HEAD offset and count | Reason |
|---|---|---|---|
| Entry to small-string branch | +0x0, 20 | +0x0, 21 | Additional save of rbp |
| sys present | +0x8f, 2 | +0x94, 2 | Same test |
| stderr present | +0x98, 5 | +0x9d, 5 | Same lookup and test |
| Compare against None | +0xb0, 3 | +0xb5, 4 | Separate load of NONE instead of comparison against memory |
| Return | +0x715, 7 | +0x34c and +0x355, 2 + 6 | Additional restore of rbp |

[silentcheck.log](silentcheck.log), [old.silent-linked](old.silent-linked) and [head.silent-linked](head.silent-linked) show the route, 216 → 232 bytes. Neither route executes a NOP. The first call uses the short literal sys. The branch outcomes are taken for the local string buffer, fall through for missing sys and missing file, then taken for None. Return precedes the new import test. The changed register allocation is still charged. A real stderr also reaches the new cmpb/jne at 0x51035a/0x51035f even when chain is true. The shared function changed only in part two. This fails the broader condition independently of whether padding or the atexit exception arm counts against a successful call.

There is a second shared instruction increase. For a real exception on the chained C fallback, print_plain_one's initial 11 instructions remain 11. The old +0x39 through the SyntaxError test was 13 instructions. HEAD +0x39 is five and +0x58 another ten. The new cmpb/jne pair at 0x501f91 and 0x501f96 decides past_traceback. Ordinary error reporting can take this path, for instance after a failed first write in an explicit sys.excepthook call. This is separate from the silent return above.

## Selected test results

[modules.lst](modules.lst) is the union of literal unraisablehook, __del__, weakref and atexit mentions in pipeline/tests/*.py. [modules.log](modules.log), [modules.xml](modules.xml) and [totals.log](totals.log) cover the 98 modules other than the kept test. The first run took 143m32.713s including the slot. There were 1,321 cases, 1,313 passes, two expected failures in test_async_generator_hooks.test_hosted_exit for late hosted callbacks, and six failures. The separate rethrow scan selected and passed test_a_caught_exception_goes_on_through_rethrow ([rethrow.xml](rethrow.xml)).

* test_review_2026_11_04.test_build_cache_keys tried to keep a second uncompressed debug runtime. To stay within the 3 GB review limit I discarded its debug objects during that run (quota.log). Its build subprocess exited 1, with stderr captured by the test and its first line unavailable in pytest's output. I reran just that test with lossless compression of debug sections on the debug build alone, g++ -gz=zlib and -Wl,--compress-debug-sections=zlib, in another clean private copy. It passed ([debug.sh](debug.sh), [debug.xml](debug.xml)). No change to code or the assertion. This flag adjustment applies only to this retry.
* test_socket_review.test_codec_answers and test_socket_type_names each stop in CPython at socket creation, status 1, first stderr line “Traceback (most recent call last):”, PermissionError 1. test_codec_stops gets the same error from the compiled program at prog.py line 64 creating the socket, status 1, traceback first, before reaching the expected codec stop. test_socket_argument_text stops on CPython rows socket 3 and __init__ 3, each 1 with the same traceback heading, OSError 9 on close. test_review_2026_11_10.test_the_dry_run_performs_no_effect_of_a_module_body fails at server = socket.socket() with PermissionError 1 before the test's dry run. I did not retry these with network privileges. These five remain failures in this environment. No compiler mismatch is established by them.
* One review disk monitor encountered a vanishing temporary object directory during du (status 1, first diagnostic “du: cannot access … No such file or directory”). I restarted it accepting concurrent file removal. The private build copies and completed executables were discarded. No program terminated by signal in the measured comparisons.

## Single-hunk sensitivity

I used the eight ordinary three-context hunks of HEAD~1..HEAD in [b.patch](b.patch). [rollback.py](rollback.py) reconstructs each variant separately from the clean HEAD file and asserts that every removed line matches the patch. It writes only the private mut tree. [mutations.log](mutations.log) and mut-N.log record the wtest results. An undeclared name prevents a build and gives no evidence that the behavioral assertions detect that removal.

| Hunk by location in HEAD | Removal result |
|---|---|
| 1, 3845–46, writer storage | Build fails, writer_error undeclared |
| 2, 3894–95, writer catch | Fails broken-holds |
| 3, 4272, SyntaxError guard | Fails syntax. Mutant exit 70, first stderr marker == deallocator, expected 120 |
| 4, 4392–99, traceback_available | Build fails, traceback_available undeclared |
| 5, 4414–20, use of that helper | Fails interrupt |
| 6, 4441–45, shared cold helper | Build fails, report_failed_call undeclared |
| 7, 4474, finalizer catch | **Passes all modes**. Directly moving the raised error still has the same Python behavior. |
| 8, 4482–97, weakref helper and wrapper | Fails default on the cyclic callback heading |

The claim that the kept test fails on every hunk removal is false. Reverting just hunk 7 is a reproducer. The behavioral test cannot distinguish the equivalent source forms at that call site.

I also removed dependent hunks together so the variants could compile. Removing 1 and 2 fails broken-holds, 4 and 5 fails interrupt, and 6 through 8 fails default. The last of these includes the weakref heading change. It gives no additional coverage of hunk 7 alone.

## Compiled conformance and reductions

[checks.sh](checks.sh) uses A222's absolute-filename warm-up with the build slot held, then val/wcase.py with the oracle enabled for the four cases. [checks.log](checks.log) records **1/1 passed each** for C-7-62 unclosed file warning, C-7-75 signals, C-9-28 unawaited coroutine and C-3-129 delegation. The two A222 reductions were freshly compiled with the oracle off. Both the reference and the executable exited 0 with empty stderr for each. [writer.py](writer.py) prints hook, source, writer on successive lines. [none.py](none.py) prints source, writer. The .ref and .got files agree byte for byte.

## Decision against A222

1. **Met.** The independently linked ordinary, descriptor and weak callback paths have 60, 69 and 39 instructions. Their wrappers have the original sizes. I found no transfer of the additional work to their successful callees. The two atexit success routes also pass.
2. **Met.** The formatter drops the original before displaying the failed hook. It releases the final writer error after the five owned fields. The kept program distinguishes all three errors. Both reductions and all 538 writer comparisons agree. The 24 separately recorded text differences also agree. Together the replay and the new shapes give 4,680 matching comparisons at HEAD.

The broader cost check fails on ordinary exception display. The single-hunk check also fails for the finalizer catch. Five selected tests remain unresolved as described above. No output difference in either grid calls for a change to an expectation.

## What would lift this hold

Keep the ownership and heading fixes. Make two local changes and check them with the existing cached runtime.

1. In runtime/src/call.cpp isolate the unchained display entered from write_unraisable at 3821. Give it a cold out-of-line entry or a separate compile-time specialization. Keep the traceback availability test and the SyntaxError bypass entirely in that specialization, including fallback after a failed normal display. Preserve the separator and propagation of write and flush failures there. Restore the earlier chained printer and plain fallback so ordinary display pays neither new test. Relink silent.py and quiet.py with the same flags. Require no increase in any ordinary block, at most 37 instructions and 216 bytes on the silent path, the original 13 through the chained SyntaxError test, and the five route limits above. Recheck the 15 modes, in particular interrupt, syntax and broken-holds.
2. In the existing kept test add a focused check of the finalizer's failed-call edge. For example, check that the call_finalizer catch passes the caught error to report_failed_call and has no inline take_raised. This checks the source arrangement directly. The linked counts remain the cost evidence. Reversing just hunk 7 must fail that check without compiling a second fixture. The original and reversed catch are indistinguishable by Python output.

These checks need two small links and the kept test with a single reversal. The full selected-module run need not be repeated for this correction. I removed the private source copies, build caches and executables. The remaining review files occupy 17 MiB. Both tracked and staged diffs were clean at 6ef28736.

hold
