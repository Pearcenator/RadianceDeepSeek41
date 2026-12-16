# DeepSeek V4.1 Flash on RDNA4

The presets target 32 GiB Radeon AI PRO R9700 cards (`gfx1201`). Tensor parallelism (TP) splits the model across GPUs. This release candidate keeps the exact tensor-parallel wire format and FP8 KV cache. The published RAD artifact is about 252 GiB; its weights and n-gram table do not all fit on a single card or in 64–128 GiB of host RAM.

## Choose a starting point

| GPUs | Installed host RAM | Starting context | Preset |
|---|---:|---:|---|
| 4 | 256 GiB | 400,000 | [TP4 / 256](configs/ds41-tp4-256gib.yaml) |
| 4 | 128 GiB | 65,536 | [TP4 / 128](configs/ds41-tp4-128gib.yaml) |
| 4 | 96 GiB | 32,768 | [TP4 / 96](configs/ds41-tp4-96gib.yaml) |
| 2 | 192 GiB | 65,536 | [TP2 / 192](configs/ds41-tp2-192gib.yaml) |
| 2 | 128 GiB | 32,768 | [TP2 / 128](configs/ds41-tp2-128gib.yaml) |
| 2 | 64 GiB | 8,192 | [TP2 / 64](configs/ds41-tp2-64gib.yaml) |
| 1 | 192 GiB | 32,768 | [TP1 / 192](configs/ds41-tp1-192gib.yaml) |
| 1 | 128 GiB | 16,384 | [TP1 / 128](configs/ds41-tp1-128gib.yaml) |
| 1 | 64 GiB | 8,192 | [TP1 / 64](configs/ds41-tp1-64gib.yaml) |

All nine templates passed Radiance's config parser. The Wave 4 benchmark used a TP4 400K setup with roughly 256 GiB RAM and an expert profile. The templates are not tested memory-fit guarantees; TP1/TP2, lower-RAM TP4, and the 64 GiB profiles in particular remain experimental. Advertised context is the configured ceiling, not verified capacity. The other profiles use disk-backed routed experts and the disk n-gram table, disable speculative decoding, and set small prompt batches. NVMe can be much slower than RAM on a cold or scattered workload; with a slow drive these configurations may not be practical.

## Start and check

