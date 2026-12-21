# Bella A73 review of 45d4e21a

I compared programs in `val/` with CPython 3.15.2 (`.venv/bin/python -P`), the default compiler and a build with both `BELLA_FLOAT_WORDS=on` and `BELLA_CHECK_WORDS=on`. I read the commit and the A72 plan review before choosing neighbouring cases. The supplied wrapper returned 99 before compilation because systemd's user bus was inaccessible in the sandbox. Approval for running the wrapper outside it failed. `bash val/c_run.sh c_arith c_items c_float c_bad` runs the same builder directly under the same shared flock with eight jobs and no systemd scope. It runs each binary in val with PYTHONHASHSEED=0, as for the oracle. The files for stdout, stderr and status have suffixes pyout/pyerr/pystatus, out/err/status and won/werr/wstatus respectively. Build diagnostics are separate.

All 11 Python files pass `.venv/bin/mypy --strict --disallow-any-explicit val/c_*.py`. To repeat all programs, run `bash val/c_run.sh c_arith c_items c_float c_core c_bits c_nan c_bad c_inputs c_hash c_pickle c_ids`. The two additional modes run via `bash val/c_extra.sh c_ids c_bad` with output under the _extra stems. The builder may replace a binary on a change of mode, so this helper rebuilds a missing binary under the lock.

## 1. Arithmetic, comparisons and locals

`val/c_arith.py` tries all 6,241 ordered pairs of 79 inputs. Five consecutive integers at each signed power of two for exponents 31, 53, 61, 62, 63 and 64 meet bools, zero and negative divisors, int subclasses with and without overrides, floats and a much larger int. Rows record the result types, values, exception types and args, the six comparisons, chains in a method, lambdas, module expressions, a comprehension and augmented assignments in a function. The tail changes type at a loop site, checks list aliases, in-place and reflected hooks, and loads a local after zero trips or deletion. The generated C++ contains 26 arith, 34 order and 145 load_fast references. Default matched all 6,408 stdout lines byte for byte, empty stderr and status 0.

The checked word build matched the same three streams (3,186,794 stdout bytes, no stderr, status 0). No discrepancy in this int and mixed arithmetic sweep.

## 2. Subscripts and stores

**Tuple assignment skips index conversion.** `val/c_items.py` printed 3,753 lines on CPython and 3,714 on default. Both have empty stderr and status 0. For the empty tuple and key 15, an Index returning −2, the get prints `index -2` and the same IndexError on both. The store then prints the following.

```text
CPython
index -2
set TypeError ("'tuple' object does not support item assignment",)

Bella
set TypeError ("'tuple' object does not support item assignment",)
```

With key 22, the plain integer `2**63`, CPython prints `set IndexError ("cannot fit 'int' into an index-sized integer",)` and Bella prints `set TypeError ("'tuple' object does not support item assignment",)`. The same exception-class change occurs below −`2**63` and with Index returning `2**80`. Across lengths 0–3 and tuple, T, ST and Pair (the namedtuple), 39 callback lines are missing and 39 exception classes change. Older code. `store_subscript` passes false for tuple_too so all these stores reach the original setitem in runtime/src/ops.cpp. Its check_sequence_key at 1903 depends on sequence_slot_of and the missing setter leads to TypeError.

All other rows matched, including list and tuple reads, list stores, bool and int subclass keys, the subclass hooks with and without slots, list resizing during index conversion, and 64 stores whose old object's finalizer observes the new contents, grows, clears or writes back into the list.

The checked word build reproduced the default subscription output exactly, including all missing callbacks and exception-class changes, with empty stderr and status 0.

## 3. Float representation and library calls

`val/c_float.py` printed 7,076 lines on CPython (empty stderr, status 0). Both binaries stopped at the first import with empty stdout, status 70 and `bella: not implemented: importing 'array' (the standard library: step 3b)`. This is excluded. The isolated `val/c_pickle.py` prints 60 lines on CPython (empty stderr, status 0). Both binaries also stop here with empty stdout, status 70 and `bella: not implemented: importing 'pickle' (the standard library: step 3b)`. Neither module could be exercised past import.

`val/c_core.py` runs the same sweep without array and pickle. All three completed 6,796 lines with empty stderr and status 0. I found two differences outside the permitted size rows. The programs show raw data with `struct.pack('>d', x).hex()`.

