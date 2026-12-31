|Point|Verdict|Reason|
|---|---|---|
|1 Fidelity|hold|The four decisions and quotations survive, but the costly L19 branch would register the same shape twice.|
|2 Library guarantees|hold|Make writer progress explicit and close the duration-lock and callback ambiguity.|
|3 x86-64|accept|The conditional lowering argument works. The pinned linked proof remains a later gate.|
|4 Register and lint|hold|Keep L19 inside D-81, correct the M citation and report the lint's actual discrimination.|
|5 Open decisions|hold|All 24 old questions are accounted for. Several evidence gates can prevent or delay the required return.|
|6 First sessions|hold|1a is clear after reservation. Step 11 needs the step 4 artifacts too.|
|7 Milestones|accept|All 24 cells reproduce as conditional estimates. No measured schedule saving from 73.|

# Independent review, 2026-12-30

Draft names without a directory refer to val/a259. C means CONTRACT, W means WORDS and Δ means PLAN-DELTA. PLAN is val/a217/PLAN.md. Pin and more files are in val/a253. Earlier item numbers refer to val/a253/ANSWERS-core.md. AZ is val/a217/intake/z. Manual paths are relative to val/langdef/doc-3.15.2. Line numbers refer to the supplied revision.

I read CLAUDE.md first. This was an offline document review. I used the GIL CPython 3.15.2 pin with PYTHONHASHSEED=0, -P -s and bytecode writes disabled for the Python probes. The files named below without a directory for experiments are in val/a261. I did no project build, suite run, tracing, debugging or git operation. The machine compiler differs from the image. No implementation gate is certified here.

## 1. Decisions and scope

|Decision in ANSWERS-core-2|Where it landed and what I checked|
|---|---|
|73 lines 4–13|CONTRACT 7–11 restates all three parts, WORDS 41–45 and 252 reproduce the three sentences exactly after joining wrapped lines. The parenthesis is the author's shorthand. Apply the operation-specific page, e.g. a safe bytearray read does not thereby become page-atomic. C 25–36 requires one witness, including failures and actual sources. C 168–170 explicitly splits RHS, tests, targets, saved method, defaults, callback body and resumption. C 161 splits creation, pulls and bodies. No general statement, callback or loop transaction. C 5,153,157–172 distinguish implementation subsets from guarantees. The L19 duplication issue below affects the one-entry instruction.|
|74 lines 14–17 plus a253/ANSWERS-core 20–24|C 13,30–32,38,74, WORDS 103–114,253 and PLAN-DELTA 29 preserve item 8, adding exactly “also when a thread reads its own location in between” with the disclosed comma. Issue x and y, forward from each local pending version, read the other initial version, then publish. This retains both own ones. Using publication as the actual PO predecessor of the cross-read would recreate the old cycle. Same-root 00 and stale after handoff still fail. The separate-module proof domain and holds for unproved aliases at C 21–27 are planner choices.|
|75 lines 18–22|C 15,40–66 and Δ 15 correctly condition both x86 promises on proof and leave arm64 for pricing and return. Q1c dual 01 is compatible with agreement, dual 10 is not. No approved weakening on either target.|
|76 lines 23–29|C 195 and WORDS 119–131,254 give the exact sentence and preserve construction and joins. Helpers and raw starts are covered before launch. The dynamic scope, argument precedence and independent second shutdown control are implementation proposals. See library/atexit.rst 47–53 and a253/exit_start.out. No inference that a later shutdown is impossible.|

The proposal labels matter. C 118–149 calls its middle column documentary and its last column engineering. C 211's exhaustive projection claim and 248–257's additions are deductions, with the qualifications in WORDS 15,41,49. Mark the deductions explicitly in C too. In particular C 85–95 and 172's one short write, count/repeat and bounded deque are fixture or parity targets. A zero sample cannot close a new scheduling question. Changes 7–125 are 119 crosswalk rows, not 119 approvals. Its “73” next to D-85/86 and E-09 describes repackaging. Authority is still 9,14,39. See also the register finding below.

## 2. Independent page inventory

TS is val/langdef/doc-3.15.2/builtins/threadsafety.rst, read through 606. C numbers refer to CONTRACT. “Safe” below means concurrent calls on the shared object without corruption. “Lock” refers to the per-object lock. Atomic means apparently instantaneous. Rows combine examples only where their guarantees agree.

