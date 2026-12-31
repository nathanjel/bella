# Packet A · S0 histories and admission evidence

A specifies a reference oracle on small closed records, reviewed boundary rules, negative fixtures and a way to reject unsupported admission paths. M, R and D still owe the exhaustive transition models, including fair cycles, reservation and weak memory proofs. V0 proves the actual sealed H closure, N2/V/RC the general closure. An A signature on a rule grants no caller permission. A fixture may have only rejected product paths.

## Start order after items 73–76

All **28** coding sessions have semantic clearance. **1a** alone can start now. FIRST-SESSIONS.md reserves the two case IDs for this packet. The other 27 wait only for artifacts below. **Zero** wait for an OPEN answer. The first five rows give dispatch order, with 3a, 2a and 6a independent after step 1. Start 9a in the fourth lane as soon as available. These names denote future work, with paths relative to the checkout. Use a reader that already accepts the positive in each first failing test. An import error never counts.

|Session|Files, test first|First red test|Acceptance|
|---|---|---|---|
|1a|`refmodel/tests/test_threads_a_publish.py`, `refmodel/objects.py` (the schema and decoder may live in `refmodel/histories.py` and be re-exported by `refmodel/objects.py`)|In 1a, `test_source_required` deletes only the source from the closed binding-read control in CONTRACT §1. The publication fingerprint first runs in 1b. A permissive reader still calls it valid.|Freeze immutable typed IDs, graphs, intervals and variant API below, including issue, publication, forwarding and target. Complete record passes, omission gives HELD for source, invention INVALID.|
|1b|`conformance/cases/C-7-146_publish.py`, `refmodel/tests/test_threads_a_publish.py`, `refmodel/objects.py`|`test_foreign_release_publishes_reply` substitutes the parent's old value after the actual foreign release and acquire.|Typed case first. Match handoff.py, preserve shared identity and live overlap, distinguish 7, 8 and 11. Reject stale reply, unrelated release and wrong generation. Freeze step 1 for dependants.|
|3a|`refmodel/tests/test_threads_a_order.py`, `refmodel/thread_order.py`|`test_same_dict_cycle` accepts both old on two keys of one dict when using an order per key.|In 3a enforce within-root program order, enumerate root orders and replay fixed read sources. Separate-module 00 passes each projection. General HB follows in 3b. Defer the full visibility verdict to 3c. One dict 00 and the first of two ordered same-valued sources after both writes fail. Missing required source stays HELD.|
|2a|`conformance/cases/C-9-31_foreign_last.py`, `refmodel/tests/test_threads_a_last.py`, `refmodel/objects.py`|`test_deleting_worker_pays` moves the destructor alone to the creator.|Typed case and AZ 8 control. Require sole-edge debit, deletion on worker, destructor then newer and older dead callbacks before successor. Reject wrong payer or early callback. Leave W1 to 2b.|
|6a|`refmodel/tests/test_threads_a_handle.py`, `refmodel/thread_handle.py`|`test_synthetic_is_live` reclaims worker state at the first successful synthetic join.|Accept AZ 1 with live state through go and real cleanup later. Reject early reclaim, future cleanup edge, duplicate OS join and ownership by recycled ident.|

|Sessions in sequence within step|Start after|Work in order|
|---|---|---|
|1a 1b|case reservation|schema, publishing case|
|2a 2b|1b|deleting worker, W1|
|3a 3b 3c|1b|root replay, causality, x86 visibility and forwarding|
|4a 4b|3c|joint intervals, scans and prefixes|
|5a 5b|3c|launch and lock family, queue and join|
|6a|1b|completion and reuse|
|7a|6a|both shutdown scripts [76]|
|8a 8b 8c|2b|cut membership, rescue and rivals, traversal limits|
|9a 9b|1b|symbol mapping, closure negatives|
|10a 10b 10c|9b|path and denial, polls, detachment|
|11a 11b 11c 11d|4b and 5b|four fixture groups below|
|12a 12b 12c|merged steps 1–11|provenance, replay, signatures|

A proves the model examples and records requirements for future evidence. It does not choose a stack, representation, platform order for arm64, native fallback, release cap or optional API. Use distinct simulated cost branches for L19. Require HELD on the real unpriced branch. Preserve exact pending output. Record missing native, machine-code and integration proofs as explicit denied paths. Neither a positive model nor the manifest signature opens them.

## Working arrangement

Use one worktree per numbered step, with its sessions in order, based on its listed predecessors. Use the same frozen checkout for intake evidence. Use the case and test reservations in FIRST-SESSIONS.md. C takes review IDs from the then-current log at integration. All twelve test modules, both cases, the thread_* modules and data files are new. Create refmodel/tests/data and validation/thread_a. The named APIs below are proposed. C alone updates registries. R = refmodel/, T = `refmodel/tests/test_threads_a_<stem>.py`, V = validation/, VT = `validation/tests/test_threads_a_<stem>.py`. Create the named test first, then the minimal pure Python code or data to pass it. Start each session with a minimal reader that accepts the positive and cannot yet distinguish the one-fact mutant. In 1a the first permissive decoder can be test-local and accepts omission as raw input before typed construction. Replace it with the real predicate and check positive acceptance as well as the exact verdict and reason. Require the targeted rejection code after implementing the predicate. A missing import is no evidence. Use the four CONTRACT §1 results for all history predicates, including HELD with a missing predicate or authority and PREFIX with live obligations. A negative must fail for the intended missing fact with all unrelated fields intact. Exercise the new module alone and the corresponding pin fragment, record outcomes, pending legs and changed files at handoff. No header, product logic, scheduler, builder, public start, stop-list edit, baseline blessing or edited golden in any step. Only the integrator takes shared files. The session bounds below budget one small test/negative pair or parameterized family and its local implementation per session, reusing the supplied records. Packet-level review, checks, merge and caller investigation are separate from these coding time boxes.

