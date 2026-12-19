# Bella review A67 (the plan and draft of one-block instances, Question 94's A): codex, gpt-6.3-astra, high effort

*Copied into the repository by the session on 2026-12-19; the reviewer's text follows unchanged but for the host's paths, then the plan it was given. It validated the plan before the step was committed, in a worktree at `7db96e1` with a draft of the whole step as an uncommitted diff, by Python programs compared with CPython; the run went to its end (11 programs). Reviews are input, not authority: the verdict on its finding is RL-1244 in the review log; its three remarks on the plan and the case were taken.*

---

# Bella A validation

I ran annotated Python programs with CPython 3.15.2 and the uncommitted draft at HEAD `7db96e1` using `bash val/run.sh a_order …`. I compared stdout, stderr and status separately, excluding the build wrapper's leading `[r66: …]` diagnostic. Raw CPython captures in val/ end in .pyout, .pyerr and .pystatus. Bella captures end in .out, .err and .status, with program stderr alone in .stderr. Attribution uses the diff, without running a checkout of the old code.

## 1. Attribute order

The first version of `val/a_order.py` matched through all 33 rows before its final hook. CPython printed the hook row and exited 0 with empty stderr. Bella exited 70 with `bella: not implemented: object.__getattribute__ of an object whose class has __getattr__`. This is an excluded stop. With the hook reading the backing dictionary directly, the rerun matched all 34 lines, empty stderr and exit 0. This covers two methods setting the same names in opposite orders, multiple inheritance and mixins, computed names, both copies, a property and a cached property, dictionary update/pop/clear and reuse, slots with and without a dictionary, and custom attribute hooks. Both runs of the revised program ended with `hook 3 2 17 {'last': 'z1', 'yx': 2, 'ax': 3, '1z': 17}`.

- `val/a_types.py` matched all 23 lines. Dataclass field order stayed distinct from dictionary order through inheritance, slots, post-init deletion and reinsertion, asdict, repr, replace and both copies. Generic instances, enum members and user exceptions with notes and extra attributes also matched.
- `val/a_walk.py` matched all 35 lines, including full dir lists, `__getstate__`, empty and deleted dictionaries, Unicode and embedded NUL names, self references, aliases and copies of a dict subclass.

Both programs exited 0 with empty stderr on both sides.

## 2. Many attributes

`val/a_many.py` matched all 52 lines (99,487 stdout bytes), empty stderr and exit 0. Methods assign 1, 2, 29, 30, 31, 33, 60 and 300 names in permuted order. Other rows add 5, 40 and 1,000 computed names from outside. The loops delete, reinsert and overwrite repeatedly before taking the complete ordered items list, including cases with early exposure and outside names before or after method stores.

`val/a_wide.py` matched all six lines, empty stderr and exit 0. A dynamic subclass has 65,532 or 65,534 distinct slots and three inherited promoted fields, giving 65,535 and 65,537 cells. Both sides of the planned cutoff preserved the end slots and the same three item sequences. For instance, the mixed row at each size gave `[('m', 3), ('z', 10), ('other', 11), ('a', 12)]`. The last row deleted the dictionary and refilled the fields.

## 3. Attribute value lifetimes

`val/a_death.py` produced 1,182 lines per side with empty stderr and exit 0. Replacement, deletion, owner death, a surviving dictionary, lists, dictionaries with aliases and the 36 shared-key boundary rows agreed. Only the four ring collections reordered finalizers, covered by D-04. Every ring released the same labels exactly once after the collect marker. For example, the first ring printed `1C 1A 1B 2a 2b 2C` on CPython and `1A 1B 1C 2a 2b 2C` on Bella, each label on its own line prefixed by `- `.

`val/a_layout.py` matched stdout, empty stderr and exit 0. It distinguishes a slot from an inherited slot of the same name, then exercises 61 promoted names across three ancestors, both sparsely and with enough stores to exhaust the subclass's shared keys. The slot values died in the order front, u, back on both sides, before the dictionary values.

`val/a_reenter.py` matched all 142 lines, empty stderr and exit 0. Finalizers read the owner's current keys and add a name during clear, deletion, replacement, update, pop and release of a shared dictionary. The last seven rows also check death order after a dictionary is detached, copied, shared or assigned back to its owner, emptied and filled again.

