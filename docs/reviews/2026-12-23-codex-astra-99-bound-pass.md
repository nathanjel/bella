# Review of bound

**No behavioral discrepancy found in 821 rows.** CPython 3.15.2, both compiled modes and the L2 evaluator produced identical stdout, empty stderr and exit status 0. No BrokenBound was reported. I compared the catch site, exception class and `name` (dialect spec §§2, 8, D-08). The 29 reads marked despite a CPython check and six additional marks accepted by the independent checker are [listed individually](proofs.md). All are safe.

## A difference in proof strength after finally

In [wide.py](wide.py) CPython checks six reads that the pass leaves alone and `wf.check` accepts when marked individually. **None can raise at that read.** This is a static comparison only. The six cases cover both values of the branch condition for each of three cleanup blocks.

The shape below keeps `x` at index 64 by assigning 63 padding locals after the parameter. See `read_after_cleanup_20` for the full program.

```python
def read_after_cleanup(flag):
    # pad0 = 0 through pad62 = 0
    try:
        x = 11
    finally:
        if flag:
            del x
            raise ValueError
    return x
```

With a false condition the initial 11 survives. In rows 20–21 and 24–25 a true condition raises ValueError or KeyError immediately after deleting x. In rows 22–23 the true branch assigns 14 after the deletion. The read can therefore see only 11 or 14. CPython, both builds and L2 printed the following lines.

```text
read_after_cleanup_20 value 11
read_after_cleanup_21 other ValueError
read_after_cleanup_22 value 11
read_after_cleanup_23 value 14
read_after_cleanup_24 value 11
read_after_cleanup_25 other KeyError
```

CPython's `Python/flowgraph.c:3248–3285,3396–3411` tracks indices 64 and up only within a basic block. In `pipeline/l2/bound.py:72–81` the pass starts the shared cleanup with no x, and removes x from the protected body's results on account of the possible deletion. In `pipeline/l2/wf.py:155–175,186–207` the backward requirement for x on normal completion never crosses that deletion. A raise goes to a different continuation and a replacement store satisfies the requirement. The individual mutations and locations are in [wide.audit.jsonl](wide.audit.jsonl).

## Comparison method

I used the pinned 3.15.2 interpreter with `PYTHONHASHSEED=0`, `-P -s` for the reference, and `pipeline/l2/run.py` for the evaluator. I built each of the 15 programs with `.venv/bin/python val/wbuild.py` twice, once with the default pass and once with `BELLA_BOUND=off`. Untyped builds used `BELLA_ORACLE=off`. Each program run had a ten-second timeout. Some whole-file evaluator runs exceeded ten seconds. For turns, groups, suppression, patterns, targets, numeric_paths and mix0–2 I used consecutive groups of complete functions with their own calls and common definitions. I checked the concatenated CPython outputs against the original program before comparing the combined evaluator result. [verify.py](verify.py) records stdout, stderr and status separately. Each row has its own function or statement, called once, with loops inside the construct under test. The tests catch at a named caller or identify the inner site. They print the exception class and `name`, omitting message text.

[generate.py](generate.py) supplies the four earlier batches. [extend.py](extend.py) supplies the other cases, including 240 distinct combinations drawn without replacement with seed 9927315. The three mix programs vary the operation on the binding, the surrounding control flow, the outgoing edge and the input flag. They record which read failed, including the loop head, handler, cleanup, loop exhaustion and exit by break.

[Audit script](audit.py) compiles the source without executing it, walks the host code objects with `dis.get_instructions`, and lowers the same source through `lower → to_l2 → lifetimes → views → bound` as in `pipeline/l2/eval2.py:1126–1128`. The JSONL inventories include every CPython code object and its checks, then every L2 code object and its loads, including hidden names, view status and binding marks. Each `links` key is the L2 code index and load index. Repeated bytecode copies of a read in cleanup can link to one source site. I used line and name, with evaluation order and column to distinguish the first n in `n + n`, the filter in `[x for y in [1] if x]`, and the outer iterable in `[x for x in x]`. The latter two read before evaluating the element. A PEP 709 comprehension can have its own L2 code while sharing a CPython frame. For each distinct linked unmarked load I planted one mark, replaced that code in the original module and ran the full `wf.check`. The checker had already accepted the original module.

