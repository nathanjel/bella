# A220 — compiler conformance review, 67cbc21e through 06fb07eb

Read CLAUDE.md first. Offline, pinned 3.15.2, PYTHONHASHSEED=0, -P -s, core size zero. File names of probes below are relative to val/a220. buildlocal.py runs val/wbuild.py with its usual slot and a private pipeline.build.BUILD, reading existing cached inputs via links. TMPDIR is local, bytecode writes disabled. BELLA_ORACLE=off for untyped probes. No nightly, suites or corpus.

The two focused conformance programs passed unchanged. C-3-65 gave 17 lines and C-7-144 gave 46, each identical to both the recorded output and the pinned interpreter, status zero and empty stderr. All four parts have holds, ranked at the end.

## A — annotate entry points

### A-1. The hook sees persistent private state (newly observable, underlying module older)

Minimal reduction of annot.py (the file also checks identity and writes a marker between calls).

```py
import annotationlib, builtins
class Box[T]:
    def get[U](self, v: Unknown) -> T | U: pass
marker = 42
orig = builtins.__import__
def hook(*a):
    if a[0] == "typing":
        g = a[1]
        print(type(g).__name__, type(g.get("__builtins__")).__name__,
              g.get("marker"), "_entries" in g, "_rt" in g)
    return orig(*a)
builtins.__import__ = hook
try:
    print(annotationlib.get_annotations(Box.get, format=annotationlib.Format.FORWARDREF)["return"])
finally:
    builtins.__import__ = orig
```

CPython gives `_StringifierDict module 42 False False` twice, Bella `dict dict None True True` twice, then both `T | U`. In annot.py the first hook dictionary gets marker 19 after the read. Next call CPython again sees 42 and a different dictionary, Bella sees 19 and the identical dictionary. Neither changes the program's marker. Bella exposes the live builtins.__dict__. The hook can now reach the actual helper module and the list of generated entry functions for the unit. Before 3acf5cc3 the native lookup failed before calling this hook. The private objects already existed.

CPython's original annotate function has the defining globals and captured builtins dict. Ordinary evaluation runs there. In the pinned Lib/annotationlib.py:779,816–865, STRING's synthetic run and the last FORWARDREF fallback start empty. The first synthetic FORWARDREF run starts with a fresh merge of annotate.__builtins__ then annotate.__globals__, including any current __builtins__ binding there. A function's fallback builtins for name resolution do not by themselves insert that key. Python/import.c:4635 reads the running globals. Bella runtime/src/imports.cpp:599–626 caches a module per body on first demand. Line 609 unconditionally installs the live builtins dict once. i_entry_call passes the substitute globals as an argument but native_import:1986 takes frame->module->dict. The ordinary C-3-65 repair works for the normal hook. D-35 in this checkout describes whether a hook is called, not this extra state.

### A-2. The same issue changes an annotation value (newly reachable)

```py
import annotationlib, builtins
marker = int
class Box[T]:
    def get[U](self, v: Unknown, u: T | U) -> marker: pass
orig = builtins.__import__
def hook(*a):
    if a[0] == "typing":
        a[1]["marker"] = str
    return orig(*a)
builtins.__import__ = hook
try:
    print(annotationlib.get_annotations(Box.get, format=annotationlib.Format.FORWARDREF)["return"].__name__)
finally:
    builtins.__import__ = orig
print(marker.__name__)
```

mutate.py prints `str / int` on CPython and `int / int` compiled. This uses no direct rebinding of __builtins__. The next annotation load consults the synthetic globals, which only CPython's hook actually updated. On the previous code path this native import would have failed before the write. A separate direct rebinding experiment rebind.py prints local twice then T | U on CPython. Bella correctly rejects that program under E-06 (build status 1, first stderr line `Traceback (most recent call last):`). Excluded from the finding.

**Test assessment.** Ran forwardref.txt with and without the hook, two and seven identical lines respectively. It exercises the result and observable import calls, including a variadic generic, without depending on how the import succeeds. Its normalization elides ForwardRef metadata. entry_globals.txt also ran as asserted, two hook lines (_StringifierDict __main__ True vs dict <annotate entry points> True), then T | U. It deliberately fixes a difference in representation and checks only membership of __builtins__. It would reject an exact repair. Keep the two-method test and replace the split expectation with equality after fixing the frame. Include mutate.py and two reads in separate invocations.

