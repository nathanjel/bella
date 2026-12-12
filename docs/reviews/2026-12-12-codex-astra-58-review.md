# Bella review A58 (the methods row and the strings row's steps, `9462257..b5dee47`): codex, gpt-6.2-astra

- **Date:** 2026-12-12
- **Reviewer:** `codex exec` (codex-cli 0.175.0), model `gpt-6.2-astra`, reasoning effort medium, sandbox `workspace-write`,
  stdin closed. The author chose it for this round on 2026-12-12 while agy's weekly quota is spent (it resets 2026-12-14).
- **Scope:** the runtime and compiler steps since review A57, eight commits:
  - `6318cec`: siphash13's round inlined;
  - `46c3491`: an ASCII str's text written into the str, and an exact str's death without `dealloc`'s walk;
  - `b528a15`, `772dc41`: a cache entry keeps its name's place among the object's fields (model first);
  - `de71c65`: a program's classes in C1's type vocabulary (Question 87);
  - `85eff4f`, `b5dee47`: typed method bodies (field reads and stores inline at their sites, direct method calls, a class's
    call entered directly into its typed `__init__`; C-3-108).
- **Reference interpreter:** CPython 3.15.2 (the worktree's `.venv/bin/python`). Its C source was read from the 3.15.2
  tarball.

One run: 125k tokens, eight programs through two one-build-at-a-time wrappers in the worktree `bella-r58` at `b5dee47`:
`r58-bella` (compiled, the oracle on, unlike A57's, since typed method bodies need the program's types) and `r58-typed`
(the functions that get a typed body). Codex also built a control from `9462257`'s compiler against the same runtime. The
four findings are build failures of programs that pass `mypy --strict` and run under CPython. No finding came from the str
steps: the hash and text probes agreed at four seeds.

The report is as codex wrote it (`r58/report.md`), its headings one level down. Its links point into the worktree. Tag A58 in
the review log.

## Bella differential review at b5dee47

### 1. Omitting a defaulted method argument aborts the build

Reproducer in `progs/method_default.py`

```python
class Defaulted:
    def read(self, value: int = 17) -> int:
        return value


def read_twice(reader: Defaulted) -> int:
    result = 0
    for _ in range(2):
        result = reader.read()
    return result


print(read_twice(Defaulted()))
```

CPython 3.15.2 prints `17` and exits 0. `./r58-bella` exits 1 during compilation, with no program output. Its traceback ends with

```text
pipeline.l4.wf.WellFormednessError: f_Defaulted_read_body takes 3 arguments, given 2
```

Commit `85eff4f`. In `pipeline/l3/lower.py`, the method load selects a target by receiver type and name. `call_method` passes the supplied positional arguments through without checking their count. In `pipeline/l4/lower.py`, `_call_method` emits a direct C++ call missing the defaulted parameter. The L4 verifier rejects it before the generic argument binder can supply the default.

### 2. A constructor with 13 supplied arguments aborts the build

Reproducer in `progs/wide_init.py`

```python
class Sample:
    def __init__(self, a: int, b: int, c: int, d: int, e: int, f: int, g: int,
                 h: int, i: int, j: int, k: int, l: int, last: int) -> None:
        self.last = last


def read_last() -> int:
    sample = Sample(1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13)
    return sample.last


print(read_last())
```

CPython prints `13` and exits 0. Bella exits 1 during compilation, with no program output. The final diagnostic is

```text
pipeline.l4.wf.WellFormednessError: rt::construct_direct takes (3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15) arguments, given 16
```

Commit `85eff4f`. The L4 verifier in `pipeline/l4/wf.py` accepts only 3 through 15 arguments to `rt::construct_direct`. The emitter supplies three internal arguments plus all the user arguments, so 13 user arguments exceed the cap. The runtime helper itself is variadic.

### 3. A mypy-suppressed assignment to a program-class variable aborts the build

Reproducer in `progs/rebound_local.py`. The assignment has a targeted mypy suppression.

```python
class Reading:
    def read(self) -> int:
        return 12


def read_value(reader: Reading) -> int:
    return reader.read()


reader = Reading()
print(read_value(reader))
reader = 7  # type: ignore[assignment]
print(reader)
```

CPython exits 0 and prints

```text
12
7
```

Bella exits 1 during L2 verification. No program output is produced.

```text
pipeline.l2.wf.WellFormednessError: <module>: 'reader' has type '__main__.Reading', but is given the constant 7 (rebound_local.py)
```

Commit `de71c65`. The oracle now records the name as `__main__.Reading`. The existing `stored_type` check in `pipeline/l2/wf.py` rejects the integer literal against this type. Before the vocabulary change the oracle represented this class as `object`, for which the verifier skips that check.

### 4. A method parameter named `again` prevents C++ compilation

Reproducer in `progs/retry_count.py`

```python
class Retrying:
    def count(self, again: int) -> int:
        return again


def count_retries(retrying: Retrying) -> int:
    result = 0
    for again in range(2):
        result = retrying.count(again)
    return result


print(count_retries(Retrying()))
```

CPython prints `1` and exits 0. Bella exits 1 during C++ compilation with no program output. The g++ diagnostic is `error: use of ‘again’ before deduction of ‘auto’`.

Commit `85eff4f` makes `Retrying.count` a direct-entry method. The split-body branch of `Emitter.function` in `pipeline/backend/cpp.py` emits this stack-retry lambda inside that method:

```cpp
auto again = [&] { return f_Retrying_count_body(fn, self.release(), again.release()); };
```

The lambda declaration shadows the Python parameter inside its own initializer. `cpp_name` preserves the spelling `again`. This name collision already existed for split functions. The change extends it to this otherwise ordinary method.

### Verification

All four reproducers pass `.venv/bin/python -m mypy --strict`. Each exits 0 under CPython 3.15.2 and exits 1 during the Bella build at `b5dee47`. As a control, I generated C++ with the pipeline from `9462257` and linked it with the same runtime used for this review. All four control binaries produced CPython's output and exited 0. This comparison isolates the compiler changes.

The string probe matched at `PYTHONHASHSEED` values 0, 1, 293 and 4294967295. It covered ASCII lengths around hash-block boundaries, embedded NUL, Latin-1, non-BMP and surrogate text, a str subclass with a finaliser, and integer formatting.
