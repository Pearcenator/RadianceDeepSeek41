# DeepSeek V4.1 Flash on RDNA4: what did not work

This is the negative-results ledger for the DeepSeek V4.1 Flash speed work on Radiance. It lists ideas we measured that did not ship, with the numbers, the setup, the cause where we know it, and what would justify a retry. It is written for people and for coding agents who are about to try one of these ideas. Read it before you spend a day on any of them.

Setup unless an entry says otherwise: four Radeon AI PRO R9700 cards (gfx1201), TP4, the 256 GiB preset, the DeepSeek-V4.1-Flash-1214 `.rad` file, `tp-wire: exact`. Measured December 14 to 17, 2026 on release 2b and on the 2.10.1 work builds. Every number is one setup on one machine, not a general law.

Words used below:

- **Exact** means the output matched the reference arm bit for bit: text, token ids, log-probabilities and the ordered top-5 alternatives, on a set of probe prompts (typically cold reads of about 13K, 26K and 49K tokens plus a follow-up turn, 4 to 19 cases). An idea that is not exact does not ship in the exact track, whatever its speed.
- **BAAB** means four boots in the order reference, candidate, candidate, reference. It separates a real effect from drift between boots. **ABBA** is the mirror order.
- **Same-setting spread** is the difference between two boots of the identical configuration. A gain smaller than that spread is noise.
- **Step** is milliseconds per decode step (`step_ms` in the stats). It is much steadier than single-stream tokens a second.
- **BetterBench prefill depths.** BetterBench labels its prefill reads 16K, 32K and 64K, but the prompts are 11,826 / 23,567 / 47,154 tokens. This file keeps BetterBench's labels where it quotes BetterBench, and says "tokens" where it quotes real prompt lengths.

## Rules the failures taught us

1. Single-stream decode tok/s swings between boots. The same config gave 112.9 to 118.4 tok/s across arms of one run (up to 5%), and 111 to 127 tok/s across boots of one build, while the step time held within 0.3%. Judge decode by step time and BAAB, never by one run.
2. One-shot prefill probes swing 17 to 22% between two identical boots. A "+15%" from one boot was drift (the read-ahead entry below). Use BetterBench prefill medians of 8 reads, in BAAB order.
3. The 104 GiB Engram n-gram table lives in the page cache, and how much of it is resident moves prefill by 8 to 15% for a 10 to 13 point swing. Measured residency ran in 15 GiB bands of about 7%, 59% and 95%. Check residency, and drop or warm the table the same way before every boot, or each arm measures the cache and not the code. In one run a build looked 27% slower on prefill with the table 17.6% resident against 55.4% in earlier arms, after 249 GB of other files had been read; that is the leading explanation, not a confirmed one.
4. Compare presets, not just builds. A "regression" (decode 111.9 against 115.7 tok/s, c16 181.5 against 205.1) was a `max-num-seqs: 8` run compared with a `max-num-seqs: 16` published number. Same build, seqs 16 against 8: c16 204.4 against 184.6 tok/s (-9.7%).
5. A comparison tool that prints "IDENTICAL" on zero compared cases is worse than none. Two of ours did: a probe differ that read the wrong file shape (a pair that differed in 7 of 10 cases printed IDENTICAL), and an exact-compare that looped over the candidate's cases only (an empty candidate file and a reference-only case both read ALL IDENTICAL). Both now fail on empty input and on cases missing from either side.
6. Anything that changes how many rows the verifier sees, the chunk shape or the order of a floating-point sum tends to flip near-tie tokens. Two cold runs of one prompt that differ only in prefill chunk size (32 rows against 8,192) diverge at generated token 15 (max |dlogprob| 1.65). That is why draft-window changes, expert permutations and chunk-boundary changes keep failing the exact gate.
7. At temperature 1 the tokens per step move with the sampled text. A draft-on arm at temperature 1 once showed decode 89.9 against 96.3 tok/s that was acceptance noise: the one-row step in the no-draft arms did not move. Use no-draft arms or greedy for step time.
8. A profiled step runs about twice as slow as a real one. Use profile shares, not absolute times.
9. A run that stops on a thermal limit or a power-hold abort is invalid, including its other levels. Rerun from cool cards rather than quoting partial figures. One flag-on arm set died on three power-hold aborts before booting; that was an environment failure, not "no gain".
10. Check the runner's own sign convention. One pair runner printed "+16.33%, positive = B faster" for an arm that was 14% slower (101.3 against 117.9 tok/s).

