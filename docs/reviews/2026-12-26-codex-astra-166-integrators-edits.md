# A166 review

CPython 3.15.2, seed 0. “Python runs” covers stock, harness D-20, L1 and L2 (both with D-20). Local fixtures were on the search path for `-P`. I also ran the omissions separately with the exact harness environment. All 199 requested pytest checks passed. See `rows/main.py`, `main.*` and `regress/`.

## A1. An unused import removes a live dependency

```python
from importlib import import_module
def unused():
    from builtins import __import__ as import_module
print(import_module(".lost", "pkg.sub").__name__)
```

With empty package initializers and `pkg/sub/lost.py`, all Python runs print `pkg.sub.lost`. The binary prints caught `ModuleNotFoundError`. HEAD includes the file. At `pipeline/closed_world.py:174,184` the last alias in AST walk order wins across scopes. The scanner reads `.lost` as absolute.

```python
from importlib import import_module as __import__
del __import__
print(__import__("a_del", fromlist=("d",)).d.__name__)
```

Python runs print `a_del.d`, binary `AttributeError`. HEAD includes `a_del/d.py`. The stale alias loses the fromlist. Separate modules keep independent maps.

## A1. An unrelated call can break a build

```python
# own.py
def find_spec(name): return 17
# bad.py
__builtins__ = {}
# main.py
from own import find_spec as probe
print(probe("bad"))
```

Python runs print `17`. The HEAD binary also prints `17`. It includes only `own` locally. Staged also lowers `bad` and fails with `DialectError` (E-06) before output. The same map ignores provider, `TYPE_CHECKING`, rebinding and deletion.

Two more cases pass HEAD’s local lowering and fail the staged build the same way.

- `from importlib.util import find_spec as probe` then `print(probe("bad") is not None)` prints `True` on all Python runs. Looking up the spec never executes `bad.py`.
- In `pkg/caller.py`, `from builtins import __import__ as imp` then `imp("c", None, None, ("d",), 1)` gives caught `TypeError` on all Python runs and the combined binary. The scanner assumes the caller's package and includes `pkg.c.d` even here. Putting the forbidden line there breaks the build. With empty files and `globals()`, every leg finds `pkg.sub.c.d`.

## A1. Existing limits

Both scanners miss these targets. All files exist. The variable anchor is a computed import under §8.

| Binding and observation | Python runs | Binary |
|---|---|---|
| `class C: from importlib.util import find_spec as check` then `C.check("qualified") is not None` | `True` | `False` |
| `proxy.py` exports `find_spec as probe_again`, then `from proxy import probe_again as via` and `via("proxytarget") is not None` | `True` | `False` |
| `anchor = "pkg.sub"` then aliased `load(".variable", anchor).__name__` | `pkg.sub.variable` | `ModuleNotFoundError` |

Attributes and re-exports retaining `find_spec`, bare class and function aliases, both `util` spellings and the importlib star worked. Literal `load(".b", "pkg.sub")` gives `pkg.sub.b` everywhere.

## A2. D-20 misses imports and misreads package paths

- `importlib.import_module(name="ssl")`, `__import__(name="_ssl")` and `importlib.__import__("ssl")` are silent for either name. Like E-04 immediately above, `tools/bella_lint/checks.py:605` checks positional literals and only two qualified spellings. D-20's archive rule does read `format=`.
- With `pkg/sub/ssl.py`, `__import__("ssl", globals(), None, (), 2)` in `pkg/sub/nested/far.py` gets D-20 despite returning `pkg.sub.ssl` everywhere. Absolute `__import__("ssl")` in `pkg/sub/sibling.py` is silent despite importing the library. E-04 also ignores level and checks only beside the input.
- Both rules recognize explicit aliases, skip user functions, parameters and adjacent local modules, and miss stars or calls preceding a later reassignment through shared scope resolution.

Stock imports `ssl`, `_ssl`, `bz2`. Aliased `find_spec(name) is None` prints `False False False`. D-20, L1, L2 and the binary print `False True True` and catch `ModuleNotFoundError` naming `_ssl`, `_ssl`, `bz2` respectively, including the keyword and importlib variants tested.

## A3. Nothing found

Both make targets reproduced all eight JSON files byte for byte. Status stayed unchanged. No target reaches `ssl`. HEAD already subtracts 1a from the manifest, now 278 − 243 = 35 including compiled `ssl`. The main lock reaches 276, missing only the previously unreached core entries `marshal` and `zipimport`.

## B. Nothing found

Both syntax checks were warning-free. All six `sock_call` and three `parse_keywords` temporary lambdas survive synchronous retries and conversions. Captures live in the caller and nothing escapes. The thunk restores cv qualifiers. Only construction is `noexcept`, so throws propagate. The new lambda passes the same fd to `connect_status` with unchanged return conversion.

## C. Nothing found

Expectation untouched, verification 2/2. Each evaluator matched 10/10 under default, debug allocator, GC threshold 1 and both, 80/80 total. Deletions follow the last observations. Lookup, argument order and lifetime tests remain intact. Unsuppressed F821 reports only six captures (121, 122, 133, 147, 180, 223). `outcome` invokes each lambda before deletion.
