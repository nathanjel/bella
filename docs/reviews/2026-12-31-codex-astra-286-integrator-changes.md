# A286 conformance review

| Part | Question | Verdict |
| --- | --- | --- |
| 1a | Linux and CPython signal inheritance | accept |
| 1b | pytest entry points, workers and make | accept |
| 1c | Effects on other handlers and imports | accept |
| 1d | Regression tests and timing | accept |
| 1e | Other signal senders | accept |
| 2a | Published evaluator against proposed patch | accept |
| 2b | A280 variants | accept |
| 2c | Independent finalisation cases | hold |
| 3 | Decoder comment | accept |

Reviewed HEAD `2e064b54` on Linux with the checkout's CPython 3.15.2. No builds, tracing, debugger, network or Git changes. The test runs used a zero core limit and disabled bytecode writes. Paths in the text are relative to the repository root.

## 1. Inherited interrupts

### 1a. What survives exec

[dispositions.py](dispositions.py) launched two fresh children from each state. Linux exposes the ignored and caught bits in `/proc/self/status`. Reading them with `/bin/cat` separates exec's effect from Python's startup. The other child printed its handler, then sent SIGINT to itself. [Observed results](dispositions.log) follow. SIGINT was unblocked throughout.

| Parent SIGINT | cat ignored / caught | Fresh CPython | Self-send |
| --- | --- | --- | --- |
| SIG_IGN | 1 / 0 | SIG_IGN | continued |
| SIG_DFL | 0 / 0 | default_int_handler | KeyboardInterrupt |
| Python function | 0 / 0 | default_int_handler | KeyboardInterrupt |
| default_int_handler | 0 / 0 | default_int_handler | KeyboardInterrupt |

A noninteractive `sh` starting the same receiver with `& wait` also produced `SIG_IGN continued`. The local 3.15.2 source confirms the distinction in `Modules/signalmodule.c:1574–1604`. It maps the dispositions, then installs the Python handler only if SIGINT mapped to the default. The catch in the parent is precisely what lets exec present SIG_DFL to the new program.

### 1b. Entrypoints

[launch.sh](launch.sh) started every entry with `sh -c 'trap "" INT; exec "$0" "$@"'`. All used `TMPDIR=$PWD/val/tmp`, `-q -p no:cacheprovider` and only `pipeline/tests/test_inherited_interrupt.py`. The [startup helper](pytest_aux/sitecustomize.py) directed tempfile writes, including the autouse fixture's file, into this review directory. The [pytest plugin](pytest_aux/observe286.py) recorded [handler snapshots](starts.log) without setting dispositions.

| Run | Result | Detail |
| --- | --- | --- |
| Plain serial | 3 passed | `.venv/bin/python -m pytest` |
| Console entry | 3 passed | Ran `.venv/bin/pytest` with `.venv/bin/python` because its shebang points to another checkout |
| Explicit cache disable | 3 passed | Repeated the disable flag, already mandatory on every run |
| Module entry | 3 passed | Also checked `-m pytest --import-mode=importlib` |
| xdist `-n 3` | 3 passed | Three local workers, `--dist=loadfile` |
| `make test` | 3 passed | Actual Makefile pytest branch with restricted arguments |

The controller saw SIG_IGN at initial conftest loading. At configuration and at `pytest_xdist_setupnodes` it had the repository conftest and default_int_handler. All three workers already saw default_int_handler **before** their own conftest import. They inherit SIG_DFL across exec and CPython installs its handler. This agrees with `xdist/dsession.py:83–90` and `workermanage.py:91–107`. A passing worker assertion alone could not establish this order.

To stay within four processes, file scheduling let two idle workers finish. The plugin closed their gateways and waited for their processes to exit before allowing the remaining worker to run the nested subprocesses. For make, `JOBS=1` and an `XDIST` override selected the serial file run. A `PY` shell function used exec for the pytest command and skipped the separate refmodel self-check. No claim about running the entire make target or three concurrent probe trees.

### 1c. Side effects