## Ledger

| Idea | Exact? | Result | Verdict |
|---|---|---|---|
| Router-time expert read (`RADIANCE_XP_ROUTER=1`) | yes | step +11.6% | slower; retry only if the copy traffic drops |
| Separate prefetch stream (`RADIANCE_XP_TP=1`) | yes | decode -4.1%, c16 -4.0% | slower; keep off |
| Next-layer expert prediction | n/a (dump only) | recall 79%, precision 10% | payoff unproven; no prefetch built |
| Split-K of two decode projections | yes | step +0.6 ms | slower on every test |
| Whole-step or per-layer megakernel | study | 0 to 1.4 ms of a 15.4 ms step | do not build |
| `RADIANCE_HC_WRITE_READ=0` | yes | step -0.16% | no win |
| Async Engram gather in decode | yes | step 16.61 to 16.72 ms, no move | no win |
| Shared-first routing + host spin | yes | decode -2.36% | no win |
| Engram read-ahead hint (AHEAD) | yes | prefill -4.8/-1.7/-2.4% (BAAB) | the first +15% was drift |
| Warming the n-gram table through the page cache | yes | prefill -7.8 to -15.3% | slower |
| n-gram table in locked RAM | yes | +0.6 to +5% warm; +12 to +30% cold | not worth 1.5 to 4.5 min boots |
| Hybrid-CED prefill band | yes | +1 to +5% against 0 to 8% spread | no win beyond noise |
| Prefill stager off | yes | -1.76/+2.54/+3.35% against 4.89/2.26/0.89% spread | inconsistent; stays on |
| Compact decoder prefill | yes (after Dec 18 fix) | first version differed in 7 of 10 cases; fixed Dec 18 (`CED_COMPACT=1`, BAAB exact, +15.4% 64K prefill with `SPLIT_INDEX`) | graduated Dec 18 (default ON) |
| History snapshot, first version (cut at the quantum) | no | tokens flipped, cold prefill +24 to +35% | replaced by an in-step save |
| Draft tree | n/a | at most ~6% of first rejections rescuable | closed |
| HeadStart (pre-draft during verify) | n/a | window about 1 of 3.1 ms | dropped |
| Draft confidence (`--draft-confidence`) | no | 4 of 4 pairs differ; decode +2.6% in noise | not exact |
| `draft-min-accept 1.6` | no | decode -14% | slower |
| `draft-max-lanes` 4 / 8 / 6 | yes | N=4 still 9 to 11% below no-draft; N=8 missed 1-user rule; **N=6 passed Dec 18 BAAB** (+0.03% 1-user, +3.9% c8, +10.9% c16 to 235.5 tok/s) | N=6 graduated Dec 18 on `TP4 / 256` & `TP4 / 192` |
| 16-token suffix hybrid (`--draft-suffix on --draft-suffix-max 16`) | no (3 greedy cases shift) | BAAB: JSON 138.8 to 154.4 tok/s (`B1`), overall weighted decode -0.92% (`123.4` vs `124.6` tok/s); 17-row verify GEMM order flips 3 ties | opt-in only for JSON workloads |
| `dspark-walk`, `draft-hybrid` | yes | inside the spread | no win |
| `expert-pin-top 0.20` and `0.25` | yes | c16 -11.4% and -12.5% | slower |
| Per-layer expert balancing (EPLB-lite) | no | tokens diverge at positions 7 to 15; decode -1.5% | not exact; opt-in only |
| Ferry eviction order | yes | c16 194.2 against 201.7 tok/s | no gain |
| Larger host pool for prefill rings | n/a | ranks 1 to 3 still got no ring | a config change cannot buy it |
| 4-bit RTN on dense uncalibrated tensors | n/a | median KLD 0.1229 against 0.0879 | over the 0.10 limit |

