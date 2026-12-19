# Bella review A66 (Question 94's B1 and C as committed: `552bc35..0ab0d41`): codex, gpt-6.3-astra, high effort

*Copied into the repository by the session on 2026-12-19; the reviewer's text follows unchanged but for the host's paths. It reviewed the commit as the step's deliverable, in a worktree at `0ab0d41`. The provider's filter ended the run in its fourth area; the fifth, the documents' words, was not reached. Reviews are input, not authority: the verdict is RL-1242 in the review log.*

---

# Review of Bella 0ab0d41 and 85285d2

I compared fresh programs with CPython 3.15.2 in this worktree. Run `bash val/check.sh owners` (or supply several stems). It uses `val/run.sh` for `.venv/bin/python -P val/NAME.py` and `./r66-bella val/NAME.py`. Each program has the reference files `.pyout`, `.pyerr`, `.pystatus`, compiled files `.out`, `.err`, `.status`, and the generated `.cpp` under `val/`. The sole line removed to get `.stderr` is the wrapper's leading body count. A match means identical bytes on both streams and equal exit status. I use the parent source to date differences, without rebuilding the parent.

## 1. Parameters

First comparison, [owners.py](val/owners.py) matched all 431 stdout lines with empty stderr and exit 0. Seven direct bodies with parameters include `Stamp.move`, `one`, `two`, `three`, `five` and the driver. This covers rebinding a last owner, passing an alias twice, keeping the receiver in a list, return of a parameter or a fresh object, and recursion with the same argument and per-level locals. For example both print `drop 1` between `new replace` and `assigned replace`, while the recursive caller keeps 2 alive until after `drop side3`. The guard in `owners.cpp:1092` sends a bool to the boxed body. Four functions in this version did not get their own direct bodies.

[arity.py](val/arity.py) gives those four functions a one-turn range loop. All 445 lines matched, stderr empty, both exit 0. I checked the actual guarded calls of `one` through `eight` in `arity.cpp:2604–3099`, as well as the 11 direct bodies. Each arity has a body of its own. The program mixes int, str, float, Stamp, list, Optional and Union. The last two calls use a default and reordered keywords. They bind at the ordinary entry and then run the same parameter declarations as a direct call.

[unwind.py](val/unwind.py) matched all 220 lines, stderr `done\n`, both exit 0. Two direct bodies include the recursive `cross`, which swaps the two arguments and retains a new local at each depth. It unwinds through a catch and bare re-raise, and the handler explicitly drops the traceback. The control rows delete an argument and self, delete then read a parameter and catch UnboundLocalError, close over a rebound parameter, and reuse a parameter name both in a comprehension and in a list loop. These operations are boxed. In particular `pipeline/l3/lower.py:181–303,667–692` has no lowering for an explicit local deletion, try or arbitrary iterator loop, and rejects cells. Even the range loop in `walk` here reads by subscript, which keeps it boxed.

The new declarations in `pipeline/backend/cpp.py:491–523` still precede the other locals and frame guard. The guard can record a traceback before parameter teardown. `runtime/include/bella/runtime.hpp:1396–1405` owns the union member and releases its current value once, so rebinding still uses ordinary Ref assignment. I saw no shift in the last owner's release.

## 2. Class calls

[construction.py](val/construction.py) matched all 331 lines with empty stderr and exit 0. Nine direct bodies. `construction.cpp:1917,2174,2361,2479` use `construct_direct` for Parcel, the override Own, Fragile and a repeated argument. The inherited initializer at 2100 uses generic dispatch. The same Parcel initializer is reached with omitted default and reordered keywords. The constructor stores one argument in two attributes and calls a method. Both print `free D`, `free C` before `sent A`. A saved self is still usable after failure and traceback release. Without that escape, the partially initialized Fragile prints, on both sides,

```text
failure
free Z
free Y
finished X False
free extra
free X
after fragile
```

This tests the separate argument owners in the generated call and the extra shares made in `runtime/include/bella/runtime.hpp:1704–1713`. I found no constructor difference here.

## 3. Names

[spellings.py](val/spellings.py) matched all 32 lines with empty stderr and exit 0. I used each of `tvp0`, `tvp1`, `tva0`, `tv0`, `ref`, `Param`, `Owned` as a global, class attribute, method, parameter, local, keyword and nested function. There are ten typed bodies, nine direct bodies with parameters. In `spellings.cpp:506–513` the first four names acquire a `py` prefix. The others need no escape since the types use `rt::` and the member is selected through its holder. This confirms the draft collision fix at `pipeline/backend/cpp.py:75–76` in a different program.

## 4. What the three tests let through

### A descriptor under __del__ lives too long

[binding.py](val/binding.py) warms Bag with no finalizer, adds a descriptor and drops another Bag. Binding deletes the class attribute, leaving the descriptor's lifetime visible before the returned function runs. This is acyclic and happens in the middle of the program. The installed staticmethod, classmethod and plain function controls all agree. Both runs exit 0 with empty stderr. Both full stdout streams follow.

```diff
--- CPython 3.15.2
+++ Bella 0ab0d41
@@ -1,27 +1,27 @@
 warm
 payload 0
 attach d1
 binding d1 one
 removed
-descriptor dropped d1
 called d1 one
+descriptor dropped d1
 payload one
 second
 payload two
 attach d2
 binding d2 one
 removed
-descriptor dropped d2
 called d2 one
+descriptor dropped d2
 payload one
 second
 payload two
 more
 static
 payload 3
 class Bag
 payload 4
 plain 5
 payload 5
 payload 6
 end
```

**Already present at 85285d2.** Its `runtime/include/bella/object.hpp:3233–3239` is the same as lines 3285–3291 here. `release_attributes` takes a strong reference to the raw descriptor in `fn` across the entire call of the runtime hook. In unchanged `runtime/src/call.cpp:4139–4149`, `call_finalizer` replaces its own reference with the result of `descr_get`, then calls that result. The outer `fn` still holds the descriptor until after this call. The new class check at `object.hpp:3402` sees the attribute and takes the general path correctly. No D-01 through D-54 entry permits this order.

C-9-17 assigns a regular function. `World.op_finaliser` in `refmodel/oracle.py:849–875` gives a logging function or deletes the attribute, stores one tag and drops the replacement object. Neither exercises binding that removes the descriptor supplying the finalizer. The direct parameter test has no such finalizer either.