* **Two NaNs in arithmetic.** In 26 ordered pairs, both the sum and the product select a different sign or payload. For `float.fromhex('nan')` followed by `float.fromhex('-nan')`, the columns for `+ - * /` are `7ff8000000000000 7ff8000000000000 7ff8000000000000 7ff8000000000000` on CPython and `fff8000000000000 7ff8000000000000 fff8000000000000 7ff8000000000000` on both builds (line 6452). With the second operand replaced by NaN `7ff8000000000001`, both changed columns instead read `7ff8000000000001` in Bella and `7ff8000000000000` on CPython. These are observable bytes, independent of identity. NaNs always miss the new fast path. The earlier `float_binary` in runtime/src/float.cpp uses plain C++ x+y and x*y without specifying which NaN survives. The expression text is unchanged. Register selection by the compiler may matter here, so this alone does not date the binary behaviour.
* **math.nextafter and signalling NaN.** With x made from `7ff0000000000001`, `math.nextafter(x, math.inf)` prints `next ('float', 'nan', '7ff8000000000001')` on CPython and `next ('float', 'nan', '7ff0000000000001')` on both builds (line 2097). The older prelude in runtime/prelude/math.py:1203–1208 immediately returns the NaN, skipping the ordinary nextafter call that quiets it.

Both builds of `c_core.py` matched one another byte for byte. Of 6,796 lines, the only other differences from CPython were two subclass size rows (`size 56 24 24` versus `size 80 80 80`, exempt under dialect spec section 2). All 68 exact floats printed `size 24 24 24` on all three. No other differences in the 4,624 pairs or in struct, JSON, copy/deepcopy, Decimal, Fraction, mixed dict/set keys, format, statistics, sorting, sums, subclass dispatch, weakrefs, exception args, generators or locals snapshots. All three reject payload syntax in float.fromhex. The explicit payloads came from struct.unpack.

`val/c_bits.py` visits both signs, all 2,048 exponent fields and 11 significands, including NaNs and the reserved positive lower endpoint. It checks bytes after list storage, hexadecimal round trips for finite inputs and value hashes. All three printed `45056 45056 45055` (held, distinct ids, distinct set entries including a single entry for both zeros), followed by 4,096 identical rows of hashes with NaNs omitted from hashing. All stderr empty, all status 0.

**math.nextafter skips steps validation, callbacks and zero steps.** `val/c_nan.py` shows the same early return with an ordinary quiet NaN. For `math.nextafter(1.25, float.fromhex('nan'), steps=k)`, the output after each argument label is below. The float results are raw binary64 bytes.

| k | CPython | Default and checked words |
| --- | --- | --- |
| 0 | `out 3ff4000000000000` | `out 7ff8000000000000` |
| 1 | `out 7ff8000000000000` | `out 7ff8000000000000` |
| −1 | `ValueError ('steps must be a non-negative integer',)` | `out 7ff8000000000000` |
| 1.5 | `TypeError ("'float' object cannot be interpreted as an integer",)` | `out 7ff8000000000000` |
| Step() | `index` then `out 3ff4000000000000` | `out 7ff8000000000000` |

For all 16 ordered pairs the callback printed 16 times on CPython and once on each build. Both builds printed the same 177 lines versus CPython's 192. All stderr empty and status 0. This predates the step. The two NaN checks in math.py precede _index(steps) and the zero test. The program also reproduces the sign difference for addition and multiplication and the signalling NaN result with no steps argument in both builds.

`val/c_inputs.py` gives 1.25, +0.0, 1e300 and −0.0 to 80 operations each, including invalid receiver, callable, class, index, iterable, mapping, buffer and weakref positions. All three printed 320 identical rows with empty stderr and status 0. This variant omits the unsupported GC calls in `c_bad.py` and isolates object.__hash__ below. In `c_bad.py` both builds printed the same first 75 lines as CPython before `bella: not implemented: gc.is_tracked (the cycle collector: step 3c)` (70). With the extra argument, CPython printed `trace True`, `frame True`, `locals 1.25`, `1.25`. Both builds printed `trace True` then stopped at `bella: not implemented: traceback.tb_frame` (E-02, 70). CPython completed both runs with empty stderr and status 0. I count neither stop as a finding.

### Checked build abort in object.__hash__

**This step, word build only.** `val/c_hash.py` calls `object.__hash__(x) == object.__hash__(x)` directly. CPython and the default build have empty stderr and exit 0 with this stdout.

```text
0x1.0000000000000p-255 True
-0x0.0p+0 True
0x1.4000000000000p+0 True
0x0.0p+0 True
-0x1.0000000000000p-255 True
```

The checked build prints only the first two lines, then aborts on 1.25 with status 134 (SIGABRT) and stderr `bella: a float in the word was taken for an object`. A repeat of the binary produced identical output and status. This is separate from the ordinary hash(x) path, which passes `c_bits.py`. The existing `object_hash` at runtime/src/types.cpp:1752–1757 converts `self.object()` to an integer and shifts it. This step introduced packed operands that trip the check inside Obj::object(). The code reads a pointer value here. I have not established a crash with checking disabled.

## 4. IDs and reprs

Both builds of `val/c_ids.py` reproduce a missed case of RL-1258. The first boolean checks the capsule's own repr and the second checks object.__repr__ on the same value.

| CPython | Default and checked words |
| --- | --- |
| `datetime_CAPI True True` | `datetime_CAPI False True` |
| `_ucnhash_CAPI True True` | `_ucnhash_CAPI False True` |

