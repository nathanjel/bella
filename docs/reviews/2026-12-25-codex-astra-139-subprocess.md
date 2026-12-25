# A139 · Review of the subprocess step

Read CLAUDE.md first. Offline, no nightly lookup. CPython 3.15.2 in .venv, hash seed zero. A first os.posix_spawn of /bin/true exited 0. The supplied source tree has the C and Clinic files but lacks Lib/subprocess.py here, so Python source references use the installed pin. Scratch old is from git archive HEAD, new copies the working sources, with the same wbuild driver adjusted for scratch roots, TMPDIR here and slots. No edits to the project. Build logs include df. Times include slot wait unless otherwise specified.

**Result.** No unexpected child or unregistered wrong catchable answer in these runs. The clearest change to existing behavior is the earlier gettext stop (D below). The spawn cutoff also hides 12 tested catchable errors (A). With warnings enabled, cleanup adds observable output (B). The catchable pipe-size difference is the stipulated D-20 (C).

## Diff inventory

* manifest.toml promotes subprocess to a compiled root, adds mapped _posixsubprocess and a method refusal, removes the shim, omits msvcrt and fcntl. closure.lock.json grows 274 → 275 by the native module. subprocess changes status and path, gets 23 edges and becomes the first importer recorded for threading.
* pipeline/build.py takes library refusals from staging plus lock fallback, excludes program modules. pipeline/l4/frames.py moves the ordinary stop after binding. runtime/src/imports.cpp registers the native helper and removes only subprocess from the hook list, leaving annotationlib, codeop, socket and asyncio. runtime/src/call.cpp exports finalization state.
* runtime/shims/subprocess.py deleted, tools/shim_names.py drops its generation. tools/cpython_names.py and runtime/src/cpython_names.inc add the native names, docs and positional signature.
* pipeline/tests/test_manifest_sweep.py opens the module comparison except D-20 fcntl. pipeline/tests/test_shims.py retires the subprocess rows and checks dir on asyncio.
* targets/closure-summary.json updates status counts and increments. Each file below is targets/closure/NAME.lock.json. Compared the graphs to git show HEAD. Every target already had subprocess. All gain _posixsubprocess (guarded Linux helper, line 106), select and selectors (POSIX I/O at 124–125). Five also gain signal (49) and its _signal implementation. cli_tricky_check already had both. Optional grp and pwd already in graph. Changing first importer of a previously present module adds no module.

|NAME|before|after|also gains signal pair|
|---|---:|---:|---|
|cli_easy_slugs|202|207|yes|
|cli_tricky_check|209|212|no|
|data_easy_sales|236|241|yes|
|data_tricky_toml|223|228|yes|
|service_easy_tokens|231|236|yes|
|service_tricky_markdown|234|239|yes|

New untracked implementation runtime/src/posixsubprocess.cpp transcribes parent validation. Also untracked are C-7-128_subprocess.py and recording, test_subprocess_import.py and its nine input files.

## Actual refusal inventory

There are twelve distinct sites, so twenty different real sites cannot be sampled. Manifest [refused] has gettext.c2py and subprocess.Popen._posix_spawn. [lazy_unsupported] yields exactly the following unsupported_functions in closure.lock.json.

* base64.main
* logging.Logger.__reduce__
* pathlib.Path.as_uri and Path.from_uri
* shutil._make_tarball, _make_zipfile, _unpack_tarfile and _unpack_zipfile
* socket.recv_fds and send_fds

## Test design and reference observations

gen.py generates the native rows. The oracle in reference.py runs only on CPython. It raises a sentinel on the C audit event just after the second keep-fd pass and before PyOS_BeforeFork (Modules/_posixsubprocess.c), so even odd but accepted inputs cannot reach the OS. There is no hook in Bella. E-03 excludes user audit hooks. In particular, "WouldFork" means validation passed, not that any command ran. compare.py runs each selected row independently, including its whole hook trace, and compares status, standard output and standard error. A small test-only exit observer in check.c calls waitpid(-1, ..., WNOHANG) inside the exiting executable. ECHILD rules out both live children and unreaped zombies, though by itself it cannot exclude a previously reaped child. The native source contains no child creation call.

