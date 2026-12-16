# DeepSeek V4.1 Flash on RDNA4

The presets target 32 GiB Radeon AI PRO R9700 cards (`gfx1201`). Tensor parallelism (TP) splits the model across GPUs. This release candidate keeps the exact tensor-parallel wire format and FP8 KV cache. The published RAD artifact is about 252 GiB; its weights and n-gram table do not all fit on a single card or in 64–128 GiB of host RAM.

## Choose a starting point

| GPUs | Installed host RAM | Starting context | Preset |
|---|---:|---:|---|
| 4 | 256 GiB | 400,000 | [TP4 / 256](configs/ds41-tp4-256gib.yaml) |
| 4 | 192 GiB | 131,072 | [TP4 / 192](configs/ds41-tp4-192gib.yaml) |
| 4 | 128 GiB | 131,072 | [TP4 / 128](configs/ds41-tp4-128gib.yaml) |
| 4 | 96 GiB | 32,768 | [TP4 / 96](configs/ds41-tp4-96gib.yaml) |
| 2 | 256 GiB | 131,072 | [TP2 / 256](configs/ds41-tp2-256gib.yaml) |
| 2 | 192 GiB | 131,072 | [TP2 / 192](configs/ds41-tp2-192gib.yaml) |
| 2 | 128 GiB | 65,536 | [TP2 / 128](configs/ds41-tp2-128gib.yaml) |
| 2 | 64 GiB | 8,192 | [TP2 / 64](configs/ds41-tp2-64gib.yaml) |
| 1 | 192 GiB | 32,768 | [TP1 / 192](configs/ds41-tp1-192gib.yaml) |
| 1 | 128 GiB | 16,384 | [TP1 / 128](configs/ds41-tp1-128gib.yaml) |
| 1 | 64 GiB | 8,192 | [TP1 / 64](configs/ds41-tp1-64gib.yaml) |

Five presets are measured on four and two cards - 256, 192 and 128 GiB of host RAM - plus the published TP4 / 256 file, which the release gate measured. The five share one shape: a 4,096-token prompt chunk over `checkpoint-interval: 8192` (a 2,048-token chunk on the two 128 GiB presets), `prefix-resume: nearest`, drafting on at adaptive depth 3, the expert profile pinned, and the vision tower in host RAM. One chunk in two skips on the cells at 192 GiB and above, two in four at 128 GiB.

| Cards | Preset | Context | Sequences | Code tok/s | Prose tok/s | Reasoning tok/s | 16K prefill tok/s | Follow-up 6K / 12K / 26K |
|---|---|---:|---:|---:|---:|---:|---:|---|
| 4 | [TP4 / 256](configs/ds41-tp4-256gib.yaml) | 400,000 | 16 | 115.7 (weighted) | — | — | 3,558 | 3.61 s / 2.38 s / 3.21 s |
| 4 | [TP4 / 192](configs/ds41-tp4-192gib.yaml) | 131,072 | 8 | 141.2 | 65.6 | 135.4 | 3,950 | 3.69 s / 2.42 s / 2.97 s |
| 4 | [TP4 / 128](configs/ds41-tp4-128gib.yaml) | 131,072 | 6 | 139.5 | 65.6 | 135.9 | 4,456 | 3.31 s / 2.35 s / 2.85 s |
| 2 | [TP2 / 256](configs/ds41-tp2-256gib.yaml) | 131,072 | 6 | 70.5 | 38.1 | 76.7 | 2,081 | 10.96 s / 5.38 s / 6.98 s |
| 2 | [TP2 / 192](configs/ds41-tp2-192gib.yaml) | 131,072 | 4 | 70.1 | 38.3 | 77.1 | 2,307 | 10.89 s / 5.32 s / 6.93 s |
| 2 | [TP2 / 128](configs/ds41-tp2-128gib.yaml) | 65,536 | 4 | 71.8 | 39.2 | 78.8 | 1,310 | 11.44 s / 5.31 s / 6.76 s |

The rows: one request at a time, greedy, 400 generated tokens, the fifth repeat of the same prompt, and a single cold 16,000-token prefill; each server started under a memory limit equal to the row's RAM, on four R9700 cards at 210 W, Dec 16, 2026, with `RADIANCE_DS41_CHAIN=1` and no other variable. The follow-up column is the whole second turn (200 generated tokens) on a 6,000-, 12,000- and 26,000-token conversation. The TP4 / 256 row is the release gate's weighted BetterBench number for the file as published, and its 3,558 tok/s is BetterBench's 16K depth, an 11,834-token prompt.

