# Radiance DeepSeek V4.1 Flash

This branch packages the DeepSeek-V4.1-Flash-1214 RDNA4 engine patch with example configs. The `upstream-pr/ds41-tp4-superopt` branch is engine-only for a single contribution to [StillDeadcode/radiance](https://codeberg.org/StillDeadcode/radiance). Packaging and GitHub CI stay here.

| Radeon AI PRO R9700 cards | Installed RAM presets |
|---|---|
| 1 (TP1) | [64 GiB](configs/ds41-tp1-64gib.yaml) · [128 GiB](configs/ds41-tp1-128gib.yaml) · [192 GiB](configs/ds41-tp1-192gib.yaml) |
| 2 (TP2) | [64 GiB](configs/ds41-tp2-64gib.yaml) · [128 GiB](configs/ds41-tp2-128gib.yaml) · [192 GiB](configs/ds41-tp2-192gib.yaml) |
| 4 (TP4) | [96 GiB](configs/ds41-tp4-96gib.yaml) · [128 GiB](configs/ds41-tp4-128gib.yaml) · [256 GiB](configs/ds41-tp4-256gib.yaml) |

Use the [RDNA4 setup guide](DEEPSEEK41_RDNA4.md) and [model download](https://huggingface.co/Pearcenator/DeepSeek-V4.1-Flash-1214-YOCO-RCO-IQR-V4-RAD). The low-RAM configs are parser-checked starting points, not benchmarked fit claims.

Each preset sets two paths you must edit before the server will start: `model:`, the `.rad` container, and `override-chat-template:`, the `deepseek41-1214-minja.jinja` file that sits beside the container in the [Hugging Face repo](https://huggingface.co/Pearcenator/DeepSeek-V4.1-Flash-1214-YOCO-RCO-IQR-V4-RAD/tree/main). The container carries no chat template of its own, so without that file `/v1/chat/completions` answers 501 with `no chat template in this container`. A path that does not exist is refused at boot instead, with `--override-chat-template <path>: cannot read the file`, and an empty file is refused the same way.

### Upgrading from the Dec 15 build

The plugin ABI is now **51** (`RAD_ABI_VERSION`, because a batch carries the checkpoint distance the prefill skip reads). Kernel and architecture plugins must be rebuilt with the engine from the same tree: a tree that mixes a new engine with libraries built against ABI 50 is refused at load, with `plugin ... was built against ABI version 50; this engine is version 51`. Environment variables you already set keep working, and the six DeepSeek-V4.1 speed settings plus the prefill skip are defaults in this build, so the only DeepSeek variable left to set by hand is `RADIANCE_DS41_CHAIN=1`, a speed setting rather than a requirement: the server starts without it. A build started with no variables before this update produced different output, because `QKV_MULTI` is now on and the two drafting settings (`COUPLE_QTEMP`, `DSPARK_CAND`) have new default values (see the speed settings below).

### Presets in this release

The nine presets fall into three groups, and the chunk size decides whether the skip can engage at all:

- [TP4 / 256 GiB](configs/ds41-tp4-256gib.yaml): a 4,096-token prompt chunk over `checkpoint-interval: 8192`, with `prefix-resume: nearest`. One chunk in two skips, and a follow-up turn resumes from the last 8,192-token boundary or from the prompt's own tail snapshot.
- [TP2 / 192 GiB](configs/ds41-tp2-192gib.yaml) and [TP4 / 128 GiB](configs/ds41-tp4-128gib.yaml): a 2,048-token chunk that leaves `checkpoint-interval` at the engine default of 2,048, so every chunk ends on a checkpoint boundary and the skip never engages. A follow-up resumes at the start of the conversation's last 2,048-token chunk (measured on both presets: 6,078- and 12,078-token follow-ups resumed at 4,096 and 10,240 on each). Both boot and pass the functional gates on the release build; neither is benchmarked for speed.
- The other six: a 512- or 1,024-token chunk, below the 1,280 the skip needs, so it never engages there.

A chunk skips only when at least 2,560 prompt tokens follow it and no checkpoint position sits within 2,560 tokens past its end, so `max-num-batched-tokens` decides whether a preset can skip at all, and `checkpoint-interval` decides how many chunks do and what a follow-up turn costs:

| Prompt chunk | `checkpoint-interval` | Chunks that skip |
|---:|---:|---|
| 2,048 | 4,096 | none (the chunk before every checkpoint is inside the margin) |
| 2,048 | 8,192 | 2 of 4 |
| 4,096 | 8,192 | 1 of 2 |
| 4,096 | 16,384 | 3 of 4 |
| 8,192 | 32,768 | 3 of 4 |
| 8,192 | 65,536 | 7 of 8, at the cost of a 32K follow-up re-reading the whole conversation (5.5 s measured against 0.47 s at 8,192) |

An unset `checkpoint-interval` means 2,048, not "no checkpoints". The release gate compared the skip on and off at 2,048 / 8,192, 4,096 / 8,192, 4,096 / 10,000 and 4,096 / 16,384 — 44 cases, 6,852 generated tokens, all identical — all with `prefix-resume: nearest`; the other rows follow from the same distance rule and were not run.

#### What a follow-up turn costs

A prompt gets a resume point only once it is longer than one checkpoint interval, and then only at the last interval boundary or at a tail snapshot that sits at least a quarter interval past it (`Scheduler::tail_checkpoint` in `core/sched/scheduler.cpp`). A conversation shorter than the interval therefore has no resume point and every turn re-reads it from the start: at the shipped 8,192 that is anything under 8,192 tokens, and the gate measured a 12,078-token follow-up resuming at 11,984 (its tail snapshot) while a 26,078-token one resumed at 24,576 (the interval boundary; its remainder was under a quarter interval). At `checkpoint-interval: 16384` a 12,078-token follow-up re-read all of it with no cached tokens, and a 26,078-token one resumed at 25,984.

#### Turning the skip on in a preset that cannot engage it

Three lines, in this order, in the model's block:

```yaml
    max-num-batched-tokens: 2048      # or more, memory permitting; not measured on the small presets
    checkpoint-interval: 8192         # or four times the chunk
    prefix-resume: nearest
```

The third line is not optional. `prefix-resume` defaults to `exact` when a prefix cache is on, and in exact mode every position where a cold run starts a chunk is also a possible snapshot, so a chunk below 2,560 tokens can never skip whatever the interval says. `nearest` resumes at the closest checkpoint instead.

Keep an interval four chunks wide with the largest chunk the preset's memory allows.

#### A measured alternative for the TP4 / 256 GiB preset

The table below comes from a different method than the BetterBench figures above it and is not comparable with them number for number: one request each, novel text, the page cache warmed by a discarded pass, same build and same four cards, Dec 16, 2026. Only the `checkpoint-interval` line changes between rows; the chunk stays 4,096.

| `checkpoint-interval` | 15,698-token prompt | 31,378-token prompt | 62,738-token prompt |
|---|---:|---:|---:|
| skip off (`RADIANCE_DS41_CED_SKIP=0`) | 3,074 tok/s | 3,494 tok/s | 3,169 tok/s |
| 8,192 (shipped) | 3,999 tok/s | 4,199 tok/s | 3,528 tok/s |
| 16,384 | 5,024 tok/s | 5,785 tok/s | 4,524 tok/s |

Changing that one line to `checkpoint-interval: 16384` buys about 25 to 38% more cold prefill, and the price is that a follow-up turn re-reads up to 16,384 tokens instead of up to 8,192. On text the server has not read before, the first pass is slower again, because the 103 GiB n-gram table is read from NVMe until the page cache holds the rows it needs: 2,741 / 2,897 / 2,662 tok/s on the very first pass at those three depths with the skip off.

Measured speed (TP4, four R9700 cards at 210 W, 256 GiB host RAM, BetterBench 0.6.1, one pass, seed 42, temperature 1.0, Dec 16, 2026; release gate of Dec 16, 2026, whose exactness cases are identical with the skip on and off): **115.7 tok/s** single-request decode (weighted task mix), **122 ms** time to first token (p50), and **3,558 / 4,151 / 3,894 tok/s** cold prefill at 16K, 32K and 64K (prompts of 11,834 / 23,613 / 47,056 tokens). The gate starts the [TP4 / 256 GiB preset](configs/ds41-tp4-256gib.yaml) with `RADIANCE_DS41_CHAIN=1` and no other variable, at the preset's 4,096-token chunk over `checkpoint-interval: 8192`, on a config that is the preset plus the `expert-profile` line enabled (the `ds41-1214-live-expert-profile-43l.json` file from the [Hugging Face repo](https://huggingface.co/Pearcenator/DeepSeek-V4.1-Flash-1214-YOCO-RCO-IQR-V4-RAD)), `vision-tower-placement: ram`, the chat template override and sampling defaults (`temperature: 1.0`, `top_p: 0.95`, `top_k: 20`). Enable the `expert-profile` line in your copy to reproduce these figures.

These prefill figures are lower than the 5,752 tok/s quoted before this release, and the shape is why. That figure needed `RADIANCE_DS41_CED_SKIP=1` set by hand and a 65,536-token checkpoint interval, where seven prompt chunks in eight skip but a follow-up turn often re-reads the whole conversation. The shipped preset lets one chunk in two skip and, once a conversation is longer than one interval, resumes a follow-up from the last 8,192-token boundary or from the prompt's own tail snapshot — the gate's follow-up turns re-read 94 and 1,502 tokens. A build started with no settings read at about 3,300 tok/s cold before (what public users reported, and `RADIANCE_DS41_CED_SKIP=0` measured 3,144 to 3,449 tok/s on Dec 16 on other text), so the default path is faster than an unconfigured build, and the hand-tuned cold-read path is still there for anyone whose workload is long cold reads: set `checkpoint-interval: 65536`, and expect follow-ups under 64K to be slow: a 32K follow-up there re-read the whole conversation, 5.5 s against 0.47 s at 8,192.

Decode is one run: measured 115.7 tok/s, against 105.3 tok/s for the December 15 build on its previous shape. On a fixed five-draft config the speed-defaults build measured 111.4 tok/s with `RADIANCE_DS41_CHAIN=1` and 99.1 without it (BetterBench, one pass each), so the start flag matters. The [setup guide](DEEPSEEK41_RDNA4.md#wave-5-8-settings) has the interval's effect on follow-up turns.

### Gate status

- The strict RDNA4 ISA audit (`radisa`, zero-spill policy) passes with 0 spills and 0 findings across 948 kernels at the first release, `chain_scalar_audit --check` passes, and the CPU `radmath` tests pass (`scripts/ci/run_radmath_ci.sh`).
- Wave 5-8 update (2026-12-15): the four kernel units changed since the first release (`libgeneric/gen_glm.hip`, `libr4d/r4d_ar_mhc_pcn.hip`, `libr4d/r4d_ds41_elem.hip`, `libr4d/r4d_ds41_sparse.hip`) pass strict `radisa` with 0 spills across 524 kernels, and `chain_scalar_audit --check` passes (241 chained kernels).
- Dec 16 update: no kernel source (`.hip`) changed since the Wave 5-8 update, so the `radisa` result above stands. `chain_scalar_audit --check` was re-run on the rebuilt tree and passes (3,741 chained kernels, 0 findings). The unit suites pass, and 44 exactness cases at four shapes (2,048 / 8,192, 4,096 / 8,192, 4,096 / 10,000 and 4,096 / 16,384) — cold prompts from 1,000 to 64,000 tokens, 13 lengths around the skip margin, follow-up turns, a second request arriving mid-read; 200 generated tokens each, 6,852 in total — give identical text, tokens and logprobs with the prefill skip on and off. The fork's CPU test list passed in the release tree, 14 of 14.

### DeepSeek-V4.1 speed defaults

The DeepSeek-V4.1 plugin now defaults to the speed settings our TP4 gates measured. The plugin declaration note (`DS41 speed settings:`) records all seven states in the declared graph and dashboard notes. Each explicit variable still wins. Start a preset with chaining enabled:

```sh
RADIANCE_DS41_CHAIN=1 radiance --config configs/ds41-tp4-256gib.yaml
```

The six settings below need no environment variables:

- `RADIANCE_DS41_CHAIN=1` (off: `0` or unset) enables chained DS41 decode rows. It stays opt-in because the shared `libr4d` row gate would also change other plugins' launches, and it is worth 62.4 tok/s against 58.7 on TP4, one request, no drafting; with drafting on (fixed five drafts) it reads 111.4 tok/s against 99.1 without it.
- `RADIANCE_DS41_STEP_TRIM=7` (off: `0`) trims step operations; measured identical (all three switched off together, drafting off, 5 cases).
- `RADIANCE_DS41_AR_PCN4=1` (off: `0`) fuses the four-rank all-reduce into post-collapse norm; TP4 only, measured identical (all three switched off together, drafting off, 5 cases).
- `RADIANCE_DS41_DEDUP_Q=1` (off: `0`) reuses a projection's quantised activation for the next when recipes match; measured identical (all three switched off together, drafting off, 5 cases).
- `RADIANCE_DS41_QKV_MULTI=1` (off: `0`) fuses query and key/value projections for batches of at most 16 tokens. **It changes output:** greedy runs diverged after 29 to 42 tokens in all 5 cases against the switch off, and the chosen-token logprob differed by up to 0.40 (mean 0.006 to 0.037) before the first differing token, because float accumulation order differs between the fused launch and the separate chained rows and the int8 activation quantisers amplify it. Every figure published for this container was measured with it on; a build started with no variables before this update ran the other path, so its output changes with this update, and we have no measurement that either path is closer to the original model.
- `RADIANCE_DS41_COUPLE_QTEMP=0.95` (old value: `0.6`) sets the coupled DSpark draft sampling temperature; with drafting on, output can differ from the old default.
- `RADIANCE_DS41_DSPARK_CAND=32` (old value: `16`) sets the DSpark Markov walk's candidate count; with drafting on, output can differ from the old default.

Those two differences sit inside the drafter's proposal step. Every drafted token is still verified by the model, so the effect is a different distribution of accepted drafts, not an unchecked token: a run at a different temperature or candidate count can accept a different token where the top two candidates are nearly tied, in the same way speculative decoding differs from plain decoding at all.

See the [setup guide](DEEPSEEK41_RDNA4.md#speed-settings) for details.

### Known issues

- **A follow-up turn re-reads from the last checkpoint.** `checkpoint-interval` bounds how far back a resumed turn has to recompute: the whole prompt above the last crossed checkpoint is re-read through every layer. With the shipped 4,096 over 8,192 that is at most two chunks; a 65,536 interval makes a 32K follow-up re-read the conversation (5.5 s there against 0.47 s at 8,192, measured on four R9700 cards).
- **A conversation shorter than `checkpoint-interval` is re-read whole on every turn.** No resume point exists below one interval, so a chat under 8,192 tokens on the shipped TP4 / 256 preset re-reads from the start each turn, about 2 to 3 s at 8,000 tokens on this box. A snapshot at the end of the chat history, which removes the restriction, is in test.
- **Builds before this update shipped presets without a chat template.** Those presets set no `override-chat-template`, and the container carries none, so `/v1/chat/completions` answered 501 with `no chat template in this container`. Add `override-chat-template: /models/deepseek41-1214-minja.jinja` under `model:` and put that file there, or set `--override-chat-template` on the command line.
- **Only the TP4 / 256 GiB preset is measured in this release.** The other eight are the December 15 files, unchanged; all nine templates pass Radiance's config parser, but none of the eight was benchmarked on cards, and their memory fit is not guaranteed. All eight other presets ship with `num-speculative-tokens: 0` and no `expert-profile` line, which is a large part of why two-card users report 30-40 tok/s. A hand fix you can try today — **not yet measured by us** — keeps the preset's other settings and adds drafting and the profile: `num-speculative-tokens: 5`, `draft-coupling: on`, `draft-verify: traversal`, and `expert-profile: /models/ds41-1214-live-expert-profile-43l.json` (that file is in the [Hugging Face repo](https://huggingface.co/Pearcenator/DeepSeek-V4.1-Flash-1214-YOCO-RCO-IQR-V4-RAD/tree/main)). Measured presets for 1 to 4 cards follow.
- **Prompts shorter than 6,656 tokens see no prefill gain at all.** The first chunk skips only when at least 2,560 tokens follow its end, so the floor is chunk + 2,560 — 6,656 tokens at the shipped 4,096 over 8,192. The general rule holds for any setting: a prompt must exceed its chunk size by 2,560 tokens before its first chunk can skip.
- Speculative decoding is not bit-identical to plain decoding (below); set `num-speculative-tokens: 0` if you need bit-identical output.

## Upstream Radiance overview

An inference server for AMD GPUs written in C++20 and HIP. It serves language and vision-language models, embeddings, rerankers, speech recognition, text-to-speech, music, image, video and 3D generation behind one process and one port.

Its HTTP and WebSocket API speaks OpenAI (`/v1/chat/completions`, `/v1/completions`, `/v1/responses`, `/v1/embeddings`, `/v1/images/*`, `/v1/audio/*`, `/v1/videos`, `/v1/realtime`), Anthropic (`/v1/messages`), vLLM (`/v1/rerank`, `/v1/classify`, `/metrics`, `/tokenize`) and llama-server (`/completion`, `/infill`, `/props`). Architectures, kernel libraries and quantisers are `.so` plugins using a stable C ABI ([`docs/PLUGIN.md`](docs/PLUGIN.md)).

**Hardware support:**
- **AMD RDNA4** (`gfx1200`, `gfx1201`, `gfx12-generic`): `libr4d` and `plugin/glm` (EXL3-V3 plugins are maintained out of tree).
- **AMD RDNA3** (`gfx110x`, `gfx11-generic`): `libr3d`.
- **AMD RDNA2** (`gfx1030`..`gfx1036`, `gfx10-3-generic`): `libr2d` (wave32 VALU; the family has no matrix cores).
- **AMD RDNA3.5** (Strix Halo `gfx1151`, `gfx1152`): `libhalo` (WMMA), with `libr3d` behind it.
- **AMD Vega 20** (`gfx906`, Instinct MI50/MI60, Radeon VII): `libv20`, built with `-DRAD_GPU_TARGETS=gfx906`.
- **AMD CDNA1** (`gfx908`, Instinct MI100): `libcdna`, built with `-DRAD_GPU_TARGETS=gfx908`.
- **Shared GPU fallback**: `libgeneric` supplies hardware-neutral HIP kernels behind every GPU kernel library.
- **CPU (x86-64)**: `libavx` (AVX-512 / AVX2+FMA / AVX / scalar) serves every model without a GPU.

Support development on [Patreon](https://patreon.com/StillDeadCode).

---

## Quick Start (Docker)

The host needs Docker and an `amdgpu` kernel driver supporting ROCm 10.1 (no host ROCm install required). Enable **Above 4G Decoding** and **Resizable BAR** in firmware for full performance.

The [`stilldeadcode/radiance`](https://hub.docker.com/r/stilldeadcode/radiance) image bundles kernels for `gfx1201`, `gfx12-generic`, `gfx11-generic` and `gfx1151`:

```sh
docker pull stilldeadcode/radiance
git clone https://codeberg.org/StillDeadcode/radiance.git
cp -r radiance/deploy/compose ~/radiance-compose && cd ~/radiance-compose
cp .env.example .env                 # set RADIANCE_MODELS, RADIANCE_API_KEY, device GIDs
docker compose -f tp2.yaml up -d     # tp1.yaml for 1 card, tp2.yaml for 2, tp4.yaml for 4
```

Each compose file serves multiple models behind one port, loading and swapping them on demand ([`docs/MULTIMODEL.md`](docs/MULTIMODEL.md)). Edit the matching `tp*.radiance.yaml` to keep only the models you have. See [`docs/DOCKER.md`](docs/DOCKER.md) for standalone `docker run` and custom `docker/build.sh` targets.

Send a request or open the web dashboard at `http://localhost:8000/`:

```sh
curl -s localhost:8000/v1/chat/completions -H 'Content-Type: application/json' \
  -d '{"model":"minicpm5-2b-iq8r","messages":[{"role":"user","content":"hi"}],"max_tokens":50}'
```

---

## Build from Source

Requires Linux, git, CMake 3.21+, Ninja, and C++20 (tested with the `clang` shipped in ROCm 10.1; ROCm 7.2 is also supported; set `ROCM_PATH` if not `/opt/rocm`).

```sh
git clone https://codeberg.org/StillDeadcode/radiance.git && cd radiance
./build.sh                                                 # build for attached GPUs + fast tests
./build.sh --no-hip                                        # host CPU backend only
cmake -S . -B build -G Ninja -DRAD_GPU_TARGETS='gfx1201'   # cross-compile for specific targets
```

To install, set `-DCMAKE_INSTALL_PREFIX=/opt/radiance` at initial configure time and run `cmake --install build`. (The compiled-in plugin search path comes from that prefix; from a build tree, set `RADIANCE_HOME=$PWD/build/radiance_home`.)

Create a `radiance.yaml` (see [`docs/GUIDE.md`](docs/GUIDE.md) and [`docs/MULTIMODEL.md`](docs/MULTIMODEL.md) for all keys):

```yaml
server:
  port: 8000
models:
  minicpm5-2b-iq8r:
    model: StillDeadcode/minicpm5-2b-iq8r   # local .rad, HF checkpoint dir, or HF repo id
```

```sh
export RADIANCE_HOME=$PWD/build/radiance_home
build/bin/radiance --config radiance.yaml --check
build/bin/radiance --config radiance.yaml
```

> Migrating from pre-2.0 CLI flags? Run `rad-yaml --model x.rad --tp 2 > radiance.yaml` to convert them.

---

## Supported Models

Radiance serves self-contained `.rad` containers (weights, tokenizer, chat template, and optional drafter/vision tower) as well as unquantised Hugging Face checkpoints directly. Ready-to-run containers and recipes are listed below; full architecture details live in [`docs/ARCHITECTURES.md`](docs/ARCHITECTURES.md).

### Text & Multimodal LLMs

| Family | Notable Models & Modalities | Pre-built Containers / Conversion |
|---|---|---|
| **Qwen3.5 / 3.6 / 3.8 / 4** | Qwen4-35B-A3B MoE (vision, DFlash2/MTP), Qwen3.8-27B (vision, DFlash2), Qwen3.6-35B-A3B MoE (MTP), Qwen3.8-Flash-Next MoE (vision, MTP), Qwen3-VL 32B | [Qwen4-35B-A3B IQ8R-RTN](https://huggingface.co/StillDeadcode/qwen4-35b-a3b-iq8r-rtn) · [Qwen4-35B-A3B IQ6R + DFlash2](https://huggingface.co/gostar77/qwen4-35b-a3b-iq6r-df2) · [Qwen4-35B-A3B IQ5R + DFlash2](https://huggingface.co/gostar77/qwen4-35b-a3b-iq5r-df2) · [Flash-Next IQR-V4](https://huggingface.co/StillDeadcode/qwen3.8-next-flash-iqr-v4) · [Flash-Next IQ5R BF16-PLE](https://huggingface.co/gostar77/qwen3.8-flash-next-iq5r-v4-u5-w5-bf16ple) · [Flash-Next U4/W6NL BF16-PLE](https://huggingface.co/gostar77/qwen3.8-flash-next-u4-w6-bf16ple) · [Flash-Next Q5 W5DN64 BF16-PLE](https://huggingface.co/gostar77/qwen3.8-flash-next-radiance-q5-w5dn64-bf16ple) · [27B IQ8R](https://huggingface.co/StillDeadcode/qwen3.8-27b-iq8r-dflash) · [27B IQR-V4](https://huggingface.co/StillDeadcode/qwen3.8-27b-iqr-v4) · [Hemmingway-1.5 (27B fine-tune) IQ4R-S + MTP](https://huggingface.co/gostar77/hemmingway-1.5-iq4r-s-tool-tail-mtp-gptq) · [35B-A3B IQ8R](https://huggingface.co/StillDeadcode/qwen3.6-35b-a3b-iq8r) |
| **Gemma 3 & 4** | Gemma 4 12B / 26B-A4B MoE / 31B (vision, audio on E2B/E4B, DFlash2/MTP), TranslateGemma 27B | [31B EXL3-V3](https://huggingface.co/keptn/gemma4-31b-exl3) · [12B EXL3-V3](https://huggingface.co/keptn/gemma4-12b-exl3) · [TranslateGemma 27B](https://huggingface.co/StillDeadcode/translategemma-27b-i8) · [MedGemma 2 26B-A4B i8 TP2](https://huggingface.co/FrancyPantz/medgemma-2-26b-a4b-it-radiance-i8) |
| **GLM-5.3 / DeepSeek-V4.1 / ERNIE-5.5** | GLM-5.3-Flash (vision, MTP), DeepSeek-V4.1-Flash (vision, DSpark), ERNIE-5.5-Flash-Preview (DSpark) | [GLM-5.3 IQR-V4](https://huggingface.co/animusnull/glm-5.3-flash-iqr-v4) · [GLM-5.3 IQR-V4 + MTP](https://huggingface.co/AustinM731/glm-5.3-flash-iqr-v4-mtp) · [DeepSeek-V4.1](https://huggingface.co/bakon3/DeepSeek-V4.1-Flash-1017-uncensored-rad) · [ERNIE-5.5 native + DSpark](https://huggingface.co/gostar77/ERNIE-5.5-Flash-Preview-radiance) · [ERNIE-5.5 IQ8R + DSpark](https://huggingface.co/gostar77/ernie-5.5-flash-iq8r-dspark-radiance) · `rad-convert` |
| **OpenAI GPT-OSS** | GPT-OSS 120B MoE (128E top-4), GPT-OSS 20B MoE (32E top-4), Harmony reasoning & tool calls | [120B IQ4R-V4](https://huggingface.co/AustinM731/gpt-oss-120b-iq4r-v4) · [20B IQ4R-V4](https://huggingface.co/AustinM731/gpt-oss-20b-iq4r-v4) · `tools/gptoss_prep.py` + `rad-convert` |
| **Nemotron / Ling / Inkling / Flint** | Nemotron-3.5-Bolt 74B-A9B & E4B, Ling-3.0-tiny, Inkling 2 Mini (vision, DFlash2), Recursive Flint | [Inkling 2 Mini IQR-V4](https://huggingface.co/StillDeadcode/inkling-2-mini-iq4r-v4) · [Bolt-E4B EXL3](https://huggingface.co/keptn/nemotron-3.5-bolt-e4b-exl3) · [Flint IQ8R](https://huggingface.co/StillDeadcode/flint-iq8r) · [Ling-3.0-tiny](https://huggingface.co/StillDeadcode/ling-3.0-tiny-iq8r) |
| **MiniCPM / Spark / Muse / LFM / Hy / Raon** | MiniCPM5-2B (DSpark), Spark X2.6 4B (DSpark), Meta Muse Glimmer 30B (vision/video, DFlash2), LFM2/LFM3, Hy-Memory-30B-A3B, Hy4-Flash (vision, DFlash2/MTP), KRAFTON Raon-1 mini 30B-A4B (DFlash2) | [MiniCPM5-2B IQ8R](https://huggingface.co/StillDeadcode/minicpm5-2b-iq8r) · [Muse Glimmer IQ8R](https://huggingface.co/StillDeadcode/muse-glimmer-30b-iq8r-dflash) · [Muse Glimmer IQ4R-V4](https://huggingface.co/gostar77/muse-glimmer-30b-iq4r-v4-radiance) · [Muse Glimmer IQ4R-S-V4](https://huggingface.co/gostar77/muse-glimmer-30b-iq4r-s-v4-radiance) · [Spark X2.6](https://huggingface.co/gostar77/spark-x2.6-4b-radiance) · [Hy-Memory](https://huggingface.co/gostar77/hy-memory-30b-a3b-radiance) · `rad-convert` |
| **OCR & Decision** | Unlimited-OCR, Cloudflare Clef (27B / Flash), Convai Laya, akivet Mica, Liquid AI D1, Qwen3.5 readout models (GLiDE, Meteor, Adjudex, pplx-decider), hindsight-ai hs-decide-1-flash | [Unlimited-OCR](https://huggingface.co/Aijuus/unlimited-ocr-bf16) · Clef (w8a8) · Laya (bf16) · Mica (w8a8) · D1 (w8a8) · hs-decide-1-flash (bf16, `--set decision.type=hsdecide`) · `rad-convert` |

### Image, Video, Audio & 3D Generation

| Modality | Models | Pre-built Containers / Conversion |
|---|---|---|
| **Image** (`/v1/images/*`) | Qwen-Image 2.1 / Turbo, Qwen-Image-Edit-2511, MOSS-Image, Krea 2 Raw / Turbo, FLUX.3 [klein], SDXL & finetunes, Anima | [Qwen-Image 2.1](https://huggingface.co/StillDeadcode/radiance-qwen-image-2.1-iq8r) · [Turbo](https://huggingface.co/StillDeadcode/radiance-qwen-image-2.1-turbo-iq8r) · [Krea 2 Turbo](https://huggingface.co/StillDeadcode/krea-2-turbo-radiance-iq8r) · [FLUX.3](https://huggingface.co/StillDeadcode/radiance-flux-3-klein-iq8r) |
| **Image Upscalers** (`/v1/images/edits`) | ESRGAN, RealPLKSR, DAT, Kandinsky ImageSR 2.0 | `rad-convert` (`data/recipes/*{esrgan,realplksr,dat,kandinsky-imagesr}*.recipe`) |
| **Video** (`/v1/videos`) | MiniMax-H3 / FastH3 (stereo audio), LTX-2.5 (stereo audio), Wan 2.2 TI2V-5B | [MiniMax-H3](https://huggingface.co/StillDeadcode/minimax-h3-i8) · [FastH3](https://huggingface.co/StillDeadcode/fasth3-8-step-v2-i8) · [LTX-2.5 Distilled](https://huggingface.co/StillDeadcode/radiance-ltx-2.5-distilled-iq8r) |
| **Speech & Music** (`/v1/audio/speech`) | Breeze-TTS-2 (streaming + WS), Fish Audio drama-3, Ming-3.0-TTS 0.5B (streaming, voice design, zero-shot cloning), MiniMax-Music3 (44.1 kHz stereo) | [Breeze-TTS-2](https://huggingface.co/StillDeadcode/radiance-breeze-tts2-bf16) · [Music3](https://huggingface.co/StillDeadcode/minimax-music3-bf16) · [Ming-3.0-TTS 0.5B](https://huggingface.co/gostar77/ming-3.0-tts-0.5b-bf16-radiance) · `data/recipes/drama3-i8.recipe` · `data/recipes/ming3-tts-bf16.recipe` |
| **3D Shape** (`/generate`) | Hunyuan3D-2 | `rad-convert` |

### Embeddings, Rerankers & Speech Recognition

| Task | Models | Source |
|---|---|---|
| **Embeddings** (`/v1/embeddings`) | EmbeddingGemma 2 (text/image/video/audio), Qwen3-Embedding (0.6B/4B/8B), Nemotron-3.5-Embed (1B/8B), nomic-embed-text-v2-moe, ModernBERT | Serve HF checkpoints directly or `rad-convert` |
| **Rerankers** (`/v1/rerank`) | Qwen3-Reranker (0.6B/4B/8B), Nemotron-3.5-Rerank 8B, ModernBERT cross-encoders | Serve HF checkpoints directly; a ModernBERT classifier is declared one with `rad-convert --set retrieval.type=rerank` |
| **ASR** (`/v1/audio/transcriptions`, `/v1/realtime`) | Qwen3-ASR 1.7B (30 languages, live WebSocket) | [Qwen/Qwen3-ASR-1.7B-hf](https://huggingface.co/Qwen/Qwen3-ASR-1.7B-hf) |

> **Format note:** Legacy block-FP8, MXFP4 trunk, M2XFP4 and ParoQuant containers from 1.x are refused at startup; use BF16, IQ8R, IQR-V4, EXL3-V3 or GGUF containers instead.

---

## Convert a Checkpoint

`rad-convert` packs a Hugging Face or GGUF checkpoint into a `.rad` container using recipes from `data/recipes/` (use `scripts/hfget.sh <org/repo> <dir>` to download):

```sh
# Pack as-is (BF16)
build/bin/rad-convert /srv/models/hf/XHToken-Spark-X2.6-4B -o spark-x2.6-4b-bf16.rad --max-ctx 4096

# Quantise with a recipe and bundle a drafter
build/bin/rad-convert /srv/models/hf/google/gemma-4-31B-it -o gemma4-31b-q8-df.rad \
  --recipe data/recipes/gemma4-31b-dense-bf16-q8-df.recipe \
  --set quantization_config.quant_method=compressed-tensors \
  --draft-model /srv/models/hf/z-lab/gemma-4-31B-it-DFlash

# Inside Docker (recipes live in /opt/radiance/share/radiance/recipes/)
docker run --rm -v /srv/models:/models --entrypoint rad-convert stilldeadcode/radiance ...
```

See [`docs/TOOLS.md`](docs/TOOLS.md) for all `rad-convert`, `rad-sidecar`, `rad-info`, `rad-kbench` and `rad-tune` options.

---

## Test

```sh
ctest --preset fast   # inner loop (<15 s); build.sh runs this
ctest --preset host   # all CPU/host tests (~5 min)
ctest --preset gpu    # GPU tests (require exclusive access to cards)
ctest --preset full   # host + gpu + out-of-tree plugin rebuild (oot)
```

---

## Documentation

| Document | Contents |
|---|---|
| [`docs/GUIDE.md`](docs/GUIDE.md) | Configuration keys, memory/TP/context/speculation tuning, HTTP & WS API reference, operations |
| [`docs/MULTIMODEL.md`](docs/MULTIMODEL.md) | Multi-model fleet serving, parking/eviction, pools, hot reload |
| [`docs/DOCKER.md`](docs/DOCKER.md) | Docker image, compose files, `docker run` flags, custom builds |
| [`docs/PREPARING_YOUR_RIG.md`](docs/PREPARING_YOUR_RIG.md) | Bare-metal setup guide for a multi-GPU AMD Linux host |
| [`docs/TOOLS.md`](docs/TOOLS.md) | CLI tools (`rad-convert`, `rad-info`, `rad-kbench`, `rad-tune`, `rad-sidecar`, `rad-yaml`, etc.) and recipe syntax |
| [`docs/ARCHITECTURES.md`](docs/ARCHITECTURES.md) | Supported model plugins, geometry and per-family notes |
| [`docs/PLUGIN.md`](docs/PLUGIN.md) | Writing kernel, architecture and quantiser `.so` plugins (ABI 51) |
| [`docs/IMPLEMENTATION.md`](docs/IMPLEMENTATION.md) | Contributor guide, layout and build conventions |
| [`docs/OPS.md`](docs/OPS.md) | Machine-checked op schema contract between arch plugins and kernel libraries |
| [`docs/KERNELS.md`](docs/KERNELS.md) | Kernel libraries and running `rad-kbench` verification/benchmarks |
| [`docs/DIAGNOSE.md`](docs/DIAGNOSE.md) | Built-in `diagnose` self-measurement and `--autodiagnose` verification modes |
| [`docs/DISAGG.md`](docs/DISAGG.md), [`docs/CPU-TAIL.md`](docs/CPU-TAIL.md) | Disaggregated prefill/decode pools and CPU-tail expert execution |
| [`docs/QWEN4-35B.md`](docs/QWEN4-35B.md) | Qwen4-35B-A3B conversion, calibration, DFlash2 and serving guide |
| [`docs/IQR.md`](docs/IQR.md), [`docs/MOE-W4.md`](docs/MOE-W4.md) | Low-bit quantisation formats (IQR-V1..V4, W4/W5/W6 MoE experts) |
| [`docs/KV-STREAMING.md`](docs/KV-STREAMING.md), [`docs/QSA.md`](docs/QSA.md), [`docs/YARN.md`](docs/YARN.md) | Long-context subsystems (host-streamed KV, QSA, YaRN) |
| [`docs/TP3.md`](docs/TP3.md), [`docs/LORA-ROTATED.md`](docs/LORA-ROTATED.md) | Arbitrary-world-size tensor parallelism (TP3/TP4) and rotated-trunk LoRA |
| [`spec.md`](spec.md) | Engine architecture specification |

---

## License

[Apache-2.0](LICENSE), copyright Deadcode and the radiance contributors. Keep [`NOTICE`](NOTICE) with any copy or derivative. Model weights retain their respective upstream licenses. The Docker image includes third-party libraries under their own licenses (listed in `/usr/share/doc/THIRD-PARTY` inside the image).