The Clinic header requires 22 positional arguments, truth(2), tuple(3), C ints 6 through 13, truth 14 and 15, pid_t 16 and int 20, zero based. C then checks finalization with preexec, the error pipe lower bound and strict increasing nonnegative int tuple, disables GC for non-None preexec, reads executables by length/index, argv by fast sequence then FS paths with size rechecked before each conversion, env by length/index, cwd by FS path, extra_groups as list, gid then uid. C checks subinterpreters too, unavailable in Bella. A noncallable preexec is not a parent error. The second C tuple pass only reconverts immutable integers. The native implementation has no second allocation of that fd array, no OS signal preparation, no audit event and no subinterpreter check. I did not simulate allocation failure.

api.py independently enumerates every Popen keyword, plus conflicts, invalid handles, paths, env, text streams, wrapper misuse and both routing decisions. Reference event os.posix_spawn comes *after* its inputs have been converted, so spawn error rows were also checked without a hook. routes.py records where pipes, devnull opens and stream wrappers are requested. The reference throws at the audit event to observe the preparation prefix, then runs normal cleanup. A 70 stop skips Python finally and normal atexit shutdown (runtime/src/call.cpp). Popen.__del__ itself returns when _child_created is false.

hosts.sh ran the pin and both evaluators on the surface, shutdown, bad calls, three-pipe spawn and uuid fork. All five outputs matched on both legs. The evaluator routes use real host children. Shutdown on the pin and both evaluators showed atexit with is_finalizing false and ValueError from the deliberately bad error pipe, then cyclic __del__ with is_finalizing true and PythonFinalizationError before the pipe check.

sets.py with each tree's find_program_modules, which omits native/core modules, found os and shutil 159 → 161 (+signal, selectors), tempfile 169 → 171 (same), uuid 171 → 172 (+signal only). The extra graph is reached even through os.popen's local import. uuid already reaches selectors through other dependencies. See old.set and new.set. This is static reachability only.

## Test migration

git show HEAD:pipeline/tests/test_shims.py had constant → subprocess.DEVNULL, module → subprocess.os, subprocess → subprocess.PIPE, dir → dir(subprocess) and popen → subprocess.Popen on reading it. All five old stops lose their assertions and all five operations should now work. The retained dir row now asks for dir(asyncio), a reachable hook. asyncio.run, DefaultEventLoopPolicy, __path__ and Runner through the async test remain. test_manifest_sweep.py also drops dir(subprocess) from KNOWN_MODULES, instead comparing names with a required D-20 exception for fcntl. C-7-128 reads the constants and dir, the surface sweep includes os. test_subprocess_import.py checks the two downstream names, including os.popen on both routes, with stdout cut before 'after', exact stderr and 70. There is no promise that an attribute read still stops.

## Startup and platform checks

compute.py traverses all in-lock destinations from a root. With native/core included, os and shutil each go 201 → 206 and tempfile 220 → 225, adding the same five as cli_easy_slugs via os → subprocess. uuid goes 224 → 227 (+_posixsubprocess, signal, _signal). It already reached selectors and select via socket. The native registry is linked whole, irrespective of Python imports.

I reran Callgrind on val/w79/uid-before and uid-final (one line, import uuid) with recount.sh. 59,771,127 → 59,798,424 instructions (+27,297, 0.046%), 82,121,816 → 83,267,552 bytes. The exact instruction delta varies from w79's. Identical sets of 13 executed compiled Python module bodies (uid-*.modules). Neither ran subprocess, threading, signal or selectors. This does not imply zero startup work for registration.

Same source probes run at import, not build-time constants. _mswindows false via missing msvcrt. _can_fork_exec true from linux not in the unsupported platform set. _USE_POSIX_SPAWN true from os.posix_spawn present and os.confstr CS_GNU_LIBC_VERSION meeting glibc 2.24, subject to _PYTHON_SUBPROCESS_USE_POSIX_SPAWN 0 or 1. _HAVE_POSIX_SPAWN_CLOSEFROM false by absence of that os constant. _CAN_USE_PIDFD_OPEN true via open on self then close (EMFILE/ENFILE also count as supported). _CAN_USE_KQUEUE false from missing select features. No _USE_VFORK. _PIPE_BUF 4096, _MAXIMUM_WAIT_TIMEOUT 86400. No reason for differing flags on this Linux pin under equal module surfaces, environment and syscall permissions. Differences possible for a different exposed os feature set on the same host, changed environment/overrides or differing syscall policy, especially for pidfd_open. The CPython reference's fcntl is a module here.

## Native result

