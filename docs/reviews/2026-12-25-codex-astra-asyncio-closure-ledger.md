# Asyncio on the Linux pin

Worker 70, tree `1f5a69f`, CPython 3.15.2. A ledger by a codex session, with the changes to `tools/closure.py` it describes (committed with it; the committed locks do not change). Its scratch manifests, locks and probes (`val/w70/`) stay with the session.

The three lifted shims lead to **64 additional names and 165 diagnostics** with the original scanner. Six names fall out under the Linux proof. The first asyncio slice adds 43 names. The proposal that preserves all three pool bindings adds 63. These are closure checks. Only the small logging/import program was built.

All paths below are repository relative or start at the pinned Lib or Modules directory. Run `bash val/w70/replay.sh` to regenerate the scratch manifests, inventories and site index with the current tool. `before.json` preserves the original tool's result for raw.toml. No experimental manifest is the build manifest.

## Cost and scope

| Scratch lock | Roots | Total | New | Errors | New Python sources / lines | New C mappings / main C lines | New pool shims |
|---|---:|---:|---:|---:|---:|---:|---:|
| committed | 72 | 264 | 0 | 0 | 0 | 0 | 0 |
| before, original scanner, three lifted | 73 | 328 | 64 | 165 | open | open | 0 |
| raw, same input after scanner changes | 73 | 323 | 59 | 160 | open | open | 0 |
| linux, reviewed subprocess omissions | 73 | 322 | 58 | 157 | open | open | 0 |
| futures, just the eager dependencies of concurrent.futures | 73 | 288 | 24 | 107 | open | open | 0 |
| minimal, that import plus three stops on force | 73 | 271 | 7 | 0 | 3 / 759 | 1 / 1,687 | 3 |
| first, import and zero sleep | 73 | 307 | 43 | 0 | 37 / 19,125 | 6 / 27,377 | 3 |
| full, one thread including pool binding effects | 73 | 327 | 63 | 0 | 54 / 27,658 | 12 / 43,144 | 0 |

Counts use physical lines including comments, one main C translation unit per mapping. Add 799 for the semaphore file in full. Headers, libraries, changes to existing mapped modules, generated code and the language implementation are outside those totals. The Python count includes three **replacements** in first and full. In full, 51 new Python modules plus 12 new mappings give the 63. All 54 source texts passed library lower_file, L2 conversion, lifetimes and wf2 (lower.out). That is the case for compiling their source unchanged once facilities exist. frontend.py:2904–2920 currently classifies async defs and skips their bodies. There is no evidence here of a successful C++ port of those texts.

The price counts stops by specific boundary. A stopped import or a function in `[lazy_unsupported]` is one each. A runtime stop is counted once per named operation below, even when many APIs lead there. An unimplemented method anywhere else must still stop by its own name. The counts describe this proposal's cuts across the dependency graph, not the number of unimplemented public methods.

* **Full** has 19 new whole-function stops in full.json (listed below), removes one old stop on logging.Logger.__reduce__, and proposes six operational boundaries S1–S6. Total 25 new, 24 net. There are five open questions Q1–Q5.
* **First** has two whole-function stops (socket.send_fds and recv_fds), three import stops (process, thread and interpreter on force), plus S1–S4. Total nine new. S1 covers direct thread start and shutdown even when no pool binding has been forced. No process pool or subinterpreter can be loaded in this cut. The questions affecting this slice are Q1, Q2, Q4 and Q5. Only the observed zero-sleep path is priced for implementation inside the mapped APIs. Stop on any other unimplemented primitive after its own argument checks. The new shim rows are inventory placeholders for future native stops. No such shims were implemented.
* **Minimal** has only the three import stops in addition to the current inventory. It is the smallest change tried that keeps the pinned eager modules and charges each distinct first-use module. No Python source is replaced in this experiment.

### Reconciliation

The raw experiment appends asyncio to the normal roots and moves asyncio, socket and subprocess from shim to compiled. No old modules disappear. The generator compares every original module's outgoing edges, hence all old roots, with before and full except the three replaced bodies. It checks the diagnostic numbering against the module delta. See the site index for the 64 required-module errors, 15 optional pairs, 84 function-site errors and two computed sites. Multiple imports of an optional target by one owner have one diagnostic. Dotted imports produce separate parent diagnostics. A missing declaration can produce errors even when the observation or a different edge has already reached the module.

After guarding the relative stars, the five removed names are asyncio.windows_events, asyncio.proactor_events, asyncio.windows_utils, _overlapped and msvcrt. _winapi is still required by subprocess. For linux.toml, declaring msvcrt and fcntl for subprocess removes that last requirement and two optional diagnostics. The surviving optional _winapi diagnostic in multiprocessing.connection is real. First-reach explanations change too. For raw, unix_events is eager at 48, base_subprocess and selector_events now come from unix_events:17,23. For linux, select and selectors become eager at subprocess:124,125. These do not introduce new targets. The full trial resolves the remaining 157, adding four native modules absent even from the raw reached set (_queue, _pickle, _multiprocessing, fcntl) and multiprocessing.synchronize. Logging's old lazy refusal for pickle and pathlib._os's omission of fcntl must then be removed. The two pickle reviews bind no fixed extra targets. Old unrelated policies are retained.

### Routes used throughout the index

* **A** is the actual `import asyncio` path in sleep.out and asyncio.out. Membership is observed even for the three optional ssl sites, the _asyncio imports and _interpreters. fcntl is present in plain CPython. The tool blocks it globally in the raw observation because pathlib._os already omits it. The language modules may already be loaded. A module-level edge runs on entering its importer unless the row gives a guard. Function rows additionally require the named call.
* **T**, **P**, **I** start at A → concurrent.futures, then a read or from-import of ThreadPoolExecutor, ProcessPoolExecutor or InterpreterPoolExecutor respectively. See pin.out for the three independent deltas and the star import. I also imports the thread module. P loads multiprocessing, context, process, reduction, array, pickle, _compat_pickle, _pickle, connection, util, queues and _multiprocessing. `__mp_main__` is an alias of the main module (multiprocessing/__init__.py), not another source. P constructor means ProcessPoolExecutor.__init__ → _check_system_limits, before validation of max_workers. No construction is needed for P itself.
* **W** is unreachable from this package on the unchanged pin by `sys.platform == 'win32'` at asyncio/__init__.py:44 and events.py:794. windows_events.py:5 and windows_utils.py:5 also raise ImportError on `sys.platform != 'win32'` before their Windows imports. The package does not select proactor_events here. A direct, separate import of proactor_events is outside the root set. Rows with W importers do not make a shared target Windows-only.
* **probe** means the import attempt itself is reachable. Linux has no msvcrt, _winapi or _overlapped. In multiprocessing/connection.py:28–35 the successful _multiprocessing import precedes the failed _winapi at 30. The from-import at 31 cannot follow that failure. Linux takes the handler without re-raising. The other _winapi attempts in old modules have their own policies.

### Guard proof and limits

Section 7's rules already cover simple comparisons over manifest facts, aliases, boolean combinations, startswith/endswith, builtin membership and __name__. _ModuleEnv follows statement order, using only stable bindings in deferred scopes. A parameter or uncertain assignment hides a fact. False bodies are recorded dead and true guards preserve the surrounding class. A nonconstant branch remains guarded or lazy. Static first-use edges remain required. Dynamic observations supplement this inventory. They do not prove an unobserved branch dead. Computed sites still need individual reviews. An unsupported function stops on entry even if one of its possible paths avoids the import.

Before this change _star_exports knew only absolute builtins. A relative star erased the public binding of sys at the first import in asyncio/__init__.py. The new proof is confined to the installed asyncio initializer. It reads sibling ASTs without executing the modules. Each of the 17 stars at 8–24 exports a literal tuple, with a possible literal extension in streams:11–12 on `hasattr(socket, 'AF_UNIX')`. Even their union excludes sys. An unrecognised export expression loses the proof. Other relative stars remain conservative. The Linux else at 48 is live. No new tuple/set or ordering comparisons are needed. For example subprocess:78, `sys.platform not in {"emscripten", "wasi", "ios", "tvos", "watchos"}`, is true here, but _can_fork_exec stays unknown to the scanner. Its required import at 106 stays in. Existing guards already reject multiprocessing/context.py:364, reduction.py:69,235, connection.py:1215 and ssl.py:258. No new version check is needed by these imports. The Linux facts measured were linux, posix and cpython.

The new implementation-name fact is opt-in. The committed manifest has no such key. A comparison like `sys.implementation.name == 'pypy'` can be ruled out with the cpython pin, whereas equality with cpython or bella keeps both arms under D-16. No runtime difference is decided here. Attribute stores, deletes, literal setattr/delattr and direct dictionary writes invalidate corresponding platform facts conservatively across the file. A dynamic setter on an imported module loses the facts. An unrelated setter like _colorize's assignment on NoColors does not invalidate sys.platform.

A bare unguarded import as the only try statement, with one ImportError or ModuleNotFoundError handler and a reviewed omission for that importer, cannot run its else under the manifest lookup. Keep the optional edge, handler and finally. Only a simple boolean or None assignment with no exception target or finally is propagated as a flag. Thus subprocess:70–75 sets _mswindows false and skips 81–82. With no omission even a missing module is insufficient proof. The same mechanism would handle _interpreters = None, but doing so on this pin would change __all__. No trial omits it. Possible cache injection inside the module disables that inference. These are source-local proofs using section 7's fixed platform and D-20 lookup assumptions. Q5 records the limit on program-wide claims.

## What each part needs

### Language support already in the lock