1. **Publish fingerprint and event schema** · 2 sessions, first. Start T publish with the schema test and freeze the record and fixture API in R/objects.py. Add the typed `conformance/cases/C-7-146_publish.py` before implementing `check_publish` in `refmodel/histories.py` and exporting it from `refmodel/objects.py`. Use a253/handoff.py as pin evidence. Parent holds primitive lock, installs ('parent',7) plus shared [3,5], then starts. Require child to observe both fields and alias, append ('reply',8) and **foreign release**, remain alive on go. Parent must see reply after acquire while live IDs differ, then set go and read a distinct ('end',11) after real join. Compare relations only. Accept recorded success. Record the parent’s read after reacquisition explicitly. For the stale mutant use the consistent prior version, payload and source so only publication fails. Reject swapped generation and unrelated release in separate controls. Record dependencies, grants, intervals, ownership IDs, initial and final graphs, poll counters, PO index, invocation phase, root set, before/after versions, read source, cause, result/error and ownership delta. Do not equate lock acquisition with completion or rely on a child-ready signal to publish reply.

   **`check_publish`** · Freeze immutable schema, typed interfaces and event vocabulary first. Then implement the typed case and exact fingerprint check. Leave general matching to 5.

2. **Foreign last** · 2 sessions, after 1. T last and `conformance/cases/C-9-31_foreign_last.py`, then R/objects.py accounting helper. Creator puts the sole X in a list and keeps only weak handles. Worker deletes index zero. AZ 8 uses clear and local cleanup as a separate control. Require before → __del__ on deleting thread → newer then older callback there with dead target → next statement sees plain weak dead, before real completion (handoff.out and AZ 8). One strong edge per real input, one debit per obligation, zero speculation. Reject owner-queued death and callback before destructor. Add item 10 contrast with **no** destructor or callback, sole replacement, plain upgrade before payment survives, after unrescued payment fails. Link removal and zero by debit ID. Reject a success explained solely by delayed clear. Do not implement biased counters, generalize to clear or test by retaining X.

   **`check_last`** · Normal last drop and typed case first. Then W1 before, after and no-rescue accounting.

3. **Order predicate** · 3 sessions, after 1. T order, then R/thread_order.py, pure functions over step 1 records. Start with within-root program order in 3a. Check C3 both old independently on separate modules, reject same-root both old and reading backward. Check circular justification in 3b and full cross-root visibility in 3c. Enumerate small root permutations subject to fixed reads-from IDs, check HB, dependency and visibility cycles separately per CONTRACT §1. Recorded source, generation, grant and version are fixed. A required source cannot be inferred. Only fields declared hidden by the fixture may be enumerated. Hold missing evidence. With two ordered writes of 7 and a read after both, accept the second source, reject the first and an invented third. Exercise [75] on x86-64, distinguishing target proofs from policy. Do not implement as one PO-respecting sort or relax transaction status words.

   **`accepts_order`** · Root enumeration with version replay. Then HB and anti-invention. Then issue, visibility and forwarding per CONTRACT §1. Accept C3 00 with and without own 11 and C3 11. Reject a peer forwarding a pending store. Accept message 01 and dual 01, reject message 10 and dual 10 on x86-64. Reject a handoff crossed by a buffered write. No approval of an arm64 mapping.

4. **Joint operations** · 2 sessions, after 3. T joint, then R/thread_joint.py. Feed step 3 one vertex on every participating root. First reject reciprocal extend lengths (2,2), then accept both legal orientations, self-extension and two real appends. Reject a validation-only copy when a peer changes source and observes unchanged destination before publish. Include count across a slice flip, view/backing alias and stale cursor position in the same tiny table. Accept valid partial error prefixes only when tagged by path. Do not model paged storage, retries or all container algorithms here.

   **`check_joint`** · Joint intervals, self and observer first. Then scan, cursor and error prefixes.

   |Dispatch and input|Required transition or error prefix|One-fact rejection|
   |---|---|---|
   |Exact reciprocal extend [1],[2], or self [1]|Lengths 2/3 or 3/2, self [1,1] from one preimage|2/2, reread self or validation gap|
   |Two appends, or count(1) over [1,0] → [0,1]|Both appends once. Per-item scan gives 1 or 2 in this direction|Missing append or scan 2 with second load before flip|
   |Mapping view and live cursor over keys 1,2|View sees current backing order. Each pull advances once. Growth before pull gives sticky RuntimeError, unchanged input yields 1,2 then exhaustion.|Reused position or a key after size error|
   |Supplier yields 7 then raises LookupError into extend of [0]|Append 7 once, keep [0,7] at supplier error|Same error with [0]|
   |Same supplier into slice replacement of [0]|Materialization fails before publication, retain [0]|Same error with [0,7]|
   |Generic dict update into {} from iterator yielding (1,7) then (2,)|Insert first pair only, ValueError unpacking second|Same error with empty destination|
   |Mapping keys 1,2 with getitem returning 7 then raising LookupError|Insert 1:7 before second subscript error|Same error at keys or second insert|
   |Pure exact dict source update|One joint success. Keyword and exact pair-list paths HELD pending classification.|First-entry-only success|
   |Exact set intersection_update with failing iterable after one yield|Private result discarded on supplier error, destination unchanged|Visible partial replacement|

   Include the TS line ranges from CONTRACT §2 as required manifest keys. Test a pure sort showing empty and hiding partial order, a stalled writer with an unlocked read, and a missing second guard on a direct bytearray slice. Test both directions. Stall the reader and require a competing modification to publish. Stall the writer and require eligible reads to proceed. Include suspended list scans and set comparisons. Require same-object progress. Bind the tiny fixtures to CONTRACT §1 with one substep per stated pull, call, failure or publication. For callback paths record the required exclusion interval, valid suspensions, live aliases, revalidation on return or error and call counts. Stop at the actual failure. Return HELD for unproved exclusion or atomicity. Carry the constructor, sort, codec and view-release controls in CONTRACT §2 to R/B5/B6. Withhold unlisted dispatch and prefix combinations.