### Finding 1. Failed deletions change finalizer order after exposure

**Pre-existing, unregistered.** Run `bash val/run.sh a_limits`. The small reproducer is `V` and `Small` at the top of `val/a_limits.py` plus `short()` at lines 58–70. The method assigns z then a. The program prints the keys through vars, catches AttributeError from deleting 30 distinct absent names, then explicitly deletes the sole owner. Each value prints its label in __del__. No cycle, shutdown or replacement is involved.

| CPython stdout | Bella stdout |
| --- | --- |
| `short ['z', 'a'] az` | `short ['z', 'a'] za` |
| `missing True 27 AZ ['z', 'a'] az` | `missing True 27 AZ ['z', 'a'] za` |
| `churn True 0 AZ ['z', 'a'] az` | `churn True 0 AZ ['z', 'a'] za` |

Both exited 0 with empty program stderr. Ten of 85 lines differ. The same final two letters differ for missing at widths 28 and 29 and churn at 25, 26, 27, 28 and 29. The width is the number of extra names on a seed instance. Uppercase AZ is that seed's release. A single failed delete suffices at width 27. The matching controls include no exposure, no failed delete, and a real store at capacity. For example, both print `missing False 27 AZ az` and `store True 27 AZ ['z', 'a'] za`.

The exposed branch of `delattr` in runtime/include/bella/object.hpp:2980 (HEAD line 2875) calls `DictObject::note_key` before checking for the name. When the class keys are full, line 720 resets `split`. The failed delete has thereby switched the eventual release from shared-key order to insertion order (`release_entries`, line 1008). The diff leaves these operations intact. The model makes the same choice in `Runtime.delattr` and `RefDict.note_key`. The behavioral evidence supports keeping the existing split on a failed deletion when the keys are full. Successful insertions still need their own handling.

## 4. Class changes

`val/a_class.py` matched all 85 lines, empty stderr and exit 0. After warming reads and stores, it changes a base or subclass under an existing instance name, testing a class value, method and property, then removes each. It includes a type-created class and loop-created classes whose objects survive across iterations. Reassigning the existing bases of a multiple-inheritance class and deleting and restoring an attribute gave `same bases [('b', 4), ('y', 1), ('z', 2), ('a', 3)]` on both sides.

`val/a_bases.py` attempts a different base. CPython exited 0 with empty stderr and printed

```
changed 88 [('a', 1), ('b', 2), ('e', 5), ('d', 4), ('c', 3)]
restored 1 [('a', 1), ('b', 2), ('e', 5), ('d', 4), ('c', 3)]
```

Bella printed nothing on stdout and exited 70 with `bella: not implemented: assigning a class's __bases__ other bases than it has (a new MRO for every lookup)`. This excluded stop leaves the changed-base behavior untested beyond the assignment.

## 5. PLAN-a.md and C-9-18

- **Add the failed-delete reproducer.** C-9-18's `run` guards deletion with `hasattr`, so it cannot reproduce `a_limits.short()`. Its “some gone” row also deletes existing names. Test exposure followed by a failed delete at full shared keys, then drop the owner and compare the unsorted finalizer trace. Pair it with an unexposed control and a successful insertion. The new lockstep `attribute_run` starts with a fresh object and asks for its dictionary only at the end if requested. Add an exposure in the middle and enough fresh missing names to fill the keys, or prefill the class on a sibling. Checking the visible items alone misses the difference.
- **Exercise both sides of the place limit.** PLAN-a.md promises a test above 65,535 cells. I did not see one in the supplied diff or C-9-18. Its 34 names cannot exercise that branch. Keep the `a_wide.py` rows described above, and use `a_layout.py` for repeated slots and more than 32 inherited promoted fields. The latter also tests the larger release path while only a few fields hold values.
- **Qualify the invariant.** The plan says “whatever empties the promoted cells together empties the order too”. In the draft, `dies_plainly` at object.hpp:3543 can call `release_by_plan` directly without the `order_clear` at line 3189. It has already marked the owner dead and will bury or free it. This is a wording and check-coverage issue. The ordinary owner drop in `a_death.py` (row False 0) prints `1A 1B 1C` in that order on both sides after release. Python cannot inspect the dead owner's counter there. Limit the invariant to objects that can be used again, or also clear the order on this path. No tested program demonstrated a duplicate place or a regression in the new layout.

