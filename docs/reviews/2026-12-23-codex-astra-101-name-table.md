# Worker 7 — CPython name lookup

Profiling the empty program, cli_easy_slugs and service_tricky_markdown on the seed-zero fixed inputs. The two targets bracket the profile's inclusive cost range. No source changes yet.

## Baseline collection in progress

Read the profile attribution, reproduction and candidate 3, RL-1084 and RL-1087, and all lookup sites. The current store path already filters descriptors once per class and class name in data_descriptor_names. Its requests for complete runs are separate from membership queries. An empty program made 4,952 cpython_find calls and only 10 additional requests for a scope. Slugs made 10,212 and 15 respectively. cpython_attribute_kind and mark_cmethods already account for 3,496 of the empty program's queries. The answers drive setup even on success.

## Before

All three use local wbuild binaries, the exact fixed arguments, cwd and run_targets.env_for(0) from val/profile/measure.py. Checked stdout, stderr and status against the fixed outputs (empty output and status zero for bench/nothing). Costs use one uninstrumented binary run per input under Valgrind Callgrind. In separate runs GDB on Valgrind's local vgdb pipes captured both string_view arguments at cpython_find entry, and the extra scope arguments at the descriptor call. Membership of the captured byte pairs was evaluated against the generated rows with tools.missing_names.table. All 12,403 rows are distinct single-colon keys. Trace totals are checked against Callgrind incoming edges. On x86-64 the has wrapper saves its caller's return address 16 bytes above find's. For the ten busiest sites per program the wrapper is folded into its caller, and the suffix is the absolute hexadecimal return PC in that binary. The per-function caller lists above each site table are Callgrind edges, including any tail calls. Inlined calls are charged to the containing function.

Find and has are cpython_find and cpython_has. Distinct counts pairs for both and scopes for scope_entries, whose hits are nonempty runs. Inclusive instruction counts overlap. A miss can be an ordinary successful operation. md stands for service_tricky_markdown.

### empty (35,578,524 Ir total)

| Function | Calls | Distinct | Hits | Misses | Inclusive Ir |
| --- | ---: | ---: | ---: | ---: | ---: |
| find | 4,952 | 4,211 | 2,769 | 2,183 | 2,986,219 |
| has | 2,138 | 2,114 | 335 | 1,803 | 1,363,602 |
| scope_entries | 4,962 | 204 | 4,954 | 8 | 1,217,862 |

* find from cpython_attribute_kind 2,236, cpython_has 2,138, cpython_type_number 275, refuse_in 146, cpython_type_text 127, refuse_absent_attribute 19, run_program 10, refuse_shadowed 1.
* has from mark_cmethods 1,260, hide_bootstrap_names 270, builtin_type 154, present_native_class 111, present_as_c_types 82, present_methods 70, ExceptionClasses::make 69, init_types 68, solid_base 32, init_slots 17, present_builtin_class 5.
* scope_entries from cpython_find 4,952, refuse_absent_data_descriptor 10.

| Site at return PC | Calls | Distinct pairs | Hits | Misses | Most frequent pair | Times |
| --- | ---: | ---: | ---: | ---: | --- | ---: |
| cpython_attribute_kind+4afa80 | 2,236 | 1,851 | 2,029 | 207 | `mappingproxy:__iter__` | 6 |
| mark_cmethods+692726 | 1,260 | 1,260 | 21 | 1,239 | `cmethod:property.__init__` | 1 |
| cpython_type_number+4af184 | 275 | 124 | 274 | 1 | `flags:object` | 61 |
| hide_bootstrap_names+5780c0 | 270 | 270 | 118 | 152 | `_frozen_importlib:__name__` | 1 |
| refuse_in+4b207b | 142 | 22 | 0 | 142 | `module:__path__` | 20 |
| cpython_type_text+4af13a | 127 | 89 | 127 | 0 | `offsets:object` | 32 |
| builtin_type+5075bf | 77 | 77 | 44 | 33 | `final:object` | 1 |
| builtin_type+5075e3 | 77 | 77 | 22 | 55 | `weakref:object` | 1 |
| present_as_c_types+6c11fa | 77 | 77 | 12 | 65 | `object:__class_getitem__` | 1 |
| ExceptionClasses::make+51193a | 69 | 69 | 0 | 69 | `weakref:BaseException` | 1 |