|TS|Requirement or limit|C comparison and actual work|
|---|---|---|
|7–15,21–37|Disabled GIL build, most operations implicitly serialized with GIL. C API incompatible requires a single thread throughout, even external locking cannot cure it, e.g. process state.|3,118 give scope and level name. Spell out lifetime restriction if using levels as definitions. No process-state ban derived for Bella.|
|39–68|Compatible needs external synchronization, else races possible. Distinct safe only on separate objects **without shared backing**.|118 abbreviates both, 27 handles aliases. Add the backing caveat to 118.|
|70–95|Shared safe internally synchronized (GetItemRef example), atomic strongest as seen by others (IsLocked).|118,153 correct distinction. Examples do not impose an ABI.|
|103–125|Single item atomic. in/index/count atomic per item, mixing allowed. All four avoid object locks, do not block writers and can see intermediates under a lock.|122,149,157 cover reads through writers. Explicitly require the converse too, including a stalled scan. PLAN 64's one-state scan is stronger and unnecessary.|
|127–141|Remaining listed operations lock. Single write safe. New list concat, x * list and shallow copy appear atomic.|123,157 agree. Protect both inputs during capture, even for pure results. One write commit is stronger than “safe”.|
|142–152|Append, end pop without shifts and clear atomic, no visible removal sequence.|124,157 agree. PLAN 46 already targets atomic changes. Size, data and ownership must agree across resize. C 201 forbids generalizing W1 to delayed clear.|
|154–170|Sort non-atomic, empty while sorting, no intermediate permutation. Insert, interior pop, *= may expose shifts to unlocked readers. remove may yield at equality.|125,158,170 correct. C 157 may hide shifts. PLAN 68 directly contradicted empty on pure sorts. Empty publication, saved roots and restoration are real work. Callback writes to the temporary list are distinct from permutations.|
|172–179|extend and += safe, protected source for exact list, tuple, set, frozenset, dict and dict views. Other sources including subclasses use a potentially changing iterator.|126,157 correct, including backing map. PLAN 65 already had this protection. No promise for the later name store.|
|181–183|Slice assignment safe. Only exact list source locked.|126,157 agree if immutable tuple retention is lockless. Self needs one preimage. Other inputs can run arbitrary code before replacement.|
|185–203|No combined RMW, guard/pop or iteration atomicity. Modifying while iterating unsafe, consider external synchronization.|127,161,168 preserve splits. Add the explicit unsafe warning as below.|
|211–215|Atomic dict from dict/tuple and fromkeys from dict/tuple/set/frozenset. No express exact-type qualifier here.|128 accurate, 159's pure exact subset cannot exhaust this obligation. See nested-input probe below.|
|217–228|Subscript, get, membership, len lock-free and atomic. Remaining operations lock.|128,149 agree. Validate both hits and failures despite resize and user comparisons.|
|230–247|Single write/delete, pop, popitem, setdefault safe. User equality may permit mutation. C str/int/float comparisons keep lock.|129,159,170 agree. Single winner for simple defaults is a useful stronger implementation check.|
|249–262|Copy, binary union, keys, values, items creation lock throughout. Clear locks throughout and hides removals.|130 implies the duration for clear via 128 but should say “throughout” explicitly. Live views are not snapshots. Both locks for union is conservative, unlike explicit pair rule below. PLAN 74's no-reader-guard path insufficient.|
|264–278|Both locked for update and in-place union with standard dict iteration, including inherited iterator, and equality including subclasses. Value comparisons can release for user code.|131,159,170 agree. Check dispatch separately from type and preserve callback effects.|
|280–299|fromkeys locks new and exact dict/set/frozenset. Other listed non-dict suppliers for update, in-place union and generic fromkeys have target-only locking and may change.|132 correct for those cases. “Other iterable paths” should name these cases. No rule here about overriding dict iterators beyond loss of pair guarantee. Tuple input can have atomic construction without a tuple lock.|
|301–344|No combined update/check or atomic iteration. Live modifying iteration unsafe. Atomic alternative pop with default or catch KeyError at deletion. Iterate copy safely, consider synchronization.|133,159,161 include alternatives and live/copy distinction. Say explicitly pop-with-default resolves check/removal in one action for the example.|
|352–369|len atomic lock-free. Membership lock-free, does not block mutation, can see intermediates. User equality allows modification, built-ins release no lock. Remaining operations lock.|134,149,160 preserve distinction. No membership lock implied by equality wording. Test writer progress too.|
|371–389|add, remove (raises if missing), discard (no missing failure), pop arbitrary safe, same comparison caveat. Copy locked throughout and atomic. Clear locked throughout, invisible removals.|135 captures safety but abbreviates missing-element and pop behavior and durations. Add these explicitly.|
|391–404|All four binary algebra operators and all four in-place variants accept set/frozenset and always lock both.|136,160 correct. Include frozen source and collapse identity. Independent validation cannot replace required locks.|
|406–415|Multiple iterables consumed. update/union lock both only for set/frozenset/dict. intersection/difference always try all. symmetric_difference tries both.|137,160 correct, including difference between attempt and acquisition. No promised single multi-source epoch.|
|417–432|difference_update/intersection_update try all one at a time. symmetric_difference_update locks arguments only for set/frozenset/dict. isdisjoint/issubset/issuperset always try both.|137–138 correct. Charge attempts and preserve actual failure prefixes. PLAN 67's blanket single commit was stronger.|
|434–449|No atomic membership plus removal or iteration. Modifying iteration unsafe, consider external locking.|138,160–161 preserve splits.|
|457–470|len atomic lock-free. Addition and comparisons use buffer protocol against resize without object lock and can see changes. Remaining listed paths lock.|139,162 correct. Export/release on failures and race-safe byte access necessary. Removing joint validation is an opportunity, not a requirement to produce mixed results.|
|472–502|Safe byte and slice reads, byte and slice writes, append, extend, insert, end/indexed pop, remove, reverse, clear. Slice write from bytearray locks both.|140,162 correct under explicit direct-slice exception to “one exporter at a time”. Includes opposite directions. No list-like atomic clear promise here.|
|504–523|Copy, repeat, membership and every other method including find, replace, split, decode hold lock for duration.|141 correct. C 147,162 need an explicit resolution for callbacks, discussed below.|
|525–550|No atomic membership/remove or iteration. Modification during iteration unsafe. Copy iteration safe, consider synchronization.|142,161–162 preserve distinction.|
|558–567|Zero-copy view, safety depends on exporter too. Atomic tracking of view's own exports. Creation and release thread-safe. Immutable metadata read safely only while live.|143,162 correct. Distinguish a view's exports from exporter pins, synchronize release with metadata and subviews.|
|569–603|Data safety depends on exporter. Immutable bytes reads safe. Unsynchronized mutable read/write or overlapping writes unsafe, possible corruption even with read-only alias for reads. External lock works.|144,162 correct. Whole multibyte elements and same-exporter preimage are stronger engineering targets. No permission for C++ data races.|
|604–606|Resize or reallocation during export raises BufferError even single-threaded.|145,162 correct. PLAN 51,71 already required this. Charge count/check serialization and final-release cleanup, including exceptional paths.|

