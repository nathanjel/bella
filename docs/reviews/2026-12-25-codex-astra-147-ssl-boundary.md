# A147 review of the ssl boundary

Reviewed HEAD 469bc910 and the 18 incoming file changes. Offline, with CPython 3.15.2 and the harness D-20 simulation. I used private copies below this directory for writes by build and lock generators. No changes to the checkout's tracked files or index.

## Literal import calls bypass D-20 lint

```python
__import__("ssl")
```

```python
import importlib
importlib.import_module("ssl")
```

Both return an empty diagnostic list from `tools.bella_lint.lint`. The same happens for `_ssl`, for the imported alias `im` and for `__import__` in a function or a try block. A literal name needs no inference here. The rule is marked partial, but the requested coverage includes both calls. The new checks in tools/bella_lint/checks.py:246–258 cover the two statement visitors only. The call visitor at 594–604 already recognises both functions for E-04. CPython's Python/bltinmodule.c:282–287 sends the built-in to the same API as the import statement in Python/ceval.c:3023–3042. See the runtime rows below for the guarded versions. No C rule decides a lint diagnostic.

For each name the simple, aliased, from, star, lazy, function-local and guarded statements each give one D-20 on the import line. A variable, attribute, string and relative import are clean. I would keep the TYPE_CHECKING flag for consistency with the existing syntactic checks. Both a from-import of hashlib.scrypt and a call to shutil.get_archive_formats there also flag. See checks.py and checks.log.

## Closure and locks

Both closure targets ran with PY=.venv/bin/python. `closure` regenerated the working lock byte for byte (78 roots, 276 modules, one new module, ssl). It necessarily differs from HEAD's 275. `targets-closure` regenerated six locks and the summary byte for byte against git archive HEAD. The summary explicitly removes ssl from 1c while it omits _ssl. The checkout's git diff --stat stayed identical.

I ran the real compute_closure against four files in manifests/ using checks.py. In the first two, the module body was just `import _ssl`. Both failed the eager requirement and the omission guard check, including the file named ssl.py on a different search path. The isolated observer cannot see a local 'other' by default, so I also passed each source directory to observe_runtime_imports explicitly. Both local roots reported the expected import failure. The two full manifests for the pinned ssl.py added _hashlib beside _ssl or substituted it. Both failed the guard check for _hashlib. Substitution also failed the eager requirement at ssl.py:103.

The allowance is narrow. tools/closure.py:1488–1491 requires the compiled status, exact stdlib path, ssl name, eager edge and _ssl target. The queue checks the omission too. The dynamic observer at 1407–1413 checks the exception type and name, root, block list and empty search path. I found no other importer admitted by this exception. One documentation conflict remains. Section 7 of docs/dialect-spec.md:153–155 still says only guarded imports may be omissions. The new manifest:256–269 and tool explicitly admit this unguarded one.

## Where the extra modules come from

count.py compares the exact find_program_modules sets of the small sources. The print program has 92 entries. The guard has 168. A program containing only ssl.py's imports through line 103 (prefix.py) already has 161. So 69 of the 76 extra entries follow even the early imports when the scanner follows all their functions. Calling the entire increase a consequence of the code after the failure overstates it.

With the extension absent, lines 260–265 never import socket, base64, errno or warnings, nor can cert_time_to_seconds reach time and calendar at 1534–1535. The six extra source modules exclusive to the tail are socket, base64, calendar, datetime, _pydatetime and _strptime. The seventh difference against the prefix is ssl itself, which does start. Warnings is already in the prefix closure, and errno and time are native. The socket program alone has 162 entries, all in the guarded program's set. It already carries 70 of the 76 additions. The remaining six are ssl, base64, calendar, datetime, _pydatetime and _strptime. count.log lists the full set differences.

## Reference and scope

run.py and deeprun.py launch a fresh process for each row. CPython uses -P -s, seed zero and conformance.harness.simulation_env("D-20", sys.executable). Both evaluator drivers get the same startup environment. The compiled programs get no simulation. The pin's installed Lib supplies the frozen Python sources missing from the partial C source tree. I used the local Python-3.15.2 tree for C.