All three exited 0 with empty stderr. All other lines agreed. This is older code missed by this step. `runtime/src/unicodedata.cpp:1479` still uses %p on the full pointer in capsule_repr. Both modules use capsule_new. `id_bits` for heap objects still halves that pointer. A consistent renaming under D-01/D-02 must preserve the relationship (dialect spec section 2).

The other 78 lines of `c_ids.py` agree exactly. The program checks ordinary and slotted instances, functions and lambdas, code, generators, properties, cells and contents, weakrefs and proxies, memoryviews, context variables, tokens, locks, iterators and method receivers. The live pool prints `live 4990 4990 True True`. Ten rounds of allocation left every id unchanged. All six negative int checks from −1 down to `-(2**63)` give `True True True` for positive id and agreement with object.__repr__ and the bound bit_length repr. The traceback check in `c_bad.py extra` passes up to the excluded frame access.

## 5. Document and commit claims

**docs/design.md:250**

> A float in the word (`BELLA_FLOAT_WORDS`, off by default; `docs/DECISIONS.md`, 2026-12-20) is every float but -0.0, the infinities, NaNs and magnitudes below 2^-255 or from 2^257 up, packed as Ruby packs its flonums; a NaN keeps an object, so it keeps its identity.

The precise rule needs three qualifications. Only exact floats qualify. Positive zero is packed despite its magnitude. Positive `0x1p-255` itself stays on the heap because its encoded word is reserved for +0.0. Its negative counterpart fits. See runtime/include/bella/object.hpp:101–114. `val/c_ids.py extra` uses id modulo 4 as a diagnostic per id_bits (heap 0, packed 2). All three runs exited 0 with empty stderr. The relevant rows give the following residues. The final boolean checking object.__repr__ is true throughout.

| Input | CPython | Default | Checked words |
| --- | ---: | ---: | ---: |
| +0.0 | 0 | 0 | 2 |
| −0.0 | 0 | 0 | 0 |
| 0x1.fffffffffffffp-256 | 0 | 0 | 0 |
| 0x1.0000000000000p-255 | 0 | 0 | 0 |
| 0x1.0000000000001p-255 | 0 | 0 | 2 |
| −0x1.0000000000000p-255 | 0 | 0 | 2 |
| ±0x1.fffffffffffffp+256 | 0 | 0 | 2 |
| ±0x1.0000000000000p+257 | 0 | 0 | 0 |

These numeric differences are permitted by D-01. The finding is the stated boundary.

> Seven programs of phase 2.5 (`mandel`, `nbody`, `spectral`, `matmul`, `collatz`, `sieve`, `words`) went from 1.6-6.5 of CPython's time to 0.5-3.3.

The commit's listed times give a starting minimum of 74/44 ≈ 1.68 and maximum of 42.8/6.9 ≈ 6.20. The stated starting interval contains the figures but its endpoints are loose if intended as rounded extrema. The ending figures explicitly refer to packing enabled in the commit. I did not repeat the benchmarks.

**docs/DECISIONS.md:2531**

> Taken with them: A is built behind a build switch, every test run with it on and off, and measured on real programs before it becomes the default.

This is supportable as an acceptance condition. As a claim of completed testing, “every test” exceeds the commit's evidence. It names both modes for targets and describes a full compiled corpus before the repr fix and selected groups after. It does not record every check in both modes on the final tree. The approximate size language here is less specific than design.md.

**Commit 45d4e21a**

> One number (id_bits) is now both; id() of a negative int is no longer negative.

The first clause misses the two capsules above. The negative int claim held for the sampled values.

> In a program's units (compiled with optimisation), + - * // % of two immediate ints, + - * / of two floats held in the word, the six orderings of either pair, o[k] and o[k] = v of an exact list (a tuple too when read) by an immediate int within it, and a local's load are done in place (rt::arith, rt::order, rt::subscript, rt::store_subscript, an inline rt::load_fast); anything else goes to the protocol from the start, where nothing has run yet.

The arithmetic statement needs the exceptions given in design.md. For example, arith requires a strictly positive divisor for integer // and %, a nonzero divisor for float / and an in-range result. The generated calls are visible in c_arith.cpp. “Nothing has run yet” means no Python callback or protocol effect. The C++ arithmetic can already have been evaluated to test whether its result fits. The corpus agreement sentence is limited to the named runs. My additional programs do not refute those runs.

## Verdict

Keep float packing off by default. The checked build aborts on a valid object.__hash__ call with a packed float. The repr repair also misses PyCapsule in both builds. Both builds skip tuple index conversion on assignment, disagree with CPython on the NaN chosen by some sums and products, and return early from math.nextafter for NaNs. The latter affects ordinary return values, exceptions and calls into user code.

The int and mixed arithmetic sweep, in-range list and tuple reads, list stores including reentrant finalizers, binary64 storage sweep and live id checks passed in both builds. The packing boundary needs a more precise description. No implementation or documentation files were changed and no commits were made.
