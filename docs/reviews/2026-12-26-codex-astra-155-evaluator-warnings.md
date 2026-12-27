# A155 review of evaluator warnings

**Yes, all three C caches can be wrong after the published repair.**
A plain first warning can disappear. A codec callback can replace both
the program’s once registry and its default action in C. The strongest
reductions are early.py, initial_float.py, pinned.py, onlystage.py,
codecprime.py and dup_error.py.

CPython 3.15.2, seed 0, fresh processes, program modules.
The launcher change, repair and kept test all landed together in fe547fde.
Its parent is 36bc61cd. There is no separate
unrepaired step in that history. I isolated it by undoing just the two
`compilers_own_warnings` placements in an archive of HEAD (8f8783d6).
The L1 and L2 sources and kept test are unchanged since fe547fde.
In this report “parent” means 36bc61cd, “step” means this reconstructed
intermediate, and “repair” means the two placements added back.
2281cf5d records RL-1567 and HEAD records RL-1570. All evaluator runs use
scratch trees so staging writes stay local to the review.

## 1. The step exposes a stale startup list on both legs

`early.py` is enough, with no imported source module or staging.

```python
import _warnings
_warnings.warn_explicit("lost", SyntaxWarning, "x", 1)
```

CPython prints `x:1: SyntaxWarning: lost` on stderr. L1 and L2 print
nothing. Both parent legs print CPython's line, both step-only legs lose it.
This is already in the launcher change of fe547fde. The placeholder call
compiled at import of eval1.py (line 303, also imported by L2) is a call
of a string. It primes C with a copy ignoring SyntaxWarning. Removing
warnings from sys.modules exposes that copy. The list visible as
`_warnings.filters` has the normal five entries. Showing a UserWarning
imports warnings, so testing that category first can conceal this loss.
`plain.py` checks the order and membership.

## 2. A generated compile leaves a different list behind on L2

`l2.py`, with `helper_is.py` containing only `value = 1 is 1`.

```python
import _warnings, sys, warnings
import helper_is
del sys.modules["warnings"]
_warnings.warn_explicit("lost", SyntaxWarning, "x", 1)
```

Here I denotes SyntaxWarning at helper_is.py line 1 (the is comparison)
and X denotes `x:1: SyntaxWarning: lost`. Source echoes omitted.

| Run | L1 | L2 |
|---|---|---|
| CPython | I X | I X |
| 36bc61cd | silent | silent |
| step only | I X | I I X |
| HEAD | I X | I |

The repair removes the duplicate on L2 but leaves its SyntaxWarning
ignore list cached. The next warning is the program's and disappears.
The earlier tree already loses X for another reason, the original
source's check_compile under ignore-all. The visible import warning on
HEAD is separate (RL-1570).

## 3. Both other caches can leak through an ordinary codec callback

The compiler’s ignore rules catch the compiler's own SyntaxWarnings before
get_default_action or get_once_registry. That argument only covers those
warnings. Decoding a staged bytes literal can run Python inside the swap.
Here is `codec.py` (the custom name avoids an existing codec cache hit).

```python
import codecs, warnings as w, _warnings as c, sys
w.defaultaction = 'ignore'
w.simplefilter("once", UserWarning)
w.onceregistry = {}
def search(name):
    if name == 'myencoding':
        print('same', sys.modules['warnings'] is w)
        c.warn_explicit('inner', UserWarning, 'a', 1)
        c.warn_explicit('default', RuntimeWarning, 'a', 2)
        return codecs.lookup('utf-8')
codecs.register(search)
exec(b'# coding: myencoding\npass')
del sys.modules["warnings"]
c.warn_explicit('later', RuntimeWarning, 'a', 3)
sys.modules.pop("warnings", None)
c.warn_explicit('after', UserWarning, 'a', 4)
print(w.onceregistry, c._onceregistry)
```

| Run | same | stderr lines at a in order | w.onceregistry | c._onceregistry |
|---|---|---|---|---|
| CPython, step L1 and L2 | True | 1, 4 | version 1, inner, after | empty |
| HEAD L1 and L2 | False | 1, 2, 3, 4 | empty | version 1, inner, after |
| parent L1 | True | 1, 4 | version 76, after | empty |
| parent L2 | True | 1, 4 | version 88, after | empty |