**What the page leaves out.** Read C 153's “implementation targets” literally. docs/dialect-spec.md:386 and docs/DECISIONS.md:37 give standing container policy, qualified by 73. They do not enumerate these stronger choices.

* C 157,159–161 go further on list len/truth, indexed deletion, slice reads/deletes, reverse, pure comparisons, construction and generic extension prefixes, dict truth, set operations on view objects, captures of live views, set construction, truth and other comparisons, frozen operations as receivers. TS sometimes supplies a general lock rule but no corresponding atomicity list. Clear by a single commit for dict/set, single commits for safe mutations and all-pure bulk results, and indivisible cursor steps are also stronger choices. The two-default outcome, mapping dispatch and failure prefixes require the actual algorithm. See PACKET-A 54–66. ST 1327–32,5933–37 concern iteration, TH 1444–76 shared iterators. They do not grant whole list(d), sorted(d) key capture, iterator next including reverse, range overflow, count promotion, repeat, tuple reuse, generator or same-size-key error protocols. Those are PLAN 52,69 parity choices, [34] conditional tuple and [35] explicit iterator, plus pin controls C 94.
* C 162 includes truth, deletion, in-place repeat/add, coherent slices, multibyte accesses, transfer through aliases, overlapping-copy preimage and native leases beyond TS. See PLAN 50–51,71, datamodel 3666–83 and Y5. C 168–172's lexical bindings, lookup dependencies, caches, descriptors, defaults, evaluation, sum, deque, weak removal, cache, random, print, streams, logging, exception map and imports derive from the cited expression/statement and separate library rules, [31], PLAN 53,70,72 and planner parity. TS supplies no such transaction table. Likewise handoffs, thread lifetime, collection and flags at C 174–267 have separate authority [8–14,36–39,74–76] or planner labels.

**Open implementation obligations.** The gap column is credible as work to prove, not a list of demonstrated defects. PLAN 74's ban on reader guards conflicts with duration and pair guards. PLAN 115 already called out retention, retries and stalled owners. Charging every guard as new work would double-count some writes. The two directions of nonblocking access need separate negatives. No missing named operation family, but these distinctions should be explicit before the table becomes an oracle.

1. TS 520–523's duration and C 147's unconditional release around arbitrary calls cannot both be implemented by taking a snapshot then running a user codec unguarded. C 162's “one coherent input” alone does not discharge 141. In probe.py:26–48 a registered decoder receives a live memoryview of abc, waits on an Event and reads **Xbc** through the same view after a peer edit (probe.out:9–11). A frozen copy fails this GIL control. The local 3.15.2 source under val/cpython-src/tree/Python-3.15.2 brackets the decode implementation with a critical section (Objects/clinic/bytearrayobject.c.h:1572–1574), passes self (Objects/bytearrayobject.c:2590–2596), and specifies suspension around blocking and resumption on reattachment (Include/cpython/critical_section.h:18–36). Distinguish the duration of a critical section from continuous physical ownership through a blocking wait. Neither the GIL measurement nor that suspension mechanism licenses releasing at every callback entry. Define the interval, valid suspension points, live aliases and revalidation on return or error. If exclusion cannot be proved, require HELD under C 147. A weaker duration needs the author.
2. C 128,147,159,170 must distinguish one constructor result from a deep snapshot. In probe.py a tuple contains two mutable pairs. First-key hashing changes their values from 0,1 through 2,1 to 2,3. The pin constructs values **0,3** (probe.out:8). Freezing the pairs together or rerunning the hash is wrong. Keep the TS constructor effect atomic, explicitly model nested pulls, hashing, overridden dispatch and exceptions and withhold unproved cases. Same distinction for atomic dict reads with user equality. C 159's pure subset alone is insufficient.
3. probe.out:1–7 shows a double release succeeds, released shape raises ValueError, a child still blocks resize with BufferError until its own release, and sort keys see [] then [3] before ValueError with [1,2] restored. Include these outcomes in C 143,158,162's controls (ST 5123–52 for release). TS alone does not describe repeated release. For the four iteration rows add “Concurrent modification during live iteration is unsafe. Consider external synchronization.” Distinguish this warning from permission to tear or corrupt compiled values.

## 3. x86-64 lowering

I compiled only orders.cpp, using g++ (Red Hat 16.2.1-3, 20261029), -std=c++26 -O2 -S and -O3 -S. O2.s and O3.s compare byte-identical. Two escaped aligned words, independent writers, readers in both orders, independent arithmetic in between, repeated reads, overwrite, own read and loop are all in that source. These are assembly observations, no timing experiment.