## Decode step

**Router-time expert read.** Start copying a missed expert when the router decides, not when the kernel needs it. Exact (three strict pairs identical), and the copy counter works (0 off, about 27,600 on). One-row step was 24.04 and 25.28 ms off against 27.67 and 27.36 ms on (+11.6%, against 5% same-setting noise); decode 116.6 and 120.2 tok/s off against 104.6 and 107.5 on. The cause, about 84 MB a step of extra copy traffic on the same host link the misses already use, is inferred, not measured. Retry only if you can cut the copy traffic, for example by copying fewer, better-predicted experts.

**Separate prefetch stream (`RADIANCE_XP_TP=1`).** Upstream's next-layer prefetch stream, opened for DeepSeek. Exact. Single-stream decode 105.26 to 100.92 tok/s (-4.1%), c16 201.7 to 193.6 tok/s (-4.0%), prefill +3.0/+1.0/+1.8%. The stream costs decode throughput even with no predictions; an upstream code comment reports the same shape on a Qwen model at TP2 (20.5 ms a step against 10.1 without the stream). The port to this model's F32 router also failed the strict register-spill gate on its unit: an upstream kernel in the same file spills 67 VGPRs and 272 B of scratch. Keep it off. If you retry prefetch, move the copies onto the existing mover path instead of a second stream.

**Next-layer expert prediction.** Predict layer k+8's missed experts from layer k's router state. A router replica reproduced the engine's expert histograms 100.0% (c1) and 99.9% (c4). Recall of non-resident experts at k+8 with 14 candidates a layer was 79.3% (c1) and 81.5% (c4); precision only 10 to 11%, which means about 47 experts a rank a step copied at c1, roughly 70% of a 23.6 ms step at the planned link rate (inferred). A capped plan (k+2, at most 2 copies a rank-layer, skip layers 1 to 5 and 15) keeps 54% / 50% of misses at about 34% precision, with an inferred ceiling of 2.4 to 4.0 ms of a 23.6 ms step before lead time and link contention. The prefetch attempt above lost 4.1% at about three times that precision. Status: recall is good, payoff unproven, no prefetch code was built; only a dump tool exists. Retry only with a copy path that does not compete with the misses for the link.

**Split-K of `attn_q_a` and `attn_kv`.** These two int8 projections take about 2.55 ms of a 15.4 ms one-row step. Splitting the K loop across more of the card, with the original add order kept, is exact (23 of 23 device cases, probes identical). It is slower: kernel bench at M=1, N=1280 K=5120 went from 5.39 to 7.80 µs and N=512 K=5120 from 3.42 to 5.31 µs; four-card steps in off, on, off order were 16.64, 17.24 and 16.66 ms (+0.6 ms, against 0.02 ms between the two off runs). The kernel's fixed cost at one to six rows is larger than the work it spreads out. Do not retry this split shape.

**Megakernel.** A study, no code shipped. Chained launches already wait on counters, preload weights before the wait and hand off between cards inside the kernel, and the cards are busy 90 to 97% of a step. The gain unique to a persistent kernel is an estimated 0 to 1.4 ms of a 15.4 ms step, and one register budget for the whole kernel would put the big kernels at 6 waves a SIMD. Fusing small producer kernels into their consumers is the better lever (estimated 0.3 to 1.7 ms).

**`RADIANCE_HC_WRITE_READ=0`.** BAAB: step 22.98 against 22.95 ms (-0.16%), decode 115.7 against 115.8 tok/s, prefill +0.14/+0.14/+0.02%; all 6 exactness pairs identical. No win. Leave the default.