## B — registered departures

Ran shapes.py, including each of 43 programs under CPython and through the CLI (one invocation with all filenames). shapes.log gives name, D-71 count, status, stdout and first stderr. lint.txt includes sites. Built all as separate functions in shapebatch.py, compared b.cp and b.be. 23 flagged differences, 9 unflagged agreements, 4 misses and 7 flagged agreements. Counts include a duplicate baseline labelled classbase. The class body is class. Tests include clause/filter order, targets stored left to right, repeated and starred stores, later iterables, list/set/dict nesting, lambda defaults and shadows, walruses, genexprs, nonlocal vs read, async functions and both async clause positions. Two reads of the same name on one line produce two reports. The following are new rule defects using older runtime semantics.

### B-1. Missing evaluation scopes

```py
def outer():
    y = 37
    def inner():
        unused = y
        seen = []
        try:
            got = (lambda a=[(lambda:y)() for i in [1]
                             if seen.append(type(y).__name__) is None for y in [7]]:a)()
            print(seen, got)
        except NameError as e:
            print(seen, type(e).__name__)
    inner()
outer()
```

lamdefault and lamkw (add `*,` before a) give CPython `['cell'] [7]`, Bella `[] UnboundLocalError`, no D-71. Same for geniter, replacing the outer lambda call with `list(a for a in COMP)` where COMP is the bracketed expression. genbody, `list((COMP,y) for a in [0])`, gives CPython `['cell'] [([7], 7)]` vs the same Bella exception. tools/bella_lint/scopes.py:15–25,115–147 stops _own at nested scope heads, omitting defaults, decorators, bases and first iterables in the parent. _captured visits only function nodes as potential owners and omits the generator's own code scope. A comprehension *inside* that code can itself be inlined.

### B-2. Spelling mistaken for capture or an enclosing read

Use B-1 with just the bracketed expression for got, replacing `(lambda:y)()` with `(lambda y:y)(7)`. Both give `[] UnboundLocalError` but the condition is flagged. Same with `(lambda a=y:a)()`, `next(a for a in [y])` and `(lambda:(y:=9))()`. In hidden, keep the genuine capture and replace `unused=y` by `unused=(lambda y:y)(10)` with the same result. _captured:133–147 uses unrestricted ast.walk and even counts stores. A parameter or local, a default evaluated outside a lambda, a generator's first iterable and a sibling's unrelated local do not establish the needed free-variable links.

### B-3. A read of a lambda local is reported as an early target read

Use just COMP from B-1, replacing `type(y)` with `type((lambda:((y:=1),y))())`. Both print `['tuple'] [7]`, flagged. _reads:56–82 excludes only lambda parameters, ignoring local assignment expressions. Distinct from delayed, where got is `[g() for i in [1] if (g:=lambda:y) for y in [7]]`. Both print `[] [7]`. That warning follows the stated conservative policy for a possible deferred read, but rules.py should say "if evaluated before binding" instead of predicting an unconditional failure.

### B-4. What the kept rows establish

The exact registered_departures.txt input with the test's prefix gave 46 lines on each of CPython, compiled and L2 (rows.py, registered_departures.{cp,be,l2}). Both transformations in test_registered_departures._expected matched. These are new tests for old departures.

* D-71's first five positive rows see cell and then 7 vs UnboundLocalError and 37. The five nested reads give NameError and 37 compiled. Both outside-D-71 nested controls give UnboundLocalError vs L2 NameError. Direct uncaptured and generator controls raise on both, the late read gets int, outer stays 37. docs/deviations.toml:464 still states only UnboundLocalError. Include NameError and these triggers there and in the spec. The CLI's --explain uses the register.
* D-72's read gives x True once then None False five times vs six x True. Calling gives six None False on both. The row checks identity against RAISING. False alone does not establish that e.obj is None. Add that identity check to hold "unset".
* D-74's temporary sees [36,31] vs [31]. Handler after clearing sees [] vs [36]. With a name both see handler then finaliser [44,31]. L2 takes CPython's temporary lines. D-75 gives exception cause handler vs cause exception handler, class control exception cause handler on both. The handler catches TypeError, so a different exception cannot silently pass.
* Cross-comparison of the ordinary controls does not pin a specific answer if both sides change together. The explicit two-column rows do. D-73, D-76 and D-77 have no new executable rows in this range. They are lint=no entries, as are 72, 74 and 75. The A test covers the globals observation, with the limitations above.
* D-19's failed_native_module_state.txt matched both six-line strings. Both remove _asyncio from sys.modules, all three weakrefs start live. On collection CPython finalises token1 then token2 and all refs die. Bella keeps all three live, prints the last line then token2 and token1. Flushed prints and os.write make this a meaningful lifetime check. The exact finaliser order is an extra constraint beyond lifetime. D-73 would require a retry.