Each named key is (message, UserWarning) mapped to True. The repair
introduces both effects. The program and compiler initially share the
native list, so the temporary copy contains the program's once entry.
The compiler module has its own bindings for defaultaction and onceregistry.
The callback primes both C caches. Lines 3 and 4 demonstrate persistence
after the swap, even though no generated code warns. A shown warning can
reimport warnings, hence the second pop. The parent advances the version
during lowering and invalidates the first key.

## 4. A genuinely unused staged warning can hide UserWarning too

`untaken.py` explicitly distinguishes the staging subprocess. This is a
controlled way to put a text in the artefact without executing it on the
measured run. Merely defining an uncalled function does not do that.

```python
import os, sys, _warnings
eval("0")
if "BELLA_SIMULATE_BLOCK" in os.environ:
    eval("1 is 1")
sys.modules.pop("warnings", None)
_warnings.warn_explicit("lost", UserWarning, "x", 1)
```

CPython gives `x:1: UserWarning: lost`. Both HEAD legs and both parent
legs are silent. Both step-only legs give an extra SyntaxWarning at
`<string>` line 1 and then the UserWarning. The repair reintroduces the
loss. The inner frontend.check_compile ignores **all** warnings, nested
inside the SyntaxWarning guard. No real replay of the unused text
refreshes C. Both scratch legs with context filters give just CPython's line.

## 5. The visible import regression includes a compiler-only warning

There is more than RL-1570 here. `dup.py` imports `h_sub.py`, whose
only line is `def f(): return None[0]`. No one calls f.

```python
import warnings
with warnings.catch_warnings(record=True) as seen:
    warnings.simplefilter('always')
    import h_sub
    print([(w.filename.rsplit('/',1)[-1],w.lineno) for w in seen])
```

All records are SyntaxWarning at line 1. CPython prints [h_sub.py].
HEAD L1 and L2 print [h_sub.py, `<fold>`]. The parent and trial print []
on both legs. Step alone prints [h_sub.py, `<fold>`] on L1 and
[h_sub.py, `<fold>`, h_sub.py] on L2. This is a new leak in fe547fde's
split. The repair removes only the last L2 copy. The first is CPython's
real source warning. The second comes from the host compile in
frontend._constant_load, which uses the compiler's own catch_warnings
without installing its filters where C looks.

The even shorter `dup_error.py` makes the distinction consequential.

```python
import warnings
warnings.filterwarnings("error", module="<fold>")
import h_sub
print("ok")
```

CPython gives one SyntaxWarning at h_sub.py line 1 and prints ok.
Both HEAD and step-only legs stop at exit 70 (Refused, SyntaxError).
Parent and trial print ok without the source warning. A filter naming
only an evaluator implementation detail can prevent the import.

## 6. Translation-only diagnostics on L2

`onlystage.py` removes the original source warning entirely. The ignored
ImportWarning primes C with the program list to isolate the L2 effect.

```python
import _warnings, warnings, sys
warnings.warn_explicit("prime", ImportWarning, "x", 1)
eval("None is (1+1)")
del sys.modules["warnings"]
_warnings.warn_explicit("lost", SyntaxWarning, "x", 2)
```

CPython, every L1, and trial L2 give only `x:2: SyntaxWarning: lost`.
Parent and HEAD L2 are silent. Step-only L2 gives a spurious
`<string>` line 1 SyntaxWarning then the real line. Replacing the eval
with `import h_mixed` where `def f(x): return x is (1+1)` is the
whole helper gives the same split (primefold.py, x line 1 and h_mixed.py
line 1). The repair reintroduces the parent's stale-list effect.
No recorder needs to be active. A recorder alone misses the loss
because its module is available when the next warning resolves filters.

`generated.py` runs the translator, then separately compiles the returned
text under always. `generated.log` records 29 source/translation pairs.
The actual compile_module remaps lines before the final compile. The
line numbers in this diagnostic log are physical generated lines.

