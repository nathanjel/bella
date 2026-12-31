# A257 · ordinary imports in ab28fb8e

**Accept all four points for this commit.** I found no regression in the changed ordinary paths. The recheck and original now die before retry, and the linked tests distinguish both the order and the imported value. The same-program parent build did not link. Parent sensitivity is established by source and disassembly.

Independent review of 4dcba9d0..ab28fb8e. Read CLAUDE.md first, A251 Decisions 1 and 4, w174c's account, the diff and dialect sections 3, 8 and 9. Offline. The previous display replay is supplied evidence. This review focuses on the ordinary importer, including code generation and the new ordinary assertions.

## Method

The reference is the local CPython 3.15.2. All probes use seed 0, disabled bytecode writes and core dumps, and the reference uses -P -s with only the probe directory supplied via PYTHONPATH to find the program's own modules. Errors record structured fields. Builds use BELLA_ORACLE=off, val/wbuild.py and the existing slot lock. The configuration redirects pipeline.build.BUILD and TMPDIR under val/a257. For the parent attempt I used git archive of selected HEAD~1 directories and files, without a checkout.

I copied A251's keyed members, prelude and unit caches into a private directory. The cache seed excluded libraries and executables. The wrapper selects the compiler through config/sitecustomize.py and keeps the original slot mechanism. I used three wrapper invocations, one at a time, with GCC 16.2.1. The program and its package are under probe/. assemble.py combines the fixture definitions and linked block with the review driver. run.py records status and separate unfiltered byte streams for each invocation under results/. The two combined fixture modes have an additional reference check against the unedited concatenation in probe/kept.txt.

| Attempt | Free before build | Result |
|---|---:|---|
| 1 · HEAD, prog.py | 130G | Built. The new imports and call objects were compiled locally. |
| 2 · Parent, prog.py | 129G | Stopped before link. My scratch archive omitted conformance/harness.py, which staging imports. The emitted main C++ matched HEAD and the parent runtime archive matched A251 byte for byte. |
| 3 · HEAD, extra.py | 128G | Built. Two cache representations exercise the same cases without subclass construction. |

There is no same-program parent execution. I counted the failed attempt against the limit and compared the binary rows to CPython alone. The parent comparison below is by code, disassembly and earlier retained evidence. Build logs are head.build, parent.build and extra.build. Binary duplicates in the private cache are hard-linked after byte comparison.

## Release audit

Line numbers in Python/import.c refer to the supplied CPython 3.15.2 tree. Bella lines are in runtime/src/imports.cpp at HEAD.

| Operation | Python/import.c | Bella | Live references at the observable operation |
|---|---|---|---|
| Resolve, first lookup | 4025–34, 257–269 | 2008–09, 1974–79, 136–141 | The caller owns the absolute name throughout. The helper borrows that Ref. A key comparison can run during lookup, before a result exists. CPython pins the interpreter modules dictionary across the read. Bella uses the interpreter-owned dictionary and shares the returned value. Absence and a stored None remain distinct. Only display can check linkage, only on absence. |
| Check a hit | 4035–39, 313–340, Objects/moduleobject.c 1178–90 | 1980–81, 156–160, 144–148 | The original is owned even if its spec getter replaces or removes the entry. During lookup of `_initializing` the spec is held. During truth testing both spec and value are held. The value is dropped first. The busy callback runs with the original and name held. See the inherited spec lifetime difference below. Both finish the check before reading the cache again. |
| Second lookup | 4040–50 | 1982 | The original and name survive key comparisons. The returned owned temporary is compared by object identity and dies at the end of the condition, before either arm executes. A lookup error propagates without retry. A missing result compares unequal. |
| Same object | 4058–65, 4305–70 | 1983–84, 2543–75 | Only the original import reference remains in the helper at lazy cleanup. A busy module skips cleanup. Pending child handling can read child and parent specs while the original is held. On success ownership passes to the caller. The parent revision kept the recheck through cleanup. |
| Changed, removed, absent or None | 4047–57, 4067–73 | 1986–90 | After the recheck dies, assigning an empty Ref swaps out the original and releases it by the semicolon (object.hpp 508–526). A finalizer can now remove the replacement or install another one, including running its finalizer. A first miss has no old object. A negative entry also relinquishes its reference before retry. |
| Retry | 3974–77, 3942–43 | 1989, 177–86, runtime/prelude/bootstrap.py 1053–87 | Neither lookup reference survives into lookup of the bootstrap callable or its invocation. The absolute name and interpreter import function are available. The bootstrap reads the current cache itself. Success supplies a new owned result. An exception unwinds without another retry in load_absolute. The parent evaluated the call while both original and check were held. |
| Return | 4075–4154 | 2010–35, 1994–2001 | The returned module stays alive through fromlist truth, attribute lookup or recursive front import. str_new consumes each view while the name is live and interns or copies it (core.cpp 686–691). CPython's common exit drops abs_name then mod. Bella unwinds mod then abs_name on error or a different result. The ordinary absolute input is still held by its caller and a constructed relative name is an exact string. Frame removal follows cleanup. |