## C — locale

### C-1. dcgettext(None, ...) silently discards category (older, still in changed code)

With compare.py's local one-entry sample catalogs under tmp/en_US/{LC_TIME,LC_MESSAGES}, run

```py
import locale as l
l.setlocale(l.LC_ALL, "en_US")
l.bindtextdomain("sample", "/absolute/path/to/val/a220/tmp")
l.textdomain("sample")
print(l.dcgettext(None, "word", l.LC_TIME))
```

CPython prints time, Bella messages. For LC_MESSAGES both print messages and for LC_ALL they print word vs messages. Explicit "sample" agrees for all three. Modules/_localemodule.c:866 passes NULL and category to dcgettext. runtime/src/posix.cpp:p_gettext tests domain first and dispatches to gettext. Dispatch by supplied category first, passing c_string_or_null for the domain.

### C-2. Failed LC_CTYPE query for localeconv (new, failure path)

`import locale; print(locale.localeconv())` with LC_ALL=C already takes the monetary switch path (empty strings). If querying LC_CTYPE fails, CPython raises RuntimeWarning("failed to get LC_CTYPE locale"), Bella RuntimeError with that text. Same for numeric. Modules/_localemodule.c:218 and Python/fileutils.c:2967 use RuntimeWarning as an exception. Only change_locale for nl_langinfo uses RuntimeError. runtime/src/posix.cpp:CtypeAs shares RuntimeError among all three. Select the exception by caller.

Confirmed with edge.py query and numeric. The equivalent nl_langinfo query failure under query gives RuntimeError on both.

### C-3. NULL textdomain or bindtextdomain with zero errno (new handler, older missing error path)

```py
import locale
try:
    locale.textdomain("test")  # also locale.bindtextdomain("test", None)
except OSError as e:
    print(e.args)
```

With those C calls returning NULL and setting errno to zero (edge.py msg), CPython gives `(0, 'Error')`, Bella `(0, 'Success')` even in C and C.utf8. Modules/_localemodule.c:883–934 uses PyErr_SetFromErrno, Python/errors.c:827–850 tests EINTR and substitutes "Error" for zero. runtime/src/posix.cpp:1252–1260 returns -errno and runtime/prelude/_locale.py:164–167 calls strerror unconditionally without the pending-signal check. The previous textdomain tried to decode None and bindtextdomain returned None. Use the same EINTR and zero handling as PyErr_SetFromErrno here. Keep os.strerror(0) itself as Success. The fixture simulates this failure. I did not see glibc return NULL without setting errno in normal use.

### C-4. Float subclass implementing __index__ (older)

```py
import _locale as l
class F(float):
    def __index__(self): return 1
print(l.setlocale(F(0)))
```

With LC_ALL=C, edge.py args gives C vs TypeError ("'float' object cannot be interpreted as an integer"). Also dcgettext("x","abc",F(0)) gives abc vs the same TypeError and nl_langinfo(F(0)) gives ValueError("unsupported langinfo constant") vs that TypeError. Modules/clinic/_localemodule.c.h:29,195,372 calls PyLong_AsInt (Objects/longobject.c:690). Remove the premature float subclass guard at runtime/prelude/_locale.py:170 and use _number_index as signal and posix already do. This also fixes the name in the error for a float subclass without __index__.

### C audit and test evidence

