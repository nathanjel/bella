# Bella review A65 (the methods step of Question 94, B1 and C: the counts' common paths inline in typed bodies, a plain instance's death in one function): codex, gpt-6.3-astra, high effort

*Copied into the repository by the session on 2026-12-19; the reviewer's text follows unchanged but for the host's paths. It validated the plan before the step was committed, in a worktree at `552bc35` with a draft of the change as an uncommitted diff and the plan appended below. Its first run, on the plan's five questions, ended on the provider's filter after the first; the second was asked for Python programs compared with CPython, and ran to its end (18 programs). Both findings about the step were fixed before its commit; the third is older. Reviews are input, not authority: the verdicts are RL-1239 to RL-1241 in the review log.*

---

# Bella B1 + C + P validation

Compared the draft in this worktree with CPython 3.15.2. Programs and output files are under `val/`. For a stem X use `.venv/bin/python -P val/X.py` and `./v65-bella val/X.py`. The latter's build announcement is separate from program stderr.

## 1. Class version

The general invariant as written is too strong. In `runtime/include/bella/object.hpp:1582–1608`, `set_release` revisits an existing family, writing `k->dealloc_base` at 1600 and 1603 with neither a bump nor a reset of `plain_death`. This is a runtime initialization route, not evidence by itself of a Python regression. Clear the answer in that loop or establish that a positive answer cannot predate the change. The nearby `hide_slots` and `lay_out_fields` explicitly clear it.

**Reproduced in the header.** `g++ -std=c++26 -O0 -Iruntime/include val/cache.cpp -o val/check-cache && val/check-cache` creates A and its subclass C, lets a C die, installs A's release order, then tries another C with checking. Output comparing both answers:

```
version matches 1 cached 1 fresh 1
version matches 1 cached 1 fresh 0
'C' is kept as a class whose objects die plainly, and is not one
```

This cache error is new. The old general path reads the base afresh. There is no CPython API for this internal operation. The callers I found are class construction (`object.hpp:1824`), I/O setup (`runtime/src/io.cpp:4095,4120,4195`) and presentation of prelude types (`runtime/src/call.cpp:2519`). I found no program-level way to call it on an arbitrary warmed class. In the example the new base releases only weak references and the dict, so a plain candidate would still release the same Python values.

For ordinary mutations, `object.hpp:1429–1453,1455–1479,1735–1741` is persuasive. Attr changes propagate through subclasses, descendants inherit the unversioned flag, and a metaclass MRO disables both caches. The test at 3392 explicitly excludes NO_VERSION even when the fields compare equal. Reassignment of the existing bases bumps at `runtime/src/types.cpp:2137` (see `set_type_bases`). A change of instance class selects the new class at 3390. A separate detail for the proof is `class_clear` (3323–3330), which bumps before dropping the dictionary and then marks the class cleared. A cleared class's lookup cannot yield a newly installed finalizer.


---

# The second run

# User programs for B1, C and direct parameters

I used Python 3.15.2 through `.venv/bin/python -P val/b_NAME.py` and `./v65-bella val/b_NAME.py`. The driver `val/b_run` records stdout, stderr and status in `.pyout/.pyerr/.pystatus` and `.out/.err/.status` beside each source. It removes the wrapper's typed-body count from Bella stderr and retains the original log. All mentions of agreement cover both streams and status unless qualified.

## Finalisation

* `val/b_width.py` produced 42 reference rows. The CPython order changes with storage. For example, 29 fields written backwards start releasing in name order (0 1 10 11 …), but with two extra names they start 28 27 26 … . I included 4 and 29 through 34 fields, deletions, replacements, reinsertions, extra names and an exposed dictionary.
* The wrapper's checker also disallows explicit `Any`. I replaced these annotations in the probes and rechecked with `--strict --disallow-any-explicit --warn-unreachable --python-version 3.15`. The initial checker refusals on `b_width.py` and `b_switch.py` are excluded from runtime comparisons.
* `val/b_revive.py` agreed on all 185 lines, empty stderr and exit 0. A value installs a finaliser, a nested box resurrects itself, adds a field and raises, and a later value removes the finaliser. The hooks reported the same exception payloads and traceback lines. Weakrefs dropped first, multiple callbacks, a kept value, explicit collections, and 35 successive new names in reentrant releases all agreed.
* `val/b_layout.py` agreed on 48 rows, empty stderr and exit 0. Both base orders for the slotted mixin, shadowed slots, `dict` and its slotted subclass, `int`, `Exception` and its slotted subclass released the same slots, dict entries, exception args and instance values. Adding/removing a finaliser, retaining the dict and attempting weakrefs (including the TypeError for the int subclass) agreed.

### Acyclic list order differs

`val/b_depth.py` gives each link a marker before and after the child. It checks the complete sequence against descent then ascent, printing the first wrong index, five events there and the last five. Modes 0 through 3 are plain, weak callbacks every 500 links, a list around each child, and exposed dictionaries. All event counts and surviving weakref counts agree, stderr is empty and both exit 0. The first 11 rows agree. The differing stdout follows, minus for CPython and plus for Bella.