gen.result reports **511 comparisons, zero differences**. gen.rows has the per-case oracle and actual tuples, gen.diff is empty. 510 ordinary rows cover counts 0–25, keywords, all 22 slots, overflow in both directions, success and failure hooks, NUL, bytes/str/path-like parameters, sorted and unsorted tuple cases including subclasses, group list subclasses, mutations by indexing and __fspath__, changes in length vs same-size replacement, non-callable preexec and hook order with GC initially on and off. The remaining run covers the two shutdown calls. 136 rows reached the reference audit event. Every one ended in 70 after the expected hook prefix with exactly

    bella: not implemented: _posixsubprocess.fork_exec (child processes)

The other 374 ordinary runs plus shutdown matched the entire output, including error classes, order and collector observations. ECHILD was required in every run. Example argv0 prints start True, fs True, drop True, RuntimeError None True in both, meaning the receiver dies before the next iteration checks for length change. p17.10 prints index True then TypeError in both, as the gid converter replaces the hook error. Noncall prints start True and reaches the event on the pin, and stops compiled. No Python cleanup is promised on that stop. Compiled shutdown exactly matched gen-shutdown.pin.

The cold new build's emitted bella_mod_subprocess unit at lines 10960–10984 declares the locals, calls rt::bind_here on self plus eleven arguments, then throws the named stop before the frame guard and first body operation. No signal default set or file actions have been constructed. The new staging artefact's refused keys are exactly the two manifest ones. git show HEAD:pipeline/build.py read only the ten lock entries for this lowering. git show HEAD:pipeline/l4/frames.py put the ordinary refusal before binding. In the new code a split entry binds before forwarding and stops at the forwarded body, and a direct entry already has its arguments handed over. With no refusal both old and new insert an empty list in these positions.

## Byte comparison from empty build directories

I used one.py (import os), fresh HEAD and working source directories, with their own empty build directories and no shared compilation caches. Before the later control builds, bytes.py matched units by emitted namespace, ignoring only the cache filename key, comparing file bytes directly and decoded annotation C++ strings from entries. No path, line number or code normalization. bytes.out records **155 unchanged shared Python library units without refusals**, 57 unchanged preludes, 40 unchanged staged units and 8 unchanged nonempty annotation units. cmp also found one-old.cpp and one-new.cpp identical. Two new source units are signal and selectors. Four differing shared units are subprocess (replacement), gettext (one new throw), pathlib and shutil (identical throws moved for their two and four functions). This checks the full shared set for this program, excluding link/registry glue whose inputs changed. It is not a claim about all conceivable programs.

## Python surface and interpreter flags

api.py surface emitted 312 lines. dir (including dunders), __all__, each non-dunder type and all constants and flags agreed except fcntl module → NoneType. cmp of no-fcntl.pin and surface.got was exact with sys.modules['fcntl']=None before the pin's import. This includes SubprocessError, CalledProcessError, TimeoutExpired and CompletedProcess constructors, attributes and alias updates, check_returncode, repr and str parts over success, error, signal and unknown signal and absent, empty and present streams. list2cmdline exercised quotes, tabs, whitespace, backslash runs, empty, bytes, invalid bytes, NUL, Unicode, paths and bad inputs. Runtime override 0/1 flipped the compiled _USE_POSIX_SPAWN to False/True.

options.sh records both helper lists. For this comparison I redirected pycache into scratch and unset PYTHONDONTWRITEBYTECODE to avoid an incidental -B. Each row for the compiled executable printed [] [] (options passed as program arguments, plus the separate environment trial). No correctness judgment.

|pin option|optim|args|
|---|---|---|
|none|[]|['-s', '-P']|
|-O|['-O']|['-O', '-s', '-P']|
|-W error|[]|['-s', '-P', '-Werror']|
|-X utf8|[]|['-s', '-P', '-X', 'utf8']|
|PYTHONWARNINGS=error|[]|['-s', '-P', '-Werror']|

## Call binding

