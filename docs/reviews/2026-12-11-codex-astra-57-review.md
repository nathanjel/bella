# Bella review A57 (the gate's rows, `89d9583..9462257`): codex, gpt-6.2-astra

- **Date:** 2026-12-11
- **Reviewer:** `codex exec` (codex-cli 0.175.0), model `gpt-6.2-astra`, reasoning effort medium, sandbox `workspace-write`,
  stdin closed. The author chose it for this round, asked again on 2026-12-11, while agy's weekly quota is spent (it resets
  2026-12-14).
- **Scope:** phase 2's work on the gate's failing rows, six steps:
  - `1960402`: a boxed body's temporaries after the entry's label where a typed body resumes only there;
  - `7770daa`: `MarkedFrameGuard`, each normal exit of a function with a typed body marked by the emitter;
  - `7851594`: `+` and `+=` of two exact strs straight to str's concatenation;
  - `2c45834`: an int's text from a stack buffer, and `str(x)` of one argument straight to `PyObject_Str`;
  - `0300043`: a typed range loop's failed guard hands the range it loaded to the boxed loop;
  - `9462257`: a method call on an exact object of nine built-in types without a bound method object (C-3-107).

  The review ran in the worktree `bella-r57` at `9462257`. `6318cec` (siphash13's round inlined) came after it and is not in
  the range.
- **Reference interpreter:** CPython 3.15.2 (the worktree's `.venv/bin/python`). Its C source was read from the 3.15.2
  tarball.

Two runs. The first stopped after six minutes and 69k tokens: the provider's filter flagged the run's content, before a
report; its programs were named after things that blow up, and the prompt asked for programs that "end abnormally". The
second, with those words replaced (the exit status; programs named after what they do) and frame objects named as excluded
(E-02), ran to its end: 139k tokens, ten programs (four more from the first run) through a one-build-at-a-time wrapper (`r57-bella`: compiled,
`BELLA_ORACLE=off`).

The report is as codex wrote it (`r57/report.md`), its headings one level down. Its links point into the worktree. Tag A57 in
the review log.

## Bella review of 89d9583..9462257

### 1. A rebound range produces one fewer equality callback

Run [count_range_lookups.py](progs/count_range_lookups.py) with `PYTHONHASHSEED=293` in both environments. The program inserts a key with the same hash as `"range"` into the module dictionary before installing a replacement range. It enables logging after both insertions, so the output counts comparisons during the call.

```python
class Watching(str):
    def __hash__(self) -> int:
        return hash("range")

    def __eq__(self, other: object) -> bool:
        if watching and other == "range":
            print("lookup")
        return False


def accumulate() -> int:
    result = 0
    for index in range(3):
        result += index
    return result


def replacement(stop: int) -> list[int]:
    return [stop]


watching = False
globals()[Watching("shadow")] = True
globals()["range"] = replacement
watching = True
print(accumulate())
```

CPython 3.15.2 prints

```text
lookup
lookup
3
```

Bella at 9462257 prints

```text
lookup
3
```

Both exit 0. The number of calls to the key's Python `__eq__` method is observable. The fixed hash seed matters.

Commit `0300043` exposes a difference in dictionary probing. CPython executes one global load for `range`, and that lookup compares this key twice. Bella's lookup compares it once. In `pipeline/l4/lower.py`, `_range_loop` now hands the loaded callable to the boxed temporary. In `pipeline/l3/lower.py`, `range_loop` resumes after the global load. With the earlier lowering and the same runtime, Bella loads the name twice and prints the two callbacks CPython prints here. The earlier agreement was accidental. Restoring the second global load would reintroduce duplicate lookups for other seeds.

The control builds isolate the handoff. Using the same runtime throughout, the lowering from `2c45834` (the parent of `0300043`) prints two callbacks, and forcing the function fully boxed prints one. The head build with the type oracle enabled also prints one. The emitted C++ confirms that `accumulate` has a typed body.

The dictionary difference can be seen independently in [lookup_layout.py](progs/lookup_layout.py). Both runtimes give `hash("range") == 6805571418015638774` and show the same global keys in the same order. A subsequent plain `globals()["range"]` again compares the key twice on CPython and once on Bella. The relevant runtime code is `dict_put` and `detail::insert_new` in `runtime/include/bella/object.hpp`. CPython grows its string-key table when the first str-subclass key is inserted here. Bella grows its table when its ordinary insertion capacity is exhausted. For this seed, the probe sequence in the larger table visits the colliding key's slot twice.

To reproduce from the worktree root, run

```sh
PYTHONHASHSEED=293 .venv/bin/python r57/progs/count_range_lookups.py
PYTHONHASHSEED=293 ./r57-bella r57/progs/count_range_lookups.py
```

### Other probes

The recursive traceback lines, exception state inside a return-time finaliser, text conversions, and method receiver lifetimes matched CPython in the probes run. The oracle-enabled builds of [checked_exits.py](progs/checked_exits.py), [recursive_traceback.py](progs/recursive_traceback.py), and [return_finalizer.py](progs/return_finalizer.py) emitted typed bodies and marked frame guards. [receiver_lifetimes.py](progs/receiver_lifetimes.py) also checked a weak-reference callback on a temporary set and method shadowing on subclasses of all nine receiver types.
