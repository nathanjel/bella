# Bella review A68 (one-block instances, Question 94's A, as committed): codex, gpt-6.3-astra, high effort

*Copied into the repository by the session on 2026-12-19; the reviewer's text follows unchanged. It validated the deliverable, in a worktree at `ae9daf5`, by Python programs compared with CPython; the run went to its end (12 programs). Reviews are input, not authority: the verdicts are RL-1245 to RL-1248 in the review log; its remarks on the documents were taken.*

---

# Bella A68 review at ae9daf5

I compared CPython 3.15.2 and this worktree using `bash val/run.sh b_hooks ...` and `bash val/b_compare.sh b_hooks ...`. The latter compares stdout, program stderr and status separately, removing only the wrapper's first `[r68: ...]` line. The adjacent captures in val/ are `.pyout`, `.pyerr`, `.pystatus` and `.out`, `.stderr`, `.status`. Attribution is from `git show HEAD` and the surrounding code. I did not run a parent checkout.

## 1. Mutations during callbacks and suspension

`val/b_hooks.py` ran 288 rows, with all 288 ordered item lists equal. Each row printed the value finalizers too. Both exited 0 with empty stderr. The property setter and getter, descriptor setter and getter, attribute hooks, suspended generator, dict hash and sort comparison each ran with and without a mid-operation exception. The displaced value could inspect its owner, delete the incoming value, replace a neighbor, insert an outside name and restore the deleted name.

The only differences were 48 traces covered by D-46. For example, row `0 2 False` printed the same items and then CPython printed `['A', 'set', 'B', 'return', 'C', 'D', 'back', 'inside', 'again', 'end', 'odd']` and Bella printed `['A', 'B', 'return', 'set', 'C', 'D', 'back', 'inside', 'again', 'end', 'odd']`. The specialized store released the incoming value inside A's finalizer on CPython. Bella held it through the return.

## 2. Stores through the object and its dictionary

- `val/b_views.py` matched all 6,900 lines. It covers all 25 pairs and 125 triples with repetition over direct assignment, computed setattr, dictionary subscript, object.__setattr__ and vars.update. At every boundary it asks for the dictionary or replaces it. The dictionary operations themselves necessarily expose it if they come first. The three name patterns include repeated targets and an outside name. It also checks a retained alias and a detached dictionary after replacement, deletion and reinsertion.
- `val/b_bulk.py` matched all 952 lines. A sibling establishes a different key order before 476 trials varying how many instances have already been made and how many names arrive by dict update, iterable update or individual setattr. Both visible items and the unsorted finalizer traces agreed. Both programs exited 0 with empty stderr on each side.
- `val/b_switch.py` reached the excluded stop at its first change of class. CPython printed `Other [('a', 3), ('more', 4), ('b', 5)]` twice, empty stderr, exit 0. Bella produced empty stdout, `bella: not implemented: [P2+] __class__ assignment (spec section 3)` on stderr, exit 70. There is no compiled result for the stores after this change.

## 3. Class layouts

`val/b_types.py` matched all 142 lines. There are 128 combinations of conditional initialization, an ABC, reversed mixin precedence and a subclass with new slots or ordinary attributes. A slot in the subclass takes over a conditional base attribute. The other rows include defaulted, init-disabled, keyword-only, frozen and slotted dataclass fields, including a slotted dataclass inheriting a dictionary, a parameterized generic and an enum alias.

`val/b_bases.py` matched all 768 lines. It runs 64 combinations each on Exception, int, str, list, dict and tuple subclasses, checking the payload, item order and value deaths with optional replacement of the whole dictionary. Both programs exited 0 with empty stderr on both sides. Matching items alone cannot tell where a field lives. The header uses the separate field and name vectors for the five ordinary built-in payloads. An exception can have an Instance layout with cells for the base's fields.

## Follow-up to areas 1 and 2 — two unregistered differences

`bash val/run.sh b_walk` runs both reproducers in `val/b_walk.py`. Both runtimes exited 0 with empty program stderr. Six of 56 stdout lines differ. Both defects appear older. The patch changes how exposure obtains the ordered entries, but the exposed dictionaries show the same items in the same order. Neither dictionary algorithm below changed in this commit.

### 1. Comparing an exposed instance dictionary calls the wrong value first

`compare(mode, False)` writes z, b, a, last and compares vars(x) to a literal. CPython uses the shared keys' order (a, b, last, z), Bella the insertion order. Here are all differing stdout lines, in order.

CPython
```
['A', 'B', 'Z'] [('z', Z), ('b', B), ('a', A), ('last', '-')]
['A'] [('z', Z), ('b', B), ('a', A), ('last', '-')]
raised 2 False A
['A'] [('z', Z), ('b', B), ('a', A), ('last', '-')]
['A', 'B'] [('z', Z), ('b', B), ('a', A), ('last', 'B')]
```

Bella
```
['Z', 'B', 'A'] [('z', Z), ('b', B), ('a', A), ('last', '-')]
['Z'] [('z', Z), ('b', B), ('a', A), ('last', '-')]
raised 2 False Z
['Z'] [('z', Z), ('b', B), ('a', A), ('last', '-')]
['Z', 'B', 'A'] [('z', Z), ('b', B), ('a', A), ('last', 'A')]
```

This changes a user-supplied ValueError payload in mode 2 and a stored attribute in mode 3. `runtime/src/ops.cpp:968` (`dict_equal`) walks the entries vector regardless of split keys. All four controls assigning an ordinary dictionary first match.

### 2. A reentrant update copies an extra attribute