|Variant|Lines in either .s|Result|
|---|---|---|
|Relaxed|9–34,45–48,75–76,87–114,132–134|Ordered x,y writes and both read orders retained. Even the overwrite has three stores. Both loop accesses stay in loop. Some reads fold into arithmetic operands (addq, xorq). This would fail a literal MOV-only certificate.|
|Release/acquire|152–178,192–200,213–218,234–263,281–284|Same order, distinct loads including own and repeated, all stores present. Scalar MOV memory operations.|
|C 46–60 pattern with memory clobber|303–329,341–351,362–374,385–414,431–434,735–736,748,759|Two stores and both opposite reader pairs preserved. Arithmetic moved relative to accesses. No reversal, merger, hoisted loop read, omitted store or compiler forwarding. Own x reload precedes y. Register-register xchg at 317,330,388 rearranges return registers and is unlocked. No hardware fence.|
|All seq_cst|455–456,467–481,496–497,520–527,540–572,590–593|Loads still MOV, each store memory xchg (implicitly locked), including the overwritten first one. No swaps of access order.|
|Ordinary control|612–625,636–638,649–650,661–662,675–682,704–712,723–724|Simple pair preserved. Own read replaced by constant, overwrite dropped first x, both loop reads hoisted, y then x with arithmetic reversed to x then y. Returning two copies happened to load twice, summing them loaded once.|
|Mixed message only|770–771,782–783|Relaxed x and release/acquire y also give four MOVs.|

**Language proof.** C++ [intro.races], [atomics.order], [atomics.fences]. Conflicting ordinary accesses without happens-before are undefined, including volatile. Relaxed gives indivisibility, per-object modification order and coherence subject to happens-before. It allows both message 10 and opposite readers both 10. C++ constrains observable executions, never promises a one-to-one instruction trace for these source evaluations. A release of y read by an acquire of y makes the preceding store of x happen before the following read of x, so even relaxed atomic x suffices for (a) with unique writers and initial zeros. With unrelated release stores each reader can acquire one new value and read the other initial value. Neither synchronization chain orders that other writer before that read. Thus (b) still lacks a portable proof. The GNU clobber is outside ISO C++.

Among uniform load/store choices tested, **all seq_cst** is the weakest sufficient for both by the standard alone. In particular SC stores with merely acquiring readers do not put those reads in the SC order. This is no minimality claim over fence protocols. With all accesses SC the forbidden outcomes force cycles in the single order. This costs a locked exchange per store here (plus register setup as needed), no extra load fence, and also excludes the permitted both-old result. It cannot be substituted silently for the plain-store decision.

**Target proof.** For the specified normal memory, actual path-ordered MOVs, no aliases or additional writers and pure readers, FIFO writes plus ordered reads and common store visibility give Wx < Wy < Ry < Rx < Wx for forbidden message 10. Dual 10 gives Wx < Cx < Cy < Wy < Dy < Dx < Wx. Neither is possible. Dual 01 has both first loads before writes and both second loads after. Local hardware forwarding of own x while y is still old is compatible with [74], even though the compiler emitted an actual reload. The local gcc.info.gz lines 45986–46000 do document the escaped-memory compiler barrier and explicitly exclude a processor fence. Lines 52385–52413 call the order descriptions illustrative. This is a documented GCC extension plus target argument and a required final-code check, more than inference from the observed relaxed order. C 42–66 is sound **conditionally**. It proves neither 16.2.0 linked code nor placement of the logical loads across alias/claim/retry/helper paths. K, B4–6, V0/V and linked replay still owe that evidence. No current evidence of a failed promised order.

## 4. Register, observations and lint

I compared docs/deviations.toml:1–5,737–787 (D-76 through D-80) and pipeline/tests/test_register_copies.py:23–47 by inspection. The drafts parse with tomllib, use the normal summary, observable, reference, measured, cites, status, lint, note and optional since fields, and have identical summary, status and lint in each mirror (check.out:1–11). D-78,79,80 are present. 81 through 90 are contiguous, 90 last so omission creates no hole. WORDS 15 makes **all** metadata, IDs, examples, statuses, lint and commentary editorial unless expressly quoted. The extra GC register placements are proposed. Distinguish the decisions from publication authority.

|Draft and WORDS lines|Exact source and judgment|
|---|---|
|81 39–99,252|73 lines 4–12 through “author.” exactly, plus L1–9 = 15–23, L10–20 = 25–35 (a253 answers 62–87,97–124). Programs, Q rows, additions, proofs, observations and hints are editorial. The summary's old OPEN reference is protected wording. Resolve it in the note to val/a256/OPEN.md.|
|82 101–115|8 plus 74 as above. pin.jsonl:3 has 862/138 for 01/10. own.py:6–13 and own.out:1 have 803/197 for 1110/1101. Only this separate permission supplies 00.|
|83 117–132|76 lines 26–28 exact, requires, since = "3.12" correct. a253/exit_start.out:1–3 all ran, finalizing false. library/atexit.rst:47–53 rules out those launches. “Before” and helper reach are explicit in 76.|
|84 134–148|10 lines 30–33 exact. pin.jsonl:4 has 682 dead, 318 skipped, no general weak extension.|
|85 150–164|9 lines 25–29 exact. Two pauses approved, descriptive prose drafted.|
|86 166–180|14 lines 58–61 exact. a217/intake/z/results.jsonl record 7 supports rival behavior.|
|87 182–197|36 lines 129–130 exact. Since 3.13, cross-build open.|
|88 199–213|37 lines 131–132 exact. None is the policy.|
|89 215–230|38 lines 133–134 exact. Since 3.15. Pin flags in pin.jsonl:1 contrast True/1/False with False/None/True. The 0/0 inheritance policy is separate.|
|90 232–246,261|34 lines 120–122 conditional exact, pending. The 981/19 and 974/26 counts match pin.jsonl:23,25. The semantics are correct but this duplicates the exact L19 difference at line 70.|
|E-09 3–11|39 lines 135–137 decides the named stop and default getter. All exclusion wording and placement are drafts. E-08 is last at dialect-spec:82. Keep the §7 cross-reference at 182 synchronized. pin.jsonl:1–2 supports .005 and successful .01. Δ 129 correctly splits the original positive case without rewriting the pin.|