5. **Handoff matching** · 2 sessions, after 3. T sync, then R/thread_sync.py. Write table pairs with an isolated preceding write and following read for launch, actual unlocker to grant, set to satisfied wait even after clear, condition reacquire including a change after notify, matching put to delivery and cleanup to join. Require stale read rejection for each, plus a two-hop edge. Use initial payload 0, write 7, no competing write, source fixed. Only 7 passes after the actual edge. Verify that every matched grant carries its own resource and generation. Delete just the handoff or substitute timeout, unrelated queue item, failed acquire or synthetic signal to remove the guarantee, retaining any independent lock edge. Compare the edge set itself on deletion. Reject two grants without release. Never manufacture a stale outcome that contradicts other edges. Do not implement OS waiters.

   **`publication_edges`** · Launch, lock, Event and condition first. Then queue, join and transitive negatives.

6. **Completion and reuse** · 1 session, after 1. T handle, then R/thread_handle.py. First load a minimal transcription of AZ 1, requiring ready → _set_done → join None and done true with worker state still in exception map (distinct from Thread membership in the active map), no leaving, go false, Linux task present where observable. Only then allow go, leaving, worker cleanup, map removal and, where observable, task disappearance before rejoin. Track the native right and generation owner explicitly even where pin observations give only booleans. Reject early reclaim, publishing future cleanup and double OS join/detach. Simulate a fresh generation with the same ident, rejoin old handle from new worker, keep new alive, reject self-join by generation and stolen ownership. handoff.out actually recycled once, never require recycling on demand. No numeric ID matching, Linux-only evidence on other platforms or native handle changes.

   **`check_handle`** · Transcribe the handle protocol and simulate reuse. Use runtime/prelude/_thread.py:424,443,450.

7. **Second shutdown** · 1 session, after 6. T exit, then R/thread_exit.py. Start with AZ 12 ordered events. Pin-only branch, public lookup 1 → preregistered 2 then 1 → late non-daemon launched with main apparently dead → older ordinary callback → public lookup 2 releases worker → later registration runs. Require finalizing false at observed points, reverse hooks once, repeated native joins and new ordinary snapshot after clear. Reject caching the callable, skipping a second pass with a pending callback or worker, admitting a start beyond final fence or treating registration during a draining snapshot as registration after clear. The isolated manual fixture for P must separately reject a start inside an ordinary exit handler with catchable RuntimeError before native launch (library/atexit.rst 47–53). Use again.out as the product positive, where a destructor at clear registers another callback and the second lookup sees a replacement function. Reject a policy that skips the second round just because a handler launch is forbidden. Accept one pass with empty tail. Make no general promise about registration within cleanup. D-83 [76] includes direct, helper, captured and raw launches. Reject even a launch followed by RuntimeError. Accept construction and ordinary joins subject to their own checks. No actual process shutdown, daemon unwinding, blanket leak or new flush policy.

   **`check_shutdown`** · Check two fixed shutdown scripts and the empty-tail control. Use installed threading.py:1696.

8. **Collector cuts and work limits** · 3 sessions, after 2. T cuts, then R/collector.py with independent, pure assertions on two small snapshot records. First reject a trial with missing detached root, missing service acknowledgement or plain weak upgrade in the gap after rescue closure. Include loss of a root between request and first cut, and a new rooted edge before cut two. AZ 7 requires weak callback then cyclic finalizer, joined rival and recursive calls both returning zero without collecting, newly made cycle live through outer return, dead after next collection. Reject callback inside a stop. Use the bounds below with a chain, cycle and duplicate root. Do not replace existing single-thread trial deletion or design production scratch here.

   **`check_cut`** · Membership and graph accounting. Then two-cut rescue and rival progress. Then meter duplicate and cyclic traversals. Require a successful plain weak rescue during cyclic finalization separately from W1. Reconstruct domain sizes independently of submitted counters.

9. **Caller evidence** · 2 sessions, after 1. VT callers, then V/thread_callers.py and V/thread_a/callers.tsv. First remove only ~Owned → decref_here (AC runtime.hpp:1539, now :1541 → object.hpp:481) with both endpoints present. Reject by comparison with an independently specified required-edge list keyed by variant, never generated from submitted paths. Round-trip a minimal positive subset and reject an unresolved leaf, ambiguous inline variant and stale location. Use one concrete destructor chain, both exceptional and normal, plus a negative unbound loader path. No mass approval or import of the whole graph as executable truth.

   **`check_edges`** · Historical to current symbol map and missing-edge check first. Then variant closure and unbound loader. Full reconciliation separate.