```diff
@@ -9,21 +9,20 @@
 30000 0 60000 True 0
 30000 1 60060 True 0
 30000 2 60000 True 0
-30000 3 60000 False 0
-28847 [1154, 1155, 1156, 1157, 1158] [29996, 29997, 29998, 29999, 30000]
+30000 3 60000 True 0
 80000 0 160000 False 0
-74179 [5822, 5823, 5824, 5825, 5826] [79996, 79997, 79998, 79999, 80000]
+67182 [12819, 12820, 12821, 12822, 12823] [79996, 79997, 79998, 79999, 80000]
 80000 1 160160 False 0
-74328 [5822, 5823, 5824, 5825, 5826] [79996, 79997, 79998, 79999, 80000]
+67256 [12880, 12881, 12882, 12883, 12884] [79996, 79997, 79998, 79999, 80000]
 80000 2 160000 False 0
-43271 [36730, 36731, 36732, 36733, 36734] [79996, 79997, 79998, 79999, 80000]
+56288 [23713, 23714, 23715, 23716, 23717] [79996, 79997, 79998, 79999, 80000]
 80000 3 160000 False 0
-28847 [51154, 51155, 51156, 51157, 51158] [79996, 79997, 79998, 79999, 80000]
+56288 [23713, 23714, 23715, 23716, 23717] [79996, 79997, 79998, 79999, 80000]
 160000 0 320000 False 0
-74179 [85822, 85823, 85824, 85825, 85826] [159996, 159997, 159998, 159999, 160000]
+67182 [92819, 92820, 92821, 92822, 92823] [159996, 159997, 159998, 159999, 160000]
 160000 1 320320 False 0
-74328 [85822, 85823, 85824, 85825, 85826] [159996, 159997, 159998, 159999, 160000]
+67256 [92880, 92881, 92882, 92883, 92884] [159996, 159997, 159998, 159999, 160000]
 160000 2 320000 False 0
-43271 [116730, 116731, 116732, 116733, 116734] [159996, 159997, 159998, 159999, 160000]
+56288 [103713, 103714, 103715, 103716, 103717] [159996, 159997, 159998, 159999, 160000]
 160000 3 320000 False 0
-28847 [131154, 131155, 131156, 131157, 131158] [159996, 159997, 159998, 159999, 160000]
+56288 [103713, 103714, 103715, 103716, 103717] [159996, 159997, 159998, 159999, 160000]
```

The exact first index moves a little across CPython processes (74,173 and 74,179 observed for plain links), but the discrepancy is thousands of links. This is acyclic reference release after an explicit `del` with automatic GC disabled. No RecursionError occurs. D-04 and D-17 do not describe this difference. The pattern fits `detail::dealloc_or_later` deferring work based on actual native stack space. Both implementations can defer releases at different links. The exposed-dict row also differs, so this alone does not date the problem to the new plain path.

* `val/b_bases.py` attempted to reverse the two bases during a value's death. CPython completed 125 lines and exited 0. Bella stopped at `bella: not implemented: assigning a class's __bases__ other bases than it has (a new MRO for every lookup)` with empty stdout and status 70. Excluded as requested. The follow-up `b_diamond.py` assigns the existing bases in their existing order.

## Parameters and temporaries

### New compile failure for legal Python names

`val/b_names.py` has a constructor parameter named `tvp1`, a method parameter named `tvp0`, and a local named `tvp1`. CPython stdout is `9` followed by a newline, stderr empty, status 0. Bella stdout is empty, the build exits 1 and the program never starts. The failure is in P. The new `rt::Param tvpN` declarations share a C++ scope with Python parameters and locals. The emitter reserves `tvaN` and `tvbN` but misses `tvpN` in `_COMPILER_NAME`. See `val/b_names.cpp` lines 185 and 264–268.

```cpp
    rt::Param tvp1{tva1}; Ref& tvp1 = tvp1.ref();