For native_import_impl (2042–72), compare PyImport_Import at 4643–4705. The key, empty list, globals, builtins and importer survive the call and fresh cache read. The call's result is a temporary destroyed at 2065 before get_module at 2067. The default display specialization likewise destroys its result at 2059. Only a display miss classified as unlinked skips the fresh read. A missing entry otherwise raises KeyError. The ordinary native path still invokes the selected importer even when it is the default. On exit Bella unwinds importer, builtins, globals, list, key. CPython releases globals, builtins, importer, list and its caller owns the key. This surrounding teardown order is unchanged in the ordinary instantiation.

## Behavioral coverage

All three cache representations produced identical CPython results for all 37 modes, status 0 and empty stderr. Each mode starts a fresh process and can include multiple imports. verify.log compares status and both byte streams for each mode.

| HEAD build and representation | Whole matches | Remaining modes |
|---|---:|---|
| prog-head, direct module subclass | 15/37 | 22 stopped at construction |
| extra-head, cache object with property | 36/37 | lock-order |
| extra-head, exact module delegating to property | 36/37 | lock-order |

The two revised runs completed every row with status 0 and empty stderr. All 36 modes apart from the extra wait-callback control match in both. The most discriminating row is retaken. The first spec installs second, the first finalizer installs third, and retiring second installs fourth. Both revised runs retired first, second and third before reading fourth's spec, then returned fourth by identity. The lost row instead fell through to the module body. In key-fail the third comparison (the recheck after the property write) raised ValueError, first retired before the handler, and no retry ran.

### Cases

- basics compares identities and body execution on an initial miss, hit, plain object, replacement, deletion and reload. A None entry gives (ModuleNotFoundError, m, false, false) for type, name, cause present and context present. A failed import leaves the earlier binding intact.
- cycle checks a → b → a, identity in the cache, visibility of the early binding, ImportError for the late from-import with name a and name_from late, and completion after the cycle.
- plain and rebind use p.q.r, its alias, an explicit relative dotted call, and a reader doing both relative from-imports. The rebind case shadows q, r, x and y in initializers. CPython returns the front package, fails to follow the alias through the shadow, and reads shadow-x and shadow-y in the reader.
- api and truth-fail use importlib.import_module for absolute, relative and blocked imports, plus `__import__` with the argument omitted and 13 supplied forms on a module, package and dotted leaf. These include None, empty and populated tuples and lists, star, a missing member, bad element, strings, bools and an object with observable truth and iteration. import_module itself takes name and optional package, with no fromlist argument.
- Six lazy modes defer both a dotted import and a from-import until after replacing, deleting, blocking or editing the parent. One also installs a cached child and imports eagerly to exercise pending-child binding. This is PEP 810 at module scope as promised by dialect sections 3 and 8.
- The original spec cases use a module subclass with a property and a printing finalizer. In extra.py the same driver uses either a plain property-bearing cache object or an exact module whose `__getattr__` delegates to that property. The module owns the bound method and releasing it retires the owner. There is no back-reference to the module. They cover absence through deletion, swaps, replacement with None, a busy spec, exceptions at multiple stages, a non-string cache key equal to the exact string import name, and exceptions in its first and recheck comparisons. lib-swap separately exercises the Python bootstrap route. lock-order exposes the wait boundary using a temporary callback. The probes remove their test entries before shutdown.
- replace and retire run the new linked fixture paths. only-replace and only-retire bypass the preceding hook sweep to isolate the effect of the ordinary statement.

The relevant logs are ref.log, head.log, extra-ref.log, extra-head.log and verify.log. To replay from the repository root with the existing binaries, source val/a257/env.sh and run the following commands. The drivers supply the probe path and invoke the reference with -P -s.

```sh
.venv/bin/python val/a257/run.py ref
.venv/bin/python val/a257/run.py head
.venv/bin/python val/a257/extra_run.py ref
.venv/bin/python val/a257/extra_run.py head
.venv/bin/python val/a257/verify.py head property-head module-head
```

## Machine code

I used A251's retained choice-a251 (its current binary, which is the parent here) and my prog-head. assembly.py reads nm -SC ranges and objdump -dC --no-show-raw-insn. walk.py is the helper prefix of val/a251/inspect_asm.py, without its top-level work. count.py follows the branches to ret, counts calls once and skips padding. It checks which calls each path reaches, including the number of cache reads, truth, path lookup, bootstrap, dotted prefix construction and recursion. No wall-clock inference. The .asm files and .paths give addresses and instructions.