**Async Engram gather in decode.** Run the two Engram gathers on a thread and wait for each at the step that needs it. Exact (15 of 15 cases identical). The one-row step did not move: 16.63 (off), 16.67 (async), 16.61 (read-ahead), 16.72 ms (both). The step-floor profile below points the same way: the late card in each all-reduce wait is the one reading a missed expert over the link.

**Shared-first routing and host spin.** `RADIANCE_DS41_EARLY_SHARED=1` with `RADIANCE_HOST_SPIN_US=200`. Bit-identical (six strict pairs). Single-stream decode 92.52 tok/s off, 90.34 on (-2.36%, worse in both halves); c8 +1.00% and prefill -1.22/-0.49/-0.01% are inside the spread. Both flags were confirmed active, so this is not an activation failure. Other spin values and single-flag runs are untested.

**What the decode step is made of** (from the step-floor and rank-balance profiles; useful when picking the next lever). The one-row step is 16.64 ms mean and 15.41 ms best. The kernels keep each card 90 to 97% busy. All-reduces take 2.91 ms a step, of which about 2.3 ms is waiting for the slowest card. The slow card is the one running a routed expert it does not hold: a resident expert call takes about 10.6 µs, a missed one 200 to 1,150 µs. Turning expert promotion off made it worse: waits tripled and the stamped step went from 29.92 to 35.68 ms (stamped runs are slower than unstamped ones, so compare only stamped arms). One more point of expert hit rate is worth about 0.7 to 1.0 ms a step at one row and 1.7 to 2.9 ms at four rows (an estimate from stamped runs plus a model). The all-reduce kernel's own floor is 13.6 µs a call, about 1.06 ms a step, so do not tune the kernel.

## Prefill

**Engram read-ahead hint (AHEAD).** A helper thread walks the table rows of the next chunks. One boot showed +15, +16 and +16% prefill at 16K, 32K and 64K. BAAB on the shipping shape did not repeat it: AHEAD's mean was 4.8%, 1.7% and 2.4% below the reference, all pairs exact. The one-shot probe swung 17 to 22% between two identical reference boots, so the first result was drift. The gather waits on the disk: about 1,080 major faults a second, each reading one 4 KiB page because the mapped range is advised random access.

**Warming the n-gram table through the page cache.** Read all 104 GiB after boot. Prefill got slower by 15.3/15.2/8.0% and 12.8/14.3/7.8% at 16K/32K/64K in two reference arms. All pairs exact. The table was 58.4% resident before and 45 to 48% right after the read. The host pins about 96 GB for the server and runs MGLRU, which evicts pages read once ahead of older cached pages, so a one-pass read pushed out the rows later prompts reuse and then most of itself.

**n-gram table in locked RAM (`ngram-placement: ram`).** BetterBench prefill medians at 16K / 32K / 64K, tok/s, with boot time:

| Arm | Table resident before | 16K | 32K | 64K | Boot |
|---|---|---|---|---|---|
| disk, warm | 71.4% | 5,307 | 5,923 | 5,815 | 35.3 s |
| RAM (first) | 72.1%, then 0% after the copy | 5,500 | 6,225 | 5,853 | 266.6 s |
| RAM (second) | 0.0% | 5,490 | 6,218 | 5,851 | 90.6 s |
| disk, cold | 0.0% | 4,235 | 4,966 | 5,209 | 35.3 s |

Against a mostly warm disk table the in-RAM table gains 3.4 to 3.6% (16K), 5.0 to 5.1% (32K) and 0.6 to 0.7% (64K). Against a cold table, as after a reboot, it gains 12 to 30%. The copy drops the disk cache behind it, so a disk-placement server started next begins cold. Keep `disk` unless cold-start prefill is what you care about. The first RAM boot logged 34 copy-watchdog error lines ("no queue advance for 5 s") but served normally and answered identically.

