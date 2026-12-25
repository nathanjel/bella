# Async generator cleanup on one thread

*A codex session's note of 2026-12-25 (phase 4's third experiment), kept as it was written. `cleanup.py`, `cleanup.out`, `group.py` and `group.out` were the session's scratch probes and their outputs; the kept form of both is `refmodel/tests/test_async_generator_cleanup.py`, which prints the same transcripts (`python -m refmodel.tests.test_async_generator_cleanup probes cpython`, and `probes model`) and compares them. Line numbers of the runtime are those of the tree the session read (before the step's publication).*

## What the caller can see

The CPython 3.15.2 transcript is `cleanup.out`, from `cleanup.py`.
Each case names the cycle flag, hook, action, weakrefs and whether to drive a later close.
For observations with both weakrefs the columns after the label are the finalised bit,
plain reference identity, callback reference identity, `ag_running` and `ag_state`.
Callback and after lines instead test for dead references. After saving an object the
probe adds a fresh callback reference to observe the second death. The probe reads
`f_generator` inside the reference frame to observe the no-hook path without making
a lasting owner. This is reference instrumentation only. AG replaces just the generator
representation in an unraisable message.

| Inside automatic cleanup | Finalised | Plain ref resolves | Callback ref resolves | Callback ran |
| --- | --- | --- | --- | --- |
| Ordinary instance, last count | false | yes | yes | no |
| Async generator, last count | false | no | no | yes |
| Either kind, cyclic collection | true | yes | no | yes |

A hook sees a started generator suspended and idle. An ordinary instance and an async
generator both survive if saved, both then marked. A second drop invokes neither automatic
finaliser again. A recording or failing hook takes the place of close. Discarding the
suspended frame runs no finally in that case. Saving the generator allows an explicit
`aclose()` to run the finally later, even though the automatic finaliser is spent.

The model separates `RefObject._run_finalizer` from its two automatic callers.
`_finalize_from_dealloc` supplies the count and late mark. `finalize` supplies the early
mark for the existing collector. `RefAsyncGenerator.dealloc` places weakref handling
before the count-path call. Ordinary instances retain their existing weakref order.
The 192 generated cases use a failed zero-argument `athrow` to leave a created frame
with hooks initialized. The untouched case is separate. Exhaustion and close release
the frame local, so a self-referencing container holds the finished object for the
collector in those cases.

`group.py` puts an ordinary peer and the async generator in one cycle.
Only the async hook saves the pair. `Both finalisers run` during that
collection and both plain references still resolve afterwards. The second collection
loses both references without another finaliser. The trace sorts the two calls within
the pass because their relative order is unspecified.

## Runtime today and the change needed

Line numbers are for this worktree. CPython references are to the pinned source.
The mark belongs to the caller of the cleanup slot. The object kind determines
where weakrefs go. `runtime/src/gc.cpp:139–141` exposes the mark directly.

| Current code | Consequence for async generators |
| --- | --- |
| `runtime/include/bella/object.hpp:4040–4045` clears weakrefs, sets DEAD and calls the kind's destroyer. `runtime/src/core.cpp:435` routes all three generator kinds to `gen_die`. | This already gives the count route the right weakref order. Preserve it, including on the drop after resurrection. CPython `Objects/genobject.c:206–219`, `Objects/weakrefobject.c:1036ff`. |
| `runtime/src/generator.cpp:630–633` skips finished and already finalised objects. The created-coroutine warning is specific to coroutines. | Keep the automatic guard. An untouched async generator has no hook and gives no warning. A created frame with hooks initialized can still call its cached hook. |
| `634–636` removes DEAD, sets FINALIZED and gives the object one count. | For the async destroyer remove DEAD and supply the count before running user code. Defer FINALIZED. The temporary external count prevents both recursive zero-count disposal and a nested collection finding the object unreachable. |
| `637–646` saves the active error and owner, closes, reports failures and restores both. | Run the async cleanup slot here, preserving the error state through the hook, release of its return value and any unraisable report. Set FINALIZED after this returns, including on reported failure. See `Objects/object.c:579–623` and the existing ordinary instance precedent in `object.hpp:3755–3763`. |
| `647–652` subtracts the private count directly, buffers a survivor and returns, otherwise sets DEAD. | Keep this test. A normal decref to zero would re-enter disposal. The bit stays set if the hook retained the generator or a driver owning it. |
| `653–656` clears any remaining frame, names and allocation. | Release the cached finaliser first, only on true death. Discarding the frame must not invoke another close. CPython `genobject.c:219–238`. |
| `object.hpp:4756–4762,4622–4642` processes callback weakrefs, holds each unmarked object across its kind finaliser, rechecks reachability after the entire pass, clears remaining unreachable weakrefs and breaks cycles. | Preserve all these stages. Callback-free weakrefs to a resurrected group remain live. CPython `Python/gc.c:808,1046,1235,1561–1580`. The mark is per object immediately before its finaliser. |
| `generator.cpp:612–616,628–629` registers a common collector finaliser and marks before checking state. `617–627` saves errors around close. | Keep the early mark in the async collector entry and call the same async cleanup slot used by the count path. Never mark again on entry to the shared slot. |
| `325–336,665–681` implements a separate public wrapper for generators and coroutines. The async type has only iteration methods here. | Bind an async wrapper with the same argument check. Call the slot directly, bypassing both automatic guards and mark writes. It leaves weakrefs alone. It does nothing for a finished frame. Two manual calls and an actual drop on the recorded suspended generator produce three hook calls, all seeing false. |