| Expression inside a function | Source count | Generated count |
|---|---:|---:|
| x is 1, x is not 1, x is a str or bytes literal | 1 | 1 |
| x is a float, complex or tuple literal | 1 | 0 |
| x is (1+1), x is ("a" + "b") | 0 | 1 |
| x is None, True, Ellipsis literal, -1 or x | 0 | 0 |
| (1)(2) | 1 | 7 |
| None[0], 1[0], "a"["s"] | 1 | 1 |
| [1][1.0], (1,)[1.0], (1,2)(x) | 1 | 0 |
| invalid escape or missing space before if | 1 | 0 |
| (1 is 1, 2 is 2) | 2 | 2 |

_Translator.atom writes int, str, bytes, bool and None inline. Other
constants use a table. An int folded to (2) beside is becomes a literal
to the second compiler. For a literal callee, _Translator.call also
tests its identity against six special functions, adding six comparisons
before the call. Parser diagnostics usually disappear on re-spelling.
These are measured examples, not an exhaustive grammar characterization.

## 7. A stale warning table is a second, independent source of loss

`gone.py` works without a missing module at the time of eval.

```python
import warnings, sys
del sys.modules["warnings"]
import warnings
eval("1 is 1")
```

CPython gives one SyntaxWarning at `<string>` line 1. Both HEAD, both
parent and both trial legs give zero. Step alone gives one on L1 and
two on L2 through the unintended compiles. The staged binary has an
entry for this text but no diagnostic. In 3.15.2, importing warnings
again redirects the shared _py_warnings._wm. diagnostics.restore_recorder
restores the module and its dictionary, leaving that pointer redirected.
Consequently simplefilter and the Python show hook need not act on the
module C is using. This predates the step (the recorder is in ca03a584).
A deletion followed by a shown warning can perform the same reimport
during the dry run. This explains missing earlier and later staged
diagnostics even on rows where actual execution has restored the module.

A useful control is `pinned.py`. No second import can succeed.

```python
import _warnings as c, sys, warnings
eval("0")
sys.modules["warnings"] = None
c.warn_explicit("first", UserWarning, "x", 1)
eval("1 is 1")
```

The artefact has one diagnostic for the later text. CPython and both
trial legs give UserWarning x line 1 then SyntaxWarning `<string>` line 1.
Both HEAD and parent legs give neither. Step-only L1 gives Syntax,
User, Syntax and L2 gives Syntax, User, Syntax, Syntax. This loss
survives a correct table. With deletion instead (`soon.py`), the same
two HEAD warnings disappear but even the trial gets only UserWarning.
The table now lacks the later diagnostic.

## 8. Filters, imports, and older differences

The following reductions separate mechanisms that overlap in the matrix.
In each row, “both” means the two evaluators independently. A shown
warning includes the usual source echo where available. P means the
parser's invalid escape on h_dual.py line 2. I means its identity
comparison on line 1. Its source is `value = 1 is 1` then `word = '\q'`.

* **An ignored warning becomes visible.** In `escape.py`, import sys
  and warnings, set `warnings.simplefilter('ignore')`, delete
  `sys.modules['warnings']`, then
  `warnings.warn_explicit('visible',UserWarning,'x',1)`. CPython, parent
  and trial are silent. Step and HEAD both give UserWarning x line 1.
  The startup copy misses later edits to the real list. Switching to
  error can likewise lose an exception. With a module present a warning
  that consults filters normally refreshes the pointer. The ignored
  ImportWarning in `filtered.py` is enough before a quiet eval. All
  legs then give the same UserWarning after deletion.
* **A first import with no warnings module.** `first.py` imports sys,
  imports helper_is, and prints membership. CPython gives the helper's
  SyntaxWarning and True. Parent gives True without the warning. Step,
  HEAD and trial give False without the warning. On HEAD the startup
  stale list also drops the parser's warning in the absent-module
  h_parser case. Trial restores that warning, still suppressing the
  code generator's by design. With warnings held, `record.py` gives
  [staged, P, I] on CPython and both HEAD legs, [staged, P] on both
  parent and trial legs. The split in fe547fde exposed I. The original
  parser-only limit is older.