## Verdict

One unregistered, apparently pre-existing finalizer-order defect warrants a fix or registration. No new observable regression was identified in the draft. All 11 final programs passed strict mypy. Eight matched exactly, one differed only under D-04, one reached an excluded stop and one exposed the defect. These runs assess semantics, leaving the plan's performance criteria open.

---

# The plan as given

*A draft of the whole step stands beside this plan as the worktree's uncommitted diff (`git diff`): the model, the lockstep's
new operation, the block. Its state: the model agrees with CPython on eight seeds; the header with both on four plain and
eight cycle runs of 3,000 operations; eight planted defects, all caught.*

At `0ab0d41`. The author chose "B1+C, then A" on 2026-12-19 (`docs/DECISIONS.md`, Question 94). B1 and C are done
(`docs/typed-slice.md` section 6, "Counts and a plain death"). Read also `docs/design.md` ("Deaths", and the paragraphs on
instance layout and promoted fields), `refmodel/objects.py` (`RefObject`, `_store_promoted`, `expose_dict`, `_release_dict`,
`_dict_referents`) and `runtime/include/bella/object.hpp` (`struct Instance`, `store_promoted_at`, `setattr_generic`,
`delattr`, `expose_dict`, `release_instance_dict`, `visit_attributes`, `free_object`, `bury`).

## What is there

`struct Instance` (80 bytes) owns two more heap blocks once an attribute is stored: `fields` (a `std::vector<Obj>` sized once,
in the constructor, by the class's `field_count()`, and never resized by anything since) and `order` (a
`std::vector<const Str*>` of the `__dict__`-backed names in first-assignment order, reserved for `max(4, promoted)` names).
`bench/rows.py`'s `Point`: three allocations and three frees a turn, 128 bytes.

A hand patch with both held inline (`InlineVec`, 4 places each) took `methods` from 68.0 to 62.4 ms beside B1 and C (CPython
62.0 ms in the same rounds), 9 interleaved rounds on a quiet host. That patch's object was one 128-byte block with two inline
vectors, not the layout below, so 62.4 ms is expected of this step, not shown.

## What changes

**Only `Instance`.** This is narrower than Question 90's plan, which counted all 26 structs with attribute storage (3 to 6
days). The nine `*Instance` structs of built-in types and the kinds deriving from `Extensible` keep their two
vectors: their objects already have a payload of their own, and no row or target spends its time there. The header's templates
serve both through a few functions, so a later step can give them the block too.

**The block.** One allocation:

    Object header (16) | dict (8) | mixed (8) | cells: u32, ordered: u16 | Obj cells[cells] | u16 order[promoted]

* `cells`: the class's `field_count()` when the object was made. The order's place follows from it, so nothing at a death or in
  the quarantine's end (where `cls` is already null) asks the class.
* `order[0 .. ordered)`: the **places** (indexes of cells) of the promoted fields that hold a value, in first-assignment order.
  A place is appended only when its cell was Unset and is removed when the cell is deleted. That alone is not enough: today
  `release_by_plan`, `release_instance_dict` and the model's `_release_dict` empty the cells and leave `order` as it was, and
  the collector's clear (`clear_attributes`) does so to an object that stays allocated; a store after that appends a second
  time, harmless in a vector and past the end of a fixed array. (No compiled program reaches it: the one way found to such an
  object is `gc.get_objects`, which E-05 stops.) So **whatever empties the promoted cells together empties the order too**,
  in the model first, and the invariant is: without `mixed`, `ordered` is the number of promoted cells that hold a value. The
  checking mode asserts it at each visit, exposure and death, and an append past the promoted fields is a `ModelError` there.
* `mixed`: null until the object takes a name its class does not keep in it (a `DictObject` is made for that name at the same
  moment). Then a `std::vector<const Str*>` with the whole order by name, as today, and `order` is no longer read. Freed with
  the object, or when the dict is exposed.
