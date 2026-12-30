# A243 closing review of 114c639d

The range is 03a55e47 → 114c639d. I read CLAUDE.md, A242's decisions and report, and all eight files' changes. The touched files also match the working tree. I used the pinned CPython 3.15.2, seed 0, with bytecode writes and core dumps disabled. All program runs are serial. No builds, suites, corpora or network. The compiled checks belong to the integrator.

## 2. Private ABC type

The [review records](review.abc) match [06d1ead5](main.abc) byte for byte. The [sorted full-file diff](table.diff) against the parent removes exactly nine rows, the three members plus flags, offsets, sequence, sizes, solid and state. Filtering out the private type gives an empty sorted diff, retaining any duplicate lines. In tools/cpython_names.py the private object leaves the sample list. Its real type supplies the constructor signature and the absence of the base-type flag supplies finality. No runtime logic changed.

## Required programs

[Exact streams and status](required.jsonl) from [the driver](runs.py). I used git archive copies of the launchers and their dependencies under this directory to keep staging artefacts here. The interpreter arguments are `-P -s` for the reference and `-P pipeline/l{1,2}/run.py` for the two evaluators. PYTHONPATH is the fixture directory for the four nested inputs and absent otherwise. All thirty processes exited 0 with empty stderr. Slashes separate output lines.

| Item | Program under val/ | CPython = L1 = L2 |
|---|---|---|
| 1 | a242/alias.py | T |
| 1 | a242/imports/bytes_import.py | 1 |
| 1 | a242/scan_once.py | 1 |
| 3 | a242/range_bad.py | TypeError |
| 3 | a242/range_del.py | TypeError |
| 3 | a242/handle.py | 1 |
| 3 | a239/binding.py | 42 / 42 / [0] |
| 4 | a242/shadow/main.py | 29 |
| 4 | a239/gcprobe/main.py | local / 29 |
| 5 | a239/future/main.py | 17 |

**1.** The new bindings cover eval2's generic and translated module compiles and the front end's direct calls, including the bytes AST request, checks, folding and annotation template. They leave the source and flags alone. In dryrun.py:471–486 the three wrappers go back after module discovery including lazy imports, before the first scan. They stay installed for the namedtuple probes and annotation work. The wrapper for compile delegates tool calls to the saved host compiler. The restoration runs in the dry-run process only.

**3.** eval1.py:2333–2341 binds the predicate for all three class checks. At 2640–2650 the cold unpack factory binds the host range independently of the program. Neither change substitutes the callable in program name lookup.

**5.** [Direct imports](imports.log) of pipeline.l1.run and pipeline.l2.run with the project root on PYTHONPATH succeeded under the reference. L2 has no annotations. L1's argument and return types are builtins, imported types and typing names in scope before use. CPython 3.15 defers function annotations by default. Even requesting main and _run_program's annotations succeeds. The launchers need no early future import. This also keeps __future__ out of their initial STARTUP snapshots on a normal launch.

I also reran scan_once.py with L2 first in a fresh archive so it had to create its own staging artefact. It exited 0 with [1 on stdout](cold.out) and [empty stderr](cold.err).

## 4. Which modules leave the cache

At pipeline/l1/run.py:29 and 70–82, `_stdlib` is the directory containing os.py. The stopping point uses its **parent**. On [this pin](start.log) that is the interpreter's lib directory. The first path equal to that directory or beginning with its spelling plus a slash ends the search. This catches the default lib/python315.zip before lib/python3.15. It also treats any earlier path spelled beneath lib as the boundary, even a missing directory. There is no existence check or normalization in that test.

With -P and no PYTHONPATH the first entry already ends the loop. There is one function call, dirname, an empty list and the first path comparison including the prefix test. There is no module set construction, sorting, finder call or filesystem search. Without -P, line 271 substitutes the resolved program directory before the check. With a prefix, the code tests each distinct top-level name added since STARTUP except pipeline and __main__. A match drops the added parent and its added descendants. The check is per top-level name, even for names the program never imports.

### Path experiments

[Fixtures and commands](paths.py) · [all streams](paths.jsonl). Each pair of evaluator results agreed. The subprocess probes print the module's value, defaulting to None. The json probes check both the package and its decoder submodule.