### slugs (141,260,700 Ir total)

| Function | Calls | Distinct | Hits | Misses | Inclusive Ir |
| --- | ---: | ---: | ---: | ---: | ---: |
| find | 10,212 | 6,464 | 4,800 | 5,412 | 5,830,918 |
| has | 3,459 | 3,092 | 783 | 2,676 | 2,111,449 |
| scope_entries | 10,227 | 288 | 10,218 | 9 | 2,220,628 |

* find from cpython_attribute_kind 3,550, cpython_has 3,459, refuse_in 1,784, cpython_type_number 793, cpython_type_text 239, refuse_shadowed 201, refuse_absent_attribute 92, refuse_unimplemented_operator 84, run_program 10.
* has from mark_cmethods 1,748, present_native_class 445, solid_base 380, hide_bootstrap_names 270, present_methods 206, builtin_type 166, present_as_c_types 82, ExceptionClasses::make 69, init_types 68, init_slots 17, present_builtin_class 5, overrides_builtin 3.
* scope_entries from cpython_find 10,212, refuse_absent_data_descriptor 15.

| Site at return PC | Calls | Distinct pairs | Hits | Misses | Most frequent pair | Times |
| --- | ---: | ---: | ---: | ---: | --- | ---: |
| cpython_attribute_kind+4afa80 | 3,550 | 2,946 | 2,983 | 567 | `bytearray:__setitem__` | 70 |
| refuse_in+4b207b | 1,763 | 82 | 0 | 1,763 | `object:__isabstractmethod__` | 536 |
| mark_cmethods+692726 | 1,748 | 1,745 | 46 | 1,702 | `cmethod:_thread._local.__new__` | 2 |
| cpython_type_number+4af184 | 793 | 199 | 791 | 2 | `flags:object` | 247 |
| hide_bootstrap_names+5780c0 | 270 | 270 | 118 | 152 | `_frozen_importlib:__name__` | 1 |
| cpython_type_text+4af13a | 239 | 100 | 239 | 0 | `offsets:object` | 103 |
| refuse_shadowed+4b1ec5 | 201 | 14 | 0 | 201 | `int:__class__` | 125 |
| solid_base+694864 | 190 | 13 | 190 | 0 | `flags:_io._IOBase` | 51 |
| solid_base+694a0a | 190 | 13 | 161 | 29 | `solid:_io._IOBase` | 51 |
| present_methods+6c0309 | 103 | 102 | 30 | 73 | `generic_getattro:_thread._local` | 2 |

### md (448,011,349 Ir total)

| Function | Calls | Distinct | Hits | Misses | Inclusive Ir |
| --- | ---: | ---: | ---: | ---: | ---: |
| find | 26,258 | 9,165 | 11,968 | 14,290 | 15,108,178 |
| has | 4,849 | 4,094 | 1,326 | 3,523 | 2,897,957 |
| scope_entries | 26,274 | 428 | 26,265 | 9 | 5,534,202 |

* find from cpython_attribute_kind 9,399, refuse_shadowed 6,390, cpython_has 4,849, refuse_in 2,954, cpython_type_number 1,681, cpython_type_text 552, refuse_unimplemented_operator 305, refuse_absent_attribute 118, run_program 10.
* has from mark_cmethods 1,807, present_native_class 1,112, solid_base 776, present_methods 474, hide_bootstrap_names 270, builtin_type 166, present_as_c_types 82, ExceptionClasses::make 69, init_types 68, init_slots 17, present_builtin_class 5, overrides_builtin 3.
* scope_entries from cpython_find 26,258, refuse_absent_data_descriptor 16.