**One-entry issue.** ANSWERS-core-2:8–10 explicitly includes item 34 among the twenty in ONE entry. The conditionality decides when the error is allowed. It gives no second difference to register. WORDS 17,70,98,232–246,261, CHANGES 46,67, PACKET-A 142 and Δ 166 would activate a second entry for this same split. Keep the comparison, count, citation and conditional lint with L19 inside D-81. D-82 is distinct because ordinary interleaving cannot explain 00. D-83–89 concern other policies.

### Row audit

check.py:4–23 compares all 38 rows across C and W, all twenty quotations against the earlier answers and the worker text and observation against pin.jsonl. check.out:12–47 prints every archived key beside its encoding, including both workers' exceptions. I checked Q1c and M separately against more.py:6–17,33–39 and more.out:1–2. The four-party sample contains exactly 14 pairs of pairs, lacking dual 10 and dual 01, 500 total. M has 360 new-new and 140 old-old. In WORDS 85 and C 248 “more.py line 2” should read “more.out line 2, more.py lines 36–39”. Line 2 of the program is an import.

All 32 required rows have programs, projections and hints. The 12 Q rows add ten distinct programs beyond the twenty because Q2 repeats L9 and Q7a repeats Q7. These are archived observations, not exhaustive GIL constraints. In this table I use the drafts' pair notation and error abbreviations (WORDS 47). The operands and printed observation are in the cited W line and in check.out. Each proposed extension has the indicated witness.

|W|Shape|Archived set|Additional result and reason|
|---|---|---|---|
|52–54|L1,2,3|2 each for 1,2. 9/10 for 3|1 on both old loads or intervening class replacement|
|55–56|L4,5|None with or without KR. 9/10|1 by stale store after deletion or overwrite|
|57–58|L6,7|[9]/[10]. [] with or without IR|[1] on shifted target. []+IW after clear|
|59–61|L8,9,10|9/10. 12/21. 11/22|1 on overwrite. 22 between and 11 spanning swap. 21 on reciprocal old reads|
|62|L11|11/20|10 if peer reads before late copy, 22 if it reads after copy of 2|
|63|L12|T–/–T|TT with both guards true|
|64–66|L13,14,15|1–/–1 then T–/–T for each of 14,15|Same winner and losing IndexError or KeyError in other worker, both pass guard|
|67–69|L16,17,18|0/2. [0,1] or [0]+IR. False with old changed or new merged|1 by later defaults. [0,1]+IW if outer store fails. True with both {1:1} by late rebinding|
|70|L19|1000/1001|RuntimeError in A only on proved nonfree branch between pulls|
|71|L20|A takes all and B exhausts, or E1|E2/E3 or S1/S2/S3 according to B's key and whether growth precedes A's next pull or follows exhaustion|
|72–73|Q3,1c|01/10. 14 above|11 by stores first and 00 by 8. Dual 01 by both readers spanning, never dual 10 on x86|
|74–77|Q2,7,7a,9|12/21. 00/11 for remaining three|Swap 11/22. Chained 10 between, 01 spanning. Repeated field 01 only|
|78–81|Q4,5,6,8|7/skip. T–/–T. 11/22. 0|KR after delete, TT on two misses, 21 on two old reads, 1 on lost decrement|
|82–83|Q10,11|False with replacement {3} or empty. 1/skip|True with both {1} by late rebind. IR after clear|

**Six actual reruns.** Each used the requested pin.py with one ID (reruns:1–6, 1,000 rounds each). L1 gave 2 ×1000. L7 had 787 successes and 213 read errors. L16 gave 0 ×578 and 2 ×422. C3 gave 01 ×979 and 10 ×21. AY7 gave replacement {3} ×980 and empty ×20. L20 gave E1 ×975, B exhaustion ×24 and **S1 ×1**. Thus B can take key 1, A consume [2,3] to exhaustion, and B grow afterward even on this GIL pin. Do not edit the historical sets. Add a dated replication note next to W 71 and C 234 and allow this reference replay. “Add” should never imply compiled-exclusive or a reason to reject the extra pin trace.

**Six applications** (W 85–92, C 248–257, PACKET-A 138). M adds 01 by reading y before publication then x after, with 10 barred by 75. AY8 adds 2 by reading the two ones either side of one whole slice replacement (reverse experiment can give 0). Y1 adds true by reading a=0 before both edits and b=0 afterward. Y2 adds 21 between writes and 00 across them. TS 459–468 permits both buffer cases. Y3 allows only 11/00 since TS 497–502 protects both direct slices. Y4 admits 10 by reading b=1, letting the direct assignment copy a=0 to b, then writing 1 through the view of a. A view target is outside that direct pair rule. TS 576–590 gives no safety guarantee for mutable overlap, and 73 still demands whole Python accesses. None needs a new author decision. Tearing, unlocked Y3, or inferring native-copy permission from Y4 would go beyond the rule.

### Does the lint detect dependence?

The unmodified lint.py produced lint.out byte-for-byte as reported. Excluding test/tests directories, 694 library files gave 21 target keywords, 17 resolved, 16 bodies and 2 warnings. The 404 site-packages files gave 2,2,1,0 respectively. Total **1,098 / 23 / 19 / 17 / 2**. In idlelib/run.py:119,159,168,224 the worker writes exit_now, read at 168, the actual reported peer is initialization at 119. In profiling/sampling/_child_monitor.py:84,88,170–178 initialization precedes launch, increment and use are in the same worker. False positive. The first is a flag candidate, no demonstrated compound dependence.

