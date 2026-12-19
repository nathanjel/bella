# Bella review A64 (RL-1236, a value let go of at no line: fix or deviation): agy, gemini-4-neon, medium effort

*Copied into the repository by the session on 2026-12-19; the adviser's text follows unchanged but for the host's paths. The author asked codex and agy for an analysis of their own on D-54's question. Each ran with stdin closed in a worktree at `be4874f`, given one prompt: the difference (RL-1236), the rules, the questions numbered below; not the session's sweep, count, estimate or opinion. The session reproduced the claims the decision rests on with a program of its own (`pipeline/tests/test_review_2026_12_19_a64.py`). One correction: a failed comprehension's partial result goes at no line whether or not it shadows a local. Reviews are input, not authority: the verdicts are RL-1236 to RL-1238 in the review log, the decision is D-54.*

---

# Advice on RL-1236: Discarding Values at No Line (`lineno == -1`)

## 1. When CPython 3.15.2 Discards a Value at No Line

### Mechanism in CPython 3.15.2 (`codegen.c`, `flowgraph.c`, `assemble.c`, `compile.c`)

In CPython 3.15.2, `codegen_stmt_expr` (`Python/codegen.c:3087`) always emits the expression-statement discard with `NO_LOCATION`:

```c
VISIT(c, expr, value);
ADDOP(c, NO_LOCATION, POP_TOP); /* artificial */
```

During assembly (`Python/assemble.c:285-355`), any instruction whose `i_loc.lineno == NO_LOCATION.lineno` (`-1`) is encoded as `PY_CODE_LOCATION_INFO_NONE`, which causes `PyFrame_GetLineNumber` (and therefore `warnings.warn(..., stacklevel=2)` and tracebacks) to report line `-1`.

Whether that `POP_TOP` retains `NO_LOCATION` is decided in `_PyCfg_OptimizeCodeUnit` (`Python/flowgraph.c:3821`, invoked from `Python/compile.c:1483`) by three passes inside `optimize_cfg` (`flowgraph.c:2667`):

1. **`inline_small_or_no_lineno_blocks`** (`flowgraph.c:1231-1275`): for any basic block ending in an **unconditional jump** (`JUMP` or `JUMP_NO_INTERRUPT`) to `target`, it replaces the jump with a copy of `target` (decrementing `target->b_predecessors`) if either:
   - `small_exit_block`: `basicblock_exits_scope(target)` (`RETURN_VALUE`, `RETURN_CONST`, `RAISE_VARARGS`, `RERAISE`, etc.) **and** `target->b_iused <= MAX_COPY_SIZE` (`4`, including `POP_TOP`), or
   - `no_lineno_no_fallthrough`: `basicblock_has_no_lineno(target)` **and** `!BB_HAS_FALLTHROUGH(target)`.
2. **`duplicate_exits_without_lineno`** (`flowgraph.c:3701-3739`, inside `resolve_line_numbers`): for any jump (**including conditional jumps**) to a `target` with `target->b_predecessors > 1` where `basicblock_has_no_lineno(target)` and (`basicblock_exits_scope(target)` or `basicblock_has_eval_break(target)`), it duplicates `target` and copies `last->i_loc` onto `new_target->b_instr[0]`.
3. **`propagate_line_numbers`** (`flowgraph.c:3747-3773`, inside `resolve_line_numbers`): propagates `prev_location` forward within each basic block, and across a fallthrough or jump edge **only when the target block has `b_predecessors == 1`**.

Consequently, a `NO_LOCATION` instruction retains line `-1` if and only if, after passes (1) and (2), it sits at the start of a basic block (or is preceded in its block only by `NO_LOCATION` instructions) that either:
- has **`b_predecessors >= 2`** (a control-flow join point), or
- has **`b_predecessors == 0`** in the normal CFG (an exception-handler entry).

Note that **single-line vs. multi-line formatting does not matter**: even a single-line `Logged("a") if flag else Logged("b")` followed by another statement discards at `-1`.

### Full Class of Affected Statement Forms

#### A. Expression statements (`ast.Expr`) whose outermost expression ends at a join label

An `Expr(value)` statement places `POP_TOP` (`NO_LOCATION`) immediately after `VISIT(c, expr, value)`. It starts a multi-predecessor basic block `B_end` iff the outermost expression `value` ends with `USE_LABEL(c, end)` (a join with $\ge 2$ predecessors). Checking every expression visitor in `Python/codegen.c`, there are exactly **four** such expression forms:

1. **`IfExp`** (`a if cond else b`, `codegen_ifexp`, `codegen.c:2064`): 1 unconditional jump (`JUMP_NO_INTERRUPT`) from `body` + 1 fallthrough from `orelse`.
2. **`BoolOp`** (`a and b`, `a or b`, chained, `codegen_boolop`, `codegen.c:3425`): $k-1$ **conditional** jumps (`JUMP_IF_FALSE`/`JUMP_IF_TRUE`) + 1 fallthrough from the last operand.
3. **Chained `Compare`** (`a < b < c`, $\ge 2$ operators, `codegen_compare`, `codegen.c:3699`): 1 unconditional jump (`JUMP_NO_INTERRUPT`) from the full chain + 1 fallthrough from `cleanup` (short-circuit). Observable when a comparison returns a custom object with `__del__`.
4. **Optimized `Call` on a single `GeneratorExp`** (`list(g)`, `tuple(g)`, `set(g)`, `all(g)`, `any(g)` with a single generator expression and no keywords, `codegen_call` / `maybe_optimize_function_call`, `codegen.c:4066, 4188`): 1 (or 2 for `all`/`any`) unconditional `JUMP` from the inlined loop + 1 fallthrough from the generic `CALL` path (`skip_normal_call`). Observable for `list`/`tuple`/`set` holding objects with `__del__`, or for shadowed `all`/`any` returning one.

Any outer expression wrapping these (e.g., `(a if c else b) + 1`, `not (a and b)`, `(x := a or b)`) emits a located instruction after the join, so `POP_TOP` is in the same basic block as that instruction and inherits its line. Inlined comprehensions (`[x for x in it]`) end at `anchor` with `b_predecessors == 1` (`FOR_ITER` only), so their `POP_TOP` inherits the line.

#### B. What in the surrounding code decides whether `Expr`'s `POP_TOP` stays at `-1`