| Site at return PC | Calls | Distinct pairs | Hits | Misses | Most frequent pair | Times |
| --- | ---: | ---: | ---: | ---: | --- | ---: |
| cpython_attribute_kind+4afa80 | 9,399 | 4,307 | 8,412 | 987 | `bytearray:__setitem__` | 4186 |
| refuse_shadowed+4b1ec5 | 6,390 | 23 | 0 | 6,390 | `int:__class__` | 5595 |
| refuse_in+4b207b | 2,911 | 142 | 0 | 2,911 | `object:__isabstractmethod__` | 634 |
| mark_cmethods+692726 | 1,807 | 1,804 | 36 | 1,771 | `cmethod:_thread._local.__new__` | 2 |
| cpython_type_number+4af184 | 1,681 | 338 | 1,674 | 7 | `flags:object` | 469 |
| cpython_type_text+4af13a | 552 | 228 | 552 | 0 | `offsets:object` | 266 |
| solid_base+694864 | 388 | 17 | 388 | 0 | `flags:typing.Generic` | 98 |
| solid_base+694a0a | 388 | 17 | 253 | 135 | `solid:typing.Generic` | 98 |
| refuse_unimplemented_operator+4b5c00 | 305 | 11 | 0 | 305 | `cmp:instance==instance` | 73 |
| hide_bootstrap_names+5780c0 | 270 | 270 | 118 | 152 | `_frozen_importlib:__name__` | 1 |

The repeated Markdown checks include the inherited __class__ check in refuse_shadowed (5,595 misses on int), a descriptor-kind hit on bytearray.__setitem__ (4,186), ordinary __isabstractmethod__ misses in refuse_in, and flags and offsets repeatedly queried during class setup. Slugs has the same pattern with smaller counts. The first store checks complete runs only 10, 15 and 16 times. Empty has 4,211 distinct queries out of 4,952. Caching repeated answers alone would leave most startup searches.

Class setup, method binding and slot decisions consume hits. The refusal paths must test for missing CPython entries before allowing an inherited attribute or normal fallback, including hooks. The native module and global checks distinguish deletion from a missing implementation. No caller will move. An index over the generated rows can answer any pair of byte strings and still check the full key on collisions, without changing type lookup, descriptor caches or class state.

## Implementation and tests

Wrote the previous scope-run and binary search as an independent test reference. The test asks the linked runtime through cpython_has and cpython_type_text, which passes the class name through to cpython_find and returns the kind, distinguishing an empty kind from no row. It covers the Cartesian product of scopes and names, prefixes of every scope, a byte change at each position of every name, empty inputs, colons, NULs, non-ASCII and long inputs. The paired Python program covers repeated misses, AttributeError context, and stores that shadow an inherited method followed by deletion. CPython 3.15.2 returned 104 lines.

Then changed only call.cpp in production. A constexpr index is built from CPYTHON_NAMES itself. The generator and its --check remain unchanged. The 32,768 slots hold 16-bit row numbers plus one, leaving zero for an empty slot. Insertion and lookup probe linearly from FNV-1a of the complete bytes. At most half the slots are occupied, so each probe terminates. The first matching row in insertion order wins. The length bound is derived from the same rows and checked before hashing. Length, separator, prefix and suffix together check every byte of scope, colon and name. The same index takes dynamically constructed strings. Only descriptor enumeration needs a whole run, and still uses scope_entries. No class state, lookup cache or model changed.

A Python simulation over the generated rows found 10,074 first-slot hits, 1.299 probes per successful query on average and a maximum of 15. The longest key is 70 bytes. The compile-time check rejects more than 65,535 rows.

The sweep generates 3,163,859 queries, including 546 scopes by 5,291 names. tools/cpython_names.py --check confirmed 12,403 names with CPython 3.15.2 before and after the edit. Ruff, mypy and git diff --check passed. Waiting for the shared build slot.

## After

