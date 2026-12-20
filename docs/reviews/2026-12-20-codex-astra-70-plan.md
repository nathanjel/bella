# Bella review A70 (the plan of Question 95's steps: H, the kind on every table, K): codex, gpt-6.3-astra, high effort

*Copied into the repository by the session on 2026-12-20; the reviewer's text follows unchanged, then the plan it was given. It validated the plan before the steps were committed, in a worktree at `7ce26c6`, by Python programs that say where CPython and the compiled program stood and where the plan's rules would go wrong; the run went to its end (8 programs). Reviews are input, not authority: what was taken from it is in the review log's row of A70.*

---

# Review A70 of PLAN-95

The checkout is `7ce26c6` (the plan names `df5eaa5`). These are baseline results. No proposed optimization was installed. All paths below are in `val/`. Reproduce with `PYTHONHASHSEED=0 bash val/run.sh d_edges` and likewise for the other stems. Raw streams are `.pyout`, `.pyerr` vs `.out`, `.err`, statuses `.pystatus` vs `.status`. Exclude the build driver's `[rj: ...]` line from program stderr. S and G denote str and general, followed by slots. CPython sizes only are evidence of kind.

## D, first boundary

`d_edges.py` tests “a general table | never a str table again, but through clear()”. After deleting 0 from `{0: 0}` and updating from a fresh two-string dict, CPython prints `empty-general plan G8 bytes 184 keys ['a', 'b']` (S8, G8 would be 224) and `walk empty-general ['a', 77]`. An empty destination can take a clean source's table even if the destination had allocated general storage. Give the clone rule priority.

Bella prints `empty-general plan G8 bytes 248 keys ['a', 'b']` and `walk empty-general ['a', 'b', 'error']`. Both exit 0 with empty program stderr. The walk is D-48. The CPython result contradicts the absolute wording irrespective of the baseline. The same program's `grow-general` predicts G8 if the four incoming entries trigger an estimate for five. Actual CPython 352 (G16), Bella 456, both walk `['x', 'a', 'b', 'c', 'd', 'error']`. In fact four does not exceed the total capacity five. The tombstone uses the last available place, forcing ordinary growth on insertion.

## D, constructors and growth

`d_sweep.py` prints 5,346 size rows on each side. Format is `size n/source/operation prediction measured bytes`. A question mark in prediction leaves an unspecified path open. On Bella the measured column is meaningless. On CPython it decodes `getsizeof` including the extra storage of the three collection subclasses. All 5,346 CPython sizes decode. The comparison covers every arity 0 through 20, first/middle/last positions coalesced where identical, plus ten paths per source including the original. The script, its two stdout files and the row names below give the complete paired observations.

* “a display, keyword arguments ... more than five pairs” needs a boundary. `size 16/display15/base G32 G64 1168` vs Bella `size 16/display15/base G32 ? 776`. CPython also gets G64 at 17–20 with the last key an int, as do the copies. G32 would be 632. At 15 it is G32. In a long run the first 16 or 17 pairs are incremental, then any tail is a separate run. A late int resizes for 3 times live count. The current `pipeline/l2/lower.py:dict_display` already makes this distinction. Apply the presize rule to each BUILD_MAP alone. The discrepancy in predicted size is a plan issue, the Bella byte count is incidental.
* “cloned when clean” needs both a destination and density test. `4/display3` is G16 (352) and its copy is G16, yet `size 4/display3/dict G16 G8 224` (same for unpack, or, up0, ior0 and at five pairs). An empty destination, combined tables, no holes in the source, and either 8 slots or too many live entries to fit at half size are the relevant fast path in the current merge code. A dense copy can also keep holes. Do not equate copy with merge.
* Complete the routes for “fromkeys of a dict; of a set” with exact frozenset (G, even empty), and distinguish an empty dict input (S8 for an empty ordinary source) from list or str (unallocated). All-string nonempty pairs, zip, generic mapping, comprehension, list and str fromkeys, keyword, JSON, Counter, defaultdict and OrderedDict base rows give S8/S16/S32 at 1–5/6–10/11–20. Exact set and frozenset give G at the same thresholds. A general dict with its int deleted still gives G through exact-dict fromkeys (`d_edges`, 224 vs Bella 248, same walk). A str subclass replacing an equal key, including setdefault on a hit, leaves S8 (184 vs 296). Distinguish insertion from replacement as planned.

Bella's corresponding `4/display3/dict` line ends `G16 ? 296`. Both sides walk `['k0', 'k1', 'k2', 3, 'error']`. Bella's empty frozen/dict rows both end `? 200`.

