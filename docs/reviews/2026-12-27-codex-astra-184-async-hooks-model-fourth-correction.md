# A184 | Fourth firstiter review

I read CLAUDE.md and A183 first. The comparison is against local CPython 3.15.2 and HEAD 3a167a68. The private head package uses git show HEAD:refmodel/objects.py and the current test handler. I am replaying the original scripts from their own directories with all output here. Hash seed 0, bytecode writes off, serial execution.

## Throw arguments and the tests

[throws.py](throws.py) crosses five arities, three warning filters, absent/success/failure and fresh/already initialized. I primed with an undriven next before installing the test hook, saved each error across return, then tested the initialized bit by retrying with close. [CPython](throws.ref) and [fourth](throws.model) agree on 90/90, including where the warning points, the handled class at each drop and the empty model heap. methods agrees on 96/96 and owners on 60/60.

* Zero and one have no signature warning. Two through four warn first. Shown warnings identify the calling file and lines 24, 25, 26 in throws, 46, 47, 48 in methods. Ignore suppresses display. Error releases temporaries in reverse order before catching DeprecationWarning. The retry sees a first use only for a fresh generator.
* Otherwise first use initializes even at zero and four. An installed hook runs once, before the count check. Failure wins over TypeError, releases any inputs in reverse order before the catch, and does not repeat on retry. Success drops the hook result before the arity check. Neither an absent hook nor an initialized generator runs that callback here. Zero and four give TypeError, with d c b a before catch at four. No failed call makes a driver.
* Successful arities 1–3 give a driver. Its undriven RuntimeWarning precedes drops a, a b, or a c b respectively. With independent caller counts in owners, success adds one per input and one to the generator, failure adds none. Failed inputs die in caller release order, successful inputs survive caller release until driver disposal.

The methods differences at four with a successful hook, ignored/shown warning and either handler depth are fixed. In v3 and HEAD the saved TypeError kept d c b a until clearing the traceback. Moving the tuple off the named locals through the count check fixes all four. The same issue accounts for ten [reconstructed v3 differences](throws.third.diff), including absent and already initialized rows. HEAD also retained arguments on earlier failures.

[mutate.log](mutate.log) records isolated calls to the current tests. [variants.py](variants.py) makes private behavioral reversions, not an archived third source. Removing just A1 gives TypeError on the clear case while the late test passes. Removing just A2 leaves the lookup test passing and fails the late test at line 726, before it could inspect a missing list. Both fail that way together. The first test patches incref after installing a host hook, changes the slot after taking the reference, checks old ran and the replacement stuck, and restores the patch. It detects a reread affecting dispatch after incref. It does not count reads, test a counted hook or prove atomic acquisition. The second consumes the counted callback's loan, checks propagation from aclose, one host report and an empty list. It covers success only, does not verify the exact raising frame, and leaves its generator count outstanding.

## A2 | A release error can still disappear or reach a different world

**Blocking finding.** The next count does raise the copy in the ordinary cases. That count can itself run in a host destructor. It can also be the first count in a healthy, unrelated world. These are consequences of the same handoff at objects.py 413–427 and 3034–3039. A module-global list has no owner and a pop takes the error out before anyone has established that the caller can propagate it.

[silent.py](silent.py) consumes the call's count after unsetting the hook, as in the kept test. This is deliberate model fault injection. There is no operation on CPython's internal counts on the oracle side. I also give the counted wrapper a host destructor which calls incref(None). There is no handler in that destructor. With a discarding sys.unraisablehook, both CPython and v3 and v4 print

```text
0 0 drop driver frame-NoneType pending 0 tracked 0
0 1 drop caught-Oops frame-NoneType pending 0 tracked 0
```

Even the success path can go on silently. No visible report or escaping ModelError, and the failure case gives just the expected Oops. With a recording handler instead, success is

```text
ref   1 0 drop returned driver frame-NoneType pending 0 tracked 0
v3    1 0 unraisable-ModelError-NoneType drop returned driver frame-NoneType pending 0 tracked 0
v4    1 0 unraisable-ModelError-NoneType drop unraisable-ModelError-NoneType driver frame-NoneType pending 0 tracked 0
```