| Search order | CPython | 114c639d L1 and L2 |
|---|---|---|
| first, second on PYTHONPATH | 11 | 11 |
| second, first | 22 | 22 |
| empty directory then second | 22 | 22 |
| nonexistent directory then second | 22 | 22 |
| nonexistent directory alone | None | None |
| script in first, no -P, with or without second on PYTHONPATH | 11 | 11 |
| same script with -P, no PYTHONPATH | None | None |
| regular json package and local decoder | 44 45 | 44 45 |
| json directory without __init__.py, with local decoder.py | host host | host host |
| that namespace portion before the regular local package | 44 45 | 44 45 |
| local abc.py alongside a startup name | True (host ABC) | True (host ABC) |
| mods.zip with subprocess.py | 33 | exit 1, NotADirectoryError |

The zip entry is recognized. The new eviction exposes the archive's internal path to modules.py:151–170, which installs a file loader. Its lower_file reads that path as a disk file. The parent printed None for the value probe. With [just an import](paths/subprocess_only.py) the parent and reference exited 0 silently and both new legs fail, so the eviction changes the outcome. An archive on sys.path is explicitly E-04 in dialect-spec.md §7. I exclude it from the hold. The older loader control is below.

### Three regressions caused by this commit

1. **The launcher runs a local package before main.** [lazy/main.py](lazy/main.py) contains only `print(17)`. Its sibling [collections/__init__.py](lazy/collections/__init__.py) contains only `print("local")`. With [PYTHONPATH set to lazy](lazy.jsonl), or without -P and no PYTHONPATH (last row of paths.jsonl), CPython and both parent legs print only 17. Both reviewed legs print local and exit 1 with ImportError for deque before reaching main. After eviction at run.py:272, `system.activate(startup)` at 288 calls `self.interp.load_runtime()` at modules.py:178. Both levels lower the prelude via eval1.py:388 → frontend.py:3531 → mark_looking_breaks at 3322. The pin's ast.walk at ast.py:428 executes `from collections import deque` when iterated. The saved ast module still does that import. Moving eviction past prelude loading alone would leave the same lookup when lowering a program import.

2. **A namespace portion causes two versions of one class.** [Program](paths/nsclass/main.py) · [runs](nsclass.jsonl). Put paths/nsclass on PYTHONPATH. Its collections directory has no __init__.py. After `import collections, typing`, the expression `typing.Counter.__origin__ is collections.Counter` prints True on CPython and both parent legs, False on both new legs. PathFinder on just the prefix returns a spec with loader and origin both None. On the full path the regular library package wins. Evicting it anyway lets the prelude reimport it while the launcher's typing still points to the original Counter. This is why the successful json namespace import alone is insufficient.

3. **A file wins over a built-in.** [Program](paths/builtin/main.py) with paths/builtin on PYTHONPATH imports itertools and prints whether it has chain. The local [itertools.py](paths/builtin/itertools.py) just prints local. CPython and both parent legs print only True. Both new legs print local then False. itertools is built-in on the pin and absent from STARTUP. The path-only test evicts it. ModuleSystem.activate puts its own finder ahead of the built-in finder, and its path lookup then chooses the local source. Restricting the eviction to names for which path lookup actually has precedence avoids this regression.

## 6. Remaining diff

The two new host imports cover the other direct calls in those files as described in item 1. The launcher deletions also remove their unused module binding named annotations. The private bindings in eval1.py have no other callers. The generator and generated records agree. I found no behavior change outside the five topics.

## Outside this review

- [paths/first/main.py](paths/first/main.py) with PYTHONPATH set to a nonexistent child of the host lib directory then paths/second prints 22 on CPython and None on both levels of both revisions ([lib subtree row](paths.jsonl)).
- [`import plain243`](paths/plain243_only.py) from plain.zip with only `pass` in plain243.py succeeds silently on CPython and raises NotADirectoryError on both levels of both revisions ([zip control](zip.jsonl)).

## Decisions

1. **accept** — Host compile and exec bindings and the dry-run restoration pass the three required cases.
2. **accept** — The two private records match published main exactly. No unrelated record changed.
3. **accept** — Both unpack failures, binding and the handler agree with the pin.
4. **hold** — In frontend.py bind the host deque while the launcher path is restricted and replace all eight ast.walk calls with a private breadth-first iterator using that deque, popleft and ast.iter_child_nodes in original order. In _leave_shadowed skip names claimed by BuiltinImporter or FrozenImporter, and evict only for a concrete prefix spec with a loader. Keep startup protection and removal of affected children. Require both legs to print only 17 for lazy/main.py under both path modes, True for nsclass and only True for builtin, while retaining the named shadow, package and startup results.
5. **accept** — Both launchers import successfully and the future fixture prints only 17.
6. **accept** — No unrelated change found.