`types` supplies CoroutineType, GeneratorType, GenericAlias and the `types.coroutine` decorator. The latter must mark the generator for __sleep0 (asyncio/tasks.py:698–713). `inspect.isawaitable` is used by Runner.run and task operations. Keep coroutine function and object tests distinct. asyncio/coroutines.py also caches positive types and uses collections.abc.Coroutine. collections/__init__.py:29–33 installs _collections_abc under collections.abc. The identity test on CPython returned True. The existing shim at runtime/shims/_collections_abc.py:94–100 gets coroutine and async generator types from _types. Check those identities against the future native frames. No new import for these names. Keep the existing annotationlib and codeop shims. Definitions in the admitted sources still require the emitter, async generator hooks and await machinery.

### Selectors, sockets and the run slice

`sleep.py` records 116 additions during import and none during `asyncio.run(main())` with only `await asyncio.sleep(0)`. Of the 116, 41 lack a current lock entry, including fcntl. First retains its D-20 policy. The 40 remaining new entries plus the three reserved first-use targets give 43. Constructors and C-to-C calls can be invisible to c_call. These are source obligations as well as profile observations.

1. Import all A Python bodies and native names in the index. selectors.py:568–603 checks availability by constructing and closing epoll. A missing kqueue or devpoll matters. On this run epoll won. Preserve failures and fallback selection. selector_events.py:33–40 probes sendmsg and os.sysconf. unix_events.py:1012–1021 probes pidfd_open on the current pid and closes the fd. A successful self-probe says nothing about attaching a child.
2. runners.py:66–154,170–205 and events.py:790–804 create the policy, loop and context. Construct the Unix selector and real nonblocking socket pair (selector_events.py:59–153). Wrap detached fds in socket.socket, register the reader, set up wakeup and preserve OS errors and cleanup. Read monotonic resolution. Install and restore the main thread's SIGINT handler where eligible. The main thread, thread-local state, locks, hooks, contextvars, signal, posix and time are existing facilities with new callers.
3. base_events.py:641–724,1990–2074 sets the running loop and asyncgen hooks, polls with a ready queue, and runs its snapshot in the captured context. Task steps into the coroutine, __sleep0 yields None, the next turn resumes it. It needs no timer or executor. The task completes, runs callbacks and stops the loop. Count the Task's inherited Future state, get_loop, add/remove_done_callback, done, cancelled, exception and result. Runner.close enumerates outstanding tasks, runs shutdown_asyncgens and shutdown_default_executor in fresh tasks, restores hooks/policy, removes the reader and closes both sockets and selector. The no-default path returns before Thread.start. Pin calls are in sleep.out. This covers the happy path. Unsupported exceptional paths must stop by name until implemented.

| New mapping and C file under Modules | Calls and objects needed at import or for zero sleep | Additional one-thread work |
|---|---|---|
| select, selectmodule.c | select function and poll/epoll types and flags, PIPE_BUF, error, epoll(), register, poll, unregister, close | select.select, poll constructor/register/modify/unregister/poll, epoll.modify/fileno/fromfd, closed, context management, timeout conversion, EINTR retry and fd ownership |
| _socket, socketmodule.c | Linux exported constants for enum conversion and error types, subclassable socket including sendmsg/recvmsg availability, socketpair, socket construction from fd, detach, fileno, setblocking, close | self-pipe send/recv, get/settimeout, getblocking, get/setdefaulttimeout, dup, close, bind/listen/_accept/connect/connect_ex, getsockname/getpeername, get/setsockopt, recv_into, recvfrom, recvfrom_into, send, sendall, sendto, sendmsg, recvmsg, shutdown, CMSG_LEN, inet_pton/ntop, inet_aton/ntoa, getaddrinfo/getnameinfo, gethostname/gethostbyaddr, timeout/error translation and buffer handoff |
| _asyncio, _asynciomodule.c | all published names in the cycle below, Task/Future layout and stepping, TaskStepMethWrapper, running loop access, current task and traversal, completion and shutdown | FutureIter, callbacks/wakeup, cancellation, eager and ordinary tasks and registries, waiters, awaited-by tracking, exception state, finalization and context switching |
| _ssl, _ssl.c | constants and exports at ssl.py:103–150,160–170, _SSLContext base and descriptors, SSLSession, MemoryBIO, SSL exceptions, txt2obj actively called for both Purpose OIDs at 408–434, nid2obj, RAND_status, RAND_add, RAND_bytes, get_sigalgs bound | keep SSLSocket and SSLContext identity and argument checks, stop S4 at TLS. Full TLS would add get_default_verify_paths, BIOs, wrap_bio, handshake, read/write, unwrap, verification and certificate operations |
| _posixsubprocess, _posixsubprocess.c | bind fork_exec at subprocess:106 | S3 below. No child is needed for startup |
| _interpreters, _interpretersmodule.c | module presence and truth at concurrent/futures:41–47 | InterpreterError, InterpreterNotFoundError, NotShareableError, is_shareable and WHENCE constants at concurrent/interpreters:8,110–115. Preserve get_current/get_main/list_all if exposed, S6 for creation |
| _queue, _queuemodule.c | beyond first | bind Empty and SimpleQueue at queue.py:9,25. ThreadPoolExecutor constructs it and uses put, get, get_nowait, including shutdown. Keep put_nowait, empty, qsize, reentrancy, weakrefs and timeout checks |
| _interpqueues, _interpqueuesmodule.c | beyond first | QueueError, QueueNotFoundError and _register_heap_types(Queue, QueueEmpty, QueueFull) at concurrent/interpreters/_queues.py:289 run before any interpreter worker. Actual cross-interpreter queue operations require later create/bind/release/put/get/list_all |
| _multiprocessing, _multiprocessing/multiprocessing.c and semaphore.c | beyond first | module presence on connection import. SemLock, SEM_VALUE_MAX, sem_unlink in synchronize:17,26,39. The closesocket/send/recv branch in connection is Windows-only |
| _pickle, _pickle.c | beyond first | PickleBuffer, PickleError, PicklingError, UnpicklingError, subclassable Pickler, Unpickler and dump/dumps/load/loads at pickle:41,1919–1929. ForkingPickler needs dispatch and registration. C serialization is additional work beyond import |
| array, arraymodule.c | beyond first | reduction:140 and socket:572,586. array('i', fds), integer conversion and native buffers, itemsize, frombytes, tobytes, length and iteration for SCM_RIGHTS |
| fcntl, fcntlmodule.c | D-20 in first | fcntl with F_SETPIPE_SZ in subprocess:1903–1933. Reopen pathlib._os's FICLONE path including ioctl and errno fallback when mapping it |

For low-level I/O follow socket.py and selectors.py directly. socket._sendfile_zerocopy:357 imports selectors when called. The fd helpers are defined when their respective socket methods exist, as they do on Linux. They import array before making the ancillary call. Full keeps them, first refuses them on entry. For TCP and Unix sockets keep the native address checks, partial I/O, noninheritability and close rules. No network test was run.

### Lazy binding and futures

Section 3's Imports row, sections 7 and 8, D-18 and E-04 require normal lazy timing, visible proxies, and errors at use. They do not allow eager initialization to make the closure easier. The frontend at pipeline/l1/frontend.py:1568–1667 selects lazy/eager/default from is_lazy and scope, expands import_name and import_from, and rejects illegal scopes and lazy stars. eval1.py:344–381 chooses __lazy_import__ and reifies namespace loads through annotate_rt. eval2.py:1413–1415 delegates import_name to eval1. runtime/src/imports.cpp:1941–1946,2319 onward is the compiled import path. tools/closure.py independently charges every first-use target, including implicit __lazy_modules__ imports.

The pin has **no module __getattr__ in concurrent.futures**. It has __dir__ at 50–51. The three lazy-from statements are at 20,21,46. _base is eager at 8. _interpreters is tried at 41. On success it controls both the third proxy and the export list. asyncio/__init__.py:51 has a different __getattr__ for deprecated policies.

`bash val/w70/probes.sh` runs each mode in a new interpreter. pin.out, l1.out and l2.out retain the full observations. Both evaluators use program mode with host stdlib. Their transcripts agree with each other. Startup and first-use module deltas differ from bare CPython because the evaluator has already loaded modules. Compare `vars`, `dir`, identities, error classes and the three-module setter delta directly. The separate lazy.py program places the PEP 810 statement in the evaluated code itself. Its initial proxy, failed force, retry and identity observations matched exactly across the three engines. No Bella C++ accelerator was used.

* The package import exposes three lazy_import values through vars. dir lists all three without forcing any. Future construction, set_result(42), done and result leave them unchanged and add no module. This path needs the locked logging and threading stack, _base, both packages and _interpreters. No queue, worker or pool implementation runs.
* A from-import of ThreadPoolExecutor and a first attribute read each put the same class in the dictionary. The next read is identical. Reading ProcessPoolExecutor forces P alone. Reading InterpreterPoolExecutor loads the thread submodule too, but the ThreadPoolExecutor **binding** remains lazy. A star import resolves all three. See the independent T/P/I deltas.
* With sys.modules[thread] set to None, two successive reads raise ModuleNotFoundError with name concurrent.futures.thread, cause ImportError, leaving the same proxy installed. Removing the blocker permits a successful retry. The probe keeps the proxy in a list because loading a global holding the proxy itself can force it.
* BaseEventLoop.set_default_executor(object()) at base_events.py:905–908 first resolves the second operand of isinstance. It raises TypeError after adding concurrent.futures.thread, queue and _queue. thread.py:17–44 creates a weak dictionary and shutdown lock and registers its threading exit and fork hooks. No submit is involved. Stopping at a fake binding or taking an early negative type branch would miss these effects. The first slice explicitly stops on this force. Full needs the real class. A no-worker bridge such as wrap_future also needs the real _base.Future.

The compiled probe imports.py printed `logging concurrent.futures` on the pin and under both evaluators. The built program exited 70 at `bella: not implemented: importing 'concurrent' (the standard library: step 3b)`. imports-w70.cpp:29–31,46–49 first imports and stores logging, then requests concurrent.futures. Parent resolution needs concurrent, a standard library name absent from the registry. runtime/src/imports.cpp:478–489 refuses that lookup. There is no evidence of _base executing. futures.toml adds the three Python modules and maps _interpreters. This covers the eager import but leaves 107 errors through the first-use edges. minimal.toml also reserves three named stops and closes. Only the tool ran on those scratch manifests. A real port must provide the mapped module and stops, compile the sources and update the registry. An entry alone cannot make that binary work.

