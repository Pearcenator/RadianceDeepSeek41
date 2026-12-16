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

## Wave 5-8 settings

The [TP4 / 256](configs/ds41-tp4-256gib.yaml) preset carries the Dec 15, 2026 settings. What each one does to the output, measured with greedy log-probability probes against a run without speculative decoding (Dec 15, 2026, four R9700 cards):

- `kv-cache-dtype: fp8` is exact: identical tokens to a `bf16` KV cache at 16K, 32K, 60K and a 32K prefix-cache resume (maximum log-probability difference 0.00000).
- `RADIANCE_DS41_CED_SKIP=1` is exact (below).
- Speculative decoding is not bit-identical to plain decoding, in stock Radiance or here. The verify step computes several rows at once, so log-probabilities move by up to about 0.26 nats and a token can flip where the top two candidates are nearly tied. Stock speculative settings and the K3 setting below both fall in that range; fixed and adaptive depth also differ from each other. Set `num-speculative-tokens: 0` if you need bit-identical output.

The two settings:

- `RADIANCE_DS41_CED_SKIP=1` (environment variable) skips layer-20 context work that the prompt pass does not need. It engages only on prompt chunks that write no checkpoint, so the preset sets `checkpoint-interval: 65536`. On four R9700 cards, 64K cold prefill went from 3,233 to 5,825 tok/s. A probe at 16K, 32K, 60K and a 32K prefix-cache resume produced identical tokens with and without it (maximum log-probability difference 0.00000).
- `draft-depth: adaptive` with `draft-depth-min: 3`, `draft-depth-max: 3` and `draft-depth-stop: 0` verifies 3 of the drafter's 5 tokens each step. Steady decode rose from 79.5 to 83.8 tok/s, and aggregate throughput at 8 and 16 concurrent requests rose about 13%.

Speculative decoding pays at low concurrency and costs throughput at 8 or more requests at once. Same build, cards and preset with FP8 KV (Dec 15, 2026, BetterBench 0.6.1, 32 requests a level), aggregate tok/s with drafting off against the K3 setting:

| Requests at once | Drafting off | K3 |
|---:|---:|---:|
| 1 | 59.0 | 81.3 |
| 4 | 154.5 | 151.1 |
| 8 | 199.1 | 182.0 |
| 16 | 236.4 | 197.0 |

If your server mostly runs 8 or more requests at once, set `num-speculative-tokens: 0`. Upstream's `draft-max-lanes: N` turns drafting off above N decoding requests; it has not been measured on this model yet.

Other presets keep speculative decoding off and the default checkpoint interval; the environment variable does nothing there unless a chunk writes no checkpoint.

See [upstream build instructions](https://codeberg.org/StillDeadcode/radiance) and the model card for the baseline and quantization details.