```

Reserve `tvp\d+` in `pipeline/backend/cpp.py` or name these holders with an already reserved prefix. Test both a parameter and an ordinary local. A direct module function uses the same emitter. The wrapper only returns the last 4,000 characters of the compiler diagnostics.

<details>
<summary>Full Bella wrapper stderr for b_names.py</summary>

```text
Traceback (most recent call last):
  File "bella-v65/v65_build.py", line 13, in <module>
    exe = build(prog, prog.name, keep=kept)
  File "bella-v65/pipeline/build.py", line 1034, in build
    return _build(program, filename, cxx, std, keep, notes, fidelity, syntax_warnings,
                  main_file if main_file is not None else os.path.abspath(program))
  File "bella-v65/pipeline/build.py", line 1139, in _build
    objs = list(pool.map(lambda u: _object(u[0], u[1], cxx, std, _unit_flags(u[2], fidelity)), units))
  File "cpython-3.15.2-linux-x86_64-gnu/lib/python3.15/concurrent/futures/_base.py", line 672, in result_iterator
    yield _result_or_cancel(fs.pop())
          ~~~~~~~~~~~~~~~~~^^^^^^^^^^
  File "cpython-3.15.2-linux-x86_64-gnu/lib/python3.15/concurrent/futures/_base.py", line 312, in _result_or_cancel
    return fut.result(timeout)
           ~~~~~~~~~~^^^^^^^^^
  File "cpython-3.15.2-linux-x86_64-gnu/lib/python3.15/concurrent/futures/_base.py", line 454, in result
    return self.__get_result()
           ~~~~~~~~~~~~~~~~~^^
  File "cpython-3.15.2-linux-x86_64-gnu/lib/python3.15/concurrent/futures/_base.py", line 396, in __get_result
    raise self._exception
  File "cpython-3.15.2-linux-x86_64-gnu/lib/python3.15/concurrent/futures/thread.py", line 86, in run
    result = ctx.run(self.task)
  File "cpython-3.15.2-linux-x86_64-gnu/lib/python3.15/concurrent/futures/thread.py", line 73, in run
    return fn(*args, **kwargs)
  File "bella-v65/pipeline/build.py", line 1139, in <lambda>
    objs = list(pool.map(lambda u: _object(u[0], u[1], cxx, std, _unit_flags(u[2], fidelity)), units))
                                   ~~~~~~~^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
  File "bella-v65/pipeline/build.py", line 1014, in _object
    _compile(src, tmp, flags, cxx, std)
    ~~~~~~~~^^^^^^^^^^^^^^^^^^^^^^^^^^^
  File "bella-v65/pipeline/build.py", line 450, in _compile
    raise RuntimeError(f"{cxx} failed on {src}:\n{proc.stderr[-4000:]}")
RuntimeError: g++ failed on bella-v65/build/compiled/units/b_names-f1d0d9ca93436a9b.12/b_names.cpp:
            ^
  • there is 1 candidate
    • candidate 1: ‘bella::Param& bella::Param::operator=(const bella::Param&)’ (deleted)
      bella-v65/runtime/include/bella/runtime.hpp:1400:12:
       1400 |     Param& operator=(const Param&) = delete;
            |            ^~~~~~~~
      • no known conversion for argument 1 from ‘std::remove_reference<bella::Ref&>::type’ {aka ‘bella::Ref’} to ‘const bella::Param&’
        bella-v65/runtime/include/bella/runtime.hpp:1400:22:
         1400 |     Param& operator=(const Param&) = delete;
              |                      ^~~~~~~~~~~~
bella-v65/build/compiled/units/b_names-f1d0d9ca93436a9b.12/b_names.cpp:300:24: error: invalid initialization of reference of type ‘const bella::Ref&’ from expression of type ‘bella::Param’
  300 |     t1 = rt::load_fast(tvp1, "tvp1");
      |                        ^~~~
bella-v65/runtime/include/bella/runtime.hpp:1328:26: note: in passing argument 1 of ‘bella::Ref bella::load_fast(const Ref&, const char*)’
 1328 | Ref load_fast(const Ref& slot, const char* name);            // UnboundLocalError
      |               ~~~~~~~~~~~^~~~
bella-v65/runtime/include/bella/runtime.hpp: In instantiation of ‘bella::MarkedFrameGuard<N>::MarkedFrameGuard(const bella::Code&, bella::Module*, L& ...) [with L = {bella::Ref, bella::Param}; long unsigned int N = 2]’:
bella-v65/build/compiled/units/b_names-f1d0d9ca93436a9b.12/b_names.cpp:188:64:   required from here
  188 |     rt::MarkedFrameGuard frame(code_Counter_init, M, self, tvp1);
      |                                                                ^
