# Independent review of the signal and lifetime repairs

Initial inventory from the diff and HEAD's parent. Four socket fixtures, four select fixtures, four cases and seven embedded programs in five modules give 19 in the diff. The datagram program makes 20 signal programs including LATE, which now has no timer. C-3-102 is separate. Its five deletions apply only to a review copy. Both evaluator lists include 119, 122 and 3-102 and omit 76 and 85. All five are in the compiled list.

All work is local. No remote nightly lookup under the network restriction. I use a snapshot of the working files under this directory to contain even compiler cache writes, with the original build slot coordinator. The first disk check showed 90 GiB free.

## Lifetime check

With eager collection, unpatched C-3-102 in eval1 differs on stdout lines 17 and 38. The patched copy matches exactly there and in the regular harness. The patch drops the five owners before the caller clears the row log. It leaves the temporary receivers in row_lifetimes and the two separate deletions in row_a_method_kept intact. The section 3 header and description still fit. The old case itself prints exception wording in context(). I compare those bytes privately and omit them here.

## Measurement

extract.py reads HEAD for the 19, HEAD's parent for datagram_signals, and the copied working files including the patched case. run.py compares status and both streams with the old CPython run by digest, with all 16 argument triples for LATE. Only compiled LATE uses the suite's D-06 traceback mask. The originals run with seed zero, -P and -s. count.c adds counters to the copies at the libc boundary. An EINTR is stronger evidence of interruption than an elapsed time or a Python flag. Markers in stderr are removed before comparison. P, S, E are poll, select and epoll, R, A, C, D, M are receive, accept, connect, sendto and sendmsg, + is a short send, U, I, W are pause, read and timed signal wait, N is clock_nanosleep (including compiled timed locks), L is semaphore or futex. Vertical bars mark timer starts, dots cancellations. Successful output after the interrupted call checks the result, raised class, payload and release as appropriate.

## Finding 1. A one-shot can still be spent before the kernel starts waiting

CPython signals, serial stream index 39, reached its first timer start and then hit the 35 s limit. There was no interrupted receive. No Python loop or change to the fixture in that run. Other jobs were active on this shared machine.

Reproduction with a controlled gap in the wait itself. From the review snapshot, boundary.py 0 runs the pinned interpreter. gap.c is count.c with the busy loop in gap.inc immediately before the real libc call. GAP156=R1 selects the first receive, MSEC156=50 or 500. An X records the delay. The OS delivers SIGALRM there, but the interpreter cannot dispatch the Python handler until the call returns or another interrupt wakes it. This differs from a delay before calling recv_into in Python, where an early handler can rearm. Both durations hit the 8 s guard in datagram_signals on R1, R5 and D9, signals R1, tcp_signals A1 and C7 and interrupt S1. Timed versions can finish with the wrong lines. A busy loop in Python also produced an uncaught Alarm in tcp_signals and a changed result in datagram_signals. In contrast every sendmsg_signals row and partial recovered at the same system boundary via their periodic timers.

## Finding 2. A nested handler can still take an action twice in the requested variants

The E probes in variants.py insert a one-use busy loop between deciding to act and claiming the action. With 50 and 500 ms, CPython in both lock fixtures raises RuntimeError on the second release. In sendmsg_signals the nested handler drains the full queue and the outer handler blocks in its own MSG_WAITALL. Both runs hit 16 s with repeated receive interruptions. C-7-76 at the analogous first flag gives RuntimeError on gate release, duplicate bytes (F), duplicate pause log (G) or duplicate send log (H). Those C-7-76 sites are unchanged from HEAD. This is a distinction between the requested stress property and reachability in the exact source. A Python busy loop adds signal checks. Straight-line tests and stores with no intervening check do not by themselves establish a natural re-entry window. I am keeping these separate from the observed missing wakeups.