10. **Admission and poll limits** · 3 sessions, after 9. VT admission, then V/thread_admission.py and V/thread_a/paths.tsv. First fail a captured joinable start reaching an unreviewed callback and a guard wait while attached. Validate path-specific evidence and bounds below, including one resolved refusal path and a model-only success path. Reject an unknown emit-time call, hidden native bulk loop with no internal bound, retry that resets its counter, or reentry before admission. Preserve ordinary 70 on raw, aliased and implicit starts until P. No runtime opens, speculative reachability pruning or fabricated caller proofs.

    **`check_path`** · Path closure and refusal. Then nested budgets. Then detach and reentry. Use runtime/prelude/_thread.py:612–49, installed threading.py:36,1142 and pipeline/tests/test_thread.py:317–319. For each of start_new_thread(print, ()), start_new(print, (), {}), start_joinable_thread(print), the captured joinable alias and first implicit pool submission reaching launch, require the ordinary pre-P path to emit `bella: not implemented: creating a thread (the threads milestone, [P2+])` once, status 70, no worker or successor. Reject a success flag masquerading as refusal.

11. **Policy fixtures** · 4 sessions, after 4 and 5. T policy, then R/tests/data/thread_a_policy.json and R/thread_policy.py. Start with L1 exact global 2 versus allowed 1, reject 1 under a surrounding lock. Encode the 32 rows of D-81 as short positive and wrong-mechanism tuples using CONTRACT §5 and pin.jsonl. In particular distinguish read from assignment in L7, peer read in L11, default binding in L16, changed alias in L17, old binding identity in L18, both L19 branches and middle key in L20. Accept S1 in reference replay (val/a261/reruns:4) while retaining the historical sample. Check flags in four phases, getter default and separate E-09 terminal expectation. Use the additional §5 applications and retain the conditional proof gates only where called for. Do not execute dynamic pin harness code in the dialect, assign permanent D numbers or use a blanket output mask.

    **`classify`** · 11a L1–7 and Q4/5/8/11, 11b L8–15 and Q2/6/7/7a/9, 11c L16–20 and Q10 plus AY8 and Y1–4, 11d Q3/1c and message replay from 3c, personality and stop. Reuse the step 3 and 4 predicates.

    Use §5's roles and pin outcomes. For each ID supply separate tags for contested site and error, acquired and dropped identity, peer action and result, and branch evidence (mode and signed item or exact path, plus work proof for 34). Change each independently to a different site, missing ownership, wrong peer or unsupported branch. Contradictions fail, missing evidence is HELD. Include the following targeted mutations even for equal final values.

    |ID|Required distinguishing event|Reject|
    |---|---|---|
    |L1|Two loads of zero, two stores, lock control|Locked 1|
    |L2|Same plain instance throughout|Second load from another receiver|
    |L3|Class store 9 between load and stale write|Instance shadow substituted|
    |L4|Delete after successful read|Reinsert after read KeyError|
    |L5|Replacement 9 between read and store|Deletion tagged as replacement|
    |L6|Shift of 9 before assignment|Store through old element identity|
    |L7|Current bounds fail on store after clear|Read error relabeled store|
    |L8|Original x plus y=1|Sum 1 from replacement 9|
    |L9|First store visible, ordered reads give 22|22 before either store|
    |L10|Both original values acquired|Exchange from a reread of the new binding|
    |L11|B wrote 2 and saw destination 0|s=0 from after A stores 1|
    |L12|Both tests None, both branch flags|Second winner with false guard|
    |L13|Both true, one pop then IndexError|Error at truth test|
    |L14|Both present, losing deletion|KeyError at membership|
    |L15|Both present, losing remove|KeyError from discard|
    |L16|Selected old retained to bind after default change|1 bound to new|
    |L17|Extension visible through alias on failed assignment|Alias unchanged on that path|
    |L18|Original dict mutated then rebound over replacement|Restored binding points to copy|
    |L19|Certified branch, growth between pulls only for costly error|Error on free branch or same-size excuse|
    |L20|A gets 1, B gets 2 then grows, A fails|B takes 1 labeled middle key|

    For L11 include 22 when B reads after the copy of 2. For L20 include each possible key taken by B and both growth before A’s next pull and delayed growth after exhaustion. Reject success past growth before a pending dict pull. The following are additional independent mechanism tests. Every positive still needs the actual role script.

    |ID|Required distinguishing event|Reject|
    |---|---|---|
    |Q3|Both stores before either cross-load for 11|Peer read supplied by an unissued store|
    |Q1c|Both readers straddle both writes for dual 01|Dual 10 on x86-64|
    |Q2|Read a before and b after swap for 11|Both reads before swap yielding 11|
    |Q7|10 with reads between chained writes|Second target stored first|
    |Q7a|01 with first read before writes|01 with both reads after writes|
    |Q9|01 with intervening field update|10 on unchanged identity|
    |Q4|Positive membership then delete then failing read|KeyError at test|
    |Q5|Both tests see absent before either insert|Second success after observing present|
    |Q6|Both original fields read before copies|Exchange after reading a replacement|
    |Q8|Two reads of 2 and two writes of 1|Second decrement reads 1 and stores 1|
    |Q10|Original set intersected and rebound|Restored binding points to a copy|
    |Q11|True list test then clear then failing subscript|Error at truth test|

    M accepts 01 and rejects 10 on x86-64. AY8 accepts 2 only with the two actual ones. Y1 accepts equality with two reads of zero. Y2 accepts 21 and 00 with their distinct read positions. Y3 rejects exchange. Y4 accepts exchange only on the split view path. Keep Y5 preimage. Use a254/visibility.out as the obsolete own-read negative for the checker, never as the [74] oracle.

