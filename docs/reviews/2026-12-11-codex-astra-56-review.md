# Bella review A56 (C4's store site, site form and class call, `0801aa2..4b5e663`): codex, gpt-6.2-astra

- **Date:** 2026-12-11
- **Reviewer:** `codex exec` (codex-cli 0.175.0), model `gpt-6.2-astra`, reasoning effort medium, sandbox `workspace-write`,
  stdin closed. The author chose it for this round, asked again on 2026-12-11, while agy's weekly quota is spent (it resets
  2026-12-14).
- **Scope:** phase 2's C4, three steps:
  - `7c51d5a`: a store's site, CPython's `STORE_ATTR_INSTANCE_VALUE` (C-3-105);
  - `b91fe41`: the form of a site in generated code (`BELLA_SITE`, `BELLA_INTRINSIC`);
  - `814c103`: a class call's path to `__init__`, CPython's `CALL_ALLOC_AND_ENTER_INIT` (C-3-106; D-45).

  The review ran in the worktree `bella-r56` at `4b5e663`.
- **Reference interpreter:** CPython 3.15.2 (the worktree's `.venv/bin/python`). Its C source was read from the 3.15.2
  tarball.

One run, as the cross-check rule asks for steps that change runtime semantics broadly: 108k tokens, six programs through a
one-build-at-a-time wrapper (`r56-bella`: compiled, `BELLA_ORACLE=off`). The prompt asked for invalidation first: what can
change a class, its bases, its metaclass or an instance between a site learning an entry and using it.

The report is as codex wrote it (`r56/report.md`), its headings one level down. Its links point into the worktree. Tag A56 in
the review log.

## Phase 2 inline-cache review at 4b5e663

**No regression attributable to 0801aa2..4b5e663 was confirmed.** The two differential programs below distinguish Bella from CPython 3.15.2 on the exact operations these commits specialise. Both produced identical output when compiled at the parent revision, 0801aa2, and at 4b5e663. The commit references identify where the new paths preserve the earlier behavior.

### 1. A specialised attribute store holds the incoming value through the outgoing value's finaliser

[Program](progs/store_value_lifetime.py). Each call to `replace()` executes `box.x = Incoming()` at the same place. The previous value's finaliser deletes the new attribute and then prints. Neither value is on a reference cycle.

| Call | CPython 3.15.2 stdout, in order | Bella stdout, in order |
|---|---|---|
| 1 | outgoing done, incoming dies | outgoing done, incoming dies |
| 2–4 (each) | incoming dies, outgoing done | outgoing done, incoming dies |

Both runs exit 0. In 7c51d5a, `store_cached` passes a borrowed value to `detail::store_promoted` in `runtime/include/bella/object.hpp`. The latter increments it before exchanging the field and dropping its old value. The generated caller still owns the temporary until the store returns. CPython's specialised `_STORE_ATTR_INSTANCE_VALUE` transfers the stack reference directly into the field before dropping the old value (`Python/bytecodes.c`). Deleting the field can therefore run the incoming finaliser inside the outgoing one. The new specialisation preserves the previous Bella store’s ownership behavior. The first call shows the generic ownership order on both runtimes.

### 2. A repeatedly called class can construct instances after becoming abstract on CPython

[Program](progs/abstract_call.py). Eight calls warm the single `C()` site. The program then sets `C.__abstractmethods__` to a nonempty frozenset and counts how many of the next 200 calls return an instance.

| CPython 3.15.2 stdout | Bella stdout |
|---|---|
| `148` | `0` |

Both runs exit 0. CPython initially raises `TypeError` after the version change. Its specialiser can install a new `CALL_ALLOC_AND_ENTER_INIT` entry for the abstract class. Neither `specialize_class_call` nor the specialised allocation checks the abstract flag. Bella's `type_call` in 814c103 explicitly tests `!cls->abstract` on a hit and falls through to the generic abstract-class error every time. The registration of D-45 covers argument ownership. This constructor takes no arguments.

### Invalidation checks that agreed

- [Store and metaclass mutations](progs/invalidation.py) exercises a nested store from a finaliser that just installed a descriptor setter, an inherited `__setattr__` added and removed, dictionary replacement and deletion, same-base reassignment, and adding and removing a metaclass call override.
- [Constructor mutations](progs/constructor_mutation.py) exercises inherited `__init__` replacement followed by recursive construction, a binding descriptor that deletes itself, and a finaliser that installs `__new__` and immediately calls the class. Removing the allocator restores the inherited initializer.
- [Weak callback during a failed construction](progs/weak_init.py) replaces the running initializer, drops its last reference, and calls the class again from the weak reference callback. Both runtimes call the replacement before the outer `TypeError` handler.
- [Metaclass descriptor](progs/metaclass_descriptor.py) adds `__set__` to the metaclass of an inherited class attribute after ten stores. The setter deletes itself and re-enters the original store. Both runtimes store 21 during re-entry and finish with 9 after ten further writes.