* Python/bytecodes.c:3456–3488 and Python/ceval.c:3023–3042 send IMPORT_NAME to PyImport_ImportModuleLevelObject before any IMPORT_FROM. Python/import.c:4030–4073 honours a cached non-None object and delegates a missing or None entry to importlib (3942–3944). Lib/importlib/__init__.py:71–88 dispatches import_module to _gcd_import.
* Lib/ssl.py:97–103 imports sys, os, collections and enum in that order, then _ssl unguarded. Lib/importlib/_bootstrap.py:841–863 installs the in-progress module and removes it if execution raises. Lines 1366–1368 reject a None cache entry and line 1242 rejects a missing spec. Both set name. Objects/exceptions.c:1804–1836 retains the positional args, name and path. Python/errors.c:188–232 supplies the active exception as context.
* The first attribute required of an injected _ssl is OPENSSL_VERSION_NUMBER (ssl.py:105). Python/ceval.c:3167–3195 and 3320–3325 try the attribute, then the submodule fallback and then report the failed from-import. Python/errors.c:1161–1164 sets ImportError. The enum conversions start only at ssl.py:122.
* Lib/importlib/util.py:85–103 performs the registry lookup without importing a top-level module, or returns None for a None entry. Python/sysmodule.c:2995–3036,4070–4071 builds the two name collections independently of sys.modules. E-04 excludes import system customisation. D-18, D-30 and D-34 cover the search path, initial cache and finder differences. D-06 and D-28 concern exception reports.

## Verification results

The following runs used the supplied wrappers and their shared slots. All passed.

| Command after `.venv/bin/python` | Result |
|---|---|
| `val/wcase.py C-7-129_` | 1/1 against the D-20 recording |
| `val/wtest.py pipeline/tests/test_ssl_absent.py pipeline/tests/test_manifest_sweep.py pipeline/tests/test_compiled_imports.py pipeline/tests/test_shims.py` | 36/36 |
| `val/wtest.py tools/tests` | 199/199 |

`make bella-lint` passed for 407 cases and six drivers. `make verify PY=.venv/bin/python` passed 716/716 and the names, opcodes, bootstrap frames and shim tables. My initial isolation environment set PYTHONDONTWRITEBYTECODE, which changed the flags observed by C-7-128_subprocess and C-7-28_sys_surface in both configurations. Each failed alone with that setting and passed alone without it, then the full run passed. Both C-7-129 recordings passed on both runs.

## The optional layout validator rejects socket on HEAD

```python
import socket
```

With BELLA_ORACLE=off and BELLA_CHECK_LAYOUT=on this raises `validation.body.InvalidUnit: entry order and binding` even on HEAD. It fails during compilation, before a Python statement can print anything. The full import rows and deep rows also failed with that checker. diagnose.py uses the build slot and reads the failing checker frame after the exception. It identifies socket.py's send_fds. The emitter (pipeline/l4/frames.py:135–142) binds an ordinary function's arguments before its unsupported-function stop. The checker (validation/unit.py:302–309,397) expects the stop before module setup and binding. See diagnose.log. This is a pre-existing validation issue exposed by the added reachability of socket. CPython's C does not define the compiler's internal validation order.

## Literal find_spec loses ssl under a direct import alias

```python
from importlib.util import find_spec as probe
print(probe("ssl") is None)
```

Blocked CPython, L1 and L2 print `False` and exit 0. The compiled alias.py prints nothing and exits 70 with `bella: not implemented: importing 'ssl' (the standard library: step 3b)`. This is a coverage gap with a named stop. The argument is still a literal, and no search hooks or computed module names are involved. A separate source file isolates this lookup from the imports in rows.py.

pipeline/closed_world.py:170–185 looks for the final spelling of the callee. It sees find_spec but misses probe. count.log has 161 entries and no ssl for alias.py, versus 168 including ssl for spec.py. runtime/src/imports.cpp:479–488 stops on an unregistered stdlib name. D-34 limits the lookup to the registry, which explains the runtime result. The gap is in constructing that registry for an imported alias. The lookup semantics are in Lib/importlib/util.py:85–103. There is no C rule for the compiler's spelling heuristic.

## Import results

A reduced version of the guarded row is

```python
import sys
try:
    import ssl
except ImportError as e:
    print(type(e).__name__, e.name, e.path, [type(a).__name__ for a in e.args], e.__context__)
print("ssl" in sys.modules, "_ssl" in sys.modules)
```

All four give `ModuleNotFoundError _ssl None ['str'] None` for the exception. The cache membership line is `False True` on blocked CPython, L1 and L2 and `False False` compiled. This last distinction is a harness artifact. conformance/simulate/sitecustomize.py installs a None sentinel *before* execution. An absent provider leaves no key. When the program installs None itself, the compiled program retains the key too. Conversely, deleting a replacement _ssl on the pin removes the simulation and imports the real extension next time. The compiled program again reports ModuleNotFoundError. Neither consequence of unblocking the pin is evidence of a wrong fallback.

rows.py runs these independently. The columns in its cache line are ssl, _ssl, sys, os, collections, enum, socket, warnings. The exception columns record class, name, whether path is None, args type and element types, context type and whether cause is None. All caught import errors have path None, a one-string tuple, no cause and no context except where stated.