| Input | Fewer find Ir | Reduction | Fewer whole-program Ir | Reduction |
| --- | ---: | ---: | ---: | ---: |
| empty | 1,878,256 | 62.90% | 1,894,474 | 5.32% |
| slugs | 3,576,332 | 61.33% | 3,539,484 | 2.51% |
| md | 10,056,259 | 66.56% | 10,003,444 | 2.23% |

The empty binary's text and read-only data grew by 66,356 bytes by size, of which NAME_INDEX occupies 65,544 by nm. Data and BSS sizes did not change. No wall-time estimate.

GCC inlined scope_entries into refuse_absent_data_descriptor, its only remaining caller. There are zero out-of-line calls. Its row below uses the number of executions and inclusive Ir in a separate Callgrind instruction dump of that caller. In all three binaries the block starts with the scope map guard at 0x4b1d76. Follow both sides of branches through the lookup and construction paths, counting each instruction address once with its executed frequency and its call edges. Stop before 0x4b1de8 where the returned span is used. Start and end execution counts agree with the separate trace of the scope bytes from the stack at the guard. This is a machine-code boundary for inlined work. Whole-program and function counts come from the usual full runs.

The ordered traces match before and after for all 41,422 pairs and all 41 descriptor-run queries. All three programs matched expected stdout, stderr and status in every completed profile.

### empty (33,684,050 Ir total)

| Function | Calls | Distinct | Hits | Misses | Inclusive Ir |
| --- | ---: | ---: | ---: | ---: | ---: |
| find | 4,952 | 4,211 | 2,769 | 2,183 | 1,107,963 |
| has | 2,138 | 2,114 | 335 | 1,803 | 476,572 |
| scope_entries | 10 | 10 | 10 | 0 | 18,865 |

* find from cpython_attribute_kind 2,236, cpython_has 2,138, cpython_type_number 275, refuse_in 146, cpython_type_text 127, refuse_absent_attribute 19, run_program 10, refuse_shadowed 1.
* has from mark_cmethods 1,260, hide_bootstrap_names 270, builtin_type 154, present_native_class 111, present_as_c_types 82, present_methods 70, ExceptionClasses::make 69, init_types 68, solid_base 32, init_slots 17, present_builtin_class 5.
* scope_entries from refuse_absent_data_descriptor (inlined) 10.

| Site at return PC | Calls | Distinct pairs | Hits | Misses | Most frequent pair | Times |
| --- | ---: | ---: | ---: | ---: | --- | ---: |
| cpython_attribute_kind+4af2e0 | 2,236 | 1,851 | 2,029 | 207 | `mappingproxy:__iter__` | 6 |
| mark_cmethods+692ae6 | 1,260 | 1,260 | 21 | 1,239 | `cmethod:property.__init__` | 1 |
| cpython_type_number+4ae9d4 | 275 | 124 | 274 | 1 | `flags:object` | 61 |
| hide_bootstrap_names+578480 | 270 | 270 | 118 | 152 | `_frozen_importlib:__name__` | 1 |
| refuse_in+4b18db | 142 | 22 | 0 | 142 | `module:__path__` | 20 |
| cpython_type_text+4ae98a | 127 | 89 | 127 | 0 | `offsets:object` | 32 |
| builtin_type+50797f | 77 | 77 | 44 | 33 | `final:object` | 1 |
| builtin_type+5079a3 | 77 | 77 | 22 | 55 | `weakref:object` | 1 |
| present_as_c_types+6c15ba | 77 | 77 | 12 | 65 | `object:__class_getitem__` | 1 |
| ExceptionClasses::make+511cfa | 69 | 69 | 0 | 69 | `weakref:BaseException` | 1 |

### slugs (137,721,216 Ir total)

| Function | Calls | Distinct | Hits | Misses | Inclusive Ir |
| --- | ---: | ---: | ---: | ---: | ---: |
| find | 10,212 | 6,464 | 4,800 | 5,412 | 2,254,586 |
| has | 3,459 | 3,092 | 783 | 2,676 | 795,158 |
| scope_entries | 15 | 15 | 15 | 0 | 29,976 |