| import_level path | Parent hit | HEAD hit | Parent miss | HEAD miss |
|---|---:|---:|---:|---:|
| Unset | 90 | 84 | 81 | 78 |
| None | 92 | 86 | 83 | 80 |
| Empty | 96 | 90 | 87 | 84 |
| Nonempty, no path | 98 | 92 | 89 | 86 |
| Nonempty, package | 106 | 101 | 97 | 95 |
| Absolute dotted, None | 121 | 108 | 112 | 102 |
| Relative dotted, None | 134 | 116 | 125 | 110 |

All 14 counts agree with the worker. Stable hits have no pending lazy work, misses have an absent entry, the path name is interned and the old relative prefix fits in the short string buffer. A dotted count covers the outer call. Unset is useful for the recursive front import. The emitted simple statement uses None (probe/prog-head.cpp 4231). At 0x5c086f the ordinary first lookup goes straight to the unset and None tests. The hit at 0x5c0a40 checks initialization and identity. A mismatch goes to the recheck destructor at 0x5c0b25, the old object destructor at 0x5c0898 and bootstrap at 0x5c08ce, in that execution order. On equality the recheck destructor at 0x5c0a7c precedes both the busy and lazy tests.

For native_import with a normal frame and the builtin importer the counts remain 122 for module builtins and 125 for dict builtins. The ordinary native symbol has no importer comparison with import_func, display selector, or availability check. It dispatches the call, destroys the result and rereads the cache. The guard block moved and the no-frame route lost one jump. In the separate cold import_display_traceback symbol the importer comparison is at 0x42aeee and i_bella_holds at 0x42afb3. The ordinary import_level loads import_func as a bootstrap argument only. The hot symbol totals excluding padding are 364 → 311 for import_level and 258 → 257 for native_import. import_name, import_module_level and b_import remain 246, 10 and 236.

## Kept test

Yes on both questions. test_small_stops_runtime.py at lines 10, 28–42 and 45–54 includes replace and retire in CACHE_MODES. Only test_linked_traceback appends the ordinary import. It requires a successful reference and compares the entire tuple returned by test_async_define.run (exit status, stdout and stderr, seed 0, text mode with universal newline conversion). There is no filtering or special expectation for these rows. The loop can stop on an earlier failure. The separate subclass exception belongs to the other test.

small_stops_runtime.txt 190–228 supplies Entry and the hook sweep. small_stops_linked.txt 8–15 installs a fresh first entry, imports traceback, prints the label, and deletes both references. The last lines in each full HEAD mode equal the isolated run, including the final release. The combined outputs also equal the reference on the literal concatenated fixtures.

| Ordinary row | CPython and HEAD, in order | Parent prediction |
|---|---|---|
| replace | spec first → retired first → spec next → imported next → retired next | spec next before retired first, even though the same label is imported |
| retire | spec first → retired first → retired next → spec last → imported last → retired last | spec next before retired first, imported next despite the cache now holding last |

This prediction is independent of any earlier display failure. At parent imports.cpp 1989–94 the check is a named Ref and assignment evaluates the bootstrap call before destroying the old value. In choice-a251 the mismatch at 0x5c06dc leads to the call at 0x5c0737 before either destructor (original at 0x5c074b, check at 0x5c075f). The retry therefore takes next before retiring first could change the choice. See retry.log for both paths, 101 → 96 instructions. A251's saved linked.replace.diff and linked.retire.diff corroborate this order on its hook probes.

## Outside this review

- Module subclass construction already stops at 70 in module_new_m (HEAD 2928–30, parent 2899–2901), accounting for the 22 original stops before the requested spec behavior could run.
- In lock-order the unchanged ensure_initialized (156–160, 62 identical normalized instructions in wait_order.log) keeps the spec through the replacement `_lock_unlock_module` call and result release, while CPython drops it before the call (import.c 325, 335). Scope the spec Ref to the initialization test to match that order.

## Decisions

| Point | Verdict | Basis |
|---|---|---|
| 1 · Ordinary behavior | **accept** | All exercised in-range cases agree with CPython. No same-program parent run was available under the build limit. |
| 2 · Release order in load_absolute | **accept** | Identity check temporary first, original second, bootstrap third. Correct on deletion, replacement, negative entries, errors and repeated finalizer writes. |
| 3 · Ordinary path length | **accept** | All 14 hit and miss paths shortened, both native counts held, no display flag test. |
| 4 · Kept rows | **accept** | Whole outputs compared. Each ordinary row independently distinguishes the parent by its release order, and retire also by its binding. |