| Row | Blocked CPython | L1 and L2 | Compiled |
|---|---|---|---|
| plain, alias, from SSLContext, star, import_module, __import__, function, except Exception | ModuleNotFoundError _ssl | same | same |
| except ImportError, except ModuleNotFoundError | fallback True, narrow handler matched | same | same |
| twice | same failure twice, no cached ssl after either | same | same |
| import in RuntimeError handler | context RuntimeError | same | same |
| direct _ssl | ModuleNotFoundError _ssl, no ssl execution | same | same |
| ssl set to None | ModuleNotFoundError ssl, None stays | same | same |
| ssl set to object, or module with SSLContext = 17 | identity True, from-import gives 17 | same | same |
| _ssl set to empty ModuleType | ImportError _ssl, replacement survives | same | same |
| _ssl with raising __getattr__ | fetch __path__ True, fetch OPENSSL_VERSION_NUMBER True, ValueError | same | same |
| filters | unchanged filters, enum members and ssl IntEnum subclass list, three True values | same | same |

Ordinary calls print start, then the caught result and cache, then end. No output intervenes from the library. In the raising getter, True means ssl is still registered while the getter runs. On return from failure, ssl is gone, sys, os, collections and enum are present and socket is absent. CPython and compiled leave warnings unloaded unless explicitly loaded. The evaluators already have warnings, collections and enum at entry. For the direct extension, cached ssl and None-ssl rows the four early modules keep their initial states. CPython starts with sys and os, the evaluators with all four and compiled with sys (D-30). No cache hit starts ssl.py.

Unguarded ssl and _ssl exit 1 everywhere with ModuleNotFoundError. CPython and compiled show the caller, plus ssl.py:103 only for ssl. The evaluator drivers print the traceback heading and exception only (pipeline/l1/run.py:178–191). D-08 wording only — the pin and evaluators end with “Standard library module '_ssl' was not found” and compiled ends with “No module named '_ssl'”.

## Discovery

The direct util lookup gives name ssl, origin ending in ssl.py, location True, SourceFileLoader and no package search locations on all four. It leaves ssl unloaded. find_spec("_ssl") is None. Both names belong to stdlib_module_names. Only _ssl belongs to builtin_module_names on this pin, including with the block and in the compiled program.

| Operation | Blocked CPython, L1 and L2 | Compiled |
|---|---|---|
| PathFinder.find_spec for ssl, _ssl | ssl, None | both stop 70 at PathFinder.find_spec (E-04, D-34) |
| PathFinder.discover filtered to either name | ['ssl'] | [] on initial path, ['ssl'] after adding the spec's directory (D-18, D-34) |
| pkgutil.iter_modules filtered the same way | ['ssl'] | stops 70 importing 'pkgutil' (standard library step 3b), before iteration |

### Independent lookup and replacement modules

The standalone spec.py prints `False False` on all four legs. Its only request for ssl is the literal find_spec call. Testing that in isolation matters because the new conformance case already has import statements requesting ssl. Both default evaluators match the ordinary recording and both match the D-20 recording under simulation (case_eval.py).

deep.py adds the following checks, each with a fresh process.

* Lazy import prints `deferred False`, then the same ModuleNotFoundError _ssl on first use everywhere.
* The partial fake supplies all from-imports up to line 120 and omits the protocol constants. All four report AttributeError with name PROTOCOL_TLS, one string argument, no context. The assignment at ssl.py:152 is reached. The fake survives and ssl does not.
* The fuller fake also supplies the protocol constants, a base class and a dummy txt2obj. CPython, L1 and L2 print `success True SSLContext 2` and retain both modules. Compiled stops 70 with `E-01: eval at collections:namedtuple of a text the dry run did not stage (spec section 8)`. See ssl.py:390,408 and collections/__init__.py:447. This is a declared stop under the staging contract at docs/dialect-spec.md:179. No fabricated module or TLS result is returned.

### Code reached in the guarded program

deep.py plain snapshots sys.modules on both sides of the import. The compiled run adds 24 names. Twelve are among the 76 extra source entries, and ssl starts then rolls back. The other 63 are absent after the failed import. This list describes the ordinary guard, not a program that injects a replacement or explicitly uses any of these modules.

```
__future__ _ast_unparse _colorize _missing_stdlib_info _opcode_metadata
_py_abc _py_warnings _pydatetime _strptime _threading_local _weakrefset
annotationlib argparse ast base64 calendar codeop contextlib copy copyreg
dataclasses datetime difflib dis fnmatch functools gettext glob heapq
importlib importlib._abc importlib.machinery importlib.util inspect io
ipaddress linecache locale ntpath opcode pathlib pathlib._os re re._casefix
re._compiler re._constants re._parser selectors shutil signal socket struct
subprocess textwrap threading token tokenize traceback typing urllib
urllib.parse warnings weakref
```