* The guard at `conftest.py:33–34` runs at import. Ordinary startup, a custom Python handler and an explicit SIG_DFL all kept their dispositions in fresh processes. The guard checks the current state, so it would also override a plugin's intentional SIG_IGN set **before** import. It cannot tell how that state arose.
* An ordinary foreground Ctrl-C still raises KeyboardInterrupt, which pytest normally handles as an interrupted run (exit 2). A previously ignoring run now responds too if SIGINT reaches it. The terminal targets its foreground process group. This change neither moves a job to the foreground nor unblocks a masked signal. The probe caught KeyboardInterrupt after import. A separate [self-send](pytest_aux/ctrl286.py) to pytest alone during the test call produced [KeyboardInterrupt](ctrl.log) and exit 2.
* Ignored QUIT and HUP stayed ignored. That preserves nohup's protection. In `pipeline/tests/test_signals.py:120–130,140–143,225–226`, both launch paths use `_dispositions` to reset settable signals except the explicit ignore list, skip KILL, STOP and reserved numbers 32–33, and clear the mask. HUP delivery goes through those paths. I found no separate SIGQUIT delivery relying on inheritance. The docstring's rationale holds.
* A later test can freely change the handler. Setting SIG_IGN after import and importing again left the process and its next child ignoring SIGINT. Tests must restore their own overrides or risk changing later tests on the same worker. A first import on a secondary thread left SIG_IGN alone and raised no ValueError. There is no deferred main-thread action on a cached import.

### 1d. Which tests detect a regression

I placed the unchanged test alongside `git show HEAD^:conftest.py` in a private matching directory layout and used `--confcutdir` to exclude the real root conftest. With SIGINT inherited ignored the [result](before.log) was **pass, fail, fail** in file order.

* `test_cpython_leaves_an_ignored_interrupt_alone` is the negative control. It skips conftest and sleeps ten seconds even on a successful run.
* `test_the_run_takes_the_interrupt_again` forces SIG_IGN afresh and checks both the exact handler and the grandchild's output. Without the change it got False and ignored. The inner helper checks only stripped stdout, so an abnormal exit after printing the expected line could go unnoticed.
* `test_this_run_has_the_handler` rejects only SIG_IGN. An unrelated handler, SIG_DFL or an independently repaired worker could satisfy it. It cannot certify which handler the controller installed. A leaked SIG_IGN from another test could fail it.

There is no parent/child delivery race. The single-threaded program sends to itself inside the try. Ordinary load should not change the result. Extreme stalls can exhaust the 60 s program or 120 s probe budget. The ten-second sleep gives the control about 50 s of inner slack. A blocked inherited SIGINT would also defeat the positive probe. The timeouts bound communication after process creation. They cannot bound a hang before exec, a general risk of Python `preexec_fn` in a threaded parent such as an xdist worker. I saw no such hang.

### 1e. Other tests relying on inherited dispositions

I searched tracked test drivers, program text and conformance cases for the signal names, kill and send APIs, `raise_signal`, `pthread_kill` and `interrupt_main`, following parameterized numbers and string lookups. I did not run these build tests.

| Test | Affected delivery |
| --- | --- |
| `pipeline/tests/test_asyncio_runner.py::test_sigint` | `asyncio_runner/signals.txt:22,34` self-sends SIGINT. cancel, suppress and second rely on Runner seeing default_int_handler to install cancellation. preinstalled and replace set their own handler. |
| `pipeline/tests/test_input.py::test_at_a_terminal` | The “an interrupt” row at line 114 uses `_session` at line 205 to send SIGINT during input. A new session does not reset SIG_IGN. |
| `pipeline/tests/test_simple_queue.py::test_simple_queue[wait]` | `simple_queue/wait.txt:23` raises SIGINT from the alarm handler during a blocking get. Only SIGALRM gets a handler. |

No additional unprotected SIGQUIT or SIGHUP sends found. `test_asyncio_pipes.py::test_signal_handlers` sets the target's disposition in both its preliminary probe and `asyncio_pipes/handlers.txt`. Cases C-7-75 and C-7-143 explicitly prepare SIGINT. Merely querying SIGINT and rejected calls with invalid arguments do not deliver it.

**Part 1 — accept**

## 2. First evaluator

### 2a. Reconstruction

`git log --oneline -3 -- pipeline/l1/eval1.py` lists `43cdb7c5`, `987dff53`, `5b9de96b`. A280 reviewed the 138,346-byte file at `efd37a48`. [reconstruct.py](reconstruct.py) read that blob with git show and applied [proposed.diff](../a280/proposed.diff) in memory, checking every context and deletion at its stated position and every addition against the working file.

| Old start, length | New start, length | Verified added lines in eval1.py |
| --- | --- | --- |
| 492, 7 | 492, 9 | 495–497, native try/finally around the suspension body |
| 991, 7 | 993, 7 | 996, rename the destructor to finish |
| 1015, 7 | 1017, 7 | 1020, comprehension factory |
| 1095, 6 | 1097, 12 | 1100–1105, comprehension subclass with destructor |
| 1937, 7 | 1945, 7 | 1948, generator expression factory |