In `update("z", True, False)`, the old destination z dies during `vars(dst).update(vars(src))`. It deletes and reinserts the source's z and sets the destination's last. Both print the same intermediate state.

```
inside [('b', B), ('a', A), ('last', '-'), ('z', 42)] [('z', Z), ('last', 'inner')]
```

CPython
```
z True False [('z', 42), ('last', '-'), ('a', A)]
```

Bella
```
z True False [('z', 42), ('last', '-'), ('b', B), ('a', A)]
```

The source still has four items. At position 1 its live insertion order now has a, skipping b. `runtime/src/ops.cpp:2653` (`dict_merge_dict`) advances through physical entries, where b is still at position 1. The ordinary source control copies b on both runtimes. Deletion without reinsertion raises RuntimeError on both. No cycle or shutdown is involved.

## 4. Collection, resurrection, copies and sizes

- `val/b_cycles.py` matched all 96 lines, including the unsorted callbacks. The 48 trials use acyclic owners and rings of two and five with automatic collection disabled. They check weak references across explicit collections, a finalizer keeping one member, optional whole-dictionary replacement, new attributes after rescue and a second weak reference before the last drop.
- `val/b_copy.py` matched all 64 lines. A base and a subclass moving a field into a slot each went through eight combinations of unordered stores, reinsertion, dictionary exposure and replacement. Shallow and deep copies preserved the expected aliases, including between a slot and a dictionary entry. Both programs exited 0 with empty stderr on both sides.
- `val/b_pickle.py` completed 48 round trips with protocols 2, 4 and 5 on CPython (96 lines, empty stderr, exit 0). Bella exited 70 at import, empty stdout, stderr `bella: not implemented: importing 'pickle' (the standard library: step 3b)`. This excluded stop leaves the compiled round trips untested.
- `val/b_sizes.py` generated a separate class for each width from 0 to 40 with explicit stores in reverse order. Both exited 0 with empty stderr. All 41 rows agreed on item counts and the first and last names. The five sizes differ as allowed by docs/dialect-spec.md section 2. CPython reported 48 throughout. Bella reported 40 + 10 × min(width, 30) empty, filled and after exposure. At widths 0 through 29, adding an outside attribute raised that to 320 + 18 × width, unchanged after deleting that attribute until exposure. At widths 30 through 40, all five sizes were 340. This step changed the accounting in runtime/src/sizes.cpp. These figures measure the reported object size, excluding the exposed dictionary, and do not count allocator calls.

### Two-attribute reduction of findings 1 and 2

Run `bash val/run.sh b_short`. The complete stdout of `val/b_short.py` follows. Both exited 0 with empty stderr.

CPython
```
True 2
[('a', 1), ('z', 3)] [('z', 3)]
```

Bella
```
False 2
[('a', 1), ('z', 3)] [('z', 3), ('a', 1)]
```

The first comparison checks a before z on CPython. Comparing z changes a from 1 to 2. Bella checks a after that change, changing the Boolean result. The second line shows identical source items and an extra a in the compiled destination.

## 5. Documentation

The new wording in this step needs narrower claims.

**docs/design.md, “Instances”, lines 118–130**

> An instance of a program's class is an `Instance`, one block of memory (2026-12-19, Question 94's A): a header, the cells, and the order its attributes were first stored in:

The later built-in subclass qualification matters here. For example, the list subclass in b_bases uses ListInstance with two vectors. Even for Instance, the block reserves places for promoted fields. The full order can move to a separate vector or to the exposed dictionary.

> So each place is there once at most, the room for one of each is enough, and a store never allocates.

Appending a place to the inline order needs no allocation. A first outside name can allocate a DictObject and a vector with its own backing store (`runtime/include/bella/object.hpp:2832,1963–1972`). Even a later promoted store can grow that vector (`order_note_kept`, line 1954).

> An object of two attributes is 60 bytes in a 64-byte block, where it was three blocks of 128.

The 60 bytes describe a 40-byte header, two 8-byte cells and two 2-byte places, as for Point. In b_sizes, C2 full reports 60 and C1 with the outside name reports 338, both with two attributes. The old 128 bytes were the total of 80 + 16 + 32 for this example, across three allocations. Neither the allocator's size class nor its call count follows from getsizeof.

**docs/typed-slice.md, section 6, lines 284–286**

> An instance was three allocations, the object, its cells and the order of its attributes; it is one (`docs/design.md`, "Instances"), so the birth and the death of one without a dict are one call of the allocator each, and a store that fills an empty cell writes two bytes of order beside it.

This fits the instance storage of the methods benchmark. The old order vector reserved storage on first use. A slot store in b_types.Hybrid writes no order entry (`setattr_generic`, lines 2797–2806). A mixed order records names. Above 65,535 cells even a dictionary-free Instance constructs a separate vector (line 1912). A death can also build a per-class release plan with a vector (lines 3153–3165, 3541). Limit the allocator claim to storage for the ordinary instance block and the two-byte write to initial stores into promoted cells while the order uses places.

The closing paragraph also says “On the way two older defects of the order the values die in came out, RL-1243 and RL-1244.” The review log identifies RL-1243 as a stale cached finalizer lookup during collection, detected in checking mode, with no demonstrated difference in a program's death order. RL-1244 did change observed order.

## Verdict

Two unregistered differences warrant a fix or registration. Both reproduce on two attributes in b_short and point to older dictionary walks. I found no observable regression attributable to the new block. The documentation overstates when allocation and two-byte ordering apply.

All 12 programs passed strict mypy. Six matched exactly, two showed the two defects at different scales, one differed only under D-46, one only in implementation-defined sizes, and two reached excluded stops. No performance measurements or parent build were used.