check.py:24–40 feeds the unchanged analyze function twenty parseable programs using the rows' own initialization, workers and result, with explicit Thread targets and joins to give it a fair chance. Results in check.out:49–71.

|What it flagged|Programs|
|---|---|
|At least one contested spelling|L1, L2, L3, L9, L16, L18, AY4, AY6, AY7 (9)|
|Only observation slots r or s, consumed after joins|L13, L14, L15, L20, AY1, AY2, AY9 (7)|
|Nothing|L4, L6, L7, L17 (4)|

Both actual harnesses yield zero. Moving the first join before the second start removes overlap and gives **identical warnings on all 20 controls**. lint.py:38–60 finds spellings in different scopes, including prelaunch initialization. It needs no second live access, matching read/modify/write, real sharing, or even a start. It ignores subscript targets and mutator calls. Per dialect-spec:211 the binary answer for detecting dependence is **no**. Keep hints as advisory text and set D-81 lint to "no" in both copies for this prototype. The schema allows "partial" for an explicitly narrower construct detector. The prototype does find some candidate writes, but the two library sites alone provide no evidence for detecting this deviation.

## 5. OPEN decisions and timing

I counted 24 old question headings and 28 new cards. These counts measure different things. Here is the full old-heading disposition, checked against a256/OPEN.md and CHANGES 69–94.

|Old ID and line|Destination|Decision|
|---|---|---|
|1 7|C 15,64, Q1c|75 forbids dual 10 on x86|
|3 24|Q3 W 72|73 allows both new|
|1a 41|D-82 W 107–108|74 permits own ones and cross zeros|
|1b 48|M W 87|75 bars 10 on x86, 73 allows spanning 01|
|1c 57|Q1c W 73|73 allows dual 01|
|2 64|Q2 W 74|73 spanning swap|
|7 79|Q7 W 75|73 between stores|
|7a 94|Q7a W 76|73 across stores|
|9 109|Q9 W 77|73 between reads|
|4 126|Q4 W 78|73 checked lookup fails|
|5 141|Q5 W 79|73 two successful tests|
|6 157|Q6 W 80|73 reciprocal old values|
|8 174|Q8 W 81|73 stale decrement|
|10 189|Q10 W 82|73 late set rebinding|
|11 204|Q11 W 83|73 truth then failure|
|12 223|AY8 W 88|73 mixed reduction|
|13 238|Y1 W 89|73 separate comparison reads|
|14 253|Y2 W 90|73 separate addition reads|
|15 268|Y3 W 91|73 locks both, no swap|
|16 283|Y4 W 92|73 permits split through view|
|17 304|OPEN 17–23|Conditional native recv_into prefix|
|18 310|OPEN 25–31|Conditional raw readinto copy-back|
|19 316|OPEN 33–39|Conditional blocked send sampling|
|0 324|D-83 W 123–131|76 settles handler start|

No stale ordinary split vote. No missing member of the 24. The 21 removed include all twelve specified Q rows. The new list expands later routing from a256/OPEN 339–388. M1–3, R1–2, K2/K4, H3, AY10–15, ownership, census and branch evidence remain engineering at PACKET-A 246–251. [34] has an evidence test, not a second decision. PLAN 412–424 retains escalation on actual failures. OPEN should state the general return rule so a reader does not mistake its finite card list for an exception to [73].

|New gate|Assessment|
|---|---|
|X75, A75 5–13|Appropriate failure-only and scheduling-only triggers, per promise. X75's demand for a first missing/reversed instruction and priced repair excludes a failed proof of logical correspondence with all instructions in order. Item 75 lines 20–21 requires return even then. Distinguish unresolved evidence from demonstrated inability.|
|17–19 15–39|Correct remaining decisions. TS protects export and resize, never chooses kernel sampling or delayed copy-back. a254/REPORT 9–18 and Δ 134 document why an edit during a wait matters. Resolve the conflicting “before S4/RX” or “before IO/RY” and Δ 123's “prove” prerequisite with OPEN 3. A failed proof itself must be reportable at whichever stage finds it.|
|Layout, K1, K3 41–83|Correct after linked pilot and native bounds, before S1. Layout needs an agreed budget. Make clear that eligible ceiling decisions after K precede any freeze relying on them. Launch API and reservation are independent.|
|H1,H2 85–119|Only with real caller evidence before S7/H, separately. No hook installation by implication.|
|F1 121–138|Only after D/S6 reproduces unavoidable output loss on 70. Until then exact output and affected path held. Seeking a departure is legitimate, 73 cannot itself permit disappearing output.|
|H4,H5 140–176|Scope after nonfreezing and item 6 proof is sensible for H4, also keep PLAN 398's first remote identity prerequisite. The heading says before frame work, while 176 says after linked proof. H5 cannot require completion of the very F work that its short calendar omits. A prior proof with identified scope and sunk cost must be distinguished from completing F.|
|E-09 178–186|Wording and placement only before publication. Item 39 is closed.|
|P1TM/TR/BM/BR, P2 same, P3 same 188–236|Correct 3 populations × 2 representations × 2 statistics per architecture. Require measured old baseline, state evidence, paired uncertainty, upper limits and fresh confirmation. Specify after K exploration, before threshold lock and independent confirmation (PLAN 193–194), with J/G rechecks.|
|P4,P5 238–270|Typed no-start release threshold after a linked attempt leaves item 6 intact. P5 only after exact import tuning and residual failure, a new limit needs a separate vote.|

## 6. Packet A