The first request on a new topic is 15 to 40% slower than the fifth repeat until the experts it needs are on the cards: 105 / 56 / 119 tok/s (code / prose / reasoning) on TP4 / 192, 109 / 56 / 119 on TP4 / 128, and 43 / 28 / 48, 43 / 28 / 48 and 44 / 28 / 49 on TP2 / 256, TP2 / 192 and TP2 / 128.

Three things the table shows that the settings do not say out loud. Prose accepts fewer drafts than code: about 1.45 tokens a step against 3.05, which is why prose reads 65 against 141 tok/s on four cards and 38 against 70 on two. A conversation shorter than the 8,192-token interval has no resume point, which is why the 6,000-token follow-up re-reads everything (cached tokens 0 in all of them) while the 12,000- and 26,000-token ones resume at 11,984 and 24,576. And on four cards the RAM tier buys context rather than speed: the three TP4 cells sit within 2.5% of each other because none of them spills an expert to disk.

**Short chats are slower than in the published two-card files.** The published TP2 / 192 wrote a checkpoint every 2,048 tokens, so its 6,078-token follow-up resumed at 4,096 and its reply began after an estimated 1 to 2 s; the new file re-reads all 6,078. On two cards a chat under 8,192 tokens therefore waits about 5 to 6 s before each reply starts (about 2 s on four cards) against an estimated 1 to 2 s before, and the whole second turn with a 200-token reply takes 10.9 s instead of 7.8 s. A longer reply recovers the difference because the new file generates faster - 38 tok/s on prose and 70 on code against about 27 estimated for the old file from its turn totals - and past 8,192 tokens it is quicker again (12,078 tokens: 5.3 s against 7.7 s). The chat-history snapshot that removes the cost is gated and ships in the next update; until then the [TP2 / 192](https://github.com/Pearcenator/RadianceDeepSeek41/blob/a0620c6f/configs/ds41-tp2-192gib.yaml) and [TP2 / 128](https://github.com/Pearcenator/RadianceDeepSeek41/blob/a0620c6f/configs/ds41-tp2-128gib.yaml) files from the morning of Dec 16 are in the repository history for anyone who prefers the old trade, and raising `checkpoint-interval` is not an alternative: nothing above 8,192 was measured with the skip.

Five of the eleven presets in `configs/` carry no figure ([TP4 / 96](configs/ds41-tp4-96gib.yaml), [TP2 / 64](configs/ds41-tp2-64gib.yaml), [TP1 / 192](configs/ds41-tp1-192gib.yaml), [TP1 / 128](configs/ds41-tp1-128gib.yaml), [TP1 / 64](configs/ds41-tp1-64gib.yaml)); they are unchanged: a 512- or 1,024-token chunk, `num-speculative-tokens: 0`, no `expert-profile` line, and no measurement. That combination is a large part of why two-card users report 30-40 tok/s, and the measured TP2 row above - 70.1 tok/s against the 26 tok/s the published TP2 / 192 file generated - is what drafting, the profile and a 4,096-token chunk together are worth. Measured presets for those sizes follow. NVMe can be much slower than RAM on a cold or scattered workload; with a slow drive these configurations may not be practical.

## Start and check

1. Download the [model and optional matching template/profile](https://huggingface.co/Pearcenator/DeepSeek-V4.1-Flash-1214-YOCO-RCO-IQR-V4-RAD/tree/main). Put the RAD and any sidecars on a local NVMe drive with enough free space for the model plus working files. Point the preset's `model:` at the actual file. Keep the server loopback-only unless you intend to expose it and have set up access control.
2. Run `radiance --config configs/ds41-tp2-128gib.yaml --check` (substitute the chosen file). This validates the file, not device discovery or allocation. Start with an empty GPU, no other large processes, and one short text request. Inspect the startup placement report and logs for allocation success, correct GPU count, KV capacity and file-backed expert placement. Increase context or batch only after measuring peak RAM/VRAM and request latency. If allocation fails, lower batch, sequence count and/or context and inspect pinned host/disk budgets; do not assume more swap will make GPU-pinned memory fit.
3. To compare with Wave 4, use the original benchmark config and matching expert profile, workload, flags and hardware. Do not compare a disk-backed one-card run directly with the measured four-card result.

## Speed settings

The DeepSeek-V4.1 plugin starts with the speed settings our TP4 gates measured. An unset variable takes the default below; an explicit setting still wins. The plugin declaration note records one line, `DS41 speed settings: ...`, with the state of all seven (shown in `--debug-graph` and the dashboard notes); when chaining is off it says `chain off (RADIANCE_DS41_CHAIN=1 turns it on)`. Start a preset with chaining enabled:

```sh
RADIANCE_DS41_CHAIN=1 radiance --config configs/ds41-tp4-256gib.yaml
```

`RADIANCE_DS41_CHAIN=1` stays the one setting set by hand because `libr4d`'s chain gate is process-wide and also changes launches of other plugins served in the same process. It is worth 62.4 tok/s against 58.7 on TP4, one request, no drafting; with drafting on (fixed five drafts) BetterBench read 111.4 tok/s with the flag and 99.1 without it.

| Variable | Default | What it changes | Output | How to turn it off or change it |
|---|---|---|---|---|
| `RADIANCE_DS41_CHAIN` | off (opt-in; set `1`) | chained launches for DS41 decode rows (GGML linears, lm_head, embedding, routed experts up to 4 tokens, small-form moe_scatter, swiglu_clamped, elementwise, mHC, scored router, sparse attention and indexer) | documented byte-identical to plain launches; our probe checks it | set `0` or unset. It stays opt-in because the `libr4d` row list includes rows other plugins launch, and chaining those would change their launches too. |
| `RADIANCE_DS41_STEP_TRIM` | `7` | bit mask of step-op trims: `1` runs the shared expert's gate_up under the router's projection at decode, `2` has each layer's router write its own routing-table row (not with the drafter), `4` fills the shared arm's ones plane once a step | measured identical (all three switched off together, drafting off, 5 cases) | set `0` (or clear bits) |
| `RADIANCE_DS41_AR_PCN4` | on | at four ranks, fuses the all-reduce into `mhc_post_collapse_rmsnorm` (wire exact sums exactly) | measured identical (all three switched off together, drafting off, 5 cases) | set `0`; has no effect at TP1, TP2 or TP3 |
| `RADIANCE_DS41_DEDUP_Q` | on | reuses a projection's quantised activation for the next projection when both have the same recipe, skipping one quantiser launch; applies to decode and prefill at every TP | measured identical (all three switched off together, drafting off, 5 cases) | set `0` |
| `RADIANCE_DS41_QKV_MULTI` | on | fuses the query and key/value projections into one `gemm_nt_q_multi` launch for batches of at most 16 tokens | **changes output:** greedy runs diverged after 29 to 42 tokens in all 5 cases against the switch off, the chosen-token logprob differing by up to 0.40 (mean 0.006 to 0.037) before the first differing token, because float accumulation order differs between the fused launch and the separate chained rows and the int8 activation quantisers amplify it | set `0`; every figure published for this container was measured with it on, and we have no measurement that either path is closer to the original model |
| `RADIANCE_DS41_COUPLE_QTEMP` | `0.95` | sampling temperature of the coupled DSpark draft walk (`q_temp`, top 8 of 32 candidates); only with `draft-coupling: on` and a DSpark drafter | draft proposals can change, so drafted sampling can differ; target verification is unchanged; no effect without drafting | set `0.6` (the old stock value) or another positive value |
| `RADIANCE_DS41_DSPARK_CAND` | `32` | number of head top candidates the DSpark Markov walk scores when proposing drafts (1..32) | draft proposals can change, so drafted sampling can differ; no effect without drafting | set `16` (the old metadata value) or another value 1..32 |

Invalid numeric values for `COUPLE_QTEMP` or `DSPARK_CAND` keep the default. The presets under `configs/` and the compose files need no environment variables for the other six settings, and the only DeepSeek variable left to set by hand, `RADIANCE_DS41_CHAIN=1`, is a speed setting rather than a requirement: the server starts without it. They the compose files pass `RADIANCE_DS41_CHAIN` through and leave it unset unless `.env` says otherwise (`.env.example` sets it to 1, and a server that also serves other models may prefer it unset so their launches do not change), while a direct start command should keep `RADIANCE_DS41_CHAIN=1` as shown above. `RADIANCE_DS41_CED_SKIP` is separate and covered below.

Two drafting defaults changed with the speed settings: `RADIANCE_DS41_COUPLE_QTEMP` (`0.6` → `0.95`) and `RADIANCE_DS41_DSPARK_CAND` (`16` → `32`). With drafting on, output can differ from the old defaults. Both differences sit inside the drafter's proposal step, and every drafted token is still verified by the model, so a run can accept a different token only where the top two candidates are nearly tied — the same kind of difference speculative decoding shows against plain decoding.

## Wave 5-8 settings

The [TP4 / 256](configs/ds41-tp4-256gib.yaml) preset carries the Dec 15, 2026 settings. What each one does to the output, measured with greedy log-probability probes against a run without speculative decoding (Dec 15, 2026, four R9700 cards):

- `kv-cache-dtype: fp8` is exact: identical tokens to a `bf16` KV cache at 16K, 32K, 60K and a 32K prefix-cache resume (maximum log-probability difference 0.00000).
- The layer-20 CED prefill skip, on by default, is exact (below).
- Speculative decoding is not bit-identical to plain decoding, in stock Radiance or here. The verify step computes several rows at once, so log-probabilities move by up to about 0.26 nats and a token can flip where the top two candidates are nearly tied. Stock speculative settings and the K3 setting below both fall in that range; fixed and adaptive depth also differ from each other. Set `num-speculative-tokens: 0` if you need bit-identical output.

What changed in the last two waves:

- The CED prefill skip is on: a prompt chunk stops after layer 20 instead of running all 40 layers. Nothing sets it up beyond the preset, and `RADIANCE_DS41_CED_SKIP=0` in the server's environment turns it off. It engages only on a prompt chunk that has 2,560 prompt tokens after it, that writes no checkpoint, and that is not within 2,560 tokens below a position where this conversation may write a checkpoint, so `max-num-batched-tokens` decides whether a preset can skip at all and `checkpoint-interval` decides how many chunks do and what a follow-up turn costs. An unset `checkpoint-interval` means 2,048, not "no checkpoints". The first chunk skips only when at least 2,560 tokens follow its end, so a prompt needs its chunk size plus 2,560 tokens — 6,656 at the shipped 4,096 — before any chunk skips. A chunk closer than that margin would leave a snapshot's top-layer windows one skipped chunk stale, and chunk edges move off the interval grid whenever another request shortens a chunk or a turn resumes at an arbitrary position, so the server measures the distance to the next checkpoint rather than trusting the chunk length. The log says which way it is: look for `the CED prefill skip is on` (or `cannot engage at --max-num-batched-tokens`, which names the fix), and `the CED skip engaged` on the first chunk that skips. This release ships a 4,096-token chunk over `checkpoint-interval: 8192`, so one prompt chunk in two skips; its cold prefill at 16K, 32K and 64K measured **3,558 / 4,151 / 3,894 tok/s** (release gate of Dec 16, 2026, whose exactness cases are identical with the skip on and off; measured on the TP4 / 256 preset plus the `expert-profile` line enabled, `vision-tower-placement: ram`, the chat template override and sampling defaults — enable the `expert-profile` line in your copy to reproduce these figures). Those read below the 5,752 tok/s of the deeper 8,192-over-65,536 shape, because this preset resumes follow-ups from a checkpoint instead of re-reading. The deeper shape we measured earlier, 8,192-token chunks over `checkpoint-interval: 65536`, reads a 64K prompt cold at 5,752 tok/s against 3,233 without the skip, and pays for it on every follow-up turn. A probe at 16K, 32K, 60K and a 32K prefix-cache resume produced identical tokens with and without the skip (maximum log-probability difference 0.00000), and the release gate re-runs that comparison on the shipped shape.

| Prompt chunk | `checkpoint-interval` | Chunks that skip | Why |
|---:|---:|---|---|
| 2,048 | 4,096 | none | every chunk ends inside the margin below a checkpoint |
| 2,048 | 8,192 | 2 of 4 | two chunks sit 4,096 and 2,048 tokens below the checkpoint |
| 4,096 | 8,192 | 1 of 2 | the shipped shape |
| 4,096 | 16,384 | 3 of 4 | one chunk inside the margin per interval |
| 8,192 | 32,768 | 3 of 4 | |
| 8,192 | 65,536 | 7 of 8 | follow-ups under 64K are slow: a 32K follow-up re-read the whole conversation (5.5 s against 0.47 s at 8,192) |

Keep the interval four chunks wide (`interval = 4 * chunk`) with the largest chunk the preset's memory allows.

One request at a time, novel text, page cache warmed by a discarded pass, same build and cards, Dec 16, 2026 — a different method from the BetterBench numbers above, so compare rows here, not across: a 4,096-token chunk on the TP4 / 256 GiB preset reads cold prompts of 15,698 / 31,378 / 62,738 tokens at 3,074 / 3,494 / 3,169 tok/s with the skip off, 3,999 / 4,199 / 3,528 at the shipped `checkpoint-interval: 8192`, and 5,024 / 5,785 / 4,524 at 16,384. The 16,384 line is about 25 to 38% more cold prefill for a follow-up that re-reads up to 16,384 tokens instead of up to 8,192. The release gate compared the skip on and off at 2,048 / 8,192, 4,096 / 8,192, 4,096 / 10,000 and 4,096 / 16,384 — 44 cases, 6,852 generated tokens, all identical — all with `prefix-resume: nearest`, and the one-request speed rows above were measured at 4,096 over 8,192 and 16,384; the other rows follow from the same distance rule and were not run.

To make a preset that cannot skip engage it, three lines in the model's block, in this order: `max-num-batched-tokens: 2048` or more (memory permitting, not measured on the small presets), `checkpoint-interval: 8192` or four times the chunk, and `prefix-resume: nearest`. The third is not optional: `prefix-resume` defaults to `exact` when a prefix cache is on, and in exact mode every position where a cold run starts a chunk is also a possible snapshot, so a chunk below 2,560 tokens can never skip whatever the interval says. The very first pass over unseen text is slower again, 2,741 / 2,897 / 2,662 tok/s at those depths with the skip off, because the 103 GiB n-gram table is read from NVMe until the page cache holds the rows it needs.
- A follow-up turn resumes from the nearest checkpoint, but only once the conversation is longer than one interval: a prompt gets a snapshot at the last interval boundary, or at a tail snapshot at least a quarter interval past it (`Scheduler::tail_checkpoint`), and a conversation shorter than the interval has no resume point at all, so every turn re-reads it from the start. At the shipped 8,192 a 12,078-token follow-up resumed at 11,984 and a 26,078-token one at 24,576; at 16,384 a 12,078-token follow-up re-read all of it and a 26,078-token one resumed at 25,984. The interval is a trade: each interval costs one fully computed chunk (a half of the prompt at 4,096 over 8,192, a quarter at 4,096 over 16,384) and saves the re-read on a follow-up. `checkpoint-interval: 65536` makes follow-ups under 64K slow — a 32K follow-up re-read the whole conversation there, 5.5 s against 0.47 s at `checkpoint-interval: 8192`.
- `draft-depth: adaptive` with `draft-depth-min: 3`, `draft-depth-max: 3` and `draft-depth-stop: 0` verifies 3 of the drafter's 5 tokens each step. Steady decode rose from 79.5 to 83.8 tok/s, and aggregate throughput at 8 and 16 concurrent requests rose about 13%.

Speculative decoding pays at low concurrency and costs throughput at 8 or more requests at once. Same build, cards and preset with FP8 KV (Dec 15, 2026, BetterBench 0.6.1, 32 requests a level), aggregate tok/s with drafting off against the K3 setting:

| Requests at once | Drafting off | K3 |
|---:|---:|---:|
| 1 | 59.0 | 81.3 |
| 4 | 154.5 | 151.1 |
| 8 | 199.1 | 182.0 |
| 16 | 236.4 | 197.0 |

If your server mostly runs 8 or more requests at once, set `num-speculative-tokens: 0`. Upstream's `draft-max-lanes: N` turns drafting off above N decoding requests; it has not been measured on this model yet.

See [upstream build instructions](https://codeberg.org/StillDeadcode/radiance) and the model card for the baseline and quantization details.