* **Errors at import.** `warn_import.py` sets simplefilter('error') and
  tries to import helper_is, printing caught on SyntaxError or imported
  on success. CPython prints caught. Parent and trial print imported.
  Step and HEAD stop at 70 on both. ModuleSystem.lowered converts the
  SyntaxError to Refused, outside the user's handler. With h_dual
  (`caught.py`) CPython prints SyntaxError and every evaluator stops at
  70 because P comes first. That mechanism predates the step.
* **A filter set after the import.** `warnlater.py` sets ignore, imports
  h_dual, sets error, then catches SyntaxError from eval("1 is 1").
  CPython prints caught. Both legs in all four trees exit 70. In the
  dry run, scan.py line 139 parses the helper again under the final
  filter and gets SyntaxError on line 2. This is older.
* **Unused text under error.** `unused_error.py` tries eval("0"), the
  dry-run-only eval("1 is 1"), then eval("2") inside one try, after
  simplefilter('error'). CPython prints done. All eight evaluator legs
  exit 70. The dry run caught SyntaxError and skipped "2", so the
  measured run reaches an unstaged text. This is an E-01 limitation
  of the test construction and predates the step.
* **Quiet staging imports warnings.** `clean.py` imports sys, evaluates
  "0" and prints membership. CPython prints False. Both parent, step,
  HEAD and trial legs print True. Before the step the launcher already
  kept warnings. Now the first staged call loads conformance/harness.py
  in phase1_blocked, importing concurrent.futures and logging, which
  imports warnings (`trace.log`). That makes the previously absent
  module present even before the first replay. It explains why a plain
  first eval with a diagnostic can seem safe. It can also change the
  effective default. `onlydefault.py` sets defaultaction to ignore,
  primes it with a UserWarning, deletes warnings and evaluates "1 is 1".
  CPython is silent, both parent, HEAD and trial legs give one
  SyntaxWarning, step L1 gives two and step L2 three. The new module
  has defaultaction default. A direct warning before staging in
  `action.py` stays ignored on all legs.
* **Location and deduplication.** `where.py` records warnings.warn("u")
  on lines 3 and 4 with the default filter. CPython and HEAD L2 print
  where.py 3 then where.py 4, registry version 1 with both three-part
  keys. L1 prints eval1.py 214 once, version 1 with just that key.
  The same location split occurs in the parent (versions 37 and 46
  respectively for L1 and L2), step and trial. __bella_call__ supplies
  L1's call frame for both warn functions. Explicit locations avoid
  that older bug. Using simplefilter("ignore"), one warn, then printing
  the registry (`version.py`) gives only version 1 on CPython, HEAD,
  step and trial, versus 34 and 43 on the parent. The step genuinely
  fixes version inflation. A correct version does not prove a correct
  cached pointer.

## 9. What the kept test protects

Ran just the two parametrizations in scratch via pytest with cache
writing disabled. For the parent I copied the test into its scratch
tests directory. Also compared the underlying program separately
(`extra.log`). Counts below are seen after each eval, then total after
the import. The helper is identical to h_dual except for its name.

| Run | L1 | L2 | pytest |
|---|---|---|---|
| CPython | 1, 2, 4 | 1, 2, 4 | reference |
| parent | 1, 2, 3 | 1, 2, 3 | both fail |
| step only | 2, 3, 5 | 3, 4, 7 | both fail |
| HEAD | 1, 2, 4 | 1, 2, 4 | both pass |
| context trial | 1, 2, 3 | 1, 2, 3 | both fail |

The stdout comparison checks seven lines including category, message
prefix, basename, line, order and helper value, plus stderr and exit
status. It detects the specific extra compiles. It also **requires**
I from the helper. It exercises no deletion, absent module, later
warning, registry, competing filter, or translation-only diagnostic.
The two eval calls have the same staging key. A recorder with always
can hide the fallback pointer. I would split the staged assertion from
an explicit import-policy assertion, and add early.py, pinned.py,
onlystage.py, codec.py and dup.py.

C-8-33 gives 100 stdout lines on CPython. Parent, HEAD and trial agree
on the entire output on both legs. Step alone gives 113 lines on L1
and 118 on L2, first records-so-far counts 14 and 15 instead of 1.