* Python/fileutils.c:146–199,484–591 and Objects/unicodeobject.c:3962–4015 vs runtime/src/posix.cpp:1063–1109. On this glibc target the two mbstowcs passes, validation and fallback agree. Conversion includes the final NUL in the remaining input. Stateful conversion retains mbstate_t over good characters and clears it after each escaped byte. Both treat -1, -2, decoded surrogates and positive values above 0x10ffff as bad. Strict reports codec locale, whole bytes up to NUL, byte offset i to i+1, reason decoding error. Escaping emits U+DC00 plus the first offending byte, then retries one byte later. Neither treats an incomplete tail as one multi-byte error span. Both accept the empty string. No installed stateful encoding, so that conclusion is from source. CPython explicitly checks allocation sizes, Bella uses STL sizes and host allocation failure handling. The tested paths do not approach these limits.
* _locale.setlocale (Modules/_localemodule.c:136–185, p_setlocale:1138) decodes **after** the change, no rollback on decode error. NULL distinguishes query and set errors. The generated Clinic UTF-8 conversion precedes embedded-NUL rejection. _c_string follows that order. gettext, dgettext, dcgettext and textdomain use strict output, including untranslated UTF-8 bytes interpreted in a legacy locale. dgettext(NULL, msg) is equivalent to gettext on this libc. See C-1 for dcgettext. gettext family result pointers are assumed non-null by both strlen paths. bind_textdomain_codeset gives None for NULL. bindtextdomain rejects empty domain before directory conversion. Directory uses filesystem conversion, including bytes, PathLike, surrogateescape and embedded-null-byte rejection, distinct from strict domain/message/codeset arguments. D-15 bounds the UTF-8 filesystem assumption. Immediate query after a decode failure can see a newly set value.
* localeconv at Modules/_localemodule.c:206–380 and Python/fileutils.c:2949–3020 vs posix.cpp:1149–1200. Exactly four monetary fields switch if any is not one ASCII byte, including empty. Grouping and signs follow restoration, so non-ASCII signs can fail in CTYPE on both. Numeric switches for either length >1 or high first byte. The numeric guard in Bella lives through appending both pairs, CPython restores before dict insertion. Both assume valid lconv and string pointers (Bella alone treats NULL grouping as empty). nl_langinfo:678–810 vs posix.cpp:1219–1243 uses the same item categories, NULL to empty, switch for non-ASCII outside CTYPE or nonempty glibc ALT_DIGITS/ERA. Both join nonempty NUL-delimited entries with semicolons before one strict decode, at most 100 for ALT_DIGITS. getencoding uses the separate Python/fileutils.c:924–970 contract, "utf-8" on NULL or empty CODESET and surrogateescape otherwise, unlike nl_langinfo(CODESET).
* CtypeAs saves a copy, skips a NULL/equal target, attempts restoration even if switching failed, and runs its destructor on exceptions. Neither side checks the return of switching or restoring. No newlocale call on these paths. fixture.c + edge.py switch leaves C in force and produces matching errors on A3 and -A3. bad supplies invalid text during a temporary UTF-8 switch. Both raise, then getencoding gives ANSI_X3.4-1968 after each call. restore refuses the change back. Both leak ISO-8859-15. Exception unwinding guarantees a restoration attempt, not success.
* compare.py and text.py use one fresh process **per side per ordered pair** of all 39 locale -a names. The second name sets the five other categories. All 1,521 pairs match exit status, stdout bytes (91,260 lines) and stderr bytes. The program extends the kept sweep with dict insertion order, all twelve month formats, zone, signals, error codes, file errors, numeric-only address failure and domain calls. No DNS. Four additional 207-line argument runs differ only on D-1. These include high and low surrogates, NUL, None, bytes, non-strings, arity/keywords and invalid directory bytes. For example under C.utf8 b'a\xe2\x82' and b'a\xe2\x82z' give offsets 1:2, b'A\xc3\xa9\xff' gives 3:4, and surrogate, out-of-range and five-byte encodings give 0:1. en_GB.iso885915 and en_IE@euro supply legacy currency. This machine has English month/day and error text. It does not have EUC-JP or KOI8-R.
* For failures and unavailable library outputs, fixture.c is a local C test double, compiled with `gcc -shared -fPIC -o val/a220/fixture.so val/a220/fixture.c -ldl`. edges.py and verify.py load it in just the selected children. It substitutes results, without recording calls. The ordinary pair, catalog, TZif, argument and datetime runs use real libc.

**Portable gaps.** C-7-144 sets all categories together. The kept test combines categories but in one long-lived process, sorts away order, tests only 25 items and doesn't immediately check restoration per operation. Both miss a table of malformed paths with a valid multibyte prefix, incomplete tail, bad continuation, surrogate and overlarge code point, C-4, category indexing side effects and a codeset containing non-ASCII followed by a query in a different CTYPE. Use C and C.UTF-8, assert the whole UnicodeError tuple, order, and immediate CTYPE snapshots. Compare setting one category at a time. Use a generated tiny catalog where a suitable locale is installed. C alone suppresses translations. NULL/failure paths and nonempty ERA/ALT_DIGITS require suitable data or a fixture. The hardcoded English currency rows can all skip.

