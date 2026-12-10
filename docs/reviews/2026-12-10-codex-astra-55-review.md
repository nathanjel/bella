# Bella review A55 (C4's method form and type lookup cache, `cf891fb..51f46ab`): codex, gpt-6.2-astra

- **Date:** 2026-12-10
- **Reviewer:** `codex exec` (codex-cli 0.175.0), model `gpt-6.2-astra`, reasoning effort medium, sandbox `workspace-write`,
  stdin closed; the author's choice for this round while agy's weekly quota is spent (asked again on 2026-12-10)
- **Scope:** phase 2's C4, `54757fe` (a method call without a bound method object, C-3-102; D-23's end) and `51f46ab` (the
  type lookup cache, C-3-103): attribute lookup in `runtime/include/bella/object.hpp`, `runtime/src/core.cpp`, `types.cpp`,
  `abc.cpp`, `refmodel/objects.py` and L2's `GetAttr.method`/`Call.method`, in the worktree `bella-r55` at `51f46ab`
- **Reference interpreter:** CPython 3.15.2 (the worktree's `.venv/bin/python`), its C source read from the 3.15.2 tarball

One narrow run, as the cross-check rule asks for steps that change runtime semantics broadly: 77k tokens, four programs
through a one-build-at-a-time wrapper (`r55-bella`: compiled, `BELLA_ORACLE=off`). The report is as codex wrote it
(`r55/report.md`), its headings one level down; its links point into the worktree. Tag A55 in the review log.

## Attribute lookup review

Reviewed `cf891fb..51f46ab` against CPython 3.15.2.

### 1. Calling through a name introduced by an import loses the property's exception context

[lookup.py](progs/lookup.py), row `import-origin`. The module rebinds an imported name to an instance. Its property raises a fresh `AttributeError`. The row prints the exception's `name` and whether its `obj` is the receiver.

| CPython 3.15.2 | Bella |
| --- | --- |
| `import-origin m True` | `import-origin None False` |

In 54757fe, [pipeline/l2/lower.py](../pipeline/l2/lower.py#L541) selects the method form for any simple attribute call under its argument limit. CPython's `maybe_optimize_method_call` first checks `is_import_originated` in `Python/codegen.c` and emits an ordinary attribute read when the receiver's name was imported at module scope. That read fills in the exception context. Both implementations print `local-origin None False` when the same object is passed under a different parameter name.

[contexts.py](progs/contexts.py) also reproduces finding 1 with a local that shadows the import. The empty slot loses its exception context. After deletion of the instance dict, the choice of lookup form also reverses destruction order. CPython's ordinary read materializes an ordinary dict, whose values go in insertion order. Bella leaves the dict absent, so the subsequent writes create a split dict, whose values go in shared-key order here.

| Row | CPython 3.15.2 | Bella |
| --- | --- | --- |
| `shadow-import-slot` | `('m', True)` | `(None, False)` |
| `dict-order True` | `['second', 'first']` | `['first', 'second']` |
| `dict-order False` (ordinary local name) | `['first', 'second']` | `['first', 'second']` |

### 2. A built-in method descriptor on an incompatible receiver skips argument evaluation

[forms.py](progs/forms.py) assigns `list.append` and `int.__add__` to an unrelated class. CPython evaluates the argument before the descriptor checks the receiver. Bella raises during lookup, skipping the argument's side effect and, in the second row, changing the exception the caller catches.

| Row | CPython 3.15.2 | Bella |
| --- | --- | --- |
| `foreign-method` | `TypeError ['arg']` | `TypeError []` |
| `foreign-argument-error` | `LookupError ['stop']` | `TypeError []` |
| `foreign-wrapper` | `TypeError ['arg']` | `TypeError []` |

54757fe sets the internal method-descriptor flag only on [the Python function type](../runtime/src/types.cpp#L4128). Consequently [load_method](../runtime/include/bella/object.hpp#L2450) binds both of these descriptors during lookup. CPython's `_PyObject_GetMethodStackRef` in `Objects/object.c` also recognizes the method-descriptor and wrapper-descriptor types and hands them to the call with the original receiver.

### 3. A missing method loses the AttributeError context from __getattr__

[forms.py](progs/forms.py), row `missing-hook`, reproduced twice. The hook logs the missing name and raises a fresh `AttributeError`. The output shows the exception's name, whether its object is the receiver, and the hook log.

| CPython 3.15.2 | Bella |
| --- | --- |
| `missing-hook ('m', True) ['m']` | `missing-hook (None, False) ['m']` |

In 54757fe, [load_method](../runtime/include/bella/object.hpp#L2449) identifies a hooked lookup by inspecting `plan.hook`. For a [direct miss](../runtime/include/bella/object.hpp#L2295), the plan carries `__getattr__` in `found` and leaves `hook` empty. The [exception handler](../runtime/src/ops.cpp#L1339) consequently skips context assignment. When a property raises before the same hook runs, the plan retains the hook and both implementations supply the context. Ordinary attribute reads also agree.

### 4. Repeated super method lookup gives the property's exception the wrong context

[contexts.py](progs/contexts.py), row `super-property`. The same `super().m()` call site runs four times. Each lookup reaches an inherited property that raises a fresh `AttributeError`. The row records its name and the type of its object.

| CPython 3.15.2 | Bella |
| --- | --- |
| `[('m', 'super'), (None, 'NoneType'), (None, 'NoneType'), (None, 'NoneType')]` | `[('m', 'super'), ('m', 'super'), ('m', 'super'), ('m', 'super')]` |

54757fe routes [every super receiver](../runtime/src/ops.cpp#L1302) through ordinary `getattr`, which fills in the error context. CPython's initial `_LOAD_SUPER_ATTR` does that too. Its specialized `_LOAD_SUPER_ATTR_METHOD` calls `_PySuper_Lookup` directly and propagates the property's own exception. Both paths are in the pin's `Python/bytecodes.c`.

### 5. An instance-dict comparison that raises AttributeError hides a valid class method

[contexts.py](progs/contexts.py), row `dict-error-hook`. A key in the instance dict hashes like `"m"`. Its equality method logs `eq` and raises `AttributeError`. The class has both a real method returning 17 and a `__getattr__` hook. CPython calls the real method. Bella reaches the exception handler in the test.

| CPython 3.15.2 | Bella |
| --- | --- |
| `dict-error-hook 17 ['eq']` | `dict-error-hook (None, False) ['eq']` |

54757fe's [load_method](../runtime/include/bella/object.hpp#L2448) determines the lookup mode after `plan_at` returns. The dict comparison raises inside that call, before Bella reaches either the class method or the hook. CPython's `_Py_slot_tp_getattr_hook` uses `_PyObject_GenericGetAttrWithDict(..., suppress=1)`, which clears an `AttributeError` from the dict probe and continues to the class descriptor. With the hook removed, both runtimes propagate the comparison error.

### 6. Falling back from a cached instance method compares the dict key twice

[contexts.py](progs/contexts.py), the three consecutive `dict-probe` rows, all at the same method call site. The key initially compares equal to `"m"`, so the instance callable wins. After the key starts comparing unequal, the class method wins. On that transition Bella runs user-defined equality twice.

| Row | CPython 3.15.2 | Bella |
| --- | --- | --- |
| First, equal | `dict-probe True shadow ['eq']` | `dict-probe True shadow ['eq']` |
| First unequal | `dict-probe False 17 ['eq']` | `dict-probe False 17 ['eq', 'eq']` |
| Second unequal | `dict-probe False 17 ['eq']` | `dict-probe False 17 ['eq']` |

54757fe routes the method load through [plan_at](../runtime/include/bella/object.hpp#L2448). Its [cached InstanceDict branch](../runtime/include/bella/object.hpp#L2324) probes the dictionary, misses, and returns no plan. The generic planner probes the same dictionary again. The double-probe fallback is shared with the pre-existing ordinary-read path. The pin's `_PyObject_GetMethodStackRef` probes the dict once.

### Checks that agreed

All four programs exited 0 on both runtimes. The comparisons covered 52 labeled rows, including repeated calls at the same site.

- [lookup.py](progs/lookup.py) matched on instance shadowing, changing a descriptor from non-data to data and back, adding and deleting a fallback hook, receiver destruction before an argument to an instance callable, and weakref callback order.
- [forms.py](progs/forms.py) matched on method replacement in a class injected by a metaclass's `mro()`, for both the original class and a subclass.
- All 15 rows in [cache.py](progs/cache.py) matched. These cover changes on both sides of a diamond, reassignment of the existing bases, a metaclass property taking precedence over a class attribute, a finalizer and weakref callback looking up the replacement during the write, overriding and restoring `list.append`, and collection of a subclass after its method lookup.