1. Download the [model and optional matching template/profile](https://huggingface.co/Pearcenator/DeepSeek-V4.1-Flash-1214-YOCO-RCO-IQR-V4-RAD/tree/main). Put the RAD and any sidecars on a local NVMe drive with enough free space for the model plus working files. Point the preset's `model:` at the actual file. Keep the server loopback-only unless you intend to expose it and have set up access control.
2. Run `radiance --config configs/ds41-tp2-128gib.yaml --check` (substitute the chosen file). This validates the file, not device discovery or allocation. Start with an empty GPU, no other large processes, and one short text request. Inspect the startup placement report and logs for allocation success, correct GPU count, KV capacity and file-backed expert placement. Increase context or batch only after measuring peak RAM/VRAM and request latency. If allocation fails, lower batch, sequence count and/or context and inspect pinned host/disk budgets; do not assume more swap will make GPU-pinned memory fit.
3. To compare with Wave 4, use the original benchmark config and matching expert profile, workload, flags and hardware. Do not compare a disk-backed one-card run directly with the measured four-card result.

## Speed settings

The DeepSeek-V4.1 plugin starts with the speed settings our TP4 gates measured. An unset variable takes the default below; an explicit setting still wins. The plugin declaration note records one line, `DS41 speed settings: ...`, with the state of all seven (shown in `--debug-graph` and the dashboard notes); when chaining is off it says `chain off (RADIANCE_DS41_CHAIN=1 turns it on)`. Start a preset with chaining enabled:

```sh
RADIANCE_DS41_CHAIN=1 radiance --config configs/ds41-tp4-256gib.yaml
```

`RADIANCE_DS41_CHAIN=1` stays the one setting set by hand because `libr4d`'s chain gate is process-wide and also changes launches of other plugins served in the same process. It is worth 62.4 tok/s against 58.7 on TP4, one request, no drafting; with drafting on (fixed five drafts) pass b2 with `CHAIN=1` only read 111.4 tok/s against 99.1 for the no-env start.

| Variable | Default | What it changes | Output | How to turn it off or change it |
|---|---|---|---|---|
| `RADIANCE_DS41_CHAIN` | off (opt-in; set `1`) | chained launches for DS41 decode rows (GGML linears, lm_head, embedding, routed experts up to 4 tokens, small-form moe_scatter, swiglu_clamped, elementwise, mHC, scored router, sparse attention and indexer) | documented byte-identical to plain launches; our probe checks it | set `0` or unset. It stays opt-in because the `libr4d` row list includes rows other plugins launch, and chaining those would change their launches too. |
| `RADIANCE_DS41_STEP_TRIM` | `7` | bit mask of step-op trims: `1` runs the shared expert's gate_up under the router's projection at decode, `2` has each layer's router write its own routing-table row (not with the drafter), `4` fills the shared arm's ones plane once a step | identical bytes | set `0` (or clear bits) |
| `RADIANCE_DS41_AR_PCN4` | on | at four ranks, fuses the all-reduce into `mhc_post_collapse_rmsnorm` (wire exact sums exactly) | identical bytes on `tp-wire: exact` | set `0`; has no effect at TP1, TP2 or TP3 |
| `RADIANCE_DS41_DEDUP_Q` | on | reuses a projection's quantised activation for the next projection when both have the same recipe, skipping one quantiser launch; applies to decode and prefill at every TP | identical bytes (same quantiser, same input) | set `0` |
| `RADIANCE_DS41_QKV_MULTI` | on | fuses the query and key/value projections into one `gemm_nt_q_multi` launch for batches of at most 16 tokens | same per-slice linear result; with `CHAIN` on the separate rows use a chained split-K form, so f32 rounding can differ | set `0` |
| `RADIANCE_DS41_COUPLE_QTEMP` | `0.95` | sampling temperature of the coupled DSpark draft walk (`q_temp`, top 8 of 32 candidates); only with `draft-coupling: on` and a DSpark drafter | draft proposals can change, so drafted sampling can differ; target verification is unchanged; no effect without drafting | set `0.6` (the old stock value) or another positive value |
| `RADIANCE_DS41_DSPARK_CAND` | `32` | number of head top candidates the DSpark Markov walk scores when proposing drafts (1..32) | draft proposals can change, so drafted sampling can differ; no effect without drafting | set `16` (the old metadata value) or another value 1..32 |

Invalid numeric values for `COUPLE_QTEMP` or `DSPARK_CAND` keep the default. The presets under `configs/` and the compose files need no environment variables for the other six settings; the compose files pass `RADIANCE_DS41_CHAIN=1` by default (set `RADIANCE_DS41_CHAIN=0` in `.env` to turn chaining off), while a direct start command should keep `RADIANCE_DS41_CHAIN=1` as shown above. `RADIANCE_DS41_CED_SKIP` is separate and covered below.

## Wave 5-8 settings

The [TP4 / 256](configs/ds41-tp4-256gib.yaml) preset carries the Dec 15, 2026 settings. What each one does to the output, measured with greedy log-probability probes against a run without speculative decoding (Dec 15, 2026, four R9700 cards):

- `kv-cache-dtype: fp8` is exact: identical tokens to a `bf16` KV cache at 16K, 32K, 60K and a 32K prefix-cache resume (maximum log-probability difference 0.00000).
- The layer-20 CED prefill skip, on by default, is exact (below).
- Speculative decoding is not bit-identical to plain decoding, in stock Radiance or here. The verify step computes several rows at once, so log-probabilities move by up to about 0.26 nats and a token can flip where the top two candidates are nearly tied. Stock speculative settings and the K3 setting below both fall in that range; fixed and adaptive depth also differ from each other. Set `num-speculative-tokens: 0` if you need bit-identical output.

What changed in the last two waves:

- The CED prefill skip is on: a prompt chunk stops after layer 20 instead of running all 40 layers. Nothing sets it up beyond the preset, and `RADIANCE_DS41_CED_SKIP=0` in the server's environment turns it off. It engages only on a prompt chunk that writes no checkpoint, that has 2,560 prompt tokens after it, and that is not within 2,560 tokens below a position where this conversation may write a checkpoint, so `max-num-batched-tokens` must be 1,280 or more and the checkpoint interval must be a multiple of the chunk and wider than it. The presets set the interval four chunks apart, so two or three prompt chunks in four skip. A chunk closer than that margin would leave a snapshot's top-layer windows one skipped chunk stale, and chunk edges move off the interval grid whenever another request shortens a chunk or a turn resumes at an arbitrary position, so the server measures the distance to the next checkpoint rather than trusting the chunk length. The log says which way it is: look for `the CED prefill skip is on` (or `cannot engage at --max-num-batched-tokens`, which names the fix), and `the CED skip engaged` on the first chunk that skips. On four R9700 cards, 64K cold prefill went from 3,233 to 5,752 tok/s (measured with 8,192-token chunks over `checkpoint-interval: 65536`). A probe at 16K, 32K, 60K and a 32K prefix-cache resume produced identical tokens with and without it (maximum log-probability difference 0.00000).
- A follow-up turn resumes from the nearest checkpoint, so the interval is a trade: each interval costs one fully computed chunk (a quarter of the prompt at 4,096 over 16,384) and saves the re-read on a follow-up. `checkpoint-interval: 65536` makes every follow-up under 64K re-read the whole conversation; a 32K follow-up measured 5.5 s there against 0.47 s at `checkpoint-interval: 8192`.
- `draft-depth: adaptive` with `draft-depth-min: 3`, `draft-depth-max: 3` and `draft-depth-stop: 0` verifies 3 of the drafter's 5 tokens each step. Steady decode rose from 79.5 to 83.8 tok/s, and aggregate throughput at 8 and 16 concurrent requests rose about 13%.

Speculative decoding pays at low concurrency and costs throughput at 8 or more requests at once. Same build, cards and preset with FP8 KV (Dec 15, 2026, BetterBench 0.6.1, 32 requests a level), aggregate tok/s with drafting off against the K3 setting:

| Requests at once | Drafting off | K3 |
|---:|---:|---:|
| 1 | 59.0 | 81.3 |
| 4 | 154.5 | 151.1 |
| 8 | 199.1 | 182.0 |
| 16 | 236.4 | 197.0 |

If your server mostly runs 8 or more requests at once, set `num-speculative-tokens: 0`. Upstream's `draft-max-lanes: N` turns drafting off above N decoding requests; it has not been measured on this model yet.

Every preset sets the chunk and the interval for this: the 2,048-token chunk presets (TP4 / 128 GiB and below, and TP2 / 192 GiB) take `checkpoint-interval: 8192`, the two smallest (64 GiB host) take 4,096, and the TP4 / 256 GiB preset takes 4,096 over 16,384. The presets below TP4 / 256 GiB carry a 2,048-token chunk because the skip needs at least 1,280: three of the nine presets shipped 512-token chunks before Dec 16, 2026 and four shipped 1,024, on which the skip could never engage. Those seven presets are templates and their fit on a 32 GiB card was measured for TP4 only; a 2,048-token chunk grows the activation arena by roughly 0.6 GiB against a 512-token one.

See [upstream build instructions](https://codeberg.org/StillDeadcode/radiance) and the model card for the baseline and quantization details.