## D — callers

### D-1. A second wide format run can disappear (older, survives rewrite)

```py
import time
print(len(time.strftime("abc%3000Yé%3000Y", time.gmtime(0))))
```

CPython 6004, Bella 3004 under C, C.utf8, en_US and en_GB.iso885915 (text.py extra). Modules/timemodule.c:870–963 reuses bufsize across ASCII spans. The first grows to 4096. runtime/prelude/time.py:603–614 dispatches each span separately and runtime/src/posix.cpp:p_strftime resets to 1024. The second stops growing at 2048 since that is already >= 256 times 6. Keep the capacity for the entire call, including after a zero result.

### D-2. wcsftime can create a string outside the Unicode range (new)

```py
import time
print([ord(x) for x in time.strftime("%a", time.gmtime(0))])
```

With fixture.c returning a single wide 0x110000 (edge.py wide), CPython raises ValueError("character U+110000 is not in range [U+0000; U+10ffff]"), Bella prints [1114112]. For a wide surrogate both give [55296], and for U+10FFFF both give [1114111]. This is a simulated wide result. Objects/unicodeobject.c:1602–1636,1914–1960 validates the unsigned UCS-4 maximum. runtime/src/posix.cpp:1064–1069,1354 copies unchecked into str_from_codepoints (core.cpp:720, object.hpp:588). Check as unsigned before constructing the string. Do not reject in-range surrogates on this wide-copy path. The multibyte decoder already rejects positive out-of-range values before the copy. A negative signed wchar_t would also need the unsigned range check at the copy.

### D-3. datetime still assumes UTF-8 for the same zone (older, adjacent)

```py
import datetime, locale, os, time
locale.setlocale(locale.LC_ALL, "C")
os.environ["TZ"] = ":/absolute/path/to/val/a220/tmp/tz4"
time.tzset()
print(ascii(time.localtime(0).tm_zone))
print(ascii(datetime.datetime.fromtimestamp(0, datetime.timezone.utc).astimezone().tzname()))
```

With the name bytes 61 C3 A9, edge.py dt gives `'a\udcc3\udca9'` twice on CPython, then the same first line and `'a\xe9'` on Bella. Under en_GB.iso885915 CPython gives `'a\xc3\xa9'` twice, Bella's second line stays `'a\xe9'`. C.utf8 agrees. Modules/_datetimemodule.c:6779–6820 uses DecodeLocale with surrogateescape, runtime/src/datetime.cpp:2314–2321 still uses str_from_bytes with UTF-8. Reuse decode_locale(zone,true) in its non-NULL branch. D repaired struct_time and exposed a disagreement between the two APIs.

### D-4. tzset publishes to the wrong module after replacement (older destination, new partial publication)

```py
import os, sys, time, types
m = types.ModuleType("time")
m.tzname = ("before",)
sys.modules["time"] = m
os.environ["TZ"] = ":/absolute/path/to/val/a220/tmp/tz3"
try:
    time.tzset()
except UnicodeDecodeError:
    print(time.timezone, getattr(m, "timezone", None), m.tzname)
finally:
    sys.modules["time"] = time
```

Start in UTC0. CPython gives `0 -3600 ('before',)`, Bella `-3600 None ('before',)`. more.py also shows the other fields. CPython publishes (-3600,-7200,1) on the replacement before the first invalid name fails. Bella publishes them on the original. With valid names (tz4), all four attributes go to the wrong object. Modules/timemodule.c:1168–1187 imports time afresh and calls init_timezone on that result. runtime/prelude/time.py:656–706 calls _init_timezone(True) and writes to the original via _bella_module_set. Use the actual imported module for publication, preserving order, failure propagation and old tzname.

### D audit and test evidence