refused.py and compare_more.py ran against current unmodified policy (refused.result). All 12 real sites passed both tests. An unexpected keyword via **mapping raises TypeError, including for bound Logger.__reduce__, Path.as_uri stored and called later and classmethod Path.from_uri. A valid binding stops even inside except BaseException, empty stdout, exit 70 and the precise manifest or lock words. The ten lock messages have the form "bella: not implemented: [P2+] MODULE:QUALNAME is not supported in phase 1 (closure.lock.json unsupported_functions)". For manifest messages see refused.result rows 10 and 11. The tar unpacker accepted keyword-only filter, zip unpacking worked entirely by **mapping, and the archive builders used defaults. Rows 12–13 use functools.partial on c2py and _unpack_tarfile, with a pre-bound filename in the latter. They matched the same bad-call class and the same valid-call stops as direct use. The metadata comparison to the pin matched for all functions tested (module, name, qualname, descriptor binding type, argument counts, positional-only, keyword-only, variadic flags, default types, keyword default names and doc length). This verifies observable samples, not all introspection.

### Supplement to reach twenty distinct functions

No production refusal has *args. To exercise that shape and twenty distinct sites, mode.py varied extends only the scratch build's lowering input by eight ordinary library functions. varied.py rows 14–21 are base64.urlsafe_b64encode, shutil.copytree, base64.b64encode, base64.b64decode, socket.create_connection, gettext.find, pathlib.PurePath.with_name, logging.Logger.log. The last takes both *args and **kwargs. Missing required arguments there and bogus keywords elsewhere gave TypeError as on the pin. All 20 bound calls and two partials reached their exact named 70 stops and metadata agreed (varied.result). A first scratch selection included posixpath.join, which stopped during startup before the test dispatch (extra.result). I replaced that synthetic choice with urlsafe_b64encode. Neither experiment changed the manifest or any tracked file.

## Finding A · Catchable spawn errors hidden by the method boundary

Small reproduction (api.py spawn0, driver labels omitted)

```python
import subprocess as s
try:
    s.Popen(['/bin/true', '\0'], close_fds=False)
except BaseException as e:
    print(type(e).__name__)
```

CPython prints ValueError. Compiled prints no class, exits 70 with

    bella: not implemented: [P2+] subprocess.Popen._posix_spawn (child processes)

The step creates this particular stopping point. HEAD already stopped earlier on reading subprocess.Popen (git show HEAD:runtime/shims/subprocess.py and HEAD:pipeline/tests/test_shims.py). No previously catchable Popen error was lost. This is a cost of the specified cut, a lesser finding under the review criterion. The stop on a valid spawn is expected.

All 12 differences out of 302 api.py rows have this same outcome in Bella. 103 valid preparation paths reached their intended boundary and 187 other errors matched. See api.rows and api.diff. The 12 reference failures were repeated directly with -P -s without the sentinel (spawn.pin). Small variations below all use close_fds=False. T means '/bin/true', default args [T]. Bad's relevant method prints hook and raises ArithmeticError. Neither such hook runs compiled.

|spawn row|change|CPython|
|---:|---|---|
|0|[T, '\0']|ValueError|
|1|[T, None]|TypeError|
|2|[T, Bad()] with __fspath__|hook ArithmeticError|
|3|[T, '\ud800']|UnicodeEncodeError|
|4|[] and executable=T|ValueError|
|5|['/bin/tr\0ue']|ValueError|
|6|env={'a=b':'c'}|ValueError|
|7|env={'x':None}|TypeError|
|8|env={'x':'\0'}|ValueError|
|9|env=[]|AttributeError|
|10|restore_signals=Bad() with __bool__|hook ArithmeticError|
|11|stdout=1 << 90|OverflowError|

Rows 0–9 and 11 need checks inside or below the method, including argument/environment conversion and file actions. Row 10 needs the method's own truth test. On the fork route, validation in _execute_child and the native helper is still reached. Every api.py binary invocation passed the exit child check.

## Observation B · Python runs during unwinding

routes.py installs a Popen subclass to report _child_created from __del__ and lets the base destructor run. It also labels os.pipe, os.open and io.open, reports warning categories with the always filter and registers an exit marker. All 25 routes had the exact expected stderr and status 70, ECHILD and the same preparation prefix as both CPython runs (real command and audit sentinel). routes.result marks every row DIFF because the first comparator required silence after the prefix. prefix.py checks those prefixes and status again and records **all** the remaining output in prefix.out. Do not discard the suffix.

The compiled subclass prints del-empty on both routes, never after or atexit. Base __del__ just returns (line 1306), with no wait, active registration or still-running warning. But each unclosed parent pipe wrapper causes one ResourceWarning under this filter after del-empty. This is visible Python code on the way out. Ordinary pin runs print del-created, after and atexit without those extra warnings. A reference sentinel exception takes the Python cleanup path and leaves del-empty without the stream warnings. The uncatchable stop bypasses those Python handlers, and releasing references during unwinding still runs destructors. HEAD stopped at the shim before creating a Popen or its pipes. This is new exposure of teardown effects at an allowed stop, not an incorrect catchable answer.