- **Unconditional-jump forms (`IfExp`, chained `Compare`, optimized `list`/`tuple`/`set`/`all`/`any` of `GeneratorExp`):**
  `POP_TOP` gets the arm's line (not `-1`) iff `inline_small_or_no_lineno_blocks` inlines `B_end` into the jumping arm(s), leaving `B_end->b_predecessors == 1`:
  - **`small_exit_block`** (`b_iused <= 4` including `POP_TOP` and ends in a scope exit): end of function/module/class, followed by `pass` or a constant at end of function, `return`, `return const`, `return x`, `raise Exc`. Does **not** apply to `return x + y` (5 instructions) or `raise Exc("x")` (6 instructions), which stay `-1`.
  - **`no_lineno_no_fallthrough`**: last statement of an `if` branch that has an `else`, last statement of a `for`/`while` body, last statement of a `try` body (with `except`, not `try...finally` fallthrough), last statement of an `except` body, last statement of a non-wildcard `match` case.
  - **Stays `-1`**: followed by any ordinary statement, `while` (whose `USE_LABEL(loop)` splits the block so `B_end` falls through), `break`/`continue` (which have a line number), `try...finally` fallthrough, `with` exit (`__exit__` has `with`'s line), `if` without `else`, `else` branch, wildcard `case _:`, or a `return`/`raise` of $\ge 4$ instructions.
- **Conditional-jump form (`BoolOp`):**
  `inline_small_or_no_lineno_blocks` never fires on conditional jumps. Only `duplicate_exits_without_lineno` can give `POP_TOP` a line, which requires `B_end` to have **no line number** and either exit scope (implicit `return None` at end of function/module/class) or have an eval-break (`JUMP` backedge at end of `for`/`while` body). Thus `a or b` followed by `return 1`, `raise Exc`, `else:`, `except:`, or `match` case end **still discards at `-1`**.
- **Mixed nested forms**: e.g. `a if flag else (b or c)` followed by `return 1` has 3 predecessors on `B_end` (1 unconditional from `a`, 1 conditional from `b`, 1 fallthrough from `c`). Inlining `B_end` into `a` drops `b_predecessors` from 3 to 2: `a` discards at its own line, while `b` and `c` discard at `-1`.

#### C. Other statement forms where CPython 3.15.2 discards a value at `-1`

Checking all other `NO_LOCATION` value-discarding instructions in `Python/codegen.c`:
1. **`except E as e:` exception-exit cleanup** (`cleanup_end`, `codegen.c:2584`): `e = None; del e` in an exception handler (already handled in Bella, RL-1222).
2. **`except* E as e:`** (`codegen.c:2784, 2817`): `reraise_star` / `POP_TOP` / `POP_EXCEPT` / `cleanup_end` (already handled in Bella's `except*` desugaring).
3. **Inlined comprehension raising inside the loop** (`codegen_pop_inlined_comprehension_locals`, `codegen.c:4947`): `state->cleanup` exception handler executes `SWAP 2; POP_TOP` on the incomplete list/set/dict with `NO_LOCATION` -> `-1`.
4. **Unwinding an outer `for` loop across an inner `try...finally` (or `with`) whose `finally` ends in a join**, inside an outer `with` (whose unwind has a line number): `COMPILE_FBLOCK_FINALLY_TRY` sets `*ploc = NO_LOCATION` (`codegen.c:585`), so `COMPILE_FBLOCK_FOR_LOOP` emits `POP_TOP; POP_TOP` on the iterator at `NO_LOCATION` at the join point, and the outer `with`'s located `POP_BLOCK` prevents inlining -> `-1`.

## 2. Compiled Bella Behavior Across the Full Class

We built and ran [probe_discard.py](adv/probe_discard.py) (45 rows covering all four `Expr` forms across every surrounding CFG context, plus `comp_raise_cleanup` and `with_for_try_fin_if_ret`) under both `.venv/bin/python` (CPython 3.15.2) and `./adv-bella adv/probe_discard.py` (`0 typed body(ies), 0 loop region(s)` in [probe_discard.cpp](adv/probe_discard.cpp)).

**Summary:** 45 rows total — **17 agree, 28 differ.**
- On every row where CPython 3.15.2's `flowgraph.c` gives `POP_TOP` a line (all 17 agreements), Bella reports the exact same line, value, and order.
- On every row where CPython 3.15.2 leaves the discard at `-1` (all 28 differences), Bella reports the line of the arm, expression, or unwind that ran — never `-1`.

| Status | Row | CPython 3.15.2 | Compiled Bella |
| :--- | :--- | :--- | :--- |
| DIFF | `ifexp_multiline_next T` | `[('a', -1)]` | `[('a', 61)]` |
| DIFF | `ifexp_multiline_next F` | `[('b', -1)]` | `[('b', 63)]` |
| DIFF | `ifexp_singleline_next T` | `[('a', -1)]` | `[('a', 69)]` |
| OK | `ifexp_end T` | `[('a', 75)]` | `[('a', 75)]` |
| OK | `ifexp_end F` | `[('b', 77)]` | `[('b', 77)]` |
| OK | `ifexp_pass_end T` | `[('a', 81)]` | `[('a', 81)]` |
| DIFF | `ifexp_pass_next T` | `[('a', -1)]` | `[('a', 86)]` |
| OK | `ifexp_ret_const T` | `[('a', 93)]` | `[('a', 93)]` |
| OK | `ifexp_ret_var T` | `[('a', 98)]` | `[('a', 98)]` |
| DIFF | `ifexp_ret_binop T` | `[('a', -1)]` | `[('a', 103)]` |
| OK | `ifexp_raise_bare T` | `[('a', 108)]` | `[('a', 108)]` |
| DIFF | `ifexp_raise_call T` | `[('a', -1)]` | `[('a', 113)]` |
| OK | `ifexp_in_if_with_else T` | `[('a', 119)]` | `[('a', 119)]` |
| OK | `ifexp_in_if_with_else F` | `[('b', 119)]` | `[('b', 119)]` |
| DIFF | `ifexp_in_if_no_else T` | `[('a', -1)]` | `[('a', 129)]` |
| DIFF | `ifexp_in_else T` | `[('a', -1)]` | `[('a', 139)]` |
| OK | `ifexp_in_for_end T` | `[('a', 146)]` | `[('a', 146)]` |
| DIFF | `ifexp_in_for_break T` | `[('a', -1)]` | `[('a', 153)]` |
| DIFF | `ifexp_in_for_continue T` | `[('a', -1)]` | `[('a', 161)]` |
| OK | `ifexp_in_try_end T` | `[('a', 169)]` | `[('a', 169)]` |
| DIFF | `ifexp_in_try_finally_end T` | `[('a', -1)]` | `[('a', 178)]` |
| OK | `ifexp_in_except_end T` | `[('a', 190)]` | `[('a', 190)]` |
| DIFF | `ifexp_in_with_end T` | `[('a', -1)]` | `[('a', 197)]` |
| OK | `ifexp_in_match_case T` | `[('a', 205)]` | `[('a', 205)]` |
| DIFF | `ifexp_in_match_wildcard T` | `[('a', -1)]` | `[('a', 219)]` |
| DIFF | `ifexp_before_while T` | `[('a', -1)]` | `[('a', 225)]` |
| DIFF | `ifexp_const_true` | `[('a', -1)]` | `[('a', 231)]` |
| OK | `ifexp_else_boolop_ret T` | `[('a', 237)]` | `[('a', 237)]` |
| DIFF | `ifexp_else_boolop_ret F` | `[('b', -1)]` | `[('b', 237)]` |
| DIFF | `boolop_and_next` | `[('a', 242), ('b', -1)]` | `[('a', 242), ('b', 243)]` |
| DIFF | `boolop_or_next` | `[('a', -1)]` | `[('a', 249)]` |
| OK | `boolop_or_end` | `[('a', 256)]` | `[('a', 256)]` |
| DIFF | `boolop_or_ret` | `[('a', -1)]` | `[('a', 260)]` |
| DIFF | `boolop_or_if_with_else` | `[('a', -1)]` | `[('a', 266)]` |
| OK | `boolop_or_for_end` | `[('a', 276)]` | `[('a', 276)]` |
| DIFF | `boolop_or_try_end` | `[('a', -1)]` | `[('a', 283)]` |
| DIFF | `compare_chain_next` | `[('a', 291), ('a<b', 291), ('c', 291), ('b', 291), ('b<c', -1)]` | `[('a', 291), ('a<b', 291), ('c', 291), ('b', 291), ('b<c', 291)]` |
| DIFF | `compare_chain_short_next` | `[('a', 297), ('b', 297), ('a<b', -1)]` | `[('a', 297), ('b', 297), ('a<b', 297)]` |
| OK | `compare_chain_ret` | `[('a', 303), ('a<b', 303), ('c', 303), ('b', 303), ('b<c', 303)]` | `[('a', 303), ('a<b', 303), ('c', 303), ('b', 303), ('b<c', 303)]` |
| DIFF | `list_genexpr_next` | `[('1', -1)]` | `[('1', 308)]` |
| OK | `list_genexpr_end` | `[('1', 314)]` | `[('1', 314)]` |
| DIFF | `tuple_genexpr_next` | `[('1', -1)]` | `[('1', 318)]` |
| DIFF | `set_genexpr_next` | `[('1', -1)]` | `[('1', 324)]` |
| DIFF | `comp_raise_cleanup` | `[('c0', -1)]` | `[('c0', 336)]` |
| DIFF | `with_for_try_fin_if_ret T` | `[('it_ret', -1)]` | `[('it_ret', 348)]` |

Why Bella behaves this way:
- In [pipeline/l2/lower.py](pipeline/l2/lower.py) (`ExprStmt`, lines 213-217), `IfExp` and `BoolOp` (and desugared chained `Compare`) lower to `G.If(t, then, orelse)` writing into `result`, which is dead after `G.If`. [pipeline/l2/lifetimes.py](pipeline/l2/lifetimes.py) places `G.Release(result)` at the end of each arm of `G.If`, where `frame.line` is that arm's line.
- `list`/`tuple`/`set`/`all`/`any` of a `GeneratorExp` lowers to a plain `G.Call`, which `ExprStmt` turns into `G.Do(G.Call(...))` at the call's line.
- Inlined comprehension cleanup and `for`/`finally` unwinding release temporaries at the line in force rather than setting `frame.line = -1`.

## 3. Prevalence in Real Code

Measured with [count_real.py](adv/count_real.py) over CPython 3.15.2's standard library (excluding `test`/`tests`/`idle_test`/`turtledemo`/`site-packages`) and `.venv/lib/python3.15/site-packages` (excluding `test`/`tests`):

| Corpus | `.py` files | Non-const `ast.Expr` | AST hits (4 forms) | Compiled CPython 3.15.2 no-line `Expr` `POP_TOP` | `with > for > try/finally(join)` | `__del__` total / with `warn` / with `stacklevel` |
| :--- | ---: | ---: | ---: | ---: | ---: | :--- |
| Pure stdlib | 673 | 18,981 | 1 (`IfExp`) | **0** | 0 | 48 / 17 / 3 |
| `.venv` site-packages | 904 | 19,563 | 2 (`IfExp`) | **2** | 0 | 26 / 1 / 0 |
| **Total** | **1,577** | **38,544** | **3** | **2** | **0** | **74 / 18 / 3** |

Inspecting all 3 AST occurrences:
1. `configparser.py:1135`: `self._handle_header(...) if mo else self._handle_option(...)` — last statement of the function, so CPython inlines `POP_TOP; RETURN_CONST None` (not `-1`), and both arms return `None`.
2. `hypothesis/vendor/pretty.py:964` and `992`: `p.break_() if has_comments else (p.breakable() if idx else None)` followed by `p.pretty(...)` — both compile to no-line `POP_TOP` in CPython 3.15.2, and both discard `None` (no `__del__`).

**Observable real-world triggers across all 1,577 files: 0.**

## 4. Exact Fix Designs in Bella

### Why a naive 1-hour fix is not exact

In [pipeline/l2/lower.py](pipeline/l2/lower.py), emitting `self.again_at(-1)` and releasing `result` after `G.If` for every `ExprStmt(IfExp | BoolOp)` would be an **approximation**: it would break all 17 `OK` rows above (where CPython inlines or duplicates `B_end`), would mishandle mixed-arm cases like `ifexp_else_boolop_ret`, and would still miss `list`/`tuple`/`set`/`all`/`any` of `GeneratorExp`, `comp_raise_cleanup`, and `with_for_try_fin_if_ret`.

Furthermore, [pipeline/l2/lifetimes.py](pipeline/l2/lifetimes.py) strips pre-existing `G.Release` statements (`case G.Release(): return [], live_after`) and places releases itself at last use. Simply emitting `G.Line(-1)` after `G.If` in `lower.py` would still leave `G.Release(result)` inside each arm before `G.Line(-1)`. Any exact fix in L2 needs a minimal use-and-discard marker (e.g., `G.Drop(a)`) emitted after `self.again_at(-1)` that `lifetimes.py` consumes and replaces with `G.Release(a)` right after `G.Line(-1)`. (`G.Line(-1)` is already supported end-to-end by `lower.py`, `eval2.py`, `l3`, `l4` (`frame.line = -1;`), and `runtime/src/call.cpp:3171`, as used for RL-1222 and `except*`.)

### Design A: Compile-time CPython 3.15.2 bytecode oracle + L2 `G.Drop`

- **Mechanism**: Before L0 desugaring (in [pipeline/l1/frontend.py](pipeline/l1/frontend.py)), for any module containing one of the 4 `Expr` forms, call CPython 3.15.2's own `compile(tree, filename, "exec")` and inspect `dis.get_instructions` / `co_positions` to mark each affected `Expr` (and per-arm for nested `IfExp`+`BoolOp`) with `discard_at_no_line`. In `lower.py`, when flagged, keep `a` alive (skip `G.Do(last.op)` even for `Call`) and emit `self.again_at(-1); G.Drop(a)`. `lifetimes.py` turns `G.Drop(a)` into `G.Release(a)`. For `comp_raise_cleanup`, wrap shadowed inlined comprehensions in `try: ... except: _at_line(result = None; raise, -1)`.
- **Build-time cost**: ~1–3 ms per module containing one of the 4 `Expr` forms (0 ms on 99.8% of modules).
- **Run-time cost**: One `frame.line = -1;` store (1 instruction, ~0.3 ns) per flagged `Expr` statement (0 in pure stdlib, 2 in `.venv`); zero elsewhere. (`comp_raise_cleanup` adds a `try/except` frame around shadowed inlined comprehensions.)
- **Proof of exactness**: Differential sweep against CPython 3.15.2 over all 45 rows of `probe_discard.py` plus generated combinations (multi-statement lines, nested `IfExp`/`BoolOp`/`Compare`/`Call(GeneratorExp)`, `pass` 1..3, `return` sizes 1..6, all compound statement endings) plus a 1-to-1 invariant checking every CPython no-line `POP_TOP` maps to a flagged `ExprStmt`.
- **What could go wrong**: Mapping bytecode `POP_TOP` offsets back to AST nodes/arms on multi-statement lines (`a; b`), nested `IfExp`/`BoolOp` with split arm inlining, or inside lambdas/comprehensions; tight coupling of Bella's frontend to CPython's bytecode compiler; `with_for_try_fin_if_ret` still requires separate unwinding surgery in L2/L4.
- **Hours of work**: **4–8 hours** for the `Expr` class alone; **1–2 days** including `comp_raise_cleanup` and `with_for_try_fin_if_ret`.

### Design B: Direct static AST/CFG predicate replicating `codegen.c` + `flowgraph.c`

- **Mechanism**: Preserve `Compare` vs `BoolOp` and `list`/`tuple`/`set`/`all`/`any` of `GeneratorExp` metadata through L0->L1, and implement CPython's `inline_small_or_no_lineno_blocks` (`MAX_COPY_SIZE = 4` + `no_lineno_no_fallthrough`) and `duplicate_exits_without_lineno` rules directly on the AST/L1, feeding the same `G.Line(-1); G.Drop(a)` mechanism in L2.
- **Build-time cost**: <0.1 ms per module.
- **Run-time cost**: Same as Design A (one `frame.line = -1;` store per flagged `Expr` statement; zero elsewhere).
- **Proof of exactness**: Only empirical differential fuzzing against CPython 3.15.2; must reproduce CPython's exact pre-optimization bytecode instruction count for every following `return expr` / `raise expr` / `pass` sequence.
- **What could go wrong**: Extremely fragile — `MAX_COPY_SIZE = 4` depends on CPython's exact instruction count of the *next* statement (`pass` vs `pass; pass`, `return x` vs `return x + y`, `raise E` vs `raise E("x")`). Any discrepancy violates "never approximate", and any CPython pin update can silently break it.
- **Hours of work**: **1–2 days**, plus ongoing pin-bump maintenance.

## Recommendation

**Register a deviation** (do not fix).

### Reasons (against the author's rules)

1. **Exotic trigger, zero real use**: Triggering the difference requires an `Expr` statement of one of four join-ending forms in a non-inlined CFG context (or one of two rarer cleanup paths) discarding a value whose `__del__` inspects the caller's line number (`stacklevel=2` or traceback). Across 1,577 files (38,544 non-constant `Expr` statements) in CPython 3.15.2's stdlib and `.venv`, there are only 2 no-line `Expr` `POP_TOP`s (both in `hypothesis/vendor/pretty.py`, both discarding `None`) and **0** observable triggers.
2. **Not an hour's exact fix**: A 1-hour patch is an approximation (it breaks 17 of 45 measured rows). An exact fix takes 4–8 hours for `Expr` alone (1–2 days for the full class) and either couples Bella's frontend to CPython's `compile()`/`dis` or duplicates `flowgraph.c`'s `MAX_COPY_SIZE = 4` instruction counting.
3. **Not promised by Python**: Reporting `-1` is an incidental artefact of `codegen.c`'s `NO_LOCATION` on `POP_TOP` interacting with `flowgraph.c`'s block-inlining heuristics; Bella's line (the arm, expression, or unwind that ran) is cleaner and consistent with D-52.

### Proposed Deviation Text (`docs/deviations.toml` style)

> a value CPython 3.15.2 lets go of at no line (`-1`)—the discarded result of an expression statement whose outermost expression joins control flow (`if`/`else`, `and`/`or`, a chained comparison, or `list`/`tuple`/`set`/`all`/`any` of a generator expression) where CPython does not inline or duplicate its pop, the incomplete container of an inlined comprehension that raises while shadowing a local, or a `for` iterator unwound across a `finally` ending in a join inside an outer block whose unwind has a line—is let go of by a compiled program at the line of the arm, expression, or unwind that ran; seen in the line of a finaliser's warning or traceback

### Confidence and What Would Change My Mind

- **Confidence**: High (~95%).
- **What would change my mind**: (1) A real target program relying on `lineno == -1` from a discarded-value finaliser warning (very unlikely); or (2) Bella adopting a general CPython-bytecode location oracle for other reasons, which would reduce Design A's incremental cost to ~1 hour.