### Validation and stops

1. **S1** stops the actual thread start (`_thread.start_joinable_thread` via threading.py:1112–1142). In run_in_executor:889–903 honor overrides, closed loop, debug callback and default-shutdown checks first. A supplied executor gets its own submit. The default pool validates worker count and initializer, creates queue and locks, then checks broken/shutdown/interpreter-shutdown, creates Future and work item, enqueues, checks for idle capacity and calls Thread.start at thread.py:199–238. Keep thread initialization and duplicate-start errors. shutdown_default_executor:600–612 returns with no default, otherwise starts the joining thread. to_thread copies context before delegation. Do not stop call_soon_threadsafe merely because of its name.
2. **S2** stops the subprocess posix_spawn branch at Popen._posix_spawn before the OS call, even on a runtime with posix_spawn. **S3** stops _posixsubprocess.fork_exec before creating a child. subprocess_shell/exec:1759–1827 check shell command type where applicable, universal_newlines, shell direction, bufsize, text, encoding and errors, then call the protocol factory. Preserve Popen's buffer, pipesize, text, fd, platform option, user/group, path and argument validation and pipe setup. _execute_child:1992–2089 normalizes argv and shell, audits and chooses the spawn path. Preserve file actions on the spawn branch and the error pipe, environment key validation and descriptor conversion on the fork branch before the corresponding stop. Never spawn and then discover the threaded watcher at unix_events.py:939. The pidfd watcher also attaches after Popen.
3. **S4** stops the first request for a native TLS operation, normally _SSLContext.__new__ for a fresh context. Keep argument binding, protocol and enum checks. For an existing context preserve transport/context type checks, server_hostname and client/server option validation, socket conflicts, positive handshake/shutdown timeouts and the earlier protocol setup. Stop at the first unavailable BIO/context operation (sslproto.py:281–330) before any unimplemented handshake. start_tls:1336–1364 checks ssl availability, SSLContext and transport compatibility before the protocol. Its server-side streams import at 1362 is reachable on the pin after that setup. Plaintext checks still inspect ssl.SSLSocket. Never silently disable encryption.
4. **S5** stops ProcessPoolExecutor.__init__ before allocating its worker communication machinery (process.py:770–842). Keep _check_system_limits, sysconf, positive max_workers, context selection, initializer and max_tasks_per_child type/range/start-method compatibility first. On the pin max_workers=0 loaded synchronize before ValueError. **S6** stops _interpreters.create at the interpreter operation, after argument checks. InterpreterPoolExecutor normally reaches S1 before its worker can initialize. Direct interpreter creation must also have a named boundary.

The 19 additional full `[lazy_unsupported]` refusals are ordinary functions stopped on every path after call binding, per section 7. These are outside the one-thread asyncio paths. They are counted separately from the six runtime operations.

* multiprocessing.connection has XmlListener.accept and XmlClient (xmlrpc serialization). multiprocessing.reduction has DupFd (resource_sharer when there is no spawning popen and HAVE_SEND_HANDLE is true).
* multiprocessing.context has BaseContext.Manager, Pool, RawValue, RawArray, Value, Array, freeze_support, set_executable, set_forkserver_preload, and ForkProcess, SpawnProcess and ForkServerProcess's _Popen (12). The corresponding context methods in the site table are directly callable via multiprocessing or get_context. _Popen is selected by the start method. freeze_support:154–156 additionally needs getattr(sys, 'frozen', False) and the spawn/None check. Stock invocation skips it. This guard can change. _get_platform_default_context:346–352 can import util when descriptor passing is available off Darwin. Keep that import.
* multiprocessing.synchronize adds SemLock.__init__ and _cleanup (resource_tracker:78,85 in synchronize.py), and Barrier.__init__ (heap:381). The earlier context methods import this module even though a later call may stop. multiprocessing.util._cleanup_tests imports test at 601, absent on this installation, so 607 and 611 cannot run normally. Keep the function out. BaseProcess._bootstrap, _after_fork and _ParentProcess methods have child paths or can be called directly. AuthenticationString.__reduce__ reads the spawning context, Queue.__init__ needs synchronize, and util.spawnv_passfds reaches S3 after fd normalization. These targets are already admitted. A child bootstrap reaches the child internals on the pin, but the proposal stops before a child can execute. The rows for parents at the same lines are requirements of those same calls.

Resolver and sendfile paths can reach S1. Direct loop.getaddrinfo and getnameinfo delegate even numeric inputs. _ensure_resolved and _ipaddr_info:102–157,1520–1537 can bypass delegation for suitable literals, numeric ports, compatible family, protocol and stream/datagram type. Scoped names, services, wildcard hosts and nonliteral names may need the executor. Check both local and remote addresses. A server may iterate a bytes argument instead of treating it as one host. Preserve supplied sockets, native sendfile success and fallback=False errors. Fallback readinto needs the executor. Q3 covers IDNA.

## Native cycle

`cycle.py` profiles importlib's _find_and_load calls/returns with sys.modules snapshots, without changing either library. An asterisk after a module means __spec__._initializing. Full transcripts in asyncio.out and _asyncio.out include dependency requests outside the package. A cache hit can bypass that Python frame. For the cached reads in particular use Modules/_asynciomodule.c:4279–4356 and the Python sites below. This is the nesting for new asyncio-family loads, with the asyncio. prefix elided on submodules. A closing parenthesis returns to the importer.

```text
asyncio first
  asyncio(
    base_events(
      constants, coroutines,
      events(format_helpers, _asyncio(base_futures, exceptions, base_tasks)),
      futures, protocols, sslproto(transports, log),
      staggered(locks(mixins), tasks(queues, timeouts)), trsock),
    graph, runners, streams, subprocess, taskgroups, threads,
    unix_events(base_subprocess, selector_events))

_asyncio first
  _asyncio(
    asyncio(
      base_events(
        constants, coroutines,
        events(format_helpers), exceptions, futures(base_futures),
        protocols, sslproto(transports, log),
        staggered(locks(mixins), tasks(base_tasks, queues, timeouts)), trsock),
      graph, runners, streams, subprocess, taskgroups, threads,
      unix_events(base_subprocess, selector_events)))
```

1. C module_exec:4380–4413 has the module methods and creates TaskStepMethWrapper, FutureIter, Future and Task in that order. Task derives from the native Future. It publishes Future then Task before module_init. The first two are implementation types. In the native-first trace, entry to asyncio already sees the initializing _asyncio holding Future, Task, get_event_loop and _enter_task.
2. module_init imports asyncio. In the package-first order both asyncio and events are already in sys.modules and unfinished. asyncio has **no events attribute yet**. events has _get_event_loop_policy, but no _c_get_event_loop. In native-first order this import instead runs the entire package before returning. Its four _asyncio import sites must see the same partially initialized module. No second native module, fallback type or provisional factory can stand in for it.
3. After the package import C creates the coroutine type cache and context keyword tuple. It imports the following modules and caches attributes in order. events._get_event_loop_policy, base_futures._future_repr, exceptions.InvalidStateError and CancelledError, base_tasks._task_repr, _task_get_stack, _task_print_stack, coroutines.iscoroutine, traceback.extract_stack, weakref.WeakSet. The first five modules are qualified with asyncio. Then it constructs the non-native weak and eager task sets and sets debug offsets. In the package-first order the base_futures, exceptions and base_tasks loads happen here. Use the module returned by the qualified import, including for the unfinished events. Waiting for the parent attribute would deadlock or fail.
4. events.py:850–880 keeps the Python variants, imports _get_running_loop, _set_running_loop, get_running_loop and get_event_loop, saves their C aliases and registers the fork callback on Linux. futures.py:473–482 binds Future and _CFuture plus future_add_to_awaited_by and future_discard_from_awaited_by. tasks.py:56,386–395 keeps _PyTask based on _PyFuture and binds Task and _CTask. At 1069 eager_task_factory captures the final Task. At 1139–1153 it imports _register_task, _register_eager_task, _unregister_task, _unregister_eager_task, _enter_task, _leave_task, _swap_current_task, current_task and all_tasks and saves the C aliases. In native-first these steps occur **inside** step 2. In package-first the events import resumes after step 3. All three alias checks and the factory closure identity passed both ways.
5. Bella registers native fillers at runtime/src/imports.cpp:788–789. _io's fill_in_python at 1457 and math's import_module_level at 1529 show how a filler can reach other code. runtime/src/datetime.cpp:658–662,1352–1355 uses import_module_level and getattr for Python helpers such as _strptime. Those patterns alone do not handle this cycle. native_module_create invokes n.fill at imports.cpp:1761 while i_bella_create_builtin:1773–1794 is still creating it. runtime/prelude/bootstrap.py:405–432 inserts the module and cleans up errors around exec_module only **after creation**. Its BuiltinImporter:460–466 and runtime/prelude/_imp.py:199 currently assume execution has nothing left to do. Separate native publication from the recursive imports. Run the latter during execution once the module is cached, preserve the original error and remove the failed entry, and test the handed flag, retained caches and retry against E-04. Do not initialize the whole package inside the current create-time filler.

## D-20 evidence and scope decisions

Separate a failed import from an unimplemented operation. At the pin, msvcrt, _winapi and _overlapped failed with ModuleNotFoundError. The trial reviews subprocess → msvcrt, plus multiprocessing.connection → _winapi in full. ntpath and pathlib._os already cover their own _winapi probes. No omission is needed on genuinely dead Windows edges. The Windows-only msvcrt implementation is C. The local C cache omits the PC directory so its physical line count is unavailable. The test package at multiprocessing/util.py:601 is absent too. This is a function import, handled by a whole-function stop rather than an omission.