**Hybrid-CED prefill band.** Engages only from 5,141-row chunks, so it needs a chunk of 8192. The pull request it came from claimed 14 to 29%. Exact everywhere. Band over off at 16K/32K/64K: no-draft 1.054/1.045/1.011; BAAB first half 1.125/1.046/0.990; the same-setting noise between two band arms was 1.083/1.049/1.002; chunk 8192 alone against 4096 was 0.961/0.859/0.987. The gain is inside the noise. Two arms were lost to a power-hold stop during a 64K spike and were not rerun. Why BetterBench showed nothing: at its 11.8K prompt the tail pass is 1,056 rows, below the engage threshold, and follow-up turns are prefix-cached to 94 new rows. Probe prompts of exactly 16,000/32,000/64,000 tokens did engage it: +1.8/+1.9/+6.6% against an inert control at +2.5/+2.5/+1.6%.

**Prefill stager off.** Turn off the expert-staging copy during prefill. Exact (18 identical pairs over three card runs). Depth run on the shipping preset: -1.76%, +2.54%, +3.35% at 11.8K, 23.5K and 47.1K prompt tokens against same-setting spreads of 4.89%, 2.26% and 0.89%, so only 47.1K cleared its spread. An earlier short run with a different harness gave +8.96% at 5.9K and +6.27% at 25.7K, and a first run on another preset gave -1.7/-2.3/+1.6%. Run-to-run noise exceeded the within-run spread, so the stager stays on. A repeat with 16 samples a depth at 11.8K and 23.5K is the cheapest way to settle it. Unmeasured: the planner still reserves an 858.63 MiB ring when the stager is not armed.

**Compact decoder prefill.** Run the upper 19 layers only on rows within a margin of a kept position. Partial-range chunks changed the output from token 0 in 7 of 10 probe cases. Not exact; the code is kept on a branch and not shipped.

**History snapshot, first version.** A follow-up turn resuming from a chat's history end is a large win (25,888 cached tokens, 0.48 s against 5.51 s cold). The first version cut every single-turn prompt at the history end rounded to a quantum, which is not a chunk boundary a cold prefill would use. That added a tiny final chunk and changed the linear-state chunk partition: the 13K cold probe diverged at token 15 (max |dlogprob| 1.610 where the top-2 margin was 0.0128), the follow-up at token 5, and cold prefill got 24% and 35% slower on the 26K and 49K probes. The version that shipped saves the snapshot inside the step instead, and a resumed answer is identical to a cold run on the same chunk grid (1.67 s against 7.66 s). The rule: a resumed answer can only be compared with a cold run on the same chunk grid, and changing the chunk shape changes output slightly, as any float-order change does.

**Prefill all-reduce is not a wire problem.** Prefill all-reduces already use the lossless coded two-shot (50,960 coded calls, 0 lossy, 0 uncounted in one run). The all-reduce share of prefill time is mostly rank skew: the fastest instances take 2.56 to 2.59 ms a call, six seven-call instances take 9.3 to 15.6 ms, and about 1.2 s of a 50K-token read is rank skew. Switching wire formats is not a lever.

**Prefill rings on ranks 1 to 3 through `host-pool-mib`.** Raising 77,824 to 81,920 did not engage the path: under `expert_tiered` with a lending cache every rank's overflow rises by the same amount, so the room left for rings stayed 1,162 MiB (rank 0 only). Rings on ranks 1 to 3 need a planner change, not a config change.

**Streaming experts is not a preset lever.** Per card: 31.86 GiB, 27.93 claimable, 3.34 static, 24.58 elastic (19.23 experts, 5.35 KV). The KV share is already lent to the expert slab when no request holds it, so a smaller `max-model-len` or fewer sequences frees at most 0.3 to 1.5 GiB more a card (2 to 10% of the streamed 15 GiB).

## Draft model and speculation

**Draft tree.** Closed by measurement. At first rejections on the first draft row, the trunk's token is the drafter's rank 2 in only 6.1% of cases (70 of 1,145; prose 3.7%) and outside the 32-token shortlist in 76.9% (prose 80.6% of 955 rejections). A 2-branch tree rescues at most about 6% of those rejections; the misses are drafter quality, not branching. The engine also has no tree-verification path, and each extra verified row costs about 1.55 ms, so a tree is estimated at 8 to 10 ms for +0.15 to +0.3 tokens a step.