* find from cpython_attribute_kind 3,550, cpython_has 3,459, refuse_in 1,784, cpython_type_number 793, cpython_type_text 239, refuse_shadowed 201, refuse_absent_attribute 92, refuse_unimplemented_operator 84, run_program 10.
* has from mark_cmethods 1,748, present_native_class 445, solid_base 380, hide_bootstrap_names 270, present_methods 206, builtin_type 166, present_as_c_types 82, ExceptionClasses::make 69, init_types 68, init_slots 17, present_builtin_class 5, overrides_builtin 3.
* scope_entries from refuse_absent_data_descriptor (inlined) 15.

| Site at return PC | Calls | Distinct pairs | Hits | Misses | Most frequent pair | Times |
| --- | ---: | ---: | ---: | ---: | --- | ---: |
| cpython_attribute_kind+4af2e0 | 3,550 | 2,946 | 2,983 | 567 | `bytearray:__setitem__` | 70 |
| refuse_in+4b18db | 1,763 | 82 | 0 | 1,763 | `object:__isabstractmethod__` | 536 |
| mark_cmethods+692ae6 | 1,748 | 1,745 | 46 | 1,702 | `cmethod:_thread._local.__new__` | 2 |
| cpython_type_number+4ae9d4 | 793 | 199 | 791 | 2 | `flags:object` | 247 |
| hide_bootstrap_names+578480 | 270 | 270 | 118 | 152 | `_frozen_importlib:__name__` | 1 |
| cpython_type_text+4ae98a | 239 | 100 | 239 | 0 | `offsets:object` | 103 |
| refuse_shadowed+4b1725 | 201 | 14 | 0 | 201 | `int:__class__` | 125 |
| solid_base+694c24 | 190 | 13 | 190 | 0 | `flags:_io._IOBase` | 51 |
| solid_base+694dca | 190 | 13 | 161 | 29 | `solid:_io._IOBase` | 51 |
| present_methods+6c06c9 | 103 | 102 | 30 | 73 | `generic_getattro:_thread._local` | 2 |

### md (438,007,905 Ir total)

| Function | Calls | Distinct | Hits | Misses | Inclusive Ir |
| --- | ---: | ---: | ---: | ---: | ---: |
| find | 26,258 | 9,165 | 11,968 | 14,290 | 5,051,919 |
| has | 4,849 | 4,094 | 1,326 | 3,523 | 1,066,930 |
| scope_entries | 16 | 16 | 16 | 0 | 31,116 |

* find from cpython_attribute_kind 9,399, refuse_shadowed 6,390, cpython_has 4,849, refuse_in 2,954, cpython_type_number 1,681, cpython_type_text 552, refuse_unimplemented_operator 305, refuse_absent_attribute 118, run_program 10.
* has from mark_cmethods 1,807, present_native_class 1,112, solid_base 776, present_methods 474, hide_bootstrap_names 270, builtin_type 166, present_as_c_types 82, ExceptionClasses::make 69, init_types 68, init_slots 17, present_builtin_class 5, overrides_builtin 3.
* scope_entries from refuse_absent_data_descriptor (inlined) 16.

| Site at return PC | Calls | Distinct pairs | Hits | Misses | Most frequent pair | Times |
| --- | ---: | ---: | ---: | ---: | --- | ---: |
| cpython_attribute_kind+4af2e0 | 9,399 | 4,307 | 8,412 | 987 | `bytearray:__setitem__` | 4186 |
| refuse_shadowed+4b1725 | 6,390 | 23 | 0 | 6,390 | `int:__class__` | 5595 |
| refuse_in+4b18db | 2,911 | 142 | 0 | 2,911 | `object:__isabstractmethod__` | 634 |
| mark_cmethods+692ae6 | 1,807 | 1,804 | 36 | 1,771 | `cmethod:_thread._local.__new__` | 2 |
| cpython_type_number+4ae9d4 | 1,681 | 338 | 1,674 | 7 | `flags:object` | 469 |
| cpython_type_text+4ae98a | 552 | 228 | 552 | 0 | `offsets:object` | 266 |
| solid_base+694c24 | 388 | 17 | 388 | 0 | `flags:typing.Generic` | 98 |
| solid_base+694dca | 388 | 17 | 253 | 135 | `solid:typing.Generic` | 98 |
| refuse_unimplemented_operator+4b5532 | 305 | 11 | 0 | 305 | `cmp:instance==instance` | 73 |
| hide_bootstrap_names+578480 | 270 | 270 | 118 | 152 | `_frozen_importlib:__name__` | 1 |

