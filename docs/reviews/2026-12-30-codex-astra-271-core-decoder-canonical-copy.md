| Point | Closing check of 5796b235 against d9d75bb6 | Verdict |
| --- | --- | --- |
| 1 | A269 keys rejected, E17 and all other successes replay | **accept** |
| 2 | Both entry points raise on shared nesting and a changing ID | **hold** |
| 3 | Fixture aliases reach a submitted comparison and hash after capture | **hold** |
| 4 | No verdict changes in 12,883 trials, unchanged API, no lost permitted forms found | **accept** |

# A271 closing review

## 1. A269 inputs

[adversarial.py](adversarial.py) differs from A269 only in importing [HEAD~1](parent.py) for its comparison arm. [Output](adversarial.log) reproduces the three unequal parent Results. The wait lost its armed obligation, the debit replayed INVALID and E17 replayed INVALID with the worker alive.

On HEAD both E9 keys give INVALID at `events[0]` item 26 with zero equality calls. E17 iterates once and returns VALID with `(("end", 11), False)`. The recheck matches the entire Result. The other 3,592 trials yield 2,146 VALID, 1,100 PREFIX and 346 INVALID. Every success equals its replay, including obligations and representation. Unmodified A269 [key_hash.py](../a269/key_hash.py) gives [22 INVALID](key_hash.log).

## 2. Additional inputs

**Both public functions leak RecursionError.** [esc.py](esc.py) uses the reader and C-7-146 with ordinary exact builtins and unchanged fixtures. Wrap 1 in 320 singleton tuples to get `shared`. In the first step set `arguments = (shared,)` and `result = nest(320, shared)`. This is a finite acyclic input. At the default recursion limit of 1,000, [both calls raise](esc.log). An isolated 10,000-deep result instead returns INVALID at `events[0].result…`, E1.

In refmodel/histories.py, capture visits the inner chain first via arguments. When it sees it again under result, lines 696–700 return the saved tuple. The second descent therefore fits inside the protected walk at 677–683. The full 640 levels are traversed at 762–763 in `_Decoder.field`, outside that protection. Lines 1202–1203 handle only `_Contradiction`. This example needs neither hostile methods nor a mutation. Both functions also leak TypeError on the changing epoch in §3.

[Additional matrix](matrix.py) · [108 outcomes](matrix.log). On reader, wait, debit and publish I checked the following separately from the exceptions.

* 84 INVALID with a field, container or event. Generators as sequences or Values, a key raising on its second hash (only insertion ran), an Event subclass and a reclassified Event, a restored ID with a hostile integer, int hooks for index/equality/truth/hash, bool and int exchanged, 1.0, NaN, str conversion and bytes in a string slot all failed. Cycles through a record and through two sequences failed. A shared sequence used under incompatible schemas failed at its second use. A raising iterator, a TypeError from equality inside items(), a resizing dict view and a bad later field failed inside the API.
* 10 VALID and 10 PREFIX. A shared empty list across different slots iterated once. A list changing class on iteration and a tuple usable only while its supplier was yielding both worked. An actual dict_items view changed an already captured value or repaired a later one while arguments were walked. Each accepted Result matched the original history and replayed in full, with no further hooks.
* Four omissions gave HELD at `events[0].operation`, E1. For C-7-146 the generic decoder holds a complete script as unclassified, so I separately compared its typed history and generic Result with the original wire, and compared the full VALID Result with check_publish on the replay.

## 3. After the walk

**A submitted ID can be reached again through the independent fixture argument.** This requires an alias. The ordinary encoder provides it. Lines 514–516 return IDs unchanged. In a private copy of either test history, `encode_history(a)["events"][0]["epoch"] is a.fixture.epoch`. The second argument is an exact valid Fixture at entry. The supplier changes only an ID obtained from the wire.

1. Delete the wire's `fixture.epoch` so this partial record has a hole at the authority comparison. Yield all items normally. On exhausting items(), assign the step epoch's `__class__` to a layout-compatible Epoch subclass whose equality raises TypeError. The walk already detached the epoch at 703–707. But after line 1179, lines 1183–1184 pass the original fixture on. Line **899** compares against its now changed epoch. The subclass's equality runs and TypeError escapes both entry points.
2. On the reader, omit `fixture.initial.bindings[0].source` and reclassify the source obtained from the read in the same way. The fixture shares this ID too. Lines **837–838** pass it to declare. Lines **832 and 835** hash it for lookup and insertion. Its second hash raises TypeError from decode_history.
3. [Controls](esc.log) supply a separately copied authority before the call. Exactly the same feeds then give HELD at the respective missing paths with zero hooks. No model class or shared test constant was changed.

