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

See [upstream build instructions](https://codeberg.org/StillDeadcode/radiance) and the model card for the baseline and quantization details.