Minimal confirmation of B, without subclass or open/pipe tracing (warn.py)

```python
import subprocess as s, warnings
def show(message, category, *a, **kw):
    print(category.__name__, flush=True)
warnings.showwarning = show
warnings.simplefilter('always')
s.Popen(['/bin/true'], stdout=s.PIPE).communicate()
print('after')
```

Pin prints after. Compiled prints ResourceWarning then the named fork stop and exits 70. Adding close_fds=False gives after on the pin, ResourceWarning then the spawn stop and 70 compiled. ECHILD on each compiled exit. These warnings are normally hidden. This confirms extra output even without a Popen subclass.

### Route selection and work done

On this host use ['/bin/true'] with close_fds=False to select spawn. Shell wrappers select /bin/sh. os.path.dirname must be nonempty, no preexec, no pass_fds, no cwd, relevant child endpoints absent or above standard streams, no new session, process_group default, no user/group/extra groups, negative umask. Default close_fds=True forces fork here because CLOSEFROM is absent. A bare executable name also forces fork without shell. The subclass sets close_fds=False for spawn, necessary for helpers without such a keyword. Fork rows use natural defaults except warn. Both routes run _cleanup, make the wait lock, validate settings and prepare requested streams before dispatch. Spawn stops after binding. Fork additionally opens an error pipe, constructs the environment bytes and executable search list and sorted keep tuple and does C conversions. No successful child-side endpoint handoff or parent readback occurs.

|Calls, both branches|Before dispatch, excluding fork's extra error pipe|ResourceWarning count on stop with always|
|---|---|---:|
|Popen, run, call, check_call with inherited streams|no pipe, no file open|0|
|check_output|one stdout pipe, one binary wrapper|1|
|getoutput, getstatusoutput, os.popen|one stdout pipe and wrap, text mode. First two merge stderr|1|
|uuid._get_command_stdout and _find_mac_near_keyword with /bin/true|one stdout pipe, devnull open for stderr, one wrap. uuid chooses LC_ALL=C|1|
|Popen with three PIPEs|three pipes then three wrappers|3|
|Popen with stdin and stderr DEVNULL|one shared devnull open|0|
|warn (fork only)|pass_fds overrides close_fds with RuntimeWarning, stdout pipe and wrap, RuntimeWarning for binary line buffering|1|

## Observation C · Catchable difference covered by D-20

Minimal case from edges.py misc

```python
import subprocess as s, errno
try:
    s.Popen([], stdout=s.PIPE, pipesize=1 << 28)
except Exception as e:
    print(type(e).__name__, errno.errorcode.get(getattr(e, 'errno', None)))
```

Pin here prints PermissionError EPERM. Bella prints IndexError None. CPython attempts F_SETPIPE_SZ before indexing the empty argument list. Without fcntl it skips resizing and hits the same IndexError. The permission result can depend on the host. With 1 << 100 instead, the pin records a DeprecationWarning then IndexError, Bella just IndexError. misc.nofcntl and misc.got agree byte for byte. Newly observable in this step because the old shim stopped on Popen. This is the stipulated difference. The separate 91-line edges.py native probe (including native names, bound builtin metadata, exceptional special methods, length overflow, int and bytes subclasses and finalization order) matched in full.

## Cold measurement and import effects

On this shared host, single run of one.py (import os), BELLA_ORACLE=off, 14 jobs, no preseeded caches, same filename and directory for input. From creation of build/compiled to completed output copy, excluding slot wait, rounded to the second. HEAD 26m03s and 76,161,456 bytes. Working tree 23m01s and 77,641,856 bytes (+1,480,400). Whole command including wait 32m17s and 28m52s (legacy.log and new.log). Aggregate user CPU 113m53s and 113m31s. Parallel load makes wall time noisy. No speedup conclusion. Differential probes use a separate hot copy with existing keyed cache files available for reading via scratch symlinks.