A has **decision clearance** for all 28 sessions. It can hold missing production evidence and use simulated cost branches (PACKET-A 3,32,140–142). No OPEN answer is needed for any of the first five. This is different from having ready-made readers, allocated clause numbers or all dependencies in the dispatch table.

I inspected refmodel/, validation/ and their tests. Both packages and test directories exist. refmodel/objects.py has Heap 364, decref 419, _dealloc 442, RefDict 476, weak clearing 623, RefWeak 1466, RefModule 1554 and global selection/store 1848/1868. collector.py, selftest.py and validation/certificates.py exist. No check_publish, accepts_order, check_last or check_handle exists there. No proposed test_threads_a_* modules, thread_order.py, thread_handle.py, validation/thread_callers.py, validation/thread_a/ or refmodel/tests/data/ yet. Both clause files are new. This agrees with line 36. No current code can turn the proposed unimplemented imports into a meaningful failing test. Write the positive and mutant records first with a test-local permissive reader as line 36 permits, then replace that reader with the real predicate. Require positive acceptance and the named error, never merely a raised exception. The following are design checks, no test suite was run.

|Session, lines, files relative to refmodel unless qualified|Can the first test fail for the right reason? Decidable acceptance and dependencies|
|---|---|
|1a 7–11,36–40,151–176. tests/test_threads_a_publish.py, objects.py|Yes with a raw decode fixture that permits an absent source. Remove one source ID only. Baseline accepts both, then complete VALID, omitted HELD naming source, invented INVALID. Keep malformed input representable before typed construction. Check immutable distinct ID types, graph and interval round-trip, target/variant and issue/forward/publication fields. Reserve the two numbers as planned, or explicitly allow schema-only work before reservation.|
|1b 12,38–40. Same plus `conformance/cases/C-7-<fresh>_publish.py`|After 1a. Use a valid old-version observation consistent with its own source, so it passes structural checks and fails only publication. The parent holds the lock, child sees 7 and [3,5] by identity, appends reply 8 and releases, parent reacquires while child waits for go, sees 11 only after real join. Compare a253/handoff.py:11–36 and handoff.out:1–2. Record an explicit parent read for the stale mutant. No additional readiness edge. Wrong resource and wrong generation separate.|
|3a 13,46–48. tests/test_threads_a_order.py, thread_order.py|After 1b. Yes with independent per-key baseline. For fixed reads from initialization, same dict requires Wx < Ry < Wy < Rx < Wx under root PO. For distinct modules each projection separately succeeds. Require the second of ordered equal-valued writes by source ID and hold absent ID. Explicitly enforce within-root PO already in 3a. General HB follows in 3b and the full two-root visibility witness in 3c.|
|2a 14,42–44. tests/test_threads_a_last.py, objects.py, `conformance/cases/C-9-<fresh>_foreign_last.py`|After 1b, shared model changes via integrator. A phase-only reader accepts destructor on creator. Require the generation paying the sole debit to execute destruction, then newest and oldest dead callbacks, then dead successor. handoff.py:16–27 really deletes one index. AZ cases.py:263–287 and results.jsonl:8 use clear plus local cleanup, a separate control. Retain weak handles only. No W1 shortcut.|
|6a 15,72–74. tests/test_threads_a_handle.py, thread_handle.py|After 1b. Signal-only reader accepts premature reclaim. Require live exception-map state at synthetic join before go, then leaving and cleanup, exit and rejoin. AZ cases.py:37–70 and results.jsonl:1 support these observations. runtime/prelude/_thread.py:424,443,450 anchors the handle, synthetic state and join. Native-right consumption and simulated generation reuse need model records, not just the observed booleans. Reject duplicate join right, future cleanup edge and stolen ownership.|

The first two are serial, then 3a, 2a, 6a and 9a can run together on the frozen schema. Only 2 extends objects.py then. Steps 2→8, 6→7, 9→10 and 3→4/5 can proceed independently within four lanes. **Missing dependency** at lines 29,92,255. Line 94 explicitly consumes step 4, yet a worktree based only on 5b need never see 4b. Wait for both. Step 12 follows all merges. The session sum 2+2+3+2+2+1+1+3+2+3+4+3 is 28. A 36,180,255, Δ 70 and PLAN 119 preserve CLAUDE.md:30–39. Cases/model first, no header in A, M/R/D and model self-checks before headers, linked pilot and layout choice before product layout. No production change is authorized by a model verdict.

## 7. Milestones

calendar.py independently parses a217/PLAN.md:208–258 and all 26 Δ 142–167 packet edits. It checks old prices against the source, uses Δ 138's corrected P predecessors, removes the four intakes for the rebased scenario, and skips F and its outgoing edges only for the reduced scenario per PLAN 275. Effort sums the unique dependency union including self. Elapsed finish takes the later of last same-lane finish and latest dependency finish, then adds own duration. Both endpoints computed separately. calendar.out:1–10 reproduces **all 24 cells** of Δ 196–203. Cells below show packet count / engineer-days / elapsed days.

|Milestone|Old|Corrected full|Remaining from A|
|---|---|---|---|
|H|33 / 297–508 / 212–363|33 / 297–508 / 212–363|29 / 285–487 / 208–356|
|I|34 / 309–528 / 224–383|34 / 309–528 / 224–383|30 / 297–507 / 220–376|
|L3|37 / 324–554 / 229–392|37 / 324–554 / 229–392|33 / 312–533 / 225–385|
|L4|40 / 344–588 / 236–404|40 / 344–588 / 236–404|36 / 332–567 / 232–397|
|P|48 / 421–721 / 288–494|50 / 433–741 / 288–494|46 / 421–720 / 284–487|
|G|51 / 445–762 / 300–515|51 / 445–762 / 300–515|47 / 433–741 / 296–508|
|P without F|47 / 398–681 / 277–475|49 / 410–701 / 277–475|45 / 398–680 / 273–468|
|G without F|50 / 422–722 / 289–496|50 / 422–722 / 289–496|46 / 410–701 / 285–489|