On failure substitute caught-Oops for driver. HEAD propagates ModelError on both. The new second unraisable is the copy. The host really does invoke the reporter, twice here. Silence requires discarded diagnostics in this example. The underlying loss of propagation dates to v3. In v4 a count in an argument destructor on failure works too ([late.model](late.model), arg and silent). A reentrant unraisable handler can itself receive and catch the copy and let the success driver through. A handler that only records the class does not consume it.

**New cross-world failure** in [world.py](world.py). After catching the hook error the script constructs and closes two independent oracle Worlds. The reference branch uses a native generator and the same World controls. From [ref](world.ref), [HEAD](world.head), [v3 reconstruction](world.third) and [v4](world.model)

```text
ref   hook-Oops created created frame-NoneType pending 0
head  hook-ModelError created created frame-NoneType pending 0
v3    unraisable-ModelError-NoneType hook-Oops created created frame-NoneType pending 0
v4    unraisable-ModelError-NoneType hook-Oops <module> __init__ __init__ incref world-ModelError created frame-NoneType pending 0
```

The error comes from the earlier heap. Creating a bare Heap does not clear it. In late.py cross-inc and cross-dec a valid object B starts with one count in another heap. Either operation on B raises with refs still one. The list is created at module import. Each normal check pops one entry, last in first out, even for an uncounted value. No reset at catch, collection, heap or world boundary. A fresh process starts empty. With no further counts and a discarding reporter a pending entry supplies no external signal.

### Exact delivery and ownership

* On success the original ModelError leaves _Lent.__del__ for the host. The next ordinary operation is decref(result) on line 3085. [late.py](late.py) records `host ModelError 1 caught ModelError Caller one.aclose._init_hooks.decref 0` versus a result and driver in [CPython](late.ref) and a single unraisable then result and driver in [v3](late.third). No driver here. The check raises before releasing result. With a counted result this strands Result at 1, live and unfinalized. With a host result the decref frame can retain it until the exception is released.
* On failure there is no result decrement. In the ordinary case the caller first catches the original Oops with Caller as context and depth 1. In [release.py](../a183/release.py) this follows the argument drop. Then invoke calls release(g), which calls decref(g). In [detection.py](../a183/detection.py) it is the explicit decref(g) at module scope. Both original programs exit 1 there, with three and zero stdout lines respectively. The latter fails before its first print. In late.py the new exception has Caller as context after leaving the Oops handler. Moving the count into that handler gives the very same Oops as context of ModelError. There is no intrinsic replacement or rechaining of the hook error by _Lent. A cleanup exception can supersede it in ordinary Python control flow.
* [releaseall.py](releaseall.py) and [detectionall.py](detectionall.py) catch at that additional boundary. I used a separate process per release row to keep skipped cleanup from leaking frame events into later rows. The CPython controls reproduce the original files and the v3 reconstructions reproduce A183. In v4 skipped generator cleanup leaves async_generator at 1. A callback explicitly raising ModelError during firstiter deallocation also strands First at 1. The detection rows now say Oops-cleanup-ModelError and tracked 1 for all reporters. The stderr flags remain True False for the kept reporter, True True for default and False False for discard. CPython has Oops, no stderr and tracked 0. No host diagnostic here goes through AsyncGenHooks.report.
* For other classes the A181 [counted comparison](counted.model.diff) is unchanged from v3. Broken from firstiter deallocation is host unraisable under Caller. CPython and v4 continue with Boom, Stop or a driver respectively, but v4 ends with tracked 1. Broken from result release propagates directly in the model, with the input dropped before catch. CPython reports it and makes a driver. The unfinished counted finalization predates v3. HEAD propagated Broken even from firstiter and left both First and Result on success. RefObject._finalize_from_dealloc sets a temporary one and calls the finalizer before marking and subtracting. A raising callback escapes those last steps. The oracle heap figure is a placeholder for a model-only measurement.

## A1 | Stable selection, separate gaps in ownership

