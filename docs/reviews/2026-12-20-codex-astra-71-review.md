# Bella review A71 (H, the kind of every dict's table, K: `01a347a` to `d2a7f6f`, at `c5cfa1c`): codex, gpt-6.3-astra, high effort

*Copied into the repository by the session on 2026-12-20; the reviewer's text follows unchanged but for its links. It validated the deliverable of Question 95's steps in a worktree, by Python programs compared with CPython; the run went to its end (18 programs). Reviews are input, not authority: the verdicts are in the [review log](review-log.md), RL-1255 to RL-1257.*

---

# A71 at c5cfa1c

I compared CPython 3.15.2 and Bella with seed 0. Reproduce each stem with `bash val/run.sh e_width` then `bash val/e_compare.sh e_width`, substituting the desired names. Files in val/ hold the complete CPython streams and status (.pyout, .pyerr, .pystatus) and Bella's (.out, .stderr, .status). Only the driver's leading [r68: ...] line is removed from .err. Unless marked otherwise both statuses are 0 and both program stderr streams empty. Attribution uses the diffs and source, without a parent build.

## 1. K

`val/e_width.py` matched all 960 rows. Each of 40 literal widths ran 24 times. Every run checks ordered snapshots and subclass lookups, assigns the result as an instance dictionary, changes it during an items walk, exercises the eight requested mutations and passes keywords. Names include the empty string, embedded zero, non-ASCII, a 4,097-character key, and different strings that casefold alike. The generated C++ has 38 calls to build_map_at including submaps and auxiliary displays. Long literals also exercise incremental insertion.

`val/e_sites.py` matched all 440 lines. Six generators share a site with interleaved sends between value evaluations. A recursive value reenters the same display before it finishes. Three sites skip construction on a raised value on attempt one, two or three, then continue. Other rows include an inherited method on three classes, early returns from a value function, nested displays, a lambda, a comprehension and repeated keys including a constant addition. The checks mutate the results under reverse walks. There are 12 build_map_at calls in the C++ here. In 9ae9d60 the first successful construction sets ran, the second saves hashes and indices, and subsequent calls copy them. The output checks independence. It cannot alone establish a cache hit.

`val/e_interrupt.py` matched 459 lines. Separate sites force an early return from a value function or a raised exception on attempt one, two or three. Another display is interrupted by throwing into the suspended generator. A finalizer on each value logs deaths including the first successful result and failed constructions.

## 2. Tables

### Finding 1. A split dictionary can choose the wrong value on a full-hash collision

`val/e_probe.py` has 92 differing lines out of 1,490. A sibling seeds a single name. Query hashes to that name and either never matches or matches on the second comparison. No dictionary changes inside a callback. CPython prints

```
0 v11 0 None hee
1 v8 0 None he
1 v8 2 None he
```

Bella prints

```
0 v11 0 None he
1 v8 0 None heee
1 v8 2 9 hee
```

The letters are hash and equality calls. The live split dictionary and its copy each have 44 mismatches. Two variants with the name absent each have two. The ordinary dict(d) control matches in every row. This looks older. In runtime/include/bella/object.hpp, detail::probe follows the instance's small backing table for live values, while probe_split scans missing shared names linearly. CPython probes a 64-slot shared table, which can revisit a slot before reaching an empty one. The new SHARED_KEYS_SIZE in d0fab3a affects capacity and conversion, leaving those probes in place.

`val/e_tables.py` printed 2,772 lines on CPython (exit 0, empty stderr). Bella printed no stdout, exit 70, stderr `bella: not implemented: importing 'pickle' (the standard library: step 3b)`. Excluded. `val/e_sources.py` removes pickle. All 2,640 rows match across 20 paths, 11 widths and 12 seeds, with 14 mutation rounds per row. These include the literal control, constructor, comprehension, fromkeys on four container types and their subclasses, two copies, union, unpacking, vars, Counter, defaultdict, OrderedDict and JSON. Rows log surviving walks, exceptions, lookup results and collision counts. They mix exact strings, subclass strings, ints, tuples and custom keys.

### Finding 2. A class namespace loses its general table on exposure

In `val/e_space.py`, 199 of 1,584 lines differ, all on the class proxy copy. The live class body and globals arms match. CPython prints

```
proxy 0 0 None 1 0 ['work1', 'work2', 'work3', 'work4', 'work5', 'work6'] dictionary keys changed during iteration
```

Bella prints

```
proxy 0 0 None 1 0 ['work2', 'work3', 'work4', 'work5', 'work6', 'alt0']
```