fcntl succeeds on the pin. First keeps the existing pathlib._os omission and adds subprocess → fcntl. This keeps its fallback without enabling the pipe-sizing or clone operations. Full maps it and drops both omissions. Keep all other current omissions including _hashlib. Importing ssl does not imply provisioning hashlib's optional OpenSSL backend. There is no proposal to omit ssl, _asyncio, _interpreters, _queue, _pickle or _multiprocessing. They all load on the corresponding pin routes. Fallback identities and failure timing would change. idna still falls outside section 7's codec list under D-20. The CLI rows below are direct extra dependencies if explicitly selected, outside both inventories. Running an application as __main__ does not select asyncio.__main__. Direct import on the pin loaded _remote_debugging, _pyrepl.console and code (also imported by _pyrepl/console.py:27). The CLI also reuses locked modules at __main__.py:1–3,5–8,10–13,16,21 and tools.py:3–6. REPLThread.run imports tokenize at 105 if the environment is honored and PYTHONSTARTUP is set. The interactive block is guarded by `__name__ == '__main__'` at 158. No interactive console or remote debugging was run.

### Questions for the author

* **Q1.** Should the first release include T, P and I in full, or explicitly stop on particular pool forces? T is needed even for the invalid setter. From-import and star make P and I observable without workers. The smaller first inventory is only a staged cut. Question 100 does not say that type reads are executor operations. Preserve a supplied executor's submit if it needs no thread.
* **Q2.** What TLS scope and backing library are authorized? Even the unencrypted slice needs _ssl.txt2obj and the enum, exception and class surfaces. Omitting ssl would change sslproto.SSLAgainErrors and argument handling. The proposed S4 does not choose a license or authorize a new omission.
* **Q3.** Admit IDNA with sockets? _ipaddr_info(b'127.0.0.1', 80, 0, SOCK_STREAM, 0) normalized the host to text and added encodings.idna, stringprep and unicodedata on the pin. The last is mapped. The first two add 388 + 463 Python lines if admitted, plus review of the encodings lookup. These do not appear in the ordinary import graph. The v1.03 spec history reserves this decision for sockets.
* **Q4.** Should the child boundary stay before creation on both paths, including a working pidfd configuration and the existing posix_spawn? Is reopening fcntl and the corresponding pathlib clone path desired? Popen precedes watcher registration at unix_events.py:198–217,858,883–886. The threaded watcher cannot be discovered safely after creating an unsupported child. Full prices S2/S3 and the fcntl map, first retains D-20.
* **Q5.** How should the fixed guard facts interact with mutations made by a different module before importing a library? Section 3 admits sys.modules writes, section 7 describes platform folding and section 8 retains runtime import order. In a separate pinned process, `sys.modules['msvcrt'] = sys` followed by `import subprocess` reached _winapi and raised ModuleNotFoundError. This differs from a fresh D-20 lookup. No source-local proof can exclude arbitrary earlier writes by another program module. The scanner preserves visible local rebinding and cache access. The inventories assume the reviewed Linux and D-20 facts at use. No new restriction on programs, intermodule effect rule or deviation is assumed to have author approval.

## Site index

### Impact on every original root

Follow static edges to a fixed point separately for each root, including optional and function edges only when provided. No root loses a static dependency in these three trials. Each cell gives all added static dependencies / names outside the old lock. A previously locked name can be new to one particular root. Roots in a row have identical sets of changes. Runtime observations are global additions to this calculation. The original raw experiment first sees _asyncio, ssl and _ssl during observation. The two closed trials include those edges statically. The old math.integer and _math_integer observation remains.

| Old roots | Before | First | Full |
|---|---:|---:|---:|
| collections, functools, operator, enum, dataclasses, typing, abc, copy, copyreg, types, contextlib, weakref, contextvars, string, re, textwrap, difflib, json, csv, base64, codecs, html, urllib.parse, decimal, fractions, random, statistics, numbers, datetime, calendar, os, pathlib, io, shutil, tempfile, glob, fnmatch, hmac, secrets, argparse, warnings, pprint, traceback, gettext, locale, optparse, configparser | 6 / 4 | 5 / 3 | 6 / 4 |
| collections.abc, itertools, bisect, heapq, keyword, reprlib, string.templatelib, struct, binascii, unicodedata, math, cmath, time, os.path, stat, errno, sys, atexit, gc, hashlib, zlib | 0 / 0 | 0 / 0 | 0 / 0 |
| signal | 4 / 4 | 3 / 3 | 4 / 4 |
| uuid | 7 / 5 | 6 / 4 | 8 / 6 |
| logging | 6 / 4 | 5 / 3 | 10 / 7 |
| unittest | 82 / 61 | 50 / 43 | 90 / 63 |

### Diagnostic key

Numbers refer to the one-based order of errors in before.json. Paths start at Lib. Counts include blanks and comments. A dotted import also requires each parent. The module column joins all three tables, including the status and C surface above. A dash in the first table means supporting evidence outside the 64 required-module errors. First and full are inventory dispositions. A reused shim remains a shim. The closed trials do not install these proposed facilities.

### Language

| Error | Module | Today | Pin lines | Route | First / full | Incoming sites |
|---|---|---|---|---|---|---|
| – | `_collections_abc` | shim | Python 1183 | A | shim / shim | `collections/__init__.py:29` module<br>`types.py:335` coroutine |
| – | `collections.abc` | compiled | alias of _collections_abc | A | compiled / compiled | `asyncio/base_events.py:18` module<br>`asyncio/coroutines.py:3` module<br>`selectors.py:10` module |
| – | `inspect` | compiled | Python 3511 | A | compiled / compiled | `asyncio/coroutines.py:4` module<br>`asyncio/format_helpers.py:2` module<br>`asyncio/runners.py:6` module<br>`asyncio/tasks.py:16` module |
| – | `types` | compiled | Python 355 | A | compiled / compiled | `asyncio/coroutines.py:7` module<br>`asyncio/futures.py:12` module<br>`asyncio/graph.py:6` module<br>`asyncio/queues.py:12` module<br>`asyncio/tasks.py:19` module<br>`asyncio/tasks.py:21` module<br>`asyncio/timeouts.py:3` module |

### Selectors

| Error | Module | Today | Pin lines | Route | First / full | Incoming sites |
|---|---|---|---|---|---|---|
| 62 | `select` | absent | C 2938 | A | mapped / mapped | `selectors.py:12` module<br>`subprocess.py:124` module, else _mswindows |
| 63 | `selectors` | absent | Python 603 | A | compiled / compiled | `asyncio/selector_events.py:14` module<br>`asyncio/unix_events.py:7` module<br>`multiprocessing/connection.py:1174` module, else sys.platform == 'win32'<br>`socket.py:357` socket._sendfile_zerocopy<br>`subprocess.py:125` module, else _mswindows |

### Sockets

| Error | Module | Today | Pin lines | Route | First / full | Incoming sites |
|---|---|---|---|---|---|---|
| 7 | `_socket` | absent | C 9381 | A | mapped / mapped | `socket.py:52` module<br>`socket.py:53` module |
| 10 | `array` | absent | C 3604 | P / fd helpers | out / mapped | `multiprocessing/reduction.py:140` module, else sys.platform == 'win32'<br>`socket.py:572` send_fds, hasattr(_socket.socket, 'sendmsg')<br>`socket.py:586` recv_fds, hasattr(_socket.socket, 'recvmsg') |
| – | `socket` | shim | Python 1003 | A | compiled / compiled | `asyncio/base_events.py:25` module<br>`asyncio/events.py:25` module<br>`asyncio/proactor_events.py:11` W module<br>`asyncio/selector_events.py:15` module<br>`asyncio/streams.py:6` module<br>`asyncio/trsock.py:1` module<br>`asyncio/unix_events.py:9` module<br>`asyncio/windows_events.py:13` W module<br>`multiprocessing/connection.py:17` module<br>`multiprocessing/reduction.py:16` module<br>`ssl.py:260` module<br>`ssl.py:261` module<br>`ssl.py:262` module<br>`uuid.py:595` _arp_getnode |

### Futures and pools