12. **Join the evidence** · 3 sessions, after merge of 1–11. VT sign, then V/thread_a/manifest.json and V/thread_sign.py, plus integration-only review-log entries. First reject missing policy, pin provenance, budget key, unresolved required path and stale input digest. Connect one valid publish and one valid foreign-last history to the signed rules and one invalid variant of each. Bind AC/AX/AY/AZ versions, review IDs, owners and open stops. Require exact typed/boxed and lean diagnostic control keys by architecture, phase, denominator and directed cell (AX panels and cells), two item 6 checks, separate test product keys, AZ results.jsonl record IDs 13–15 with real blocked entry, post, wake, return and close reserved to Z0. Hand off model tests and signature report with unresolved paths denied. No pricing, certification of all sites or signature by default.

    **`check_manifest`** · Provenance and denominator. Then integrated histories including all ten worked cases in CONTRACT §1. Then review and signature checks. Bind each path to a closed mode, owner, required signatures and negative ID. List [8–23,25–39] as applicable, [6] for frames and [73–76]. Bind D-81 through D-89 including conditional D-81/L19. Include all D-81 rows and TS obligations, D-82 forwarding and D-83 exit. Reserve later GCC proof IDs by target and variant, including missing and reversed-access negatives. Verify only the required fields and rejection of missing evidence in A. Keep native alternatives 17–19 conditional. Record the later gates in OPEN by ID without selecting any. Fail publication for any unsigned required row, missing branch proof or unclassified path even if every file exists. Sign exact subsets only. The intake tables below are required manifest rows.

## Evidence required by steps 8–12

* Use AC sites.tsv/edges.tsv as discovery input, with path, content digest, symbol, kind and source span including column/occurrence for a collision. Reconcile all 52 R13 labels, V2 intervals, AC additions and previous F/S/T/A origins through gaps.md, distinguishing observed lines, address/compare/bind and calls. The graph's 12,739 unresolved edges among 262,467 preclude blanket clearance. Overlay only reviewed chains on the 211,098 sites. For each admitted root demand forward closure and reverse caller proof under the exact build, macro and dispatch variants, with reason and reviewer for every excluded edge. Re-anchor on current code and invalidate stale signatures. AC imports.cpp:75/594 now points by symbol to :77/596, prelude_annotate_rt::module_body. Include pipeline/staging/annotate_rt.py and the generated target before resolving. Check every possible body(ns) route. Unknown stays closed. The versioned ledger belongs to the manifest. Reconcile F/S/T/A origins individually (5,400 function tags, 446 declarations, 86 tables, 3,997 a217 hits, 9,929 references to 9,843 IDs), R13 52 labels/90 spans, V2 14 groups/40 spans and 14 AC groups. Keep totals and origin-to-ID mapping, one disposition and named owner for every open row. For each edge record variant ID, reader, writer, ownership on entry, success and exception, acquisition and release order, guards, callbacks, timed and untimed waits, retry lifetime, negative ID and reviewer. Compare against an independently frozen obligation set by variant including implicit exits and unreachable proofs. Missing or unknown edges fail even when entire paths are absent. Review V1 selection-to-share and unwind borrows. Keep pending owners through V0, N2, V and RC.
* Distinguish product, test fixture, H, subsequent sealed expansions and P. Root each at actual direct/aliased/raw, captured joinable, pool, callback, import, native return, exception and exit entry. Carry phase, owner, last writer, stable input on success/error, lock scope/order, moves, weak/death, lifetime through unwind, detach, reentry and poll proof. Require TLS nonescape, frozen pointees and no lazy write, main-only caller proof, no last drop or call under an internal implementation guard, independent proof of each required object critical section through callbacks (CONTRACT §2), released claims before parking, no Python heap use while detached. Record release paths for both Ref variants, lowered method selection to share, Code exit, first personality/decimal guard, queue timed/untimed sleep, both terminal flush exits. Flag named unresolved paths for S1/N1, S2/W, S6 and V0/V. A signs the evidence format and classified reachable examples. It cannot certify a later implementation by inspection of a draft.
* For every admitted loop bind AC poll_unit/limit to a nested bound. Start with zero attached waits, check after at most one claim, service, debit, retry or callback boundary, 32 simple steps, probes, limbs or backedges, 4096 bytes of bounded native bulk. These are AC hypotheses, never measured time or a license to multiply unbounded inner work. Count failed attempts, split or separately prove indivisible regions, preflight long operations, serve a pending request at the next eligible check, recheck before park, no additional Python signal checks. Any OPEN, exceeded bound or hidden wait rejects admission. Bind each loop ID to the unit, limit, entry preflight, next service point and reset only after an eligible check servicing any pending request. Start counters at admission, carry charges across calls, failed retries and nested loops until that check. Sum inner work by actual multiplicity in each enclosing interval, including BN limb loops, SRE dispatch and native bulk. Do not multiply independent allowances. If the next chunk would exceed a limit, split and check before it. Reject a second transition, step 33, byte 4097, unbounded inner work or a skipped next service.
* Replace AC's OPEN stopped traversed-edge limit with a graph budget per cut. Count states including pending and detached S, root slots and pending obligations R, candidate slots including duplicates and tombstones C, reachable nodes V, traversed slots E with multiplicity (including weak links and container capacity scanned), and any additional scratch slots initialized or restored. On the fixed cut charge one visit per slot per declared pass. Enumerate membership/roots/candidates once, mark and enqueue each node once with a visited bit, subtract edges once, propagate live reachability with each marked node expanded at most once, partition and disconnect once, restore once if required. Each pass over a given domain is capped by that domain's recorded size, sum the pass bounds, charge any extra pass separately before admission. No recursion through Python or unbounded hash retries. A six-pass model may use at most six times the sum of those domain sizes in visits, by construction. Recompute sizes on cut two. Reject a rescan per incoming path, missing root, unbounded allocation, late failure without completion reserve or a dependency on an unacknowledged worker. Outside cuts callback work has its own polls. K measures both pause distributions and footprint, no fixed millisecond promise. Rebuild S,R,C,V,E and scratch from the frozen graph and enrollment records for each cut, independent of submitted totals. Require a counter and visited slot IDs for every pass. Compare coverage and individual limits before summing. Reject one extra visit even if another pass came in under budget. Six passes alone proves nothing.