### Where CPython checks and the pass marks

The [site list](proofs.md) gives a separate row for each such instruction and each successful mutation. There are two reasons the pass could mark a read here.

* In [restoration.py](restoration.py), x was assigned 9 before entering the comprehension. Its iteration target is a separate binding in L2. CPython saves the old slot with LOAD_FAST_AND_CLEAR, then restores it with STORE_FAST_MAYBE_NULL on normal and exceptional exits (`Python/codegen.c:4830–4897,4913–4958`). The compiler treats that store as potentially empty (`Python/flowgraph.c:3217–3235`). Neither completion path can lose the saved 9. Both the handler and the following return are safe.
* In [wide.py](wide.py), indices 64, 65 and 71 lose information across a block boundary in CPython. The pass intersects incoming assignments (`pipeline/l2/bound.py:28–30,113–141`). All paths to the nine marked reads retain the initial value or assign another. Deletion without a replacement in the same slot range supplies the negative controls.

The reference check raises at the empty slot (`Python/bytecodes.c:271–286`). A fast-local load in the general body uses the runtime check or a direct read (`pipeline/backend/cpp.py:1786–1794,1851–1858`), and a view can omit its test at `1455–1457`. In `pipeline/l2/eval2.py:713–730` an invalid mark is recorded even if the program handles the exception. Cells and free variables are outside the eligible fast locals (`pipeline/l2/bound.py:142–152`).

### Static totals

Across 1,075 CPython code objects and 1,224 L2 code objects, all 1,426 LOAD_FAST_CHECK instructions linked to 1,246 distinct L2 reads. The pass marked 29 of those reads. Of the 1,217 one-at-a-time mutations, the checker refused 1,211 and accepted the six safe reads described above. I found no input that reaches any of the 35 sites unassigned. The pass marked 2,143 ordinary local loads and 3,929 hidden loads, including 870 views across the two categories. No mark appeared on the 80 cell loads, 66 free loads, or mapping and global loads. [Counts and links to every function](counts.md) include functions with no checked instructions.

### Typed paths