`val/e_proxy.py` reduces this to inserting and deleting integer 3 in the class body. All six remaining names and their order agree. Take vars(cls).copy(), add one string, advance once, delete `__module__` and add 33. CPython prints

```
Mixed 1 `__module__` `__firstlineno__`
```

Bella prints

```
Mixed 1 `__module__` `__static_attributes__`
```

18 of 364 lines differ, confined to Mixed. A class with a string added then deleted agrees. In runtime/src/types.cpp:2652 class_dict_of constructs a fresh table from the surviving names when first requested (older, 6ed9635). That loses the table history. This particular extra compaction looks new to d0fab3a. Its insert_new rebuilds a string table at 33 even though CPython already made this table general. This is the kind of observable D-48 used to cover.

`val/e_bulk.py` attempted subclass keyword names (10,780 CPython lines). Bella exited 70 at the first call, empty stdout, stderr `bella: not implemented: a subclass of str as a keyword's name (CPython has it; the runtime does not yet)`. Excluded. `val/e_merge.py` removes those two calls. All 8,624 lines agree with a str subclass at each position in widths 3 through 46, before and after removing it. Lookups with chosen hashes, mutation during iteration, fromkeys, merges, and keyword calls with the remaining exact names agree.

## 3. H

All raw streams and statuses match, including collection counts and ordering even where D-04 allows variation.

* `val/e_life.py` produced 1,284 lines from 192 trials. It pairs rings and acyclic controls in six constructions through lists, tuples and dicts, including starred lists, a comprehension and append. It tests return of either or both owners, exceptions, suspension inside the display, close, throw, exhaustion and loss of the generator. The C++ has 32 release_held calls. With the two rings returned together then dropped separately, both print `[] 4 ['wA', 'dA'] [0, 1]` followed by `[] 4 ['wB', 'dB'] [0, 0]` for kind 0. The acyclic counterparts print `['dA', 'wA'] 0 [] [0, 1]` and `['dB', 'wB'] 0 [] [0, 0]`.
* `val/e_death.py` matched 378 event traces. This checks noncyclic lifetimes inside nested displays, duplicated keys and failed values across both sides of the incremental insertion boundary, plus starred lists and comprehension. Each trace records construction, death, weak callback, successful return or caught failure, and surviving weak targets.
* `val/e_revival.py` matched 360 lines in 48 trials. After a collection with the owner parked, a generator transfers it to another container and yields. The caller drops the generator or the yielded container first. Odd-numbered finalizers save the object inside another nested display. A new weak reference checks the next collection after the saved reference is released.

## 4. Attributes

`val/e_attrs.py` matched all 715 lines, including equality comparison order on the original, shallow and deep copies, while populated, part-drained, empty and refilled. The same object resumes attribute stores after popitem empties its exposed dict and after deletion and reassignment of `__dict__`. `val/e_pickle.py` adds a pickle round trip to each snapshot. CPython printed 715 lines, exit 0, empty stderr. Bella exited 70 with no stdout and stderr `bella: not implemented: importing 'pickle' (the standard library: step 3b)`. No claim about compiled pickling.

`val/e_detach.py` matched all 196 rows. Each row makes a new class. The tests include reassigning the very same dictionary, installing it on a second live instance, detaching it from the original owner, shallow and deep copies, successful and unsuccessful popitem, clear and reverse-order attribute refill. The comparison trace tests whether the class order still governs equality.

### Finding 3. A key inserted by equality remains in iteration but disappears from lookup

All 15 rows of `val/e_refill.py` differ. In the following row an object's exposed dictionary was first emptied by popitem. Store 0 and a distinct K, both hashing to zero, then delete 0. While setattr stores the empty name (also hash zero), `K.__eq__` puts back 0 with value 7. The dictionary always contains K during this lookup. There is no clear or empty-and-refill inside the lookup.

CPython

```
1 3 {K: 2, 0: 7, '': 3} 7 3 ['str', 'int', 'str']
```

Bella

```
1 3 {K: 2, 0: 7, '': 3} None 3 ['str', 'int', 'int']
```

The two results after the repr are d.get(0) and getattr(x, ''). The same failure occurs with direct store, setdefault, update and in-place union, also on an assigned ordinary dictionary and an instance dictionary converted by insertion. This looks older. In runtime/include/bella/object.hpp detail::probe remembers a dummy slot in free_slot before comparing K. The callback fills that slot without changing layout or K. The outer insert_new uses the remembered slot again, leaving the entry for 0 in entries but unreachable by its hash. The remembered slot predates H, D and K (59433a8). The new conversion branch is unnecessary to this case.