## 10. Controls that distinguish a wrong cache from a wrong replay

**An immediate loss of ordinary UserWarning on both legs.** The whole
program `initial_float.py` is below. No staging, mutation, or explicit
import of warnings is needed.

```python
import _warnings
x = None is 1.0
_warnings.warn_explicit('later',UserWarning,'x',1)
```

CPython gives SyntaxWarning at line 2 then UserWarning x line 1.
Both parent and trial legs give just UserWarning. Both HEAD and
step-only legs give nothing. The step removes the module that would
refresh the earlier check_compile ignore-all copy. A float is held
in L2's constant table, so its translation produces no new warning.
Replace the expression with `1 is 1` (`initial.py`) and HEAD L2 now
gives UserWarning. The generated warning has replaced ignore-all with
ignore-SyntaxWarning. HEAD L1 and both step-only legs are still silent.
The missing source code-generator warning itself predates the step.
The main parser warning in `initial_parser.py` reaches all legs.

**A lost exception.** In `exception.py`, use the pinned.py sequence,
adding simplefilter("error", UserWarning) before eval("0") and catching
UserWarning around the explicit warning to print raised. CPython and
trial print raised and give the second text's SyntaxWarning. HEAD
and parent L1 and L2 are silent. Step L1 prints raised with two
SyntaxWarnings, L2 with three. With ordinary deletion (`dry.py`),
HEAD still loses the exception and the recorder issue also applies.

**Error followed by once.** `change.py` evaluates "1 is 1" under error,
catches SyntaxError and prints caught, changes to once, then evaluates
"2 is 2". CPython, parent, HEAD and trial print caught and give one
SyntaxWarning on the second call. Step-only L1 and L2 print caught
and stop at 70 (Refused, SyntaxError). Premature lowering took place
under the first filter. This accounts for the two further step-only
refusals in the matrix.

**Primed private caches.** In `codecprime.py`, before registering the
codec, issue inner as UserWarning and warm as RuntimeWarning, both
at a line 0. CPython and both step-only legs give lines 0 and 4,
both HEAD legs give 0, 1, 2, 3, 4. The parent gives 0, 1 and 4 on
both legs. On HEAD the private dictionary keeps only inner and the
native dictionary gains both keys. The version stays 1. This demonstrates
replacement of a previously correct cache, including loss of once
deduplication. The revised experiment matches CPython on both.

**Dry-run proof.** In a separate copy of the revised experiment, adding
`warnings._set_module(warnings)` just after updating the recorder's
dictionary restored the missing diagnostics in gone.py, soon.py,
dry.py and drop.py on both legs (`diag.log`). This control is separate
from the filter experiment.

**Supplied probes.** In `probes.log`, p1 agrees. p2 through p4 and p6
put UserWarning before the later SyntaxWarning. That first display
can import warnings and conceal the stale fallback. p3 and p6 lose the
helper diagnostics and show False where CPython shows True. p4 and
p5 see True after quiet staging where CPython sees False. In p7 the
reference prints 2 and raises KeyError deleting an absent entry. Both
HEAD legs print 2 and give both later warnings. The uncalled functions
in p4, p5 and p7 do not stage their eval merely by being defined.

## 11. Scratch experiment and publication decision

`trial.patch` uses the pinned accelerator's context variable
`_warnings._warnings_context`. The quiet context sets a private
_filters list with a matching ignore entry, and resets its token in
finally. I used this in the placeholder compile, check_compile,
_constant_load, staged lowering and compile_module. The original source
parse of an imported module stays outside. No compiler module placement
or filter-version increment is needed at these sites.

The critical distinction in Python/_warnings.c is get_filter, lines
551–589. With an active context, C searches its list first and skips
get_warnings_filters. A matched ignore never calls get_default_action
or get_once_registry. Otherwise get_warnings_filters at 343–362
replaces the cached list when it finds the attribute and reuses the
last list when absent. The other two getters at 402–454 cache separate
objects. Once uses the latter registry only without an explicit
registry (around 881). A successful show may import warnings (749).
None of these cache writes requires a filter version change. Inserting
an entry in _warnings.filters alone would miss a private list cached
from catch_warnings or a reassigned warnings.filters after deletion.
The context approach also avoids mutating a visible shared list.

