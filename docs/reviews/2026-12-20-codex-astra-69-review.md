# Bella review A69 (walks, equality and names of an object's `__dict__`, `df5eaa5`): codex, gpt-6.3-astra, high effort

*Copied into the repository by the session on 2026-12-20; the reviewer's text follows unchanged. It validated the deliverable, the fixes of its own review A68, in a worktree at `df5eaa5`, by Python programs compared with CPython; the run went to its end (17 programs). Reviews are input, not authority: the verdicts are RL-1250 to RL-1254 in the review log.*

---

# Bella A69 at df5eaa5

I used CPython 3.15.2 and this worktree with `PYTHONHASHSEED=0 bash val/run.sh c_walk ...`. `bash val/c_compare.sh c_walk ...` compares the outputs byte for byte and checks status, removing only the build wrapper's leading `[r68: ...]` diagnostic from stderr. For each program in `val/`, the full CPython captures are `.pyout`, `.pyerr`, `.pystatus` and Bella's are `.out`, `.stderr`, `.status`. Attribution is from the commit and surrounding code, without a parent build.

The first names probe, `val/c_names.py`, hit a CPython SIGSEGV at line 71, calling `setdefault` with a str subclass on an empty instance dictionary whose class knows the name. The buffered run has empty stdout and stderr, shell status 139. I exclude that probe from the semantic verdict and continue in `val/c_text.py` with the affected combination skipped.

## 1. Suspended and nested walks

`val/c_walk.py` matched all 360 lines, with empty program stderr and exit 0 on both sides. Ten iterator forms at six positions experienced six changes. They include two different cursors on the same dictionary, nested forward and reverse walks that reinsert the outer key, deletion to empty followed by refill, a size error before refill, clear, and popitem followed by deletion and update. The six native forms also print reductions, copies kept through the change, and both kinds of length hint. Other rows suspend enumerate, zip, map and a generator expression. Each row prints the new reverse order.

The preliminary `val/c_iters.py` fed a two-character key to `ord` in map. Both printed the same 185 lines, then the same TypeError and exited 1. The traceback path and source display differ under D-06 and D-12. The complete sweep uses single characters throughout.

## 2. Widths and repeated deletion

`val/c_width.py` matched all 1,080 lines with empty stderr and exit 0 on both sides. A separate class per requested width (1, 5, 6, 10, 11, 29, 30, 31, 60) establishes the first object's name order. Each later object takes the names in reverse by one of four routes. After 321 cycles at the front, middle or end I printed every attribute and subscript lookup, length, and equality in both directions including comparison order. I checked copy, both union directions, fromkeys, setdefault, clear and update, popitem and full drainage. A further probe below follows iterators across edits after the table stops sharing keys.

### Finding 1. Walks after popitem or exhaustion of the class's keys

`val/c_after.py` differs on 505 of 1,800 lines. Both exit 0 with empty stderr. The operations that end sharing happen **before** either iterator is created. All keys are exact strings throughout, so neither D-48 nor RL-1249 applies. After both iterators have advanced once, the program moves the front entry to the back a specified number of times. The final dictionary order agrees. The remaining items and whether next raises can differ.

In the first pair below, popitem removes n0 from three entries, then the program moves the first key three times. In the second, a sibling has filled the class's keys and a new string forces a private table, then the program moves the first key twice. The bars separate the forward and backward tails.

CPython
```
3 0 0 3 n2 n1 ['n1', 'n2'] ['n1', 'dictionary keys changed during iteration', '|', '|']
3 0 1 2 n2 outside ['n0', 'outside', 'n2', 'n1'] ['n0', 'outside', 'n2', 'dictionary keys changed during iteration', '|', 'n0', '|']
```

Bella
```
3 0 0 3 n2 n1 ['n1', 'n2'] ['n2', '|', 'n1', '|']
3 0 1 2 n2 outside ['n0', 'outside', 'n2', 'n1'] ['outside', 'n2', 'n1', '|', 'n2', 'outside', 'n0', '|']
```

The differences break down as 104 after popitem, 104 after popitem on a copy, 97 after a new string, 97 after union with that string and 103 after the new string then popitem. All ten tested widths have differences, including 88 cases with no prior deletions across widths.

The cause appears older. In `runtime/include/bella/object.hpp` the old code just reset the shared pointer. HEAD's `unsplit()` also advances the layout counter, but still does no rebuild. Bella keeps its small backing table and its used capacity. In the three-entry example the third reinsertion reaches the five-entry limit of the initial table. `insert_new` rebuilds and packs the entries, changing which key is at position one. CPython's positions are consistent with more capacity after conversion. HEAD's new `close_up` still charges deleted entries to `taken`, but neither example needs a deletion before conversion.

`val/c_pop.py` reduces this to one object with three attributes. No callbacks or sibling are needed. Both exit 0 with empty stderr.

CPython
```
('c', 3)
a
{'b': 2, 'a': 1} b
RuntimeError dictionary keys changed during iteration
```

Bella
```
('c', 3)
a
{'b': 2, 'a': 1} a
done
```

## 3. Names and reentrant lookups