| Error | Module | Today | Pin lines | Route | First / full | Incoming sites |
|---|---|---|---|---|---|---|
| 2 | `_compat_pickle` | absent | Python 249 | P | out / compiled | `pickle.py:35` module |
| 3 | `_interpqueues` | absent | C 1954 | I | out / mapped | `concurrent/interpreters/_queues.py:6` module<br>`concurrent/interpreters/_queues.py:10` module |
| 4 | `_interpreters` | absent | C 1687 | A | mapped / mapped | `concurrent/futures/__init__.py:41` module optional<br>`concurrent/interpreters/__init__.py:5` module<br>`concurrent/interpreters/__init__.py:8` module |
| – | `_multiprocessing` | absent | C 296 + 799 | P | out / mapped | `multiprocessing/connection.py:29` module optional |
| – | `_pickle` | absent | C 8413 | P | out / mapped | `pickle.py:41` module optional<br>`pickle.py:1919` module optional |
| – | `_queue` | absent | C 642 | T/P/I | out / mapped | `queue.py:9` module optional<br>`queue.py:25` module optional |
| 43 | `concurrent` | absent | Python 1 | A | compiled / compiled | `asyncio/base_events.py:19` module<br>`asyncio/futures.py:8` module<br>`asyncio/tasks.py:13` module<br>`concurrent/futures/__init__.py:8` module<br>`concurrent/futures/__init__.py:20` module first-use<br>`concurrent/futures/__init__.py:21` module first-use<br>`concurrent/futures/__init__.py:46` module first-use, _interpreters<br>`concurrent/futures/interpreter.py:3` module<br>`concurrent/futures/interpreter.py:5` module<br>`concurrent/futures/process.py:49` module<br>`concurrent/futures/thread.py:8` module<br>`concurrent/interpreters/__init__.py:12` module<br>`concurrent/interpreters/_queues.py:7` module<br>`concurrent/interpreters/_queues.py:13` module |
| 44 | `concurrent.futures` | absent | Python 51 | A | compiled / compiled | `asyncio/base_events.py:19` module<br>`asyncio/futures.py:8` module<br>`asyncio/tasks.py:13` module<br>`concurrent/futures/interpreter.py:5` module<br>`concurrent/futures/process.py:49` module<br>`concurrent/futures/thread.py:8` module |
| 45 | `concurrent.futures._base` | absent | Python 707 | A | compiled / compiled | `concurrent/futures/__init__.py:8` module<br>`concurrent/futures/process.py:49` module<br>`concurrent/futures/thread.py:8` module |
| 46 | `concurrent.futures.interpreter` | absent | Python 123 | I | shim / compiled | `concurrent/futures/__init__.py:46` module first-use, _interpreters |
| 47 | `concurrent.futures.process` | absent | Python 1060 | P | shim / compiled | `concurrent/futures/__init__.py:20` module first-use |
| 48 | `concurrent.futures.thread` | absent | Python 274 | T | shim / compiled | `concurrent/futures/__init__.py:21` module first-use<br>`concurrent/futures/interpreter.py:5` module |
| 49 | `concurrent.interpreters` | absent | Python 253 | I | out / compiled | `concurrent/futures/interpreter.py:3` module<br>`concurrent/interpreters/_queues.py:7` module<br>`concurrent/interpreters/_queues.py:13` module |
| 50 | `concurrent.interpreters._crossinterp` | absent | Python 107 | I | out / compiled | `concurrent/interpreters/_queues.py:7` module<br>`concurrent/interpreters/_queues.py:13` module |
| 51 | `concurrent.interpreters._queues` | absent | Python 289 | I | out / compiled | `concurrent/interpreters/__init__.py:12` module |
| 53 | `multiprocessing` | absent | Python 37 | P | out / compiled | `concurrent/futures/process.py:51` module<br>`concurrent/futures/process.py:54` module<br>`concurrent/futures/process.py:55` module<br>`concurrent/futures/process.py:695` _check_system_limits optional<br>`multiprocessing/connection.py:22` module<br>`multiprocessing/connection.py:24` module<br>`multiprocessing/connection.py:25` module<br>`multiprocessing/connection.py:1215` reduce_connection dead, sys.platform == 'win32'<br>`multiprocessing/context.py:6` module<br>`multiprocessing/context.py:7` module<br>`multiprocessing/context.py:56` BaseContext.Manager<br>`multiprocessing/context.py:63` BaseContext.Pipe<br>`multiprocessing/context.py:68` BaseContext.Lock<br>`multiprocessing/context.py:73` BaseContext.RLock<br>`multiprocessing/context.py:78` BaseContext.Condition<br>`multiprocessing/context.py:83` BaseContext.Semaphore<br>`multiprocessing/context.py:88` BaseContext.BoundedSemaphore<br>`multiprocessing/context.py:93` BaseContext.Event<br>`multiprocessing/context.py:98` BaseContext.Barrier<br>`multiprocessing/context.py:103` BaseContext.Queue<br>`multiprocessing/context.py:108` BaseContext.JoinableQueue<br>`multiprocessing/context.py:113` BaseContext.SimpleQueue<br>`multiprocessing/context.py:119` BaseContext.Pool<br>`multiprocessing/context.py:125` BaseContext.RawValue<br>`multiprocessing/context.py:130` BaseContext.RawArray<br>`multiprocessing/context.py:135` BaseContext.Value<br>`multiprocessing/context.py:141` BaseContext.Array<br>`multiprocessing/context.py:156` BaseContext.freeze_support, getattr(sys, 'frozen', False) and self.get_start_method(allow_none=True) in ('spawn', None)<br>`multiprocessing/context.py:163` BaseContext.get_logger<br>`multiprocessing/context.py:168` BaseContext.log_to_stderr<br>`multiprocessing/context.py:177` BaseContext.allow_connection_pickling<br>`multiprocessing/context.py:184` BaseContext.set_executable<br>`multiprocessing/context.py:194` BaseContext.set_forkserver_preload<br>`multiprocessing/context.py:299` ForkProcess._Popen, sys.platform != 'win32'<br>`multiprocessing/context.py:306` SpawnProcess._Popen, sys.platform != 'win32'<br>`multiprocessing/context.py:318` ForkServerProcess._Popen, sys.platform != 'win32'<br>`multiprocessing/context.py:351` _get_platform_default_context, sys.platform != 'win32', reduction.HAVE_SEND_HANDLE and sys.platform != 'darwin'<br>`multiprocessing/context.py:364` SpawnProcess._Popen dead, else sys.platform != 'win32'<br>`multiprocessing/process.py:298` BaseProcess._bootstrap<br>`multiprocessing/process.py:344` BaseProcess._after_fork<br>`multiprocessing/process.py:355` AuthenticationString.__reduce__<br>`multiprocessing/process.py:381` _ParentProcess.is_alive<br>`multiprocessing/process.py:392` _ParentProcess.join<br>`multiprocessing/queues.py:23` module<br>`multiprocessing/queues.py:24` module<br>`multiprocessing/queues.py:27` module<br>`multiprocessing/queues.py:38` Queue.__init__, maxsize <= 0<br>`multiprocessing/reduction.py:19` module<br>`multiprocessing/reduction.py:197` DupFd, else sys.platform == 'win32', else popen_obj is not None, HAVE_SEND_HANDLE<br>`multiprocessing/reduction.py:235` _reduce_socket dead, sys.platform == 'win32'<br>`multiprocessing/util.py:19` module<br>`multiprocessing/util.py:607` _cleanup_tests<br>`multiprocessing/util.py:611` _cleanup_tests |
| 54 | `multiprocessing.connection` | absent | Python 1240 | P | out / compiled | `concurrent/futures/process.py:54` module<br>`multiprocessing/context.py:63` BaseContext.Pipe<br>`multiprocessing/context.py:177` BaseContext.allow_connection_pickling<br>`multiprocessing/process.py:381` _ParentProcess.is_alive<br>`multiprocessing/process.py:392` _ParentProcess.join<br>`multiprocessing/queues.py:23` module |
| 55 | `multiprocessing.context` | absent | Python 408 | P | out / compiled | `multiprocessing/__init__.py:16` module<br>`multiprocessing/connection.py:25` module<br>`multiprocessing/process.py:298` BaseProcess._bootstrap<br>`multiprocessing/process.py:355` AuthenticationString.__reduce__<br>`multiprocessing/queues.py:24` module<br>`multiprocessing/reduction.py:19` module |
| 56 | `multiprocessing.process` | absent | Python 443 | P | out / compiled | `multiprocessing/context.py:6` module<br>`multiprocessing/util.py:19` module |
| 57 | `multiprocessing.queues` | absent | Python 399 | P | out / compiled | `concurrent/futures/process.py:55` module<br>`multiprocessing/context.py:103` BaseContext.Queue<br>`multiprocessing/context.py:108` BaseContext.JoinableQueue<br>`multiprocessing/context.py:113` BaseContext.SimpleQueue |
| 58 | `multiprocessing.reduction` | absent | Python 281 | P | out / compiled | `multiprocessing/context.py:7` module |
| – | `multiprocessing.synchronize` | absent | Python 411 | P constructor | out / compiled | `concurrent/futures/process.py:695` _check_system_limits optional<br>`multiprocessing/context.py:68` BaseContext.Lock<br>`multiprocessing/context.py:73` BaseContext.RLock<br>`multiprocessing/context.py:78` BaseContext.Condition<br>`multiprocessing/context.py:83` BaseContext.Semaphore<br>`multiprocessing/context.py:88` BaseContext.BoundedSemaphore<br>`multiprocessing/context.py:93` BaseContext.Event<br>`multiprocessing/context.py:98` BaseContext.Barrier<br>`multiprocessing/queues.py:38` Queue.__init__, maxsize <= 0 |
| 59 | `multiprocessing.util` | absent | Python 619 | P | out / compiled | `multiprocessing/connection.py:22` module<br>`multiprocessing/context.py:163` BaseContext.get_logger<br>`multiprocessing/context.py:168` BaseContext.log_to_stderr<br>`multiprocessing/context.py:351` _get_platform_default_context, sys.platform != 'win32', reduction.HAVE_SEND_HANDLE and sys.platform != 'darwin'<br>`multiprocessing/process.py:298` BaseProcess._bootstrap<br>`multiprocessing/process.py:344` BaseProcess._after_fork<br>`multiprocessing/queues.py:27` module |
| 60 | `pickle` | absent | Python 1955 | P | out / compiled | `logging/__init__.py:1837` Logger.__reduce__, getLogger(self.name) is not self<br>`multiprocessing/reduction.py:15` module |
| 61 | `queue` | absent | Python 385 | T/P/I | out / compiled | `concurrent/futures/process.py:50` module<br>`concurrent/futures/thread.py:10` module<br>`concurrent/interpreters/_queues.py:3` module<br>`multiprocessing/queues.py:21` module |

### Subprocess