The raw-only path reads the copy at 1181. The capture memo keeps input identities, but only copies are returned. Lines 709–716 traverse sequence and mapping suppliers during capture. Keys pass exact str checks before lookup. For disjoint, stable authority I found no post-walk dispatch to an overridable raw hook. Exact immutable primitives and str keys are reused by identity (689–690, 728), so built-in hashing/comparison still occurs, for example at 785, 788 and 541. The distinction matters because these builtins cannot change answers, while the shared IDs above can.

## 4. Regression checks

[Direct sweep](sweep.py) · [results](sweep.log) · [changes](changes.tsv). I used git show to supply d9d75bb6 as the old implementation in place of A269's 0de90ad3. Only the imports changed. The [ten seeds](seeds.tsv) match A269 byte for byte. All 12,883 verdict pairs agree. The changes file contains just the header.

| HEAD~1 and HEAD | Count |
| --- | ---: |
| INVALID | 7,874 |
| HELD | 4,758 |
| VALID | 220 |
| PREFIX | 31 |

All 251 successful trials replay on both revisions. The changing inputs in §1 are separate from these trials. Only the two E9 first verdicts move from PREFIX to INVALID. E17 stays VALID and its returned value and replay are repaired.

Unmodified [A267 API](../a267/api.py) passed and [its output](api.log) matches A269 byte for byte. The [direct parent check](surface.py) also compares default factories. [All 52 dataclasses](surface.log), including _Id, retain field names, order, types, defaults and constructor parameter order. Verdict is INVALID, VALID, HELD, PREFIX. Result is verdict, reason, event, obligations, history. The seven re-exports match.

**Permitted inputs lost in this comparison — none found.** [forms.py](forms.py) wraps every record and sequence across the ten seeds in each combination of dict, mapping proxy, a Mapping implementation, UserDict or ChainMap with tuple, list or a subclass of either. [All 200](forms.log) kept the same Result representation and passed replay on both versions, with 80 VALID and 120 PREFIX. The [retained tests](kept.log) passed 10/10 including 52 VALID, 78 PREFIX and 3,572 INVALID in their sweep.

[Parent controls](previous.log) distinguish the exception cases from lost successes. The shared-depth failure predates HEAD. HEAD fixes the isolated 10,000-level case. The §3 feeds previously gave HELD because the parent read keys and used get, so their items() mutation never ran. HEAD's new traversal exposes the alias. This is a new exception on partial evidence, counted under §§2–3. No previously accepted permitted input is involved.

## Reproduction

Run from the root with CPython 3.15.2. The saved parent is the unmodified output of `git show HEAD~1:refmodel/histories.py`. All work products are in val/a271. No tracked changes, Git state changes, network, builds, debugger, tracing or core files.

```sh
ulimit -c 0
export PYTHONDONTWRITEBYTECODE=1 GIT_OPTIONAL_LOCKS=0
export HYPOTHESIS_STORAGE_DIRECTORY=$PWD/val/a271/hypothesis
.venv/bin/python -m val.a271.adversarial
.venv/bin/python -m val.a269.key_hash
.venv/bin/python -m val.a271.matrix
.venv/bin/python -m val.a271.esc
.venv/bin/python -m val.a271.previous
.venv/bin/python -m val.a271.sweep
.venv/bin/python -m val.a267.api
.venv/bin/python -m val.a271.surface
.venv/bin/python -m val.a271.forms
TMPDIR=$PWD/val/tmp .venv/bin/python -m pytest -q -p no:cacheprovider --noconftest -o addopts= -s refmodel/tests/test_history_canonical.py
```

## Final decisions

1. **accept** — Both A269 cases now give the required verdicts and every success replays.
2. **hold** — Check depth at each use of a shared subtree, including its previously captured height. Reject excessive expanded depth with the field path and event before recursive decoding, comparison or construction can exhaust the stack. Translate any remaining recursion overflow at the field boundary into a located INVALID. Apply point 3 for the escaping TypeErrors. Keep both depth cases and both public entry points in the regression.
3. **hold** — Before calling any raw supplier, bind a private, validated copy of the authority with fresh exact IDs throughout. Use that copy for schema selection, controls, fixture comparison, boundary, sources and both predicates. Detaching only in encode_history leaves hand-built aliases possible. Require the partial feeds to give the same located HELD as their detached controls, with zero late equality or hash calls.
4. **accept** — The requested sweep, API and permitted-input checks pass.
