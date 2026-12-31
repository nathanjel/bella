| Check | Verdict | Evidence |
| --- | --- | --- |
| 1. E-05 wording | Pass | Exact insertion at line 79. Only the inventory count changed inside the generated region. |
| 2. Paired processes | Pass | All 15 pairs agree by class. Two shared dictionary differences are listed outside this check. |
| 3. Getter | Pass | Same float, value and arity error. No mutable interval remains. |
| 4. Pinned library and closure | Pass | No setter reference in the installed Lib. No new library stop found. |
| 5. Build, lint and tables | Pass | Both identify lines 5, 7 and 10. The compiler, runtime and spec agree on E-05. |
| 6. Case and test edits | Pass | CPython 2/2 and compiled 1/1. Only setter-related coverage was removed. |
| 7. Published tables | Pass | All three renderer checks exit 0. Both name lists gain only the setter. |

# Independent review of 4792d0a5

I compared HEAD with HEAD~1 against the author's decisions of 29 and 30 December. All paths to probes and logs below are relative to `val/a288/`. The checkout's compiler fixes its cache at `build/compiled`, so I copied the tracked sources, unchanged wrappers and reusable object cache into `tree/` here. The wrappers use the original slot locks and pinned virtual environment. Builds ran serially. No network, tracing, debugger, core files or Git writes.

## 1. Specification

`git diff HEAD~1 -- docs/dialect-spec.md` and the equality check in `check.py` agree. Inserting the supplied clause including its trailing comma and space after `sys._dump_tracelets` reproduces the entire hand-written text. Between the two render markers the only change is 487 to 488 rows. No version or other prose changed.

## 2. Paired programs

From `tree/` I ran `BELLA_ORACLE=off .venv/bin/python val/wbuild.py review ../setter.py`, then the same command for `../control.py`. From the checkout root, `.venv/bin/python val/a288/run.py` started a fresh process for every program, mode and engine with hash seed 0. See `results.json` for exit status, stdout and stderr. The two programs differ in name, valid call arguments and the substring used for filtering. The CPython column gives setter then control where results differ. “Builtin” means `<built-in function setswitchinterval>` or `<built-in function getallocatedblocks>`. All normal results exited 0.

| Form and mode | CPython 3.15.2 | Compiled setswitchinterval | Compiled getallocatedblocks | Same class? |
| --- | --- | --- | --- | --- |
| Call with 0.01 or no arguments (`call`) | `None` / `16808` (count varies) | E-05 | E-05 | Yes |
| Bare expression then print (`bare`) | `continued` | E-05 | E-05 | Yes |
| `from sys import NAME`, print it (`import`) | Builtin | E-05 | E-05 | Yes |
| `getattr(sys, name)` (`getattr`) | Builtin | E-05 | E-05 | Yes |
| `getattr(sys, name, None)` (`default`) | Builtin | E-05 | E-05 | Yes |
| `hasattr(sys, name)` (`hasattr`) | `True` | E-05 | E-05 | Yes |
| `name in dir(sys)` (`dir`) | `True` | `True` | `True` | Yes |
| `vars(sys)[name]` (`vars`) | Builtin | KeyError, exit 1 | KeyError, exit 1 | Yes |
| `sys.__dict__.get(name)` (`dict`) | Builtin | `None` | `None` | Yes |
| Read under `except AttributeError` (`attr`) | Builtin | E-05 | E-05 | Yes |
| Read under `except BaseException` (`base`) | Builtin | E-05 | E-05 | Yes |
| `del sys.NAME`, then print (`del`) | `deleted` | E-05 | E-05 | Yes |
| Assign `f`, call and read getter (`assign`) | `replacement 0.005` | `replacement 0.005` | `replacement 0.005` | Yes |
| `dict(inspect.getmembers(sys))[name]` (`members`) | Builtin | E-01 | E-01 | Yes |
| Filter `dir(sys)` by “switch” / “allocated” (`filter`) | `['getswitchinterval', 'setswitchinterval']` / `['getallocatedblocks']` | `['getswitchinterval', 'setswitchinterval']` | `['getallocatedblocks']` | Yes |

Each E-05 or E-01 cell means exit 70, empty stdout and one of the following exact stderr lines, respectively for the setter, the control and the earlier stop in both member walks.

```text
bella: not implemented: sys.setswitchinterval (a compiled program's threads have no interpreter time slice to set, E-05)
bella: not implemented: sys.getallocatedblocks (CPython's internals: no CPython object graph exists, E-05)
bella: not implemented: sys.__interactivehook__ (the interactive interpreter: a compiled program has none, E-01)
```

The runtime checks missing attributes in `runtime/src/call.cpp:2895`. A successful assignment puts the program's replacement in the namespace, so the call reaches that replacement. `module_dir_m` in `runtime/src/imports.cpp:2879` adds missing native names from CPython's inventory. The member walk reads an earlier excluded name, registered at `docs/conformance/stops.tsv:123`. It never reaches either subject.

### Outside this check

Two older behaviors of excluded names now apply to the setter. Neither has a separate rule covering the dictionary result. Section 4 describes a stop on use, the two stop rows describe attribute access, and D-79 explicitly leaves documented names out. Both names have Library Reference citations. These observations concern the shared implementation and do not distinguish the two names.

* **Older, dictionary subscript.** Run `setter.py vars` or `control.py vars` (line 21) and the corresponding binary with `vars`. CPython prints the builtin. The compiled programs print nothing to stdout and end with `KeyError: 'setswitchinterval'` or `KeyError: 'getallocatedblocks'` on stderr, exit 1.
* **Older, dictionary get.** Run either program with `dict` (line 23). CPython prints the builtin. Both compiled programs print `None` and exit 0. Both dictionary operations see the underlying missing key directly.