imports.py starts with os and sys, then imports uuid, shutil and tempfile. Only _signal is loaded among the seven watched names up to then. Importing subprocess now loads signal, select, selectors, _posixsubprocess and threading. flags.py records a real pidfd_open then close then confstr, no os.open or _signal.signal call. The transient pidfd is a kernel handle. No signal handler installation observed. The library imports threading, which creates _active_limbo_lock via RLock at threading.py:998 and the main thread at 1694 with a started Event using a Condition and Lock. The _thread.allocate_lock wrapper did not see those constructor calls (Lock aliases _LockType). No new OS thread. imports.before and imports.got confirm that HEAD loaded only the shim at this point, with no change in these other watched modules. They agree at every earlier checkpoint.

Fresh binary Callgrind repeat (counts.own) gave 49,431,108 → 49,467,776 instructions (+36,668) with identical sets of ten executed module bodies in one-{old,new}.modules.

## Finding D · A previously catchable error in gettext now stops

```python
import gettext
try:
    gettext.c2py(None)
except BaseException as e:
    print(type(e).__name__)
```

CPython and control-old gettext print TypeError (the body first calls len). control-hot gettext prints no class and exits 70 with

    bella: not implemented: [P2+] gettext: a catalogue's Plural-Forms header is compiled with exec at runtime (decision S-4, docs/staging.md)

New in this step. This call binds correctly. It follows the new uniform policy and the existing [refused] declaration, but moves the effective compiled cutoff earlier than the dynamic exec. The review should count that loss of catchable body checks separately from the intended improvement for malformed calls.

### Controls

control.py path calling pathlib.Path('/').as_uri(1) shows the opposite, intended change. Pin and current print TypeError. HEAD exited 70 at the Path.as_uri refusal. Full docstrings, positional and keyword defaults, code argument counts and variadic flags for all eleven pre-existing functions compare exactly across pin, HEAD and current (control.pin, control.before, control.got). For hooks the program prints membership of _bella in vars of subprocess, socket and asyncio. CPython False False False, HEAD True True True, current False True True. The extra socket hook predates this step. HEAD stops at subprocess.PIPE, current prints -1. Both compiled versions still stop at dir(asyncio) with exit 70 and its exact async milestone words.

## Scratch-only spawn experiment

The earlier child source had been removed. I recreated the nine observations in child.py, tested the pin, then used mode.py scratch in a separate build process to filter out only subprocess:Popen._posix_spawn from the compiler's refusal list. The native fork cutoff stays in place. Only child-hotscratch has this relaxation. All nine with close_fds=False and absolute paths agreed (child.pin vs child.got, timeout per case). reap.py rechecked complete stdout, stderr and status with and without the waitpid observer (reaped). All children were reaped.

* Echo returned CompletedProcess with exit 0, stdout b'x\n', empty stderr. True returned 0.
* Captured input round trip through cat matched 98,304 bytes. communicate returned b'hello\n' and empty stderr, exit 0.
* Timed wait raised TimeoutExpired, then returned 0 after closing stdin.
* send_signal(SIGTERM), terminate and kill yielded -15, -15 and -9.
* Dropping a live process produced one ResourceWarning and one active entry. After closing stdin, wait returned 0 and _cleanup left zero active entries.

This is evidence about the experimental spawn path only. No such child is expected at either production stop.

## Findings in order of importance

1. **D, loss of a formerly catchable TypeError.** gettext.c2py(None) now stops, as the uniform policy specifies. This is the one demonstrated reduction of existing compiled behavior.
2. **A, spawn validation after the cutoff.** Twelve tested catchable failures are hidden, including two omitted user callbacks. These were unreachable even earlier on HEAD. Valid spawn and fork stops are not findings.
3. **B, teardown output.** A visible ResourceWarning per parent pipe stream under an always filter, with possible user warning handler execution even though Python atexit does not run. The ordinary Popen destructor does not raise.
4. **C, registered difference.** With fcntl present, pipe sizing can change the first catchable exception or issue an additional warning. The no-fcntl pin matches Bella.

No evidence of a child in a production stop or an unregistered difference returning a value or catchable exception. No tracked edits or Git state operations.

## Limits

Only 12 real sites exist. The remaining eight are synthetic policy extensions. I compared the shared units of the one-line os build and inspected the six target graphs, without rebuilding all six targets. The two evaluators ran selected host probes, not every generated row. The sweeps cover the identified Linux branches and many interaction cases, not every possible callback, environmental error, syscall or out-of-memory failure. No subinterpreters, other platforms, exhaustive codec availability, full CI, network or real fork-backend experiment. The child check is an exit observation plus source inspection, not syscall tracing. Build times are single measurements with concurrent workloads.