* Python/errors.c:827–850 snapshots errno, checks signals on EINTR and substitutes Error for zero. The GNU _Py_strerror itself is in Python/fileutils.c:3183–3210, also used directly by os.strerror (Modules/posixmodule.c:13842). runtime/src/posix.cpp:1110–1114 matches GNU strerror_r's returned pointer and 100-byte buffer, with locale surrogateescape even for a truncated sequence. os.strerror(0) correctly remains Success. There is no change to explicit OSError(number, user_text).
* All ten old std::strerror sites now call strerror_text. select.cpp:21 and socket.cpp:66 keep the zero fallback and EINTR checks (Modules/selectmodule.c, socketmodule.c). io.cpp:1114 (Modules/_io/fileio.c) checks EINTR but has no zero fallback. posix.cpp:968 supplies os.strerror and the posix, time and _locale error builders. posix and time check EINTR. signals.cpp:462 supplies _signal's two error helpers which check EINTR. signals.cpp:167 wakeup reporting, tokenizer.cpp:791,1007 (Parser/tokenizer/file_tokenizer.c:159 and _Py_dup) and datetime.cpp:845 do not themselves implement either special case. The tokenizer also rereads errno after making the number. Preserve one saved code before allocations. These are older structural differences where a caller can supply such a code, not observed failures of the ordinary syscalls. The time conversions generally substitute EINVAL first (Python/pytime.c:1356,1387). Bella p_gmtime clears errno before gmtime_r whereas the CPython gmtime path would retain a previous errno if libc failed without setting one. float.cpp:87 is OverflowError, specifically ERANGE (Objects/floatobject.c:798), also using the shared decoder. CPython has a ValueError branch for unexpected non-ERANGE errno from pow, which Bella already lacked.
* For a forced message `b'A\xc3\xa9\xff\xc2'`, edge.py msg and more.py err agree on the decoded message for nonzero errno through os.strerror, close, open, clock, gmtime, poll.modify, getitimer and float overflow. C gives `'A\udcc3\udca9\udcff\udcc2'`, C.utf8 `'A\xe9\udcff\udcc2'`, en_GB.iso885915 `'A\xc3\xa9\xff\xc2'`. The same three message texts hold for herror and gaierror (Modules/socketmodule.c:744–790 and socket.cpp:282–287), with EAI_SYSTEM routed to errno. The herror input is a numeric loopback address with a local stub returning HOST_NOT_FOUND. For ordinary C and C.UTF-8 I found **no new message divergence on real libc** across -1 through 140 and both int extremes, signals 1–64 and the exercised errors. C-3 is a real difference under a forced NULL/zero return. C-4 concerns older argument errors.
* Modules/signalmodule.c:592–655 vs _signal.py:180–184,312 and signals.cpp:363–367 agree on range rejection, clearing errno, None for nonzero errno, NULL or "Unknown signal", and strict UTF-8 otherwise. The fixture's empty string stays empty and the bad bytes above give UTF-8 UnicodeDecodeError 3:4 invalid start byte in every tested locale. No locale fallback. As in CPython, strerror_r's GNU result and the two resolver error strings are presumed non-NULL, empty is valid.
* Modules/timemodule.c:490 vs posix.cpp:1304–1308,969 and time.py:402. A real tm_zone is decoded with current CTYPE and surrogateescape. On a hypothetical NULL, Bella substitutes empty, while this CPython branch calls DecodeLocale directly with no NULL handling, so there is no defined CPython text result to imitate. This differs from get_zone:1770 which explicitly maps NULL to three spaces, preserving an actual empty name. Both truncate those names to nine **bytes** and decode the ordered pair strictly as UTF-8 after installing all three numbers (init_timezone:1857–1907). Underlying localtime failures during the two samples are checked by Bella's _broken_down, whereas the C calls there ignore the return codes.
* Twelve generated TZif pairs in tmp/tz0–tz11, each in C, C.utf8, en_US and en_GB.iso885915. All 48 complete processes agree (384 lines) including both seasonal offsets, invalid names in either position or both, a split UTF-8 sequence at byte nine, empty names, old tzname, and a subsequent UTC reset. For tz5 the strict error covers 8:9 of b'abcdefgh\xc3'. For tz7 it covers 1:3 in the first name despite the second also being invalid. The same bytes in tm_zone follow the locale. The separate module-replacement check D-4 is outside this matrix. A separate CPython run with an invalid zone at process startup ended with subprocess status -11 (SIGSEGV), no stderr line. Dropped immediately, no comparison or diagnosis.
* For strftime both split the format around NUL/non-ASCII, copy literal text to the next percent, pass ASCII spans to wcsftime and take its reported wide length. A supplied struct_time zone goes through strict UTF-8 before the C call (Modules/timemodule.c:639–674, runtime/prelude/time.py:_gettmarg). NUL ends the C name. A surrogate in it raises even if the format would not need it. A format itself can contain literal NULs and surrogates. D-1 and D-2 are the two wide-path problems found.
* The kept locale tests and C-7-144 have no step-2 coverage. Add a UTC-based two-season TZif test set **after** importing time, checking every field after failure, a valid UTF-8 name under C, split and empty names, and reset. Add D-1 on glibc, invalid struct_time arguments, os.strerror vs a real missing-file exception, numeric-only gaierror, valid and reserved signal numbers. Compare to the host in the same locale to avoid freezing translated text. Use controlled return values for malformed messages and wide-result limits.

