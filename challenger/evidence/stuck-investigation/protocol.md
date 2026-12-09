# Frozen local stuck investigation protocol

Freeze this protocol before the first repeat. Use the current host with no
concurrent project jobs, do not change packages, interpreter, kit or the
candidate files, and record machine and artifact identity. Use the archived
official-local runner limits, the original line-up (`tag,tag,caller,caller,random`)
and seed 20261212, starting at table 1 through table 6 inclusive for every
attempt. The kit starts a separate match RNG for each seed and a fresh
bot process for every table, so seed 20261211 and tables 7–20 are out of scope.
The original candidate-first arm order on this seed is retained within
each pair. Record the target table seed and seat against the original.

**Fixed budget: three serial pairs**, each candidate followed by starter.
Pair 1 uses the original uninstrumented launcher; pairs 2 and 3 capture
send, parsed reply, parent dequeue/timeout, stuck predicate and process
termination in memory. All trace I/O goes to disk after each attempt.
Record per-attempt kit diagnostics and preserve any failed/incomplete
attempt. Do not replace a noisy attempt, add repetitions, or parallelize.
An observed challenger `died: stuck` is a recurrence of the symptom;
report whether it is at the exact target (table 6, hand 89).
If none recurs, stop with “cause unresolved”.

**Proposed local acceptance:** every candidate attempt completes six
tables with zero deaths, unhandled errors, invalid or adjusted actions,
and zero 1 ms kit timeouts; its measured p99 decision wall time is less
than 1 ms. Evaluate native and instrumented runs separately and give the
same results for starter controls. This is a strict investigation gate,
not a competition requirement, and passing it would not establish server
readiness. Traced wall intervals include the probe overhead and IPC;
separately report child process CPU from the Linux process clock when
available, not as the kit's locally enforced clock. Never infer CPU
cost from a wall-time miss or compare child lifetime CPU to the decision
limit.