bella-v65/runtime/include/bella/runtime.hpp:1101:86: error: cannot convert ‘bella::Param*’ to ‘bella::Ref*’ in initialization
 1101 |         : detail::FrameRecord{&c, m, detail::current_frame(), c.first_line}, locals_{&locals...} {
      |                                                                                      ^~~~~~~
      |                                                                                      |
      |                                                                                      bella::Param*
bella-v65/runtime/include/bella/runtime.hpp: In instantiation of ‘bella::MarkedFrameGuard<N>::MarkedFrameGuard(const bella::Code&, bella::Module*, L& ...) [with L = {bella::Ref, bella::Param, bella::Param}; long unsigned int N = 3]’:
bella-v65/build/compiled/units/b_names-f1d0d9ca93436a9b.12/b_names.cpp:269:69:   required from here
  269 |     rt::MarkedFrameGuard frame(code_Counter_add, M, self, tvp0, tvp1);
      |                                                                     ^
bella-v65/runtime/include/bella/runtime.hpp:1101:86: error: cannot convert ‘bella::Param*’ to ‘bella::Ref*’ in initialization
 1101 |         : detail::FrameRecord{&c, m, detail::current_frame(), c.first_line}, locals_{&locals...} {
      |                                                                                      ^~~~~~~
      |                                                                                      |
      |                                                                                      bella::Param*
bella-v65/runtime/include/bella/runtime.hpp:1101:86: error: cannot convert ‘bella::Param*’ to ‘bella::Ref*’ in initialization
 1101 |         : detail::FrameRecord{&c, m, detail::current_frame(), c.first_line}, locals_{&locals...} {
      |                                                                                      ^~~~~~~
      |                                                                                      |
      |                                                                                      bella::Param*


```

</details>

### Calls, cleanup and lines

* `val/b_params.py` agreed on all 244 stdout lines, empty stderr and exit 0. I checked the nine typed bodies in the generated C++. They include both constructors, `Tag.inner`, `Tag.outer`, `Tag.use` and `Pair.finish`. The test rebinds self and arguments, aliases them, uses them after calls and raises in the innermost method. The `__del__` warnings (captured with a showwarning hook), traceback line numbers, catch markers and final release order agree. The entry guard is `rt::is_exact_int`, so True and False take the boxed branch, while an exact `2**100` still passes. The methods with explicit `del` and `try` (`discard` and `catch`) are themselves boxed. They exercise transitions to/from typed bodies, not direct lowering of these statements.
* `val/b_recur.py` agreed on 57 lines, empty stderr and exit 0. Both mutually recursive methods, the item constructor and the driver have typed bodies. At depths 7, 18,000 and 45,001, normal and exceptional exits matched on sums, traceback length and line sum, how many items had died when caught, and the complete item release order. The int subclass's reflected addition ran on both sides. A 45,001-level direct call can still fit the initial stack in this build, so I added a deeper run.
* `val/b_first.py` agreed on six rows, empty stderr and exit 0. With just a child followed by a tail, the oldest tail dies first up to 60,000 links in these rows. At 80,000 and 120,000 both say it does not. This coarse check misses the difference in where deferral starts.
* `val/b_lines.py` has five typed bodies including the two nested calls that fail. Both stdout streams were empty and both exited 1. Warning order, text and line numbers agreed, including the final four `<sys>:0` warnings. The uncaught traceback lines were 46, 36, 29 and 33. Raw stderr differs in filename (the wrapper passes `prog.name` to the build, CPython records an absolute path) and traceback text/carets (D-06). I excluded those presentation differences.

<details>
<summary>b_lines.py stderr, CPython then Bella</summary>

CPython

```text
bella-v65/val/b_lines.py:20: UserWarning: one
  x = self.transfer(
bella-v65/val/b_lines.py:20: UserWarning: new
  x = self.transfer(
bella-v65/val/b_lines.py:24: UserWarning: new
  x = x.transfer(
bella-v65/val/b_lines.py:24: UserWarning: two
  x = x.transfer(
bella-v65/val/b_lines.py:36: UserWarning: five
  return Token("self").deliver(
bella-v65/val/b_lines.py:36: UserWarning: four
  return Token("self").deliver(
bella-v65/val/b_lines.py:36: UserWarning: self
  return Token("self").deliver(
bella-v65/val/b_lines.py:43: UserWarning: three
  del v
bella-v65/val/b_lines.py:20: UserWarning: one
  x = self.transfer(
bella-v65/val/b_lines.py:20: UserWarning: new
  x = self.transfer(
bella-v65/val/b_lines.py:24: UserWarning: new
  x = x.transfer(
bella-v65/val/b_lines.py:24: UserWarning: two
  x = x.transfer(
bella-v65/val/b_lines.py:36: UserWarning: five
  return Token("self").deliver(
bella-v65/val/b_lines.py:36: UserWarning: four
  return Token("self").deliver(
bella-v65/val/b_lines.py:36: UserWarning: self
  return Token("self").deliver(
bella-v65/val/b_lines.py:45: UserWarning: three
  del v
bella-v65/val/b_lines.py:20: UserWarning: one
  x = self.transfer(
bella-v65/val/b_lines.py:20: UserWarning: new
  x = self.transfer(
bella-v65/val/b_lines.py:24: UserWarning: new
  x = x.transfer(
bella-v65/val/b_lines.py:24: UserWarning: two
  x = x.transfer(
Traceback (most recent call last):
  File "bella-v65/val/b_lines.py", line 46, in <module>
    run(0)
    ~~~^^^
  File "bella-v65/val/b_lines.py", line 36, in run
    return Token("self").deliver(
           ~~~~~~~~~~~~~~~~~~~~~^
        Token("four"),
        ^^^^^^^^^^^^^^
        Token("five"),
        ^^^^^^^^^^^^^^
        n)
        ^^
  File "bella-v65/val/b_lines.py", line 29, in deliver
    return self.fail(b, n)
           ~~~~~~~~~^^^^^^
  File "bella-v65/val/b_lines.py", line 33, in fail
    return Token(str(int("fail")))
                     ~~~^^^^^^^^
ValueError: invalid literal for int() with base 10: 'fail'
<sys>:0: UserWarning: three
<sys>:0: UserWarning: five
<sys>:0: UserWarning: four
<sys>:0: UserWarning: self
```

Bella

```text
b_lines.py:20: UserWarning: one
  x = self.transfer(
b_lines.py:20: UserWarning: new
  x = self.transfer(
b_lines.py:24: UserWarning: new
  x = x.transfer(
b_lines.py:24: UserWarning: two
  x = x.transfer(
b_lines.py:36: UserWarning: five
  return Token("self").deliver(
b_lines.py:36: UserWarning: four
  return Token("self").deliver(
b_lines.py:36: UserWarning: self
  return Token("self").deliver(
b_lines.py:43: UserWarning: three
  del v
b_lines.py:20: UserWarning: one
  x = self.transfer(
b_lines.py:20: UserWarning: new
  x = self.transfer(
b_lines.py:24: UserWarning: new
  x = x.transfer(
b_lines.py:24: UserWarning: two
  x = x.transfer(
b_lines.py:36: UserWarning: five
  return Token("self").deliver(
b_lines.py:36: UserWarning: four
  return Token("self").deliver(
b_lines.py:36: UserWarning: self
  return Token("self").deliver(
b_lines.py:45: UserWarning: three
  del v
b_lines.py:20: UserWarning: one
  x = self.transfer(
b_lines.py:20: UserWarning: new
  x = self.transfer(
b_lines.py:24: UserWarning: new
  x = x.transfer(
b_lines.py:24: UserWarning: two
  x = x.transfer(
Traceback (most recent call last):
  File "b_lines.py", line 46, in <module>
  File "b_lines.py", line 36, in run
  File "b_lines.py", line 29, in deliver
  File "b_lines.py", line 33, in fail
ValueError: invalid literal for int() with base 10: 'fail'
<sys>:0: UserWarning: three
<sys>:0: UserWarning: five
<sys>:0: UserWarning: four
<sys>:0: UserWarning: self
```

</details>

## Additional comparisons

* `val/b_callbacks.py` agreed on 108 lines, empty stderr and exit 0. A weakref callback on the container or one of its values installed a base finaliser and dropped another live instance. The nested finaliser removed itself. Callback order, which weakrefs were live, explicit collections, inherited behaviour and the effect of keeping the instance dict all agreed.
* `val/b_own.py` has seven typed bodies, including `Holder.__init__`, `Holder.change` and `Part.choose`. Empty stderr and exit 0 agree. The explicit deletes in the boxed constructor, the first temporary-argument call, every alias row, return values, weakref state and release of the returned value agree. Later calls at the same constructor site give D-45. CPython's specialised constructor call lets rebinding release temporary arguments 1 and 2 inside the constructor. Bella keeps them until it returns, then releases 2 and 1. This is excluded. Differing stdout follows, minus for CPython and plus for Bella.

```diff
@@ -5,12 +5,12 @@
-0 9 [1, 2, 7, 8, 4, 3, 5] [False]
-after [1, 2, 7, 8, 4, 3, 5, 9, -100]
-end [1, 2, 7, 8, 4, 3, 5, 9, -100]
-True 5 [1, 2, 8, 3, 9, -100, 7, 4] [True]
-after [1, 2, 8, 3, 9, -100, 7, 4, 5]
-end [1, 2, 8, 3, 9, -100, 7, 4, 5]
-False 9 [1, 2, 7, 8, 4, 3, 5] [False]
-after [1, 2, 7, 8, 4, 3, 5, 9, -100]
-end [1, 2, 7, 8, 4, 3, 5, 9, -100]
-1329227995784915872903807060280344576 5 [1, 2, 8, 3, 9, -100, 7, 4] [True]
-after [1, 2, 8, 3, 9, -100, 7, 4, 5]
-end [1, 2, 8, 3, 9, -100, 7, 4, 5]
+0 9 [7, 2, 1, 8, 4, 3, 5] [False]
+after [7, 2, 1, 8, 4, 3, 5, 9, -100]
+end [7, 2, 1, 8, 4, 3, 5, 9, -100]
+True 5 [8, 2, 1, 3, 9, -100, 7, 4] [True]
+after [8, 2, 1, 3, 9, -100, 7, 4, 5]
+end [8, 2, 1, 3, 9, -100, 7, 4, 5]
+False 9 [7, 2, 1, 8, 4, 3, 5] [False]
+after [7, 2, 1, 8, 4, 3, 5, 9, -100]
+end [7, 2, 1, 8, 4, 3, 5, 9, -100]
+1329227995784915872903807060280344576 5 [8, 2, 1, 3, 9, -100, 7, 4] [True]
+after [8, 2, 1, 3, 9, -100, 7, 4, 5]
+end [8, 2, 1, 3, 9, -100, 7, 4, 5]
```
* `val/b_method.py` agreed on 107 lines, empty stderr and exit 0. Five typed bodies included the constructor and a chain of three methods. Replacing the method while evaluating its last arguments left the original function alive until its call ended. Its weakref callback, parameter deaths, subclass override, raising argument and subsequent replacement calls all agreed.

* `val/b_width.py` agreed on all 42 rows described above, empty stderr and exit 0.
* `val/b_diamond.py` agreed on 125 lines, empty stderr and exit 0. Root, either branch of the diamond, the join, descendants, a metaclass setter and a `type()` subclass participated. The class or a base gained, replaced or lost `__del__`. This includes direct assignment and deletion, setattr/delattr, the supported same-bases assignment and reentry when the discarded finaliser descriptor itself died. No stale decision surfaced here.
* `val/b_rename.py` is the control for `b_names.py`. Changing only `tvp0` and `tvp1` to `amount` and `value` gave three typed bodies, stdout `9` plus newline, empty stderr and status 0 on both sides.

### Reduced order test

`val/b_order.py` keeps the link plain, with only a child then a value. The columns give length, whether weak references without callbacks are kept to all nodes, count of finalisations, and whether the full sequence is 0 through length minus one. Both exit 0 with empty stderr. These outputs repeated across four CPython runs and three compiled runs (two repeats of the built executable).

CPython stdout

```text
50000 False 50000 True
50000 True 50000 True
60000 False 60000 True
60000 True 60000 True
70000 False 70000 True
70000 True 70000 True
```

Bella stdout

```text
50000 False 50000 True
50000 True 50000 False
60000 False 60000 True
60000 True 60000 False
70000 False 70000 False
70000 True 70000 False
```

The two 50,000 rows and the two 60,000 rows distinguish the compiled paths. Keeping weakrefs disqualifies a node from plain death. At 70,000 even the plain row disagrees with CPython. Merely checking totals, or testing only a 60,000-link plain chain, misses this. Native stack consumption affects the point at which the remainder is put off and the trailing values can start to die. The program demonstrates a mismatch in this tree. I did not build the parent revision, so I cannot attribute the original onset of this issue to C.

### Stack segments and unsupported operations

* `val/b_segment.py` agreed on 12 lines, empty stderr and exit 0 in the saved comparison, at 100,000 and 110,001 levels, returning normally and propagating a caught exception. Four typed bodies were emitted. Both recursive bodies have the `again` branch and reserve 328 stack bytes plus six saved registers and a return address per call in this build. At 100,000 levels these direct calls exceed the configured 32 MiB initial stack. This tests transfer across segments without inspecting Python frames. Normal returns and exception traceback lengths and line sums were stable. The exceptional cleanup order varied in extra CPython runs. For example, after the 100,000-level exception one repeat printed `after 100001 [0, 1, 2, 3] [99997, 99998, 99999, 100000] False` and `first mismatch 409 [411, 412, 413, 414, 415, 416]` where the saved CPython and Bella outputs both ended the same after line in `True`, with no mismatch line. I draw no separate conclusion about that order.
* `val/b_switch.py` matched the first 14 lines of CPython's 51, then stopped at `bella: not implemented: [P2+] __class__ assignment (spec section 3)` with exit 70. CPython exited 0 with empty stderr. Excluded. The remaining operations were covered separately in `b_diamond.py`.

<details>
<summary>Unreached stdout in the two excluded tests</summary>

CPython alone printed the remaining lines below. Bella had no further stdout.

`b_switch.py`

```text
right Child
left Sub
end
Sub
enter 0
left Sub
leave
enter 1
leave
left Sub
enter 2
left Sub
leave
enter 3
left Sub
leave
right Sub
right Sub
left Sub
end
Fresh
enter 0
left Fresh
leave
enter 1
leave
left Fresh
enter 2
left Fresh
leave
enter 3
left Fresh
leave
right Fresh
right Fresh
left Sub
end
```

`b_bases.py`

```text
Child
enter 0
left Child
leave
enter 1
leave
left Child
enter 2
right Child
leave
enter 3
left Child
leave
right Child
right Child
left Sub
end
Sub
enter 0
left Sub
leave
enter 1
leave
left Sub
enter 2
right Sub
leave
enter 3
left Sub
leave
right Sub
right Sub
left Sub
end
Fresh
enter 0
left Fresh
leave
enter 1
leave
left Fresh
enter 2
right Fresh
leave
enter 3
left Fresh
leave
right Fresh
right Fresh
left Sub
end
Root
get one Sub
work
hook dying one
get two Child
work
get two Sub
work
hook done
get two Child
work
hook dying two
hook done
L
get one Sub
work
hook dying one
get two Child
work
get two Sub
work
hook done
get two Child
work
hook dying two
hook done
R
get one Sub
work
hook dying one
get two Child
work
get two Sub
work
hook done
get two Child
work
hook dying two
hook done
Joint
get one Sub
work
hook dying one
get two Child
work
get two Sub
work
hook done
get two Child
work
hook dying two
hook done
Child
get one Sub
work
hook dying one
get two Child
work
get two Sub
work
hook done
get two Child
work
hook dying two
hook done
Sub
get one Sub
work
hook dying one
get two Sub
work
hook done
hook dying two
hook done
```

</details>

## Evidence and simpler checks

I compared 18 programs with 20 wrapper invocations including the two initial type-checker refusals. All final sources and the width generator passed the strict checker with Bella's additional flags. Eleven saved comparisons match byte for byte, two have excluded presentation or D-45 differences, two stop at unsupported operations, and three reproduce the two issues below.

* The model's class-version test cannot catch C++ identifier collisions. Include the small `b_names.py` in the generated-code tests. The smallest fix is to extend the existing escape rule.
* The plan's 60,000-node case samples a few markers and checks a count. Even complete order at that size can agree for plain links here. Compare a marker on every link with `list(range(n))` as in `b_order.py`. A fixed depth alone is host-sensitive. Also vary depth and whether every link has a weakref, and test forced deferral in the model. A fixed model stack budget cannot by itself establish matching cutoffs for the actual executables.
* `runtime/src/types.cpp` promotes the shared keys at class creation. `SHARED_KEYS_MAX` is 30. Storing 31–34 names is useful for dictionary fallback but cannot by itself prove what happens with 32 promoted entries in the temporary array. Check that internal boundary in a runtime test. Python output also cannot establish the cache result for every possible layout or the exact internal instant between marking an object dead and releasing the first value.
* A possible simplification for C is to share one helper for taking and releasing the covered promoted fields between the two paths. Preserve the rule that all fields are detached before the first decref. I did not measure cost. No Python-level evidence here establishes an equally fast alternative.

## Verdict

**Not right as submitted.** Two corrections are needed for the requested equivalence.

1. Escape `tvpN` names. The new parameter holders make a valid, strictly typed program fail to compile. The otherwise identical renamed control passes.
2. Preserve CPython's observable release order through deferred destruction. In particular the 70,000 plain nodes in `b_order.py` must release values in ascending order on this host. The short and weakref controls show why relying on native stack headroom alone needs attention. This is a demonstrated contract failure in the worktree, with no claim that the change introduced it.

I found no other reproducible, non-excluded difference in the tested class changes, direct calls, temporaries, warning locations or tracebacks.


---

# The plan as it was given to the second run

# Plan: `methods`, step B1 + C (Question 94's 1, the author, 2026-12-19), for validation

Read first: `CLAUDE.md`; `docs/DECISIONS.md`, Questions 90 and 93; `bench/rows.py` (`Point`, `methods`); `docs/typed-slice.md`, section 6; in `runtime/include/bella/object.hpp`: `incref`, `decref`, `detail::dealloc_or_later`, `possible_root`, `unbuffer_recent`, `free_object`, `ClassObject` (`lookup`, `bump`, `set_mro`, `hold_mro`, `ReleasePlan`), `bury`, `release_instance_dict`, `release_attributes`, `dealloc`; in `runtime/include/bella/runtime.hpp`: `Owned`, `construct_direct`; `pipeline/backend/cpp.py`, where a direct body's parameters are emitted.

## What the author decided

On 2026-12-19: "B1+C, then A". B1 is the counts' common path inline in typed bodies' handle. C is a plain instance's death in one function, the same steps in the same order. A (one-block instances) follows, model first, with a plan of its own. The measured B2 (the counts inline in `Ref`, every body) was declined for its compile time (2 to 2.6 times) and binary (74 to 158 MB); a narrower B2 is taken in this step only if it is free.

## The change

**B1.** `incref_here` and `decref_here` in `object.hpp`: `always_inline`, the common path only. Everything else is today's function, out of line, unchanged (`incref_rare`, `decref_rare`: `noinline`, `flatten`). `decref_here` takes its path when the object is not immortal, its count is above 1, and it is either buffered already or of a kind that holds nothing; today's `decref` then does exactly `--refs` and nothing else. `incref_here` takes its path when the object is neither immortal nor dead. `rt::Owned`'s destructor, `share`, `set`, `reset` and assignments use them. `construct_direct` makes its arguments' references through `Owned` instead of `Ref` (the same counts in the same order).

**P, the narrower B2.** A direct body's parameters are `Ref self = Ref::steal(tva0);` today, each ended by a call to `~Ref`. They become `rt::Param tvp0{tva0}; Ref& self = tvp0.ref();`. `Param` holds the `Ref` in a union, so no `~Ref` runs, and its own destructor is `decref_here(r_.release())`. Declared at the same place, so the order in which locals and the frame guard end is unchanged.

**C.** In `dealloc`, `case Kind::Instance` first asks `detail::dies_plainly(obj)`:

1. False, with nothing done, when the instance has weak references, is one, has shown its dict or has a dict of unpromoted names; or when its class is not plain.
2. A class is plain when it has no `dealloc_base`, no `native` fields, at most 32 promoted fields, no class in its MRO with slots to release, and `lookup("__del__")` finds nothing. The answer is kept in the class under the class's version (`PlainDeath{version, plain}`) and asked again when the version differs. A class with no version (NO_VERSION) is asked at each death.
3. Then `release_attributes`' steps for such an instance, in its order: DEAD; `on_death`; `checking` (the answer asked again and compared, a ModelError when it differs; then `check_not_named`); the values in the release plan's order, taken out before the first is let go of; the quarantine through `bury`, else `free_object`.

The general path is untouched and still serves everything else.

## Why exact

* B1 and P change no count and no moment: each path is the one today's function takes for the same object.
* C leaves out only steps that do nothing for such an instance. The claim to check hardest is 2: that everything the answer depends on is fixed when the class is made or changes the class's version. `__del__` set or deleted on the class or a base: `bump`, which reaches every subclass. The MRO replaced: `set_mro` (no version from then on) and `core.cpp:1359` (bumps). Slots and native fields: set while the class is made. `dealloc_base`: also set by `set_release`, for a built-in type and what derives from it, with no new version: the answer is cleared there (codex's first run on this plan, reproduced in the header; no Python program reaches it). The answer is also cleared beside `release_plan` and `alloc_kind_known` wherever the fields are laid out again or hidden and wherever `hold_mro` replaces the MRO.
* User code runs only inside step 3's releases, after the object is dead and its values are out. It may change the class, its keys or its plan; nothing of them is read after the first release but `obj->cls`, in `free_object`.
* The model: no change. The steps and their order are the model's `RefObject.dealloc`; what is new is a kept answer, checked against the MRO's in the checking mode, which the lockstep test runs (`checking` and `quarantine` on), so the lockstep test covers the new path against the model and CPython, with the new operation of evidence 2.

## Measured (throwaway patches on `be4874f`, per repetition of the row, start subtracted)

| | instructions | calls | taken branches | binary | compile, `rows` unit |
|---|---|---|---|---|---|
| head (`be4874f`) | 513.3M | 15.6M | 69.1M | 73,571,944 | as B1 |
| B1 | 494.7M | 13.5M | 62.5M | 73,584,160 | 12.5 s |
| B1 + C | 450.8M | 12.3M | 54.1M | 73,601,240 | 12.8 s |
| B1 + C + P | 451.5M | 11.1M | 51.1M | 73,601,240 | 12.7 s |
| CPython 3.15.2 | 559M | 2.4M | 25.3M | | |

(Counters of `perf_event_open`, user mode; a loaded host, so times are still to come. Compile: user seconds, three at once, text +0.5 per cent from P.) All seven rows give the head's results in each variant. The first throwaway of B1 + C (2026-12-17) was 477.0M instructions, 68.0 ms against the head's 74.8 and CPython's 62.0: it asked the class by a lookup and an MRO walk at each death, and zeroed a 32-word array.

P is in the step: it costs nothing measurable and takes 1.2M calls and 3M taken branches from the row.

## Evidence for the step

1. The case first: `conformance/cases/C-9-17_an_instances_death_after_its_class_changes.py` (written; it passes under CPython): a class or its base gets, loses and gets a finaliser after its instances have died plainly; weak references; a kept dict; a value missing, stored again, extra; another class; slots; a built-in base; value finalisers that make instances of the dying class, change it, collect, or keep the value; a chain of 60,000.
2. `make object-test` (lockstep with the model, with cycles, sanitized, reentrancy, state). As it stood the lockstep reached the plain path (163 deaths in 600 operations) but never changed a class's finaliser, and missed a planted defect (the answer kept past its version, the checking mode's comparison taken out) on every seed tried. A new operation, written in the model first, is in the working tree: an object dies, a class of its MRO gets or loses a finaliser, the object in its place dies. With it the planted defect is caught within 1,000 operations on three of four seeds, and the head and the change agree with the model and CPython.
3. `lint`, cold mypy, `verify`, `staging-check`, the typed-body and lifetime test modules, `make slice` (its C++ changes: Param), `targets-compiled`, and the compiled corpus once at the end (every program's deaths go through C).
4. memcheck on C-9-17, C-9-16 and the `methods` row.
5. Counters and time for every row and target, compile time and binary size. The step is kept only if compile time and size do not grow and no row or target gets slower.
6. codex on the commit range.

## Questions for the validator

1. Is the plain verdict sound under the class's version alone? Find a way for any of its inputs to change without the version changing.
2. Is there a program in which the new order of steps shows: anything between DEAD and the first value's release, a finaliser that sees the dying object, the collector running inside a release, the stack's deposit (`dealloc_or_later`), an object listed or buffered meanwhile?
3. Does `Param` keep the order in which parameters, the frame guard and the body's other locals end, in the typed body, the boxed body, an exception, and the new-segment path (`again`)?
4. What does the evidence not cover?
5. Is there something cheaper or simpler with the same effect?