## Generated code and cost

examples.py uses tools.emitted_text.emit with the normal type oracle for just the six examples, comparing fresh bytes with git show of 67cbc21e:pipeline/examples/out/*.cpp. There is no emitter or example change in the range. All six identical (examples.log), respectively 9,144, 6,373, 8,565, 16,453, 14,337 and 22,937 bytes for collatz, fact_big, fib, loops, mandelbrot and methods.

**Yes, programs that never call locale can pay.** No new operations appear in those programs' emitted loops. No new unconditional locale switch was added to startup (call.cpp:5037 already sets CTYPE). A adds a dictionary write and reference once per first demanded annotate unit. B is lint/test only, with an additional pass over _captured during lint. The POSIX dispatch map gains two entries on first use, including by non-locale consumers. _locale builds a category dict on import. time initialization and tzset stage names and decode strictly. localtime and gmtime now call a primitive and the locale decoder, strftime builds a wide buffer, strsignal validates UTF-8. Error paths including ordinary missing-file errors, socket, select, tokenizer, signal, datetime and float overflow now use strerror_r, a sizing pass, conversion, validation and wide-to-runtime string construction in place of wrapping the bytes. This includes errors later caught or discarded. No claim about instruction counts. more.py also shows the older initial module difference, `print("time" in sys.modules)` after importing only os and sys gives True on CPython and False on Bella before explicitly importing time.

## Ranking and decisions

Ranked by observable impact and reachability on this target. Older gaps are called out separately from regressions in the sections above.

1. **B-1** silently misses four instances of a registered cell/error difference. **A-2 / A-1** can change the annotation and retain writes across reads.
2. **D-1** loses formatted text with ordinary glibc. **C-1** selects the wrong translation. **B-2 / B-3** report safe programs, including a lambda-local read that never accesses the target. **C-4** rejects valid indexed arguments.
3. **D-4** publishes state to the wrong module. **D-3** leaves two public local-zone APIs disagreeing. **D-2** permits an invalid Python string, high impact but demonstrated only with a simulated wide result.
4. **C-2 / C-3** are exactness failures on simulated library failures. **B-4** concerns the strength and wording of the tests and register.

| Part | Verdict | What lifts the hold |
|---|---|---|
| A | **hold** | Give native_import the current invocation's actual substitute globals for that annotate frame, including its real builtins binding and missing-key behavior. Keep the helper module private. Compare the hooks and subsequent annotation values to CPython, including mutation and a second read. |
| B | **hold** | Track expression evaluation scopes, including defaults and first iterables in the parent and generator bodies as owners. Resolve actual free reads and stores for the outer variable and capture, including lambda-local walruses. Add positive and negative B-1–3 rows. Qualify deferred warnings, align D-71's NameError wording and test e.obj is None directly for D-72. |
| C | **hold** | Route category-bearing calls to dcgettext even with NULL domain. Use RuntimeWarning for the two localeconv queries. Handle EINTR and zero in _from_errno. Respect __index__ on float subclasses. Add the paired failure, argument and category tests. |
| D | **hold** | Keep the format buffer capacity across spans, validate the wide range, and publish timezone changes to the reimported module. Cover these and the strict-name partial update with whole-process tests. Apply the same decoder to datetime's parallel zone path for a complete locale repair. Keep errno-zero substitution at the exception boundary, never in os.strerror. |

All probe builds and the private cache were removed. The small scripts, input fixtures, comparison summaries and selected full outputs remain. The first comparison driver had a local output-path error (status 1, first stderr line `Traceback (most recent call last):`). Its corrected full run is whole.log. No target-program output was counted from the failed driver. All counts above are focused checks.