* `tag` leaves the struct: only `runtime/tests/object_state.cpp` and `object_binding.cpp` use it, and they get a table of
  their own by address, cleared at a death. With it out, an instance of two attributes is 60 bytes: one 64-byte block.

**Places past 65,535.** A class with more cells than a `u16` holds (slots, hidden and promoted together) makes its objects with
`mixed` from the start. A test makes one such class.

**Functions in place of the members** (free templates, the vectors' version beside `Instance`'s): `cell(obj, place)`,
`order_note(obj, name, place)`, `order_forget(obj, name)`, `order_empty(obj)`, `order_clear(obj)`, `each_ordered(obj, f)`.

**Allocation and the end.** `new_instance(c)` asks `::operator new(bytes)` once and constructs the header, the cells (Unset)
and nothing for the order. `Instance::operator delete(void*)` calls the unsized global one: the compiler's sized delete would
name `sizeof(Instance)`, which is not the block's size. The constructor is private and the plain `operator new` deleted, so the
compiler refuses any maker but `new_instance`.

**Bounds.** A place past `cells` used to leave a heap block of its own, where the address sanitizer sees it; now it lands in the
order, in the same block. So `cell()` checks the bound in the checking mode, which the lockstep and the sanitized runs use.
 `free_object`'s tombstone path (`~T()`, a `Marker` in its place, freed
later by `free_tombstone` with the unsized delete) works on the block as it stands.

## What a program could see, and why it does not change

Nothing here moves a count, a death or a lookup. What could go wrong is the order: `vars(x)`, the `__dict__` made on demand, the
release order of names the class's keys do not hold, and the collector's visiting order all read it.

## Order of work

1. **The case**, `C-9-18`: instance attribute order and values through stores, deletions and stores again; names the class does
   not keep mixed with those it does, in both orders; more than 30 names; a subclass that inherits fields its own keys lack; a
   finaliser that stores, deletes or reads `vars` while the values are let go of; `__dict__` asked for at each point, replaced
   and deleted; a class with slots and a dict; an instance in a cycle. Checked under CPython first.
2. **The model**: `RefObject.order` becomes the two states above (`places`, `mixed`) behind the same functions, with the
   invariants asserted (each place once, its cell holding a value, never more than the promoted fields). `refmodel.selftest` on
   several seeds. The lockstep gets an operation that stores and deletes a run of kept and unkept names, if the present
   operations do not reach the change of state often enough (counted first).
3. **The functions, with the old layout**: every direct use of `fields` and `order` goes through them. The instruction counts
   of the rows must not move.
4. **The block.** `sizes.cpp` follows (`__sizeof__` is the program's own, spec section 2).
5. **Planted defects**, each of which a check must catch: a place kept after its cell is deleted; `mixed` made without the
   places that came before; the sized delete (the sanitized lockstep must catch it: memcheck runs with
   `--show-mismatched-frees=no`, since it reports mimalloc's inlined deletes in every binary, before this step too); a place
   past the cells; the order left as it was when the cells are emptied together.

## Checks

Lockstep (plain, cycles, sanitized, `BELLA_CHECK_RELEASE_PLAN`), reentrancy, state; the typed tests; a61, a64, release order,
item lifetime, exception release; memcheck of C-9-16 to C-9-18 and the `methods` row; eval1, eval2 and the full compiled corpus
(the layout is every program's); targets compiled; lint, cold mypy, verify, staging-check.

Measured: instructions, calls and taken branches of every row and target; time on a quiet host beside CPython and Nuitka;
compile time of `rows` and `pycodestyle`; binary size. The step is kept if `methods` gains what the hand patch showed and no
row or target runs more instructions.

## Asked of the validation

The layout questions (is anything resized or read after a class changes its layout; can a place appear twice) are answered by
the session from the code and by the invariant above. The reviewer is asked for programs: attribute order through `vars`,
`__dict__`, `dir` and `pickle`-like walks, after stores, deletions and stores again, finalisers, subclasses, slots, more names
than a class keeps, and cycles, each compared with CPython at the commit before the step; and whether the case, the planted
defects or the checks miss anything those programs show.