| Error | Module | Today | Pin lines | Route | First / full | Incoming sites |
|---|---|---|---|---|---|---|
| 6 | `_posixsubprocess` | absent | C 1364 | A | mapped / mapped | `multiprocessing/util.py:578` spawnv_passfds<br>`subprocess.py:106` module, else _mswindows, _can_fork_exec |
| 9 | `_winapi` | omitted | C 3398 | probe | out / omit | `asyncio/windows_events.py:9` W module<br>`asyncio/windows_utils.py:8` W module<br>`multiprocessing/connection.py:30` module optional<br>`multiprocessing/connection.py:31` module optional<br>`multiprocessing/reduction.py:69` module dead, sys.platform == 'win32'<br>`ntpath.py:45` module optional<br>`pathlib/_os.py:18` module optional<br>`shutil.py:50` module dead, sys.platform == 'win32'<br>`subprocess.py:81` module, _mswindows<br>`subprocess.py:82` module, _mswindows |
| – | `fcntl` | omitted | C 858 | A | out / mapped | `pathlib/_os.py:10` module optional<br>`subprocess.py:58` module optional |
| 52 | `msvcrt` | absent | C, PC source unavailable | probe | out / omit | `asyncio/windows_events.py:12` W module<br>`asyncio/windows_utils.py:10` W module<br>`subprocess.py:71` module optional |
| – | `subprocess` | shim | Python 2509 | A | compiled / compiled | `asyncio/base_events.py:27` module<br>`asyncio/base_subprocess.py:2` module<br>`asyncio/events.py:26` module<br>`asyncio/subprocess.py:3` module<br>`asyncio/unix_events.py:11` module<br>`asyncio/windows_utils.py:12` W module<br>`multiprocessing/util.py:17` module<br>`os.py:1056` popen, sys.platform != 'vxworks'<br>`uuid.py:425` _get_command_stdout |

### SSL

| Error | Module | Today | Pin lines | Route | First / full | Incoming sites |
|---|---|---|---|---|---|---|
| 8 | `_ssl` | absent | C 7566 | A | mapped / mapped | `ssl.py:103` module<br>`ssl.py:105` module<br>`ssl.py:106` module<br>`ssl.py:107` module<br>`ssl.py:111` module<br>`ssl.py:112` module<br>`ssl.py:113` module<br>`ssl.py:116` module<br>`ssl.py:120` module<br>`ssl.py:258` module dead, sys.platform == 'win32'<br>also observed loading asyncio |
| 64 | `ssl` | absent | Python 1600 | A | compiled / compiled | `asyncio/base_events.py:36` module optional<br>`asyncio/selector_events.py:19` module optional<br>`asyncio/sslproto.py:9` module optional |

### Asyncio

| Error | Module | Today | Pin lines | Route | First / full | Incoming sites |
|---|---|---|---|---|---|---|
| 1 | `_asyncio` | absent | C 4441 | A | mapped / mapped | `asyncio/events.py:861` module optional<br>`asyncio/futures.py:473` module optional<br>`asyncio/tasks.py:390` module optional<br>`asyncio/tasks.py:1139` module optional<br>also observed loading asyncio |
| 5 | `_overlapped` | absent | C 2096 | W | guard / guard | `asyncio/windows_events.py:8` W module |
| – | `asyncio` | shim | Python 74 | A | compiled / compiled | root<br>`unittest/async_case.py:1` module<br>C module_init (cycle above) |
| 11 | `asyncio.base_events` | absent | Python 2098 | A | compiled / compiled | `asyncio/__init__.py:8` module<br>`asyncio/proactor_events.py:17` W module<br>`asyncio/selector_events.py:23` module<br>`asyncio/unix_events.py:16` module |
| 12 | `asyncio.base_futures` | absent | Python 67 | A | compiled / compiled | `asyncio/base_tasks.py:5` module<br>`asyncio/futures.py:14` module<br>C module_init (cycle above) |
| 13 | `asyncio.base_subprocess` | absent | Python 327 | A | compiled / compiled | `asyncio/unix_events.py:17` module<br>`asyncio/windows_events.py:19` W module |
| 14 | `asyncio.base_tasks` | absent | Python 94 | A | compiled / compiled | `asyncio/tasks.py:23` module<br>C module_init (cycle above) |
| 15 | `asyncio.constants` | absent | Python 41 | A | compiled / compiled | `asyncio/base_events.py:40` module<br>`asyncio/format_helpers.py:7` module<br>`asyncio/proactor_events.py:18` W module<br>`asyncio/runners.py:13` module<br>`asyncio/selector_events.py:24` module<br>`asyncio/sslproto.py:13` module<br>`asyncio/unix_events.py:18` module |
| 16 | `asyncio.coroutines` | absent | Python 118 | A | compiled / compiled | `asyncio/__init__.py:9` module<br>`asyncio/base_events.py:41` module<br>`asyncio/base_tasks.py:6` module<br>`asyncio/runners.py:9` module<br>`asyncio/streams.py:14` module<br>`asyncio/tasks.py:24` module<br>`asyncio/unix_events.py:19` module<br>C module_init (cycle above) |
| 17 | `asyncio.events` | absent | Python 881 | A | compiled / compiled | `asyncio/__init__.py:10` module<br>`asyncio/base_events.py:42` module<br>`asyncio/futures.py:15` module<br>`asyncio/graph.py:8` module<br>`asyncio/mixins.py:4` module<br>`asyncio/runners.py:10` module<br>`asyncio/selector_events.py:25` module<br>`asyncio/staggered.py:7` module<br>`asyncio/streams.py:15` module<br>`asyncio/subprocess.py:5` module<br>`asyncio/taskgroups.py:7` module<br>`asyncio/tasks.py:25` module<br>`asyncio/threads.py:6` module<br>`asyncio/timeouts.py:5` module<br>`asyncio/unix_events.py:20` module<br>`asyncio/windows_events.py:18` W module<br>C module_init (cycle above) |
| 18 | `asyncio.exceptions` | absent | Python 62 | A | compiled / compiled | `asyncio/__init__.py:11` module<br>`asyncio/base_events.py:43` module<br>`asyncio/futures.py:16` module<br>`asyncio/locks.py:9` module<br>`asyncio/proactor_events.py:20` W module<br>`asyncio/runners.py:11` module<br>`asyncio/sslproto.py:14` module<br>`asyncio/staggered.py:8` module<br>`asyncio/streams.py:16` module<br>`asyncio/taskgroups.py:8` module<br>`asyncio/tasks.py:26` module<br>`asyncio/timeouts.py:6` module<br>`asyncio/unix_events.py:21` module<br>`asyncio/windows_events.py:21` W module<br>C module_init (cycle above) |
| 19 | `asyncio.format_helpers` | absent | Python 84 | A | compiled / compiled | `asyncio/base_futures.py:5` module<br>`asyncio/events.py:31` module<br>`asyncio/futures.py:17` module<br>`asyncio/streams.py:17` module |
| 20 | `asyncio.futures` | absent | Python 482 | A | compiled / compiled | `asyncio/__init__.py:12` module<br>`asyncio/base_events.py:44` module<br>`asyncio/graph.py:9` module<br>`asyncio/proactor_events.py:19` W module<br>`asyncio/selector_events.py:26` module<br>`asyncio/staggered.py:11` module<br>`asyncio/taskgroups.py:9` module<br>`asyncio/tasks.py:27` module<br>`asyncio/unix_events.py:22` module<br>`asyncio/windows_events.py:20` W module |
| 21 | `asyncio.graph` | absent | Python 279 | A | compiled / compiled | `asyncio/__init__.py:13` module |
| 22 | `asyncio.locks` | absent | Python 617 | A | compiled / compiled | `asyncio/__init__.py:14` module<br>`asyncio/queues.py:14` module<br>`asyncio/staggered.py:9` module |
| 23 | `asyncio.log` | absent | Python 7 | A | compiled / compiled | `asyncio/base_events.py:52` module<br>`asyncio/base_subprocess.py:10` module<br>`asyncio/proactor_events.py:25` W module<br>`asyncio/selector_events.py:31` module<br>`asyncio/sslproto.py:17` module<br>`asyncio/streams.py:19` module<br>`asyncio/subprocess.py:9` module<br>`asyncio/unix_events.py:26` module<br>`asyncio/windows_events.py:26` W module |
| 24 | `asyncio.mixins` | absent | Python 21 | A | compiled / compiled | `asyncio/locks.py:10` module<br>`asyncio/queues.py:15` module |
| 25 | `asyncio.proactor_events` | absent | Python 923 | W | guard / guard | `asyncio/windows_events.py:22` W module |
| 26 | `asyncio.protocols` | absent | Python 216 | A | compiled / compiled | `asyncio/__init__.py:15` module<br>`asyncio/base_events.py:45` module<br>`asyncio/base_subprocess.py:8` module<br>`asyncio/proactor_events.py:21` W module<br>`asyncio/selector_events.py:27` module<br>`asyncio/sslproto.py:15` module<br>`asyncio/streams.py:18` module<br>`asyncio/subprocess.py:6` module |
| 27 | `asyncio.queues` | absent | Python 309 | A | compiled / compiled | `asyncio/__init__.py:17` module<br>`asyncio/tasks.py:28` module |
| 28 | `asyncio.runners` | absent | Python 226 | A | compiled / compiled | `asyncio/__init__.py:16` module |
| 29 | `asyncio.selector_events` | absent | Python 1351 | A | compiled / compiled | `asyncio/unix_events.py:23` module<br>`asyncio/windows_events.py:23` W module |
| 30 | `asyncio.sslproto` | absent | Python 937 | A | compiled / compiled | `asyncio/base_events.py:46` module<br>`asyncio/proactor_events.py:22` W module<br>`asyncio/selector_events.py:28` module |
| 31 | `asyncio.staggered` | absent | Python 178 | A | compiled / compiled | `asyncio/base_events.py:47` module |
| 32 | `asyncio.streams` | absent | Python 790 | A | compiled / compiled | `asyncio/__init__.py:18` module<br>`asyncio/base_events.py:1362` BaseEventLoop.start_tls, server_side<br>`asyncio/subprocess.py:7` module |
| 33 | `asyncio.subprocess` | absent | Python 229 | A | compiled / compiled | `asyncio/__init__.py:19` module |
| 34 | `asyncio.taskgroups` | absent | Python 334 | A | compiled / compiled | `asyncio/__init__.py:21` module |
| 35 | `asyncio.tasks` | absent | Python 1154 | A | compiled / compiled | `asyncio/__init__.py:20` module<br>`asyncio/base_events.py:48` module<br>`asyncio/graph.py:10` module<br>`asyncio/runners.py:12` module<br>`asyncio/staggered.py:10` module<br>`asyncio/streams.py:20` module<br>`asyncio/subprocess.py:8` module<br>`asyncio/taskgroups.py:10` module<br>`asyncio/timeouts.py:7` module<br>`asyncio/unix_events.py:24` module<br>`asyncio/windows_events.py:24` W module |
| 36 | `asyncio.threads` | absent | Python 26 | A | compiled / compiled | `asyncio/__init__.py:23` module |
| 37 | `asyncio.timeouts` | absent | Python 183 | A | compiled / compiled | `asyncio/__init__.py:22` module<br>`asyncio/base_events.py:49` module<br>`asyncio/tasks.py:29` module |
| 38 | `asyncio.transports` | absent | Python 337 | A | compiled / compiled | `asyncio/__init__.py:24` module<br>`asyncio/base_events.py:50` module<br>`asyncio/base_subprocess.py:9` module<br>`asyncio/proactor_events.py:23` W module<br>`asyncio/selector_events.py:29` module<br>`asyncio/sslproto.py:16` module<br>`asyncio/unix_events.py:25` module |
| 39 | `asyncio.trsock` | absent | Python 98 | A | compiled / compiled | `asyncio/base_events.py:51` module<br>`asyncio/proactor_events.py:24` W module<br>`asyncio/selector_events.py:30` module |
| 40 | `asyncio.unix_events` | absent | Python 1031 | A | compiled / compiled | `asyncio/__init__.py:48` module, else sys.platform == 'win32'<br>`asyncio/events.py:797` _init_event_loop_policy, _event_loop_policy is None, else sys.platform == 'win32' |
| 41 | `asyncio.windows_events` | absent | Python 899 | W | guard / guard | `asyncio/__init__.py:45` module, sys.platform == 'win32'<br>`asyncio/events.py:795` _init_event_loop_policy dead, _event_loop_policy is None, sys.platform == 'win32' |
| 42 | `asyncio.windows_utils` | absent | Python 181 | W | guard / guard | `asyncio/windows_events.py:25` W module |

