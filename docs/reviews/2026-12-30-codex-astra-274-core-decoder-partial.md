| Point | Verdict | Evidence |
| --- | --- | --- |
| 1. Prior holds | accept | Four located depth failures, six located omissions, 108 unchanged outcomes |
| 2. Other inputs | hold | A supplier raising a direct subclass of BaseException escapes both entry points |
| 3. Regressions | pending | |
| 4. CPU cost | hold | 16.97–16.98 process CPU seconds for both arms combined |

# A274 closing review of 657fd666 against 5796b235

## 1. A271 reproductions

I ran [esc.py](../a271/esc.py) and [matrix.py](../a271/matrix.py) unchanged on CPython 3.15.2. At recursion limit 1,000 both entry points returned INVALID at `events[0].result…`, E1, for 10,000 levels and the shared 320 + 320. Both returned HELD at `fixture.epoch` with and without the alias. The reader also returned HELD at `fixture.initial.bindings[0].source` both ways. [No exception or late hook](esc.log). [Matrix output](matrix.log) matched A271 byte for byte, including 84 INVALID, 10 VALID, 10 PREFIX and 4 HELD. All 20 successes matched replay.

## 4. CPU cost

I ran only the canonical module in two separate concurrent pytest processes, one full run per process. [Timing plugin](cpu.py) uses `process_time_ns()` around each pytest phase. The table gives call seconds. [Run 1](cpu1.log) and [run 2](cpu2.log) also give setup, teardown and totals. Both passed 26/26. The test phases used 21.248 and 21.247 CPU seconds, and the processes used 21.926 and 21.927 CPU seconds through session finish. Elapsed times of 73.64 and 81.98 s include contention.

| Test | CPU s, run 1 | CPU s, run 2 |
| --- | ---: | ---: |
| `test_changing_event_key[history0]` | 0.00130 | 0.00126 |
| `test_changing_event_key[history1]` | 0.00098 | 0.00088 |
| `test_changing_key_hash` | 0.03705 | 0.03581 |
| `test_changing_worker_result` | 0.03583 | 0.03682 |
| `test_direct_value_requires_exact_class` | 0.00054 | 0.00066 |
| `test_duplicate_key` | 0.00088 | 0.00082 |
| `test_unexpected_key_precedes_its_contents` | 0.00289 | 0.00304 |
| `test_shared_and_cyclic_sequences` | 0.00521 | 0.00566 |
| `test_id_payload_is_captured_at_its_slot` | 0.00544 | 0.00497 |
| `test_canonical_sweep` | 4.07262 | 4.07017 |
| `test_expanded_depth[10000-0-decode_history]` | 0.00902 | 0.00902 |
| `test_expanded_depth[10000-0-check_publish]` | 0.01228 | 0.01198 |
| `test_expanded_depth[320-320-decode_history]` | 0.00527 | 0.00535 |
| `test_expanded_depth[320-320-check_publish]` | 0.00713 | 0.00714 |
| `test_field_overflow_only` | 0.00303 | 0.00308 |
| `test_authority_alias[fixture.epoch-decode_history]` | 0.00580 | 0.00595 |
| `test_authority_alias[fixture.epoch-check_publish]` | 0.02473 | 0.02347 |
| `test_authority_alias[fixture.initial.bindings[0].source-decode_history]` | 0.00559 | 0.00567 |
| `test_authority_alias[fixture.initial.bindings[0].source-check_publish]` | 0.00589 | 0.00535 |
| `test_control_alias` | 0.00336 | 0.00322 |
| `test_authority_validated_before_supplier` | 0.00109 | 0.00142 |
| `test_marker_detached` | 0.00256 | 0.00262 |
| `test_verdict_sweep[decode_history]` | 8.24981 | 8.28676 |
| `test_verdict_sweep[check_publish]` | 8.72244 | 8.68854 |
| `test_large_diagnostic_integers[decode_history]` | 0.00682 | 0.00688 |
| `test_large_diagnostic_integers[check_publish]` | 0.00727 | 0.00713 |
| **Verdict sweep** | 16.97226 | 16.97530 |
| **All calls** | 21.23482 | 21.23367 |

Each arm separately fits ten seconds. I applied the budget to the full new guard, both entry points combined, excluding the older canonical sweep. Splitting across workers leaves the total CPU cost unchanged.

### Reduction measured in a review copy

[This one change to `_positions`](test_reduced.py) keeps **every** seed, position, replacement and entry point. When descending into event `i` of a 17-event publish seed, use `(h.MISSING,) * i` for the preceding siblings instead of copying `value[:i]`. Keep the original prefix when `location.endswith(".epoch")`. All items after the target, its index, the actual replacement and the assertions stay as before. This reduces repeated traversal of already tested events. It removes zero trials, the smallest possible reduction by trial count.

[Measured](reduced.log) at **4.222 + 4.454 = 8.676 CPU s** for the calls. Each arm still ran 4,406 depth INVALID, 4,352 alias INVALID, 54 alias HELD and 4,406 hostile INVALID. The loss is context. Those later non-epoch probes no longer check interactions with fully populated earlier publish events, including memoized objects first seen there. The targeted alias and shared-depth tests stay intact.

## 2. Additional inputs

[Probe](probe.py) · [Results](probe.log). Both entry points raised for each of the following finite inputs. `Signal` is a private `class Signal(BaseException): pass`. No interpreter signal, cancellation, model patch, recursion-limit change or other environmental change was involved.

| Input on a fresh encoded reader with its exact fixture | decode_history | check_publish |
| --- | --- | --- |
| Replace events with a singleton containing a dict subclass whose `items()` yields `("event", Event(1))` then raises `Signal("supplier")` | Signal | Signal |
| Replace `events[0].arguments` with a list subclass whose iterator yields 1 then raises `Signal("supplier")` | Signal | Signal |

Both `_Capture.take` and `_Capture.snapshot` catch `Exception` (histories.py lines 824 and 744, respectively). A direct subclass of `BaseException` bypasses both, then bypasses the outer `_Contradiction` handler. Raising RuntimeError or RecursionError instead gives INVALID at `events[0]` or `events[0].arguments`, E1. I count the direct subclass because the stated contract covers every input. An unconditional catch during supplier execution will also catch control-flow exceptions raised there, including real interrupts.

The other 374 calls in the main probe returned Results. All 16 VALID/PREFIX calls matched full replay, using a preserved fixture for the deliberate class changes.

* A shared graph mapping worked. Sharing a binding as a read held at missing kind. The reverse failed on unexpected kind. A mapping back edge, shared lists under multiple schemas, a shared list of mappings, an alternating list/tuple chain reused at 300 + 300 levels, and a branching shared value all returned verdicts.
* At width 100,000 I tested a result, a list shared by arguments and result, repeated root IDs, missing event slots and a tuple shared by the wire and the fixture's allowed field. Both entry points returned INVALID or HELD.
* The rebuilt fixture used the actual event and read leaves. I also used the fixture, typed history, initial graph and binding tuple directly as wire objects, shared the same nested Value and live tuple with the fixture, and separately copied both inputs of all ten seeds. Restored list and tuple subclasses at branches, live, bindings and binding key all returned INVALID at fixture.
* One Event shared among initial debit, step and final debit changed class before or after the initial debit ID, on entry to the events list, during unpacking of the step's event pair, or after the step. The first timing gave INVALID and the rest used the captured ID. No late method ran. A271's source feed also returned HELD at the source with zero hooks on check_publish for both attached and detached fixtures.
* Across 35 depths from 250 to 10,000, including every depth 465–495, I checked authority inputs, an extension result, two equal binding keys, and a result shared with a read and fixture value.