`d_space.py` tests “when the room is short, rebuilt, general when the other's is” with a general source containing only strs. Compare the source length to the destination's **total usable capacity** before the merge. For a one-entry S8 plus five from G8, CPython prints `merge 1 5 free G capacity S 272` then `['A', 'b', 'c', 'a', 'e', 999]`. Bella ends the size line with 456 then prints `['A', 'd', 'b', 'c', 'a', 'e', 'error']`. Six from G16 gives 352 vs 456, both `['A', 'd', 'f', 'b', 'c', 'a', 'e', 'error']`. The current runtime already tests total capacity. Retain that predicate when adding the kind. Ordinary growth mid-merge keeps the destination kind until an actual non-str insertion.

“keyword arguments” needs to distinguish call binding from a display merge. For three keys originating in a G8 set-derived dict, `repack 3` in CPython gives 224 and `['c', 'a', 'b', 'error']` for `dict(src)`, `{**src}` and `fromkeys(src)`, but 184 and `['c', 'b', 999]` for pairs, `grab(**src)` and `dict(**src)`. Bella gives 272, 272, 296, 296, 296, 296 respectively and the error walk for all six. This also tests G sources with no surviving non-str keys.

For “a split table's end”, do not interpret a split size as a combined size. `d_space` gives `size split 3 296`, `size popitem 2 832`, `size splitclear 2 280`, `size combined 4 352` vs Bella 296, 296, 248, 296. CPython keeps shared storage on clear, converts on popitem to S64, and on an int after three live keys to G16. Local vars, class-body vars, class proxy copy, fresh module and globals are S8, S16, S32, S8 and S64 in this program. Both D sweep programs exit 0 on both sides, program stderr empty.

## D, mutation and collisions

“C-6-35 (walks of ordinary dicts ... `__eq__` calls in order ...)” should cover all of these paths. `d_sweep.py` changes the source via the first value's repr, JSON default or comparison, or a colliding destination key during update. Of 31,474 non-size rows the unequal counts are 3,080 loop, 3,044 repr, 3,080 update, 2,972 JSON, 177 equality and 492 probe. These are baseline regression targets consistent with D-48, including earlier conversions that still affect an already-general table. No claim of a separate defect from these counts.

| Row suffix | CPython stdout | Bella stdout |
| --- | --- | --- |
| loop 3/display/base | `['k0', 'k2', 999]` | `['k0', 'k1', 'k2', 'error']` |
| repr same | `{'k0': X, 'k2': 1, 999: 2}` | `{'k0': X, 'k1': 1, 'k2': 1, 999: 2}` |
| update same | `True ['k2', 999]` | `True ['k1', 'k2', 999]` |
| json same | `{"k0": 3, "k2": 1, "999": 2}` | `{"k0": 3, "k1": 1, "k2": 1, "999": 2}` |
| eq 1/display/base | `True True` | `False True` |
| probe 6/display/base | `121312. False 112. False 112. False` | `121312. False 11112. False 112. False` |
| d_space first globals-walk | `['_one', '_three', 999]` | `['_one', '_two', '_three', 'error']` |
| d_space loop popitem | `['a', 999]` | `['a', 'b', 'error']` |

Probe digits are the receiver tags printed by `__eq__` during insertion and membership for hash("k0"), 42, then 0. Class body and locals also differ. Split, split copy, module and proxy walks agree here. Subsequent globals walks agree once the table has already converted.

## D, unregistered difference found by testing dispatch

`d_checks.py` shows why “fromkeys of a dict; of a set ... always general” must specify **exact** input types. These are differences in returned keys and calls to user code. They are independent of D-48 and of the size model. Both processes exit 0 with empty program stderr. The following are consecutive stdout lines in each named block, separated here by slashes.

| Source in dict.fromkeys | CPython 3.15.2 | Bella |
| --- | --- | --- |
| set subclass with its own iterator | `iter set / CustomSet 184 ['other']` | `CustomSet 296 ['a', 'b', 'c']` |
| frozenset subclass with its own iterator | `iter frozen / CustomFrozen 184 ['other']` | `CustomFrozen 296 ['a', 'b', 'c']` |
| set subclass with inherited iteration and a logging str key | `start PlainSet / hash tag / ['tag']` | `start PlainSet / ['tag']` |
| overridden iteration on the logging key cases | `start CustomSet / iter set / ['other'] / start CustomFrozen / iter frozen / ['other']` | `start CustomSet / ['tag'] / start CustomFrozen / ['tag']` |