The smallest scheduling change is to move the single flag write from line 635 to
just before 647 in the async instantiation of the destroyer. Use the existing per-kind
destroyer and collector tables to select the async instantiations. A templated body
can share the sequence with compile-time selection of the slot and mark position.
This keeps the ordinary generator's branches, timing and storage unchanged. Put the
cached strong reference and initialization, closing and running flags in an async-only
extension allocated by `make_async_generator` (455–459). Free it through its actual
type. Extend the async traversal registered at `core.cpp:636` to visit that reference
even after frame completion. The native generator and the two driver types have no
`tp_clear` (`genobject.c:1865,2140,2578`). Cycles rely on a clearable peer.

## What the slot and drivers will need

* `genobject.c:1669–1753,2599–2620` initializes at method call, before driver execution.
  Latch initialization and take the current thread's finaliser before calling firstiter.
  A raising firstiter propagates once and leaves both decisions in force. Replacing
  hooks during or after firstiter has no effect on that generator. Invalid arity
  on asend, anext or aclose fails before entry. Multiple athrow arguments warn first.
  The one-to-three argument check comes after initialization.
* `genobject.c:108–164` returns immediately for a finished frame. Otherwise it calls
  the cached hook with the generator if present and not already closing. A hook error
  goes to `sys.unraisablehook` with the exception class, object None and
  `Exception ignored while finalizing generator AG`. It returns without closing even
  then. A synchronous close failure uses `Exception ignored while closing generator AG`.
* With no eligible hook, close synchronously. An untouched frame never enters its
  finally. A suspended one enters it with `AGEN_RUNNING` and `ag_running == False`.
  No warning or report appears for a simple finally. If it awaits and parks, report
  a RuntimeError with payload `async generator ignored GeneratorExit` and do not drain
  the awaitable. The ordinary close at `generator.cpp:470–511` has the ordinary
  generator diagnostic. The async path needs its own diagnostic and suspension handling.
* `generator.cpp:403–430` currently stops at suspension. Later driver work must
  distinguish a wrapped source yield from an await suspension. The former completes
  asend with StopIteration(value). Explicit aclose sets closing and running before
  injecting GeneratorExit. A parked finally leaves `AGEN_SUSPENDED` with running true
  until another step completes the close with StopIteration. Reuse fails with
  RuntimeError. The driver owns the generator and its pending arguments until
  disposal. An unused driver warns before releasing that ownership. Full delegation,
  cancellation, arbitrary throw arguments, warning locations, event-loop policy and
  shutdown are outside this model.

## Author decision

Section 9 currently says

> For such an object the sequence is CPython's refcount path: `__del__` runs first, once per object (PEP 442); if it resurrects the object, disposal stops and the object lives on with its weak references intact; otherwise weak references are cleared and their callbacks run, then memory is released.

It also says

> A generator whose last reference is dropped while suspended is closed: `GeneratorExit` is raised at the suspension point, `finally` blocks and `__exit__` methods run, and a generator that yields during close raises `RuntimeError`, as CPython does.

How should those sentences apply to native async objects? The ordinary control
follows the first sequence. The async count-path hook already has two dead weakrefs,
can save the object without restoring them and can replace close entirely. The
automatic once-only rule coexists with repeated explicit calls. The cyclic sequence
in section 9 agrees with these observations. D-04 leaves order among unrelated
members open. No shutdown order or new deviation is inferred here.