### Optional probes

| Error | Target | Today / pin lines | Source and condition | Linux route and full disposition |
|---|---|---|---|---|
| 65 | `ssl` | absent / Python 1600 | `asyncio/base_events.py:36` module optional | A → compiled |
| 66 | `_asyncio` | absent / C 4441 | `asyncio/events.py:861` module optional | A → mapped |
| 67 | `_asyncio` | absent / C 4441 | `asyncio/futures.py:473` module optional | A → mapped |
| 68 | `ssl` | absent / Python 1600 | `asyncio/selector_events.py:19` module optional | A → compiled |
| 69 | `ssl` | absent / Python 1600 | `asyncio/sslproto.py:9` module optional | A → compiled |
| 70 | `_asyncio` | absent / C 4441 | `asyncio/tasks.py:390` module optional<br>`asyncio/tasks.py:1139` module optional | A → mapped |
| 71 | `_interpreters` | absent / C 1687 | `concurrent/futures/__init__.py:41` module optional | A → mapped |
| 72 | `multiprocessing` | absent / Python 37 | `concurrent/futures/process.py:695` _check_system_limits optional | P constructor → compiled |
| 73 | `multiprocessing.synchronize` | absent / Python 411 | `concurrent/futures/process.py:695` _check_system_limits optional | P constructor → compiled |
| 74 | `_multiprocessing` | absent / C 296 + 799 | `multiprocessing/connection.py:29` module optional | P → mapped |
| 75 | `_winapi` | omitted / C 3398 | `multiprocessing/connection.py:30` module optional<br>`multiprocessing/connection.py:31` module optional | P failed probe → omit |
| 76 | `_pickle` | absent / C 8413 | `pickle.py:41` module optional<br>`pickle.py:1919` module optional | P → mapped |
| 77 | `_queue` | absent / C 642 | `queue.py:9` module optional<br>`queue.py:25` module optional | T/P/I → mapped |
| 78 | `fcntl` | omitted / C 858 | `subprocess.py:58` module optional | A → mapped |
| 79 | `msvcrt` | absent / C, PC source unavailable | `subprocess.py:71` module optional | A failed probe → omit |

### Function imports