Exact set and frozenset reuse the stored hash on both sides. A dict subclass with its own iterator correctly produces `iter dict` then the other key on both. CPython's exact frozendict from the general source yields G8 through fromkeys as well. A plain subclass of set or dict with only exact str elements yields S8. The dict branch at `runtime/src/call.cpp:1379` excludes subclass instances. The set branch at line 1390 tests only `Kind::Set`. Restrict stored-hash reuse there to exact set and frozenset, and iterate subclasses, including ones inheriting iteration. Include these outputs in C-6-35. Omitting individual rules in the existing plan would miss the incorrect dispatch common to both variants.

## D, further namespace checks

`d_routes.py` applies copy, dict, fromkeys, unpack, both union directions relative to a new operand, in-place union and update to local, live global, class-body, proxy-copy, instance and module dictionaries. It checks each result and the original. The live original is cleared and restored from a backup after each destructive test. Of 324 non-size lines, 27 loop, 22 repr, 30 update and 21 JSON lines differ. Equality and probe lines agree. For example, `instance constructor loop` gives `False True False` vs `True False True` (second key visited, replacement visited, RuntimeError). The split copy's corresponding loop gives `False True False` on both sides. “copy() | cloned, or a new dict merged into” needs an explicit split-copy path. CPython prints `instance copy size 3 296` vs `instance constructor size 3 184`, Bella 272 vs 296. With 21 live globals in this file the original loop prints `False True False` on both sides, unlike the 26-name program. A full table can hide a missing conversion because ordinary growth also compacts it.

## H, releases

`d_rings.py` has 194 trials including actual starred-display LIST_APPEND, ordinary method append, comprehensions, nested transfers, back edges into the holder, collection during sorting, suspended generators and closures. Most trials collect with the container alive first, draining any candidates left over from ring construction. Both runs print 776 weak callbacks, 776 finalizers, 194 `end 0` and 194 `again 0`. Both exit 0 with empty stderr. In `case list delete`, both start `held 4`, CPython prints weak 2,0,3,1 then del 2,0,3,1, Bella weak 0,1,2,3 then del 0,1,2,3. Grouping by consecutive line type and comparing sorted members within each group gives identical results for all 1,315 groups. This preserves the callback-before-finalizer check and allows D-04.

I found no counterexample to the four eligible operations. “Whatever lets go of it later ... a pop ... is a whole decref” is too strong as a proof. A pop can transfer ownership straight into a result, and that result can be put in another container with another kept release. Follow the owning reference through moves. While a reachable owner exists, collection is unnecessary. The last outside path must eventually be dropped with candidate marking, be destroyed recursively, or be transferred again. This requires the holder itself to stay live through the release and the verifier to enforce the full eligibility predicate.

`d_transfer.py` is a stronger negative control for “kept on a set's item”. A subclass instance equal to 7, with inherited int hashing and equality and a back edge from a weakly watched Link, is parked in a list. A full collection drains earlier candidates. The only outside reference moves out by pop (`list_pop_m` returns `Ref::steal`). For `{7, parked.pop()}` this is the discarded equal object. CPython prints `before True / weak link / del equal / del link / during False / after False`. The same test with `{"x": [parked.pop()].pop()}` prints `before True / during True / weak link / del equal / del link / after False`. Require the first collection to distinguish these. A test retaining the object in a local or leaving an old candidate buffered can pass with the planted error.

The compiled H transfer control also finished with status 0 and empty stderr on both sides. All eleven cases match except that Bella prints `del link / del equal` in place of CPython's `del equal / del link` after the same weak callback. All print `after False`. The three duplicate cases and the discarded equal key print `during False`, the seven retained cases `during True`.

## K, display sites

`d_shape.py` exercises 256 generator iterations, 256 surviving independent dictionaries from a function, recursion, class execution, persistent and freshly defined defaults, duplicate and dynamic keys, and a 20-key display. It checks every surviving ordered item against a pairs-built reference. CPython prints `recursive 78` followed by the thirteen mappings, `saved 256 154240` and `fresh {'': 99, 'é': 100, 'é': 101, '🍐': 102, '中': 103, 'a\x00b': 104}`. A failed value computation twice precedes the duplicate display's first success. `duplicate {'é': 2, 'é': 1}` keeps the first position and the last value for the repeated code point. Eligibility must compare actual constant str values, with embedded zero and length taken into account, without normalization. A default is built per execution of its definition. The 20-pair site is subject to the same lowering boundary as D.