The 72 annotated rows in [numeric_paths.py](numeric_paths.py) used the oracle. The int and float cases cover conditional assignment, deletion, a missing augmented target, loop exits, handler and cleanup reads. I added 16 dynamic range cases to exercise typed bodies. Rows 56–63 all raised UnboundLocalError with name None on zero trips. Rows 64–71 completed with values on two trips. For example, [numeric_paths-on.cpp](numeric_paths-on.cpp#L11607) uses a machine `std::int64_t` loop counter and checks x on line 11618. Both builds and L2 agree with CPython.

In `pipeline/l3/lower.py:263–276,474–478` a range counter is a machine value inside the loop, while local loads can require a check against the typed body's own assignment set. The test is emitted at `pipeline/l4/lower.py:156–160`. The float payload in [numeric_paths-on.cpp](numeric_paths-on.cpp#L13753) is an object even in a typed body. The tree has no machine-float path for me to test (`docs/typed-slice.md:451–456`). The 56 other rows exercise annotated bodies, including paths the compiler keeps boxed.

## What agreed

The [binary run log](binaries.log) and [per-program counts](counts.md) cover 517 UnboundLocalError rows, 76 NameError rows and 228 controls or other exits. Each run of a given program agreed byte for byte. The [emitted C++ counts](emitted.md) confirm that the switch changed every main module. With the pass off there were 8,127 calls to `rt::load_fast` or `rt::bound`, compared with 1,824 with it on. These are counts in the emitted text, including duplicated cleanup and fallback paths.

| Area | Rows | UnboundLocalError | NameError |
|---|---:|---:|---:|
| [Loop heads, nested loops, deletion and transfers](turns.py) | 44 | 32 | 0 |
| [Suppressed failures, multiple managers, enter and exit](suppression.py) | 48 | 38 | 0 |
| [Handler cleanup, re-raise, reused names, finally and skipped assignments](handlers.py) | 48 | 48 | 0 |
| [Exception groups and sequential except* handlers](groups.py) | 36 | 24 | 0 |
| [Comprehension shadowing, partial failure and walrus](restoration.py) | 54 | 35 | 0 |
| [Cells, class and module comprehensions, global and nonlocal deletion](captured.py) | 53 | 16 | 37 |
| [Match guards, or-patterns, stars, mappings, raising attributes and repeated subjects](patterns.py) | 54 | 41 | 0 |
| [Annotated and augmented assignment, target order, unpacking, defaults, decorators and imports](targets.py) | 53 | 44 | 0 |
| [Generator suspension, throw, close, with and generator expressions](resuming.py) | 50 | 24 | 3 |
| [Annotated int and float functions](numeric_paths.py) | 72 | 36 | 0 |
| [Around and above the 64-slot boundary](wide.py) | 26 | 8 | 0 |
| Mixed control flow in [batch 1](mix0.py), [batch 2](mix1.py) and [batch 3](mix2.py) | 240 | 164 | 0 |
| [Inlined reads, deferred annotations, type scopes and user names resembling hidden locals](inline_read.py) | 43 | 7 | 36 |
| **Total** | **821** | **517** | **76** |

## What I did not reach

I could not exercise unboxed float locals in this compiler. The float cases used object slots. The static inventory includes reads on paths the chosen input never executes, including alternate cleanup copies. Only the sites in the proof list have an all-input argument here. For rows reporting at the caller, a second failure with the same class and name inside that call could be indistinguishable if it changed no other output. The mixed rows record the inner site explicitly. I did not test specialization after repeated invocations or run the existing conformance and test rows again.

## The sites where CPython checks and the pass marks (the reviewer's proofs.md)


Each offset is a separate LOAD_FAST_CHECK in the function shown. The L2 ID locates the load in the corresponding audit file. “marked” means that the pass marked the read. “accepted” means the pass left it checked and wf accepted the individual mutation. All rows here are safe for any input that reaches the read.

| Source | Function | Line | Offset | Local | L2 ID | Verdict | Reason |
|---|---|---:|---:|---|---|---|---|
| [restoration.py](restoration.py#L41) | `restore_shadow_2` | 41 | 80 | x | 5.3 | marked | The normal return sees 9 restored from before the comprehension. |
| [restoration.py](restoration.py#L40) | `restore_shadow_2` | 40 | 116 | x | 5.2 | marked | The handler sees 9 restored from before the comprehension. |
| [restoration.py](restoration.py#L57) | `restore_shadow_3` | 57 | 80 | x | 7.3 | marked | The normal return sees 9 restored from before the comprehension. |
| [restoration.py](restoration.py#L56) | `restore_shadow_3` | 56 | 116 | x | 7.2 | marked | The handler sees 9 restored from before the comprehension. |
| [restoration.py](restoration.py#L139) | `restore_shadow_8` | 139 | 60 | x | 17.3 | marked | The normal return sees 9 restored from before the comprehension. |
| [restoration.py](restoration.py#L138) | `restore_shadow_8` | 138 | 96 | x | 17.2 | marked | The handler sees 9 restored from before the comprehension. |
| [restoration.py](restoration.py#L155) | `restore_shadow_9` | 155 | 60 | x | 19.3 | marked | The normal return sees 9 restored from before the comprehension. |
| [restoration.py](restoration.py#L154) | `restore_shadow_9` | 154 | 96 | x | 19.2 | marked | The handler sees 9 restored from before the comprehension. |
| [restoration.py](restoration.py#L237) | `restore_shadow_14` | 237 | 114 | x | 31.3 | marked | The normal return sees 9 restored from before the comprehension. |
| [restoration.py](restoration.py#L236) | `restore_shadow_14` | 236 | 160 | x | 31.2 | marked | The handler sees 9 restored from before the comprehension. |
| [restoration.py](restoration.py#L253) | `restore_shadow_15` | 253 | 114 | x | 34.3 | marked | The normal return sees 9 restored from before the comprehension. |
| [restoration.py](restoration.py#L252) | `restore_shadow_15` | 252 | 160 | x | 34.2 | marked | The handler sees 9 restored from before the comprehension. |
| [restoration.py](restoration.py#L335) | `restore_shadow_20` | 335 | 66 | x | 47.3 | marked | The normal return sees 9 restored from before the comprehension. |
| [restoration.py](restoration.py#L334) | `restore_shadow_20` | 334 | 104 | x | 47.2 | marked | The handler sees 9 restored from before the comprehension. |
| [restoration.py](restoration.py#L351) | `restore_shadow_21` | 351 | 66 | x | 49.3 | marked | The normal return sees 9 restored from before the comprehension. |
| [restoration.py](restoration.py#L350) | `restore_shadow_21` | 350 | 104 | x | 49.2 | marked | The handler sees 9 restored from before the comprehension. |
| [restoration.py](restoration.py#L433) | `restore_shadow_26` | 433 | 80 | x | 59.3 | marked | The normal return sees 9 restored from before the comprehension. |
| [restoration.py](restoration.py#L432) | `restore_shadow_26` | 432 | 116 | x | 59.2 | marked | The handler sees 9 restored from before the comprehension. |
| [restoration.py](restoration.py#L449) | `restore_shadow_27` | 449 | 80 | x | 61.3 | marked | The normal return sees 9 restored from before the comprehension. |
| [restoration.py](restoration.py#L448) | `restore_shadow_27` | 448 | 116 | x | 61.2 | marked | The handler sees 9 restored from before the comprehension. |
| [wide.py](wide.py#L446) | `read_high_slot_5` | 446 | 278 | x | 6.1 | marked | Both paths keep 11. |
| [wide.py](wide.py#L598) | `read_high_slot_7` | 598 | 280 | x | 8.1 | marked | The two paths give 11 and 5. |
| [wide.py](wide.py#L675) | `read_high_slot_8` | 675 | 296 | x | 9.2 | marked | The KeyError handler preserves 11. |
| [wide.py](wide.py#L829) | `read_high_slot_10` | 829 | 282 | x | 11.1 | marked | Both paths keep 11. |
| [wide.py](wide.py#L983) | `read_high_slot_12` | 983 | 284 | x | 13.1 | marked | The two paths give 11 and 5. |
| [wide.py](wide.py#L1061) | `read_high_slot_13` | 1061 | 300 | x | 14.2 | marked | The KeyError handler preserves 11. |
| [wide.py](wide.py#L1222) | `read_high_slot_15` | 1222 | 306 | x | 16.1 | marked | Both paths keep 11. |
| [wide.py](wide.py#L1388) | `read_high_slot_17` | 1388 | 308 | x | 18.1 | marked | The two paths give 11 and 5. |
| [wide.py](wide.py#L1472) | `read_high_slot_18` | 1472 | 324 | x | 19.2 | marked | The KeyError handler preserves 11. |
| [wide.py](wide.py#L1636) | `read_after_cleanup_20` | 1636 | 294 | x | 21.2 | accepted | 11 survives or the deletion is followed by ValueError before the read. |
| [wide.py](wide.py#L1716) | `read_after_cleanup_21` | 1716 | 294 | x | 22.2 | accepted | 11 survives or the deletion is followed by ValueError before the read. |
| [wide.py](wide.py#L1796) | `read_after_cleanup_22` | 1796 | 284 | x | 23.1 | accepted | 11 survives or 14 replaces it after the deletion. |
| [wide.py](wide.py#L1876) | `read_after_cleanup_23` | 1876 | 284 | x | 24.1 | accepted | 11 survives or 14 replaces it after the deletion. |
| [wide.py](wide.py#L1958) | `read_after_cleanup_24` | 1958 | 294 | x | 25.2 | accepted | 11 survives or the deletion is followed by KeyError before the read. |
| [wide.py](wide.py#L2040) | `read_after_cleanup_25` | 2040 | 294 | x | 26.2 | accepted | 11 survives or the deletion is followed by KeyError before the read. |