The reconstructed 138,713 bytes equal A280's trial, `43cdb7c5`, HEAD and the working file in full. No extra edits.

### 2b. A280 reruns

[compare.py](compare.py) ran the original programs serially with `.venv/bin/python -P -s` directly and through `pipeline/l1/run.py`, seed 0, oracle off. Full exit status, stdout and stderr compared without normalization. Each original runs finally, local and weak in order. All exited zero with empty stderr.

* [probe](probe.json) — equal 3/3, resumed 42 then caught GeneratorExit.
* [cell](cell.json) — equal 3/3, the late closure read 41.
* [coro](coro.json) — equal 3/3, send resumed the coroutine and the closure read 41.
* [escape](escape.json) — equal 3/3, released True while the closure remained live.

### 2c. Independent programs

* [revive.py](revive.py) — [equal](revive.json). A local finaliser saves its generator. After a completed close the later-bound token is already dead when the finaliser runs, and the recovered generator raises StopIteration. In the cyclic case close yields from finally. Both report the unraisable RuntimeError, rescue with the token live, resume cleanup at 7, propagate GeneratorExit and release the token. The reviewed base instead raised UnboundLocalError on resumption. The new outer finally correctly waits for actual body exit.
* [late.py](late.py) — [equal](late.json). Closing a suspended coroutine reaches another await in finally. The first close raises RuntimeError. The unrelated object remains live and the closure has yet to be constructed. The second close creates the closure during unwinding and updates its cell. Both sides return None, read 42 through the escaped closure and release the unrelated object.
* [comprehension.py](comprehension.py) — [different](comprehension.json). A generator expression yields a lambda capturing one target and closes. With a list source containing the pair, CPython reports the unrelated item released, eval1 reports it live. A generator source that yields the pair without retaining it gives agreement. The eager list comprehension suspended in an await agrees too. The distinction is ownership of the source.

**Ordinary trigger for the hold.** The [reduction](exports.py) needs no GC calls, weak references, finalisers or frame inspection. It reaches a difference on normal exhaustion using one-dimensional byte views covered by `docs/dialect-spec.md:119`.

```python
buf = bytearray(b"ab")
callbacks = list(lambda x=x: x for x in memoryview(buf))
buf.append(99)
```

CPython allows the append. Eval1 raises BufferError until the callbacks are dropped, although their defaults contain only integers. The [full control](exports.json) also tests early close, a separately owned view and an asynchronous generator expression. Both block resize while the expression is suspended or a named view is held. Only CPython permits it as soon as the last legitimate owner goes away in these rows.

**Cause and attribution.** The frontend gives a generator expression its source (`.0`) and its separately acquired iterator (`frontend.py:2574–2578,2657–2665`). Eval1 moves hidden parameters to `scope.temps` at lines 699–701. The loop takes the iterator. The source remains in that dictionary. An escaped lambda retains the scope through its evaluator callback, even when it uses only a default. `_ComprehensionFrame.__del__` calls `finish()`, which only replaces `scope.vars`. The source therefore outlives the frame. The same outcomes on `efd37a48` show this predates A280's patch. The patch fixes the resurrection defect. The hold concerns the remaining observable frame-release error.

**Exact change to lift the hold.** Apply [release-source.diff](release-source.diff) at `pipeline/l1/eval1.py:1104`. In `_ComprehensionFrame.__del__`, before `self.finish()`, transfer only a generator expression's source from synthetic storage into the frame-owned mapping. This leaves any separate owner intact and lets the host release the source with the frame.

```python
        node = self.scope.node
        if node.name == "<genexpr>":
            self.bindings[".0"] = self.scope.temps.pop(node.params[0].name)
        self.finish()
```

[check_change.py](check_change.py) ran the base, published and proposed texts in a temporary private tree with the same dependencies. The published copy reproduced the checkout on all eight programs. The proposed change matched CPython on all eight, including all 12 A280 variants. [Complete comparisons](change.json). The checkout remains unchanged.

**Part 2 — hold**

## 3. Decoder contract

The [comment](contract-comment.diff) is clear in Python terminology and internally consistent. Capitalized `Exception` names the class. A supplier can raise a `BaseException` outside that branch, such as `KeyboardInterrupt` or `SystemExit`. The stated exception to the return guarantee lets those propagate even when the model is working correctly. “One exception” describes one category of raises, which can include both examples. This is a wording review only.

**Part 3 — accept**