## Step 1 fixture types for the step 12 manifest

Freeze these signatures for model records only. Use distinct immutable IDs for Generation, Epoch, Resource, Root, Version, Source, Event, Edge, Claim, Reservation and Grant. Deadline is an absolute monotonic tick or None. Reason is grant, timeout, interruption, cancellation or shutdown. Owned carries a live Edge and generation. Error carries owned exception, site and chain. Bind all records to generation, sequence, operation, variant and epoch. Check every transition against CONTRACT §1 and §3.

```text
admit(Generation, Epoch) -> Active | Refused
detach(Active, Roots, Epoch) -> Ticket
return_from_native(Ticket, Epoch) -> Active | Quarantined
prepare(Active, Resource, Deadline) -> Wait
arm(Wait) -> Armed | Outcome
grant(Wait, Grant, Event) -> Outcome | Compensate
cancel(Wait, Reason, Event) -> Outcome | AlreadyGranted
claim(Active, tuple[Root,...]) -> Claim
validate(Claim, tuple[Version,...], tuple[Source,...]) -> Validated | Retry
take(Validated, Edge) -> Owned
abort(Claim) -> Released
writer_prepare(Active, tuple[Root,...], tuple[Owned,...]) -> Reservation | Error
publish(Reservation, tuple[Version,...]) -> Commit | Retry
retire(Commit, tuple[Edge,...]) -> Paid
transfer(Generation, Generation, Owned | Error) -> Receipt
cleanup(Active, tuple[Edge,...]) -> Clean
terminal(Clean, Event) -> Notification
synthetic(Generation, Event) -> Notification
```

Ticket holds published roots and epoch, consumes Active until admitted return. Wait includes generation, resource, absolute deadline and attempt. Outcome carries reason, causal event and grant if any. Armed retains the same Wait. Match once even before park. Timeout and interruption cancel against the original deadline. Validation keeps claims until take or abort, retry aborts without ownership. A failed prepare or publish rolls back reservations and returns inputs to the original owner. A successful publish transfers inputs once and names displaced debits for the payer. Require owned result or owned error exactly once at Receipt. Synthetic carries no Clean proof. Later ABI freezes remain PLAN 202/204.

## Step 12 · AC required rows

All rows are **pending** implementation evidence. The owner must close each reachable row on the exact build before admission. Each row ID also names its single-change negative. Preserve PLAN 119, 166–69, 286–92 and 428 in full, including pre-header models, conflict and failure paths, emitted code, certificates and later closure proofs. Discovery signs none of them.

|ID and owner|Input|Forced order and required effect|Reject|
|---|---|---|---|
|AC01 N1/S7|types.cpp:3134–36 errno_map|Pause first dictionary fill, contend and request cut. Record table shape, initializer wait and deep freeze separately.|Premature ready or lazy pointee mutation|
|AC02 N1/S7|ops.cpp:1873–74 intern|Compete on first names under cut. Separate table shape, guard wait and frozen reachable strings.|Duplicate identity or const-only clearance|
|AC03 S1/N1|unwind.cpp:108 personality|Stall first resolution, peer throws and requests cut. Exercise failed initialization and retry.|TLS-only clearance, stranded waiter or partial handler|
|AC04 S1/N1|decimal_core.hpp:129–35|Race first trap and allocation settings against cut, inject failure then retry.|Partial settings, unacknowledged wait or premature freeze|
|AC05 D/S6|call.cpp:748–756 stop_where_nothing_leaves|Reserve saved sink once before peer wake. Block stdout then reenter or fail flush. Preserve prior prefix and _Exit(70).|Lost output, duplicate diagnostic or wrong refusal prefix|
|AC06 D/S6|call.cpp:5549–56 outer catch (was 5483)|Same schedule with nested NotImplemented and return 70. On **each** route test both `bella: refused: ` and `bella: not implemented: ` separately.|Wrong prefix, second reporting right, missing line or wrong status|
|AC07 S2/W|queue.cpp:173–81 and signals.cpp:468–79|Timed and untimed prepare, grant before park, separately notify main without completion. Race deadline and EINTR.|Missed wake, false completion or second terminal|
|AC08 R/S7/I|imports.cpp:77,592–98,1067 load_match and prelude_annotate_rt|Distinguish bind, compare and body(ns). Verify pipeline/staging/annotate_rt.py and generated C++ body. Recurse, fail while waiter and collector contend, roll back and retry.|Address taken as invocation, unresolved route or stuck unit|
|AC09 V0/V|pipeline/l4/lower.py:256–59, runtime.hpp:2092 method_at → Owned::share|Force replacement between selection and share. Compare generic owned selection and both emitted paths through calls and throws.|Stale borrow, extra cache hold or shifted last use|
|AC10 V0/V|runtime.hpp:1541 ~Owned → object.hpp:481 decref_here|Throw while temporary is sole owner. Compare normal exit and unwind. Check dead weak observer by end of catch and separately actual payer. Race a legitimate upgrade separately.|Missing debit, surviving unrescued target or wrong payer|
|AC11 V0/V|object.hpp:523 and :525 ~Ref|Move then throw under each variant, normal control too. Require one debit on true payer and end-of-catch weak state.|One missing variant or double debit|
|AC12 V0/V, S7/S6|runtime.hpp:384 Code exit|Race first introspection across closures then explicit end-of-process release under D-19.|Ordinary last-drop substitution or duplicate Code identity|
|AC13 B6|cursor.commit, generator.enter, R13.07/11|Expose tuple, advance during callback. Force foreign close while running.|Reused visible tuple or double running claim|
|AC14 S5|context.enter, token.consume, R13.47/48|Race duplicate entry and token reset across owners.|Two entries or repeated or foreign reset|
|AC15 U/N2|asyncio.cpp:206,286,335,410,651,748,1215 future.commit, loop.transfer|Race orphan transfer, cancellation, callback publication and awaited-by change. Snapshot then post after unlock.|Two completions, missed callback or post under guard|
|AC16 M/B1–3|credit.claim, unique.reserve, weak.try_take, death.elect|Race two payers and late upgrade through revival, reload at final drain, notify outside guard.|Double death, wrong payer or ignored mode change|
|AC17 R/B4–6|read.validate_take, page.publish, writer.publish_retire, edge.drain|Exhaust pages, recycle with two leavers and abort between samples. Validate all versions before take.|Stale generation or reader pays displaced edge|
|AC18 W/S4|signal.reserve/ready, timeout.publish, accept.fallback, poll.enter|Interrupt publisher, wake main. Close during retry with fd lease, private vector and saved errno.|Spin, retarget, lost errno or stale fd|
|AC19 F/S7, N1/S1|frame.publish, TLS, allocator/libc waits|Race escape and return, reentry and last foreign access at boot/exit. Exercise exhausted reserve, remote free, syscall retry and late return.|Target freeze, escaped TLS or post-fence access|