The trial restores parser-only imports, fixes the startup, staged and
generated fallback losses above, and removes the extra fold warning.
It preserves C-8-33 and the version improvement. It intentionally drops
the real source I warning at import, which also changes once keys and
error handling. It leaves the older recorder, staging import, source
location and refusal limitations. In codec.py it shows only line 4
and writes after in the native registry. Context lookup skips the
program's once filter for the callback. `revised.patch` moves decoding
before entering quiet. That fixes codec.py and codecprime.py and keeps
the focused filter results (`revised.log`).

**I would not publish either patch as written.** They establish that
the older import policy and cache preservation can coexist. The context
object is private, and arbitrary code called during host compilation
can still observe different filtering. The kept test also asserts the
opposite import policy. I would split that test, add the loss and
callback cases, and address callback isolation before shipping.

Two checks on callbacks explain this reservation. In `once.py`, use a
private once registry and simplefilter("once", UserWarning). Register an
audit hook that emits inner on the compile of b'86', eval("86"), delete
warnings and issue after. CPython and step L2 put both keys in the
private dictionary. HEAD L2 puts both in the native dictionary.
Revised L2 puts only after in the native dictionary and leaves the
private dictionary empty. The callback bypassed the program's once
rule. Parent L2 has only after in the private dictionary at version 88.
All show both warnings. This probe does not depend on a codec.

In `audit2.py`, the hook instead checks for a bytes source beginning
`def _l2_factory` while importing h_mixed. CPython gives only after.
HEAD L2 prints same False, gives inner then after, and puts both keys
in the native dictionary. Step L2 prints same True, gives inner, an
extra SyntaxWarning and after, using the private registry. Parent L2
prints same True, gives inner and after and keeps just after privately
at version 52. Revised L2 prints same True and gives inner and after,
keeping just after in the native dictionary. The generated source is
observable via the host audit event even when its own warning is silent.
L1 exits 1 with only a traceback heading on this audit hook in the parent,
step, HEAD and revised runs (`audit1.log`). I could not get a reliable
exception class from that output. The codec case demonstrates both
effects on L1 without using audit hooks.

## 12. Matrix and reproducibility

`matrix.py` generates 154 distinct programs in `rows/`. Each has its
own process on CPython and on each evaluator in each tree. I used the
workspace's pinned interpreter, seed 0, bytecode writes disabled for
the measured runs, and the script directory on PYTHONPATH for all legs
so -P could still import the identical fresh helpers. The reference
options were -P -s. Evaluators used the ordinary program launcher
without extra options. The original pytest check uses its own -s
invocation. No network, worktree operation, compiled Bella build or
tracked change was needed.

The generator uses a core cross product plus focused filter and cache
cases. It does not claim a full Cartesian product. The core covers 14
events in five module states (absent, held with recorder, import later,
delete before, delete after). Events include a control, quiet eval,
code-generator and parser diagnostics, compile, runtime warning, both
phases, unused parser or code-generator text, four helper variants
and a main-source warning. Additional rows use functions, folded
comparisons, subscripting and calls, prime distinct registries and
defaults, rotate error, once, always and ignore before and after the
event and vary which warning comes first. A dry-run-only branch
provides multiple staged texts with an unused warned one. In particular
`unused_post_always_default_SU` has just that one warning-producing text.

Each row name gives event, state, before action, after action, and
ordered probes. S is native warn_explicit with a registry, U native
warn_explicit without one, C native warn, W warnings.warn, E
warnings.warn_explicit, T the second warned eval. These probes are
sequential. The first can change the next one's state. The recorder
is sampled after each operation. Each snapshot prints membership,
presence of a module object, globals' __warningregistry__, the explicit
registry, native once dictionary, default and filters, then the
available module's list identity relative to native, filters, once
dictionary and default, and the ordered records. Missing bindings
are read without importing. Version keys are included as stored.