## 3. Getter

Mode `getter` checks the value and `type(result) is float`, calls with one positional argument, then reads again. CPython and both binaries printed exactly

```text
0.005 True
TypeError sys.getswitchinterval() takes no arguments (1 given)
0.005
```

Mode `state` saves the getter, changes and restores the recursion limit, installs and calls a replacement via the module dictionary, deletes it and checks both getter references. All four runs printed

```text
0.005
0.25 0.005
0.005 0.005
```

The getter at `runtime/src/call.cpp:1781` checks arity and returns `float_ref(0.005)` unconditionally. The old storage, writer and writer registration are gone. Rebinding a module attribute can change which function is called. It cannot change the original getter's result.

## 4. Standard library

`.venv/bin/python -c "import sysconfig; print(sysconfig.get_paths()['stdlib'])"` returned the pinned interpreter's `lib/python3.15`. Recursive `grep -rn "setswitchinterval"` there returned 1 with no output or errors (1,100 Python files). The authoritative lock contains 308 entries, 239 marked compiled (226 source, 13 frozen). The 237 explicit compiled paths contain neither interval name. The two pathless aliases, `collections.abc` and `os.path`, resolve to `_collections_abc.py` and `posixpath.py` in the same search. No direct import-time or function use needs a reproducer. Generic discovery via `inspect._getmembers` calls `dir` and then a getter at Lib/inspect.py lines 488 and 508. Its earlier E-01 stop above is independent of this change.

## 5. Build and lint

The build succeeded. `setter.build` contains the absolute path ending in `val/a288/setter.py`, followed by the line number and `E-05: sys.setswitchinterval`. Running `.venv/bin/python -m tools.bella_lint val/a288/setter.py` exited 1 with the same six E-05 locations in `lint.log`.

| Static form | Build line | Lint line and column |
| --- | --- | --- |
| Direct call | 5 | 5:11 |
| Bare read | 7 | 7:5 |
| From import | 10 | 10:5 |

The other three locations are the protected reads at 26 and 31 and the call at 41. The last is a conservative warning even though the program just installed a replacement. The control receives identical build locations. No getter use drew E-05. The two D-17 notes concern recursion limits in the state probe.

`pipeline/exclusions.py:48–50` places both names in `NAMES` under E-05. In `runtime/src/call.cpp`, the `ABSENT_BY_ENTRY` entries at 2654 and 2661 select the reasons at 2614–2615. Both end in E-05. I checked the specification separately at line 79 because `test_exclusion_report.py` compares the compiler against the runtime and manifest without parsing that prose.

## 6. Case and edited tests

`git diff HEAD~1 -- conformance pipeline/tests` and the character and JSON comparisons in `check.log` show no unrelated coverage loss. The count of six refers to expressions from the case, not six calls of the setter.

* C-7-28 line 42 loses five setter calls (0, −1, "a", 0.01 and 0.005) and the intervening read of 0.01, plus two obsolete type suppressions. Both original default and wrong-arity getter checks remain.
* `test_sys_surface.py:16` separately drops four setter error probes (no argument, 0, −1 and "a"). `review_a46/nativeorder/prog.txt:79` removes just the setter string from the keys common to both dictionaries. The other test edits add checks and adjust the excluded count.
* The expected JSON changes only `spec` to match the existing header `section 7 (D-17, D-21, D-66)` and stdout line 25. The retained line is `False TypeError 0.005 TypeError`. The removed suffix is `ValueError ValueError TypeError None 0.01 None`.

`.venv/bin/python conformance/harness.py verify --filter C-7-28` reproduced 2/2 on CPython 3.15.2 (`verify.log`). My first run set `PYTHONDONTWRITEBYTECODE=1`, which this case prints through both `sys.dont_write_bytecode` and `sys.flags`. Removing that environment setting restored the expected output without editing any expectation. `.venv/bin/python val/wcase.py C-7-28` passed 1/1 (`case.log`). The case is listed only in the compiled baseline, `evalc-baseline.txt:256`.

## 7. Published tables

With `BELLA_LANGDEF` pointing to the checkout's `val/langdef`, I ran `.venv/bin/python tools/render_conformance.py` separately with `--check`, `--stops-sweep` and `--check-references`. Each exited 0 with no output (`render.log`). The new excluded row at `docs/conformance/stops.tsv:151` names section 4 line 79, `refuse_absent_attribute`, `ABSENT_BY_ENTRY` and both witness tests. `compare.py` checked the full diagnostic against the row's message for each E-05 stop, including the prefix and final newline. The inventory gains one excluded condition (113 to 114), with no new open stop.

The two lists gain only `sys:setswitchinterval` at line 111. The documented entry points to `library/sys.rst:1910`, which declares `setswitchinterval(interval)` in the pinned documentation. Removing the single added line in memory reproduces each parent file.

## Focused tests

With `.venv/bin/python val/wtest.py -o addopts= -n 0 -rA` to keep builds serial, all eight checks in `tests.log` passed. These include the three tests of `test_exclusion_report.py`, the linter's exclusion tables, the paired stop test, sys messages, excluded names and A46 native order.

The same wrapper passed all three table tests (`test_stop_evidence`, `test_named_stops`, `test_names`) and 16 subtests in `table-tests.log`. I checked every tracked file and all six wrapper and helper files against the review copy before disposing of that temporary tree and its cache. The probes, their binaries, generated main units and logs remain here. The original checkout has no tracked or staged diff.

## Decision

No step-specific or exotic finding. The two shared dictionary observations above are outside this check under the requested comparison rule.

accept