`val/c_names.py` and `val/c_text.py` both hit the excluded Bella stop for setattr by a str subclass (40 lines then exit 70). The latter completed on CPython (1,824 lines, exit 0, empty stderr). In `val/c_keys.py` I kept the original key on dictionary operations and used its exact string on attribute operations. All 1,824 lines matched, empty stderr, exit 0. This covers runtime joins, sys.intern, non-ASCII, empty, surrogate and embedded NUL names, two str subclasses, keys of type int, tuple and None alongside attributes, classes seeded in different orders and a class with more than 30 names.

`val/c_query.py` has 74 different lines out of 1,120. Both runs exit 0 with empty stderr. The class starts with just one known name and repeated allocations use up room for further names. Of the differences, 36 involving insertion of None in the comparison on the now ordinary table are consistent with D-48's missing rebuild. I exclude these. The other 38 break down as follows.

### Finding 2. A pop whose hash empties the dictionary calls equality on a missing key

The hash clears the live object's one-entry dictionary. The requested name belongs to a sibling.

CPython
```
1 2 H 1 True 77 H []
1 2 H 1 False 77 H []
```

Bella
```
1 2 H 1 True 77 HE []
1 2 H 1 False 77 HE []
```

This looks new. `dict_pop_m` in `runtime/src/call.cpp` checks for an empty dictionary before hashing. If hashing clears it, HEAD's `dict_pop` in `runtime/include/bella/object.hpp` now calls `lookup_empty` where the parent returned immediately. The class still knows the name, so `probe_split` runs the extra comparison.

### Finding 3. Popitem on an already ordinary dictionary restarts a lookup

In 36 rows the first equality callback pops the unrelated last entry. For example, a subscript lookup prints the following.

CPython
```
2 0 E 3 True 3 HE [('str', 'first', 1), ('str', 'query', 3)]
```

Bella
```
2 0 E 3 True 3 HEE [('str', 'first', 1), ('str', 'query', 3)]
```

This also looks new. `dict_popitem_m` unconditionally calls `dict_unsplit` on a nonempty dictionary. HEAD changed that from resetting the split pointer to calling `unsplit()`, which increments `layout` even if the pointer was already null. The lookup in `detail::probe` therefore restarts although its entry is untouched.

### Controls and reductions for findings 2 and 3

`val/c_shared.py` seeds all four names on the first instance. Only four of 1,120 lines differ, all for pop after a clear by the hash (states 1 and 2, both truth values, the same H versus HE above). All 36 popitem differences disappear when the table really has to stop sharing. Both exit 0 with empty stderr.

`val/c_short.py` makes both bugs change the answer. In rows 0 and 1, hashing clears the dictionary or deletes its last key. The extra comparison raises a caught ValueError. Row 1 also implicates HEAD's new call to `probe_split` when probing a table with indices but zero values. Rows 2, 3 and 4 pop an unrelated key on the first comparison, returning true once and false thereafter. Row 2 starts split and agrees. Row 3 uses a plain dict literal. Row 4 already stored an integer key before the lookup. Neither changes key type during lookup. Both runs exit 0 with empty stderr.

CPython
```
0 99 ['H']
1 99 ['H']
2 99 ['H', 'E', 'E']
3 7 ['H', 'E']
4 7 ['H', 'E']
```

Bella
```
0 unexpected comparison ['H', 'E']
1 unexpected comparison ['H', 'E']
2 99 ['H', 'E', 'E']
3 99 ['H', 'E', 'E']
4 99 ['H', 'E', 'E']
```

### Finding 4. Attribute lookup changes the comparison operand

`val/c_plain.py` first showed this in the completed rows before its final excluded stop on an overriding attribute name. For instance CPython printed `'' Loud 0 True 8 8 ['Plain', 'Plain', 'Plain']` and Bella printed `'' Loud 0 True 8 8 ['str', 'str', 'Plain']`. The first two calls are hasattr and getattr. The third is direct indexing.

`val/c_attr.py` has **no stop**. It stores a str subclass in vars(x) whose equality recognizes another str subclass, Plain. The lookup name Plain("q") has inherited str equality and hashing. Both exit 0 with empty stderr. Direct dict lookup succeeds on both, but Bella misses the attribute on hasattr, getattr and delattr, leaving it present.

CPython
```
eq Plain
17
eq Plain
True
eq Plain
17
eq Plain
0
```

Bella
```
eq Plain
17
eq str
False
eq str
0
eq str
missing
1
```

Older. The unchanged `attr_name` in `runtime/src/call.cpp` uses `intern(s->text)` for the attribute builtins, losing the original operand before dictionary lookup. This requires neither a hash collision between unequal strings nor a change during a walk.

## 4. Ordinary dictionaries changed by key callbacks

`val/c_sets.py` compares 34 operations, two hash distributions, hash and equality triggers at three positions and five mutations. The trace prints every call during the operation in order, including nested calls after the mutation marker `*`. Set contents are sorted only for display. In 1,125 of 2,040 CPython rows the mutation actually runs. Direct set and frozenset `|=` with a dict give TypeError before any callback. The sweep also tries `|=` with a keys view and dict with dict. Both exit 0 with empty stderr. Set update, symmetric difference update, intersection, difference, disjointness, subset, fromkeys and the dict unions all agree.