| Error | Target | Today / pin lines | Source and condition | Linux route and full disposition |
|---|---|---|---|---|
| 80 | `asyncio.streams` | absent / Python 790 | `asyncio/base_events.py:1362` BaseEventLoop.start_tls, server_side | A → compiled |
| 81 | `asyncio.unix_events` | absent / Python 1031 | `asyncio/events.py:797` _init_event_loop_policy, _event_loop_policy is None, else sys.platform == 'win32' | A → compiled |
| 82 | `xmlrpc` | absent / Python 1 | `multiprocessing/connection.py:1037` XmlListener.accept | P → stop XmlListener.accept |
| 83 | `xmlrpc` | absent / Python 1 | `multiprocessing/connection.py:1043` XmlClient | P → stop XmlClient |
| 84 | `xmlrpc.client` | absent / Python 1503 | `multiprocessing/connection.py:1037` XmlListener.accept | P → stop XmlListener.accept |
| 85 | `xmlrpc.client` | absent / Python 1503 | `multiprocessing/connection.py:1043` XmlClient | P → stop XmlClient |
| 86 | `multiprocessing` | absent / Python 37 | `multiprocessing/context.py:56` BaseContext.Manager | P → stop BaseContext.Manager |
| 87 | `multiprocessing` | absent / Python 37 | `multiprocessing/context.py:63` BaseContext.Pipe | P → compiled |
| 88 | `multiprocessing` | absent / Python 37 | `multiprocessing/context.py:68` BaseContext.Lock | P → compiled |
| 89 | `multiprocessing` | absent / Python 37 | `multiprocessing/context.py:73` BaseContext.RLock | P → compiled |
| 90 | `multiprocessing` | absent / Python 37 | `multiprocessing/context.py:78` BaseContext.Condition | P → compiled |
| 91 | `multiprocessing` | absent / Python 37 | `multiprocessing/context.py:83` BaseContext.Semaphore | P → compiled |
| 92 | `multiprocessing` | absent / Python 37 | `multiprocessing/context.py:88` BaseContext.BoundedSemaphore | P → compiled |
| 93 | `multiprocessing` | absent / Python 37 | `multiprocessing/context.py:93` BaseContext.Event | P → compiled |
| 94 | `multiprocessing` | absent / Python 37 | `multiprocessing/context.py:98` BaseContext.Barrier | P → compiled |
| 95 | `multiprocessing` | absent / Python 37 | `multiprocessing/context.py:103` BaseContext.Queue | P → compiled |
| 96 | `multiprocessing` | absent / Python 37 | `multiprocessing/context.py:108` BaseContext.JoinableQueue | P → compiled |
| 97 | `multiprocessing` | absent / Python 37 | `multiprocessing/context.py:113` BaseContext.SimpleQueue | P → compiled |
| 98 | `multiprocessing` | absent / Python 37 | `multiprocessing/context.py:119` BaseContext.Pool | P → stop BaseContext.Pool |
| 99 | `multiprocessing` | absent / Python 37 | `multiprocessing/context.py:125` BaseContext.RawValue | P → stop BaseContext.RawValue |
| 100 | `multiprocessing` | absent / Python 37 | `multiprocessing/context.py:130` BaseContext.RawArray | P → stop BaseContext.RawArray |
| 101 | `multiprocessing` | absent / Python 37 | `multiprocessing/context.py:135` BaseContext.Value | P → stop BaseContext.Value |
| 102 | `multiprocessing` | absent / Python 37 | `multiprocessing/context.py:141` BaseContext.Array | P → stop BaseContext.Array |
| 103 | `multiprocessing` | absent / Python 37 | `multiprocessing/context.py:156` BaseContext.freeze_support, getattr(sys, 'frozen', False) and self.get_start_method(allow_none=True) in ('spawn', None) | P frozen only → stop BaseContext.freeze_support |
| 104 | `multiprocessing` | absent / Python 37 | `multiprocessing/context.py:163` BaseContext.get_logger | P → compiled |
| 105 | `multiprocessing` | absent / Python 37 | `multiprocessing/context.py:168` BaseContext.log_to_stderr | P → compiled |
| 106 | `multiprocessing` | absent / Python 37 | `multiprocessing/context.py:177` BaseContext.allow_connection_pickling | P → compiled |
| 107 | `multiprocessing` | absent / Python 37 | `multiprocessing/context.py:184` BaseContext.set_executable | P → stop BaseContext.set_executable |
| 108 | `multiprocessing` | absent / Python 37 | `multiprocessing/context.py:194` BaseContext.set_forkserver_preload | P → stop BaseContext.set_forkserver_preload |
| 109 | `multiprocessing` | absent / Python 37 | `multiprocessing/context.py:299` ForkProcess._Popen, sys.platform != 'win32' | P → stop ForkProcess._Popen |
| 110 | `multiprocessing` | absent / Python 37 | `multiprocessing/context.py:306` SpawnProcess._Popen, sys.platform != 'win32' | P → stop SpawnProcess._Popen |
| 111 | `multiprocessing` | absent / Python 37 | `multiprocessing/context.py:318` ForkServerProcess._Popen, sys.platform != 'win32' | P → stop ForkServerProcess._Popen |
| 112 | `multiprocessing` | absent / Python 37 | `multiprocessing/context.py:351` _get_platform_default_context, sys.platform != 'win32', reduction.HAVE_SEND_HANDLE and sys.platform != 'darwin' | P → compiled |
| 113 | `multiprocessing.connection` | absent / Python 1240 | `multiprocessing/context.py:63` BaseContext.Pipe | P → compiled |
| 114 | `multiprocessing.connection` | absent / Python 1240 | `multiprocessing/context.py:177` BaseContext.allow_connection_pickling | P → compiled |
| 115 | `multiprocessing.forkserver` | absent / Python 493 | `multiprocessing/context.py:194` BaseContext.set_forkserver_preload | P → stop BaseContext.set_forkserver_preload |
| 116 | `multiprocessing.managers` | absent / Python 1438 | `multiprocessing/context.py:56` BaseContext.Manager | P → stop BaseContext.Manager |
| 117 | `multiprocessing.pool` | absent / Python 957 | `multiprocessing/context.py:119` BaseContext.Pool | P → stop BaseContext.Pool |
| 118 | `multiprocessing.popen_fork` | absent / Python 100 | `multiprocessing/context.py:299` ForkProcess._Popen, sys.platform != 'win32' | P → stop ForkProcess._Popen |
| 119 | `multiprocessing.popen_forkserver` | absent / Python 74 | `multiprocessing/context.py:318` ForkServerProcess._Popen, sys.platform != 'win32' | P → stop ForkServerProcess._Popen |
| 120 | `multiprocessing.popen_spawn_posix` | absent / Python 76 | `multiprocessing/context.py:306` SpawnProcess._Popen, sys.platform != 'win32' | P → stop SpawnProcess._Popen |
| 121 | `multiprocessing.queues` | absent / Python 399 | `multiprocessing/context.py:103` BaseContext.Queue | P → compiled |
| 122 | `multiprocessing.queues` | absent / Python 399 | `multiprocessing/context.py:108` BaseContext.JoinableQueue | P → compiled |
| 123 | `multiprocessing.queues` | absent / Python 399 | `multiprocessing/context.py:113` BaseContext.SimpleQueue | P → compiled |
| 124 | `multiprocessing.sharedctypes` | absent / Python 245 | `multiprocessing/context.py:125` BaseContext.RawValue | P → stop BaseContext.RawValue |
| 125 | `multiprocessing.sharedctypes` | absent / Python 245 | `multiprocessing/context.py:130` BaseContext.RawArray | P → stop BaseContext.RawArray |
| 126 | `multiprocessing.sharedctypes` | absent / Python 245 | `multiprocessing/context.py:135` BaseContext.Value | P → stop BaseContext.Value |
| 127 | `multiprocessing.sharedctypes` | absent / Python 245 | `multiprocessing/context.py:141` BaseContext.Array | P → stop BaseContext.Array |
| 128 | `multiprocessing.spawn` | absent / Python 307 | `multiprocessing/context.py:156` BaseContext.freeze_support, getattr(sys, 'frozen', False) and self.get_start_method(allow_none=True) in ('spawn', None) | P frozen only → stop BaseContext.freeze_support |
| 129 | `multiprocessing.spawn` | absent / Python 307 | `multiprocessing/context.py:184` BaseContext.set_executable | P → stop BaseContext.set_executable |
| 130 | `multiprocessing.synchronize` | absent / Python 411 | `multiprocessing/context.py:68` BaseContext.Lock | P → compiled |
| 131 | `multiprocessing.synchronize` | absent / Python 411 | `multiprocessing/context.py:73` BaseContext.RLock | P → compiled |
| 132 | `multiprocessing.synchronize` | absent / Python 411 | `multiprocessing/context.py:78` BaseContext.Condition | P → compiled |
| 133 | `multiprocessing.synchronize` | absent / Python 411 | `multiprocessing/context.py:83` BaseContext.Semaphore | P → compiled |
| 134 | `multiprocessing.synchronize` | absent / Python 411 | `multiprocessing/context.py:88` BaseContext.BoundedSemaphore | P → compiled |
| 135 | `multiprocessing.synchronize` | absent / Python 411 | `multiprocessing/context.py:93` BaseContext.Event | P → compiled |
| 136 | `multiprocessing.synchronize` | absent / Python 411 | `multiprocessing/context.py:98` BaseContext.Barrier | P → compiled |
| 137 | `multiprocessing.util` | absent / Python 619 | `multiprocessing/context.py:163` BaseContext.get_logger | P → compiled |
| 138 | `multiprocessing.util` | absent / Python 619 | `multiprocessing/context.py:168` BaseContext.log_to_stderr | P → compiled |
| 139 | `multiprocessing.util` | absent / Python 619 | `multiprocessing/context.py:351` _get_platform_default_context, sys.platform != 'win32', reduction.HAVE_SEND_HANDLE and sys.platform != 'darwin' | P → compiled |
| 140 | `multiprocessing` | absent / Python 37 | `multiprocessing/process.py:298` BaseProcess._bootstrap | P → compiled |
| 141 | `multiprocessing` | absent / Python 37 | `multiprocessing/process.py:344` BaseProcess._after_fork | P → compiled |
| 142 | `multiprocessing` | absent / Python 37 | `multiprocessing/process.py:355` AuthenticationString.__reduce__ | P → compiled |
| 143 | `multiprocessing` | absent / Python 37 | `multiprocessing/process.py:381` _ParentProcess.is_alive | P → compiled |
| 144 | `multiprocessing` | absent / Python 37 | `multiprocessing/process.py:392` _ParentProcess.join | P → compiled |
| 145 | `multiprocessing.connection` | absent / Python 1240 | `multiprocessing/process.py:381` _ParentProcess.is_alive | P → compiled |
| 146 | `multiprocessing.connection` | absent / Python 1240 | `multiprocessing/process.py:392` _ParentProcess.join | P → compiled |
| 147 | `multiprocessing.context` | absent / Python 408 | `multiprocessing/process.py:298` BaseProcess._bootstrap | P → compiled |
| 148 | `multiprocessing.context` | absent / Python 408 | `multiprocessing/process.py:355` AuthenticationString.__reduce__ | P → compiled |
| 149 | `multiprocessing.util` | absent / Python 619 | `multiprocessing/process.py:298` BaseProcess._bootstrap | P → compiled |
| 150 | `multiprocessing.util` | absent / Python 619 | `multiprocessing/process.py:344` BaseProcess._after_fork | P → compiled |
| 151 | `multiprocessing` | absent / Python 37 | `multiprocessing/queues.py:38` Queue.__init__, maxsize <= 0 | P → compiled |
| 152 | `multiprocessing.synchronize` | absent / Python 411 | `multiprocessing/queues.py:38` Queue.__init__, maxsize <= 0 | P → compiled |
| 153 | `multiprocessing` | absent / Python 37 | `multiprocessing/reduction.py:197` DupFd, else sys.platform == 'win32', else popen_obj is not None, HAVE_SEND_HANDLE | P → stop DupFd |
| 154 | `multiprocessing.resource_sharer` | absent / Python 154 | `multiprocessing/reduction.py:197` DupFd, else sys.platform == 'win32', else popen_obj is not None, HAVE_SEND_HANDLE | P → stop DupFd |
| 155 | `_posixsubprocess` | absent / C 1364 | `multiprocessing/util.py:578` spawnv_passfds | P → mapped |
| 156 | `multiprocessing` | absent / Python 37 | `multiprocessing/util.py:607` _cleanup_tests | blocked at 601 → stop _cleanup_tests |
| 157 | `multiprocessing` | absent / Python 37 | `multiprocessing/util.py:611` _cleanup_tests | blocked at 601 → stop _cleanup_tests |
| 158 | `multiprocessing.forkserver` | absent / Python 493 | `multiprocessing/util.py:607` _cleanup_tests | blocked at 601 → stop _cleanup_tests |
| 159 | `multiprocessing.resource_tracker` | absent / Python 495 | `multiprocessing/util.py:611` _cleanup_tests | blocked at 601 → stop _cleanup_tests |
| 160 | `test` | absent / Python, absent on pin | `multiprocessing/util.py:601` _cleanup_tests | P → stop _cleanup_tests |
| 161 | `array` | absent / C 3604 | `socket.py:572` send_fds, hasattr(_socket.socket, 'sendmsg') | A → mapped |
| 162 | `array` | absent / C 3604 | `socket.py:586` recv_fds, hasattr(_socket.socket, 'recvmsg') | A → mapped |
| 163 | `selectors` | absent / Python 603 | `socket.py:357` socket._sendfile_zerocopy | A → compiled |

### Computed imports

Both are in pickle.py (P, absent today, Python 1955). Both point into the caller's closed world. No single target language or size exists. In full.toml both reviews use empty lists because the binding path requires no additional lookup. Do not grant host lookup. Review the equivalent C paths when mapping _pickle.

* 164 at 358 in whichmodule imports module_name after resolving the object's module, e.g. _Pickler.save_global on a top-level class.
* 165 at 1717 in _Unpickler.find_class imports module after the audit and old-protocol compatibility mapping (proto < 3 and fix_imports), e.g. load_global.

### CLI and tools only

| Module | Today | Pin lines | First edge and reason to leave outside both trials |
|---|---|---|---|
| `asyncio.__main__` | absent | Python 269 | explicit -m asyncio or direct submodule import, interactive program |
| `asyncio.tools` | absent | Python 289 | __main__.py:4 module, process inspection |
| `_remote_debugging` | absent | C 2448 | tools.py:7 module, RemoteUnwinder and FrameInfo (E-03) |
| `site` | absent | Python 1159 | __main__.py:9 module, interactive registration (startup on pin, D-30) |
| `_pyrepl` | absent | Python 19 | __main__.py:17 module try, interactive console |
| `_pyrepl.console` | absent | Python 295 | __main__.py:17 same try, succeeds on pin |
| `code` | excluded | Python 396 | __main__.py:19 ImportError fallback, excluded, also loaded through _pyrepl |
| `_pyrepl.simple_interact` | absent | Python 185 | __main__.py:124,152 REPLThread.run and interrupt if CAN_USE_PYREPL |
| `_pyrepl.main` | absent | Python 58 | __main__.py:207 interactive branch unless PYTHON_BASIC_REPL honored |
| `readline` | absent | C 1893 | __main__.py:230 optional in interactive entry |
| `rlcompleter` | absent | Python 232 | __main__.py:243 optional if interactive_hook is site.register_readline |