**HeadStart (start the next draft block during the verifier's late layers).** Dropped. The drafter reads taps from layers 37 to 39, and layer 39's tap exists only after layer 38. The window that pre-drafting could hide is layer 39 plus the head plus the sampler, about 1 ms of the 3.1 ms drafter, and two branches would run 2 x 3.1 ms of drafter work on the same bandwidth-bound cards. Feeding earlier layers changes the drafter's input from what it was trained on, and acceptance would fall.

**Draft confidence (`--draft-confidence`).** Ported from a community fork. Not exact: all four on-versus-off pairs differ (worst |dlogprob| 1.602; 10 strict cases differ), and the two on-arms differ from each other while the two off-arms are identical. Decode +2.57% (+1.27% and +3.88% in the two halves) against a same-setting noise floor of up to 6.2%. Cause by code reading only: the draft window is chosen by maximising tokens a millisecond from measured step times, so it varies run to run; each window changes the verify row count, hence kernel shape and bf16 rounding. A force-K arm (`RADIANCE_DRAFT_FORCE_K=3`) would test that and has not been run.

**`draft-min-accept 1.6`.** Not exact (1 of 4 cases differ, worst |dlogprob| 0.041) and slower: decode 101.3 against 117.9 tok/s (-14%). The step looks shorter (17.29 against 22.94 ms) only because fewer drafted tokens are accepted.

**`draft-max-lanes`.** It turns drafting off above N decoding requests. With N = 4, c8 and c16 recovered only +1.1% and +4.6%, still 9 to 11% below drafting off (c16 236.4 tok/s with drafting off). The boot log says why: it turns off only the draft query and verification; the drafter still runs its context pass for every row. A later N = 8 arm on the 2.10.1 line did not clear its ship rule, so the key stays off in the shipped presets. Recovering the no-draft c8/c16 numbers needs a path that skips the drafter itself while gated and rebuilds its state when load drops.

**`dspark-walk` and `draft-hybrid`.** 2.298 and 2.257 tokens a step respectively, against 2.281 for the plain five-draft adaptive run, and c1 77.2 and 76.7 tok/s. Inside the spread. `--dspark-walk on` also does nothing with the shipped coupling on, because it is guarded by `!draft_coupling`.

**Acceptance is not moved by the knobs we tried.** Temperature 0, 0.6 and 1.0 gave 2.278, 2.314 and 2.259 tokens a step. An older file with more trunk bits (4,416 routed-expert rules at 3 bits and 336 at 4 bits) gave 2.318 tokens a step and was 8% slower; that is not a test against the native trunk. Acceptance depends on the content: code 3.67 tokens a step, step-by-step reasoning 3.70, prose essays 1.41 (first-position acceptance 0.33, falling to 0.00 by position 4). With a step of about 20.1 ms plus 1.55 ms per verified draft, prose is estimated at 59 / 61 / 57 / 51 tok/s at verify depth 0 / 1 / 3 / 5: drafting does not pay on prose. In the shipped model 964 of 15,360 trunk routed experts (6.3%) are above 2-bit and the other 93.7% are 2-bit. Retraining the drafter on this model's own outputs is planned and not started.

## Expert placement and memory

**`expert-pin-top`.** Default 0.0245. At 0.20, 788 of 3,936 routed experts are pinned, slab slots fall from 1,785 to 1,070 and static VRAM rises from 4.19 to 11.04 GiB; stream bytes rose 24% (1.47 to 1.83 TB) and slab residence fell from 94.6% to 93.3%. c4/c8/c16 went 152.6 / 178.9 / 201.7 to 142.3 / 169.9 / 178.7 tok/s (-6.8% / -5.0% / -11.4%). 0.25 gave c16 -12.5% earlier. Single-stream decode rose 3.8% at 0.20, but update latency p99 got worse (27.7 to 30.4 ms) and the c4 to c16 loss rules it out. The smaller slab thrashes more than the pinned set saves.

**Per-layer expert balancing (EPLB-lite, `RADIANCE_DS41_EP_BALANCE=1`).** A per-layer expert permutation lowers the profile's slowest-rank to mean load from 1.146 to 1.000. It changes the order of floating-point partial sums in the all-reduce, so tokens diverge from the reference at positions 15 / 15 / 7 / 9 (max |dlogprob| 1.473). Decode 105.26 to 103.69 tok/s (-1.5%), c4 -2.7%; the c16 figure was thermally invalid and is not quoted. A simulation had estimated the busiest card's expert phase at 0.94 of the contiguous layout at one row. Not exact, so opt-in only. Moving experts between cards can never be bit-exact; this is also why fixed expert placement cannot even out prefill, where the slowest card changes from chunk to chunk.

**Ferry eviction order.** Exact; c1/c4/c8/c16 82.4 / 144.2 / 176.7 / 194.2 against 81.4 / 152.6 / 178.9 / 201.7 tok/s; residency 94.39% against 94.42%. 14,915 of 17,006 promotions (87.7%) were readmits, so the swap cycle, not eviction order, sets residency.

**Idle-reserve trim variants.** The shipped trim (`place-shadow-slots 8`, `place-turnover-floor 8`) lowered the one-row step 0.25 ms (-1.1%) with +0.30 points of hit rate; all 13 pair checks identical. Two variants did not ship: one adding `gpu-memory-mib 32432` (step -1.7%, hit +0.44 points) had no 64K-prefill or shared-card arm, so it stays unproven; a variant named `host` made the step 22.7% slower.

## Quantization

**4-bit RTN on dense uncalibrated tensors.** Moving 131 uncalibrated dense weights from `i8a8h` to 4-bit round-to-nearest gave a median KLD of 0.1229 against 0.0879 at `i8a8h`. The limit is 0.10. Note that 0.0879 compares two quantized containers over a fixed prompt set, not the original weights. A calibrated 4-bit variant has not been tried.

## Not dead, but not proven

These did not fail; they did not clear the bar, and a better test may flip them.

- **Fused connection ops (`FUSE_CONN`) — graduated Dec 18, 2026 (default ON).** Fuses the activation quantizer into the norm and all-reduce kernels. On Dec 18 we also caught and fixed a single-rank FP32 addition-order and BF16 rounding mismatch in `post_collapse_norm_hq_run` (masked by power-of-two denominators in `r4d_selftest`) so TP1, TP2 and TP3 are byte-identical alongside TP4. Passed Gate 1 BAAB on TP4 / 256 and full 17-case TP2 exactness (`0.000000` worst logprob difference).
- **`RADIANCE_DS41_ENGRAM_GATHER_AHEAD` — graduated Dec 18, 2026 (default ON).** A helper reads chunk k+1's Engram rows during chunk k and uses them only on an exact id and operand match, so output cannot change. Together with `FUSE_CONN` in Gate 1 BAAB from a `0.0%` dropped n-gram table on the shipping TP4 / 256 preset, cold BetterBench prefill rose `+14.8% / +13.4% / +6.4%` (`3,758 / 4,294 / 4,084` to `4,313 / 4,868 / 4,346 tok/s`) and decode step time fell `1.35%` (`22.75` to `22.44 ms`) with all 6 exactness pairs identical.
- **Producer fusion** into the kernels that consume them (estimated 0.3 to 1.7 ms), and **prefetching while a kernel waits** (estimated 0 to 0.5 ms), are the levers the megakernel study left open.
- **Skipping the drafter itself while `draft-max-lanes` gates it**, and a **16-sample repeat of the stager at 11.8K and 23.5K tokens**, are the cheapest unresolved tests above.

## If you add to this file

Write the setup (cards, preset, build, seqs, chunk and interval), the arm order, the same-setting spread, whether the output was exact, and whether the cause is measured or inferred. A negative result without those cannot be told apart from a noisy run.