AC/AX/AY/AZ remove 12–21 engineer-days, 4–7 elapsed at the maximum. P adds Q and Y2 once, 12–20 effort. Their rebased finishes 263–450 and 265–454 precede RC 269–461 then J 277–475. D 42–73 and K 66–115 agree with Δ 112. G already counted Q/Y2. a256/PLAN-DELTA:176–183 already had exactly this table. Dropping all of F before spending it saves 23–40 effort and 11–19 elapsed under that counterfactual only. H5 governs whether it can be used.

Δ 13–16,187–192 correctly claim **zero quantified day saving from 73**. There is real avoided work in future ballots, per-shape text and lint administration, and comparing mechanisms just to preserve accidental GIL grouping of guards, arithmetic, paired loads/stores, calls and rebinding. Whole-scan validation, joint sum and Y1/Y2 rechecks and a second guard solely for Y4 can go. The twenty existing decisions are sunk, and a256 already allowed their splits. GIL-specific compiler passes were alternatives, without separate priced rows. The 32 programs, six controls, errors, 32 mechanism negatives, ownership, coverage, mandatory guards and item 34 comparison remain. New costs include empty-sort publication, lock durations and progress checks. Item 75 adds A's two forbidden histories, K's compiler/template checks and costs, B4–6 logical mapping, V0/V/RC variant evidence and later linked replay at J/P/G. No free proof follows from two MOVs. The 28–56 coding hours leave only 4/0 hours at matched endpoints of 32–56 hours before separate integration. Reprice with actuals. Accept the calculation as a conditional baseline only.

## Final dispositions and edits that lift the holds

1. **hold** — Keep 73–76 unchanged. Apply the one-entry edit in point 4. Prefix C 211 and 248 with “[planner] Archived Pin sets and derived projections for the stated fixtures. Only the cited decisions and quoted author sentences are approved text.” Mark Add as derived in both table headings. In Δ 132 attribute the prelaunch and helper reach to 76, with atexit 47–53 as authority for the error and version.
2. **hold** — Amend C 122 and 134 to say “These unlocked reads do not block concurrent modifications, including while a scan or comparison is suspended.” Add to 149 and PACKET-A 66 “Test both directions. Stall the reader and require a competing modification to publish. Stall the writer and require eligible reads to proceed.” Other unrelated progress alone would pass 149's weaker system-wide test. In C 130,135 explicitly retain the lock throughout clear and set copy, and add “remove raises on absence, discard tolerates absence, pop removes an arbitrary element.” Add the live iteration warning from §2 to 127,133,138,142. Append to C 147 and cross-reference at 159,162 “Prove the full required exclusion interval on every callback path. A coherent input alone does not satisfy a duration lock. Separate nested user effects from atomic selection or construction, with no deep snapshot or replay of those effects. Return HELD when required exclusion or atomicity has no such proof.” Add the constructor, codec and release controls from §2 to the R/B5/B6 column.
3. **accept** — Keep C 66's 16.2.0 and linked-path gates. The acceptance covers the argument under its stated premises.
4. **hold** — Replace W 17's D-90 instruction and 98's pointer with “Keep item 34 in D-81 L19. Enable its error alternative and tuple hint only on a proved nonfree branch. Keep exact capture if free and hold the unmeasured branch.” Retain the cost comparison and move W 239,242,245's supporting evidence into D-81. Remove W 232–246 and 261 as a separate entry and mirror. Change PACKET-A 142 and Δ 166 to “D-81 through D-89 including conditional D-81/L19”. Update CHANGES 46,67 and regenerate its readback counts. In W 85 and C 248 cite more.out:2 and more.py:36–39. In W 23,97,252 set lint to no and retain the advisory hints. Add the paired 9/20 contested-site and identical 20/20 serialized-control result to W 33,98. Add the S1 replication note from §4 to W 49 and C 211 without changing the old sample.
5. **hold** — Add to OPEN 3 “Any proposed weakening of 73 returns to the author before admission.” At 9 require “the first failed proof obligation, affected path and attempted repair, with a reversed or missing access and price where available”. At 23,31,39 and Δ 123 use “Attempt direct proof first. Ask at the first demonstrated failure or measured extra cost in R, S4/IO or RX/RY, before admitting the affected route.” Move the P1–3 trigger to after K exploration and before confirmation and any layout freeze relying on those caps. Rename OPEN 140 to “Frame scope and delivery”. At 160 keep first remote identity before enumeration. At 176 say “Decide deferral before committing F if claiming the full shorter schedule. Require linked proof before inclusion. If F work has begun, recalculate with actual effort and remaining dependencies.” No new ordinary race ballot.
6. **hold** — In PACKET-A 29 replace “5b” with “4b and 5b”, at 92 replace “after 5” with “after 4 and 5”, and at 255 replace “11 follows 5” with “11 follows the merged outputs of 4 and 5”. At 36 specify that the first permissive decoder can be test-local and accepts omission as raw input. At 13 require within-root program order in 3a and defer the full visibility verdict to 3c. These edits do not delay step 1 or require an OPEN answer.
7. **accept** — Retain the conditional accounting and baseline. No F saving is available without the timing decision and the unspent-work condition in point 5.