* [matrix.tsv](matrix.tsv) gives each comparison. = means equal full
  status, stdout and stderr. 70 marks refusal. Other entries are the
  first differing stdout checkpoint or stderr if stdout matched.
* [observations.tsv](observations.tsv) gives all legs' membership
  sequences, versions seen, caught classes, ordered warning locations
  and final recorded warnings. [out/](out/) holds one file per row
  and leg, containing a digest of the full status and streams before
  display shortening, exit status, stdout snapshots and warning headers.
  Streams were compared separately. There is no cross-stream timing
  claim. Paths and messages in displayed diagnostics are shortened.
* `compare.py`, `matrix.py` and `index.py` run and summarize the
  comparisons. From the repository root, use the pinned interpreter
  with bytecode writes disabled on `val/a155/matrix.py` with the desired
  leg names, then `val/a155/index.py`. Existing per-leg files are reused.
  `show.py` takes a row prefix and an optional extra argument for full
  snapshots. The named small programs and logs sit next to this report.

Across the original comparison and the two experiments there are
1,694 process results (154 references plus 1,540 evaluator runs).
Each entry below is a count out of 154 for that leg.

| Tree | L1 exact | L2 exact | L1 exit 70 | L2 exit 70 |
|---|---:|---:|---:|---:|
| parent | 0 | 0 | 7 | 7 |
| step only | 30 | 28 | 11 | 11 |
| HEAD | 29 | 66 | 9 | 9 |
| trial | 30 | 68 | 7 | 7 |
| revised | 30 | 68 | 7 | 7 |

These are deliberately sensitive probes. The parent's initial module
presence alone differs in 142 rows per leg before any later comparison.
The remaining parent differences include registry versions, L1 call
locations and refusals. HEAD stdout alone matches 43 and 81 times.
The two experiments agree on all displayed snapshots, status and
warning summaries. A path in an evaluator's own stderr can still
distinguish their raw streams.

The mismatch classes overlap. For example, in
`stage_post_default_default_SUT` CPython gives the first staged warning,
S, U and T. HEAD L1 gives none and L2 gives just U. Both context legs give
S and U. Reimport in the dry run has removed both staged records.
L1 retains ignore-all, while L2 has overwritten it with ignore-Syntax.
The explicit registry has version 0 on both HEAD legs even when S
does not add its key. In `none_prime_deferror_default_UUSTCWE` the
reference catches UserWarning twice after deletion, then SyntaxWarning,
SyntaxError, SyntaxWarning and two UserWarnings. L1 catches none after
deletion. L2 catches just the last two because compiling T replaces
ignore-all with ignore-Syntax. Both trial legs match the reference.
The seven shared refusals are the two parser-error imports, one dry-run
rescan and four skipped-text cases. Two further source code-generator
errors stop HEAD and step. Two more premature lowerings stop only step.

## Findings in order of importance

1. **Both evaluators silently lose program warnings and can skip
   exceptions.** The split exposes the startup and main-source copies.
   The repair also leaves copies after staged lowering and generated
   compilation. A stale list can show a warning the program ignored.
   See sections 1, 2, 4, 6 and 10.
2. **The repair can overwrite both other C caches.** The codec callback
   sees the wrong module and changes future behavior even with both
   caches primed. See section 3 and codecprime.py.
3. **Imported code can leak a compiler-only fold warning or stop at
   exit 70.** This goes beyond giving CPython's real code-generator
   warning. The split introduced it. See section 5.
4. **Reimport in the dry run independently loses diagnostics.** A cache
   repair alone cannot recover them. The other pre-existing differences
   are separated in sections 7 and 8.
5. **Keep the focused regression coverage but separate import policy.**
   The test catches the original regression and misses the new losses.
   The context experiment restores the older import behavior with
   significant limitations under re-entry.

### Limits

I tested the default program launchers on the pinned interpreter. I did
not run a compiled build, closure mode, the full conformance corpus, other
interpreter flags, thread interleavings, or every possible generated
expression. I did not establish the underlying L1 audit-hook failure.
I compared the requested historical boundary and isolated the unpublished
intermediate. Older findings are attributed to the parent or earlier
without a full historical bisect. The scratch changes are experiments,
not a production patch.