## Files changed or added

* runtime/src/call.cpp builds the immutable index at compile time, uses it for cpython_find and retains the range search for descriptor enumeration.
* pipeline/tests/cpython_names.cpp compares the former search with the linked runtime for membership and row kind.
* pipeline/tests/cpython_names.txt exercises repeated misses and method shadowing on CPython and Bella.
* pipeline/tests/test_cpython_names.py compiles and runs the sweep and compares status and both output streams of the Python program.
* val/REPORT.md records the profiles, commands and results.

Local profiling artifacts are kept under build/worker7-names, outside the source changes. The bench and targets/drivers subdirectories there hold wbuild's before7 and after7 executables and emitted C++. The measurement scripts and raw data were run from val/names. profile7.py drives Callgrind and GDB via vgdb. stats7.py reads the edges and resolves calling PCs. inline7.py sums the inlined lookup's instruction and call-edge costs from refuse.asm. report7.py checks trace totals and before/after equality and renders the tables.

## Commands and results

Run from the root. Commands with a list of inputs were also run individually while waiting for builds. The names of scripts here are their paths during measurement.

* `PYTHONPATH="$PWD/targets/vendor" PYTHONHASHSEED=0 PYTHONUTF8=1 PYTHONDONTWRITEBYTECODE=1 BELLA_FIDELITY=exact BELLA_TYPED=on taskset -c 0,1 .venv/bin/python val/wbuild.py before7 bench/nothing.py targets/drivers/cli_easy_slugs.py targets/drivers/service_tricky_markdown.py` returned built before7.
* `taskset -c 0 .venv/bin/python val/names/profile7.py cache trace slugs` completed the vgdb pilot with the supplied binary, 10,212 entries. The tables use the local builds.
* `taskset -c 1 .venv/bin/python val/names/profile7.py before7 count empty slugs md` passed empty and slugs. Markdown had not linked yet. `taskset -c 0 .venv/bin/python val/names/profile7.py before7 count md` passed after link. Whole Ir 35,578,524 / 141,260,700 / 448,011,349.
* `taskset -c 1 .venv/bin/python val/names/profile7.py before7 trace empty slugs md` passed with 4,952 / 10,212 / 26,258 pairs.
* `taskset -c 0 .venv/bin/python val/names/profile7.py before7 scope empty slugs` and the same with `md` both passed with 10 / 15 / 16 descriptor queries.
* `.venv/bin/python val/names/stats7.py before7 INPUT` then `.venv/bin/python val/names/report7.py before7 INPUT` for empty, slugs and md passed. Counts above were in the report before the test and implementation edits.
* `.venv/bin/python -` inline checks of tools.missing_names.table, FNV-1a probe counts and test dimensions gave 545 scopes, 5,287 unique names and 3,163,859 test questions including extra inputs. The measured probe counts are above.
* `PYTHONHASHSEED=0 .venv/bin/python -P -s pipeline/tests/cpython_names.txt` exited zero and printed 104 lines.
* `.venv/bin/ruff check pipeline/tests/test_cpython_names.py` returned All checks passed.
* `.venv/bin/python -m mypy pipeline/tests/test_cpython_names.py` found no issues in 1 source file.
* `.venv/bin/python tools/cpython_names.py --check` with TMPDIR under val/names before and after the edit returned 12,403 names agree with CPython 3.15.2.
* `PYTHONPATH="$PWD/targets/vendor" PYTHONHASHSEED=0 PYTHONUTF8=1 PYTHONDONTWRITEBYTECODE=1 BELLA_FIDELITY=exact BELLA_TYPED=on taskset -c 0,1 .venv/bin/python val/wbuild.py after7 bench/nothing.py targets/drivers/cli_easy_slugs.py targets/drivers/service_tricky_markdown.py` returned built after7.
* `taskset -c 0 .venv/bin/python val/names/profile7.py after7 count empty slugs md` passed. Whole Ir 33,684,050 / 137,721,216 / 438,007,905.
* `taskset -c 1 .venv/bin/python val/names/profile7.py after7 trace empty slugs md` passed. Counts 4,952 / 10,212 / 26,258.
* `nm -CS`, `objdump -dC` and `addr2line -Cfe` on local binaries identified symbols, argument locations, wrapper stack layout and call sites. `size bench/nothing-{before,after}7` gave 39,185,663 and 39,252,019 bytes in the text column.
* `taskset -c 0 .venv/bin/python val/names/profile7.py after7 scope empty slugs md` initially read a register which was not live at every incoming edge to the inline block. It failed with GDB MemoryError and a timeout. The initial incomplete trace failed report7's count assertion. Repeated using the saved pointer on the stack, passed with 10 / 15 / 16.
* `taskset -c 0 .venv/bin/python val/names/profile7.py after7 insn empty slugs md` passed. `.venv/bin/python val/names/inline7.py empty slugs md` found 18,865 / 29,976 / 31,116 inclusive Ir in the inline paths, entry counts equal exit counts.
* `.venv/bin/python val/names/stats7.py after7 INPUT` for all three and `.venv/bin/python val/names/report7.py after7 empty slugs md` passed all count and ordered trace comparisons.
* `git diff --check` passed. `git status --short` showed the runtime edit, the three new tests and val/.
* `TMPDIR="$PWD/val/names/tmp" .venv/bin/python val/wtest.py pipeline/tests -k "test_cpython_names or stops or refused or absent or stop or lacks"` reached 100% with 128 passed, including the two new tests. The quiet output was counted with .venv/bin/python from val/names/wtest.log.
* `wc -l conformance/names-{baseline,surplus}.txt` gave 158 and 1. The check against them was queued. A nonblocking Python fcntl check of .advice-slot found shared access available and exclusive access blocked after more than 80 minutes.
* `TMPDIR="$PWD/val/names/tmp" BELLA_ORACLE=off flock ../bella/build/.advice-slot .venv/bin/python tools/missing_names.py` was terminated while waiting. A second wait using Python's fcntl.LOCK_EX was canceled. The supplied wrappers had changed to use val/slots.py during this task.
* `BELLA_ORACLE=off .venv/bin/python -u -c 'from val import slots; slots.held(); import runpy; runpy.run_path("tools/missing_names.py", run_name="__main__")'` passed with exit 0. The runtime lacks 158 names, baseline 158. It has 0 beyond CPython's, listed 0. The one line of names-surplus.txt is empty. `wc -w conformance/names-{baseline,surplus}.txt` confirmed 158 and 0 entries.
* Final `git diff --check` passed. The local profiling files and scripts from val/names are now under build/worker7-names.

## Not finished or not run

All requested worker checks finished. Full suites, corpus, make verify, six-target checks and wall-time benchmarks were not run. The generator's own verification was run. Nightly CI status was not queried because network access was excluded.

## Questions left open

None. The change needs no spec, L2 or deviation decision.

## Outside the task

The instructions initially described one exclusive build lock. During the run val/wbuild.py and val/wtest.py switched to val/slots.py with three worker slots and a shared gate. Waiting directly for the former exclusive lock delayed the separate missing_names check. The current helper completed it. No unrelated runtime defect was found.