## Step 12 · AZ records

IDs are **results.jsonl record IDs** in a217/intake/z. Every adoption is pending. Preserve the reference recording separately from the authorized target. An unsupported host lacking actual idle block evidence gives HELD for 13–15. In each require select(None), no ready or scheduled work, stopping false and independent evidence of sleeping in ep_poll before posting. Observe enqueue of one handle, real self-pipe write, sole read readiness, main action, one NUL drained, shutdown and close, both descriptors −1 and selector cleared. Suppress the actual write in the mutant, never just delete a log event. Allow post_return on either side of wake, action or drain subject to the boundaries below.

|ID and owner|Replay obligation|Mutant to reject|
|---|---|---|
|1 D/S3|Step 6 synthetic ready, join while live, go then cleanup, simulated reuse|Release state on first join|
|2 S2/P|Four flag snapshots, named-only gil, length 18/22, empty child context 0 with main 1, fresh reset|Expose gil in repr or inherit main 1|
|3 S2/P|Archive conversion data only. Getter .005, [39] named stop on invocation|Return from setter or convert its argument in the implementation|
|4 W/S3|Conversion and wait matrix below|Authority before conversion, wrong callback count or timeout taken for completion|
|5 R|Pause first key on [2,1], both see [], append 3, key 2 raises LookupError, one key, restore [2,1]|Mutation ValueError wins over earlier exception|
|6 R|Pause first key on [2,1], both see [], append 3, return normally. Keys 2 then 1, restore [1,2], ValueError|Retain 3 or repeat key|
|7 M/B3|Step 8 weak callback, finalizer, joined rival, recursive loser and next winner|Rival waits or new cycle dies in first round|
|8 D/H, B1|Step 2 death, then local destructor at same ident with different current Thread, original still alive and native count zero, dead after join|Current Thread is original or cleanup after join|
|9 D/H|Target explicit context 2, hook outside at 0 can reenter 2, original ZeroDivisionError and traceback. Failed hook sends RuntimeError with suppressed ZeroDivisionError context to sys.excepthook, diagnostic nonempty|Wrong context, missing traceback, lost suppression or silence|
|10 D/S6|Single live daemon at ordinary exit. Local marker only on finalizing main, late join(0) and start PythonFinalizationError, no nested callback. Force blocked native return.|Late heap use, missing marker or unwound abandoned frame|
|11 D/S6|Unordered three locals and only raw context marker on main, raw local before context. Keep Thread contexts, no frame/finally in control. Race aliases and attaching starter with close. Preserve actual roots and storage, no universal leak.|Early aliased destruction, lost attach or context-before-local|
|12 D/S6|Two triggers in step 7, pin-only handler start and independent post-clear registration. Accept empty tail.|Cached lookup or handler start in manual mode|
|13 Z0/L4|Idle stop without pool, post_return before sender join, async generators and executor shutdown return|Missing write or join before post_return|
|14 Z0/L4|Warmed pool, bare worker 0, to_thread created at 1 returns 2, post_return before pool join|Missing write, wrong capture or early join|
|15 Z0/L4|Actual shutdown helper joins pool before posting, post_return before loop return|Missing write, early post or premature loop return|

**AZ 4.** Compare public signal.signal conversion of number then handler with raw _signal clinic conversion. Public TypeError from number index falls through to the raw retry (twice), LookupError runs once and suppresses handler conversion. Handler int raising KeyError wins. Index LookupError and oversized OverflowError precede authority on both roles. For set_wakeup_fd, warning truth before fd index, raising truth suppresses index. Then authority before range, handler and fd validation. SIGINT with object() gives main TypeError, worker ValueError. fd −2 gives main OSError, worker ValueError. Signal 0 gives ValueError on both. Lease live generation through OS delivery, Python handler on main.

