# Startup follow-up

The historical Part A median was 152.584 ms. On the follow-up host session
the exact Part A ZIP (SHA-256 `175839a45450db937b2304cdcb2547f855894886b233d1af4015f7ad0967e3b7`)
was re-run beside the exact fallback ZIP with the same Python 3.11.18,
NumPy and pinned kit, alternating order over six fresh launches apiece.
Part A's median was 278.093 ms; fallback's was 295.714 ms. The first three
paired differences were -2.039, +3.897 and +4.710 ms. Both ZIPs are slow
relative to the historical run; the old/new comparison is not a measure
of fallback overhead.

The isolated import probe intercepts the startup sequence after importing
`allin.harness`: load the unchanged bundled bot module, then explicitly
import `allin.cards` and run the three kit warm-up states. This checks
whether Part A already imported the helper and measures it if not. The
median cold helper import was 0.207 ms on Part A; fallback's import had
already happened. The fallback does not import the starter file itself.
The observed historical gap is not explained by the helper; there is no
play change or startup tweak in this follow-up. What changed between the
two host sessions was not isolated.