Bella prints the same K lines, passes all mutation and lookup assertions and differs only for the eight D-48 walks through the large display. CPython prints `a c d e f g h i j k l m n o p q r s t 99`, Bella `a b c d e f g h i j k l m n o p q r s t error`. Both exit 0 with empty program stderr. No semantic counterexample to K for eligible nonempty BUILD_MAP sites. “The kind is str's” needs the zero-pair exception from D, and “for a display” should mean a lowered site with its own constant keys. Calls made by the probe objects are lookups after construction. They do not contradict “no key is compared” during construction.

## What the checks can miss

* D says “a walk with a deletion gives the places”. In `d_checks.py` a two-int dictionary after zero, one or two insert/popitem pairs has CPython size 224, keys [0, 1] and walk `[0, 1, 'error']` in all three cases. After two more insertions the walks are `[0, 1, 2, 3, 'error']`, `[0, 2, 3, 90]`, `[0, 1, 2, 3, 'error']` respectively, sizes 224, 224, 352. Copy and merge preserve the distinction. Check taken/usable directly and continue traces across growth. Use a fresh replay for destructive observations. The same kind and live entries can also hide a different probe layout.
Bella matches all twelve opening and later walks in the popitem control, with initial byte counts 248, 296, 296 and later 296, 296, 360 for the original. The reentrant lookup controls also agree, including two `eq match` lines per operation after the key comparison clears and repopulates the table.

* H's “wf2 refutes a wrong one” needs the value operand specifically, distinct exact constant keys for BuildMap, and a live holder through the release. Test a duplicate map, map key, ListAppend target, nonconstant key and a release separated from the store by a reentrant operation. A set mutation alone cannot exercise these. Measure candidate counts internally too. The unoptimized baseline passes the finalizer test.
* K's “a shape from a display with equal keys” plant misses a stale value, sharing mutable indices, stale hashes, wrong site reuse, and retaining a first-run value forever. Exercise lookup after mutating a sibling, assert the first value can die, and verify a cache hit on the second execution. Otherwise always falling back to ordinary build passes. Include threshold, failed evaluation and normalized-text lookalike rows.

All eight programs pass `.venv/bin/mypy --strict val/d_*.py`. All 16 executions exit 0. For every pair the program stderr streams are byte-for-byte empty after removing the single driver line. All comparisons use seed 0. The examples distinguish the measured baseline from predictions about code that has yet to be written.

## Verdict

Revise D before using its table as the oracle. Fix the set-subclass dispatch error or register it separately. Specify exact input types, when an empty destination can take a replacement table, capacity versus remaining space, split storage and the BUILD_MAP boundary. Test clone and insertion paths with the same keys, including general sources consisting entirely of strings. Keep the existing D-48 regressions and require the behavior rows to converge when retiring D-48.

H looks sound for the proposed restricted operations. Strengthen the move argument, enforce all eligibility conditions in wf2, and use the drained-candidate and callback controls. K looks sound for nonempty eligible lowered sites with private mutable storage. Explicitly exclude the empty table and check successful reuse, fresh values and independent mutation. These baseline runs cannot establish that future code actually takes either optimization.


---

## The plan it was given

# Question 95's steps: H, the kind on every table (D-48 ended), K

In this order: K's kept table needs the kind.

At `df5eaa5`. The author chose: `json` by H, then K; D-48 fixed in the runtime.

## H. A value the container holds is let go of without becoming a candidate

Today (`pipeline/l2/lifetimes.py`, `pipeline/backend/cpp.py`): a display or an append takes a count of each value; the
temporary is then released, in CPython's order, by `t = Ref{}`. A container's count goes 2 -> 1, which makes it a candidate root
of the collector (`possible_root`), once. In `json`'s row each of 20,000 dicts and lists is one, and the collector runs.

Change: `G.Release` gets `kept: bool = False`. The lifetimes pass sets it where the released temporary is a value the operation
just put in a container that nothing of the program's can have taken it out of:

* `BuildList`, `BuildTuple`: every item;
* `ListAppend`: the value;
* `BuildMap`: a value, when every key is an exact str constant and they are distinct.

Not `BuildSet`, `SetAdd`, a map with other keys: an equal key may have kept the value out, and the object may be garbage already.
Not `MapAdd`: the finaliser of a value it replaces runs between the store and the release, and may reach the dict (`gc.get_objects`).
The emitter writes `rt::release_kept(t)`: the count lowered; at nought the whole `decref`, otherwise nothing more. The place and
the order of every release stay as they are, so no death moves. `wf2`, `pretty` and eval2 treat the flag as a release; `wf2` refutes a wrong one: the release follows its operation with nothing but other releases
between, the temporary is one of its items, the operation is one of the four.