Thread.join(−2) clamps and returns None while live. Separate raw negative handle wait and actual join, verify raw outcome before closing. Test NaN ValueError and infinity OverflowError on join and blocking lock timeout. Held lock (False,−1) fails, (False,0) raises ValueError. Keep absolute deadlines over retries. Force interruption, returning and raising signal handlers, held lock still held on InterruptedError, worker live and later join valid.

## Step 12 · AX and AY rows

|ID and owner|Registration and forced comparison|Reject or hold|
|---|---|---|
|AX1 X0/K|Freeze 26 base rows plus two branch additions and 14 reusable payloads from panels.tsv and cells.tsv. Include bench/general.py with [name,"1"] in bench for mandel, nbody, spectral, matmul, collatz, sieve and words, one call including ROWS lookup.|Omitted invocation, changing work, wrong eligibility or denominator|
|AX2 X0/I|Register import_cold (tiny209), import_warm (preload plus 100 hits), import_nested (a → b → tiny209), import_many (100 distinct), import_depth (pin-preflight common near-limit success and separate failing neighbor), argv []. Freeze roots and caches. All five source/work hashes pending.|Missing digest, warm preload inside hit window or tuned depth|
|AX3 X0|branch_untaken reachable but untaken, branch_unreachable statically impossible. Both use sys, argv ["0"], loop and checksum vs own old twin. Charge full machinery on proof miss. Both source/work hashes pending.|Elision on unknown reachability or comparing branches to each other|
|AX4 X0/I|Verify cold table/owner, three ordered finder scopes (BuiltinImporter, FrozenImporter, PathFinder), body outside global lock, conditional same-ref weak cleanup and empty warm log. Check AX protocol T16 predicted order, individual overrides, missing reads and stores separately.|Collapsed finder scopes, erased replacement or refusal treated as empty success|
|AX5 X0/K/J/G|Freeze directed pair, machine, architecture, mode, lowering, state, phase, denominator, ABI, candidate, revision, attempt, source and work hashes, all raw boundaries and results per launched arm including failures. Match AX protocol raw record contract. Require unrounded monotonic ns through reap and separate phase launches.|Minimum or rounded timing, stale build key or announced rather than observed park|
|AX6 A/X0|Before X0 fix diagnostic membership, branch treatment, family size m and retry spending for each K/J/G allocation 0.05/3. Single attempt s=1, with retries s=2^(-i) starting at i=1. Abandoned looks and digest changes spend the attempt.|Unplanned restart or recycled pilot|
|AY1 A/V|Version every ID × corpus row with raw, receiver-filtered, alias-filtered, lock-listed, reachable and observed columns plus source and filter digests. Reconcile 106 × 14 rows. Preserve unknown separately from zero.|Turning unknown execution into zero or use into reliance|
|AY2 A/V|Resolve 18 Thread listings to three Windows-only subprocess.py calls against Linux locks. Test captured joinable at threading.py:36,1142 despite zero literal calls.|Inferring Linux execution or omitting the alias|
|AY3 A/R/B6|Test saved list(it) adapters at runtime/prelude/posix.py:795,843 and bootstrap_c.py:798 against L20 even with no direct nested Lib spelling. Keep _pyio.py:971’s two buf bindings distinct.|Omitted adapter or false view alias|

All AX and AY implementation proofs remain pending. A requires registered obligations and negative fixtures. Consumers close evidence at their gates.

## Other retained engineering evidence

* C1–7 and S1–6 use steps 1, 3–5 and 10, then H/G for bounded service, overlap and progress. G1–4, W1 and T1 use steps 2 and 8, M/R/B3 and T/G. Keep the early sealed demonstration. L21–22 require separate print writes, short no-flush text/encoder commit, separate flush and handler locks in IO.
* D1–4 compare relationships only, preserve generation-specific ownership in D/S3 and lease live signal targets through OS delivery in W. E1–5 keep AZ 10–12 and post-clear replay. H3 requires S7’s simultaneous exception map with idle None and no peer freeze.
* M1–3 and R1–2 remain engineering. Price temporary trial sums vs permanent merge, on-demand retired-owner fold vs eager census and two independent claim designs with uncached control. No wrapping, speculative Python hold or delayed last release. K2 keeps safe minimum stack entry. K4 permits a spare only on measured gain within idle budgets. Return a demonstrated budget conflict separately.
* AY10–15 require atomic try-and-grant in S3, shared repeat(3,1) yielding 3 once and exhaustion once and count(0) yielding 0 and 1 in R/B6, bounded deque trim with no transient zero length in N0 and recursive owner/depth/final-release checks in S3 and I. Preserve the 1,000 AY11 trials and ten constructor hits as controls. Compare all 106 intake IDs against the ledger, including the 26 reference examples.

## Parallel work and sign-off

After 1 run 2, 3, 6 and 9 side by side. Then 8 follows 2, 4/5 follow 3, 11 follows the merged outputs of 4 and 5, 7 follows 6, 10 follows 9. Queue excess work when all four lanes are occupied. Only 2 extends objects.py after 1, using the frozen record API. Rebase disjoint tests before 12. Focused acceptance is the new test plus a failing control in each worktree. At integration apply CLAUDE.md checks and multi-seed model self-checks before downstream use. Leave the unsupported legs named. No header before M/R/D and the layout decision. The twelve steps now take 2+2+3+2+2+1+1+3+2+3+4+3 = **28 coding sessions**, 1–2 hours each or **28–56 hours**. Full reconciliation, checks, integration and final review remain separate. A’s entire 4–7 day allowance is 32–56 hours at eight hours/day, leaving only 4 hours at the low endpoint and zero at the high endpoint on matched estimates. Record actual coding plus integration and reconciliation, compare with the whole allowance and recut or reprice before relying on it. Do not sign an incomplete subset as complete.