I found a single firstiter read at objects.py 3074. After the increment, the list, delete, construction, pop and call all use that same object. There is no slot access in that expression. I found no setter-only way to redirect the call or count a replacement in place of the old callback after acquisition.

* At +3 in cycle and automatic the clear case now runs old and makes a driver instead of calling None. Replacement runs old instead of new. In automatic_counted the prior ModelError and secondary AttributeError give way to old, drop, made. The early +1/+2 collections still allow the new value or no hook, before this read. At +3 and later old runs on every row. The three threshold sweeps repeated byte for byte. Collection and drop positions still differ from the oracle. The two sides allocate different objects, so equal thresholds do not force equal interruption points.
* In switch the model alone runs a setter just after the increment. All four calls now run original and release old under Caller, with the original result or Oops. CPython has no setter at that point and keeps old to unset. In instrument the analogous 12 swap/clear rows now agree with CPython apart from the injected swap event. A183's TypeError, redirected dispatch and swallowed Oops are gone.
* [names.py](names.py) unsets the slot, checks the active caller, then saves a failure traceback and checks again. CPython has no _init_hooks. HEAD names first while running. V3 names self. In [v4](names.model) both observations give `held,self held-0 loan-False`. There is no named first, finalizer, populated list or _Lent. The host and counted weak references both read NoneType before clear. This addresses the factory frame. A callback can of course save its own receiver. Explicitly retaining the temporary via gc.get_objects or keeping the constructor frame is also different from saving the ordinary hook traceback.

### Interrupting each step

[windows.py](windows.py) records 214 rows in each of [CPython](windows.ref), [HEAD](windows.head), [reconstructed v3](windows.third) and [v4](windows.model). I used disassembly and instruction monitoring to switch immediately after the read, the two attribute loads inside incref, the count store, list assignment, delete, _Lent construction and pop. The setter runs directly, from a collected cycle's destructor or from SIGUSR1. A separate trace changes the slot at incref call and return. I crossed host/counted, clear/replace, success/failure, then tried six raising signals. A host anchor lets me inspect even the dead counted wrapper without taking a model count. CPython has no such helper instructions. Its control changes the slot at entry to old. A missing stage in a historical model falls back to the same entry control. In v3 read targets the read feeding the loan.

| Setter point, counted success | CPython | Fourth | Origin |
|---|---|---|---|
| After read or on entry to incref | old drop made | drop ModelError | HEAD too. V3 also has unraisable AttributeError on partial construction |
| After loading alive | old drop made | drop dead-1 old made | HEAD too |
| After loading refs | old drop made | drop dead-2 old made old-1 | HEAD too |
| Count stored or incref returning | old drop made | old drop made | V3 could call new or None |
| List, delete, constructed loan, pop | old drop made | old drop made | No changed dispatch |

With a failing original, Oops replaces made wherever old runs. All host rows with a returning setter agree. The 40 differences with returning setters are on the counted path before acquisition finishes. **A host reference protects the wrapper but does not increment a model count.** The setter can drop the last count. Before the live check this is detected. After the load the stale True permits a call on an already finalized object. After loading refs, the stale one becomes two and the eventual decrement leaves one on the dead, untracked old object. V3 could instead call the replacement in these last two windows. The replacement's own slot count was correct in v4. This is a general non-atomic incref problem, independent of rereading firstiter.

**New interruption exposure.** With a setter that also raises Break, CPython's entry control gives `drop Break frame-NoneType`. At count, list and delete v4 gives `Break old-1 frame-NoneType tracked-Old-1`. After construction or pop the loan is released. HEAD already leaked at the count store. The extra steps before the release object exists are new. [constructor.py](constructor.py) isolates this with a trace at constructor entry and return. CPython and HEAD have no such constructor and give original, made, tracked 0. Changing the slot without raising now works at both points. On entry plus Break, v3 gives drop, arg, caught Break, unraisable AttributeError, tracked 0. V4 gives arg, caught Break, unraisable AttributeError, **First 1 tracked 1**. The count was moved before the constructor and the held slot has not been assigned when the trace aborts it. On return plus Break both models release it. This is an actual new leak under a forced interruption, related to the preexisting interruption issues below. It does not require the count theft used for A2.