`val/e_words.py` also shows finding 3 on an ordinary literal, without an attribute access. CPython prints `0 [2, 7, 3] 7 3`, Bella `0 [2, 7, 3] None 3`. Both print `1 [2, 3] None 3` when K hashes to 1 instead and there is no callback during the store.

## 5. The words

[Design, line 172](../design.md#L172) says

> Where a walk goes on after the dict changed under it, and how many keys a lookup compares where their hashes are equal, follow the table, so a `DictObject` keeps CPython's: the same slots, the same places of deleted entries, rebuilt at the same inserts.

Finding 1 contradicts the comparison claim for shared keys. Finding 2 contradicts the rebuild and position claim for a copy of a class namespace. Finding 3 contradicts the slot claim even on an ordinary table.

> A table is one of exact strs or a general one (`general`): the first key that is no exact str has it rebuilt, for three times its entries, and it stays general until `clear`; a display, `update`, `fromkeys` and `copy` make the one CPython's do.

The rule needs a new, unequal key inserted into an existing string table. Three times the live count is a sizing input, rounded up to a power of two with a minimum of eight. A presized display can start general. So can fromkeys of an exact set. Even without clear, an empty ordinary destination can acquire a string table from a clean source via dict_merge_dict and dict_clone_into (runtime/src/ops.cpp and runtime/include/bella/object.hpp). The model's _clone agrees. The paragraph's size check applies to the operations explicitly modeled. RefTable.find scans entries linearly and cannot check probe counts. A size check alone cannot establish slot contents.

[Dialect, v0.98](../dialect-spec.md#L527) says

> v0.98 (2026-12-20, the author's decision on Question 95): D-48 ends: a dict's table is rebuilt at its first key that is no exact str, as in CPython (section 11, C-6-35).

[Section 11](../dialect-spec.md#L297) says

> CPython 3.15.2 keeps a dict whose keys are all exact strs in a table of that kind and rebuilds the table at its first other key, which a compiled dict did not do; the number of times a Python `__eq__` runs on a collision showed it, and so did a loop that deletes a key and stores such a key. A compiled program agrees with CPython in both now.

The last sentence is too broad given findings 1 and 2. And the visible keys alone cannot tell the kind. Both sides of `val/e_words.py` print these same first two lines (trailing spaces omitted).

```
5 ['str', 'str', 'str', 'str'] a c d 99 end
6 ['str', 'str', 'str', 'str'] a b c d dictionary keys changed during iteration
```

Both displays have four identical surviving exact keys and equal values. Both replace 'a' with an equal subclass key's value. Only the six-pair display is presized general because of that operand. Consequently deleting 'a' and storing 99 compacts only the five-pair case. This is a wording issue in a passing test.

[Design, line 184](../design.md#L184) says

> One release makes none (`release_held`, 2026-12-20, Question 95's H): that of a display's temporary, or an append's value, whose object the container just took, since the container is held by a reference of its own when it runs and nothing is cut off; the lifetimes pass says which those are (`G.Release.held`) and `wf2` refutes any other.

Read “display” and “append” narrowly here. The checked cases in pipeline/l2/lifetimes.py and pipeline/l2/wf.py are BuildList and BuildTuple items, BuildMap values with distinct exact constant string keys, and a ListAppend value with a separate live target temporary. The verifier checks the preceding operation, operand and live holder. It does not by itself prove reachability through every later transfer. In val/e_life.cpp:782–808, the method call uses invoke_method_moving while the starred display uses list_append immediately followed by release_held. A source-level append need not take H. I found no timing counterexample.

The adjacent K paragraph also needs a scope qualification for “A dict display whose keys are distinct exact str constants makes the same table at every run. Its place in the generated code (`BELLA_DICT_SHAPE`) keeps that table's hashes and index slots from the second run on, and `rt::build_map_at` copies them into each later dict, so that no key is hashed, compared or looked for.” This describes each eligible nonempty BuildMap. pipeline/l2/lower.py breaks long runs into pieces and builds runs longer than 15 pairs incrementally. A 16-pair literal in e_width has no cached whole table.

## Verdict

Three unregistered semantic differences. I would hold the table step for finding 2, the apparent new walk discrepancy on a class namespace copy. Findings 1 and 3 look older and need fixes or registration. No observed regression in K or H. d28b1b2 adds conformance coverage and c5cfa1c changes the build cache. Neither looks responsible for these outputs.

All 18 sources pass `.venv/bin/python -m mypy --strict val/e_*.py`. Of 15 paired completions, ten programs matched byte for byte and five demonstrated the three findings. Three other probes reached the excluded stops above. No tracked files changed.