## Size and instructions

I built the same file paths with both compilers via val/wbuild.py and BELLA_ORACLE=off. Each wrapper uses the original shared slots. I checked df -h before builds and stayed above the requested floor. The two print builds and HEAD guard had BELLA_CHECK_LAYOUT=on. For the other successful programs I used the default validator setting following the failure above. All use exact fidelity. The instruction counts are single whole-process Callgrind Ir summaries, including startup and shutdown, with `valgrind --tool=callgrind --vgdb=no`. They are indicative, especially for small deltas. The HEAD guard stops, so it does less work.

| Program | Bytes | Instructions | Result |
|---|---:|---:|---|
| HEAD prints | 45,407,896 | 28,254,115 | 1 |
| Working prints | 45,407,896 | 28,261,964 | 1 |
| HEAD guard | 45,412,192 | 26,897,348 | exit 70 importing ssl |
| Working guard | 81,880,936 | 69,046,346 | True |
| Through line 103 only | 77,687,784 | 68,216,743 | True |
| Socket alone | 78,094,240 | 85,747,860 | silent exit 0 |
| Socket and guard | 81,881,072 | 86,851,316 | True |

The print size and emitted main C++ compare equal. The binaries differ in contents. The registry includes an additional omitted name even for a non-importing program (pipeline/build.py:1015). Guard growth against HEAD is 36,468,744 bytes. A socket user already carries 32,686,344 bytes above print alone, about 89.6% of the guard's increase over print. Adding the guard to socket costs 3,786,832 bytes. The prefix comparison saves 4,193,152 bytes including the ssl wrapper itself.

I cross-checked the 63 unused entries above against the actual guard's Callgrind module_body functions. Relative to prints the only additional source bodies entered are _collections_abc, abc, collections, enum, genericpath, keyword, operator, os, posixpath, reprlib, ssl, stat and types. This independently covers bodies that might have been removed from the cache.

The socket-only reproducer is silent, exit 0, on blocked CPython, L1, L2 and the ordinary compiled build. The checked working builds of guard.py, sock.py and sg.py each failed independently with the same validator error as HEAD socket.

## Reproduction files

`ref.json`, `cpp.json`, `ref.deep.json` and `cpp.deep.json` contain the row results. The logs retain gate results, validation errors and measurements. I removed the temporary copies, executables, generated C++ and raw profiler files. To recreate the private source copies from the reviewed checkout use `bash val/a147/prepare.sh` then `source val/a147/setup.sh` from the checkout root. The latter enters the working copy. These are the main probe commands there. The builds used local compiler caches. A fresh copy will start cold.

```bash
.venv/bin/python ../run.py ref l1 l2
.venv/bin/python ../deeprun.py ref l1 l2
space && BELLA_ORACLE=off .venv/bin/python val/wbuild.py reg ../rows.py ../alias.py ../spec.py ../deep.py ../guard.py ../sock.py ../sg.py ../prefix.py
.venv/bin/python ../run.py cpp
.venv/bin/python ../deeprun.py cpp
space && BELLA_ORACLE=off BELLA_CHECK_LAYOUT=on .venv/bin/python val/wbuild.py now ../prints.py
(cd ../head && space && BELLA_ORACLE=off BELLA_CHECK_LAYOUT=on .venv/bin/python val/wbuild.py head ../prints.py ../guard.py)
.venv/bin/python ../cost.py
.venv/bin/python ../count.py
.venv/bin/python ../checks.py
```

## Findings in order of importance

1. **Discovery through a direct alias stops the program.** A literal `probe("ssl")` following `from importlib.util import find_spec as probe` exits 70. This is the most consequential gap I found in the new registry logic. The ordinary spelling works.
2. **The D-20 linter misses literal calls.** Both import APIs bypass the warning for both names. This leaves an undeclared dependency invisible to the lint gate.
3. **The optional layout checker rejects the guarded program.** This is inherited from socket on HEAD. It affects checked builds. All requested ordinary import forms and handlers worked.
4. **Section 7 still forbids the new unguarded omission.** The implementation accepts only the intended pinned exception in my probes. The text needs the same exception.

I found no silent wrong result in the ordinary fallback or replacement-module probes. The fuller replacement reaches an E-01 stop. The instruction counts and byte growth are costs, not semantic failures.

## Limits

I did not exercise TLS operations, contact the network, build the six target executables or run the full compiled corpus. I tested the target locks, the requested focused suites and full reference verification. The injected module only models the names needed at import. I did not test arbitrary computed aliases, every possible module hook or lean builds. The final tracked diff matched the incoming diff byte for byte.