### Finding 5. A keys-view subset test retries after clear and reinsertion

The sole differing line is `b.keys() <= d.keys()`. An equality call clears d and restores the same key at the same entry index.

CPython
```
15 3 E 4 2 False ['p0', 'p2', 'p3', 'p7'] {d5: 6, d1: 7} Hp3 Ed0p3 Ed3p3 Hp0 Ed0p0 Hp7 Ed1p7 * Hd5 Hd1
```

Bella
```
15 3 E 4 2 False ['p0', 'p2', 'p3', 'p7'] {d5: 6, d1: 7} Hp3 Ed0p3 Ed3p3 Hp0 Ed0p0 Hp7 Ed1p7 * Hd5 Hd1 Ed1p7
```

`val/c_retry.py` reduces this to one key in each dict and changes the answer on the second call. Both exit 0 with empty stderr.

CPython (also identical on ten fresh runs)
```
False ['hash right', 'eq left', 'hash left'] [9]
```

Bella
```
True ['hash right', 'eq left', 'hash left', 'eq left'] [9]
```

The no-mutation control `val/c_restart.py` prints `True ['hash right', 'eq left'] [3]` on both, empty stderr, exit 0. This looks older. `dict_take_all` increments `layout` and `detail::probe` retries on a new layout even when the key at that index is the identical object. CPython's result is consistent with reuse of the same table storage, an inference. No program uses id(), set traversal or a change from string keys. HEAD's split-only branch does not run here.

## 5. What the words cover

`val/c_words.py` matched all seven lines with empty stderr and exit 0. A sibling seeds a, b, c and the test object receives c, b, a. Each row prints equality, the comparison order and the order in which clear releases the values. Both print

```
0 True ['a', 'b', 'c'] ['a', 'b', 'c']
1 True ['a', 'b', 'c'] ['a', 'b', 'c']
2 True ['c', 'b', 'a'] ['c', 'b', 'a']
3 True ['a', 'b', 'c'] ['a', 'b', 'c']
4 True ['c', 'b', 'a'] ['c', 'b', 'a']
5 True ['c', 'b', 'a'] ['c', 'b', 'a']
6 True ['a', 'b', 'c'] ['a', 'b', 'c']
```

[Design, line 172](docs/design.md#L172) says

> Once asked for, it is a `DictObject` that shares its class's keys (`split`), CPython's split table, and keeps three rules an ordinary dict has not.

This describes an instance's original dictionary while still split. Row 2 replaces the instance dictionary with an ordinary one before the first vars call. It uses insertion order. Exposure alone does not establish sharing.

> Its entries are the order its attributes were stored in with no place for a deleted one (`close_up`), so every walk by position, a loop's or a C function's, is where CPython's is after a deletion; an ordinary dict keeps the place.

The positional claim needs the condition that the table stays split. The ordinary table can also lose deleted positions on a rebuild. Finding 1 shows that the rebuild timing differs after conversion even with exact string keys throughout.

> The dict becomes ordinary (`unsplit`) as CPython's does: a key that is no exact str, a name the full keys cannot take, `popitem`, or `clear` once the object is gone.

Row 3 replaces an existing value with an equal subclass key and stays split. Row 4 inserts a new subclass key, removes it and remains ordinary. Row 1 catches popitem on empty and stays split. The triggers are **insertion of a new key** and **successful popitem**. The clear test in the code is whether the values are still embedded. Row 5 clears a copy while the owner lives and gets insertion order on refill. Row 6 clears the original and keeps shared order. Also, `dict_clear` resets the pointer directly. Finding 1 limits the claim about matching CPython's conversion.

In [the review log](docs/reviews/review-log.md), RL-1245's “Fixed (exact; a deletion from such a dict closes the gap, up to thirty entries, as CPython's does; nothing at any walk)” holds for deletion while split in my tests. It cannot certify walks after conversion. RL-1246's “Fixed (exact, one test a step)” understates the work if read as a cost claim. `dict_equal` calls `entry_of`, a linear identity search, for each class name on the split path, including missing values. Comparison order agreed. I found no further qualification for RL-1247 beyond its D-03 caveat.

RL-1248 says “Fixed (exact; off the paths a str's lookup takes, but for one test where a lookup finds nothing)” and “a dict that stops sharing keys counts as another table (`unsplit`)”. Findings 2 and 3 limit “exact”. A pop can need to stop before comparing any shared key, and the code also counts an already ordinary table as changed on popitem. RL-1249 explicitly concerns an ordinary dictionary receiving its first non-exact string key during a walk with deletion. I found no reason to widen that row to cover the all-string examples here.

## Verdict

Five unregistered differences. I would hold this step for findings 2 and 3, the two apparent regressions in callback behavior. Findings 1, 4 and 5 appear older. The remaining cases need fixes or explicit registration under Bella's rule. The clean reductions are `c_pop.py`, `c_short.py` (two findings), `c_attr.py` and `c_retry.py`. All 17 probe sources pass `.venv/bin/python -m mypy --strict val/c_*.py`. No tracked source or documentation was edited.