Model first: the rule and its proof in `refmodel/collector.py`, and a lockstep operation that puts an object of a ring in a
container, releases it so, and collects. Case `C-9-19`: a value that is in a ring put through each of the four and each of those
left out, the container let go of in each way, `gc.collect()`, the finalisers' log.

Why it is sound: a candidate is needed only where a count lowered above nought may leave a garbage cycle. The container is held
by its own temporary (or, for an append, by the list's holder), so the value is reachable from something alive when it is
released. Whatever lets go of it later, the container's death, a `pop`, a replaced entry, is a whole `decref` and marks it then.

What can be seen: when a collection runs (D-04).

## K. The table of a display whose keys are distinct constant strs, kept at its place

`build_map` inserts each pair: three allocations for the entries of a three-key dict as the vector grows, a probe and a hash for
each key. Change: for a display whose keys are all exact str constants, distinct, the emitter writes
`rt::build_map_at(BELLA_DICT_SHAPE(), {keys}, {values})`. The first run builds the dict as today and keeps, at the place, the
index table and the hashes; later runs reserve the entries once, write them, and copy the index table. The same table as the
inserts make: the size is the pairs' (C-6-33), no key is compared (they are distinct and exact), `taken` is 0, the kind is str's.
The shape holds no reference: its keys are the unit's constants.

## D. The kind on every table (RL-1203, RL-1249; D-48 ended)

CPython's table is a str table (`DICT_KEYS_UNICODE`) or a general one. `DictObject` gets `bool general`, and a namespace's
`Cells::general` becomes that one fact. Where CPython decides:

| Where | Rule |
| --- | --- |
| a new dict, `clear()` of a combined one (`Py_EMPTY_KEYS`) | no table; the next insert makes one of 8 slots, general when its key is no exact str (`insert_to_emptydict`) |
| a new key that is no exact str, in a str table (`insert_combined_dict`) | rebuilt for three times the entries in use, general; then, when no room is left, rebuilt again as below |
| `_PyDict_NewPresized` (its callers in CPython's tree, mapped one by one) | more than five entries asked for: a general table from birth |
| no room left | rebuilt for three times the entries in use, the kind kept |
| a display, keyword arguments (`_PyDict_FromItems`) | more than five pairs: a table for that many, general when any key is no exact str |
| `update`, `|=`, `dict(d)`, `{**d}` (`dict_dict_merge`) | cloned when clean, the kind with it; otherwise, when the room is short, rebuilt, general when the other's is |
| `fromkeys` of a dict; of a set | rebuilt, general when the other's is; always general |
| `copy()` | cloned, or a new dict merged into |
| a split table's end | by an insert: rebuilt for three times the entries, general when the key is no exact str; by `popitem`: rebuilt at the shared keys' size, 64 slots |
| a general table | never a str table again, but through `clear()` |

Cost: one test at each new key (a flag, then the key's kind when the table is a str one), none at a lookup or a replaced value.

Model first: `refmodel/table.py`, `RefTable`, a transcription of those functions (entries with their deleted places, slots, kind,
usable room), checked against CPython after every operation by what shows: `d.__sizeof__()` gives CPython's table size and kind,
and a walk with a deletion gives the places. The lockstep gets an operation that runs a list of steps on a fresh dict (exact strs,
a str subclass's objects, ints; store, delete, popitem, setdefault, update, copy, clear) and compares entries, deleted places,
slots and kind with the header's.

Then `rebuild` takes the kind, `dict_resize_estimate` too, and the callers in `ops.cpp` and `call.cpp` pass CPython's.

Cases: `C-6-35` (walks of ordinary dicts as a key of another type goes in; `__eq__` calls in order on full-hash collisions after
each way a table is made). The sweep of review A68 then has no row that differs (111 today), and D-48's own program (`test_review_2026_12_11_a57.py`, seed
293) agrees.

## Also, in the same header change

`incref` inline in `detail::probe` again (0.6M calls a repetition of `dicts`, lost in `df5eaa5`).

## Checks

Per step: the case on its legs, lockstep (several seeds, sanitized, with cycles), selftest, lint, verify, staging, the related test
modules, the six targets, eval2's corpus (L2 changes: the flag), row counts and targets' counts, memcheck of the new cases and the
`json` row; the compiled corpus once at the end. Planted defects: `kept` on a set's item; a shape from a display with equal keys;
each rule of D's table left out.
